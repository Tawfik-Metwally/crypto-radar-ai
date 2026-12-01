import json
import logging
import math
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional, Protocol
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

INTRADAY_PERIODS = {"5m": 300, "15m": 900, "30m": 1800}
PRIMARY_PERIODS = {"1h": 3600, "2h": 7200, "4h": 14400, "1d": 86400, "1w": 604800}
PERIODS = {**INTRADAY_PERIODS, **PRIMARY_PERIODS}
MONTH = "1M"
REPORT_PERIODS = (*PERIODS, MONTH)
DAY = PERIODS["1d"]
BITSTAMP_FIRST_MONTH = datetime(2011, 8, 1, tzinfo=timezone.utc)
MARKETS = {
    "BITSTAMP:BTCUSD": ("Bitstamp", "BTC/USD"),
    "BINANCE:BTCUSDT": ("Binance Spot", "BTCUSDT"),
    "BINANCE:ETHUSDT": ("Binance Spot", "ETHUSDT"),
    "BINANCE:PENDLEUSDT": ("Binance Spot", "PENDLEUSDT"),
    "BINANCE:FETUSDT": ("Binance Spot", "FETUSDT"),
}
BITSTAMP = "BITSTAMP:BTCUSD"
BENCHMARK = "BINANCE:BTCUSDT"
SPOT_KLINES = "https://data-api.binance.vision/api/v3/klines"
SPOT_MARKETS = "https://data-api.binance.vision/api/v3/exchangeInfo"
BITSTAMP_OHLC = "https://www.bitstamp.net/api/v2/ohlc/btcusd/"
BITSTAMP_MARKETS = "https://www.bitstamp.net/api/v2/markets/"
LOG = logging.getLogger(__name__)


class MarketError(Exception):
    pass


def utc_text(timestamp):
    return datetime.fromtimestamp(timestamp, timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def timestamp(text):
    parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    if parsed.utcoffset() is None or parsed.utcoffset().total_seconds() != 0 or parsed.microsecond:
        raise ValueError("A série precisa usar timestamps UTC de segundos inteiros.")
    return int(parsed.timestamp())


def floor_period(timestamp, seconds):
    anchor = -3 * DAY if seconds == PERIODS["1w"] else 0  # Segunda-feira UTC.
    return timestamp - (timestamp - anchor) % seconds


def month_boundary(stamp, offset=0):
    date = datetime.fromtimestamp(stamp, timezone.utc)
    year, month = divmod(date.year * 12 + date.month - 1 + offset, 12)
    return int(datetime(year, month + 1, 1, tzinfo=timezone.utc).timestamp())


def period_boundary(stamp, period, offset=0):
    if period == MONTH:
        return month_boundary(stamp, offset)
    seconds = PERIODS[period]
    return floor_period(stamp, seconds) + offset * seconds


@dataclass(frozen=True)
class Candle:
    start: int
    end: int  # Limite exclusivo em segundos Unix UTC.
    open: float
    high: float
    low: float
    close: float
    volume: float  # Unidade do ativo base.
    closed: bool
    volume_quote: Optional[float] = None
    taker_buy_base: Optional[float] = None
    taker_buy_quote: Optional[float] = None
    trades: Optional[int] = None
    taker_buy_trades: Optional[int] = None

    def __post_init__(self):
        prices = (self.open, self.high, self.low, self.close)
        if not all(math.isfinite(price) and price > 0 for price in prices):
            raise ValueError("Preço inválido no OHLCV")
        if self.low > min(self.open, self.close) or self.high < max(self.open, self.close):
            raise ValueError("Extremos inconsistentes no OHLCV")
        if not math.isfinite(self.volume) or self.volume < 0:
            raise ValueError("Volume inválido no OHLCV")


class CandleSource(Protocol):
    """Entrega OHLCV normalizado por mercado, com fim exclusivo em segundos UTC."""

    def candles(self, market: str, period: str, history: int, as_of: int, include_open: bool = True) -> list[Candle]:
        ...


def get_json(url, params, headers=None):
    query = urlencode(params)
    request = Request(f"{url}?{query}" if query else url, headers={"User-Agent": "CryptoRadarAI/0.1", **(headers or {})})
    for attempt in range(1, 4):
        delay = 2 ** (attempt - 1)
        try:
            with urlopen(request, timeout=10) as response:
                return json.load(response)
        except HTTPError as error:
            message = f"HTTP {error.code} em {url}"
            if error.code == 429:
                retry_after = (error.headers.get("Retry-After") or "").strip() if error.headers else ""
                if not retry_after.isdecimal() or len(retry_after) > 2 or int(retry_after) > 10 or attempt == 3:
                    raise MarketError(message) from error
                delay = max(delay, int(retry_after))
            elif error.code < 500 or attempt == 3:
                raise MarketError(message) from error
        except (URLError, OSError) as error:
            message = f"Erro de rede em {url}: {error.reason if isinstance(error, URLError) else error}"
            if attempt == 3:
                raise MarketError(message) from error
        except (ValueError, UnicodeError) as error:
            raise MarketError(f"Resposta JSON inválida em {url}") from error
        LOG.warning("%s. Nova tentativa (%s/3).", message, attempt + 1)
        time.sleep(delay)


def normalize(candles, seconds, as_of):
    by_start = {}
    monthly = seconds == MONTH
    current = month_boundary(as_of) if monthly else floor_period(as_of, seconds)
    for candle in candles:
        start = month_boundary(candle.start) if monthly else floor_period(candle.start, seconds)
        end = month_boundary(start, 1) if monthly else start + seconds
        if candle.start != start or candle.end != end or candle.closed != (end <= as_of):
            raise ValueError("Candle fora do alinhamento UTC")
        if candle.start > current:
            continue
        if candle.start in by_start and by_start[candle.start] != candle:
            raise ValueError("Candles conflitantes para a mesma abertura")
        by_start[candle.start] = candle
    return sorted(by_start.values(), key=lambda candle: candle.start)


def aggregate_daily(daily, as_of):
    """Monta semanas com sete dias fechados ou uma sequência parcial da semana atual."""
    week = PERIODS["1w"]
    buckets = {}
    for day in daily:
        buckets.setdefault(floor_period(day.start, week), []).append(day)
    for start, days in sorted(buckets.items()):
        end = start + week
        closed = end <= as_of
        required = 7 if closed else (floor_period(as_of, DAY) - start) // DAY
        expected = [start + offset * DAY for offset in range(required)]
        if [day.start for day in days if day.closed] != expected:
            continue
        if days[0].start != start or [day.start for day in days] != list(range(start, days[-1].end, DAY)):
            continue
        yield Candle(start, end, days[0].open, max(day.high for day in days), min(day.low for day in days),
                     days[-1].close, sum(day.volume for day in days), closed)


def aggregate_months(daily, as_of):
    buckets = {}
    for bar in daily:
        buckets.setdefault(month_boundary(bar.start), []).append(bar)
    for start, days in sorted(buckets.items()):
        end = month_boundary(start, 1)
        closed = end <= as_of
        observed = [bar.start for bar in days if bar.closed]
        if observed != list(range(start, min(end, floor_period(as_of, DAY)), DAY)):
            continue
        if [bar.start for bar in days] != list(range(start, days[-1].end, DAY)):
            continue
        if not closed and days[-1].closed:  # O preço do mês precisa incluir o dia corrente.
            continue
        yield Candle(start, end, days[0].open, max(day.high for day in days), min(day.low for day in days),
                     days[-1].close, sum(day.volume for day in days), closed)


class MarketData:
    def __init__(self, request=get_json):
        self.request = request
        self.daily_cache = None

    def price_ticks(self):
        ticks = {}
        try:
            rows = self.request(BITSTAMP_MARKETS, {})
            decimals = next(row["counter_decimals"] for row in rows if row["market_symbol"].lower() == "btcusd")
            if type(decimals) is int and 0 <= decimals <= 12:
                ticks[BITSTAMP] = (f"1e-{decimals}", BITSTAMP_MARKETS)
        except (MarketError, KeyError, ValueError, TypeError, AttributeError, StopIteration) as error:
            LOG.debug("Metadados de precisão Bitstamp indisponíveis: %s", error)
        symbols = [symbol for market, (_, symbol) in MARKETS.items() if market != BITSTAMP]
        try:
            data = self.request(SPOT_MARKETS, {"symbols": json.dumps(symbols, separators=(",", ":"))})
            for row in data["symbols"]:
                key = f"BINANCE:{row['symbol']}"
                tick = next((item.get("tickSize") for item in row.get("filters", ())
                             if item.get("filterType") == "PRICE_FILTER"), None)
                if key in MARKETS and tick and math.isfinite(float(tick)) and float(tick) > 0:
                    ticks[key] = (tick, SPOT_MARKETS)
        except (MarketError, KeyError, ValueError, TypeError, AttributeError) as error:
            LOG.debug("Metadados de precisão Binance indisponíveis: %s", error)
        return ticks

    def candles(self, market, period, history, as_of, include_open=True):
        now = int(as_of)
        seconds = MONTH if period == MONTH else PERIODS[period]
        count = history + int(include_open)
        try:
            if market != BITSTAMP:
                _, symbol = MARKETS[market]
                rows = self.request(SPOT_KLINES, {
                    "symbol": symbol, "interval": period, "limit": count, "timeZone": "0",
                    "endTime": now * 1000 + 999 if include_open else period_boundary(now, period) * 1000 - 1,
                })
                records = [self.binance_candle(row, now) for row in rows]
            elif period == MONTH:
                start = max(month_boundary(now, -history), int(BITSTAMP_FIRST_MONTH.timestamp()))
                current = floor_period(now, DAY)
                daily = normalize(self.bitstamp_range(DAY, start, current - (0 if include_open else DAY),
                                                       now, include_open), DAY, now)
                records = aggregate_months(daily, now)
            elif period == "1w":
                days = self.bitstamp_daily(history, now, include_open)
                records = aggregate_daily(days, now)
            elif period == "1d" and self.daily_cache and self.daily_cache[:3] == (history, now, include_open):
                records = self.daily_cache[3]
            else:
                start = floor_period(now, seconds) - history * seconds
                end = floor_period(now, seconds) - (0 if include_open else seconds)
                records = self.bitstamp_range(seconds, start, end, now, include_open)
            normalized = normalize(records, seconds, now)
        except (KeyError, TypeError, ValueError, IndexError, OverflowError) as error:
            raise MarketError(f"Resposta OHLCV inválida de {market} em {period}: {error}") from error
        closed = [candle for candle in normalized if candle.closed][-history:]
        opened = [candle for candle in normalized if not candle.closed] if include_open else []
        return closed + opened

    @staticmethod
    def binance_candle(row, as_of):
        start_ms = int(row[0])
        end_ms = int(row[6]) + 1  # A API fornece o último milissegundo inclusivo.
        if start_ms % 1000 or end_ms % 1000:
            raise ValueError("Timestamp da Binance fora do segundo inteiro")
        end = end_ms // 1000
        amounts = ()
        if len(row) >= 11:
            try:
                quote, bought, bought_quote = (float(row[index]) for index in (7, 9, 10))
                if (all(math.isfinite(value) and value >= 0 for value in (quote, bought, bought_quote))
                        and bought <= float(row[5]) and bought_quote <= quote):
                    amounts = (quote, bought, bought_quote)
            except (ValueError, TypeError, OverflowError):
                pass  # Uma lacuna de fluxo não invalida o OHLCV spot.
        count = row[8] if len(row) > 8 and type(row[8]) is int and row[8] >= 0 else None
        quote, bought, bought_quote = amounts if amounts else (None, None, None)
        return Candle(start_ms // 1000, end, *map(float, row[1:6]), end <= as_of, quote, bought, bought_quote, count)

    def bitstamp_daily(self, history, now, include_open):
        start = floor_period(now, PERIODS["1w"]) - history * PERIODS["1w"]
        end = floor_period(now, DAY) - (0 if include_open else DAY)
        days = normalize(self.bitstamp_range(DAY, start, end, now, include_open), DAY, now)
        self.daily_cache = (history, now, include_open, days)
        return days

    def bitstamp_range(self, seconds, start, end, as_of, include_open, *, market_symbol="btcusd"):
        if market_symbol not in ("btcusd", "ethusd", "fetusd", "usdtusd"):
            raise ValueError("Mercado Bitstamp sem suporte nesta coleta.")
        endpoint = BITSTAMP_OHLC if market_symbol == "btcusd" else f"https://www.bitstamp.net/api/v2/ohlc/{market_symbol}/"
        pair = f"{market_symbol[:-3].upper()}/USD"
        for batch_start in range(start, end + 1, 1000 * seconds):
            batch_end = min(end, batch_start + 999 * seconds)
            payload = self.request(endpoint, {
                "step": seconds, "limit": (batch_end - batch_start) // seconds + 1,
                "start": batch_start, "end": batch_end, "exclude_current_candle": str(not include_open).lower(),
            })
            if payload["data"]["pair"] != pair:
                raise ValueError("Par inesperado na resposta da Bitstamp")
            for row in payload["data"]["ohlc"]:
                opened = int(row["timestamp"])
                if batch_start <= opened <= batch_end:
                    ends = opened + seconds
                    yield Candle(opened, ends, *(float(row[key]) for key in ("open", "high", "low", "close", "volume")),
                                 ends <= as_of)
