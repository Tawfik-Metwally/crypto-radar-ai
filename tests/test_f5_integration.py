"""Synthetic DEC-230/231 controls. No legacy suite is executed."""

from collections import Counter
from contextlib import ExitStack
from copy import deepcopy
from dataclasses import replace
from datetime import datetime, timezone
from decimal import Context, Decimal, ROUND_HALF_EVEN, localcontext
from hashlib import sha256
from inspect import signature
import json
from pathlib import Path
import sys
from time import perf_counter
import unittest
from unittest.mock import Mock, patch

from crypto_radar import f5_integration as subject
from test_incremental_delivery import (CURRENT, FULL_ONLY, NEW_CUT, NEW_REVISIONS, REVISIONS, delivery,
                                       receipt, sqlite_projection, world)
from test_incremental_core import CUT, SETTINGS, SyntheticSpot
from f5_ci_harness import (SANDBOX, TemporaryDirectory, call_snapshot, effect_snapshot,
                           isolated_suite, require_child, runtime_section)

BASE = "c52bc305d83715179cb95bc1281385049da8324e"
D = 86400
BTC = "BINANCE:BTCUSDT"
HISTORICAL = ("5m", "15m", "30m", "1h", "2h", "4h", "1d")
WIDTHS = dict(zip(HISTORICAL, (300, 900, 1800, 3600, 7200, 14400, 86400)))
MARKETS = ("BITSTAMP:BTCUSD", BTC, "BINANCE:ETHUSDT", "BINANCE:PENDLEUSDT", "BINANCE:FETUSDT")
DB = "historico.sqlite3"
PREVIEW_KEYS = {"versao", "escopo", "autorizacao_operacional", "exportacao_autorizada", "estado", "origin_id",
                "identity", "market_cut_s", "decision_cut_s", "known_at_s", "input_sha256", "qualidade",
                "tecnica_l1", "tecnica_l6", "plano"}
MODULES = ("qualidade", "tecnica_l1", "tecnica_l6", "plano")


def canonical(value):
    """Independent fixture encodings, without invoking candidate functions."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False, ensure_ascii=False).encode("utf-8")


def digest(value):
    return sha256(value).hexdigest()


def formatted_ratio(n, d):
    with localcontext(Context(prec=24, rounding=ROUND_HALF_EVEN)):
        return format(Decimal(n)/Decimal(d), "f")


def q_options(as_of=24*D, *, mode="FULL"):
    return dict(mode=mode, as_of=as_of, technical={"atualizados": 45, "esperados": 45},
                operational=None, coinalyze=None, kraken=None, permissions={}, reference=None)


def q_fixture(n=250, *, alternative=False):
    options = q_options()
    markets = {}
    for market in MARKETS:
        native_name = "Bitstamp" if market.startswith("BITSTAMP:") else "Binance"
        periods = {}
        for period in HISTORICAL:
            end = options["as_of"] // WIDTHS[period] * WIDTHS[period]
            common = dict(recebidos=n, fechados=n, ultimo_fim_utc=end, atraso_fechamento_segundos=0,
                          lacunas=0, candles_ausentes=0, invalidos=0, conflitos=0, autorizacao="AUTORIZADA", http=200)
            periods[period] = dict(exportado=True, fonte_exportada="Coinalyze" if alternative else native_name,
                                   fonte_nativa=dict(common, fonte=native_name, estado_validacao="NORMALIZADO"),
                                   coinalyze=dict(common, fonte="Coinalyze", estado_validacao="VALIDADO",
                                                  estado_paridade="IDÊNTICA"))
        markets[market] = {"periodos": periods}
    options["operational"] = {"mercados": markets, "exportados": 35}
    return options


def q_row(options):
    return options["operational"]["mercados"][BTC]["periodos"]["1d"]


def output_line(result):
    return next(row for row in result["historico"]["linhas"] if row["market"] == BTC and row["periodo"] == "1d")


def epoch(year, month):
    return int(datetime(year, month, 1, tzinfo=timezone.utc).timestamp())


def series(period="1d", *, n=250, market=BTC):
    if market == "BITSTAMP:BTCUSD":
        identity = dict(market=market, source="BITSTAMP_SPOT_OHLC", product="BTC/USD", base="BTC", quote="USD",
                        period=period)
    else:
        product = market.split(":")[1]
        identity = dict(market=market, source="BINANCE_SPOT_KLINES", product=product, base=product[:-4],
                        quote="USDT", period=period)
    if period == "1M":
        bounds = [epoch(2024+i//12, 1+i%12) for i in range(n+1)]
    else:
        start, step = {"1d": (D, D), "4h": (D, 14400), "1w": (4*D, 7*D)}[period]
        bounds = [start+i*step for i in range(n+1)]
    last = bounds[-1]
    rows = [dict(identity=identity.copy(), start_s=start, end_s=end, known_at_s=last+10, closed=True,
                 open="100", high="101", low="99", close="100", volume="1")
            for start, end in zip(bounds, bounds[1:])]
    quality = q_options()
    del quality["as_of"]
    return dict(scope="G2A_SINTETICO_LOCAL", engine_sha=BASE, origin_id="synthetic-origin-1",
                identity=identity, market_cut_s=last, decision_cut_s=last+20, rights_use=True, observed_at_s=last+5,
                known_at_s=last+10, valid_until_s=last+30, candles=rows, quality=quality)


def bind(packet, raw=None):
    raw = canonical(packet) if raw is None else raw
    return raw, dict(expected_sha256=digest(raw), expected_origin=packet["origin_id"],
                     expected_identity=deepcopy(packet["identity"]), market_cut_s=packet["market_cut_s"],
                     decision_cut_s=packet["decision_cut_s"])


def show(packet, *, raw=None, **overrides):
    encoded, anchor = bind(packet, raw)
    return subject.preview_f5(encoded, **(anchor | overrides))


def modules_loaded():
    return {name for name in sys.modules if name.startswith("crypto_radar.f5_")} - {"crypto_radar.f5_integration"}


def delta(before, after):
    return dict(Counter(after) - Counter(before))


class IntegrationTests(unittest.TestCase):
    def setUp(self):
        require_child("g2a")

    def error(self, code, target, *args, **kwargs):
        with self.assertRaisesRegex(ValueError, f"^{code}$"):
            target(*args, **kwargs)

    def test_I01_canonical_anchor_and_pinned_inputs(self):
        sample = series()
        raw, anchor = bind(sample)
        # Expected raw and candle digests are frozen independently in the outer preflight.
        print("G2A_ANCHOR " + json.dumps(
            {"raw_sha256": digest(raw), "candles_sha256": digest(canonical(sample["candles"])),
             "bytes": len(raw), "origin": sample["origin_id"]}, sort_keys=True), flush=True)
        self.assertEqual(anchor["expected_identity"], sample["identity"])
        self.assertIsNot(anchor["expected_identity"], sample["identity"])
        self.assertEqual(len(sample["candles"]), 250)
        self.assertEqual(anchor["market_cut_s"], 251*D)
        self.assertNotIn("crypto_radar.f5_planner", modules_loaded())
        self.assertEqual(signature(subject.collect_f5_local), signature(delivery.collect_incremental_report))

    def test_I02_wrapper_delegation_identity_and_error(self):
        self.assertEqual(modules_loaded(), set())
        args = (object(), CUT, SETTINGS, SyntheticSpot())
        opts = dict(portfolio=object(), coinalyze_key=None, cmc_key=None, permissions=["synthetic"],
                    revisions=deepcopy(REVISIONS), mode="AUTO", enabled=True, run_id=41,
                    verified_full=object(), p04_scopes=["synthetic"])
        for raises in (False, True):
            with self.subTest(raises=raises):
                expected = RuntimeError("fixture_error") if raises else object()
                with patch.object(delivery, "collect_incremental_report",
                                  side_effect=expected if raises else None, return_value=expected) as spy:
                    if raises:
                        with self.assertRaises(RuntimeError) as captured:
                            subject.collect_f5_local(*args, **opts)
                        self.assertIs(captured.exception, expected)
                    else:
                        self.assertIs(subject.collect_f5_local(*args, **opts), expected)
                spy.assert_called_once_with(*args, **opts)
                self.assertTrue(all(item is given for item, given in zip(spy.call_args.args, args)))
                self.assertTrue(all(spy.call_args.kwargs[key] is value for key, value in opts.items()))
                self.assertEqual(modules_loaded(), set())
        with patch.object(delivery, "collect_incremental_report", wraps=delivery.collect_incremental_report) as real:
            self.error("INCREMENTAL_DESABILITADO", subject.collect_f5_local, *args, portfolio=opts["portfolio"],
                       mode="AUTO")
            real.assert_called_once()

    def case(self, target, directory, *, options, cut, restored, overrides, error, file_blocked):
        source = SyntheticSpot()
        if restored is not None:
            directory.mkdir()
            (directory/DB).write_bytes(restored)
        if file_blocked:
            directory.write_bytes(b"synthetic fixture collision")
        with world(cut, overrides=overrides) as calls:
            start = perf_counter()
            try:
                result = target(directory, cut, SETTINGS, source, portfolio=calls["portfolio"], **options)
                failure = None
            except (ValueError, RuntimeError, OSError) as exc:
                if error is None or type(exc) is not error[0]:
                    raise
                failure = (type(exc).__name__, exc.errno if isinstance(exc, OSError) else str(exc))
                self.assertEqual(failure[1], error[1])
                result = None
            else:
                self.assertIsNone(error)
            wall = perf_counter()-start
            domains = {name: mock.call_count for name, mock in calls.items()}
            if domains["portfolio"]:
                calls["portfolio"].assert_called_once_with(cut)
        names = sorted(path.name for path in directory.iterdir()) if directory.is_dir() else []
        data = {name: (directory/name).read_bytes() for name in names if name != DB}
        projection, db_bytes = None, None
        if DB in names:
            db_bytes = (directory/DB).read_bytes()
            if restored is None:
                projection = sqlite_projection(directory/DB)
        return dict(result=result, failure=failure, names=names, files=data, projection=projection, db=db_bytes,
                    calls=sorted(source.calls), ticks=source.ticks, domains=domains, wall=wall,
                    path_exists=directory.exists())

    def pair(self, scenario, *, options, cut=CUT, restored=None, overrides=None, error=None, file_blocked=False,
             ticks=1, candles=45, portfolio=1, mode=None, reason=None, enabled=True):
        # The only real I/O is inside two independent scratch directories.
        # All legacy provider/callback functions come from the authenticated world fixture.
        logging = []
        pairs = []
        existing = modules_loaded()
        for target in (delivery.collect_incremental_report, subject.collect_f5_local):
            before = effect_snapshot()
            with runtime_section(), TemporaryDirectory(dir=SANDBOX) as tmp:
                row = self.case(target, Path(tmp)/"out", options=options, cut=cut, restored=restored,
                                overrides=overrides, error=error, file_blocked=file_blocked)
                proof = receipt(Path(tmp)/"out") if scenario == "FULL_enabled" else None
            after = effect_snapshot()
            pairs.append((row, proof))
            logging.append({"effects": delta(before, after), "wall_s": row["wall"], "domains": row["domains"]})
            self.assertEqual(modules_loaded(), existing)
            self.assertEqual((len(row["calls"]), row["ticks"], row["domains"]["portfolio"]), (candles, ticks, portfolio))
        (baseline, proof), (wrapped, wrapped_proof) = pairs
        for key in ("result", "failure", "names", "files", "projection", "calls", "ticks", "domains", "path_exists"):
            self.assertEqual(wrapped[key], baseline[key], key)
        self.assertEqual(proof, wrapped_proof)
        if mode == "PULSE":
            self.assertEqual((baseline["db"], wrapped["db"]), (restored, restored))
            self.assertTrue(all(baseline["domains"][name] == 0 for name in FULL_ONLY))
            self.assertTrue(all(baseline["domains"][name] == 1 for name in CURRENT))
        if error:
            if not file_blocked and portfolio == 0:
                self.assertFalse(baseline["path_exists"])
            if not portfolio:
                self.assertFalse(any(baseline["domains"].values()))
            else:
                self.assertEqual(baseline["domains"]["collect_kraken"], 1)
            self.assertEqual(baseline["names"], [])
        else:
            expected_names = set(delivery.PULSE_FILES if mode == "PULSE" else delivery.FULL_FILES)
            if enabled:
                expected_names.add(delivery.MANIFEST)
                if mode == "FULL":
                    expected_names.add(delivery.CONTEXT)
            if mode == "FULL" or restored is not None:
                expected_names.add(DB)
            self.assertEqual(set(baseline["names"]), expected_names)
            coverage, status = baseline["result"]
            expected_spot = 30 if mode == "PULSE" else 25
            self.assertEqual((coverage["spot"], coverage["spot_esperado"], status), (expected_spot, expected_spot, 0))
            if mode == "FULL":
                self.assertEqual(len(baseline["projection"]),
                                 1 + int("swing_trade" in json.loads(baseline["files"]["radar.json"])))
                self.assertEqual(baseline["domains"]["build_report"], 1)
                self.assertEqual(baseline["domains"]["record_report"], 1)
            if enabled:
                raw = baseline["files"][delivery.MANIFEST]
                manifest = json.loads(raw)
                self.assertEqual(raw, canonical(manifest))
                self.assertEqual(manifest["modo"], mode)
                if reason is not None:
                    self.assertEqual(manifest["motivo_modo"], reason)
                self.assertEqual(manifest["arquivos"], {
                    name: {"sha256": digest(body), "bytes": len(body)}
                    for name, body in baseline["files"].items() if name != delivery.MANIFEST
                })
        evidence = dict(scenario=scenario, comparisons=logging, result=baseline["result"], failure=baseline["failure"],
                        candles_by_period=dict(Counter(call[1] for call in baseline["calls"])),
                        candles=len(baseline["calls"]), tick=ticks, portfolio=portfolio, inventory=baseline["names"],
                        files={name: {"sha256": digest(raw), "bytes": len(raw)} for name, raw in baseline["files"].items()},
                        sqlite_projection_sha256=digest(canonical(baseline["projection"])) if baseline["projection"] else None,
                        sqlite_projection_rows=len(baseline["projection"] or []),
                        sqlite_restored_sha256=digest(restored) if restored is not None else None)
        print("G2A_PARITY " + json.dumps(evidence, ensure_ascii=False, sort_keys=True), flush=True)
        return proof, baseline["db"]

    def test_I03_full_incremental_disabled_runtime(self):
        self.assertEqual(modules_loaded(), set())
        self.pair("FULL_disabled", options={"revisions": REVISIONS}, mode="FULL", enabled=False)
        self.assertEqual(modules_loaded(), set())

    def test_I04_full_incremental_enabled_runtime(self):
        proof, sqlite = self.pair("FULL_enabled", options={"revisions": REVISIONS, "enabled": True, "run_id": 42},
                                  mode="FULL")
        self.assertIsNotNone(proof)
        self.assertTrue(sqlite.startswith(b"SQLite format 3\x00"))
        IntegrationTests.full_fixture = (proof, sqlite)

    def test_I05_auto_and_forced_pulse_runtime(self):
        proof, database = self.full_fixture
        before = deepcopy(proof)
        for requested in ("AUTO", "PULSE"):
            with self.subTest(requested=requested):
                self.pair(requested+"_PULSE", options=dict(enabled=True, mode=requested, run_id=43,
                          revisions=NEW_REVISIONS, verified_full=proof), cut=NEW_CUT, restored=database,
                          candles=30, mode="PULSE", reason="CONTEXTO_VALIDO" if requested == "AUTO" else None)
                self.assertEqual(proof, before)

    def test_I06_fallback_and_error_runtime(self):
        proof, _ = self.full_fixture
        invalid = replace(proof, manifest_sha256="0"*64)
        for evidence, expected in ((None, "SEM_CONTEXTO"), (invalid, "EVIDENCIA_INVALIDA")):
            with self.subTest(fallback=expected):
                self.pair("AUTO_FULL_"+expected, options=dict(mode="AUTO", enabled=True, run_id=43,
                          revisions=NEW_REVISIONS, verified_full=evidence), cut=NEW_CUT, mode="FULL", reason=expected)
        cases = (
            ("PULSE_invalid", dict(mode="PULSE", enabled=True, run_id=43, verified_full=invalid),
             (ValueError, "EVIDENCIA_INVALIDA"), {}, False, 0),
            ("DISABLED_invalid", dict(mode="AUTO"), (ValueError, "INCREMENTAL_DESABILITADO"), {}, False, 0),
            ("FULL_provider_failure", {}, (RuntimeError, "synthetic provider failure"),
             {"collect_kraken": RuntimeError("synthetic provider failure")}, False, 1),
            ("FULL_file_failure", {}, (FileExistsError, 17), {}, True, 0),
        )
        for label, opts, error, override, blocked, callback in cases:
            with self.subTest(error=label):
                self.pair(label, options={"revisions": NEW_REVISIONS, **opts}, cut=NEW_CUT, error=error,
                          overrides=override, file_blocked=blocked, candles=0, ticks=0, portfolio=callback)

    def test_I07_r1_preserves_valid_q1_and_pulse_reference(self):
        from crypto_radar.f5_quality import quality_snapshot

        for alternative, count in ((False, 250), (True, 500)):
            with self.subTest(alternative=alternative):
                options = q_fixture(count, alternative=alternative)
                before = deepcopy(options)
                expected = quality_snapshot(**deepcopy(options))
                self.assertEqual(expected["historico"]["estado"], "COMPLETO")
                self.assertEqual(len(expected["historico"]["linhas"]), 35)
                with patch("crypto_radar.f5_quality.quality_snapshot", wraps=quality_snapshot) as spy:
                    self.assertEqual(subject.quality_checked(**options), expected)
                    spy.assert_called_once()
                    self.assertIsNot(spy.call_args.kwargs["operational"], options["operational"])
                self.assertEqual(options, before)
        options = q_options(mode="PULSE")
        options["reference"] = {"id": "synthetic.full", "corte": 0}
        r = subject.quality_checked(**options)
        self.assertEqual(r, quality_snapshot(**options))
        self.assertEqual(r["historico"]["estado"], "REFERENCIA_FULL")
        self.assertEqual(r["historico"]["linhas"], [])
        self.assertIsNone(r["historico"]["esperados"])
        zero = q_fixture()
        q_row(zero)["fonte_nativa"]["fechados"] = 0
        checked = subject.quality_checked(**zero)
        self.assertEqual(checked, quality_snapshot(**zero))
        self.assertEqual(output_line(checked)["n_tail"], 0)
        self.assertEqual(output_line(checked)["exportado"], True)

    def test_I08_r1_unknown_and_contradictory_metadata(self):
        detail = "synthetic-secret-placeholder"
        for key, item in (("estado_paridade", detail), ("autorizacao", False), ("estado_validacao", []),
                          ("estado_paridade", {})):
            with self.subTest(field=key, type=type(item).__name__):
                options = q_fixture()
                src = q_row(options)["fonte_nativa"]
                src[key] = item
                original = deepcopy(options)
                result = subject.quality_checked(**options)
                row = output_line(result)
                field = "autorizacao_exportacao" if key == "autorizacao" else key
                self.assertIsNone(row["fonte_nativa"][field])
                self.assertEqual(row["fonte_nativa"]["motivos"], ["INDETERMINADO"])
                self.assertEqual((row["janela_minima"], row["n_tail"], row["motivo"]),
                                 ("INDETERMINADO", None, "INDETERMINADO"))
                self.assertEqual((row["fonte_exportada"], row["exportado"]), ("Binance", True))
                self.assertEqual((result["historico"]["estado"], result["historico"]["inventario_certificado"],
                                  result["historico"]["exportados"]), ("INDETERMINADO", False, 35))
                self.assertNotIn(detail, canonical(result).decode())
                self.assertEqual(options, original)
                self.assertEqual(result["tecnico"], dict(atualizados=45, esperados=45, estado="COMPLETO"))
        for state, parity in (("VALIDADO", "DIVERGENTE"), ("VALIDADO COM DIVERGÊNCIAS", "IDÊNTICA")):
            for selected in (True, False):
                with self.subTest(validation=state, selected=selected):
                    options = q_fixture(500, alternative=selected)
                    q_row(options)["coinalyze"].update(estado_validacao=state, estado_paridade=parity)
                    result = subject.quality_checked(**options)
                    row = output_line(result)
                    self.assertEqual(row["coinalyze"]["motivos"], ["INDETERMINADO"])
                    self.assertEqual(row["janela_solicitada"], "INDETERMINADO" if selected else "NAO_AVALIADO")
                    self.assertEqual(row["janela_minima"], "INDETERMINADO" if selected else "COMPLETO")
                    self.assertEqual(result["historico"]["inventario_certificado"], not selected)
        for label, fields in (
            ("rights+http+invalid", {"autorizacao": "PENDENTE", "http": 429, "invalidos": 1}),
            ("interrupted", {"interrompido_apos_http": 451}),
            ("conflict", {"conflitos": 1}),
            ("nonnative validation", {"estado_validacao": "VALIDADO"}),
        ):
            with self.subTest(contradiction=label):
                options = q_fixture()
                q_row(options)["fonte_nativa"].update(fields)
                row = output_line(subject.quality_checked(**options))
                expected = {"rights+http+invalid": ["DIREITO_PENDENTE", "HTTP", "INVALIDO", "INDETERMINADO"],
                            "interrupted": ["HTTP", "INDETERMINADO"], "conflict": ["INVALIDO", "INDETERMINADO"],
                            "nonnative validation": ["INDETERMINADO"]}
                self.assertEqual(row["fonte_nativa"]["motivos"], expected[label])
                self.assertEqual(row["motivo"], "INDETERMINADO")
        for case in ("missing", "ambiguous", "nonexported contradictory", "nonexported unknown", "native alternate"):
            with self.subTest(source_selection=case):
                options = q_fixture(alternative=case == "native alternate")
                row = q_row(options)
                if case == "missing":
                    row["fonte_exportada"] = None
                elif case == "ambiguous":
                    row["coinalyze"]["fonte"] = "Binance"
                elif case == "native alternate":
                    row["fonte_nativa"]["autorizacao"] = {}
                else:
                    row["exportado"] = False
                    options["operational"]["exportados"] = 34
                    if case == "nonexported unknown":
                        row["fonte_exportada"] = None
                        row["fonte_nativa"].update(autorizacao=True, estado_validacao="SEM OBSERVAÇÕES")
                r = subject.quality_checked(**options)
                row = output_line(r)
                self.assertEqual(row["janela_minima"], "COMPLETO" if case == "native alternate" else "INDETERMINADO")
                if case == "nonexported unknown":
                    self.assertEqual(row["fonte_nativa"]["motivos"], ["INDETERMINADO"])

    def blocked(self, result, state):
        self.assertEqual(set(result), PREVIEW_KEYS)
        self.assertEqual(result["estado"], state)
        self.assertIsNone(result["known_at_s"])
        self.assertFalse(result["autorizacao_operacional"])
        self.assertFalse(result["exportacao_autorizada"])
        self.assertTrue(all(result[name] is None for name in MODULES))

    def no_compute(self):
        stack = ExitStack()
        for name in ("_plan", "_technical", "quality_checked"):
            stack.enter_context(patch.object(subject, name, side_effect=AssertionError(name)))
        return stack

    def test_I09_preview_anchor_and_strict_schema(self):
        packet = series(n=1)
        raw, anchor = bind(packet)
        with self.no_compute():
            self.error("HASH_DIVERGENTE", subject.preview_f5, raw.replace(b'"volume":"1"', b'"volume":"2"'), **anchor)
            self.error("ESQUEMA_INVALIDO", subject.preview_f5, raw, **(anchor | {"expected_sha256": "0"*63+"G"}))
            for key, value, error in (("origin_id", "other-origin", "IDENTIDADE_DIVERGENTE"),
                                      ("identity", series(n=1, market="BITSTAMP:BTCUSD")["identity"],
                                       "IDENTIDADE_DIVERGENTE"),
                                      ("scope", "LIVE", "ESQUEMA_INVALIDO"),
                                      ("scope", "L2_SINTETICO_OFFLINE", "ESQUEMA_INVALIDO"),
                                      ("engine_sha", "0"*40, "IDENTIDADE_DIVERGENTE")):
                with self.subTest(bound=key, error=error):
                    altered = canonical(packet | {key: value})
                    self.error(error, subject.preview_f5, altered, **(anchor | {"expected_sha256": digest(altered)}))
            for raw_variant in (raw+b" ", b'{"a":0,"a":0}', b'{"a":NaN}', b'{"a":Infinity}', b'{"a":1e3000}',
                                b"\xff", b'{"a":0,"b":{"c":0,"c":0}}'):
                with self.subTest(encoding=repr(raw_variant[:32])):
                    self.error("ESQUEMA_INVALIDO", show, packet, raw=raw_variant)
            for key in ("D16", "reference", "token", "url"):
                with self.subTest(extra=key):
                    self.error("ESQUEMA_INVALIDO", show, packet | {key: "synthetic-marker"})
            with self.subTest(mismatched_cuts=True):
                self.error("ESQUEMA_INVALIDO", show, packet, market_cut_s=packet["market_cut_s"]-1)
            for key, value in (("technical", []), ("operational", False), ("coinalyze", "error"),
                               ("kraken", 1), ("reference", []), ("permissions", {"kraken": 1})):
                with self.subTest(quality_type=key):
                    self.error("ESQUEMA_INVALIDO", show, packet | {"quality": packet["quality"] | {key: value}})

    def test_I10_preview_clocks_rights_and_gaps(self):
        packet = series(n=21, period="4h")
        end = packet["market_cut_s"]
        for delta_, state in (
            ({"rights_use": False, "observed_at_s": end+31}, "DIREITO_PENDENTE"),
            ({"rights_use": None}, "DIREITO_PENDENTE"),
            ({"decision_cut_s": end-1}, "NA_CAUSALIDADE"),
            ({"observed_at_s": end+11}, "NA_CAUSALIDADE"),
            ({"observed_at_s": end-1}, "NA_CAUSALIDADE"),
            ({"market_cut_s": end-1}, "NA_CAUSALIDADE"),
            ({"known_at_s": end+21}, "NA_CAUSALIDADE"),
            ({"valid_until_s": end+20}, "EXPIRADO"),
        ):
            with self.subTest(options=delta_), self.no_compute():
                self.blocked(show(packet | delta_), state)
        for field, value in (("closed", False), ("known_at_s", None), ("known_at_s", end+9), ("known_at_s", 0),
                             ("start_s", True), ("known_at_s", 253402300800), ("closed", 1)):
            with self.subTest(candle_field=field, value=value), self.no_compute():
                bad = deepcopy(packet)
                bad["candles"][-1][field] = value
                if type(value) is bool and field == "start_s" or value in (253402300800, 1) and type(value) is int:
                    self.error("ESQUEMA_INVALIDO", show, bad)
                else:
                    self.blocked(show(bad), "NA_CAUSALIDADE")
        with self.no_compute():
            self.error("ESQUEMA_INVALIDO", show, packet | {"known_at_s": None})
            self.error("ESQUEMA_INVALIDO", show, packet | {"observed_at_s": True})
        r = show(packet)
        self.assertEqual((r["estado"], r["known_at_s"], r["market_cut_s"]), ("PREVIEW_SINTETICO", end+10, end))
        bad = deepcopy(packet)
        del bad["candles"][-3]
        self.assertEqual(show(bad)["tecnica_l6"]["tail_count"], 2)
        bad = deepcopy(packet)
        del bad["candles"][-1]
        self.assertEqual(show(bad)["tecnica_l6"]["tail_count"], 0)

    def test_I11_composition_and_descriptive_plan(self):
        from crypto_radar import f5_complement, f5_planner, f5_quality, f5_technical

        data = series()
        end = data["market_cut_s"]
        events = []
        with ExitStack() as stack:
            spies = {}
            for module, name in ((f5_planner, "plan"), (f5_quality, "quality_snapshot"),
                                 (f5_technical, "technical_snapshot"), (f5_complement, "technical_context")):
                real = getattr(module, name)

                def tracked(*args, call=real, label=name, **kwargs):
                    events.append(label)
                    return call(*args, **kwargs)

                spies[name] = stack.enter_context(patch.object(module, name, side_effect=tracked))
            r = show(data)
        self.assertEqual(events, ["plan", "quality_snapshot", "technical_snapshot", "technical_context"])
        self.assertEqual(set(r), PREVIEW_KEYS)
        self.assertEqual((r["estado"], r["known_at_s"], r["input_sha256"]),
                         ("PREVIEW_SINTETICO", end+10, digest(canonical(data))))
        for spy in spies.values():
            self.assertEqual(spy.call_count, 1)
        graph, entries = spies["plan"].call_args.args
        self.assertEqual(spies["plan"].call_args.kwargs,
                         dict(mode="AUTO", reuse=True, market_cut=end, decision_cut=end+20, budget=0))
        self.assertEqual([entry["kind"] for entry in entries], ["CURRENT"])
        self.assertEqual(entries[0]["input_digest"], digest(canonical(data["candles"])))
        self.assertEqual(entries[0]["observed_at"], end+5)
        self.assertEqual(entries[0]["known_at"], end+10)
        self.assertEqual(entries[0]["valid_until"], end+30)
        self.assertTrue(all(not node["consult_allowed"] and not node["reuse_allowed"] and node["cost"] == 0 for node in graph))
        nodes = {row["id"]: row for row in r["plano"]["nos"]}
        for key, (action, state) in {
            "serie": ("MANTER_ATUAL", "EVIDENCIA_VALIDA"), "tecnica": ("RECALCULAR", "PLANEJADO"),
            "envelope": ("RECALCULAR_CONDICIONAL", "PLANEJADO"), "carteira": ("EXTERNO", "NA"),
        }.items():
            with self.subTest(node=key):
                self.assertEqual((nodes[key]["acao"], nodes[key]["estado"]), (action, state))
        self.assertEqual(r["plano"]["budget"], dict(inicial=0, usado=0, restante=0))
        self.assertIsNone(nodes["carteira"]["input_digest"])
        l1_input = spies["technical_snapshot"].call_args.args[0]
        self.assertEqual(l1_input[-1], dict(start=end-D, end=end, closed=True, open=100., high=101., low=99.,
                                           close=100., volume=1.))
        self.assertEqual(spies["technical_snapshot"].call_args.kwargs,
                         dict(market=BTC, period="1d", as_of=end, known_at=end+10, decision_cut=end+20))
        self.assertNotIn("volume", spies["technical_context"].call_args.args[0]["candles"][-1])
        l1, l6 = (r[name]["campos"] for name in ("tecnica_l1", "tecnica_l6"))
        for key, expected in dict(bb_media=100, bb_largura_pct=0, atr=2, natr=2).items():
            with self.subTest(l1=key):
                self.assertEqual((l1[key]["estado"], l1[key]["valor"]), ("CALCULADO", expected))
        self.assertEqual((l1["bb_percent_b"]["estado"], l1["bb_percent_b"]["motivo"], l1["bb_percent_b"]["valor"]),
                         ("NA", "NA_SIGMA_ZERO", None))
        for key, want in dict(ema200=100., ema_distance_pct=0., ema_slope_5_pct=0., peak_close="100",
                              drawdown_close_pct="0", peak_high="101", drawdown_high_pct=formatted_ratio(-100, 101)).items():
            with self.subTest(l6=key):
                self.assertEqual((l6[key]["valor"], l6[key]["known_at_s"], l6[key]["estado"]),
                                 (want, end+10, "CALCULADO"))

    def test_I12_period_applicability_warmup_and_insufficiency(self):
        from crypto_radar import f5_technical

        data = series("4h", n=21)
        for row in data["candles"]:
            row.update(high="110", low="90")
        data["candles"][-1].update(close="115", high="120")
        with patch.object(f5_technical, "technical_snapshot", wraps=f5_technical.technical_snapshot) as l1:
            r = show(data)
            l1.assert_called_once()
        self.assertEqual(r["tecnica_l6"]["campos"]["donchian_position"]["valor"], "1.25")
        self.assertEqual(r["tecnica_l6"]["campos"]["ema200"]["estado"], "NA_NAO_APLICAVEL")
        for period in ("1w", "1M"):
            with self.subTest(period=period), patch.object(f5_technical, "technical_snapshot",
                                                            side_effect=AssertionError("not applicable")):
                data = series(period, n=3)
                for row, value in zip(data["candles"], ("100", "90", "80")):
                    row.update(open=value, high=value, low=value, close=value)
                r = show(data)
                self.assertIsNone(r["tecnica_l1"])
                l6 = r["tecnica_l6"]["campos"]
                self.assertEqual(tuple(l6[key]["valor"] for key in ("streak_down_count", "streak_down_censored",
                                                                    "drawdown_close_pct")), ("2", "1", "-20"))
        for count in (199, 200, 205):
            with self.subTest(warmup=count):
                r = show(series(n=count))
                fields = r["tecnica_l6"]["campos"]
                self.assertEqual(fields["ema200"]["valor"], 100 if count >= 200 else None)
                self.assertEqual(fields["ema_slope_5_pct"]["valor"], 0 if count >= 205 else None)
                node = next(row for row in r["plano"]["nos"] if row["id"] == "serie")
                self.assertEqual((node["acao"], node["estado"], node["motivo"]),
                                 ("INDISPONIVEL", "NA", "REVISAO_OU_INSUFICIENCIA"))
        data = series()
        del data["candles"][-2]
        self.assertEqual(show(data)["tecnica_l6"]["tail_count"], 1)
        data["candles"].pop()
        self.assertEqual(show(data)["tecnica_l6"]["tail_count"], 0)

    def test_I13_preview_bounds_determinism_and_mutation(self):
        data = series(n=1)
        saved = deepcopy(data)
        r = show(data)
        reordered = dict(reversed(tuple(data.items())))
        self.assertEqual(canonical(r), canonical(show(reordered)))
        self.assertEqual(data, saved)
        with self.no_compute():
            self.error("LIMITE_EXCEDIDO", show, series(n=251))
            self.error("LIMITE_EXCEDIDO", show, data, raw=b"a"*(1024**2+1))
            self.error("ESQUEMA_INVALIDO", show, data, raw=json.dumps(data).encode())
            for metric, value in (("high", "90"), ("volume", "-1"), ("volume", 1.0)):
                with self.subTest(metric=metric, value=value):
                    bad = deepcopy(data)
                    bad["candles"][0][metric] = value
                    self.error("ESQUEMA_INVALIDO", show, bad)
        exact = "é"*(256*1024-1)
        subject._check_output(exact)
        self.error("LIMITE_EXCEDIDO", subject._check_output, exact+"a")

    def test_I14_no_operational_effects_or_hidden_execution(self):
        before = effect_snapshot()
        counts = call_snapshot()
        packet = series()
        packet["quality"].update(mode="PULSE", reference={"id": "full-fixture", "corte": 0},
                                 operational={"mercados": {}}, coinalyze=None)
        r = show(packet)
        self.assertEqual((r["qualidade"]["historico"]["estado"], r["plano"]["modo_planejado"]),
                         ("REFERENCIA_FULL", "AUTO"))
        self.assertEqual(r["qualidade"]["historico"]["linhas"], [])
        self.assertEqual([node["evidence_kind"] for node in r["plano"]["nos"] if node["id"] == "serie"], ["CURRENT"])
        self.assertEqual(effect_snapshot(), before)
        observed = delta(counts, call_snapshot())
        self.assertFalse(any(key.rsplit(".", 1)[-1] in {"collect_incremental_report", "collect_report",
                                                        "collect_pulse", "_build_report_core", "summarize"}
                             for key in observed))
        for forbidden in ('"score"', '"raw"', '"ordens_limite"', '"V3"', '"exportacao_autorizada":true'):
            with self.subTest(forbidden=forbidden):
                self.assertNotIn(forbidden, canonical(r).decode())


def load_tests(loader, standard_tests, pattern):
    return isolated_suite("g2a", standard_tests)
