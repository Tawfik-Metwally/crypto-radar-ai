import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from crypto_radar.analysis import Settings
from crypto_radar.derivatives import funding_summary, oi_summary
from crypto_radar.divergence import divergence_type, find_divergences
from crypto_radar.flow import candle_delta, sum_delta
from crypto_radar.history import record_report
from crypto_radar.indicators import atr_wilder, macd
from crypto_radar.market import BITSTAMP, Candle, MarketData, utc_text
from crypto_radar.price_volume import price_volume
from crypto_radar.replay import replay
from crypto_radar.report import build_report, candle_data, dynamic_levels
from crypto_radar.structure import Pivot, breakout_followup, price_pivots, swing_structure
from test_report import NOW, FakeMarket


def candles(prices):
    return [Candle(i * 300, (i + 1) * 300, c, c + 1, c - 1, c, 10, True)
            for i, c in enumerate(prices)]


class EvolutionTests(unittest.TestCase):
    def test_atr_and_macd_use_closed_input_and_aligned_seed(self):
        rising = list(range(10, 51))
        atr = atr_wilder(candles(rising))
        self.assertEqual(atr[:13], [None] * 13)
        self.assertEqual(atr[13:], [2.0] * (len(rising) - 13))
        line, signal, histogram = macd(rising)
        self.assertEqual(line[:25], [None] * 25)
        self.assertAlmostEqual(line[25], 7)
        self.assertEqual(signal[:33], [None] * 33)
        self.assertAlmostEqual(histogram[33], 0)

    def test_four_rsi_patterns(self):
        for kind, before, after, a, b, expected in (
            ("fundo", 10, 9, 30, 32, "altista_classica"),
            ("fundo", 9, 10, 32, 30, "altista_oculta"),
            ("topo", 10, 11, 70, 65, "baixista_classica"),
            ("topo", 11, 10, 65, 70, "baixista_oculta"),
            ("topo", 11, 11, 65, 70, None),
        ):
            with self.subTest(expected=expected):
                self.assertEqual(divergence_type(kind, before, after, a, b), expected)

    def test_divergence_keeps_same_identity_across_confirmation_and_invalidation(self):
        data = candles([12, 10, 12, 13, 9, 11, 7])
        outcomes = []
        for size in (5, 6, 7):
            series = data[:size]
            pivot_list = list(price_pivots(series, 1))
            entry = find_divergences(series, pivot_list, [36, 31, 38, 41, 34, 37, 29][:size],
                                     "TEST:BTC", "5m", "rsi14", 10, 1)
            outcomes.append(next(e for e in entry["eventos"] if e["tipo"] == "altista_classica"))
        self.assertEqual([event["estado"] for event in outcomes], ["EM FORMAÇÃO", "CONFIRMADO", "INVALIDADO"])
        self.assertEqual(len({event["id"] for event in outcomes}), 1)
        self.assertIsNone(outcomes[0]["pivos"][1]["confirmado_em_utc"])
        self.assertEqual(outcomes[1]["pivos"][1]["confirmado_em_utc"], utc_text(data[5].end))
        self.assertEqual(outcomes[2]["invalidado_em_utc"], utc_text(data[6].end))

    def test_choc_uses_previous_atr_and_does_not_fire_for_a_wick(self):
        data = candles([10, 16, 12, 14, 9, 12, 8, 13, 17])
        pivots = list(price_pivots(data, 1))
        early = swing_structure(data[:8], pivots, [5] * 8, "TEST:BTC", "5m")
        self.assertFalse(any(event["tipo"] == "CHoCH" for event in early["eventos"]))
        late = swing_structure(data, pivots, [5] * 8 + [99], "TEST:BTC", "5m")
        change = next(event for event in late["eventos"] if event["tipo"] == "CHoCH")
        self.assertEqual(change["direcao"], "altista")
        self.assertEqual(change["confirmado_em_utc"], utc_text(data[-1].end))
        self.assertEqual(change["atr_anterior"], 5)

    def test_cvd_uses_native_volume_in_each_unit_and_refuses_gaps(self):
        row = [0, "10", "12", "9", "11", "10", 299999, "110", 20, "7", "77", "0"]
        first = MarketData.binance_candle(row, 300)
        delta = candle_delta(first)
        self.assertEqual(delta["delta_base"], 4)
        self.assertEqual(delta["delta_cotacao"], 44)
        self.assertEqual(delta["proporcao_compra_agressora"], 0.7)
        self.assertEqual(sum_delta([first], 0, 300)["cvd_base"], 4)
        self.assertEqual(sum_delta([first], 0, 600)["estado"], "DADOS INSUFICIENTES")
        row[9] = "120"
        self.assertIsNone(candle_delta(MarketData.binance_candle(row, 300)))

    def test_retest_rejects_same_bar_confirmation_and_detects_false_break(self):
        bars = candles([11, 10.8, 12, 8])
        event = {"direcao": "altista", "pivo": {"preco": 10}, "limiar": 10.5}
        self.assertEqual(breakout_followup(event, 0, bars[:2], 3)["estado"], "EM FORMAÇÃO")
        self.assertEqual(breakout_followup(event, 0, bars, 3)["resolvido_em_utc"], utc_text(bars[2].end))
        false_break = breakout_followup(event, 0, bars[:1] + bars[3:], 3)
        self.assertEqual((false_break["tipo"], false_break["estado"]), ("FALSA RUPTURA", "INVALIDADO"))

    def test_dynamic_levels_ignore_pivot_confirmed_at_signal_close(self):
        bar = candles([10] * 5)[-1]
        known = [Pivot(0, 300, 15, "topo", 900), Pivot(1, 600, 8, "fundo", 1200)]
        later = Pivot(2, 900, 12, "topo", bar.end)
        result = dynamic_levels([*known, later], bar, 2, 10)
        self.assertEqual(result["resistencia_usd"], 15)
        self.assertEqual(result["suporte_superior_usd"], 8.5)
        self.assertEqual(result["invalidacao_usd"], 6)
        self.assertIsNone(dynamic_levels([known[1], later], bar, 2, 10))

    def test_absorption_requires_native_aggressor_data(self):
        pivot = Pivot(1, 300, 10, "fundo", 600)
        metrics = (900, 1200, 10, 11, 8, 10.5, 40, True)
        spot = price_volume([Candle(*metrics)], [pivot], 1.5, 2)
        self.assertEqual({event["tipo"] for event in spot["eventos"]}, {"SPRING", "SELLING CLIMAX"})
        native = price_volume([Candle(*metrics, 400, 5, 50)], [pivot], 1.5, 2)
        self.assertIn("POSSÍVEL ABSORÇÃO", {event["tipo"] for event in native["eventos"]})

    def test_funding_uses_settled_history_and_rejects_gap_and_staleness(self):
        step = 8 * 3600
        offset = 1700000000
        history = [((offset + i * step) * 1000, rate) for i, rate in enumerate([0.001, 0.001, 0.001, -0.002], 1)]
        current = offset + 4 * step + 60
        funding = funding_summary(history, None, None, current)
        self.assertEqual((funding["estado"], funding["intervalo_horas"]), ("CONFIRMADO", 8))
        self.assertTrue(funding["mudou_sinal"])
        self.assertEqual(funding["acumulado"]["24h"]["taxa"], 0)
        partial = funding_summary(history[:2] + history[-1:], None, 8, current)
        self.assertIsNone(partial["acumulado"]["24h"]["taxa"])
        self.assertEqual(funding_summary(history, None, None, current + step + 301)["estado"], "DADOS ATRASADOS")

    def test_oi_hypothesis_uses_exact_price_endpoints(self):
        t = 1700000100
        bars = [Candle(t + 900, t + 1800, 10, 12, 9, 10, 3, True),
                Candle(t + 1800, t + 2700, 10, 12, 9, 11, 3, True)]
        history = [((t + 1800) * 1000, (100, 1000)), ((t + 2700) * 1000, (80, 880))]
        result = oi_summary(None, history, [], bars, t + 2700)
        row = result["variacoes"]["15m"]
        self.assertEqual(row["hipotese"], "Possível short covering")
        self.assertEqual(result["variacoes"]["1h"]["estado"], "DADOS INSUFICIENTES")
        self.assertEqual(oi_summary(None, history, [], bars, t + 3600)["variacoes"]["15m"]["estado"], "DADOS ATRASADOS")

    def test_replay_cannot_use_future_confirmation_or_incomplete_outcome(self):
        hour = 3600
        hourly = [Candle(i * hour, (i + 1) * hour, p, p + 1, p - 1, p, 10, True)
                  for i, p in enumerate([89, 90, 91, 92, 93, 94])]
        four_hourly = [Candle(0, 4 * hour, 89, 94, 88, 92, 40, True)]
        export = {"referencia_utc": utc_text(6 * hour), "configuracao": {"suporte_inferior_usd": 100,
                  "suporte_superior_usd": 120, "invalidacao_usd": 89.5}, "mercados": {BITSTAMP: {"periodos": {
                      "1h": {"ohlcv": [candle_data(bar) for bar in hourly]},
                      "4h": {"ohlcv": [candle_data(bar) for bar in four_hourly]}}}}}
        result = replay(export, 2 * hour, 5 * hour)
        self.assertEqual(result["estado"], "CONFIRMADO")
        self.assertEqual(len(result["sinais"]), 1)
        signal = result["sinais"][0]
        self.assertIsNone(signal["fechamento_4h_utilizado_utc"])
        self.assertLess(signal["horizontes"]["1h"]["retorno_direcional_pct"], 0)
        self.assertIsNone(signal["horizontes"]["12h"])

    def test_sqlite_is_idempotent_rejects_future_comparisons_and_records_new_candles(self):
        with tempfile.TemporaryDirectory() as directory:
            db_path = Path(directory) / "history.sqlite3"
            with self.assertLogs("crypto_radar.report", level="WARNING"):
                older = build_report(FakeMarket(), NOW, Settings())
                fresh = build_report(FakeMarket(), NOW + 300, Settings())
            self.assertEqual(record_report(db_path, older)["estado"], "DADOS INSUFICIENTES")
            record_report(db_path, older)
            comparison = record_report(db_path, fresh)
            self.assertEqual(comparison["referencia_anterior_utc"], older["referencia_utc"])
            self.assertTrue(comparison["candles_repetidos"])
            self.assertEqual({row["periodo"] for row in comparison["mudancas"]}, {"5m"})
            self.assertEqual(record_report(db_path, older)["estado"], "DADOS INSUFICIENTES")
            with closing(sqlite3.connect(db_path)) as db:
                self.assertEqual(db.execute("SELECT count(*) FROM snapshots GROUP BY assinatura").fetchall(), [(2,), (2,)])
