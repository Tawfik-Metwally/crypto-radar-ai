"""Verifica a API Coinalyze. Persiste metadados, cobertura e latência, sem valores de mercado."""

import argparse
import json
import os
import re
from collections import deque
from math import fsum, isclose, isfinite
from pathlib import Path
from time import monotonic, sleep, time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener


BASE = "https://api.coinalyze.net/v1"
DOCS = BASE + "/doc/"
ASSETS = ("BTC", "ETH", "PENDLE", "FET")
STEP = 900
DAY = 86400
UNITS = {"BASE_ASSET", "QUOTE_ASSET", "CONTRACTS"}
EXCHANGES = ("binance", "bybit", "okx", "hyperliquid", "kraken")


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class Client:
    def __init__(self, secret):
        self.opener = build_opener(NoRedirect())
        self.secret = secret
        self.slots = deque()
        self.cooldown = 0.0
        self.stop_status = None
        self.exchanges = None

    def reserve(self, cost, deadline=None):
        # Um símbolo equivale a uma consulta. Os 4 slots restantes são margem para jitter.
        if deadline is not None and monotonic() >= deadline:
            return False
        while self.slots and len(self.slots) + cost > 36:
            delay = self.slots[0] + 60.1 - monotonic()
            if deadline is not None and monotonic() + max(delay, 0) >= deadline:
                return False
            if delay > 0:
                sleep(delay)
            while self.slots and monotonic() - self.slots[0] >= 60:
                self.slots.popleft()
        self.slots.extend([monotonic()] * cost)
        return True

    def __call__(self, endpoint, query, *, deadline=None):
        if endpoint == "exchanges" and self.exchanges is not None:
            return {"endpoint": endpoint, "http": 200, "custo_em_simbolos": 0, "cache_execucao": True}, self.exchanges
        cost = len(query["symbols"].split(",")) if "symbols" in query else 1
        if self.stop_status is not None:
            return {"endpoint": endpoint, "http": None, "custo_em_simbolos": 0,
                    "interrompido_apos_http": self.stop_status, "latencia_ms": None, "retry_after_s": None}, None
        remaining = self.cooldown - monotonic()
        if deadline is not None and monotonic() + max(remaining, 0) >= deadline:
            return {"endpoint": endpoint, "http": None, "custo_em_simbolos": 0, "motivo": "ORÇAMENTO DE TEMPO"}, None
        if remaining > 0:
            sleep(remaining)
        if not self.reserve(cost, deadline):
            return {"endpoint": endpoint, "http": None, "custo_em_simbolos": 0, "motivo": "ORÇAMENTO DE TEMPO"}, None
        start = monotonic()
        address = f"{BASE}/{endpoint}" + ("?" + urlencode(query) if query else "")
        req = Request(address, headers={"api_key": self.secret, "Accept": "application/json"})
        code, payload, retry_after = None, None, None
        try:
            timeout = 12 if deadline is None else max(0.1, min(12, deadline - start))
            with self.opener.open(req, timeout=timeout) as response:
                code = response.status
                payload = json.load(response)
                if endpoint == "exchanges" and isinstance(payload, list):
                    self.exchanges = payload
        except HTTPError as error:
            code = error.code
            retry = error.headers.get("Retry-After", "") if error.headers else ""
            if retry.isdecimal() and len(retry) <= 5:
                retry_after = int(retry)
            if code == 429:
                if retry_after is not None and retry_after > 60:
                    self.stop_status = code
                else:
                    self.cooldown = monotonic() + (retry_after if retry_after is not None else 60)
            elif code in (401, 403, 451):
                self.stop_status = code
        except (OSError, ValueError, URLError):
            pass  # Corpos de erro, query, cabeçalhos e credenciais ficam fora dos logs.
        return {"endpoint": endpoint, "http": code, "custo_em_simbolos": cost,
                "latencia_ms": round(1000 * (monotonic() - start)), "retry_after_s": retry_after}, payload


def finite(value):
    return type(value) in (int, float) and isfinite(value)


def nonnegative(value):
    return finite(value) and value >= 0


def candle_values(item, domain):
    return (all(domain(item.get(k)) for k in ("o", "h", "l", "c"))
            and item["l"] <= min(item["o"], item["c"]) <= max(item["o"], item["c"]) <= item["h"])


def aggression(item):
    return (nonnegative(item.get("v")) and nonnegative(item.get("bv"))
            and item["bv"] <= item["v"])


def ratio_fields(item):
    long, short, ratio = (item.get(k) for k in ("l", "s", "r"))
    if not all(nonnegative(x) for x in (long, short, ratio)):
        return False
    total = long + short
    return ((isclose(total, 100, abs_tol=0.15) or isclose(total, 1, abs_tol=0.005))
            and short > 0 and isclose(ratio, long / short, rel_tol=0.04, abs_tol=0.003))


def metric(collected, valid, reason=None, **fields):
    return {"coletado": bool(collected), "validado": bool(valid), "valor_armazenado": False,
            "valor_acessivel_ia": False, "motivo": reason, **fields}


def history(rows, start, stop, step, predicate, unit):
    included = {}
    invalid = duplicates = 0
    for row in rows:
        ts = row.get("t")
        if type(ts) is not int:
            invalid += 1
            continue
        if not start <= ts < stop:
            continue
        if ts % step or not predicate(row):
            invalid += 1
            continue
        if ts in included and row != included[ts]:
            duplicates += 1
        included[ts] = row
    if duplicates:
        included = {}
    previous = sorted(included)
    latest = previous[-1] if previous else None
    missing = sum((b - a) // step - 1 for a, b in zip(previous, previous[1:]))
    valid = bool(included and not invalid and latest == stop - step)
    return metric(rows, valid, None if valid else "Amostra ausente, atrasada ou inválida.",
                  amostras_validas=len(included), primeira=previous[0] if previous else None, ultima=latest,
                  cobertura_interna_lacunas=missing, invalidos=invalid, conflitos=duplicates,
                  atraso_segundos=None if latest is None else stop - (latest + step), unidade=unit), included


def variations(values, stop, hours, unit):
    last = stop - STEP
    anchor = last - hours * 3600
    older, latest = values.get(anchor), values.get(last)
    calculable = older is not None and latest is not None and older["c"] > 0
    change = 100 * (latest["c"] / older["c"] - 1) if calculable else None
    valid = finite(change)
    return metric(older is not None and latest is not None, valid, None if valid else "Falta um fechamento UTC ou a base é zero.",
                  inicio_utc_epoch=anchor + STEP, fim_utc_epoch=stop, unidade="%", base_calculo=unit)


def cvd(values, stop, flag, unit):
    matched = [values.get(key) for key in range(stop - 4 * 3600, stop, STEP)]
    valid = flag is True and unit in UNITS and all(bar and aggression(bar) for bar in matched)
    if valid:
        valid = finite(fsum(2 * bar["bv"] - bar["v"] for bar in matched))
    return metric(any(bar is not None and "bv" in bar for bar in matched), valid,
                  None if valid else "Agressão ausente, unidade ambígua ou falta de cobertura contínua da janela.",
                  unidade=unit, metodo="Soma de 2 × bv − v, em 16 candles fechados de 15min",
                  inicio_utc_epoch=stop - 4 * 3600, fim_utc_epoch=stop)


def current(row, observed, unit, predicate):
    value = row.get("value")
    stamp = row.get("update")
    age = observed - stamp / 1000 if type(stamp) is int else None
    valid = predicate(value) and age is not None and -60 <= age <= 900
    return metric(value is not None, valid, None if valid else "Valor ausente, inválido ou snapshot fora da janela.",
                  unidade=unit, fonte_atualizou_em_ms=stamp if type(stamp) is int else None,
                  idade_segundos=round(age, 3) if age is not None else None)


def catalog(markets, exchanges, count):
    names = {row["code"]: row["name"] for row in exchanges if isinstance(row, dict) and "code" in row and "name" in row}
    by_asset = {}
    selected = []
    for asset in ASSETS:
        candidates = [row for row in markets if isinstance(row, dict) and row.get("base_asset") == asset
                      and row.get("is_perpetual") is True and isinstance(row.get("symbol"), str)
                      and re.fullmatch(r"[A-Za-z0-9_.:-]{1,100}", row["symbol"])
                      and isinstance(row.get("exchange"), str)]
        by_asset[asset] = []

        def rank(row):
            name = names.get(row["exchange"], row["exchange"]).lower()
            priority = next((i for i, exchange in enumerate(EXCHANGES) if exchange in name), len(EXCHANGES))
            return priority, row.get("margined") != "STABLE", row.get("quote_asset") != "USDT", row["symbol"]

        chosen = set()
        for row in sorted(candidates, key=rank):
            exchange = row["exchange"]
            entry = {"id": row["symbol"], "instrumento": row.get("symbol_on_exchange"),
                     "exchange": names.get(exchange, exchange), "ativo": asset, "cotacao": row.get("quote_asset"),
                     "margem": row.get("margined"), "unidade_oi_liq_vol": row.get("oi_lq_vol_denominated_in"),
                     "ohlcv_anunciado": row.get("has_ohlcv_data") is True,
                     "agressor_anunciado": row.get("has_buy_sell_data") is True,
                     "long_short_anunciado": row.get("has_long_short_ratio_data") is True,
                     "selecionado_para_prova": exchange not in chosen and len(chosen) < count}
            by_asset[asset].append(entry)
            if entry["selecionado_para_prova"]:
                selected.append(entry)
                chosen.add(exchange)
    return by_asset, selected


def by_symbol(data):
    seen, duplicate = {}, set()
    for item in data if isinstance(data, list) else []:
        if isinstance(item, dict) and isinstance(item.get("symbol"), str):
            key = item["symbol"]
            if key in seen:
                duplicate.add(key)
            seen[key] = item
    return {key: item for key, item in seen.items() if key not in duplicate}


def verify(client, now, count, *, numeric_contract=None):
    result = {"versao": 1, "fonte": DOCS, "referencia_utc_epoch": now, "estado": "INCONCLUSIVO",
              "modo": "SOMENTE METADADOS", "contratos": {}, "catalogo": {}, "requisicoes": []}

    def fetch(endpoint, **params):
        receipt, data = client(endpoint, params)
        result["requisicoes"].append(receipt)
        return data

    markets = fetch("future-markets")
    if not isinstance(markets, list):
        return result
    exchanges = fetch("exchanges")
    if not isinstance(exchanges, list):
        return result
    result["catalogo"], selected = catalog(markets, exchanges, count)
    if not selected:
        return result
    if numeric_contract is not None:
        selected = [row for row in selected if row["exchange"].lower() != "kraken"]
    if not selected:
        return result
    symbols = ",".join(row["id"] for row in selected)
    stop = now - now % STEP
    start = stop - 8 * DAY
    today = now - now % DAY
    intraday = {"symbols": symbols, "interval": "15min", "from": start, "to": stop - 1}
    daily = {"symbols": symbols, "interval": "daily", "from": today - 90 * DAY, "to": today - 1}
    queries = {
        "funding_atual": ("funding-rate", {"symbols": symbols}),
        "funding_previsto": ("predicted-funding-rate", {"symbols": symbols}),
        "oi_atual": ("open-interest", {"symbols": symbols}),
        "oi_atual_usd": ("open-interest", {"symbols": symbols, "convert_to_usd": "true"}),
        "oi_15m": ("open-interest-history", intraday),
        "oi_usd_15m": ("open-interest-history", {**intraday, "convert_to_usd": "true"}),
        "funding_historico": ("funding-rate-history", daily),
        "funding_previsto_historico": ("predicted-funding-rate-history", daily),
        "liquidacoes": ("liquidation-history", intraday),
        "long_short": ("long-short-ratio-history", intraday),
        "ohlcv": ("ohlcv-history", intraday)}
    if numeric_contract is not None:
        queries["liquidacoes"] = ("liquidation-history", {**intraday, "convert_to_usd": "true"})
        for probe_only in ("oi_atual", "oi_15m", "funding_previsto_historico"):
            del queries[probe_only]
    payloads = {}
    for key, (endpoint, params) in queries.items():
        payloads[key] = (by_symbol(fetch(endpoint, **params)), int(time()))
    for contract in selected:
        key = contract["id"]
        unit = contract["unidade_oi_liq_vol"]
        measurements = {}
        for name in ("funding_atual", "funding_previsto", "oi_atual", "oi_atual_usd"):
            if name not in payloads:
                continue
            data, observed = payloads[name]
            funding = name.startswith("funding")
            measurements[name] = current(data.get(key, {}), observed,
                                         "%" if funding else "USD" if name.endswith("_usd") else unit,
                                         finite if funding else nonnegative)
        specs = {
            "oi_15m": (lambda row: unit in UNITS and candle_values(row, nonnegative), unit),
            "oi_usd_15m": (lambda row: candle_values(row, nonnegative), "USD"),
            "liquidacoes": (lambda row: unit in UNITS and all(nonnegative(row.get(k)) for k in ("l", "s")),
                            "USD" if numeric_contract else unit),
            "long_short": (ratio_fields, "razão e %"),
            "ohlcv": (lambda row: candle_values(row, lambda v: finite(v) and v > 0) and nonnegative(row.get("v")), unit),
            "funding_historico": (lambda row: candle_values(row, finite), "taxa nativa, escala histórica pendente"),
            "funding_previsto_historico": (lambda row: candle_values(row, finite), "taxa nativa, escala histórica pendente")}
        accepted = {}
        for name, (predicate, dimension) in specs.items():
            if name not in payloads:
                continue
            historical_funding = name.startswith("funding")
            lower, upper, step = (daily["from"], today, DAY) if historical_funding else (start, stop, STEP)
            raw = payloads[name][0].get(key, {}).get("history")
            measurements[name], accepted[name] = history(
                [row for row in raw if isinstance(row, dict)] if isinstance(raw, list) else [],
                lower, upper, step, predicate, dimension)
        for series in ("oi_15m", "oi_usd_15m"):
            if series not in accepted:
                continue
            measurements[series]["variacoes"] = {label: variations(accepted[series], stop, hours,
                                                                     measurements[series]["unidade"])
                                                    for label, hours in (("1h", 1), ("4h", 4), ("24h", 24), ("7d", 168))}
        synced = accepted.get("oi_15m", {}).keys() & accepted["oi_usd_15m"].keys()
        comparable = sorted(synced & accepted["ohlcv"].keys())[-4:]
        checks = []
        if unit == "BASE_ASSET" and contract["cotacao"] in ("USD", "USDT", "USDC"):
            for stamp in comparable:
                expected = accepted["oi_15m"][stamp]["c"] * accepted["ohlcv"][stamp]["c"]
                observed = accepted["oi_usd_15m"][stamp]["c"]
                if expected > 0:
                    checks.append(isclose(observed, expected, rel_tol=0.15))
        measurements["unidades_oi"] = {"unidade_catalogo": unit, "horarios_em_comum": len(synced),
                                         "usd_documentado_e_recebido": bool(synced and unit in UNITS),
                                         "comparacoes_oi_base_vezes_preco": len(checks),
                                         "comparacoes_dentro_da_margem_de_15pct": sum(checks),
                                         "conversao_base_por_contrato": "NÃO VERIFICADA"}
        measurements["cvd_futures_4h"] = cvd(accepted["ohlcv"], stop, contract["agressor_anunciado"], unit)
        measurements["volume_comprador"] = metric(
            any("bv" in row for row in accepted["ohlcv"].values()),
            contract["agressor_anunciado"] and bool(accepted["ohlcv"]) and
            all(aggression(row) for row in accepted["ohlcv"].values()), unidade=unit)
        if numeric_contract is not None:
            numeric_contract(contract, measurements, accepted, payloads, stop)
        result["contratos"][key] = {**contract, "metricas": measurements}
    tested = {row["ativo"] for row in result["contratos"].values()
              if any(measurement.get("validado") for measurement in row["metricas"].values())}
    result["estado"] = "PROVA EXECUTADA" if tested == set(ASSETS) else "COBERTURA PARCIAL"
    result["ativos_com_alguma_metrica_validada"] = sorted(tested)
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--saida", type=Path, default=Path("relatorios/coinalyze-cobertura.json"))
    parser.add_argument("--max-exchanges-por-ativo", type=int, choices=(1, 2, 3, 4), default=2)
    args = parser.parse_args()
    secret = os.getenv("COINALYZE_API_KEY")
    report = (verify(Client(secret), int(time()), args.max_exchanges_por_ativo) if secret
              else {"fonte": DOCS, "estado": "CHAVE AUSENTE", "modo": "SOMENTE METADADOS",
                    "contratos": {}, "requisicoes": []})
    args.saida.parent.mkdir(parents=True, exist_ok=True)
    args.saida.write_text(json.dumps(report, ensure_ascii=False, allow_nan=False, indent=2) + "\n", encoding="utf-8")
    print(f"Coinalyze: {report['estado']}, {len(report['contratos'])} contratos no relatório.")
    return int(report["estado"] != "PROVA EXECUTADA")


if __name__ == "__main__":
    raise SystemExit(main())
