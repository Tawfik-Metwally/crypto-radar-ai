"""Bind a Trader view to Git blobs and independently retrieved Actions metadata."""
from dataclasses import asdict, dataclass
from hashlib import sha1
import re

from . import private_artifacts as actions
from . import trader_view as view
from .strategic_context import canonical_bytes

BRANCH = "trader-view"
REF = f"refs/heads/{BRANCH}"
RECEIPT = "recibo_transporte.json"
RADAR = actions.ARTIFACT
HISTORY = "historico-radar-privado"
MAX_RECEIPT = 8192
MAX_PAYLOAD = view.MAX_TRANSPORT
MAX_FILES = view.MAX_TRANSPORT_FILES
PART = re.compile(r"parts/[0-9]{5}\.json")


@dataclass(frozen=True)
class GitCommit:
    """Commit selected independently on the dedicated private ref."""
    repo: str
    ref: str
    oid: str
    private: bool
    tree: str | None = None


@dataclass(frozen=True)
class GitEntry:
    path: str
    mode: str
    kind: str
    oid: str
    size: int | None = None


@dataclass(frozen=True)
class GitInventory:
    """Complete recursive response from the authenticated commit/tree APIs."""
    commit: str
    tree: str
    truncated: bool
    entries: tuple[GitEntry, ...]


@dataclass(frozen=True)
class GitBlob:
    """Bytes and Git blob id from the authenticated contents read at commit."""
    commit: str
    path: str
    oid: str
    raw: bytes


def git_oid(raw):
    return sha1(f"blob {len(raw)}\0".encode() + raw, usedforsecurity=False).hexdigest()


def allowed_path(name):
    if type(name) is not str:
        return False
    from .trader_finance import PATH

    if name == PATH:
        return True
    if name.startswith("f5/"):
        from .trader_f5 import PATHS

        return name in PATHS
    return name in (RECEIPT, view.INDEX, view.OVERVIEW) or PART.fullmatch(name)


def ceiling(name):
    from .trader_finance import PATH, CAP

    if name == PATH:
        return CAP
    if name.startswith("f5/"):
        from .trader_f5 import ceiling as f5_ceiling

        return f5_ceiling(name)
    if name == view.INDEX:
        return view.MAX_INDEX
    if name == RECEIPT:
        return MAX_RECEIPT
    return view.MAX_PART


def canonical_object(raw, cap):
    value = view.read_object(raw, cap)
    view.require(canonical_bytes(value) == raw, "TRANSPORTE_CANONICO")
    return value


def checked_paths(entries, expected, directories):
    """Match a tree partition to the exact required blobs and structural paths."""
    paths = {}
    trees = set()
    for entry in entries:
        name = entry.path
        view.require(view.hex_ok(entry.oid, 40) and name not in paths and name not in trees,
                     "TRANSPORTE_ARVORE")
        if name in directories:
            view.require((entry.kind, entry.mode) == ("tree", "040000") and entry.size is None,
                         "TRANSPORTE_ARVORE")
            trees.add(name)
        else:
            view.require(name in expected and (entry.kind, entry.mode) == ("blob", "100644")
                         and type(entry.size) is int and entry.size == expected[name]
                         and 0 < entry.size <= ceiling(name), "TRANSPORTE_ARVORE")
            paths[name] = entry.oid
    view.require(paths.keys() == expected.keys() and trees == directories, "TRANSPORTE_ARVORE")
    return paths


def inventory_partitions(selection, inventory):
    if not (type(inventory) is GitInventory and inventory.commit == selection.oid
            and view.hex_ok(selection.tree, 40) and inventory.tree == selection.tree
            and inventory.truncated is False and type(inventory.entries) is tuple
            and all(type(entry) is GitEntry and type(entry.path) is str for entry in inventory.entries)):
        return None
    base, extension = [], []
    for entry in inventory.entries:
        target = extension if entry.path == "f5" or entry.path.startswith("f5/") else base
        target.append(entry)
    return base, extension


def actions_receipt(identity, workflow, run, artifacts, now, *, completed, f5_only=False):
    """Normalize direct platform responses. Metadata alone does not prove ZIP bytes."""
    view.valid_identity(identity)
    view.require(view.clock(now) and type(workflow) is dict and workflow.get("path") == view.WORKFLOW
                 and actions.positive_id(workflow.get("id")) and type(artifacts) in (list, tuple),
                 "TRANSPORTE_EXECUCAO")
    workflow_id = workflow["id"]
    if completed:
        official = actions.run_metadata(run, identity.run_id, workflow_id, now)
        upper = official["updated"]
    else:
        official = actions.run_identity(run, identity.run_id, workflow_id)
        view.require(actions.first_attempt(run) and run.get("status") == "in_progress"
                     and run.get("conclusion") is None, "TRANSPORTE_EXECUCAO")
        official["started"] = actions.timestamp(run.get("run_started_at"))
        upper = now
    official["updated"] = upper
    view.require(official["head_sha"] == identity.dispatcher and official["started"] <= identity.cut <= upper,
                 "TRANSPORTE_EXECUCAO")
    f5_name = "fase5-privado"
    required = {f5_name} if f5_only else {RADAR}
    names = required if f5_only else {RADAR,HISTORY}
    if not f5_only and identity.sqlite_sha256 is not None:
        required.add(HISTORY)
    found = {}
    view.require(1 <= len(artifacts) <= 2, "TRANSPORTE_ARTEFATOS")
    for item in artifacts:
        name = item["name"]
        view.require(name not in found and name in names
                     and (name != HISTORY or identity.mode == "FULL"), "TRANSPORTE_ARTEFATOS")
        measured = actions.artifact_metadata({**item, "name":RADAR}, official, now, identity.run_id)
        view.require(identity.cut <= measured["created"] and (not found or
                     measured["id"] not in {v["id"] for v in found.values()}), "TRANSPORTE_ARTEFATOS")
        found[name] = measured
    view.require(required <= found.keys(), "TRANSPORTE_ARTEFATOS")
    return found


def make_receipt(identity, index, overview, workflow, run, artifacts, now):
    checked = actions_receipt(identity, workflow, run, artifacts, now, completed=False)
    doc = canonical_object(index, view.MAX_INDEX)
    view.require(canonical_bytes(doc["identity"]) == canonical_bytes(asdict(identity))
                 and doc["overview"] == view.measure(overview) and doc["producer_status"] == "PROVISORIO"
                 and doc["authorization_operational"] is False and view.clock(doc["valid_until"])
                 and now < doc["valid_until"] <= min(identity.expires_at, identity.cut + view.DAY),
                 "TRANSPORTE_INDICE")
    return canonical_bytes(dict(version=1, status="PROVISORIO", identity=asdict(identity),
                           index=view.measure(index), overview=view.measure(overview), artifacts=checked,
                           valid_until=min(doc["valid_until"], *(item["expires"] for item in checked.values()))))


def read_committed(selection, read_blob, *, identity, policy_bytes, workflow, run, artifacts, now, labels, fixture=False,
                   f5=None, inventory=None):
    """Verify selected sections from one immutable commit and a successful run.

    selection (including its commit's tree SHA), inventory, identity and API
    metadata come from the authenticated caller. Inventory entries describe
    the recursive tree response, including sizes for blobs and no size for trees.
    read_blob(commit, path) must use that exact private repo and commit, never a ref.
    No artifact ZIP download or independent proof of the portfolio occurs here.
    """
    view.valid_identity(identity)
    view.require(type(selection) is GitCommit and selection.repo == view.REPO and selection.ref == REF
                 and selection.private is True and view.hex_ok(selection.oid, 40)
                 and type(fixture) is bool and identity.scope == ("SINTETICO_TESTE" if fixture else "PRIVADO"),
                 "TRANSPORTE_GIT")
    checked = actions_receipt(identity, workflow, run, artifacts, now, completed=True)
    partitions = inventory_partitions(selection, inventory)
    seen = {}
    oids = {}

    def read(name):
        view.require(allowed_path(name), "TRANSPORTE_PATH")
        blob = read_blob(selection.oid, name)
        view.require(type(blob) is GitBlob and blob.commit == selection.oid and blob.path == name
                     and type(blob.raw) is bytes and 0 < len(blob.raw) <= ceiling(name)
                     and git_oid(blob.raw) == blob.oid, "TRANSPORTE_BLOB")
        if name in oids:
            view.require(oids[name] == blob.oid, "TRANSPORTE_ARVORE")
        seen[name] = (blob.oid,len(blob.raw))
        return blob.raw

    receipt = canonical_object(read(RECEIPT), MAX_RECEIPT)
    version = receipt.get("version")
    keys = {"version","status","identity","index","overview","artifacts","valid_until"}
    view.require(type(version) is int and version in (1,2)
                 and receipt.keys() == (keys|{"fase5"} if version==2 else keys)
                 and receipt["status"] == "PROVISORIO"
                 and canonical_bytes(receipt["identity"]) == canonical_bytes(asdict(identity))
                 and canonical_bytes(receipt["artifacts"]) == canonical_bytes(checked)
                 and view.clock(receipt["valid_until"]) and now < receipt["valid_until"], "TRANSPORTE_RECIBO")
    index = read(view.INDEX)
    doc = canonical_object(index, view.MAX_INDEX)
    view.require(receipt["index"] == view.measure(index) and receipt["overview"] == doc["overview"]
                 and receipt["valid_until"] == min(doc["valid_until"],*(item["expires"] for item in checked.values())),
                 "TRANSPORTE_INDICE")
    if doc["version"] in view.analytics.ANALYTIC_VERSIONS:
        view.require(partitions is not None, "TRANSPORTE_ARVORE")
    if partitions is not None:
        base_entries, extension_entries = partitions
        from .trader_finance import PATH

        finance_entries = [entry for entry in base_entries if entry.path == PATH]
        base_entries = [entry for entry in base_entries if entry.path != PATH]
        if finance_entries:
            checked_paths(finance_entries, {PATH: finance_entries[0].size}, set())
        files = doc["files"]
        view.require(type(files) is dict and len(files) <= MAX_FILES
                     and all(PART.fullmatch(name) and type(value) is dict
                             and type(value.get("bytes")) is int for name,value in files.items())
                     and type(doc["overview"]) is dict and type(doc["overview"].get("bytes")) is int,
                     "TRANSPORTE_ARVORE")
        base_sizes = {name:value["bytes"] for name,value in files.items()}
        base_sizes.update({name:size for name,(_,size) in seen.items()})
        base_sizes[view.OVERVIEW] = doc["overview"]["bytes"]
        base_size = sum(base_sizes.values()) + sum(entry.size for entry in finance_entries)
        view.require(base_size <= MAX_PAYLOAD, "TRANSPORTE_ARVORE")
        oids.update(checked_paths(base_entries,base_sizes,{"parts"} if files else set()))
        view.require(all(oids[name] == oid for name,(oid,_) in seen.items())
                     and (version == 2 or not extension_entries), "TRANSPORTE_ARVORE")

    verified = view.ViewReceipt(identity, view.digest(index), selection.oid, "completed", "success", "workflow_dispatch")
    result = view.read_sections(index,read,receipt=verified,policy_bytes=policy_bytes,now=now,labels=labels,
                                fixture=fixture,transport_until=receipt["valid_until"])
    if f5 is not None:
        from .trader_f5 import UNAVAILABLE, read_extension

        result["fase5"] = {"state":"NA","reason":"NA_NAO_COLETADO"}
        if version==2:
            try:
                view.require(partitions is not None, "TRANSPORTE_ARVORE")

                def check_extension(sizes):
                    view.require(len(base_sizes)+len(sizes) <= MAX_FILES
                                 and base_size+sum(sizes.values()) <= MAX_PAYLOAD, "TRANSPORTE_ARVORE")
                    directories = {"f5"}
                    if any(path.startswith("f5/series/") for path in sizes):
                        directories.add("f5/series")
                    oids.update(checked_paths(extension_entries,sizes,directories))
                    view.require(seen["f5/index.json"][0] == oids["f5/index.json"], "TRANSPORTE_ARVORE")

                result["fase5"] = read_extension(read,f5,receipt,identity,workflow,run,checked,now,check_extension)
            except (ValueError, OSError, TypeError, KeyError, IndexError, RecursionError, ArithmeticError):
                result["fase5"] = UNAVAILABLE.copy()
    return result
