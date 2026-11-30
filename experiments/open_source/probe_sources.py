import csv, hashlib, io, json, re, time, zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from urllib.parse import urlencode

DAY="2026-11-25"
BASE="https://data.binance.vision/data"
SYMBOLS=("BTCUSDT","ETHUSDT","PENDLEUSDT","FETUSDT")
CAP=700000
def fetch(u, limit=CAP):
    with urlopen(Request(u, headers={"User-Agent":"CryptoRadarAI/assessment"}),timeout=12) as r:
        size=r.headers.get("Content-Length")
        if size and int(size)>limit:
            raise ValueError(f"limite da amostra: {size} bytes")
        out=r.read(limit+1)
        if len(out)>limit:
            raise ValueError("limite da amostra durante leitura")
        return out
def archived(task):
    group, cadence, dataset, symbol, interval, date=task
    label="/".join((group,cadence,dataset,symbol,interval,date))
    path="/".join(x for x in (group,cadence,dataset,symbol,interval) if x)
    fname="-".join(x for x in (symbol,interval or dataset,date) if x)+".zip"
    url=f"{BASE}/{path}/{fname}"
    result={"amostra":label,"url":url}
    start=time.monotonic()
    try:
        content=fetch(url)
        ref=fetch(url+".CHECKSUM",1024).decode().split()[0]
        if hashlib.sha256(content).hexdigest()!=ref:
            raise ValueError("SHA-256 não confere")
        with zipfile.ZipFile(io.BytesIO(content)) as z:
            entry=z.infolist()[0]
            if entry.file_size>8000000:
                raise ValueError("limite CSV")
            with z.open(entry) as f:
                rows=list(csv.reader(io.TextIOWrapper(f,encoding="utf-8-sig",newline="")))
        header=rows[0] if rows and not re.fullmatch(r"[0-9]+",rows[0][0]) else None
        data=rows[1:] if header else rows
        result.update(http=200,bytes=len(content),sha256_verificado=True,linhas=len(data),colunas=len(data[0]) if data else 0,cabecalho=header)
        if dataset=="klines":
            starts=[int(row[0]) for row in data]
            end_epoch=starts[-1]
            step=3600 * (1000000 if end_epoch>=10**15 else 1000)
            delta_complete=all(0<=float(row[9])<=float(row[5]) and 0<=float(row[10])<=float(row[7]) for row in data)
            result.update(unidade_abertura="us" if end_epoch>=10**15 else "ms",fechados_1h_continuos=len(starts)==24 and all(b-a==step for a,b in zip(starts,starts[1:])),possui_total_e_agressor_validos=delta_complete)
            if group=="spot":
                start_ms=starts[0]//1000 if end_epoch>=10**15 else starts[0]
                q=urlencode({"symbol":symbol,"interval":"1h","startTime":start_ms,"limit":24})
                online=json.loads(fetch("https://data-api.binance.vision/api/v3/klines?"+q))
                archive_values=[[float(x) for x in row[1:6]+row[7:11]] for row in data]
                online_values=[[float(x) for x in row[1:6]+row[7:11]] for row in online]
                result["ohlcv_delta_conferem_api"]=archive_values==online_values
        elif dataset=="metrics":
            result["tem_open_interest"]="sum_open_interest" in (header or [])
        elif dataset=="fundingRate":
            result["tem_funding"]="last_funding_rate" in (header or [])
    except HTTPError as e:
        result.update(http=e.code)
    except (URLError, ValueError, OSError, IndexError, zipfile.BadZipFile) as e:
        result.update(erro=str(e))
    result["ms"]=round((time.monotonic()-start)*1000)
    return result

def endpoint(item):
    name,url=item
    start=time.monotonic()
    out={"nome":name,"url":url}
    try:
        data=json.loads(fetch(url))
        out.update(http=200,formato=type(data).__name__)
        if name=="coingecko":
            d=data["data"]
            out.update(cobertura=[k for k in ("btc","eth","usdt") if k in d.get("market_cap_percentage",{})],total_usd="usd" in d.get("total_market_cap",{}),timestamp_utc=datetime.fromtimestamp(d["updated_at"],timezone.utc).isoformat())
        if name=="coinpaprika":
            out.update(campos=[x for x in ["market_cap_usd","bitcoin_dominance_percentage","last_updated"] if x in data],timestamp=data.get("last_updated"))
    except HTTPError as e:
        out["http"]=e.code
    except (URLError,ValueError,OSError,KeyError) as e:
        out["erro"]=str(e)
    out["ms"]=round((time.monotonic()-start)*1000)
    return out

tasks=[("spot","daily","klines",s,"1h",DAY) for s in SYMBOLS]
tasks += [("futures/um","daily","klines",s,"1h",DAY) for s in SYMBOLS]
tasks += [("futures/um","daily","metrics",s,"",DAY) for s in SYMBOLS]
tasks += [("futures/um","monthly","fundingRate",s,"","2026-10") for s in SYMBOLS]
tasks += [("spot","daily",d,"PENDLEUSDT","",DAY) for d in ("trades","aggTrades")]
tasks += [("futures/um","daily",d,"PENDLEUSDT","",DAY) for d in ("trades","aggTrades","liquidationSnapshot")]
with ThreadPoolExecutor(max_workers=4) as pool:
    archives=list(pool.map(archived,tasks))
    endpoints=list(pool.map(endpoint,[("coinalyze","https://api.coinalyze.net/v1/future-markets"),("coingecko","https://api.coingecko.com/api/v3/global"),("coinpaprika","https://api.coinpaprika.com/v1/global")]))
result={"executado_utc":datetime.now(timezone.utc).isoformat(),"arquivos":archives,"apis":endpoints}
output = Path("relatorios/open-source-assessment/fontes.json")
output.parent.mkdir(parents=True, exist_ok=True)
output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
for row in archives+endpoints:
    print(json.dumps({k:v for k,v in row.items() if k!="url"},ensure_ascii=True))
