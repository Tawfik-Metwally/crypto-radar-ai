import unittest

from crypto_radar.market import (BENCHMARK, BITSTAMP, DAY, PERIODS, Candle, MarketData, MarketError,
                                 aggregate_daily, floor_period, utc_text)

MONDAY = 1704067200  # 2024-01-01T00:00:00Z


class MarketTests(unittest.TestCase):
    def test_binance_uses_inclusive_millisecond_and_exact_boundary(self):
        start = MONDAY * 1000
        end = start + 3600000
        params_seen = []

        def request(url, params):
            params_seen.append(params)
            return [[start, "10", "12", "9", "11", "50", end - 1],
                    [end, "11", "13", "10", "12", "60", end + 3600000 - 1]]

        candles = MarketData(request).candles(BENCHMARK, "1h", 20, end // 1000)
        self.assertEqual([candle.closed for candle in candles], [True, False])
        self.assertEqual(candles[0].end, end // 1000)
        self.assertEqual(params_seen[0]["timeZone"], "0")
        self.assertEqual(utc_text(candles[0].start), "2024-01-01T00:00:00Z")

    def test_binance_historical_cutoff_excludes_current(self):
        start = MONDAY * 1000
        end = start + 3600000

        def request(url, params):
            self.assertEqual(params["endTime"], end - 1)
            self.assertEqual(params["limit"], 25)
            return [[start, "10", "12", "9", "11", "50", end - 1]]

        candle, = MarketData(request).candles(BENCHMARK, "1h", 25, end // 1000, include_open=False)
        self.assertTrue(candle.closed)

    def test_inconsistent_price_or_misaligned_row_rejected(self):
        for start, high in ((MONDAY, "2"), (MONDAY + 1, "12")):
            row = [start * 1000, "10", high, "9", "11", "50", (start + 3600) * 1000 - 1]
            with self.subTest(start=start, high=high), self.assertRaises(MarketError):
                MarketData(lambda url, params: [row]).candles(BENCHMARK, "1h", 25, start + 3600)

    def test_bitstamp_week_pagination_and_daily_cache(self):
        calls = []

        def request(url, params):
            calls.append(params)
            rows = [{"timestamp": str(start), "open": "10", "high": "12", "low": "8", "close": "11",
                     "volume": "2.5"} for start in range(params["start"], params["end"] + 1, DAY)]
            return {"data": {"pair": "BTC/USD", "ohlc": rows}}

        client = MarketData(request)
        as_of = MONDAY + 2 * DAY + 10
        weeks = client.candles(BITSTAMP, "1w", 250, as_of)
        days = client.candles(BITSTAMP, "1d", 250, as_of)
        self.assertEqual([call["limit"] for call in calls], [1000, 753])
        self.assertEqual(calls[1]["start"] - calls[0]["end"], DAY)
        self.assertEqual(len(weeks), 251)
        self.assertEqual(len(days), 251)
        self.assertEqual(weeks[-2].end, MONDAY)
        self.assertTrue(weeks[-2].closed)
        self.assertEqual(weeks[-2].volume, 17.5)
        self.assertFalse(weeks[-1].closed)
        self.assertEqual(weeks[-1].volume, 7.5)
        self.assertEqual(floor_period(as_of, PERIODS["1w"]), MONDAY)

    def test_week_missing_a_day_is_not_filled(self):
        days = [Candle(MONDAY + i * DAY, MONDAY + (i + 1) * DAY, 10, 12, 9, 11, 2.5, True)
                for i in range(7) if i != 3]
        self.assertEqual(list(aggregate_daily(days, MONDAY + PERIODS["1w"])), [])
