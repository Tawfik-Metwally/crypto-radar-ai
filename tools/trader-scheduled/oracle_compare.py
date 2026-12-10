"""Offline focal parity against the installed/pinned Python reference.

No network, market data, secrets, or writes. From checkout root:
python tools/trader-scheduled/oracle_compare.py
Needs Node only for offline fixture generation (not consumer runtime).
"""
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from crypto_radar import trader_transport as transport, trader_view as view, trader_f5 as f5
from crypto_radar.f5_runtime_policy import RunAuthority

here = Path(__file__).resolve().parent
source = "\n".join((here / name).read_text(encoding="utf-8")
                   for name in ("verifier.js", "connector.js", "tests.js"))
source += "\nrunTests(createVerifier, createConnectorConsumer, true).then(x=>process.stdout.write(JSON.stringify(x)),e=>{console.error(e);process.exitCode=1});"
done = subprocess.run(["node", "-"], input=source, text=True, encoding="utf-8",
                      capture_output=True, check=True, timeout=60)
bundle = json.loads(done.stdout)
assert all(row.get("pass", True) for row in bundle["results"])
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
