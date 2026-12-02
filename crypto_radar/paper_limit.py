"""Ordens limite persistentes da carteira spot simulada."""

from copy import deepcopy
from math import fsum, isclose

from .market import Candle, utc_text
from .paper import MINUTE
from .paper_execution import finite, market_quote, valid_execution_candle
from .providers.portfolio_spot import FX, PREFERRED_MARKETS, USDT_MARKETS


BUY, CANCEL = "COMPRA_SPOT", "CANCELAR_ORDEM"
PRICE_FIELDS = ("entrada", "preco_limite", "invalidacao", "stop", "alvo_inicial", "alvo_estendido")
NUMERIC_FIELDS = {"alocado_usd", "taxa_pct", "slippage_bps", "risco_max_pct"}
ORDER_FIELDS = {"decisao", "indice_adicional", "estado", "reserva_usd", "ultimo_evento_indice"}
EVENT_FIELDS = {"ordem_id", "estado", "minuto_utc", "confirmado_em_utc", "razao", "comando_id", "execucao", "diagnostico"}
CHECKPOINT_FIELDS = {"ordens_limite", "eventos_ordens", "caixa_reservado_usd", "caixa_disponivel_usd"}
TERMINALS = {"EXECUTADA", "RECUSADA", "EXPIRADA", "INVALIDADA", "CANCELADA"}
REJECTIONS = {"LIMIT_LATE", "LIMIT_VALIDITY", "LIMIT_CASH", "LIMIT_DUPLICATE", "LIMIT_NET", "LIMIT_RISK"}


def is_limit(decision):
    return decision.get("execucao") == "LIMITE_1M" or decision.get("versao_execucao") == 3


def is_cancel(decision):
    return decision.get("lado") == CANCEL


def reserved_fields(decision):
    return any(isinstance(key, str) and (key in {"expira_utc", "ordem_id"} or
               key.startswith(("preco_limite_", "invalidacao_"))) for key in decision)


def validate_limit_policy(policy):
    from .paper_integrity import require

    require(type(policy) is dict and policy.keys() == {"version", "individual_max_pct", "aggregate_max_pct",
                                                       "max_validity_minutes"}, "LIMIT_POLICY")
    individual, aggregate, validity = (policy[key] for key in ("individual_max_pct", "aggregate_max_pct",
                                                               "max_validity_minutes"))
    require(policy["version"] == "LIVE_LIMIT_V1" and finite(individual) and finite(aggregate)
            and 0 < individual <= aggregate < 100 and type(validity) is int and 1 <= validity <= 1440, "LIMIT_POLICY")


def prices(decision):
    quote = market_quote(decision["mercado"])
    return tuple(decision[f"{field}_{quote}"] for field in PRICE_FIELDS)


def validate_limit_instruction(decision, markets):
    from .paper_integrity import identifier, require, time_utc
    from .paper_portfolio import SIGNAL_MARKETS

    market = decision.get("mercado")
    require(market in PREFERRED_MARKETS and market in markets, "LIMIT_SCHEMA")
    required = {"lado", "execucao", "versao_execucao", "id", "mercado", "entrada_utc", "expira_utc", "justificativa",
                *NUMERIC_FIELDS, *(f"{field}_{market_quote(market)}" for field in PRICE_FIELDS)}
    require(required <= decision.keys() <= required | {"mercado_sinal"} and decision["lado"] == BUY
            and decision["execucao"] == "LIMITE_1M" and type(decision["versao_execucao"]) is int
            and decision["versao_execucao"] == 3 and identifier(decision["id"]) and identifier(decision["justificativa"])
            and ("mercado_sinal" not in decision or decision["mercado_sinal"] in SIGNAL_MARKETS[market]), "LIMIT_SCHEMA")
    levels = prices(decision)
    require(all(finite(x) for x in (*levels, *(decision[field] for field in NUMERIC_FIELDS))), "LIMIT_SCHEMA")
    ref, limit, invalidation, stop, target, extended = levels
    require(0 < stop <= invalidation < limit <= ref < target <= extended and decision["alocado_usd"] > 0
            and 0 <= decision["taxa_pct"] < 100 and 0 <= decision["slippage_bps"] < 1000
            and 0 < decision["risco_max_pct"] < 100, "LIMIT_LEVELS")
    E, X = (time_utc(decision[field], minute=True) for field in ("entrada_utc", "expira_utc"))
    require(0 < E < X, "LIMIT_TIME")
    return E


def validate_cancel_instruction(decision, markets):
    from .paper_integrity import identifier, require, time_utc

    require(decision.keys() == {"id", "lado", "ordem_id", "mercado", "decidido_utc", "justificativa"}
            and decision["lado"] == CANCEL and decision["mercado"] in markets
            and all(identifier(decision[k]) for k in ("id", "ordem_id", "justificativa")), "CANCEL_SCHEMA")
    result = time_utc(decision["decidido_utc"], minute=True)
    require(result > 0, "LIMIT_TIME")
    return result


def supports_proof(decision, additional_index, limit_policy=None, migration_count=None):
    if limit_policy is not None and additional_index >= migration_count:
        if is_limit(decision):
            return type(decision.get("versao_execucao")) is int and decision["versao_execucao"] == 3 and decision.get("execucao") == "LIMITE_1M"
        if is_cancel(decision):
            return True
    return (decision["lado"] != BUY or
            (type(decision.get("versao_execucao")) is int and decision["versao_execucao"] == 2
             and decision.get("execucao") == "ABERTURA_1M")) and not is_cancel(decision) and not is_limit(decision)


def reservation(decision):
    return decision["alocado_usd"] * (1 + decision["taxa_pct"] / 100)


def stop_after_cost(decision, stop):
    return stop * (1 - decision.get("slippage_bps", 0) / 10000) * (1 - decision["taxa_pct"] / 100)


def initial_risk(decision, p):
    from .paper_portfolio import quote_levels

    stop = quote_levels(decision)["stop_usd"]
    return decision["alocado_usd"] * (1 + decision["taxa_pct"] / 100 - stop_after_cost(decision, stop) / p)


def net_potential(decision, p):
    from .paper_portfolio import quote_levels

    fee = decision["taxa_pct"] / 100
    return quote_levels(decision)["alvo_inicial_usd"] / p * (1 - fee) / (1 + fee) - 1


def pending_orders(book):
    return sorted((row for row in book["ordens_limite"].values() if row["estado"] == "PENDENTE"),
                  key=lambda row: row["indice_adicional"])


def available_cash(value, minimum):
    return value >= minimum or isclose(value, minimum, rel_tol=1e-12, abs_tol=1e-8)


def reservation_totals(book):
    from .paper_integrity import require

    held = fsum(row["reserva_usd"] for row in pending_orders(book))
    free = book["caixa_usd"] - held
    require(finite(held) and finite(free) and available_cash(free, 0), "LIMIT_RESERVATION")
    return held, max(0, free)


def update_reservations(book):
    book["caixa_reservado_usd"], book["caixa_disponivel_usd"] = reservation_totals(book)


def risk_view(book, bars=None, opened=None, exclude=None):
    from .paper_integrity import require
    from .paper_portfolio import quote_levels

    opened = {} if opened is None else opened
    marks, risks = [], []
    for market, pos in sorted(book["posicoes"].items()):
        factor = (bars[FX].open if market in USDT_MARKETS else 1) if bars is not None else pos.get("fx_usdt_usd", 1)
        if market in opened:
            mark, risk = opened[market]
        else:
            mark = bars[market].open * factor if bars is not None else book["marcacoes_usd"][market]
            stop = quote_levels(pos["decisao"])["stop_usd"]
            risk = max(0, pos["quantidade"] * (mark - stop_after_cost(pos["decisao"], stop) * factor))
        marks.append(pos["quantidade"] * mark)
        risks.append(risk)
    holds = [initial_risk(row["decisao"], prices(row["decisao"])[1])
             for row in pending_orders(book) if row["decisao"]["id"] != exclude]
    values = fsum((book["caixa_usd"], *marks)), fsum(risks), fsum(holds)
    require(all(finite(x) for x in values), "LIMIT_DATA")
    return values


def risk_summary(book, policy):
    from .paper_integrity import require

    validate_limit_policy(policy)
    equity, opened, reserved = risk_view(book)
    aggregate = fsum((opened, reserved))
    percent = 100 * (aggregate / equity) if equity > 0 else None
    require(finite(aggregate) and (percent is None or finite(percent)), "LIMIT_DATA")
    return {"risco_aberto_usd": opened, "risco_reservado_usd": reserved, "risco_agregado_usd": aggregate,
            "risco_agregado_pct": percent,
            "limite_individual_pct": policy["individual_max_pct"], "limite_agregado_pct": policy["aggregate_max_pct"]}


def risk_gate(book, decision, p, bars, opened, policy, *, at_fill, replacing=None):
    from .paper_integrity import require
    from .paper_portfolio import quote_levels

    equity, invested, held = risk_view(book, bars, opened, replacing)
    risk, net = initial_risk(decision, p), net_potential(decision, p)
    denominator = equity - decision["alocado_usd"] * (decision["taxa_pct"] / 100) if at_fill else equity
    cap = min(decision["risco_max_pct"], policy["individual_max_pct"])
    combined = fsum((invested, held, risk))
    stop = quote_levels(decision)["alvo_inicial_usd"]
    fee = decision["taxa_pct"] / 100
    net_cap = stop * (1 - fee) / (1.10 * (1 + fee))
    require(all(finite(x) for x in (risk, net, denominator, combined, net_cap)), "LIMIT_DATA")
    diag = {"teto_liquido_quote": net_cap, "risco_inicial_usd": risk, "patrimonio_base_usd": denominator,
            "risco_agregado_usd": combined, "risco_aberto_usd": invested, "risco_reservado_anterior_usd": held,
            "risco_max_pct": decision["risco_max_pct"], "limite_individual_pct": cap,
            "limite_politica_individual_pct": policy["individual_max_pct"],
            "limite_agregado_pct": policy["aggregate_max_pct"], "potencial_liquido_pct": 100 * net}
    if denominator <= 0:
        return "LIMIT_EQUITY", diag
    if net < 0.10 and not isclose(net, 0.10, rel_tol=1e-12):
        return "LIMIT_NET", diag
    if risk > denominator * cap / 100:
        return "LIMIT_GLOBAL_INDIVIDUAL", diag
    if combined > denominator * policy["aggregate_max_pct"] / 100:
        return "LIMIT_GLOBAL_AGGREGATE", diag
    return None, diag


def has_exposure(book, decision, *, exclude=None):
    from .paper_portfolio import SIGNAL_MARKETS

    signals = set(SIGNAL_MARKETS[decision["mercado"]])
    markets = [*book["posicoes"], *(row["decisao"]["mercado"] for row in pending_orders(book)
                                   if row["decisao"]["id"] != exclude)]
    return any(signals.intersection(SIGNAL_MARKETS[market]) for market in markets)


def market_limit_hook(book, bars, opened, policy):
    def check(decision, price, quantity, fx):
        del quantity, fx
        if has_exposure(book, decision):
            return "LIMIT_DUPLICATE", {"caixa_disponivel_usd": book["caixa_disponivel_usd"]}
        if not available_cash(book["caixa_disponivel_usd"], reservation(decision)):
            return "LIMIT_RESERVED_CASH", {"caixa_disponivel_usd": book["caixa_disponivel_usd"]}
        return risk_gate(book, decision, price, bars, opened, policy, at_fill=True)
    return check


def record(book, order, state, minute, confirmed, reason, command_id=None, fill=None, diagnostic=None):
    token = order["decisao"]["id"]
    event = {"ordem_id": token, "estado": state, "minuto_utc": utc_text(minute), "confirmado_em_utc": utc_text(confirmed),
             "razao": reason, "comando_id": command_id, "execucao": deepcopy(fill), "diagnostico": diagnostic}
    order.update(estado=state, reserva_usd=reservation(order["decisao"]) if state=="PENDENTE" else 0,
                 ultimo_evento_indice=len(book["eventos_ordens"]))
    book["eventos_ordens"].append(event)
    book["ordens_limite"][token] = order
    update_reservations(book)


def receipt(book, decision, state, reason=None):
    book["decisoes_processadas"].append({"decisao": deepcopy(decision), "estado": state, "motivo": reason})


def reject_limit(book, decision, minute, reason, *, late=False, diagnostic=None):
    item = {"decisao": deepcopy(decision), "indice_adicional": len(book["decisoes_processadas"]) - 1}
    record(book, item, "RECUSADA", minute, minute if late else minute+MINUTE, reason, decision["id"], diagnostic=diagnostic)
    receipt(book, decision, "RECUSADA", reason)


def admit_limit(book, decision, minute, bars, opened, policy):
    from .paper_integrity import time_utc

    limit = prices(decision)[1]
    why, diagnostic = None, None
    if time_utc(decision["expira_utc"], minute=True) - minute > policy["max_validity_minutes"] * MINUTE:
        why = "LIMIT_VALIDITY"
    elif not available_cash(book["caixa_disponivel_usd"], reservation(decision)):
        why = "LIMIT_CASH"
    elif has_exposure(book, decision):
        why = "LIMIT_DUPLICATE"
    else:
        why, diagnostic = risk_gate(book, decision, limit, bars, opened, policy, at_fill=False)
        if why not in (None, "LIMIT_NET"):
            diagnostic["codigo_risco"] = why
            why = "LIMIT_RISK"
    if why:
        reject_limit(book, decision, minute, why, diagnostic=diagnostic)
        return
    item = {"decisao": deepcopy(decision), "indice_adicional": len(book["decisoes_processadas"]) - 1}
    record(book, item, "PENDENTE", minute, minute+MINUTE, "LIMIT_ADMITTED", decision["id"], diagnostic=diagnostic)
    receipt(book, decision, "REGISTRADA")


def cancel_limit(book, decision, minute):
    item = book["ordens_limite"].get(decision["ordem_id"])
    reason = None
    if item is None:
        reason = "CANCEL_UNKNOWN"
    elif item["decisao"]["mercado"] != decision["mercado"]:
        reason = "CANCEL_MARKET"
    elif decision["decidido_utc"] <= item["decisao"]["entrada_utc"]:
        reason = "CANCEL_TOO_EARLY"
    elif item["estado"] != "PENDENTE":
        reason = "CANCEL_TERMINAL"
    if reason is None:
        record(book, item, "CANCELADA", minute, minute+MINUTE, "LIMIT_CANCELLED", decision["id"])
    receipt(book, decision, "RECUSADA" if reason else "APLICADA", reason)


def evaluate_limit_candidate(decision, bar, fx):
    from .paper_integrity import require

    usdt = decision["mercado"] in USDT_MARKETS
    require(bar is not None and valid_execution_candle(bar, bar.start)
            and (not usdt or valid_execution_candle(fx, bar.start)), "LIMIT_DATA")
    factor = fx.open if usdt else 1
    _, limit, invalidation, _, target, _ = prices(decision)
    diag = {"abertura_quote": bar.open, "maxima_quote": bar.high, "minima_quote": bar.low, "fechamento_quote": bar.close,
            "volume_base": bar.volume, "fx_abertura_usd": factor}
    mode, price, quantity = None, None, None
    invalid = bar.volume > 0 and bar.open <= invalidation
    if bar.volume > 0 and not invalid:
        slip = 1 + decision["slippage_bps"] / 10000
        open_price = bar.open * slip
        if bar.open < limit and open_price <= limit:
            mode, price = "LIMITE_ABERTURA", open_price
        elif bar.low * slip < limit <= bar.high:
            mode, price = "LIMITE_INTRABAR", limit
        if price is not None:
            usd = price * factor
            require(finite(usd) and usd > 0,"LIMIT_DATA")
            quantity = decision["alocado_usd"] / usd
            require(finite(quantity) and quantity > 0, "LIMIT_DATA")
    diag.update(modo_execucao=mode,preco_candidato_quote=price,quantidade_candidata_base=quantity)
    return {"modo":mode, "preco":price, "quantidade":quantity, "diagnostico":diag, "invalidacao_abertura":invalid,
            "volume_suficiente":quantity is not None and (quantity <= bar.volume or isclose(quantity,bar.volume,rel_tol=1e-12)),
            "ambiguidade_alvo":mode=="LIMITE_INTRABAR" and bar.high>=target}


def process_limit_orders(book, bars, minute, opened, policy):
    from .paper_integrity import require
    from .paper_portfolio import commit_buy

    candidates = []
    for item in pending_orders(book):
        decision = item["decisao"]
        market = decision["mercado"]
        fx = bars[FX] if market in USDT_MARKETS else None
        result = evaluate_limit_candidate(decision,bars[market],fx)
        if result["invalidacao_abertura"]:
            record(book,item,"INVALIDADA",minute,minute+MINUTE,"LIMIT_OPEN_INVALIDATION",
                   diagnostic={"abertura_quote":bars[market].open})
        elif result["volume_suficiente"]:
            candidates.append((item,fx,result))
    intrabar = set()
    for mode, reason in (("LIMITE_ABERTURA","LIMIT_FILLED_OPEN"),("LIMITE_INTRABAR","LIMIT_FILLED_INTRABAR")):
        for item,fx,value in candidates:
            if value["modo"] != mode:
                continue
            decision = item["decisao"]
            token,market = decision["id"],decision["mercado"]
            price,quantity = value["preco"],value["quantidade"]
            require(not has_exposure(book,decision,exclude=token)
                    and available_cash(book["caixa_disponivel_usd"]+item["reserva_usd"],reservation(decision)), "LIMIT_STATE")
            why,diagnostic = risk_gate(book,decision,price,bars,opened,policy,at_fill=True,replacing=token)
            diagnostic.update(value["diagnostico"])
            if why:
                diagnostic["codigo_risco"] = why
                record(book,item,"INVALIDADA",minute,minute+MINUTE,"LIMIT_RISK_AT_FILL",diagnostic=diagnostic)
                continue
            risk = diagnostic["risco_inicial_usd"]
            fill = commit_buy(book,decision,price,quantity,risk,bars[market],fx)
            fill.update(modo_execucao=mode,ambiguidade_alvo_intrabar=value["ambiguidade_alvo"])
            opened[market] = (fill["preco_usd"],risk)
            record(book,item,"EXECUTADA",minute,minute+MINUTE,reason,fill=fill,diagnostic=diagnostic)
            if mode=="LIMITE_INTRABAR":
                intrabar.add(token)
    return intrabar


def invalidate_at_close(book,bars,minute):
    for item in pending_orders(book):
        decision = item["decisao"]
        bar = bars[decision["mercado"]]
        if bar.volume > 0 and bar.close <= prices(decision)[2]:
            record(book,item,"INVALIDADA",minute,minute+MINUTE,"LIMIT_CLOSE_INVALIDATION",
                   diagnostic={"fechamento_quote":bar.close})


def expire_orders(book,minute):
    cut=utc_text(minute)
    for item in pending_orders(book):
        if item["decisao"]["expira_utc"]==cut:
            record(book,item,"EXPIRADA",minute,minute,"LIMIT_EXPIRED")


def migrate_checkpoint_v3(book):
    from .paper_integrity import require

    require(type(book.get("versao")) is int and book["versao"]==2 and not CHECKPOINT_FIELDS.intersection(book),"MIGRATION_INVALID")
    state=deepcopy(book)
    state.update(versao=3,ordens_limite={},eventos_ordens=[],caixa_reservado_usd=0,caixa_disponivel_usd=state["caixa_usd"])
    return state


def event_phase(event, index, minute, confirmed):
    state, why = event["estado"], event["razao"]
    if minute == confirmed:
        phase = 0 if state == "EXPIRADA" else 1
    elif state in ("PENDENTE","RECUSADA","CANCELADA"):
        phase = 0
    elif why == "LIMIT_OPEN_INVALIDATION":
        phase = 1
    elif why == "LIMIT_CLOSE_INVALIDATION":
        phase = 4
    else:
        detail = event["execucao"] if state == "EXECUTADA" else event["diagnostico"]
        phase = 2 if detail["modo_execucao"] == "LIMITE_ABERTURA" else 3
    # Decisões atrasadas são acrescentadas no cursor, inclusive após uma publicação nesse cursor.
    return confirmed,minute,phase,index


def validate_fill(event, decision):
    from .paper_integrity import IntegrityError, require, similar, time_utc

    fill=event["execucao"]
    _,limit,_,stop,target,_=prices(decision)
    usdt=decision["mercado"] in USDT_MARKETS
    extra={"preco_usdt","abertura_usdt","fx_usdt_usd","mercado_fx"} if usdt else set()
    require(type(fill) is dict and fill.keys()==extra | {"mercado","preco_usd","abertura_usd","risco_ate_stop_usd",
            "inicio_candle_utc","confirmado_em_utc","modo_execucao","ambiguidade_alvo_intrabar"},"LIMIT_JOURNAL")
    mode="LIMITE_ABERTURA" if event["razao"]=="LIMIT_FILLED_OPEN" else "LIMITE_INTRABAR"
    price=fill["preco_usdt" if usdt else "preco_usd"]
    opening=fill["abertura_usdt" if usdt else "abertura_usd"]
    fx=fill.get("fx_usdt_usd",1)
    require(fill["mercado"]==decision["mercado"] and fill["modo_execucao"]==mode
            and type(fill["ambiguidade_alvo_intrabar"]) is bool
            and (mode=="LIMITE_INTRABAR" or not fill["ambiguidade_alvo_intrabar"])
            and fill["inicio_candle_utc"]==event["minuto_utc"] and fill["confirmado_em_utc"]==event["confirmado_em_utc"]
            and all(finite(x) for x in (price,opening,fx,fill["preco_usd"],fill["abertura_usd"],fill["risco_ate_stop_usd"]))
            and stop<price<=limit<target and opening>0 and fx>0 and fill["preco_usd"]>0
            and (not usdt or fill["mercado_fx"]==FX)
            and similar(fill["preco_usd"],price*fx) and similar(fill["abertura_usd"],opening*fx)
            and similar(fill["risco_ate_stop_usd"],initial_risk(decision,price)), "LIMIT_JOURNAL")
    require((mode=="LIMITE_INTRABAR" and price==limit) or
            (mode=="LIMITE_ABERTURA" and opening<limit and similar(price,opening*(1+decision["slippage_bps"]/10000))),
            "LIMIT_JOURNAL")
    diag=event["diagnostico"]
    require(type(diag) is dict and diag.get("modo_execucao")==mode and diag.get("preco_candidato_quote")==price
            and diag.get("abertura_quote")==opening and diag.get("fx_abertura_usd")==fx
            and finite(diag.get("quantidade_candidata_base")) and finite(diag.get("volume_base"))
            and similar(diag["quantidade_candidata_base"],decision["alocado_usd"]/fill["preco_usd"])
            and (diag["quantidade_candidata_base"]<=diag["volume_base"] or
                 isclose(diag["quantidade_candidata_base"],diag["volume_base"],rel_tol=1e-12)),"LIMIT_JOURNAL")
    ohlc = [diag.get(key) for key in ("abertura_quote", "maxima_quote", "minima_quote", "fechamento_quote")]
    fx_open = diag.get("fx_abertura_usd")
    volume = diag["volume_base"]
    require(all(finite(value) and value > 0 for value in (*ohlc, fx_open)) and volume >= 0, "LIMIT_JOURNAL")
    try:
        minute = time_utc(event["minuto_utc"], minute=True)
        confirmed = time_utc(event["confirmado_em_utc"], minute=True)
        bar = Candle(minute, confirmed, *ohlc, volume, closed=True)
        # A barra cambial representa apenas a abertura registrada no diagnóstico.
        fx_bar = Candle(minute, confirmed, fx_open, fx_open, fx_open, fx_open, 0, closed=True) if usdt else None
        candidate = evaluate_limit_candidate(decision, bar, fx_bar)
    except (ValueError, TypeError, ArithmeticError) as error:
        raise IntegrityError("LIMIT_JOURNAL") from error
    require(not candidate["invalidacao_abertura"] and candidate["volume_suficiente"] and candidate["modo"] == mode
            and similar(candidate["preco"], price) and similar(candidate["quantidade"], diag["quantidade_candidata_base"])
            and candidate["ambiguidade_alvo"] == fill["ambiguidade_alvo_intrabar"], "LIMIT_JOURNAL")
    return fill


def validate_order_state(book, decisions, migration_count, cursor):
    from .paper_integrity import canonical, decision_minute, require, time_utc
    from .paper_portfolio import SIGNAL_MARKETS

    receipts={row["decisao"]["id"]:(index,row) for index,row in enumerate(book["decisoes_processadas"][1:])
              if index>=migration_count}
    require(type(book["ordens_limite"]) is dict and type(book["eventos_ordens"]) is list, "LIMIT_JOURNAL")
    states, fills, cancelled = {}, {}, set()
    last=None
    for i,event in enumerate(book["eventos_ordens"]):
        require(type(event) is dict and event.keys()==EVENT_FIELDS, "LIMIT_JOURNAL")
        token,state,reason,command=(event[k] for k in ("ordem_id","estado","razao","comando_id"))
        require(token in receipts and state in TERMINALS | {"PENDENTE"} and type(reason) is str
                and (event["diagnostico"] is None or type(event["diagnostico"]) is dict)
                and (state=="EXECUTADA" or event["execucao"] is None),"LIMIT_JOURNAL")
        index,receipt_row=receipts[token]
        decision=receipt_row["decisao"]
        require(is_limit(decision) and canonical(decisions[index])==canonical(decision),"LIMIT_JOURNAL")
        E,X=decision_minute(decision),time_utc(decision["expira_utc"],minute=True)
        minute,confirmed=(time_utc(event[k],minute=True) for k in ("minuto_utc","confirmado_em_utc"))
        require(minute<=confirmed<=cursor,"LIMIT_JOURNAL")
        event_index=index
        if token not in states:
            if state=="PENDENTE":
                require(command==token and receipt_row.get("motivo") is None and reason=="LIMIT_ADMITTED"
                        and receipt_row["estado"]=="REGISTRADA" and minute==E and confirmed==E+MINUTE
                        and type(event["diagnostico"]) is dict,"LIMIT_JOURNAL")
            else:
                require(state=="RECUSADA" and command==token and receipt_row["estado"]=="RECUSADA"
                        and receipt_row.get("motivo")==reason and (reason in REJECTIONS or reason.startswith("INTEGRIDADE:"))
                        and ((minute>E and confirmed==minute and event["diagnostico"] is None) if reason=="LIMIT_LATE"
                             else minute==E and confirmed==E+MINUTE),"LIMIT_JOURNAL")
        else:
            require(states[token]["estado"]=="PENDENTE" and state in TERMINALS-{"RECUSADA"},"LIMIT_JOURNAL")
            if state=="EXPIRADA":
                require(minute==confirmed==X and command is None and reason=="LIMIT_EXPIRED"
                        and event["diagnostico"] is None,"LIMIT_JOURNAL")
            else:
                require(E<=minute<X and confirmed==minute+MINUTE,"LIMIT_JOURNAL")
                if state=="CANCELADA":
                    require(command in receipts and command not in cancelled,"LIMIT_JOURNAL")
                    event_index, order_cancel=receipts[command]
                    command_decision=order_cancel["decisao"]
                    require(is_cancel(command_decision) and order_cancel["estado"]=="APLICADA"
                            and order_cancel.get("motivo") is None and command_decision["ordem_id"]==token
                            and command_decision["mercado"]==decision["mercado"] and E<minute==decision_minute(command_decision)
                            and reason=="LIMIT_CANCELLED" and event["diagnostico"] is None,"LIMIT_JOURNAL")
                    cancelled.add(command)
                elif state=="EXECUTADA":
                    require(command is None and reason in {"LIMIT_FILLED_OPEN","LIMIT_FILLED_INTRABAR"},"LIMIT_JOURNAL")
                    fills[token]=validate_fill(event,decision)
                else:
                    require(command is None and reason in {"LIMIT_OPEN_INVALIDATION","LIMIT_CLOSE_INVALIDATION","LIMIT_RISK_AT_FILL"}
                            and type(event["diagnostico"]) is dict,"LIMIT_JOURNAL")
                    diag=event["diagnostico"]
                    if reason=="LIMIT_RISK_AT_FILL":
                        require(diag.get("modo_execucao") in {"LIMITE_ABERTURA","LIMITE_INTRABAR"}
                                and diag.get("codigo_risco") in {"LIMIT_NET","LIMIT_EQUITY","LIMIT_GLOBAL_INDIVIDUAL","LIMIT_GLOBAL_AGGREGATE"},
                                "LIMIT_JOURNAL")
                    else:
                        price=diag.get("abertura_quote" if reason=="LIMIT_OPEN_INVALIDATION" else "fechamento_quote")
                        require(finite(price) and 0<price<=prices(decision)[2],"LIMIT_JOURNAL")
        key=event_phase(event,event_index,minute,confirmed)
        require(last is None or key>last,"LIMIT_JOURNAL")
        last=key
        states[token]={"decisao":decision,"indice_adicional":index,"estado":state,
                       "reserva_usd":reservation(decision) if state=="PENDENTE" else 0,"ultimo_evento_indice":i}
    require(states.keys()=={token for token,(_,row) in receipts.items() if is_limit(row["decisao"])}
            and cancelled=={token for token,(_,row) in receipts.items() if is_cancel(row["decisao"]) and row["estado"]=="APLICADA"}
            and canonical(states)==canonical(book["ordens_limite"]),"LIMIT_JOURNAL")
    economic_markets=set()
    for market in [*book["posicoes"],*(row["decisao"]["mercado"] for row in pending_orders(book))]:
        signals=set(SIGNAL_MARKETS[market])
        require(not economic_markets.intersection(signals),"LIMIT_DUPLICATE")
        economic_markets.update(signals)
    require(all(time_utc(row["decisao"]["expira_utc"],minute=True)>cursor for row in pending_orders(book)),"LIMIT_JOURNAL")
    held,available=reservation_totals(book)
    require(all(finite(book[k]) for k in ("caixa_reservado_usd","caixa_disponivel_usd"))
            and isclose(held,book["caixa_reservado_usd"],rel_tol=1e-12,abs_tol=1e-8)
            and isclose(available,book["caixa_disponivel_usd"],rel_tol=1e-12,abs_tol=1e-8),"LIMIT_RESERVATION")
    return fills


def validate_order_transition(previous,current,old,new):
    from .paper_integrity import canonical, decision_minute, prefix_of, require, similar, time_utc

    prior_events=previous["eventos_ordens"]
    require(prefix_of(prior_events,current["eventos_ordens"]),"LIMIT_EVENT_PREFIX")
    extra=current["eventos_ordens"][len(prior_events):]
    prior_orders=previous["ordens_limite"]
    orders=current["ordens_limite"]
    new_receipts=current["decisoes_processadas"][len(previous["decisoes_processadas"]):]
    require(orders.keys()>=prior_orders.keys() and orders.keys()-prior_orders.keys()==
            {r["decisao"]["id"] for r in new_receipts if is_limit(r["decisao"])},"LIMIT_ORDER_PREFIX")
    for token,item in prior_orders.items():
        if item["estado"]!="PENDENTE":
            require(canonical(item)==canonical(orders[token]),"LIMIT_ORDER_PREFIX")
    for event in extra:
        minute = time_utc(event["minuto_utc"], minute=True)
        confirmed = time_utc(event["confirmado_em_utc"], minute=True)
        require(old <= minute and confirmed <= new
                and (event["estado"] != "EXPIRADA" or minute > old)
                and (event["razao"] != "LIMIT_LATE" or confirmed == minute), "LIMIT_EVENT_TIME")
    require(all(old <= decision_minute(row["decisao"]) < new
                for row in new_receipts if row["estado"] in ("APLICADA", "REGISTRADA")), "LIMIT_RECEIPT_TIME")
    if old==new:
        require(all(r["estado"]=="RECUSADA" and r.get("motivo") in ("LIMIT_LATE","A decisão chegou após o fechamento já processado.")
                    and r["decisao"].get("entrada_utc",r["decisao"].get("decidido_utc"))<utc_text(new) for r in new_receipts)
                and all(e["estado"]=="RECUSADA" and e["razao"]=="LIMIT_LATE" for e in extra)
                and all(canonical(previous[k])==canonical(current[k]) for k in ("caixa_reservado_usd","caixa_disponivel_usd")),
                "SAME_CURSOR_CONFLICT")
    purchases=[row["decisao"] for row in new_receipts if row["estado"]=="APLICADA" and row["decisao"]["lado"]==BUY]
    purchases.extend(orders[event["ordem_id"]]["decisao"] for event in extra if event["estado"]=="EXECUTADA")
    debits=[-reservation(item) for item in purchases]
    fees=[item["alocado_usd"]*(item["taxa_pct"]/100) for item in purchases]
    realized=[]
    prior_positions={pos["decisao"]["id"]:pos["quantidade"] for pos in previous["posicoes"].values()}
    for trade in current["operacoes_encerradas"][len(previous["operacoes_encerradas"]):]:
        decision=trade["decisao"]
        entry=trade["entrada_simulada"]["preco_usd"] if "entrada_simulada" in trade else decision["entrada_usd"]
        quantity=decision["alocado_usd"]/entry
        require(similar(prior_positions.get(decision["id"],quantity),quantity) and finite(trade["saida"]["preco_usd"])
                and trade["saida"]["preco_usd"]>0,"LIMIT_FINANCIAL_DELTA")
        gross=quantity*trade["saida"]["preco_usd"]
        fee=gross*(decision["taxa_pct"]/100)
        delta=gross-fee-reservation(decision)
        require(finite(trade.get("realizado_usd")) and similar(trade["realizado_usd"],delta),"LIMIT_FINANCIAL_DELTA")
        debits.append(gross-fee)
        fees.append(fee)
        realized.append(delta)
    require(all(similar(fsum((previous[key],*changes)),current[key]) for key,changes in
                (("caixa_usd",debits),("taxas_usd",fees),("realizado_usd",realized))),"LIMIT_FINANCIAL_DELTA")
