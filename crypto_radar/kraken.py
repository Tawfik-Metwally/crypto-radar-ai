from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from math import fsum
from time import time

from .derivatives import funding_summary, number
from .market import DAY, MarketError, floor_period, get_json, utc_text


BASE_URL = "https://futures.kraken.com"
TICKERS = BASE_URL + "/derivatives/api/v3/tickers"
FUNDING = BASE_URL + "/derivatives/api/v3/historical-funding-rates"
ANALYTICS = BASE_URL + "/api/charts/v1/analytics"
SYMBOLS = {"BTC": "PF_XBTUSD", "ETH": "PF_ETHUSD", "PENDLE": "PF_PENDLEUSD", "FET": "PF_FETUSD"}
STATUS_UNAVAILABLE = "FONTE INDISPONÍVEL"
STATUS_INSUFFICIENT = "DADOS INSUFICIENTES"
STATUS_STALE = "DADOS ATRASADOS"
STATUS_OK = "CONFIRMADO"
API_ERRORS = (MarketError, KeyError, IndexError, TypeError, ValueError, OverflowError, OSError)


def epoch(value):
    date = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if date.utcoffset() is None or date.utcoffset().total_seconds() != 0:
        raise ValueError("Timestamp sem referência UTC na Kraken")
    return int(date.timestamp())


def historical_funding(payload, as_of):
    if payload["result"] != "success":
        raise ValueError("Kraken não retornou o histórico de funding")
    by_time = {}
    for row in payload["rates"]:
        stamp = epoch(row["timestamp"])
        if as_of - 31 * DAY <= stamp <= as_of:
            rate = number(row["relativeFundingRate"])
            if stamp in by_time and by_time[stamp] != rate:
                raise ValueError("Taxas de funding conflitantes para o mesmo horário")
            by_time[stamp] = rate
    return [(stamp * 1000, by_time[stamp]) for stamp in sorted(by_time)]


def chart_values(payload, interval, start, end, metric):
    """Interpreta buckets por abertura e aceita somente intervalos fechados."""
    result = payload["result"]
    timestamps, data = result["timestamp"], result["data"]
    if metric == "cvd":
        buys, sells = data["buy_volume"], data["sell_volume"]
        if len(timestamps) != len(buys) or len(timestamps) != len(sells):
            raise ValueError("Séries de agressão desalinhadas na Kraken")
        values = list(zip(buys, sells))
    else:
        values = data
    if len(timestamps) != len(values):
        raise ValueError("Série de analytics desalinhada na Kraken")
    series = {}
    for raw, value in zip(timestamps, values):
        stamp = int(raw)
        if stamp >= 10**12:
            if stamp % 1000:
                raise ValueError("Timestamp fracionário na série da Kraken")
            stamp //= 1000
        if stamp % interval:
            raise ValueError("Bucket da Kraken fora do alinhamento UTC")
        if not start <= stamp < end or value is None:
            continue
        if metric == "cvd":
            if None in value:
                continue
            parsed = number(value[0], True), number(value[1], True)
        elif metric == "open-interest":
            if len(value) != 4 or value[-1] is None:
                continue
            parsed = number(value[-1], True)
        else:
            parsed = number(value, True)
        if stamp in series and series[stamp] != parsed:
            raise ValueError("Buckets da Kraken conflitantes para o mesmo horário")
        series[stamp] = parsed
    return series


def window(series, origin, end, step, source_state):
    slots = range(origin, end, step)
    coverage = sum(stamp in series for stamp in slots)
    state = source_state
    if source_state == STATUS_OK:
        if slots and coverage == len(slots):
            state = STATUS_OK
        elif slots and slots[-1] not in series:
            state = STATUS_STALE
        else:
            state = STATUS_INSUFFICIENT
    return {"estado": state, "ancora_utc": utc_text(origin), "fim_utc": utc_text(end),
            "esperados": len(slots), "observados": coverage}, slots


def cvd_window(series, origin, end, step, source_state):
    row, slots = window(series, origin, end, step, source_state)
    if row["estado"] == STATUS_OK:
        buys = fsum(series[stamp][0] for stamp in slots)
        sells = fsum(series[stamp][1] for stamp in slots)
        row.update(cvd_base=buys - sells, cvd_cotacao=None,
                   delta_normalizado=(buys - sells) / (buys + sells) if buys + sells else None)
    return row


def open_interest_variations(series, as_of, source_state):
    step = 900
    end = floor_period(as_of, step)
    latest = series.get(end - step)
    result = {}
    for name, minutes in (("15m", 15), ("1h", 60), ("4h", 240), ("24h", 1440)):
        start = end - minutes * 60
        previous = series.get(start - step)
        row = {"estado": source_state, "inicio_utc": utc_text(start), "fim_utc": utc_text(end)}
        if source_state == STATUS_OK:
            if latest is None:
                row["estado"] = STATUS_STALE
            elif previous is None or previous == 0:
                row["estado"] = STATUS_INSUFFICIENT
            else:
                row.update(base_pct=100 * (latest / previous - 1), cotacao_pct=None)
        result[name] = row
    return result


def optional_number(row, field, nonnegative=False):
    try:
        return number(row[field], nonnegative)
    except (KeyError, TypeError, ValueError, OverflowError):
        return None


def collect_market(asset, symbol, ticker, snapshot, as_of, request):
    sources = {}

    def read(name, url, params, parse):
        try:
            data = parse(request(url, params))
        except API_ERRORS as error:
            sources[name] = {"estado": STATUS_UNAVAILABLE, "url": url, "explicacao": str(error)}
            return {}
        sources[name] = {"estado": STATUS_OK if data else STATUS_INSUFFICIENT, "url": url}
        return data

    def read_chart(name, metric, step, length):
        end = floor_period(as_of, step)
        start = end - length
        data = read(name, f"{ANALYTICS}/{symbol}/{metric}", {"since": start, "to": end, "interval": step},
                    lambda payload: chart_values(payload, step, start, end, metric))
        return data, end, sources[name]["estado"]

    mark_price = optional_number(ticker, "markPrice", True)
    oi_base = optional_number(ticker, "openInterest", True)
    reference_rate = optional_number(ticker, "relativeFundingRate")
    predicted_rate = optional_number(ticker, "relativeFundingRatePrediction")
    snapshot_state = STATUS_OK if -5 <= int(time()) - snapshot <= 120 else STATUS_STALE
    stamp = utc_text(snapshot)
    sources["snapshot"] = {"estado": snapshot_state, "url": TICKERS, "horario_utc": stamp}
    history = read("funding_historico", FUNDING, {"symbol": symbol}, lambda p: historical_funding(p, as_of))
    quote = {"taxa_referencia": reference_rate, "mark_price_cotacao": mark_price, "horario_utc": stamp,
             "estado": snapshot_state} if reference_rate is not None else None
    funding = funding_summary(history or [], quote, None, as_of)
    if sources["funding_historico"]["estado"] == STATUS_UNAVAILABLE:
        funding["estado"] = STATUS_UNAVAILABLE
    prediction_state = snapshot_state if predicted_rate is not None else STATUS_INSUFFICIENT
    funding["previsto"] = {"estado": prediction_state, "horario_utc": stamp,
                           "taxa": predicted_rate if prediction_state == STATUS_OK else None, "fonte": TICKERS}

    oi, _, oi_source = read_chart("oi_15m", "open-interest", 900, DAY + 900)
    oi_now = {"base": oi_base, "horario_utc": stamp} if oi_base is not None else None
    if oi_now is not None and mark_price and snapshot_state == STATUS_OK:
        oi_now["notional_cotacao_estimado"] = oi_base * mark_price
    interest = {"estado": snapshot_state if oi_now else STATUS_INSUFFICIENT, "atual": oi_now,
                "variacoes": open_interest_variations(oi, as_of, oi_source)}

    bars, end, cvd_source = read_chart("cvd_5m", "cvd", 300, DAY)
    hourly, hourly_end, hourly_source = read_chart("cvd_1h", "cvd", 3600, 7 * DAY)
    windows = {name: cvd_window(bars, end - minutes * 60, end, 300, cvd_source)
               for name, minutes in (("15m", 15), ("1h", 60), ("4h", 240), ("12h", 720), ("24h", 1440))}
    windows["7d"] = cvd_window(hourly, hourly_end - 7 * DAY, hourly_end, 3600, hourly_source)
    market = f"KRAKEN-FUTURES:{symbol}"
    flow = {"estado": windows["1h"]["estado"], "mercado": market, "produto": "perpetuo_linear_usd",
            "fonte": sources["cvd_5m"]["url"], "unidade_base": asset, "unidade_cotacao": "USD",
            "metodologia": "Soma de compras agressoras menos vendas agressoras em unidades do ativo",
            "janelas": windows, "cvd_desde_00h_utc": cvd_window(bars, floor_period(end - 1, DAY), end, 300, cvd_source)}

    liquidations, end, liq_source = read_chart("liquidacoes_5m", "liquidation-volume", 300, DAY)
    liq = {}
    for name, minutes in (("15m", 15), ("1h", 60), ("4h", 240), ("24h", 1440)):
        row, slots = window(liquidations, end - minutes * 60, end, 300, liq_source)
        row["volume_base"] = fsum(liquidations[stamp] for stamp in slots) if row["estado"] == STATUS_OK else None
        liq[name] = row
    return {"mercado": market, "produto": "perpetuo_linear_usd", "unidade_cotacao": "USD", "ativo_base": asset,
            "fontes": sources, "funding": funding, "open_interest": interest, "fluxo_cvd": flow,
            "liquidacoes": {"estado": liq["1h"]["estado"], "unidade_base": asset, "janelas": liq,
                            "fonte": sources["liquidacoes_5m"]["url"], "escopo": "Volume observado pela Kraken, agregado sem lado"}}


def collect_kraken(as_of, request=get_json):
    result = {"rede": "Kraken Futures", "referencia_utc": utc_text(as_of),
              "mercados": {}, "referencias_por_ativo": SYMBOLS, "estado": STATUS_UNAVAILABLE}
    try:
        payload = request(TICKERS, {})
        if payload["result"] != "success":
            raise ValueError("Kraken não retornou a lista de mercados")
        snapshot = epoch(payload["serverTime"])
        tickers = {row["symbol"]: row for row in payload["tickers"] if row.get("tag") == "perpetual" and not row.get("suspended")}
    except API_ERRORS as error:
        return {**result, "fonte": TICKERS, "explicacao": str(error)}
    with ThreadPoolExecutor(max_workers=len(SYMBOLS)) as pool:
        jobs = {symbol: pool.submit(collect_market, asset, symbol, tickers[symbol], snapshot, as_of, request)
                for asset, symbol in SYMBOLS.items() if symbol in tickers}
        for symbol in SYMBOLS.values():
            result["mercados"][symbol] = jobs[symbol].result() if symbol in jobs else {
                "estado": STATUS_UNAVAILABLE, "explicacao": "Contrato perpétuo ativo não encontrado na Kraken."}
    overview = [row[name]["estado"] for row in result["mercados"].values() if "fontes" in row
                for name in ("funding", "open_interest", "fluxo_cvd", "liquidacoes")]
    if overview:
        complete = len(overview) == len(SYMBOLS) * 4 and all(state == STATUS_OK for state in overview)
        result["estado"] = STATUS_OK if complete else "INCONCLUSIVO"
    liquidation_states = [row["liquidacoes"]["estado"] for row in result["mercados"].values() if "liquidacoes" in row]
    liquidation_state = STATUS_UNAVAILABLE
    if liquidation_states:
        complete = len(liquidation_states) == len(SYMBOLS) and all(state == STATUS_OK for state in liquidation_states)
        liquidation_state = STATUS_OK if complete else "INCONCLUSIVO"
    result["liquidacoes"] = {"escopo": "Apenas os contratos Kraken listados por mercado", "estado": liquidation_state}
    return result
