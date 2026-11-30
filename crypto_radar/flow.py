from math import fsum

from .divergence import find_divergences
from .market import DAY, floor_period, utc_text
from .structure import price_pivots

WINDOWS = {"15m": ("5m", 3), "1h": ("5m", 12), "4h": ("5m", 48), "12h": ("5m", 144),
           "24h": ("15m", 96), "7d": ("1h", 168)}
METHOD = "2 × volume comprador agressor − volume total, em candles fechados do mesmo mercado"


def candle_delta(candle):
    if candle.volume_quote is None or candle.taker_buy_base is None or candle.taker_buy_quote is None:
        return None
    delta_base = 2 * candle.taker_buy_base - candle.volume
    delta_quote = 2 * candle.taker_buy_quote - candle.volume_quote
    return {"delta_base": delta_base, "delta_cotacao": delta_quote,
            "delta_normalizado": delta_base / candle.volume if candle.volume > 0 else None,
            "proporcao_compra_agressora": candle.taker_buy_base / candle.volume if candle.volume > 0 else None}


def sum_delta(candles, start, end):
    if not candles or candles[0].start != start or candles[-1].end != end or any(
        previous.end != current.start for previous, current in zip(candles, candles[1:])
    ):
        return {"estado": "DADOS INSUFICIENTES", "explicacao": "Janela contínua indisponível."}
    bars = [candle_delta(candle) for candle in candles]
    if any(delta is None for delta in bars):
        return {"estado": "DADOS INSUFICIENTES", "explicacao": "Volume agressor indisponível na janela."}
    base = fsum(bar["delta_base"] for bar in bars)
    quote = fsum(bar["delta_cotacao"] for bar in bars)
    total = fsum(candle.volume for candle in candles)
    return {"estado": "CONFIRMADO", "ancora_utc": utc_text(start), "fim_utc": utc_text(end),
            "cvd_base": base, "cvd_cotacao": quote,
            "delta_normalizado": base / total if total > 0 else None,
            "cvd_base_por_hora": base * 3600 / (end - start)}


def cumulative_series(closed):
    first = 0
    total = 0.0
    values = []
    for index, candle in enumerate(closed):
        delta = candle_delta(candle)
        if delta is None:
            first = index + 1
            total = 0.0
            values.append(None)
        else:
            total += delta["delta_base"]
            values.append(total)
    return closed[first:], values[first:]


def flow_report(market, source, product, series, settings, as_of):
    short = series.get("5m", [])
    dollar = "USDT"
    symbol = market.split(":", 1)[1]
    result = {"estado": "CONFIRMADO" if short and candle_delta(short[-1]) is not None else "DADOS INSUFICIENTES",
              "mercado": market, "produto": product, "fonte": source, "metodologia": METHOD,
              "unidade_base": symbol[:-len(dollar)], "unidade_cotacao": dollar, "referencia_utc": utc_text(as_of),
              "ultimo_delta_5m": None, "janelas": {}, "cvd_desde_00h_utc": None, "divergencias": {}}
    if short:
        delta = candle_delta(short[-1])
        if delta is not None:
            result["ultimo_delta_5m"] = dict(delta, inicio_utc=utc_text(short[-1].start), fim_utc=utc_text(short[-1].end))
        end = short[-1].end
        start = floor_period(end - 1, DAY)
        hourly = [bar for bar in series.get("1h", []) if start <= bar.start and bar.end <= end]
        limit = hourly[-1].end if hourly else start
        remaining = [bar for bar in short if limit <= bar.start and bar.end <= end]
        result["cvd_desde_00h_utc"] = sum_delta(hourly + remaining, start, end)
    for label, (period, count) in WINDOWS.items():
        bars = series.get(period, [])
        if len(bars) < count:
            result["janelas"][label] = {"estado": "DADOS INSUFICIENTES", "periodo_fonte": period,
                                        "explicacao": "Quantidade de fechamentos insuficiente para a janela."}
        else:
            window = bars[-count:]
            result["janelas"][label] = dict(sum_delta(window, window[0].start, window[-1].end), periodo_fonte=period)
    for period in ("5m", "15m", "1h", "4h"):
        closed, values = cumulative_series(series.get(period, []))
        pivots = list(price_pivots(closed, settings.lados_pivo))
        entry = find_divergences(closed, pivots, values, market, period, "cvd_base", settings.janela_pivos,
                                 settings.lados_pivo)
        result["divergencias"][period] = dict(entry, ancora_utc=utc_text(closed[0].start) if closed else None)
    return result
