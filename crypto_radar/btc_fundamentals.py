"""Bounded Community BTC fundamentals for authorized private FULL; no import-time I/O."""
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, localcontext, ROUND_HALF_EVEN
from fractions import Fraction
from hashlib import sha256
import json
import re
import sys
import time
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

AUTHORITY = "530c821bfdaff997ced8327eaa7da72c57221194"
HOST = "https://community-api.coinmetrics.io/v4/"
LICENSE = "https://creativecommons.org/licenses/by-nc/4.0/"
VALUATION = ("CapMVRVCur","CapMrktCurUSD","CapRealUSD","SplyCur","PriceUSD")
ISSUANCE = "IssContUSD"
PUELL_NATIVE = "PuellMulCont"
TOTAL_ISSUANCE = "IssTotUSD"
PUELL_TOTAL_NATIVE = "PuellMulTot"
ISSUANCE_METRICS = (ISSUANCE, PUELL_NATIVE, TOTAL_ISSUANCE, PUELL_TOTAL_NATIVE)
METRICS = VALUATION+ISSUANCE_METRICS
SCOPE = "L5B1_FULL_OBSERVATIONAL_ONLY"
CAP = 1024*1024

class NA(Exception):
    pass

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None

def need(ok,code):
    if not ok:
        raise NA(code)

def emit(tag, obj):
    print(tag+" "+json.dumps(obj,sort_keys=True,separators=(",",":"),allow_nan=False),flush=True)

def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00","Z")

def unique(items):
    result={}
    for k,v in items:
        need(k not in result,"NA_DUPLICATE_JSON")
        result[k]=v
    return result

def day(value):
    need(type(value) is str and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T00:00:00(?:\.0{1,9})?Z",value) is not None,"NA_TIME")
    d=date.fromisoformat(value[:10])
    need(d.isoformat()==value[:10],"NA_TIME")
    return d

def number(value):
    if value is None:
        return None
    need(type(value) is str and re.fullmatch(r"[0-9]{1,36}(?:\.[0-9]{1,24})?",value) is not None,"NA_NUMBER")
    return Fraction(value)

def render(value):
    if value is None:
        return None
    with localcontext() as ctx:
        ctx.prec=24
        ctx.rounding=ROUND_HALF_EVEN
        text=format(Decimal(value.numerator)/Decimal(value.denominator),"f")
    if "." in text:
        text=text.rstrip("0").rstrip(".")
    return text if text not in ("-0","") else "0"

def field(value, method, known_at, *, reason="NA_DEPENDENCIA"):
    return dict(state="OBSERVED_REVISION" if value is not None else reason,
                value=render(value),method=method,known_at_utc=known_at if value is not None else None)

class Client:
    def __init__(self, seconds, transport=None):
        self.transport=transport
        self.deadline=time.monotonic()+seconds
        self.requests=0
        self.bytes=0
        self.blocked=False

    def get(self,endpoint,params):
        need(not self.blocked,"NA_VENUE_BLOCK")
        need(self.requests<3 and time.monotonic()<self.deadline and self.bytes<CAP,"NA_BUDGET")
        self.requests+=1
        raw=bytearray()
        try:
            if self.transport is not None:
                incoming=self.transport(endpoint,params)
                need(type(incoming) is bytes,"NA_SCHEMA")
                raw.extend(incoming[:CAP-self.bytes])
                need(0<len(raw)<CAP-self.bytes,"NA_BYTE_CAP")
            else:
                req=Request(HOST+endpoint+"?"+urlencode(params),headers={"Accept-Encoding":"identity","Accept":"application/json","User-Agent":"CryptoRadar-PrivateResearch/1"})
                with build_opener(NoRedirect()).open(req,timeout=min(4,max(.01,self.deadline-time.monotonic()))) as response:
                    need(response.status==200 and response.headers.get("Content-Encoding","identity").lower()=="identity","NA_HTTP")
                    while len(raw)<CAP-self.bytes:
                        need(time.monotonic()<self.deadline,"NA_DEADLINE")
                        part=response.read(min(8192,CAP-self.bytes-len(raw)))
                        if not part:
                            break
                        raw.extend(part)
                    need(0<len(raw)<CAP-self.bytes,"NA_BYTE_CAP")
        except HTTPError as exc:
            code=exc.code
            exc.close()
            self.blocked=True
            raise NA("NA_HTTP_"+str(code)) from None
        finally:
            self.bytes+=len(raw)
        stamp=utc_now()
        body=json.loads(raw,object_pairs_hook=unique)
        need(type(body) is dict and type(body.get("data")) is list and not body.get("next_page_token") and not body.get("next_page_url"),"NA_PAGINATION_OR_SCHEMA")
        return body["data"],dict(received_utc=stamp,body_sha256=sha256(raw).hexdigest(),bytes=len(raw))

def catalog(rows,latest):
    need(len(rows)<=1,"NA_CATALOG_IDENTITY")
    result={m:dict(state="NA_CATALOG_ABSENT") for m in METRICS}
    if not rows:
        return result
    row=rows[0]
    need(type(row) is dict and row.get("asset")=="btc" and type(row.get("metrics")) is list,"NA_CATALOG_IDENTITY")
    seen=set()
    for item in row["metrics"]:
        need(type(item) is dict and item.get("metric") in METRICS and item["metric"] not in seen and type(item.get("frequencies")) is list,"NA_CATALOG_SCHEMA")
        m=item["metric"]
        seen.add(m)
        f=[v for v in item["frequencies"] if type(v) is dict and v.get("frequency")=="1d"]
        need(len(f)<=1,"NA_CATALOG_SCHEMA")
        if not f:
            result[m]=dict(state="NA_CATALOG_FREQUENCY")
            continue
        try:
            lo,hi=day(f[0]["min_time"]),day(f[0]["max_time"])
            need(lo<=hi,"NA_CATALOG_RANGE")
        except (NA,ValueError,KeyError,TypeError):
            result[m]=dict(state="NA_CATALOG_RANGE")
            continue
        result[m]=dict(state="CATALOG_DAILY" if lo<=latest<=hi else "NA_CATALOG_LATEST",
                       min_day=lo.isoformat(),max_day=hi.isoformat())
    return result

def normalize(rows, metrics, start, latest):
    need(len(rows)<=(latest-start).days+1,"NA_ROWS")
    out={}
    invalid={m:0 for m in metrics}
    for row in rows:
        need(type(row) is dict and row.get("asset")=="btc" and set(row)<={"asset","time",*metrics},"NA_IDENTITY")
        d=day(row.get("time"))
        need(start<=d<=latest and d not in out,"NA_COVERAGE_OR_DUPLICATE")
        values={}
        for m in metrics:
            try:
                values[m]=number(row.get(m))
                if m=="CapMrktCurUSD" and values[m] is not None:
                    values["_mc_scale"]=len(row[m].partition(".")[2])
                if values[m] is not None:
                    values["_written_"+m]=row[m]
            except NA:
                values[m]=None
                invalid[m]+=1
        out[d]=values
    return out,invalid

def implicit_point(r):
    """Separate native-ratio method. Never substitutes a missing realized cap."""
    native,mc,supply,price=(r.get(m) for m in ("CapMVRVCur","CapMrktCurUSD","SplyCur","PriceUSD"))
    scale=r.get("_mc_scale")
    if not all(v is not None and v>0 for v in (native,mc,supply,price)) or type(scale) is not int:
        return None
    # Exact rational rounding to the source MC field's written decimal scale.
    factor=10**scale
    if Fraction(round(price*supply*factor),factor)!=mc:
        return None
    return price/native,native


def valuation(rows, invalid, latest, observed):
    r=rows.get(latest,{})
    native,mc,rc,supply,price=(r.get(m) for m in VALUATION)
    positive=lambda x:x is not None and x>0
    parity=all(positive(x) for x in (mc,rc,supply,price)) and mc==supply*price
    strict=mc/rc if parity else None
    native=native if positive(native) else None
    mvrv=strict if strict is not None else native
    source="MC_CURRENT_DIV_RC_EXACT_PARITY" if strict is not None else "NATIVE_CapMVRVCur"
    rp=rc/supply if parity else None
    # Descriptive independent RC/S; exact MC parity required for strict discount/history.
    discount=100*(price/rp-1) if parity else None
    streak=change=censored=None
    history=[]
    for i in range(30,-1,-1):
        values=rows.get(latest-timedelta(days=i),{})
        a,b,c,p=(values.get(m) for m in ("CapMrktCurUSD","CapRealUSD","SplyCur","PriceUSD"))
        if not all(positive(x) for x in (a,b,c,p)) or a!=c*p:
            break
        history.append((b/c,p))
    if len(history)==31:
        change=100*(history[-1][0]/history[0][0]-1)
        streak=0
        for realized,p in reversed(history):
            if p>=realized:
                break
            streak+=1
        censored=streak==31
    point=implicit_point(r)
    implicit=[implicit_point(rows.get(latest-timedelta(days=i),{})) for i in range(30,-1,-1)]
    covered=sum(p is not None for p in implicit)
    imp_change=imp_streak=imp_censored=None
    if covered==31:
        imp_change=100*(implicit[-1][0]/implicit[0][0]-1)
        imp_streak=0
        for _,ratio in reversed(implicit):
            if ratio>=1:
                break
            imp_streak+=1
        imp_censored=imp_streak==31
    return dict(latest_day=latest.isoformat(),rows=len(rows),invalid=invalid,
                implicit_valid_days=covered,mc_rounding_scale=r.get("_mc_scale"),
                mc_rounded_parity=point is not None,implicit_below_rp_censored=imp_censored,
                native_latest={m:r.get("_written_"+m) for m in VALUATION},
                exact_mc_price_supply_parity=parity,strict_history_days=len(history),
                native_mvrv_equals_strict=(native==strict if native is not None and strict is not None else None),
                fields=dict(realized_price_implied_usd=field(point[0] if point else None,"PRICE_DIV_NATIVE_MVRV_ROUNDED_MC_PARITY",observed),
                            discount_implied_pct=field(100*(native-1) if native is not None else None,"100_TIMES_NATIVE_MVRV_MINUS_1",observed),
                            rp_implied_change_30d_pct=field(imp_change,"31_CONSECUTIVE_NATIVE_RATIO_ROUNDED_MC_DAYS",observed),
                            below_rp_implied_days=field(Fraction(imp_streak) if imp_streak is not None else None,"31_CONSECUTIVE_NATIVE_RATIO_ROUNDED_MC_DAYS",observed),
                            mvrv=field(mvrv,source,observed),
                            nupl=field(1-1/mvrv if mvrv is not None else None,"1_MINUS_1_DIV_MVRV",observed),
                            realized_price_usd=field(rp,"RC_USD_DIV_CURRENT_SUPPLY_BTC",observed),
                            discount_pct=field(discount,"100_TIMES_PRICE_DIV_RP_MINUS_1_EXACT_PARITY",observed),
                            rp_change_30d_pct=field(change,"31_CONSECUTIVE_EXACT_PARITY_DAYS",observed),
                            below_rp_days=field(Fraction(streak) if streak is not None else None,"31_CONSECUTIVE_EXACT_PARITY_DAYS",observed)),
                below_rp_censored=censored)

def issuance_series(rows,latest,metric):
    values=[rows.get(latest-timedelta(days=i),{}).get(metric) for i in range(364,-1,-1)]
    complete=all(x is not None for x in values)
    total=sum(values) if complete else None
    ratio=365*values[-1]/total if total is not None and total>0 else None
    return dict(valid_days=sum(v is not None for v in values),complete_365=complete,
                latest_usd=render(values[-1]),sum_365_usd=render(total)),ratio


def issuance(rows,invalid,latest,observed):
    cont,puell=issuance_series(rows,latest,ISSUANCE)
    gross,puell_total=issuance_series(rows,latest,TOTAL_ISSUANCE)
    return dict(latest_day=latest.isoformat(),rows=len(rows),valid_days=cont["valid_days"],
                invalid=invalid,complete_365=cont["complete_365"],issuance_latest_usd=cont["latest_usd"],
                issuance_sum_365_usd=cont["sum_365_usd"],total_issuance=gross,
                fields=dict(puell=field(puell,"365_TIMES_ISS_CONT_USD_DIV_SUM_365",observed),
                            puell_native=field(rows.get(latest,{}).get(PUELL_NATIVE),"NATIVE_PuellMulCont",observed),
                            puell_total=field(puell_total,"365_TIMES_ISS_TOT_USD_DIV_SUM_365",observed),
                            puell_total_native=field(rows.get(latest,{}).get(PUELL_TOTAL_NATIVE),"NATIVE_PuellMulTot",observed)))

def collect(cut, seconds, *, transport=None):
    latest=datetime.fromtimestamp(cut,timezone.utc).date()-timedelta(days=1)
    client=Client(seconds,transport)
    out=dict(scope=SCOPE,authority=AUTHORITY,report_cut_s=cut,
             authorization_operational=False,pit_historical=False,known_at_individual=None,
             source="Coin Metrics Community API",license=LICENSE,latest_day=latest.isoformat(),
             retry=False,max_requests=3,max_bytes=CAP,max_seconds=12,modules={})
    try:
        rows,proof=client.get("catalog-v2/asset-metrics",dict(assets="btc",metrics=",".join(METRICS),page_size=100,format="json"))
        available=catalog(rows,latest)
        out["catalog"]=dict(proof=proof,metrics=available)
        for name,ids,count,fn in (("valuation",VALUATION,31,valuation),("issuance",ISSUANCE_METRICS,365,issuance)):
            selected=[m for m in ids if available[m]["state"]=="CATALOG_DAILY"]
            start=latest-timedelta(days=count-1)
            if not selected:
                out["modules"][name]=dict(state="NA_CATALOG_LATEST")
                continue
            if name=="issuance":
                for metric in (ISSUANCE,TOTAL_ISSUANCE):
                    if metric in selected and date.fromisoformat(available[metric]["min_day"])>start:
                        selected.remove(metric)
                if not selected:
                    out["modules"][name]=dict(state="NA_CATALOG_365")
                    continue
                if not any(metric in selected for metric in (ISSUANCE,TOTAL_ISSUANCE)):
                    start=latest
                    count=1
            try:
                data,ev=client.get("timeseries/asset-metrics",dict(assets="btc",metrics=",".join(selected),
                    frequency="1d",start_time=start.isoformat()+"T00:00:00Z",end_time=latest.isoformat()+"T23:59:59Z",
                    page_size=count,format="json"))
                normalized,invalid=normalize(data,selected,start,latest)
                calculated=fn(normalized,invalid,latest,ev["received_utc"])
                count_valid=sum(v["value"] is not None for v in calculated["fields"].values())
                row=dict(state="OBSERVED_REVISION" if count_valid else "NA_DEPENDENCIA",proof=ev,
                         selected=selected,**calculated)
            except NA as exc:
                row=dict(state=str(exc))
            except (ValueError,TypeError,KeyError,ArithmeticError,OSError):
                row=dict(state="NA_SOURCE_OR_SCHEMA")
            out["modules"][name]=row
            if client.blocked:
                break
        out["state"]="OBSERVATIONAL_RESULT" if any(m.get("state")=="OBSERVED_REVISION" for m in out["modules"].values()) else "NA_NO_VALID_METRIC"
    except NA as exc:
        out["state"]=str(exc)
    except (ValueError,TypeError,KeyError,ArithmeticError,OSError):
        out["state"]="NA_SOURCE_OR_SCHEMA"
    out.update(requests=client.requests,bytes_received=client.bytes)
    for name in ("valuation","issuance"):
        out["modules"].setdefault(name,dict(state="NA_NOT_ATTEMPTED"))
    return out

def main():
    need(len(sys.argv)==4 and sys.argv[1]=="--authorized-full-observational","NA_AUTHORITY")
    cut,seconds=int(sys.argv[2]),float(sys.argv[3])
    need(0<seconds<=12 and 0<cut<=int(time.time())<=cut+360,"NA_AUTHORITY")
    out=collect(cut,seconds)
    raw=json.dumps(out,sort_keys=True,separators=(",",":"),allow_nan=False)
    need(len(raw.encode())<=16*1024,"NA_OUTPUT_CAP")
    print(raw,flush=True)


if __name__=="__main__":
    main()
