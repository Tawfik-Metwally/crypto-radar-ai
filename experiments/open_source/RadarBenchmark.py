from freqtrade.strategy import IStrategy
class RadarBenchmark(IStrategy):
    INTERFACE_VERSION = 3
    timeframe = "1d"
    startup_candle_count = 40
    period = 20
    stoploss = -0.10
    minimal_roi = {"0": 0.10}
    def populate_indicators(self, frame, metadata):
        frame["benchmark_sma"] = frame["close"].rolling(self.period).mean()
        return frame
    def populate_entry_trend(self, frame, metadata):
        signal = (frame["close"] > frame["benchmark_sma"]) & (frame["close"].shift(1) <= frame["benchmark_sma"].shift(1))
        frame.loc[signal & (frame["volume"] > 0), "enter_long"] = 1
        return frame
    def populate_exit_trend(self, frame, metadata):
        frame.loc[(frame["close"] < frame["benchmark_sma"]) & (frame["volume"] > 0), "exit_long"] = 1
        return frame


class RadarBenchmarkFast(RadarBenchmark):
    period = 10


class RadarBenchmarkSlow(RadarBenchmark):
    period = 40
