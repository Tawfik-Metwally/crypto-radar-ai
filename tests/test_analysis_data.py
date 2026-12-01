import gzip
import hashlib
import json
import logging
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from crypto_radar.analysis import Settings, rsi_wilder
from crypto_radar.github import latest_report
from crypto_radar.kraken import liquidation_sides
from crypto_radar.market import BITSTAMP, DAY, MONTH, Candle, aggregate_months, period_boundary, timestamp, utc_text
from crypto_radar.operational import assess_live_price, assess_retest, intrabar, retest_timeline
from crypto_radar.report import build_pulse, build_report, save_report
from crypto_radar.series import ARCHIVE, MANIFEST, months_context, series_data
from test_report import FakeMarket, NOW


SETTINGS = Settings()
ORIGIN = timestamp("2024-02-01T00:00:00Z")


def bar(start, step, low, high, close, opened=None, closed=True, flow=True):
    return Candle(start, start + step, opened if opened is not None else close, high, low, close, 10, closed,
                  *((1000, 6, 600) if flow else ()))


class AnalysisDataTests(unittest.TestCase):
    def test_archive_keeps_chronology_open_candle_gaps_and_indicator_warmup(self):
        bars = [bar(ORIGIN + i * 900, 900, 99, 132, 100 + i) for i in range(31)]
        bars.extend([bar(ORIGIN + 32 * 900, 900, 99, 132, 101, flow=False),
                     bar(ORIGIN + 33 * 900, 900, 99, 132, 102, closed=False)])
        rows = series_data(bars, "BINANCE:BTCUSDT", "15m", SETTINGS)["candles"]
        self.assertEqual(len(rows), len(bars))
        self.assertEqual(rows[30]["rsi14"], rsi_wilder([candle.close for candle in bars[:31]])[-1])
        self.assertEqual(rows[27]["rsi14_sma14"], 100.0)
        self.assertEqual(rows[20]["volume_relativo"], 1)
        self.assertEqual(rows[30]["cvd_base"], 62)
        self.assertIsNone(rows[-2]["cvd_base"])
        self.assertIsNone(rows[-1]["rsi14"])
        self.assertEqual(rows[-1]["ancora_cvd_utc"], rows[-1]["inicio_utc"])
        self.assertFalse(rows[-1]["fechado"])

    def test_archive_publication_and_pulse_coverage(self):
        with tempfile.TemporaryDirectory() as tmp, self.assertLogs("crypto_radar.report", logging.WARNING):
            path = Path(tmp)
            report = build_report(FakeMarket(), NOW, SETTINGS, archive_dir=path)
            save_report(report, path)
            data = (path / ARCHIVE).read_bytes()
            index = json.loads((path / MANIFEST).read_text(encoding="utf-8"))
            archive = json.loads(gzip.decompress(data))
            self.assertEqual(index["sha256_gzip"], hashlib.sha256(data).hexdigest())
            self.assertEqual(archive["referencia_utc"], report["referencia_utc"])
            self.assertEqual(len(archive["mercados"][BITSTAMP]["periodos"]["1h"]["candles"]), 251)
            public = build_report(FakeMarket(), NOW, SETTINGS, public=True)
            self.assertIsNone(public["series_historicas"]["arquivo"])
            self.assertNotIn("retornos", public["mercados"][BITSTAMP]["periodos"][MONTH]["ciclos_mensais"])
            pulse = build_pulse(FakeMarket(), NOW, SETTINGS)
            self.assertEqual(pulse["cobertura"], {"atualizados": 15, "esperados": 20})
            self.assertEqual(set(pulse["mercados"][BITSTAMP]["periodos"]), {"5m", "15m", "1h", "4h"})

    def test_intrabar_keeps_last_closed_reference_and_ignores_misaligned_open(self):
        closed = [bar(ORIGIN + i * 900, 900, 95, 120, 110 - i / 5) for i in range(40)]
        opened = bar(closed[-1].end, 900, 96, 140, 138, closed=False)
        snap = intrabar([*closed, opened], closed, "15m", opened.start + 30, SETTINGS)
        self.assertEqual(snap["estado"], "PRELIMINAR")
        self.assertEqual(snap["restantes_segundos"], 870)
        self.assertEqual(snap["fechamento_anterior"], closed[-1].close)
        self.assertGreater(snap["rsi14"], 50)
        self.assertEqual(snap["delta_agressao"]["delta_base"], 2)
        self.assertIsNotNone(snap["macd"]["sinal"])
        self.assertIsNone(intrabar([opened], closed, "15m", opened.end, SETTINGS)["preco_recente"])

    def test_retest_tracks_touch_wick_recovery_buyer_rejection_higher_low_and_trigger(self):
        step = 900
        observations = [(102, 105, 104, 104), (98, 102, 100, 101), (100, 103, 102.9, 100),
                        (101, 102.8, 102, 102.5), (100.2, 102.6, 102, 102.5), (101, 102.5, 102, 102),
                        (102, 104, 103.8, 102.7)]
        bars = [bar(ORIGIN + i * step, step, *values) for i, values in enumerate(observations)]
        settings = Settings(lados_pivo=1)
        retest = retest_timeline(bars, ORIGIN, 99, 101, "15m", bars[-1].end, settings)
        self.assertEqual([event["estado"] for event in retest["eventos"]],
                         ["APROXIMAÇÃO DA ZONA", "TOQUE NA ZONA", "PERDA TEMPORÁRIA POR PAVIO",
                          "RECUPERAÇÃO DO SUPORTE", "REJEIÇÃO COMPRADORA", "FUNDO ASCENDENTE",
                          "ROMPIMENTO DA MÁXIMA DA REJEIÇÃO", "CONFIRMAÇÃO EM 15M"])
        self.assertEqual(retest["fluxo_e_volume"]["razao_retomada_correcao"], 1)
        invalid = bar(bars[-1].end, step, 97, 103, 98)
        self.assertEqual(retest_timeline([*bars, invalid], ORIGIN, 99, 101, "15m", invalid.end, settings)["estado"],
                         "RETESTE INVALIDADO")
        self.assertEqual(retest_timeline(bars[1:], ORIGIN, 99, 101, "15m", bars[-1].end, settings)["estado"],
                         "DADOS INSUFICIENTES")

    def test_early_and_conservative_retests_use_only_post_breakout_closed_bars(self):
        breakout = {"id": "test", "direcao": "altista", "pivo": {"preco": 100}, "limiar": 101,
                    "confirmado_em_utc": utc_text(ORIGIN)}
        seed = [(98, 103, 102.8, 101), (102, 105, 104, 103)]
        series = {period: [bar(ORIGIN + i * step, step, *prices) for i, prices in enumerate(seed)]
                  for period, step in (("15m", 900), ("1h", 3600), ("4h", 14400))}
        early = assess_retest(breakout, series, ORIGIN + 1800, SETTINGS)
        hourly = assess_retest(breakout, series, ORIGIN + 7200, SETTINGS)
        conservative = assess_retest(breakout, series, ORIGIN + 28800, SETTINGS)
        self.assertTrue(early["entrada_antecipada"])
        self.assertFalse(early["entrada_conservadora"])
        self.assertEqual(hourly["estado"], "CONFIRMAÇÃO EM 1H")
        self.assertEqual(conservative["estado"], "CONFIRMAÇÃO NO TIMEFRAME ORIGINAL")
        self.assertTrue(conservative["entrada_conservadora"])
        self.assertFalse(assess_live_price(110, {}, early, 1, SETTINGS)["entrada_antecipada_em_avaliacao"])

    def test_calendar_month_leap_year_incomplete_month_rejection_and_monthly_patterns(self):
        next_month = period_boundary(ORIGIN, MONTH, 1)
        self.assertEqual((next_month - ORIGIN) // DAY, 29)
        as_of = next_month + DAY + 100
        daily = [bar(start, DAY, 99, 105, 102, closed=start + DAY <= as_of)
                 for start in range(ORIGIN, as_of, DAY)]
        months = list(aggregate_months(daily, as_of))
        self.assertEqual([row.closed for row in months], [True, False])
        self.assertEqual(months[0].volume, 290)
        self.assertEqual([row.start for row in aggregate_months(daily[1:], as_of)], [next_month])
        sample = [bar(period_boundary(ORIGIN, MONTH, i), period_boundary(ORIGIN, MONTH, i+1) -
                      period_boundary(ORIGIN, MONTH, i), min(o, c)-1, max(o, c)+1, c, opened=o)
                  for i, (o, c) in enumerate(((15, 14), (14, 13), (12, 16)))]
        context = months_context(sample, BITSTAMP, SETTINGS)
        self.assertEqual(context["padroes"][-1]["corpos_engolidos"], 2)
        self.assertAlmostEqual(context["retornos"][-1]["pct"], 100 * (16/13 - 1))

    def test_liquidation_direction_requires_coverage_and_reconciliation_to_aggregate(self):
        trades = [(90, "fill", "buy", 1), (110, "liquidation", "buy", 3),
                  (130, "liquidation", "sell", 2), (200, "fill", "buy", 10)]
        self.assertEqual(liquidation_sides(trades, 100, 200, 5)["shorts_base"], 3)
        self.assertEqual(liquidation_sides(trades, 100, 200, 5)["longs_base"], 2)
        self.assertIsNone(liquidation_sides(trades[1:], 100, 200, 5)["shorts_base"])
        self.assertIsNone(liquidation_sides(trades, 100, 200, 6)["shorts_base"])
        self.assertEqual(liquidation_sides([], 100, 200, 0)["longs_base"], 0)

    @patch("crypto_radar.github.gh")
    def test_reader_validates_artifact_reference_and_exposes_staleness(self, run_gh):
        def fake(*args):
            if args[1] == "list":
                item = {"databaseId": 123, "url": "https://example.org/123", "event": "schedule", "headSha": "tested"}
                return SimpleNamespace(returncode=0, stdout=json.dumps([item]))
            path = Path(args[-1])
            data = {"referencia_utc": utc_text(ORIGIN), "cobertura": {"atualizados": 45, "esperados": 45}}
            for name in ("radar.json", "radar.md", MANIFEST):
                (path / name).write_text(json.dumps(data), encoding="utf-8")
            return SimpleNamespace(returncode=0)
        run_gh.side_effect = fake
        with tempfile.TemporaryDirectory() as tmp:
            result = latest_report("Example/radar", "radar", Path(tmp), ORIGIN + 3605, 75)
            self.assertEqual(result["estado"], "ATRASADO")
            self.assertEqual(result["evento"], "schedule")
            self.assertEqual(result["fechamento_esperado"]["fim_utc"], utc_text(ORIGIN + 3600))
