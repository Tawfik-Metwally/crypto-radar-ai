import logging
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from dataclasses import asdict, replace

from .analysis import classify, closed_tail, market_structure, relative_strength, relative_volume, rsi_wilder
from .avwap import SLOTS, anchored_slots, causal_prefix, context_size, unavailable_slots
from .checklist import btc_checklist
from .dependence_extra import CALCULATED, INVALID, analyze_extra, exact_window
from .divergence import find_divergences
from .flow import candle_delta, flow_report
from .indicators import atr_wilder, macd
from .kraken import compare_spot_futures
from .market import (BENCHMARK, BITSTAMP, BITSTAMP_OHLC, INTRADAY_PERIODS, MARKETS, MONTH,
                     PRIMARY_PERIODS, REPORT_PERIODS, SPOT_KLINES, CandleSource, MarketError, period_boundary, utc_text)
from .operational import intrabar, operational_context
from .report_export import LEVEL_FIELDS, markdown, save_report
from .report_quality import derivative_availability, derivatives_status, has_derivative_value, module_quality
from .price_volume import price_volume
from .rotation import ASSETS, analyze_rotation, scenarios
from .series import archive_data, months_context, save_archive, series_manifest
from .structure import price_pivots, swing_structure
from .strength import daily_relationship, windows_against
from .swing import analyze_swing, split_levels
from .trade_path import confirmed_levels

LOG = logging.getLogger(__name__)
RADAR_PERIOD = "1h"
CONFIRMATION_PERIOD = "4h"
P04_QUALITY = {"FONTE INDISPONÍVEL": "FONTE_INDISPONIVEL", "DADOS INSUFICIENTES": "DADOS_INSUFICIENTES",
               "DADOS ATRASADOS": "DADOS_ATRASADOS"}
P04_SCOPES = ("binance_analytics", "kraken_premium", "portfolio_diagnostic")
P04_LIMITATION = "Indicadores complementares; não são sinais nem alteram execução ou risco."


def normalize_p04_scopes(scopes):
    if (type(scopes) not in (tuple, list, set, frozenset)
            or any(type(scope) is not str or scope not in P04_SCOPES for scope in scopes)):
        raise ValueError("Escopos P04 inválidos.")
    normalized = tuple(scope for scope in P04_SCOPES if scope in scopes)
    if "portfolio_diagnostic" in normalized and "binance_analytics" not in normalized:
        raise ValueError("Diagnóstico P04 exige binance_analytics.")
    return normalized


def p04_metadata(scopes, reference):
    return {"versao": "p04_private_v1", "escopos": list(scopes), "referencia_utc": reference,
            "estado_por_escopo": {scope: "HABILITADO" if scope in scopes else "NAO_HABILITADO" for scope in P04_SCOPES},
            "limitacao": P04_LIMITATION}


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


def summarize(candles, market, period, as_of, settings, error, *, p04=False):
    closed = closed_tail(candles)
    latest = closed[-1] if closed else None
    opened = next((candle for candle in candles if not candle.closed), None)
    current_start = period_boundary(as_of, period)
    reasons = {}
    rsi = [None] * len(closed)
    volume = None
    structure = None
    atr = [None]
    macd_values = None
    divergences = {}
    volume_patterns = None
    use_avwap = p04 and period in SLOTS
    avwap = None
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
        if len(closed) >= settings.minimo_rsi or period == MONTH and len(closed) >= 15:
            rsi = rsi_wilder(closes)
            if len(closed) < settings.minimo_rsi:
                reasons["aquecimento_rsi14"] = "RSI mensal calculado com histórico inferior à janela de estabilização configurada."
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
        events = None
        if use_avwap and market != BITSTAMP:
            status, reason, _ = exact_window(candles, period, as_of, context_size(settings, period))
            if status == CALCULATED and not causal_prefix(closed, period, current_start):
                status, reason = INVALID, "Prefixo usado na estrutura contém candles inválidos ou fora do corte."
            if status == CALCULATED and period == "1h":
                events = []
        structure_options = {"events_out": events} if events is not None else {}
        structure["estrutura_pivos"] = swing_structure(closed, pivots, atr, market, period, **structure_options)
        if use_avwap and market != BITSTAMP:
            avwap = (anchored_slots(candles, market, SPOT_KLINES, period, as_of, settings, pivots, events or ())
                     if status == CALCULATED else unavailable_slots(market, SPOT_KLINES, period, as_of, status, reason))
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
    result = {"situacao": state, "qualidade_dados": quality, "fechados_consecutivos": len(closed),
            "historico_solicitado": settings.historico, "fechados_recebidos": sum(bar.closed for bar in candles),
            "inicio_fechado_esperado_utc": utc_text(period_boundary(as_of, period, -1)),
            "ultimo_fechado": candle_data(latest), "em_formacao": candle_data(opened),
            "rsi14": rsi[-1] if rsi else None, "rsi14_anterior": rsi[-2] if len(rsi) >= 2 else None,
            "volume_relativo": volume, "atr14": atr[-1], "macd": macd_values, "divergencias": divergences,
            "estrutura": structure, "preco_volume": volume_patterns or {"estado": quality, "eventos": []},
            "intrabar": intrabar(candles, closed, period, as_of, settings), "ausencias": reasons}
    if use_avwap:
        if market == BITSTAMP:
            avwap = anchored_slots(candles, market, BITSTAMP_OHLC, period, as_of, settings, (), ())
        elif avwap is None:
            status, reason, _ = exact_window(candles, period, as_of, context_size(settings, period))
            if status == CALCULATED and not causal_prefix(closed, period, current_start):
                status, reason = INVALID, "Prefixo usado na estrutura contém candles inválidos ou fora do corte."
            elif status != INVALID:
                status, reason = P04_QUALITY[quality], reasons["dados"]
            avwap = unavailable_slots(market, SPOT_KLINES, period, as_of, status, reason)
        result["avwap"] = avwap
    return result, closed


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


def collect_market(client, market, history, as_of, periods=REPORT_PERIODS):
    result = {}
    # Buscar 1w antes de 1d permite reaproveitar os candles diários da Bitstamp.
    for period in reversed(periods):
        try:
            result[period] = (client.candles(market, period, history, as_of), None)
        except MarketError as error:
            result[period] = ([], str(error))
    return market, result


def build_report(client: CandleSource, as_of, settings, include_history=False, positions=None, *,
                 archive_dir=None, derivatives=None, public=False, p04=False):
    if p04 and (public or archive_dir is not None or include_history):
        raise ValueError("P04 permite somente relatório em memória.")
    if derivatives is not None and "premium_mark_index" in derivatives and (not p04 or public):
        raise ValueError("Premium exige relatório P04 em memória.")
    return _build_report_core(client, as_of, settings, include_history, positions, archive_dir=archive_dir,
                              derivatives=derivatives, public=public, p04_spot=p04, p04_premium=p04)


def build_private_report(client, as_of, settings, *, derivatives=None, p04_scopes=()):
    scopes = normalize_p04_scopes(p04_scopes)
    premium = "kraken_premium" in scopes
    if derivatives is not None and "premium_mark_index" in derivatives and not premium:
        raise ValueError("Premium exige escopo kraken_premium.")
    return _build_report_core(client, as_of, settings, False, None, archive_dir=None, derivatives=derivatives,
                              public=True, p04_spot="binance_analytics" in scopes, p04_premium=premium)


def _build_report_core(client, as_of, settings, include_history, positions, *, archive_dir, derivatives,
                       public, p04_spot, p04_premium):
    if p04_spot or p04_premium:
        derivatives = deepcopy(derivatives)
    instruments = {}
    benchmark = {}
    all_series = {}
    p04_series = {}
    p04_options = {"p04": True} if p04_spot else {}
    updated = {period: 0 for period in REPORT_PERIODS}
    with ThreadPoolExecutor(max_workers=len(MARKETS) + 1) as pool:
        futures = [pool.submit(collect_market, client, market, settings.historico, as_of) for market in MARKETS]
        price_ticks = getattr(client, "price_ticks", None)
        tick_job = pool.submit(price_ticks) if price_ticks else None
        datasets = dict(future.result() for future in futures)
        ticks = tick_job.result() if tick_job else {}
    for market, (exchange, pair) in MARKETS.items():
        periods = {}
        series = {}
        source = BITSTAMP_OHLC if market == BITSTAMP else SPOT_KLINES
        for period in REPORT_PERIODS:
            candles, error = datasets[market][period]
            row, closed = summarize(candles, market, period, as_of, settings, error, **p04_options)
            if p04_spot and period == "1d" and market in ASSETS.values() and row["situacao"] == "atualizado":
                p04_series[market] = {period: candles}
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
            if period == MONTH:
                monthly = months_context(closed, market, settings)
                if public:
                    row["ciclos_mensais"] = {"estado": monthly["estado"], "historico_consecutivo": len(closed),
                        "primeiro_mes_utc": monthly["primeiro_mes_utc"],
                        "ultimo_retorno": next(iter(monthly["retornos"][-1:]), None),
                        "sequencia_interna": monthly["interna"]["sequencia"],
                        "sequencia_externa": monthly["externa"]["sequencia"],
                        "escopo": "A série mensal e os eventos históricos ficam disponíveis na coleta local."}
                else:
                    row["ciclos_mensais"] = monthly
            periods[period] = row
        instruments[market] = {"exchange": exchange, "par": pair, "produto": "spot", "fonte_ohlcv": source,
                               "periodos": periods, "capacidades": {"ohlcv": True, "historico": True,
                               "cvd_de_agressao": market != BITSTAMP, "funding": False, "open_interest": False,
                               "liquidacoes": False}}
        if market in ticks:
            instruments[market]["tick_preco"], instruments[market]["fonte_tick_preco"] = ticks[market]
        if market != BITSTAMP:
            instruments[market]["fluxo_cvd"] = flow_report(market, source, "spot", series, settings, as_of)
        all_series[market] = series

    reference = instruments[BITSTAMP]["periodos"]
    timestamp = utc_text(as_of)
    state, reason, levels, checklist = evaluate_btc(reference, settings, timestamp)
    modules = {name: {"atualizados": sum(updated[period] for period in periods),
                      "esperados": len(MARKETS) * len(periods)} for name, periods in
               (("tecnico_principal", PRIMARY_PERIODS), ("tecnico_intradiario", INTRADAY_PERIODS),
                ("tecnico_mensal", (MONTH,)))}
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
    report = {"versao": 1, "versao_algoritmo": "2.2", "referencia_utc": timestamp,
            "versoes_metodologia": {"tecnico": "2.0", "ohlcv": "1.0", "rsi14": "1.0", "macd": "1.0", "atr14": "1.0",
                                     "estrutura": "1.0", "cvd_spot": "1.0", "swing_trade": "2.0",
                                     "rotacao_mercado": "2.0", "cenarios_btc": "2.0", "dominancia": "1.0"},
            "cobertura": {"atualizados": sum(updated.values()), "esperados": len(MARKETS) * len(REPORT_PERIODS)},
            "cobertura_modulos": modules,
            "radar_btc": {"mercado": BITSTAMP, "periodo_base": RADAR_PERIOD,
                          "periodo_confirmacao": CONFIRMATION_PERIOD, "estado": state, "motivo": reason,
                          "niveis": levels},
            "checklist": checklist,
            "ranking_altcoins": {"janela": "24h", "referencia": BENCHMARK, "ativos": ranking},
            "derivativos": {"estado": "INCONCLUSIVO", "explicacao": "Consulta opcional nesta execução. Use --derivativos."},
            "contexto_institucional": {"estado": "NÃO IMPLEMENTADO", "explicacao": "Sem conector institucional validado."},
            "configuracao": asdict(settings), "mercados": instruments}
    if derivatives is not None:
        if derivatives.get("rede") == "Kraken Futures" and derivatives.get("modo") != "somente_status":
            compare_spot_futures(derivatives, all_series)
        report["derivativos"] = derivatives
    report["swing_trade"] = analyze_swing(report, all_series, settings, as_of, positions)
    swing_markets = {item["mercado_tecnico"]: item for item in report["swing_trade"]["ativos"].values()}
    for market, instrument in instruments.items():
        swing = swing_markets.get(market)
        instrument["operacional"] = operational_context(instrument, all_series[market], swing["niveis"] if swing else {},
                                                       as_of, settings)
        if swing:
            swing["mapa_operacional"]["intrabar"] = instrument["operacional"]["avaliacao_preco"]
    report["rotacao_mercado"] = analyze_rotation(all_series, settings, as_of)
    report["cenarios_btc"] = scenarios(report["swing_trade"], report["rotacao_mercado"], settings, timestamp)
    report["qualidade"] = module_quality(report)
    report["sintese"] = consolidate(report)
    if p04_spot:
        report["rotacao_mercado"]["analitica_p04"] = analyze_extra(p04_series, as_of)
    manifest = series_manifest(report, datasets, archive_dir is not None)
    if archive_dir is not None:
        manifest.update(save_archive(archive_data(manifest, datasets, settings), archive_dir))
    report["series_historicas"] = manifest
    return report


def build_pulse(client, as_of, settings):
    periods = ("5m", "15m", "1h", "4h")
    history = min(settings.historico, max(settings.minimo_rsi, settings.janela_pivos + 1, settings.janela_volume + 1, 50))
    with ThreadPoolExecutor(max_workers=len(MARKETS)) as pool:
        datasets = dict(pool.map(lambda market: collect_market(client, market, history, as_of, periods), MARKETS))
    markets = {}
    for market, raw in datasets.items():
        rows, series = {}, {}
        for period, (bars, error) in raw.items():
            row, closed = summarize(bars, market, period, as_of, settings, error)
            row["historico_solicitado"] = history
            rows[period] = row
            series[period] = closed if row["situacao"] == "atualizado" else []
        instrument = {"periodos": rows, "fonte_ohlcv": BITSTAMP_OHLC if market == BITSTAMP else SPOT_KLINES}
        last = rows["1h"]["ultimo_fechado"]
        levels = {}
        if last and series["1h"]:
            pivots = confirmed_levels({**series, "1d": [], "1w": []}, settings)
            supports, resistances = split_levels(pivots, last["fechamento"])
            levels = {"suportes": supports[:5], "resistencias": resistances[:5]}
        instrument["operacional"] = operational_context(instrument, series, levels, as_of, settings)
        if market != BITSTAMP:
            flow = flow_report(market, SPOT_KLINES, "spot", series, settings, as_of)
            instrument["cvd_spot"] = {name: flow["janelas"][name] for name in ("15m", "1h", "4h")}
        markets[market] = instrument
    return {"versao": 1, "tipo": "pulso_operacional", "referencia_utc": utc_text(as_of),
            "escopo": "Atualiza preço, estrutura local, reteste e CVD Spot. Consulte o radar completo para o mapa de swing.",
            "cobertura": {"atualizados": sum(row["situacao"] == "atualizado" for market in markets.values()
                                            for row in market["periodos"].values()),
                          "esperados": len(markets) * len(periods)}, "mercados": markets}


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
                            "disponibilidade": derivative_availability(derivatives),
                            "funding_btc": futures.get("funding", {}).get("estado"),
                            "oi_btc": futures.get("open_interest", {}).get("estado")},
            "forca_relativa": report["ranking_altcoins"], "institucional": report["contexto_institucional"],
            "reavaliar_contexto_externo": {"estado": "CONFIRMADO" if changed or new_structure else "NÃO ATINGIDO"
                if comparison.get("estado") == "CONFIRMADO" else "DADOS INSUFICIENTES",
                "mudanca_de_classificacao": changed if comparison.get("estado") == "CONFIRMADO" else None,
                "evento_estrutural_1h_novo": new_structure if comparison.get("estado") == "CONFIRMADO" else None}}
