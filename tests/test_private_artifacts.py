from base64 import encodebytes
from collections import Counter
from contextlib import contextmanager
from copy import deepcopy
from dataclasses import replace
from email.message import Message
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from stat import S_IFLNK
from struct import pack
from tempfile import TemporaryDirectory
from time import perf_counter, process_time
import tracemalloc
import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from warnings import catch_warnings, simplefilter
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile, ZipInfo

from crypto_radar import private_artifacts as reader
from crypto_radar.incremental_delivery import CONTEXT, FULL_FILES, MANIFEST, context_inputs, plan_mode
from crypto_radar.market import period_boundary, utc_text
from crypto_radar.strategic_context import canonical_bytes
from test_incremental_core import CUT, ENGINE, SETTINGS, WORKFLOW as HEAD
from test_incremental_delivery import NEW_CUT, rebound_full, receipt
from test_p04_incremental_delivery import P04Market, SCOPES, analytic_world, run_delivery

RUN, CURRENT_RUN, ID, WORKFLOW_ID, REPO_ID = 42, 43, 721, 33, 11
TOKEN = "token-sintetico"
SIGNED = "https://fixture.blob.core.windows.net/arquivo?sig=assinatura-sintetica"
WORKFLOW = b"workflow aprovado (fixture)\n"
LAUNCHER = b"acionador aprovado (fixture)\n"
TRUST = reader.TrustedDelivery(ENGINE, sha256(WORKFLOW).hexdigest(), sha256(LAUNCHER).hexdigest())
ROOT = reader.API_ROOT
WORKFLOW_URL = f"{ROOT}/actions/workflows/{reader.WORKFLOW}"
RUN_URL = f"{ROOT}/actions/runs/{RUN}"
CONTENT_URLS = tuple(f"{ROOT}/contents/{path}?ref={HEAD}" for path in (reader.WORKFLOW_PATH, reader.LAUNCHER_PATH))
LIST_URL = f"{RUN_URL}/artifacts?per_page=10&page=1"
ARTIFACT_URL = f"{ROOT}/actions/artifacts/{ID}"
ZIP_URL = f"{ARTIFACT_URL}/zip"
JSON_URLS = (WORKFLOW_URL, RUN_URL, *CONTENT_URLS, LIST_URL, ARTIFACT_URL, RUN_URL, ARTIFACT_URL)


def make_zip(files, *, compression=ZIP_DEFLATED):
    sink = BytesIO()
    with ZipFile(sink, "w", compression=compression) as archive, catch_warnings():
        simplefilter("ignore", UserWarning)
        for name, body in files:
            archive.writestr(name, body)
    return sink.getvalue()


def make_full(scopes=SCOPES):
    with TemporaryDirectory() as directory, analytic_world(CUT) as (calls, _):
        path = Path(directory)
        assert run_delivery(path, CUT, "FULL", P04Market(), calls, scopes=scopes)[1] == 0
        return {name: (path / name).read_bytes() for name in (*FULL_FILES, CONTEXT, MANIFEST)}, receipt(path)


def rewrite_manifest(files, edit):
    manifest = json.loads(files[MANIFEST])
    edit(manifest)
    return {**files, MANIFEST: canonical_bytes(manifest)}


def rebound(files, evidence, edit_radar=lambda radar: None, edit_context=None):
    changed = rebound_full(evidence, edit_radar, edit_context)
    return {**files, "radar.json": changed.radar_raw, CONTEXT: changed.context_raw, MANIFEST: changed.manifest_raw}


def edit_central(raw, name, offset, value):
    """Ajusta um campo da entrada sintética do diretório central."""
    content = bytearray(raw)
    end = raw.rindex(b"PK\x05\x06")
    i = int.from_bytes(raw[end + 16:end + 20], "little")
    while i < end:
        assert raw[i:i + 4] == b"PK\x01\x02"
        size, extra, comment = (int.from_bytes(raw[i + j:i + j + 2], "little") for j in (28, 30, 32))
        if raw[i + 46:i + 46 + size] == name.encode("ascii"):
            content[i + offset:i + offset + len(value)] = value
            return bytes(content)
        i += 46 + size + extra + comment
    raise AssertionError(name)


def edit_eocd(raw, **fields):
    offsets = {"disk": (4, 2), "first_disk": (6, 2), "disk_count": (8, 2), "count": (10, 2),
               "central_size": (12, 4), "central_offset": (16, 4), "comment": (20, 2)}
    result = bytearray(raw)
    eocd = raw.rindex(b"PK\x05\x06")
    for field, value in fields.items():
        offset, width = offsets[field]
        result[eocd + offset:eocd + offset + width] = value.to_bytes(width, "little")
    return bytes(result)


class FakeClock:
    def __init__(self):
        self.value = 0

    def __call__(self):
        return self.value


class Response(BytesIO):
    def __init__(self, body, status, headers, advance):
        super().__init__(body)
        self.status = status
        self.headers = Message()
        for key, value in headers:
            self.headers[key] = value
        self.advance = advance
        self.read_sizes = []

    def getcode(self):
        return self.status

    def info(self):
        return self.headers

    def read(self, size=-1):
        assert 0 < size <= reader.CHUNK
        self.read_sizes.append(size)
        data = super().read(size)
        self.advance()
        return data


class Fixture:
    def __init__(self, files, *, raw=None, run_id=RUN, cut=CUT, head=HEAD, artifact_id=ID):
        self.raw = make_zip(files.items()) if raw is None else raw
        self.clock = FakeClock()
        self.open_step = 0
        self.read_step = 0
        self.signed = SIGNED
        self.requests = []
        self.seen = Counter()
        self.responses = []
        self.overrides = {}
        self.pages = {}
        self.run_url = f"{ROOT}/actions/runs/{run_id}"
        self.list_url = f"{self.run_url}/artifacts?per_page=10&page=1"
        self.artifact_url = f"{ROOT}/actions/artifacts/{artifact_id}"
        self.zip_url = f"{self.artifact_url}/zip"
        repo = {"id": REPO_ID, "full_name": reader.REPO, "private": True}
        self.run = {"id": run_id, "workflow_id": WORKFLOW_ID, "path": f"{reader.WORKFLOW_PATH}@main", "head_branch": "main",
                    "event": "workflow_dispatch", "status": "completed", "conclusion": "success", "run_attempt": 1,
                    "head_sha": head, "repository": repo, "head_repository": deepcopy(repo), "run_number": run_id - 30,
                    "created_at": utc_text(cut - 30), "run_started_at": utc_text(cut - 10), "updated_at": utc_text(cut + 10)}
        self.artifact = {"id": artifact_id, "name": reader.ARTIFACT, "expired": False, "expires_at": utc_text(cut + 172800),
                         "created_at": utc_text(cut + 2), "size_in_bytes": len(self.raw) + 1,
                         "digest": f"sha256:{sha256(self.raw).hexdigest()}",
                         "workflow_run": {"id": run_id, "repository_id": REPO_ID, "head_repository_id": REPO_ID,
                                          "head_branch": "main", "head_sha": head}}
        self.workflow = {"id": WORKFLOW_ID, "path": reader.WORKFLOW_PATH}
        self.listing = {"total_count": 1, "artifacts": [self.artifact]}
        self.sources = {f"{ROOT}/contents/{path}?ref={head}": {
            "type": "file", "path": path, "encoding": "base64", "size": len(source),
            "content": encodebytes(source).decode("ascii"), "download_url": "https://fora.invalid",
        } for path, source in ((reader.WORKFLOW_PATH, WORKFLOW), (reader.LAUNCHER_PATH, LAUNCHER))}

    def read(self, **kwargs):
        client = reader.GitHubReadClient(TOKEN, opener=self, clock=self.clock)
        options = {"run_id": RUN, "as_of": NEW_CUT, "settings": SETTINGS, "current_run_id": CURRENT_RUN,
                   "trust": TRUST, "reuse_authorized": True, "p04_scopes": SCOPES}
        return reader.read_verified_full(client, **{**options, **kwargs})

    def open(self, req, *, timeout):
        assert req.get_method() == "GET" and req.data is None
        assert timeout == min(reader.REQUEST_SECONDS, reader.READ_SECONDS - self.clock.value) and timeout > 0
        url = urlsplit(req.full_url)
        key = req.full_url
        headers = {k.lower(): v for k, v in req.header_items()}
        status, body, response_headers = 200, None, []
        if url.hostname == "api.github.com":
            assert url.scheme == "https" and url.port is None and url.username is None
            assert headers == {"authorization": f"Bearer {TOKEN}", "accept": "application/vnd.github+json",
                               "x-github-api-version": "2026-03-10"}
            key = url.path + (f"?{url.query}" if url.query else "")
            if key == self.zip_url:
                status, body, response_headers = 302, b"", [("Location", self.signed)]
            else:
                value = {WORKFLOW_URL: self.workflow, self.run_url: self.run, self.list_url: self.listing,
                         self.artifact_url: self.artifact, **self.sources, **self.pages}[key]
                body = canonical_bytes(value)
        else:
            assert key == self.signed and headers == {}
            body = self.raw
        self.requests.append(key)
        self.seen[key] += 1
        self.clock.value += self.open_step
        status, body, response_headers = self.overrides.get((key, self.seen[key]), (status, body, response_headers))
        if isinstance(body, Exception):
            raise body
        response = Response(body, status, response_headers, self.advance_read)
        self.responses.append(response)
        if status == 302:
            raise HTTPError(req.full_url, status, "redirect fixture", response.headers, response)
        return response

    def advance_read(self):
        self.clock.value += self.read_step


def artifact_measurements(files):
    rows = []
    original = reader.context_inputs

    def measured_context(*args, **kwargs):
        start, cpu = perf_counter(), process_time()
        try:
            return original(*args, **kwargs)
        finally:
            context_time[:] = [perf_counter() - start, process_time() - cpu]

    raw = make_zip(files.items())
    for _ in range(5):
        fixture, context_time = Fixture(files, raw=raw), []
        with patch.object(reader, "context_inputs", side_effect=measured_context):
            start, cpu = perf_counter(), process_time()
            result = fixture.read()
            total = [perf_counter() - start, process_time() - cpu]
        assert result.receipt is not None and result.api_calls == 8 and len(fixture.requests) == 10
        rows.append({"total_ms": [round(1000 * value, 3) for value in total],
                     "contexto_ms": [round(1000 * value, 3) for value in context_time],
                     "autenticacao_leitura_ms": [round(1000 * (a - b), 3) for a, b in zip(total, context_time)],
                     "json_get": result.api_calls, "download_get": len(fixture.requests) - result.api_calls,
                     "zip_bytes": result.downloaded_bytes, "membros_bytes": sum(map(len, files.values()))})
    fixture = Fixture(files, raw=raw)
    tracemalloc.start()
    try:
        assert fixture.read().receipt is not None
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    return {"samples": rows, "peak_python_bytes": peak}


class PrivateArtifactsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files, cls.evidence = make_full()
        cls.raw = make_zip(cls.files.items())

    def fixture(self):
        return Fixture(self.files, raw=self.raw)

    def rejected(self, fixture, reason, **kwargs):
        result = fixture.read(**kwargs)
        self.assertEqual((result.receipt is None, result.reason), (True, reason))
        self.assertLessEqual(len(fixture.requests), 10)
        self.assertTrue(all(response.closed for response in fixture.responses))
        self.assertNotIn(TOKEN, repr(result))
        self.assertNotIn(SIGNED, repr(result))
        return result

    def test_authenticated_full_keeps_bytes_origin_and_existing_modes(self):
        off, _ = make_full(())
        for files, scopes in ((off, ()), (self.files, SCOPES)):
            with self.subTest(scopes=scopes):
                fixture = Fixture(files)
                result = fixture.read(p04_scopes=scopes)
                self.assertEqual((result.reason, result.api_calls, result.downloaded_bytes),
                                 ("REFERENCIA_VERIFICADA", 8, len(fixture.raw)))
                self.assertEqual(tuple(fixture.requests), (*JSON_URLS[:6], ZIP_URL, SIGNED, *JSON_URLS[6:]))
                self.assertTrue(all(response.closed for response in fixture.responses))
                verified = result.receipt
                self.assertEqual(verified.origin, {"run_id": RUN, "motor_sha": ENGINE, "workflow_sha": HEAD,
                                                   "radar_sha256": sha256(files["radar.json"]).hexdigest()})
                self.assertEqual(verified.artifact_sha256, sha256(fixture.raw).hexdigest())
                self.assertEqual(verified.manifest_sha256, sha256(files[MANIFEST]).hexdigest())
                self.assertEqual((verified.manifest_raw, verified.context_raw, verified.radar_raw),
                                 (files[MANIFEST], files[CONTEXT], files["radar.json"]))
                for mode in ("AUTO", "PULSE"):
                    selected, reason, inputs = plan_mode(mode, verified, NEW_CUT, SETTINGS, ENGINE, CURRENT_RUN,
                                                         p04_scopes=scopes)
                    self.assertEqual((selected, reason), ("PULSE", "CONTEXTO_VALIDO"))
                    if scopes:
                        self.assertEqual(inputs["p04_reference"]["publica"]["estado"], "REFERENCIA_FULL")
                    else:
                        self.assertNotIn("p04_reference", inputs)

    def test_authorization_and_parameters_have_no_effects(self):
        fixture = self.fixture()
        denied = self.rejected(fixture, "REUSO_NAO_AUTORIZADO", reuse_authorized=False)
        self.assertEqual((denied.api_calls, denied.downloaded_bytes), (0, 0))
        for overrides in ({"reuse_authorized": 1}, {"run_id": True}, {"run_id": 0}, {"current_run_id": RUN},
                          {"current_run_id": 3.1}, {"as_of": "2026"}, {"as_of": -1}, {"settings": {}},
                          {"trust": vars(TRUST)}, {"trust": replace(TRUST, engine_sha="A" * 40)},
                          {"trust": replace(TRUST, launcher_sha256="0" * 63)}, {"p04_scopes": ("desconhecido",)}):
            with self.subTest(overrides=overrides), self.assertRaises(ValueError):
                fixture.read(**overrides)
        self.assertEqual(fixture.requests, [])

    def test_run_metadata_identity_and_clock(self):
        changes = ({"id": RUN + 3}, {"workflow_id": WORKFLOW_ID + 1}, {"path": "outra.yml"}, {"head_branch": "review"},
                   {"event": "schedule"}, {"status": "in_progress"}, {"conclusion": "failure"}, {"run_attempt": 2},
                   {"run_attempt": True}, {"head_sha": "wrong"}, {"created_at": utc_text(CUT)},
                   {"run_started_at": utc_text(CUT + 11)}, {"updated_at": utc_text(NEW_CUT + 1)},
                   {"updated_at": "2026-12-01T00:00:00+00:00"})
        for change in changes:
            with self.subTest(change=change):
                fixture = self.fixture()
                fixture.run.update(change)
                self.assertEqual(self.rejected(fixture, "EVIDENCIA_INVALIDA").api_calls, 2)
        for portion, change in (("repository", {"private": False}), ("head_repository", {"private": 1}),
                                 ("head_repository", {"id": 17}), ("head_repository", {"full_name": "fork/radar"})):
            with self.subTest(portion=portion, change=change):
                fixture = self.fixture()
                fixture.run[portion].update(change)
                self.rejected(fixture, "EVIDENCIA_INVALIDA")
        for update in ({"id": True}, {"path": "other.yml"}):
            fixture = self.fixture()
            fixture.workflow.update(update)
            self.assertEqual(self.rejected(fixture, "EVIDENCIA_INVALIDA").api_calls, 1)

    def test_historical_source_bytes_use_only_pinned_contents(self):
        for url in CONTENT_URLS:
            for change, reason in (({"type": "symlink"}, "EVIDENCIA_INVALIDA"),
                                   ({"path": "outro"}, "EVIDENCIA_INVALIDA"),
                                   ({"encoding": "utf-8"}, "EVIDENCIA_INVALIDA"),
                                   ({"size": reader.MAX_SOURCE_BYTES + 1}, "LIMITE_TAMANHO"),
                                   ({"content": "####", "size": 1}, "EVIDENCIA_INVALIDA"),
                                   ({"content": "eA==", "size": 1}, "PROVENIENCIA_DIVERGENTE")):
                with self.subTest(url=url, change=change):
                    fixture = self.fixture()
                    fixture.sources[url].update(change)
                    self.rejected(fixture, reason)
                    self.assertTrue(all(key.startswith(ROOT) for key in fixture.requests))
        self.rejected(self.fixture(), "EVIDENCIA_INVALIDA", trust=replace(TRUST, engine_sha="b" * 40))

    def test_artifact_list_link_digest_expiry_and_races(self):
        for change, reason in (({"expired": True}, "CONTEXTO_EXPIRADO"), ({"expires_at": utc_text(NEW_CUT)}, "CONTEXTO_EXPIRADO"),
                               ({"digest": None}, "EVIDENCIA_INVALIDA"), ({"digest": "SHA256:" + "a" * 64}, "EVIDENCIA_INVALIDA"),
                               ({"size_in_bytes": reader.MAX_ZIP_BYTES + 1}, "LIMITE_TAMANHO"),
                               ({"created_at": utc_text(CUT + 16)}, "EVIDENCIA_INVALIDA"),
                               ({"workflow_run": {}}, "EVIDENCIA_INVALIDA"), ({"id": CURRENT_RUN}, "EVIDENCIA_INVALIDA"),
                               ({"digest": "sha256:" + "0" * 64}, "HASH_DIVERGENTE")):
            with self.subTest(change=change):
                fixture = self.fixture()
                fixture.artifact.update(change)
                self.rejected(fixture, reason)
        for count, names, reason in ((0, [], "SEM_ARTEFATO"), (1, ["historico"], "SEM_ARTEFATO"),
                                    (2, [reader.ARTIFACT] * 2, "EVIDENCIA_INVALIDA"), (11, [], "EVIDENCIA_INVALIDA"),
                                    (2, [reader.ARTIFACT], "EVIDENCIA_INVALIDA")):
            fixture = self.fixture()
            fixture.listing = {"total_count": count, "artifacts": [{**fixture.artifact, "name": name} for name in names]}
            self.rejected(fixture, reason)
        for url, occurrence, fields, reason in (
                (ARTIFACT_URL, 1, {"digest": "sha256:" + "c" * 64}, "EVIDENCIA_INVALIDA"),
                (RUN_URL, 2, {"run_attempt": 2}, "EVIDENCIA_INVALIDA"),
                (RUN_URL, 2, {"conclusion": "cancelled"}, "EVIDENCIA_INVALIDA"),
                (RUN_URL, 2, {"head_sha": "c" * 40}, "EVIDENCIA_INVALIDA"),
                (ARTIFACT_URL, 2, {"expires_at": utc_text(CUT + 150000)}, "EVIDENCIA_INVALIDA"),
                (ARTIFACT_URL, 2, {"digest": "sha256:" + "c" * 64}, "EVIDENCIA_INVALIDA")):
            with self.subTest(url=url, occurrence=occurrence, fields=fields):
                fixture = self.fixture()
                data = fixture.run if url == RUN_URL else fixture.artifact
                fixture.overrides[url, occurrence] = (200, canonical_bytes({**data, **fields}), [])
                self.rejected(fixture, reason)

    def test_http_errors_json_body_and_no_follow_or_retry(self):
        for status, reason in ((403, "FONTE_INDISPONIVEL"), (404, "SEM_ARTEFATO"), (410, "SEM_ARTEFATO"),
                               (429, "FONTE_INDISPONIVEL"), (500, "FONTE_INDISPONIVEL"), (302, "EVIDENCIA_INVALIDA")):
            fixture = self.fixture()
            fixture.overrides[WORKFLOW_URL, 1] = (status, b"", [("Location", SIGNED)])
            self.assertEqual(self.rejected(fixture, reason).api_calls, 1)
            self.assertEqual(fixture.requests, [WORKFLOW_URL])
        for raw in (b'{"id":33,"id":34}', b'{"id":NaN}', b'{"id":', b'{"id":"\xff"}', b'[]'):
            fixture = self.fixture()
            fixture.overrides[WORKFLOW_URL, 1] = (200, raw, [])
            self.rejected(fixture, "EVIDENCIA_INVALIDA")
        for error, reason in ((TimeoutError(SIGNED), "PRAZO_EXCEDIDO"), (URLError(TimeoutError(TOKEN)), "PRAZO_EXCEDIDO"),
                              (URLError(TOKEN), "FONTE_INDISPONIVEL")):
            fixture = self.fixture()
            fixture.overrides[WORKFLOW_URL, 1] = (200, error, [])
            self.assertEqual(self.rejected(fixture, reason).api_calls, 1)

    def test_allowlisted_redirect_and_clean_storage_request(self):
        for location in (None, "http://fixture.blob.core.windows.net/a", "https://blob.core.windows.net/a",
                         "https://fixture.blob.core.windows.net.example.com/a", "https://127.0.0.1/a",
                         "https://localhost/a", "https://user@fixture.blob.core.windows.net/a",
                         "https://fixture.blob.core.windows.net:444/a", "https://fixture.blob.core.windows.net/a#",
                         "https://fixture.blob.core.windows.net/a\n", "https://fixtures.actions.githubusercontent.com\\a"):
            with self.subTest(location=location):
                fixture = self.fixture()
                fixture.overrides[ZIP_URL, 1] = (302, b"", [] if location is None else [("Location", location)])
                result = self.rejected(fixture, "EVIDENCIA_INVALIDA")
                self.assertEqual((result.api_calls, result.downloaded_bytes, fixture.requests[-1]), (6, 0, ZIP_URL))
        fixture = self.fixture()
        fixture.signed = "https://fixture.actions.githubusercontent.com:443/a?sig=x"
        self.assertIsNotNone(fixture.read().receipt)
        fixture = self.fixture()
        fixture.overrides[SIGNED, 1] = (302, b"", [("Location", SIGNED)])
        self.rejected(fixture, "EVIDENCIA_INVALIDA")
        self.assertEqual(fixture.requests[-2:], [ZIP_URL, SIGNED])

    def test_default_urllib_opener_does_not_parse_or_follow_redirect(self):
        response = Response(b"", 302, [("Location", "https://[incompleto/")], lambda: None)
        response.code, response.msg = 302, "redirect fixture"
        with patch.object(reader.HTTPSHandler, "https_open", return_value=response) as opened:
            client = reader.GitHubReadClient(TOKEN, clock=FakeClock())
            with self.assertRaisesRegex(reader.ArtifactRejected, "^EVIDENCIA_INVALIDA$"):
                client.json_get(WORKFLOW_URL, 20, reader.MAX_JSON_BYTES)
            opened.assert_called_once()
        self.assertTrue(response.closed)

    def test_discovery_allowlist_rejects_other_queries_without_request(self):
        fixture = self.fixture()
        expected = ROOT + reader.RUNS_PAGE
        fixture.pages[expected] = {"total_count": 0, "workflow_runs": []}
        client = reader.GitHubReadClient(TOKEN, opener=fixture, clock=fixture.clock)
        self.assertEqual(client.json_get(expected, 20, reader.MAX_JSON_BYTES), fixture.pages[expected])
        for candidate in (expected + "&status=success", expected.replace("page=1", "page=2"),
                          expected.replace("branch=main", "branch=review"), "https://api.github.com" + expected):
            with self.subTest(candidate=candidate), self.assertRaisesRegex(reader.ArtifactRejected, "EVIDENCIA_INVALIDA"):
                client.json_get(candidate, 20, reader.MAX_JSON_BYTES)
        self.assertEqual(fixture.requests, [expected])

    def test_caps_by_header_and_stream_and_cooperative_budget(self):
        fixture = self.fixture()
        fixture.overrides[WORKFLOW_URL, 1] = (200, b"", [("Content-Length", str(reader.MAX_JSON_BYTES + 1))])
        self.assertEqual(self.rejected(fixture, "LIMITE_TAMANHO").downloaded_bytes, 0)
        self.assertEqual(fixture.responses[0].read_sizes, [])
        fixture = self.fixture()
        fixture.overrides[WORKFLOW_URL, 1] = (200, b"x" * (reader.MAX_JSON_BYTES + 1), [])
        self.assertEqual(self.rejected(fixture, "LIMITE_TAMANHO").downloaded_bytes, 0)
        fixture = self.fixture()
        fixture.overrides[SIGNED, 1] = (200, b"", [("Content-Length", str(reader.MAX_ZIP_BYTES + 1))])
        self.assertEqual(self.rejected(fixture, "LIMITE_TAMANHO").downloaded_bytes, 0)
        fixture = self.fixture()
        fixture.artifact["size_in_bytes"] = 50
        with patch.object(reader, "MAX_ZIP_BYTES", 100):
            self.assertEqual(self.rejected(fixture, "LIMITE_TAMANHO").downloaded_bytes, 101)
        fixture = self.fixture()
        fixture.open_step = 4.5
        self.assertEqual(self.rejected(fixture, "PRAZO_EXCEDIDO").api_calls, 5)
        fixture = self.fixture()
        fixture.read_step = 1.5
        timed = self.rejected(fixture, "PRAZO_EXCEDIDO")
        self.assertEqual((timed.api_calls, timed.downloaded_bytes), (6, min(len(fixture.raw), 2 * reader.CHUNK)))

    def test_zip_envelope_declared_sizes_crc_and_stream_expansion(self):
        files = list(self.files.items())
        symlink = ZipInfo("outro")
        symlink.create_system = 3
        symlink.external_attr = (S_IFLNK | 0o777) << 16
        names = ("../fora", "pasta\\fora", "radar.JSON", "radar.json", "pasta/", "arquivo-extra", symlink)
        for name in names:
            with self.subTest(name=name):
                self.rejected(Fixture(self.files, raw=make_zip([*files, (name, b"x")])), "EVIDENCIA_INVALIDA")
        for members in ([item for item in files if item[0] != "kraken.json"],
                        [(name, b"" if name == "kraken.json" else body) for name, body in files],
                        [(symlink if name == "kraken.json" else name, body) for name, body in files]):
            self.rejected(Fixture(self.files, raw=make_zip(members)), "EVIDENCIA_INVALIDA")
        for offset, value, reason in ((8, b"\x01\x00", "EVIDENCIA_INVALIDA"), (10, b"\x0c\x00", "EVIDENCIA_INVALIDA"),
                                      (16, b"\x00" * 4, "EVIDENCIA_INVALIDA"),
                                      (24, (5 * reader.MIB).to_bytes(4, "little"), "LIMITE_TAMANHO"),
                                      (24, b"\x04\x00\x00\x00", "EVIDENCIA_INVALIDA"),
                                      (46, b"\x00", "EVIDENCIA_INVALIDA")):
            with self.subTest(offset=offset, value=value):
                bad = edit_central(self.raw, "kraken.json", offset, value)
                self.rejected(Fixture(self.files, raw=bad), reason)
        with patch.object(reader, "MAX_MEMBER_TOTAL", 4):
            self.rejected(self.fixture(), "LIMITE_TAMANHO")
        for raw in (self.raw[:-8], b"ZIP truncado"):
            self.rejected(Fixture(self.files, raw=raw), "EVIDENCIA_INVALIDA")
        modified = bytearray(self.raw)
        modified[6] |= 1  # Flag local indevida, mesmo com diretório central limpo.
        self.rejected(Fixture(self.files, raw=bytes(modified)), "EVIDENCIA_INVALIDA")
        stored = make_zip(files, compression=ZIP_STORED)
        self.assertIsNotNone(Fixture(self.files, raw=stored).read().receipt)

    def test_eocd_rejects_inconsistent_counts_disks_and_directory_bounds(self):
        count = len(self.files)
        end = self.raw.rindex(b"PK\x05\x06")
        offset = int.from_bytes(self.raw[end + 16:end + 20], "little")
        for fields in ({"disk_count": count - 1, "count": count - 1}, {"disk_count": count - 1},
                       {"disk": 1}, {"first_disk": 1}, {"central_offset": offset - 1}, {"comment": 1}):
            with self.subTest(fields=fields):
                fixture = Fixture(self.files, raw=edit_eocd(self.raw, **fields))
                self.assertEqual(self.rejected(fixture, "EVIDENCIA_INVALIDA").api_calls, 6)
        for raw in (edit_central(self.raw, MANIFEST, 34, b"\x01\x00"), self.raw + b"extra"):
            self.rejected(Fixture(self.files, raw=raw), "EVIDENCIA_INVALIDA")
        # O zipfile aceita um comentário central declarado além dos bytes que sobraram.
        last = next(reversed(self.files))
        raw = edit_central(self.raw, last, 32, b"\x01\x00")
        self.rejected(Fixture(self.files, raw=raw), "EVIDENCIA_INVALIDA")
        commented = edit_eocd(self.raw, comment=2) + b"ok"
        self.assertIsNotNone(Fixture(self.files, raw=commented).read().receipt)

    def test_zip64_records_must_agree_with_locator_and_eocd(self):
        classic = self.raw[-22:]
        count = len(self.files)
        central_size = int.from_bytes(classic[12:16], "little")
        central_offset = int.from_bytes(classic[16:20], "little")
        position = len(self.raw) - len(classic)

        def zip64(*, disk=0, locator_offset=position, disks=1, entries=count, size=44, signature=b"PK\x06\x06"):
            end = pack("<4sQ2H2L4Q", signature, size, 45, 45, disk, 0, entries, entries,
                       central_size, central_offset)
            locator = pack("<4sLQL", b"PK\x06\x07", 0, locator_offset, disks)
            return self.raw[:position] + end + locator + classic

        result = Fixture(self.files, raw=zip64()).read()
        self.assertIsNotNone(result.receipt, result.reason)
        with_comment = edit_eocd(zip64(), disk_count=0xffff, count=0xffff, central_size=0xffffffff,
                                 central_offset=0xffffffff, comment=2) + b"ok"
        result = Fixture(self.files, raw=with_comment).read()
        self.assertIsNotNone(result.receipt, result.reason)

        def normalized(raw, reported_location):
            end = reader.zipfile._EndRecData(BytesIO(raw))
            end[reader.zipfile._ECD_LOCATION] = reported_location
            return end

        commented_classic = edit_eocd(self.raw, comment=2) + b"ok"
        for raw, offsets in ((commented_classic, (position,)), (with_comment, (position + 76, position))):
            for offset in offsets:
                with self.subTest(reported_location=offset, zip64=raw == with_comment):
                    metadata = normalized(raw, offset)
                    with patch.object(reader.zipfile, "_EndRecData", return_value=metadata):
                        self.assertEqual(reader.check_zip_end(BytesIO(raw)), count)

        for raw in (zip64(disk=1), zip64(locator_offset=position - 1), zip64(disks=2), zip64(disks=0),
                    zip64(entries=count - 1), zip64(size=43), edit_eocd(zip64(), first_disk=1),
                    zip64(signature=b"PK\x06\x00"), zip64()[:-1], zip64() + b"trailing",
                    edit_eocd(zip64(), disk_count=count - 1),
                    edit_eocd(self.raw, disk_count=0xffff, count=0xffff)):
            self.rejected(Fixture(self.files, raw=raw), "EVIDENCIA_INVALIDA")

    def test_temporary_storage_and_zip_read_errors_are_controlled(self):
        detail = f"falha simulada: {TOKEN} {SIGNED}"
        fixture = self.fixture()
        with patch.object(reader, "TemporaryDirectory", side_effect=PermissionError(detail)):
            result = self.rejected(fixture, "FONTE_INDISPONIVEL")
        self.assertEqual((result.api_calls, result.downloaded_bytes, fixture.requests[-1]), (6, 0, ARTIFACT_URL))

        original_open = Path.open
        for failed_mode in ("xb", "rb"):
            def fail_open(path, mode="r", *args, **kwargs):
                if path.name == "reference.zip" and mode == failed_mode:
                    raise OSError(detail)
                return original_open(path, mode, *args, **kwargs)

            with self.subTest(mode=failed_mode), patch.object(Path, "open", fail_open):
                result = self.rejected(self.fixture(), "FONTE_INDISPONIVEL")
                self.assertEqual(result.downloaded_bytes, len(self.raw) if failed_mode == "rb" else 0)

        for stage, method in ((reader.zipfile, "_EndRecData"), (reader.ZipFile, "open")):
            with self.subTest(method=method), patch.object(stage, method, side_effect=OSError(detail)):
                result = self.rejected(self.fixture(), "FONTE_INDISPONIVEL")
                self.assertEqual((result.api_calls, result.downloaded_bytes), (6, len(self.raw)))

        @contextmanager
        def fail_cleanup():
            with TemporaryDirectory() as directory:
                yield directory
            raise PermissionError(detail)

        with patch.object(reader, "TemporaryDirectory", fail_cleanup):
            result = self.rejected(self.fixture(), "FONTE_INDISPONIVEL")
            self.assertEqual((result.api_calls, result.downloaded_bytes), (6, len(self.raw)))

    def test_failed_and_short_staging_writes_return_unavailable(self):
        original_open = Path.open
        for failure in (OSError(f"disco cheio: {TOKEN} {SIGNED}"), 0):
            def write(data):
                if isinstance(failure, OSError):
                    raise failure
                return failure

            def open_destination(path, mode="r", *args, **kwargs):
                if path.name == "reference.zip" and mode == "xb":
                    destination = BytesIO()
                    destination.write = write
                    return destination
                return original_open(path, mode, *args, **kwargs)

            with self.subTest(short=not isinstance(failure, OSError)), patch.object(Path, "open", open_destination):
                result = self.rejected(self.fixture(), "FONTE_INDISPONIVEL")
                self.assertEqual((result.api_calls, result.downloaded_bytes), (6, reader.CHUNK))

    def test_manifest_authenticates_every_member_and_binds_context(self):
        for name in (*FULL_FILES, CONTEXT):
            with self.subTest(name=name):
                altered = {**self.files, name: b"X" + self.files[name][1:]}
                self.rejected(Fixture(altered), "HASH_DIVERGENTE")
        manifest_cases = (
            (lambda m: m.update(referencia_utc=utc_text(CUT - 11)), "EVIDENCIA_INVALIDA"),
            (lambda m: m["contexto"].update(expira_em_utc=utc_text(NEW_CUT)), "EVIDENCIA_INVALIDA"),
            (lambda m: m["contexto"]["origem"].update(radar_sha256="1" * 64), "EVIDENCIA_INVALIDA"),
            (lambda m: m.update(estado_carteira="INDISPONIVEL"), "EVIDENCIA_INVALIDA"),
            (lambda m: m.update(modo="PULSE"), "NAO_FULL"),
        )
        for edit, reason in manifest_cases:
            self.rejected(Fixture(rewrite_manifest(self.files, edit)), reason)
        for name in (MANIFEST, CONTEXT):
            self.rejected(Fixture({key: value for key, value in self.files.items() if key != name}), "SEM_ARTEFATO")
        pulse = {MANIFEST: canonical_bytes({"modo": "PULSE"}), "pulso_privado.json": b'{}', "pulso_privado.md": b"PULSE"}
        self.rejected(Fixture(pulse), "NAO_FULL")
        self.rejected(Fixture({**self.files, MANIFEST: b" " + self.files[MANIFEST]}), "EVIDENCIA_INVALIDA")
        self.rejected(Fixture(rebound(self.files, self.evidence, lambda r: r["carteira_simulada"].update(
            integridade_operacional={}))), "EVIDENCIA_INVALIDA")
        self.rejected(Fixture(rebound(self.files, self.evidence, edit_context=lambda c: c.update(mercados={}))),
                      "CONTEXTO_INVALIDO")
        self.rejected(Fixture(rebound(self.files, self.evidence, edit_context=lambda c: c.update(origem={
            **c["origem"], "run_id": 999}))), "PROVENIENCIA_DIVERGENTE")
        self.rejected(self.fixture(), "CONFIGURACAO_DIVERGENTE", settings=replace(SETTINGS, historico=251))
        first_daily_close = period_boundary(CUT, "1d", 1)
        self.rejected(self.fixture(), "NOVO_FECHAMENTO", as_of=first_daily_close)

    def test_invalid_p04_model_is_local_and_never_copied_into_receipt_fields(self):
        def edit(radar):
            radar["rotacao_mercado"]["analitica_p04"]["matrizes"]["30d"]["beta_btc"][1] = 999

        result = Fixture(rebound(self.files, self.evidence, edit)).read()
        self.assertEqual(result.reason, "REFERENCIA_VERIFICADA")
        inputs = context_inputs(result.receipt, NEW_CUT, SETTINGS, ENGINE, CURRENT_RUN, p04_scopes=SCOPES)
        self.assertEqual(inputs["p04_reference"]["publica"]["motivo"], "MODELO_FULL_INCOMPATIVEL")
        self.assertEqual(inputs["p04_reference"]["matrizes"], {})

    def test_staging_deleted_on_success_and_failure(self):
        with TemporaryDirectory() as parent:
            paths = []

            def make_directory():
                tmp = TemporaryDirectory(dir=parent)
                paths.append(Path(tmp.name))
                return tmp

            with patch.object(reader, "TemporaryDirectory", side_effect=make_directory):
                self.assertIsNotNone(self.fixture().read().receipt)
                corrupt = self.fixture()
                corrupt.artifact["digest"] = "sha256:" + "0" * 64
                self.rejected(corrupt, "HASH_DIVERGENTE")
                deadline = self.fixture()
                deadline.read_step = 1.5
                self.rejected(deadline, "PRAZO_EXCEDIDO")
            self.assertEqual(len(paths), 3)
            self.assertFalse(any(path.exists() for path in paths))
            self.assertEqual(list(Path(parent).iterdir()), [])
