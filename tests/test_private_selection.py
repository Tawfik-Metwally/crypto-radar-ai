from collections import Counter
from contextlib import contextmanager
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
from http.client import IncompleteRead
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter, process_time
import tracemalloc
import unittest
from unittest.mock import patch
from urllib.error import URLError
from urllib.parse import urlsplit

from crypto_radar import private_artifacts as reader, private_selection as selector
from crypto_radar.incremental_delivery import CONTEXT, MANIFEST, PULSE_FILES, plan_mode
from crypto_radar.market import MARKETS, period_boundary, utc_text
from crypto_radar.strategic_context import canonical_bytes
from test_incremental_core import CUT, ENGINE, SETTINGS
from test_incremental_delivery import NEW_CUT, NEW_REVISIONS
from test_p04_incremental_delivery import P04Market, SCOPES, analytic_world, run_delivery
from test_private_artifacts import (
    Fixture, ID, ROOT, RUN, SIGNED, TOKEN, TRUST, WORKFLOW_URL, make_full, make_zip, rebound, rewrite_manifest,
)

PULSE_ID, CURRENT_ID, PULSE_ARTIFACT = 43, 44, ID + 1
AS_OF = NEW_CUT + 120
PAGE = ROOT + reader.RUNS_PAGE
PULSE_JSON = "pulso_privado.json"


def make_example(scopes=SCOPES, *, change_full=None, pulse_source=None):
    full, evidence = make_full(scopes)
    if change_full is not None:
        full = rebound(full, evidence, change_full)
        manifest = json.loads(full[MANIFEST])
        evidence = replace(evidence, origin=manifest["contexto"]["origem"], radar_raw=full["radar.json"],
                           context_raw=full[CONTEXT],
                           manifest_raw=full[MANIFEST], manifest_sha256=sha256(full[MANIFEST]).hexdigest())
    original = Fixture(full)
    evidence = replace(evidence, artifact_id=ID, artifact_sha256=sha256(original.raw).hexdigest(),
                       artifact_expires_at=CUT + 172800)
    with TemporaryDirectory() as directory, analytic_world(NEW_CUT) as (calls, _):
        path = Path(directory)
        assert run_delivery(path, NEW_CUT, "AUTO", pulse_source or P04Market(), calls, scopes=scopes, evidence=evidence)[1] == 0
        pulse = {name: (path / name).read_bytes() for name in (*PULSE_FILES, MANIFEST)}
    return full, original.raw, pulse


def rewrite_pulse(files, edit, edit_manifest=lambda manifest: None):
    body = json.loads(files[PULSE_JSON])
    edit(body)
    raw = canonical_bytes(body)

    def update(manifest):
        manifest["arquivos"][PULSE_JSON] = {"bytes": len(raw), "sha256": sha256(raw).hexdigest()}
        edit_manifest(manifest)

    return rewrite_manifest({**files, PULSE_JSON: raw}, update)


def first_macro(report):
    return report["tecnico"]["mercados"][next(iter(MARKETS))]["macro_observacao"]["1d"]


class Scenario:
    def __init__(self, example, *, two=False, pulse=None, full_raw=None):
        full, original_zip, original_pulse = example
        self.full = Fixture(full, raw=original_zip if full_raw is None else full_raw)
        self.full.signed = SIGNED + "-full"
        self.pulse = Fixture(original_pulse if pulse is None else pulse, run_id=PULSE_ID, cut=NEW_CUT,
                             head=NEW_REVISIONS["workflow"], artifact_id=PULSE_ARTIFACT)
        self.pulse.signed = SIGNED + "-pulse"
        self.prior = self.pulse if two else self.full
        self.clock = self.full.clock
        self.pulse.clock = self.clock
        self.requests = []
        self.counts = Counter()
        self.current = {**self.full.run, "id": CURRENT_ID, "run_number": 14, "status": "in_progress", "conclusion": None,
                        "created_at": utc_text(AS_OF - 40), "run_started_at": utc_text(AS_OF - 10), "updated_at": utc_text(AS_OF)}
        rows = [self.current, deepcopy(self.prior.run)]
        if two:
            rows.append(deepcopy(self.full.run))
        self.page = {"total_count": len(rows), "workflow_runs": rows}
        self.prior.pages[PAGE] = self.page

    def open(self, request, *, timeout):
        parsed = urlsplit(request.full_url)
        key = parsed.path + (f"?{parsed.query}" if parsed.query else "") if parsed.hostname == "api.github.com" else request.full_url
        self.requests.append(key)
        self.counts[key] += 1
        if key == PAGE or key == WORKFLOW_URL and self.counts[key] == 1:
            target = self.prior
        elif key in (self.pulse.run_url, self.pulse.list_url, self.pulse.artifact_url, self.pulse.zip_url,
                     self.pulse.signed, *self.pulse.sources):
            target = self.pulse
        else:
            target = self.full
        return target.open(request, timeout=timeout)

    def select(self, **kwargs):
        client = reader.GitHubReadClient(TOKEN, opener=self, clock=self.clock)
        options = {"as_of": AS_OF, "settings": SETTINGS, "current_run_id": CURRENT_ID, "trust": TRUST,
                   "requested": "AUTO", "reuse_authorized": True, "p04_scopes": SCOPES}
        return selector.select_private_mode(client, **{**options, **kwargs})


def selection_measurements(example):
    def timed(call, callback=None):
        start, cpu = perf_counter(), process_time()
        value = call()
        spent = [round((perf_counter() - start) * 1000, 3), round((process_time() - cpu) * 1000, 3)]
        if callback is not None:
            callback.extend(spent)
        return value, spent

    rows = []
    for _ in range(5):
        pairs = []
        for two in (False, True):
            scenario = Scenario(example, two=two)
            context_times = []
            validate = selector.context_inputs
            with patch.object(selector, "context_inputs", side_effect=lambda *a, **kw: timed(
                    lambda: validate(*a, **kw), context_times)[0]):
                result, elapsed = timed(scenario.select)
            assert result.mode == "PULSE" and result.api_calls == (17 if two else 9)
            pairs.append({"elapsed_ms": elapsed, "context_ms": context_times, "json_get": result.api_calls,
                          "download_get": len(scenario.requests) - result.api_calls, "zip_bytes": result.downloaded_bytes})
        rows.append(pairs)
    peaks = []
    for two in (False, True):
        scenario = Scenario(example, two=two)
        tracemalloc.start()
        try:
            assert scenario.select().mode == "PULSE"
            peaks.append(tracemalloc.get_traced_memory()[1])
        finally:
            tracemalloc.stop()
    return {"pairs": rows, "peaks": peaks, "unzipped": [sum(map(len, example[index].values())) for index in (0, 2)]}


class PrivateSelectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.example = make_example()

    def negative(self, scenario, reason, *, forced=False, **options):
        result = scenario.select(requested="PULSE" if forced else "AUTO", **options)
        self.assertEqual((result.mode, result.reason, result.receipt is None), (None if forced else "FULL", reason, True))
        self.assertLessEqual(result.api_calls, 17)
        self.assertLessEqual(len(scenario.requests) - result.api_calls, 4)
        self.assertNotIn(TOKEN, repr(result))
        self.assertNotIn(SIGNED, repr(result))
        return result

    def test_full_or_default_deny_and_invalid_parameters_are_zero_io(self):
        scenario = Scenario(self.example)
        self.assertEqual(scenario.select(requested="FULL", reuse_authorized=True),
                         selector.Selection("FULL", "FORCADO_FULL", None, None, 0, 0))
        for forced in (False, True):
            result = self.negative(scenario, "REUSO_NAO_AUTORIZADO", forced=forced, reuse_authorized=False)
            self.assertEqual((result.latest_run_id, result.api_calls, result.downloaded_bytes), (None, 0, 0))
        for options in ({"requested": "pulse"}, {"requested": True}, {"current_run_id": False}, {"as_of": "agora"},
                        {"settings": {}}, {"trust": {}}, {"reuse_authorized": 1}, {"p04_scopes": ("inexistente",)}):
            with self.subTest(options=options), self.assertRaises(ValueError):
                scenario.select(**options)
        self.assertEqual(scenario.requests, [])

    def test_exact_full_and_two_zip_chain_of_origin_with_modes_and_scopes(self):
        for scopes in (SCOPES, (), ("kraken_premium",)):
            example = self.example if scopes == SCOPES else make_example(scopes)
            for two in (False, True):
                with self.subTest(scopes=scopes, two=two):
                    scenario = Scenario(example, two=two)
                    result = scenario.select(requested="PULSE" if two else "AUTO", p04_scopes=scopes)
                    self.assertEqual((result.mode, result.reason, result.latest_run_id, result.api_calls),
                                     ("PULSE", "CONTEXTO_VALIDO", PULSE_ID if two else RUN, 17 if two else 9))
                    self.assertEqual(result.downloaded_bytes, len(scenario.full.raw) + (len(scenario.pulse.raw) if two else 0))
                    self.assertEqual(len(scenario.requests), 21 if two else 11)
                    self.assertEqual(scenario.counts[PAGE], 1)
                    self.assertEqual(scenario.counts[scenario.full.run_url], 2)
                    self.assertEqual(scenario.counts[scenario.pulse.run_url], 2 if two else 0)
                    self.assertEqual(result.receipt.run_id, RUN)
                    self.assertEqual(result.receipt.radar_raw, example[0]["radar.json"])
                    self.assertNotIn("receipt", repr(result))
                    self.assertNotIn("radar", repr(result))
                    self.assertEqual(plan_mode("PULSE", result.receipt, AS_OF, SETTINGS, ENGINE, CURRENT_ID,
                                               p04_scopes=scopes)[:2], ("PULSE", "CONTEXTO_VALIDO"))

    def test_discovery_has_one_ordered_page_including_current_and_preserves_failed_predecessor(self):
        for edit, reason in (
            (lambda page: page["workflow_runs"].pop(), "EVIDENCIA_INVALIDA"),
            (lambda page: page.update(total_count=True), "EVIDENCIA_INVALIDA"),
            (lambda page: page.update(total_count=11), "EVIDENCIA_INVALIDA"),
            (lambda page: page["workflow_runs"].reverse(), "EVIDENCIA_INVALIDA"),
            (lambda page: page["workflow_runs"][1].update(id=CURRENT_ID), "EVIDENCIA_INVALIDA"),
            (lambda page: page["workflow_runs"][1].update(run_number=14), "EVIDENCIA_INVALIDA"),
            (lambda page: page["workflow_runs"][0].update(id=99), "SEM_CONTEXTO"),
            (lambda page: page["workflow_runs"][0].update(run_attempt=2), "EVIDENCIA_INVALIDA"),
            (lambda page: page["workflow_runs"][0].update(run_started_at=utc_text(AS_OF + 1)), "EVIDENCIA_INVALIDA"),
            (lambda page: page.update(total_count=1, workflow_runs=page["workflow_runs"][:1]), "SEM_CONTEXTO"),
            (lambda page: page["workflow_runs"][1]["head_repository"].update(private=False), "EVIDENCIA_INVALIDA"),
        ):
            scenario = Scenario(self.example)
            edit(scenario.page)
            result = self.negative(scenario, reason)
            self.assertEqual((result.api_calls, result.downloaded_bytes, scenario.requests), (1, 0, [PAGE]))
        for change in ({"status": "in_progress", "conclusion": None}, {"conclusion": "failure"},
                       {"conclusion": "cancelled"}, {"run_attempt": 2}):
            scenario = Scenario(self.example, two=True)
            scenario.page["workflow_runs"][1].update(change)
            result = self.negative(scenario, "EXECUCAO_ANTERIOR_INCOMPATIVEL", forced=True)
            self.assertEqual((result.latest_run_id, scenario.requests), (PULSE_ID, [PAGE]))

    def test_only_newer_waiting_not_started_runs_may_be_ignored(self):
        for status, started, valid in (("queued", None, True), ("waiting", utc_text(AS_OF), True),
                                       ("in_progress", None, False), ("pending", utc_text(AS_OF - 11), False)):
            scenario = Scenario(self.example)
            newer = {**scenario.current, "id": 5, "run_number": 15, "status": status, "run_started_at": started}
            scenario.page["workflow_runs"].insert(0, newer)
            scenario.page["total_count"] += 1
            if valid:
                self.assertEqual(scenario.select().mode, "PULSE")
            else:
                self.negative(scenario, "EVIDENCIA_INVALIDA")
                self.assertEqual(scenario.requests, [PAGE])

    def test_list_detail_and_recheck_bind_predecessor_metadata(self):
        for change in ({"run_number": 1}, {"head_sha": "e" * 40}, {"updated_at": utc_text(CUT + 15)},
                       {"workflow_id": 100}):
            with self.subTest(change=change):
                scenario = Scenario(self.example)
                scenario.full.run.update(change)
                result = self.negative(scenario, "EVIDENCIA_INVALIDA")
                self.assertEqual((result.api_calls, result.downloaded_bytes), (3, 0))
        scenario = Scenario(self.example)
        run = {**scenario.full.run, "run_number": 9}
        scenario.full.overrides[scenario.full.run_url, 2] = (200, canonical_bytes(run), [])
        self.assertEqual(self.negative(scenario, "EVIDENCIA_INVALIDA").downloaded_bytes, len(scenario.full.raw))

    def test_authenticated_preliminary_and_p04_alerts_stop_before_origin(self):
        files = self.example[2]

        def alert(report):
            first_macro(report)["estado_observacao"] = "ABAIXO_PRELIMINAR"
            report.update(solicitar_full=True, motivos_full=["OBSERVACAO_MACRO_PRELIMINAR"])

        def no_model(report):
            model = report["analitica_p04_referencia"]
            for key in selector.MODEL_KEYS[4:]:
                model[key] = None
            model.update(estado="INDISPONIVEL", motivo="MODELO_FULL_INCOMPATIVEL")
            report.update(solicitar_full=True, motivos_full=["P04_REFERENCIA_INDISPONIVEL"])

        for edit in (alert, no_model):
            scenario = Scenario(self.example, two=True, pulse=rewrite_pulse(files, edit))
            result = self.negative(scenario, "PULSE_SOLICITOU_FULL")
            self.assertEqual((result.latest_run_id, result.api_calls, result.downloaded_bytes),
                             (PULSE_ID, 9, len(scenario.pulse.raw)))
            self.assertNotIn(scenario.full.run_url, scenario.requests)

    def test_pulse_alerts_must_match_state_and_exact_manifest(self):
        files = self.example[2]
        for edit, manifest in (
            (lambda report: first_macro(report).update(estado_observacao="RECUPERACAO_PRELIMINAR"), None),
            (lambda report: first_macro(report).update(estado_observacao="INVENTADO"), None),
            (lambda report: report.update(solicitar_full=None), None),
            (lambda report: report.update(solicitar_full=True, motivos_full=["INVENTADO"]), None),
            (lambda report: report.update(solicitar_full=True, motivos_full=["OBSERVACAO_MACRO_PRELIMINAR"] * 2), None),
            (lambda report: report.update(estado="PULSE_INCOMPLETO"), None),
            (lambda report: report["carteira_simulada"].update(integridade_operacional={}), None),
            (lambda report: None, lambda m: m.update(status_coleta=1)),
            (lambda report: None, lambda m: m["modulos"]["p04"].update(estado="NAO_AVALIADO")),
            (lambda report: None, lambda m: m.update(extra="indevido")),
        ):
            scenario = Scenario(self.example, two=True, pulse=rewrite_pulse(files, edit, manifest or (lambda m: None)))
            self.negative(scenario, "EVIDENCIA_INVALIDA")
            self.assertNotIn(scenario.full.run_url, scenario.requests)
        damaged = {**files, "carteira.json": b"outra"}
        self.negative(Scenario(self.example, two=True, pulse=damaged), "HASH_DIVERGENTE")
        for edit, reason in ((lambda body: body["tecnico"].update(configuracao_sha256="a" * 64), "CONFIGURACAO_DIVERGENTE"),
                             (lambda body: body["tecnico"]["cobertura"].update(esperados=29), "COBERTURA_INSUFICIENTE"),
                             (lambda body: body["tecnico"].update(extra="z" * (1024 * 1024)), "LIMITE_TAMANHO")):
            self.negative(Scenario(self.example, two=True, pulse=rewrite_pulse(files, edit)), reason)

    def test_scope_changes_decline_before_receipt_and_na_model_is_allowed(self):
        for two in (False, True):
            self.negative(Scenario(self.example, two=two), "ESCOPO_P04_DIVERGENTE", p04_scopes=())
        off = make_example(())
        self.negative(Scenario(off), "ESCOPO_P04_DIVERGENTE")
        self.negative(Scenario(self.example, two=True, full_raw=off[1]), "ESCOPO_P04_DIVERGENTE")
        contradicted = rewrite_manifest(self.example[0], lambda manifest: manifest["modulos"].update(
            p04={"estado": "NAO_AVALIADO", "referencia_utc": None}))
        self.negative(Scenario(self.example, full_raw=make_zip(contradicted.items())), "EVIDENCIA_INVALIDA", p04_scopes=())

        def incompatible(radar):
            radar["rotacao_mercado"]["analitica_p04"]["matrizes"]["30d"]["beta_btc"][1] = 999

        def unavailable(radar):
            radar["rotacao_mercado"]["analitica_p04"]["matrizes"]["30d"].update(
                estado="DADOS_INSUFICIENTES", motivo="Fixture", covariancia_diaria=None, pearson=None, beta_btc=None)

        bad = make_example(change_full=incompatible)
        self.negative(Scenario(bad), "P04_REFERENCIA_INDISPONIVEL")
        self.negative(Scenario(bad, two=True), "PULSE_SOLICITOU_FULL")
        na = make_example(change_full=unavailable)
        self.assertEqual(Scenario(na, two=True).select().mode, "PULSE")

    def test_exact_origin_binds_digest_id_expiry_cut_and_model(self):
        pulse = self.example[2]
        for key, value in (("id", 996), ("sha256", "a" * 64), ("expira_em_utc", utc_text(CUT + 172810))):
            with self.subTest(key=key):
                def edit_report(report):
                    report["contexto_estrategico_ref"]["artefato_origem"][key] = value

                def edit_manifest(manifest):
                    manifest["contexto"]["artefato_origem"][key] = value

                scenario = Scenario(self.example, two=True, pulse=rewrite_pulse(pulse, edit_report, edit_manifest))
                result = self.negative(scenario, "PROVENIENCIA_DIVERGENTE")
                self.assertEqual(result.api_calls, 17)
        for key in ("sha256", "referencia_utc"):
            with self.subTest(context=key):
                def edit_context(item):
                    if key == "sha256":
                        item["sha256"] = "a" * 64
                    else:
                        item["referencia_utc"] = utc_text(CUT - 1)

                def edit_report(report):
                    edit_context(report["contexto_estrategico_ref"])
                    edit_context(report["tecnico"]["contexto_estrategico_ref"])
                    if key == "referencia_utc":
                        edit_context(report["historico_referencia"])
                        edit_context(report["analitica_p04_referencia"])

                def edit_manifest(manifest):
                    edit_context(manifest["contexto"])
                    if key == "referencia_utc":
                        for row in manifest["modulos"].values():
                            if row["estado"] == "REFERENCIA_FULL":
                                edit_context(row)

                scenario = Scenario(self.example, two=True, pulse=rewrite_pulse(pulse, edit_report, edit_manifest))
                self.negative(scenario, "PROVENIENCIA_DIVERGENTE")
        scenario = Scenario(self.example, two=True, pulse=rewrite_pulse(pulse, lambda report: report[
            "analitica_p04_referencia"].update(sha256_modelo="a" * 64)))
        self.negative(scenario, "PROVENIENCIA_DIVERGENTE")

    def test_original_must_be_non_circular_full_and_finished_by_pulse_cut(self):
        pulse = self.example[2]
        scenario = Scenario(self.example, two=True, pulse=rewrite_pulse(pulse, lambda report: None,
            lambda manifest: manifest["contexto"]["origem"].update(run_id=PULSE_ID)))
        self.negative(scenario, "EVIDENCIA_INVALIDA")
        self.assertNotIn(scenario.full.run_url, scenario.requests)
        scenario = Scenario(self.example, two=True, full_raw=make_zip(pulse.items()))
        self.negative(scenario, "NAO_FULL", forced=True)
        self.assertEqual(scenario.counts[scenario.full.zip_url], 1)
        scenario = Scenario(self.example, two=True)
        scenario.full.run["updated_at"] = utc_text(NEW_CUT + 1)
        self.negative(scenario, "EVIDENCIA_INVALIDA")
        self.assertNotIn(scenario.full.zip_url, scenario.requests)
        scenario = Scenario(self.example, two=True)
        scenario.full.artifact["expires_at"] = utc_text(AS_OF)
        self.negative(scenario, "CONTEXTO_EXPIRADO")
        scenario = Scenario(self.example, two=True)
        self.negative(scenario, "NOVO_FECHAMENTO", as_of=period_boundary(CUT, "1d", 1))
        self.negative(Scenario(self.example, two=True), "CONFIGURACAO_DIVERGENTE", settings=replace(SETTINGS, historico=251))

    def test_missing_exact_origin_does_not_try_listed_full(self):
        def edit_report(report):
            for item in (report["contexto_estrategico_ref"], report["tecnico"]["contexto_estrategico_ref"],
                         report["analitica_p04_referencia"]):
                item["origem"]["run_id"] = 99
            report["historico_referencia"]["run_id"] = 99

        files = rewrite_pulse(self.example[2], edit_report, lambda manifest: manifest["contexto"]["origem"].update(run_id=99))
        scenario = Scenario(self.example, two=True, pulse=files)
        missing = f"{ROOT}/actions/runs/99"
        scenario.full.pages[missing] = {}
        scenario.full.overrides[missing, 1] = (404, b"", [])
        result = self.negative(scenario, "SEM_ARTEFATO")
        self.assertEqual((result.api_calls, result.downloaded_bytes), (11, len(scenario.pulse.raw)))
        self.assertEqual(scenario.requests[-1], missing)
        self.assertNotIn(scenario.full.run_url, scenario.requests)

    def test_global_deadline_partial_download_and_staging_are_shared(self):
        scenario = Scenario(self.example, two=True)
        scenario.full.open_step = scenario.pulse.open_step = 1.25
        result = self.negative(scenario, "PRAZO_EXCEDIDO")
        self.assertEqual(result.downloaded_bytes, len(scenario.pulse.raw))
        self.assertEqual(scenario.counts[PAGE], 1)
        self.assertTrue(all(count <= 2 for count in scenario.counts.values()))
        self.assertNotIn(scenario.full.signed, scenario.requests)

        with TemporaryDirectory() as parent:
            paths = []

            @contextmanager
            def tracked_staging():
                self.assertFalse(any(path.exists() for path in paths))
                with TemporaryDirectory(dir=parent) as directory:
                    paths.append(Path(directory))
                    yield directory

            scenario = Scenario(self.example, two=True)
            scenario.full.overrides[scenario.full.signed, 1] = (200, URLError(TOKEN), [])
            with patch.object(reader, "TemporaryDirectory", tracked_staging):
                result = self.negative(scenario, "FONTE_INDISPONIVEL", forced=True)
            self.assertEqual((result.api_calls, result.downloaded_bytes, len(paths)), (15, len(scenario.pulse.raw), 2))
            self.assertEqual(list(Path(parent).iterdir()), [])

        scenario = Scenario(self.example, two=True)
        fixture, original_open = scenario.full, scenario.full.open

        def interrupted_open(request, *, timeout):
            response = original_open(request, timeout=timeout)
            if request.full_url == fixture.signed:
                original_read = response.read

                def interrupted_read(size):
                    if response.read_sizes:
                        raise IncompleteRead(b"truncado", size)
                    return original_read(size)

                response.read = interrupted_read
            return response

        with patch.object(fixture, "open", interrupted_open):
            result = self.negative(scenario, "FONTE_INDISPONIVEL")
        self.assertEqual(result.downloaded_bytes, len(scenario.pulse.raw) + reader.CHUNK + len(b"truncado"))
