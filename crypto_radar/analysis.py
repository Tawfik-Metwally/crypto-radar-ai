from dataclasses import dataclass, field, fields
from math import isfinite
from statistics import mean

from .market import utc_text
from .structure import price_pivots

SWING_WEIGHTS = {"estrutura": 25, "relativa_longa": 20, "relativa_curta": 10, "cvd_spot": 15,
                 "espaco_tecnico": 15, "risco_retorno": 10, "liquidez": 5}


@dataclass(frozen=True)
class Settings:
    historico: int = 250
    minimo_rsi: int = 100
    janela_volume: int = 20
    janela_forca: int = 12
    janela_pivos: int = 60
    lados_pivo: int = 2
    resistencia_usd: float = 61000
    suporte_inferior_usd: float = 58500
    suporte_superior_usd: float = 58800
    invalidacao_usd: float = 55000
    rsi_alerta: float = 50
    rsi_confirmacao: float = 55
    volume_confirmacao: float = 1.2
    modo_niveis: str = "fixo"
    swing_objetivo_pct: float = 10
    swing_atr_stop: float = 1
    swing_atr_extensao: float = 2
    swing_taxa_lado_pct: float = 0.10
    swing_slippage_lado_pct: float = 0.05
    swing_rr_minimo: float = 1.5
    swing_pesos: dict = field(default_factory=SWING_WEIGHTS.copy)
    swing_cenarios_pct: list = field(default_factory=lambda: [5, 10, 20, 30, 40, -10, -20])
    swing_cenarios_preco_btc: list = field(default_factory=list)
    swing_cenarios_relativos_pct: list = field(default_factory=lambda: [-5, 0, 5])

    def __post_init__(self):
        for field in fields(self):
            value = getattr(self, field.name)
            if field.type is str:
                if value not in ("fixo", "dinamico"):
                    raise ValueError("modo_niveis deve ser 'fixo' ou 'dinamico'")
            elif field.type is dict:
                if (not isinstance(value, dict) or set(value) != set(SWING_WEIGHTS)
                        or any(type(weight) not in (int, float) or not isfinite(weight) or weight < 0
                               for weight in value.values()) or not isfinite(sum(value.values())) or sum(value.values()) <= 0):
                    raise ValueError("swing_pesos deve conter os sete critérios com pesos finitos não negativos")
            elif field.type is list:
                lower = 0 if field.name == "swing_cenarios_preco_btc" else -100
                if (not isinstance(value, (list, tuple)) or len(value) > 25
                        or any(type(item) not in (float, int) or not isfinite(item) or item <= lower for item in value)):
                    raise ValueError(f"Cenários inválidos em {field.name}")
                object.__setattr__(self, field.name, list(value))
            elif field.type is int:
                if type(value) is not int or value < 1:
                    raise ValueError(f"{field.name} deve ser um inteiro positivo")
            elif field.name in ("swing_taxa_lado_pct", "swing_slippage_lado_pct"):
                if type(value) not in (int, float) or not isfinite(value) or not 0 <= value < 100:
                    raise ValueError(f"{field.name} deve ser percentagem finita entre 0 e menos de 100.")
            elif type(value) not in (int, float) or not isfinite(value) or value <= 0:
                raise ValueError(f"{field.name} deve ser um número positivo e finito")
        if not 16 <= self.minimo_rsi <= self.historico <= 999:
            raise ValueError("Use 16 <= minimo_rsi <= historico <= 999")
        if max(self.janela_volume, self.janela_forca, self.janela_pivos) >= self.historico:
            raise ValueError("Cada janela precisa ser menor que historico")
        if self.janela_pivos < 2 * self.lados_pivo + 3:
            raise ValueError("janela_pivos é curta demais para os pivôs")
        if not self.invalidacao_usd < self.suporte_inferior_usd < self.suporte_superior_usd < self.resistencia_usd:
            raise ValueError("Níveis USD devem crescer da invalidação à resistência")
        if not self.rsi_alerta <= self.rsi_confirmacao <= 100:
            raise ValueError("Use rsi_alerta <= rsi_confirmacao <= 100")


def rsi_wilder(closes, period=14):
    """Série alinhada aos fechamentos, inicializada com SMA de 14 variações."""
    if len(closes) <= period:
        return [None] * len(closes)
    changes = [current - previous for previous, current in zip(closes, closes[1:])]
    gains = [max(change, 0.0) for change in changes]
    losses = [max(-change, 0.0) for change in changes]
    gain = mean(gains[:period])
    loss = mean(losses[:period])
    result = [None] * period + [rsi_value(gain, loss)]
    for up, down in zip(gains[period:], losses[period:]):
        gain = (gain * (period - 1) + up) / period
        loss = (loss * (period - 1) + down) / period
        result.append(rsi_value(gain, loss))
    return result


def rsi_value(gain, loss):
    if loss == 0:
        return 100.0
    return 100 - 100 / (1 + gain / loss)


def closed_tail(candles):
    """Mantém a sequência fechada mais recente, interrompida na primeira lacuna."""
    closed = [candle for candle in candles if candle.closed]
    first = len(closed) - 1
    while first > 0 and closed[first - 1].end == closed[first].start:
        first -= 1
    return closed[max(0, first):]


def relative_volume(closed, lookback):
    if len(closed) <= lookback:
        return None
    baseline = mean(candle.volume for candle in closed[-lookback-1:-1])
    return closed[-1].volume / baseline if baseline > 0 else None


def relative_strength(asset, btc, lookback):
    if len(asset) <= lookback or len(btc) <= lookback:
        return None
    latest, base_latest = asset[-1], btc[-1]
    previous, base_previous = asset[-1-lookback], btc[-1-lookback]
    if (latest.start, latest.end, previous.start, previous.end) != (
        base_latest.start, base_latest.end, base_previous.start, base_previous.end
    ):
        return None
    ratio = latest.close / base_latest.close
    reference_ratio = previous.close / base_previous.close
    return {"razao": ratio, "variacao_pct": 100 * (ratio / reference_ratio - 1),
            "janela": lookback, "inicio_referencia_utc": utc_text(previous.start),
            "inicio_candle_utc": utc_text(latest.start), "fim_candle_utc": utc_text(latest.end)}


def pivots(closed, wings):
    highs, lows = [], []
    for pivot in price_pivots(closed, wings):
        if pivot.confirmed_at is not None:
            (highs if pivot.kind == "topo" else lows).append((pivot.start, pivot.price))
    return highs, lows


def project_line(first, second, timestamp):
    return second[1] + (timestamp - second[0]) * (second[1] - first[1]) / (second[0] - first[0])


def market_structure(closed, window, wings):
    # A vela avaliada não participa do ajuste das linhas.
    history = closed[-window-1:-1]
    highs, lows = pivots(history, wings)
    result = {
        "topos": [{"inicio_utc": utc_text(start), "preco": price} for start, price in highs[-2:]],
        "fundos": [{"inicio_utc": utc_text(start), "preco": price} for start, price in lows[-2:]],
        "triangulo": None,
    }
    if len(history) < 2 * wings + 3:
        result["situacao"] = "histórico contínuo insuficiente"
        return result
    if len(highs) < 2 or len(lows) < 2:
        result["situacao"] = "pivôs insuficientes"
        return result
    result["situacao"] = "sem triângulo convergente"
    top, bottom = highs[-2:], lows[-2:]
    latest = closed[-1]
    if top[1][1] >= top[0][1] or bottom[1][1] <= bottom[0][1]:
        return result
    upper = project_line(*top, latest.start)
    lower = project_line(*bottom, latest.start)
    if lower >= upper:
        result["situacao"] = "triângulo invalidado pelo cruzamento das linhas"
        return result
    if latest.close > upper:
        position = "acima"
    elif latest.close < lower:
        position = "abaixo"
    else:
        position = "dentro"
    result["situacao"] = "triângulo convergente"
    result["triangulo"] = {"linha_superior": upper, "linha_inferior": lower, "fechamento": position}
    return result


def classify(hourly, four_hour, settings):
    if hourly["situacao"] != "atualizado":
        return "ESPERA", "Sem candle fechado de 1h atualizado na Bitstamp."
    close = hourly["ultimo_fechado"]["fechamento"]
    triangle = hourly["estrutura"]["triangulo"]
    if close < settings.invalidacao_usd:
        return "SETUP INVALIDADO", "Fechamento de 1h abaixo do nível de invalidação em USD."
    if close < settings.suporte_inferior_usd or (triangle and triangle["fechamento"] == "abaixo"):
        return "ALERTA BAIXISTA", "Fechamento de 1h abaixo da faixa de suporte ou da linha inferior do triângulo."
    if close <= settings.suporte_superior_usd:
        return "ESPERA", "Fechamento de 1h dentro da faixa de suporte."
    if hourly["rsi14"] is None or hourly["rsi14_anterior"] is None:
        return "ESPERA", "Histórico contínuo insuficiente para avaliar o RSI14 de 1h."
    breakout = close > settings.resistencia_usd and (triangle is None or triangle["fechamento"] == "acima")
    if breakout and hourly["rsi14"] >= settings.rsi_alerta:
        if (four_hour["situacao"] != "atualizado" or four_hour["rsi14"] is None
                or hourly["volume_relativo"] is None):
            reason = "Rompimento em 1h com RSI acima do gatilho. Faltam dados de 4h ou volume relativo de 1h."
            return "ALERTA ALTISTA INICIAL", reason
        if (four_hour["ultimo_fechado"]["fechamento"] > settings.resistencia_usd
                and four_hour["rsi14"] >= settings.rsi_alerta and hourly["rsi14"] >= settings.rsi_confirmacao
                and hourly["volume_relativo"] >= settings.volume_confirmacao):
            return "SETUP ALTISTA CONFIRMADO", "Rompimento em 1h confirmado por fechamento em 4h, RSI e volume."
        return "ALERTA ALTISTA INICIAL", "Rompimento em 1h com RSI acima do gatilho. Critérios de confirmação pendentes."
    if hourly["rsi14_anterior"] < settings.rsi_alerta <= hourly["rsi14"] or (
        triangle and triangle["fechamento"] == "acima" and hourly["rsi14"] >= settings.rsi_alerta
    ):
        return "ALERTA ALTISTA INICIAL", "RSI14 cruzou o gatilho ou houve rompimento da linha superior com RSI forte."
    return "ESPERA", "Aguardando fechamento que satisfaça os critérios do radar."
