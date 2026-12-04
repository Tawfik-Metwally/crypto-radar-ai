"""Evidência privada derivada das mesmas séries do relatório incremental."""

from .analysis import closed_tail
from .market import BITSTAMP, PERIODS, period_boundary, utc_text
from .paper_execution import finite
from .strategic_context import ContextRejected, check_candles, epoch, native_source
from .trade_path import confirmed_levels


FIELD = "evidencia_informacional"
MARKDOWN_HEADING = "## Evidência informacional"
LEVEL_PERIODS = ("1h", "4h", "1d", "1w")
PRICE_PERIODS = ("5m", "15m", "1h")
LIST_LIMIT = 5


def validated_bars(bars, error, period, cut):
    if error is not None:
        return None
    try:
        check_candles(bars, period, cut)
    except ContextRejected:
        return None
    return bars


def price_evidence(market, instrument, rows, cut):
    operational = instrument["operacional"]
    price, period = operational["preco_recente"], operational["periodo_do_preco"]
    stamp = utc_text(cut)
    if (period in PRICE_PERIODS and finite(price) and price > 0
            and instrument["fonte_ohlcv"] == native_source(market) and operational["observacao"] == stamp):
        interval = instrument["periodos"][period]
        live = interval["intrabar"]
        bars = rows.get(period)
        start = period_boundary(cut, period)
        end = period_boundary(cut, period, 1)
        first = next((p for p in PRICE_PERIODS
                      if instrument["periodos"][p]["intrabar"]["preco_recente"] is not None), None)
        if (period == first and bars and not bars[-1].closed and bars[-1].start == start
                and bars[-1].end == end and bars[-1].close == price
                and live["estado"] == "PRELIMINAR" and live["preliminar"] is True
                and live["observado_em_utc"] == stamp and live["inicio_utc"] == utc_text(start)
                and live["fim_exclusivo_utc"] == utc_text(end) and live["preco_recente"] == price
                and interval["em_formacao"] is not None and interval["em_formacao"]["fechamento"] == price):
            return {"estado": "PRELIMINAR_DISPONIVEL", "valor": price, "periodo": period,
                    "observado_em_utc": stamp, "inicio_candle_utc": utc_text(start),
                    "fim_exclusivo_candle_utc": utc_text(end), "motivo": None}
    return {"estado": "INDISPONIVEL", "valor": None, "periodo": None,
            "observado_em_utc": None, "inicio_candle_utc": None, "fim_exclusivo_candle_utc": None,
            "motivo": "PRECO_SEM_EVIDENCIA"}


def level_window(period, cut, count, end, origin, pivots, settings):
    expected = period_boundary(cut, period)
    current = count is not None and count > 0 and end == expected
    complete = current and count >= settings.janela_pivos + 2 * settings.lados_pivo
    return {"origem": origin, "corte_fonte_utc": utc_text(cut), "fim_esperado_utc": utc_text(expected),
            "fim_fechado_utc": utc_text(end) if end is not None else None,
            "inicio_cauda_utc": utc_text(period_boundary(end, period, -count)) if count else None,
            "fechados_consecutivos": count,
            "inicio_janela_pivos_utc": utc_text(period_boundary(end, period, -min(count, settings.janela_pivos)))
            if count else None,
            "lados_pivo": settings.lados_pivo,
            "limite_confirmacao_utc": utc_text(end) if current else None,
            "pivos_confirmados": pivots if current else None,
            "estado": "COMPLETO_NA_JANELA" if complete else "PARCIAL" if current else "INDISPONIVEL",
            "motivo": None if complete else "JANELA_INSUFICIENTE" if current else "FECHADO_ATUAL_INDISPONIVEL"}


def classify_levels(levels, price):
    subsets = {"suportes": [], "resistencias": [], "coincidentes": []}
    counts = {"universo": len(levels) if levels is not None else None,
              "por_tipo": None if levels is None else {
                  kind: sum(row["tipo"] == kind for row in levels) for kind in ("topo", "fundo")},
              "fora_da_classificacao": None}
    if price is None or levels is None:
        counts.update({name: {"elegiveis": None, "exibidos": None, "omitidos": None, "truncado": None}
                       for name in subsets})
        return counts, subsets

    periods = {period: index for index, period in enumerate(LEVEL_PERIODS)}
    def order(row):
        return (periods[row["periodo"]], row["confirmado_em_utc"], row["inicio_utc"], row["tipo"], row["preco"])

    for row in levels:
        if row["preco"] == price:
            subsets["coincidentes"].append(row)
        elif row["tipo"] == "fundo" and row["preco"] < price:
            subsets["suportes"].append(row)
        elif row["tipo"] == "topo" and row["preco"] > price:
            subsets["resistencias"].append(row)

    subsets["suportes"].sort(key=lambda row: (-row["preco"], *order(row)))
    subsets["resistencias"].sort(key=lambda row: (row["preco"], *order(row)))
    subsets["coincidentes"].sort(key=order)
    counts["fora_da_classificacao"] = len(levels) - sum(map(len, subsets.values()))
    for name, rows in subsets.items():
        displayed = min(LIST_LIMIT, len(rows))
        counts[name] = {"elegiveis": len(rows), "exibidos": displayed,
                        "omitidos": len(rows) - displayed, "truncado": len(rows) > displayed}
        subsets[name] = [{key: row[key] for key in
                          ("tipo", "preco", "periodo", "inicio_utc", "confirmado_em_utc", "origem")}
                         for row in rows[:displayed]]
    return counts, subsets


def level_evidence(instrument, rows, cut, price, tagged, reference, origin_cut, settings):
    windows, accepted = {}, []
    for period in LEVEL_PERIODS:
        levels = [row for row in tagged if row["periodo"] == period]
        if reference is not None and period in ("1d", "1w"):
            row = reference["periodos"][period]
            window = level_window(period, origin_cut, row["fechados_consecutivos"],
                                  epoch(row["fim_fechado_utc"]), "REFERENCIA_FULL", len(levels), settings)
        else:
            raw = rows.get(period)
            tail = closed_tail(raw) if raw is not None else None
            window = level_window(period, cut, len(tail) if tail is not None else None,
                                  tail[-1].end if tail else None, "ATUAL", len(levels), settings)
        windows[period] = window
        if window["pivos_confirmados"] is not None:
            accepted.extend(levels)

    inventory_known = any(row["pivos_confirmados"] is not None for row in windows.values())
    counts, subsets = classify_levels(accepted if inventory_known else None, price["valor"])
    if price["valor"] is None:
        state, reason = "INDISPONIVEL", price["motivo"]
    elif not accepted:
        state, reason = "INDISPONIVEL", "SEM_PIVOS_CONFIRMADOS" if inventory_known else "UNIVERSO_INDISPONIVEL"
    elif any(row["estado"] != "COMPLETO_NA_JANELA" for row in windows.values()):
        state, reason = "PARCIAL", "COBERTURA_PIVOS_INSUFICIENTE"
    else:
        state, reason = "COMPLETO_NA_JANELA", None
    hourly = instrument["operacional"]["fechamento_1h"]
    old_end = (instrument["periodos"]["1h"]["ultimo_fechado"] or {}).get("fim_exclusivo_utc")
    return {"estado": state, "motivo": reason,
            "ancora_legada": {"tipo": "FECHAMENTO_1H", "preco": hourly, "fim_utc": old_end if hourly is not None else None},
            "ancora_preliminar": {"preco": price["valor"], "periodo": price["periodo"],
                                  "observado_em_utc": price["observado_em_utc"]} if price["valor"] is not None else None,
            "janela_pivos_configurada": settings.janela_pivos, "lados_pivo": settings.lados_pivo,
            "por_periodo": windows, "contagens": counts, **subsets, "limite_por_lista": LIST_LIMIT}


def sample_evidence(bar, cut, kind):
    return {"tipo": kind, "inicio_candle_utc": utc_text(bar.start),
            "fim_observado_utc": utc_text(bar.end if bar.closed else cut),
            "minima": bar.low, "fechado": bar.closed, "fechamento": bar.close}


def protection_trajectory(period, row, selected, coverage, origin, cut):
    protection = row["ultimo_fundo_protegido"]
    pivot = protection["pivo"] if protection is not None else None
    evidence = None
    if pivot is None:
        state, reason = "SEM_FUNDO_PROTEGIDO", "REFERENCIA_SEM_PROTECAO"
    elif protection["perdido_em_utc"] is not None:
        state, reason = "PROTECAO_JA_PERDIDA", "PERDA_DOCUMENTADA_NA_ORIGEM"
    elif origin == cut:
        state, reason = "INTERVALO_VAZIO", "ORIGEM_IGUAL_AO_CORTE"
    elif not selected:
        state, reason = "DADOS_INSUFICIENTES", coverage["motivo"]
    else:
        threshold = pivot["preco"]
        for bar in selected:
            if bar.start >= origin and bar.low < threshold:
                evidence = sample_evidence(bar, cut, "MINIMA_NO_INTERVALO")
                break
            if bar.start < origin and bar.close < threshold:
                evidence = sample_evidence(bar, cut, "FECHAMENTO_ABAIXO" if bar.closed else "PRELIMINAR_ABAIXO")
                break
        minimum = min(selected, key=lambda bar: bar.low)
        if evidence is not None:
            state, reason = "VARREDURA_NO_INTERVALO", evidence["tipo"]
        elif coverage["estado"] != "COMPLETA":
            state, reason = "DADOS_INSUFICIENTES", coverage["motivo"]
        elif minimum.low >= threshold:
            state, reason = "SEM_VARREDURA_PROVADA", "MINIMA_COBERTA_NAO_INFERIOR"
            evidence = sample_evidence(minimum, cut, "MINIMA_COBERTA")
        else:
            state, reason = "INDETERMINADO_CANDLE_CRUZA_T0", "MINIMA_SEM_INSTANTE_DENTRO_DO_INTERVALO"
            evidence = sample_evidence(minimum, cut, "MINIMA_CANDLE_CRUZA_T0")
    return {"periodo": period, "fim_fechado_referencia_utc": row["fim_fechado_utc"],
            "pivo_protegido": {key: pivot[key] for key in ("preco", "inicio_utc", "confirmado_em_utc")} if pivot else None,
            "estado_protecao_referencia": row["estado_fundo_protegido"],
            "estado_trajetoria": state, "motivo": reason, "evidencia": evidence}


def macro_trajectory(reference, candles, origin, cut):
    if reference is None:
        return {"estado": "NAO_APLICAVEL_SEM_ORIGEM", "motivo": "FULL_SEM_T0"}
    selected = [bar for bar in candles or () if origin < cut and bar.end > origin and bar.start < cut]
    expected = (period_boundary(cut, "5m") - period_boundary(origin, "5m")) // PERIODS["5m"]
    needed_partial = origin < cut and cut != period_boundary(cut, "5m")
    closed = sum(bar.closed for bar in selected)
    has_partial = bool(selected and not selected[-1].closed)
    gaps = expected - closed if candles is not None else None
    if origin == cut:
        state, reason = "INDISPONIVEL", "INTERVALO_VAZIO"
    elif candles is None:
        state, reason = "INDISPONIVEL", "SERIE_5M_INVALIDA_OU_FONTE_INDISPONIVEL"
    elif not selected:
        state, reason = "INDISPONIVEL", "SEM_CANDLES_5M_NO_INTERVALO"
    elif gaps or needed_partial and not has_partial:
        state, reason = "PARCIAL", "LACUNA_5M" if gaps else "PARCIAL_5M_AUSENTE"
    else:
        state, reason = "COMPLETA", None
    minimum = min(selected, key=lambda bar: bar.low, default=None)
    coverage = {"estado": state, "motivo": reason, "primeiro_inicio_utc": utc_text(selected[0].start) if selected else None,
                "ultimo_fim_observado_utc": utc_text(selected[-1].end if selected[-1].closed else cut) if selected else None,
                "fechados_esperados": expected if origin < cut else 0,
                "fechados_presentes": closed if candles is not None else None, "lacunas_fechados": gaps if origin < cut else 0,
                "parcial_requerido": needed_partial, "parcial_presente": has_partial if candles is not None else None,
                "primeiro_cruza_t0": selected[0].start < origin if selected else None,
                "minima_observada": sample_evidence(minimum, cut, "MINIMA_OBSERVADA") if minimum is not None else None}
    return {"estado": "INTERVALO_VAZIO" if origin == cut else "AVALIADA", "motivo": reason,
            "origem_utc": utc_text(origin), "corte_utc": utc_text(cut), "periodo_observado": "5m",
            "limite": "Candles fechados em intervalo semiaberto; parcial observado somente até o corte.",
            "cobertura": coverage, "por_periodo": {
                period: protection_trajectory(period, row, selected, coverage, origin, cut)
                for period, row in reference["periodos"].items()}}


def operational_evidence(operational, levels, price, pulse):
    assessment = operational["avaliacao_preco"]
    retest = operational["reteste_fechado"]
    zone = assessment["zona"]
    swing_zone = levels.get("entradas", {}).get(levels.get("cenario_em_foco"))
    intended_stop = (levels.get("stop_operacional") or {}).get("preco")
    if zone is not None and zone == retest["zona"]:
        zone_origin = "RETESTE_TATICO"
    elif zone is not None and not pulse and zone == swing_zone:
        zone_origin = "SWING_ATUAL"
    else:
        zone_origin = "INDISPONIVEL"
    scope = "TACTICO_COM_REFERENCIA" if pulse else "SWING_ATUAL"
    return {"escopo": scope, "avaliacao_preco_origem": scope if price["valor"] is not None and
            assessment["preco"] == price["valor"] else "INDISPONIVEL",
            "zona_origem": zone_origin, "stop_tecnico_origem": "SWING_ATUAL" if not pulse and intended_stop is not None
            and assessment["stop_referencia"] == intended_stop else "INDISPONIVEL",
            "reteste_estado": retest["estado"],
            "limitacoes": ["Origem indisponível quando a evidência publicada não identifica o campo.",
                           "Preço preliminar avaliado no corte, sem timestamp de tick ou garantia de execução.",
                           "Stop técnico sugerido é distinto do stop oficial. Consulte carteira.json e a carteira do envelope no corte."]}


def market_evidence(market, instrument, rows, cut, settings, legacy_levels, *, tagged,
                    reference=None, origin_cut=None):
    price = price_evidence(market, instrument, rows, cut)
    return {"versao": 1, "referencia_utc": utc_text(cut), "mercado": market, "fonte_ohlcv": instrument["fonte_ohlcv"],
            "unidade_cotacao": "USD" if market == BITSTAMP else "USDT", "preco": price,
            "niveis": level_evidence(instrument, rows, cut, price, tagged, reference, origin_cut, settings),
            "operacional": operational_evidence(instrument["operacional"], legacy_levels, price, reference is not None),
            "trajetoria_macro": macro_trajectory(reference, rows.get("5m"), origin_cut, cut)}


def attach_full_evidence(report, observed, cut, settings):
    swing = {row["mercado_tecnico"]: row["niveis"] for row in report["swing_trade"]["ativos"].values()}
    for market, instrument in report["mercados"].items():
        rows = {p: validated_bars(observed.get((market, p)), None, p, cut)
                for p in dict.fromkeys((*PRICE_PERIODS, *LEVEL_PERIODS))}
        tails = {p: closed_tail(rows[p]) if rows[p] is not None else [] for p in LEVEL_PERIODS}
        current = {p: tail if tail and tail[-1].end == period_boundary(cut, p) else [] for p, tail in tails.items()}
        tagged = [{**row, "origem": "ATUAL"} for row in confirmed_levels(current, settings)]
        instrument[FIELD] = market_evidence(market, instrument, rows, cut, settings, swing.get(market, {}), tagged=tagged)


def informational_lines(markets):
    lines = []
    for market, item in markets.items():
        evidence = item.get(FIELD)
        if evidence is None:
            continue
        levels, price, trajectory = (evidence[key] for key in ("niveis", "preco", "trajetoria_macro"))
        resistance = levels["resistencias"][0]["preco"] if levels["resistencias"] else "NA"
        truncated = [name for name in ("suportes", "resistencias", "coincidentes") if levels["contagens"][name]["truncado"]]
        states = ", ".join(f"{period} {row['estado_trajetoria']}" for period, row in trajectory.get("por_periodo", {}).items())
        anchor = levels["ancora_legada"]["preco"]
        live = f"{price['valor']} ({price['periodo']})" if price["valor"] is not None else "NA"
        lines.append(f"- {market} {evidence['unidade_cotacao']} · âncora 1h {anchor if anchor is not None else 'NA'}"
                     f" · preliminar {live} · níveis {levels['estado']} · truncamento {', '.join(truncated) or 'nenhum observado'}"
                     f" · primeiro topo {resistance} · trajetória {states or trajectory['estado']}.")
    if not lines:
        return []
    return ["", MARKDOWN_HEADING, "",
            "Pivôs e trajetória têm cobertura restrita à janela indicada no JSON. Solicitar FULL conserva os alertas legados.",
            *lines, ""]
