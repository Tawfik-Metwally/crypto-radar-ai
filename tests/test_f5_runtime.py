"""Synthetic runtime parity and independent artifact binding controls."""
from collections import Counter
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
import unittest
from unittest.mock import Mock, patch

from crypto_radar import f5_runtime as runtime
from crypto_radar.f5_runtime_capture import Observation
from crypto_radar.f5_runtime_delivery import ArtifactAuthority, FILES, INDEX, PAYLOAD, write_sidecar
from crypto_radar.f5_runtime_metrics import series
from crypto_radar.f5_runtime_policy import CATALOG, FIXTURE, LIVE, PURPOSE, REPO, RIGHTS, WORKFLOW, RunAuthority
from crypto_radar.market import BITSTAMP, Candle, MarketData, PERIODS, SPOT_KLINES, period_boundary
from crypto_radar.strategic_context import canonical_bytes
from test_f5_private import BTC, SENTINEL, identity, measured, original_files
from test_incremental_core import CUT, SETTINGS, SyntheticSpot
import test_incremental_delivery as legacy

KEY = BTC, "4h"


def anchored(cut=CUT, mode="FULL", runs=42, *, keys=CATALOG, revision=legacy.REVISIONS, edit=None):
    items = [dict(identity=identity(*k), from_s=cut-100, until_s=cut+86400, decision_sha256="a"*64,
                  rights={right: right != "reuse" for right in RIGHTS}) for k in keys]
    if edit is not None:
        edit(items)
    raw = canonical_bytes(dict(version=1, scope=FIXTURE, purpose=PURPOSE, grants=items))
    auth = RunAuthority(REPO, WORKFLOW, revision["motor"], "b"*40, revision["workflow"],
                        "c"*64, "d"*64, runs, cut, mode, FIXTURE, sha256(raw).hexdigest())
    return auth, raw


def options(auth, requested="FULL", *, portfolio=None, evidence=None):
    return dict(revisions=dict(motor=auth.engine, workflow=auth.dispatcher), portfolio=portfolio or Mock(),
                enabled=True, run_id=auth.run_id, mode=requested, verified_full=evidence)


def sample(cut=CUT, closed=21, *, quote="100", period="4h", bad_text=False):
    raw = []
    for back in range(-closed, 1):
        start = period_boundary(cut, period, back)
        end = period_boundary(cut, period, back+1)
        close = 102 if back == -1 else quote
        px = (100.0 if bad_text else "100", "103" if back == -1 else "101", "99", str(close), "1")
        raw.append([start*1000, *px, end*1000-1])
    return raw


def measure_pair(raw):
    info = measured(raw)
    return info["sha256"], info["bytes"]


class Runtime(unittest.TestCase):
    def collect_fixture(self, directory, auth, raw, *, requested="FULL", status=0, market=None, **overrides):
        opts = options(auth, requested)
        rev = opts["revisions"]
        mark = Mock(return_value=auth.cut+10)
        market = market or MarketData(request=Mock(return_value=sample(auth.cut)))
        calls = []

        def collector(path, end, settings, source, **kwargs):
            calls.append(source)
            source.candles(*KEY, 21, end)
            original_files(path, cut=end, run=auth.run_id, requested=requested, mode=auth.mode, rev=rev)
            return {"fixed": True}, status

        with patch.object(runtime, "collect_incremental_report", side_effect=collector) as func:
            result = runtime.collect_f5_runtime(directory, auth.cut, SETTINGS, market,
                                                **(dict(requested=True, authority=auth, policy_bytes=raw, clock=mark,
                                                        **opts) | overrides))
        self.assertEqual(func.call_count, 1)
        self.assertEqual(market.request.call_count, 1)
        return result, calls[0], market, mark

    def test_A1_default_deny_mismatch_and_legacy_identity(self):
        auth, raw = anchored(keys=(KEY,))
        for label, extras in (
            ("disabled", dict(requested=False)),
            ("cut", dict(authority=replace(auth, cut=auth.cut+1))),
            ("run", dict(authority=replace(auth, run_id=43))),
            ("repo", dict(authority=replace(auth, repo="another"))),
            ("workflow", dict(authority=replace(auth, dispatcher="f"*40))),
            ("engine", dict(authority=replace(auth, engine="f"*40))),
            ("policy", dict(policy_bytes=raw+b" ")),
            ("scope", dict(authority=replace(auth, scope=LIVE))),
            ("mode", dict(authority=replace(auth, mode="PULSE"))),
            ("environment", dict(requested="true")),
        ):
            with self.subTest(label=label), TemporaryDirectory() as tmp:
                result, used, base, clock = self.collect_fixture(Path(tmp)/"out", auth, raw, **extras)
                self.assertIs(used, base)
                clock.assert_not_called()
                self.assertFalse(result.supplement.directory)
                self.assertEqual(result.legacy, ({"fixed": True}, 0))

    def test_A2_independent_rights_unknown_expired_and_reuse(self):
        for flag in (*RIGHTS, "unknown", "expired", "missing"):
            if flag in ("textual", "quality"):
                continue
            def edit(items):
                grant = items[0]
                if flag == "unknown":
                    grant["rights"][flag] = True
                elif flag == "expired":
                    grant["until_s"] = CUT
                elif flag == "missing":
                    grant["rights"].pop("ai")
                else:
                    grant["rights"][flag] = flag == "reuse"
            with self.subTest(flag=flag), TemporaryDirectory() as tmp:
                auth, raw = anchored(keys=(KEY,), edit=edit)
                result, used, source, clock = self.collect_fixture(Path(tmp)/"out", auth, raw)
                self.assertIs(used, source)
                self.assertFalse(result.supplement.publishable)
                clock.assert_not_called()

    def test_B1_native_exact_oracle_and_clock(self):
        with TemporaryDirectory() as tmp:
            auth, raw = anchored(keys=(KEY,))
            result, _, _, clock = self.collect_fixture(Path(tmp)/"out", auth, raw)
            self.assertIsNotNone(result.supplement.directory, result.supplement.reason)
            payload = json.loads((result.supplement.directory/PAYLOAD).read_bytes())
            self.assertEqual(clock.call_count, 3)
            row = payload["series"]["/".join(KEY)]
            self.assertEqual((row["count"], row["known_at_s"], row["last_s"]), (21, CUT+10, period_boundary(CUT, "4h")))
            self.assertAlmostEqual(row["l1"]["campos"]["atr"]["valor"], 2+2/14)
            self.assertEqual(row["l6"]["campos"]["donchian_upper"]["valor"], "101")
            self.assertEqual(row["l6"]["campos"]["donchian_relation"]["valor"], "ACIMA")
            self.assertEqual(payload["quality"]["motivo"], "NA_DIREITO_PENDENTE")
            self.assertEqual(set(payload["modules"]), {"L3","L4","L5","D16","MS08","historico","coinalyze","kraken"})
            self.assertNotIn(SENTINEL, json.dumps(payload))

    def test_B2_floats_precision_gap_future_conflict_cap_and_scope(self):
        auth, raw = anchored(keys=(KEY,))
        from crypto_radar.f5_runtime_policy import verify_policy
        grant = verify_policy(raw, auth)[KEY]
        for label in ("float", "precision", "gap", "future", "conflict", "cap", "nontextual"):
            with self.subTest(label=label):
                candles = sample(bad_text=label=="float", quote="100.0000000000001" if label=="precision" else "100",
                                 closed=251 if label=="cap" else 21)
                if label == "gap":
                    del candles[-3]
                market = MarketData(request=Mock(return_value=candles))
                stamp = period_boundary(CUT,"4h")-1 if label == "future" else CUT+10
                rights = deepcopy(grant)
                rights["rights"]["textual"] = label != "nontextual"
                obs = Observation(market, {KEY: rights}, CUT, "FULL", lambda: stamp)
                with obs.observe():
                    returned = obs.candles(*KEY, 251 if label=="cap" else 21, CUT)
                    if label == "conflict":
                        obs.candles(*KEY, 21, CUT)
                rec = obs.records[KEY][0]
                out = series(KEY, rec, rights, auth, CUT+11, CUT+86411)
                if label in ("float", "precision", "nontextual"):
                    self.assertEqual(out["l6"]["motivo"], "NA_DIREITO_PENDENTE" if label=="nontextual" else "NA_PRECISAO_L6")
                    self.assertEqual(out["l1"]["metodologia"], "v1")
                else:
                    self.assertEqual(out["motivo"], {"gap":"NA_LACUNA", "future":"NA_CAUSALIDADE",
                                                     "conflict":"NA_CONFLITO", "cap":"NA_LIMITE"}[label])
                self.assertIs(type(returned[0]), Candle)

    def test_B3_bitstamp_native_and_cached_unproven(self):
        period = "1d"
        step = PERIODS[period]
        key = BITSTAMP, period
        auth, packet = anchored(keys=(key,))
        from crypto_radar.f5_runtime_policy import verify_policy
        grants = verify_policy(packet, auth)
        rows = sample(period=period, closed=205)
        raw = [dict(timestamp=str(row[0]//1000), **dict(zip(("open","high","low","close","volume"), row[1:6])))
               for row in rows]
        request = Mock(return_value=dict(data=dict(pair="BTC/USD", ohlc=raw)))
        source = MarketData(request=request)
        ticks = iter((CUT+1, CUT+2))
        obs = Observation(source, grants, CUT, "FULL", lambda: next(ticks))
        with obs.observe():
            returned = obs.candles(*key, 205, CUT)
        row = series(key, obs.records[key][0], grants[key], auth, CUT+3, CUT+86403)
        self.assertAlmostEqual(row["l6"]["campos"]["ema200"]["valor"], 100+4/201)
        self.assertEqual(row["l6"]["campos"]["ema200"]["known_at_s"], CUT+1)
        self.assertEqual(returned[-2].end-returned[-2].start, step)
        source.daily_cache = (205, CUT, True, returned)
        cached = Observation(source, grants, CUT, "FULL", lambda: CUT+3)
        with cached.observe():
            cached.candles(*key, 205, CUT)
        self.assertEqual(request.call_count, 1)
        self.assertEqual(cached.records[key][0], {"reason":"NA_PRECISAO_L6"})

    def test_B4_Q1_projects_only_authorized_complete_and_consistent_evidence(self):
        from crypto_radar.f5_runtime_metrics import quality, technical_keys
        from crypto_radar.f5_runtime_policy import verify_policy
        auth, raw = anchored(mode="PULSE")
        grants = verify_policy(raw, auth)
        keys = technical_keys(auth.mode)
        records = {k:dict(estado="AVALIADO", known_at_s=CUT+i) for i,k in enumerate(keys)}
        expected = dict(escopo="COBERTURA_TECNICA_F5", tecnico=dict(atualizados=5, esperados=5, estado="COMPLETO"),
                        known_at_s=CUT+4, valid_until_s=CUT+86400)
        self.assertEqual(quality(records,grants,auth,CUT+10,CUT+86410), expected)
        with patch("crypto_radar.f5_runtime_metrics.quality_checked",
                   return_value={"tecnico": {"estado":"COMPLETO","atualizados":6,"esperados":5,"raw":SENTINEL}}):
            self.assertEqual(quality(records,grants,auth,CUT+10,CUT+86410)["motivo"],"NA_MODULO_Q1")
        grants[keys[0]]["rights"]["quality"] = False
        self.assertEqual(quality(records,grants,auth,CUT+10,CUT+86410)["motivo"],"NA_DIREITO_PENDENTE")

    def test_C1_full_auto_and_pulse_actual_collector_parity(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            with legacy.world() as calls:
                legacy.make_full(root/"reference", SyntheticSpot(), calls)
            receipt = legacy.receipt(root/"reference")
            for number, (requested, effective, reference) in enumerate((
                    ("FULL","FULL", None), ("AUTO","FULL", None),
                    ("AUTO","PULSE",receipt), ("PULSE","PULSE",receipt)), 1):
                with self.subTest(mode=requested, effective=effective):
                    cut = legacy.NEW_CUT
                    auth, raw = anchored(cut, effective, 43, revision=legacy.NEW_REVISIONS)
                    snapshots, stats = [], []
                    for active in (False, True):
                        parent = root/f"{number}-{active}"
                        parent.mkdir()
                        directory = parent/"out"
                        source = SyntheticSpot()
                        with legacy.world(cut) as calls:
                            start = perf_counter()
                            opts = options(auth, requested, portfolio=calls["portfolio"], evidence=reference)
                            if active:
                                result = runtime.collect_f5_runtime(directory, cut, SETTINGS, source, requested=True,
                                                                  authority=auth, policy_bytes=raw, clock=lambda:cut+10,
                                                                  **opts)
                                self.assertFalse(result.supplement.publishable)
                                self.assertIsNotNone(result.supplement.directory, result.supplement.reason)
                                value, size = result.legacy, result.supplement.size
                                payload = json.loads((result.supplement.directory/PAYLOAD).read_bytes())
                                if effective == "PULSE":
                                    for name, row in payload["series"].items():
                                        if not name.endswith("/4h"):
                                            self.assertEqual(row["motivo"], "NA_NAO_COLETADO")
                            else:
                                value = legacy.delivery.collect_incremental_report(directory, cut, SETTINGS, source, **opts)
                                size = 0
                            elapsed = perf_counter()-start
                            self.assertEqual(value[1], 0)
                            calls["portfolio"].assert_called_once_with(cut)
                            files = {item.name: item.read_bytes() for item in directory.iterdir()}
                            snapshots.append((value, files, Counter(source.calls), source.ticks,
                                              {k: v.call_count for k, v in calls.items()}))
                            stats.append(dict(seconds=elapsed, supplement_bytes=size, spot_calls=len(source.calls),
                                              ticks=source.ticks, legacy_bytes=sum(map(len,files.values()))))
                    self.assertEqual(*snapshots)
                    self.assertEqual("historico.sqlite3" in snapshots[0][1], effective=="FULL")
                    print("PARITY "+json.dumps(dict(requested=requested, effective=effective, paired=stats)), flush=True)

    def test_C2_forced_invalid_and_legacy_exception_or_nonzero(self):
        auth, raw = anchored(mode="PULSE")
        with TemporaryDirectory() as tmp:
            directory = Path(tmp)/"out"
            with self.assertRaisesRegex(ValueError, "SEM_CONTEXTO"):
                runtime.collect_f5_runtime(directory, CUT, SETTINGS, SyntheticSpot(), requested=True,
                                           authority=auth, policy_bytes=raw, clock=lambda:CUT, **options(auth,"PULSE"))
            self.assertFalse(directory.exists())
            fault = RuntimeError("sentinela de guard")
            with patch.object(runtime,"collect_incremental_report",side_effect=fault):
                with self.assertRaises(RuntimeError) as issue:
                    runtime.collect_f5_runtime(directory,CUT,SETTINGS,SyntheticSpot(),requested=True,
                                               authority=auth,policy_bytes=raw,clock=lambda:CUT,**options(auth,"PULSE"))
                self.assertIs(issue.exception,fault)
            result, *_ = self.collect_fixture(directory, auth, raw, requested="PULSE", status=3)
            self.assertEqual((result.legacy[1], result.supplement.reason), (3, "NA_LEGADO"))

    def test_D1_binding_reader_and_replay(self):
        with TemporaryDirectory() as tmp:
            directory = Path(tmp)/"out"
            auth, raw = anchored(keys=(KEY,))
            value, *_ = self.collect_fixture(directory, auth, raw)
            files = {name:(value.supplement.directory/name).read_bytes() for name in FILES}
            expected = ArtifactAuthority(auth, "fase5-teste", 1, CUT+11, CUT+20,
                                         measure_pair(files[PAYLOAD]), measure_pair(files[INDEX]),
                                         measure_pair((directory/legacy.delivery.MANIFEST).read_bytes()),
                                         measure_pair((directory/"radar.json").read_bytes()))
            def read(candidate=files, metadata=expected, now=CUT+11, *, fixture=True, seen=None):
                return runtime.read_verified(candidate, expected=metadata, policy_bytes=raw, now=now,
                                             fixture=fixture, seen=set() if seen is None else seen)
            self.assertEqual(read(fixture=False)["estado"], "NA")
            seen = set()
            self.assertEqual(read(seen=seen)["estado"], "SINTETICO_TESTE")
            self.assertEqual(read(seen=seen)["estado"], "NA")
            cases = (
                ("expired", files, expected, CUT+20),
                ("extra_file", {**files,"../radar.json":b""}, expected, CUT+11),
                ("digest", {**files,PAYLOAD:files[PAYLOAD]+b" "}, expected, CUT+11),
                ("bytes", files, replace(expected,payload=(expected.payload[0],expected.payload[1]+1)), CUT+11),
                ("principal", files, replace(expected,legacy_principal=("0"*64,1)), CUT+11),
                ("manifest", files, replace(expected,legacy_manifest=("0"*64,1)), CUT+11),
                ("run", files, replace(expected,run=replace(auth,run_id=43)), CUT+11),
                ("mode", files, replace(expected,run=replace(auth,mode="PULSE")), CUT+11),
                ("cut", files, replace(expected,run=replace(auth,cut=CUT-1)), CUT+11),
                ("policy", files, replace(expected,run=replace(auth,policy_sha256="0"*64)), CUT+11),
                ("revision", files, replace(expected,run=replace(auth,engine="0"*40)), CUT+11),
            )
            for name, candidate, metadata, now in cases:
                with self.subTest(name=name):
                    self.assertEqual(read(candidate,metadata,now)["estado"], "NA")
            # The producer rejects decision clocks more than 360s after cut.
            # Rebind the synthetic transport to prove the reader enforces it too.
            payload, index = (json.loads(files[p]) for p in FILES)
            payload.update(decision_s=CUT+361, valid_until_s=CUT+361+86400)
            delayed = canonical_bytes(payload)
            index["payload"] = measured(delayed)
            inner = canonical_bytes(index)
            self.assertEqual(read({PAYLOAD:delayed, INDEX:inner}, replace(expected,
                uploaded_at_s=CUT+362, expires_at_s=CUT+363,
                payload=measure_pair(delayed), index=measure_pair(inner)), CUT+362)["estado"], "NA")
            oversize = b" "*(512*1024+1)
            self.assertEqual(read({**files,PAYLOAD:oversize},
                                  replace(expected,payload=measure_pair(oversize)))["estado"], "NA")
            # An attacker who changes both self-declared hashes is still missing the
            # independent metadata. Structural validation is tested independently too.
            payload, index = (json.loads(files[p]) for p in FILES)
            payload["series"]["../unknown"] = {"raw": SENTINEL}
            poisoned = canonical_bytes(payload)
            index["payload"] = measured(poisoned)
            inner = canonical_bytes(index)
            candidate = {PAYLOAD:poisoned, INDEX:inner}
            self.assertEqual(read(candidate)["estado"], "NA")
            self.assertEqual(read(candidate, replace(expected,payload=measure_pair(poisoned),
                                                      index=measure_pair(inner)))["estado"], "NA")

    def test_D2_writer_atomic_isolation_and_no_overwrite(self):
        auth, raw = anchored(keys=(KEY,))
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            out = root/"out"
            from crypto_radar.f5_runtime_delivery import publish_new
            def fail_on_manifest(pending, final):
                if final.name == INDEX:
                    raise OSError("manifesto sintetico")
                publish_new(pending, final)
            with patch("crypto_radar.f5_runtime_delivery.publish_new", side_effect=fail_on_manifest):
                result, *_ = self.collect_fixture(out, auth, raw)
            self.assertEqual(result.legacy[1], 0)
            self.assertEqual(result.supplement.reason, "NA_SUPLEMENTO")
            self.assertEqual(list(root.iterdir()), [out])
            orphan = root/"fase5-teste-42"
            orphan.mkdir()
            (orphan/PAYLOAD).write_bytes(b"preservar")
            with self.assertRaises(FileExistsError):
                write_sidecar(out, auth, {}, {})
            self.assertEqual((orphan/PAYLOAD).read_bytes(), b"preservar")
            self.assertTrue((out/"radar.json").is_file())

    def test_D3_writer_roundtrip_on_local_filesystem(self):
        auth, _ = anchored(keys=(KEY,))
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            target, size = write_sidecar(root/"out", auth, {}, {"test":True})
            self.assertEqual(set(item.name for item in target.iterdir()),set(FILES))
            self.assertEqual(size,sum(item.stat().st_size for item in target.iterdir()))

    def test_D4_wrong_legacy_bytes_sig_and_link_are_not_accepted(self):
        from crypto_radar.f5_runtime_delivery import legacy_binding
        auth, _ = anchored(keys=(KEY,))
        opts = options(auth)
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            report = root/"out"
            original_files(report, rev=opts["revisions"])
            self.assertIn("radar.json", legacy_binding(report,auth,"FULL"))
            with patch("crypto_radar.f5_runtime_delivery._real_parent", return_value=False):
                with self.assertRaisesRegex(ValueError,"NA_VINCULO_INVALIDO"):
                    legacy_binding(report,auth,"FULL")
            with self.assertRaisesRegex(ValueError,"NA_VINCULO_INVALIDO"):
                legacy_binding(report,replace(auth,mode="PULSE"),"FULL")
            (report/"radar.json").write_bytes(b"{}\n")
            with self.assertRaisesRegex(ValueError,"VINCULO_INVALIDO"):
                legacy_binding(report,auth,"FULL")
