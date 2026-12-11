"""DEC277 derived profile V3, new independent Python -> JS corpus.

Use existing clean checkout of frozen public producer (no private policy):
python tools/trader-scheduled/dec277_derived_oracle.py --producer /path/to/producer --compare
Without --compare emits JSON for private evidence storage / V8 comparison.
No network, no market data, no production policy, no Git mutation or old suites.
"""
import argparse
from copy import deepcopy
from dataclasses import asdict, replace
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

PIN = "4372a93ba27d45e91fea53622fb92bfaa5d75eb2"
TREE = "b46b639d89acc216098475c5fac98183400f0539"
HASHES = {
    "crypto_radar/trader_analytics.py": "c05a41abd916f691cf874eaebb53341e2192d66bd5017243f6b4f2b40655f2ec",
    "crypto_radar/trader_view.py": "54039799f4bed72b8702aaf539b1d80735b72a0e9dccc430d3d7569203c332d8",
    "crypto_radar/trader_transport.py": "833d1cde5fd5483524973ddd5e4ff65c63c210d37af953b7766e9ce135fbb514",
}
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--producer", type=Path, required=True)
parser.add_argument("--compare", action="store_true")
args = parser.parse_args()
root = args.producer.resolve()
def git(*parts):
    return subprocess.check_output(["git", "-C", str(root), *parts], text=True).strip()
if git("rev-parse", "HEAD") != PIN or git("rev-parse", "HEAD^{tree}") != TREE:
    raise RuntimeError("Frozen producer commit/tree required")
if git("status", "--porcelain", "--untracked-files=all"):
    raise RuntimeError("Producer checkout must be clean")
for path, digest in HASHES.items():
    if sha256((root/path).read_bytes()).hexdigest()!=digest:
        raise RuntimeError("Producer bytes mismatch: "+path)
sys.path[:0] = [str(root), str(root/"tests")]
from crypto_radar import trader_analytics as a, trader_view as v, trader_transport as t
from crypto_radar import trader_f5 as f5, f5_runtime
from crypto_radar.strategic_context import canonical_bytes, decode
from crypto_radar.divergence import find_divergences
from crypto_radar.structure import swing_structure
from crypto_radar.price_volume import price_volume
from crypto_radar.report import dynamic_levels
from test_dec277_analytics import (CUT, build, fixture_sources, metadata, policy, patch_source,
                                   pivot_fixture, source_files, SETTINGS, SyntheticSpot, world,
                                   anchored, options, measure_pair)
PRIOR = set(a.SPECS)-a.WITHHELD_ORIGINS
assert len(v.BASELINE_PATHS)==542 and len(PRIOR)==214 and len(a.DERIVED_SPECS)==271
assert len(a.WITHHELD_ORIGINS)==279

def grants(keys=(), version=3, expires=()):
    # All evidence and validity invented, no access to private Data policy.
    return policy(*sorted(PRIOR|set(keys)), version=version, edit=lambda rows: [
        row.update(until_s=CUT+9) for row in rows if (row["source"],*row["path"]) in expires])

def augment(source):
    def edit(doc):
        for m in a.MARKETS:
            for p in a.REPORT_PERIODS:
                bars,pivots,indicators=pivot_fixture(p)
                row=doc["mercados"][m]["periodos"][p]
                row["divergencias"]={k:find_divergences(bars,pivots,indicators,m,p,k,20,a.PIVOT_WINGS)
                                      for k in ("rsi14","macd")}
                structure=row.setdefault("estrutura",{})
                structure["estrutura_pivos"]=swing_structure(bars,pivots,[2.]*len(bars),m,p)
                if m==a.BITSTAMP and p=="1h":
                    structure["niveis_dinamicos"]=dynamic_levels(pivots,bars[-1],2.,20)
                sweep=[*bars[:-1],replace(bars[-1],low=91.,high=107.,open=105.,close=105.)]
                row["preco_volume"]=price_volume(sweep,pivots,2.,2.5)
    return patch_source(source,v.FULL,edit)

def export_case(name,files,auth,raw,labels,alter=None,f5_context=None):
    files=dict(files)
    if alter:
        idx=decode(files[v.INDEX])
        alter(idx)
        files[v.INDEX]=canonical_bytes(idx)
    d=metadata(auth)
    receipt=t.make_receipt(auth,files[v.INDEX],files[v.OVERVIEW],d.workflow,d.run,d.artifacts,d.now)
    all_artifacts=list(d.artifacts)
    request=None
    extra_anchor={}
    if f5_context is not None:
        source,authority,f5_raw,original=f5_context
        git_raw=canonical_bytes(dict(version=1,scope=authority.scope,purpose=f5.PURPOSE,grants=[
            dict(identity=row["identity"],from_s=row["from_s"],until_s=row["until_s"],evidence="7"*64,
                 rights={key:key!="reuse" for key in f5.RIGHTS}) for row in decode(f5_raw)["grants"]]))
        anchor=f5.Anchor(authority,v.digest(git_raw),measure_pair(source[v.MANIFEST]),measure_pair(source[v.FULL]))
        artifact=dict(d.artifacts[0],name=f5.ARTIFACT,id=89,created_at=v.utc_text(CUT+12),
                      expires_at=v.utc_text(CUT+12+v.DAY))
        measured=f5.artifact_metadata(artifact,auth,d.workflow,d.run,d.now,completed=False)
        doc=decode(receipt)
        extras,info=f5.projection(original,anchor=anchor,identity=auth,f5_policy=f5_raw,git_policy=git_raw,
                                 artifact=measured,view_until=doc["valid_until"],now=d.now,fixture=True)
        files.update(extras)
        receipt=canonical_bytes(dict(doc,version=2,fase5=info))
        f5_labels=("BINANCE:ETHUSDT/4h","quality")
        request=f5.ReadRequest(anchor,f5_raw,git_raw,artifact,f5_labels)
        all_artifacts.append(artifact)
        extra_anchor=dict(engineTree=authority.tree,workflowHash=authority.workflow_sha256,
                          launcherHash=authority.launcher_sha256,f5=dict(authority=asdict(authority),
                          gitPolicyHash=v.digest(git_raw),policyRaw=f5_raw.decode(),gitPolicyRaw=git_raw.decode(),
                          legacy={v.MANIFEST:v.measure(source[v.MANIFEST]),v.FULL:v.measure(source[v.FULL])}))
    files[t.RECEIPT]=receipt
    commit,tree="3"*40,"5"*40
    entries=[dict(path=k,type="blob",mode="100644",sha=t.git_oid(b),size=len(b)) for k,b in files.items()]
    dirs={p.as_posix() for k in files for p in Path(k).parents if p!=Path(".")}
    entries.extend(dict(path=p,type="tree",mode="040000",sha="4"*40) for p in sorted(dirs))
    inv=t.GitInventory(commit,tree,False,tuple(t.GitEntry(e["path"],e["mode"],e["type"],e["sha"],e.get("size")) for e in entries))
    sel=t.GitCommit(v.REPO,t.REF,commit,True,tree)
    reads=[]
    def read(oid,path):
        reads.append(path)
        return t.GitBlob(oid,path,t.git_oid(files[path]),files[path])
    expected=t.read_committed(sel,read,identity=auth,policy_bytes=raw,workflow=d.workflow,run=d.done,
                              artifacts=d.artifacts,now=d.now,labels=labels,fixture=True,inventory=inv,f5=request)
    idx=decode(files[v.INDEX])
    limited={l:"NA_LIMITE" for l in labels if idx["sections"][l].get("limited")}
    expected_f5=expected.pop("fase5",None)
    if request is not None:
        assert expected_f5["state"]=="DISPONIVEL", "F5 integration must be positive"
    return dict(name=name,anchor=dict(dict(identity=asdict(auth),manifest=idx["legacy_manifest"],
        policyRaw=raw.decode(),engineTree="5"*40,workflowHash="7"*64,launcherHash="8"*64,
        provenance="INDEPENDENT_PIN",latestRunId=auth.run_id),**extra_anchor),
        meta=dict(repo=d.done["repository"],ref=dict(ref=t.REF,object=dict(type="commit",sha=commit)),
        commit=dict(sha=commit,commit=dict(tree=dict(sha=tree))),tree=dict(sha=tree,truncated=False,tree=entries),
        workflow=d.workflow,run=d.done,list=dict(total_count=len(all_artifacts),artifacts=all_artifacts),
        details={str(row["id"]):row for row in all_artifacts}),
        files={k:b.decode() for k,b in files.items()},now=d.now,labels=labels,expected=expected,
        pythonReads=reads,limited=limited,expectedF5=expected_f5,f5Labels=list(request.labels) if request else [])

def rule_vectors():
    """Independent invented inputs, expected acceptance from frozen Python reader."""
    vectors=[]
    for key in sorted(a.DERIVED_SPECS):
        m,p,k=key[2],key[4],key[-1]
        at=lambda n:a.utc_text(a.period_boundary(CUT,p,n))
        stamp=lambda n:a.period_boundary(CUT,p,n)
        def pivot(kind,start=-8,forming=False):
            return dict(inicio_utc=at(start),tipo=kind,confirmado_em_utc=None if forming else at(start+3))
        def add(name,value):
            result=a.select_derived(key,value,CUT,reader=True)
            vectors.append(dict(name=name,path=key,cut=CUT,raw=canonical_bytes(dict(value=value)).decode(),
                                accepted=result is not a.ABSENT))
        positives=[]
        if k.startswith("divergencias_"):
            ind=k.split("_",1)[1]
            for state in ("CONFIRMADO","EM FORMAÇÃO","INVALIDADO","NÃO ATINGIDO","DADOS INSUFICIENTES"):
                if state in ("NÃO ATINGIDO","DADOS INSUFICIENTES"):
                    positives.append(dict(estado=state,pares_avaliados=1 if state=="NÃO ATINGIDO" else 0,eventos=[]))
                    continue
                b=-1 if state=="EM FORMAÇÃO" else -5
                first=b-5
                ev=dict(id=f"{m}/{p}/{ind}/altista_classica/{stamp(first)}/{stamp(b)}",periodo=p,indicador=ind,
                        tipo="altista_classica",estado=state,pivos=[pivot("fundo",first),pivot("fundo",b,state=="EM FORMAÇÃO")],
                        distancia_barras=5,distancia_segundos=stamp(b)-stamp(first),invalidado_em_utc=at(0) if state=="INVALIDADO" else None)
                positives.append(dict(estado=state,pares_avaliados=2,eventos=[ev]))
        elif k=="rompimentos":
            for trend in ("altista","baixista","lateralizada"):
                for state,kind in (("EM FORMAÇÃO",None),("CONFIRMADO","RETESTE"),("INVALIDADO","FALSA RUPTURA"),("SEM CONFIRMAÇÃO NA JANELA",None)):
                    follow=dict(estado=state,janela_candles=12,toque_em_utc=at(-1) if kind=="RETESTE" else None,
                                resolvido_em_utc=None if state=="EM FORMAÇÃO" else at(0))
                    if kind: follow["tipo"]=kind
                    positives.append([dict(id=f"{m}/{p}/estrutura/topo/{stamp(-8)}/{stamp(-3)}",
                        tipo="BOS" if trend=="altista" else "CHoCH" if trend=="baixista" else "ROMPIMENTO",
                        direcao="altista",tendencia_anterior=trend,ocorrido_em_utc=at(-3),confirmado_em_utc=at(-2),
                        pivo=pivot("topo"),acompanhamento=follow)])
        elif k=="preco_volume":
            coverage="DADOS INSUFICIENTES" if m==a.BITSTAMP else "CONFIRMADO"
            positives=[dict(estado="DADOS INSUFICIENTES",eventos=[]),
                       dict(estado="SEM PADRÃO",eventos=[],cobertura_agressao=coverage),
                       dict(estado="HIPÓTESE",cobertura_agressao=coverage,eventos=[dict(tipo="SPRING",direcao="altista",
                       estado="HIPÓTESE",ocorrido_em_utc=at(-1),observado_em_utc=at(0),pivo_referencia=pivot("fundo"))])]
        elif k=="niveis_dinamicos":
            positives=[dict(topo=pivot("topo"),fundo=pivot("fundo"),disponiveis_em_utc=at(-1))]
        else:
            positives=[pivot("fundo" if k=="suporte" else "topo")]
        for i,value in enumerate(positives):
            add(f"sample-{i}",value)
            bad=deepcopy(value)
            if isinstance(bad,list): bad[0]["limiar"]=10
            else: bad["preco"]=10
            add(f"forbidden-{i}",bad)
        sample=deepcopy(positives[0])
        if k.startswith("divergencias_"):
            sample["eventos"][0]["pivos"][1]["preco"]=1
            add("nested-price",sample)
            sample=deepcopy(positives[0]);sample["eventos"][0]["id"]+="x";add("bad-id",sample)
            sample=deepcopy(positives[0]);sample["eventos"].append(sample["eventos"][0]);add("duplicate",sample)
        elif k=="rompimentos":
            sample[0]["acompanhamento"]["margem"]=0;add("nested-margin",sample)
            sample=deepcopy(positives[0]);sample[0]["pivo"]["confirmado_em_utc"]=at(-4);add("late-pivot",sample)
        elif k=="preco_volume":
            sample=deepcopy(positives[-1]);sample["eventos"][0]["pivo_referencia"]["preco"]=1;add("nested-price",sample)
        else:
            sample=deepcopy(positives[0]);(sample["topo"] if k=="niveis_dinamicos" else sample)["confirmado_em_utc"]=None;add("unconfirmed",sample)
    return vectors

def bundle():
    cases=[]
    with TemporaryDirectory() as tmp:
        source,_=fixture_sources(Path(tmp))
        source=augment(source)
        raw2=grants(version=2)
        old,old_auth=build(source,raw2)
        old_index=decode(old[v.INDEX])
        old_labels=[l for l,r in old_index["sections"].items() if r["state"]=="DISPONIVEL"]
        raw3=grants(a.DERIVED_SPECS)
        files,auth=build(source,raw3)
        idx=decode(files[v.INDEX])
        derived_labels=[l for l in idx["sections"] if l.startswith("derived/")]
        labels=old_labels+derived_labels
        cases.append(export_case("v3-all-derived",files,auth,raw3,labels))
        cases.append(export_case("v2-compatibility",old,old_auth,raw2,old_labels))
        assert all(cases[0]["expected"][l]==cases[1]["expected"][l] for l in old_labels)
        target=(v.FULL,"mercados","BINANCE:ETHUSDT","periodos","1h",a.SIGNALS,"divergencias_rsi14")
        other=(*target[:-1],"preco_volume")
        label="derived/BINANCE:ETHUSDT/1h"
        raw=grants((target,other),expires=(target,))
        sub,identity=build(source,raw)
        cases.append(export_case("mixed-expiry",sub,identity,raw,[label,"report/cobertura"]))
        raw=grants((target,),expires=(target,))
        sub,identity=build(source,raw)
        cases.append(export_case("all-expired",sub,identity,raw,[label]))
        def shorten(index): index["sections"][label]["valid_until"]-=1
        cases.append(export_case("shortened-deadline",sub,identity,raw,[label],shorten))
        with patch.object(v,"ANALYTIC_FRAGMENTS",sum(len(r.get("parts",[])) for r in old_index["sections"].values())):
            pressure,identity=build(source,raw3)
        cases.append(export_case("priority-pressure",pressure,identity,raw3,labels))
        assert all(cases[-1]["expected"][l]==cases[1]["expected"][l] for l in old_labels)
    # F5 new integration only; use genuine frozen synthetic producer, not V2 suite.
    with TemporaryDirectory() as tmp,world() as calls:
        directory=Path(tmp)/"report"
        def without_text(rows):
            for row in rows: row["rights"]["textual"]=False
        authority,f5_raw=anchored(keys=f5.TECHNICAL,edit=without_text)
        generated=f5_runtime.collect_f5_runtime(directory,CUT,SETTINGS,SyntheticSpot(),requested=True,
            authority=authority,policy_bytes=f5_raw,clock=lambda:CUT+10,p04_scopes=("binance_analytics",),
            **options(authority,portfolio=calls["portfolio"]))
        source=source_files(directory)
        original={name:(generated.supplement.directory/name).read_bytes() for name in f5.delivery.FILES}
        files,auth=build(source,raw3)
        available=[l for l,r in decode(files[v.INDEX])["sections"].items() if l.startswith("derived/") and r["state"]=="DISPONIVEL"]
        assert available, "V3/F5 must exercise at least one actual derived section"
        cases.append(export_case("v3-f5",files,auth,raw3,[*available[:4],"report/cobertura"],
                                 f5_context=(source,authority,f5_raw,original)))
    return dict(version=1,producer=PIN,cases=cases,vectors=rule_vectors())

result=bundle()
if args.compare:
    here=Path(__file__).resolve().parent
    runner="""const vm=require('node:vm'),fs=require('node:fs'),path=require('node:path');
const root=process.argv[1],data=JSON.parse(fs.readFileSync(0,'utf8'));
const ctx=vm.createContext({bundle:data},{codeGeneration:{strings:false,wasm:false}});
const code=['verifier.js','tests.js'].map(p=>fs.readFileSync(path.join(root,p),'utf8')).join('\\n');
Promise.resolve(vm.runInContext(code+'\\nrunDEC277DerivedOracle(createVerifier,bundle)',ctx,{timeout:60000}))
.then(x=>process.stdout.write(JSON.stringify(x)),e=>{console.error(e);process.exitCode=1});"""
    done=subprocess.run(["node","-e",runner,str(here)],input=json.dumps(result,ensure_ascii=False),
                        text=True,encoding="utf-8",capture_output=True,timeout=120)
    if done.returncode: raise RuntimeError(done.stderr)
    print(done.stdout)
else:
    print(json.dumps(result,ensure_ascii=False,separators=(",",":")))
