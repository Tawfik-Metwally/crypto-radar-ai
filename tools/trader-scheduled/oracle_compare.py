"""Offline focal parity against the pinned Python reference and producer.

No network, market data, secrets, or writes. From checkout root:
python tools/trader-scheduled/oracle_compare.py
Needs Node only for offline fixture generation (not consumer runtime).
"""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
from crypto_radar import trader_transport as transport, trader_view as view, trader_f5 as f5
from crypto_radar.f5_runtime_policy import RunAuthority
from crypto_radar.strategic_context import canonical_bytes

here = Path(__file__).resolve().parent
source = "\n".join((here / name).read_text(encoding="utf-8")
                   for name in ("verifier.js", "connector.js", "tests.js"))
runner = """
const vm = require("node:vm"), fs = require("node:fs");
const context = vm.createContext(Object.create(null), {codeGeneration:{strings:false,wasm:false}});
const script = fs.readFileSync(0, "utf8");
Promise.resolve(vm.runInContext(script, context, {timeout:30000}))
  .then(value=>process.stdout.write(JSON.stringify(value)), error=>{console.error(error);process.exitCode=1});
"""


def execute_js(expression):
    done = subprocess.run(["node", "-e", runner], input=source+"\n"+expression,
                          text=True, encoding="utf-8", capture_output=True, timeout=60)
    if done.returncode:
        raise RuntimeError(done.stderr.strip())
    return json.loads(done.stdout)


groups = ["FULL/AUTO selective", "V2 F5 positive and extension-only failure",
          "FULL and PULSE F5 Q1, selective and extra-path isolation",
          "Global F5 expiry during final reconciliation"]
bundle = execute_js("runTests(createVerifier, createConnectorConsumer, true, "+json.dumps(groups)+")")
assert all(row.get("pass", True) for row in bundle["results"]), bundle["results"]
assert {row["name"] for row in bundle["results"] if "name" in row} == set(groups)
print("PASS global F5 expiry during reconciliation (partial and NA, before and at deadline)")
for fixture in bundle["fixtures"]:
    a, meta, files = (fixture[k] for k in ("anchor", "meta", "files"))
    identity = view.SourceAuthority(**a["identity"])
    commit = meta["commit"]["sha"]
    tree = meta["tree"]
    selection = transport.GitCommit(identity.repo, meta["ref"]["ref"], commit, True, tree["sha"])
    inventory = transport.GitInventory(commit, tree["sha"], tree["truncated"], tuple(
        transport.GitEntry(row["path"], row["mode"], row["type"], row["sha"], row.get("size"))
        for row in tree["tree"]))
    entries = {row["path"]: row for row in tree["tree"] if row["type"] == "blob"}
    reads = []
    def read_blob(oid, path):
        assert oid == commit
        reads.append(path)
        return transport.GitBlob(oid, path, entries[path]["sha"], files[path].encode("utf-8"))
    request = None
    if "f5" in a:
        fa = a["f5"]
        principal = "radar.json" if identity.mode == "FULL" else "pulso_privado.json"
        def measurement(name):
            row = fa["legacy"][name]
            return row["sha256"], row["bytes"]
        anchor = f5.Anchor(RunAuthority(**fa["authority"]), fa["gitPolicyHash"],
                           measurement("manifesto_incremental.json"), measurement(principal))
        artifact = next(x for x in meta["list"]["artifacts"] if x["name"] == "fase5-privado")
        request = f5.ReadRequest(anchor, fa["policyRaw"].encode("utf-8"),
                                 fa["gitPolicyRaw"].encode("utf-8"), artifact, tuple(fixture["f5Labels"]))
    result = transport.read_committed(selection, read_blob, identity=identity,
        policy_bytes=a["policyRaw"].encode("utf-8"), workflow=meta["workflow"], run=meta["run"],
        artifacts=[row for row in meta["list"]["artifacts"] if row["name"] != "fase5-privado"],
        now=fixture["now"], labels=fixture["labels"], fixture=True, f5=request, inventory=inventory)
    expected = dict(fixture["expected"])
    if request is not None:
        expected["fase5"] = fixture["expectedF5"]
    assert result == expected, fixture["name"]
    # Python does not open overview itself; JS intentionally verifies it too.
    assert set(reads) == set(fixture["reads"]) - {"overview.json"}, (fixture["name"], reads)
    print("PASS", fixture["name"], len(set(reads)), "selected Python blob reads")
print(len(bundle["fixtures"]), "full-reference focal fixtures matched")


def check_python_producer():
    from dataclasses import asdict, replace
    import test_trader_f5 as producer
    scope = producer.TraderF5Tests
    scope.setUpClass()
    try:
        with TemporaryDirectory() as tmp:
            case = producer.build_case(Path(tmp))
        d = case.d
        original = producer.view_fixture.TraderView.fixtures["FULL"]
        base_policy = canonical_bytes(dict(version=1,scope="SINTETICO_TESTE",purpose="TRADER_PESSOAL_NAO_COMERCIAL",
            grants=[dict(source=view.FULL,path=["mercados","BITSTAMP:BTCUSD","periodos","4h","rsi14"],
                from_s=d.identity.cut-1,until_s=d.identity.cut+3600,evidence="1"*64,
                rights={key:key!="reuse" for key in view.RIGHTS})]))
        a = replace(d.identity,policy_sha256=view.digest(base_policy))
        base_files = view.build_trader_view(original,identity=a,policy_bytes=base_policy,now=d.now,
                                           settings=producer.SETTINGS)
        receipt = json.loads(transport.make_receipt(a,base_files[view.INDEX],base_files[view.OVERVIEW],
                                                   d.workflow,d.run,d.artifacts,d.now))
        # Project again with the narrower base view's verified deadline.
        extra, details = producer.project(case,identity=a,view_until=receipt["valid_until"])
        receipt.update(version=2,fase5=details)
        files = {**base_files,**extra,transport.RECEIPT:canonical_bytes(receipt)}
        tree = case.anchor.authority.tree
        commit = "8"*40
        entries = [{"path":path,"type":"blob","mode":"100644","sha":transport.git_oid(raw),"size":len(raw)}
                   for path,raw in files.items()]
        entries.extend({"path":path,"type":"tree","mode":"040000","sha":tree}
                       for path in ("parts","f5","f5/series"))
        principal = f5.delivery.principal_name(a.mode)[0]
        def measurement(pair):
            return dict(zip(("sha256","bytes"),pair))
        art = [*d.artifacts,case.artifact]
        done = d.done
        labels = ["market/BITSTAMP:BTCUSD/4h","report/comparacao"]
        f5_labels = [producer.KEY,"quality"]
        inventory = transport.GitInventory(commit,tree,False,tuple(
            transport.GitEntry(x["path"],x["mode"],x["type"],x["sha"],x.get("size")) for x in entries))
        reads = []
        def read_blob(oid,path):
            reads.append(path)
            return transport.GitBlob(oid,path,transport.git_oid(files[path]),files[path])
        expected = transport.read_committed(transport.GitCommit(a.repo,transport.REF,commit,True,tree),
            read_blob,identity=a,policy_bytes=base_policy,workflow=d.workflow,run=done,artifacts=d.artifacts,now=d.now,
            labels=labels,fixture=True,inventory=inventory,
            f5=f5.ReadRequest(case.anchor,case.f5_raw,case.git,case.artifact,tuple(f5_labels)))
        request = dict(anchor=dict(identity=asdict(a),manifest=measurement(case.anchor.legacy_manifest),
            policyRaw=base_policy.decode(),provenance="INDEPENDENT_PIN",latestRunId=a.run_id,
            engineTree=tree,workflowHash=case.anchor.authority.workflow_sha256,
            launcherHash=case.anchor.authority.launcher_sha256,
            f5=dict(authority=asdict(case.anchor.authority),policyRaw=case.f5_raw.decode(),
                gitPolicyRaw=case.git.decode(),gitPolicyHash=case.anchor.git_policy_sha256,
                legacy={view.MANIFEST:measurement(case.anchor.legacy_manifest),
                        principal:measurement(case.anchor.legacy_principal)})),
            meta=dict(repo=done["repository"],ref=dict(ref=transport.REF,object=dict(sha=commit,type="commit")),
                commit=dict(sha=commit,commit=dict(tree=dict(sha=tree))),tree=dict(sha=tree,truncated=False,tree=entries),
                workflow=d.workflow,run=done,list=dict(total_count=len(art),artifacts=art),
                details={x["id"]:x for x in art}), now=d.now,labels=labels,
            f5Labels=f5_labels,fixture=True,seenRuns=[])
        result = execute_js("""(function(input, files){
          const v=createVerifier();
          return v.verify({...input,readBlob:(commit,path)=>({commit,path,raw:files[path],oid:v.oid(files[path])})});
        })("""+json.dumps(request)+","+json.dumps({k:v.decode() for k,v in files.items()})+")")
        assert result["sections"] == {k:v for k,v in expected.items() if k!="fase5"}
        assert result["fase5"] == expected["fase5"] and result["fase5"]["state"] == "DISPONIVEL"
        assert set(result["reads"]) - {view.OVERVIEW} == set(reads)
        print("PASS Python-producer V2 FULL, authenticated measurements and selective Python/JS outputs")
    finally:
        scope.doClassCleanups()


check_python_producer()
