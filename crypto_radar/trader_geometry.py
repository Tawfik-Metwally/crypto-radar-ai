"""Allowlisted, point-in-time extension of the selective FULL projection."""
from decimal import Decimal, InvalidOperation
from math import isfinite
import re

from . import paper_limit as limits, trader_view as view
from .market import BITSTAMP, BITSTAMP_MARKETS, BITSTAMP_OHLC, PERIODS, SPOT_KLINES, SPOT_MARKETS, period_boundary
from .paper_execution import market_quote
from .providers.portfolio_spot import FX, PREFERRED_MARKETS
from .strategic_context import canonical_bytes, epoch

PERIODS_OUT = ("4h", "1h", "15m", "30m")
ASSETS = dict(zip(PREFERRED_MARKETS, ("BTC", "ETH", "PENDLE", "FET")))
LEVELS = ("stop", "target", "extended")
BENCHMARK = ("buy_and_hold_usd", "buy_and_hold_pct", "excesso_vs_buy_and_hold_usd")
DECIMAL = re.compile(r"[0-9]+(?:\.[0-9]+)?(?:[eE]-?[0-9]{1,2})?")


def require(ok):
    view.require(ok, "FINANCE_GEOMETRY")


def num(x):
    return type(x) is int and abs(x) < 2**53 or type(x) is float and isfinite(x)


def positive(x):
    return num(x) and x > 0


def clock(s):
    try:
        return epoch(s)
    except (TypeError, ValueError, OverflowError):
        return -1


def fields(value):
    return value if type(value) is dict else {}


def price(value):
    return value if positive(value) else None


def tick(value):
    if type(value) is not str or len(value) > 40 or not DECIMAL.fullmatch(value):
        return False
    try:
        return 0 < Decimal(value) <= 10**12
    except InvalidOperation:
        return False


def pivot(node, kind, period, end):
    node = fields(node)
    start, confirmed = map(clock, (node.get("inicio_utc"), node.get("confirmado_em_utc")))
    if (node.get("tipo") == kind and price(node.get("preco")) is not None
            and 0 <= start <= confirmed - PERIODS[period] and confirmed <= end
            and period_boundary(start, period) == start and period_boundary(confirmed, period) == confirmed):
        return dict(value=node["preco"], start=start, confirmed=confirmed)
    return None


def closed_period(node, period, cut):
    node = fields(node)
    end = period_boundary(cut, period)
    bar = fields(node.get("ultimo_fechado"))
    if not (node.get("situacao") == "atualizado" and node.get("qualidade_dados") == "CONFIRMADO"
            and bar.get("situacao") == "fechado" and clock(bar.get("fim_exclusivo_utc")) == end
            and clock(bar.get("inicio_utc")) == end - PERIODS[period] and price(bar.get("fechamento")) is not None):
        return None
    structure = fields(fields(node.get("estrutura")).get("estrutura_pivos"))
    return dict(close=bar["fechamento"], end=end,
                support=pivot(structure.get("suporte"), "fundo", period, end),
                resistance=pivot(structure.get("resistencia"), "topo", period, end))


def recent_mark(instrument, cut):
    node = fields(instrument.get("operacional"))
    period = node.get("periodo_do_preco")
    if period not in ("5m", "15m", "1h"):
        return None
    slot = fields(fields(instrument.get("periodos")).get(period))
    bar, live = fields(slot.get("em_formacao")), fields(slot.get("intrabar"))
    start = period_boundary(cut, period)
    observed = clock(node.get("observacao"))
    if (bar.get("situacao") == "em formação" and clock(bar.get("inicio_utc")) == start
            and start <= observed <= cut < clock(bar.get("fim_exclusivo_utc")) == start + PERIODS[period]
            and cut - observed <= 300 and live.get("preliminar") is True
            and clock(live.get("observado_em_utc")) == observed and live.get("estado") == "PRELIMINAR"
            and price(node.get("preco_recente")) is not None
            and node["preco_recente"] == bar.get("fechamento") == live.get("preco_recente")):
        return dict(period=period, at=observed, value=node["preco_recente"])
    return None


def native_setup(report, market, hourly):
    if hourly is None:
        return None
    item = fields(fields(fields(report.get("swing_trade")).get("ativos")).get(ASSETS[market]))
    levels = fields(item.get("niveis"))
    if (item.get("mercado_tecnico") != market or clock(levels.get("fim_utc")) != hourly["end"]
            or levels.get("referencia") != hourly["close"]):
        return None
    stop = fields(levels.get("stop_operacional"))
    bottom = pivot(stop.get("pivo"), "fundo", "1h", hourly["end"])
    if bottom is None or not positive(stop.get("preco")) or not stop["preco"] < bottom["value"] < hourly["close"]:
        return None
    invalidation, obstacle = (fields(levels.get(k)) for k in ("invalidacao_estrutural", "barreira_tecnica"))
    # These are the engine's price references. No target is promoted to an order.
    def reference(row, kind, allowed):
        period = row.get("periodo")
        p = pivot(row, kind, period, hourly["end"]) if period in allowed else None
        return dict(p, period=period) if p else None

    invalidation = reference(invalidation, "fundo", ("4h", "1d"))
    obstacle = reference(obstacle, "topo", ("4h", "1d", "1w"))
    if invalidation and invalidation["value"] > stop["preco"]:
        invalidation = None
    if obstacle and obstacle["value"] <= hourly["close"]:
        obstacle = None
    return dict(stop=stop["preco"], stop_pivot=bottom, invalidation=invalidation, obstacle=obstacle)


def btc_levels(report, hourly):
    radar = fields(report.get("radar_btc"))
    row = fields(radar.get("niveis"))
    names = ("invalidacao_usd", "suporte_inferior_usd", "suporte_superior_usd", "resistencia_usd")
    values = [row.get(k) for k in names]
    if (hourly is None or radar.get("mercado") != BITSTAMP or row.get("estado") != "CONFIRMADO"
            or row.get("modo") not in ("fixo", "dinamico") or not all(map(positive, values))
            or not all(x < y for x, y in zip(values, values[1:]))):
        return None
    if row["modo"] == "fixo":
        return dict(zip(names, values), mode="fixo", available=None, top=None, bottom=None)
    available = clock(row.get("disponiveis_em_utc"))
    top, bottom = (pivot(row.get(key), kind, "1h", available) for key, kind in (("topo", "topo"), ("fundo", "fundo")))
    if available == hourly["end"] - PERIODS["1h"] and top and bottom and top["value"] == values[3] and bottom["value"] == values[1]:
        return dict(zip(names, values), mode="dinamico", available=available, top=top, bottom=bottom)
    return None


def verified_receipt(receipt):
    return (receipt["estado"] == "CONFIRMADO" and receipt["provas_estado"] == "OK"
            and receipt["temporal"]["state"] == "VERIFICADO")


def cursor(book):
    at = clock(book["referencia_utc"])
    require(view.clock(at) and at % 60 == 0)
    return at


def current_finance(book, receipt, cut):
    return (book["estado_dados"] == "ATUALIZADO" and cursor(book) == cut - cut % 60
            and verified_receipt(receipt))


def processed_mark(book, market, at, verified):
    counts = fields(book.get("candles_por_mercado"))
    return verified and at > 0 and type(counts.get(market)) is int and counts[market] > 0


def position(row, market, book, at, verified):
    d = row["decisao"]
    quote = market_quote(market).upper()
    suffix = "_" + quote.lower()
    stop, target, extended = (d.get(k + suffix) for k in ("stop", "alvo_inicial", "alvo_estendido"))
    fill = fields(row.get("entrada_simulada"))
    if fill:
        start, entry_at = (clock(fill.get(k)) for k in ("inicio_candle_utc", "confirmado_em_utc"))
        entry = fill.get("preco" + suffix)
        if not (fill.get("mercado") == market and 0 <= start == entry_at - 60 and entry_at <= at and positive(entry)):
            entry = entry_at = None
    else:
        entry, entry_at = d.get("entrada" + suffix), clock(d.get("entrada_utc"))
        if not (quote == "USD" and positive(entry) and 0 <= entry_at <= at):
            entry = entry_at = None
    mark = None
    if entry_at is not None and (entry_at < at or fill and entry_at == at) and processed_mark(book, market, at, verified):
        mark = price(book["marcacoes_usd"].get(market))
    fx = price(row.get("fx_usdt_usd")) if quote == "USDT" and mark is not None else None
    return dict(quote=quote, quantity=row["quantidade"], entry=entry, entry_at=entry_at,
                entry_source=("PAPER_V3_FILL" if fill else "PAPER_HISTORICAL_DECLARED") if entry is not None else None,
                stop=stop, target=target, extended=extended, fee_pct=d["taxa_pct"],
                slippage_bps=d.get("slippage_bps"), mark_usd=mark, mark_at=at if mark is not None else None,
                fx=dict(market=FX, value=fx, at=at) if fx is not None else None)


def own_book(book, receipt):
    at, verified = cursor(book), verified_receipt(receipt)
    positions = {market: position(row, market, book, at, verified) for market, row in book["posicoes"].items()}
    pending = {}
    rows = sorted(book["ordens_limite"].values(), key=lambda row: row["indice_adicional"])
    for i, row in enumerate(rows):
        if row["estado"] == "PENDENTE":
            d = row["decisao"]
            pending[str(i)] = dict(zip(("reference", "limit", "invalidation", *LEVELS), limits.prices(d)),
                                  quote=market_quote(d["mercado"]).upper(), amount_usd=d["alocado_usd"],
                                  risk_max_pct=d["risco_max_pct"], entry_at=clock(d["entrada_utc"]))
    benchmark = None
    initial = fields(book.get("decisao_inicial"))
    if (processed_mark(book, BITSTAMP, at, verified)
            and all(num(book.get(k)) for k in BENCHMARK) and book["buy_and_hold_usd"] > 0
            and positive(initial.get("entrada_usd")) and positive(book.get("ultimo_fechamento_usd"))
            and num(initial.get("taxa_pct")) and 0 <= initial["taxa_pct"] < 100
            and 0 <= clock(initial.get("entrada_utc")) < at):
        benchmark = {k: book[k] for k in BENCHMARK}
        benchmark.update(market=BITSTAMP, currency="USD", at=at, initial_at=clock(initial["entrada_utc"]),
                         initial_price=initial["entrada_usd"], fee_pct=initial["taxa_pct"],
                         close=book["ultimo_fechamento_usd"])
    return dict(positions=positions, pending=pending, benchmark=benchmark)


def hypothetical(book, market, reference, stop, target, costs, policy):
    """Indicative limit-entry economics at a named price in native quote."""
    if market not in PREFERRED_MARKETS or not all(map(positive, (reference, stop, target))) or not stop < reference < target:
        return None
    if limits.has_exposure(book, {"mercado": market}):
        return None
    fee = costs["fee_pct"]
    suffix = "_" + market_quote(market)
    decision = {"mercado": market, "taxa_pct": fee, "slippage_bps": costs["slippage_bps"],
                "risco_max_pct": policy["individual_max_pct"], "alocado_usd": 1,
                **{k + suffix: x for k, x in zip(("entrada", "stop", "alvo_inicial", "alvo_estendido"),
                                                (reference, stop, target, target))}}
    _, unit = limits.risk_gate(book, decision, reference, None, None, policy, at_fill=False)
    eq, risk = unit["patrimonio_base_usd"], unit["risco_inicial_usd"]
    if eq <= 0 or risk <= 0:
        return None
    headroom = eq * policy["aggregate_max_pct"] / 100 - unit["risco_aberto_usd"] - unit["risco_reservado_anterior_usd"]
    free = max(0, book["caixa_disponivel_usd"])
    rate = fee / 100
    individual = policy["individual_max_pct"] / 100
    aggregate = policy["aggregate_max_pct"] / 100
    amount = max(0, min(free / limits.reservation(decision), eq * individual / (risk + rate * individual),
                        headroom / (risk + rate * aggregate)))
    # Native post-cost gate is checked again against the hypothetical allocation.
    # Leave one cent of headroom to keep the indicated amount under the
    # native strict post-fee comparison even after binary rounding.
    amount = max(0, (amount * 100 // 1 - 1) / 100)
    decision["alocado_usd"] = amount
    gate, out = limits.risk_gate(book, decision, reference, None, None, policy, at_fill=True)
    return dict(reference=reference, stop=stop, target=target, net_pct=out["potencial_liquido_pct"],
                ceiling=out["teto_liquido_quote"], budget_usd=amount, gate=gate)


def project(report, book, a, evidence, from_s, policy):
    require(view.hex_ok(evidence, 40) and view.clock(from_s) and from_s <= a.cut)
    receipt = book["integridade_operacional"]
    current = current_finance(book, receipt, a.cut)
    settings = fields(report.get("configuracao"))
    fee, slip = (settings.get(k) for k in ("swing_taxa_lado_pct", "swing_slippage_lado_pct"))
    costs = None
    if num(fee) and 0 <= fee < 100 and num(slip) and 0 <= slip < 10:
        costs = dict(source="RADAR_SWING_SCENARIO", fee_pct=fee, slippage_bps=100 * slip)
    if policy is not None:
        limits.validate_limit_policy(policy)
        risk = book["risco_operacional"]
        require(policy["individual_max_pct"] == risk["limite_individual_pct"]
                and policy["aggregate_max_pct"] == risk["limite_agregado_pct"])
    out = {}
    for market in PREFERRED_MARKETS:
        row = report["mercados"][market]
        expected_price, expected_tick = (BITSTAMP_OHLC, BITSTAMP_MARKETS) if market == BITSTAMP else (SPOT_KLINES, SPOT_MARKETS)
        if row.get("produto") != "spot" or row.get("fonte_ohlcv") != expected_price:
            out[market] = None
            continue
        periods = {p: closed_period(fields(row.get("periodos")).get(p), p, a.cut) for p in PERIODS_OUT}
        hourly = periods["1h"]
        setup = native_setup(report, market, hourly)
        economics = None
        if current and setup and setup["obstacle"] and costs and policy:
            economics = hypothetical(book, market, hourly["close"], setup["stop"], setup["obstacle"]["value"], costs, policy)
        out[market] = dict(quote=market_quote(market).upper(), venue=view.MARKETS[market][0],
                           tick=row["tick_preco"] if row.get("fonte_tick_preco") == expected_tick and tick(row.get("tick_preco")) else None,
                           mark=recent_mark(row, a.cut), periods=periods, setup=setup,
                           btc_levels=btc_levels(report, hourly) if market == BITSTAMP else None, economics=economics)
    return dict(evidence=evidence, from_s=from_s, markets=out, costs=costs, policy=policy,
                **own_book(book, receipt))


def policy_digest(base, evidence, from_s):
    return view.digest(canonical_bytes(dict(base=base, version=3, evidence=evidence, from_s=from_s,
        purpose="TRADER_PESSOAL_NAO_COMERCIAL", retention="GIT_PRIVADO_HISTORICO",
        markets=list(PREFERRED_MARKETS), periods=list(PERIODS_OUT), reuse=False)))


def validate(doc, a, data):
    def exact(value, *keys):
        return type(value) is dict and value.keys() == set(keys)

    def time(value, cap=a.cut):
        return view.clock(value) and value <= cap

    def check_pivot(row, period, end):
        require(row is None or exact(row, "value", "start", "confirmed") and positive(row["value"])
                and time(row["confirmed"], end) and time(row["start"], row["confirmed"] - PERIODS[period])
                and period_boundary(row["start"], period) == row["start"]
                and period_boundary(row["confirmed"], period) == row["confirmed"])

    def check_reference(row, periods, end):
        if row is not None:
            require(exact(row, "value", "start", "confirmed", "period") and row["period"] in periods)
            check_pivot({k: row[k] for k in ("value", "start", "confirmed")}, row["period"], end)

    def costs(row):
        return num(row["fee_pct"]) and 0 <= row["fee_pct"] < 100 and num(row["slippage_bps"]) and 0 <= row["slippage_bps"] < 1000

    require(exact(doc, "evidence", "from_s", "markets", "positions", "pending", "benchmark", "costs", "policy")
            and view.hex_ok(doc["evidence"], 40) and time(doc["from_s"])
            and exact(doc["markets"], *PREFERRED_MARKETS) and exact(doc["positions"], *data["positions"])
            and exact(doc["pending"], *(str(i) for i, row in enumerate(data["orders"]) if row["estado"] == "PENDENTE")))
    cut = cursor(data["state"])
    verified = verified_receipt(data["receipt"])
    if doc["costs"] is not None:
        require(exact(doc["costs"], "source", "fee_pct", "slippage_bps")
                and doc["costs"]["source"] == "RADAR_SWING_SCENARIO" and costs(doc["costs"]))
    if doc["policy"] is not None:
        policy = doc["policy"]
        limits.validate_limit_policy(policy)
        require(policy["individual_max_pct"] == data["risk"]["limite_individual_pct"]
                and policy["aggregate_max_pct"] == data["risk"]["limite_agregado_pct"])
    for market, row in doc["markets"].items():
        if row is None:
            continue
        require(exact(row, "quote", "venue", "tick", "mark", "periods", "setup", "btc_levels", "economics")
                and row["quote"] == market_quote(market).upper() and row["venue"] == view.MARKETS[market][0]
                and (row["tick"] is None or tick(row["tick"])) and exact(row["periods"], *PERIODS_OUT))
        mark = row["mark"]
        if mark is not None:
            require(exact(mark, "period", "at", "value") and mark["period"] in ("5m", "15m", "1h")
                    and time(mark["at"]) and a.cut - mark["at"] <= 300 and positive(mark["value"])
                    and mark["at"] >= period_boundary(a.cut, mark["period"]))
        for period, bar in row["periods"].items():
            if bar is None:
                continue
            require(exact(bar, "close", "end", "support", "resistance") and positive(bar["close"])
                    and type(bar["end"]) is int and bar["end"] == period_boundary(a.cut, period))
            check_pivot(bar["support"], period, bar["end"])
            check_pivot(bar["resistance"], period, bar["end"])
        setup, btc, econ = (row[k] for k in ("setup", "btc_levels", "economics"))
        h = row["periods"]["1h"]
        if setup is not None:
            require(h is not None and exact(setup, "stop", "stop_pivot", "invalidation", "obstacle")
                    and positive(setup["stop"]) and setup["stop_pivot"] is not None)
            check_pivot(setup["stop_pivot"], "1h", h["end"])
            require(setup["stop"] < setup["stop_pivot"]["value"] < h["close"])
            check_reference(setup["invalidation"], ("4h", "1d"), h["end"])
            check_reference(setup["obstacle"], ("4h", "1d", "1w"), h["end"])
            require((setup["invalidation"] is None or setup["invalidation"]["value"] <= setup["stop"])
                    and (setup["obstacle"] is None or setup["obstacle"]["value"] > h["close"]))
        if btc is not None:
            names = ("invalidacao_usd", "suporte_inferior_usd", "suporte_superior_usd", "resistencia_usd")
            require(market == BITSTAMP and h is not None and exact(btc, *names, "mode", "available", "top", "bottom"))
            values = [btc[k] for k in names]
            require(all(map(positive, values)) and all(x < y for x, y in zip(values, values[1:])))
            if btc["mode"] == "fixo":
                require(btc["available"] is btc["top"] is btc["bottom"] is None)
            else:
                require(btc["mode"] == "dinamico" and btc["available"] == h["end"] - 3600
                        and btc["top"] is not None and btc["bottom"] is not None)
                check_pivot(btc["top"], "1h", btc["available"])
                check_pivot(btc["bottom"], "1h", btc["available"])
                require(btc["top"]["value"] == values[3] and btc["bottom"]["value"] == values[1])
        if econ is not None:
            require(current_finance(data["state"], data["receipt"], a.cut)
                    and h is not None and setup and setup["obstacle"] and doc["costs"] and doc["policy"]
                    and exact(econ, "reference", "stop", "target", "net_pct", "ceiling", "budget_usd", "gate")
                    and all(num(econ[k]) for k in econ if k != "gate")
                    and econ["reference"] == h["close"] and econ["stop"] == setup["stop"]
                    and econ["target"] == setup["obstacle"]["value"] and econ["ceiling"] > 0
                    and 0 <= econ["budget_usd"] <= max(0, data["state"]["caixa_disponivel_usd"])
                    and econ["gate"] in (None, "LIMIT_NET", "LIMIT_GLOBAL_INDIVIDUAL", "LIMIT_GLOBAL_AGGREGATE"))
    for market, row in doc["positions"].items():
        require(exact(row, "quote", "quantity", "entry", "entry_at", "entry_source", *LEVELS,
                      "fee_pct", "slippage_bps", "mark_usd", "mark_at", "fx")
                and row["quote"] == market_quote(market).upper() and positive(row["quantity"])
                and all(positive(row[k]) for k in LEVELS) and row["stop"] < row["target"] <= row["extended"]
                and costs(dict(row, slippage_bps=0 if row["slippage_bps"] is None else row["slippage_bps"])))
        require((row["entry"] is row["entry_at"] is row["entry_source"] is None)
                or positive(row["entry"]) and time(row["entry_at"], cut)
                and (row["entry_source"] == "PAPER_V3_FILL" or market == BITSTAMP
                     and row["entry_source"] == "PAPER_HISTORICAL_DECLARED"))
        require((row["mark_usd"] is row["mark_at"] is None) or verified and positive(row["mark_usd"])
                and row["mark_at"] == cut and row["entry_at"] is not None
                and (row["entry_at"] < cut or row["entry_source"] == "PAPER_V3_FILL" and row["entry_at"] == cut))
        fx = row["fx"]
        require(fx is None or row["quote"] == "USDT" and row["mark_at"] == cut
                and exact(fx, "market", "value", "at") and fx["market"] == FX and fx["at"] == cut and positive(fx["value"]))
    for i, row in doc["pending"].items():
        order = data["orders"][int(i)]
        require(exact(row, "reference", "limit", "invalidation", *LEVELS, "quote", "amount_usd", "risk_max_pct", "entry_at")
                and row["quote"] == market_quote(order["market"]).upper() and time(row["entry_at"], cut)
                and all(positive(row[k]) for k in ("reference", "limit", "invalidation", *LEVELS, "amount_usd", "risk_max_pct"))
                and row["stop"] <= row["invalidation"] < row["limit"] <= row["reference"] < row["target"] <= row["extended"]
                and row["risk_max_pct"] < 100)
    b = doc["benchmark"]
    require(b is None or verified and exact(b, *BENCHMARK, "market", "currency", "at", "initial_at", "initial_price", "fee_pct", "close")
            and b["market"] == BITSTAMP and b["currency"] == "USD" and b["at"] == cut and time(b["initial_at"], cut - 1)
            and all(num(b[k]) for k in BENCHMARK) and positive(b["buy_and_hold_usd"]) and positive(b["initial_price"])
            and positive(b["close"]) and num(b["fee_pct"]) and 0 <= b["fee_pct"] < 100)
