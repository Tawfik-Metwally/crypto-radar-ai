"""Deliver an isolated sidecar and validate independently authenticated bytes."""
from dataclasses import asdict, dataclass
from pathlib import Path
import os
from stat import S_ISDIR

from .f5_private import _SIDECAR_CAP, _bounded, _epoch, _exact, _metadata, _original, _real_parent
from .f5_runtime_metrics import MODULES, TTL, na_valid, series_valid, technical_keys
from .f5_runtime_policy import ARTIFACT, CATALOG, FIXTURE, LIVE, RunAuthority, authorized, digest_format, verify_policy
from .incremental_delivery import MANIFEST, MAX_MANIFEST_BYTES, MAX_PULSE_BYTES, MAX_RADAR_BYTES
from .market import utc_text
from .strategic_context import canonical_bytes, decode

PAYLOAD = "fase5_privado.json"
INDEX = "manifesto_fase5.json"
FILES = (PAYLOAD, INDEX)
INDEX_CAP = 8192


def demand(condition):
    if not condition:
        raise ValueError("NA_VINCULO_INVALIDO")


def canonical_read(raw, cap):
    demand(type(raw) is bytes and len(raw) <= cap)
    value = decode(raw)
    demand(type(value) is dict and canonical_bytes(value) == raw)
    return value


def measurement(info, cap):
    return (_exact(info, "sha256", "bytes") and digest_format(info["sha256"])
            and type(info["bytes"]) is int and 0 < info["bytes"] <= cap)


def regular_directory(directory):
    return (_real_parent(directory) and S_ISDIR(directory.lstat().st_mode)
            and not (hasattr(directory, "is_junction") and directory.is_junction()))


def principal_name(mode):
    return ("radar.json", MAX_RADAR_BYTES) if mode == "FULL" else ("pulso_privado.json", MAX_PULSE_BYTES)


def legacy_binding(directory, authority, requested):
    demand(".." not in directory.parts and regular_directory(directory))
    raw = _bounded(directory / MANIFEST, MAX_MANIFEST_BYTES)
    manifest = canonical_read(raw, MAX_MANIFEST_BYTES)
    revisions = {"motor": authority.engine, "workflow": authority.dispatcher}
    stamp = utc_text(authority.cut)
    demand(manifest.get("tipo") == "entrega_incremental_v1" and type(manifest.get("versao")) is int
           and manifest["versao"] == 1 and type(manifest.get("run_id")) is int
           and manifest["run_id"] == authority.run_id and type(manifest.get("status_coleta")) is int
           and manifest["status_coleta"] == 0 and manifest.get("referencia_utc") == stamp
           and manifest.get("revisoes") == revisions and manifest.get("modo") == authority.mode
           and manifest.get("modo_solicitado") == requested and requested in (authority.mode, "AUTO")
           and type(manifest.get("arquivos")) is dict)
    name, cap = principal_name(authority.mode)
    # Only the principal's identity fields are inspected. No portfolio or provider
    # fields are used as F5 inputs or included in its output.
    report, principal = _original(directory, name, manifest["arquivos"], cap, decode)
    demand(report.get("referencia_utc") == stamp and report.get("revisoes") == revisions
           and (report.get("tipo") == "entrega_pulso_privado_v1") == (authority.mode == "PULSE"))
    return {MANIFEST: _metadata(raw), name: principal}


def publish_new(pending, final):
    if os.name == "nt":
        # Windows rename fails atomically if the destination already exists.
        pending.rename(final)
    else:
        os.link(pending, final)


def write_sidecar(directory, authority, binding, payload):
    raw = canonical_bytes(payload)
    index = canonical_bytes(dict(version=1, identity=asdict(authority), legacy=binding, payload=_metadata(raw)))
    demand(len(raw) + len(index) <= _SIDECAR_CAP and len(index) <= INDEX_CAP)
    label = "fase5-teste" if authority.scope == FIXTURE else ARTIFACT
    target = directory.parent / f"{label}-{authority.run_id}"
    demand(directory != target and _real_parent(target))
    # Reserve a new run namespace, publish the manifest last and never replace any file.
    target.mkdir(mode=0o700)
    created = []
    try:
        for name, content in zip(FILES, (raw, index)):
            pending = target / (name + ".tmp")
            with pending.open("xb") as stream:
                created.append(pending)
                demand(stream.write(content) == len(content))
                stream.flush()
                os.fsync(stream.fileno())
            final = target / name
            publish_new(pending, final)
            created.append(final)
            pending.unlink(missing_ok=True)
            demand(_bounded(final, len(content)) == content)
    except (ValueError, OSError, TypeError, RecursionError, ArithmeticError):
        for path in reversed(created):
            path.unlink(missing_ok=True)
        target.rmdir()
        raise
    return target, len(raw) + len(index)


@dataclass(frozen=True)
class ArtifactAuthority:
    """From the authenticated transport, never extracted from the sidecar itself."""
    run: RunAuthority
    name: str
    artifact_id: int
    uploaded_at_s: int
    expires_at_s: int
    payload: tuple  # (sha256, size), from authenticated artifact bytes
    index: tuple
    legacy_manifest: tuple
    legacy_principal: tuple


def external_measurement(pair, cap):
    demand(type(pair) is tuple and len(pair) == 2)
    value = dict(sha256=pair[0], bytes=pair[1])
    demand(measurement(value, cap))
    return value


def read_verified(files, *, expected, policy_bytes, now, seen, fixture=False):
    """Verify bytes supplied by an authenticated extractor; never open archive paths."""
    try:
        return _read(files, expected, policy_bytes, now, seen, fixture)
    except (ValueError, OSError, TypeError, KeyError, IndexError, RecursionError, ArithmeticError):
        return dict(estado="NA", motivo="NA_VINCULO_INVALIDO")


def _read(files, expected, policy_bytes, now, seen, fixture):
    demand(type(expected) is ArtifactAuthority and type(seen) is set and type(fixture) is bool)
    authority = expected.run
    grants = verify_policy(policy_bytes, authority)
    name, cap = principal_name(authority.mode)
    demand(authority.scope == (FIXTURE if fixture else LIVE)
           and expected.name == ("fase5-teste" if fixture else ARTIFACT)
           and type(expected.artifact_id) is int and expected.artifact_id > 0
           and all(_epoch(v) for v in (expected.uploaded_at_s, now, expected.expires_at_s))
           and authority.cut <= expected.uploaded_at_s <= now < expected.expires_at_s <= expected.uploaded_at_s+TTL)
    key = authority.repo, authority.run_id
    demand(key not in seen and _exact(files, *FILES))
    legacy = {MANIFEST: external_measurement(expected.legacy_manifest, MAX_MANIFEST_BYTES),
              name: external_measurement(expected.legacy_principal, cap)}
    for file, pair, ceiling in ((PAYLOAD, expected.payload, _SIDECAR_CAP), (INDEX, expected.index, INDEX_CAP)):
        raw = files[file]
        demand(type(raw) is bytes and len(raw) <= ceiling and _metadata(raw) == external_measurement(pair, ceiling))
    demand(len(files[PAYLOAD]) + len(files[INDEX]) <= _SIDECAR_CAP)
    index = canonical_read(files[INDEX], INDEX_CAP)
    demand(index == dict(version=1, identity=asdict(authority), legacy=legacy, payload=_metadata(files[PAYLOAD]))
           and type(index["version"]) is int and canonical_bytes(index["identity"]) == canonical_bytes(asdict(authority)))
    payload = canonical_read(files[PAYLOAD], _SIDECAR_CAP)
    demand(_exact(payload, "version", "identity", "legacy", "decision_s", "valid_until_s", "series", "quality", "modules")
           and type(payload["version"]) is int and payload["version"] == 1
           and canonical_bytes(payload["identity"]) == canonical_bytes(asdict(authority))
           and canonical_bytes(payload["legacy"]) == canonical_bytes(legacy) and payload["modules"] == MODULES)
    decision, expiry = payload["decision_s"], payload["valid_until_s"]
    demand(_epoch(decision) and _epoch(expiry)
           and authority.cut <= decision <= expected.uploaded_at_s <= now < expiry == decision+TTL
           and decision-authority.cut <= 360)
    rows = payload["series"]
    demand(_exact(rows, *("/".join(k) for k in CATALOG)))
    for market_period in CATALOG:
        demand(series_valid(rows["/".join(market_period)], market_period, grants.get(market_period),
                            authority, decision, expiry, now))
    q1 = payload["quality"]
    if not na_valid(q1):
        keys = technical_keys(authority.mode)
        demand(all(authorized(grants.get(k), decision) and grants[k]["rights"]["quality"] for k in keys)
               and all(rows["/".join(k)]["estado"] == "AVALIADO" for k in keys))
        demand(canonical_bytes(q1) == canonical_bytes(dict(
            escopo="COBERTURA_TECNICA_F5",
            tecnico=dict(estado="COMPLETO", atualizados=len(keys), esperados=len(keys)),
            known_at_s=max(rows["/".join(k)]["known_at_s"] for k in keys),
            valid_until_s=min(expiry, *(grants[k]["until_s"] for k in keys)))))
    demand(any(authorized(grant, now) for grant in grants.values()))
    seen.add(key)
    return dict(estado="SINTETICO_TESTE" if fixture else "VALIDADO", dados=payload)
