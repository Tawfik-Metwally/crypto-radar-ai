"""Carteira spot multiactivo em USD com avanço estritamente por minuto fechado."""

from collections import deque
from copy import deepcopy
from math import fsum, isclose, isfinite

from .market import BITSTAMP, floor_period, timestamp, utc_text
from .paper import MINUTE, exit_fill, validate_decision
from .paper_execution import (
    DATA, SCHEMA, evaluate_market_v2, finite, market_quote, valid_execution_candle, validate_market_v2,
)
from . import paper_limit as limits
from .providers.portfolio_spot import FX, USDT_MARKETS


SIGNAL_MARKETS = {BITSTAMP: (BITSTAMP, "BINANCE:BTCUSDT"), "BITSTAMP:ETHUSD": ("BINANCE:ETHUSDT",),
                  "BITSTAMP:FETUSD": ("BINANCE:FETUSDT",), "KRAKEN:PENDLEUSD": ("BINANCE:PENDLEUSDT",),
                  **{market: (market,) for market in USDT_MARKETS}}
OBSERVATIONS = {"ESPERA", "OPORTUNIDADE_PERDIDA"}
LEVELS = ("entrada", "stop", "alvo_inicial", "alvo_estendido")


def quote_levels(decision):
    if decision["mercado"] not in USDT_MARKETS:
        return decision
    if any(f"{field}_usdt" not in decision or f"{field}_usd" in decision for field in LEVELS):
        raise ValueError("No mercado Binance, informe entrada, stop e alvos em USDT.")
    return {**decision, **{f"{field}_usd": decision[f"{field}_usdt"] for field in LEVELS}}


def quote_fill(fill, fx):
    if fx is not None:
        fill.update(preco_usdt=fill["preco_usd"], preco_usd=fill["preco_usd"] * fx.open,
                    fx_usdt_usd=fx.open, mercado_fx=FX)
        if "abertura_usd" in fill:
            fill.update(abertura_usdt=fill["abertura_usd"], abertura_usd=fill["abertura_usd"] * fx.open)
    return fill


def validate_instruction(decision, markets, *, limit_policy=None):
    if limit_policy is None:
        if limits.is_limit(decision) or limits.is_cancel(decision):
            raise ValueError("LIMIT_DISABLED")
        return validate_instruction_v2(decision, markets)
    limits.validate_limit_policy(limit_policy)
    if limits.is_limit(decision):
        return limits.validate_limit_instruction(decision, markets)
    if limits.is_cancel(decision):
        return limits.validate_cancel_instruction(decision, markets)
    if limits.reserved_fields(decision):
        raise ValueError("LIMIT_SCHEMA")
    return validate_instruction_v2(decision, markets)


def validate_instruction_v2(decision, markets):
    if "versao_execucao" not in decision:
        if any(isinstance(field, str) and field.startswith(("preco_min_", "preco_max_")) for field in decision):
            raise ValueError(SCHEMA)
        return validate_legacy_instruction(decision, markets)
    quote = market_quote(decision.get("mercado"))
    try:
        entry = validate_legacy_instruction(decision, markets)
    except (AttributeError, KeyError, TypeError, ValueError, ArithmeticError, OSError):
        validate_market_v2(decision, quote, markets)
        raise
    validate_market_v2(decision, quote, markets)
    return entry


def validate_legacy_instruction(decision, markets):
    side = decision["lado"]
    if side == "COMPRA_SPOT":
        entry = validate_decision(quote_levels(decision), markets)
        if decision.get("execucao") not in (None, "ABERTURA_1M"):
            raise ValueError("Modo de execução desconhecido.")
        if decision["mercado"] in USDT_MARKETS and not decision.get("execucao"):
            raise ValueError("A execução Binance exige a abertura de um minuto e a cotação USDT/USD.")
    else:
        entry = timestamp(decision["decidido_utc"])
        if (side not in OBSERVATIONS | {"VENDA_SPOT"} or decision["mercado"] not in markets or entry <= 0
                or entry % MINUTE or any(not isinstance(decision.get(k), str) or not decision[k].strip()
                                        for k in ("id", "justificativa"))):
            raise ValueError("Decisão precisa de mercado, lado, hora UTC no minuto, ID e justificativa.")
    signal = decision.get("mercado_sinal")
    if signal is not None and signal not in SIGNAL_MARKETS.get(decision["mercado"], ()):
        raise ValueError("O mercado do sinal é incompatível com o ativo da execução em USD.")
    if signal is not None and signal != decision["mercado"] and side == "COMPRA_SPOT" and not decision.get("execucao"):
        raise ValueError("Sinal de outro mercado exige execução pelo preço do mercado USD.")
    for field, low, high in (("slippage_bps", 0, 1000), ("risco_max_pct", 0, 100), ("limite_desvio_pct", 0, 100)):
        value = decision.get(field)
        if field in decision and (type(value) not in (int, float) or not isfinite(value) or not low <= value < high):
            raise ValueError(f"{field} fora do intervalo permitido.")
    return entry


def needs_open(decision):
    return decision["lado"] == "VENDA_SPOT" or decision.get("execucao") == "ABERTURA_1M"


def migrate_book(saved):
    book = deepcopy(saved)
    if book["versao"] == 2:
        return book
    if book["versao"] != 1:
        raise ValueError("Versão desconhecida do checkpoint simulado.")

    last = book["decisao"]
    book.setdefault("decisao_inicial", deepcopy(last))
    book.setdefault("decisoes_processadas", [{"decisao": deepcopy(book["decisao_inicial"]), "estado": "IMPORTADA"}])
    book.setdefault("operacoes_encerradas", [])
    book["posicoes"] = {}
    if book["quantidade_btc"]:
        book["posicoes"][BITSTAMP] = {"decisao": last, "quantidade": book["quantidade_btc"]}
    elif book["saida"]:
        book["operacoes_encerradas"].append({"decisao": last, "saida": book["saida"]})
    book["marcacoes_usd"] = {BITSTAMP: book.get("ultimo_fechamento_usd", last["entrada_usd"])}
    book["candles_por_mercado"] = {BITSTAMP: book["candles_verificados"]}
    book["criterios"]["posicoes"] = "Uma posição comprada por mercado, com caixa em USD compartilhado."
    book["versao"] = 2
    return book


def pending_decisions(book, decisions, markets, *, limit_policy=None, migration_count=None):
    published = [book["decisao_inicial"], *decisions]
    receipts = [row["decisao"] for row in book["decisoes_processadas"]]
    if limit_policy is not None:
        limits.validate_limit_policy(limit_policy)
        if book["versao"] != 3 or type(migration_count) is not int or not 0 <= migration_count < len(published):
            raise ValueError("LIMIT_MODE_INVALID")
        historic = 1 + migration_count
    else:
        if book["versao"] == 3 or migration_count is not None:
            raise ValueError("LIMIT_MODE_INVALID")
        historic = len(receipts)
    times = [validate_instruction_v2(item, markets) if i < historic else
             validate_instruction(item, markets, limit_policy=limit_policy) for i, item in enumerate(published)]
    if (not receipts or published[:len(receipts)] != receipts or times != sorted(times)
            or len({row["id"] for row in published}) != len(published)):
        raise ValueError("Histórico de decisões deve ser somente aditivo, cronológico e com IDs únicos.")
    return list(zip(times[len(receipts):], published[len(receipts):]))


def buy(book, decision, candle, fx=None, *, execution_v2=False, diagnostic=None, pre_debit=None):
    amount, rate = decision["alocado_usd"], decision["taxa_pct"] / 100
    market = decision["mercado"]
    fee = amount * rate
    v2 = "versao_execucao" in decision
    if v2:
        if execution_v2 is not True:
            raise ValueError("MARKET_V2_DISABLED")
        quote = market_quote(market)
        minute = timestamp(decision["entrada_utc"])
        if quote == "usd":
            fx = None
        if (not valid_execution_candle(candle, minute)
                or quote == "usdt" and not valid_execution_candle(fx, minute)):
            raise ValueError(DATA)
        reason, evaluation = evaluate_market_v2(decision, quote, candle.open, book["caixa_usd"] + exposure(book),
                                                volume=candle.volume, fx_open=fx.open if fx is not None else None)
        evaluation.update(inicio_candle_utc=utc_text(candle.start), confirmado_em_utc=utc_text(candle.end))
        if diagnostic is not None:
            diagnostic.update(evaluation)
        if reason is not None:
            return reason, None
        price, risk_usd = evaluation["preco_candidato_quote"], evaluation["risco_inicial_usd"]
        if not finite(amount + fee):
            raise ValueError(DATA)
    if any(set(SIGNAL_MARKETS.get(open_market, (open_market,))) & set(SIGNAL_MARKETS.get(market, (market,)))
           for open_market in book["posicoes"]):
        if v2 and diagnostic is not None:
            diagnostic["codigo_recusa"] = "MARKET_V2_DUPLICATE"
        return "Já existe posição aberta nesse mercado.", None
    if amount + fee > book["caixa_usd"]:
        if v2 and diagnostic is not None:
            diagnostic["codigo_recusa"] = "MARKET_V2_CASH"
        return "Caixa insuficiente para a alocação e a taxa.", None
    if not v2:
        levels = quote_levels(decision)
        price = levels["entrada_usd"] if candle is None else candle.open * (1 + decision.get("slippage_bps", 0) / 10000)
        stop, target = levels["stop_usd"], levels["alvo_inicial_usd"]
        if not stop < price < target:
            return "Preço de abertura fora do intervalo de risco da compra.", None
        if candle is not None and "limite_desvio_pct" in decision:
            if abs(price / levels["entrada_usd"] - 1) * 100 > decision["limite_desvio_pct"]:
                return "Desvio do preço de referência excede o limite aprovado.", None
        slip_stop = 1 - decision.get("slippage_bps", 0) / 10000 if candle is not None else 1
        risk_usd = amount * (1 - stop * slip_stop / price * (1 - rate)) + fee
        equity = book["caixa_usd"] + exposure(book)
        if "risco_max_pct" in decision and 100 * risk_usd / equity > decision["risco_max_pct"]:
            return "Risco até o stop excede o limite declarado.", None
    usd = price * (fx.open if fx is not None else 1)
    if v2 and (not finite(usd) or usd <= 0):
        raise ValueError(DATA)
    quantity = amount / usd
    if v2 and (not finite(quantity) or quantity <= 0):
        raise ValueError(DATA)
    if v2:
        if diagnostic is not None:
            diagnostic["quantidade_candidata_base"] = quantity
        if quantity > candle.volume and not isclose(quantity, candle.volume, rel_tol=1e-12, abs_tol=0):
            reason = "MARKET_V2_VOLUME_INSUFFICIENT"
            if diagnostic is not None:
                diagnostic["codigo_recusa"] = reason
            return reason, None
    if pre_debit is not None:
        reason, detail = pre_debit(decision, price, quantity, fx)
        if diagnostic is not None:
            diagnostic["risco_operacional"] = detail
            diagnostic["codigo_recusa"] = reason
        if reason is not None:
            return reason, None
    return None, commit_buy(book, decision, price, quantity, risk_usd, candle, fx)


def commit_buy(book, decision, price, quantity, risk_usd, candle, fx):
    amount, rate = decision["alocado_usd"], decision["taxa_pct"] / 100
    fee = amount * rate
    market = decision["mercado"]
    usd = price * (fx.open if fx is not None else 1)
    book["caixa_usd"] -= amount + fee
    book["taxas_usd"] += fee
    position = {"decisao": deepcopy(decision), "quantidade": quantity}
    if fx is not None:
        position["fx_usdt_usd"] = fx.open
    book["posicoes"][market] = position
    book["marcacoes_usd"][market] = usd
    fill = None
    if candle is not None:
        fill = {"mercado": market, "preco_usd": price, "abertura_usd": candle.open, "risco_ate_stop_usd": risk_usd,
                "inicio_candle_utc": utc_text(candle.start), "confirmado_em_utc": utc_text(candle.end)}
        position["entrada_simulada"] = quote_fill(fill, fx)
    return fill


def close_position(book, market, fill):
    position = book["posicoes"].pop(market)
    decision = position["decisao"]
    gross = fill["preco_usd"] * position["quantidade"]
    rate = decision["taxa_pct"] / 100
    fee = gross * rate
    realized = gross - fee - decision["alocado_usd"] * (1 + rate)
    book["taxas_usd"] += fee
    book["realizado_usd"] += realized
    book["caixa_usd"] += gross - fee
    operation = {"decisao": decision, "saida": fill, "realizado_usd": realized}
    if "entrada_simulada" in position:
        operation["entrada_simulada"] = position["entrada_simulada"]
    book["operacoes_encerradas"].append(operation)


def apply_decision(book, decision, reason=None, candle=None, fx=None, *, execution_v2=False, pre_debit=None):
    side, market = decision["lado"], decision["mercado"]
    fill = None
    diagnostic = None
    if reason is None and side == "COMPRA_SPOT":
        if "versao_execucao" in decision and execution_v2 is True:
            diagnostic = {}
        reason, fill = buy(book, decision, candle, fx, execution_v2=execution_v2, diagnostic=diagnostic, pre_debit=pre_debit)
    if reason is None and side == "VENDA_SPOT":
        if market not in book["posicoes"]:
            reason = "Sem posição comprada para encerrar."
        else:
            price = candle.open * (1 - decision.get("slippage_bps", 0) / 10000)
            fill = {"motivo": "VENDA DECLARADA", "preco_usd": price, "abertura_usd": candle.open,
                    "inicio_candle_utc": utc_text(candle.start), "confirmado_em_utc": utc_text(candle.end),
                    "decisao_id": decision["id"]}
            close_position(book, market, quote_fill(fill, fx))
    state = "RECUSADA" if reason else "REGISTRADA" if side in OBSERVATIONS else "APLICADA"
    receipt = {"decisao": deepcopy(decision), "estado": state, "motivo": reason}
    if fill is not None:
        receipt["execucao"] = fill
    if diagnostic:
        receipt["avaliacao_execucao"] = diagnostic
    book["decisoes_processadas"].append(receipt)


def process_minute(book, candles, intrabar=()):
    for market, candle in candles.items():
        if market == FX:
            continue
        fx = candles[FX] if market in USDT_MARKETS else None
        book["marcacoes_usd"][market] = candle.close * (fx.close if fx is not None else 1)
        book["candles_por_mercado"][market] = book["candles_por_mercado"].get(market, 0) + 1
        position = book["posicoes"].get(market)
        if position is None:
            continue
        if fx is not None:
            position["fx_usdt_usd"] = fx.close
        decision = position["decisao"]
        levels = quote_levels(decision)
        fill = exit_fill(levels, candle)
        if fill is not None and decision["id"] in intrabar:
            if fill["motivo"] == "STOP":
                fill["preco_usd"] = levels["stop_usd"]
            else:
                fill = None
        if fill is not None:
            if fill["motivo"] == "STOP" and "entrada_simulada" in position:
                fill["preco_usd"] *= 1 - position["decisao"].get("slippage_bps", 0) / 10000
            close_position(book, market, quote_fill(fill, fx))
    book["candles_verificados"] += 1
    equity = book["caixa_usd"] + exposure(book)
    peak = max(book["pico_patrimonio_usd"], equity)
    book["pico_patrimonio_usd"] = peak
    book["drawdown_max_pct"] = max(book["drawdown_max_pct"], 100 * (1 - equity / peak))


def exposure(book):
    return fsum(position["quantidade"] * book["marcacoes_usd"][market] for market, position in book["posicoes"].items())


def valuation(book, cursor, end, missing):
    exposure_usd = exposure(book)
    equity = book["caixa_usd"] + exposure_usd
    capital = book["capital_inicial_usd"]
    initial = book["decisao_inicial"]
    close = book["marcacoes_usd"][BITSTAMP]
    benchmark = capital / (1 + initial["taxa_pct"] / 100) / initial["entrada_usd"] * close
    btc = book["posicoes"].get(BITSTAMP)
    closed_btc = next((row for row in reversed(book["operacoes_encerradas"]) if row["decisao"]["mercado"] == BITSTAMP), None)
    for market, position in book["posicoes"].items():
        decision = position["decisao"]
        value = position["quantidade"] * book["marcacoes_usd"][market]
        stop_usd = quote_levels(decision)["stop_usd"] * position.get("fx_usdt_usd", 1)
        position.update(exposicao_usd=value,
                        resultado_nao_realizado_usd=value - decision["alocado_usd"] * (1 + decision["taxa_pct"] / 100),
                        risco_ate_stop_usd=position["quantidade"] * max(0, book["marcacoes_usd"][market] - stop_usd))
    book.update(referencia_utc=utc_text(cursor), ultimo_fechamento_usd=close, patrimonio_usd=equity,
                exposicao_usd=exposure_usd, resultado_nao_realizado_usd=equity - capital - book["realizado_usd"],
                retorno_pct=100 * (equity / capital - 1), buy_and_hold_usd=benchmark,
                buy_and_hold_pct=100 * (benchmark / capital - 1), excesso_vs_buy_and_hold_usd=equity - benchmark,
                estado_dados="ATUALIZADO" if cursor == end else "COBERTURA INCOMPLETA",
                candle_faltante_utc=utc_text(cursor) if cursor < end else None, mercados_com_lacuna=sorted(missing),
                quantidade_btc=btc["quantidade"] if btc else 0.0,
                decisao=(btc or closed_btc or {"decisao": initial})["decisao"],
                saida=closed_btc["saida"] if closed_btc and not btc else None)
    return book


def index_candles(series, v2_minutes, *, strict=False):
    indexed, checked = {}, {}
    for market, candles in series.items():
        indexed[market], checked[market] = {}, {}
        for bar in candles:
            start = bar.start
            if (strict or v2_minutes) and type(start) not in (int, float):
                continue
            if strict or start in v2_minutes:
                unique = start not in checked[market]
                checked[market][start] = bar if unique and valid_execution_candle(bar, start) else None
            elif bar.closed and bar.end == start + MINUTE:
                indexed[market][start] = bar
    return indexed, checked


def advance(saved, series, as_of, decisions, markets, *, execution_v2=False, temporal=None, temporal_result=None,
            limit_policy=None, migration_count=None, requested_end=None):
    v3 = limit_policy is not None
    if v3:
        from .paper_integrity import validate_checkpoint

        if temporal is None or saved.get("versao") != 3:
            raise ValueError("LIMIT_MODE_INVALID")
        account = {"capital_inicial_usd": saved["capital_inicial_usd"], "decisao": saved["decisao_inicial"]}
        validate_checkpoint(saved, account, decisions, markets, limit_policy=limit_policy, migration_count=migration_count)
    if temporal_result is not None and (type(temporal_result) is not dict or temporal_result):
        raise ValueError("TEMPORAL_RESULT_INVALID")
    if temporal is not None and (type(temporal_result) is not dict or execution_v2 is not True
                                 or type(saved.get("versao")) is not int or saved["versao"] != (3 if v3 else 2)):
        raise ValueError("TEMPORAL_MODE_INVALID")
    book = deepcopy(saved) if v3 else migrate_book(saved)
    cursor = timestamp(book["referencia_utc"])
    cutoff = floor_period(as_of, MINUTE)
    if cursor > cutoff:
        raise ValueError("A referência da coleta antecede o checkpoint da carteira.")
    if requested_end is not None and (type(requested_end) is not int or requested_end % MINUTE
                                      or not cursor <= requested_end <= cutoff):
        raise ValueError("REQUESTED_WINDOW_INVALID")
    end = cutoff if requested_end is None else requested_end
    pending = deque(pending_decisions(book, decisions, markets, limit_policy=limit_policy, migration_count=migration_count))
    if temporal is not None:
        from .paper_gate import validate_plan

        validate_plan(temporal, pending, limit_policy=limit_policy, migration_count=migration_count,
                      start_index=len(book["decisoes_processadas"])-1)
        if temporal["state"] == "BLOCKED":
            temporal_result.update(state="BLOQUEADO", reason=temporal["reason"], blocked_at_utc=utc_text(cursor), ids=[])
            return book
        if v3 and temporal["state"] == "DEGRADED" and limits.pending_orders(book):
            ids = [row["decisao"]["id"] for row in limits.pending_orders(book)]
            temporal_result.update(state="BLOQUEADO", reason="ORDER_PROOF_UNAVAILABLE", blocked_at_utc=utc_text(cursor), ids=ids)
            book.update(estado_dados="COBERTURA INCOMPLETA" if cursor < end else "ATUALIZADO",
                        candle_faltante_utc=None, mercados_com_lacuna=[])
            return book
        by_id = temporal["by_id"]
    v2_minutes = {minute for minute, decision in pending if "versao_execucao" in decision}
    if v2_minutes and execution_v2 is not True:
        raise ValueError("MARKET_V2_DISABLED")
    indexed, checked = index_candles(series, v2_minutes, strict=temporal is not None)
    missing = set()
    blocked_ids = []
    while cursor <= end:
        protected = temporal is not None or cursor in v2_minutes
        while pending and pending[0][0] <= cursor and (pending[0][0] < cursor
                                                      or not protected and not needs_open(pending[0][1])):
            entry, decision = pending.popleft()
            reason = "A decisão chegou após o fechamento já processado." if entry < cursor else None
            if v3 and limits.is_limit(decision):
                limits.reject_limit(book, decision, cursor, "LIMIT_LATE", late=True)
            else:
                apply_decision(book, decision, reason)
        if temporal is not None:
            for entry, decision in pending:
                if entry != cursor:
                    break
                if by_id[decision["id"]]["state"] == "PENDENTE":
                    blocked_ids.append(decision["id"])
            if blocked_ids:
                break
        if cursor == end:
            break
        required = {BITSTAMP, *book["posicoes"]}
        if v3:
            required.update(row["decisao"]["mercado"] for row in limits.pending_orders(book))
        for entry, decision in pending:
            if entry != cursor:
                break
            if (needs_open(decision) or v3 and limits.is_limit(decision)) and (temporal is None or by_id[decision["id"]]["state"] == "VALIDA"):
                required.add(decision["mercado"])
        if required.intersection(USDT_MARKETS):
            required.add(FX)
        lookup = checked if protected else indexed
        bars = {market: lookup.get(market, {}).get(cursor) for market in sorted(required)}
        missing = {market for market, bar in bars.items() if bar is None}
        if missing:
            break
        opened = {} if v3 else None
        while pending and pending[0][0] == cursor:
            _, decision = pending.popleft()
            market = decision["mercado"]
            refused = temporal is not None and by_id[decision["id"]]["state"] == "RECUSADA"
            reason = "INTEGRIDADE:" + by_id[decision["id"]]["reason"] if refused else None
            if v3 and limits.is_limit(decision):
                if reason:
                    limits.reject_limit(book, decision, cursor, reason)
                else:
                    limits.admit_limit(book, decision, cursor, bars, opened, limit_policy)
            elif v3 and limits.is_cancel(decision) and not refused:
                limits.cancel_limit(book, decision, cursor)
            elif refused:
                apply_decision(book, decision, reason=reason)
            else:
                apply_decision(book, decision, candle=bars[market] if needs_open(decision) else None,
                               fx=bars.get(FX) if market in USDT_MARKETS else None, execution_v2=execution_v2,
                               pre_debit=limits.market_limit_hook(book, bars, opened, limit_policy) if v3 else None)
                if v3:
                    last = book["decisoes_processadas"][-1]
                    if last["estado"] == "APLICADA" and decision["lado"] == "COMPRA_SPOT":
                        fill = last["execucao"]
                        opened[market] = (fill["preco_usd"], fill["risco_ate_stop_usd"])
                    elif last["estado"] == "APLICADA" and decision["lado"] == "VENDA_SPOT":
                        opened.pop(market, None)
                    limits.update_reservations(book)
        intrabar = limits.process_limit_orders(book, bars, cursor, opened, limit_policy) if v3 else ()
        process_minute(book, bars, intrabar)
        if v3:
            limits.invalidate_at_close(book, bars, cursor)
        cursor += MINUTE
        if v3:
            limits.expire_orders(book, cursor)
            limits.update_reservations(book)
    result = valuation(book, cursor, cutoff, missing)
    # The provider was only asked for [start, requested_end).  A completed
    # request window is not evidence that the first unrequested candle is
    # missing from the market.  Keep global coverage incomplete until cutoff.
    if requested_end is not None and cursor == end and end < cutoff and not blocked_ids:
        result["candle_faltante_utc"] = None
        result["mercados_com_lacuna"] = []
        if temporal_result is not None:
            temporal_result["cobertura"] = {"estado": "JANELA_LIMITADA",
                                           "proximo_nao_solicitado_utc": utc_text(end),
                                           "corte_utc": utc_text(cutoff)}
    if temporal is not None:
        if blocked_ids:
            result["candle_faltante_utc"] = None
            temporal_result.update(state="BLOQUEADO", reason=by_id[blocked_ids[0]]["reason"],
                                   blocked_at_utc=utc_text(cursor), ids=blocked_ids)
        else:
            temporal_result.update(state="DEGRADADO" if temporal["state"] == "DEGRADED" else "VERIFICADO",
                                   reason=temporal["reason"], blocked_at_utc=None, ids=[])
    return result
