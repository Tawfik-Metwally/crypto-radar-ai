"""Candles de minuto em USD usados apenas pelo simulador spot."""

from ..market import BITSTAMP, Candle, MarketData, normalize


BITSTAMP_PAIRS = {BITSTAMP: "btcusd", "BITSTAMP:ETHUSD": "ethusd", "BITSTAMP:FETUSD": "fetusd"}
PENDLE = "KRAKEN:PENDLEUSD"
MARKETS = (*BITSTAMP_PAIRS, PENDLE)
KRAKEN_OHLC = "https://api.kraken.com/0/public/OHLC"
MINUTE = 60


class PortfolioSpot:
    def __init__(self, market_data=None):
        self.market_data = market_data or MarketData()

    def candles(self, market, start, end, as_of):
        if start >= end:
            return []
        if market in BITSTAMP_PAIRS:
            rows = self.market_data.bitstamp_range(MINUTE, start, end - MINUTE, as_of,
                                                   include_open=False, market_symbol=BITSTAMP_PAIRS[market])
            return normalize(rows, MINUTE, as_of)
        if market != PENDLE:
            raise ValueError("Par spot em USD desconhecido.")
        data = self.market_data.request(KRAKEN_OHLC, {"pair": "PENDLEUSD", "interval": 1, "since": start - MINUTE})
        if data["error"] or set(data["result"]) != {"PENDLEUSD", "last"}:
            raise ValueError("Resposta Kraken PENDLE/USD inválida.")
        rows = [Candle(int(t), int(t) + MINUTE, float(o), float(h), float(low), float(c), float(v), True)
                for t, o, h, low, c, _, v, _ in data["result"]["PENDLEUSD"] if start <= int(t) < end]
        return normalize(rows, MINUTE, as_of)
