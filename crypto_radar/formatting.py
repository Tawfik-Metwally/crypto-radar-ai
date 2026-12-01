from decimal import Decimal, InvalidOperation
from math import floor, isfinite, log10


def decimal(value, digits=2):
    if value is None:
        return "—"
    return f"{value:,.{digits}f}".translate(str.maketrans(",.", ".,"))


def price_formatter(values, tick_size=None):
    prices = sorted({value for value in values if value is not None and value > 0 and isfinite(value)})
    decimals = max(2, 2 - floor(log10(prices[0]))) if prices else 2
    if tick_size is not None:
        try:
            tick = Decimal(str(tick_size))
            if tick.is_finite() and tick > 0:
                decimals = max(decimals, -tick.normalize().as_tuple().exponent)
        except (InvalidOperation, ValueError):
            pass
    decimals = min(decimals, 18)
    while decimals < 18 and len({round(value, decimals) for value in prices}) < len(prices):
        decimals += 1
    return lambda value: decimal(value, decimals)
