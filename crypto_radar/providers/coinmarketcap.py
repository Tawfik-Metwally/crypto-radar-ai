"""Normalização das métricas globais obtidas pelo SDK oficial da CoinMarketCap."""

from datetime import datetime, timezone
from time import time

from ..coinalyze import finite, nonnegative
from ..market import DAY, floor_period, utc_text


DOCS = "https://coinmarketcap.com/api/documentation/pro-api-reference/global-metrics/"
TERMS = "https://pro.coinmarketcap.com/user-agreement-commercial/"
ENDPOINTS = {
    "global_atual": ("/v1/global-metrics/quotes/latest", "globalmetrics_quotes_latest"),
    "global_historico": ("/v1/global-metrics/quotes/historical", "globalmetrics_quotes_historical"),
    "altcoin_season_atual": ("/v1/altcoin-season-index/latest", "altcoin_season_index_latest"),
    "altcoin_season_historico": ("/v1/altcoin-season-index/historical", "altcoin_season_index_historical"),
    "fear_greed_atual": ("/v3/fear-and-greed/latest", "fearandgreed_latest"),
    "fear_greed_historico": ("/v3/fear-and-greed/historical", "fearandgreed_historical"),
}


def instant(value, upper):
    try:
        if type(value) is int or isinstance(value, str) and value.isdecimal():
            parsed = datetime.fromtimestamp(int(value), timezone.utc)
        else:
            parsed = value if isinstance(value, datetime) else datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.utcoffset() is not None and 0 < parsed.timestamp() <= upper:
            return parsed.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    except (AttributeError, OSError, OverflowError, TypeError, ValueError):
        pass
    return None


def percentage(value):
    return finite(value) and 0 <= value <= 100


def global_row(row, upper):
    quote = row.get("quote", {}).get("USD", {})
    stamp = instant(quote.get("timestamp") or quote.get("last_updated") or row.get("timestamp") or row.get("last_updated"), upper)
    top_stamp = instant(row.get("timestamp") or row.get("last_updated"), upper)
    total, alt = quote.get("total_market_cap"), quote.get("altcoin_market_cap")
    btc, eth = row.get("btc_dominance"), row.get("eth_dominance")
    if not (stamp and nonnegative(total) and total > 0 and percentage(btc) and percentage(eth) and btc + eth <= 100):
        return None
    stable = quote.get("stablecoin_market_cap", row.get("stablecoin_market_cap"))
    volume = quote.get("total_volume_24h")
    alt_ok = nonnegative(alt) and alt <= total
    stable_ok = nonnegative(stable) and stable <= total
    return {"observado_utc": stamp, "dominancia_observada_utc": top_stamp or stamp, "btc_pct": btc, "eth_pct": eth,
            "capitalizacao_global_usd": total, "capitalizacao_altcoins_usd": alt if alt_ok else None,
            "capitalizacao_stablecoins_usd": stable if stable_ok else None,
            "capitalizacao_stablecoins_observada_utc": (stamp if "stablecoin_market_cap" in quote else top_stamp) if stable_ok else None,
            "volume_global_24h_usd": volume if nonnegative(volume) else None,
            "altcoins_pct": 100 * alt / total if alt_ok else None,
            "stablecoins_pct": 100 * stable / total if stable_ok and ("stablecoin_market_cap" in quote or stamp == top_stamp) else None}


def normalize(key, raw, upper):
    if key.startswith("global_"):
        items = (raw if isinstance(raw, list) else raw.get("quotes", [])) if key.endswith("historico") else [raw]
        return [value for row in items if (value := global_row(row, upper))]
    if key.startswith("altcoin_"):
        items = raw.get("points", []) if key.endswith("historico") else [raw]
        value_key = "altcoin_index"
    else:
        items = raw if key.endswith("historico") else [raw]
        value_key = "value"
    points = []
    for row in items:
        stamp = instant(row.get("timestamp") or row.get("snapshot_time") or row.get("update_time"), upper)
        if stamp and percentage(row.get(value_key)):
            points.append({"observado_utc": stamp, "indice": row[value_key]})
    return points


def response_data(response):
    status = response.get("status", {})
    return response.get("data"), {"http": 200, "codigo_api": status.get("error_code"),
                                  "creditos": status.get("credit_count") if nonnegative(status.get("credit_count")) else None}


def sdk_request(method, CMCError, *, received=None, **params):
    try:
        return response_data(method(**params).to_dict())
    except CMCError as error:
        body = getattr(error, "body", None)
        code = body.get("status", {}).get("error_code") if isinstance(body, dict) and isinstance(body.get("status"), dict) else None
        return None, {"http": error.status_code, "codigo_api": code if str(code).isdigit() else None,
                      "erro_tipo": type(error).__name__}
    except (AttributeError, KeyError, TypeError, ValueError, OSError) as error:
        if not received:
            return None, {"http": None, "erro_tipo": type(error).__name__}
        http, payload = received[0]
        data, receipt = response_data(payload)
        shape = "data.quotes" if isinstance(data, dict) and isinstance(data.get("quotes"), list) else (
            "data[]" if isinstance(data, list) else "AUSENTE OU INCOMPATÍVEL")
        evidence = {**receipt, "http": http, "formato_resposta": shape, "erro_modelo_sdk": type(error).__name__}
        if http == 200 and receipt["codigo_api"] in (0, "0", None) and shape != "AUSENTE OU INCOMPATÍVEL":
            return data, {**evidence, "leitura": "JSON DO MESMO PEDIDO SDK"}
        return None, evidence


def quota(data):
    plan, usage = data["plan"], data["usage"]
    return {"limite_mes": plan.get("credit_limit_monthly"), "limite_minuto": plan.get("rate_limit_minute"),
            "creditos_mes_restantes": usage["current_month"].get("credits_left"),
            "creditos_dia_restantes": usage["current_day"].get("credits_left"),
            "requisicoes_minuto_restantes": usage["current_minute"].get("requests_left")}


def collect(as_of, secret, allowed):
    report = {"fonte": "CoinMarketCap", "atribuicao": "CoinMarketCap.com", "documentacao": DOCS, "termos": TERMS,
              "escopo": "MERCADO GLOBAL COBERTO PELA COINMARKETCAP", "referencia_utc": utc_text(as_of),
              "estado": "FONTE INDISPONÍVEL", "autorizacao": "AUTORIZADA" if allowed else "PENDENTE",
              "modo_consulta": "PRO" if secret else "AVALIAÇÃO SEM CHAVE", "series": {}}
    wire_history = []

    def remember_history(response):
        # O SDK v6 exige campos que podem faltar na resposta 200 desta rota.
        if response.request.url.path.rstrip("/").endswith(ENDPOINTS["global_historico"][0]):
            response.read()
            try:
                payload = response.json()
            except ValueError:
                payload = {}
            if not isinstance(payload, dict):
                payload = {}
            if not isinstance(payload.get("status", {}), dict):
                payload = {**payload, "status": {}}
            wire_history[:] = [(response.status_code, payload)]

    try:
        from coinmarketcap import CMCError, CoinMarketCap

        client = CoinMarketCap(api_key=secret, environment="pro" if secret else "public", timeout=7, max_retries=0,
                               event_hooks={"response": [remember_history]})
    except (ImportError, TypeError, ValueError) as error:
        return {**report, "motivo": "SDK INDISPONÍVEL", "erro_tipo": type(error).__name__}

    with client:
        if secret:
            data, receipt = sdk_request(client.tools.key_info, CMCError)
            report["verificacao_cota"] = receipt
            try:
                report["cota"] = remaining = quota(data)
            except (KeyError, TypeError, AttributeError):
                return {**report, "motivo": "COTA NÃO VERIFICADA"}
            needed = (remaining["creditos_mes_restantes"], remaining["requisicoes_minuto_restantes"])
            daily = remaining["creditos_dia_restantes"]
            if any(not nonnegative(left) or left < len(ENDPOINTS) for left in needed) or (
                    daily is not None and (not nonnegative(daily) or daily < len(ENDPOINTS))):
                return {**report, "motivo": "COTA DISPONÍVEL INSUFICIENTE"}
        params = {"global_historico": {"count": 91, "interval": "daily"}, "altcoin_season_historico": {"timeframe": "90d"},
                  "fear_greed_historico": {"limit": 90}}
        halted = None
        for key, (route, method) in ENDPOINTS.items():
            data, receipt = None, {}
            if key == "global_historico" and not secret:
                receipt = {"motivo": "CHAVE AUSENTE"}
            elif halted:
                receipt = {"motivo": f"INTERROMPIDO APÓS HTTP {halted}"}
            else:
                data, receipt = sdk_request(getattr(client.global_metrics, method), CMCError,
                    received=wire_history if key == "global_historico" else None, **params.get(key, {}))
                wire_history.clear()
                if receipt.get("http") in (401, 429, 451):
                    halted = receipt["http"]
            try:
                upper = floor_period(as_of, DAY) - 1 if key == "global_historico" else max(as_of, int(time()))
                points = normalize(key, data, upper) if data is not None else []
            except (AttributeError, KeyError, TypeError, ValueError):
                points = []
                receipt["motivo"] = "RESPOSTA INCOMPATÍVEL"
            points.sort(key=lambda row: row["observado_utc"])
            if key == "global_historico":
                points = points[-90:]
            entry = {"endpoint": route, **receipt, "coletado": data is not None, "validado": bool(points),
                     "observacoes_validadas": len(points), "exportado": bool(points and allowed),
                     "primeiro_utc": points[0]["observado_utc"] if points else None,
                     "ultimo_utc": points[-1]["observado_utc"] if points else None}
            if points and allowed:
                entry["observacoes"] = points
            report["series"][key] = entry
    count = sum(row["validado"] for row in report["series"].values())
    if count:
        report["estado"] = "COBERTURA VALIDADA" if count == len(ENDPOINTS) else "COBERTURA PARCIAL"
    report["creditos_consumidos"] = sum(row.get("creditos") or 0 for row in report["series"].values())
    return report
