from statistics import mean


def ema(values, period):
    """EMA alinhada à série. Inicializa com SMA após o período de aquecimento."""
    if len(values) < period:
        return [None] * len(values)
    value = mean(values[:period])
    result = [None] * (period - 1) + [value]
    alpha = 2 / (period + 1)
    for observed in values[period:]:
        value += alpha * (observed - value)
        result.append(value)
    return result


def macd(closes):
    fast, slow = ema(closes, 12), ema(closes, 26)
    line = [None if long is None else short - long for short, long in zip(fast, slow)]
    valid = [value for value in line if value is not None]
    signal = [None] * (len(line) - len(valid)) + ema(valid, 9)
    histogram = [None if average is None else value - average for value, average in zip(line, signal)]
    return line, signal, histogram


def atr_wilder(closed, period=14):
    """ATR em unidades de preço, com SMA inicial e RMA de Wilder."""
    if len(closed) < period:
        return [None] * len(closed)
    ranges = [closed[0].high - closed[0].low]
    for previous, candle in zip(closed, closed[1:]):
        ranges.append(max(candle.high - candle.low, abs(candle.high - previous.close),
                          abs(candle.low - previous.close)))
    value = mean(ranges[:period])
    series = [None] * (period - 1) + [value]
    for observed in ranges[period:]:
        value = (value * (period - 1) + observed) / period
        series.append(value)
    return series
