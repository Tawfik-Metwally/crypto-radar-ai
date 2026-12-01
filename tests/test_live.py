import os
import time
import unittest

from crypto_radar.analysis import Settings
from crypto_radar.derivatives import collect_derivatives
from crypto_radar.kraken import SYMBOLS, collect_kraken
from crypto_radar.market import BITSTAMP, MARKETS, MONTH, REPORT_PERIODS, MarketData
from crypto_radar.report import build_report


@unittest.skipUnless(os.environ.get("RUN_LIVE_TESTS") == "1", "Defina RUN_LIVE_TESTS=1 para consultar as APIs públicas")
class PublicAPITests(unittest.TestCase):
    def test_report_uses_latest_closed_candles_from_public_apis(self):
        report = build_report(MarketData(), int(time.time()), Settings())
        for market in MARKETS:
            for period in REPORT_PERIODS:
                with self.subTest(mercado=market, periodo=period):
                    row = report["mercados"][market]["periodos"][period]
                    self.assertEqual(row["situacao"], "atualizado", row["ausencias"])
                    candle = row["ultimo_fechado"]
                    self.assertEqual(candle["inicio_utc"], row["inicio_fechado_esperado_utc"])
                    if row["em_formacao"]:
                        self.assertEqual(row["em_formacao"]["inicio_utc"], candle["fim_exclusivo_utc"])
        btc_hour = report["mercados"][BITSTAMP]["periodos"]["1h"]
        self.assertEqual(btc_hour["fechados_consecutivos"], 250)
        self.assertIsNotNone(btc_hour["rsi14"])
        monthly = report["mercados"][BITSTAMP]["periodos"][MONTH]
        self.assertGreaterEqual(monthly["fechados_consecutivos"], 120)
        self.assertIsNotNone(monthly["rsi14"])


@unittest.skipUnless(os.environ.get("RUN_LIVE_FUTURES") == "1", "Defina RUN_LIVE_FUTURES=1 para consultar Binance Futures")
class PublicDerivativesTests(unittest.TestCase):
    def test_public_futures_keep_funding_oi_and_cvd_separate(self):
        report = collect_derivatives(Settings(), int(time.time()))
        self.assertEqual(report["estado"], "CONFIRMADO", report.get("explicacao", "Consulte as fontes por mercado."))
        for symbol in ("BTCUSDT", "ETHUSDT", "PENDLEUSDT", "FETUSDT"):
            with self.subTest(contrato=symbol):
                row = report["mercados"][symbol]
                self.assertIsNotNone(row["funding"]["ultimo_liquidado"])
                self.assertIsNotNone(row["open_interest"]["atual"])
                self.assertEqual(row["fluxo_cvd"]["janelas"]["1h"]["estado"], "CONFIRMADO")
                self.assertEqual(row["fluxo_cvd"]["produto"], "perpetuo_usds_m")


@unittest.skipUnless(os.environ.get("RUN_LIVE_KRAKEN") == "1", "Defina RUN_LIVE_KRAKEN=1 para consultar Kraken Futures")
class PublicKrakenTests(unittest.TestCase):
    def test_kraken_supplies_four_public_metrics_per_contract(self):
        report = collect_kraken(int(time.time()))
        self.assertEqual(report["estado"], "CONFIRMADO", report.get("explicacao", "Consulte as fontes por mercado."))
        for symbol in SYMBOLS.values():
            with self.subTest(contrato=symbol):
                row = report["mercados"][symbol]
                self.assertIsNotNone(row["funding"]["ultimo_liquidado"])
                self.assertIsNotNone(row["open_interest"]["atual"])
                self.assertEqual(row["open_interest"]["variacoes"]["7d"]["estado"], "CONFIRMADO")
                self.assertEqual(row["fluxo_cvd"]["janelas"]["1h"]["estado"], "CONFIRMADO")
                self.assertEqual(row["liquidacoes"]["janelas"]["1h"]["estado"], "CONFIRMADO")
