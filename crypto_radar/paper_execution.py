"""Validação e estimativa da compra simulada a mercado protegida."""

from math import isclose, isfinite

from .market import BITSTAMP, timestamp, utc_text
from .paper import MINUTE
from .providers.portfolio_spot import PREFERRED_MARKETS


QUOTE_FIELDS = ("entrada", "stop", "alvo_inicial", "alvo_estendido", "preco_min", "preco_max")
VALUE_FIELDS = ("alocado_usd", "taxa_pct", "slippage_bps", "risco_max_pct")
SCHEMA = "MARKET_V2_SCHEMA"
DATA = "MARKET_V2_DATA"


def market_quote(market):
    return "usd" if market == BITSTAMP else "usdt"


def finite(value):
    try:
        return type(value) in (int, float) and isfinite(value)
    except OverflowError:
        return False


def validate_market_v2(decision, quote, allowed_markets):
    market = decision.get("mercado")
    if (type(decision.get("versao_execucao")) is not int or decision["versao_execucao"] != 2
            or decision.get("lado") != "COMPRA_SPOT" or decision.get("execucao") != "ABERTURA_1M"
            or market not in PREFERRED_MARKETS or market not in allowed_markets or quote != market_quote(market)
            or "limite_desvio_pct" in decision
            or not all(isinstance(decision.get(key), str) and decision[key].strip() for key in ("id", "justificativa"))):
        raise ValueError(SCHEMA)
    other_quote = "usdt" if quote == "usd" else "usd"
    if any(f"{field}_{other_quote}" in decision for field in QUOTE_FIELDS):
        raise ValueError(SCHEMA)
    prices = [decision.get(f"{field}_{quote}") for field in QUOTE_FIELDS]
    values = [decision.get(field) for field in VALUE_FIELDS]
    if not all(finite(value) for value in prices + values):
        raise ValueError(SCHEMA)
    reference, stop, target, extended, floor, cap = prices
    amount, fee, slippage, risk = values
    if not 0 < stop < floor <= reference <= cap < target <= extended:
        raise ValueError("MARKET_V2_LEVELS")
    if not (amount > 0 and 0 <= fee < 100 and 0 <= slippage < 1000 and 0 < risk < 100):
        raise ValueError(SCHEMA)
    raw_time = decision.get("entrada_utc")
    if not isinstance(raw_time, str):
        raise ValueError("MARKET_V2_TIME")
    try:
        entry = timestamp(raw_time)
        aligned = entry > 0 and entry % MINUTE == 0 and utc_text(entry) == raw_time
    except (ValueError, OverflowError, OSError) as error:
        raise ValueError("MARKET_V2_TIME") from error
    if not aligned:
        raise ValueError("MARKET_V2_TIME")


def valid_execution_candle(candle, minute):
    return (candle is not None and candle.closed is True
            and type(candle.start) is int and type(candle.end) is int
            and candle.start == minute and candle.end == minute + MINUTE
            and all(finite(price) and price > 0 for price in (candle.open, candle.high, candle.low, candle.close))
            and candle.low <= min(candle.open, candle.close) <= max(candle.open, candle.close) <= candle.high
            and finite(candle.volume) and candle.volume >= 0)


def above_with_float_tolerance(value, limit):
    return value > limit and not isclose(value, limit, rel_tol=1e-12, abs_tol=0)


def refusal(opening, stop, target, diag):
    p = diag["preco_candidato_quote"]
    risk_cap, risk_pct = diag["teto_risco_quote"], diag["risco_inicial_pct"]
    if diag["volume_base"] == 0:
        return "MARKET_V2_NO_TRADES"
    if diag["equity_pre_usd"] <= 0:
        return "MARKET_V2_EQUITY"
    if opening < diag["preco_min_quote"]:
        return "MARKET_V2_FLOOR"
    if not stop < p < target:
        return "MARKET_V2_GEOMETRY"
    if p > diag["preco_max_tecnico_quote"]:
        return "MARKET_V2_TECH_CAP"
    if above_with_float_tolerance(p, diag["teto_liquido_quote"]):
        return "MARKET_V2_NET"
    if (risk_cap is not None and above_with_float_tolerance(p, risk_cap)
            or above_with_float_tolerance(risk_pct, diag["risco_max_pct"])):
        return "MARKET_V2_RISK"
    return None


def evaluate_market_v2(decision, quote, opening, equity, *, volume, fx_open=None):
    """Recebe uma decisão validada, a abertura confirmada e a avaliação anterior em USD."""
    if quote not in ("usd", "usdt"):
        raise ValueError(DATA)
    fx = 1 if quote == "usd" else fx_open
    if not all(finite(value) for value in (opening, equity, volume, fx)) or min(opening, fx) <= 0 or volume < 0:
        raise ValueError(DATA)
    reference, stop, target, _, floor, cap = (decision[f"{field}_{quote}"] for field in QUOTE_FIELDS)
    amount, fee, slippage, risk = (decision[field] for field in VALUE_FIELDS)
    f, s, r = fee / 100, slippage / 10000, risk / 100
    try:
        p = opening * (1 + s)
        net_cap = target * (1 - f) / (1.10 * (1 + f))
        stop_net = stop * (1 - s) * (1 - f)
        denominator = 1 + f - equity * r / amount if equity > 0 else None
        risk_cap = stop_net / denominator if denominator is not None and denominator > 0 else None
        effective = min(cap, net_cap, risk_cap if risk_cap is not None else cap)
        potential = 100 * (target / p * (1 - f) / (1 + f) - 1)
        risk_usd = amount * (1 + f - stop_net / p) if p > stop else None
        risk_pct = 100 * risk_usd / equity if risk_usd is not None and equity > 0 else None
        deviation = 100 * (p / reference - 1)
    except ArithmeticError as error:
        raise ValueError(DATA) from error
    if not all(value is None or finite(value) for value in
               (p, net_cap, denominator, risk_cap, effective, potential, risk_usd, risk_pct, deviation)):
        raise ValueError(DATA)
    diag = {"versao_execucao": 2, "moeda_cotacao": quote.upper(), "abertura_quote": opening,
            "preco_candidato_quote": p, "referencia_quote": reference, "desvio_assinado_pct": deviation,
            "preco_min_quote": floor, "preco_max_tecnico_quote": cap, "teto_liquido_quote": net_cap,
            "teto_risco_quote": risk_cap, "teto_efetivo_quote": effective, "potencial_liquido_pct": potential,
            "risco_inicial_usd": risk_usd, "risco_inicial_pct": risk_pct, "risco_max_pct": risk,
            "alocado_usd": amount, "taxa_pct": fee, "slippage_bps": slippage, "fx_abertura_usd": fx,
            "equity_pre_usd": equity, "volume_base": volume, "inicio_candle_utc": None, "confirmado_em_utc": None,
            "codigo_recusa": None}
    reason = refusal(opening, stop, target, diag)
    diag["codigo_recusa"] = reason
    return reason, diag
