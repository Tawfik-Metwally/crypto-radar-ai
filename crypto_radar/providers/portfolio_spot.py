"""Candles de minuto para execução simulada e conversão contábil."""

from ..market import BITSTAMP, SPOT_KLINES, Candle, MarketData, normalize


BITSTAMP_PAIRS = {BITSTAMP: "btcusd", "BITSTAMP:ETHUSD": "ethusd", "BITSTAMP:FETUSD": "fetusd"}
PENDLE = "KRAKEN:PENDLEUSD"
LEGACY_MARKETS = (*BITSTAMP_PAIRS, PENDLE)
USDT_MARKETS = ("BINANCE:ETHUSDT", "BINANCE:PENDLEUSDT", "BINANCE:FETUSDT")
PREFERRED_MARKETS = (BITSTAMP, *USDT_MARKETS)
MARKETS = (*PREFERRED_MARKETS, *LEGACY_MARKETS[1:])
FX = "BITSTAMP:USDTUSD"
KRAKEN_OHLC = "https://api.kraken.com/0/public/OHLC"
MINUTE = 60


class PortfolioSpot:
    def __init__(self, market_data=None):
        self.market_data = market_data or MarketData()

    def candles(self, market, start, end, as_of):
        if start >= end:
            return []
        if market in BITSTAMP_PAIRS or market == FX:
            rows = self.market_data.bitstamp_range(MINUTE, start, end - MINUTE, as_of,
                                                   include_open=False, market_symbol="usdtusd" if market == FX else BITSTAMP_PAIRS[market])
            return normalize(rows, MINUTE, as_of)
        if market in USDT_MARKETS:
            rows = []
            for begin in range(start, end, 1000 * MINUTE):
                stop = min(begin + 1000 * MINUTE, end)
                incoming = self.market_data.request(SPOT_KLINES, {"symbol": market.split(":")[1], "interval": "1m",
                            "limit": (stop - begin) // MINUTE, "startTime": begin * 1000, "endTime": stop * 1000 - 1})
                rows.extend(bar for item in incoming if begin <= (bar := MarketData.binance_candle(item, as_of)).start
                            and bar.closed and bar.end <= stop)
            return normalize(rows, MINUTE, as_of)
        if market != PENDLE:
            raise ValueError("Par spot em USD desconhecido.")
        data = self.market_data.request(KRAKEN_OHLC, {"pair": "PENDLEUSD", "interval": 1, "since": start - MINUTE})
        if data["error"] or set(data["result"]) != {"PENDLEUSD", "last"}:
            raise ValueError("Resposta Kraken PENDLE/USD inválida.")
        rows = [Candle(int(t), int(t) + MINUTE, float(o), float(h), float(low), float(c), float(v), True)
                for t, o, h, low, c, _, v, _ in data["result"]["PENDLEUSD"] if start <= int(t) < end]
        return normalize(rows, MINUTE, as_of)
