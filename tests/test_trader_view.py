"""Focused tests against the existing synthetic FULL/PULSE collectors."""
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
import unittest
from unittest.mock import Mock, patch

from crypto_radar import trader_view as view
from crypto_radar import incremental_delivery as delivery
from crypto_radar.market import MARKETS, REPORT_PERIODS
from crypto_radar.strategic_context import canonical_bytes, decode
from test_incremental_core import CUT, SETTINGS, SyntheticSpot
from test_incremental_delivery import NEW_CUT, REVISIONS, NEW_REVISIONS, make_full, receipt, world


def policy(mode, *, exclude=(), edit=None):
    grants = [dict(source=source, path=list(path), from_s=CUT-86400, until_s=CUT+86400,
                   rights={key: True for key in view.RIGHTS}, evidence="e"*64)
              for label, source, path in view.selections(mode) if label not in exclude]
    if edit:
        edit(grants)
    return canonical_bytes(dict(version=1, scope="SINTETICO_TESTE", purpose="TRADER_PESSOAL_NAO_COMERCIAL", grants=grants))


def source_files(directory):
    return {p.name: p.read_bytes() for p in directory.iterdir()
            if p.name in (view.FULL, view.PULSE, view.MANIFEST, view.CONTEXT, view.SQLITE, "kraken.json", "coinalyze.json", "carteira.json")}


def identity(files, raw):
    m = decode(files[view.MANIFEST])
    return view.SourceAuthority(view.REPO, view.WORKFLOW, "main", m["run_id"], 1, m["revisoes"]["motor"],
            m["revisoes"]["workflow"], view.epoch(m["referencia_utc"]), CUT+86400, m["modo"], m["modo_solicitado"],
            "SINTETICO_TESTE", view.digest(files[view.MANIFEST]), view.digest(raw), "d"*40,
            view.digest(files[view.SQLITE]) if view.SQLITE in files else None)


class TraderView(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        root = Path(cls.temp.name)
        cls.fixtures = {}
        with world() as calls:
            source = SyntheticSpot()
            result = make_full(root/"full", source, calls)
            assert result[1] == 0
            cls.counts = {"FULL": (len(source.calls), source.ticks, calls["portfolio"].call_count)}
        cls.previous = receipt(root/"full")
        cls.fixtures["FULL"] = source_files(root/"full")
        for label, mode, old, cut, rev, run in (("AUTO_FULL", "AUTO", None, NEW_CUT, NEW_REVISIONS, 43),
                ("AUTO_PULSE", "AUTO", cls.previous, NEW_CUT, NEW_REVISIONS, 44),
                ("PULSE", "PULSE", cls.previous, NEW_CUT, NEW_REVISIONS, 45)):
            if label == "AUTO_FULL":
                (root/label).mkdir()
                (root/label/view.SQLITE).write_bytes(cls.fixtures["FULL"][view.SQLITE])
            with world(cut) as calls:
                source = SyntheticSpot()
                result = delivery.collect_incremental_report(root/label, cut, SETTINGS, source, portfolio=calls["portfolio"],
                    revisions=rev, enabled=True, run_id=run, mode=mode, verified_full=old)
                assert result[1] == 0
                cls.counts[label] = (len(source.calls), source.ticks, calls["portfolio"].call_count)
            cls.fixtures[label] = source_files(root/label)

    def build(self, label="FULL", raw=None, *, files=None, **kwargs):
        files = self.fixtures[label] if files is None else files
        mode = decode(files[view.MANIFEST])["modo"]
        raw = policy(mode) if raw is None else raw
        a = identity(files, raw)
        opts = dict(identity=a, policy_bytes=raw, now=a.cut+10, settings=SETTINGS,
                    previous=self.previous if mode == "PULSE" else None)
        return view.build_trader_view(files, **(opts | kwargs)), a, raw

    def reader(self, files, a, raw, labels, **kwargs):
        fetch = Mock(side_effect=files.__getitem__)
        r = view.ViewReceipt(a, view.digest(files[view.INDEX]), "b"*40, "completed", "success", "workflow_dispatch")
        opts = dict(receipt=r, policy_bytes=raw, now=a.cut+11, labels=labels, fixture=True)
        return view.read_sections(files[view.INDEX], fetch, **(opts | kwargs)), fetch

    def test_full_auto_pulse_projection_equivalence_no_new_io(self):
        for label, source in self.fixtures.items():
            with self.subTest(label=label):
                before = {k: view.digest(v) for k,v in source.items()}
                start = perf_counter()
                with patch("crypto_radar.market.MarketData.candles", side_effect=AssertionError("new market request")), \
                     patch("crypto_radar.market.MarketData.price_ticks", side_effect=AssertionError("new ticks")), \
                     patch("socket.socket", side_effect=AssertionError("network")):
                    files, a, raw = self.build(label)
                elapsed = (perf_counter()-start)*1000
                self.assertEqual(files, self.build(label)[0])
                self.assertEqual(before, {k: view.digest(v) for k,v in source.items()})
                index = decode(files[view.INDEX])
                self.assertFalse(index["authorization_operational"])
                principal = view.FULL if a.mode == "FULL" else view.PULSE
                report = decode(source[principal]); technical = report if a.mode == "FULL" else report["tecnico"]
                actual = [key for key,value in index["sections"].items() if value["state"] == "DISPONIVEL"]
                read, fetch = self.reader(files, a, raw, actual)
                for market in MARKETS:
                    for period in REPORT_PERIODS:
                        key = f"market/{market}/{period}"
                        if period not in technical["mercados"][market]["periodos"]:
                            self.assertEqual(index["sections"][key]["state"], "NA")
                            continue
                        self.assertEqual(read[key]["data"], technical["mercados"][market]["periodos"][period])
                self.assertEqual(read["report/comparacao"]["data"], report["comparacao"])
                self.assertEqual(read["portfolio/caixa_reservado_usd"]["data"], report["carteira_simulada"]["caixa_reservado_usd"])
                self.assertEqual(self.counts[label], (45 if a.mode=="FULL" else 30, 1, 1))
                if a.mode == "PULSE":
                    self.assertEqual(index["sections"]["history/technical"]["state"], "NA")
                    self.assertEqual(index["context"]["estado"], "REFERENCIA_FULL")
                    self.assertEqual(read["context"]["data"], decode(self.previous.context_raw))
                self.assertEqual(fetch.call_count, len(files)-2)
                overview = decode(files[view.OVERVIEW])
                self.assertEqual(index["overview"],view.measure(files[view.OVERVIEW]))
                self.assertEqual(sum(g["available"] for g in overview["families"].values()),len(actual))
                self.assertEqual({f"parts/{i:05d}.json" for g in overview["families"].values() for r in g["page_ranges"] for i in range(r["first"],r["last"]+1)},
                                 set(files)-{view.INDEX,view.OVERVIEW})
                for key in actual:
                    entry=index["sections"][key]
                    if entry["projection"]=="INTEGRAL" and entry["source"] in source and entry["source"]!=view.SQLITE:
                        original=view.lookup(decode(source[entry["source"]]),entry["path"])
                        self.assertEqual(read[key]["data"],original)
                print(f"VIEW {label} {len(actual)} sections {len(files)} files {sum(map(len,files.values()))} bytes "
                      f"overview={len(files[view.OVERVIEW])} index={len(files[view.INDEX])} max_page={max(len(v) for k,v in files.items() if k.startswith('parts/'))} "
                      f"read_all={fetch.call_count} {elapsed:.1f}ms calls={self.counts[label]}")

    def test_grants_default_deny_partial_and_expired(self):
        def edit(grants):
            for g in grants:
                if g["path"] == ["comparacao"]:
                    g["rights"]["ai_analysis"] = False
                if g["path"] == ["qualidade"]:
                    g["until_s"] = CUT+1
                if g["path"] == ["mercados", "BITSTAMP:BTCUSD", "periodos", "1h"]:
                    g["path"].append("rsi14")
        raw = policy("FULL", exclude=("kraken", "history/technical", "history/swing"), edit=edit)
        files,a,raw = self.build(raw=raw)
        labels = ["kraken", "report/comparacao", "report/qualidade", "market/BITSTAMP:BTCUSD/1h", "history/technical"]
        read,fetch = self.reader(files,a,raw,labels)
        for key in labels:
            if key != "market/BITSTAMP:BTCUSD/1h":
                self.assertEqual(read[key]["state"], "NA")
        self.assertEqual(read["report/qualidade"], {"state":"NA", "reason":"NA_EXPIRADO"})
        self.assertEqual(set(read[labels[3]]["data"]), {"rsi14"})
        self.assertEqual(read[labels[3]]["projection"], "PARCIAL")
        self.assertEqual(fetch.call_count,1)
        empty = canonical_bytes(dict(version=1,scope="SINTETICO_TESTE",purpose="TRADER_PESSOAL_NAO_COMERCIAL",grants=[]))
        files,_,_ = self.build(raw=empty)
        self.assertEqual(set(files), {view.INDEX,view.OVERVIEW})
        for name in files:
            self.assertEqual(decode(files[name])["coverage"],
                             {"section":"report/cobertura","state":"NA","reason":"NA_DIREITO_PENDENTE"})

    def test_index_metadata_does_not_export_denied_coverage_or_extra_manifest_fields(self):
        from copy import deepcopy

        source = dict(self.fixtures["FULL"])
        manifest = decode(source[view.MANIFEST])
        manifest["modulos"]["spot"]["raw"] = "SYNTHETIC-PRIVATE-VALUE"
        manifest["contexto"]["origem"]["token"] = "SYNTHETIC-PRIVATE-VALUE"
        source[view.MANIFEST] = canonical_bytes(manifest)
        clean, _, _ = self.build(raw=policy("FULL",exclude=("report/cobertura",)))
        original = {name:decode(content) for name,content in clean.items() if name in (view.INDEX,view.OVERVIEW)}
        original_report = decode(source[view.FULL])
        self.assertIn("atualizados",original_report["cobertura"])
        self.assertEqual(original[view.OVERVIEW]["coverage"]["state"],"NA")
        metadata = deepcopy(manifest["contexto"])
        self.assertNotIn("token",view.context_metadata(metadata)["origem"])
        self.assertNotIn("raw",view.module_metadata(manifest["modulos"], CUT)["spot"])
        self.assertEqual(original[view.INDEX]["coverage"],original[view.OVERVIEW]["coverage"])

    def test_split_reconstruct_and_selective(self):
        files,a,raw = self.build(part_limit=1024)
        label = "market/BITSTAMP:BTCUSD/1h"
        entries = decode(files[view.INDEX])["sections"]
        self.assertGreater(len(entries[label]["parts"]),1)
        read,fetch = self.reader(files,a,raw,[label])
        self.assertEqual(read[label]["data"], decode(self.fixtures["FULL"][view.FULL])["mercados"]["BITSTAMP:BTCUSD"]["periodos"]["1h"])
        self.assertEqual(fetch.call_count,len({part["file"] for part in entries[label]["parts"]}))
        self.assertTrue(all(len(v)<=1024 for k,v in files.items() if k.startswith("parts/")))

    def test_source_binding_and_expiry(self):
        source = self.fixtures["FULL"]; raw = policy("FULL"); a = identity(source,raw)
        for change in (dict(run_id=101),dict(engine="0"*40),dict(dispatcher="0"*40),dict(portfolio_head="0"*40),
                       dict(policy_sha256="0"*64),dict(manifest_sha256="0"*64),dict(attempt=2)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.build(raw=raw,identity=replace(a,**change))
        with self.assertRaises(ValueError):
            self.build(raw=raw,files={**source,"kraken.json":source["kraken.json"]+b" "})
        with self.assertRaises(ValueError):
            self.build(now=CUT+86400)
        with self.assertRaises(ValueError):
            self.build("PULSE",previous=None)
        with self.assertRaises(ValueError):
            self.build("PULSE",previous=replace(self.previous,artifact_id=1111))

    def test_reference_reuse_right_and_expiry(self):
        def edit(grants):
            for g in grants:
                g["rights"]["reuse"] = False
        files,a,raw=self.build("PULSE",raw=policy("PULSE",edit=edit))
        read,_=self.reader(files,a,raw,["context","market/BITSTAMP:BTCUSD/1h","market/BITSTAMP:BTCUSD/macro_observacao"])
        self.assertEqual(read["context"]["state"],"NA")
        self.assertEqual(read["market/BITSTAMP:BTCUSD/1h"]["state"],"DISPONIVEL")
        self.assertEqual(read["market/BITSTAMP:BTCUSD/macro_observacao"]["state"],"NA")

    def test_partial_grants_and_different_expiry_do_not_share_pages(self):
        def edit(grants):
            for g in grants:
                if g["path"] == ["comparacao"]:
                    g["until_s"] = CUT+15
        files,a,raw=self.build(raw=policy("FULL",edit=edit))
        index=decode(files[view.INDEX])
        old={p["file"] for p in index["sections"]["report/comparacao"]["parts"]}
        new={p["file"] for p in index["sections"]["report/qualidade"]["parts"]}
        self.assertFalse(old & new)
        read,fetch=self.reader(files,a,raw,["report/comparacao","report/qualidade"],now=CUT+16)
        self.assertEqual(read["report/comparacao"],{"state":"NA","reason":"NA_EXPIRADO"})
        self.assertEqual(read["report/qualidade"]["state"],"DISPONIVEL")
        self.assertFalse(old & {call.args[0] for call in fetch.call_args_list})

    def test_reader_requires_independent_identity_and_rejects_mutation(self):
        files,a,raw=self.build()
        label="market/BITSTAMP:BTCUSD/1h"
        entry=decode(files[view.INDEX])["sections"][label]
        name=entry["parts"][0]["file"]
        expected=view.ViewReceipt(a,view.digest(files[view.INDEX]),"b"*40,"completed","success","workflow_dispatch")
        for changed,meta,fixture in (({**files,name:files[name]+b" "},expected,True),
                ({**files,view.INDEX:files[view.INDEX]+b" "},expected,True),
                (files,replace(expected,run_status="in_progress"),True),
                (files,replace(expected,source=replace(a,run_id=7)),True),(files,expected,False)):
            with self.subTest(meta=meta,fixture=fixture), self.assertRaises(ValueError):
                self.reader(changed,a,raw,[label],receipt=meta,fixture=fixture)
        with self.assertRaises(ValueError):
            self.reader(files,a,raw,[label],now=CUT+86400)

    def test_history_read_only_and_missing_not_fabricated(self):
        source=self.fixtures["FULL"]; original=source[view.SQLITE]
        files,a,raw=self.build()
        read,_=self.reader(files,a,raw,["history/technical","history/swing"])
        report=decode(source[view.FULL])
        self.assertEqual(read["history/technical"]["data"]["rows"][-1]["data"],view.comparable_snapshot(report))
        self.assertEqual(read["history/swing"]["data"]["rows"][-1]["data"],view.swing_snapshot(report))
        self.assertEqual(source[view.SQLITE],original)
        files,a,raw=self.build("AUTO_FULL")
        read,_=self.reader(files,a,raw,["history/technical","history/swing"])
        self.assertEqual([row["referencia_utc"] for row in read["history/technical"]["data"]["rows"]],
                         [view.utc_text(CUT), view.utc_text(NEW_CUT)])
        self.assertTrue(read["history/technical"]["reused"])
        files,a,raw=self.build(files={**source,view.SQLITE:b"corrupt"})
        read,_=self.reader(files,a,raw,["history/technical"])
        self.assertEqual(read["history/technical"]["state"],"NA")


if __name__ == "__main__":
    unittest.main()
