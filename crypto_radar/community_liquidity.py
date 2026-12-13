"""L5-C1 bounded Community observations for authorized private FULL."""
from datetime import date,datetime,timedelta,timezone
from decimal import Decimal,localcontext,ROUND_HALF_EVEN
from fractions import Fraction
from hashlib import sha256
import json,re,time,sys
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler,Request,build_opener

HOST="https://community-api.coinmetrics.io/v4/"
LICENSE="https://creativecommons.org/licenses/by-nc/4.0/"
CAP=1024*1024
SCOPE="L5C_COMMUNITY_PARTIAL_OBSERVATIONAL_ONLY"
AUTHORITY="e09c358d8fad7659a9a63bdca0f12b2cb524cd88"
AUTHORITY_S=1797188979
COOLDOWN_S=6.1
SPECS={
    "usdt":("SplyCur","PriceUSD"),
    "usdc":("SplyCur","PriceUSD"),
    "eth":("SplyCur","IssTotNtv","SplyBurntNtv"),
    "eth_cl":("SplyStkedNtv",),
}
METRICS=tuple(sorted({m for ms in SPECS.values() for m in ms}))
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
        need(self.requests<5 and time.monotonic()<self.deadline and self.bytes<CAP,"NA_BUDGET")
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
    out={a:{m:dict(state="NA_CATALOG_ABSENT") for m in ms} for a,ms in SPECS.items()}
    need(len(rows)<=len(SPECS),"NA_CATALOG_IDENTITY")
    seen=set()
    for row in rows:
        need(type(row) is dict and row.get("asset") in SPECS.keys()-seen and type(row.get("metrics")) is list,"NA_CATALOG_IDENTITY")
        asset=row["asset"]
        seen.add(asset)
        visited=set()
        for item in row["metrics"]:
            need(type(item) is dict and item.get("metric") in set(METRICS)-visited and type(item.get("frequencies")) is list,"NA_CATALOG_SCHEMA")
            m=item["metric"]
            visited.add(m)
            if m not in SPECS[asset]:
                continue
            fs=[x for x in item["frequencies"] if type(x) is dict and x.get("frequency")=="1d"]
            need(len(fs)<=1,"NA_CATALOG_SCHEMA")
            if not fs:
                out[asset][m]=dict(state="NA_CATALOG_FREQUENCY")
                continue
            try:
                lo,hi=day(fs[0]["min_time"]),day(fs[0]["max_time"])
                need(lo<=hi,"NA_CATALOG_RANGE")
            except (NA,ValueError,KeyError,TypeError):
                out[asset][m]=dict(state="NA_CATALOG_RANGE")
                continue
            out[asset][m]=dict(state="CATALOG_DAILY" if lo<=latest<=hi else "NA_CATALOG_LATEST",min_day=lo.isoformat(),max_day=hi.isoformat())
    return out


def normalize(asset,rows,metrics,start,latest):
    need(len(rows)<=(latest-start).days+1,"NA_ROWS")
    out={}
    invalid={m:0 for m in metrics}
    for row in rows:
        need(type(row) is dict and row.get("asset")==asset and set(row)<={"asset","time",*metrics},"NA_IDENTITY")
        d=day(row.get("time"))
        need(start<=d<=latest and d not in out,"NA_COVERAGE_OR_DUPLICATE")
        out[d]={}
        for m in metrics:
            try:
                v=number(row.get(m))
                need(m!="PriceUSD" or v is None or v>0,"NA_PRICE")
                out[d][m]=v
            except NA:
                out[d][m]=None
                invalid[m]+=1
    return out,invalid


def window(rows,latest,metric,n):
    return [rows.get(latest-timedelta(days=i),{}).get(metric) for i in range(n,-1,-1)]


def movement(values):
    if any(v is None for v in values):
        return None,None
    delta=values[-1]-values[0]
    return delta,100*delta/values[0] if values[0]>0 else None


def calculate(asset,rows,latest,known):
    latest_values=rows.get(latest,{})
    fields={}
    def add(k,v,method,unit,reason="NA_DEPENDENCIA"):
        fields[k]=dict(field(v,method,known,reason=reason),unit=unit)
    for m in SPECS[asset]:
        unit="USD_PER_UNIT" if m=="PriceUSD" else "ETH" if asset.startswith("eth") else asset.upper()
        add(m,latest_values.get(m),"NATIVE_"+m,unit)
    coverage={}
    for m in SPECS[asset]:
        coverage[m]=sum(row.get(m) is not None for row in rows.values())
    if asset in ("usdt","usdc","eth"):
        q=latest_values.get("SplyCur")
        for n in (1,7,30):
            delta,pct=movement(window(rows,latest,"SplyCur",n))
            add(f"supply_delta_{n}d",delta,"EXACT_CONTIGUOUS_STOCK_DELTA",asset.upper())
            add(f"supply_change_{n}d_pct",pct,"EXACT_CONTIGUOUS_STOCK_PCT","PCT")
        if asset in ("usdt","usdc"):
            p=latest_values.get("PriceUSD")
            add("covered_value_usd",q*p if q is not None and p is not None else None,"PROVIDER_SCOPED_SUPPLY_TIMES_PRICE","USD")
            add("daily_price_deviation_pct",100*(p-1) if p is not None else None,"DAILY_REFERENCE_VS_USD_PEG","PCT")
            for n in (1,7,30):
                qs=window(rows,latest,"SplyCur",n)
                ps=window(rows,latest,"PriceUSD",n)
                values=[x*y if x is not None and y is not None else None for x,y in zip(qs,ps)]
                delta,pct=movement(values)
                add(f"covered_value_delta_{n}d_usd",delta,"EXACT_CONTIGUOUS_COVERED_VALUE_DELTA","USD")
                add(f"covered_value_change_{n}d_pct",pct,"EXACT_CONTIGUOUS_COVERED_VALUE_PCT","PCT")
        else:
            issued,burned=(latest_values.get(m) for m in ("IssTotNtv","SplyBurntNtv"))
            d,_=movement(window(rows,latest,"SplyCur",1))
            partial=issued-burned if issued is not None and burned is not None else None
            add("issuance_minus_base_fee_burn_eth",partial,"PARTIAL_GROSS_ISSUANCE_MINUS_DOCUMENTED_BASE_FEE_BURN","ETH")
            add("stock_minus_partial_flow_eth",d-partial if d is not None and partial is not None else None,"DIAGNOSTIC_RESIDUAL_NOT_EXHAUSTIVE_RECONCILIATION","ETH")
            # Even exact equality is insufficient to certify all burn/penalty components.
            add("net_issuance_reconciled_eth",None,"REQUIRES_EXHAUSTIVE_POPULATION","ETH","NA_POPULATION_NOT_RECONCILED")
    basis={}
    for offset in ((0,) if asset=="eth_cl" else (0,1,7,30)):
        current=rows.get(latest-timedelta(days=offset),{})
        basis[str(offset)]={m:str(current[m]) if current.get(m) is not None else None for m in SPECS[asset]}
    return dict(fields=fields,valid_days=coverage,rows=len(rows),calculation_endpoints_rational=basis)


def _collect(cut,seconds,*,transport):
    need((transport is None or callable(transport)) and 0<seconds<=12,"NA_AUTHORITY")
    latest=datetime.fromtimestamp(cut,timezone.utc).date()-timedelta(days=1)
    client=Client(seconds,transport)
    out=dict(scope=SCOPE,authorization_operational=False,pit_historical=False,
             report_cut_s=cut,authority=AUTHORITY,latest_day=latest.isoformat(),source="Coin Metrics Community API",
             license=LICENSE,population="PROVIDER_ASSET_ID_ONLY_NOT_RECONCILED_GLOBAL",
             max_requests=5,max_bytes=CAP,max_seconds=12,retry=False,modules={},
             global_stablecoin_supply=None,global_stablecoin_state="NA_POPULACAO_RECONCILIADA",
             eth_active_stake_pct=None,eth_active_stake_state="NA_ACTIVE_POPULATION")
    try:
        data,proof=client.get("catalog-v2/asset-metrics",dict(assets=",".join(SPECS),metrics=",".join(METRICS),page_size=100,format="json"))
        available=catalog(data,latest)
        out["catalog"]=dict(proof=proof,assets=available)
        for asset,metrics in SPECS.items():
            selected=[m for m in metrics if available[asset][m]["state"]=="CATALOG_DAILY"]
            if not selected:
                out["modules"][asset]=dict(state="NA_CATALOG_LATEST")
                continue
            n=1 if asset=="eth_cl" else 31
            start=latest-timedelta(days=n-1)
            try:
                data,proof=client.get("timeseries/asset-metrics",dict(assets=asset,metrics=",".join(selected),frequency="1d",
                    start_time=start.isoformat()+"T00:00:00Z",end_time=latest.isoformat()+"T23:59:59Z",page_size=n,format="json"))
                rows,invalid=normalize(asset,data,selected,start,latest)
                calculated=calculate(asset,rows,latest,proof["received_utc"])
                valid=any(x["value"] is not None for x in calculated["fields"].values())
                out["modules"][asset]=dict(state="OBSERVED_REVISION" if valid else "NA_DEPENDENCIA",proof=proof,
                                           selected=selected,invalid=invalid,**calculated)
            except NA as exc:
                out["modules"][asset]=dict(state=str(exc))
            except (ValueError,TypeError,KeyError,ArithmeticError,OSError):
                out["modules"][asset]=dict(state="NA_SOURCE_OR_SCHEMA")
            if client.blocked:
                break
        out["state"]="OBSERVATIONAL_RESULT" if any(m.get("state")=="OBSERVED_REVISION" for m in out["modules"].values()) else "NA_NO_VALID_METRIC"
    except NA as exc:
        out["state"]=str(exc)
    except (ValueError,TypeError,KeyError,ArithmeticError,OSError):
        out["state"]="NA_SOURCE_OR_SCHEMA"
    for asset in SPECS:
        out["modules"].setdefault(asset,dict(state="NA_NOT_ATTEMPTED"))
    out.update(requests=client.requests,bytes_received=client.bytes)
    return out

def collect(cut,seconds,*,transport):
    need(callable(transport),"NA_AUTHORITY")
    return _collect(cut,seconds,transport=transport)


def after_btc_ok(block):
    # Unknown/blocked previous access must not trigger another provider request.
    if (type(block) is not dict or block.get("scope")!="L5B1_FULL_OBSERVATIONAL_ONLY"
            or block.get("state")!="OBSERVATIONAL_RESULT" or block.get("authorization_operational") is not False
            or type(block.get("requests")) is not int or not 1<=block["requests"]<=3
            or type(block.get("modules")) is not dict or not block["modules"]):
        return False
    allowed={"OBSERVED_REVISION","NA_DEPENDENCIA","NA_CATALOG_LATEST","NA_CATALOG_365"}
    return all(type(m) is dict and m.get("state") in allowed for m in block["modules"].values())


def main():
    need(len(sys.argv)==4 and sys.argv[1]=="--authorized-full-observational","NA_AUTHORITY")
    cut,seconds=int(sys.argv[2]),float(sys.argv[3])
    need(AUTHORITY_S<=cut<=int(time.time())<=cut+360 and 8.5<=seconds<=12,"NA_AUTHORITY")
    # All legacy futures and BTC child are joined before the parent launches us.
    # Wait a complete provider rate window within the new module's own budget.
    start=time.monotonic()
    time.sleep(COOLDOWN_S)
    left=seconds-(time.monotonic()-start)
    need(left>=2,"NA_BUDGET")
    block=_collect(cut,left,transport=None)
    block.update(rate_cooldown_s=COOLDOWN_S)
    raw=json.dumps(block,sort_keys=True,separators=(",",":"),allow_nan=False)
    need(len(raw.encode())<=32*1024,"NA_OUTPUT_CAP")
    print(raw,flush=True)


if __name__=="__main__":
    main()
