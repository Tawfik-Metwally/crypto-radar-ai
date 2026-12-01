import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from crypto_radar.coinalyze_aggregate import cvd_window
from crypto_radar.dominance_basket import dominance
from crypto_radar.flow_comparison import spot_futures_comparison
from crypto_radar.historical_archive import gap_metrics
from crypto_radar.market import BITSTAMP, Candle, MarketError, timestamp, utc_text
from crypto_radar.paper import start_book
from crypto_radar.paper_portfolio import advance, migrate_book
from crypto_radar.providers import context
from crypto_radar.providers.portfolio_spot import MARKETS, PENDLE, PortfolioSpot
from crypto_radar.storage import write_json


START = timestamp("2026-12-01T18:01:00Z")
BASE = {"mercado": BITSTAMP, "lado": "COMPRA_SPOT", "id": "btc", "justificativa": "decisão declarada",
        "entrada_utc": utc_text(START), "entrada_usd": 100, "alocado_usd": 2000, "taxa_pct": 0.1,
        "stop_usd": 90, "alvo_inicial_usd": 110, "alvo_estendido_usd": 120}


def bar(start, *, near=101, low=98, high=104, seconds=60):
    return Candle(start, start + seconds, 100, high, low, near, 20, True, 2000, 12, 1200)


class PortfolioTests(unittest.TestCase):
    def test_four_markets_share_cash_and_preserve_entry_and_realized_results(self):
        initial = start_book(10000, BASE)
        decisions = [{**BASE, "mercado": market, "id": market, "alocado_usd": 1000} for market in MARKETS[1:]]
        minute = {market: [bar(START)] for market in MARKETS}
        result = advance(initial, minute, START + 60, decisions, MARKETS)
        self.assertEqual(set(result["posicoes"]), set(MARKETS))
        self.assertEqual(result["decisao_inicial"], BASE)
        self.assertAlmostEqual(result["taxas_usd"], 5)
        self.assertAlmostEqual(result["caixa_usd"], 4995)
        self.assertAlmostEqual(result["patrimonio_usd"], 10045)
        self.assertEqual(result, advance(result, minute, START + 60, decisions, MARKETS))
        minute = {market: [bar(START + 60, low=89 if market == PENDLE else 98)] for market in MARKETS}
        result = advance(result, minute, START + 120, decisions, MARKETS)
        self.assertEqual(set(result["posicoes"]), set(MARKETS) - {PENDLE})
        self.assertEqual(result["operacoes_encerradas"][-1]["decisao"]["mercado"], PENDLE)
        self.assertAlmostEqual(result["realizado_usd"], -101.9)

    def test_gap_keeps_all_markets_at_the_same_verified_cutoff(self):
        state = migrate_book(start_book(10000, BASE))
        decision = {**BASE, "mercado": PENDLE, "id": "pendle", "alocado_usd": 1000}
        result = advance(state, {BITSTAMP: [bar(START, low=89)]}, START + 60, [decision], MARKETS)
        self.assertEqual(result["referencia_utc"], utc_text(START))
        self.assertEqual(result["mercados_com_lacuna"], [PENDLE])
        self.assertIn(BITSTAMP, result["posicoes"])
        self.assertEqual(result["decisoes_processadas"][1]["estado"], "APLICADA")
        with self.assertRaisesRegex(ValueError, "somente aditivo"):
            advance(result, {}, START + 60, [{**decision, "alocado_usd": 800}], MARKETS)

    def test_provider_ignores_kraken_in_progress_bar(self):
        class Source:
            def request(self, url, params):
                return {"error": [], "result": {"last": START + 60, "PENDLEUSD": [
                    [t, "3", "3.5", "2.5", "3", "3", "9", 3] for t in (START, START + 60)]}}
        rows = PortfolioSpot(Source()).candles(PENDLE, START, START + 60, START + 64)
        self.assertEqual([row.start for row in rows], [START])

    def test_new_actions_use_closed_execution_candle_and_keep_original_receipt(self):
        buy = {**BASE, "mercado": PENDLE, "mercado_sinal": "BINANCE:PENDLEUSDT", "id": "buy", "execucao": "ABERTURA_1M",
               "alocado_usd": 1000, "slippage_bps": 10, "risco_max_pct": 2, "limite_desvio_pct": 1}
        other = {"mercado": PENDLE, "decidido_utc": utc_text(START + 60), "justificativa": "prova sintética"}
        sell = {**other, "id": "sell", "lado": "VENDA_SPOT", "slippage_bps": 10}
        wait = {**other, "id": "wait", "lado": "ESPERA"}
        missed = {**other, "id": "missed", "lado": "OPORTUNIDADE_PERDIDA"}
        decisions = [buy, sell, wait, missed]
        book = start_book(10000, BASE)
        before = advance(book, {}, START, decisions, MARKETS)
        self.assertEqual(len(before["decisoes_processadas"]), 1)
        bars = {market: [bar(START), bar(START + 60)] for market in (BITSTAMP, PENDLE)}
        result = advance(before, bars, START + 120, decisions, MARKETS)
        receipts = result["decisoes_processadas"]
        self.assertEqual([(r["decisao"]["id"], r["estado"]) for r in receipts],
                         [("btc", "IMPORTADA"), ("buy", "APLICADA"), ("sell", "APLICADA"),
                          ("wait", "REGISTRADA"), ("missed", "REGISTRADA")])
        self.assertEqual(result["decisao_inicial"], BASE)
        self.assertAlmostEqual(receipts[1]["execucao"]["preco_usd"], 100.1)
        self.assertAlmostEqual(receipts[2]["execucao"]["preco_usd"], 99.9)
        self.assertLess(result["realizado_usd"], 0)

    def test_new_risk_limit_rejects_order_without_debit(self):
        decision = {**BASE, "mercado": PENDLE, "id": "risk", "alocado_usd": 900, "risco_max_pct": 0.1}
        book = start_book(10000, BASE)
        result = advance(book, {BITSTAMP: [bar(START)]}, START + 60, [decision], MARKETS)
        self.assertEqual(result["decisoes_processadas"][-1]["estado"], "RECUSADA")
        self.assertEqual(result["caixa_usd"], book["caixa_usd"])


class DeliveryRegressions(unittest.TestCase):
    def test_unavailable_dominance_still_reports_coverage(self):
        with patch("crypto_radar.dominance_basket.daily_rows", side_effect=MarketError("indisponível")):
            result = dominance(START)
        self.assertEqual(result["amostras"], 0)
        self.assertEqual(result["estado"], "FONTE INDISPONÍVEL")

    def test_flow_only_compares_the_same_four_closed_intervals(self):
        start = timestamp("2026-12-01T18:00:00Z")
        end = start + 3600
        derivatives = [{"exchange": "OKX", "delta_base": {ts: {"delta_base": 3} for ts in range(start + 900, end + 1, 900)}}]
        candles = [bar(ts, seconds=900) for ts in range(start, end, 900)]
        window = cvd_window(derivatives, end, 1)
        aggregate = {"ativos": {"BTC": {"cvd_futures_1h": window}}}
        result = spot_futures_comparison({("BINANCE:BTCUSDT", "15m"): candles}, aggregate)["BTC"]
        self.assertEqual((result["estado"], result["spot"]["cvd_base"], result["futuros"]["delta_base"]), ("ALINHADO", 16, 12))
        self.assertEqual(spot_futures_comparison({("BINANCE:BTCUSDT", "15m"): candles[:-1]}, aggregate)["BTC"]["estado"],
                         "DADOS INSUFICIENTES")

    def test_reports_missing_candles_and_keeps_original_on_serialization_error(self):
        start = timestamp("2026-12-01T18:00:00Z")
        bars = [bar(start, seconds=900), bar(start + 2700, seconds=900)]
        metrics = gap_metrics(bars, "15m", start + 4500)
        self.assertEqual(metrics["candles_ausentes"], 2)
        self.assertEqual(metrics["atraso_fechamento_segundos"], 900)
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "status.json"
            write_json(path, {"valor": 1})
            with self.assertRaises(ValueError):
                write_json(path, {"valor": float("nan")})
            self.assertIn('"valor": 1', path.read_text(encoding="utf-8"))

    def test_etf_attribution_and_null_policy(self):
        data = {"license": context.CC_BY, "units": "USD", "dateModified": "2026-11-30T22:00:00Z",
                "recentSessions": [{"date": "2026-11-30", "netFlowUsd": 0}, {"date": "2026-12-01", "netFlowUsd": None}]}
        with patch.object(context, "get_json", return_value=data):
            result = context.etfs(START)
        self.assertEqual(result["sessoes"], [{"sessao": "2026-11-30", "fluxo_liquido_usd": 0}])
        self.assertEqual(result["licenca"], context.CC_BY)

    def test_h15_uses_identifiers_excludes_future_and_skips_missing(self):
        rows = "Unit:,percent,percent\nTime Period,RIFLGFCY10_N.B,RIFLGFCY02_N.B\n2026-11-30,5,4\n2026-12-01,NA,4\n2026-12-02,8,2"
        with patch.object(context, "get_text", return_value=rows) as download:
            report = context.macro(START)
        self.assertEqual(report["fonte"], "Federal Reserve Board H.15")
        self.assertEqual(report["observacoes"], [{"dia": "2026-11-30", "tesouro_2a_pct": 4,
            "tesouro_10a_pct": 5, "inclinacao_10a_2a_pp": 1}])
        self.assertEqual(download.call_args.args[0], context.FED_H15)
