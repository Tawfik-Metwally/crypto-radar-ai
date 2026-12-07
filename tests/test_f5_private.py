"""DEC-233/234 synthetic fixtures and direct comparisons to the pinned runtime."""

from collections import Counter
from contextlib import ExitStack
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
import json
from pathlib import Path
from stat import S_IFLNK
import sys
from time import perf_counter
import unittest
from unittest.mock import Mock, patch

from crypto_radar import f5_integration, f5_private as subject
from crypto_radar.market import Candle, MarketError, period_boundary, utc_text
from f5_ci_harness import (SANDBOX, TemporaryDirectory, call_snapshot, effect_snapshot,
                           isolated_suite, require_child, runtime_section)
import test_incremental_delivery as fixture
from test_incremental_core import CUT, SETTINGS, SyntheticSpot

PIN = "c52bc305d83715179cb95bc1281385049da8324e"
BTC = "BINANCE:BTCUSDT"
MARKETS = (BTC, "BINANCE:ETHUSDT", "BINANCE:FETUSDT", "BINANCE:PENDLEUSDT", "BITSTAMP:BTCUSD")
PERIODS = ("4h", "1d", "1w", "1M")
REV = dict(motor=PIN, workflow="b"*40)
NEW = dict(motor=PIN, workflow="c"*40)
SIDECAR = "fase5_privado.json"
DB = "historico.sqlite3"
FAILURE = {"estado": "NA", "arquivo": None, "sha256": None, "bytes": None}
SENTINEL = "SEM-VAZAMENTO-FIXTURE-234"


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")


def measured(raw):
    return {"sha256": sha256(raw).hexdigest(), "bytes": len(raw)}


def identity(market, period):
    product = market.split(":")[1] if market != "BITSTAMP:BTCUSD" else "BTC/USD"
    quote = "USDT" if market != "BITSTAMP:BTCUSD" else "USD"
    return dict(market=market, period=period, product=product, quote=quote,
                source="BINANCE_SPOT_KLINES" if quote == "USDT" else "BITSTAMP_SPOT_OHLC",
                base=product[:-4] if quote == "USDT" else "BTC")


def policy(cut=CUT, run=42, rev=REV, *, allow=True, providers=False):
    return dict(scope="G2B_SINTETICO_PRIVADO", engine_sha=PIN, workflow_sha=rev["workflow"], run_id=run,
                market_cut_s=cut, issued_at_s=cut-10, valid_until_s=cut+30,
                quality=dict(rights_use=allow, rights_export=allow, coinalyze=providers, kraken=providers),
                series=[dict(identity=identity(m, p), rights_use=allow, rights_export=allow)
                        for m in MARKETS for p in PERIODS])


def opt(path, cut=CUT, run=42, rev=REV, *, value=None, raw=None, clock=None, expected=None):
    raw = canonical(policy(cut, run, rev) if value is None else value) if raw is None else raw
    return dict(f5_enabled=True, f5_directory=path.parent/f"fase5-{run}", f5_policy=raw,
                f5_expected_sha256=measured(raw)["sha256"] if expected is None else expected,
                f5_clock=(lambda: cut+10) if clock is None else clock)


def snapshot(period, values, *, cut=CUT, high=101, low=99, opened=False):
    rows = []
    for offset, value in enumerate(values, -len(values)):
        begin = period_boundary(cut, period, offset)
        end = period_boundary(cut, period, offset+1)
        rows.append(Candle(begin, end, value, max(value, high), min(value, low), value, 1, True))
    if opened:
        begin, end = (period_boundary(cut, period, i) for i in (0, 1))
        rows.append(Candle(begin, end, 200, 201, 199, 200, 1, False))
    return rows


def capture(rows, period="1d", *, clock=None, value=None, market=BTC):
    source = Mock()
    source.candles.return_value = rows
    records = {(item["identity"]["market"], item["identity"]["period"]): item
               for item in (policy() if value is None else value)["series"]}
    proxy = subject._Capture(source, records, CUT, (lambda: CUT+10) if clock is None else clock)
    return proxy, source, records[market, period]


def original_files(directory, *, cut=CUT, run=42, requested="FULL", mode="FULL", rev=REV, operational=None):
    directory.mkdir()
    report_name = "radar.json" if mode == "FULL" else "pulso_privado.json"
    reference = utc_text(cut)
    tech = {"atualizados": 25 if mode == "FULL" else 30, "esperados": 25 if mode == "FULL" else 30}
    report = {"referencia_utc": reference, "revisoes": rev, "carteira_simulada": {"proof": SENTINEL},
              "raw": SENTINEL, "token": SENTINEL}
    if mode == "FULL":
        report.update(cobertura_modulos={"tecnico_principal": tech},
                      series_historicas={"historico_operacional": operational})
    else:
        report.update(tipo="entrega_pulso_privado_v1", tecnico={"cobertura": tech},
                      historico_referencia={"id": "old.synthetic", "proof": SENTINEL})
    blobs = {report_name: (json.dumps(report, ensure_ascii=False, indent=2)+"\n").encode(),
             "coinalyze.json": canonical({"ativos": {}, "raw": SENTINEL}),
             "kraken.json": canonical({"mercados": {}, "token": SENTINEL})}
    manifest = dict(versao=1, tipo="entrega_incremental_v1", modo_solicitado=requested, modo=mode, run_id=run,
                    referencia_utc=reference, revisoes=rev, status_coleta=0,
                    arquivos={name: measured(raw) for name, raw in blobs.items()})
    for name, data in blobs.items():
        (directory/name).write_bytes(data)
    (directory/fixture.delivery.MANIFEST).write_bytes(canonical(manifest))
    return manifest, report_name


def history():
    widths = {"5m": 300, "15m": 900, "30m": 1800, "1h": 3600, "2h": 7200, "4h": 14400, "1d": 86400}
    data = {}
    for m in MARKETS:
        vendor = "Bitstamp" if m.startswith("BITSTAMP") else "Binance"
        periods = {}
        for frame, width in widths.items():
            clean = dict(fonte=vendor, estado_validacao="NORMALIZADO", autorizacao="AUTORIZADA", fechados=250,
                         invalidos=0, conflitos=0, http=200, lacunas=0, candles_ausentes=0,
                         ultimo_fim_utc=CUT//width*width, atraso_fechamento_segundos=0)
            periods[frame] = dict(exportado=True, fonte_exportada=vendor, fonte_nativa=clean,
                                  coinalyze=dict(fonte="Coinalyze", estado_validacao="VALIDADO",
                                                 estado_paridade="IDÊNTICA"))
        data[m] = {"periodos": periods}
    return dict(mercados=data, exportados=35)


def other_imports():
    return {name for name in sys.modules if name.startswith("crypto_radar.f5_")
            and name not in ("crypto_radar.f5_private", "crypto_radar.f5_integration")}


class PrivateF5Tests(unittest.TestCase):
    def setUp(self):
        require_child("g2b")

    def check_sidecar(self, result, path, origin, digest):
        file = path/SIDECAR
        raw = file.read_bytes()
        self.assertEqual([p.name for p in path.iterdir()], [SIDECAR])
        self.assertEqual(result["fase5"], dict(estado="GRAVADO", motivo=None, arquivo=SIDECAR, **measured(raw)))
        wrapper = json.loads(raw)
        self.assertEqual(set(wrapper), {"payload", "manifesto_f5"})
        self.assertEqual(raw, canonical(wrapper))
        payload = wrapper["payload"]
        inner = measured(canonical(payload))
        self.assertEqual(wrapper["manifesto_f5"], dict(versao=1, payload_sha256=inner["sha256"],
                                                     payload_bytes=inner["bytes"]))
        self.assertEqual(set(payload), {"versao", "escopo", "autorizacao_operacional", "exportacao_real_autorizada",
                                       "estado", "run_id", "engine_sha", "workflow_sha", "market_cut_s",
                                       "decision_cut_s", "modo_solicitado", "modo", "policy_sha256", "origem",
                                       "qualidade", "series", "bloqueados", "cobertura"})
        self.assertEqual((payload["escopo"], payload["estado"], payload["policy_sha256"], payload["engine_sha"]),
                         ("G2B_SINTETICO_PRIVADO", "PREVIEW_PRIVADO_SINTETICO", digest, PIN))
        self.assertIs(payload["autorizacao_operacional"], False)
        self.assertIs(payload["exportacao_real_autorizada"], False)
        self.assertEqual(payload["origem"]["manifesto"], measured((origin/fixture.delivery.MANIFEST).read_bytes()))
        for name, metadata in payload["origem"]["arquivos"].items():
            self.assertEqual(metadata, measured((origin/name).read_bytes()))
        self.assertEqual([row["identity"] for row in payload["series"]], [identity(m, p) for m in MARKETS for p in PERIODS])
        self.assertEqual(payload["cobertura"]["avaliados"], sum(row["estado"] == "AVALIADO_SINTETICO"
                                                               for row in payload["series"]))
        self.assertEqual(payload["cobertura"]["na"]+payload["cobertura"]["avaliados"], 20)
        self.assertLessEqual(len(raw), 512*1024)
        return payload, raw

    def fail_sidecar(self, result, reason, target):
        self.assertEqual(result["fase5"], dict(FAILURE, motivo=reason))
        self.assertFalse((target/SIDECAR).exists())

    def fake(self, directory, *, value=None, clock=None, return_value=None, mode="FULL"):
        options = opt(directory, value=value, clock=clock)
        legacy = ({"dummy": True}, 0) if return_value is None else return_value
        with patch.object(f5_integration, "collect_f5_local", return_value=legacy) as spy:
            result = subject.collect_f5_private(directory, CUT, SETTINGS, SyntheticSpot(), portfolio=lambda _: None,
                                                enabled=True, revisions=REV, run_id=42, mode=mode, **options)
        spy.assert_called_once()
        self.assertIs(result["legado"], legacy)
        return result, options

    def test_J01_frozen_policy_and_base_interface(self):
        raw = canonical(policy())
        print("G2B_ANCHOR "+json.dumps(measured(raw), sort_keys=True), flush=True)
        self.assertEqual(len(policy()["series"]), 20)
        self.assertEqual(other_imports(), set())

    def compare(self, scenario, *, mode="FULL", enabled=True, run=42, cut=CUT, revisions=REV, proof=None,
                restored=None, expected="FULL", reason=None, error=None, override=None, status=0, file_error=False):
        pair = []
        external = other_imports()
        for wrapped in (False, True):
            source, clock = SyntheticSpot(), Mock(return_value=cut+10)
            effects, calls_before = effect_snapshot(), call_snapshot()
            with runtime_section(), TemporaryDirectory(dir=SANDBOX) as tmp:
                origin = Path(tmp)/"legado"
                if restored is not None:
                    origin.mkdir()
                    (origin/DB).write_bytes(restored)
                suffix = opt(origin, cut, run, revisions, clock=clock) if wrapped and enabled else {}
                target = origin.parent/f"fase5-{run}"
                fn = subject.collect_f5_private if wrapped else fixture.delivery.collect_incremental_report
                with fixture.world(cut, overrides=override) as mocks, ExitStack() as stack:
                    if file_error:
                        stack.enter_context(patch("crypto_radar.storage.NamedTemporaryFile",
                                                  side_effect=OSError(28, "synthetic storage full")))
                    start = perf_counter()
                    if error:
                        with self.assertRaisesRegex(error[0], error[1]) as captured:
                            fn(origin, cut, SETTINGS, source, portfolio=mocks["portfolio"], revisions=revisions,
                               mode=mode, enabled=enabled, run_id=run if enabled else None,
                               verified_full=proof, **suffix)
                        result, thrown = None, type(captured.exception).__name__
                    else:
                        result = fn(origin, cut, SETTINGS, source, portfolio=mocks["portfolio"], revisions=revisions,
                                    mode=mode, enabled=enabled, run_id=run if enabled else None,
                                    verified_full=proof, **suffix)
                        thrown = None
                    seconds = perf_counter()-start
                    domains = {key: spy.call_count for key, spy in mocks.items()}
                    if domains["portfolio"]:
                        mocks["portfolio"].assert_called_once_with(cut)
                payload = side = None
                if wrapped and enabled and not error:
                    if status:
                        self.fail_sidecar(result, "LEGADO_INCOMPLETO", target)
                    else:
                        payload, side = self.check_sidecar(result, target, origin, suffix["f5_expected_sha256"])
                        self.assertEqual((payload["modo"], payload["modo_solicitado"], payload["workflow_sha"]),
                                         (expected, mode, revisions["workflow"]))
                        self.assertEqual(payload["decision_cut_s"], cut+10)
                        self.assertEqual(set(payload["origem"]["arquivos"]),
                                         {"radar.json" if expected == "FULL" else "pulso_privado.json"})
                    result = result["legado"]
                else:
                    self.assertFalse(target.exists())
                self.assertEqual({x.name for x in origin.parent.iterdir()},
                                 ({origin.name} if origin.exists() else set()) | ({target.name} if side else set()))
                files = {p.name: p.read_bytes() for p in origin.iterdir() if p.name != DB} if origin.is_dir() else {}
                database = (origin/DB).read_bytes() if (origin/DB).is_file() else None
                projection = fixture.sqlite_projection(origin/DB) if database is not None and restored is None else None
                current_proof = None
                if scenario == "FULL_opt_in":
                    with patch.object(fixture, "ENGINE", PIN):
                        current_proof = fixture.receipt(origin)
                if not error and enabled and reason is not None:
                    self.assertEqual(json.loads(files[fixture.delivery.MANIFEST])["motivo_modo"], reason)
            pair.append(dict(result=result, error=thrown, files=files, sqlite=database, projection=projection,
                             proof=current_proof, calls=sorted(source.calls), ticks=source.ticks, counts=domains,
                             clock=clock.call_count, effects=dict(Counter(effect_snapshot())-Counter(effects)),
                             engine_calls=dict(Counter(call_snapshot())-Counter(calls_before)),
                             payload=payload, side=side, seconds=seconds))
        left, right = pair
        for key in ("result", "error", "files", "projection", "calls", "ticks", "counts", "proof"):
            self.assertEqual(left[key], right[key], key)
        if restored is not None:
            self.assertEqual((left["sqlite"], right["sqlite"]), (restored, restored))
        if not error:
            coverage, code = left["result"]
            self.assertEqual(code, status)
            self.assertEqual(len(left["calls"]), 30 if expected == "PULSE" else 45)
            self.assertEqual((left["ticks"], left["counts"]["portfolio"]), (1, 1))
            if status == 0:
                count = 30 if expected == "PULSE" else 25
                self.assertEqual((coverage["spot"], coverage["spot_esperado"]), (count, count))
            required_files = set(fixture.delivery.PULSE_FILES if expected == "PULSE" else fixture.delivery.FULL_FILES)
            if enabled:
                required_files.add(fixture.delivery.MANIFEST)
                if expected == "FULL" and status == 0:
                    required_files.add(fixture.delivery.CONTEXT)
            self.assertEqual(set(left["files"]), required_files)
            if expected == "PULSE":
                self.assertTrue(all(left["counts"][name] == 0 for name in fixture.FULL_ONLY))
                rows = right["payload"]["series"]
                self.assertEqual(sum(row["motivo"] == "NA_NAO_COLETADO" for row in rows), 15)
                self.assertTrue(all(row["known_at_s"] == cut+10 for row in rows if row["identity"]["period"] == "4h"))
            if right["payload"]:
                self.assertEqual(right["clock"], (5 if expected == "PULSE" else 20)+1)
        elif scenario == "PULSE_invalid":
            self.assertEqual((right["calls"], right["ticks"], right["counts"]["portfolio"], right["clock"]), ([], 0, 0, 0))
            self.assertEqual(right["files"], {})
        if not enabled:
            self.assertEqual(other_imports(), external)
            self.assertEqual(right["clock"], 0)
        props = dict(scenario=scenario, counts=left["counts"], candles=len(left["calls"]), ticks=left["ticks"],
                     callback=left["counts"]["portfolio"], error=left["error"], legacy_result=left["result"],
                     clocks=[left["clock"], right["clock"]], timings=[left["seconds"], right["seconds"]],
                     effects=[left["effects"], right["effects"]], engine_calls=[left["engine_calls"], right["engine_calls"]],
                     files={key: measured(raw) for key, raw in left["files"].items()},
                     sqlite_projection=measured(canonical(left["projection"])) if left["projection"] else None,
                     sqlite_restored=measured(restored) if restored is not None else None,
                     sidecar=measured(right["side"]) if right["side"] else None,
                     clock_cut=right["payload"]["decision_cut_s"] if right["payload"] else None,
                     series_coverage=right["payload"]["cobertura"] if right["payload"] else None)
        print("G2B_PARITY "+json.dumps(props, sort_keys=True), flush=True)
        return left["proof"], left["sqlite"]

    def test_J02_default_identity_errors_and_disabled_parity(self):
        args = (object(), CUT, SETTINGS, SyntheticSpot())
        options = dict(portfolio=object(), revisions=REV, permissions=("fixture",))
        obj = object()
        with patch.object(f5_integration, "collect_f5_local", return_value=obj) as spy:
            self.assertIs(subject.collect_f5_private(*args, **options), obj)
            spy.assert_called_once()
            self.assertTrue(all(one is two for one, two in zip(args, spy.call_args.args)))
            self.assertTrue(all(spy.call_args.kwargs[key] is item for key, item in options.items()))
        failure = RuntimeError("synthetic failure")
        with patch.object(f5_integration, "collect_f5_local", side_effect=failure) as spy:
            with self.assertRaises(RuntimeError) as caught:
                subject.collect_f5_private(*args, **options)
            self.assertIs(caught.exception, failure)
            spy.assert_called_once()
        for opts in (dict(f5_enabled=1), dict(f5_clock=lambda: CUT), dict(f5_policy=b"{}"), dict(f5_directory="x"),
                     dict(f5_expected_sha256="0"*64)):
            with self.subTest(option=next(iter(opts))), patch.object(f5_integration, "collect_f5_local") as spy:
                with self.assertRaisesRegex(ValueError, "^F5_PARAMETROS_INVALIDOS$"):
                    subject.collect_f5_private(*args, **options, **opts)
                spy.assert_not_called()
        self.compare("FULL_disabled", enabled=False)
        self.assertEqual(other_imports(), set())

    def test_J03_policy_schema_hash_paths_before_effects(self):
        base = policy()
        with runtime_section(), TemporaryDirectory(dir=SANDBOX) as tmp:
            origin = Path(tmp)/"legado"
            clock = Mock()
            good = opt(origin, clock=clock)
            changes = []
            for field, value in (("scope", "live"), ("engine_sha", "0"*40), ("workflow_sha", "0"*40),
                                 ("run_id", 43), ("market_cut_s", CUT-1), ("issued_at_s", True),
                                 ("valid_until_s", CUT), ("extra", SENTINEL)):
                reason = ("IDENTIDADE_DIVERGENTE" if field in ("engine_sha", "workflow_sha", "run_id", "market_cut_s")
                          else "F5_PARAMETROS_INVALIDOS")
                changes.append((field, opt(origin, value=base | {field: value}, clock=clock), {}, reason))
            for field, value in (("rights_use", 1), ("rights_export", "True"), ("kraken", "permitido")):
                changes.append((field, opt(origin, value=base | {"quality": base["quality"] | {field: value}},
                                           clock=clock), {}, "F5_PARAMETROS_INVALIDOS"))
            first = base["series"][0]
            for label, values, reason in (
                ("missing", base["series"][1:], "F5_PARAMETROS_INVALIDOS"),
                ("duplicate", [first, *base["series"][:-1]], "IDENTIDADE_DIVERGENTE"),
                ("quote", [first | {"identity": first["identity"] | {"quote": "USD"}}, *base["series"][1:]],
                 "IDENTIDADE_DIVERGENTE"),
            ):
                changes.append((label, opt(origin, value=base | {"series": values}, clock=clock), {}, reason))
            for label, raw in (("spaces", good["f5_policy"]+b" "), ("duplicate key", b'{"a":1,"a":2}'),
                               ("NaN", b'{"a":NaN}')):
                changes.append((label, opt(origin, raw=raw, clock=clock), {}, "F5_PARAMETROS_INVALIDOS"))
            changes.extend((
                ("rebind", opt(origin, value=base | {"valid_until_s": CUT+40}, expected=good["f5_expected_sha256"],
                               clock=clock), {}, "HASH_DIVERGENTE"),
                ("alias", good | {"f5_directory": origin}, {}, "F5_PARAMETROS_INVALIDOS"),
                ("parent", good | {"f5_directory": origin/"fase5-42"}, {}, "F5_PARAMETROS_INVALIDOS"),
                ("basename", good | {"f5_directory": origin.parent/"fase5-43"}, {}, "F5_PARAMETROS_INVALIDOS"),
                ("legacy disabled", good, {"enabled": False}, "F5_PARAMETROS_INVALIDOS"),
            ))
            for case, args, changes_to_legacy, reason in changes:
                with self.subTest(case=case), patch.object(f5_integration, "collect_f5_local") as spy:
                    legacy = dict(portfolio=Mock(), enabled=True, run_id=42, revisions=REV) | changes_to_legacy
                    with self.assertRaisesRegex(ValueError, f"^{reason}$"):
                        subject.collect_f5_private(origin, CUT, SETTINGS, SyntheticSpot(), **legacy, **args)
                    spy.assert_not_called()
                    clock.assert_not_called()
                    self.assertEqual(list(Path(tmp).iterdir()), [])
            candidate = good["f5_directory"]
            original_mode = subject._path_mode
            with patch.object(subject, "_path_mode", side_effect=lambda p: S_IFLNK if p == origin else original_mode(p)):
                with self.assertRaisesRegex(ValueError, "^F5_PARAMETROS_INVALIDOS$"):
                    subject._paths(origin, candidate, 42)

    def test_J04_same_source_object_capture_clock_and_conflict(self):
        rows = snapshot("1d", [100]*250, opened=True)
        clock = Mock(return_value=CUT+10)
        for market in MARKETS:
            with self.subTest(market=market):
                clock.reset_mock()
                proxy, source, _ = capture(rows, clock=clock, market=market)
                returned = proxy.candles(market, "1d", 250, CUT, False)
                self.assertIs(returned, rows)
                source.candles.assert_called_once_with(market, "1d", 250, CUT, False)
                status, known, copied = proxy.snapshot()[market, "1d"]
                self.assertEqual((status, known, len(copied)), (None, CUT+10, 250))
                self.assertEqual(copied[-1][5], 100)
                clock.assert_called_once_with()
                self.assertIs(proxy.price_ticks(), source.price_ticks.return_value)
                source.price_ticks.assert_called_once_with()
                self.assertIs(proxy.candles(market, "1d", 250, CUT), rows)
                self.assertEqual(proxy.snapshot()[market, "1d"][0], "NA_CONFLITO")
        for case, data, stamp, expected in (
            ("future market", [replace(rows[-1], closed=True)], CUT+100000, "NA_CAUSALIDADE"),
            ("future known", rows, rows[-2].end-1, "NA_CAUSALIDADE"),
            ("open past", [replace(rows[-2], closed=False)], CUT+10, "NA_INVALIDO"),
            ("unordered", rows[::-1], CUT+10, "NA_INVALIDO"),
            ("undefined", rows, None, "NA_RELOGIO"),
            ("bad type", rows, True, "NA_RELOGIO"),
        ):
            with self.subTest(case=case):
                proxy, _, _ = capture(data, clock=lambda: stamp)
                self.assertIs(proxy.candles(BTC, "1d", 250, CUT), data)
                self.assertEqual(proxy.snapshot()[BTC, "1d"][0], expected)
        proxy, source, _ = capture(rows)
        error = MarketError(SENTINEL)
        source.candles.side_effect = error
        with self.assertRaises(MarketError) as caught:
            proxy.candles(BTC, "1d", 250, CUT)
        self.assertIs(caught.exception, error)
        self.assertEqual(proxy.snapshot()[BTC, "1d"], ("NA_FONTE", None, ()))
        blocked = Mock(side_effect=AssertionError("unexpected clock"))
        proxy, source, _ = capture(rows, clock=blocked, value=policy(allow=False))
        for period in ("1h", "1d"):
            self.assertIs(proxy.candles(BTC, period, 250, CUT), rows)
        self.assertEqual(proxy.snapshot(), {})
        self.assertEqual(source.candles.call_count, 2)
        blocked.assert_not_called()

    def test_J05_runtime_full_opt_in_parity(self):
        proof, database = self.compare("FULL_opt_in")
        self.assertEqual(proof.origin["motor_sha"], PIN)
        self.assertTrue(database.startswith(b"SQLite format 3\x00"))
        PrivateF5Tests.full = proof, database

    def test_J06_runtime_auto_and_forced_pulse_parity(self):
        proof, database = self.full
        original = deepcopy(proof)
        for requested in ("AUTO", "PULSE"):
            with self.subTest(requested=requested):
                self.compare(requested+"_to_PULSE", mode=requested, run=43, cut=fixture.NEW_CUT,
                             revisions=NEW, proof=proof, restored=database, expected="PULSE",
                             reason="CONTEXTO_VALIDO" if requested == "AUTO" else None)
                self.assertEqual(proof, original)

    def test_J07_fallback_and_runtime_error_parity(self):
        proof, _ = self.full
        invalid = replace(proof, manifest_sha256="0"*64)
        for value, reason in ((None, "SEM_CONTEXTO"), (invalid, "EVIDENCIA_INVALIDA")):
            with self.subTest(fallback=reason):
                self.compare("AUTO_"+reason, mode="AUTO", run=43, cut=fixture.NEW_CUT, revisions=NEW, proof=value,
                             reason=reason)
        self.compare("PULSE_invalid", mode="PULSE", run=43, cut=fixture.NEW_CUT, revisions=NEW, proof=invalid,
                     error=(ValueError, "^EVIDENCIA_INVALIDA$"))
        self.compare("provider_error", override={"collect_kraken": RuntimeError("fixture provider error")},
                     error=(RuntimeError, "^fixture provider error$"))
        self.compare("file_error", error=(OSError, "synthetic storage full"), file_error=True)
        self.compare("legacy_status_nonzero", override={"dominance": dict(estado="CALCULADO", metodologia="fixture",
                     amostras=1, observado_em_utc=utc_text(CUT), motivo="fixture")}, status=1)

    def test_J08_binding_rejects_principal_and_isolates_optional(self):
        for case in ("run", "cut", "requested", "mode", "status", "motor", "workflow", "entry",
                     "report bytes", "symlink", "oversize", "noncanonical"):
            with self.subTest(case=case), runtime_section(), TemporaryDirectory(dir=SANDBOX) as tmp:
                origin = Path(tmp)/"legado"
                manifest, main = original_files(origin)
                file = origin/fixture.delivery.MANIFEST
                if case in ("run", "cut", "requested", "mode", "status"):
                    key, value = {"run": ("run_id", 43), "cut": ("referencia_utc", "2000-01-01T00:00:00Z"),
                                  "requested": ("modo_solicitado", "AUTO"), "mode": ("modo", "PULSE"),
                                  "status": ("status_coleta", 1)}[case]
                    manifest[key] = value
                elif case in ("motor", "workflow"):
                    manifest["revisoes"] = REV | {case: "0"*40}
                elif case == "entry":
                    manifest["arquivos"][main]["sha256"] = "0"*64
                elif case == "report bytes":
                    (origin/main).write_bytes((origin/main).read_bytes()+b" ")
                file.write_bytes(canonical(manifest)+(b" " if case == "noncanonical" else b""))
                raw = (origin/main).read_bytes()
                lstat = Path.lstat
                with ExitStack() as stack:
                    if case == "symlink":
                        stack.enter_context(patch.object(Path, "lstat", autospec=True, side_effect=lambda path: (
                            Mock(st_mode=S_IFLNK) if path == origin/main else lstat(path))))
                    if case == "oversize":
                        stack.enter_context(patch.object(fixture.delivery, "MAX_RADAR_BYTES", len(raw)-1))
                    forbidden = stack.enter_context(patch.object(subject, "_quality", side_effect=AssertionError))
                    result, opts = self.fake(origin)
                forbidden.assert_not_called()
                self.fail_sidecar(result, "VINCULO_INVALIDO", opts["f5_directory"])
                self.assertEqual((origin/main).read_bytes(), raw)
                self.assertEqual(file.read_bytes(), canonical(manifest)+(b" " if case == "noncanonical" else b""))
        for failure in ("missing", "invalid", "limit"):
            with self.subTest(optional=failure), runtime_section(), TemporaryDirectory(dir=SANDBOX) as tmp:
                origin = Path(tmp)/"legado"
                manifest, main = original_files(origin)
                if failure == "missing":
                    (origin/"coinalyze.json").unlink()
                elif failure == "invalid":
                    (origin/"coinalyze.json").write_bytes(b'{"a":1,"a":2}')
                    manifest["arquivos"]["coinalyze.json"] = measured((origin/"coinalyze.json").read_bytes())
                    (origin/fixture.delivery.MANIFEST).write_bytes(canonical(manifest))
                else:
                    raw = b" "*(2*1024**2+1)
                    (origin/"coinalyze.json").write_bytes(raw)
                result, opts = self.fake(origin, value=policy(providers=True))
                payload, _ = self.check_sidecar(result, opts["f5_directory"], origin, opts["f5_expected_sha256"])
                self.assertEqual(payload["qualidade"]["fontes"], {"coinalyze": "NA_LIMITE" if failure == "limit"
                                 else "NA_VINCULO_INVALIDO", "kraken": "AVALIADO"})
                self.assertEqual(set(payload["origem"]["arquivos"]), {main, "kraken.json"})

    def test_J09_permissions_no_clock_copy_or_quality_read(self):
        for field, denied in (("rights_use", False), ("rights_export", None), ("rights_use", None),
                              ("rights_export", False)):
            with self.subTest(field=field, denied=denied):
                p = policy()
                item = next(r for r in p["series"] if r["identity"] == identity(BTC, "1d"))
                item[field] = denied
                rows = snapshot("1d", [100])
                clock = Mock(side_effect=AssertionError)
                proxy, _, _ = capture(rows, value=p, clock=clock)
                self.assertIs(proxy.candles(BTC, "1d", 250, CUT), rows)
                self.assertEqual(proxy.snapshot(), {})
                clock.assert_not_called()
        with runtime_section(), TemporaryDirectory(dir=SANDBOX) as tmp:
            origin = Path(tmp)/"legado"
            original_files(origin)
            value = policy(allow=False, providers=True)
            clock = Mock(return_value=CUT+20)
            with patch.object(subject, "_bounded", wraps=subject._bounded) as reads, patch.object(
                    f5_integration, "quality_checked", side_effect=AssertionError) as quality:
                result, opts = self.fake(origin, value=value, clock=clock)
            quality.assert_not_called()
            clock.assert_called_once_with()
            self.assertEqual([call.args[0].name for call in reads.call_args_list],
                             [fixture.delivery.MANIFEST, "radar.json", SIDECAR])
            payload, _ = self.check_sidecar(result, opts["f5_directory"], origin, opts["f5_expected_sha256"])
            self.assertEqual(payload["qualidade"]["motivo"], "NA_DIREITO_PENDENTE")
            self.assertTrue(all(row["motivo"] == "NA_DIREITO_PENDENTE" and row["input_sha256"] is None
                                for row in payload["series"]))

    def evaluate(self, period, rows, *, decision=CUT+20, clock=None):
        proxy, _, entry = capture(rows, period, clock=clock)
        proxy.candles(BTC, period, 250, CUT)
        return subject._series(entry, proxy.snapshot()[BTC, period], CUT, decision, "FULL", canonical)

    def test_J10_composition_exact_independent_math_and_clocks(self):
        from crypto_radar import f5_complement, f5_technical

        for period, rows in (
            ("1d", snapshot("1d", [100]*250, opened=True)),
            ("4h", snapshot("4h", [100]*20+[115], high=110, low=90)[:-1]
             +[replace(snapshot("4h", [115], high=120, low=90)[0], open=100)]),
            ("1w", snapshot("1w", [100, 90, 80])),
            ("1M", snapshot("1M", [100, 90, 80])),
        ):
            with self.subTest(period=period), patch.object(f5_technical, "technical_snapshot",
                    wraps=f5_technical.technical_snapshot) as l1, patch.object(f5_complement, "technical_context",
                    wraps=f5_complement.technical_context) as l6:
                clock = Mock(return_value=CUT+10)
                result = self.evaluate(period, rows, clock=clock)
                clock.assert_called_once_with()
                l6.assert_called_once()
                expected = [{key: getattr(row, key) for key in
                             ("start", "end", "open", "high", "low", "close", "volume", "closed")}
                            for row in rows if row.closed]
                self.assertEqual(result["input_sha256"], measured(canonical(expected))["sha256"])
                self.assertEqual((result["known_at_s"], result["n_fechados"], result["motivo"]),
                                 (CUT+10, len(expected), None))
                f6 = result["tecnica_l6"]["campos"]
                if period in ("1d", "4h"):
                    l1.assert_called_once_with(expected, market=BTC, period=period, as_of=CUT,
                                               known_at=CUT+10, decision_cut=CUT+20)
                else:
                    l1.assert_not_called()
                    self.assertIsNone(result["tecnica_l1"])
                    self.assertEqual(tuple(f6[k]["valor"] for k in
                                           ("streak_down_count", "streak_down_censored", "drawdown_close_pct")),
                                     ("2", "1", "-20"))
                if period == "1d":
                    f1 = result["tecnica_l1"]["campos"]
                    self.assertEqual(tuple(f1[k]["valor"] for k in ("atr", "natr", "bb_media", "bb_largura_pct")),
                                     (2, 2, 100, 0))
                    self.assertEqual((f1["bb_percent_b"]["valor"], f1["bb_percent_b"]["motivo"]), (None, "NA_SIGMA_ZERO"))
                    self.assertEqual(tuple(f6[k]["valor"] for k in ("ema200", "ema_distance_pct", "ema_slope_5_pct",
                                                                    "drawdown_close_pct", "drawdown_high_pct")),
                                     (100, 0, 0, "0", "-0.990099009900990099009901"))
                if period == "4h":
                    self.assertEqual(f6["donchian_position"]["valor"], "1.25")
                    self.assertEqual(f6["donchian_position"]["known_at_s"], CUT+10)
                print("G2B_SERIES "+json.dumps({"period": period, "known_at_s": result["known_at_s"],
                                               "sha256": result["input_sha256"], "rows": result["n_fechados"]},
                                              sort_keys=True), flush=True)

    def test_J11_precision_gaps_warmups_and_module_failures(self):
        from crypto_radar import f5_complement, f5_technical

        price = 0.1234567890123
        result = self.evaluate("1d", snapshot("1d", [price]))
        self.assertEqual((result["motivo"], result["tecnica_l6"], result["estado"]),
                         ("NA_PRECISAO_L6", None, "AVALIADO_SINTETICO"))
        self.assertEqual(result["tecnica_l1"]["n_tail"], 1)
        result = self.evaluate("1M", snapshot("1M", [price]))
        self.assertEqual((result["estado"], result["motivo"], result["n_fechados"]),
                         ("NA", "NA_PRECISAO_L6", None))
        exact = self.evaluate("1d", snapshot("1d", [1e-12], high=1e-12, low=1e-12))
        self.assertEqual(exact["tecnica_l6"]["campos"]["peak_close"]["valor"], "0.000000000001")
        for n in (199, 200, 205):
            with self.subTest(warmup=n):
                result = self.evaluate("1d", snapshot("1d", [100]*n))
                f6 = result["tecnica_l6"]["campos"]
                self.assertEqual(f6["ema200"]["valor"], 100 if n >= 200 else None)
                self.assertEqual(f6["ema_slope_5_pct"]["valor"], 0 if n >= 205 else None)
        data = snapshot("1d", [100]*205)
        gap = self.evaluate("1d", data[:-2]+data[-1:])
        self.assertEqual(gap["tecnica_l6"]["tail_stop"], "LACUNA")
        self.assertEqual(self.evaluate("1d", data[:-1])["tecnica_l6"]["tail_count"], 0)
        for case, expect, state in (("l1", "NA_MODULO_L1", "AVALIADO_SINTETICO"),
                                    ("l6", "NA_MODULO_L6", "AVALIADO_SINTETICO"), ("both", "NA_MODULOS", "NA")):
            with self.subTest(failure=case), ExitStack() as stack:
                if case in ("l1", "both"):
                    stack.enter_context(patch.object(f5_technical, "technical_snapshot", side_effect=ValueError(SENTINEL)))
                if case in ("l6", "both"):
                    stack.enter_context(patch.object(f5_complement, "technical_context", side_effect=ArithmeticError(SENTINEL)))
                result = self.evaluate("1d", snapshot("1d", [100]))
                self.assertEqual((result["motivo"], result["estado"]), (expect, state))
                self.assertNotIn(SENTINEL, canonical(result).decode())
        with patch.object(f5_complement, "technical_context", side_effect=ValueError(SENTINEL)):
            self.assertEqual(self.evaluate("1M", snapshot("1M", [100]))["motivo"], "NA_MODULO_L6")
        with patch.object(f5_complement, "technical_context", side_effect=RuntimeError("unexpected sentinel")):
            with self.assertRaisesRegex(RuntimeError, "^unexpected sentinel$"):
                self.evaluate("1d", snapshot("1d", [100]))

    def test_J12_quality_binding_r1_and_pulse_reference_not_invented(self):
        hist = history()
        line = hist["mercados"][BTC]["periodos"]["1d"]
        line["fonte_nativa"].update(autorizacao="PENDENTE", http=429)
        hist["mercados"][BTC]["periodos"]["4h"]["coinalyze"]["estado_paridade"] = SENTINEL
        for mode in ("FULL", "PULSE"):
            with self.subTest(effective=mode), runtime_section(), TemporaryDirectory(dir=SANDBOX) as tmp:
                origin = Path(tmp)/"legado"
                original_files(origin, requested=mode, mode=mode, operational=hist)
                with patch.object(f5_integration, "quality_checked", wraps=f5_integration.quality_checked) as spy:
                    result, opts = self.fake(origin, value=policy(providers=True), mode=mode)
                spy.assert_called_once()
                r, raw = self.check_sidecar(result, opts["f5_directory"], origin, opts["f5_expected_sha256"])
                quality = r["qualidade"]
                self.assertEqual((quality["estado"], quality["known_at_s"]), ("AVALIADO_SINTETICO", CUT+10))
                self.assertNotIn(SENTINEL, raw.decode())
                historical = quality["valor"]["historico"]
                if mode == "FULL":
                    self.assertEqual((len(historical["linhas"]), historical["inventario_certificado"]), (35, False))
                    rows = {row["periodo"]: row for row in historical["linhas"] if row["market"] == BTC}
                    self.assertEqual(rows["1d"]["fonte_nativa"]["motivos"],
                                     ["DIREITO_PENDENTE", "HTTP", "INDETERMINADO"])
                    self.assertEqual(rows["4h"]["janela_minima"], "COMPLETO")
                else:
                    self.assertEqual(historical, dict(estado="NAO_AVALIADO", referencia=None, esperados=None,
                                                      exportados=None, ausentes=None, linhas=[]))

    def test_J13_caps_and_clock_boundaries(self):
        with runtime_section(), TemporaryDirectory(dir=SANDBOX) as tmp:
            origin = Path(tmp)/"legado"
            opts = opt(origin, raw=b"a"*(64*1024+1))
            with patch.object(f5_integration, "collect_f5_local") as spy:
                with self.assertRaisesRegex(ValueError, "^LIMITE_EXCEDIDO$"):
                    subject.collect_f5_private(origin, CUT, SETTINGS, SyntheticSpot(), portfolio=Mock(),
                                               enabled=True, run_id=42, revisions=REV, **opts)
                spy.assert_not_called()
            original_files(origin)
            for label, stamp, reason in (("expiry equality", CUT+30, "POLITICA_EXPIRADA"),
                                          ("before market", CUT-1, "VINCULO_INVALIDO"),
                                          ("bad clock", None, "VINCULO_INVALIDO")):
                with self.subTest(clock=label):
                    result, opts = self.fake(origin, clock=lambda: stamp)
                    self.fail_sidecar(result, reason, opts["f5_directory"])
            for cap in ("_CAPTURE_CAP", "_SIDECAR_CAP"):
                with self.subTest(cap=cap), patch.object(subject, cap, 1):
                    result, opts = self.fake(origin)
                    self.fail_sidecar(result, "LIMITE_EXCEDIDO", opts["f5_directory"])
        for count, opened in ((251, False), (251, True)):
            with self.subTest(closed=count, opened=opened):
                self.assertEqual(self.evaluate("1d", snapshot("1d", [100]*count, opened=opened))["motivo"], "NA_LIMITE")
        for cap in (32*1024, 512*1024, 4*1024**2):
            with self.subTest(exact_byte_cap=cap):
                self.assertEqual(subject._check_cap(b"x"*cap, cap)[0], 120)
                with self.assertRaisesRegex(ValueError, "^LIMITE_EXCEDIDO$"):
                    subject._check_cap(b"x"*(cap+1), cap)
        with patch.object(subject, "_SERIES_CAP", 1):
            self.assertEqual(self.evaluate("1d", snapshot("1d", [100]))["motivo"], "NA_LIMITE")
        self.assertEqual(self.evaluate("1d", snapshot("1d", [100]), clock=lambda: CUT+21)["motivo"], "NA_CAUSALIDADE")
        zero = self.evaluate("1d", [])
        self.assertEqual((zero["n_fechados"], zero["estado"]), (0, "AVALIADO_SINTETICO"))

    def test_J14_write_failure_readback_and_determinism(self):
        from crypto_radar import storage

        for case in ("preexisting", "write", "readback"):
            with self.subTest(case=case), runtime_section(), TemporaryDirectory(dir=SANDBOX) as tmp:
                origin = Path(tmp)/"legado"
                original_files(origin)
                old = {p.name: p.read_bytes() for p in origin.iterdir()}
                opts = opt(origin)
                target = opts["f5_directory"]
                if case == "preexisting":
                    target.mkdir()
                    (target/SIDECAR).write_bytes(b"third-party sentinel")
                    with patch.object(f5_integration, "collect_f5_local") as spy:
                        with self.assertRaisesRegex(ValueError, "^F5_PARAMETROS_INVALIDOS$"):
                            subject.collect_f5_private(origin, CUT, SETTINGS, SyntheticSpot(), portfolio=Mock(),
                                                       enabled=True, run_id=42, revisions=REV, **opts)
                        spy.assert_not_called()
                    self.assertEqual((target/SIDECAR).read_bytes(), b"third-party sentinel")
                else:
                    real_read = subject._bounded
                    with patch.object(storage, "write_bytes", side_effect=OSError(SENTINEL)
                                      if case == "write" else storage.write_bytes) as writer, patch.object(
                            subject, "_bounded", side_effect=lambda path, cap: (
                                b"invalid readback" if path.name == SIDECAR and case == "readback" else real_read(path, cap))):
                        result, _ = self.fake(origin)
                    writer.assert_called_once()
                    self.fail_sidecar(result, "FALHA_ESCRITA", target)
                self.assertEqual({p.name: p.read_bytes() for p in origin.iterdir()}, old)
        contents = []
        for _ in range(2):
            with runtime_section(), TemporaryDirectory(dir=SANDBOX) as tmp:
                origin = Path(tmp)/"legado"
                original_files(origin)
                result, opts = self.fake(origin)
                _, raw = self.check_sidecar(result, opts["f5_directory"], origin, opts["f5_expected_sha256"])
                contents.append(raw)
        self.assertEqual(contents[0], contents[1])

    def test_J15_privacy_effects_and_authentic_calls(self):
        from crypto_radar import f5_complement, f5_technical

        with runtime_section(), TemporaryDirectory(dir=SANDBOX) as tmp:
            origin = Path(tmp)/"legado"
            original_files(origin)
            value = policy(providers=True)
            rows = snapshot("1d", [100]*250)
            original = deepcopy(rows)
            opts = opt(origin, value=value, clock=Mock(side_effect=[CUT+10, CUT+20]))
            legacy = ({"status": "synthetic"}, 0)
            source = Mock()
            source.candles.return_value = rows
            portfolio = Mock(return_value={"proof": SENTINEL})

            def fake_legacy(path, cut, settings, wrapped, **kwargs):
                self.assertIs(kwargs["portfolio"], portfolio)
                self.assertIs(wrapped.candles(BTC, "1d", 250, CUT), rows)
                kwargs["portfolio"](cut)
                return legacy

            before = call_snapshot()
            with patch.object(f5_integration, "collect_f5_local", side_effect=fake_legacy) as flow, patch.object(
                    f5_integration, "quality_checked", wraps=f5_integration.quality_checked) as q, patch.object(
                    f5_technical, "technical_snapshot", wraps=f5_technical.technical_snapshot) as l1, patch.object(
                    f5_complement, "technical_context", wraps=f5_complement.technical_context) as l6:
                result = subject.collect_f5_private(origin, CUT, SETTINGS, source, portfolio=portfolio, enabled=True,
                                                    run_id=42, revisions=REV, **opts)
            for spy in (flow, q, l1, l6):
                spy.assert_called_once()
            source.candles.assert_called_once_with(BTC, "1d", 250, CUT, True)
            portfolio.assert_called_once_with(CUT)
            self.assertIs(result["legado"], legacy)
            self.assertEqual(rows, original)
            payload, raw = self.check_sidecar(result, opts["f5_directory"], origin, opts["f5_expected_sha256"])
            self.assertEqual([row["known_at_s"] for row in payload["series"] if row["n_fechados"]], [CUT+10])
            self.assertEqual(payload["decision_cut_s"], CUT+20)
            self.assertEqual(payload["bloqueados"], dict.fromkeys(("L3", "L4", "L5", "MS08"),
                                                                   "NA_FONTE_NAO_AUTORIZADA") |
                             {"D16": "EXTERNO_NAO_AVALIADO"})
            delta = Counter(call_snapshot())-Counter(before)
            self.assertNotIn("prohibited_f5", delta)
            for marker in (SENTINEL, '"score"', '"carteira_simulada"', '"proof"', '"raw"', '"ATUAL"', '"volume"'):
                with self.subTest(forbidden="sentinel" if marker == SENTINEL else marker):
                    self.assertNotIn(marker, raw.decode())

    def test_J16_guard_effects_and_scope(self):
        calls = call_snapshot()
        effects = effect_snapshot()
        # Disabled option errors must not touch path or even consult the fake clock.
        spy = Mock(side_effect=AssertionError)
        with patch.object(subject, "_paths", side_effect=AssertionError):
            with self.assertRaisesRegex(ValueError, "^F5_PARAMETROS_INVALIDOS$"):
                subject.collect_f5_private(object(), CUT, SETTINGS, object(), portfolio=Mock(), f5_clock=spy)
        spy.assert_not_called()
        self.assertEqual(effect_snapshot(), effects)
        self.assertNotIn("prohibited_f5", calls)
        self.assertNotIn("network_get_json", calls)


def load_tests(loader, standard_tests, pattern):
    return isolated_suite("g2b", standard_tests)
