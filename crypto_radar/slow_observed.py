"""L5 descriptive projection of existing FULL context, not a PIT reconstruction."""
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation, localcontext


def day(value):
    if type(value) is not str or len(value) != 10:
        raise ValueError("NA_DATA")
    result = date.fromisoformat(value)
    if result.isoformat() != value:
        raise ValueError("NA_DATA")
    return result


def stamp(value):
    if type(value) is not str or len(value) != 20 or not value.endswith("Z"):
        raise ValueError("NA_RELOGIO")
    result = datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    if result.strftime("%Y-%m-%dT%H:%M:%SZ") != value:
        raise ValueError("NA_RELOGIO")
    return result


def decimal(value):
    if type(value) not in (int, float, Decimal):
        raise ValueError("NA_VALOR")
    result = Decimal(str(value))
    if not result.is_finite() or abs(result) > Decimal("1e30"):
        raise ValueError("NA_VALOR")
    return result


def render(value):
    return format(value, "f") if value is not None else None


def field(row, key, *, nonnegative=False, integral=False):
    try:
        value = decimal(row.get(key))
        if nonnegative and value < 0 or integral and value != value.to_integral_value():
            raise ValueError("NA_VALOR")
        return value
    except (ValueError, TypeError, InvalidOperation, OverflowError):
        return None


def unique_rows(rows, key, cut, limit):
    if type(rows) is not list or len(rows) > limit:
        raise ValueError("NA_COBERTURA")
    indexed = {}
    for row in rows:
        d = day(row[key])
        if d > cut.date() or d in indexed:
            raise ValueError("NA_DATA_OU_DUPLICATA")
        indexed[d] = row
    return sorted(indexed.items())


def na(reason="NA_FONTE_OU_COBERTURA"):
    return {"estado": reason, "dados": None}


def etf(source, cut):
    if source.get("estado") != "DISPONÍVEL" or source.get("fonte") != "The Commoner Bitcoin ETF Tracker by TFTC" or source.get("licenca") != "https://creativecommons.org/licenses/by/4.0/" or source.get("link_fonte") != "https://www.tftc.io/bitcoin-etf-flows":
        return na()
    published = stamp(source["publicado_utc"])
    if published > cut:
        return na("NA_CAUSALIDADE")
    rows = unique_rows(source["sessoes"], "sessao", cut, 100)
    if not rows or rows[-1][0] > published.date():
        return na("NA_CAUSALIDADE")
    last = rows[-5:]
    flows = [field(row, "fluxo_liquido_usd") for _, row in last]
    valid = [v for v in flows if v is not None]
    if not valid:
        return na("NA_ENTRADA_INVALIDA")
    return {"estado": "OBSERVADO_REVISAO_ATUAL" if len(valid) == len(flows) else "PARCIAL", "fonte": source["fonte"],
            "licenca": source["licenca"], "link_fonte": source["link_fonte"],
            "publicacao_feed_declarada_utc": source["publicado_utc"],
            "dados": {"datas_recebidas": [d.isoformat() for d, _ in last],
                      "ultimo_fluxo_usd": render(flows[-1]),
                      "soma_5_sessoes_recebidas_usd": render(sum(valid)) if len(valid) == len(flows) == 5 else None,
                      "sessao_positiva_count": sum(v > 0 for v in valid),
                      "sessao_negativa_count": sum(v < 0 for v in valid),
                      "sessao_zero_count": sum(v == 0 for v in valid),
                      "sessao_na_count": len(flows) - len(valid)},
            "cobertura_calendario": "NA_CALENDARIO_E_MEMBROS", "flow_aum_pct": None}


def macro(source, cut):
    if source.get("estado") != "DISPONÍVEL" or source.get("fonte") not in ("Federal Reserve Board H.15", "Federal Reserve Board via FRED"):
        return na()
    rows = unique_rows(source["observacoes"], "dia", cut, 30)
    if not rows:
        return na()
    d, last = rows[-1]
    two, ten = field(last, "tesouro_2a_pct"), field(last, "tesouro_10a_pct")
    prior = field(rows[-2][1], "tesouro_10a_pct") if len(rows) >= 2 else None
    if two is None and ten is None:
        return na("NA_ENTRADA_INVALIDA")
    links = (["https://www.federalreserve.gov/datadownload/Download.aspx?rel=H15"]
             if source["fonte"] == "Federal Reserve Board H.15" else
             ["https://fred.stlouisfed.org/series/DGS2", "https://fred.stlouisfed.org/series/DGS10"])
    return {"estado": "OBSERVADO_REVISAO_ATUAL" if None not in (two, ten, prior) else "PARCIAL", "fonte": source["fonte"],
            "links_fonte": links, "publicacao_individual_utc": None,
            "dados": {"dia": d.isoformat(), "dia_anterior_recebido": rows[-2][0].isoformat() if prior is not None else None,
                      "tesouro_2a_pct": render(two), "tesouro_10a_pct": render(ten),
                      "inclinacao_pp": render(ten-two) if None not in (two, ten) else None, "variacao_10a_bps": render(100*(ten-prior)) if None not in (ten, prior) else None}}


def onchain(source, cut):
    if source.get("estado") != "DISPONÍVEL" or source.get("fonte") != "Coin Metrics Community API" or source.get("licenca") != "https://creativecommons.org/licenses/by-nc/4.0/" or source.get("link_fonte") != "https://community-api.coinmetrics.io/v4/timeseries/asset-metrics":
        return na()
    rows = source["observacoes"]
    if type(rows) is not list or len(rows) > 100:
        return na()
    result = {}
    for asset in ("BTC", "ETH"):
        seen = {}
        for row in rows:
            if row["ativo"] != asset:
                continue
            d = stamp(row["dia_utc"])
            if d.time() != datetime.min.time() or d.date() >= cut.date() or d in seen:
                raise ValueError("NA_DATA_OU_DUPLICATA")
            seen[d] = row
        fields = {}
        for key in ("transacoes", "oferta_circulante_base"):
            present = [(d, row) for d, row in sorted(seen.items()) if row.get(key) is not None]
            if not present:
                fields[key] = None
                continue
            d, row = present[-1]
            value = field(row, key, nonnegative=True, integral=key == "transacoes")
            fields[key] = {"dia_utc": d.strftime("%Y-%m-%dT%H:%M:%SZ"), "valor": render(value)} if value is not None else None
        result[asset] = fields
    count = sum(v is not None for row in result.values() for v in row.values())
    return {"estado": "OBSERVADO_REVISAO_ATUAL" if count == 4 else "PARCIAL" if count else "NA_FONTE_OU_COBERTURA",
            "fonte": source["fonte"], "link_fonte": source["link_fonte"], "licenca": source["licenca"],
            "publicacao_individual_utc": None, "dados": result}


def project(context, *, report_cut_utc, observed_by_utc):
    cut, observed = stamp(report_cut_utc), stamp(observed_by_utc)
    if type(context) is not dict or context.get("referencia_utc") != report_cut_utc or observed < cut:
        raise ValueError("NA_VINCULO")
    out = {"versao": 1, "escopo": "L5_FULL_OBSERVACIONAL_REVISAO_ATUAL", "autorizacao_operacional": False,
           "report_cut_utc": report_cut_utc, "observado_ate_utc": observed_by_utc,
           "pit_historico": False, "known_at_individual": None, "modulos": {}}
    with localcontext() as ctx:
        ctx.prec = 80
        for key, fn in (("etfs_btc", etf), ("macro_us", macro), ("onchain", onchain)):
            try:
                out["modulos"][key] = fn(context.get(key, {}), cut)
            except (ValueError, TypeError, KeyError, AttributeError, InvalidOperation, OverflowError):
                out["modulos"][key] = na("NA_ENTRADA_INVALIDA")
    out["modulos"]["valoracao_onchain"] = na("NA_INSUMOS_MVRV_NUPL_REALIZED_CAP_PUELL")
    out["modulos"]["surpresa_macro"] = na("NA_PRIMEIRA_PUBLICACAO_E_CONSENSO")
    out["modulos"]["stablecoins"] = na("NA_POPULACAO_RECONCILIADA")
    return out
