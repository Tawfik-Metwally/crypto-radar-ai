"""Compõe a entrega privada. Autorização, credenciais e caminhos ficam no acionador."""

import logging
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from time import monotonic, time

from .coinalyze import Client
from .coinalyze_aggregate import collect as collect_coinalyze
from .dependence_extra import paper_confirmed, portfolio_diagnostic
from .dominance import MAX_AGE
from .dominance_basket import dominance
from .flow_comparison import spot_futures_comparison
from .historical_archive import research_archive, save_private_archive
from .history import record_report
from .informational_evidence import attach_full_evidence
from .kraken import SYMBOLS, collect_kraken, collect_kraken_private
from .market import BITSTAMP, floor_period, utc_text
from .operational_archive import consolidate as consolidate_history, selection_plan
from .parity import ObservedSpot, check_archive
from .providers import coinalyze_spot, coinmarketcap
from .providers.context import collect_context
from .report import build_private_report, build_report, consolidate, normalize_p04_scopes, p04_metadata
from .report_export import order_book_lines, save_report, slow_context_lines, trades_lines, btc_fundamentals_lines, community_liquidity_lines
from .report_quality import has_derivative_value, module_quality
from .storage import write_json
from .strategic_context import canonical_bytes


LOG = logging.getLogger(__name__)


def optional_result(future, failed):
    try:
        return future.result()
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
        reason = failed.get("motivo") if isinstance(failed, dict) else None
        LOG.warning("%s (%s)", reason or "Fonte indisponível", type(exc).__name__)
        return failed


def timeline(report, kraken, shares, paper, as_of):
    hour = report["mercados"][BITSTAMP]["periodos"]["1h"]["ultimo_fechado"] or {}
    return {"spot_1h_esperado_utc": utc_text(floor_period(as_of, 3600)),
            "bitstamp_1h_fim_utc": hour.get("fim_exclusivo_utc"),
            "kraken_4h_fim_utc": {symbol: row.get("fluxo_cvd", {}).get("janelas", {}).get("4h", {}).get("fim_utc")
                                  for symbol, row in kraken["mercados"].items()},
            "coinalyze_15m_esperado_utc": utc_text(floor_period(as_of, 900)),
            "dominancia_dia_utc": shares.get("observado_em_utc"), "carteira_1m_fim_utc": paper.get("referencia_utc")}


def record_comparison(path, report):
    try:
        return record_report(path, report, retention_days=7)
    except (OSError, sqlite3.Error, ValueError):
        return {"estado": "FONTE INDISPONÍVEL", "explicacao": "Falha ao gravar a comparação."}


def availability(spot, manifest, kraken, coinalyze, context, cmc):
    return {"leitura_chat_destino": "Requer abrir o artefato desta execução com acesso à conta privada.",
            "spot_operacional": {"arquivo": "radar.json", "validado": dict(spot)},
            "ohlcv_licenciado": {"arquivo": "market_data.json.gz", "estado": manifest["estado"],
                                 "sha256_gzip": manifest.get("sha256_gzip"), "ausencias": manifest["lacunas"]},
            "ohlcv_operacional_exportado": manifest["historico_operacional"]["exportados"],
            "coinmarketcap": {"autorizacao": cmc["autorizacao"], "estado": cmc["estado"],
                              "series_exportadas": sum(row["exportado"] for row in cmc["series"].values())},
            "kraken": {"arquivo": "kraken.json", "contratos_com_valores": kraken["mercados_com_valores"]},
            "coinalyze": {"arquivo": "coinalyze.json", "estado": coinalyze["estado"],
                          "cobertura_por_contrato": "qualidade_por_contrato"},
            "contexto": {key: value["estado"] for key, value in context.items() if isinstance(value, dict)}}


def dominance_gate(shares, cmc, now):
    basket_ok = shares["estado"] == "CALCULADO" and shares.get("amostras", 0) >= 90
    current = cmc["series"].get("global_atual", {})
    observations = current.get("observacoes", ())
    dominance_stamp = observations[-1].get("dominancia_observada_utc") if observations else None
    stamp = coinmarketcap.instant(dominance_stamp or current.get("ultimo_utc"), now)
    global_ok = (current.get("validado") is True and stamp is not None
                 and now - datetime.fromisoformat(stamp.replace("Z", "+00:00")).timestamp() <= MAX_AGE)
    if global_ok and not basket_ok:
        LOG.warning("Cesta auxiliar Coin Metrics: %s (%d amostras). Dominância global CoinMarketCap atualizada e validada.",
                    shares["estado"], shares.get("amostras", 0))
    return basket_ok or global_ok, global_ok


def collect_report(directory, as_of, settings, source, *, portfolio, coinalyze_key=None, cmc_key=None,
                   permissions=(), revisions=None, on_full_complete=None, p04_scopes=(), informational=False,
                   book_capture=None, slow_context=False, trades_capture=None, btc_fundamentals_capture=None, community_liquidity_capture=None, fet_capture=None, pendle_capture=None):
    scopes = normalize_p04_scopes(p04_scopes)
    spot = ObservedSpot(source)
    shared = Client(coinalyze_key) if coinalyze_key else None
    probe_deadline = monotonic() + 238
    directory.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=7) as pool:
        kraken_job = (pool.submit(collect_kraken_private, as_of, p04_premium=True)
                      if "kraken_premium" in scopes else pool.submit(collect_kraken, as_of))
        dominance_job = pool.submit(dominance, as_of)
        archive_job = pool.submit(research_archive, as_of, settings)
        coinalyze_job = pool.submit(collect_coinalyze, as_of, coinalyze_key, client=shared)
        paper_job = pool.submit(portfolio, as_of)
        context_job = pool.submit(collect_context, as_of)
        cmc_job = pool.submit(coinmarketcap.collect, as_of, cmc_key, "coinmarketcap" in permissions)
        kraken = kraken_job.result()
        covered = [symbol for symbol in SYMBOLS.values() if has_derivative_value(kraken["mercados"].get(symbol, {}))]
        kraken.update(versao=1, modo="numerico_privado", mercados_com_valores=covered,
                      escopo="Perpétuos lineares da Kraken Futures.")
        if scopes:
            report = build_private_report(spot, as_of, settings, derivatives=kraken, p04_scopes=scopes)
            kraken = report["derivativos"]
        else:
            report = build_report(spot, as_of, settings, derivatives=kraken, public=True)
        shares = dominance_job.result()
        coinalyze = optional_result(coinalyze_job, {"fonte": "Coinalyze", "estado": "FONTE INDISPONÍVEL", "ativos": {},
            "escopo": "Indicadores agregados sem cobertura nesta execução.", "referencia_utc": utc_text(as_of)})
        native, wanted = selection_plan(spot.observed, as_of, permissions)
        history_job = pool.submit(coinalyze_spot.collect, shared, as_of, wanted, probe_deadline)
        paper = optional_result(paper_job, {"estado_dados": "FONTE INDISPONÍVEL",
            "motivo": "Estado da carteira não pôde ser validado."})
        context = context_job.result()
        cmc = optional_result(cmc_job, {"fonte": "CoinMarketCap", "autorizacao": "PENDENTE", "series": {},
                                       "estado": "FONTE INDISPONÍVEL", "motivo": "Não foi possível validar a resposta."})
        history, catalog, receipts = optional_result(history_job, ({}, {}, []))
        operating = consolidate_history(native, history, catalog, receipts, as_of, settings, permissions, spot.ticks)
        manifest = save_private_archive(directory, archive_job.result(), operating, settings)

    report["rotacao_mercado"]["dominancia"] = shares
    report["rotacao_mercado"]["mercado_global_coinmarketcap"] = cmc
    report["versoes_metodologia"]["dominancia"] = shares["metodologia"]
    report["series_historicas"] = manifest
    report["revisoes"] = revisions or {}
    try:
        report["paridade_spot"] = check_archive(directory, spot, settings)
    except (OSError, ValueError, KeyError):
        report["paridade_spot"] = {"estado": "FONTE INDISPONÍVEL", "motivo": "Falha ao comparar as séries."}
    report["derivativos_agregados"] = {key: coinalyze[key] for key in ("fonte", "estado", "escopo", "referencia_utc")}
    report["derivativos_agregados"]["arquivo"] = "coinalyze.json"
    report["derivativos_agregados"]["comparacao_cvd_spot_futures_1h"] = spot_futures_comparison(spot.observed, coinalyze)
    report["carteira_simulada"] = paper
    if scopes:
        report["analitica_p04_entrega"] = p04_metadata(scopes, report["referencia_utc"])
        if "portfolio_diagnostic" in scopes:
            analytics = report["rotacao_mercado"]["analitica_p04"]
            confirmed = paper_confirmed(paper, as_of)
            analytics["carteira"] = {name: portfolio_diagnostic(matrix, paper, validated=confirmed, as_of=as_of)
                                     for name, matrix in analytics["matrizes"].items()}
    report["contexto_institucional"] = context
    technical = report["cobertura_modulos"]["tecnico_principal"]
    report["entrega_operacional"] = availability(technical, manifest, kraken, coinalyze, context, cmc)
    report["sincronizacao_fontes"] = timeline(report, kraken, shares, paper, as_of)
    report["comparacao"] = record_comparison(directory / "historico.sqlite3", report)
    report["qualidade"] = module_quality(report)
    report["sintese"] = consolidate(report)
    if informational:
        attach_full_evidence(report, spot.observed, as_of, settings)
    # Only the authenticated private FULL launcher may supply this optional callback.
    # After history/synthesis, before save_report and the existing manifest seal.
    if book_capture is not None:
        try:
            book = book_capture(as_of, probe_deadline)
            if (type(book) is not dict or book.get("scope") != "L3_FULL_OBSERVATIONAL_ONLY"
                    or book.get("authorization_operational") is not False
                    or book.get("report_cut_s") != as_of
                    or len(canonical_bytes(book)) > 25 * 1024):
                raise ValueError("NA_L3_RESULTADO")
            # A malformed optional block must not break legacy markdown/export.
            order_book_lines(book)
        except Exception as error:
            LOG.warning("Order Book suplementar indisponível (%s)", type(error).__name__)
            book = dict(scope="L3_FULL_OBSERVATIONAL_ONLY", state="NA_L3_RESULTADO",
                        report_cut_s=as_of, authorization_operational=False, markets={})
        report["order_book_v1"] = book
    if slow_context is True and informational:
        try:
            from .slow_observed import project

            block = project(context, report_cut_utc=utc_text(as_of),
                            observed_by_utc=utc_text(int(time())))
            if len(canonical_bytes(block)) > 16 * 1024:
                raise ValueError("NA_L5_LIMITE")
            slow_context_lines(block)
        except Exception as error:
            LOG.warning("Contexto lento suplementar indisponível (%s)", type(error).__name__)
            block = dict(versao=1, escopo="L5_FULL_OBSERVACIONAL_REVISAO_ATUAL",
                         autorizacao_operacional=False, report_cut_utc=utc_text(as_of),
                         observado_ate_utc=None, pit_historico=False, known_at_individual=None,
                         modulos={}, estado="NA_L5_RESULTADO")
        report["slow_context_v1"] = block
    if trades_capture is not None and informational:
        try:
            block = trades_capture(as_of, probe_deadline)
            if (type(block) is not dict or block.get("scope") != "L4_FULL_OBSERVATIONAL_ONLY"
                    or block.get("authorization_operational") is not False
                    or block.get("report_cut_s") != as_of or len(canonical_bytes(block)) > 50*1024):
                raise ValueError("NA_L4_RESULTADO")
            trades_lines(block)
        except Exception as error:
            LOG.warning("Perfil de volume suplementar indisponível (%s)", type(error).__name__)
            block = dict(scope="L4_FULL_OBSERVATIONAL_ONLY", authorization_operational=False,
                         report_cut_s=as_of, state="NA_L4_RESULTADO", markets={})
        report["microestrutura_trades_v1"] = block
    if btc_fundamentals_capture is not None and informational:
        try:
            block = btc_fundamentals_capture(as_of, probe_deadline)
            if (type(block) is not dict or block.get("scope") != "L5B1_FULL_OBSERVATIONAL_ONLY"
                    or block.get("authorization_operational") is not False
                    or block.get("report_cut_s") != as_of or len(canonical_bytes(block)) > 16*1024):
                raise ValueError("NA_L5B_RESULTADO")
            btc_fundamentals_lines(block)
        except Exception as error:
            LOG.warning("Fundamentos BTC suplementares indisponíveis (%s)", type(error).__name__)
            block = dict(scope="L5B1_FULL_OBSERVATIONAL_ONLY", authorization_operational=False,
                         report_cut_s=as_of, state="NA_L5B_RESULTADO", modules={})
        report["btc_fundamentals_v1"] = block
    if community_liquidity_capture is not None and informational:
        try:
            from .community_liquidity import after_btc_ok
            if not after_btc_ok(report.get("btc_fundamentals_v1")):
                block = dict(scope="L5C_COMMUNITY_PARTIAL_OBSERVATIONAL_ONLY",authorization_operational=False,
                             report_cut_s=as_of,state="NA_PREVIOUS_COMMUNITY",modules={})
            else:
                block = community_liquidity_capture(as_of, probe_deadline)
            if (type(block) is not dict or block.get("scope")!="L5C_COMMUNITY_PARTIAL_OBSERVATIONAL_ONLY"
                    or block.get("authorization_operational") is not False or block.get("report_cut_s")!=as_of
                    or len(canonical_bytes(block))>32*1024):
                raise ValueError("NA_L5C_RESULTADO")
            community_liquidity_lines(block)
        except Exception as error:
            LOG.warning("Liquidez Community suplementar indisponível (%s)",type(error).__name__)
            block = dict(scope="L5C_COMMUNITY_PARTIAL_OBSERVATIONAL_ONLY",authorization_operational=False,
                         report_cut_s=as_of,state="NA_L5C_RESULTADO",modules={})
        report["community_liquidity_v1"] = block
    if fet_capture is not None and informational:
        from .fet_full import project, na, lines
        try:
            raw = fet_capture(as_of, probe_deadline)
            if raw is None:
                block = na(as_of, "NA_DIREITO_OU_ORCAMENTO")
            else:
                block = project(raw, as_of, int(time()))
            lines(block)
        except Exception as error:
            LOG.warning("Fundamentos FET suplementares indisponíveis (%s)", type(error).__name__)
            block = na(as_of)
        report["fet_fundamentals_v1"] = block
    if pendle_capture is not None and informational:
        from .pendle_full import project, na, lines
        try:
            raw = pendle_capture(as_of, probe_deadline)
            block = na(as_of, "NA_DIREITO_OU_ORCAMENTO") if raw is None else project(raw, as_of, int(time()))
            lines(block)
        except Exception as error:
            LOG.warning("Fundamentos PENDLE suplementares indisponíveis (%s)", type(error).__name__)
            block = na(as_of)
        report["pendle_fundamentals_v1"] = block
    save_report(report, directory)
    write_json(directory / "kraken.json", kraken, indent=None)
    write_json(directory / "coinalyze.json", coinalyze, indent=None)
    write_json(directory / "carteira.json", paper)

    history_ok = all(row["periodos"][period]["fechados"] for row in manifest["mercados"].values()
                     for period in ("1h", "1d"))
    sample_days = shares.get("amostras", 0)
    dominance_ok, global_ok = dominance_gate(shares, cmc, max(as_of, int(time())))
    coverage = {"spot": technical["atualizados"], "spot_esperado": technical["esperados"], "kraken": len(covered),
                "dominancia_dias": sample_days, "dominancia_cesta": shares["estado"], "dominancia_global_atualizada": global_ok,
                "historico_licenciado": history_ok, "coinalyze": coinalyze["estado"],
                "historico_operacional_exportados": operating[0]["exportados"], "coinmarketcap": cmc["estado"]}
    status = int(technical["atualizados"] != technical["esperados"] or len(covered) != len(SYMBOLS)
                 or not dominance_ok or not history_ok)
    result = coverage, status
    if on_full_complete is not None:
        on_full_complete(directory=directory, report=report, observed=spot.observed, coverage=coverage, status=status)
    return result
