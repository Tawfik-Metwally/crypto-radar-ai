"""Full synthetic producer/reader regression for the analytic projection."""
from dataclasses import replace
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from crypto_radar import f5_runtime, trader_analytics as a, trader_f5 as f5, trader_view as v, trader_transport as t
from crypto_radar import incremental_delivery as delivery
from crypto_radar import kraken
from crypto_radar.divergence import find_divergences
from crypto_radar.market import Candle, period_boundary, utc_text
from crypto_radar.price_volume import price_volume
from crypto_radar.structure import price_pivots, swing_structure
from crypto_radar.strategic_context import canonical_bytes, decode
from test_incremental_core import CUT, SETTINGS, SyntheticSpot
from test_incremental_delivery import REVISIONS, world
from test_trader_view import source_files, identity
from test_f5_runtime import anchored, measure_pair, options

ETH = "BINANCE:ETHUSDT"
SECTION = f"market/{ETH}/1h"
KEY = (v.FULL, "mercados", ETH, "periodos", "1h", "divergencias", "rsi14")


def policy(*keys, version=2, edit=None):
    rows = [dict(source=key[0], path=list(key[1:]), from_s=CUT-1, until_s=CUT+v.DAY,
                 rights=dict(git_storage=True, ai_analysis=True, derived_export=True, reuse=False), evidence="a"*64)
            for key in sorted(v.BASELINE_PATHS | set(keys))]
    if edit:
        edit(rows)
    return canonical_bytes(dict(version=version, scope="SINTETICO_TESTE",
                                purpose="TRADER_PESSOAL_NAO_COMERCIAL", grants=rows))


def patch_source(files, name, edit):
    # Maintain the synthetic independent envelope so semantic negatives reach
    # the schema gates instead of stopping at the source hash.
    obj = decode(files[name])
    edit(obj)
    result = {**files, name: canonical_bytes(obj)}
    manifest = decode(files[v.MANIFEST])
    manifest["arquivos"][name] = v.measure(result[name])
    if name == v.FULL and v.CONTEXT in result:
        manifest["arquivos"].pop(v.CONTEXT)
        manifest["contexto"] = {"estado": "INDISPONIVEL"}
        result.pop(v.CONTEXT)
    result[v.MANIFEST] = canonical_bytes(manifest)
    return result


def pivot_fixture(period="1h"):
    lows = (110,109,100,105,106,108,107,95,103,104,112,114,116,117)
    bars = [Candle(period_boundary(CUT, period, i-len(lows)), period_boundary(CUT, period, i+1-len(lows)),
                   lo+2., lo+4., float(lo), lo+3., 20., True) for i, lo in enumerate(lows)]
    pivots = list(price_pivots(bars, a.PIVOT_WINGS))
    vals = [25.] * len(bars)
    vals[7] = 40.
    return bars, pivots, vals


def divergence_fixture(period="1h"):
    bars, pivots, vals = pivot_fixture(period)
    return find_divergences(bars,pivots,vals,ETH,period,"rsi14",20,a.PIVOT_WINGS)


def sample_divergence():
    return divergence_fixture()["eventos"][0]


def fixture_sources(directory):
    spot = SyntheticSpot()
    with world() as calls:
        result = delivery.collect_incremental_report(directory, CUT, SETTINGS, spot, portfolio=calls["portfolio"],
            revisions=REVISIONS, enabled=True, run_id=42, p04_scopes=("binance_analytics",))
        assert result[1] == 0
        counts = (len(spot.calls), spot.ticks, calls["portfolio"].call_count)
    return source_files(directory), counts


def build(source, raw, **kw):
    auth = identity(source, raw)
    opts = dict(identity=auth, policy_bytes=raw, now=CUT+5, settings=SETTINGS)
    return v.build_trader_view(source, **(opts | kw)), auth


def read(files, auth, raw, labels, **kw):
    receipt = v.ViewReceipt(auth, v.digest(files[v.INDEX]), "b"*40, "completed", "success", "workflow_dispatch")
    options = dict(receipt=receipt, policy_bytes=raw, now=CUT+6, fixture=True, labels=labels)
    seen = []

    def part(name):
        seen.append(name)
        return files[name]

    return v.read_sections(files[v.INDEX], part, **(options | kw)), seen


def metadata(auth):
    repo = dict(id=73, private=True, full_name=v.REPO)
    workflow = {"id":81,"path":v.WORKFLOW}
    run = dict(id=auth.run_id,workflow_id=81,path=v.WORKFLOW,head_sha=auth.dispatcher,
               head_branch="main",event="workflow_dispatch",repository=repo,head_repository=repo,
               status="in_progress",conclusion=None,run_attempt=1,created_at=v.utc_text(auth.cut-10),
               run_started_at=v.utc_text(auth.cut-9),updated_at=v.utc_text(auth.cut+15))
    link = dict(id=auth.run_id,repository_id=73,head_repository_id=73,head_branch="main",head_sha=auth.dispatcher)
    radar = dict(id=83,name=t.RADAR,digest="sha256:"+"9"*64,workflow_run=link,size_in_bytes=1024,
                 created_at=v.utc_text(auth.cut+2),expires_at=v.utc_text(auth.cut+2+v.DAY),expired=False)
    artifacts = [radar, {**radar,"id":84,"name":t.HISTORY}] if auth.sqlite_sha256 else [radar]
    return SimpleNamespace(workflow=workflow, run=run, artifacts=artifacts, now=CUT+16,
                           done=dict(run, status="completed", conclusion="success"))


def inventory(files, head="3"*40):
    rows = [t.GitEntry(name, "100644", "blob", t.git_oid(raw), len(raw)) for name, raw in files.items()]
    dirs = {parent.as_posix() for name in files for parent in Path(name).parents if parent != Path(".")}
    rows.extend(t.GitEntry(name, "040000", "tree", "4"*40, None) for name in sorted(dirs))
    tree = "5"*40
    return (t.GitCommit(v.REPO, t.REF, head, True, tree),
            t.GitInventory(head, tree, False, tuple(rows)))


class Analytics(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.source, cls.counts = fixture_sources(Path(temp.name))

    def test_full_selective_roundtrip_four_assets_and_caps(self):
        raw = policy(*a.SPECS)
        legacy = policy(version=1)
        before = {key: v.digest(data) for key, data in self.source.items()}
        start = perf_counter()
        baseline, _ = build(self.source, legacy)
        base_ms = (perf_counter()-start)*1000
        start = perf_counter()
        files, auth = build(self.source, raw)
        candidate_ms = (perf_counter()-start)*1000
        self.assertEqual(before, {k: v.digest(data) for k, data in self.source.items()})
        self.assertEqual(self.counts, (45, 1, 1))
        self.assertLessEqual(len(files)+1, t.MAX_FILES)
        self.assertLessEqual(sum(map(len, files.values()))+t.MAX_RECEIPT,t.MAX_PAYLOAD)
        self.assertTrue(all(len(data) <= v.MAX_PART for k, data in files.items() if k.startswith("parts/")))
        self.assertEqual(build(self.source, raw)[0], files)
        index = decode(files[v.INDEX])
        self.assertEqual(index["version"], 2)
        self.assertFalse(index["authorization_operational"])
        market_labels = [f"market/{market}/{group}" for market in a.MARKETS if market != a.BITSTAMP
                         for group in ("1h", "4h", "1d", "fluxo_cvd", "forca_relativa")]
        labels = market_labels + ["report/cobertura", "report/ranking_altcoins", "report/analitica_p04_entrega"]
        start = perf_counter()
        rows, fetched = read(files, auth, raw, labels)
        read_ms = (perf_counter()-start)*1000
        source = decode(self.source[v.FULL])
        self.assertEqual(rows[f"market/{ETH}/1h"]["data"]["rsi14"], source["mercados"][ETH]["periodos"]["1h"]["rsi14"])
        for market in a.MARKETS:
            if market != a.BITSTAMP:
                self.assertEqual(rows[f"market/{market}/fluxo_cvd"]["data"]["janelas"]["1h"],
                                 source["mercados"][market]["fluxo_cvd"]["janelas"]["1h"])
                original = source["mercados"][market]["periodos"]["4h"]["avwap"]["slots"]
                projected = rows[f"market/{market}/4h"]["data"]["avwap"]["slots"]
                for slot, value in projected.items():
                    self.assertEqual(value["valor"],original[slot]["valor"])
                    key = (v.FULL,"mercados",market,"periodos","4h","avwap","slots",slot)
                    shortened = a.period_boundary(a.epoch(value["known_at_utc"]), "4h", -1)
                    self.assertIs(a.select(key,dict(value,known_at_utc=utc_text(shortened)),CUT,reader=True),a.ABSENT)
        self.assertEqual(rows["report/ranking_altcoins"]["data"]["ativos"], source["ranking_altcoins"]["ativos"])
        self.assertNotIn("tick_preco", rows[SECTION]["data"])
        self.assertNotIn(b"FIXTURE_TEXTO_OPACO", b"".join(files.values()))
        self.assertEqual(len(fetched), len(set(fetched)))
        available = lambda doc: sum(row["state"] == "DISPONIVEL" for row in doc["sections"].values())
        first = decode(baseline[v.INDEX])
        print(f"DEC277 bases={len(v.BASELINE_PATHS)} new_paths={len(a.SPECS)} "
              f"sections={available(first)}->{available(index)}/{len(index['sections'])} "
              f"files={len(baseline)}->{len(files)} bytes={sum(map(len,baseline.values()))}->{sum(map(len,files.values()))} "
              f"largest_page={max(len(data) for k,data in files.items() if k.startswith('parts/'))} "
              f"build_ms={base_ms:.1f}->{candidate_ms:.1f} read_ms={read_ms:.1f} "
              f"selected_pages={len(fetched)} selected_blobs={len(fetched)+3} "
              f"selected_bytes={sum(len(files[k]) for k in fetched)+len(files[v.INDEX])+len(files[v.OVERVIEW])} "
              f"provider_calls={self.counts}")

    def test_causal_divergence_roundtrip_and_rejects_wrong_keys_events_and_values(self):
        def edited(events):
            def edit(doc):
                doc["mercados"][ETH]["periodos"]["1h"]["divergencias"]["rsi14"] = {
                    **divergence_fixture(), "eventos": events}
            return patch_source(self.source, v.FULL, edit)

        event = sample_divergence()
        candidate, auth = build(edited([event]), policy(KEY))
        rows, _ = read(candidate, auth, policy(KEY), [SECTION])
        self.assertEqual(rows[SECTION]["data"]["divergencias"]["rsi14"]["eventos"],
                         [{key: value for key,value in event.items() if key not in ("evidencias","metodologia")}])
        pivot = event["pivos"][1]
        confirmed = a.epoch(pivot["confirmado_em_utc"])
        shifted = [[dict(event,pivos=[event["pivos"][0],dict(pivot, confirmado_em_utc=utc_text(confirmed+delta))])]
                   for delta in (-3600, 3600)]
        forming = dict(event, estado="EM FORMAÇÃO", pivos=[event["pivos"][0],dict(pivot,confirmado_em_utc=None)])
        for wrong in ([event, event], [dict(event, token="SYNTHETIC_SECRET")], [False],
                      [dict(event,id="BITSTAMP:BTCUSD/forged")],
                      [dict(event,nivel_invalidacao=-1)], [dict(event, distancia_barras=7)],
                      [dict(event,invalidado_em_utc=utc_text(CUT+60))], [event]*13, [forming], *shifted):
            with self.subTest(wrong=type(wrong[0]).__name__):
                files, auth = build(edited(wrong), policy(KEY))
                rows, _ = read(files, auth, policy(KEY), [SECTION, "report/cobertura"])
                self.assertNotIn("divergencias", rows[SECTION]["data"])
                self.assertEqual(rows["report/cobertura"]["state"],"DISPONIVEL")
                self.assertNotIn(b"SYNTHETIC_SECRET", b"".join(files.values()))

    def test_monthly_wings_breakout_and_no_signal_oracles(self):
        monthly = divergence_fixture("1M")
        self.assertTrue(monthly["eventos"])
        key = (v.FULL,"mercados",ETH,"periodos","1M","divergencias","rsi14")
        self.assertIsNot(a.select(key,monthly,CUT,reader=False,document=decode(self.source[v.FULL])),a.ABSENT)
        bars, pivots, vals = pivot_fixture()
        structure = swing_structure(bars,pivots,[2.]*len(bars),ETH,"1h")
        self.assertTrue(structure["eventos"])
        key = (v.FULL,"mercados",ETH,"periodos","1h","estrutura","estrutura_pivos","eventos")
        report = decode(self.source[v.FULL])
        self.assertIsNot(a.select(key,structure["eventos"],CUT,document=report),a.ABSENT)
        report["configuracao"]["lados_pivo"] = a.PIVOT_WINGS+1
        self.assertIs(a.select(KEY,divergence_fixture(),CUT,document=report),a.ABSENT)
        report["configuracao"]["lados_pivo"] = a.PIVOT_WINGS
        known = find_divergences(bars,pivots,[25.]*len(vals),ETH,"1h","rsi14",20,a.PIVOT_WINGS)
        insufficient = find_divergences(bars,pivots,[None]*len(vals),ETH,"1h","rsi14",20,a.PIVOT_WINGS)
        for original, state in ((known, "NÃO ATINGIDO"), (insufficient,"DADOS INSUFICIENTES")):
            output = a.select(KEY,original,CUT,document=report)
            self.assertEqual(output["estado"],state)
            self.assertEqual(output["eventos"],[])
            self.assertEqual(output["pares_avaliados"],original["pares_avaliados"])
            self.assertIs(a.select(KEY,dict(original,estado="CONFIRMADO"),CUT,document=report),a.ABSENT)
        key = (v.FULL,"mercados",ETH,"periodos","1h","preco_volume")
        for atr, expected in ((None,"DADOS INSUFICIENTES"), (2.,"SEM PADRÃO")):
            row = price_volume(bars,pivots,atr,1.)
            result = a.select(key,row,CUT,document=report)
            self.assertEqual(result["estado"],expected)
            self.assertEqual(result["eventos"],[])
            self.assertIs(a.select(key,dict(row,estado="HIPÓTESE"),CUT,document=report),a.ABSENT)
        sweep = [*bars[:-1], replace(bars[-1],low=91.,high=107.,open=105.,close=105.)]
        row = price_volume(sweep,pivots,2.,2.5)
        projected = a.select(key,row,CUT,document=report)
        self.assertEqual(projected["estado"],"HIPÓTESE")
        self.assertIn("SPRING",{item["tipo"] for item in projected["eventos"]})
        self.assertTrue(all("invalidacao_por_fechamento" not in item for item in projected["eventos"]))

    def test_default_deny_grant_expired_missing_and_explicit_versions(self):
        def edit(rows):
            row = next(r for r in rows if tuple(r["path"]) == KEY[1:])
            row["until_s"] = CUT+1

        for raw in (policy(), policy(KEY, edit=edit)):
            files, auth = build(self.source,raw)
            rows, _ = read(files, auth, raw, [SECTION])
            self.assertNotIn("divergencias",rows[SECTION]["data"])
        for key in (KEY[:-1], (*KEY,"eventos"), ("coinalyze.json",), (v.FULL,"carteira_simulada"),
                    (v.FULL,"mercados",ETH,"tick_preco"), (v.SQLITE,"technical")):
            with self.assertRaisesRegex(ValueError,"VIEW_SCHEMA"):
                build(self.source,policy(key))
        old = policy(version=1)
        original, auth = build(self.source,old)
        v2 = policy()
        with self.assertRaises(ValueError):
            read(original, auth, v2, [SECTION])

    def test_reader_semantic_tamper_isolated_even_with_recomputed_digests(self):
        files, auth = build(self.source,policy(*a.SPECS))
        index = decode(files[v.INDEX])
        entry = index["sections"][SECTION]
        self.assertEqual(len(entry["parts"]), 1)
        part, = entry["parts"]
        page = decode(files[part["file"]])
        value = page["items"][part["item"]]["value"]
        value["divergencias"] = {"rsi14":{**divergence_fixture(),
            "eventos":[dict(sample_divergence(), authorization="SYNTHETIC")]}}
        files[part["file"]] = canonical_bytes(page)
        index["files"][part["file"]] = v.measure(files[part["file"]])
        entry["value"] = v.measure(canonical_bytes(value))
        files[v.INDEX] = canonical_bytes(index)
        result, _ = read(files, auth, policy(*a.SPECS), [SECTION, "report/cobertura"])
        self.assertEqual(result[SECTION], {"state":"NA","reason":"NA_VALIDACAO"})
        self.assertEqual(result["report/cobertura"]["state"], "DISPONIVEL")

    def test_derived_by_source_coverage_units_and_stale(self):
        name = "coinalyze.json"
        key = (name,"ativos","ETH","cvd_futures_1h")
        end = period_boundary(CUT,"15m")
        flow = dict(delta_base=-24.0, ancora_utc=utc_text(end-3600), fim_exclusivo_utc=utc_text(end), exchanges=["binance","okx"])
        root = {"escopo":"AMOSTRA DE PERPÉTUOS","cvd_futures_1h":flow}
        source = patch_source(self.source,name,lambda obj: obj["ativos"].update(ETH=root))
        raw = policy(key)
        files, auth = build(source,raw)
        rows, _ = read(files,auth,raw,["coinalyze/ETH"])
        self.assertEqual(rows["coinalyze/ETH"]["data"],{"cvd_futures_1h":flow})
        for wrong in (dict(flow, exchanges=["kraken"]),dict(flow,exchanges=["okx","binance"]),
                      dict(flow, delta_base=True), dict(flow, unidade="USD"),
                      dict(flow, ancora_utc=utc_text(end-7200)), dict(flow,fim_exclusivo_utc=utc_text(end-900))):
            source = patch_source(self.source,name,lambda obj: obj["ativos"].update(ETH={**root,"cvd_futures_1h":wrong}))
            files, auth = build(source,raw)
            rows, _ = read(files,auth,raw,["coinalyze/ETH"])
            self.assertEqual(rows["coinalyze/ETH"],{"state":"NA","reason":"NA_VALIDACAO"})
        with patch.object(v,"ANALYTIC_BYTES",200):
            with self.assertRaisesRegex(ValueError,"VIEW_LIMITE_BASE"):
                build(self.source,policy(*a.SPECS))

    def test_derivative_pages_are_isolated_by_asset_and_confirm_original_units(self):
        end = period_boundary(CUT,"15m")
        liquidations = [{"fim_exclusivo_utc":utc_text(end-i*900),"exchanges":["binance","okx"],
                         "longs_usd":150.0,"shorts_usd":20.0} for i in reversed(range(96))]
        interest = [{"fim_exclusivo_utc":row["fim_exclusivo_utc"],"exchanges":["binance"],"oi_usd":125.0}
                    for row in liquidations]
        coinalyze = {asset: {"escopo":"AMOSTRA DE PERPÉTUOS", "liquidacoes_15m":liquidations,
                            "oi_historico_15m":interest} for asset in a.ASSETS}
        source = patch_source(self.source,"coinalyze.json",lambda doc:doc["ativos"].update(coinalyze))
        close = period_boundary(CUT,"5m")
        cvd = kraken.cvd_window({stamp:(2.,1.) for stamp in range(close-3600,close,300)},
                               close-3600,close,300,"CONFIRMADO")
        symbol = a.SYMBOLS["ETH"]
        market = "KRAKEN-FUTURES:" + symbol
        future = dict(mercado=market,produto="perpetuo_linear_usd",ativo_base="ETH",unidade_cotacao="USD",
                      fluxo_cvd=dict(mercado=market,produto="perpetuo_linear_usd",unidade_base="ETH",
                                     unidade_cotacao="USD",janelas={"1h":cvd}))
        source = patch_source(source,"kraken.json",lambda doc:doc["mercados"].update({symbol:future}))
        raw = policy(*a.SPECS)
        files, auth = build(source,raw)
        these, fetched = read(files,auth,raw,["coinalyze/ETH","kraken/ETH"])
        self.assertEqual(these["coinalyze/ETH"]["data"]["liquidacoes_15m"],liquidations)
        self.assertEqual(these["kraken/ETH"]["data"]["fluxo_cvd"]["janelas"]["1h"],cvd)
        index = decode(files[v.INDEX])
        for asset in ("BTC","PENDLE","FET"):
            others = {part["file"] for part in index["sections"]["coinalyze/"+asset]["parts"]}
            self.assertTrue(others and others.isdisjoint(fetched))
        denied = patch_source(source,"kraken.json",lambda doc:doc["mercados"][symbol]["fluxo_cvd"].update(
            unidade_base="BTC"))
        wrong, authority = build(denied,raw)
        self.assertEqual(read(wrong,authority,raw,["kraken/ETH"])[0]["kraken/ETH"]["state"],"NA")
        stale_source = patch_source(source,v.FULL,lambda doc:doc["mercados"][ETH].update(fonte_ohlcv="fixture-different"))
        wrong, authority = build(stale_source,raw)
        rows, _ = read(wrong,authority,raw,[f"market/{ETH}/fluxo_cvd",SECTION])
        self.assertEqual(rows[f"market/{ETH}/fluxo_cvd"]["state"],"NA")
        self.assertNotIn("divergencias",rows[SECTION]["data"])
        print(f"DEC277_DERIVATIVES pages_selected={len(fetched)} total_bytes={sum(map(len,files.values()))} "
              f"sections={sum(row['state']=='DISPONIVEL' for row in index['sections'].values())}")

    def test_transport_v2_requires_inventory_and_isolates_f5_failure(self):
        raw = policy(*a.SPECS)
        files, auth = build(self.source,raw)
        d = metadata(auth)
        receipt = decode(t.make_receipt(auth,files[v.INDEX],files[v.OVERVIEW],d.workflow,d.run,d.artifacts,d.now))
        files[t.RECEIPT] = canonical_bytes(dict(receipt,version=2,fase5={}))
        selected, inv = inventory(files)

        def blob(head, path):
            body = files[path]
            return t.GitBlob(head,path,t.git_oid(body),body)

        options = dict(identity=auth,policy_bytes=raw,workflow=d.workflow,run=d.done,artifacts=d.artifacts,
                       now=d.now,labels=[SECTION],fixture=True,f5=object())
        with self.assertRaisesRegex(ValueError,"TRANSPORTE_ARVORE"):
            t.read_committed(selected,blob,**options)
        result = t.read_committed(selected,blob,inventory=inv,**options)
        self.assertEqual(result[SECTION]["state"],"DISPONIVEL")
        self.assertEqual(result["fase5"],{"state":"NA","reason":"NA_VINCULO_INVALIDO"})
        with self.assertRaises(ValueError):
            t.read_committed(selected,blob,inventory=inv,**dict(options,run=d.run))

    def test_expired_new_field_preserves_the_other_fields_in_the_same_section(self):
        def edit(rows):
            next(row for row in rows if tuple(row["path"]) == KEY[1:])["until_s"] = CUT+6

        def event(doc):
            doc["mercados"][ETH]["periodos"]["1h"]["divergencias"]["rsi14"] = divergence_fixture()

        raw = policy(KEY, edit=edit)
        source = patch_source(self.source, v.FULL, event)
        files, auth = build(source, raw)
        self.assertIn("divergencias", read(files,auth,raw,[SECTION],now=CUT+5)[0][SECTION]["data"])
        row = read(files,auth,raw,[SECTION],now=CUT+6)[0][SECTION]
        self.assertNotIn("divergencias", row["data"])
        self.assertIn("rsi14", row["data"])
        self.assertEqual(read(files,auth,raw,[SECTION],now=CUT+6,transport_until=CUT+8)[0][SECTION]["valid_until"],CUT+8)

    def test_rehashed_shortened_deadline_and_all_expired_do_not_read_pages(self):
        coverage = "report/cobertura"
        label = "report/analitica_p04_entrega"
        path = (v.FULL,"analitica_p04_entrega","estado_por_escopo","binance_analytics")

        def edit(rows):
            next(row for row in rows if tuple(row["path"]) == path[1:])["until_s"] = CUT+6

        raw = policy(path,edit=edit)
        files, auth = build(self.source,raw)
        rows, fetched = read(files,auth,raw,[label],now=CUT+6)
        self.assertEqual(rows[label],{"state":"NA","reason":"NA_EXPIRADO"})
        self.assertEqual(fetched,[])
        index = decode(files[v.INDEX])
        index["sections"][label]["valid_until"] = CUT+5
        files[v.INDEX] = canonical_bytes(index)
        rows, fetched = read(files,auth,raw,[label],now=CUT+6)
        self.assertEqual(rows[label],{"state":"NA","reason":"NA_VALIDACAO"})
        self.assertEqual(fetched,[])
        self.assertEqual(read(files,auth,raw,[label,coverage],now=CUT+6)[0][coverage]["state"],"DISPONIVEL")
        with self.assertRaises(ValueError):
            read(files,auth,raw,[coverage],now=CUT+v.DAY)

    def test_baseline_is_reserved_before_candidate_fields_under_pressure(self):
        old = policy(version=1)
        baseline, base_id = build(self.source,old)
        baseline_index = decode(baseline[v.INDEX])
        labels = [label for label,row in baseline_index["sections"].items() if row["state"] == "DISPONIVEL"]
        expected, _ = read(baseline,base_id,old,labels)
        raw = policy(*a.SPECS)
        with patch.object(v,"ANALYTIC_BYTES",sum(map(len,baseline.values()))):
            files, auth = build(self.source,raw)
        actual, _ = read(files,auth,raw,labels)
        idx = decode(files[v.INDEX])
        self.assertTrue(any(entry.get("limited") or entry["reason"] == "NA_LIMITE" for entry in idx["sections"].values()))
        for label, target in expected.items():
            source, *path = (baseline_index["sections"][label]["source"], *baseline_index["sections"][label]["path"])
            selected, _, _, _ = v.analytic_projection(actual[label]["data"],(source, *path),
                v.grants_for(old, base_id), CUT, CUT+6, reader=True)
            self.assertEqual(selected,target["data"])

    def test_effective_field_and_record_counts_by_family(self):
        raw = policy(*a.SPECS)
        files, _ = build(self.source,raw)
        idx = decode(files[v.INDEX])
        counts = Counter()
        records = Counter()
        for label, row in idx["sections"].items():
            if row["state"] != "DISPONIVEL":
                continue
            for path in row["grant_paths"]:
                absolute = (row["source"],*row["path"],*path)
                family = a.SPECS[absolute][1] if absolute in a.SPECS else "baseline"
                counts[family] += 1
            if any(len(path) and path[-1] in ("eventos","rsi14","macd","preco_volume") for path in row["grant_paths"]):
                for part in row["parts"]:
                    doc = decode(files[part["file"]])["items"][part["item"]]
                    for tag, indicators in doc["value"].items():
                        if tag == "divergencias":
                            records[tag] += sum(len(item["eventos"]) for item in indicators.values())
                        elif tag == "preco_volume":
                            records[tag] += len(indicators["eventos"])
        self.assertGreater(counts["divergence.find_divergences"],0)
        self.assertGreater(counts["flow.flow_report"],0)
        print(f"DEC277_R4 effective={dict(sorted(counts.items()))} event_records={dict(records)} "
              f"absent_or_denied={len(v.BASELINE_PATHS)+len(a.SPECS)-sum(counts.values())}")

    def test_f5_technical_and_quality_roundtrip_share_v2_base_and_preserve_original(self):
        def without_text(rows):
            for row in rows:
                row["rights"]["textual"] = False

        with TemporaryDirectory() as temp, world() as calls:
            spot = SyntheticSpot()
            directory = Path(temp)/"report"
            authority, f5_raw = anchored(keys=f5.TECHNICAL, edit=without_text)
            generated = f5_runtime.collect_f5_runtime(directory,CUT,SETTINGS,spot,requested=True,authority=authority,
                policy_bytes=f5_raw,clock=lambda:CUT+10,p04_scopes=("binance_analytics",),
                **options(authority,portfolio=calls["portfolio"]))
            self.assertEqual((len(spot.calls),spot.ticks,calls["portfolio"].call_count),(45,1,1))
            self.assertEqual(source_files(directory),self.source)
            original = {name:(generated.supplement.directory/name).read_bytes() for name in f5.delivery.FILES}
        raw = policy(*a.SPECS)
        files, auth = build(self.source,raw)
        git = canonical_bytes(dict(version=1,scope=authority.scope,purpose=f5.PURPOSE,grants=[
            dict(identity=row["identity"],from_s=row["from_s"],until_s=row["until_s"],evidence="7"*64,
                 rights={name:name!="reuse" for name in f5.RIGHTS}) for row in decode(f5_raw)["grants"]]))
        anchor = f5.Anchor(authority,v.digest(git),measure_pair(self.source[v.MANIFEST]),measure_pair(self.source[v.FULL]))
        d = metadata(auth)
        artifact = dict(d.artifacts[0],name=f5.ARTIFACT,id=89,created_at=v.utc_text(CUT+12),
                        expires_at=v.utc_text(CUT+12+v.DAY))
        measured = f5.artifact_metadata(artifact,auth,d.workflow,d.run,d.now,completed=False)
        receipt = decode(t.make_receipt(auth,files[v.INDEX],files[v.OVERVIEW],d.workflow,d.run,d.artifacts,d.now))
        extras, info = f5.projection(original,anchor=anchor,identity=auth,f5_policy=f5_raw,git_policy=git,
                                    artifact=measured,view_until=receipt["valid_until"],now=d.now,fixture=True)
        files.update(extras)
        files[t.RECEIPT] = canonical_bytes(dict(receipt,version=2,fase5=info))
        selected, inv = inventory(files)

        def blob(head, path):
            body = files[path]
            return t.GitBlob(head,path,t.git_oid(body),body)

        key = f"{ETH}/4h"
        result = t.read_committed(selected,blob,inventory=inv,identity=auth,policy_bytes=raw,workflow=d.workflow,
            run=d.done,artifacts=d.artifacts,now=d.now,labels=[SECTION],fixture=True,
            f5=f5.ReadRequest(anchor,f5_raw,git,artifact,(key,"quality")))
        self.assertEqual(result[SECTION]["state"],"DISPONIVEL")
        self.assertEqual(result["fase5"]["sections"][key]["data"],decode(original[f5.delivery.PAYLOAD])["series"][key])
        self.assertEqual(result["fase5"]["sections"]["quality"]["data"]["tecnico"]["esperados"],10)
        print(f"DEC277_F5 extra_files={len(extras)} extra_bytes={sum(map(len,extras.values()))}")
