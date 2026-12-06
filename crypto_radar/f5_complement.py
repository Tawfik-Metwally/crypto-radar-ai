"""Complementary technical context over authenticated synthetic fixtures."""

from datetime import datetime, timedelta, timezone
from decimal import Context, Decimal, ROUND_HALF_EVEN, localcontext
from fractions import Fraction
from itertools import groupby
import json
from math import isfinite
import re

from .f5_trades import trade_profile
from .indicators import ema

_BINANCE = {f"BINANCE:{base}USDT": ("BINANCE_SPOT_KLINES", base + "USDT", base, "USDT")
            for base in ("BTC", "ETH", "PENDLE", "FET")}
_SPOT = {**_BINANCE, "BITSTAMP:BTCUSD": ("BITSTAMP_SPOT_OHLC", "BTC/USD", "BTC", "USD")}
_META = ("source", "product", "base", "quote")
_PERIODS = {"4h": (14400, 0), "1d": (86400, 0), "1w": (604800, -259200), "1M": None}
_MAX_CLOCK = 253402300799
_MIB = 1024**2
_EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)
_PRICE = re.compile(r"(?:0|[1-9][0-9]{0,11})(?:\.[0-9]{1,12})?")
_OHLC = ("open", "high", "low", "close")
_EMA_UNITS = {"ema200": None, "ema_distance_pct": "pct", "ema_slope_5_pct": "pct"}
_CHANNEL_UNITS = {"donchian_upper": None, "donchian_lower": None, "donchian_width": None,
                  "donchian_position": "ratio", "donchian_relation": "enum"}
_STREAK_UNITS = {"streak_down_count": "count", "streak_down_censored": "flag"}
_DRAW_UNITS = {"peak_close": None, "peak_close_end_s": "UTC_S", "peak_high": None, "peak_high_end_s": "UTC_S",
               "drawdown_close_pct": "pct", "drawdown_high_pct": "pct"}
_UNITS = {**_EMA_UNITS, **_CHANNEL_UNITS, **_STREAK_UNITS, **_DRAW_UNITS}
_SCOPE = {"versao": 1, "escopo": "L6_SINTETICO_OFFLINE", "autorizacao_operacional": False}


def _require(condition, code="ESQUEMA_INVALIDO"):
    if not condition:
        raise ValueError(code)


def _keys(obj, *keys):
    _require(type(obj) is dict and obj.keys() == set(keys))


def _clock(value, *, nullable=False):
    if nullable and value is None:
        return None
    _require(type(value) is int and 0 <= value <= _MAX_CLOCK)
    return value


def _price(value):
    _require(type(value) is str and len(value) <= 25 and _PRICE.fullmatch(value) is not None)
    parsed = Fraction(Decimal(value))
    _require(parsed > 0)
    return parsed


def _text(value):
    if value is None or type(value) is str:
        return value
    if not value:
        return "0"
    value = Fraction(value)
    context = Context(prec=24, rounding=ROUND_HALF_EVEN, Emin=-999999, Emax=999999,
                      capitals=1, clamp=0, flags=[], traps=[])
    with localcontext(context):
        text = format(Decimal(value.numerator) / Decimal(value.denominator), "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def _check_size(value, maximum):
    payload = json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8")
    _require(len(payload) <= maximum, "LIMITE_EXCEDIDO")


def _rights(value):
    _require(value is None or type(value) is bool)


def _month(timestamp):
    return (_EPOCH + timedelta(seconds=timestamp)).replace(day=1, hour=0, minute=0, second=0)


def _period_end(timestamp, period):
    if period == "1M":
        return (_month(timestamp) - _EPOCH).days * 86400
    seconds, anchor = _PERIODS[period]
    return anchor + (timestamp - anchor) // seconds * seconds


def _window(start, end, period):
    _require(start < end and start == _period_end(start, period))
    if period == "1M":
        # Construct month identifiers, not a potentially out-of-range next datetime.
        first, last = _month(start), _month(end)
        _require(_period_end(end, period) == end
                 and 12 * (last.year - first.year) + last.month - first.month == 1)
    else:
        _require(end - start == _PERIODS[period][0])


def _check_technical_identity(actual, expected):
    for value in (actual, expected):
        _keys(value, "market", *_META, "period")
        _require(all(type(item) is str for item in value.values()))
    market = expected["market"]
    _require(actual == expected and market in _SPOT
             and tuple(actual[key] for key in _META) == _SPOT[market], "IDENTIDADE_DIVERGENTE")
    _require(actual["period"] in _PERIODS)


def _candles(array, identity):
    _require(type(array) is list)
    _require(len(array) <= 250, "LIMITE_EXCEDIDO")
    result = []
    for item in array:
        _keys(item, "identity", "start_s", "end_s", "known_at_s", "closed", *_OHLC)
        _check_technical_identity(item["identity"], identity)
        start, end = (_clock(item[key]) for key in ("start_s", "end_s"))
        known = _clock(item["known_at_s"], nullable=True)
        _require(type(item["closed"]) is bool and (not result or start >= result[-1]["end_s"]))
        _window(start, end, identity["period"])
        values = {key: _price(item[key]) for key in _OHLC}
        _require(values["low"] <= min(values["open"], values["close"])
                 <= max(values["open"], values["close"]) <= values["high"])
        result.append({**values, "start_s": start, "end_s": end, "known_at_s": known, "closed": item["closed"]})
    return result


def _causal(candle, decision):
    known = candle["known_at_s"]
    return candle["closed"] and known is not None and candle["end_s"] <= known <= decision


def _tail(candles, expected, decision):
    prefix = [candle for candle in candles if candle["end_s"] <= expected]
    if not prefix or prefix[-1]["end_s"] != expected:
        return [], None, "NA_COBERTURA"
    if not _causal(prefix[-1], decision):
        return [], None, "NA_CAUSALIDADE"
    first = len(prefix) - 1
    stop = "INICIO_AMOSTRA"
    while first:
        prior = prefix[first - 1]
        if prior["end_s"] != prefix[first]["start_s"]:
            stop = "LACUNA"
            break
        if not _causal(prior, decision):
            stop = "NA_CAUSALIDADE"
            break
        first -= 1
    return prefix[first:], stop, None


def _field(unit, state, value=None, known=None):
    return dict(estado=state, valor=value, unidade=unit, known_at_s=known)


def _write(fields, values, known, *, numeric=False):
    for name, value in values.items():
        fields[name].update(estado="CALCULADO", valor=value if numeric else _text(value), known_at_s=known)


def _daily(fields, tail, known):
    if len(tail) < 200:
        return False
    closes = [float(item["close"]) for item in tail]
    averages = ema(closes, 200)
    value = averages[-1]
    if value <= 0 or not isfinite(value):
        for name in _EMA_UNITS:
            if name != "ema_slope_5_pct" or len(tail) >= 205:
                fields[name]["estado"] = "NA_DOMINIO"
        return False
    _write(fields, dict(ema200=value, ema_distance_pct=100 * (closes[-1] / value - 1)), known, numeric=True)
    if len(tail) >= 205:
        previous = averages[-6]
        if previous <= 0 or not isfinite(previous):
            fields["ema_slope_5_pct"]["estado"] = "NA_DOMINIO"
        else:
            _write(fields, {"ema_slope_5_pct": 100 * (value / previous - 1)}, known, numeric=True)
    return True


def _channel(fields, tail):
    if len(tail) < 21:
        return
    prior = tail[-21:-1]
    upper = max(item["high"] for item in prior)
    lower = min(item["low"] for item in prior)
    close = tail[-1]["close"]
    width = upper - lower
    prior_known = max(item["known_at_s"] for item in prior)
    known = max(prior_known, tail[-1]["known_at_s"])
    _write(fields, dict(donchian_upper=upper, donchian_lower=lower, donchian_width=width), prior_known)
    if close > upper:
        relation = "ACIMA"
    elif close < lower:
        relation = "ABAIXO"
    elif width == 0:
        relation = "LIMITE_UNICO"
    elif close == upper:
        relation = "LIMITE_SUPERIOR"
    elif close == lower:
        relation = "LIMITE_INFERIOR"
    else:
        relation = "DENTRO"
    _write(fields, {"donchian_relation": relation}, known)
    if width > 0:
        _write(fields, {"donchian_position": (close - lower) / width}, known)
    else:
        fields["donchian_position"]["estado"] = "NA_DOMINIO"


def _streak(fields, tail, known):
    if len(tail) < 2:
        return
    count = 0
    for i in range(len(tail) - 1, 0, -1):
        if tail[i]["close"] >= tail[i - 1]["close"]:
            break
        count += 1
    _write(fields, dict(streak_down_count=count, streak_down_censored=int(count == len(tail) - 1)), known)


def _drawdown(fields, tail, known):
    close, high = (max(tail, key=lambda item: item[key]) for key in ("close", "high"))
    last = tail[-1]["close"]
    _write(fields, dict(peak_close=close["close"], peak_close_end_s=close["end_s"],
                        peak_high=high["high"], peak_high_end_s=high["end_s"],
                        drawdown_close_pct=100 * (last / close["close"] - 1),
                        drawdown_high_pct=100 * (last / high["high"] - 1)), known)


def technical_context(packet, *, expected_identity, market_cut_s, decision_cut_s):
    """Compute eligible fields over the final contiguous closed candle sample."""
    _keys(packet, "identity", "rights_use", "candles")
    identity = packet["identity"]
    _check_technical_identity(identity, expected_identity)
    _rights(packet["rights_use"])
    market, decision = map(_clock, (market_cut_s, decision_cut_s))
    period = identity["period"]
    candles = _candles(packet["candles"], identity)
    _check_size(packet, _MIB)
    expected = _period_end(market, period)
    if packet["rights_use"] is not True:
        tail, stop, blocked = [], None, "DIREITO_PENDENTE"
    elif market > decision:
        tail, stop, blocked = [], None, "NA_CAUSALIDADE"
    else:
        tail, stop, blocked = _tail(candles, expected, decision)
    applicable = {
        "1d": {**_EMA_UNITS, **_DRAW_UNITS}, "4h": _CHANNEL_UNITS,
        "1w": {**_STREAK_UNITS, **_DRAW_UNITS}, "1M": {**_STREAK_UNITS, **_DRAW_UNITS},
    }[period]
    insufficient = blocked or ("NA_CAUSALIDADE" if stop == "NA_CAUSALIDADE" else "NA_COBERTURA")
    fields = {key: _field(unit or identity["quote"], insufficient if key in applicable else "NA_NAO_APLICAVEL")
              for key, unit in _UNITS.items()}
    result = {**_SCOPE, "identity": dict(identity), "market_cut_s": market, "decision_cut_s": decision,
              "expected_end_s": expected, "tail_count": len(tail), "tail_start_s": tail[0]["start_s"] if tail else None,
              "tail_end_s": tail[-1]["end_s"] if tail else None, "tail_stop": stop, "ema_maturidade": "NA",
              "campos": fields}
    if tail:
        known = max(item["known_at_s"] for item in tail)
        if period == "1d" and _daily(fields, tail, known):
            result["ema_maturidade"] = "SEED_FINITO_ESTABILIDADE_NAO_COMPROVADA"
        if period == "4h":
            _channel(fields, tail)
        elif period in ("1w", "1M"):
            _streak(fields, tail, known)
        if period != "4h":
            _drawdown(fields, tail, known)
    _check_size(result, 256 * 1024)
    return result


def _nodes(bins, width, close):
    if len(bins) < 7:
        return "NA_COBERTURA", None
    volumes = [Fraction(item["base_volume"]) for item in bins]
    smoothed = [(left + center + right) / 3
                for left, center, right in zip(volumes, volumes[1:], volumes[2:])]
    positive = sorted(value for value in smoothed if value > 0)
    if not positive or min(smoothed) == max(smoothed):
        return "NA_SEM_VARIACAO", None
    lower, upper = (positive[(p * len(positive) + 3) // 4 - 1] for p in (1, 3))
    first = bins[0]["index"]
    last = bins[-1]["index"]
    groups = {}
    for value, items in groupby(enumerate(smoothed, start=first+1), key=lambda item: item[1]):
        plateau = list(items)
        start, end = plateau[0][0], plateau[-1][0]
        if start < first + 3 or end > last - 3:
            continue
        left, right = smoothed[start-first-2], smoothed[end-first]
        if value >= upper and value > max(left, right):
            kind = "HVN"
        elif value <= lower and value < min(left, right):
            kind = "LVN"
        else:
            continue
        low, high = start * width, (end + 1) * width
        if close < low:
            relation, distance = "ACIMA", low - close
        elif close >= high:
            relation, distance = "ABAIXO", close - high
        else:
            relation, distance = "CONTEM", Fraction(0)
        node = dict(kind=kind, first_index=start, last_index=end, low=_text(low), high=_text(high),
                    smoothed_base=_text(value), relation=relation, distance_quote=_text(distance))
        groups.setdefault((kind, relation), []).append((distance, start, node))
    chosen = [node for (_, relation), group in groups.items()
              for _, _, node in sorted(group)[:1 if relation == "CONTEM" else 2]]
    return "CALCULADO", sorted(chosen, key=lambda node: (node["kind"], node["first_index"]))


def _ratio(numerator, denominator, total):
    if denominator is None:
        return "NA_COBERTURA", None, None
    if not denominator:
        return "NA_DOMINIO", None, None
    ratio = numerator / denominator
    return "CALCULADO", _text(ratio), ratio >= 3 and 100 * numerator >= total


def _diagonal(bins):
    total = sum(Fraction(item["base_volume"]) for item in bins)
    buy = [Fraction(item["buy_base"]) for item in bins]
    sell = [Fraction(item["sell_base"]) for item in bins]
    rows = []
    for i, item in enumerate(bins):
        b_state, b_ratio, b_flag = _ratio(buy[i], sell[i-1] if i else None, total)
        s_state, s_ratio, s_flag = _ratio(sell[i], buy[i+1] if i+1 < len(buy) else None, total)
        rows.append(dict(index=item["index"], buy_ratio=b_ratio, sell_ratio=s_ratio, buy_state=b_state,
                         sell_state=s_state, buy_imbalance=b_flag, sell_imbalance=s_flag))
    runs = []
    for side in ("BUY", "SELL"):
        for active, group in groupby(rows, key=lambda row: row[side.lower() + "_imbalance"] is True):
            if active:
                run = list(group)
                if len(run) >= 3:
                    runs.append(dict(side=side, first_index=run[0]["index"], last_index=run[-1]["index"], count=len(run)))
    return rows, runs


def profile_context(payload, *, expected_market, start_us, end_us, market_cut_us, decision_cut_us):
    """Use the authentic L4 bins once, preserving its causal and parity gates."""
    profile = trade_profile(payload, expected_market=expected_market, start_us=start_us, end_us=end_us,
                            market_cut_us=market_cut_us, decision_cut_us=decision_cut_us)
    nodes_state, diagonal_state = profile["estado_vp"], profile["estado_footprint"]
    nodes = diagonal = stacked = None
    if nodes_state == "CALCULADO":
        nodes_state, nodes = _nodes(profile["bins"], Fraction(profile["grade"]["width"]),
                                    Fraction(payload["kline"]["close"]))
    elif nodes_state == "SEM_VOLUME_CONFIRMADO":
        nodes = []
    if diagonal_state == "CALCULADO":
        diagonal, stacked = _diagonal(profile["bins"])
    elif diagonal_state == "SEM_VOLUME_CONFIRMADO":
        diagonal, stacked = [], []
    output = {**_SCOPE, "identidade": profile["identidade"], "tempo": profile["tempo"],
              "estado_nodes": nodes_state, "estado_diagonal": diagonal_state,
              "nodes": nodes, "diagonal": diagonal, "stacked": stacked}
    _check_size(output, _MIB)
    return output


def _basis_row(raw, market, metadata):
    _keys(raw, "market", *_META, "price_type", "start_s", "end_s", "known_at_s", "closed", "price")
    _require(all(type(raw[key]) is str for key in ("market", *_META)))
    _require(raw["market"] == market and tuple(raw[key] for key in _META) == metadata, "IDENTIDADE_DIVERGENTE")
    _require(type(raw["price_type"]) is str and raw["price_type"] in ("TRADE_CLOSE", "MARK", "INDEX")
             and type(raw["closed"]) is bool)
    start, end = map(_clock, (raw["start_s"], raw["end_s"]))
    _clock(raw["known_at_s"], nullable=True)
    _require(start % 3600 == 0 and end - start == 3600)
    return _price(raw["price"])


def basis_context(packet, *, expected_market, market_cut_s, decision_cut_s):
    """Compare aligned synthetic spot and linear perpetual trade closes."""
    _keys(packet, "rights_use", "spot", "perp")
    _require(type(expected_market) is str and expected_market in _BINANCE, "IDENTIDADE_DIVERGENTE")
    _rights(packet["rights_use"])
    market, decision = map(_clock, (market_cut_s, decision_cut_s))
    spot, perp = packet["spot"], packet["perp"]
    meta = _BINANCE[expected_market]
    spot_price = _basis_row(spot, expected_market, meta)
    perp_price = _basis_row(perp, "BINANCE_PERP:" + meta[1], ("BINANCE_LINEAR_PERP_KLINES", *meta[1:]))
    _check_size(packet, _MIB)
    result = {**_SCOPE, "market": expected_market, "market_cut_s": market, "decision_cut_s": decision,
              "estado": None, "end_s": None, "known_at_s": None, "basis_pct": None, "basis_bps": None}
    if packet["rights_use"] is not True:
        result["estado"] = "DIREITO_PENDENTE"
    elif market > decision or not (_causal(spot, decision) and _causal(perp, decision)):
        result["estado"] = "NA_CAUSALIDADE"
    elif not spot["end_s"] == perp["end_s"] == market // 3600 * 3600:
        result["estado"] = "NA_COBERTURA"
    elif any(row["price_type"] != "TRADE_CLOSE" for row in (spot, perp)):
        result["estado"] = "NA_INCOMPATIVEL"
    else:
        delta = perp_price / spot_price - 1
        result.update(estado="CALCULADO", end_s=spot["end_s"], known_at_s=max(spot["known_at_s"], perp["known_at_s"]),
                      basis_pct=_text(100 * delta), basis_bps=_text(10000 * delta))
    _check_size(result, 256 * 1024)
    return result
