import os
import time
import unittest

from crypto_radar.analysis import Settings
from crypto_radar.market import BITSTAMP, MARKETS, PERIODS, MarketData
from crypto_radar.report import build_report


@unittest.skipUnless(os.environ.get("RUN_LIVE_TESTS") == "1", "Defina RUN_LIVE_TESTS=1 para consultar as APIs públicas")
class PublicAPITests(unittest.TestCase):
    def test_report_uses_latest_closed_candles_from_public_apis(self):
        report = build_report(MarketData(), int(time.time()), Settings())
        for market in MARKETS:
            for period in PERIODS:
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
