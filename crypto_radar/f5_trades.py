"""Exact volume profile and footprint over one synthetic aggTrade window."""

from decimal import Context, Decimal, ROUND_HALF_EVEN, localcontext
from fractions import Fraction
import json
from math import ceil
import re

_BASES = {f"BINANCE:{base}USDT": base for base in ("BTC", "ETH", "PENDLE", "FET")}
_TRADE_SOURCE = "BINANCE_SPOT_AGGTRADES"
_KLINE_SOURCE = "BINANCE_SPOT_KLINES"
_TICK_SOURCE = "BINANCE_SPOT_EXCHANGE_INFO"
_IDENTITY = ("market", "source", "product", "base", "quote")
_WINDOW = 900_000_000
_MAX_UTC = 253402300799999999
_MAX_ID = 2**63 - 1
_MAX_INPUT = 16 * 1024**2
_MAX_OUTPUT = 1024**2
_MAX_BINS = 2000
_DECIMAL = re.compile(r"(?:0|[1-9][0-9]{0,11})(?:\.[0-9]{1,12})?")
_QUOTE_DECIMAL = re.compile(r"(?:0|[1-9][0-9]{0,11})(?:\.[0-9]{1,24})?")
_OHLC = ("open", "high", "low", "close")
_VOLUMES = ("base_volume", "quote_volume", "buy_base", "buy_quote")
_SIDES = ("buy_base", "buy_quote", "sell_base", "sell_quote", "delta_base", "delta_quote", "delta_pct")


def _require(condition, code="ESQUEMA_INVALIDO"):
    if not condition:
        raise ValueError(code)


def _keys(obj, *keys):
    _require(type(obj) is dict and obj.keys() == set(keys))


def _integer(value, maximum=_MAX_UTC):
    _require(type(value) is int and 0 <= value <= maximum)
    return value


def _number(value, *, zero=False, quote=False):
    pattern = _QUOTE_DECIMAL if quote else _DECIMAL
    _require(type(value) is str and len(value) <= (37 if quote else 25) and pattern.fullmatch(value) is not None)
    result = Fraction(Decimal(value))
    _require(zero or result > 0)
    return result


def _render(value):
    if value is None:
        return None
    if not value:
        return "0"
    context = Context(prec=24, rounding=ROUND_HALF_EVEN, Emin=-999999, Emax=999999,
                      capitals=1, clamp=0, flags=[], traps=[])
    with localcontext(context):
        text = format(Decimal(value.numerator) / Decimal(value.denominator), "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def _check_size(obj, maximum):
    compact = json.dumps(obj, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    _require(len(compact.encode("utf-8")) <= maximum, "LIMITE_EXCEDIDO")


def _check_identity(obj, market, source):
    _keys(obj, *_IDENTITY)
    _require(all(type(obj[key]) is str for key in _IDENTITY))
    base = _BASES[market]
    _require(tuple(obj[key] for key in _IDENTITY) == (market, source, base + "USDT", base, "USDT"),
             "IDENTIDADE_DIVERGENTE")


def _read_candle(obj, market, *, reference=False):
    if obj is None:
        return None
    fields = ("start_us", "end_us", "known_at_us")
    price_fields = ("close",) if reference else _OHLC
    volume_fields = () if reference else _VOLUMES
    _keys(obj, "identity", *fields, "closed", *price_fields, *volume_fields)
    _check_identity(obj["identity"], market, _KLINE_SOURCE)
    clocks = {key: _integer(obj[key]) for key in fields}
    _require(type(obj["closed"]) is bool and clocks["start_us"] < clocks["end_us"])
    prices = {key: _number(obj[key]) for key in price_fields}
    result = {**clocks, "closed": obj["closed"], **prices}
    if reference:
        return result
    open_, high, low, close = (prices[key] for key in _OHLC)
    _require(low <= min(open_, close) <= max(open_, close) <= high)
    for key in _VOLUMES:
        value = obj[key]
        result[key] = (None if value is None and key != "base_volume"
                       else _number(value, zero=True, quote=key in ("quote_volume", "buy_quote")))
    for buy, total in (("buy_base", "base_volume"), ("buy_quote", "quote_volume")):
        _require(result[buy] is None or result[total] is None or result[buy] <= result[total])
    return result


def _read_tick(obj, market):
    if obj is None:
        return None
    fields = ("known_at_us", "valid_from_us", "valid_until_us")
    _keys(obj, "identity", *fields, "value")
    _check_identity(obj["identity"], market, _TICK_SOURCE)
    clocks = {key: _integer(obj[key]) for key in fields}
    _require(clocks["valid_from_us"] < clocks["valid_until_us"])
    return {**clocks, "value": _number(obj["value"])}


def _read_row(raw, scale):
    _require(type(raw) is list and len(raw) == 7)
    agg, price, quantity, first, last, stamp, maker = raw
    agg, first, last = (_integer(v, _MAX_ID) for v in (agg, first, last))
    _require(first <= last and (maker is None or type(maker) is bool))
    event = _integer(stamp, _MAX_UTC // scale) * scale
    return agg, _number(price), _number(quantity), first, last, event, maker


def _read_pages(pages, market):
    _require(type(pages) is list)
    _require(len(pages) <= 40, "LIMITE_EXCEDIDO")
    result = []
    rows_received = 0
    for page in pages:
        _keys(page, "identity", "time_unit", "known_at_us", "rows")
        _check_identity(page["identity"], market, _TRADE_SOURCE)
        unit, rows = page["time_unit"], page["rows"]
        _require(type(unit) is str and unit in ("us", "ms") and type(rows) is list)
        _require(len(rows) <= 1000, "LIMITE_EXCEDIDO")
        rows_received += len(rows)
        _require(rows_received <= 40_000, "LIMITE_EXCEDIDO")
        scale = 1000 if unit == "ms" else 1
        result.append((_integer(page["known_at_us"]), [_read_row(raw, scale) for raw in rows]))
    return result, rows_received


def _causal(pages, kline, end, market_cut, decision):
    if not end <= market_cut <= decision:
        return False
    previous_known = 0
    for known, rows in pages:
        if not previous_known <= known <= decision or any(row[5] > known for row in rows):
            return False
        previous_known = known
    return kline is None or (kline["closed"] and end <= kline["known_at_us"] <= decision)


def _covered_rows(pages, start, end):
    unique = []
    for _, rows in pages:
        if not rows:
            continue
        if any(b[0] != a[0] + 1 or b[5] < a[5] for a, b in zip(rows, rows[1:])):
            return None
        if unique:
            first, last = rows[0][0], rows[-1][0]
            low, high = unique[0][0], unique[-1][0]
            if not low <= first <= high + 1 or last <= high:
                return None
            overlap = high + 1 - first
            if rows[:overlap] != unique[len(unique) - overlap:]:
                return None
            rows = rows[overlap:]
            if rows[0][5] < unique[-1][5]:
                return None
        unique.extend(rows)
    if (len(unique) < 2 or unique[0][5] >= start or unique[-1][5] < end
            or any(not start <= row[5] < end for row in unique[1:-1])):
        return None
    return unique


def _totals(rows):
    base = quote = Fraction(0)
    for _, price, quantity, *_ in rows:
        base += quantity
        quote += price * quantity
    return base, quote


def _parity(kline, window, rows, totals):
    if kline is None or (kline["start_us"], kline["end_us"]) != window:
        return False
    if (kline["base_volume"], kline["quote_volume"]) != totals:
        return False
    if not rows:
        return True
    prices = [row[1] for row in rows]
    return (prices[0], max(prices), min(prices), prices[-1]) == tuple(kline[key] for key in _OHLC)


def _grade(reference, tick, start, end):
    if reference is None or tick is None:
        return None
    ref_end = reference["end_us"]
    if (not reference["closed"] or ref_end % _WINDOW or ref_end - reference["start_us"] != _WINDOW
            or not ref_end <= reference["known_at_us"] <= start
            or tick["known_at_us"] > start or tick["valid_from_us"] > start or tick["valid_until_us"] < end):
        return None
    close, step = reference["close"], tick["value"]
    width = ceil(close / (1000 * step)) * step
    return width, {"metodo": "REF_10BPS_TICK_CEIL", "reference_close": _render(close), "tick": _render(step),
                   "width": _render(width), "reference_end_us": ref_end,
                   "tick_valid_from_us": tick["valid_from_us"], "tick_valid_until_us": tick["valid_until_us"]}


def _side_metrics(base, quote, buy_base, buy_quote):
    if buy_base is None:
        return dict.fromkeys(_SIDES)
    sell_base, sell_quote = base - buy_base, quote - buy_quote
    delta_base, delta_quote = buy_base - sell_base, buy_quote - sell_quote
    values = (buy_base, buy_quote, sell_base, sell_quote, delta_base, delta_quote,
              100 * delta_base / base if base else None)
    return dict(zip(_SIDES, map(_render, values)))


def _profile(bases, total_base, total_quote, first, width):
    result = {"base_volume": _render(total_base), "quote_volume": _render(total_quote),
              "poc_index": None, "poc_low": None, "poc_high": None, "poc_center": None,
              "val": None, "vah": None, "va_base": "0", "va_pct": None}
    if not bases:
        return result
    poc = max(range(len(bases)), key=bases.__getitem__)
    low = high = poc
    area = bases[poc]
    while 10 * area < 7 * total_base:
        neighbors = [i for i in (low - 1, high + 1) if 0 <= i < len(bases)]
        chosen = max(neighbors, key=lambda i: (bases[i], -abs(i - poc), i))
        low, high = min(low, chosen), max(high, chosen)
        area += bases[chosen]
    index = first + poc
    result.update(poc_index=index, poc_low=_render(index * width), poc_high=_render((index + 1) * width),
                  poc_center=_render((index + Fraction(1, 2)) * width),
                  val=_render((first + low) * width), vah=_render((first + high + 1) * width),
                  va_base=_render(area), va_pct=_render(100 * area / total_base))
    return result


def _make_bins(rows, indexes, first, count, width, side_ok):
    base = [Fraction(0)] * count
    quote = base.copy()
    buys = base.copy() if side_ok else None
    buy_quotes = base.copy() if side_ok else None
    for row, index in zip(rows, indexes):
        offset = index - first
        amount = row[1] * row[2]
        base[offset] += row[2]
        quote[offset] += amount
        if side_ok and row[6] is False:
            buys[offset] += row[2]
            buy_quotes[offset] += amount
    bins = []
    for i, (vol, money) in enumerate(zip(base, quote)):
        index = first + i
        metrics = _side_metrics(vol, money, buys[i] if side_ok else None, buy_quotes[i] if side_ok else None)
        bins.append({"index": index, "low": _render(index * width), "high": _render((index + 1) * width),
                     "base_volume": _render(vol), "quote_volume": _render(money), **metrics})
    return base, bins


def _block(output, state):
    output.update(estado_vp=state, estado_footprint=state)
    return output


def trade_profile(payload, *, expected_market, start_us, end_us, market_cut_us, decision_cut_us):
    """Calculate VP and footprint after causal coverage and independent kline checks."""
    _keys(payload, "identity", "rights_use", "pages", "kline", "reference", "tick")
    _require(type(expected_market) is str and expected_market in _BASES, "IDENTIDADE_DIVERGENTE")
    _check_identity(payload["identity"], expected_market, _TRADE_SOURCE)
    _require(type(payload["rights_use"]) is bool)
    start, end, market_cut, decision = map(_integer, (start_us, end_us, market_cut_us, decision_cut_us))
    _require(end - start == _WINDOW and start % _WINDOW == 0)
    pages, rows_received = _read_pages(payload["pages"], expected_market)
    kline = _read_candle(payload["kline"], expected_market)
    reference = _read_candle(payload["reference"], expected_market, reference=True)
    tick = _read_tick(payload["tick"], expected_market)
    _check_size(payload, _MAX_INPUT)

    coverage = {"pages": len(pages), "rows_received": rows_received, "duplicates": None,
                "agg_count": None, "predecessor_id": None, "successor_id": None}
    time = {"start_us": start, "end_us": end, "market_cut_us": market_cut, "decision_cut_us": decision,
            "known_at_us": None, "posterior_ao_corte": None}
    output = {"versao": 1, "escopo": "L4_SINTETICO_OFFLINE", "autorizacao_operacional": False,
              "identidade": dict(payload["identity"]), "tempo": time, "cobertura": coverage,
              "estado_vp": None, "estado_footprint": None, "grade": None,
              "perfil": None, "footprint": None, "bins": None}
    if not payload["rights_use"]:
        return _block(output, "DIREITO_PENDENTE")
    if not _causal(pages, kline, end, market_cut, decision):
        return _block(output, "NA_CAUSALIDADE")
    unique = _covered_rows(pages, start, end)
    if unique is None:
        return _block(output, "NA_COBERTURA")
    rows = unique[1:-1]
    coverage.update(duplicates=rows_received - len(unique), agg_count=len(rows),
                    predecessor_id=unique[0][0], successor_id=unique[-1][0])
    totals = _totals(rows)
    if not _parity(kline, (start, end), rows, totals):
        return _block(output, "NA_PARIDADE_TOTAL")
    grade = _grade(reference, tick, start, end)
    if grade is None:
        return _block(output, "NA_GRADE")
    width, grade_meta = grade
    indexes = [row[1] // width for row in rows]
    first = min(indexes, default=0)
    count = max(indexes, default=-1) - first + 1
    if count > _MAX_BINS:
        return _block(output, "NA_GRADE_LIMITE")
    side_ok = False
    if all(row[6] is not None for row in rows):
        buys = _totals(row for row in rows if row[6] is False)
        side_ok = buys == (kline["buy_base"], kline["buy_quote"])
    volume_base, volume_quote = totals
    bases, bins = _make_bins(rows, indexes, first, count, width, side_ok)
    known = max(end, kline["known_at_us"], reference["known_at_us"], tick["known_at_us"],
                *(page_known for page_known, _ in pages))
    time.update(known_at_us=known, posterior_ao_corte=known > market_cut)
    state = "CALCULADO" if rows else "SEM_VOLUME_CONFIRMADO"
    output.update(estado_vp=state, estado_footprint=state if side_ok else "NA_PARIDADE_LADO",
                  grade=grade_meta, perfil=_profile(bases, volume_base, volume_quote, first, width),
                  footprint=_side_metrics(volume_base, volume_quote, *buys) if side_ok else None, bins=bins)
    _check_size(output, _MAX_OUTPUT)
    return output
