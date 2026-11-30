from concurrent.futures import ThreadPoolExecutor
from math import fsum, isfinite
from time import time

from .analysis import closed_tail
from .flow import flow_report
from .market import DAY, MARKETS, PERIODS, MarketData, MarketError, floor_period, get_json, normalize, utc_text

BASE = "https://fapi.binance.com"
KLINES = BASE + "/fapi/v1/klines"
FUNDING = BASE + "/fapi/v1/fundingRate"
FUNDING_INFO = BASE + "/fapi/v1/fundingInfo"
PREMIUM = BASE + "/fapi/v1/premiumIndex"
OI = BASE + "/fapi/v1/openInterest"
OI_HISTORY = BASE + "/futures/data/openInterestHist"
CONTRACTS = BASE + "/fapi/v1/exchangeInfo"


def number(value, positive=False):
    parsed = float(value)
    if not isfinite(parsed) or (positive and parsed < 0):
        raise ValueError("Número inválido na fonte de derivativos")
    return parsed


def symbol_row(row, symbol):
    if row["symbol"] != symbol:
        raise ValueError("Contrato inesperado na resposta da Binance Futures")
    return row


def read_observations(rows, symbol, time_key, as_of, parse):
    result = {}
    for value in rows:
        row = symbol_row(value, symbol)
        stamp = int(row[time_key])
        if not 0 < stamp <= as_of * 1000 + 999:
            continue
        data = parse(row)
        if stamp in result and result[stamp] != data:
            raise ValueError("Observações conflitantes para o mesmo timestamp")
        result[stamp] = data
    return sorted(result.items())


def funding_summary(history, quote, advertised_interval, as_of):
    latest = history[-1] if history else None
    intervals = [round((b[0] - a[0]) / 3600000, 2) for a, b in zip(history, history[1:])]
    inferred = intervals[-1] if len(intervals) >= 2 and intervals[-1] == intervals[-2] else None
    interval = advertised_interval or inferred
    timestamp = latest[0] if latest else None
    current = as_of * 1000 + 999
    stale = timestamp is not None and interval and current - timestamp > (interval * 3600 + 300) * 1000
    state = "DADOS ATRASADOS" if stale else "CONFIRMADO" if latest else "DADOS INSUFICIENTES"
    last = {"horario_utc": utc_text(timestamp / 1000), "taxa": latest[1]} if latest else None
    data = {"estado": state, "ultimo_liquidado": last, "referencia_mark_price": quote,
            "previsto": {"estado": "NÃO IMPLEMENTADO", "explicacao": "Campo previsto não identificado na fonte utilizada."},
            "intervalo_horas": interval, "origem_intervalo": "fundingInfo" if advertised_interval else "histórico recente" if inferred else None,
            "taxa_liquidada_normalizada_8h": latest[1] * 8 / inferred if latest and inferred and not stale else None,
            "historico": [{"horario_utc": utc_text(stamp / 1000), "taxa": rate} for stamp, rate in history[-20:]],
            "amostra_historica": len(history), "acumulado": {}}
    if latest:
        sign = (latest[1] > 0) - (latest[1] < 0)
        data["sinal_taxa"] = sign
        data["mudou_sinal"] = bool(len(history) > 1 and sign != ((history[-2][1] > 0) - (history[-2][1] < 0)))
        run = 0
        for _, rate in reversed(history):
            if ((rate > 0) - (rate < 0)) != sign:
                break
            run += 1
        data["liquidacoes_de_funding_no_mesmo_sinal"] = run
        data["percentil_na_amostra"] = 100 * sum(rate <= latest[1] for _, rate in history) / len(history) if len(history) >= 20 else None
    for days, label in ((1, "24h"), (7, "7d"), (30, "30d")):
        boundary = current - days * DAY * 1000
        segment = [row for row in history if row[0] > boundary]
        previous = [row for row in history if row[0] <= boundary]
        preceding = previous[-1:] + segment
        gaps = [b[0] - a[0] for a, b in zip(preceding, preceding[1:])]
        complete = (bool(segment and previous) and interval and not stale
                    and all(abs(gap - interval * 3600000) <= 300000 for gap in gaps))
        data["acumulado"][label] = {"estado": "CONFIRMADO" if complete else "DADOS INSUFICIENTES",
                                   "taxa": fsum(rate for _, rate in segment) if complete else None,
                                   "liquidacoes_observadas": len(segment), "inicio_utc": utc_text(boundary / 1000),
                                   "fim_utc": utc_text(as_of)}
    return data


def oi_summary(current, history, daily, prices, as_of, observed_at=None):
    result = {"estado": "DADOS INSUFICIENTES", "atual": None, "janela_historica": {}, "variacoes": {}}
    if current is not None:
        stamp, amount = current
        observed_at = observed_at or as_of
        state = "CONFIRMADO" if (observed_at * 1000 - stamp) <= 120000 else "DADOS ATRASADOS"
        result.update(estado=state, atual={"horario_utc": utc_text(stamp / 1000), "base": amount,
                                         "consultado_em_utc": utc_text(observed_at)})

    def serialize(stamp, data):
        return {"horario_utc": utc_text(stamp / 1000), "base": data[0], "notional_cotacao": data[1]}
    result["janela_historica"] = {f"{days}d": [serialize(stamp, data) for stamp, data in daily if stamp > (as_of - days * DAY) * 1000]
                                  for days in (7, 30)}
    result["ultima_estatistica"] = serialize(*history[-1]) if history else None
    expected = floor_period(as_of, 15 * 60) * 1000
    samples = dict(history)
    by_end = {bar.end * 1000: bar.close for bar in prices}
    latest = samples.get(expected)
    for label, minutes in (("15m", 15), ("1h", 60), ("4h", 240), ("24h", 1440)):
        before = expected - minutes * 60000
        old = samples.get(before)
        row = {"estado": "DADOS INSUFICIENTES", "inicio_utc": utc_text(before / 1000), "fim_utc": utc_text(expected / 1000)}
        if latest is None and history:
            row["estado"] = "DADOS ATRASADOS"
        elif latest is not None and old is not None and min(old) > 0:
            base_change = 100 * (latest[0] / old[0] - 1)
            row.update(estado="CONFIRMADO", base_pct=base_change, cotacao_pct=100 * (latest[1] / old[1] - 1))
            if before in by_end and expected in by_end:
                price_change = 100 * (by_end[expected] / by_end[before] - 1)
                hypothesis = {(True, True): "Abertura líquida de posições durante a alta",
                              (True, False): "Possível short covering",
                              (False, True): "Possível abertura de posições durante a queda",
                              (False, False): "Possível desalavancagem"}
                row["preco_pct"] = price_change
                row["hipotese"] = hypothesis[price_change > 0, base_change > 0] if price_change and base_change else None
        result["variacoes"][label] = row
    if latest and len(daily) >= 7:
        result["percentil_base_diario"] = 100 * sum(entry[1][0] <= latest[0] for entry in daily) / len(daily)
    return result


def futures_market(symbol, settings, as_of, interval, request):
    market = f"BINANCE-FUTURES:{symbol}"
    sources = {}

    def optional(name, url, params, parse, fallback=None):
        try:
            data = parse(request(url, params))
        except (MarketError, KeyError, IndexError, TypeError, ValueError, OverflowError) as error:
            sources[name] = {"estado": "FONTE INDISPONÍVEL", "url": url, "explicacao": str(error)}
            return fallback
        sources[name] = {"estado": "DADOS INSUFICIENTES" if not data else "CONFIRMADO", "url": url}
        return data

    series = {}
    for period in ("5m", "15m", "1h", "4h"):
        seconds = PERIODS[period]
        expected = floor_period(as_of, seconds)
        bars = optional(f"candles_{period}", KLINES, {"symbol": symbol, "interval": period,
                        "endTime": expected * 1000 - 1, "limit": settings.historico},
                        lambda rows: closed_tail(normalize([MarketData.binance_candle(row, as_of) for row in rows],
                                                           seconds, as_of)), [])
        if bars and bars[-1].end != expected:
            sources[f"candles_{period}"]["estado"] = "DADOS ATRASADOS"
            bars = []
        series[period] = bars

    history = optional("funding_historico", FUNDING,
                       {"symbol": symbol, "startTime": (as_of - 31 * DAY) * 1000, "endTime": as_of * 1000 + 999, "limit": 1000},
                       lambda rows: read_observations(rows, symbol, "fundingTime", as_of,
                                                      lambda row: number(row["fundingRate"])), [])

    def mark_price(payload):
        row = symbol_row(payload, symbol)
        stamp = int(row["time"])
        observed = max(as_of, int(time()))
        if not 0 < stamp <= observed * 1000 + 999:
            return None
        next_funding = int(row["nextFundingTime"])
        return {"horario_utc": utc_text(stamp / 1000), "timestamp_ms": stamp,
                "taxa_referencia": number(row["lastFundingRate"]),
                "mark_price_cotacao": number(row["markPrice"], True),
                "consultado_em_utc": utc_text(observed),
                "estado": "CONFIRMADO" if observed * 1000 - stamp <= 120000 else "DADOS ATRASADOS",
                "proxima_cobranca_utc": utc_text(next_funding / 1000) if next_funding > 0 else None}

    quote = optional("premium_index", PREMIUM, {"symbol": symbol}, mark_price)

    def current_oi(payload):
        row = symbol_row(payload, symbol)
        stamp = int(row["time"])
        observed = max(as_of, int(time()))
        return (stamp, number(row["openInterest"], True), observed) if 0 < stamp <= observed * 1000 + 999 else None

    open_positions = optional("oi_atual", OI, {"symbol": symbol}, current_oi)
    series_oi = {}
    for period in ("15m", "1d"):
        series_oi[period] = optional(f"oi_historico_{period}", OI_HISTORY, {"symbol": symbol, "period": period,
                                      "limit": 110 if period == "15m" else 31, "endTime": as_of * 1000 + 999},
                                      lambda rows: read_observations(rows, symbol, "timestamp", as_of, lambda row:
                                          (number(row["sumOpenInterest"], True), number(row["sumOpenInterestValue"], True))), [])
    funding = funding_summary(history, quote, interval, as_of)
    oi = oi_summary(open_positions[:2] if open_positions else None, series_oi["15m"], series_oi["1d"],
                    series["15m"], as_of, open_positions[2] if open_positions else None)
    if sources["funding_historico"]["estado"] == "FONTE INDISPONÍVEL":
        funding["estado"] = "FONTE INDISPONÍVEL"
    if sources["oi_atual"]["estado"] == "FONTE INDISPONÍVEL":
        oi["estado"] = "FONTE INDISPONÍVEL"
    if oi["estado"] == "CONFIRMADO" and quote and quote["estado"] == "CONFIRMADO" and (
        abs(open_positions[0] - quote["timestamp_ms"]) <= 60000
    ):
        oi["atual"]["notional_cotacao_estimado"] = oi["atual"]["base"] * quote["mark_price_cotacao"]
        oi["atual"]["mark_price_horario_utc"] = quote["horario_utc"]
    flow = flow_report(market, KLINES, "perpetuo_usds_m", series, settings, as_of)
    if sources["candles_5m"]["estado"] in ("FONTE INDISPONÍVEL", "DADOS ATRASADOS"):
        flow["estado"] = sources["candles_5m"]["estado"]
    return {"mercado": market, "produto": "perpetuo_usds_m", "unidade_cotacao": "USDT", "fontes": sources,
            "funding": funding, "open_interest": oi, "fluxo_cvd": flow}


def collect_derivatives(settings, as_of, request=get_json):
    try:
        exchange = request(CONTRACTS, {})
        available = {row["symbol"] for row in exchange["symbols"] if row["contractType"] == "PERPETUAL"
                     and row["status"] == "TRADING" and row["quoteAsset"] == "USDT"}
    except (MarketError, KeyError, TypeError, ValueError) as error:
        return {"estado": "FONTE INDISPONÍVEL", "fonte": CONTRACTS, "explicacao": str(error), "mercados": {}}
    try:
        intervals = {row["symbol"]: number(row["fundingIntervalHours"], True) for row in request(FUNDING_INFO, [])}
    except (MarketError, KeyError, TypeError, ValueError):
        intervals = {}
    symbols = [symbol for market, (_, symbol) in MARKETS.items() if market.startswith("BINANCE:")]
    results = {}
    with ThreadPoolExecutor(max_workers=len(symbols)) as pool:
        jobs = {symbol: pool.submit(futures_market, symbol, settings, as_of, intervals.get(symbol), request)
                for symbol in symbols if symbol in available}
        for symbol in symbols:
            results[symbol] = jobs[symbol].result() if symbol in jobs else {
                "estado": "FONTE INDISPONÍVEL", "explicacao": "Contrato perpétuo USDT ativo não encontrado."}
    states = [value[name]["estado"] for value in results.values() if "fontes" in value
              for name in ("funding", "open_interest", "fluxo_cvd")]
    state = "CONFIRMADO" if states and set(states) == {"CONFIRMADO"} else "INCONCLUSIVO" if states else "FONTE INDISPONÍVEL"
    return {"estado": state, "rede": "Binance USDⓈ-M Futures",
            "referencia_utc": utc_text(as_of), "mercados": results,
            "liquidacoes": {"estado": "NÃO IMPLEMENTADO", "explicacao": "Requer coletor contínuo de eventos e medição de cobertura."}}
