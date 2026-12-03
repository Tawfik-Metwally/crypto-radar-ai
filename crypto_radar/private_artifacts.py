"""Leitura de um FULL privado identificado explicitamente pelo chamador."""

from base64 import b64decode
from binascii import Error as Base64Error
from contextlib import contextmanager
from copy import copy
from dataclasses import dataclass, field
from hashlib import sha256
from http.client import HTTPException, IncompleteRead
from pathlib import Path
import re
import ssl
from stat import S_IFMT, S_IFREG
from struct import unpack
from tempfile import TemporaryDirectory
from time import monotonic
from typing import Optional
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPSHandler, HTTPRedirectHandler, ProxyHandler, Request, build_opener
import zipfile
from zipfile import BadZipFile, ZIP_DEFLATED, ZIP_STORED, ZipFile
from zlib import error as DeflateError

from .incremental_delivery import (
    CONTEXT, FULL_FILES, MANIFEST, MAX_MANIFEST_BYTES, MAX_RADAR_BYTES, PREFLIGHT_REASONS, PULSE_FILES, VerifiedFull,
    context_inputs, positive_id,
)
from .paper_integrity import IntegrityError, strict_load, time_utc
from .report import normalize_p04_scopes
from .strategic_context import MAX_CONTEXT_BYTES, ContextRejected, canonical_bytes, config_hash, cut_epoch, hex_digest

REPO = "Tawfik-Metwally/crypto-radar-data"
WORKFLOW = "kraken-privado.yml"
BRANCH = "main"
ARTIFACT = "radar-privado"
WORKFLOW_PATH = f".github/workflows/{WORKFLOW}"
LAUNCHER_PATH = "scripts/coletar-radar.py"
API_HOST = "https://api.github.com"
API_ROOT = f"/repos/{REPO}"
RUNS_PAGE = f"/actions/workflows/{WORKFLOW}/runs?branch={BRANCH}&event=workflow_dispatch&per_page=10&page=1"
API_VERSION = "2026-03-10"
CHUNK = 64 * 1024
MIB = 1024 * 1024
MAX_JSON_BYTES = 2 * MIB
MAX_SOURCE_BYTES = 128 * 1024
MAX_ZIP_BYTES = 128 * MIB
MAX_MEMBER_TOTAL = 160 * MIB
READ_SECONDS = 20
REQUEST_SECONDS = 5
MEMBER_LIMITS = {name: 4 * MIB for name in (*FULL_FILES, "pulso_privado.md")}
MEMBER_LIMITS.update({MANIFEST: MAX_MANIFEST_BYTES, CONTEXT: MAX_CONTEXT_BYTES, "radar.json": MAX_RADAR_BYTES,
                      "market_data.json.gz": MAX_ZIP_BYTES, "pulso_privado.json": MAX_RADAR_BYTES})
KEPT_MEMBERS = {MANIFEST, CONTEXT, "radar.json", "pulso_privado.json"}
MAX_MEMBERS = len(FULL_FILES) + 2
# Cabeçalho central fixo e três campos opcionais de comprimento uint16 por membro.
MAX_CENTRAL_BYTES = MAX_MEMBERS * (46 + 3 * 65535)
API_PATH = re.compile(re.escape(API_ROOT + RUNS_PAGE) + "|" + re.escape(API_ROOT)
                      + r"/(?:actions/(?:workflows/" + re.escape(WORKFLOW)
                      + r"|runs/[1-9][0-9]*(?:/artifacts\?per_page=10&page=1)?|artifacts/[1-9][0-9]*(?:/zip)?)"
                      + r"|contents/(?:" + "|".join(map(re.escape, (WORKFLOW_PATH, LAUNCHER_PATH)))
                      + r")\?ref=[0-9a-f]{40})")
STORAGE_HOST = re.compile(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+"
                          r"(?:blob\.core\.windows\.net|actions\.githubusercontent\.com)")


@dataclass(frozen=True)
class TrustedDelivery:
    engine_sha: str
    workflow_sha256: str
    launcher_sha256: str


@dataclass(frozen=True)
class ArtifactLookup:
    """api_calls conta tentativas de JSON GET. O download tem até dois GET separados."""

    receipt: Optional[VerifiedFull]
    reason: str
    api_calls: int
    downloaded_bytes: int


class ArtifactRejected(ValueError):
    def __init__(self, reason):
        super().__init__(reason)
        self.reason = reason
        self.downloaded_bytes = 0


def require(condition, reason="EVIDENCIA_INVALIDA"):
    if not condition:
        raise ArtifactRejected(reason)


def remaining(clock, deadline):
    seconds = deadline - clock()
    require(seconds > 0, "PRAZO_EXCEDIDO")
    return seconds


class NoRedirect(HTTPRedirectHandler):
    # Deixa o HTTPDefaultErrorHandler devolver o 3xx sem processar Location.
    def http_error_302(self, req, fp, code, msg, headers):
        return None

    http_error_301 = http_error_303 = http_error_307 = http_error_308 = http_error_302


def storage_url(location):
    require(type(location) is str and location.isascii() and not re.search(r"[\x00-\x20\x7f\\#]", location))
    try:
        url = urlsplit(location)
        port = url.port
    except ValueError:
        raise ArtifactRejected("EVIDENCIA_INVALIDA") from None
    require(url.scheme == "https" and url.hostname and STORAGE_HOST.fullmatch(url.hostname)
            and url.netloc.lower() in (url.hostname, f"{url.hostname}:443") and port in (None, 443))
    return location


def header(response, name):
    values = response.headers.get_all(name, [])
    require(len(values) <= 1)
    return values[0] if values else None


def load_json(raw):
    try:
        value = strict_load(raw)
    except IntegrityError:
        raise ArtifactRejected("EVIDENCIA_INVALIDA") from None
    require(type(value) is dict)
    return value


class GitHubReadClient:
    def __init__(self, token, *, opener=None, clock=monotonic):
        if type(token) is not str or not re.fullmatch(r"[!-~]+", token):
            raise ValueError("Token inválido")
        self._authorization = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
                               "X-GitHub-Api-Version": API_VERSION}
        self._opener = (opener if opener is not None else
                        build_opener(ProxyHandler({}), HTTPSHandler(context=ssl.create_default_context()), NoRedirect()))
        self.clock = clock

    @contextmanager
    def _response(self, request, deadline, status):
        try:
            timeout = min(REQUEST_SECONDS, remaining(self.clock, deadline))
            try:
                response = self._opener.open(request, timeout=timeout)
            except HTTPError as error:
                response = error
            with response:
                remaining(self.clock, deadline)
                actual = response.getcode()
                if actual != status:
                    reason = ("SEM_ARTEFATO" if actual in (404, 410) else
                              "FONTE_INDISPONIVEL" if actual in (401, 403, 429) or actual >= 500 else
                              "EVIDENCIA_INVALIDA")
                    raise ArtifactRejected(reason)
                yield response
        except URLError as error:
            reason = "PRAZO_EXCEDIDO" if isinstance(error.reason, TimeoutError) else "FONTE_INDISPONIVEL"
            raise ArtifactRejected(reason) from None
        except TimeoutError:
            raise ArtifactRejected("PRAZO_EXCEDIDO") from None
        except (OSError, HTTPException):
            raise ArtifactRejected("FONTE_INDISPONIVEL") from None

    def _api_request(self, path):
        require(API_PATH.fullmatch(path))
        return Request(API_HOST + path, headers=self._authorization, method="GET")

    def _chunks(self, response, deadline, max_bytes):
        length = header(response, "Content-Length")
        declared = None
        if length is not None:
            require(re.fullmatch(r"[0-9]+", length))
            digits = length.lstrip("0") or "0"
            require(len(digits) <= len(str(max_bytes)), "LIMITE_TAMANHO")
            declared = int(digits)
            require(declared <= max_bytes, "LIMITE_TAMANHO")
        total = 0
        try:
            while True:
                remaining(self.clock, deadline)
                data = response.read(min(CHUNK, max_bytes - total + 1))
                total += len(data)
                remaining(self.clock, deadline)
                require(total <= max_bytes, "LIMITE_TAMANHO")
                require(declared is None or total <= declared)
                if not data:
                    require(declared is None or total == declared)
                    return
                yield data
        except ArtifactRejected as error:
            error.downloaded_bytes = total
            raise
        except IncompleteRead as error:
            rejected = ArtifactRejected("FONTE_INDISPONIVEL")
            rejected.downloaded_bytes = total + len(error.partial)
            raise rejected from None

    def json_get(self, path, deadline, max_bytes):
        try:
            with self._response(self._api_request(path), deadline, 200) as response:
                raw = b"".join(self._chunks(response, deadline, max_bytes))
        except ArtifactRejected as error:
            error.downloaded_bytes = 0
            raise
        value = load_json(raw)
        remaining(self.clock, deadline)
        return value

    def zip_download(self, artifact_id, destination, deadline, max_bytes):
        require(positive_id(artifact_id))
        request = self._api_request(f"{API_ROOT}/actions/artifacts/{artifact_id}/zip")
        with self._response(request, deadline, 302) as response:
            location = storage_url(header(response, "Location"))
        digest = sha256()
        total = 0
        try:
            with self._response(Request(location, method="GET"), deadline, 200) as response:
                for data in self._chunks(response, deadline, max_bytes):
                    total += len(data)
                    digest.update(data)
                    require(destination.write(data) == len(data), "FONTE_INDISPONIVEL")
            require(total > 0)
        except ArtifactRejected as error:
            error.downloaded_bytes = max(total, error.downloaded_bytes)
            raise
        return digest.hexdigest(), total


def timestamp(value):
    try:
        return time_utc(value)
    except IntegrityError:
        raise ArtifactRejected("EVIDENCIA_INVALIDA") from None


def validate_sha(value, size):
    try:
        hex_digest(value, size)
    except ContextRejected:
        raise ArtifactRejected("EVIDENCIA_INVALIDA") from None


def run_identity(value, run_id, workflow_id):
    require(type(value) is dict and positive_id(value.get("id")) and value["id"] == run_id
            and positive_id(value.get("workflow_id")) and value["workflow_id"] == workflow_id
            and value.get("path") in (WORKFLOW_PATH, f"{WORKFLOW_PATH}@main")
            and value.get("head_branch") == BRANCH and value.get("event") == "workflow_dispatch")
    validate_sha(value.get("head_sha"), 40)
    repositories = [value.get(key) for key in ("repository", "head_repository")]
    require(all(type(repo) is dict and positive_id(repo.get("id")) and repo.get("full_name") == REPO
                and repo.get("private") is True for repo in repositories) and repositories[0]["id"] == repositories[1]["id"])
    return {"id": run_id, "repo_id": repositories[0]["id"], "head_sha": value["head_sha"], "path": value["path"],
            "event": value["event"], "branch": value["head_branch"], "repo": repositories[0]["full_name"],
            "workflow_id": value["workflow_id"]}


def first_attempt(value):
    return type(value.get("run_attempt")) is int and value["run_attempt"] == 1


def run_metadata(value, run_id, workflow_id, as_of, *, numbered=False):
    run = run_identity(value, run_id, workflow_id)
    require(value.get("status") == "completed" and value.get("conclusion") == "success" and first_attempt(value))
    created, started, updated = (timestamp(value.get(key)) for key in ("created_at", "run_started_at", "updated_at"))
    require(created <= started <= updated <= as_of)
    if numbered:
        require(positive_id(value.get("run_number")))
        run["run_number"] = value["run_number"]
    return {**run, "created": created, "started": started, "updated": updated, "conclusion": value["conclusion"]}


def verify_source(value, path, trusted_digest):
    size, content = value.get("size"), value.get("content")
    require(value.get("type") == "file" and value.get("path") == path and value.get("encoding") == "base64"
            and type(size) is int and size >= 0 and type(content) is str and content.isascii())
    require(size <= MAX_SOURCE_BYTES, "LIMITE_TAMANHO")
    encoded = content.replace("\r", "").replace("\n", "")
    require(len(encoded) == 4 * ((size + 2) // 3))
    try:
        raw = b64decode(encoded, validate=True)
    except Base64Error:
        raise ArtifactRejected("EVIDENCIA_INVALIDA") from None
    require(len(raw) == size)
    require(sha256(raw).hexdigest() == trusted_digest, "PROVENIENCIA_DIVERGENTE")


def artifact_metadata(value, run, as_of, current_run_id):
    artifact_id, size = value.get("id"), value.get("size_in_bytes")
    digest, link = value.get("digest"), value.get("workflow_run")
    require(positive_id(artifact_id) and artifact_id != current_run_id and value.get("name") == ARTIFACT
            and type(value.get("expired")) is bool and positive_id(size)
            and type(digest) is str and digest.startswith("sha256:") and type(link) is dict)
    require(size <= MAX_ZIP_BYTES, "LIMITE_TAMANHO")
    validate_sha(digest[7:], 64)
    expected = {"id": run["id"], "repository_id": run["repo_id"], "head_repository_id": run["repo_id"],
                "head_branch": BRANCH, "head_sha": run["head_sha"]}
    require(all(type(link.get(key)) is type(item) and link[key] == item for key, item in expected.items()))
    created, expires = (timestamp(value.get(key)) for key in ("created_at", "expires_at"))
    require(run["started"] <= created <= run["updated"])
    require(not value["expired"] and expires > as_of, "CONTEXTO_EXPIRADO")
    return {"id": artifact_id, "created": created, "expires": expires, "bytes": size, "sha": digest[7:]}


def listed_artifact(value, run, as_of, current_run_id):
    count, items = value.get("total_count"), value.get("artifacts")
    require(type(count) is int and 0 <= count <= 10 and type(items) is list and len(items) == count
            and all(type(item) is dict and type(item.get("name")) is str for item in items))
    matches = [item for item in items if item["name"] == ARTIFACT]
    require(matches, "SEM_ARTEFATO")
    require(len(matches) == 1)
    return artifact_metadata(matches[0], run, as_of, current_run_id)


def check_zip_end(staged):
    staged.seek(0, 2)
    size = staged.tell()
    header_size = zipfile.sizeEndCentDir
    require(size >= header_size)
    tail_size = min(size, 65535 + header_size)
    staged.seek(size - tail_size)
    tail = staged.read(tail_size)
    require(len(tail) == tail_size)
    last_header = tail[-header_size:]
    # O offset interno do zipfile pode apontar para o EOCD64, não para este header.
    if last_header.startswith(zipfile.stringEndArchive) and last_header[-2:] == b"\0\0":
        index = tail_size - header_size
    else:
        index = tail.rfind(zipfile.stringEndArchive)
    require(index >= 0)
    position = size - tail_size + index
    raw = tail[index:index + header_size]
    require(len(raw) == zipfile.sizeEndCentDir)
    signature, disk, first_disk, disk_count, count, central_size, central_offset, comment = unpack(zipfile.structEndArchive, raw)
    require(signature == zipfile.stringEndArchive and position + header_size + comment == size)
    require(disk == first_disk == 0)

    directory_end = position
    effective = (signature, disk, first_disk, disk_count, count, central_size, central_offset)
    locator_offset = position - zipfile.sizeEndCentDir64Locator
    if locator_offset >= 0:
        staged.seek(locator_offset)
        locator = staged.read(zipfile.sizeEndCentDir64Locator)
        require(len(locator) == zipfile.sizeEndCentDir64Locator)
        if locator.startswith(zipfile.stringEndArchive64Locator):
            _, locator_disk, directory_end, disks = unpack(zipfile.structEndArchive64Locator, locator)
            require(locator_disk == 0 and disks == 1 and directory_end + zipfile.sizeEndCentDir64 == locator_offset)
            staged.seek(directory_end)
            record = staged.read(zipfile.sizeEndCentDir64)
            require(len(record) == zipfile.sizeEndCentDir64)
            signature64, size64, _, _, disk64, first64, disk_count64, count64, central_size64, offset64 = unpack(
                zipfile.structEndArchive64, record)
            require(signature64 == zipfile.stringEndArchive64 and size64 == 44)
            effective = (signature64, disk64, first64, disk_count64, count64, central_size64, offset64)
            require(all(value in (placeholder, actual) for value, placeholder, actual in zip(
                (disk_count, count, central_size, central_offset), (0xffff, 0xffff, 0xffffffff, 0xffffffff), effective[3:],
            )))
    _, disk, first_disk, disk_count, count, central_size, start = effective
    require(disk == first_disk == 0 and disk_count == count and 0 < count <= MAX_MEMBERS)
    require(0 < central_size <= MAX_CENTRAL_BYTES, "LIMITE_TAMANHO")
    require(start + central_size == directory_end and (position != directory_end or start != 0xffffffff))
    end = zipfile._EndRecData(staged)
    require(end is not None and tuple(end[:7]) == effective)
    # O zipfile pode aceitar um último campo variável truncado. Conferir os limites de cada registro.
    for _ in range(count):
        require(start + zipfile.sizeCentralDir <= directory_end)
        staged.seek(start)
        raw = staged.read(zipfile.sizeCentralDir)
        require(len(raw) == zipfile.sizeCentralDir and raw.startswith(zipfile.stringCentralDir))
        fields = unpack(zipfile.structCentralDir, raw)
        start += zipfile.sizeCentralDir + sum(fields[index] for index in (
            zipfile._CD_FILENAME_LENGTH, zipfile._CD_EXTRA_FIELD_LENGTH, zipfile._CD_COMMENT_LENGTH,
        ))
    require(start == directory_end)
    return count


def zip_members(archive, declared_count):
    members = archive.infolist()
    require(len(members) == declared_count)
    names = set()
    total = 0
    for item in members:
        name = item.orig_filename
        require(name == item.filename and name not in ("", ".", "..") and not re.search(r"[/\\\x00:]", name)
                and name.casefold() not in names and not item.is_dir() and not item.external_attr & 0x10
                and S_IFMT(item.external_attr >> 16) in (0, S_IFREG) and not item.flag_bits & 0x61
                and item.compress_type in (ZIP_STORED, ZIP_DEFLATED) and item.file_size > 0
                and item.volume == 0 and 0 <= item.header_offset
                and 0 < item.compress_size <= archive.start_dir - item.header_offset - zipfile.sizeFileHeader)
        require(item.file_size <= MEMBER_LIMITS.get(name, MAX_ZIP_BYTES), "LIMITE_TAMANHO")
        names.add(name.casefold())
        total += item.file_size
    require(total <= MAX_MEMBER_TOTAL, "LIMITE_TAMANHO")
    return {item.filename: item for item in members}


def measure_member(archive, info, clock, deadline):
    digest = sha256()
    keep = info.filename in KEPT_MEMBERS
    raw = bytearray() if keep else None
    total = 0
    # ZipExtFile corta no tamanho declarado. Permitir um byte a mais detecta expansão excedente.
    readable = copy(info)
    readable.file_size += 1
    archive.fp.seek(info.header_offset)
    local = archive.fp.read(10)
    require(len(local) == 10 and int.from_bytes(local[6:8], "little") == info.flag_bits
            and int.from_bytes(local[8:10], "little") == info.compress_type)
    with archive.open(readable) as stream:
        while True:
            remaining(clock, deadline)
            data = stream.read(min(CHUNK, info.file_size - total + 1))
            remaining(clock, deadline)
            if not data:
                break
            total += len(data)
            require(total <= info.file_size)
            digest.update(data)
            if keep:
                raw.extend(data)
        if info.compress_type == ZIP_DEFLATED:
            # ZipExtFile também encerra ao esgotar a entrada. Exigir o fim real do DEFLATE.
            decoder = stream._decompressor
            require(decoder.eof and not decoder.unused_data and stream._compress_left == 0)
    require(total == info.file_size)
    return {"sha256": digest.hexdigest(), "bytes": total}, bytes(raw) if keep else None


def archive_contents(path, clock, deadline, *, allow_pulse):
    try:
        remaining(clock, deadline)
        with path.open("rb") as staged:
            # Ler EOCD/ZIP64 com a stdlib antes de ZipFile alocar o diretório central.
            count = check_zip_end(staged)
            with ZipFile(staged) as archive:
                return verified_members(archive, count, clock, deadline, allow_pulse=allow_pulse)
    except BadZipFile as error:
        reason = "FONTE_INDISPONIVEL" if isinstance(error.__context__, OSError) else "EVIDENCIA_INVALIDA"
        raise ArtifactRejected(reason) from None
    except (EOFError, UnicodeError, DeflateError, NotImplementedError):
        raise ArtifactRejected("EVIDENCIA_INVALIDA") from None


def verified_members(archive, count, clock, deadline, *, allow_pulse):
    members = zip_members(archive, count)
    remaining(clock, deadline)
    require(MANIFEST in members, "SEM_ARTEFATO")
    manifest_measure, manifest_raw = measure_member(archive, members[MANIFEST], clock, deadline)
    manifest = load_json(manifest_raw)
    require(manifest_raw == canonical_bytes(manifest))
    mode = manifest.get("modo")
    if mode == "PULSE":
        require(allow_pulse, "NAO_FULL")
        expected, keep = PULSE_FILES, {"pulso_privado.json"}
    else:
        require(mode == "FULL")
        require(CONTEXT in members, "SEM_ARTEFATO")
        expected, keep = (*FULL_FILES, CONTEXT), {"radar.json", CONTEXT}
    expected_names = set(expected)
    entries = manifest.get("arquivos")
    require(members.keys() == expected_names | {MANIFEST} and type(entries) is dict and entries.keys() == expected_names)
    retained, measurements = {}, {}
    for name in expected:
        measured, raw = measure_member(archive, members[name], clock, deadline)
        entry = entries[name]
        require(type(entry) is dict and type(entry.get("bytes")) is int and entry == measured, "HASH_DIVERGENTE")
        measurements[name] = measured
        if name in keep:
            retained[name] = raw
    return manifest, manifest_measure["sha256"], manifest_raw, retained, measurements


def validate_parameters(as_of, settings, current_run_id, trust, reuse_authorized, p04_scopes):
    if type(reuse_authorized) is not bool or not positive_id(current_run_id) or type(trust) is not TrustedDelivery:
        raise ValueError("Parâmetros inválidos")
    cut_epoch(as_of)
    config_hash(settings)
    hex_digest(trust.engine_sha, 40)
    hex_digest(trust.workflow_sha256, 64)
    hex_digest(trust.launcher_sha256, 64)
    return normalize_p04_scopes(p04_scopes)


@dataclass(frozen=True)
class _Envelope:
    run: dict = field(repr=False)
    artifact: dict = field(repr=False)
    manifest: dict = field(repr=False)
    manifest_sha: str
    manifest_raw: bytes = field(repr=False)
    members: dict = field(repr=False)
    measurements: dict = field(repr=False)

    def full_receipt(self, trust):
        require(self.manifest["modo"] == "FULL", "NAO_FULL")
        run, artifact = self.run, self.artifact
        origin = {"run_id": run["id"], "motor_sha": trust.engine_sha, "workflow_sha": run["head_sha"],
                  "radar_sha256": self.measurements["radar.json"]["sha256"]}
        return VerifiedFull(repo=run["repo"], workflow=WORKFLOW, branch=run["branch"], conclusion=run["conclusion"],
                            event=run["event"], run_id=run["id"], artifact_id=artifact["id"],
                            artifact_sha256=artifact["sha"], artifact_expires_at=artifact["expires"],
                            manifest_sha256=self.manifest_sha, origin=origin, manifest_raw=self.manifest_raw,
                            context_raw=self.members[CONTEXT], radar_raw=self.members["radar.json"])


class _ArtifactRead:
    def __init__(self, client, as_of, current_run_id, trust):
        self.client, self.as_of, self.current_run_id, self.trust = client, as_of, current_run_id, trust
        self.deadline = client.clock() + READ_SECONDS
        self.calls = self.downloaded = 0

    def check_time(self):
        remaining(self.client.clock, self.deadline)

    def get(self, endpoint):
        self.check_time()
        self.calls += 1
        return self.client.json_get(API_ROOT + endpoint, self.deadline, MAX_JSON_BYTES)

    def _contents(self, artifact, *, allow_pulse):
        budget = min(MAX_ZIP_BYTES, 2 * MAX_ZIP_BYTES - self.downloaded)
        try:
            with TemporaryDirectory() as directory:
                path = Path(directory) / "reference.zip"
                with path.open("xb") as destination:
                    try:
                        digest, downloaded = self.client.zip_download(artifact["id"], destination, self.deadline, budget)
                    except ArtifactRejected as error:
                        self.downloaded += error.downloaded_bytes
                        raise
                    self.downloaded += downloaded
                require(digest == artifact["sha"], "HASH_DIVERGENTE")
                return archive_contents(path, self.client.clock, self.deadline, allow_pulse=allow_pulse)
        except OSError:
            raise ArtifactRejected("FONTE_INDISPONIVEL") from None

    def envelope(self, run_id, *, allow_pulse=False, predecessor=None, workflow_hint=None, ended_by=None,
                 validate_full=None):
        run_path = f"/actions/runs/{run_id}"
        workflow = self.get(f"/actions/workflows/{WORKFLOW}")
        workflow_id = workflow.get("id")
        require(positive_id(workflow_id) and workflow.get("path") == WORKFLOW_PATH)
        require(workflow_hint is None or workflow_id == workflow_hint)
        numbered = workflow_hint is not None
        latest_end = self.as_of if ended_by is None else ended_by
        run = run_metadata(self.get(run_path), run_id, workflow_id, latest_end, numbered=numbered)
        require(predecessor is None or predecessor == run)
        for path, digest in ((WORKFLOW_PATH, self.trust.workflow_sha256), (LAUNCHER_PATH, self.trust.launcher_sha256)):
            verify_source(self.get(f"/contents/{path}?ref={run['head_sha']}"), path, digest)
        artifact = listed_artifact(self.get(f"{run_path}/artifacts?per_page=10&page=1"), run, self.as_of, self.current_run_id)
        artifact_path = f"/actions/artifacts/{artifact['id']}"
        require(artifact_metadata(self.get(artifact_path), run, self.as_of, self.current_run_id) == artifact)
        manifest, manifest_sha, manifest_raw, members, measurements = self._contents(artifact, allow_pulse=allow_pulse)
        require(run["started"] <= timestamp(manifest.get("referencia_utc")) <= run["updated"])
        envelope = _Envelope(run, artifact, manifest, manifest_sha, manifest_raw, members, measurements)
        result = envelope if validate_full is None else validate_full(envelope)
        require(run_metadata(self.get(run_path), run_id, workflow_id, latest_end, numbered=numbered) == run)
        require(artifact_metadata(self.get(artifact_path), run, self.as_of, self.current_run_id) == artifact)
        self.check_time()
        return result


def read_verified_full(client, run_id, *, as_of, settings, current_run_id, trust, reuse_authorized=False, p04_scopes=()):
    if not positive_id(run_id) or run_id == current_run_id:
        raise ValueError("Parâmetros inválidos")
    scopes = validate_parameters(as_of, settings, current_run_id, trust, reuse_authorized, p04_scopes)
    if not reuse_authorized:
        return ArtifactLookup(None, "REUSO_NAO_AUTORIZADO", 0, 0)
    read = _ArtifactRead(client, as_of, current_run_id, trust)

    def validate_full(envelope):
        receipt = envelope.full_receipt(trust)
        context_inputs(receipt, as_of, settings, trust.engine_sha, current_run_id, p04_scopes=scopes)
        return receipt

    try:
        receipt = read.envelope(run_id, validate_full=validate_full)
    except ArtifactRejected as error:
        return ArtifactLookup(None, error.reason, read.calls, read.downloaded)
    except ContextRejected as error:
        return ArtifactLookup(None, error.code, read.calls, read.downloaded)
    except ValueError as error:
        if str(error) not in PREFLIGHT_REASONS:
            raise
        return ArtifactLookup(None, str(error), read.calls, read.downloaded)
    return ArtifactLookup(receipt, "REFERENCIA_VERIFICADA", read.calls, read.downloaded)
