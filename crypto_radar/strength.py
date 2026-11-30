from math import fsum, sqrt
from statistics import mean

from .analysis import relative_strength

HORIZONS = {"1h": ("1h", 1), "4h": ("1h", 4), "12h": ("1h", 12), "24h": ("1h", 24),
            "48h": ("1h", 48), "7d": ("1h", 168), "30d": ("1d", 30)}


def windows_against(asset, benchmark):
    windows = {}
    for label, (period, count) in HORIZONS.items():
        first, second = asset.get(period, []), benchmark.get(period, [])
        ratio = relative_strength(first, second, count)
        if ratio is None:
            windows[label] = {"estado": "DADOS INSUFICIENTES", "periodo_fonte": period}
            continue
        windows[label] = dict(ratio, estado="CONFIRMADO", periodo_fonte=period,
                              retorno_ativo_pct=100 * (first[-1].close / first[-1-count].close - 1),
                              retorno_referencia_pct=100 * (second[-1].close / second[-1-count].close - 1))
    return windows


def daily_relationship(asset, benchmark):
    pairs = (asset.get("1d", [])[-31:], benchmark.get("1d", [])[-31:])
    if any(len(bars) != 31 for bars in pairs) or any(a.end != b.end for a, b in zip(*pairs)):
        return {"estado": "DADOS INSUFICIENTES"}
    changes = [[b.close / a.close - 1 for a, b in zip(bars, bars[1:])] for bars in pairs]
    averages = [mean(returns) for returns in changes]
    x, y = [[value - center for value in returns] for returns, center in zip(changes, averages)]
    own_var = fsum(item * item for item in x)
    base_var = fsum(item * item for item in y)
    cov = fsum(a * b for a, b in zip(x, y))
    if own_var == 0 or base_var == 0:
        return {"estado": "INCONCLUSIVO", "explicacao": "Série diária sem variação suficiente."}
    return {"estado": "CONFIRMADO", "amostra": 30, "periodo_fonte": "1d",
            "correlacao": cov / sqrt(own_var * base_var), "beta": cov / base_var}
