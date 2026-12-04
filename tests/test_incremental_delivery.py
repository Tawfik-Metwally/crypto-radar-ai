from collections import Counter
from contextlib import ExitStack, closing, contextmanager
from copy import deepcopy
from dataclasses import replace
import gzip
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter, process_time
import unittest
from unittest.mock import Mock, patch
import zlib

from crypto_radar import incremental_delivery as delivery
from crypto_radar import private_delivery as legacy
from crypto_radar.informational_evidence import informational_lines
from crypto_radar.incremental_pulse import PULSE_PERIODS
from crypto_radar.market import BITSTAMP, MARKETS, REPORT_PERIODS, MarketError, floor_period, utc_text
from crypto_radar.storage import write_bytes, write_json
from test_incremental_core import CUT, ENGINE, ETH, SETTINGS, WORKFLOW, SyntheticSpot

NEW_CUT = CUT + 300
REVISIONS = {"motor": ENGINE, "workflow": WORKFLOW}
NEW_REVISIONS = {"motor": ENGINE, "workflow": "c" * 40}
FULL_ONLY = ("research_archive", "selection_plan", "coinalyze_spot", "consolidate_history", "save_private_archive",
             "check_archive", "record_report", "build_report", "module_quality", "consolidate", "save_report")
CURRENT = ("collect_kraken", "dominance", "collect_coinalyze", "collect_context", "cmc", "portfolio")


def paper(as_of):
    return {"versao": 3, "estado_dados": "ATUALIZADO", "referencia_utc": utc_text(floor_period(as_of, 60)),
            "mercados_com_lacuna": [], "ordens_limite": {}, "eventos_ordens": [], "caixa_reservado_usd": 0,
            "integridade_operacional": {"estado": "CONFIRMADO", "commit": "d" * 40, "provas_estado": "OK",
                                        "temporal": {"state": "VERIFICADO"}}}


def archive(directory, _research, operating, _settings):
    data = gzip.compress(b'{"sintetico":true}', mtime=0)
    filename = "market_data.json.gz"
    write_bytes(directory / filename, data)
    return {"estado": "DISPONÍVEL", "arquivo": filename, "lacunas": [], "sha256_gzip": sha256(data).hexdigest(),
            "historico_operacional": operating[0],
            "mercados": {market: {"periodos": {p: {"fechados": 3} for p in ("1h", "1d")}} for market in MARKETS}}


@contextmanager
def world(cut=CUT, *, backend=legacy, overrides=None):
    """Provedores e callback em memória, com o renderer e SQLite FULL originais."""
    kraken = {"estado": "CONFIRMADO", "rede": "Kraken Futures", "referencia_utc": utc_text(cut),
              "referencias_por_ativo": backend.SYMBOLS,
              "mercados": {symbol: {"estado": "CONFIRMADO", "explicacao": "Sintético.",
                                    "open_interest": {"atual": {"base": 7}}} for symbol in backend.SYMBOLS.values()}}
    fixtures = {
        "collect_kraken": kraken,
        "dominance": {"estado": "CALCULADO", "metodologia": "sintética", "amostras": 95,
                      "observado_em_utc": utc_text(cut), "motivo": "Fixture sintética."},
        "collect_coinalyze": {"fonte": "Coinalyze", "estado": "PROVA SINTÉTICA", "ativos": {},
                              "escopo": "Fixture", "referencia_utc": utc_text(cut)},
        "collect_context": {"estado": "SINTÉTICO", "noticias": {"estado": "SINTÉTICO", "macro": {"estado": "SINTÉTICO"}}},
        "cmc": {"fonte": "CoinMarketCap", "autorizacao": "PENDENTE", "series": {}, "estado": "SINTÉTICO"},
        "research_archive": {}, "selection_plan": ({}, {}), "coinalyze_spot": ({}, {}, []),
        "consolidate_history": ({"exportados": 0}, {}), "check_archive": {"estado": "SINTÉTICO"},
    }
    overrides = overrides or {}
    with ExitStack() as stack:
        mocks = {}
        for name, response in fixtures.items():
            target, attr = ((backend.coinmarketcap, "collect") if name == "cmc" else
                            (backend.coinalyze_spot, "collect") if name == "coinalyze_spot" else (backend, name))
            option = overrides.get(name, response)
            kwargs = {"side_effect": option} if isinstance(option, Exception) else {"return_value": deepcopy(option)}
            mocks[name] = stack.enter_context(patch.object(target, attr, **kwargs))
        for name in ("record_report", "build_report", "module_quality", "consolidate", "save_report",
                     "spot_futures_comparison"):
            mocks[name] = stack.enter_context(patch.object(backend, name, wraps=getattr(backend, name)))
        mocks["save_private_archive"] = stack.enter_context(patch.object(backend, "save_private_archive", side_effect=archive))
        mocks["Client"] = stack.enter_context(patch.object(backend, "Client", return_value=object()))
        stack.enter_context(patch.object(backend, "time", return_value=cut))
        stack.enter_context(patch.object(delivery, "time", return_value=cut))
        mocks["portfolio"] = Mock(side_effect=overrides.get("portfolio", paper))
        yield mocks


def read(directory, name=delivery.MANIFEST):
    return json.loads((directory / name).read_bytes())


def receipt(directory):
    """A fixture simula o adaptador confiável externo, sem ler ZIP ou GitHub."""
    manifest = (directory / delivery.MANIFEST).read_bytes()
    radar = (directory / "radar.json").read_bytes()
    context = (directory / delivery.CONTEXT).read_bytes()
    origin = {"run_id": 42, "motor_sha": ENGINE, "workflow_sha": WORKFLOW, "radar_sha256": sha256(radar).hexdigest()}
    return delivery.VerifiedFull("Tawfik-Metwally/crypto-radar-data", "kraken-privado.yml", "main", "success",
                                 "workflow_dispatch", 42, 900, "e" * 64, CUT + 86400,
                                 sha256(manifest).hexdigest(), origin, manifest, context, radar)


def changed_manifest(evidence, edit):
    value = json.loads(evidence.manifest_raw)
    edit(value)
    raw = delivery.canonical_bytes(value)
    return replace(evidence, manifest_raw=raw, manifest_sha256=sha256(raw).hexdigest())


def rebound_full(evidence, edit_radar, edit_context=None):
    radar = json.loads(evidence.radar_raw)
    edit_radar(radar)
    radar_raw = delivery.canonical_bytes(radar)
    origin = {**evidence.origin, "radar_sha256": sha256(radar_raw).hexdigest()}
    context = json.loads(evidence.context_raw)
    context["origem"] = origin
    if edit_context is not None:
        edit_context(context)
    context_raw = delivery.canonical_bytes(context)
    context_sha = sha256(context_raw).hexdigest()

    def bind(manifest):
        manifest["contexto"].update(origem=origin, sha256=context_sha)
        manifest["arquivos"]["radar.json"] = {"sha256": origin["radar_sha256"], "bytes": len(radar_raw)}
        manifest["arquivos"][delivery.CONTEXT] = {"sha256": context_sha, "bytes": len(context_raw)}

    return changed_manifest(replace(evidence, origin=origin, radar_raw=radar_raw, context_raw=context_raw), bind)


def make_full(directory, source, calls, *, enabled=True):
    opts = {"enabled": True, "run_id": 42} if enabled else {}
    return delivery.collect_incremental_report(directory, CUT, SETTINGS, source, portfolio=calls["portfolio"],
                                              revisions=REVISIONS, **opts)


def sqlite_projection(path):
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        return [(signature, cut, json.loads(zlib.decompress(raw))) for signature, cut, raw in
                db.execute("SELECT assinatura, referencia, dados FROM snapshots ORDER BY 1, 2")]


def private_fingerprints(backend=legacy):
    with TemporaryDirectory() as tmp, world(backend=backend) as calls:
        directory = Path(tmp)
        source = SyntheticSpot()
        result = backend.collect_report(directory, CUT, SETTINGS, source, portfolio=calls["portfolio"],
                                        revisions=REVISIONS)
        data = {path.name: path.read_bytes() for path in directory.iterdir() if path.suffix != ".sqlite3"}
        data.update(sqlite=delivery.canonical_bytes([list(row) for row in sqlite_projection(directory / "historico.sqlite3")]),
                    coverage=delivery.canonical_bytes(list(result)),
                    calls=delivery.canonical_bytes({
                        "source": [list(row) for row in sorted(source.calls)], "ticks": source.ticks,
                        "providers": {key: mock.call_count for key, mock in calls.items()}}))
        return {name: sha256(body).hexdigest() for name, body in sorted(data.items())}


def measurements():
    pairs = []
    for _ in range(5):
        with TemporaryDirectory() as tmp:
            directory = Path(tmp)
            full_source, pulse_source = SyntheticSpot(), SyntheticSpot()
            with world() as calls:
                wall, cpu = perf_counter(), process_time()
                _, status = make_full(directory / "full", full_source, calls)
                wall_full, cpu_full = perf_counter() - wall, process_time() - cpu
                assert status == 0
                full_counts = {key: mock.call_count for key, mock in calls.items()}
            verified = receipt(directory / "full")
            with world(NEW_CUT) as calls:
                wall, cpu = perf_counter(), process_time()
                _, status = delivery.collect_incremental_report(directory / "pulse", NEW_CUT, SETTINGS, pulse_source,
                    enabled=True, mode="PULSE", run_id=43, revisions=NEW_REVISIONS, verified_full=verified,
                    portfolio=calls["portfolio"])
                wall_pulse, cpu_pulse = perf_counter() - wall, process_time() - cpu
                assert status == 0
                pulse_counts = {key: mock.call_count for key, mock in calls.items()}
            envelope = read(directory / "pulse", "pulso_privado.json")
            pairs.append({"full_ms": [round(x * 1000, 3) for x in (wall_full, cpu_full)],
                          "pulse_ms": [round(x * 1000, 3) for x in (wall_pulse, cpu_pulse)],
                          "calls": [dict(Counter(x[1] for x in s.calls)) for s in (full_source, pulse_source)],
                          "ticks": [full_source.ticks, pulse_source.ticks], "domains": [full_counts, pulse_counts],
                          "bytes": {"radar": len(verified.radar_raw), "context": len(verified.context_raw),
                                    "full_manifest": len(verified.manifest_raw),
                                    "core": len(delivery.canonical_bytes(envelope["tecnico"])),
                                    "envelope": (directory / "pulse/pulso_privado.json").stat().st_size,
                                    "pulse_manifest": (directory / "pulse" / delivery.MANIFEST).stat().st_size,
                                    "duplicated_domains": sum(len(delivery.canonical_bytes(envelope[key])) for key in
                                                              ("derivativos", "carteira_simulada")),
                                    "full_files": sum(p.stat().st_size for p in (directory / "full").iterdir()),
                                    "pulse_files": sum(p.stat().st_size for p in (directory / "pulse").iterdir())}})
    return {"pairs": pairs, "medians_ms": {key: [median(row[key][i] for row in pairs) for i in range(2)]
                                         for key in ("full_ms", "pulse_ms")}}


class IncrementalDeliveryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with TemporaryDirectory() as tmp, world() as calls:
            directory = Path(tmp)
            source = SyntheticSpot()
            cls.full_result = make_full(directory, source, calls)
            cls.evidence = receipt(directory)
            cls.files = {name: (directory / name).read_bytes() for name in (*delivery.FULL_FILES, delivery.CONTEXT)}
            cls.sqlite = sqlite_projection(directory / "historico.sqlite3")
            cls.full_counts = {key: mock.call_count for key, mock in calls.items()}
            cls.full_calls = source.calls
            cls.full_ticks = source.ticks

    def collect(self, path, calls, *, source=None, cut=NEW_CUT, **overrides):
        source = SyntheticSpot() if source is None else source
        options = {"portfolio": calls["portfolio"], "mode": "PULSE", "enabled": True, "run_id": 43,
                   "revisions": NEW_REVISIONS, "verified_full": self.evidence}
        return delivery.collect_incremental_report(path, cut, SETTINGS, source, **{**options, **overrides})

    def assert_files(self, directory, names, *, sqlite=False):
        manifest = read(directory)
        self.assertEqual((directory / delivery.MANIFEST).read_bytes(), delivery.canonical_bytes(manifest))
        self.assertEqual(set(manifest["arquivos"]), set(names))
        self.assertEqual({path.name for path in directory.iterdir()},
                         {*names, delivery.MANIFEST, *({"historico.sqlite3"} if sqlite else set())})
        for name in names:
            raw = (directory / name).read_bytes()
            self.assertEqual(manifest["arquivos"][name], {"sha256": sha256(raw).hexdigest(), "bytes": len(raw)})
        return manifest

    def assert_full_legacy_files(self, disabled, incremental, scratch):
        field = "evidencia_informacional"
        before = json.loads(disabled["radar.json"])
        after = json.loads(incremental["radar.json"])
        self.assertEqual(set(before["mercados"]), set(MARKETS))
        self.assertEqual(set(after["mercados"]), set(MARKETS))
        for market in MARKETS:
            self.assertNotIn(field, before["mercados"][market], "DI presente no FULL legado")
            item = after["mercados"][market]
            self.assertIn(field, item, "DI ausente no FULL incremental")
            block = item[field]
            self.assertIsInstance(block, dict)
            self.assertIs(type(block["versao"]), int)
            self.assertEqual(block["versao"], 1)
            self.assertEqual(block["mercado"], market)

        # O join do renderer acrescenta um LF antes da primeira linha vazia do
        # bloco. A última linha vazia mantém o LF final da seção.
        lines = informational_lines(after["mercados"])
        heading = "## Evidência informacional"
        self.assertEqual(lines[:3], ["", heading, ""])
        self.assertEqual(lines[-1], "")
        self.assertEqual(len(lines), len(MARKETS) + 5)
        suffix = ("\n" + "\n".join(lines)).encode("utf-8")
        markdown = incremental["radar.md"]
        self.assertEqual(markdown.split(b"\n").count(heading.encode("utf-8")), 1)
        self.assertTrue(markdown.endswith(suffix), "seção DI final diferente do renderer")
        self.assertEqual(markdown.removesuffix(suffix), disabled["radar.md"], "linhas Markdown legadas divergentes")

        # A serialização original também impede que chaves JSON duplicadas
        # sejam ocultadas pela decodificação antes da projeção.
        write_json(scratch, after)
        self.assertEqual(scratch.read_bytes(), incremental["radar.json"], "serialização incremental divergente")
        projected = deepcopy(after)
        for market in MARKETS:
            del projected["mercados"][market][field]
        self.assertTrue(projected == before, "campos JSON legados divergentes")
        write_json(scratch, projected)
        self.assertEqual(scratch.read_bytes(), disabled["radar.json"], "bytes JSON legados divergentes")
        for name in delivery.FULL_FILES:
            if name not in ("radar.json", "radar.md"):
                self.assertEqual(incremental[name], disabled[name], f"bytes divergentes em {name}")

    def assert_full_legacy_negative_controls(self, disabled, scratch):
        field = "evidencia_informacional"
        controls = (
            ("campo legado adulterado", "campos JSON legados divergentes"),
            ("DI incremental ausente", "DI ausente no FULL incremental"),
            ("DI no legado", "DI presente no FULL legado"),
            ("linha Markdown legada adulterada", "linhas Markdown legadas divergentes"),
            ("outro arquivo adulterado", "bytes divergentes em kraken.json"),
        )
        for label, expected in controls:
            with self.subTest(negative_control=label):
                before, after = dict(disabled), dict(self.files)
                if label == "linha Markdown legada adulterada":
                    first, separator, rest = after["radar.md"].partition(b"\n")
                    after["radar.md"] = first + b" adulterada" + separator + rest
                elif label == "outro arquivo adulterado":
                    after["kraken.json"] += b"\n"
                else:
                    report = json.loads(after["radar.json"])
                    item = report["mercados"][BITSTAMP]
                    if label == "DI no legado":
                        original = json.loads(before["radar.json"])
                        original["mercados"][BITSTAMP][field] = item[field]
                        write_json(scratch, original)
                        before["radar.json"] = scratch.read_bytes()
                    else:
                        if label == "DI incremental ausente":
                            del item[field]
                        else:
                            report["referencia_utc"] = utc_text(CUT - 60)
                        write_json(scratch, report)
                        after["radar.json"] = scratch.read_bytes()
                with self.assertRaisesRegex(AssertionError, expected):
                    self.assert_full_legacy_files(before, after, scratch)

    def test_default_full_and_opt_in_preserve_legacy_bytes_and_sqlite_projection(self):
        with TemporaryDirectory() as tmp, world() as calls:
            directory = Path(tmp)
            source = SyntheticSpot()
            self.assertEqual(make_full(directory, source, calls, enabled=False), self.full_result)
            self.assertEqual({p.name for p in directory.iterdir()}, {*delivery.FULL_FILES, "historico.sqlite3"})
            disabled = {name: (directory / name).read_bytes() for name in delivery.FULL_FILES}
            self.assertEqual(sqlite_projection(directory / "historico.sqlite3"), self.sqlite)
            self.assertEqual(Counter(self.full_calls), Counter(source.calls))
            self.assertEqual((len(source.calls), source.ticks, self.full_ticks), (45, 1, 1))
            self.assertEqual({key: mock.call_count for key, mock in calls.items()}, self.full_counts)
            calls["portfolio"].assert_called_once_with(CUT)
        with TemporaryDirectory() as tmp:
            scratch = Path(tmp) / "projection.json"
            self.assert_full_legacy_files(disabled, self.files, scratch)
            self.assert_full_legacy_negative_controls(disabled, scratch)
        value = json.loads(self.evidence.manifest_raw)
        self.assertEqual(self.evidence.radar_raw, self.files["radar.json"])
        self.assertEqual(self.evidence.context_raw, self.files[delivery.CONTEXT])
        self.assertEqual(set(value["arquivos"]), set(self.files))
        for name, raw in self.files.items():
            self.assertEqual(value["arquivos"][name], {"sha256": sha256(raw).hexdigest(), "bytes": len(raw)})
        self.assertEqual(value["modo"], "FULL")
        self.assertEqual(value["contexto"]["origem"], self.evidence.origin)
        self.assertEqual(value["contexto"]["estado"], "DISPONIVEL")
        self.assertEqual(json.loads(self.evidence.context_raw)["origem"], self.evidence.origin)
        self.assertEqual(value["contexto"]["sha256"], sha256(self.evidence.context_raw).hexdigest())
        self.assertEqual(value["arquivos"]["radar.json"]["sha256"], sha256(self.evidence.radar_raw).hexdigest())
        self.assertEqual(value["arquivos"][delivery.CONTEXT]["bytes"], len(self.evidence.context_raw))

    def test_invalid_inputs_and_existing_outputs_have_no_side_effects(self):
        cases = ({"enabled": 1}, {"mode": "pulse"}, {"run_id": True}, {"revisions": {"motor": ENGINE}},
                 {"portfolio": None}, {"mode": "AUTO", "enabled": False},
                 {"mode": "FULL", "enabled": False, "run_id": None})
        with TemporaryDirectory() as tmp, world() as calls:
            source = SyntheticSpot()
            directory = Path(tmp) / "new"
            for opts in cases:
                with self.subTest(opts=opts), self.assertRaises(ValueError):
                    self.collect(directory, calls, source=source, **opts)
                self.assertFalse(directory.exists())
            with self.assertRaises(ValueError):
                self.collect(directory, calls, cut=True)
            directory.mkdir()
            sentinel = directory / "radar.json"
            sentinel.write_bytes(b"preservar")
            with self.assertRaisesRegex(ValueError, "DIRETORIO_INVALIDO"):
                self.collect(directory, calls, source=source)
            self.assertEqual(sentinel.read_bytes(), b"preservar")
            self.assertEqual((source.calls, source.ticks), ([], 0))
            for name in CURRENT:
                calls[name].assert_not_called()

    def test_full_gates_preserve_legacy_return_and_ignore_reference(self):
        def wrong_temporal(cut):
            value = paper(cut)
            value["integridade_operacional"]["temporal"] = {"estado": "VERIFICADO"}
            return value

        self.assertTrue(delivery.paper_confirmed(paper(CUT), CUT))
        self.assertFalse(delivery.paper_confirmed(wrong_temporal(CUT), CUT))
        cases = (({}, {}, "DISPONIVEL", None, 0),
                 ({"portfolio": wrong_temporal}, {}, "INDISPONIVEL", "CARTEIRA_NAO_CONFIRMADA", 0),
                 ({"dominance": {"estado": "DESATUALIZADA", "metodologia": "sintética", "motivo": "Fixture."}}, {},
                  "INDISPONIVEL", "FULL_STATUS_NAO_ZERO", 1),
                 ({}, {(BITSTAMP, "1M"): lambda bars: bars[:-2]}, "INDISPONIVEL", "COBERTURA_INSUFICIENTE", 0),
                 ({}, {(BITSTAMP, "1d"): lambda bars: bars[:-1] + [replace(bars[-1], taker_buy_base=1e4)]},
                  "INDISPONIVEL", "CONTEXTO_INVALIDO", 0))
        for options, changes, state, reason, expected_status in cases:
            with self.subTest(reason=reason), TemporaryDirectory() as tmp, world(CUT, overrides=options) as calls:
                directory = Path(tmp)
                source = SyntheticSpot(changes)
                _, status = self.collect(directory, calls, cut=CUT, mode="FULL", verified_full=object(), source=source,
                                         revisions=REVISIONS, run_id=42)
                self.assertEqual(status, expected_status)
                names = (*delivery.FULL_FILES, delivery.CONTEXT) if reason is None else delivery.FULL_FILES
                manifest = self.assert_files(directory, names, sqlite=True)
                self.assertEqual(manifest["motivo_modo"], "FORCADO_FULL")
                self.assertEqual((manifest["contexto"]["estado"], manifest["contexto"]["motivo"]), (state, reason))
                if reason:
                    self.assertTrue(all(value is None for key, value in manifest["contexto"].items()
                                        if key not in ("estado", "motivo")))
                calls["portfolio"].assert_called_once_with(CUT)

    def test_auto_valid_pulse_and_sqlite_passthrough(self):
        for restored in (False, True):
            with self.subTest(restored=restored), TemporaryDirectory() as tmp, world(NEW_CUT) as calls:
                directory = Path(tmp)
                sqlite = directory / "historico.sqlite3"
                if restored:
                    sqlite.write_bytes(b"copia anterior intocada")
                source = SyntheticSpot()
                before = deepcopy(self.evidence)
                coverage, status = self.collect(directory, calls, source=source, mode="AUTO",
                                                cmc_key="mock-cmc", coinalyze_key="mock-cz", permissions=("coinmarketcap",))
                self.assertEqual((coverage["spot"], coverage["kraken"], status), (30, 4, 0))
                self.assertEqual(self.evidence, before)
                manifest = self.assert_files(directory, delivery.PULSE_FILES, sqlite=restored)
                self.assertEqual((manifest["modo"], manifest["motivo_modo"]), ("PULSE", "CONTEXTO_VALIDO"))
                self.assertEqual(manifest["modulos"]["swing_trade"], {"estado": "REFERENCIA_FULL", "referencia_utc": utc_text(CUT)})
                self.assertEqual(manifest["modulos"]["comparacao_sqlite"], {"estado": "NAO_AVALIADO", "referencia_utc": None})
                self.assertEqual(manifest["contexto"]["origem"]["workflow_sha"], WORKFLOW)
                self.assertEqual(manifest["revisoes"]["workflow"], NEW_REVISIONS["workflow"])
                wrapper = read(directory, "pulso_privado.json")
                self.assertEqual(wrapper["historico_referencia"]["run_id"], 42)
                self.assertEqual(wrapper["carteira_simulada"], read(directory, "carteira.json"))
                for key in ("radar_btc", "swing_trade", "cenarios_btc", "ranking"):
                    self.assertNotIn(key, wrapper)
                self.assertEqual(Counter(source.calls), Counter((m, p, SETTINGS.historico, NEW_CUT)
                                                                for m in MARKETS for p in PULSE_PERIODS))
                self.assertEqual(source.ticks, 1)
                for name in CURRENT:
                    self.assertEqual(calls[name].call_count, 1, name)
                    self.assertEqual(calls[name].call_args.args[0], NEW_CUT)
                calls["cmc"].assert_called_once_with(NEW_CUT, "mock-cmc", True)
                calls["collect_coinalyze"].assert_called_once_with(NEW_CUT, "mock-cz", client=calls["Client"].return_value)
                for name in FULL_ONLY:
                    calls[name].assert_not_called()
                if restored:
                    self.assertEqual(sqlite.read_bytes(), b"copia anterior intocada")

    def test_invalid_evidence_auto_falls_back_and_forced_pulse_refuses(self):
        ev = self.evidence
        variants = (
            (None, "SEM_CONTEXTO"), (replace(ev, artifact_expires_at=NEW_CUT), "EVIDENCIA_INVALIDA"),
            (replace(ev, manifest_sha256="0" * 64), "EVIDENCIA_INVALIDA"),
            (replace(ev, radar_raw=ev.radar_raw + b" "), "EVIDENCIA_INVALIDA"),
            (replace(ev, context_raw=ev.context_raw + b" "), "EVIDENCIA_INVALIDA"),
            (replace(ev, origin={**ev.origin, "motor_sha": "0" * 40}), "EVIDENCIA_INVALIDA"),
            (replace(ev, origin={**ev.origin, "workflow_sha": "0" * 40}), "EVIDENCIA_INVALIDA"),
            (replace(ev, repo="outro"), "EVIDENCIA_INVALIDA"), (replace(ev, branch="other"), "EVIDENCIA_INVALIDA"),
            (replace(ev, event="push"), "EVIDENCIA_INVALIDA"), (replace(ev, conclusion="failure"), "EVIDENCIA_INVALIDA"),
            (replace(ev, run_id=43), "EVIDENCIA_INVALIDA"), (replace(ev, artifact_id=True), "EVIDENCIA_INVALIDA"),
            (replace(ev, radar_raw=b" " * (delivery.MAX_RADAR_BYTES + 1)), "EVIDENCIA_INVALIDA"),
            (changed_manifest(ev, lambda m: m.update(modo="PULSE")), "EVIDENCIA_INVALIDA"),
            (changed_manifest(ev, lambda m: m["arquivos"].pop("radar.md")), "EVIDENCIA_INVALIDA"),
            (changed_manifest(ev, lambda m: m["modulos"]["p04"].update(extra=True)), "EVIDENCIA_INVALIDA"),
            (changed_manifest(ev, lambda m: m["contexto"].update(expira_em_utc=utc_text(NEW_CUT))), "EVIDENCIA_INVALIDA"),
        )
        for ordinal, (evidence, reason) in enumerate(variants):
            with self.subTest(case=ordinal), TemporaryDirectory() as tmp, world(NEW_CUT) as calls:
                path = Path(tmp) / "out"
                source = SyntheticSpot()
                with self.assertRaisesRegex(ValueError, f"^{reason}$"):
                    self.collect(path, calls, source=source, verified_full=evidence)
                self.assertFalse(path.exists())
                self.assertEqual((source.calls, source.ticks), ([], 0))
                for name in CURRENT:
                    calls[name].assert_not_called()
                _, status = self.collect(path, calls, source=source, mode="AUTO", verified_full=evidence)
                self.assertEqual(status, 0)
                self.assertEqual(read(path)["motivo_modo"], reason)
                self.assertEqual((len(source.calls), source.ticks), (45, 1))
                calls["portfolio"].assert_called_once_with(NEW_CUT)
        self.assertEqual(delivery.plan_mode("AUTO", ev, NEW_CUT, replace(SETTINGS, historico=251), ENGINE, 43)[:2],
                         ("FULL", "CONFIGURACAO_DIVERGENTE"))
        self.assertEqual(delivery.plan_mode("AUTO", ev, CUT - 1, SETTINGS, ENGINE, 43)[:2],
                         ("FULL", "CONTEXTO_INVALIDO"))
        self.assertEqual(delivery.plan_mode("AUTO", ev, CUT + 86400 - 1, SETTINGS, ENGINE, 43)[:2],
                         ("FULL", "NOVO_FECHAMENTO"))

    def test_rehashed_context_still_needs_independent_origin_and_valid_schema(self):
        ev = self.evidence
        for field, value, code in (("origem", {**ev.origin, "workflow_sha": "f" * 40}, "PROVENIENCIA_DIVERGENTE"),
                                   ("versao", True, "CONTEXTO_INVALIDO")):
            context = json.loads(ev.context_raw)
            context[field] = value
            raw = delivery.canonical_bytes(context)
            digest = sha256(raw).hexdigest()

            def bind(manifest):
                manifest["arquivos"][delivery.CONTEXT] = {"sha256": digest, "bytes": len(raw)}
                manifest["contexto"]["sha256"] = digest

            forged = changed_manifest(replace(ev, context_raw=raw), bind)
            with self.subTest(field=field), TemporaryDirectory() as tmp, world(NEW_CUT) as calls:
                source = SyntheticSpot()
                path = Path(tmp) / "out"
                with self.assertRaisesRegex(ValueError, f"^{code}$"):
                    self.collect(path, calls, source=source, verified_full=forged)
                self.assertFalse(path.exists())
                self.assertEqual((source.calls, source.ticks), ([], 0))
                calls["portfolio"].assert_not_called()
                _, status = self.collect(path, calls, source=source, mode="AUTO", verified_full=forged)
                self.assertEqual(status, 0)
                self.assertEqual(read(path)["motivo_modo"], code)
                calls["portfolio"].assert_called_once_with(NEW_CUT)

    def test_semantically_conflicting_full_radar_is_rejected_even_with_rebound_digests(self):
        def edit_temporal(radar, temporal):
            radar["carteira_simulada"]["integridade_operacional"]["temporal"] = temporal

        mutations = {
            "carteira_ausente": lambda radar: radar.pop("carteira_simulada"),
            "estado_bloqueado": lambda radar: edit_temporal(radar, {"state": "BLOQUEADO"}),
            "corte_pulse": lambda radar: radar["carteira_simulada"].update(referencia_utc=utc_text(floor_period(NEW_CUT, 60))),
            "alias_temporal": lambda radar: edit_temporal(radar, {"estado": "VERIFICADO"}),
            "configuracao_divergente": lambda radar: radar["configuracao"].update(historico=SETTINGS.historico + 1),
            "configuracao_ausente": lambda radar: radar.pop("configuracao"),
        }
        for name, edit in mutations.items():
            evidence = rebound_full(self.evidence, edit)
            context = delivery.validate_context(evidence.context_raw,
                expected_sha256=json.loads(evidence.manifest_raw)["arquivos"][delivery.CONTEXT]["sha256"],
                expected_origin=evidence.origin, as_of=NEW_CUT, settings=SETTINGS, engine_sha=ENGINE)
            self.assertEqual(context["referencia_utc"], utc_text(CUT))
            with self.subTest(case=name), TemporaryDirectory() as tmp, world(NEW_CUT) as calls:
                self.assert_reject_then_auto_full(Path(tmp) / "out", calls, evidence)

        conflicting = rebound_full(self.evidence, mutations["configuracao_divergente"],
                                   lambda context: context.update(
                                       configuracao_sha256=delivery.config_hash(replace(SETTINGS, historico=251))))
        self.assertEqual(delivery.plan_mode("AUTO", conflicting, NEW_CUT, SETTINGS, ENGINE, 43)[:2],
                         ("FULL", "CONFIGURACAO_DIVERGENTE"))

    def assert_reject_then_auto_full(self, path, calls, evidence):
        source = SyntheticSpot()
        with self.assertRaisesRegex(ValueError, "^EVIDENCIA_INVALIDA$"):
            self.collect(path, calls, source=source, verified_full=evidence)
        self.assertFalse(path.exists())
        self.assertEqual((source.calls, source.ticks), ([], 0))
        for name in CURRENT:
            calls[name].assert_not_called()
        _, status = self.collect(path, calls, source=source, mode="AUTO", verified_full=evidence)
        self.assertEqual(status, 0)
        self.assertEqual(read(path)["motivo_modo"], "EVIDENCIA_INVALIDA")
        self.assertEqual((len(source.calls), source.ticks), (45, 1))
        calls["portfolio"].assert_called_once_with(NEW_CUT)
        calls["build_report"].assert_called_once()

    def test_full_producer_does_not_build_context_when_radar_exceeds_reader_limit(self):
        with TemporaryDirectory() as tmp, world() as calls, patch.object(
                delivery, "MAX_RADAR_BYTES", len(self.files["radar.json"]) - 1), patch.object(
                delivery, "build_context") as builder:
            directory = Path(tmp)
            source = SyntheticSpot()
            self.assertEqual(make_full(directory, source, calls), self.full_result)
            manifest = self.assert_files(directory, delivery.FULL_FILES, sqlite=True)
            self.assertEqual(manifest["status_coleta"], 0)
            item = manifest["contexto"]
            self.assertEqual((item["estado"], item["motivo"]), ("INDISPONIVEL", "TAMANHO_RADAR_EXCEDIDO"))
            self.assertTrue(all(value is None for key, value in item.items() if key not in ("estado", "motivo")))
            for name in delivery.FULL_FILES:
                self.assertEqual((directory / name).read_bytes(), self.files[name])
            calls["portfolio"].assert_called_once_with(CUT)
            self.assertEqual((len(source.calls), source.ticks), (45, 1))
            builder.assert_not_called()

    def test_oversize_context_is_rejected_before_hashing_or_decoding(self):
        evidence = rebound_full(self.evidence, lambda _: None,
                                lambda context: context.update(excesso="x" * delivery.MAX_CONTEXT_BYTES))
        self.assertGreater(len(evidence.context_raw), delivery.MAX_CONTEXT_BYTES)
        with TemporaryDirectory() as tmp, world(NEW_CUT) as calls, patch.object(
                delivery, "validate_context", wraps=delivery.validate_context) as validator, patch.object(
                delivery, "sha256", wraps=sha256) as digest:
            self.assert_reject_then_auto_full(Path(tmp) / "out", calls, evidence)
            validator.assert_not_called()
            self.assertNotIn(unittest.mock.call(evidence.context_raw), digest.call_args_list)

    def test_pulse_gates_sanitize_series_and_keep_paper_once(self):
        def invalid_volume(bars):
            return bars[:-1] + [replace(bars[-1], taker_buy_base=bars[-1].volume + 1)]

        def unavailable(_):
            raise MarketError("fixture ausente")

        cases = (
            ({}, {(ETH, "5m"): invalid_volume, (ETH, "1h"): unavailable}, True, 28, 4),
            ({"collect_kraken": {"estado": "INDISPONÍVEL", "mercados": {}}}, {}, True, 30, 0),
            ({"dominance": {"estado": "DESATUALIZADA", "metodologia": "sintética"}}, {}, True, 30, 4),
            ({"portfolio": ValueError("oculto")}, {}, False, 30, 4),
        )
        for options, changes, confirmed, spot, kraken in cases:
            with self.subTest(spot=spot, confirmed=confirmed, kraken=kraken), TemporaryDirectory() as tmp, world(
                    NEW_CUT, overrides=options) as calls:
                path = Path(tmp)
                source = SyntheticSpot(changes)
                coverage, status = self.collect(path, calls, source=source, mode="AUTO")
                self.assertEqual((coverage["spot"], coverage["kraken"], coverage["carteira_confirmada"], status),
                                 (spot, kraken, confirmed, 1))
                self.assertEqual((len(source.calls), source.ticks), (30, 1))
                calls["portfolio"].assert_called_once_with(NEW_CUT)
                if changes:
                    observed = calls["spot_futures_comparison"].call_args.args[0]
                    self.assertTrue(observed)
                    self.assertTrue(observed.keys().isdisjoint(changes))
                wrapper = read(path, "pulso_privado.json")
                self.assertTrue(wrapper["solicitar_full"])
                self.assertEqual(wrapper["motivos_full"][0], "COBERTURA_PULSO_INCOMPLETA")
                if not confirmed:
                    self.assertEqual(wrapper["carteira_simulada"]["estado_dados"], "FONTE INDISPONÍVEL")
                    self.assertNotIn("oculto", str(wrapper))
                self.assert_files(path, delivery.PULSE_FILES)

    def test_macro_preliminary_and_oversize_do_not_trigger_second_mode(self):
        context = json.loads(self.evidence.context_raw)
        pivot = context["mercados"][BITSTAMP]["periodos"]["1d"]["ultimo_fundo_protegido"]["pivo"]["preco"]

        def lower(bars):
            return bars[:-1] + [replace(bars[-1], open=pivot, close=pivot - 1, low=pivot - 2, high=pivot + 1)]

        for limit, status in ((delivery.MAX_PULSE_BYTES, 0), (100, 1)):
            with self.subTest(limit=limit), TemporaryDirectory() as tmp, world(NEW_CUT) as calls, patch.object(
                    delivery, "MAX_PULSE_BYTES", limit):
                path = Path(tmp)
                result = self.collect(path, calls, source=SyntheticSpot({(BITSTAMP, "5m"): lower}), mode="AUTO")
                wrapper = read(path, "pulso_privado.json")
                self.assertEqual(result[1], status)
                self.assertIn("OBSERVACAO_MACRO_PRELIMINAR", wrapper["motivos_full"])
                if status:
                    self.assertIsNone(wrapper["tecnico"])
                    self.assertEqual(wrapper["motivo"], "TAMANHO_PULSO_EXCEDIDO")
                    self.assertEqual(wrapper["carteira_simulada"], paper(NEW_CUT))
                else:
                    self.assertEqual(wrapper["motivos_full"], ["OBSERVACAO_MACRO_PRELIMINAR"])
                calls["portfolio"].assert_called_once_with(NEW_CUT)
                calls["build_report"].assert_not_called()
                self.assert_files(path, delivery.PULSE_FILES)

    def test_write_failure_or_unexpected_provider_error_is_not_retried(self):
        for provider in (False, True):
            with self.subTest(provider=provider), TemporaryDirectory() as tmp, world(NEW_CUT, overrides=(
                    {"collect_context": RuntimeError("sintético")} if provider else {})) as calls, patch.object(
                    delivery, "write_manifest", side_effect=OSError("sintético")):
                path = Path(tmp)
                with self.assertRaises(RuntimeError if provider else OSError):
                    self.collect(path, calls)
                calls["portfolio"].assert_called_once_with(NEW_CUT)
                calls["build_report"].assert_not_called()
                self.assertFalse((path / delivery.MANIFEST).exists())
