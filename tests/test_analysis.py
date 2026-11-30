import unittest
from dataclasses import replace

from crypto_radar.analysis import (Settings, classify, closed_tail, market_structure, relative_strength,
                                   relative_volume, rsi_wilder)
from crypto_radar.market import Candle


def bar(index, close, volume=10, closed=True):
    return Candle(index * 3600, (index + 1) * 3600, close, close + 1, close - 1, close, volume, closed)


class AnalysisTests(unittest.TestCase):
    def test_rsi_seed_and_next_rma(self):
        prices = [44.34, 44.09, 44.15, 43.61, 44.33, 44.83, 45.10, 45.42, 45.84,
                  46.08, 45.89, 46.03, 45.61, 46.28, 46.28, 46.00, 46.03]
        values = rsi_wilder(prices)
        self.assertEqual(values[:14], [None] * 14)
        # Razões exatas das médias de ganhos e da soma das médias, em centavos.
        expected_values = [100 * 334 / 474, 100 * 4342 / 6554, 100 * 57034 / 85790]
        for result, expected in zip(values[14:], expected_values):
            self.assertAlmostEqual(result, expected, places=7)

    def test_rsi_extremes_and_short_history(self):
        self.assertEqual(rsi_wilder([10] * 13), [None] * 13)
        self.assertEqual(rsi_wilder(range(1, 17))[-1], 100)
        self.assertEqual(rsi_wilder(range(16, 0, -1))[-1], 0)
        self.assertEqual(rsi_wilder([10] * 16)[-1], 100)

    def test_closed_tail_excludes_open_and_stops_at_gap(self):
        candles = [bar(0, 10), bar(2, 11), bar(3, 12), bar(4, 200, closed=False)]
        self.assertEqual(closed_tail(candles), candles[1:3])

    def test_relative_volume_excludes_signal_from_baseline(self):
        closed = [bar(0, 10, 10), bar(1, 10, 20), bar(2, 10, 30)]
        self.assertEqual(relative_volume(closed, 2), 2)
        self.assertIsNone(relative_volume(closed, 3))
        self.assertIsNone(relative_volume([bar(0, 10, 0), bar(1, 10, 12)], 1))

    def test_relative_strength_uses_aligned_window(self):
        asset = [bar(0, 10), bar(1, 10), bar(2, 12)]
        btc = [bar(0, 40), bar(1, 40), bar(2, 44)]
        result = relative_strength(asset, btc, 2)
        self.assertAlmostEqual(result["razao"], 12 / 44)
        self.assertAlmostEqual(result["variacao_pct"], 100 * ((12 / 44) / (10 / 40) - 1))
        self.assertIsNone(relative_strength(asset[1:], btc[:2], 1))
        self.assertIsNone(relative_strength(asset, [bar(0, 40), bar(2, 44)], 2))

    def test_triangle_uses_confirmed_pivots_before_signal(self):
        prices = [100, 120, 100, 80, 100, 114, 100, 88, 95, 100, 135]
        candles = [bar(index, price) for index, price in enumerate(prices)]
        result = market_structure(candles, 20, 1)
        self.assertEqual([pivot["preco"] for pivot in result["topos"]], [121, 115])
        self.assertEqual([pivot["preco"] for pivot in result["fundos"]], [79, 87])
        self.assertEqual(result["triangulo"]["fechamento"], "acima")
        self.assertIsNone(market_structure(candles[:3], 20, 1)["triangulo"])

    def test_state_precedence_and_missing_inputs(self):
        settings = Settings()

        def row(close, rsi=58, previous=51, volume=1.4, status="atualizado"):
            return {"situacao": status, "ultimo_fechado": {"fechamento": close},
                    "estrutura": {"triangulo": None}, "rsi14": rsi, "rsi14_anterior": previous,
                    "volume_relativo": volume}

        for hourly, four_hour, expected in (
            (row(55000, status="atrasado"), row(63000), "ESPERA"),
            (row(54999, rsi=None), row(63000), "SETUP INVALIDADO"),
            (row(58499, rsi=None), row(63000), "ALERTA BAIXISTA"),
            (row(58700, previous=45), row(63000), "ESPERA"),
            (row(59000, previous=45), row(63000), "ALERTA ALTISTA INICIAL"),
            (row(62000, volume=None), row(63000), "ALERTA ALTISTA INICIAL"),
            (row(62000), row(60999), "ALERTA ALTISTA INICIAL"),
            (row(62000), row(63000), "SETUP ALTISTA CONFIRMADO"),
        ):
            with self.subTest(expected=expected, hourly=hourly):
                self.assertEqual(classify(hourly, four_hour, settings)[0], expected)

    def test_settings_reject_bad_levels_and_values(self):
        for overrides in ({"resistencia_usd": 58000}, {"historico": 1000}, {"janela_volume": True},
                          {"volume_confirmacao": float("nan")}, {"minimo_rsi": 15}):
            with self.subTest(overrides=overrides), self.assertRaises(ValueError):
                replace(Settings(), **overrides)
