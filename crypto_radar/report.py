import json
import logging
import os
import tempfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, replace

from .analysis import classify, closed_tail, market_structure, relative_strength, relative_volume, rsi_wilder
from .checklist import btc_checklist
from .divergence import find_divergences
from .flow import candle_delta, flow_report
from .indicators import atr_wilder, macd
from .market import (BENCHMARK, BITSTAMP, BITSTAMP_OHLC, INTRADAY_PERIODS, MARKETS, PERIODS,
                     PRIMARY_PERIODS, SPOT_KLINES, CandleSource, MarketError, floor_period, utc_text)
from .price_volume import price_volume
from .rotation import analyze_rotation, scenarios
from .structure import price_pivots, swing_structure
from .strength import daily_relationship, windows_against
from .swing import analyze_swing

LOG = logging.getLogger(__name__)
RADAR_PERIOD = "1h"
CONFIRMATION_PERIOD = "4h"
LEVEL_FIELDS = ("resistencia_usd", "suporte_inferior_usd", "suporte_superior_usd", "invalidacao_usd")


def candle_data(candle):
    if candle is None:
        return None
    result = {"inicio_utc": utc_text(candle.start), "fim_exclusivo_utc": utc_text(candle.end),
            "abertura": candle.open, "maxima": candle.high, "minima": candle.low,
            "fechamento": candle.close, "volume_base": candle.volume,
            "situacao": "fechado" if candle.closed else "em formação"}
    delta = candle_delta(candle) if candle.closed else None
    if delta is not None:
        result["fluxo"] = delta
    return result


def summarize(candles, market, period, as_of, settings, error):
    closed = closed_tail(candles)
    latest = closed[-1] if closed else None
    opened = next((candle for candle in candles if not candle.closed), None)
    current_start = floor_period(as_of, PERIODS[period])
    reasons = {}
    rsi = [None] * len(closed)
    volume = None
    structure = None
    atr = [None]
    macd_values = None
    divergences = {}
    volume_patterns = None
    if opened is None:
        reasons["em_formacao"] = "Candle em formação ausente na API ou incompleto na agregação."
    if latest is None or latest.end != current_start:
        state = "indisponível" if latest is None else "atrasado"
        quality = "FONTE INDISPONÍVEL" if error else "DADOS INSUFICIENTES" if latest is None else "DADOS ATRASADOS"
        reasons["dados"] = error or "Candle fechado esperado ausente."
        reasons["indicadores"] = "Candle fechado atualizado necessário."
    else:
        state = "atualizado"
        quality = "CONFIRMADO"
        closes = [candle.close for candle in closed]
        if len(closed) >= settings.minimo_rsi:
            rsi = rsi_wilder(closes)
        else:
            reasons["rsi14"] = f"{len(closed)} fechados consecutivos de {settings.minimo_rsi} exigidos."
        volume = relative_volume(closed, settings.janela_volume)
        if volume is None:
            reasons["volume_relativo"] = "Histórico contínuo insuficiente ou média de volume igual a zero."
        structure = market_structure(closed, settings.janela_pivos, settings.lados_pivo)
        atr = atr_wilder(closed)
        line, signal, histogram = macd(closes)
        macd_values = {"linha": line[-1], "sinal": signal[-1], "histograma": histogram[-1]}
        pivots = list(price_pivots(closed, settings.lados_pivo))
        structure["estrutura_pivos"] = swing_structure(closed, pivots, atr, market, period)
        volume_patterns = price_volume(closed, pivots, atr[-2] if len(atr) > 1 else None, volume)
        if settings.modo_niveis == "dinamico" and market == BITSTAMP and period == RADAR_PERIOD:
            if len(atr) > 1:
                structure["niveis_dinamicos"] = dynamic_levels(pivots, closed[-1], atr[-2], settings.janela_pivos)
        for indicator, values in (("rsi14", rsi), ("macd", line)):
            divergences[indicator] = find_divergences(closed, pivots, values, market, period, indicator,
                                                      settings.janela_pivos, settings.lados_pivo)
    if not divergences:
        divergences = {indicator: {"estado": quality, "eventos": [], "explicacao": reasons["dados"]}
                       for indicator in ("rsi14", "macd")}
    return {"situacao": state, "qualidade_dados": quality, "fechados_consecutivos": len(closed),
            "historico_solicitado": settings.historico, "fechados_recebidos": sum(bar.closed for bar in candles),
            "inicio_fechado_esperado_utc": utc_text(current_start - PERIODS[period]),
            "ultimo_fechado": candle_data(latest), "em_formacao": candle_data(opened),
            "rsi14": rsi[-1] if rsi else None, "rsi14_anterior": rsi[-2] if len(rsi) >= 2 else None,
            "volume_relativo": volume, "atr14": atr[-1], "macd": macd_values, "divergencias": divergences,
            "estrutura": structure, "preco_volume": volume_patterns or {"estado": quality, "eventos": []},
            "ausencias": reasons}, closed


def dynamic_levels(pivots, candle, prior_atr, lookback):
    if not prior_atr:
        return None
    earliest = candle.start - (candle.end - candle.start) * lookback
    known = {pivot.kind: pivot for pivot in pivots if pivot.confirmed_at is not None
             and pivot.confirmed_at <= candle.start and pivot.start >= earliest}
    if set(known) != {"topo", "fundo"}:
        return None
    top, bottom = known["topo"], known["fundo"]
    support, invalidation = bottom.price + 0.25 * prior_atr, bottom.price - prior_atr
    if not 0 < invalidation < bottom.price < support < top.price:
        return None
    return {"resistencia_usd": top.price, "suporte_inferior_usd": bottom.price,
            "suporte_superior_usd": support, "invalidacao_usd": invalidation,
            "atr_anterior": prior_atr, "topo": top.report(), "fundo": bottom.report(),
            "disponiveis_em_utc": utc_text(candle.start)}


def evaluate_btc(reference, settings, timestamp):
    hourly, four_hour = reference[RADAR_PERIOD], reference[CONFIRMATION_PERIOD]
    if settings.modo_niveis == "dinamico":
        levels = (hourly["estrutura"] or {}).get("niveis_dinamicos")
        if levels is None:
            reason = "Níveis dinâmicos indisponíveis. São necessários pivôs confirmados e ATR anterior."
            return "ESPERA", reason, {"modo": "dinamico", "estado": hourly["qualidade_dados"]
                                      if hourly["situacao"] != "atualizado" else "DADOS INSUFICIENTES"}, btc_checklist(
                                          reference, settings, timestamp, use_resistance=False)
        effective = replace(settings, **{key: levels[key] for key in LEVEL_FIELDS})
    else:
        effective = settings
        levels = {key: getattr(settings, key) for key in LEVEL_FIELDS}
    state, reason = classify(hourly, four_hour, effective)
    return state, reason, {"modo": settings.modo_niveis, "estado": "CONFIRMADO", **levels}, btc_checklist(
        reference, effective, timestamp)


def collect_market(client, market, history, as_of):
    result = {}
    # Buscar 1w antes de 1d permite reaproveitar os candles diários da Bitstamp.
    for period in reversed(PERIODS):
        try:
            result[period] = (client.candles(market, period, history, as_of), None)
        except MarketError as error:
            result[period] = ([], str(error))
    return market, result


def build_report(client: CandleSource, as_of, settings, include_history=False, positions=None):
    instruments = {}
    benchmark = {}
    all_series = {}
    updated = {period: 0 for period in PERIODS}
    with ThreadPoolExecutor(max_workers=len(MARKETS)) as pool:
        futures = [pool.submit(collect_market, client, market, settings.historico, as_of) for market in MARKETS]
        datasets = dict(future.result() for future in futures)
    for market, (exchange, pair) in MARKETS.items():
        periods = {}
        series = {}
        source = BITSTAMP_OHLC if market == BITSTAMP else SPOT_KLINES
        for period in PERIODS:
            candles, error = datasets[market][period]
            row, closed = summarize(candles, market, period, as_of, settings, error)
            if row["situacao"] == "atualizado":
                updated[period] += 1
                LOG.debug("%s %s: %s candles fechados consecutivos, último em %s", market, period,
                          row["fechados_consecutivos"], row["ultimo_fechado"]["inicio_utc"])
            else:
                LOG.warning("%s %s: %s", market, period, row["ausencias"]["dados"])
                closed = []
            series[period] = closed
            if market == BENCHMARK:
                benchmark[period] = closed
            elif market != BITSTAMP:
                row["forca_vs_btc"] = relative_strength(closed, benchmark[period], settings.janela_forca)
                if row["forca_vs_btc"] is None:
                    row["ausencias"]["forca_vs_btc"] = "Séries atuais, contínuas e sincronizadas da Binance necessárias."
            if include_history:
                row["ohlcv"] = [candle_data(candle) for candle in candles]
            periods[period] = row
        instruments[market] = {"exchange": exchange, "par": pair, "produto": "spot", "fonte_ohlcv": source,
                               "periodos": periods}
        if market != BITSTAMP:
            instruments[market]["fluxo_cvd"] = flow_report(market, source, "spot", series, settings, as_of)
        all_series[market] = series

    reference = instruments[BITSTAMP]["periodos"]
    timestamp = utc_text(as_of)
    state, reason, levels, checklist = evaluate_btc(reference, settings, timestamp)
    modules = {name: {"atualizados": sum(updated[period] for period in periods),
                      "esperados": len(MARKETS) * len(periods)} for name, periods in
               (("tecnico_principal", PRIMARY_PERIODS), ("tecnico_intradiario", INTRADAY_PERIODS))}
    ranking = []
    for market in MARKETS:
        if market in (BITSTAMP, BENCHMARK):
            continue
        asset = all_series[market]
        horizons = {BENCHMARK: windows_against(asset, benchmark)}
        eth = "BINANCE:ETHUSDT"
        if market != eth:
            horizons[eth] = windows_against(asset, all_series[eth])
        instruments[market]["forca_relativa"] = {"janelas": horizons, "relacao_diaria_btc": daily_relationship(asset, benchmark)}
        day = horizons[BENCHMARK]["24h"]
        if day["estado"] == "CONFIRMADO":
            ranking.append({"mercado": market, "variacao_relativa_pct": day["variacao_pct"],
                            "retorno_absoluto_pct": day["retorno_ativo_pct"], "fim_utc": day["fim_candle_utc"]})
    ranking.sort(key=lambda item: item["variacao_relativa_pct"], reverse=True)
    report = {"versao": 1, "versao_algoritmo": "2.1", "referencia_utc": timestamp,
            "versoes_metodologia": {"tecnico": "2.0", "ohlcv": "1.0", "rsi14": "1.0", "macd": "1.0", "atr14": "1.0",
                                     "estrutura": "1.0", "cvd_spot": "1.0", "swing_trade": "1.0",
                                     "rotacao_mercado": "1.0", "cenarios_btc": "1.0"},
            "cobertura": {"atualizados": sum(updated.values()), "esperados": len(MARKETS) * len(PERIODS)},
            "cobertura_modulos": modules,
            "radar_btc": {"mercado": BITSTAMP, "periodo_base": RADAR_PERIOD,
                          "periodo_confirmacao": CONFIRMATION_PERIOD, "estado": state, "motivo": reason,
                          "niveis": levels},
            "checklist": checklist,
            "ranking_altcoins": {"janela": "24h", "referencia": BENCHMARK, "ativos": ranking},
            "derivativos": {"estado": "INCONCLUSIVO", "explicacao": "Consulta opcional nesta execução. Use --derivativos."},
            "contexto_institucional": {"estado": "NÃO IMPLEMENTADO", "explicacao": "Sem conector institucional validado."},
            "configuracao": asdict(settings), "mercados": instruments}
    report["swing_trade"] = analyze_swing(report, all_series, settings, as_of, positions)
    report["rotacao_mercado"] = analyze_rotation(all_series, settings, as_of)
    report["cenarios_btc"] = scenarios(report["swing_trade"], report["rotacao_mercado"], settings, timestamp)
    report["qualidade"] = module_quality(report)
    report["sintese"] = consolidate(report)
    return report


def module_quality(report):
    rows = [row for market in report["mercados"].values() for row in market["periodos"].values()]
    flows = [market["fluxo_cvd"]["janelas"]["4h"] for market in report["mercados"].values() if "fluxo_cvd" in market]
    count = len(rows)
    derivatives = report["derivativos"]
    comparison = report.get("comparacao", {})
    return {"referencia_utc": report["referencia_utc"], "ohlcv": report["cobertura"],
            "rsi14": {"disponiveis": sum(row["rsi14"] is not None for row in rows), "esperados": count},
            "estrutura": {"disponiveis": sum(row["estrutura"] is not None for row in rows), "esperados": count},
            "divergencia_rsi14": {"pares_avaliados": sum(row["divergencias"]["rsi14"].get("pares_avaliados", 0) for row in rows),
                                  "periodos_avaliados": sum(row["divergencias"]["rsi14"].get("pares_avaliados", 0) > 0 for row in rows),
                                  "esperados": count},
            "cvd_spot_4h": {"disponiveis": sum(row["estado"] == "CONFIRMADO" for row in flows), "esperados": len(flows)},
            "forca_relativa": {"pares": len(report["rotacao_mercado"]["pares_relativos"]), "fonte": "Binance Spot"},
            "derivativos": {"estado_coleta": derivatives["estado"], "modo": derivatives.get("modo"),
                            "mercados_com_metricas_publicadas": sum("fontes" in row for row in derivatives.get("mercados", {}).values())},
            "comparacao": comparison.get("estado", "NÃO VERIFICADO"),
            "dominancia": report["rotacao_mercado"]["dominancia"]["estado"],
            "etfs_macro_noticias": report["contexto_institucional"]["estado"],
            "backtest_de_swing": "NÃO VERIFICADO FORA DA AMOSTRA"}


def consolidate(report):
    """Destaca a evidência técnica e indica onde encontrar o contexto independente."""
    rows = report["mercados"][BITSTAMP]["periodos"]
    trend = {}
    for period in (RADAR_PERIOD, CONFIRMATION_PERIOD):
        row = rows[period]
        structure = row["estrutura"]["estrutura_pivos"] if row["estrutura"] else None
        trend[period] = {"estado": row["qualidade_dados"], "tendencia": structure["tendencia"] if structure else None,
                         "ultimo_evento": structure["eventos"][-1] if structure and structure["eventos"] else None}
    derivatives = report["derivativos"]
    symbol = derivatives.get("referencias_por_ativo", {}).get("BTC", "BTCUSDT")
    futures = derivatives.get("mercados", {}).get(symbol, {})
    spot = report["mercados"][BENCHMARK]["fluxo_cvd"]
    momentum = {period: rows[period]["divergencias"]["rsi14"]["estado"] for period in trend}
    comparison = report.get("comparacao", {})
    changed = comparison.get("estado_btc_anterior") != comparison.get("estado_btc_atual")
    new_structure = any("/estrutura/" in event["id"] and event["id"].startswith(BITSTAMP + "/1h/")
                        and event["atual"] in ("CONFIRMADO", "INVALIDADO") for event in comparison.get("eventos", ()))
    return {"escopo_classificacao": "Regras técnicas Bitstamp 1h/4h.",
            "regra_de_leitura": "Compare spot e perpétuos apenas com o mesmo horário final e janela.",
            "evidencias_favoraveis_ao_setup_altista": [item for item in report["checklist"] if item["estado"] == "CONFIRMADO"],
            "evidencias_contrarias_ao_setup_altista": [item for item in report["checklist"] if item["estado"] == "NÃO ATINGIDO"],
            "lacunas_do_setup_altista": [item for item in report["checklist"] if item["estado"] not in ("CONFIRMADO", "NÃO ATINGIDO")],
            "estrutura": trend, "divergencia_rsi": momentum,
            "fluxo": {"spot_btc_1h": spot["janelas"]["1h"],
                      "futures_btc_1h": futures.get("fluxo_cvd", {}).get("janelas", {}).get("1h"),
                      "mercado_futures_btc": futures.get("mercado")},
            "derivativos": {"estado": derivatives["estado"], "rede": derivatives.get("rede"),
                            "funding_btc": futures.get("funding", {}).get("estado"),
                            "oi_btc": futures.get("open_interest", {}).get("estado")},
            "forca_relativa": report["ranking_altcoins"], "institucional": report["contexto_institucional"],
            "reavaliar_contexto_externo": {"estado": "CONFIRMADO" if changed or new_structure else "NÃO ATINGIDO"
                if comparison.get("estado") == "CONFIRMADO" else "DADOS INSUFICIENTES",
                "mudanca_de_classificacao": changed if comparison.get("estado") == "CONFIRMADO" else None,
                "evento_estrutural_1h_novo": new_structure if comparison.get("estado") == "CONFIRMADO" else None}}


def derivatives_status(derivatives):
    """Descreve validação pública sem incluir valores de mercado do provedor."""
    markets = {}
    for symbol, entry in derivatives.get("mercados", {}).items():
        if "fontes" not in entry:
            markets[symbol] = {"mercado": entry.get("mercado", symbol), "estado": entry["estado"]}
            continue
        markets[symbol] = {name: entry[name]["estado"] for name in ("funding", "open_interest", "fluxo_cvd", "liquidacoes")
                           if name in entry}
    return {"estado": derivatives["estado"], "rede": derivatives.get("rede"),
            "referencia_utc": derivatives.get("referencia_utc"), "modo": "somente_status",
            "validacao_por_mercado": markets,
            "explicacao": "O relatório público apresenta o resultado da coleta, sem os valores de mercado dos derivativos."}


def decimal(value, digits=2):
    if value is None:
        return "—"
    return f"{value:,.{digits}f}".translate(str.maketrans(",.", ".,"))


def swing_markdown(report):
    swing = report["swing_trade"]
    ranking = swing["ranking"]
    candidate = ranking["melhor_candidato"]
    intro = (f"{candidate} atende aos critérios técnicos deste ciclo." if candidate else
             f"Nenhum ativo atende ao conjunto de critérios para buscar {swing['objetivo_pct']:g}% nesta coleta.")
    lines = ["## Swing spot · dias a semanas", "", intro, "",
             "| Ativo | Regime macro | Leitura do setup | Referência 1h | Stop técnico | Invalidação | Espaço técnico | Score |",
             "| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |"]
    for item in ranking["qualidade_setup"]:
        current = swing["ativos"][item["ativo"]]
        levels = current["niveis"]
        stop = (levels["stop_operacional"] or {}).get("preco")
        invalidation = (levels["invalidacao_estrutural"] or {}).get("preco")
        lines.append(f"| {item['ativo']} | {current['regime_macro']} | {current['estado']} | "
                     f"{decimal(levels['referencia'])} | {decimal(stop)} | {decimal(invalidation)} | "
                     f"{decimal(levels['espaco_ate_barreira_pct'])}% | {decimal(item['score'])} |")
    lines.append("")
    for label, key in (("Potencial até a primeira resistência", "potencial_tecnico"),
                       ("Entrada ajustada ao risco", "entrada_ajustada_ao_risco"), ("Força relativa de 7 e 30 dias", "forca_relativa")):
        ordered = [row["ativo"] for row in ranking[key] if row["valor"] is not None]
        lines.append(f"- **{label}** · {' → '.join(ordered) or 'dados insuficientes'}.")
    for name, item in swing["ativos"].items():
        levels = item["niveis"]
        lines.extend(["", f"### {name} · {item['mercado_tecnico']}", "", item["gatilho_mudanca"]])
        if levels["lacuna"]:
            lines.append(levels["lacuna"])
        entries = [f"{label} {decimal(area['de'])}–{decimal(area['ate'])} ({area['gatilho']})"
                   for label, area in levels["entradas"].items() if area is not None]
        if entries:
            lines.extend(["", "- **Entradas condicionais** · " + " | ".join(entries)])
        if levels["alvos_matematicos"]:
            targets = ", ".join(f"{target['pct']}% em {decimal(target['preco'])}" for target in levels["alvos_matematicos"])
            lines.append(f"- **Alvos matemáticos** · {targets}.")
        if levels["barreira_tecnica"]:
            barrier = levels["barreira_tecnica"]
            lines.append(f"- **Primeira barreira de swing** · {decimal(barrier['preco'])} em {barrier['periodo']}.")
        for check in item["evidencias"]:
            lines.append(f"- **{check['criterio']} · {check['estado']}**. {check['explicacao']}")
    lines.extend(["", "## Rotação no universo monitorado", "", report["rotacao_mercado"]["regime_precos_7d"] + ".",
                  report["rotacao_mercado"]["dominancia"]["motivo"], "",
                  "Pontuações descritivas. O detalhamento dos componentes, da cobertura e dos pares relativos está no JSON.", ""])
    return lines


def markdown(report):
    radar, coverage = report["radar_btc"], report["cobertura"]
    levels = radar["niveis"]
    lines = ["# Crypto Radar AI", "", f"Referência UTC **{report['referencia_utc']}**",
             f"Cobertura de candles fechados **{coverage['atualizados']}/{coverage['esperados']}**", "",
             f"## {radar['estado']}", "", radar["motivo"], "",
             f"Período base **{radar['periodo_base']}** e confirmação altista **{radar['periodo_confirmacao']}**.", ""]
    lines.extend([f"Níveis do BTC na Bitstamp em USD · modo {levels['modo']} · {levels['estado']}.", ""])
    if levels["estado"] == "CONFIRMADO":
        lines.extend([f"Resistência {decimal(levels['resistencia_usd'])}, "
                      f"suporte {decimal(levels['suporte_inferior_usd'])}–{decimal(levels['suporte_superior_usd'])} "
                      f"e invalidação {decimal(levels['invalidacao_usd'])}.", ""])
    comparison = report.get("comparacao")
    if comparison:
        message = comparison.get("explicacao") or (
            f"Referência anterior **{comparison['referencia_anterior_utc']}**, "
            f"{comparison['candles_repetidos']} fechamentos repetidos, "
            f"{len(comparison['mudancas'])} atualizados e {len(comparison['eventos'])} mudanças de eventos."
        )
        lines.extend(["## Comparação com a coleta anterior", "", message, ""])
        swing_comparison = comparison.get("swing_trade", {})
        if swing_comparison.get("estado") == "CONFIRMADO":
            lines.extend([f"Swing spot comparado com **{swing_comparison['referencia_anterior_utc']}**. "
                          f"{len(swing_comparison['mudancas'])} mudanças de setup ou regime.", ""])
    if "swing_trade" in report:
        lines.extend(swing_markdown(report))
    lines.extend(["## Checklist técnico", ""])
    for item in report["checklist"]:
        lines.append(f"- **{item['periodo']} · {item['condicao'].replace('_', ' ')} · {item['estado']}**. "
                     f"Observado {decimal(item['valor'])}. Critério {item['criterio']['operador']} "
                     f"{decimal(item['criterio']['valor'])}. {item['explicacao']}")
    lines.append("")
    ranking = report["ranking_altcoins"]
    if ranking["ativos"]:
        lines.extend(["## Força das altcoins em 24h contra BTC Spot", ""])
        for asset in ranking["ativos"]:
            lines.append(f"- **{asset['mercado']}**. Variação relativa {decimal(asset['variacao_relativa_pct'])}% e "
                         f"retorno absoluto {decimal(asset['retorno_absoluto_pct'])}% até {asset['fim_utc']}.")
        lines.append("")
    futures = report["derivativos"]
    provider = f" · {futures['rede']}" if futures.get("rede") else ""
    lines.extend([f"## Derivativos{provider}", "", f"**{futures['estado']}**. {futures.get('explicacao', '')}", ""])
    for symbol, metrics in futures.get("validacao_por_mercado", {}).items():
        labels = ", ".join(f"{name.replace('_', ' ')} {state}" for name, state in metrics.items() if name != "mercado")
        lines.append(f"- **{symbol}**. {labels}.")
    for symbol, entry in futures.get("mercados", {}).items():
        if "funding" in entry:
            funding_rate = (entry["funding"]["ultimo_liquidado"] or {}).get("taxa")
            open_interest = entry["open_interest"]["variacoes"]["1h"]
            futures_cvd = entry["fluxo_cvd"]["janelas"]["1h"]
            lines.append(f"- **{symbol}**. Funding {entry['funding']['estado']}, "
                         f"taxa liquidada {decimal(funding_rate * 100 if funding_rate is not None else None, 4)}%. "
                         f"OI 1h {open_interest['estado']} com variação em base {decimal(open_interest.get('base_pct'))}%. "
                         f"CVD 1h {futures_cvd['estado']} em {decimal(futures_cvd.get('cvd_base'))} {entry['fluxo_cvd']['unidade_base']}.")
            if "janelas" in entry.get("liquidacoes", {}):
                liquidation = entry["liquidacoes"]["janelas"]["1h"]
                lines.append(f"  - Liquidações 1h {liquidation['estado']} em {decimal(liquidation['volume_base'])} "
                             f"{entry['liquidacoes']['unidade_base']}.")
        else:
            lines.append(f"- **{symbol}**. {entry['estado']}. {entry['explicacao']}")
    lines.append("")
    for market, data in report["mercados"].items():
        lines.extend([f"## {data['exchange']} · {data['par']}", "",
                      "| Período | Abertura → fim UTC do fechado | Fechamento | RSI14 | Volume relativo | Δ vs. BTC | Em formação (UTC) |",
                      "|---|---|---:|---:|---:|---:|---|"])
        notes = []
        for period, row in data["periodos"].items():
            candle, opened = row["ultimo_fechado"], row["em_formacao"]
            strength = row.get("forca_vs_btc")
            span = f"{candle['inicio_utc']} → {candle['fim_exclusivo_utc']}" if candle else "—"
            close = decimal(candle["fechamento"]) if candle else "—"
            live = f"{opened['inicio_utc']} · {decimal(opened['fechamento'])}" if opened else "—"
            change = f"{decimal(strength['variacao_pct'])}%" if strength else "—"
            lines.append(f"| {period} | {span} | {close} | {decimal(row['rsi14'])} | "
                         f"{decimal(row['volume_relativo'])} | {change} | {live} |")
            for field, reason in row["ausencias"].items():
                notes.append(f"- **{period} · {field.replace('_', ' ')}**. {reason}")
            if market == BITSTAMP and row["estrutura"]:
                structure = row["estrutura"]
                trend = structure["estrutura_pivos"]["tendencia"]
                triangle = structure["triangulo"]
                description = structure["situacao"]
                if triangle:
                    description += (f". Linhas em USD: {decimal(triangle['linha_inferior'])} / "
                                    f"{decimal(triangle['linha_superior'])}. Fechamento {triangle['fechamento']}")
                notes.append(f"- **{period} · estrutura**. Tendência por pivôs {trend}. {description}.")
                for name, divergence in row["divergencias"].items():
                    notes.append(f"- **{period} · divergência {name}**. {divergence['estado']}.")
            for pattern in row["preco_volume"]["eventos"]:
                notes.append(f"- **{period} · {pattern['tipo']} · {pattern['estado']}**. "
                             f"Candle fechado em {pattern['observado_em_utc']}.")
        spot = data.get("fluxo_cvd")
        if spot:
            window = spot["janelas"]["1h"]
            notes.append(f"- **CVD spot 1h · {window['estado']}**. "
                         f"{decimal(window.get('cvd_base'))} {spot['unidade_base']} até {window.get('fim_utc', '—')}.")
        lines.extend(["", *notes, ""])
    return "\n".join(lines)


def save_report(report, directory):
    directory.mkdir(parents=True, exist_ok=True)
    outputs = {"radar.json": json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
               "radar.md": markdown(report)}
    for name, content in outputs.items():
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="\n", dir=directory,
                                         prefix=f".{name}.", delete=False) as output:
            temp_path = output.name
            try:
                output.write(content)
                output.close()
                os.replace(temp_path, directory / name)
            finally:
                if os.path.exists(temp_path):
                    os.unlink(temp_path)
