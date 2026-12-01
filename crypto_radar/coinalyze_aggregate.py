"""Agrega uma amostra identificada de perpétuos para análise spot."""

from concurrent.futures import ThreadPoolExecutor
from functools import partial
from math import fsum

from .coinalyze import ASSETS, DAY, DOCS, STEP, Client, aggression, verify
from .market import utc_text
from .providers.funding import CALIBRATION, funding_interval


MAX_SKEW = 120


def observations(data, fields, step):
    return {stamp + step: {field: row[field] for field in fields} for stamp, row in sorted(data.items())}


def store_contract(contract, quality, series, payloads, stop):
    instrument = contract["id"]
    snapshots = {}
    for name in ("oi_atual_usd", "funding_atual", "funding_previsto"):
        if quality[name]["validado"]:
            source = payloads[name][0][instrument]
            snapshots[name] = (source["update"] / 1000, source["value"])
    flow = {stamp + STEP: {"delta_base": 2 * row["bv"] - row["v"]}
            for stamp, row in sorted(series["ohlcv"].items()) if aggression(row)
            and contract["agressor_anunciado"] and contract["unidade_oi_liq_vol"] == "BASE_ASSET"}
    return {"contrato": instrument, "exchange": contract["exchange"], "cotacao": contract["cotacao"],
            "instrumento_exchange": contract["instrumento"],
            "fim_esperado_utc": utc_text(stop), "snapshots": snapshots,
            "oi_usd": observations(series["oi_usd_15m"], ("c",), STEP),
            "funding_nativo": observations(series["funding_historico"], ("c",), DAY),
            "delta_base": flow,
            "liq_usd": observations(series["liquidacoes"], ("l", "s"), STEP),
            "long_short": observations(series["long_short"], ("l", "s", "r"), STEP)}


def synchronized(rows):
    if not rows:
        return {}
    latest = max(stamp for stamp, _ in rows.values())
    return {exchange: (stamp, value) for exchange, (stamp, value) in rows.items() if latest - stamp <= MAX_SKEW}


def weighted(rows, total_oi):
    weight = fsum(oi for _, oi in rows.values())
    participation = 100 * weight / total_oi if total_oi else None
    return {"valor_pct_8h_estimado": fsum(rate * oi for rate, oi in rows.values()) / weight if weight else None,
            "exchanges": sorted(rows), "oi_elegivel_usd": weight,
            "participacao_no_oi_observado_pct": participation,
            "representatividade": ("INDISPONÍVEL" if not weight or participation is None else "MINORIA DO OI OBSERVADO" if participation <= 50
                                    else "MAIORIA DO OI OBSERVADO"), "escopo": "AMOSTRA DE PERPÉTUOS"}


def by_time(rows, key):
    values = {}
    for contract in rows:
        for stamp, value in contract[key].items():
            values.setdefault(stamp, {})[contract["exchange"]] = value
    return values


def oi_changes(series, stop):
    changes = {}
    for hours in (1, 4, 24, 168):
        current, previous = series.get(stop, {}), series.get(stop - hours * 3600, {})
        matched = current.keys() & previous.keys()
        baseline = fsum(previous[venue]["c"] for venue in matched)
        changes[f"{hours}h"] = {"exchanges": sorted(matched), "fim_exclusivo_utc": utc_text(stop),
                                "variacao_pct": 100 * (fsum(current[v]["c"] for v in matched) / baseline - 1) if baseline else None}
    return changes


def current_funding(rows, current_oi, total):
    funding = {}
    for name in ("funding_atual", "funding_previsto"):
        values = {}
        rejected = {}
        for row in rows:
            rate = row["snapshots"].get(name)
            interest = current_oi.get(row["exchange"])
            interval = row["intervalo_funding"]
            if rate and interest and interval and abs(rate[0] - interest[0]) <= MAX_SKEW:
                values[row["exchange"]] = (rate[0], (rate[1] * 480 / interval["minutos"], interest[1]))
            else:
                reason = "SEM SNAPSHOT DE FUNDING" if not rate else "SEM OI SINCRONIZADO" if not interest else (
                    "INTERVALO NÃO CONFIRMADO" if not interval else "FUNDING E OI FORA DA JANELA DE 120S")
                rejected[row["exchange"]] = reason
        eligible = {venue: value for venue, (_, value) in synchronized(values).items()}
        rejected.update({venue: "FORA DA JANELA COMUM DO FUNDING" for venue in values.keys() - eligible.keys()})
        funding[name] = {**weighted(eligible, total), "exclusoes": rejected}
    return funding


def funding_history(rows, series):
    historical_funding = []
    funding_days = {stamp for row in rows for stamp in row["funding_nativo"]}
    for stamp in sorted(funding_days):
        values = {}
        for row in rows:
            rate = row["funding_nativo"].get(stamp)
            interest = row["oi_usd"].get(stamp)
            interval = row["intervalo_funding"]
            if (rate and interest and interval and interval["historico"]
                    and interval.get("historico_desde", 0) <= stamp - DAY
                    and stamp <= interval.get("historico_ate", stamp)):
                values[row["exchange"]] = rate["c"] * 480 / interval["minutos"], interest["c"]
        if values:
            historical_funding.append({"fim_exclusivo_utc": utc_text(stamp),
                                       **weighted(values, fsum(row["c"] for row in series.get(stamp, {}).values()))})
    return historical_funding


def flow_history(rows, key, fields):
    return [{"fim_exclusivo_utc": utc_text(stamp), "exchanges": sorted(entries),
             **{label: fsum(value[field] for value in entries.values()) for field, label in fields}}
            for stamp, entries in sorted(by_time(rows, key).items())]



def cvd_window(rows, stop, hours):
    start = stop - hours * 3600
    window = range(start + STEP, stop + STEP, STEP)
    samples = {row["exchange"]: fsum(row["delta_base"][stamp]["delta_base"] for stamp in window)
               for row in rows if all(stamp in row["delta_base"] for stamp in window)}
    return {"delta_base": fsum(samples.values()) if samples else None, "ancora_utc": utc_text(start),
            "fim_exclusivo_utc": utc_text(stop), "exchanges": sorted(samples)}


def exchange_details(rows, current_oi, total):
    per_exchange = []
    translations = {"oi_usd": {"c": "oi_usd"}, "funding_nativo": {"c": "taxa_nativa"},
                    "delta_base": {"delta_base": "delta_base"}, "liq_usd": {"l": "longs_usd", "s": "shorts_usd"},
                    "long_short": {"l": "long", "s": "short", "r": "razao"}}
    for row in rows:
        snapshots = {name: {"observado_utc": utc_text(stamp), "valor": value,
                            "unidade": "USD" if name == "oi_atual_usd" else "taxa percentual nativa Coinalyze"}
                     for name, (stamp, value) in row["snapshots"].items()}
        per_exchange.append({"exchange": row["exchange"], "contrato": row["contrato"], "cotacao": row["cotacao"],
                             "intervalo_funding": row["intervalo_funding"],
                             "diagnostico_intervalo": row.get("diagnostico_intervalo", {}),
                             "snapshots": snapshots, "participacao_oi_amostra_pct":
                             100 * current_oi[row["exchange"]][1] / total if total and row["exchange"] in current_oi else None,
                             "series": {key: [{"fim_exclusivo_utc": utc_text(stamp),
                                               **{label: values[field] for field, label in fields.items()}}
                                              for stamp, values in row[key].items()] for key, fields in translations.items()}})
    return per_exchange


def describe_asset(rows, catalog, now):
    stop = now - now % STEP
    current_oi = synchronized({row["exchange"]: row["snapshots"]["oi_atual_usd"] for row in rows
                               if "oi_atual_usd" in row["snapshots"]})
    total = fsum(value for _, value in current_oi.values())
    series = by_time(rows, "oi_usd")
    oi_history = [{"fim_exclusivo_utc": utc_text(stamp), "oi_usd": fsum(row["c"] for row in entries.values()),
                   "exchanges": sorted(entries)} for stamp, entries in sorted(series.items())]
    return {"escopo": "AMOSTRA DE PERPÉTUOS", "proporcao_do_mercado_global_pct": None,
            "exchanges_no_catalogo": sorted({item["exchange"] for item in catalog}),
            "exchanges_selecionadas": [row["exchange"] for row in rows],
            "oi_atual_amostra_usd": total if current_oi else None, "exchanges_oi_atual": sorted(current_oi),
            "oi_historico_15m": oi_history, "variacoes_oi": oi_changes(series, stop),
            **current_funding(rows, current_oi, total), "funding_historico_ponderado_diario": funding_history(rows, series),
            "cvd_futures_4h": cvd_window(rows, stop, 4), "cvd_futures_1h": cvd_window(rows, stop, 1),
            "delta_futures_15m": flow_history(rows, "delta_base", (("delta_base", "delta_base"),)),
            "liquidacoes_15m": flow_history(rows, "liq_usd", (("l", "longs_usd"), ("s", "shorts_usd"))),
            "long_short_agregado": None,
            "motivo_long_short": "A API entrega proporções por contrato sem os denominadores de contas para consolidar.",
            "por_exchange": exchange_details(rows, current_oi, total)}


def collect(as_of, secret, *, client=None):
    base = {"fonte": "Coinalyze", "documentacao": DOCS, "referencia_utc": utc_text(as_of),
            "atribuicao": "Dados fornecidos pela Coinalyze", "referencia_normalizacao_funding": CALIBRATION,
            "metodologia_funding": "Estimativa em % por 8h para contratos com intervalo confirmado ou calibrado. Histórico usa a interseção dos fechamentos diários de funding e OI.",
            "escopo": "Um perpétuo por exchange e ativo. Kraken é fornecida separadamente. Lacunas de liquidação não viram zeros."}
    if not secret and client is None:
        return {**base, "estado": "CHAVE AUSENTE", "ativos": {}}
    contracts = []

    def receive(contract, quality, series, payloads, stop):
        contracts.append((contract["ativo"], store_contract(contract, quality, series, payloads, stop)))

    proof = verify(client or Client(secret), as_of, 3, numeric_contract=receive)
    with ThreadPoolExecutor(max_workers=4) as pool:
        for (_, row), interval in zip(contracts, pool.map(partial(funding_interval, as_of=as_of), [row for _, row in contracts])):
            row["intervalo_funding"] = interval
    assets = {asset: describe_asset([row for token, row in contracts if token == asset],
                                   proof["catalogo"].get(asset, ()), as_of) for asset in ASSETS}
    contracts_meta = proof["contratos"]
    for row in contracts_meta.values():
        for metric in row["metricas"].values():
            metric.pop("valor_armazenado", None)
            metric.pop("valor_acessivel_ia", None)
    return {**base, "estado": proof["estado"], "ativos": assets,
            "requisicoes": proof["requisicoes"], "qualidade_por_contrato": contracts_meta}
