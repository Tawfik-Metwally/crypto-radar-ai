"""Closed-candle technical measurements for the isolated F5 candidate."""

import json
from math import isfinite, sqrt
from statistics import mean
from types import SimpleNamespace

from .indicators import atr_wilder
from .market import Candle, MARKETS, PERIODS, period_boundary

_UNITS = (
    ("di_mais", "percentual"), ("di_menos", "percentual"), ("dx", "pontos"),
    ("adx", "pontos"), ("adx_delta3", "pontos"),
    ("bb_media", "preco"), ("bb_sigma", "preco"), ("bb_superior", "preco"),
    ("bb_inferior", "preco"), ("bb_largura_pct", "percentual"),
    ("bb_percent_b", "razao"), ("bb_percentil_largura", "percentil"),
    ("atr", "preco"), ("natr", "percentual"),
)


def _number(value):
    try:
        return type(value) in (int, float) and isfinite(value)
    except OverflowError:
        return False


def _valid(bar, step):
    if bar is None:
        return False
    if (type(bar.start) is not int or type(bar.end) is not int or
            type(bar.closed) is not bool or bar.start % step or bar.end != bar.start + step):
        return False
    prices = (bar.open, bar.high, bar.low, bar.close)
    return (all(_number(p) and p > 0 for p in prices)
            and bar.low <= min(bar.open, bar.close) <= max(bar.open, bar.close) <= bar.high
            and _number(bar.volume) and bar.volume >= 0)


def _normalized(bar):
    if isinstance(bar, Candle):
        return bar
    fields = ("start", "end", "open", "high", "low", "close", "volume", "closed")
    if isinstance(bar, dict) and all(key in bar for key in fields):
        return SimpleNamespace(**{key: bar[key] for key in fields})
    return None


def _dmi(bars):
    transitions = []
    for left, right in zip(bars, bars[1:]):
        up, down = right.high - left.high, left.low - right.low
        tr = max(right.high - right.low, abs(right.high - left.close), abs(right.low - left.close))
        transitions.append((tr, up if up > max(down, 0) else 0, down if down > max(up, 0) else 0))

    sums = [sum(column) for column in zip(*transitions[:14])]
    dx_seed, adx, results = [], None, []
    for index in range(14, len(bars)):
        if index > 14:
            sums = [value - value / 14 + obs for value, obs in zip(sums, transitions[index - 1])]
        if not all(map(_number, sums)):
            raise ArithmeticError
        tr, up, down = sums
        if not tr:
            dx_seed, adx = [], None
            results.append((None, None, None, None))
            continue
        plus, minus = 100 * (up / tr), 100 * (down / tr)
        dx = 100 * abs(plus - minus) / (plus + minus) if plus + minus else 0
        if adx is None:
            dx_seed.append(dx)
            if len(dx_seed) == 14:
                adx = mean(dx_seed)
        else:
            adx = (13 * adx + dx) / 14
        results.append((plus, minus, dx, adx))
    return results


def _bollinger(window):
    try:
        center = mean(window)
        sigma = sqrt(sum((close - center) ** 2 for close in window) / 20)
        upper, lower = center + 2 * sigma, center - 2 * sigma
        width = upper - lower
        value = (center, sigma, upper, lower, 100 * width / center,
                 (window[-1] - lower) / width if width else None)
        if any(not _number(item) for item in value if item is not None):
            raise ArithmeticError
        return value
    except (ArithmeticError, ValueError):
        return None


def technical_snapshot(candles, *, market, period, as_of, known_at, decision_cut):
    """Evaluate one normalized series using only its available closed prefix."""
    if (not isinstance(market, str) or market not in MARKETS or period not in ("4h", "1d")
            or type(as_of) is not int or type(decision_cut) is not int
            or known_at is not None and type(known_at) is not int
            or not isinstance(candles, (list, tuple)) or len(candles) > 500):
        raise ValueError("PARAMETROS_TECNICOS")
    out = {"versao": 1, "metodologia": "v1", "market": market, "period": period, "as_of": as_of,
           "known_at": known_at, "fim_fechado": None, "n_tail": None, "lacunas_internas": None,
           "campos": {}}

    def put(keys, values=None, reason="NA_AQUECIMENTO"):
        for key, val in zip(keys, values if values is not None else [None] * len(keys)):
            valid = _number(val)
            out["campos"][key] = {"estado": "CALCULADO" if valid else "NA",
                                  "motivo": None if valid else "NA_NUMERICO" if val is not None else reason,
                                  "unidade": dict(_UNITS)[key], "valor": val if valid else None}

    keys = tuple(k for k, _ in _UNITS)
    cutoff, step = period_boundary(as_of, period), PERIODS[period]
    candles = [_normalized(bar) for bar in candles]
    if as_of > decision_cut or known_at is None or known_at > decision_cut:
        put(keys, reason="NA_CAUSALIDADE")
    elif (not all(_valid(bar, step) for bar in candles)
          or any(a.end > b.start for a, b in zip(candles, candles[1:]))):
        put(keys, reason="NA_INVALIDO")
    else:
        prefix = [bar for bar in candles if bar.end <= cutoff]
        if any(not bar.closed for bar in prefix[:-1]):
            put(keys, reason="NA_INVALIDO")
        elif any(bar.closed and bar.end > known_at for bar in prefix):
            put(keys, reason="NA_CAUSALIDADE")
        else:
            closed = [bar for bar in prefix if bar.closed]
            gaps = [i for i in range(1, len(closed)) if closed[i-1].end != closed[i].start]
            tail = closed[gaps[-1]:] if gaps else closed
            out.update(fim_fechado=tail[-1].end if tail else None, n_tail=len(tail), lacunas_internas=len(gaps))
            if not tail or tail[-1].end != cutoff:
                put(keys, reason="NA_ATRASO" if tail else "NA_AUSENTE")
            else:
                put(keys)
                if len(tail) >= 100:
                    try:
                        dmi = _dmi(tail)
                        put(keys[:4], dmi[-1], "NA_TR_ZERO")
                        current, previous = dmi[-1][-1], dmi[-4][-1]
                        if len(tail) >= 103 and current is not None and previous is not None:
                            put(keys[4:5], (current - previous,))
                    except (ArithmeticError, ValueError):
                        put(keys[:5], reason="NA_NUMERICO")
                if len(tail) >= 20:
                    closes = [bar.close for bar in tail]
                    band = _bollinger(closes[-20:])
                    if band is None:
                        put(keys[5:12], reason="NA_NUMERICO")
                    else:
                        put(keys[5:11], band, "NA_SIGMA_ZERO")
                        if len(tail) >= 120:
                            prior = [_bollinger(closes[i-20:i]) for i in range(len(closes)-100, len(closes))]
                            if None in prior:
                                put(keys[11:12], reason="NA_NUMERICO")
                            else:
                                widths = [previous[4] for previous in prior]
                                now = band[4]
                                put(keys[11:12], (sum(w < now for w in widths) + .5 * sum(w == now for w in widths),))
                if len(tail) >= 14:
                    try:
                        atr = atr_wilder(tail, 14)[-1]
                        put(keys[12:], (atr, 100 * atr / tail[-1].close))
                    except (ArithmeticError, ValueError):
                        put(keys[12:], reason="NA_NUMERICO")
    if len(json.dumps(out, allow_nan=False, sort_keys=True, separators=(",", ":")).encode()) > 8 * 1024:
        raise ValueError("LIMITE_TECNICO")
    return out
