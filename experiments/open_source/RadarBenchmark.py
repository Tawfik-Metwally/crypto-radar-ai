from freqtrade.strategy import IStrategy
class RadarBenchmark(IStrategy):
    INTERFACE_VERSION = 3
    timeframe = "1d"
    startup_candle_count = 20
    stoploss = -0.10
    minimal_roi = {"0": 0.10}
    def populate_indicators(self, frame, metadata):
        frame["sma20"] = frame["close"].rolling(20).mean()
        return frame
    def populate_entry_trend(self, frame, metadata):
        signal = (frame["close"] > frame["sma20"]) & (frame["close"].shift(1) <= frame["sma20"].shift(1))
        frame.loc[signal & (frame["volume"] > 0), "enter_long"] = 1
        return frame
    def populate_exit_trend(self, frame, metadata):
        frame.loc[(frame["close"] < frame["sma20"]) & (frame["volume"] > 0), "exit_long"] = 1
        return frame
