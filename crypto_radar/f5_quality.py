"""Synthetic-friendly diagnostics for coverage, provenance and observed quota."""

from collections import Counter
import json
from math import fsum, isclose, isfinite
import re

from .market import MARKETS, period_boundary, timestamp

_PERIODS = ("5m", "15m", "30m", "1h", "2h", "4h", "1d")
_ASSETS = ("BTC", "ETH", "FET", "PENDLE")
_WINDOWS = (("1h", 3600), ("4h", 14400))
_ID = re.compile(r"[A-Za-z0-9_.:-]{1,100}")
_ENDPOINTS = (
    "future-markets", "exchanges", "spot-markets", "funding-rate", "predicted-funding-rate",
    "open-interest", "open-interest-history", "funding-rate-history", "liquidation-history",
    "long-short-ratio-history", "ohlcv-history",
)
_VALIDATION = ("NORMALIZADO", "VALIDADO", "VALIDADO COM DIVERGÊNCIAS", "SÉRIE INVÁLIDA",
               "PARIDADE INSUFICIENTE", "SEM CANDLES VÁLIDOS", "PREÇO DIVERGENTE",
               "CONSULTA NÃO NECESSÁRIA", "SEM CONTRATO VALIDADO", "SEM OBSERVAÇÕES")
_REASONS = ("AUSENTE", "LACUNA", "ATRASO", "INCOMPATIVEL", "DIREITO_PENDENTE",
            "ORCAMENTO", "HTTP", "INVALIDO", "NAO_AVALIADO", "INDETERMINADO")
_SOURCE_REASON_ORDER = ("DIREITO_PENDENTE", "ORCAMENTO", "HTTP", "INVALIDO", "INCOMPATIVEL",
                        "ATRASO", "LACUNA", "INDETERMINADO", "AUSENTE", "NAO_AVALIADO")


def _mapping(value):
    return value if isinstance(value, dict) else {}


def _count(value):
    return value if type(value) is int and value >= 0 else None


def _number(value):
    try:
        return value if type(value) in (int, float) and value >= 0 and isfinite(value) else None
    except OverflowError:
        return None


def _id(value):
    return isinstance(value, str) and _ID.fullmatch(value) is not None


def _time(value):
    if type(value) is int:
        return value
    if isinstance(value, str) and len(value) <= 32:
        try:
            return timestamp(value)
        except (ValueError, OverflowError, OSError):
            pass
    return None


def _sum(values):
    try:
        return _number(fsum(values))
    except (OverflowError, ValueError):
        return None


def _status(value, choices):
    return value if value in choices else None


def _technical(data):
    found, expected = [_count(data.get(k)) for k in ("atualizados", "esperados")]
    if found is None or expected is None or found > expected or expected == 0:
        state = "INDETERMINADO"
    else:
        state = "COMPLETO" if found == expected else "PARCIAL" if found else "INDISPONIVEL"
    return {"atualizados": found, "esperados": expected, "estado": state}


def _http_status(value):
    return value if type(value) is int and 100 <= value <= 599 else None


def _source_reasons(raw, info):
    reasons = set()
    http_raw, interrupted_raw = raw.get("http"), raw.get("interrompido_apos_http")
    http, interrupted = info["http"], info["interrompido_apos_http"]
    stopped = (401, 403, 429, 451)
    reason = raw.get("motivo")
    if reason in ("ORÇAMENTO DE TEMPO", "ORCAMENTO"):
        reasons.add("ORCAMENTO" if http_raw is None and interrupted_raw is None else "INDETERMINADO")
    elif reason is not None:
        reasons.add("INDETERMINADO")
    if http is not None and http >= 300 or interrupted in stopped:
        reasons.add("HTTP")
    if http_raw is not None and http is None or interrupted_raw is not None and interrupted not in stopped:
        reasons.add("INDETERMINADO")

    validation = info["estado_validacao"]
    if info["invalidos"] or info["conflitos"] or validation == "SÉRIE INVÁLIDA":
        reasons.add("INVALIDO")
    if validation in ("PREÇO DIVERGENTE", "PARIDADE INSUFICIENTE"):
        reasons.add("INCOMPATIVEL")
    if info["atraso_fechamento_segundos"]:
        reasons.add("ATRASO")
    if info["lacunas"] or info["candles_ausentes"]:
        reasons.add("LACUNA")
    if raw.get("estado_validacao") is not None and validation is None:
        reasons.add("INDETERMINADO")
    if validation == "CONSULTA NÃO NECESSÁRIA" and not reasons:
        reasons.add("NAO_AVALIADO")
    if info["autorizacao_exportacao"] == "PENDENTE":
        reasons.add("DIREITO_PENDENTE")
    if not reasons and (not raw or validation in ("SEM CANDLES VÁLIDOS", "SEM CONTRATO VALIDADO", "SEM OBSERVAÇÕES")):
        reasons.add("AUSENTE")
    return [reason for reason in _SOURCE_REASON_ORDER if reason in reasons]


def _source(raw, name):
    data = _mapping(raw)
    info = {"fonte": name, "recebidos": _count(data.get("recebidos")), "fechados": _count(data.get("fechados")),
            "ultimo_fim_utc": _time(data.get("ultimo_fim_utc")),
            "atraso_fechamento_segundos": _count(data.get("atraso_fechamento_segundos")),
            "lacunas": _count(data.get("lacunas")), "candles_ausentes": _count(data.get("candles_ausentes")),
            "estado_validacao": _status(data.get("estado_validacao"), _VALIDATION),
            "estado_paridade": _status(data.get("estado_paridade"), ("IDÊNTICA", "DIVERGENTE", "INSUFICIENTE")),
            "autorizacao_exportacao": _status(data.get("autorizacao"), ("AUTORIZADA", "PENDENTE")),
            "invalidos": _count(data.get("invalidos")), "conflitos": _count(data.get("conflitos")),
            "http": _http_status(data.get("http")),
            "interrompido_apos_http": _http_status(data.get("interrompido_apos_http"))}
    info["motivos"] = _source_reasons(data, info)
    return info


def _historical_line(market, period, data, as_of):
    native_name = "Bitstamp" if market.startswith("BITSTAMP:") else "Binance"
    native = _source(data.get("fonte_nativa"), native_name)
    alternate = _source(data.get("coinalyze"), "Coinalyze")
    raw_native = _mapping(data.get("fonte_nativa")).get("fonte")
    raw_alt = _mapping(data.get("coinalyze")).get("fonte")
    exported = data.get("exportado")
    exported = exported if type(exported) is bool else None
    selected_name = _status(data.get("fonte_exportada"), (native_name, "Coinalyze"))
    selected = [row for row, raw_name in ((native, raw_native), (alternate, raw_alt))
                if raw_name == selected_name == row["fonte"]]
    selected = selected[0] if len(selected) == 1 and raw_native != raw_alt else None
    required, requested, reason, tail = "INDISPONIVEL", "NAO_AVALIADO", "AUSENTE", None
    if exported is None or exported is True and selected is None:
        required, reason = "INDETERMINADO", "INDETERMINADO"
    elif exported is False:
        reason = next((name for name in _SOURCE_REASON_ORDER
                       if name in native["motivos"] or name in alternate["motivos"]), "AUSENTE")
    else:
        n = selected["fechados"]
        end = period_boundary(as_of, period)
        valid_states = ("NORMALIZADO",) if selected is native else ("VALIDADO", "VALIDADO COM DIVERGÊNCIAS")
        required = "PARCIAL"
        if selected["autorizacao_exportacao"] != "AUTORIZADA":
            reason = "DIREITO_PENDENTE"
        elif selected["invalidos"] or selected["conflitos"] or selected["estado_validacao"] not in valid_states:
            reason = "INVALIDO"
        elif selected["ultimo_fim_utc"] != end or selected["atraso_fechamento_segundos"] != 0:
            reason = "ATRASO"
        elif selected["lacunas"] != 0 or selected["candles_ausentes"] != 0:
            reason = "LACUNA"
        elif n is None:
            reason = "INDETERMINADO"
        else:
            tail = n
            required, reason = ("COMPLETO", None) if n >= 250 else ("PARCIAL", "AUSENTE")
        if selected is alternate:
            requested = "COMPLETO" if required == "COMPLETO" and n >= 500 else "PARCIAL"
    return {"market": market, "periodo": period, "exportado": exported,
            "fonte_exportada": selected_name if exported is True else None, "minimo": 250,
            "solicitado_coinalyze": 500, "janela_minima": required, "janela_solicitada": requested,
            "n_tail": tail, "motivo": reason, "fonte_nativa": native, "coinalyze": alternate}


def _historical(mode, data, as_of, reference):
    if mode == "PULSE":
        valid = (isinstance(reference, dict) and _id(reference.get("id"))
                 and type(reference.get("corte")) is int and reference["corte"] <= as_of)
        return {"estado": "REFERENCIA_FULL" if valid else "NAO_AVALIADO",
                "referencia": {"id": reference["id"], "corte": reference["corte"]} if valid else None,
                "esperados": None, "exportados": None, "ausentes": None, "linhas": []}
    markets = _mapping(data.get("mercados"))
    rows = []
    if len(markets) > len(MARKETS) or any(m not in MARKETS for m in markets):
        raise ValueError("INVENTARIO_HISTORICO_INVALIDO")
    for market in sorted(markets):
        periods = _mapping(_mapping(markets[market]).get("periodos"))
        if len(periods) > len(_PERIODS) or any(p not in _PERIODS for p in periods):
            raise ValueError("INVENTARIO_HISTORICO_INVALIDO")
        rows.extend(_historical_line(market, p, _mapping(periods[p]), as_of) for p in _PERIODS if p in periods)
    observed = sum(line["exportado"] is True for line in rows)
    complete_inventory = (len(rows) == 35 and all(r["exportado"] is not None for r in rows)
                          and _count(data.get("exportados")) == observed)
    state = "INDETERMINADO"
    if complete_inventory:
        if observed == 35 and all(r["janela_minima"] == "COMPLETO" for r in rows):
            state = "COMPLETO"
        else:
            state = "PARCIAL" if observed else "INDISPONIVEL"
    return {"estado": state, "esperados": 35, "exportados": observed,
            "ausentes": [{"market": r["market"], "periodo": r["periodo"]} for r in rows if r["exportado"] is False],
            "inventario_certificado": complete_inventory, "linhas": rows}


def _window_state(observed, expected):
    return "COMPLETO" if observed == expected else "PARCIAL" if observed else "INDISPONIVEL"


def _liquidation_windows(seq, metric, end, allowed):
    rows, seen = {}, set()
    unit = _status(metric.get("unidade"), ("USD", "BASE_ASSET", "CONTRACTS"))
    invalid = any(metric.get(k) is not None and _count(metric[k]) != 0 for k in ("invalidos", "conflitos"))
    if isinstance(seq, list):
        if len(seq) > 768:
            raise ValueError("LIMITE_OBSERVACOES")
        for row in seq:
            item = _mapping(row)
            stamp = _time(item.get("fim_exclusivo_utc"))
            values = tuple(_number(item.get(k)) for k in ("longs_usd", "shorts_usd"))
            if stamp is None or stamp % 900 or stamp in seen or None in values:
                invalid = True
            else:
                rows[stamp] = values
            seen.add(stamp)
    elif seq is not None:
        invalid = True
    if invalid or unit != "USD":
        rows = {}
    out = {}
    for label, size in _WINDOWS:
        slots = range(end - size + 900, end + 1, 900)
        known = [rows[k] for k in slots if k in rows]
        state = _window_state(len(known), len(slots))
        values = [_sum(r[i] for r in known) for i in (0, 1)] if allowed and state == "COMPLETO" else [None, None]
        reason = ("INVALIDO" if invalid else "INCOMPATIVEL" if unit != "USD" else
                  "AUSENTE" if not known else "LACUNA" if len(known) < len(slots) else
                  "DIREITO_PENDENTE" if not allowed else "INVALIDO" if None in values else None)
        if reason == "INVALIDO" and state == "COMPLETO":
            state = "INDETERMINADO"
            values = [None, None]
        out[label] = {"esperados": len(slots), "observados_validos": len(known),
                      "ausentes": len(slots) - len(known), "estado": state, "unidade": unit,
                      "valor_longs": values[0], "valor_shorts": values[1], "motivo": reason}
    return out


def _samples(ids, windows):
    out = {}
    for label, _ in _WINDOWS:
        complete = [key for key in ids if windows[key][label]["estado"] == "COMPLETO"]
        totals = []
        for side in ("longs", "shorts"):
            values = [windows[key][label]["valor_" + side] for key in complete]
            totals.append(_sum(values) if values and None not in values else None)
        sample = dict(zip(("longs", "shorts"), totals))
        out[label] = {"ids": complete, "completos": len(complete), "selecionados": len(ids), "unidade": "USD",
                      "total_amostra": sample, "total_universo": dict(sample) if ids == complete else None}
    out["intersecao_ids"] = _intersection(out["1h"]["ids"], out["4h"]["ids"])
    return out


def _intersection(left, right):
    return sorted(set(left) & set(right))


def _coinalyze(data, as_of, allowed):
    inventory = data.get("qualidade_por_contrato")
    assets = data.get("ativos")
    inv, indexed, windows = {}, {}, {}
    consistent = bool(inventory) and isinstance(inventory, dict) and isinstance(assets, dict)
    if isinstance(inventory, dict) and len(inventory) > 12:
        raise ValueError("LIMITE_CONTRATOS")
    if isinstance(assets, dict) and any(a not in _ASSETS for a in assets):
        raise ValueError("ATIVO_INVALIDO")
    venues = set()
    for key, raw in _mapping(inventory).items():
        meta = _mapping(raw)
        asset, venue = meta.get("ativo"), meta.get("exchange")
        if not _id(key) or not _id(venue) or asset not in _ASSETS or meta.get("id") != key:
            consistent = False
            continue
        pair = (asset, venue.casefold())
        if pair in venues:
            raise ValueError("CONFLITO_CONTRATO")
        venues.add(pair)
        inv[key] = (asset, venue, _mapping(meta.get("metricas")))
    observed = 0
    for asset, raw in _mapping(assets).items():
        rows = _mapping(raw).get("por_exchange")
        if not isinstance(rows, list):
            consistent = False
            continue
        observed += len(rows)
        if observed > 12:
            raise ValueError("LIMITE_CONTRATOS")
        for row in rows:
            row = _mapping(row)
            key = row.get("contrato")
            series = _mapping(row.get("series"))
            if any(isinstance(field, list) and len(field) > 768 for field in series.values()):
                raise ValueError("LIMITE_OBSERVACOES")
            if not _id(key) or key not in inv or inv[key][:2] != (asset, row.get("exchange")):
                consistent = False
                continue
            if key in indexed:
                raise ValueError("CONFLITO_CONTRATO")
            indexed[key] = series.get("liq_usd")
    for key, (_, _, metrics) in sorted(inv.items()):
        windows[key] = _liquidation_windows(indexed.get(key), _mapping(metrics.get("liquidacoes")),
                                            as_of - as_of % 900, allowed and consistent)
    samples = {asset: _samples([k for k in sorted(inv) if inv[k][0] == asset], windows)
               for asset in _ASSETS if any(row[0] == asset for row in inv.values())}
    complete = sum(row["4h"]["estado"] == "COMPLETO" for row in windows.values())
    any_seen = any(row["4h"]["observados_validos"] for row in windows.values())
    inventory_out = [{"id": k, "ativo": inv[k][0], "exchange": inv[k][1], "serie_presente": k in indexed}
                     for k in sorted(inv)]
    return {"estado": _window_state(complete, len(inv)) if consistent and (complete or not any_seen) else
                      "PARCIAL" if consistent else "INDETERMINADO",
            "inventario_contratos": inventory_out if consistent else None,
            "validos_legado": sum(_mapping(v[2].get("liquidacoes")).get("validado") is True for v in inv.values())
                              if consistent else None,
            "janela_por_contrato": windows, "amostra_por_ativo": samples,
            "distincoes": {"oi_unidades": ["USD", "BASE_ASSET"], "funding": ["PREVISTO", "LIQUIDADO"],
                           "premium": ["MARK_INDEX", "BASIS"], "long_short_agregado": None}}


def _kraken(data, as_of, allowed):
    refs, markets = _mapping(data.get("referencias_por_ativo")), _mapping(data.get("mercados"))
    if len(refs) > 4 or len(markets) > 4:
        raise ValueError("LIMITE_KRAKEN")
    if any(a not in _ASSETS or not _id(symbol) for a, symbol in refs.items()):
        raise ValueError("IDENTIDADE_KRAKEN")
    if len(set(refs.values())) != len(refs):
        raise ValueError("CONFLITO_KRAKEN")
    if any(not _id(symbol) for symbol in markets):
        raise ValueError("IDENTIDADE_KRAKEN")
    out = {}
    end = as_of - as_of % 300
    for asset, symbol in sorted(refs.items()):
        liq = _mapping(_mapping(markets.get(symbol)).get("liquidacoes"))
        unit = asset if liq.get("unidade_base") == asset else None
        windows = _mapping(liq.get("janelas"))
        out[symbol] = {}
        for label, span in _WINDOWS:
            row = _mapping(windows.get(label))
            aligned = _time(row.get("ancora_utc")) == end - span and _time(row.get("fim_utc")) == end
            volume = _number(row.get("volume_base"))
            state = "COMPLETO" if aligned and row.get("estado") == "CONFIRMADO" and unit and volume is not None else "INDISPONIVEL"
            plus, minus = (_number(row.get(k)) for k in ("longs_base", "shorts_base"))
            side_total = _sum((plus, minus)) if plus is not None and minus is not None else None
            side = (state == "COMPLETO" and row.get("estado_lado") == "CONFIRMADO" and side_total is not None
                    and isclose(side_total, volume, rel_tol=1e-9, abs_tol=1e-9))
            reason = ("AUSENTE" if not row else "INCOMPATIVEL" if not unit else "ATRASO" if not aligned else
                      "INDETERMINADO" if state != "COMPLETO" else "DIREITO_PENDENTE" if not allowed else None)
            out[symbol][label] = {"estado": state, "estado_lado": "COMPLETO" if side else "INDETERMINADO",
                                  "unidade": unit, "esperados": _count(row.get("esperados")),
                                  "observados": _count(row.get("observados")), "motivo": reason,
                                  "volume_base": volume if allowed and state == "COMPLETO" else None,
                                  "longs_base": plus if allowed and side else None,
                                  "shorts_base": minus if allowed and side else None}
    states = [row["estado"] for windows in out.values() for row in windows.values()]
    return {"estado": _window_state(states.count("COMPLETO"), len(states)) if states else "INDETERMINADO",
            "janelas": out}


def _quota(*sources):
    receipts, complete = [], all(isinstance(s, list) for s in sources)
    status, units, reserved, cache, omitted, latencies = Counter(), 0, 0, 0, 0, []
    for source in sources:
        if not isinstance(source, list):
            continue
        if len(source) > 768:
            raise ValueError("LIMITE_RECIBOS")
        for raw in source:
            row = _mapping(raw)
            endpoint = _status(row.get("endpoint"), _ENDPOINTS)
            cost = _count(row.get("custo_em_simbolos"))
            if endpoint is None or cost is None:
                complete = False
                continue
            cached = row.get("cache_execucao") is True
            if cached and cost or row.get("cache_execucao") is not None and type(row["cache_execucao"]) is not bool:
                complete = False
                continue
            http = _count(row.get("http"))
            http = http if http is not None and 100 <= http <= 599 else None
            reason = _status(row.get("motivo"), _REASONS)
            if row.get("motivo") == "ORÇAMENTO DE TEMPO":
                reason = "ORCAMENTO"
            if http == 429:
                reason = "INDETERMINADO"
            budget_omission = reason == "ORCAMENTO" and cost == 0 and not cached
            units += cost
            reserved += cost > 0
            cache += cached
            omitted += budget_omission or cost == 0 and not cached and row.get("interrompido_apos_http") in (401, 403, 429, 451)
            status[str(http) if http is not None else "NA"] += 1
            latency = _number(row.get("latencia_ms"))
            if latency is not None:
                latencies.append(latency)
            receipts.append({"endpoint": endpoint, "http": http, "custo_em_simbolos": cost,
                             "cache_execucao": row.get("cache_execucao") if type(row.get("cache_execucao")) is bool else None,
                             "latencia_ms": latency, "retry_after_s": _count(row.get("retry_after_s")), "motivo": reason})
    receipts.sort(key=lambda row: json.dumps(row, sort_keys=True))
    return {"unidades_observadas": units, "unidades_totais": units if complete and receipts else None,
            "reservas_observadas": reserved, "cache_observado": cache, "omitidas_observadas": omitted,
            "http": dict(sorted(status.items())), "soma_latencias_conhecidas_ms": _sum(latencies) if latencies else None,
            "recibos": receipts}


def quality_snapshot(*, mode, as_of, technical, operational, coinalyze, kraken, permissions, reference=None):
    """Describe only given evidence; no acquisition or market decision occurs."""
    if (mode not in ("FULL", "PULSE") or type(as_of) is not int or not isinstance(permissions, dict)
            or any(row is not None and not isinstance(row, dict) for row in (technical, operational, coinalyze, kraken))
            or any(p in permissions and type(permissions[p]) is not bool for p in ("coinalyze", "kraken"))):
        raise ValueError("PARAMETROS_QUALIDADE")
    operational = _mapping(operational)
    coinalyze = _mapping(coinalyze)
    derivatives = _coinalyze(coinalyze, as_of, permissions.get("coinalyze") is True)
    derivatives["quota"] = _quota(coinalyze.get("requisicoes"), operational.get("requisicoes_coinalyze"))
    out = {"versao": 1, "mode": mode, "as_of": as_of, "tecnico": _technical(_mapping(technical)),
           "historico": _historical(mode, operational, as_of, reference), "coinalyze": derivatives,
           "kraken": _kraken(_mapping(kraken), as_of, permissions.get("kraken") is True)}
    if len(json.dumps(out, allow_nan=False, sort_keys=True, separators=(",", ":")).encode()) > 64 * 1024:
        raise ValueError("LIMITE_QUALIDADE")
    return out
