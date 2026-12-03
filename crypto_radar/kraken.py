from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from math import fsum, isclose
from time import time

from .derivatives import funding_summary, number
from .flow import sum_delta
from .market import DAY, MarketError, floor_period, get_json, timestamp, utc_text


BASE_URL = "https://futures.kraken.com"
TICKERS = BASE_URL + "/derivatives/api/v3/tickers"
FUNDING = BASE_URL + "/derivatives/api/v3/historical-funding-rates"
TRADES = BASE_URL + "/derivatives/api/v3/history"
ANALYTICS = BASE_URL + "/api/charts/v1/analytics"
SYMBOLS = {"BTC": "PF_XBTUSD", "ETH": "PF_ETHUSD", "PENDLE": "PF_PENDLEUSD", "FET": "PF_FETUSD"}
STATUS_UNAVAILABLE = "FONTE INDISPONÍVEL"
STATUS_INSUFFICIENT = "DADOS INSUFICIENTES"
STATUS_STALE = "DADOS ATRASADOS"
STATUS_OK = "CONFIRMADO"
API_ERRORS = (MarketError, KeyError, IndexError, TypeError, ValueError, OverflowError, OSError)
DEFAULT_REQUEST = get_json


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
    for name, minutes in (("15m", 15), ("1h", 60), ("4h", 240), ("24h", 1440), ("7d", 10080)):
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


def recent_trades(payload):
    if payload["result"] != "success":
        raise ValueError("Histórico de execuções indisponível")
    observed = {}
    for row in payload["history"]:
        observed_at = datetime.fromisoformat(row["time"].replace("Z", "+00:00"))
        if observed_at.utcoffset() is None or observed_at.utcoffset().total_seconds() != 0:
            raise ValueError("Horário da execução fora do padrão UTC")
        value = (observed_at.timestamp(), row["type"], row["side"], number(row["size"], True))
        trade = row["trade_id"]
        if trade in observed and observed[trade] != value:
            raise ValueError("Execuções conflitantes para o mesmo identificador")
        observed[trade] = value
    return sorted(observed.values())


def liquidation_sides(trades, start, end, aggregate):
    base = {"longs_base": None, "shorts_base": None, "estado_lado": STATUS_INSUFFICIENT}
    if aggregate is None:
        return base
    if aggregate == 0:
        return {"longs_base": 0.0, "shorts_base": 0.0, "estado_lado": STATUS_OK, "fonte_lado": "agregado igual a zero"}
    if not trades or trades[0][0] >= start or trades[-1][0] < end:
        return base
    forced = [(side, size) for stamp, kind, side, size in trades if start <= stamp < end and kind == "liquidation"]
    if any(side not in ("buy", "sell") for side, _ in forced):
        return base
    longs = fsum(size for side, size in forced if side == "sell")
    shorts = fsum(size for side, size in forced if side == "buy")
    if not isclose(longs + shorts, aggregate, rel_tol=1e-6, abs_tol=1e-12):
        return base
    return {"longs_base": longs, "shorts_base": shorts, "estado_lado": STATUS_OK, "fonte_lado": TRADES}


def collect_market(asset, symbol, ticker, snapshot, as_of, request, directional):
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
    funding["historico"] = [{"horario_utc": utc_text(stamp / 1000), "taxa": rate} for stamp, rate in history]
    if sources["funding_historico"]["estado"] == STATUS_UNAVAILABLE:
        funding["estado"] = STATUS_UNAVAILABLE
    prediction_state = snapshot_state if predicted_rate is not None else STATUS_INSUFFICIENT
    funding["previsto"] = {"estado": prediction_state, "horario_utc": stamp,
                           "taxa": predicted_rate if prediction_state == STATUS_OK else None, "fonte": TICKERS}

    oi, _, oi_source = read_chart("oi_15m", "open-interest", 900, 7 * DAY + 900)
    oi_now = {"base": oi_base, "horario_utc": stamp} if oi_base is not None else None
    if oi_now is not None and mark_price and snapshot_state == STATUS_OK:
        oi_now["notional_cotacao_estimado"] = oi_base * mark_price
    interest = {"estado": snapshot_state if oi_now else STATUS_INSUFFICIENT, "atual": oi_now,
                "variacoes": open_interest_variations(oi, as_of, oi_source),
                "historico_15m": [{"fim_exclusivo_utc": utc_text(start + 900), "base": value}
                                  for start, value in sorted(oi.items())]}

    bars, end, cvd_source = read_chart("cvd_5m", "cvd", 300, DAY + 900)
    hourly, hourly_end, hourly_source = read_chart("cvd_1h", "cvd", 3600, 7 * DAY)
    windows = {name: cvd_window(bars, end - minutes * 60, end, 300, cvd_source)
               for name, minutes in (("15m", 15), ("1h", 60), ("4h", 240), ("12h", 720), ("24h", 1440))}
    windows["7d"] = cvd_window(hourly, hourly_end - 7 * DAY, hourly_end, 3600, hourly_source)
    market = f"KRAKEN-FUTURES:{symbol}"
    flow = {"estado": windows["1h"]["estado"], "mercado": market, "produto": "perpetuo_linear_usd",
            "fonte": sources["cvd_5m"]["url"], "unidade_base": asset, "unidade_cotacao": "USD",
            "metodologia": "Soma de compras agressoras menos vendas agressoras em unidades do ativo",
            "janelas": windows, "cvd_desde_00h_utc": cvd_window(bars, floor_period(end - 1, DAY), end, 300, cvd_source)}
    aligned = floor_period(end, 900)
    flow["24h_alinhado_15m"] = cvd_window(bars, aligned - DAY, aligned, 300, cvd_source)
    flow["1h_alinhado_15m"] = cvd_window(bars, aligned - 3600, aligned, 300, cvd_source)
    flow["delta_historico"] = {period: [{"inicio_utc": utc_text(start), "fim_exclusivo_utc": utc_text(start + step),
                                         "delta_base": buy - sell, "compras_base": buy, "vendas_base": sell}
                                        for start, (buy, sell) in sorted(values.items())]
                               for period, step, values in (("5m", 300, bars), ("1h", 3600, hourly))}

    liquidations, end, liq_source = read_chart("liquidacoes_5m", "liquidation-volume", 300, DAY)
    trades = read("execucoes_recentes", TRADES, {"symbol": symbol}, recent_trades) if directional else []
    liq = {}
    for name, minutes in (("15m", 15), ("1h", 60), ("4h", 240), ("24h", 1440)):
        row, slots = window(liquidations, end - minutes * 60, end, 300, liq_source)
        row["volume_base"] = fsum(liquidations[stamp] for stamp in slots) if row["estado"] == STATUS_OK else None
        row.update(liquidation_sides(trades, end - minutes * 60, end, row["volume_base"]))
        liq[name] = row
    return {"mercado": market, "produto": "perpetuo_linear_usd", "unidade_cotacao": "USD", "ativo_base": asset,
            "fontes": sources, "funding": funding, "open_interest": interest, "fluxo_cvd": flow,
            "liquidacoes": {"estado": liq["1h"]["estado"], "unidade_base": asset, "janelas": liq,
                            "por_lado": {"estado": STATUS_OK if liq["1h"]["estado_lado"] == STATUS_OK else STATUS_INSUFFICIENT,
                                         "motivo": "Ordens forçadas classificadas pelo lado agressor com cobertura e reconciliação "
                                                   "ao total. O histórico recente de execuções pode truncar janelas ativas."},
                            "fonte": sources["liquidacoes_5m"]["url"], "escopo": "Volume observado pela Kraken, agregado sem lado"}}


def compare_spot_futures(derivatives, datasets):
    for asset, symbol in derivatives["referencias_por_ativo"].items():
        row = derivatives["mercados"].get(symbol, {})
        if "fluxo_cvd" not in row:
            continue
        spot_market = f"BINANCE:{asset}USDT"
        result = {}
        for name, period in (("15m", "5m"), ("1h", "5m"), ("4h", "5m"), ("24h", "15m"), ("7d", "1h")):
            flow = row["fluxo_cvd"]
            futures = flow[f"{name}_alinhado_15m"] if name in ("1h", "24h") else flow["janelas"][name]
            match = {"estado": futures["estado"], "ancora_utc": futures["ancora_utc"], "fim_utc": futures["fim_utc"]}
            if futures["estado"] == STATUS_OK:
                start, end = timestamp(futures["ancora_utc"]), timestamp(futures["fim_utc"])
                bars = [bar for bar in datasets[spot_market][period] if bar.closed and bar.start >= start and bar.end <= end]
                spot = sum_delta(bars, start, end)
                match["estado"] = futures["estado"] if futures["estado"] != STATUS_OK else spot["estado"]
                if match["estado"] == STATUS_OK:
                    a, b = spot["delta_normalizado"], futures["delta_normalizado"]
                    match.update(spot_base=spot["cvd_base"], futures_base=futures["cvd_base"],
                                 spot_normalizado=a, futures_normalizado=b,
                                 sinais_divergem=(a * b < 0) if a is not None and b is not None else None,
                                 retorno_spot_pct=100 * (bars[-1].close / bars[0].open - 1))
            result[name] = match
        row["comparacao_spot_futures"] = {"spot": spot_market, "futures": row["mercado"], "janelas": result}
        short = result["1h"]
        oi = row["open_interest"]["variacoes"]["1h"]
        synchronized = (short["estado"] == oi["estado"] == STATUS_OK and short["fim_utc"] == oi["fim_utc"]
                        and short["ancora_utc"] == oi["inicio_utc"])
        likely = synchronized and oi["base_pct"] < 0 and short["retorno_spot_pct"] > 0 and short["futures_base"] > 0
        liq = row["liquidacoes"]["janelas"]["1h"]
        squeeze_evaluable = synchronized and liq["estado_lado"] == STATUS_OK and liq["fim_utc"] == short["fim_utc"]
        row["hipoteses_fluxo"] = {
            "janela": "1h", "estado": "PRELIMINAR" if synchronized else STATUS_INSUFFICIENT,
            "possivel_desalavancagem": oi["base_pct"] < 0 if synchronized else None,
            "possivel_short_covering": bool(likely) if synchronized else None,
            "possivel_short_squeeze": bool(likely and liq["shorts_base"] > 0 and
                                          liq["shorts_base"] > liq["longs_base"]) if squeeze_evaluable else None,
            "motivo": "OI em queda com preço e CVD Futures em alta é compatível com fechamento de shorts. "
                      "Squeeze exige evidência direcional adicional de liquidações." if synchronized
                      else "CVD, preço Spot e variação de OI precisam cobrir a mesma janela UTC."}
    return derivatives


def collect_kraken(as_of, request=DEFAULT_REQUEST, *, directional=True, p04=False):
    if p04 and request is DEFAULT_REQUEST:
        raise ValueError("P04 exige um cliente de teste injetado.")
    return _collect_kraken_core(as_of, request, directional=directional, p04=p04)


def collect_kraken_private(as_of, request=DEFAULT_REQUEST, *, directional=True, p04_premium=False):
    if type(p04_premium) is not bool:
        raise ValueError("Escopo de premium inválido.")
    return _collect_kraken_core(as_of, request, directional=directional, p04=p04_premium)


def _collect_kraken_core(as_of, request, *, directional, p04):
    if p04:
        from .premium import premium_map

    result = {"rede": "Kraken Futures", "referencia_utc": utc_text(as_of),
              "mercados": {}, "referencias_por_ativo": SYMBOLS, "estado": STATUS_UNAVAILABLE}
    received_at = None
    try:
        payload = request(TICKERS, {})
        if p04:
            received_at = time()
        if payload["result"] != "success":
            raise ValueError("Kraken não retornou a lista de mercados")
        snapshot = epoch(payload["serverTime"])
        tickers = {row["symbol"]: row for row in payload["tickers"] if row.get("tag") == "perpetual" and not row.get("suspended")}
    except API_ERRORS as error:
        if p04:
            result["premium_mark_index"] = premium_map(None, received_at, as_of)
        return {**result, "fonte": TICKERS, "explicacao": str(error)}
    with ThreadPoolExecutor(max_workers=len(SYMBOLS)) as pool:
        jobs = {symbol: pool.submit(collect_market, asset, symbol, tickers[symbol], snapshot, as_of, request, directional)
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
    if p04:
        result["premium_mark_index"] = premium_map(payload, received_at, as_of)
    return result
