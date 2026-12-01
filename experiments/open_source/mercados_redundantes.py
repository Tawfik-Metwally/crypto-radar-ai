"""Consulta uma amostra de endpoints públicos e grava apenas a existência dos campos."""

import json
from concurrent.futures import ThreadPoolExecutor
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
    base = "https://www.okx.com/api/v5/public"
    status, data = public_json(base + "/instruments", {"instType": "SWAP"})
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
            code, payload = public_json(base + "/" + name, {"instId": symbol})
            entries = payload.get("data") if isinstance(payload, dict) else None
            item = entries[0] if entries else {}
            row[name] = {"http": code, "campos_presentes": [key for key in required if item.get(key) not in ("", None)]}
            if code in (401, 403, 429, 451):
                result["contratos"][asset] = row
                return result
        result["contratos"][asset] = row
    return result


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
    status, data = public_json("https://community-api.coinmetrics.io/v4/timeseries/asset-metrics",
                               {"assets": "btc,eth", "metrics": "CapMrktCurUSD", "page_size": 4})
    rows = data.get("data", []) if isinstance(data, dict) else []
    return {"http": status, "ativos_com_capitalizacao": sorted({row["asset"] for row in rows
                                                              if row.get("CapMrktCurUSD") is not None})}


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
