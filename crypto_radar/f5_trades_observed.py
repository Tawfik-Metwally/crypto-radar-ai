"""Bounded private FULL observational VP/footprint. No network at import."""
from concurrent.futures import ThreadPoolExecutor
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
import sys
from threading import Lock
from time import monotonic, time_ns
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

MARKETS = ("PENDLEUSDT", "FETUSDT", "BTCUSDT", "ETHUSDT")
PIN = "21232ed8980eebd0d58fadeec3417bfcd715f0ecedd258473b61b07737ce788b"
SCOPE = "L4_FULL_OBSERVATIONAL_ONLY"
CAP = 400 * 1024
ROOT = "https://data-api.binance.vision/api/v3/"


class NA(Exception):
    pass


def need(ok, code):
    if not ok:
        raise NA(code)


def clock():
    return time_ns() // 1000


def identity(symbol, source):
    return dict(market="BINANCE:"+symbol, source=source, product=symbol, base=symbol[:-4], quote="USDT")


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def unique(items):
    out = {}
    for key, value in items:
        need(key not in out, "NA_DUPLICATE_JSON")
        out[key] = value
    return out


class Budget:
    def __init__(self, seconds, *, transport=None):
        self.deadline = monotonic() + seconds
        self.lock = Lock()
        self.blocked = False
        self.requests = self.weight = self.bytes = self.rows = 0
        self.transport = transport or self.http
        self.injected = transport is not None

    def http(self, symbol, endpoint, params):
        raw = bytearray()
        try:
            request = Request(ROOT+endpoint+"?"+urlencode(dict(symbol=symbol, **params)),
                              headers={"Accept-Encoding":"identity","Accept":"application/json"})
            with build_opener(NoRedirect()).open(request, timeout=min(3, max(.01,self.deadline-monotonic()))) as response:
                need(response.status == 200 and response.headers.get("Content-Encoding","identity").lower()=="identity", "NA_HTTP")
                while len(raw)<CAP:
                    need(monotonic()<self.deadline,"NA_PRAZO")
                    part=response.read(min(8192,CAP-len(raw)))
                    if not part:
                        break
                    raw.extend(part)
                need(len(raw)<CAP,"NA_RESPONSE_CAP")
            return bytes(raw)
        finally:
            with self.lock:
                self.bytes += len(raw)

    def get(self, symbol, endpoint, **params):
        w = 4 if endpoint=="aggTrades" else 2
        with self.lock:
            need(not self.blocked,"NA_VENUE_BLOCK")
            need(monotonic()<self.deadline,"NA_PRAZO")
            need(self.requests<40 and self.weight+w<=160,"NA_REQUEST_BUDGET")
            self.requests+=1
            self.weight+=w
        try:
            raw=self.transport(symbol,endpoint,params)
        except HTTPError as exc:
            code=exc.code
            exc.close()
            if code in (403,418,429,451):
                with self.lock:
                    self.blocked=True
                raise NA("NA_VENUE_BLOCK") from None
            raise NA("NA_HTTP") from None
        need(type(raw) is bytes and len(raw)<CAP,"NA_RESPONSE_CAP")
        if self.injected:
            with self.lock:
                self.bytes += len(raw)
        data=json.loads(raw,object_pairs_hook=unique)
        stamp=clock()
        need(type(data) is list and len(data)<=params["limit"],"NA_SCHEMA")
        if endpoint=="aggTrades":
            with self.lock:
                self.rows+=len(data)
                need(self.rows<=40000,"NA_ROW_CAP")
        return data,stamp,sha256(raw).hexdigest()


def one(engine, budget, pool, symbol, start, end, cut):
    market="BINANCE:"+symbol
    s,e=start*1000,end*1000
    def trade(raw):
        need(type(raw) is dict and set(raw) in ({"a","p","q","f","l","T","m"},{"a","p","q","f","l","T","m","M"}),"NA_SCHEMA")
        row=[raw[k] for k in ("a","p","q","f","l","T","m")]
        engine["_read_row"](row,1000)
        return row
    # Wait for both futures even if one fails; no overlapping markets.
    pair=[pool.submit(budget.get,symbol,"aggTrades",startTime=s,endTime=e-1,limit=1),
          pool.submit(budget.get,symbol,"aggTrades",startTime=e,limit=1)]
    from concurrent.futures import wait
    wait(pair)
    first,first_at,_=pair[0].result()
    tail,tail_at,_=pair[1].result()
    need(len(tail)==1 and len(first)<=1,"NA_BOUNDARY")
    successor=trade(tail[0])
    anchor=trade(first[0]) if first else successor
    need(e<=successor[5] and anchor[0]>0 and
         (s<=anchor[5]<e and anchor[0]<successor[0] if first else anchor==successor),"NA_BOUNDARY")
    lo,hi=anchor[0]-1,successor[0]
    count=hi-lo+1
    pages_n=(count+999)//1000
    need(count+budget.rows<=40000 and pages_n+1+budget.requests<=40
         and 4*pages_n+2+budget.weight<=160,"NA_RANGE_BUDGET")
    plan=[(i,min(1000,hi-i+1)) for i in range(lo,hi+1,1000)]
    # One native request gives target and preceding candle. Prior close is observed now,
    # never claimed to have been known before the target window or tick-valid.
    kd,ka,kh=budget.get(symbol,"klines",interval="15m",startTime=s-900000,endTime=e-1,limit=2)
    need(len(kd)==2 and all(type(k) is list and len(k)==12 for k in kd),"NA_KLINE")
    prev,k=kd
    need(prev[0]==s-900000 and prev[6]==s-1 and k[0]==s and k[6]==e-1,"NA_KLINE")
    ident=identity(symbol,"BINANCE_SPOT_KLINES")
    candle=dict(identity=ident,start_us=start*1000000,end_us=end*1000000,known_at_us=ka,
                closed=True,open=k[1],high=k[2],low=k[3],close=k[4],base_volume=k[5],
                quote_volume=k[7],buy_base=k[9],buy_quote=k[10])
    engine["_read_candle"](candle,market)
    ref=engine["_number"](prev[4])
    width=ref/1000
    def page(i,n):
        data,received,digest=budget.get(symbol,"aggTrades",fromId=i,limit=n)
        rows=[trade(r) for r in data]
        need(len(rows)==n and all(r[0]==i+j for j,r in enumerate(rows)),"NA_CURSOR_COVERAGE")
        return rows,received,digest
    ordered=[]
    for pos in range(0,len(plan),2):
        batch=[pool.submit(page,*item) for item in plan[pos:pos+2]]
        wait(batch)
        ordered.extend(f.result() for f in batch)
    # A first page always contains both boundary/anchor rows (count>=2).
    need(ordered[0][0][0][5]<s and ordered[0][0][1]==anchor and ordered[-1][0][-1]==successor,"NA_BOUNDARY")
    prefix=0
    pages=[]
    evidence=[]
    ident=identity(symbol,"BINANCE_SPOT_AGGTRADES")
    for rows,received,digest in ordered:
        prefix=max(prefix,received)
        pages.append(dict(identity=ident,time_unit="ms",known_at_us=prefix,rows=rows))
        evidence.append(dict(first_id=rows[0][0],last_id=rows[-1][0],count=len(rows),received_us=received,body_sha256=digest))
    decision=clock()
    payload=dict(identity=ident,rights_use=True,pages=pages,kline=candle,reference=None,tick=None)
    strict=engine["trade_profile"](payload,expected_market=market,start_us=start*1000000,end_us=end*1000000,
                                    market_cut_us=cut*1000000,decision_cut_us=decision)
    need(strict["estado_vp"]=="NA_GRADE",strict["estado_vp"])
    parsed,_=engine["_read_pages"](pages,market)
    rows=engine["_covered_rows"](parsed,start*1000000,end*1000000)[1:-1]
    candle_parsed=engine["_read_candle"](candle,market)
    totals=engine["_totals"](rows)
    side=all(r[6] is not None for r in rows)
    buys=engine["_totals"](r for r in rows if r[6] is False) if side else (None,None)
    side=side and buys==(candle_parsed["buy_base"],candle_parsed["buy_quote"])
    indexes=[r[1]//width for r in rows]
    first_index=min(indexes,default=0)
    count_bins=max(indexes,default=-1)-first_index+1
    need(count_bins<=2000,"NA_GRADE_LIMITE")
    bases,bins=engine["_make_bins"](rows,indexes,first_index,count_bins,width,side)
    state="CALCULADO_OBSERVACIONAL" if rows else "SEM_VOLUME_CONFIRMADO"
    return dict(state=state,footprint_state=state if side else "NA_PARIDADE_LADO",
                total_parity=True,side_parity=side,strict_state="NA_GRADE",
                start_s=start,end_s=end,known_at_us=max(ka,first_at,tail_at,prefix),decision_cut_us=decision,
                grid=dict(method="PREVIOUS_CLOSE_10BPS_DECIMAL_OBSERVED_AFTER_CUT",width=engine["_render"](width),
                          reference_close=prev[4],reference_end_s=start,reference_received_us=ka,
                          tick_validity=None,pit=False),
                coverage=strict["cobertura"],page_evidence=evidence,kline_sha256=kh,
                profile=engine["_profile"](bases,*totals,first_index,width),
                footprint=engine["_side_metrics"](*totals,*buys) if side else None,
                bin_count=count_bins,bins_sha256=sha256(json.dumps(bins,separators=(",",":"),ensure_ascii=False).encode()).hexdigest(),
                top_bins=[bins[i] for i in sorted(range(count_bins),key=lambda i:(-bases[i],i))[:5]])


def collect(engine, cut, seconds, emit, *, transport=None):
    budget=Budget(seconds,transport=transport)
    end=cut//900*900
    start=end-900
    with ThreadPoolExecutor(max_workers=2) as pool:
        for symbol in MARKETS:
            try:
                row=one(engine,budget,pool,symbol,start,end,cut)
            except NA as exc:
                row=dict(state=str(exc))
            except (OSError,ValueError,TypeError,KeyError,IndexError,ArithmeticError):
                row=dict(state="NA_NETWORK_OR_SCHEMA")
            # Only bounded, complete per-market results are emitted. No trades or secret values.
            emit(dict(market="BINANCE:"+symbol,row=row))
    emit(dict(final=True,requests=budget.requests,weight=budget.weight,bytes_received=budget.bytes,agg_rows_received=budget.rows))


def decode_frames(raw, cut, *, timed_out=False):
    """Only accept complete, bound frames. No invented counters on a killed child."""
    need(type(raw) is bytes and len(raw)<=50*1024,"NA_OUTPUT_CAP")
    keys={"BINANCE:"+s for s in MARKETS}
    out={m:dict(state="NA_PRAZO" if timed_out else "NA_L4_RESULTADO") for m in sorted(keys)}
    seen=set()
    final=None
    lines=raw.splitlines()
    if timed_out and raw and not raw.endswith(b"\n"):
        lines=lines[:-1]
    for line in lines:
        item=json.loads(line,object_pairs_hook=unique)
        need(type(item) is dict and final is None,"NA_L4_RESULTADO")
        if item.get("final") is True:
            need(set(item)=={"final","requests","weight","bytes_received","agg_rows_received"},"NA_L4_RESULTADO")
            for key,cap in (("requests",40),("weight",160),("bytes_received",16*1024**2),("agg_rows_received",40000)):
                need(type(item[key]) is int and 0<=item[key]<=cap,"NA_L4_RESULTADO")
            final={k:v for k,v in item.items() if k!="final"}
            continue
        need(set(item)=={"market","row"} and item["market"] in keys-seen,"NA_L4_RESULTADO")
        market,row=item["market"],item["row"]
        need(type(row) is dict and type(row.get("state")) is str,"NA_L4_RESULTADO")
        state=row["state"]
        if state in ("CALCULADO_OBSERVACIONAL","SEM_VOLUME_CONFIRMADO"):
            need(row["total_parity"] is True and type(row["side_parity"]) is bool
                 and row["strict_state"]=="NA_GRADE"
                 and row["start_s"]==cut//900*900-900 and row["end_s"]==cut//900*900
                 and cut*1000000<=row["known_at_us"]<=row["decision_cut_us"]<=clock()
                 and row["grid"]["method"]=="PREVIOUS_CLOSE_10BPS_DECIMAL_OBSERVED_AFTER_CUT"
                 and row["grid"]["reference_end_s"]==row["start_s"]
                 and row["grid"]["tick_validity"] is None and row["grid"]["pit"] is False
                 and type(row["profile"]) is dict
                 and ((row["side_parity"] and type(row["footprint"]) is dict and row["footprint_state"]==state)
                      or (not row["side_parity"] and row["footprint"] is None and row["footprint_state"]=="NA_PARIDADE_LADO")),
                 "NA_L4_RESULTADO")
        else:
            need(set(row)=={"state"} and state.startswith("NA_") and len(state)<=64,"NA_L4_RESULTADO")
        out[market]=row
        seen.add(market)
    if not timed_out:
        need(seen==keys and final is not None,"NA_L4_RESULTADO")
    count=sum(row["state"] in ("CALCULADO_OBSERVACIONAL","SEM_VOLUME_CONFIRMADO") for row in out.values())
    return dict(scope=SCOPE,authorization_operational=False,report_cut_s=cut,
                state="OBSERVATIONAL_ONLY" if count else "NA_PRAZO" if timed_out else "NA_NO_VALID_WINDOW",
                calculated=count,markets=out,counters=final,timed_out=timed_out,retry=False)


def main():
    need(len(sys.argv)==5 and sys.argv[2]=="--authorized-full-observational","NA_AUTHORITY")
    path,cut,seconds=Path(sys.argv[1]),int(sys.argv[3]),float(sys.argv[4])
    need(0<seconds<=20 and 0<cut<=clock()//1000000<=cut+360,"NA_AUTHORITY")
    raw=path.read_bytes()
    need(sha256(raw).hexdigest()==PIN,"NA_PIN")
    engine={"__name__":"pinned_f5_trades"}
    exec(compile(raw,str(path),"exec"),engine)
    collect(engine,cut,seconds,lambda obj:print(json.dumps(obj,ensure_ascii=True,separators=(",",":"),allow_nan=False),flush=True))


if __name__=="__main__":
    main()
