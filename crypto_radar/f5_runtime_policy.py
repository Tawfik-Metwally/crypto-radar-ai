"""Validate externally anchored run identity and purpose-specific rights."""
from dataclasses import dataclass
from re import fullmatch

from .f5_private import _PERIODS, _POLICY_CAP, _SPOT, _digest, _epoch, _exact, _identity
from .strategic_context import canonical_bytes, decode

REPO = "Tawfik-Metwally/crypto-radar-data"
WORKFLOW = ".github/workflows/kraken-privado.yml"
ARTIFACT = "fase5-privado"
LIVE = "PRIVADO"
FIXTURE = "SINTETICO_TESTE"
PURPOSE = "ANALISE_PESSOAL_NAO_COMERCIAL"
CATALOG = tuple((market, period) for market in sorted(_SPOT) for period in _PERIODS)
RIGHTS = ("calculation", "derived", "private_export", "ai", "textual", "quality", "reuse")


@dataclass(frozen=True)
class RunAuthority:
    """Supplied only by the verified launcher or authenticated reader boundary."""
    repo: str
    workflow: str
    engine: str
    tree: str
    dispatcher: str
    workflow_sha256: str
    launcher_sha256: str
    run_id: int
    cut: int
    mode: str
    scope: str
    policy_sha256: str


def digest_format(value, size=64):
    return type(value) is str and fullmatch(f"[0-9a-f]{{{size}}}", value) is not None


def verify_authority(value):
    if (type(value) is not RunAuthority
            or (value.repo, value.workflow) != (REPO, WORKFLOW)
            or value.scope not in (LIVE, FIXTURE) or value.mode not in ("FULL", "PULSE")
            or not _epoch(value.cut) or type(value.run_id) is not int or value.run_id <= 0
            or not all(digest_format(v, 40) for v in (value.engine, value.tree, value.dispatcher))
            or not all(digest_format(v) for v in (value.workflow_sha256, value.launcher_sha256, value.policy_sha256))):
        raise ValueError("NA_AUTORIDADE")


def verify_policy(raw, authority):
    verify_authority(authority)
    if type(raw) is not bytes or len(raw) > _POLICY_CAP or _digest(raw) != authority.policy_sha256:
        raise ValueError("NA_POLITICA")
    value = decode(raw)
    if (not _exact(value, "version", "scope", "purpose", "grants")
            or type(value["version"]) is not int or value["version"] != 1
            or value["scope"] != authority.scope or value["purpose"] != PURPOSE
            or canonical_bytes(value) != raw or type(value["grants"]) is not list
            or len(value["grants"]) > len(CATALOG)):
        raise ValueError("NA_POLITICA")
    grants = {}
    for grant in value["grants"]:
        if not _exact(grant, "identity", "from_s", "until_s", "decision_sha256", "rights"):
            raise ValueError("NA_POLITICA")
        identity, rights = grant["identity"], grant["rights"]
        if type(identity) is not dict or not all(type(identity.get(k)) is str for k in ("market", "period")):
            raise ValueError("NA_POLITICA")
        key = identity["market"], identity["period"]
        if (key not in CATALOG or key in grants or identity != _identity(*key)
                or not digest_format(grant["decision_sha256"])
                or not _epoch(grant["from_s"]) or not _epoch(grant["until_s"])
                or grant["from_s"] >= grant["until_s"]
                or not _exact(rights, *RIGHTS) or any(type(v) is not bool for v in rights.values())
                or rights["reuse"]):
            raise ValueError("NA_POLITICA")
        grants[key] = grant
    return grants


def authorized(grant, when):
    return (grant is not None and grant["from_s"] <= when < grant["until_s"]
            and all(grant["rights"][key] for key in ("calculation", "derived", "private_export", "ai")))
