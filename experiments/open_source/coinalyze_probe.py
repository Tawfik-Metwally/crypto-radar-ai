"""Experimento de leitura. Imprime cobertura e latência, sem chaves ou valores financeiros."""

import json
import os
from time import monotonic, time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


BASE = "https://api.coinalyze.net/v1"
ASSETS = ("BTC", "ETH", "PENDLE", "FET")


def request(path, query, secret):
    start = monotonic()
    url = f"{BASE}/{path}" + ("?" + urlencode(query) if query else "")
    req = Request(url, headers={"api_key": secret} if secret else {})
    status, data = None, None
    try:
        with urlopen(req, timeout=12) as response:
            status, data = response.status, json.load(response)
    except HTTPError as error:
        status = error.code
    except (OSError, ValueError, URLError):
        pass
    return {"endpoint": path, "http": status, "latencia_ms": round(1000 * (monotonic() - start))}, data


def summary(data):
    result = {}
    for row in data if isinstance(data, list) else ():
        observations = row.get("history")
        if observations is not None:
            timestamps = [item["t"] for item in observations if type(item.get("t")) is int]
            result[row["symbol"]] = {"amostras": len(observations), "primeira": min(timestamps, default=None),
                                     "ultima": max(timestamps, default=None),
                                     "campos": sorted({key for item in observations for key in item})}
        else:
            result[row["symbol"]] = {"valor_disponivel": row.get("value") is not None, "observado": row.get("update")}
    return result


def main():
    secret = os.getenv("COINALYZE_API_KEY")
    receipt, markets = request("future-markets", {}, secret)
    print(json.dumps({**receipt, "chave_configurada": bool(secret)}))
    if not isinstance(markets, list):
        return 1
    exchange_receipt, exchanges = request("exchanges", {}, secret)
    if not isinstance(exchanges, list):
        print(json.dumps(exchange_receipt))
        return 1
    names = {row["code"]: row["name"] for row in exchanges}
    selected = {}
    for asset in ASSETS:
        contracts = [row for row in markets if row.get("base_asset") == asset and row.get("quote_asset") == "USDT"
                     and row.get("is_perpetual") and row.get("margined") == "STABLE"]
        binance = next((row for row in contracts if names.get(row["exchange"], "").lower() == "binance" and
                        row.get("symbol_on_exchange") == asset + "USDT"), None)
        print(json.dumps({"ativo": asset, "exchanges_usdt": sorted({names.get(row["exchange"], row["exchange"]) for row in contracts}),
                          "contrato_binance": binance["symbol"] if binance else None,
                          "volume_agressor_anunciado": binance.get("has_buy_sell_data") if binance else None,
                          "unidade_oi_liq": binance.get("oi_lq_vol_denominated_in") if binance else None}))
        if binance:
            selected[asset] = binance["symbol"]
    if not selected:
        return 1
    now = int(time())
    current = {"symbols": ",".join(selected.values())}
    daily = {**current, "interval": "daily", "from": now - 180 * 86400, "to": now}
    intraday = {**current, "interval": "15min", "from": now - 30 * 86400, "to": now}
    endpoints = [("funding-rate", current), ("open-interest", current), ("funding-rate-history", daily),
                 ("open-interest-history", daily), ("liquidation-history", intraday),
                 ("long-short-ratio-history", intraday), ("ohlcv-history", intraday)]
    all_ok = len(selected) == len(ASSETS)
    expected = set(selected.values())
    for name, query in endpoints:
        receipt, data = request(name, query, secret)
        coverage = summary(data)
        print(json.dumps({**receipt, "cobertura": coverage}))
        all_ok &= expected.issubset(coverage) and all(row.get("amostras", int(row.get("valor_disponivel", False))) > 0
                                                      for row in coverage.values())
    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
