from copy import deepcopy
from dataclasses import replace
from datetime import datetime, timezone
import json
from math import isclose, sqrt
from unittest import TestCase

from crypto_radar.analysis import rsi_wilder
from crypto_radar.f5_technical import technical_snapshot
from crypto_radar.market import BITSTAMP, MARKETS, PERIODS, Candle

T = int(datetime(2031, 1, 6, tzinfo=timezone.utc).timestamp())


def bars(closes, *, span=1, scale=1, end=T, period="4h"):
    step = PERIODS[period]
    return [Candle(end - step * (len(closes) - i), end - step * (len(closes) - i - 1),
                   c * scale, (c + span) * scale, (c - span) * scale, c * scale, 1, True)
            for i, c in enumerate(closes)]


def snap(rows, **options):
    return technical_snapshot(rows, **({"market": BITSTAMP, "period": "4h", "as_of": T,
                                        "known_at": T, "decision_cut": T + 1} | options))


class TechnicalTests(TestCase):
    def values(self, result, **expected):
        for key, value in expected.items():
            with self.subTest(field=key, expected=value):
                field = result["campos"][key]
                if value is None:
                    self.assertIsNone(field["valor"])
                    self.assertEqual(field["estado"], "NA")
                else:
                    self.assertEqual(field["estado"], "CALCULADO")
                    self.assertTrue(isclose(field["valor"], value, rel_tol=1e-10, abs_tol=1e-10), field)

    def test_T_B01_dmi_trends_and_warmup(self):
        self.values(snap(bars(list(range(100, 200)))), di_mais=50, di_menos=0, dx=100, adx=100, adx_delta3=None)
        self.values(snap(bars(list(range(300, 200, -1)))), di_mais=0, di_menos=50, dx=100, adx=100)
        for n in (28, 99):
            with self.subTest(closed=n):
                self.values(snap(bars([100] * n)), di_mais=None, di_menos=None, dx=None, adx=None)
        self.values(snap(bars(list(range(100, 203)))), adx_delta3=0)

    def test_T_B02_tied_movements_and_zero_range(self):
        expanding = [replace(bar, high=210+i, low=190-i) for i, bar in enumerate(bars([200]*100))]
        self.values(snap(expanding), di_mais=0, di_menos=0, dx=0, adx=0)
        self.values(snap(bars([100]*100, span=0)), di_mais=None, di_menos=None, dx=None, adx=None, atr=0, natr=0)
        self.assertEqual(rsi_wilder([100]*100)[-1], 100)

    def test_T_B03_population_bands_and_percent_b(self):
        self.values(snap(bars([90]*10+[110]*10, span=0)), bb_media=100, bb_sigma=10,
                    bb_superior=120, bb_inferior=80, bb_largura_pct=40, bb_percent_b=.75)
        self.values(snap(bars([100]*20)), bb_superior=100, bb_inferior=100, bb_largura_pct=0, bb_percent_b=None)
        result = snap(bars([100]*19+[200]))
        self.values(result, bb_media=105, bb_sigma=sqrt(475))
        self.assertGreater(result["campos"]["bb_percent_b"]["valor"], 1)
        self.values(snap(bars([100]*19)), bb_media=None)

    def test_T_B04_percentile_ties_and_exclusion(self):
        self.values(snap(bars([100]*120)), bb_largura_pct=0, bb_percentil_largura=50)
        self.values(snap(bars([100]*119)), bb_percentil_largura=None)
        current = bars([100]*119+[120])
        result = snap(current)
        self.values(result, bb_percentil_largura=100)
        self.assertGreater(result["campos"]["bb_largura_pct"]["valor"], 0)
        for future in (90, 900):
            with self.subTest(future=future):
                self.assertEqual(snap(current+bars([future], end=T+PERIODS["4h"])), result)

    def test_T_B05_natr_legacy_scale(self):
        self.values(snap(bars([100]*14)), atr=2, natr=2)
        self.values(snap(bars([100]*14, scale=10)), atr=20, natr=2)
        self.values(snap(bars([100]*13)), natr=None)
        closes = list(range(100, 203))
        a, b = snap(bars(closes)), snap(bars(closes, scale=10))
        self.values(b, **{key:a["campos"][key]["valor"]
                          for key in ("adx", "di_mais", "di_menos", "bb_largura_pct", "bb_percent_b")})

    def test_T_B06_gap_and_closed_prefix_validation(self):
        step = PERIODS["4h"]
        tail = bars([100]*20)
        rows = bars([100]*100, end=T-21*step)+tail
        result = snap(rows)
        self.assertEqual((result["n_tail"], result["lacunas_internas"]), (20, 1))
        self.values(result, adx=None, bb_media=100, natr=2)
        later = bars([150], end=T+step)[0]
        self.assertEqual(snap(rows+[replace(later, closed=False)]), result)
        self.assertEqual(snap(rows+[later]), result)
        stale = snap(bars([100]*100, end=T-step))
        self.assertEqual({f["motivo"] for f in stale["campos"].values()}, {"NA_ATRASO"})

        def unchecked(**changes):
            copy = replace(tail[-1])
            for key, value in changes.items():
                object.__setattr__(copy, key, value)
            return copy

        fixtures = {"duplicate":tail+[tail[-1]],"disorder":tail[::-1], "inverted":tail[:-1]+[unchecked(low=150)],
                    "bool":tail[:-1]+[unchecked(volume=True)], "NaN":tail[:-1]+[unchecked(close=float("nan"))],
                    "grid":tail[:-1]+[unchecked(start=T-step+1)], "open in prefix":[replace(tail[0], closed=False)]+tail[1:]}
        for label, invalid in fixtures.items():
            with self.subTest(invalid=label):
                self.assertEqual({f["motivo"] for f in snap(invalid)["campos"].values()}, {"NA_INVALIDO"})

    def test_T_B07_identity_and_known_at(self):
        for market in MARKETS:
            for period in ("4h", "1d"):
                with self.subTest(market=market, period=period):
                    result = snap(bars([100]*20, period=period), market=market, period=period)
                    self.assertEqual((result["market"], result["period"]), (market, period))
                    self.values(result, atr=2)
        for bad in ({"market":"OTHER"}, {"period":"1h"}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                snap([], **bad)
        rows = bars([100]*20)
        for known_at in (None, T+2):
            with self.subTest(known_at=known_at):
                self.assertEqual({f["motivo"] for f in snap(rows, known_at=known_at)["campos"].values()},
                                 {"NA_CAUSALIDADE"})
        current = snap(rows, known_at=T+2, decision_cut=T+3)
        self.assertEqual((current["as_of"], current["known_at"]), (T,T+2))
        self.values(current, natr=2)

    def test_T_B08_numeric_and_bounds(self):
        rows = bars([1e200]*119+[1e201], span=0)
        before = deepcopy(rows)
        result = snap(rows)
        self.assertEqual(result["campos"]["bb_sigma"]["motivo"], "NA_NUMERICO")
        self.assertEqual(rows, before)
        self.assertLessEqual(len(json.dumps(result, allow_nan=False, sort_keys=True, separators=(",", ":")).encode()), 8192)
        with self.assertRaises(ValueError):
            snap(bars([100]*501))

    def test_T_B09_surface_is_technical_only(self):
        result = snap(bars([100]*14))
        self.assertEqual(set(result["campos"]), {"di_mais", "di_menos", "dx", "adx", "adx_delta3",
            "bb_media", "bb_sigma", "bb_superior", "bb_inferior", "bb_largura_pct", "bb_percent_b",
            "bb_percentil_largura", "atr", "natr"})
        self.values(result, atr=2, natr=2)
        for field in ("ema", "donchian", "score", "sinal", "ordem"):
            with self.subTest(field=field):
                self.assertNotIn(field, json.dumps(result).lower())
