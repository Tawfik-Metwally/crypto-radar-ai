"""Consulta uma amostra de endpoints públicos e grava apenas a existência dos campos."""

import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from math import isfinite
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


ASSETS = ("BTC", "ETH", "PENDLE", "FET")


def public_json(url, params=None, *, post=None):
    data = json.dumps(post).encode() if post else None
    address = url + ("?" + urlencode(params) if params else "")
    try:
        with urlopen(Request(address, data=data, headers={"Content-Type": "application/json",
                                                          "User-Agent": "CryptoRadarAI/consulta-pessoal"}),
                     timeout=12) as response:
            return response.status, json.load(response)
    except HTTPError as error:
        return error.code, None
    except (ValueError, OSError, URLError):
        return None, None


def okx():
    base = "https://www.okx.com/api/v5"
    status, data = public_json(base + "/public/instruments", {"instType": "SWAP"})
    result = {"http": status, "contratos": {}}
    if not isinstance(data, dict) or data.get("code") != "0":
        return result
    instruments = {row.get("instId"): row for row in data.get("data", [])}
    for asset in ASSETS:
        symbol = f"{asset}-USDT-SWAP"
        found = instruments.get(symbol, {})
        row = {"instrumento": symbol, "listado": found.get("state") == "live",
               "metadados_unidade": sorted(key for key in ("ctVal", "ctValCcy", "settleCcy") if found.get(key))}
        for name, required in (("funding-rate", ("fundingRate", "fundingTime")), ("open-interest", ("oi", "oiCcy", "oiUsd"))):
            if not row["listado"]:
                continue
            code, payload = public_json(base + "/public/" + name, {"instId": symbol})
            entries = payload.get("data") if isinstance(payload, dict) else None
            item = entries[0] if entries else {}
            row[name] = {"http": code, "campos_presentes": [key for key in required if item.get(key) not in ("", None)]}
            if code in (401, 403, 429, 451):
                result["contratos"][asset] = row
                return result
        if row["listado"]:
            for name, path, query, fields in (
                ("funding_historico", "/public/funding-rate-history", {"limit": "6"}, ("fundingRate", "fundingTime")),
                ("oi_15m", "/rubik/stat/contracts/open-interest-history", {"period": "15m", "limit": "100"}, 4),
                ("oi_2h", "/rubik/stat/contracts/open-interest-history", {"period": "2H", "limit": "90"}, 4),
                ("ohlcv", "/market/history-candles", {"bar": "15m", "limit": "17"}, 9),
                ("agressao", "/rubik/stat/taker-volume-contract", {"period": "15m", "limit": "20"}, 3),
                ("long_short", "/rubik/stat/contracts/long-short-account-ratio-contract", {"period": "15m", "limit": "6"}, 2),
            ):
                code, payload = public_json(base + path, {"instId": symbol, **query})
                data = payload.get("data") if isinstance(payload, dict) and payload.get("code") == "0" else []
                records = [stamp for item in data or [] if (stamp := okx_stamp(item, fields, name)) is not None]
                stable = len(set(records)) == len(records)
                windows = {}
                if records and stable and name.startswith("oi_"):
                    last = max(records)
                    tested_hours = (1, 4, 24) if name == "oi_15m" else (168,)
                    windows = {f"{hours // 24}d" if hours > 24 else f"{hours}h":
                               last - hours * 3600000 in records for hours in tested_hours}
                row[name] = {"http": code, "amostras_validas": len(records), "horarios_distintos": stable,
                             "ancoras_de_oi_presentes": windows}
                if code in (401, 403, 429, 451):
                    result["contratos"][asset] = row
                    return result
        result["contratos"][asset] = row
    return result


def okx_stamp(item, fields, name):
    try:
        if isinstance(fields, tuple):
            stamp = int(item[fields[-1]])
            values = [float(item[key]) for key in fields[:-1]]
        elif isinstance(item, list) and len(item) >= fields:
            stamp = int(item[0])
            if name == "ohlcv" and item[8] != "1":
                return None
            values = [float(value) for value in item[1:fields]]
        else:
            return None
        if stamp > 0 and values and all(isfinite(value) for value in values):
            return stamp
    except (IndexError, KeyError, TypeError, ValueError, OverflowError):
        return None


def hyperliquid():
    status, data = public_json("https://api.hyperliquid.xyz/info", post={"type": "metaAndAssetCtxs"})
    result = {"http": status, "contratos": {}}
    if not isinstance(data, list) or len(data) != 2:
        return result
    market, snapshots = data
    for asset in ASSETS:
        item = next((quote for definition, quote in zip(market.get("universe", []), snapshots)
                     if definition.get("name") == asset and not definition.get("isDelisted")), {})
        result["contratos"][asset] = {"listado": bool(item),
                                     "campos_presentes": [key for key in ("funding", "openInterest", "markPx")
                                                          if item.get(key) not in ("", None)]}
    return result


def coinpaprika():
    status, data = public_json("https://api.coinpaprika.com/v1/global")
    fields = ("market_cap_usd", "bitcoin_dominance_percentage", "last_updated")
    return {"http": status, "campos_presentes": [key for key in fields if isinstance(data, dict) and key in data]}


def coinmetrics():
    start = (datetime.now(timezone.utc).date() - timedelta(days=5)).isoformat()
    result = {}
    for asset in ("btc", "eth"):
        status, data = public_json("https://community-api.coinmetrics.io/v4/timeseries/asset-metrics",
                                   {"assets": asset, "metrics": "CapMrktCurUSD", "start_time": start, "page_size": 5})
        rows = data.get("data", []) if isinstance(data, dict) else []
        result[asset] = {"http": status, "capitalizacao_presente": any(
            row.get("asset") == asset and row.get("CapMrktCurUSD") is not None for row in rows)}
    return result


def main():
    sources = (okx, hyperliquid, coinpaprika, coinmetrics)
    with ThreadPoolExecutor(max_workers=len(sources)) as pool:
        result = dict(zip((source.__name__ for source in sources), pool.map(lambda source: source(), sources)))
    output = Path("relatorios/cobertura-fontes-alternativas.json")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=True))


if __name__ == "__main__":
    main()
