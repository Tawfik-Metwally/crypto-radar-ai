import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

from crypto_radar.analysis import SWING_WEIGHTS, Settings
from crypto_radar.history import record_report
from crypto_radar.market import Candle, MarketError, get_json, utc_text
from crypto_radar.report import build_report, markdown
from crypto_radar.rotation import dependence, ratio_period
from crypto_radar.swing import position_status, rank_scores, technical_levels
from test_report import FakeMarket, NOW

try:
    from jsonschema import Draft202012Validator, FormatChecker
except ImportError:
    Draft202012Validator = None


def candles(prices, step=3600):
    return [Candle(i * step, (i + 1) * step, p, p + 1, p - 1, p, 100, True) for i, p in enumerate(prices)]


class SwingTests(unittest.TestCase):
    @patch("crypto_radar.market.time.sleep")
    @patch("crypto_radar.market.urlopen")
    def test_access_refusal_and_rate_limit_are_distinct(self, request, sleep):
        source = "https://example.invalid/candles"
        request.side_effect = HTTPError(source, 451, "Restricted", {}, None)
        with self.assertRaisesRegex(MarketError, "HTTP 451"):
            get_json(source, {})
        self.assertEqual(request.call_count, 1)
        sleep.assert_not_called()
        request.reset_mock()
        request.side_effect = HTTPError(source, 429, "Too Many Requests", {"Retry-After": "2"}, None)
        with self.assertLogs("crypto_radar.market", level="WARNING"), self.assertRaisesRegex(MarketError, "HTTP 429"):
            get_json(source, {})
        self.assertEqual(request.call_count, 3)
        self.assertEqual(sleep.call_count, 2)

    def test_a_reference_report_contains_all_assets_and_keeps_the_legacy_signal(self):
        with self.assertLogs("crypto_radar.report", level="WARNING"):
            report = build_report(FakeMarket(), NOW, Settings())
        self.assertEqual(report["radar_btc"]["mercado"], "BITSTAMP:BTCUSD")
        swing = report["swing_trade"]
        self.assertEqual(set(swing["ativos"]), {"BTC", "ETH", "PENDLE", "FET"})
        self.assertEqual(swing["ativos"]["BTC"]["mercado_fluxo"], "BINANCE:BTCUSDT")
        self.assertEqual(len(swing["ranking"]["qualidade_setup"]), 4)
        self.assertIn("## Swing spot", markdown(report))

    def test_unconfirmed_top_is_not_a_target(self):
        series = {"1h": candles([10, 12, 15, 13, 12, 20]), "4h": [], "1d": [], "1w": []}
        _, resistance = technical_levels(series, 11, Settings())
        self.assertEqual([row["preco"] for row in resistance], [16])

    def test_score_reports_missing_components_and_keeps_unobserved_as_null(self):
        blank = dict.fromkeys(SWING_WEIGHTS)
        ranking = rank_scores({"BTC": {"componentes": blank}, "ETH": {"componentes": {**blank, "estrutura": 0.8}}}, SWING_WEIGHTS)
        row = ranking[0]
        self.assertEqual(row["cobertura_pesos"], 0.25)
        self.assertEqual(row["contribuicoes"]["estrutura"], 80)
        self.assertEqual(row["score"], 61.25)
        self.assertIsNone(ranking[1]["score"])

    def test_relative_prices_use_only_the_synchronized_close(self):
        asset = candles([20, 30, 35, 40, 50])
        base = candles([10, 20, 24, 35, 25])
        result = ratio_period(asset, base, "ETH/BTC", "1h", Settings())
        self.assertEqual(result["razao"], 2)
        self.assertEqual(ratio_period(asset[:-1], base, "ETH/BTC", "1h", Settings())["estado"], "DADOS INSUFICIENTES")

    def test_beta_uses_synchronized_returns(self):
        changes = [0.01, -0.03, 0.04, -0.01, 0.03, -0.02, 0.02, -0.04]
        base, asset = [100], [200]
        for value in changes:
            base.append(base[-1] * (1 + value))
            asset.append(asset[-1] * (1 + 2 * value))
        row = dependence(candles(asset, 86400), candles(base, 86400), len(changes))
        self.assertAlmostEqual(row["beta"], 2)
        self.assertAlmostEqual(row["beta_alta"], 2)
        self.assertAlmostEqual(row["beta_queda"], 2)
        self.assertAlmostEqual(row["spearman"], 1)

    def test_position_excursions_only_use_bars_after_entry_and_with_full_coverage(self):
        series = {"1h": candles([30, 11, 12, 9]), "4h": [], "1d": []}
        levels = {"referencia": 9, "fim_utc": utc_text(4 * 3600), "stop_operacional": None, "alvos_tecnicos": []}
        row = position_status({"preco_entrada": 10, "entrada_utc": utc_text(3600)}, levels, series)
        self.assertAlmostEqual(row["mfe_pct"], 30)
        self.assertAlmostEqual(row["mae_pct"], -20)
        row = position_status({"preco_entrada": 10, "entrada_utc": utc_text(3601)}, levels, series)
        self.assertIsNone(row["mfe_pct"])

    def test_legacy_history_survives_an_unrelated_algorithm_version_change(self):
        with self.assertLogs("crypto_radar.report", level="WARNING"):
            previous = build_report(FakeMarket(), NOW, Settings())
            fresh = build_report(FakeMarket(), NOW + 300, Settings())
        del previous["versoes_metodologia"], previous["swing_trade"]
        previous["versao_algoritmo"] = "2.0"
        previous["configuracao"] = {key: value for key, value in previous["configuracao"].items() if not key.startswith("swing_")}
        with tempfile.TemporaryDirectory() as directory:
            db = Path(directory) / "test.sqlite3"
            record_report(db, previous)
            comparison = record_report(db, fresh)
        self.assertEqual(comparison["referencia_anterior_utc"], previous["referencia_utc"])
        self.assertEqual(comparison["swing_trade"]["estado"], "DADOS INSUFICIENTES")

    @unittest.skipUnless(Draft202012Validator, "Instale requirements-dev.txt para validar o JSON Schema")
    def test_formal_schema_accepts_produced_report_and_rejects_wrong_target_type(self):
        schema_path = Path(__file__).resolve().parents[1] / "schemas" / "radar.schema.json"
        schema = json.loads(schema_path.read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(schema)
        check = Draft202012Validator(schema, format_checker=FormatChecker())
        with self.assertLogs("crypto_radar.report", level="WARNING"):
            report = build_report(FakeMarket(), NOW, Settings())
        check.validate(report)
        report["swing_trade"]["ativos"]["ETH"]["niveis"]["alvos_tecnicos"] = [{"tipo": "MATEMÁTICO", "preco": 100}]
        self.assertFalse(check.is_valid(report))
