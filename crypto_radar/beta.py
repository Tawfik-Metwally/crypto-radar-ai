from math import fsum, sqrt
from statistics import fmean, median, quantiles


def regression(asset, btc, hac=False):
    n = len(btc)
    out = {"amostra": n, "beta": None, "intercepto_pct": None, "r2": None, "erro_residual_pct": None,
           "variancia_btc": None, "beta_ic95_hac": None, "beta_winsorizado": None,
           "beta_sem_maior_movimento_btc": None, "dominio_btc_pct": None}
    if n < 4:
        return out
    my, mx = fmean(asset), fmean(btc)
    x = [value - mx for value in btc]
    sxx = fsum(value * value for value in x)
    if not sxx:
        return {**out, "variancia_btc": 0.0}
    slope = fsum(xi * (yi - my) for xi, yi in zip(x, asset)) / sxx
    intercept = my - slope * mx
    errors = [a - (intercept + slope * b) for a, b in zip(asset, btc)]
    rss = fsum(value * value for value in errors)
    total = fsum((value - my) ** 2 for value in asset)
    out.update(beta=slope, intercepto_pct=100 * intercept, r2=max(0, 1 - rss / total) if total else None,
               erro_residual_pct=100 * sqrt(rss / (n - 2)), variancia_btc=sxx / (n - 1),
               dominio_btc_pct=[100 * min(btc), 100 * max(btc)])
    if n >= 12:
        def winsor(values):
            lo, *_, hi = quantiles(values, n=20, method="inclusive")
            return [min(hi, max(lo, value)) for value in values]

        out["beta_winsorizado"] = slope_only(winsor(asset), winsor(btc))
        index = max(range(n), key=lambda i: abs(btc[i]))
        out["beta_sem_maior_movimento_btc"] = slope_only(asset[:index] + asset[index + 1:], btc[:index] + btc[index + 1:])
    if hac and n >= 30:
        lags = int(n ** 0.25)
        scores = [xi * error for xi, error in zip(x, errors)]
        variance = fsum(score * score for score in scores)
        for lag in range(1, lags + 1):
            variance += 2 * (1 - lag / (lags + 1)) * fsum(a * b for a, b in zip(scores, scores[lag:]))
        half = 1.96 * sqrt(max(0.0, variance)) / sxx
        out["beta_ic95_hac"] = [slope - half, slope + half]
    return out


def slope_only(asset, btc):
    mean_x, mean_y = fmean(btc), fmean(asset)
    deviations = [value - mean_x for value in btc]
    variance = fsum(value * value for value in deviations)
    return fsum(a * (b - mean_y) for a, b in zip(deviations, asset)) / variance if variance else None


def stability(windows, direction):
    estimates = {label: row[f"beta_{direction}"] for label in ("30d", "90d", "180d") if (row := windows[label])
                 .get(f"observacoes_{direction}", 0) >= 8 and row.get(f"beta_{direction}") is not None}
    result = {"janelas": estimates, "amostra_minima_por_janela": 8, "amplitude": None, "troca_sinal": None}
    if len(estimates) != 3:
        return {**result, "estado": "AMOSTRA INSUFICIENTE"}
    values = list(estimates.values())
    spread = max(values) - min(values)
    relative = spread / max(abs(median(values)), 0.25)
    change_sign = min(values) < 0 < max(values)
    state = "ALTAMENTE INSTÁVEL" if change_sign or relative >= 0.75 else "MODERADAMENTE INSTÁVEL" if relative >= 0.35 else "ESTÁVEL"
    return {**result, "estado": state, "amplitude": spread, "amplitude_relativa": relative, "troca_sinal": change_sign}
