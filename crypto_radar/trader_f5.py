"""Selective F5 extension for the provisional Trader transport receipt."""
from dataclasses import asdict, dataclass
from typing import Mapping

from . import f5_runtime_delivery as delivery, trader_view as view
from .f5_private import _POLICY_CAP, _QUALITY_CAP, _SERIES_CAP, _SIDECAR_CAP, _exact, _identity
from .f5_runtime_metrics import NA, TTL, series_valid, technical_keys
from .f5_runtime_policy import CATALOG, RunAuthority, authorized, verify_authority, verify_policy
from .strategic_context import canonical_bytes
from . import trader_transport as transport

INDEX = "f5/index.json"
QUALITY = "f5/quality.json"
INDEX_CAP = 128*1024
PURPOSE = "TRADER_F5_PESSOAL_NAO_COMERCIAL"
ARTIFACT = "fase5-privado"
TECHNICAL = tuple(key for key in CATALOG if key[1] in ("4h","1d"))
SERIES = {"/".join(key): (key,f"f5/series/{i:05d}.json") for i,key in enumerate(CATALOG)}
PATHS = frozenset((INDEX,QUALITY,*(name for _,name in SERIES.values())))
RIGHTS = ("git_storage","ai_analysis","derived_export","reuse")
QUALITY_SCOPE = "COBERTURA_TECNICA_F5"
UNAVAILABLE = {"state":"NA","reason":"NA_VINCULO_INVALIDO"}


@dataclass(frozen=True)
class Anchor:
    """Trusted dispatcher and legacy measurements established outside the sidecar."""
    authority: RunAuthority
    git_policy_sha256: str
    legacy_manifest: tuple
    legacy_principal: tuple


@dataclass(frozen=True)
class ReadRequest:
    anchor: Anchor
    f5_policy: bytes
    git_policy: bytes
    artifact: Mapping
    labels: tuple


def ceiling(path):
    return INDEX_CAP if path==INDEX else _QUALITY_CAP if path==QUALITY else _SERIES_CAP


def validate_anchor(anchor, identity):
    view.require(type(anchor) is Anchor and view.hex_ok(anchor.git_policy_sha256))
    a = anchor.authority
    end, cap = delivery.principal_name(identity.mode)
    verify_authority(a)
    view.require((a.repo,a.workflow,a.engine,a.dispatcher,a.run_id,a.cut,a.mode,a.scope) ==
                 (identity.repo,identity.workflow,identity.engine,identity.dispatcher,
                  identity.run_id,identity.cut,identity.mode,identity.scope)
                 and anchor.legacy_manifest[0] == identity.manifest_sha256)
    return {view.MANIFEST:delivery.external_measurement(anchor.legacy_manifest,view.MAX_MANIFEST_BYTES),
            end:delivery.external_measurement(anchor.legacy_principal,cap)}


def policies(anchor, f5_raw, git_raw):
    a = anchor.authority
    f5 = verify_policy(f5_raw,a)
    view.require(type(git_raw) is bytes and view.digest(git_raw)==anchor.git_policy_sha256)
    policy = transport.canonical_object(git_raw,_POLICY_CAP)
    view.require(_exact(policy,"version","scope","purpose","grants") and type(policy["version"]) is int
                 and policy["version"]==1 and policy["scope"]==a.scope and policy["purpose"]==PURPOSE
                 and type(policy["grants"]) is list and len(policy["grants"])<=len(TECHNICAL))
    git = {}
    for row in policy["grants"]:
        view.require(_exact(row,"identity","from_s","until_s","evidence","rights")
                     and type(row["identity"]) is dict)
        key = row["identity"]["market"],row["identity"]["period"]
        view.require(key in TECHNICAL and key not in git and _identity(*key)==row["identity"]
                     and view.clock(row["from_s"]) and view.clock(row["until_s"]) and row["from_s"]<row["until_s"]
                     and view.hex_ok(row["evidence"]) and _exact(row["rights"],*RIGHTS)
                     and all(type(v) is bool for v in row["rights"].values()) and not row["rights"]["reuse"])
        git[key]=row
    # This candidate is restricted to normalized technical derivatives.
    view.require(all(key in TECHNICAL and not grant["rights"]["textual"] for key,grant in f5.items()))
    return f5,git


def artifact_metadata(value, identity, workflow, run, now, *, completed):
    view.require(type(value) is dict and value.get("name")==ARTIFACT)
    return transport.actions_receipt(identity,workflow,run,[value],now,completed=completed,
                                     f5_only=True)[ARTIFACT]


def allowed(key, f5, git, a, decision, now):
    first, second = f5.get(key),git.get(key)
    return (authorized(first,a.cut) and authorized(first,decision) and authorized(first,now)
            and second is not None and second["from_s"]<=a.cut<=decision<=now<second["until_s"]
            and all(second["rights"][k] for k in RIGHTS[:-1])
            and (a.mode=="FULL" or key[1]=="4h"))


def expiry(keys, f5, git, ceiling_s):
    return min(ceiling_s,*(min(f5[key]["until_s"],git[key]["until_s"]) for key in keys))


def quality_valid(value, keys, known, f5, limit):
    return canonical_bytes(value)==canonical_bytes(dict(escopo=QUALITY_SCOPE,
        tecnico=dict(estado="COMPLETO",atualizados=len(keys),esperados=len(keys)),
        known_at_s=max(known),valid_until_s=min(limit,*(f5[k]["until_s"] for k in keys))))


def projection(files, *, anchor, identity, f5_policy, git_policy, artifact, view_until, now, fixture=False):
    legacy = validate_anchor(anchor,identity)
    f5,git = policies(anchor,f5_policy,git_policy)
    if not f5 or not git:
        return {},None
    a = anchor.authority
    payload,manifest = (files[name] for name in delivery.FILES)
    view.require(type(payload) is bytes and type(manifest) is bytes and len(payload)+len(manifest)<=_SIDECAR_CAP)
    expected = delivery.ArtifactAuthority(a,"fase5-teste" if fixture else ARTIFACT,artifact["id"],
        artifact["created"],artifact["expires"],(view.digest(payload),len(payload)),(view.digest(manifest),len(manifest)),
        anchor.legacy_manifest,anchor.legacy_principal)
    # These measurements are from the local producer files, not the uploaded ZIP.
    result = delivery.read_verified(files,expected=expected,policy_bytes=f5_policy,now=now,seen=set(),fixture=fixture)
    view.require(result["estado"]==("SINTETICO_TESTE" if fixture else "VALIDADO"))
    origin = result["dados"]
    decision, sidecar_until = origin["decision_s"],origin["valid_until_s"]
    limit = min(sidecar_until,artifact["expires"],view_until)
    data, rows = {},{}
    for label,(key,path) in SERIES.items():
        source = origin["series"][label]
        row = {"state":"NA","reason":"NA_DIREITO_PENDENTE"}
        if a.mode=="PULSE" and key[1]!="4h":
            row["reason"]="NA_NAO_COLETADO"
        elif allowed(key,f5,git,a,decision,now):
            if source["estado"]=="AVALIADO" and now<limit:
                data[path] = canonical_bytes(source)
                view.require(len(data[path])<=ceiling(path))
                row = dict(state="DISPONIVEL",path=path,measurement=view.measure(data[path]),
                           known_at_s=source["known_at_s"],valid_until=expiry((key,),f5,git,limit))
            elif source["estado"]=="NA":
                row["reason"]=source["motivo"]
        rows[label]=row
    q1 = {"state":"NA","reason":"NA_DIREITO_PENDENTE"}
    keys = technical_keys(a.mode)
    technical = [rows["/".join(k)] for k in keys]
    if all(row["state"]=="DISPONIVEL" and f5[key]["rights"]["quality"] for key,row in zip(keys,technical)):
        source = origin["quality"]
        if quality_valid(source,keys,[row["known_at_s"] for row in technical],f5,sidecar_until):
            data[QUALITY] = canonical_bytes(source)
            view.require(len(data[QUALITY])<=ceiling(QUALITY))
            q1 = dict(state="DISPONIVEL",path=QUALITY,measurement=view.measure(data[QUALITY]),
                      valid_until=expiry(keys,f5,git,limit))
        else:
            q1 = {"state":"NA","reason":"NA_COBERTURA"}
    if not data:
        return {},None
    expires = min(row["valid_until"] for row in (*rows.values(),q1) if row["state"]=="DISPONIVEL")
    digests = dict(f5_policy_sha256=a.policy_sha256,git_policy_sha256=anchor.git_policy_sha256)
    index = dict(version=1,status="PROVISORIO",authorization_operational=False,identity=asdict(a),legacy=legacy,
                 local_original=dict(payload=view.measure(payload),manifest=view.measure(manifest)),
                 decision_s=decision,sidecar_until=sidecar_until,valid_until=expires,sections=rows,quality=q1,**digests)
    data[INDEX]=canonical_bytes(index)
    view.require(len(data[INDEX])<=INDEX_CAP)
    receipt = dict(index=view.measure(data[INDEX]),artifact=artifact,valid_until=expires,**digests)
    return data,receipt


def require_na(row):
    view.require(_exact(row,"state","reason") and row["state"]=="NA" and type(row["reason"]) is str
                 and row["reason"] in NA)


def index_rows(doc):
    """Validate the section catalog and row schemas before either transport uses them."""
    rows, q1 = doc.get("sections"), doc.get("quality")
    view.require(_exact(rows,*SERIES))

    def check(row, path, *extra):
        view.require(type(row) is dict)
        if row.get("state") == "NA":
            require_na(row)
        else:
            view.require(_exact(row,"state","path","measurement","valid_until",*extra)
                         and row["state"] == "DISPONIVEL" and row["path"] == path
                         and delivery.measurement(row["measurement"],ceiling(path)))

    for label,(_,path) in SERIES.items():
        check(rows[label],path,"known_at_s")
    check(q1,QUALITY)
    return rows,q1


def read_extension(read, request, receipt, identity, workflow, run, base_artifacts, now, check_inventory):
    view.require(type(request) is ReadRequest and type(request.labels) is tuple
                 and len(set(request.labels))==len(request.labels)
                 and set(request.labels)<=set((*SERIES,"quality")))
    legacy = validate_anchor(request.anchor,identity)
    a = request.anchor.authority
    f5,git = policies(request.anchor,request.f5_policy,request.git_policy)
    artifact = artifact_metadata(request.artifact,identity,workflow,run,now,completed=True)
    digests = dict(f5_policy_sha256=a.policy_sha256,git_policy_sha256=request.anchor.git_policy_sha256)
    extension = receipt["fase5"]
    view.require(_exact(extension,"index","artifact","valid_until",*digests)
                 and all(extension[k]==v for k,v in digests.items())
                 and canonical_bytes(artifact)==canonical_bytes(extension["artifact"])
                 and artifact["id"] not in {m["id"] for m in base_artifacts.values()})
    raw = read(INDEX)
    view.require(extension["index"]==view.measure(raw))
    doc = transport.canonical_object(raw,INDEX_CAP)
    view.require(_exact(doc,"version","status","authorization_operational","identity","legacy","local_original",
                        "decision_s","sidecar_until","valid_until","sections","quality",*digests)
                 and type(doc["version"]) is int and doc["version"]==1 and doc["status"]=="PROVISORIO"
                 and doc["authorization_operational"] is False
                 and canonical_bytes(doc["identity"])==canonical_bytes(asdict(a)) and doc["legacy"]==legacy
                 and all(doc[k]==v for k,v in digests.items())
                 and _exact(doc["local_original"],"payload","manifest")
                 and delivery.measurement(doc["local_original"]["payload"],_SIDECAR_CAP)
                 and delivery.measurement(doc["local_original"]["manifest"],delivery.INDEX_CAP)
                 and sum(m["bytes"] for m in doc["local_original"].values())<=_SIDECAR_CAP)
    decision, sidecar_until, valid = (doc[k] for k in ("decision_s","sidecar_until","valid_until"))
    view.require(all(view.clock(x) for x in (decision,sidecar_until,valid,extension["valid_until"]))
                 and a.cut<=decision<=min(a.cut+360,artifact["created"])<=now<valid==extension["valid_until"]
                 and sidecar_until==decision+TTL)
    limit = min(sidecar_until,receipt["valid_until"],artifact["expires"])
    ends = []
    rows,q1 = index_rows(doc)
    for label,(key,_) in SERIES.items():
        row = rows[label]
        if row["state"]=="NA":
            continue
        view.require(allowed(key,f5,git,a,decision,now)
                     and view.clock(row["known_at_s"]) and f5[key]["from_s"]<=row["known_at_s"]<=decision
                     and view.clock(row["valid_until"]) and row["valid_until"]==expiry((key,),f5,git,limit))
        ends.append(row["valid_until"])
    keys = technical_keys(a.mode)
    technical = [rows["/".join(key)] for key in keys]
    if q1["state"]=="DISPONIVEL":
        view.require(all(row["state"]=="DISPONIVEL" and f5[k]["rights"]["quality"] for k,row in zip(keys,technical))
                     and view.clock(q1["valid_until"]) and q1["valid_until"]==expiry(keys,f5,git,limit))
        ends.append(q1["valid_until"])
    view.require(ends and valid==min(ends))
    check_inventory({INDEX:len(raw), **{row["path"]:row["measurement"]["bytes"]
                     for row in (*rows.values(),q1) if row["state"]=="DISPONIVEL"}})
    out = {}
    for label in request.labels:
        row = q1 if label=="quality" else rows[label]
        if row["state"]=="NA":
            out[label]=row
            continue
        body = read(row["path"])
        view.require(row["measurement"]==view.measure(body))
        value = transport.canonical_object(body,ceiling(row["path"]))
        if label=="quality":
            view.require(quality_valid(value,keys,[row["known_at_s"] for row in technical],f5,sidecar_until))
        else:
            key = SERIES[label][0]
            view.require(series_valid(value,key,f5[key],a,decision,sidecar_until,now)
                         and value["estado"]=="AVALIADO" and value["known_at_s"]==row["known_at_s"])
        out[label]=dict(state="DISPONIVEL",data=value,valid_until=row["valid_until"])
    return {"state":"DISPONIVEL","sections":out}
