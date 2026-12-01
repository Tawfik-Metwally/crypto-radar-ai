from itertools import groupby
from math import fsum, sqrt
from statistics import fmean, pstdev

from .analysis import relative_strength, rsi_wilder
from .beta import regression, stability
from .divergence import find_divergences
from .indicators import atr_wilder, ema, macd
from .market import BENCHMARK, Candle, utc_text
from .strength import windows_against
from .structure import price_pivots, swing_structure


ASSETS = {"BTC": BENCHMARK, "ETH": "BINANCE:ETHUSDT", "PENDLE": "BINANCE:PENDLEUSDT", "FET": "BINANCE:FETUSDT"}
PAIRS = (("ETH", "BTC"), ("PENDLE", "BTC"), ("FET", "BTC"), ("PENDLE", "ETH"), ("FET", "ETH"), ("FET", "PENDLE"))
HORIZONS = (7, 14, 30, 60, 90, 180)


def aligned(asset, base):
    length = min(len(asset), len(base))
    if not length or (asset[-1].start, asset[-1].end) != (base[-1].start, base[-1].end):
        return []
    return list(zip(asset[-length:], base[-length:]))


def ratio_period(asset, base, pair, period, settings):
    observations = aligned(asset, base)
    if not observations or any((a.start, a.end) != (b.start, b.end) for a, b in observations):
        return {"estado": "DADOS INSUFICIENTES", "motivo": "Séries contínuas com fechamentos sincronizados necessárias."}
    closes = [a.close / b.close for a, b in observations]
    # Cada amostra é uma razão de fechamentos. Não há máximas ou mínimas intrabar da razão.
    series = [Candle(a.start, a.end, ratio, ratio, ratio, ratio, 0.0, True)
              for (a, _), ratio in zip(observations, closes)]
    line, signal, histogram = macd(closes)
    pivots = list(price_pivots(series, settings.lados_pivo))
    rsi = rsi_wilder(closes) if len(closes) >= settings.minimo_rsi else [None] * len(closes)
    return {"estado": "ATUALIZADO", "amostra": len(closes), "fim_utc": utc_text(series[-1].end), "razao": closes[-1],
            "metodologia": "Razão dos fechamentos sincronizados. Extremos e ATR calculados só sobre essa série.",
            "rsi14": rsi[-1], "ema20": ema(closes, 20)[-1], "ema50": ema(closes, 50)[-1],
            "macd": {"linha": line[-1], "sinal": signal[-1], "histograma": histogram[-1]},
            "estrutura": swing_structure(series, pivots, atr_wilder(series), pair, period),
            "divergencias": find_divergences(series, pivots, rsi, pair, period, "rsi14", settings.janela_pivos, settings.lados_pivo)}


def covariation(x, y):
    if len(x) < 4:
        return None, None
    mx, my = fmean(x), fmean(y)
    u, v = [a - mx for a in x], [b - my for b in y]
    xx, yy = fsum(a * a for a in u), fsum(b * b for b in v)
    xy = fsum(a * b for a, b in zip(u, v))
    return (xy / yy if yy else None), (max(-1.0, min(1.0, xy / sqrt(xx * yy))) if xx and yy else None)


def tied_ranks(values):
    result = [0.0] * len(values)
    sorted_indices = sorted(range(len(values)), key=values.__getitem__)
    position = 1
    for _, members in groupby(sorted_indices, key=values.__getitem__):
        group = list(members)
        rank = (2 * position + len(group) - 1) / 2
        for index in group:
            result[index] = rank
        position += len(group)
    return result


def dependence(asset, base, days):
    pairs = aligned(asset, base)[-days-1:]
    if len(pairs) != days + 1 or any(a.end != b.end for a, b in pairs):
        return {"estado": "DADOS INSUFICIENTES", "observacoes": max(0, len(pairs)-1), "periodo_fonte": "1d"}
    x = [cur[0].close / prev[0].close - 1 for prev, cur in zip(pairs, pairs[1:])]
    y = [cur[1].close / prev[1].close - 1 for prev, cur in zip(pairs, pairs[1:])]
    up = [(a, b) for a, b in zip(x, y) if b > 0]
    down = [(a, b) for a, b in zip(x, y) if b < 0]
    beta, pearson = covariation(x, y)
    _, spearman = covariation(tied_ranks(x), tied_ranks(y))
    high = pairs[0][0].close
    drawdown = 0.0
    for a, _ in pairs:
        high = max(high, a.close)
        drawdown = min(drawdown, a.close / high - 1)
    regressions = {"completo": regression(x, y, hac=True),
                   "alta": regression(*map(list, zip(*up))) if up else regression([], []),
                   "queda": regression(*map(list, zip(*down))) if down else regression([], [])}
    return {"estado": "CALCULADO" if beta is not None else "INCONCLUSIVO", "observacoes": days,
            "periodo_fonte": "1d", "fim_utc": utc_text(pairs[-1][0].end), "beta": beta,
            "pearson": pearson, "spearman": spearman, "beta_alta": covariation(*zip(*up))[0] if len(up) >= 4 else None,
            "beta_queda": covariation(*zip(*down))[0] if len(down) >= 4 else None,
            "observacoes_alta": len(up), "observacoes_queda": len(down), "volatilidade_diaria_pct": 100 * pstdev(x),
            "tracking_error_diario_pct": 100 * pstdev([a-b for a, b in zip(x, y)]), "drawdown_maximo_pct": 100 * drawdown,
            "auditoria_beta": regressions}


def weekly_model(asset, base):
    pairs = aligned(asset, base)[-181:]
    if any(a.end != b.end for a, b in pairs):
        return regression([], [])
    observations = pairs[::-7][::-1]
    first = [a[0].close / b[0].close - 1 for b, a in zip(observations, observations[1:])]
    second = [a[1].close / b[1].close - 1 for b, a in zip(observations, observations[1:])]
    return regression(first, second) if len(first) >= 16 else {**regression([], []), "amostra": len(first)}


def analyze_rotation(series, settings, as_of):
    ratios = {}
    for left, right in PAIRS:
        label = f"{left}/{right}"
        first, second = series[ASSETS[left]], series[ASSETS[right]]
        ratios[label] = {"mercados": [ASSETS[left], ASSETS[right]], "janelas": windows_against(first, second),
                         "periodos": {p: ratio_period(first[p], second[p], label, p, settings) for p in ("4h", "1d", "1w")}}
    base = series[BENCHMARK]["1d"]
    relationships = {name: {f"{days}d": dependence(series[market]["1d"], base, days) for days in HORIZONS}
                     for name, market in ASSETS.items() if name != "BTC"}
    returns = {name: relative_strength(series[market]["1d"], base, 7) for name, market in ASSETS.items()}
    absolute = {name: 100 * (series[ASSETS[name]]["1d"][-1].close / series[ASSETS[name]]["1d"][-8].close - 1)
                for name, value in returns.items() if value is not None}
    if len(absolute) < len(ASSETS):
        regime = "DADOS INSUFICIENTES"
    elif all(value < 0 for value in absolute.values()):
        regime = "QUEDA GENERALIZADA NO UNIVERSO MONITORADO"
    elif all(value > 0 for value in absolute.values()):
        leader = max(absolute, key=absolute.get)
        regime = {"BTC": "BTC LIDERANDO A RECUPERAÇÃO", "ETH": "ETH LIDERANDO A RECUPERAÇÃO"}.get(leader,
                  "ALTCOINS LIDERANDO A RECUPERAÇÃO")
    elif absolute["BTC"] > 0 and absolute["BTC"] >= max(absolute.values()):
        regime = "BTC LIDERANDO O UNIVERSO MONITORADO"
    else:
        regime = "SEM DIREÇÃO COMUM"
    return {"versao_metodologia": "2.0", "referencia_utc": utc_text(as_of), "fonte": "Binance Spot",
            "estado": "ATUALIZADO" if len(absolute) == len(ASSETS) else "PARCIAL", "regime_precos_7d": regime,
            "retornos_absolutos_7d_pct": absolute, "pares_relativos": ratios, "beta_correlacao": relationships,
            "estabilidade_beta": {name: {"alta": stability(rows, "alta"), "queda": stability(rows, "queda")}
                                  for name, rows in relationships.items()},
            "regressao_7d_nao_sobreposta": {name: weekly_model(series[ASSETS[name]]["1d"], base) for name in relationships},
            "beta_rolling_30d": {name: [{"dias_atras": offset, **dependence(series[ASSETS[name]]["1d"][:-offset or None],
                                        base[:-offset or None], 30)} for offset in (21, 14, 7, 0)] for name in relationships},
            "dominancia": {"estado": "NÃO VERIFICADO", "dados": None,
                            "motivo": "O snapshot de provedor foi testado em pesquisa. Falta validar histórico e uso na saída operacional."},
            "limitacoes": ["Liderança por preço nos quatro ativos. Fluxos de capital e stablecoins exigem fonte própria.",
                           "Beta e correlação descritivos, baseados em retornos diários sincronizados."]}


def scenarios(swing, rotation, settings, reference):
    price = swing["ativos"]["BTC"]["niveis"]["referencia"]
    result = {"versao_metodologia": "2.0", "referencia_utc": reference, "btc_base_usd": price,
              "tipo": "Identidade de força relativa e regressão de janelas não sobrepostas de 7 dias",
              "limite": "Cenários matemáticos condicionais. A dispersão residual da regressão não é um intervalo de previsão.",
              "casos": []}
    if price is None:
        return {**result, "estado": "DADOS INSUFICIENTES"}
    changes = [*settings.swing_cenarios_pct, *(100 * (target / price - 1) for target in settings.swing_cenarios_preco_btc)]
    for movement in dict.fromkeys(changes):
        target = price * (1 + movement / 100)
        btc_path = swing["ativos"]["BTC"]["niveis"].get("caminho_alvos") or {}
        case = {"btc_pct": movement, "btc_preco_hipotetico_usd": target, "altcoins": {},
                "resistencias_btc_ate_alvo": [r for r in btc_path.get("resistencias_agrupadas", ()) if r["faixa"]["de"] < target]}
        for asset, row in rotation["regressao_7d_nao_sobreposta"].items():
            relative_cases = [{"relativo_btc_pct": rel, "altcoin_usd_pct": 100 * ((1 + movement / 100) * (1 + rel / 100) - 1)}
                              for rel in settings.swing_cenarios_relativos_pct]
            domain = row["dominio_btc_pct"]
            fit = None
            state = "DADOS INSUFICIENTES"
            if domain:
                state = "FORA DO DOMÍNIO OBSERVADO"
                if domain[0] <= movement <= domain[1]:
                    center = row["intercepto_pct"] + row["beta"] * movement
                    width = row["erro_residual_pct"]
                    if center - width > -100:
                        state = "SIMULAÇÃO CONDICIONAL 7D"
                        fit = {"central": center, "sensibilidade_inferior": center - width, "sensibilidade_superior": center + width}
            levels = swing["ativos"][asset]["niveis"]
            case["altcoins"][asset] = {"estado": state, "retornos_modelados_pct": fit, "beta": row["beta"],
                                       "amostra": row["amostra"], "identidade_forca_relativa": relative_cases,
                                       "ate_primeira_resistencia_pct": levels["espaco_ate_barreira_pct"]}
        result["casos"].append(case)
    return {**result, "estado": "SIMULAÇÃO"}
