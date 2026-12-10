"""Scoped observation of spot candles already requested by the collector."""
from contextlib import contextmanager
from math import isfinite
from threading import Lock, local

from .f5_private import _CAPTURE_CAP, _L6_PRICE, _capture_rows, _clock_value, _identity, _projection
from .market import BITSTAMP, BITSTAMP_OHLC, Candle, MarketData, MarketError, PERIODS, SPOT_KLINES, period_boundary
from .strategic_context import canonical_bytes


class Observation:
    def __init__(self, source, grants, cut, mode, clock):
        self.source = source
        self.grants = grants
        self.cut = cut
        self.mode = mode
        self.clock = clock
        self.records = {}
        self.size = 0
        self.lock = Lock()
        self.thread = local()

    def price_ticks(self):
        method = getattr(self.source, "price_ticks", None)
        return method() if method else {}

    @contextmanager
    def observe(self):
        # MarketData is constructed and owned by the launcher for this invocation.
        if type(self.source) is not MarketData:
            yield self
            return
        original = self.source.request

        def request(url, params):
            result = original(url, params)
            frame = getattr(self.thread, "frame", None)
            if frame is not None:
                try:
                    if frame["textual"]:
                        self.observe_response(frame, url, params, result)
                    elif (frame["key"][0] == BITSTAMP and url == BITSTAMP_OHLC
                          and params.get("step") == PERIODS[frame["key"][1]]):
                        frame["receipt"] = _clock_value(self.clock)
                except (ValueError, TypeError, KeyError, IndexError, ArithmeticError, OSError):
                    frame["invalid"] = True
            return result

        self.source.request = request
        try:
            yield self
        finally:
            self.source.request = original

    def observe_response(self, frame, url, params, response):
        stamp = _clock_value(self.clock)
        market, period = frame["key"]
        if market == BITSTAMP:
            if (period not in ("4h", "1d") or url != BITSTAMP_OHLC or params["step"] != PERIODS[period]
                    or response["data"]["pair"] != "BTC/USD"):
                frame["invalid"] = True
                return
            step = PERIODS[period]
            if type(response["data"]["ohlc"]) is not list or len(response["data"]["ohlc"]) > 251:
                raise ValueError("NA_LIMITE")
            data = [(int(row["timestamp"]), int(row["timestamp"]) + step,
                     tuple(row[k] for k in ("open", "high", "low", "close", "volume")))
                    for row in response["data"]["ohlc"] if params["start"] <= int(row["timestamp"]) <= params["end"]]
        else:
            if (url != SPOT_KLINES or params["symbol"] != _identity(market, period)["product"]
                    or params["interval"] != period or params["timeZone"] != "0"
                    or params["endTime"] not in (self.cut*1000+999, period_boundary(self.cut, period)*1000-1)
                    or type(response) is not list or len(response) > min(params["limit"], 251)):
                frame["invalid"] = True
                return
            data = []
            for row in response:
                start, end = int(row[0]), int(row[6])+1
                if start % 1000 or end % 1000:
                    raise ValueError("NA_PRECISAO_L6")
                data.append((start//1000, end//1000, tuple(row[1:6])))
        if stamp is None or len(frame["raw"])+len(data)>251:
            frame["invalid"] = True
            return
        frame["receipt"] = stamp
        for start, end, prices in data:
            if end <= self.cut:
                if start in frame["raw"] or not all(type(p) is str and len(p) <= 32 for p in prices):
                    raise ValueError("NA_PRECISAO_L6")
                frame["raw"][start] = (end, prices, stamp)

    def store(self, key, record):
        with self.lock:
            prior = self.records.get(key)
            if prior is not None:
                self.size -= prior[1]
                record = {"reason": "NA_CONFLITO"}
            size = len(canonical_bytes(record))
            if self.size + size > _CAPTURE_CAP:
                record = {"reason": "NA_LIMITE"}
                size = len(canonical_bytes(record))
            self.records[key] = record, size
            self.size += size

    def candles(self, market, period, history, as_of, include_open=True):
        key = market, period
        grant = self.grants.get(key)
        wanted = grant is not None and (self.mode == "FULL" or period == "4h")
        direct_bitstamp = market == BITSTAMP and period in ("4h", "1d")
        frame = dict(key=key, raw={}, invalid=False, receipt=None, textual=wanted and grant["rights"]["textual"])
        self.thread.frame = frame if wanted and (frame["textual"] or direct_bitstamp) else None
        try:
            result = self.source.candles(market, period, history, as_of, include_open)
        except MarketError:
            if wanted:
                self.store(key, {"reason":"NA_FONTE"})
            raise
        finally:
            self.thread.frame = None
        if wanted:
            try:
                self.store(key, self.normalize(result, period, as_of, frame))
            except (ValueError, TypeError, KeyError, IndexError, ArithmeticError, OSError):
                self.store(key, {"reason":"NA_INVALIDO"})
        return result

    def normalize(self, result, period, as_of, frame):
        known = _clock_value(self.clock)
        if as_of != self.cut or known is None:
            return {"reason":"NA_CAUSALIDADE"}
        if type(self.source) is MarketData and frame["key"][0] == BITSTAMP:
            if period not in ("4h", "1d") or frame["receipt"] is None:
                return {"reason":"NA_PRECISAO_L6"}
            if frame["receipt"] > known:
                return {"reason":"NA_CAUSALIDADE"}
        reason, rows = _capture_rows(result, self.cut, period, Candle, period_boundary)
        if reason or not rows:
            return {"reason":reason or "NA_COBERTURA"}
        if rows[-1][1] > known:
            return {"reason":"NA_CAUSALIDADE"}
        if any(a[1] != b[0] for a,b in zip(rows,rows[1:])):
            return {"reason":"NA_LACUNA"}
        raw = frame["raw"]
        exact = []
        if not frame["invalid"]:
            for row in rows:
                start, end, *numeric, _ = row
                proof = raw.get(start)
                if proof is None:
                    break
                raw_end, values, received = proof
                if (raw_end != end or not end <= received <= known
                        or not all(_L6_PRICE.fullmatch(p) for p in values)
                        or any(not isfinite(float(p)) or float(p)!=v for p,v in zip(values,numeric))):
                    break
                exact.append(dict(start_s=start,end_s=end,known_at_s=received,closed=True,
                                  **dict(zip(("open","high","low","close"),values[:4]))))
        return {"reason":None,"known":known,"rows":_projection(rows),"exact":exact if len(exact)==len(rows) else None}
