"""Pulso técnico intradiário sobre contexto macro validado e fonte injetada."""

from concurrent.futures import ThreadPoolExecutor

from .analysis import relative_strength
from .avwap import SLOTS, unavailable_slots
from .flow import flow_report
from .informational_evidence import FIELD, market_evidence
from .market import BENCHMARK, BITSTAMP, MARKETS, utc_text
from .operational import operational_context
from .report import collect_market, summarize
from .strategic_context import ContextRejected, check_candles, epoch, native_source, validate_context
from .strength import windows_against
from .swing import split_levels
from .trade_path import confirmed_levels

PULSE_PERIODS = ("5m", "15m", "30m", "1h", "2h", "4h")
NOT_EVALUATED = ("swing_trade", "rotacao_mercado", "cenarios_btc", "historico_licenciado", "paridade_spot",
                 "derivativos", "dominancia", "contexto_institucional", "carteira", "p04", "comparacao_sqlite")
ETH = "BINANCE:ETHUSDT"


def macro_observation(reference, live, as_of):
    protection = reference["ultimo_fundo_protegido"]
    pivot = protection["pivo"] if protection is not None else None
    price = live["fechamento"] if live is not None else None
    if pivot is None:
        state = "SEM_FUNDO_PROTEGIDO"
    elif protection["perdido_em_utc"] is not None:
        state = "PROTECAO_JA_PERDIDA"
    elif live is None:
        state = "DADOS_INSUFICIENTES"
    elif price < pivot["preco"]:
        state = "ABAIXO_PRELIMINAR"
    elif live["minima"] < pivot["preco"]:
        state = "RECUPERACAO_PRELIMINAR"
    else:
        state = "ACIMA_OU_NO_NIVEL_OBSERVADO"
    return {"fim_fechado_referencia_utc": reference["fim_fechado_utc"],
            "estado_fundo_protegido_referencia": reference["estado_fundo_protegido"],
            "pivo_protegido": pivot, "observado_em_utc": utc_text(as_of) if live is not None else None,
            "preco_recente": price, "estado_observacao": state,
            "limite_escopo": ("Observação do candle 5m em formação; não confirma fechamento macro "
                             "nem cobre todas as varreduras do período.")}


def build_private_pulse(source, as_of, settings, *, context_raw, expected_sha256, expected_origin, engine_sha,
                        p04_spot=False, informational=False):
    if type(p04_spot) is not bool:
        raise ValueError("Escopo AVWAP inválido.")
    options = {"p04": True} if p04_spot else {}
    context = validate_context(context_raw, expected_sha256=expected_sha256, expected_origin=expected_origin,
                               as_of=as_of, settings=settings, engine_sha=engine_sha)
    origin_cut = epoch(context["referencia_utc"]) if informational else None
    with ThreadPoolExecutor(max_workers=len(MARKETS) + 1) as pool:
        jobs = [pool.submit(collect_market, source, market, settings.historico, as_of, PULSE_PERIODS)
                for market in MARKETS]
        price_ticks = getattr(source, "price_ticks", None)
        tick_job = pool.submit(price_ticks) if callable(price_ticks) else None
        raw = dict(job.result() for job in jobs)
        ticks = tick_job.result() if tick_job else {}

    markets, all_series = {}, {}
    updated = 0
    for market, (exchange, pair) in MARKETS.items():
        rows, series, validated = {}, {}, {}
        for period in PULSE_PERIODS:
            candles, error = raw[market][period]
            invalid = False
            if error is not None:
                error = "Fonte OHLCV indisponível."
            try:
                check_candles(candles, period, as_of)
            except ContextRejected:
                invalid = True
                candles, error = [], "Série OHLCV inválida ou fora do corte."
            if informational and error is None:
                validated[period] = candles
            row, closed = summarize(candles, market, period, as_of, settings, error, **options)
            if invalid and p04_spot and market != BITSTAMP and period in SLOTS:
                row["avwap"] = unavailable_slots(market, native_source(market), period, as_of, "DADOS_INVALIDOS", error)
            current = row["situacao"] == "atualizado"
            updated += current
            rows[period], series[period] = row, closed if current else []
            if market not in (BITSTAMP, BENCHMARK):
                row["forca_vs_btc"] = relative_strength(series[period], all_series[BENCHMARK][period],
                                                         settings.janela_forca)
                if row["forca_vs_btc"] is None:
                    row["ausencias"]["forca_vs_btc"] = "Séries atuais, contínuas e sincronizadas da Binance necessárias."
        reference = context["mercados"][market]
        levels = {"suportes": [], "resistencias": []}
        if series["1h"] or informational:
            current_levels = confirmed_levels({**series, "1d": [], "1w": []}, settings)
            tagged = [{**item, "origem": "ATUAL"} for item in current_levels]
            tagged.extend({**item, "origem": "REFERENCIA_FULL"} for item in reference["niveis_1d_1w"])
        if series["1h"]:
            supports, resistances = split_levels(tagged, series["1h"][-1].close)
            levels = {"suportes": supports[:5], "resistencias": resistances[:5]}
        live = rows["5m"]["em_formacao"] if series["5m"] else None
        instrument = {"exchange": exchange, "par": pair, "fonte_ohlcv": native_source(market), "periodos": rows,
                      "niveis_referencia": levels, "macro_observacao": {
                          period: macro_observation(ref, live, as_of) for period, ref in reference["periodos"].items()}}
        instrument["operacional"] = operational_context(instrument, series, levels, as_of, settings)
        if informational:
            instrument[FIELD] = market_evidence(market, instrument, validated, as_of, settings, levels,
                                                tagged=tagged, reference=reference, origin_cut=origin_cut)
        if market in ticks:
            instrument["tick_preco"], instrument["fonte_tick_preco"] = ticks[market]
        if market != BITSTAMP:
            instrument["fluxo_cvd"] = flow_report(market, native_source(market), "spot", series, settings, as_of)
        markets[market], all_series[market] = instrument, series

    for market, instrument in markets.items():
        if market in (BITSTAMP, BENCHMARK):
            continue
        references = (BENCHMARK,) if market == ETH else (BENCHMARK, ETH)
        horizons = {target: windows_against(all_series[market], all_series[target]) for target in references}
        for windows in horizons.values():
            del windows["30d"]
        instrument["forca_relativa"] = {"janelas": horizons}
    expected = len(MARKETS) * len(PULSE_PERIODS)
    not_evaluated = list(NOT_EVALUATED)
    if p04_spot:
        index = not_evaluated.index("p04")
        not_evaluated[index:index + 1] = ["p04_residuais", "p04_matrizes", "p04_premium", "p04_carteira"]
    return {"versao": 1, "tipo": "pulso_privado_tecnico_v1", "referencia_utc": utc_text(as_of),
            "escopo": "Atualização técnica intradiária; não é radar completo nem autorização de execução.",
            "contexto_estrategico_ref": {**{key: context[key] for key in ("origem", "referencia_utc", "expira_em_utc")},
                                         "sha256": expected_sha256},
            "configuracao_sha256": context["configuracao_sha256"],
            "cobertura": {"atualizados": updated, "esperados": expected},
            "estado": "TECNICO_COMPLETO" if updated == expected else "TECNICO_INCOMPLETO",
            "mercados": markets, "modulos_nao_avaliados": not_evaluated}
