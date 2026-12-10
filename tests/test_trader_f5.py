"""Same-run projection and selective read of the optional F5 extension."""
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

from crypto_radar import f5_runtime, trader_f5 as f5, trader_transport as t, trader_view as view
from crypto_radar import f5_runtime_delivery as side
from crypto_radar.strategic_context import canonical_bytes, decode
from test_incremental_core import SETTINGS, SyntheticSpot
import test_f5_runtime as runtime_fixture
import test_incremental_delivery as legacy
import test_trader_transport as transport_fixture
import test_trader_view as view_fixture

KEY = "BINANCE:BTCUSDT/4h"


def build_case(root, label="FULL"):
    d = transport_fixture.case(label=label)
    a = d.identity
    directory = root/"relatorios"
    if label=="AUTO_FULL":
        directory.mkdir()
        (directory/view.SQLITE).write_bytes(view_fixture.TraderView.fixtures["FULL"][view.SQLITE])
    def restrict(items):
        for item in items:
            item["rights"]["textual"] = False
    auth, f5_raw = runtime_fixture.anchored(a.cut,a.mode,a.run_id,keys=f5.TECHNICAL,edit=restrict,
        revision={"motor":a.engine,"workflow":a.dispatcher})
    old = view_fixture.TraderView.previous if a.mode=="PULSE" else None
    source = SyntheticSpot()
    with legacy.world(a.cut) as calls:
        result = f5_runtime.collect_f5_runtime(directory,a.cut,SETTINGS,source,requested=True,authority=auth,
            policy_bytes=f5_raw,clock=lambda:a.cut+10,
            **runtime_fixture.options(auth,a.requested,portfolio=calls["portfolio"],evidence=old))
        counts = len(source.calls),source.ticks,calls["portfolio"].call_count
    assert result.legacy[1]==0 and counts==((45 if a.mode=="FULL" else 30),1,1)
    original = view_fixture.TraderView.fixtures[label]
    assert view_fixture.source_files(directory)==original
    files = {name:(result.supplement.directory/name).read_bytes() for name in side.FILES}
    git = canonical_bytes(dict(version=1,scope=auth.scope,purpose=f5.PURPOSE,grants=[
        dict(identity=row["identity"],from_s=row["from_s"],until_s=row["until_s"],evidence="7"*64,
             rights={name:name!="reuse" for name in f5.RIGHTS}) for row in decode(f5_raw)["grants"]]))
    principal = f5.delivery.principal_name(a.mode)[0]
    anchor = f5.Anchor(auth,view.digest(git),runtime_fixture.measure_pair(original[view.MANIFEST]),
                       runtime_fixture.measure_pair(original[principal]))
    artifact = dict(d.artifacts[0],name=f5.ARTIFACT,id=89,created_at=view.utc_text(a.cut+12),
                    expires_at=view.utc_text(a.cut+12+view.DAY))
    metadata = f5.artifact_metadata(artifact,a,d.workflow,d.run,d.now,completed=False)
    receipt = t.make_receipt(a,d.files[view.INDEX],d.files[view.OVERVIEW],d.workflow,d.run,d.artifacts,d.now)
    return SimpleNamespace(d=d,files=files,anchor=anchor,f5_raw=f5_raw,git=git,artifact=artifact,metadata=metadata,
                           receipt=receipt,counts=counts)


def project(case, **changes):
    c = case
    args = dict(anchor=c.anchor,identity=c.d.identity,f5_policy=c.f5_raw,git_policy=c.git,artifact=c.metadata,
                view_until=decode(c.receipt)["valid_until"],now=c.d.now,fixture=True)
    return f5.projection(c.files,**(args|changes))


def read(case, additions, details, *, f5_request=None, receipt_change=None,
         inventory_change=lambda inventory: inventory, request=True):
    c = case
    data = {**c.d.files,**additions}
    receipt = decode(c.receipt)
    if details:
        receipt.update(version=2,fase5=details)
    if receipt_change:
        receipt_change(receipt)
    data[t.RECEIPT] = canonical_bytes(receipt)
    reader = Mock(side_effect=lambda sha,path:t.GitBlob(sha,path,t.git_oid(data[path]),data[path]))
    selection = t.GitCommit(view.REPO,t.REF,"8"*40,True,"9"*40)
    directories = sorted({str(parent.as_posix()) for path in data for parent in Path(path).parents
                          if parent != Path(".")})
    entries = tuple(t.GitEntry(name,"040000","tree","a"*40) for name in directories)
    entries += tuple(t.GitEntry(name,"100644","blob",t.git_oid(raw),len(raw)) for name,raw in data.items())
    inventory = inventory_change(t.GitInventory(selection.oid,selection.tree,False,entries))
    opts = dict(identity=c.d.identity,policy_bytes=c.d.policy,workflow=c.d.workflow,run=c.d.done,
                artifacts=c.d.artifacts,now=c.d.now,labels=["report/comparacao"],fixture=True,
                f5=(f5_request or f5.ReadRequest(c.anchor,c.f5_raw,c.git,c.artifact,(KEY,"quality"))) if request else None)
    return t.read_committed(selection,reader,inventory=inventory,**opts),reader


class TraderF5Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        view_fixture.TraderView.setUpClass()
        cls.addClassCleanup(view_fixture.TraderView.doClassCleanups)

    def test_same_run_four_modes_and_selective_values(self):
        for label in ("FULL","AUTO_FULL","AUTO_PULSE","PULSE"):
            with self.subTest(mode=label), TemporaryDirectory() as tmp:
                case = build_case(Path(tmp),label)
                start = perf_counter()
                files, details = project(case)
                result, reader = read(case,files,details)
                print("F5_TRANSPORT",label,len(files),sum(map(len,files.values())),perf_counter()-start,case.counts)
                key = f5.SERIES[KEY][1]
                self.assertEqual(result["fase5"]["sections"][KEY]["data"],decode(case.files[side.PAYLOAD])["series"][KEY])
                self.assertEqual(result["fase5"]["sections"]["quality"]["data"]["tecnico"]["esperados"],
                                 10 if case.d.identity.mode=="FULL" else 5)
                self.assertEqual(sum(call.args[1].startswith("f5/") for call in reader.call_args_list),3)
                self.assertIn(key,[call.args[1] for call in reader.call_args_list])
                self.assertTrue(all(call.args[0]=="8"*40 for call in reader.call_args_list))
                if case.d.identity.mode=="PULSE":
                    self.assertEqual(sum(path.startswith("f5/series/") for path in files),5)
                self.assertTrue(all(decode(raw).get("l6",{}).get("motivo")=="NA_DIREITO_PENDENTE"
                                    for path,raw in files.items() if path.startswith("f5/series/")))

    def test_invalid_extension_isolated_and_v1_unchanged(self):
        with TemporaryDirectory() as tmp:
            case = build_case(Path(tmp))
            extras, details = project(case)
            v1,_ = read(case,{},None)
            self.assertEqual(v1["fase5"]["reason"],"NA_NAO_COLETADO")
            for key, changes in (
                ("artifact",dict(artifact=dict(case.artifact,digest="sha256:"+"1"*64))),
                ("expired",dict(artifact=dict(case.artifact,expired=True))),
                ("dispatcher",dict(anchor=replace(case.anchor,authority=replace(case.anchor.authority,dispatcher="0"*40)))),
                ("policy",dict(git_policy=case.git+b" ")),
            ):
                with self.subTest(key=key):
                    opts = dict(anchor=case.anchor,f5_policy=case.f5_raw,git_policy=case.git,artifact=case.artifact,labels=(KEY,))
                    result,_ = read(case,extras,details,f5_request=f5.ReadRequest(**(opts|changes)))
                    self.assertEqual(result["fase5"],f5.UNAVAILABLE)
                    self.assertEqual(result["report/comparacao"],v1["report/comparacao"])
            bad = dict(extras)
            bad[f5.SERIES[KEY][1]] += b" "
            result,_ = read(case,bad,details)
            self.assertEqual(result["fase5"],f5.UNAVAILABLE)
            with self.assertRaises(ValueError):
                read(case,extras,details,receipt_change=lambda receipt: receipt.update(index={}))

    def test_malformed_index_rows_preserve_base(self):
        with TemporaryDirectory() as tmp:
            case = build_case(Path(tmp))
            extras, details = project(case)
            base,_ = read(case,{},None,request=False,inventory_change=lambda _:None)
            for location in ("series","quality","catalog"):
                for value in ([],None,1,"invalid",False,{}):
                    with self.subTest(location=location,value=value):
                        doc = decode(extras[f5.INDEX])
                        if location == "series":
                            doc["sections"][KEY] = value
                        else:
                            doc["quality" if location == "quality" else "sections"] = value
                        raw = canonical_bytes(doc)
                        result, reader = read(case,{**extras,f5.INDEX:raw},
                                              dict(details,index=view.measure(raw)))
                        self.assertEqual(result.pop("fase5"),f5.UNAVAILABLE)
                        self.assertEqual(result,base)
                        self.assertEqual([call.args[1] for call in reader.call_args_list
                                          if call.args[1].startswith("f5/")],[f5.INDEX])

    def test_inventory_partition_and_exact_paths(self):
        with TemporaryDirectory() as tmp:
            case = build_case(Path(tmp))
            extras, details = project(case)
            base,_ = read(case,{},None,request=False,inventory_change=lambda _:None)
            self.assertEqual(read(case,{},None,request=False)[0],base)
            result, reader = read(case,extras,details)
            self.assertEqual(result.pop("fase5")["state"],"DISPONIVEL")
            self.assertEqual(result,base)
            series = f5.SERIES[KEY][1]
            self.assertEqual({call.args[1] for call in reader.call_args_list if call.args[1].startswith("f5/")},
                             {f5.INDEX,series,f5.QUALITY})

            def change(path, **fields):
                return lambda i: replace(i,entries=tuple(replace(e,**fields) if e.path == path else e
                                                         for e in i.entries))

            def drop(path):
                return lambda i: replace(i,entries=tuple(e for e in i.entries if e.path != path))

            def duplicate(path):
                return lambda i: replace(i,entries=(*i.entries,next(e for e in i.entries if e.path==path)))

            def add(path):
                return lambda i: replace(i,entries=(*i.entries,t.GitEntry(path,"100644","blob","1"*40,1)))

            orphan = f5.SERIES["BINANCE:BTCUSDT/1w"][1]
            optional_errors = {
                "missing":lambda _:None, "commit":lambda i:replace(i,commit="1"*40),
                "tree":lambda i:replace(i,tree="1"*40), "truncated":lambda i:replace(i,truncated=True),
                "unexpected":add("f5/unexpected"), "orphan":add(orphan), "symlink":change(series,mode="120000"),
                "gitlink":change(series,kind="commit",mode="160000"), "oid":change(series,oid="1"*40),
                "index_oid":change(f5.INDEX,oid="1"*40), "duplicate":duplicate(series),
                "missing_requested":drop(series), "missing_unrequested":drop(next(
                    path for path in extras if path.startswith("f5/series/") and path!=series)),
                "missing_tree":drop("f5/series"), "duplicate_tree":duplicate("f5"),
                "wrong_size":change(series,size=1),
            }
            for name, edit in optional_errors.items():
                with self.subTest(extension=name):
                    result,reader = read(case,extras,details,inventory_change=edit)
                    self.assertEqual(result.pop("fase5"),f5.UNAVAILABLE)
                    self.assertEqual(result,base)
                    self.assertTrue({call.args[1] for call in reader.call_args_list
                                     if call.args[1].startswith("f5/")} <= {f5.INDEX,series})
            for edit in (add("unexpected"),add("parts/99999.json"),drop(view.OVERVIEW),
                         duplicate(t.RECEIPT),change(view.INDEX,oid="1"*40),change(view.OVERVIEW,mode="120000")):
                with self.subTest(base=edit), self.assertRaisesRegex(ValueError,"TRANSPORTE_ARVORE"):
                    read(case,extras,details,inventory_change=edit)

    def test_git_policy_partial_deny_expiry_and_invalid_original_binding(self):
        with TemporaryDirectory() as tmp:
            case = build_case(Path(tmp))
            grant = decode(case.git)
            grant["grants"] = [row for row in grant["grants"] if row["identity"]["market"]+"/"+row["identity"]["period"]==KEY]
            partial = canonical_bytes(grant)
            anchor = replace(case.anchor,git_policy_sha256=view.digest(partial))
            files,_ = project(case,anchor=anchor,git_policy=partial)
            doc = decode(files[f5.INDEX])
            self.assertEqual(set(files),{f5.INDEX,f5.SERIES[KEY][1]})
            self.assertEqual(doc["quality"],{"state":"NA","reason":"NA_DIREITO_PENDENTE"})
            self.assertFalse(any("measurement" in row for k,row in doc["sections"].items() if k!=KEY))
            for until in (case.anchor.authority.cut,case.d.now):
                grant["grants"][0]["until_s"] = until
                denied = canonical_bytes(grant)
                self.assertEqual(project(case,anchor=replace(anchor,git_policy_sha256=view.digest(denied)),
                                         git_policy=denied),({},None))
            for bad in (replace(case.anchor,legacy_principal=("0"*64,99)),
                        replace(case.anchor,authority=replace(case.anchor.authority,cut=case.anchor.authority.cut+1))):
                with self.assertRaises(ValueError):
                    project(case,anchor=bad)
            case.files[side.PAYLOAD] += b" "
            with self.assertRaises(ValueError):
                project(case)
