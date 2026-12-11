"""DEC277 Python -> JS corpus, entirely invented source observations.

Run from the JS candidate with an EXISTING clean checkout of the pinned
Python producer:
    python tools/trader-scheduled/dec277_oracle.py --producer /path/to/producer
This emits JSON to stdout. Optional --compare uses existing Node as an offline
test host only; no Node/Python dependency in the consumer. No Git/network
mutation, no market I/O, no real ZIP/portfolio/policy, no test suite rerun.
"""
import argparse
from dataclasses import asdict
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

PIN = "edaafbe46c4d305d3b426df728a20cf3e1e457f8"
TREE = "6e85fe365938cfa3d9765056a387665c268e9cbe"
HASHES = {
    "crypto_radar/trader_analytics.py": "30b991ea80dcb0a2eee49030c56d8161f669ed62e0f760cdf375478411ec8ced",
    "crypto_radar/trader_view.py": "faf905e0094a33cab6d1ea80bf0966fd1b7cd21f2025615d57f2a47d9f1eee57",
    "crypto_radar/trader_transport.py": "bb83930ab832c8cb761fa3b782836286b5b9efbf31f1d7e431edf2d8fd2995d5",
}
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--producer", type=Path, required=True)
parser.add_argument("--compare", action="store_true")
args = parser.parse_args()
root = args.producer.resolve()
def git(*parts):
    return subprocess.check_output(["git", "-C", str(root), *parts], text=True).strip()
if git("rev-parse", "HEAD") != PIN or git("rev-parse", "HEAD^{tree}") != TREE:
    raise RuntimeError("Producer checkout must be the exact frozen commit")
if git("status", "--porcelain", "--untracked-files=all"):
    raise RuntimeError("Producer checkout must be clean")
for path, digest in HASHES.items():
    if sha256((root / path).read_bytes()).hexdigest() != digest:
        raise RuntimeError("Producer bytes mismatch: " + path)
sys.path[:0] = [str(root), str(root / "tests")]
from crypto_radar import trader_analytics as a, trader_view as v, trader_transport as t
from crypto_radar.strategic_context import canonical_bytes, decode
from test_dec277_analytics import (CUT, SECTION, KEY, build, fixture_sources, metadata,
                                   policy, patch_source, divergence_fixture, pivot_fixture)
from crypto_radar.structure import swing_structure
from crypto_radar.price_volume import price_volume

# Synthetic subset exercises the same structural families and counts, not a
# license or a copy of the private matrix. All rights below are invented.
def eligible(path):
    return not (any(k in path for k in ("divergencias", "estrutura_pivos",
                    "preco_volume", "niveis_dinamicos")) or
                path[-1] in ("liquidacoes_15m", "oi_historico_15m"))

def sidecars(source):
    at = lambda period, offset=0: a.utc_text(a.period_boundary(CUT, period, offset))
    def co(doc):
        doc.update(fonte="Coinalyze", referencia_utc=a.utc_text(CUT))
        for asset in a.ASSETS:
            doc.setdefault("ativos", {})[asset] = {
                "escopo": "AMOSTRA DE PERPÉTUOS",
                "funding_historico_ponderado_diario": [{
                    "fim_exclusivo_utc": at("1d"), "valor_pct_8h_estimado": .25,
                    "exchanges": ["binance", "okx"], "oi_elegivel_usd": 1000.,
                    "participacao_no_oi_observado_pct": 75.,
                    "escopo": "AMOSTRA DE PERPÉTUOS",
                    "representatividade": "MAIORIA DO OI OBSERVADO"}],
                "variacoes_oi": {f"{h}h": {"exchanges": ["binance", "okx"],
                    "fim_exclusivo_utc": at("15m"), "variacao_pct": 1.5}
                    for h in (1, 4, 24, 168)},
                **{f"cvd_futures_{h}h": {"delta_base": 2.5,
                    "ancora_utc": at("15m", -4*h), "fim_exclusivo_utc": at("15m"),
                    "exchanges": ["binance", "okx"]} for h in (1, 4)},
                "liquidacoes_15m": [{"fim_exclusivo_utc": at("15m", -i),
                    "exchanges": ["binance", "okx"], "longs_usd": 25., "shorts_usd": 10.}
                    for i in reversed(range(96))],
                "oi_historico_15m": [{"fim_exclusivo_utc": at("15m", -i),
                    "exchanges": ["binance", "okx"], "oi_usd": 1000.}
                    for i in reversed(range(96))],
            }
    def kr(doc):
        doc.update(rede="Kraken Futures", referencia_utc=a.utc_text(CUT))
        for asset in a.ASSETS:
            symbol = a.SYMBOLS[asset]
            market = "KRAKEN-FUTURES:" + symbol
            windows = {}
            for label, (period, count) in a.WINDOWS.items():
                if label == "24h":
                    period, count = "5m", 288
                windows[label] = dict(estado="CONFIRMADO", ancora_utc=at(period,-count),
                    fim_utc=at(period), cvd_base=2.5, delta_normalizado=.25,
                    esperados=count, observados=count, cvd_cotacao=None)
            doc.setdefault("mercados", {})[symbol] = dict(
                mercado=market, produto="perpetuo_linear_usd", ativo_base=asset,
                unidade_cotacao="USD", fluxo_cvd=dict(mercado=market,
                    produto="perpetuo_linear_usd", unidade_base=asset,
                    unidade_cotacao="USD", janelas=windows),
                open_interest={"variacoes": {name:dict(estado="CONFIRMADO",
                    inicio_utc=at("15m",-count), fim_utc=at("15m"),
                    base_pct=2.5, cotacao_pct=None) for name,count in
                    (("15m",1),("1h",4),("4h",16),("24h",96),("7d",672))}},
                liquidacoes={"janelas": {name:dict(estado="CONFIRMADO",
                    ancora_utc=at("5m",-count), fim_utc=at("5m"), esperados=count,
                    observados=count, volume_base=3.5, longs_base=2.5,
                    shorts_base=1., estado_lado="CONFIRMADO") for name,count in
                    (("15m",3),("1h",12),("4h",48),("24h",288))}})
    def events(doc):
        for period in ("1h", "1M"):
            row=doc["mercados"]["BINANCE:ETHUSDT"]["periodos"][period]
            row.setdefault("divergencias",{})["rsi14"]=divergence_fixture(period)
            bars,pivots,_=pivot_fixture(period)
            row.setdefault("estrutura",{})["estrutura_pivos"]=swing_structure(
                bars,pivots,[2.]*len(bars),"BINANCE:ETHUSDT",period)
            row["preco_volume"]=price_volume(bars,pivots,2.,1.)
    source=patch_source(source,"coinalyze.json",co)
    source=patch_source(source,"kraken.json",kr)
    return patch_source(source,v.FULL,events)

def export_case(name, files, auth, raw, labels, alter=None):
    files=dict(files)
    if alter:
        idx=decode(files[v.INDEX])
        alter(idx)
        files[v.INDEX]=canonical_bytes(idx)
    d=metadata(auth)
    files[t.RECEIPT]=t.make_receipt(auth,files[v.INDEX],files[v.OVERVIEW],
                                    d.workflow,d.run,d.artifacts,d.now)
    commit,tree="3"*40,"5"*40
    entries=[dict(path=k,type="blob",mode="100644",sha=t.git_oid(b),size=len(b))
             for k,b in files.items()]
    dirs={p.as_posix() for k in files for p in Path(k).parents if p!=Path(".")}
    entries.extend(dict(path=p,type="tree",mode="040000",sha="4"*40) for p in sorted(dirs))
    inv=t.GitInventory(commit,tree,False,tuple(t.GitEntry(e["path"],e["mode"],e["type"],
                    e["sha"],e.get("size")) for e in entries))
    sel=t.GitCommit(v.REPO,t.REF,commit,True,tree)
    reads=[]
    def read(oid,path):
        reads.append(path)
        return t.GitBlob(oid,path,t.git_oid(files[path]),files[path])
    expected=t.read_committed(sel,read,identity=auth,policy_bytes=raw,
        workflow=d.workflow,run=d.done,artifacts=d.artifacts,now=d.now,
        labels=labels,fixture=True,inventory=inv)
    idx=decode(files[v.INDEX])
    limited={l:"NA_LIMITE" for l in labels if idx["sections"][l].get("limited")}
    return dict(name=name,anchor=dict(identity=asdict(auth),
        manifest=idx["legacy_manifest"],policyRaw=raw.decode("utf-8"),
        engineTree="5"*40,workflowHash="7"*64,launcherHash="8"*64,
        provenance="INDEPENDENT_PIN",latestRunId=auth.run_id),
        meta=dict(repo=d.done["repository"],ref=dict(ref="refs/heads/"+t.REF,
            object=dict(type="commit",sha=commit)),commit=dict(sha=commit,commit=dict(tree=dict(sha=tree))),
            tree=dict(sha=tree,truncated=False,tree=entries),workflow=d.workflow,
            run=d.done,list=dict(total_count=len(d.artifacts),artifacts=d.artifacts),
            details={str(row["id"]):row for row in d.artifacts}),
        files={k:b.decode("utf-8") for k,b in files.items()},now=d.now,labels=labels,
        expected=expected,pythonReads=reads,limited=limited)

def build_bundle():
    with TemporaryDirectory() as tmp:
        source,_=fixture_sources(Path(tmp))
        source=sidecars(source)
        subset=[p for p in a.SPECS if eligible(p)]
        assert len(v.BASELINE_PATHS)==542 and len(a.SPECS)==493 and len(subset)==214
        cases=[]
        labels=[f"market/BINANCE:{asset}USDT/{family}" for asset in a.ASSETS
                for family in ("1h","4h","1d","fluxo_cvd","forca_relativa")]
        labels += [f"{venue}/{asset}" for asset in a.ASSETS for venue in ("coinalyze","kraken")]
        labels += ["report/cobertura","report/cobertura_modulos","report/ranking_altcoins",
                   "report/analitica_p04_entrega","portfolio/patrimonio_usd","history/technical"]
        for name,keys in (("eligible-756",subset),("invented-1035",list(a.SPECS))):
            raw=policy(*keys)
            files,auth=build(source,raw)
            cases.append(export_case(name,files,auth,raw,labels+[f"market/BINANCE:ETHUSDT/1M"]))
        def expire(rows):
            next(r for r in rows if tuple(r["path"])==KEY[1:])["until_s"]=CUT+6
        raw=policy(KEY,edit=expire)
        files,auth=build(source,raw)
        cases.append(export_case("mixed-expiry",files,auth,raw,[SECTION,"report/cobertura"]))
        def shorten(idx):
            idx["sections"][SECTION]["valid_until"]-=1
        cases.append(export_case("rehashed-shorter-deadline",files,auth,raw,[SECTION,"report/cobertura"],shorten))
        raw=policy(*subset)
        legacy,_=build(source,policy(version=1))
        with patch.object(v,"ANALYTIC_BYTES",sum(map(len,legacy.values()))):
            files,auth=build(source,raw)
        cases.append(export_case("baseline-pressure",files,auth,raw,labels))
    return dict(version=1,producer=PIN,cases=cases)

bundle=build_bundle()
if args.compare:
    here=Path(__file__).resolve().parent
    # Input remains data, not concatenated into the source program.
    runner="""const vm=require('node:vm'),fs=require('node:fs'),path=require('node:path');
const root=process.argv[1],data=JSON.parse(fs.readFileSync(0,'utf8'));
const ctx=vm.createContext({bundle:data},{codeGeneration:{strings:false,wasm:false}});
const code=['verifier.js','tests.js'].map(p=>fs.readFileSync(path.join(root,p),'utf8')).join('\\n');
Promise.resolve(vm.runInContext(code+'\\nrunDEC277Oracle(createVerifier,bundle)',ctx,{timeout:60000}))
.then(x=>process.stdout.write(JSON.stringify(x)),e=>{console.error(e);process.exitCode=1});"""
    done=subprocess.run(["node","-e",runner,str(here)],input=json.dumps(bundle,ensure_ascii=False),
                        text=True,encoding="utf-8",capture_output=True,timeout=120)
    if done.returncode:
        raise RuntimeError(done.stderr)
    print(done.stdout)
else:
    print(json.dumps(bundle,ensure_ascii=False,separators=(",",":")))
