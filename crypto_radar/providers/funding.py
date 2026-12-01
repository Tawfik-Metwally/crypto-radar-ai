"""Referências dos intervalos de funding dos contratos nativos."""

import json
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


CALIBRATION = "https://github.com/tarikcaykara/predicted-funding-aggregator#methodology"
# A calibração independente cobre estes instrumentos. Intervalos de altcoins ficam sem inferência.
RATE_8H = {
    "BTCUSDT_PERP.A": 1, "ETHUSDT_PERP.A": 1, "BTCUSDT.6": 1, "ETHUSDT.6": 1,
    "BTCUSDT_PERP.3": 1, "ETHUSDT_PERP.3": 1,
}
BYBIT_INFO = "https://api.bybit.com/v5/market/instruments-info"
BYBIT_HISTORY = "https://api.bybit.com/v5/market/funding/history"
OKX_INFO = "https://www.okx.com/api/v5/public/funding-rate"
OKX_HISTORY = "https://www.okx.com/api/v5/public/funding-rate-history"
BINANCE_HISTORY = "https://fapi.binance.com/fapi/v1/fundingRate"
BINANCE_INFO = "https://fapi.binance.com/fapi/v1/fundingInfo"
HYPERLIQUID_INTERVAL = "https://hyperliquid.gitbook.io/hyperliquid-docs/trading/funding"
VALID_MINUTES = (60, 120, 240, 360, 480, 720)


def exchange_json(url, **query):
    address = url + "?" + urlencode(query) if query else url
    with urlopen(Request(address, headers={"User-Agent": "CryptoRadarAI/2.2"}), timeout=8) as r:
        return json.load(r)


def settlement_minutes(venue, symbol, as_of):
    end = int(as_of * 1000)
    if venue == "Bybit":
        source, field = BYBIT_HISTORY, "fundingRateTimestamp"
        records = exchange_json(source, category="linear", symbol=symbol, endTime=end, limit=200)["result"]["list"]
    elif venue == "OKX":
        source, field = OKX_HISTORY, "fundingTime"
        records = exchange_json(source, instId=symbol, after=end + 1, limit=100)["data"]
    else:
        source, field = BINANCE_HISTORY, "fundingTime"
        records = exchange_json(source, symbol=symbol, endTime=end, limit=200)
    times = sorted({int(item[field]) // 1000 for item in records
                    if item.get("symbol", item.get("instId")) == symbol and int(item[field]) <= end})
    cadence = [(start, stop, (stop - start) // 60) for start, stop in zip(times, times[1:]) if (stop - start) % 60 == 0]
    if not cadence:
        return None, source
    first, last, minutes = cadence[-1]
    if minutes not in VALID_MINUTES or as_of - last >= minutes * 60:
        return None, source
    for start, stop, span in reversed(cadence[:-1]):
        if stop != first or span != minutes:
            break
        first = start
    if first + 2 * minutes * 60 > last:
        return None, source
    return (minutes, first, last), source


def funding_interval(row, as_of):
    venue, contract, symbol = (row[key] for key in ("exchange", "contrato", "instrumento_exchange"))
    if venue == "Hyperliquid":
        return {"minutos": 60, "origem": HYPERLIQUID_INTERVAL, "historico": True}
    factor = RATE_8H.get(contract)
    calibrated = 480 // factor if factor else None
    history = None
    source = None
    diagnostics = row.setdefault("diagnostico_intervalo", {})
    try:
        history, source = settlement_minutes(venue, symbol, as_of) if venue in {"Bybit", "OKX", "Binance"} else (None, None)
        diagnostics["historico_oficial"] = {"estado": "CADÊNCIA VERIFICADA" if history else "CADÊNCIA INSUFICIENTE",
                                           "fonte": source}
    except HTTPError as error:
        diagnostics["historico_oficial"] = {"estado": "HTTP", "codigo": error.code}
        if error.code in (403, 451):
            return {"minutos": calibrated, "origem": CALIBRATION, "historico": True} if calibrated else None
    except (OSError, ValueError, KeyError, TypeError, StopIteration) as error:
        diagnostics["historico_oficial"] = {"estado": type(error).__name__}

    minutes = history[0] if history else None
    try:
        if venue == "Bybit":
            item = next(x for x in exchange_json(BYBIT_INFO, category="linear", symbol=symbol)["result"]["list"]
                        if x["symbol"] == symbol)
            minutes, source = int(item["fundingInterval"]), BYBIT_INFO
        elif venue == "OKX":
            item = next(x for x in exchange_json(OKX_INFO, instId=symbol)["data"] if x["instId"] == symbol)
            diff = int(item["nextFundingTime"]) - int(item["fundingTime"])
            minutes, source = diff / 60000, OKX_INFO
        elif venue == "Binance" and minutes is None:
            item = next(x for x in exchange_json(BINANCE_INFO) if x["symbol"] == symbol)
            minutes, source = 60 * int(item["fundingIntervalHours"]), BINANCE_INFO
        diagnostics["intervalo_atual"] = {"estado": "CONFIRMADO" if minutes in VALID_MINUTES else "SEM INTERVALO",
                                         "fonte": source}
    except HTTPError as error:
        diagnostics["intervalo_atual"] = {"estado": "HTTP", "codigo": error.code}
    except (OSError, ValueError, KeyError, TypeError, StopIteration) as error:
        diagnostics["intervalo_atual"] = {"estado": type(error).__name__}
    if minutes in VALID_MINUTES:
        interval = {"minutos": minutes, "origem": source, "historico": minutes == calibrated}
        if history and minutes == history[0]:
            interval.update(historico=True, historico_desde=history[1], historico_ate=history[2])
        return interval
    return {"minutos": calibrated, "origem": CALIBRATION, "historico": True} if calibrated else None
