"""Medidas de dependência e exposição sobre janelas diárias sincronizadas."""

from math import fsum, isclose, isfinite, sqrt
import re
from statistics import fmean

from . import beta
from .market import BITSTAMP, DAY, PERIODS, floor_period, period_boundary, utc_text
from .providers.portfolio_spot import PREFERRED_MARKETS
from .rotation import ASSETS


CALCULATED = "CALCULADO"
INVALID = "DADOS_INVALIDOS"
INSUFFICIENT = "DADOS_INSUFICIENTES"
STALE = "DADOS_ATRASADOS"
MARKETS = tuple(ASSETS.values())
BENCHMARK = ASSETS["BTC"]
VAR_FLOOR = 1e-12
LIMITATION = "Sensibilidade histórica Binance USDT com pesos USD; FX/resíduos/gaps não modelados; não é previsão ou perda máxima"


def finite(value):
    try:
        return type(value) in (int, float) and isfinite(value)
    except OverflowError:
        return False


def valid_bar(bar, step):
    return (type(bar.start) is int and type(bar.end) is int and bar.closed is True
            and bar.start % step == 0 and bar.end == bar.start + step
            and all(finite(value) and value > 0 for value in (bar.open, bar.high, bar.low, bar.close))
            and bar.low <= min(bar.open, bar.close) <= max(bar.open, bar.close) <= bar.high)


def exact_window(bars, period, as_of, count):
    if period not in ("1h", "4h", "1d") or type(count) is not int or count <= 0 or not finite(as_of):
        return INVALID, "Período, corte ou tamanho de janela inválido.", []
    step, end = PERIODS[period], period_boundary(as_of, period)
    start = end - count * step
    window = []
    for bar in () if bars is None else bars:
        if type(bar.start) is not int or type(bar.end) is not int:
            return INVALID, "Timestamp do candle inválido.", []
        if bar.start >= end or bar.start < start and bar.end <= start:
            continue
        if (bar.start < start or bar.end > end or not valid_bar(bar, step)
                or window and bar.start <= window[-1].start):
            return INVALID, "Candle inválido, fora de ordem, duplicado ou sobreposto.", []
        window.append(bar)
    if not window:
        return INSUFFICIENT, "Nenhum candle na janela.", []
    if window[-1].end != end:
        return STALE, "Último candle fechado ausente.", []
    if len(window) != count:
        return INSUFFICIENT, "Candles ausentes no início ou no interior da janela.", []
    return CALCULATED, None, window


def on_failure(windows):
    for state in (INVALID, STALE, INSUFFICIENT):
        if any(item[0] == state for item in windows.values()):
            return state, {market: reason for market, (status, reason, _) in windows.items() if status != CALCULATED}
    return CALCULATED, None


def close_returns(bars):
    out = [right.close / left.close - 1 for left, right in zip(bars, bars[1:])]
    if not all(finite(value) for value in out):
        raise ValueError("Retornos não finitos.")
    return out


def centered(values):
    mean = fmean(values)
    return [value - mean for value in values]


def covariance(left, right):
    value = fsum(a * b for a, b in zip(left, right)) / (len(left) - 1)
    if not finite(value):
        raise ValueError("Covariância não finita.")
    return value


def daily_residual(asset, basis, market, as_of):
    end = period_boundary(as_of, "1d")
    split = utc_text(end - 7 * DAY)
    out = {"estado": INSUFFICIENT, "motivo": None, "mercado": market, "benchmark": BENCHMARK, "periodo": "1d",
           "fim_utc": utc_text(end), "treino_inicio_utc": utc_text(end - 97 * DAY), "treino_fim_utc": split,
           "avaliacao_inicio_utc": split, "avaliacao_fim_utc": utc_text(end), "n_treino": 90, "n_avaliacao": 7,
           "regressao": None, "hac_lags": 3, "retorno_ativo_7d_pct": None, "retorno_btc_7d_pct": None,
           "relativa_7d_pct": None, "residual_7d_pp": None, "extrapolacao": None, "elegivel_r1": False}
    if market not in MARKETS[1:]:
        return {**out, "estado": INVALID, "motivo": "Mercado fora do universo de residuais."}
    windows = {market: exact_window(asset, "1d", as_of, 98), BENCHMARK: exact_window(basis, "1d", as_of, 98)}
    state, reasons = on_failure(windows)
    if state != CALCULATED:
        return {**out, "estado": state, "motivo": reasons}
    bars, btc_bars = windows[market][2], windows[BENCHMARK][2]
    try:
        y, x = close_returns(bars), close_returns(btc_bars)
        y_train, x_train = y[:90], x[:90]
        deviations = centered(x_train)
        if covariance(deviations, deviations) <= VAR_FLOOR:
            return {**out, "estado": "INCONCLUSIVO", "motivo": "Variância do BTC no treino insuficiente."}
        regression = beta.regression(y_train, x_train, hac=True)
        slope, intercept = regression.get("beta"), regression.get("intercepto_pct")
        if not finite(slope) or not finite(intercept):
            return {**out, "estado": "INCONCLUSIVO", "motivo": "Beta ou intercepto inválido."}
        diagnostics = (item for field in regression.values() for item in (field if isinstance(field, list) else [field]))
        if not all(value is None or finite(value) for value in diagnostics):
            raise ValueError("Diagnóstico da regressão não finito.")
        alpha = intercept / 100
        residual = 100 * fsum(yi - alpha - slope * xi for yi, xi in zip(y[90:], x[90:]))
        asset_ratio, btc_ratio = bars[97].close / bars[90].close, btc_bars[97].close / btc_bars[90].close
        asset_return, btc_return, rs = (100 * (value - 1) for value in (asset_ratio, btc_ratio, asset_ratio / btc_ratio))
        if not all(finite(value) for value in (residual, asset_return, btc_return, rs)):
            raise ValueError("Medidas não finitas.")
    except (ArithmeticError, ValueError):
        return {**out, "estado": INVALID, "motivo": "Dados excedem o intervalo numérico do cálculo."}
    lower, upper = min(x_train) - VAR_FLOOR, max(x_train) + VAR_FLOOR
    outside = any(not lower <= value <= upper for value in x[90:])
    return {**out, "estado": "EXTRAPOLACAO" if outside else CALCULATED,
            "motivo": "Retorno do BTC fora do domínio do treino." if outside else None, "regressao": regression,
            "retorno_ativo_7d_pct": asset_return, "retorno_btc_7d_pct": btc_return,
            "relativa_7d_pct": rs, "residual_7d_pp": residual, "extrapolacao": outside, "elegivel_r1": not outside}


def common_matrix(series, as_of, days):
    end = period_boundary(as_of, "1d")
    out = {"estado": INVALID, "motivo": "Janela da matriz inválida.", "mercados": list(MARKETS), "n": None,
           "periodo": "1d", "inicio_utc": None, "fim_utc": utc_text(end), "covariancia_diaria": None,
           "pearson": None, "beta_btc": None}
    if type(days) is not int or days not in (30, 90):
        return out
    out.update(n=days, inicio_utc=utc_text(end - days * DAY))
    windows = {market: exact_window(series.get(market, {}).get("1d"), "1d", as_of, days + 1) for market in MARKETS}
    state, reasons = on_failure(windows)
    if state != CALCULATED:
        return {**out, "estado": state, "motivo": reasons}
    try:
        returns = [centered(close_returns(windows[market][2])) for market in MARKETS]
        size = len(MARKETS)
        cov = [[0.0] * size for _ in MARKETS]
        for i, left in enumerate(returns):
            for j, right in enumerate(returns[:i + 1]):
                cov[i][j] = cov[j][i] = covariance(left, right)
        deviation = [sqrt(cov[i][i]) if cov[i][i] > VAR_FLOOR else None for i in range(size)]
        pearson = [[None if left is None or right is None else
                    1.0 if i == j else max(-1.0, min(1.0, cov[i][j] / left / right))
                    for j, right in enumerate(deviation)] for i, left in enumerate(deviation)]
        betas = [row[0] / cov[0][0] if deviation[0] is not None else None for row in cov]
        if not all(value is None or finite(value) for value in betas):
            raise ValueError("Betas não finitos.")
    except (ArithmeticError, ValueError):
        return {**out, "motivo": "Dados excedem o intervalo numérico do cálculo."}
    partial = None in deviation
    return {**out, "estado": "PARCIAL" if partial else CALCULATED,
            "motivo": "Variância insuficiente para parte das correlações." if partial else None,
            "covariancia_diaria": cov, "pearson": pearson, "beta_btc": betas}


def analyze_extra(series, as_of):
    basis = series.get(BENCHMARK, {}).get("1d")
    return {"versao_metodologia": "p04_dependence_v1",
            "residuais": {asset: daily_residual(series.get(market, {}).get("1d"), basis, market, as_of)
                          for asset, market in ASSETS.items() if asset != "BTC"},
            "matrizes": {f"{days}d": common_matrix(series, as_of, days) for days in (30, 90)}}


def portfolio_weights(book):
    cash, equity, reported = (book.get(key) for key in ("caixa_usd", "patrimonio_usd", "exposicao_usd"))
    if not all(finite(value) for value in (cash, equity, reported)) or equity <= 0 or min(cash, reported) < 0:
        raise ValueError("Totais da carteira inválidos.")
    positions, marks = book.get("posicoes"), book.get("marcacoes_usd")
    if not isinstance(positions, dict) or not isinstance(marks, dict):
        raise ValueError("Posições ou marcas inválidas.")
    invested = {}
    for market, position in positions.items():
        quantity, mark = position.get("quantidade"), marks.get(market)
        if not finite(quantity) or not finite(mark) or min(quantity, mark) <= 0:
            raise ValueError("Quantidade ou marca inválida.")
        invested[BENCHMARK if market == BITSTAMP else market] = quantity * mark
    total = fsum(invested.values())
    if not (isclose(total, reported, rel_tol=1e-10, abs_tol=1e-6)
            and isclose(equity, cash + total, rel_tol=1e-10, abs_tol=1e-6)):
        raise ValueError("Caixa, exposição e patrimônio inconsistentes.")
    weights, cash_weight = [invested.get(market, 0) / equity for market in MARKETS], cash / equity
    if not all(0 <= weight <= 1 for weight in [cash_weight, *weights]):
        raise ValueError("Peso de caixa ou posição fora do intervalo.")
    return weights, cash_weight


def validate_matrix(matrix, end):
    cov, betas = matrix.get("covariancia_diaria"), matrix.get("beta_btc")
    size = len(MARKETS)
    if (matrix.get("estado") not in (CALCULATED, "PARCIAL") or matrix.get("mercados") != list(MARKETS)
            or matrix.get("periodo") != "1d" or matrix.get("fim_utc") != end
            or type(matrix.get("n")) is not int or matrix["n"] not in (30, 90)
            or type(cov) is not list or len(cov) != size or type(betas) is not list or len(betas) != size
            or not all(value is None or finite(value) for value in betas)
            or not all(type(row) is list and len(row) == size and all(finite(value) for value in row) for row in cov)
            or not all(cov[i][i] >= 0 and all(cov[i][j] == cov[j][i] for j in range(i)) for i in range(size))):
        raise ValueError("Estrutura, datas ou covariância da matriz inválidas.")
    return cov, betas


def paper_confirmed(paper, as_of):
    if (type(paper) is not dict or type(paper.get("versao")) is not int or paper["versao"] not in (2, 3)
            or paper.get("estado_dados") != "ATUALIZADO" or paper.get("referencia_utc") != utc_text(floor_period(as_of, 60))
            or type(paper.get("mercados_com_lacuna")) is not list or paper["mercados_com_lacuna"]):
        return False
    integrity = paper.get("integridade_operacional")
    if type(integrity) is not dict:
        return False
    temporal, commit = integrity.get("temporal"), integrity.get("commit")
    return (integrity.get("estado") == "CONFIRMADO" and integrity.get("provas_estado") == "OK"
            and type(commit) is str and re.fullmatch(r"[0-9a-f]{40}", commit) is not None
            and type(temporal) is dict and temporal.get("state") == "VERIFICADO")


def portfolio_diagnostic(matrix, book, *, validated, as_of):
    out = {"estado": INSUFFICIENT, "motivo": "Checkpoint oficial atualizado necessário.", "dias": None,
           "fim_modelo_utc": None, "referencia_carteira_utc": None, "pesos_por_mercado": None, "peso_caixa": None,
           "beta_carteira": None, "volatilidade_diaria_pct": None, "proxy_btc_usd": None, "limitacao": LIMITATION}
    reference = utc_text(floor_period(as_of, 60))
    if (validated is not True or not isinstance(book, dict) or type(book.get("versao")) is not int
            or book["versao"] not in (2, 3) or book.get("estado_dados") != "ATUALIZADO" or book.get("referencia_utc") != reference):
        return out
    out["referencia_carteira_utc"] = reference
    if book["versao"] == 3:
        total, free, reserved = (book.get(key) for key in ("caixa_usd", "caixa_disponivel_usd", "caixa_reservado_usd"))
        def matches(left, right):
            return isclose(left, right, rel_tol=1e-10, abs_tol=1e-6)

        if (not all(finite(value) and value >= 0 for value in (total, free, reserved))
                or not matches(free + reserved, total)
                or any(value > total and not matches(value, total) for value in (free, reserved))):
            return {**out, "estado": INVALID, "motivo": "Reserva ou caixa disponível inválido."}
    positions = book.get("posicoes")
    if isinstance(positions, dict) and any(market not in PREFERRED_MARKETS for market in positions):
        return {**out, "motivo": "Mercado da carteira fora do universo preferencial."}
    try:
        weights, cash = portfolio_weights(book)
    except (AttributeError, ArithmeticError, ValueError):
        return {**out, "estado": INVALID, "motivo": "Posições, caixa ou exposição inválidos."}
    out.update(pesos_por_mercado=dict(zip(MARKETS, weights)), peso_caixa=cash, proxy_btc_usd=BITSTAMP in positions)
    if book["versao"] == 3:
        equity = book["patrimonio_usd"]
        out.update(peso_caixa_disponivel=free / equity, peso_caixa_reservado=reserved / equity,
                   limitacao=LIMITATION + "; reserva não é exposição e não substitui risco_operacional")
    if not positions:
        return {**out, "estado": CALCULATED, "motivo": None, "beta_carteira": 0, "volatilidade_diaria_pct": 0}
    if matrix is None or isinstance(matrix, dict) and matrix.get("estado") in (INSUFFICIENT, STALE):
        return {**out, "motivo": "Matriz de covariância diária indisponível."}
    end = utc_text(period_boundary(as_of, "1d"))
    try:
        cov, betas = validate_matrix(matrix, end)
        variance = fsum(wi * row[j] * wj for wi, row in zip(weights, cov) for j, wj in enumerate(weights))
        exposures = [None if value is None else weight * value for weight, value in zip(weights, betas) if weight > 0]
        sensitivity = None if None in exposures else fsum(exposures)
        if not finite(variance) or variance < -VAR_FLOOR or sensitivity is not None and not finite(sensitivity):
            raise ValueError("Variância ou beta inválido.")
    except (AttributeError, ArithmeticError, ValueError):
        return {**out, "estado": INVALID, "motivo": "Matriz ou risco calculado inválidos."}
    return {**out, "estado": "PARCIAL" if sensitivity is None else CALCULATED,
            "motivo": "Beta indisponível para mercado com posição." if sensitivity is None else None,
            "dias": matrix["n"], "fim_modelo_utc": end, "beta_carteira": sensitivity,
            "volatilidade_diaria_pct": 100 * sqrt(max(0, variance))}
