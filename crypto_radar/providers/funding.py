"""Referências dos intervalos de funding dos contratos nativos."""

import json
from urllib.parse import urlencode
from urllib.request import Request, urlopen


CALIBRATION = "https://github.com/tarikcaykara/predicted-funding-aggregator#methodology"
# A calibração independente cobre estes instrumentos. Intervalos de altcoins ficam sem inferência.
RATE_8H = {
    "BTCUSDT_PERP.A": 1, "ETHUSDT_PERP.A": 1, "BTCUSDT.6": 1, "ETHUSDT.6": 1,
    "BTCUSDT_PERP.3": 1, "ETHUSDT_PERP.3": 1,
}
BYBIT_INFO = "https://api.bybit.com/v5/market/instruments-info"
OKX_INFO = "https://www.okx.com/api/v5/public/funding-rate"
BINANCE_HISTORY = "https://fapi.binance.com/fapi/v1/fundingRate"
HYPERLIQUID_INTERVAL = "https://hyperliquid.gitbook.io/hyperliquid-docs/trading/funding"


def exchange_json(url, **query):
    with urlopen(Request(url + "?" + urlencode(query), headers={"User-Agent": "CryptoRadarAI/2.2"}), timeout=8) as r:
        return json.load(r)


def funding_interval(row):
    venue, contract, symbol = (row[key] for key in ("exchange", "contrato", "instrumento_exchange"))
    if venue == "Hyperliquid":
        return {"minutos": 60, "origem": HYPERLIQUID_INTERVAL, "historico": True}
    factor = RATE_8H.get(contract)
    calibrated = 480 // factor if factor else None
    try:
        if venue == "Bybit":
            item = next(x for x in exchange_json(BYBIT_INFO, category="linear", symbol=symbol)["result"]["list"]
                        if x["symbol"] == symbol)
            minutes, source = int(item["fundingInterval"]), BYBIT_INFO
        elif venue == "OKX":
            item = next(x for x in exchange_json(OKX_INFO, instId=symbol)["data"] if x["instId"] == symbol)
            diff = int(item["nextFundingTime"]) - int(item["fundingTime"])
            minutes, source = diff / 60000, OKX_INFO
        elif venue == "Binance":
            times = sorted(int(x["fundingTime"]) for x in exchange_json(BINANCE_HISTORY, symbol=symbol, limit=3)
                           if x["symbol"] == symbol)
            spans = [round((end - start) / 60000) for start, end in zip(times, times[1:])]
            minutes, source = (spans[0] if len(spans) == 2 and len(set(spans)) == 1 else None), BINANCE_HISTORY
        else:
            return None
    except (OSError, ValueError, KeyError, TypeError, StopIteration):
        minutes = None
    if minutes in (60, 120, 240, 360, 480, 720):
        return {"minutos": minutes, "origem": source, "historico": minutes == calibrated}
    return {"minutos": calibrated, "origem": CALIBRATION, "historico": True} if calibrated else None
