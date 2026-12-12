"""Deterministic, selective view of an authenticated incremental delivery.

No collection, Git access, financial authority or publication. The caller must
supply independently verified identity, measurements and purpose-specific grants.
The original delivery remains authoritative; this view is only a projection.
"""
from contextlib import closing
from dataclasses import asdict, dataclass
from hashlib import sha256
from math import isfinite
import re
import sqlite3
import zlib

from .history import comparable_snapshot, swing_snapshot
from .incremental_delivery import (CONTEXT, CURRENT, MANIFEST, MAX_MANIFEST_BYTES, MAX_PULSE_BYTES,
    MAX_RADAR_BYTES, FULL_FILES, PULSE_FILES, REFERENCE, context_inputs, revisions_valid)
from .market import MARKETS, REPORT_PERIODS, DAY, period_boundary, utc_text
from .strategic_context import canonical_bytes, decode, epoch, validate_context, MAX_CONTEXT_BYTES
from .dependence_extra import paper_confirmed
from . import trader_analytics as analytics

REPO = "Tawfik-Metwally/crypto-radar-data"
WORKFLOW = ".github/workflows/kraken-privado.yml"
INDEX = "index.json"
OVERVIEW = "overview.json"
FULL = "radar.json"
PULSE = "pulso_privado.json"
SQLITE = "historico.sqlite3"
MAX_INDEX = 2 * 1024 * 1024
MAX_PART = 128 * 1024  # Local candidate; tune after connector test.
MAX_VIEW = 32 * 1024 * 1024
MAX_TRANSPORT = 4 * 1024 * 1024
MAX_TRANSPORT_FILES = 512
# Reserve the existing index, overview and receipt maxima plus space for the
# independently optional F5 extension. Includes misc JSON page delimiters below.
ANALYTIC_BYTES = MAX_TRANSPORT - MAX_INDEX - MAX_PART - 8192 - 1024 * 1024
ANALYTIC_FRAGMENTS = MAX_TRANSPORT_FILES - 3 - 22
MAX_SQLITE = 64 * 1024 * 1024
MAX_SNAPSHOT = 2 * 1024 * 1024
MAX_HISTORY = 1000
RIGHTS = ("git_storage", "ai_analysis", "derived_export", "reuse")
# Raw/licensed feeds and credentials are not part of this view, even with a grant.
EXCLUDED = frozenset(("ohlcv", "raw", "raw_response", "raw_data", "api_key", "apikey", "secret", "token",
                      "authorization", "credentials", "headers", "decisoes_processadas", "decisao_inicial",
                      "operacoes_encerradas", "eventos_ordens", "ledger", "proof_raw"))
FULL_FIELDS = ("versao", "versao_algoritmo", "versoes_metodologia", "configuracao", "radar_btc", "checklist",
    "ranking_altcoins", "derivativos", "swing_trade", "rotacao_mercado", "cenarios_btc", "contexto_institucional",
    "derivativos_agregados", "analitica_p04_entrega", "sincronizacao_fontes", "cobertura", "cobertura_modulos",
    "qualidade", "series_historicas", "paridade_spot", "comparacao", "entrega_operacional", "sintese")
PULSE_FIELDS = ("versao", "tipo", "estado", "motivo", "contexto_estrategico_ref", "derivativos", "derivativos_agregados",
    "dominancia", "mercado_global_coinmarketcap", "contexto_institucional", "sincronizacao_fontes", "comparacao",
    "historico_referencia", "solicitar_full", "motivos_full", "limitacao", "analitica_p04_entrega",
    "analitica_p04_referencia", "analitica_p04_carteira")
MARKET_FIELDS = ("exchange", "par", "produto", "fonte_ohlcv", "capacidades", "tick_preco", "fonte_tick_preco",
    "operacional", "evidencia_informacional", "fluxo_cvd", "forca_relativa", "niveis_referencia", "macro_observacao")
PORTFOLIO_FIELDS = ("versao", "referencia_utc", "estado_dados", "mercados_com_lacuna", "candle_faltante_utc",
    "caixa_usd", "caixa_reservado_usd", "caixa_disponivel_usd", "capital_inicial_usd", "patrimonio_usd",
    "exposicao_usd", "resultado_nao_realizado_usd", "realizado_usd", "retorno_pct", "buy_and_hold_usd",
    "buy_and_hold_pct", "excesso_vs_buy_and_hold_usd", "drawdown_max_pct", "taxas_usd", "pico_patrimonio_usd",
    "marcacoes_usd", "ultimo_fechamento_usd", "candles_verificados", "risco_operacional", "posicoes",
    "ordens_limite", "integridade_operacional")
DIAGNOSTIC_LEAVES = (
    ("situacao",), ("qualidade_dados",), ("fechados_consecutivos",), ("inicio_fechado_esperado_utc",),
    ("rsi14",), ("rsi14_anterior",), ("volume_relativo",), ("atr14",),
    ("macd","linha"), ("macd","sinal"), ("macd","histograma"), ("estrutura","estrutura_pivos","tendencia"),
)
DIAGNOSTIC_COVERAGE = ("atualizados", "esperados")
MODULE_NAMES = (*CURRENT, *REFERENCE, "p04", "comparacao_sqlite")
MODULE_STATES = ("COLETADO_ATUAL", "REFERENCIA_FULL", "NAO_AVALIADO", "INDISPONIVEL")
CONTEXT_STATES = ("DISPONIVEL", "REFERENCIA_FULL", "INDISPONIVEL")


@dataclass(frozen=True)
class SourceAuthority:
    repo: str
    workflow: str
    branch: str
    run_id: int
    attempt: int
    engine: str
    dispatcher: str
    cut: int
    expires_at: int
    mode: str
    requested: str
    scope: str
    manifest_sha256: str
    policy_sha256: str
    portfolio_head: str
    sqlite_sha256: str | None = None


@dataclass(frozen=True)
class ViewReceipt:
    """Index digest and run state from the authenticated consumer boundary."""
    source: SourceAuthority
    index_sha256: str
    view_commit: str
    run_status: str
    conclusion: str
    event: str


def require(ok, code="VIEW_INVALIDA"):
    if not ok:
        raise ValueError(code)


def digest(raw):
    return sha256(raw).hexdigest()


def measure(raw):
    return {"sha256": digest(raw), "bytes": len(raw)}


def hex_ok(value, n=64):
    return type(value) is str and re.fullmatch(rf"[0-9a-f]{{{n}}}", value) is not None


def clock(value):
    return type(value) is int and 0 <= value <= 253402300799


def valid_identity(a):
    require(type(a) is SourceAuthority and (a.repo, a.workflow, a.branch) == (REPO, WORKFLOW, "main"))
    require(all(type(x) is int and x > 0 for x in (a.run_id, a.attempt)) and a.attempt == 1)
    require(a.mode in ("FULL", "PULSE") and a.requested in (a.mode, "AUTO")
            and a.scope in ("PRIVADO", "SINTETICO_TESTE"))
    require(clock(a.cut) and clock(a.expires_at) and a.cut < a.expires_at)
    require(all(hex_ok(x, 40) for x in (a.engine, a.dispatcher, a.portfolio_head))
            and all(hex_ok(x) for x in (a.manifest_sha256, a.policy_sha256)))
    require(a.sqlite_sha256 is None or a.mode == "FULL" and hex_ok(a.sqlite_sha256))


def read_object(raw, cap):
    require(type(raw) is bytes and 0 < len(raw) <= cap, "VIEW_LIMITE")
    value = decode(raw)
    require(type(value) is dict)
    return value


def checked_sources(files, a, *, historical_finance=False):
    manifest_raw = files.get(MANIFEST)
    manifest = read_object(manifest_raw, MAX_MANIFEST_BYTES)
    require(digest(manifest_raw) == a.manifest_sha256 and canonical_bytes(manifest) == manifest_raw)
    rev = {"motor": a.engine, "workflow": a.dispatcher}
    revisions_valid(manifest["revisoes"])
    require(manifest["revisoes"] == rev and type(manifest["versao"]) is int and manifest["versao"] == 1
            and manifest["tipo"] == "entrega_incremental_v1" and type(manifest["run_id"]) is int
            and manifest["run_id"] == a.run_id and manifest["referencia_utc"] == utc_text(a.cut)
            and manifest["modo"] == a.mode and manifest["modo_solicitado"] == a.requested
            and type(manifest["status_coleta"]) is int and manifest["status_coleta"] == 0)
    name = FULL if a.mode == "FULL" else PULSE
    expected_names = set(FULL_FILES if a.mode == "FULL" else PULSE_FILES)
    allowed = expected_names | ({CONTEXT} if a.mode == "FULL" else set())
    entries = manifest["arquivos"]
    require(type(entries) is dict and expected_names <= entries.keys() <= allowed)
    # All supplied JSONs must be the exact manifested bytes; the original raw
    # archive/markdown are intentionally not required or opened by the projector.
    caps = {name: MAX_RADAR_BYTES if name == FULL else MAX_PULSE_BYTES,
            "kraken.json": MAX_RADAR_BYTES, "coinalyze.json": MAX_RADAR_BYTES,
            "carteira.json": MAX_RADAR_BYTES, CONTEXT: MAX_CONTEXT_BYTES}
    require(set(files) <= set(caps) | {MANIFEST, SQLITE})
    sources = {}
    for file, cap in caps.items():
        if file in entries:
            raw = files.get(file)
            sources[file] = read_object(raw, cap)
            require(entries[file] == measure(raw))
        else:
            require(file not in files)
    report = sources[name]
    require(report.get("referencia_utc") == utc_text(a.cut) and report.get("revisoes") == rev
            and (report.get("tipo") == "entrega_pulso_privado_v1") == (a.mode == "PULSE"))
    paper = sources["carteira.json"]
    require(canonical_bytes(paper) == canonical_bytes(report["carteira_simulada"]))
    integrity = paper.get("integridade_operacional", {})
    confirmed = manifest["estado_carteira"] == "CONFIRMADO" and paper_confirmed(paper, a.cut)
    historical = (historical_finance and a.mode == "FULL" and manifest["estado_carteira"] == "NAO_CONFIRMADO"
                  and integrity.get("estado") == "CONFIRMADO" and not paper_confirmed(paper, a.cut))
    require(integrity.get("commit") == a.portfolio_head and (confirmed or historical),
            "VIEW_CARTEIRA_NAO_CONFIRMADA")
    technical = report if a.mode == "FULL" else report["tecnico"]
    require(type(technical) is dict and technical.get("referencia_utc") == utc_text(a.cut)
            and set(technical["mercados"]) == set(MARKETS))
    for key, (exchange, pair) in MARKETS.items():
        market = technical["mercados"][key]
        require(market.get("exchange") == exchange and market.get("par") == pair)
    return manifest, sources, name, report, technical


def baseline_paths():
    return frozenset((FULL, "mercados", market, "periodos", period, *path)
                     for market in MARKETS for period in REPORT_PERIODS for path in DIAGNOSTIC_LEAVES) | {
        (FULL, "cobertura", field) for field in DIAGNOSTIC_COVERAGE
    }


BASELINE_PATHS = baseline_paths()


def grants_for(raw, a):
    return _read_policy(raw, a)[1]


def _read_policy(raw, a):
    policy = read_object(raw, MAX_INDEX)
    require(digest(raw) == a.policy_sha256 and canonical_bytes(policy) == raw
            and policy.keys() == {"version", "scope", "purpose", "grants"}
            and type(policy["version"]) is int and policy["version"] in (1, *analytics.ANALYTIC_VERSIONS) and policy["scope"] == a.scope
            and policy["purpose"] == "TRADER_PESSOAL_NAO_COMERCIAL" and type(policy["grants"]) is list)
    version, grants = policy["version"], {}
    extended = version in analytics.ANALYTIC_VERSIONS
    derived = version == analytics.DERIVED_VERSION
    require(not extended or a.mode == "FULL" and len(policy["grants"]) <= len(BASELINE_PATHS) + len(analytics.SPECS)
            and policy["grants"], "VIEW_SCHEMA")
    for grant in policy["grants"]:
        require(type(grant) is dict and grant.keys() == {"source", "path", "from_s", "until_s", "rights", "evidence"})
        require(type(grant["source"]) is str and type(grant["path"]) is list
                and all(type(x) is str and x for x in grant["path"]))
        key = (grant["source"], *grant["path"])
        require(analytics.SIGNALS not in key or derived and key in analytics.DERIVED_SPECS, "VIEW_SCHEMA")
        require(not derived or key not in analytics.WITHHELD_ORIGINS, "VIEW_SCHEMA")
        require(key not in grants and clock(grant["from_s"]) and clock(grant["until_s"])
                and grant["from_s"] < grant["until_s"] and hex_ok(grant["evidence"])
                and type(grant["rights"]) is dict and set(grant["rights"]) == set(RIGHTS)
                and all(type(x) is bool for x in grant["rights"].values()))
        require(not extended or (key in BASELINE_PATHS or key in analytics.SPECS or derived and key in analytics.DERIVED_SPECS)
                and not grant["rights"]["reuse"], "VIEW_SCHEMA")
        grants[key] = grant
    require(not extended or BASELINE_PATHS <= grants.keys(), "VIEW_SCHEMA")
    require(not derived or (analytics.SPECS.keys() - analytics.WITHHELD_ORIGINS) <= grants.keys(), "VIEW_SCHEMA")
    return version, grants


def analytic_projection(value, key, grants, cut, now, *, document=None, reader=False):
    """Only exact leaf or schema-checked composite grants. No inheritance."""
    tree, deadlines, paths, invalid = {}, [], [], False
    if key in grants:
        items = ((key, grants[key]),)
    else:
        items = ((k, grant) for k, grant in grants.items() if k[:len(key)] == key)
    for path, grant in items:
        if not authorized(grant, cut, now):
            continue
        relative = path[len(key):]
        # Virtual fields only exist in the candidate View. The manifested
        # report remains the sole producer input for their original records.
        virtual = path in analytics.DERIVED_SPECS
        if virtual and analytics.SIGNALS not in key:
            continue
        item = lookup(document, analytics.DERIVED_SPECS[path][0][1:]) if virtual and not reader else lookup(value, relative)
        if item is MISSING:
            continue
        if virtual or path in analytics.SPECS:
            select = analytics.select_derived if virtual else analytics.select
            item = select(path, item, cut, document=document, reader=reader)
            if item is analytics.ABSENT:
                invalid = True
                continue
        elif not diagnostic_leaf(path, item, cut):
            invalid = True
            continue
        if not relative:
            return item, grant["until_s"], False, [()]
        cursor = tree
        for segment in relative[:-1]:
            cursor = cursor.setdefault(segment, {})
        cursor[relative[-1]] = item
        deadlines.append(grant["until_s"])
        paths.append(relative)
    return (tree, min(deadlines), invalid, sorted(paths)) if deadlines else (MISSING, None, invalid, [])


def authorized(grant, cut, now, reused=False):
    return bool(grant and grant["from_s"] <= cut <= now < grant["until_s"]
                and all(grant["rights"][key] for key in RIGHTS if key != "reuse")
                and (not reused or grant["rights"]["reuse"]))


def expired(grants, key, cut, now, reused):
    return any(candidate[:len(key)] == key and grant["from_s"] <= cut < grant["until_s"] <= now
               and authorized(grant, cut, cut, reused)
               for candidate, grant in grants.items())


def selections(mode, version=1):
    """Stable groups; grants explicitly cover a whole named subtree or its descendants."""
    name = FULL if mode == "FULL" else PULSE
    prefix = () if mode == "FULL" else ("tecnico",)
    for field in FULL_FIELDS if mode == "FULL" else PULSE_FIELDS:
        yield ("report/" + field, name, (field,))
    if mode == "PULSE":
        for field in ("cobertura", "estado", "modulos_nao_avaliados", "configuracao_sha256", "escopo"):
            yield ("technical/" + field, name, prefix + (field,))
    for market in MARKETS:
        root = prefix + ("mercados", market)
        for field in MARKET_FIELDS:
            yield ("market/" + market + "/" + field, name, root + (field,))
        for period in REPORT_PERIODS:
            yield ("market/" + market + "/" + period, name, root + ("periodos", period))
    if version in analytics.ANALYTIC_VERSIONS:
        for asset in analytics.ASSETS:
            yield ("coinalyze/" + asset, "coinalyze.json", ("ativos", asset))
            yield ("kraken/" + asset, "kraken.json", ("mercados", analytics.SYMBOLS[asset]))
    else:
        for source in ("kraken.json", "coinalyze.json"):
            yield (source.removesuffix(".json"), source, ())
    for field in PORTFOLIO_FIELDS:
        yield ("portfolio/" + field, "carteira.json", (field,))
    yield ("context", CONTEXT, ())
    for kind in ("technical", "swing"):
        yield ("history/" + kind, SQLITE, (kind,))
    if version == analytics.DERIVED_VERSION:
        for market in MARKETS:
            for period in REPORT_PERIODS:
                yield ("derived/" + market + "/" + period, FULL,
                       ("mercados", market, "periodos", period, analytics.SIGNALS))


MISSING = object()


def lookup(value, path):
    for key in path:
        if type(value) is not dict or key not in value:
            return MISSING
        value = value[key]
    return value


def diagnostic_leaf(key, value, cut):
    if len(key) == 3 and key[:2] == (FULL,"cobertura") and key[-1] in DIAGNOSTIC_COVERAGE:
        expected = len(MARKETS)*len(REPORT_PERIODS)
        return type(value) is int and (value == expected if key[-1]=="esperados" else 0 <= value <= expected)
    if (len(key) < 6 or key[0:2] != (FULL,"mercados") or key[2] not in MARKETS or key[3] != "periodos"
            or key[4] not in REPORT_PERIODS or key[5:] not in DIAGNOSTIC_LEAVES):
        return True
    field = key[-1]
    enums = {
        "situacao": ("atualizado", "atrasado", "indisponível"),
        "qualidade_dados": ("CONFIRMADO", "FONTE INDISPONÍVEL", "DADOS INSUFICIENTES", "DADOS ATRASADOS"),
        "tendencia": ("indeterminada", "altista", "baixista", "lateralizada"),
    }
    if field in enums:
        return type(value) is str and value in enums[field]
    if field == "inicio_fechado_esperado_utc":
        return value == utc_text(period_boundary(cut,key[4],-1))
    if field == "fechados_consecutivos":
        return type(value) is int and value >= 0
    try:
        return (type(value) in (int,float) and isfinite(value)
                and (0 <= value <= 100 if field.startswith("rsi14") else value >= 0
                     if field in ("volume_relativo","atr14") else True))
    except OverflowError:
        return False


def project(value, key, grants, cut, now, inherited=None, *, reused=False):
    """Explicit whole-subtree grants or narrower child grants; no implicit grants."""
    grant = grants.get(key, inherited)
    if key in grants and (not authorized(grant, cut, now, reused) or not diagnostic_leaf(key,value,cut)):
        return MISSING, None
    allowed = authorized(grant, cut, now, reused)
    if type(value) is dict:
        out, deadlines = {}, []
        for child, item in sorted(value.items()):
            if child.casefold() in EXCLUDED:
                continue
            val, expiry = project(item, key + (child,), grants, cut, now, grant, reused=reused)
            if val is not MISSING:
                out[child] = val
                deadlines.append(expiry)
        if out or allowed:
            return out, min(deadlines + ([grant["until_s"]] if allowed else []))
    elif type(value) is list:
        # A list is a single authorized semantic field, not a set of independently
        # granted records. Preserve order and reject silent removal of list items.
        if allowed and not any(len(candidate)>len(key) and candidate[:len(key)]==key for candidate in grants):
            def clean(item):
                if type(item) is dict:
                    return {k: clean(v) for k, v in item.items() if k.casefold() not in EXCLUDED}
                if type(item) is list:
                    return [clean(v) for v in item]
                return item
            return clean(value), grant["until_s"]
    elif allowed:
        return value, grant["until_s"]
    return MISSING, None


def chunks(value, path, limit, label):
    raw = canonical_bytes({"section": label, "path": list(path), "value": value})
    if len(raw) <= limit:
        yield path, raw
        return
    if type(value) is dict and value:
        children = sorted(value.items())
    elif type(value) is list and value:
        children = enumerate(value)
    else:
        raise ValueError("VIEW_LIMITE")
    for key, item in children:
        yield from chunks(item, (*path, key), limit, label)


def history_rows(raw, a, report, kinds):
    require(type(raw) is bytes and 0 < len(raw) <= MAX_SQLITE and digest(raw) == a.sqlite_sha256)
    # Deserialize an independently measured snapshot into memory. No disk write,
    # new DB history, extension loading or update of the original SQLite.
    with closing(sqlite3.connect(":memory:")) as db:
        db.deserialize(raw)
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("PRAGMA query_only=ON")
        require(db.execute("PRAGMA quick_check(1)").fetchall() == [("ok",)])
        require(db.execute("SELECT name,type FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'").fetchall()
                == [("snapshots", "table")])
        def unpack(blob):
            require(type(blob) is bytes and len(blob) <= MAX_SNAPSHOT)
            obj = zlib.decompressobj()
            value = obj.decompress(blob, MAX_SNAPSHOT + 1)
            require(obj.eof and not obj.unused_data and not obj.unconsumed_tail and len(value) <= MAX_SNAPSHOT)
            return read_object(value, MAX_SNAPSHOT)
        cut = utc_text(a.cut)
        require([(r[1], r[2], r[5]) for r in db.execute("PRAGMA table_info(snapshots)")]
                == [("assinatura", "TEXT", 1), ("referencia", "TEXT", 2), ("dados", "BLOB", 0)])
        current = db.execute("SELECT assinatura,dados FROM snapshots WHERE referencia=? AND length(dados)<=? LIMIT 3",
                             (cut, MAX_SNAPSHOT)).fetchall()
        result = {}
        for kind in kinds:
            reference = (comparable_snapshot if kind == "technical" else swing_snapshot)(report)
            matches = [sig for sig, blob in current if canonical_bytes(unpack(blob)) == canonical_bytes(reference)]
            require(len(matches) == 1 and hex_ok(matches[0]))
            rows, size = [], 0
            for stamp, length, blob in db.execute("SELECT referencia,length(dados),CASE WHEN length(dados)<=? THEN dados ELSE NULL END "
                    "FROM snapshots WHERE assinatura=? AND referencia>=? AND referencia<=? ORDER BY referencia LIMIT ?",
                    (MAX_SNAPSHOT, matches[0], utc_text(max(0,a.cut-7*DAY)), cut, MAX_HISTORY+1)):
                require(len(rows) < MAX_HISTORY and 0 < length <= MAX_SNAPSHOT and epoch(stamp) <= a.cut
                        and (not rows or rows[-1]["referencia_utc"] < stamp))
                value = unpack(blob)
                size += len(canonical_bytes(value))
                require(size <= MAX_VIEW//2, "VIEW_LIMITE")
                rows.append({"referencia_utc": stamp, "data": value})
            require(rows and rows[-1]["referencia_utc"] == cut)
            result[kind] = {"signature": matches[0], "rows": rows}
        return result


def lineage(source, path, a, context):
    mixed = a.mode == "PULSE" and source == PULSE and (
        path[0] in ("contexto_estrategico_ref", "historico_referencia", "analitica_p04_referencia", "analitica_p04_carteira")
        or path[-1] in ("operacional", "evidencia_informacional", "niveis_referencia", "macro_observacao"))
    reused = a.mode == "PULSE" and (mixed or source == CONTEXT)
    cut = epoch(context["referencia_utc"]) if reused else a.cut
    return cut, reused


def context_metadata(context):
    """Keep only run bindings. Market context itself is an authorized section."""
    state = context["estado"]
    require(state in CONTEXT_STATES)
    if state == "INDISPONIVEL":
        return {"estado": state}
    origin = context["origem"]
    refs = ("run_id", "motor_sha", "workflow_sha", "radar_sha256")
    require(type(origin["run_id"]) is int and origin["run_id"] > 0
            and hex_ok(origin["motor_sha"], 40) and hex_ok(origin["workflow_sha"], 40)
            and hex_ok(origin["radar_sha256"]) and hex_ok(context["sha256"]))
    out = {"estado": state, "origem": {key: origin[key] for key in refs}, "sha256": context["sha256"]}
    for key in ("referencia_utc", "expira_em_utc"):
        out[key] = utc_text(epoch(context[key]))
    if state == "REFERENCIA_FULL":
        artifact = context["artefato_origem"]
        require(type(artifact["id"]) is int and artifact["id"] > 0 and hex_ok(artifact["sha256"]))
        out["artefato_origem"] = {"id": artifact["id"], "sha256": artifact["sha256"],
                                  "expira_em_utc": utc_text(epoch(artifact["expira_em_utc"]))}
    return out


def module_metadata(modules, cut):
    require(type(modules) is dict and modules.keys() == set(MODULE_NAMES))
    out = {}
    for name in MODULE_NAMES:
        row = modules[name]
        state, stamp = row["estado"], row["referencia_utc"]
        require(state in MODULE_STATES and (stamp is None or epoch(stamp) <= cut))
        out[name] = {"estado": state, "referencia_utc": utc_text(epoch(stamp)) if stamp is not None else None}
    return out


def pack_fragments(buckets, records, limit):
    """Bundle small sections by market/family, without changing their JSON values."""
    output = {}
    for fragments in buckets.values():
        page, used = [], len(b'{"items":[]}')
        def flush():
            if not page:
                return
            require(len(output) < 100000, "VIEW_LIMITE")
            name = f"parts/{len(output):05d}.json"
            body = b'{"items":[' + b','.join(raw for _, _, raw in page) + b']}'
            require(len(body) <= limit, "VIEW_LIMITE")
            output[name] = body
            for i, (label, rel, _) in enumerate(page):
                records[label]["parts"].append({"file": name, "item": i, "path": list(rel)})
        for item in fragments:
            cost = len(item[2]) + int(bool(page))
            if page and used+cost > limit:
                flush()
                page, used = [], len(b'{"items":[]}')
                cost = len(item[2])
            page.append(item)
            used += cost
        flush()
    return output


def section_bucket(label):
    family = label.split("/")
    return "/".join(family[:2]) if family[0] in ("market", "coinalyze", "kraken", "derived") else family[0]


def build_trader_view(files, *, identity, policy_bytes, now, settings, previous=None, part_limit=MAX_PART):
    """Return in-memory index and payload bytes; no I/O or changes to input files."""
    a = identity
    valid_identity(a)
    require(clock(now) and a.cut <= now < min(a.expires_at, a.cut+DAY) and type(part_limit) is int
            and 1024 <= part_limit <= MAX_PART)
    version, grants = _read_policy(policy_bytes, a)
    extended = version in analytics.ANALYTIC_VERSIONS
    manifest, sources, name, report, technical = checked_sources(files, a)
    expires = min(a.expires_at, a.cut+DAY)
    context = manifest["contexto"]
    if a.mode == "PULSE":
        # Existing selector is the authority for reuse; never refresh the old TTL.
        context_inputs(previous, a.cut, settings, a.engine, a.run_id)
        ref = report["contexto_estrategico_ref"]
        require(context["estado"] == "REFERENCIA_FULL" and context["motivo"] is None
                and canonical_bytes({k: v for k,v in context.items() if k not in ("estado", "motivo")}) == canonical_bytes(ref)
                and ref["origem"] == previous.origin and ref["sha256"] == digest(previous.context_raw)
                and ref["artefato_origem"] == {"id": previous.artifact_id, "sha256": previous.artifact_sha256,
                    "expira_em_utc": utc_text(previous.artifact_expires_at)})
        require(technical.get("contexto_estrategico_ref") == {k: v for k,v in ref.items() if k != "artefato_origem"})
        sources[CONTEXT] = decode(previous.context_raw)
        require(ref["referencia_utc"] == sources[CONTEXT]["referencia_utc"]
                and ref["expira_em_utc"] == sources[CONTEXT]["expira_em_utc"])
        expires = min(expires, epoch(ref["expira_em_utc"]), previous.artifact_expires_at)
    elif CONTEXT in sources:
        require(context["estado"] == "DISPONIVEL" and context["origem"]["run_id"] == a.run_id
                and context["origem"]["radar_sha256"] == digest(files[name])
                and context["origem"]["workflow_sha"] == a.dispatcher
                and context["sha256"] == digest(files[CONTEXT]))
        validated = validate_context(files[CONTEXT], expected_sha256=context["sha256"], expected_origin=context["origem"],
                                     as_of=a.cut, settings=settings, engine_sha=a.engine)
        require(all(validated[k] == context[k] for k in ("referencia_utc", "expira_em_utc")))
    else:
        require(context["estado"] == "INDISPONIVEL")
    require(now < expires, "VIEW_EXPIRADA")
    history_invalid = False
    kinds = [kind for kind in ("technical", "swing") if authorized(grants.get((SQLITE, kind)), a.cut, now)]
    if a.mode == "FULL" and kinds and SQLITE in files and a.sqlite_sha256:
        try:
            sources[SQLITE] = history_rows(files[SQLITE], a, report, kinds)
        except (ValueError, sqlite3.Error, zlib.error, AttributeError, KeyError, TypeError):
            sources[SQLITE] = {}
            history_invalid = True
    buckets, records, prepared, size, fragments = {}, {}, {}, 0, 0
    catalog = tuple(selections(a.mode, version))
    baseline_grants = {key: grants[key] for key in BASELINE_PATHS} if extended else grants
    passes = ((baseline_grants, True), (grants, False)) if extended else ((grants, False),)
    for current_grants, baseline in passes:
        for label, source, path in catalog:
            if baseline and path[-1:] == (analytics.SIGNALS,):
                continue
            if baseline and (source, *path[:1]) not in ((FULL, "mercados"), (FULL, "cobertura")):
                continue
            measurements = prepare_section(label, source, path, sources, a, context, current_grants,
                                           now, expires, part_limit, extended, history_invalid)
            entry, parts, added = measurements
            if baseline and entry["reason"] == "NA_LIMITE":
                raise ValueError("VIEW_LIMITE_BASE")
            if baseline and entry["state"] == "NA":
                continue
            old_entry, old_parts, old_size = prepared.get(label, (None, (), 0))
            if old_entry and entry["state"] == "NA":
                old_entry["limited"] = entry["reason"] == "NA_LIMITE"
                continue
            next_size, next_count = size - old_size + added, fragments - len(old_parts) + len(parts)
            if (next_size > (ANALYTIC_BYTES if extended else MAX_VIEW)
                    or extended and next_count > ANALYTIC_FRAGMENTS):
                require(not baseline, "VIEW_LIMITE_BASE")
                if old_entry:
                    old_entry["limited"] = True
                    continue
                entry = {"source": source, "path": list(path), "state": "NA", "reason": "NA_LIMITE"}
                parts, added = (), 0
            prepared[label] = entry, parts, added
            size, fragments = size - old_size + added, fragments - len(old_parts) + len(parts)
    for label, _, _ in catalog:
        entry, parts, _ = prepared[label]
        records[label] = entry
        if parts:
            buckets.setdefault((section_bucket(label), entry["valid_until"]), []).extend(
                (label, rel, raw) for rel, raw in parts)
    return assemble_view(a, files, manifest, context, expires, version, records, buckets, part_limit)


def prepare_section(label, source, path, sources, a, context, grants, now, expires, part_limit, extended, history_invalid):
    value = lookup(sources.get(source, MISSING), path)
    if path[-1:] == (analytics.SIGNALS,):
        key = (source, *path)
        granted = [origin for target, (origin, _, _) in analytics.DERIVED_SPECS.items()
                   if target[:-1] == key and authorized(grants.get(target), a.cut, now)]
        # A virtual section never reads a namesake in the legacy report.
        value = (MISSING if granted and all(lookup(sources.get(source, MISSING), origin[1:]) is MISSING
                                            for origin in granted) else {})
    entry = {"source": source, "path": list(path), "state": "NA", "reason": "NA_NAO_DISPONIVEL"}
    if value is MISSING:
        if source == SQLITE and history_invalid:
            entry["reason"] = "NA_SQLITE_INVALIDO"
        return entry, (), 0
    origin_cut, reused = lineage(source, path, a, context)
    if source == SQLITE:
        rows = value["rows"]
        origin_cut = epoch(rows[0]["referencia_utc"])
        reused = origin_cut < a.cut
    invalid = False
    if extended:
        selected, until, invalid, paths = analytic_projection(value, (source, *path), grants, origin_cut, now,
                                                              document=sources[source])
    else:
        selected, until = project(value, (source, *path), grants, origin_cut, now, reused=reused)
    if selected is MISSING or source == SQLITE and canonical_bytes(selected) != canonical_bytes(value):
        entry["reason"] = ("NA_VALIDACAO" if invalid else "NA_EXPIRADO"
                           if expired(grants, (source,*path), origin_cut, now, reused) else "NA_DIREITO_PENDENTE")
        return entry, (), 0
    deadline = min(expires, until)
    if source == CONTEXT:
        deadline = min(deadline, epoch(sources[CONTEXT]["expira_em_utc"]))
    if now >= deadline:
        entry["reason"] = "NA_EXPIRADO"
        return entry, (), 0
    try:
        parts = list(chunks(selected, (), part_limit-len(b'{"items":[]}'), label))
    except ValueError:
        entry["reason"] = "NA_LIMITE"
        return entry, (), 0
    added = sum(len(raw) for _, raw in parts)
    # One fragment is an upper bound on number of pages. The byte charge
    # includes worst-case envelope and delimiter costs, before packing.
    if extended:
        added += len(parts) * (len(b'{"items":[]}') + 1)
        entry.update(grant_paths=[list(path) for path in paths], limited=False)
    entry.update(state="DISPONIVEL", reason=None, origin_cut=origin_cut, valid_until=deadline,
                 reused=reused, projection="INTEGRAL" if canonical_bytes(selected) == canonical_bytes(value) else "PARCIAL",
                 value=measure(canonical_bytes(selected)), parts=[])
    return entry, parts, added


def assemble_view(a, files, manifest, context, expires, version, records, buckets, part_limit):
    output = pack_fragments(buckets, records, part_limit)
    public_context = context_metadata(context)
    coverage_label = "report/cobertura" if a.mode == "FULL" else "technical/cobertura"
    coverage = {key: records[coverage_label][key] for key in ("state", "reason")}
    coverage["section"] = coverage_label
    index = {"version": version, "identity": asdict(a), "scope": a.scope, "authorization_operational": False,
             "producer_status": "PROVISORIO", "valid_until": expires, "legacy_manifest": measure(files[MANIFEST]),
             "coverage": coverage, "context": public_context, "modules": module_metadata(manifest["modulos"], a.cut),
             "sections": records, "files": {k: measure(v) for k,v in output.items()}, "limitations": ["PROJECAO_AUTORIZADA_NAO_ARQUIVO_BRUTO",
                 "VERIFICACAO_FINANCEIRA_INDEPENDENTE_NECESSARIA", "HISTORICO_NAO_PROVA_RESTAURACAO_INDEPENDENTE",
                 "SEM_AUTORIZACAO_OPERACIONAL"]}
    # Compact entry point for ChatGPT. The detailed index is needed only for a
    # particular field or an independent integrity check, not for every turn.
    families = {}
    for label, entry in records.items():
        bucket = section_bucket(label)
        group = families.setdefault(bucket, {"available": 0, "partial": 0, "unavailable": {}, "pages": {}})
        if entry["state"] == "NA":
            reason = entry["reason"]
            group["unavailable"][reason] = group["unavailable"].get(reason, 0)+1
        else:
            group["available"] += 1
            group["partial"] += int(entry["projection"] == "PARCIAL")
            for part in entry["parts"]:
                group["pages"][part["file"]] = entry["valid_until"]
    for group in families.values():
        ranges = []
        for file, deadline in sorted(group.pop("pages").items()):
            number = int(file.split("/")[1].split(".")[0])
            if ranges and ranges[-1]["last"]+1 == number and ranges[-1]["valid_until"] == deadline:
                ranges[-1]["last"] = number
            else:
                ranges.append({"first": number, "last": number, "valid_until": deadline})
        group["page_ranges"] = ranges
    overview = canonical_bytes({"version": version, "identity": asdict(a), "producer_status": "PROVISORIO",
                "authorization_operational": False, "valid_until": expires, "coverage": index["coverage"],
                "context": public_context, "detailed_index": INDEX, "page_pattern": "parts/NNNNN.json", "families": families, "limitations": index["limitations"]})
    index["overview"] = measure(overview)
    raw = canonical_bytes(index)
    require(len(raw) <= MAX_INDEX and len(overview) <= MAX_PART
            and sum(map(len, output.values()))+len(raw)+len(overview) <= MAX_VIEW, "VIEW_LIMITE")
    return {OVERVIEW: overview, INDEX: raw, **output}


def restore(parts):
    """Reconstruct typed JSON trees from non-overlapping relative paths."""
    def node(items):
        if len(items) == 1 and not items[0][0]:
            return items[0][1]
        require(all(path for path, _ in items))
        groups = {}
        for path, val in items:
            head = path[0]
            require(type(head) in (int, str))
            groups.setdefault(head, []).append((path[1:], val))
        if all(type(k) is int for k in groups):
            require(set(groups) == set(range(len(groups))))
            return [node(groups[k]) for k in range(len(groups))]
        require(all(type(k) is str for k in groups))
        return {key: node(values) for key, values in groups.items()}
    return node(parts)


def read_sections(index_raw, read_part, *, receipt, policy_bytes, now, labels, fixture=False, transport_until=None):
    """Selectively verify requested groups; read_part is an authenticated byte reader.

    The ChatGPT connector integration is future work; this reference implementation
    can run at the producer or in a manual independent audit.
    """
    require(type(receipt) is ViewReceipt and type(fixture) is bool)
    a = receipt.source
    valid_identity(a)
    require(a.scope == ("SINTETICO_TESTE" if fixture else "PRIVADO") and hex_ok(receipt.view_commit, 40)
            and (receipt.run_status, receipt.conclusion, receipt.event) == ("completed", "success", "workflow_dispatch"))
    require(clock(now) and a.cut <= now < min(a.expires_at, a.cut+DAY))
    version, grants = _read_policy(policy_bytes, a)
    extended = version in analytics.ANALYTIC_VERSIONS
    index = read_object(index_raw, MAX_INDEX)
    require(hex_ok(receipt.index_sha256) and digest(index_raw) == receipt.index_sha256
            and canonical_bytes(index) == index_raw and canonical_bytes(index["identity"]) == canonical_bytes(asdict(a))
            and type(index["version"]) is int and index["version"] == version and index["scope"] == a.scope
            and index["authorization_operational"] is False and index["producer_status"] == "PROVISORIO"
            and clock(index["valid_until"]) and now < index["valid_until"] <= min(a.expires_at, a.cut+DAY)
            and index["legacy_manifest"]["sha256"] == a.manifest_sha256)
    catalog = {label: (source, path) for label, source, path in selections(a.mode, version)}
    require(set(index["sections"]) == set(catalog))
    limit = index["valid_until"]
    if extended and transport_until is not None:
        require(clock(transport_until) and now < transport_until <= limit)
        limit = transport_until
    if a.mode == "PULSE":
        require(index["context"]["estado"] == "REFERENCIA_FULL"
                and index["valid_until"] <= min(epoch(index["context"]["expira_em_utc"]),
                    epoch(index["context"]["artefato_origem"]["expira_em_utc"])))
    result, cache, total = {}, {}, 0
    for label in labels:
        require(label in catalog and label not in result)
        entry = index["sections"][label]
        source, path = catalog[label]
        require(entry["source"] == source and entry["path"] == list(path))
        if entry["state"] == "NA":
            if extended:
                require(entry.keys() == {"source", "path", "state", "reason"} and entry["reason"] in (
                    "NA_NAO_DISPONIVEL", "NA_SQLITE_INVALIDO", "NA_EXPIRADO", "NA_DIREITO_PENDENTE",
                    "NA_LIMITE", "NA_VALIDACAO"))
            result[label] = {"state": "NA", "reason": entry["reason"]}
            continue
        require(entry["state"] == "DISPONIVEL" and clock(entry["valid_until"]) and clock(entry["origin_cut"]))
        if not extended and now >= entry["valid_until"]:
            result[label] = {"state": "NA", "reason": "NA_EXPIRADO"}
            continue
        require(entry["valid_until"] <= index["valid_until"] and entry["origin_cut"] <= a.cut
                and type(entry["reused"]) is bool and entry["projection"] in ("INTEGRAL", "PARCIAL"))
        if source != SQLITE:
            origin_cut, reused = lineage(source, path, a, index["context"])
            require((origin_cut, reused) == (entry["origin_cut"], entry["reused"]))
        if source == CONTEXT or a.mode == "PULSE":
            require(entry["valid_until"] <= epoch(index["context"]["expira_em_utc"]))
        key = (source, *path)
        grant_time = a.cut if extended else now
        if extended:
            require(entry.keys() == {"source", "path", "state", "reason", "origin_cut", "valid_until",
                                     "reused", "projection", "value", "parts", "grant_paths", "limited"}
                    and entry["reason"] is None and type(entry["limited"]) is bool)
            claimed = entry["grant_paths"]
            require(type(claimed) is list and 0 < len(claimed) <= len(grants)
                    and all(type(p) is list and all(type(k) is str for k in p) for p in claimed))
            claimed = [tuple(p) for p in claimed]
            allowed = [grants.get((*key, *p)) for p in claimed]
            if (claimed != sorted(set(claimed)) or not all(authorized(g, a.cut, a.cut) for g in allowed)
                    or entry["valid_until"] != min(index["valid_until"], *(g["until_s"] for g in allowed))):
                result[label] = {"state": "NA", "reason": "NA_VALIDACAO"}
                continue
            if not any(authorized(g, a.cut, now) for g in allowed):
                result[label] = {"state": "NA", "reason": "NA_EXPIRADO"}
                continue
        else:
            require(any(candidate[:len(key)] == key and authorized(grant, entry["origin_cut"], now, entry["reused"])
                        for candidate, grant in grants.items()))
        parts, names = [], set()
        for part in entry["parts"]:
            file, item = part["file"], part["item"]
            require(type(file) is str and re.fullmatch(r"parts/[0-9]{5}\.json", file)
                    and type(item) is int and item >= 0 and (file,item) not in names)
            if file not in cache:
                info = index["files"][file]
                require(type(info["bytes"]) is int and 0 < info["bytes"] <= MAX_PART)
                raw = read_part(file)
                obj = read_object(raw, MAX_PART)
                require(measure(raw) == info and canonical_bytes(obj) == raw and obj.keys() == {"items"}
                        and type(obj["items"]) is list)
                cache[file] = obj["items"]
                total += len(raw)
                require(total <= MAX_VIEW)
            require(item < len(cache[file]))
            obj = cache[file][item]
            require(obj.keys() == {"section", "path", "value"} and obj["section"] == label and obj["path"] == part["path"])
            parts.append((tuple(obj["path"]), obj["value"]))
            names.add((file,item))
        require(bool(parts))
        value = restore(parts)
        require(measure(canonical_bytes(value)) == entry["value"])
        if source == SQLITE:
            require(a.mode == "FULL" and value["rows"] and epoch(value["rows"][0]["referencia_utc"]) == entry["origin_cut"]
                    and entry["reused"] == (entry["origin_cut"] < a.cut))
        projection, deadline = entry["projection"], entry["valid_until"]
        if extended:
            permitted, _, _, actual_paths = analytic_projection(value, key, grants, entry["origin_cut"], grant_time,
                                                               reader=True)
            if permitted is MISSING or actual_paths != claimed or canonical_bytes(permitted) != canonical_bytes(value):
                result[label] = {"state": "NA", "reason": "NA_VALIDACAO"}
                continue
            permitted, until, _, _ = analytic_projection(value, key, grants, entry["origin_cut"], now,
                                                         reader=True)
            if permitted is MISSING:
                result[label] = {"state": "NA", "reason": "NA_EXPIRADO"}
                continue
            if canonical_bytes(permitted) != canonical_bytes(value):
                value, projection = permitted, "PARCIAL"
                deadline = until
            deadline = min(limit, deadline)
            if now >= deadline:
                result[label] = {"state": "NA", "reason": "NA_EXPIRADO"}
                continue
        else:
            permitted, until = project(value, (source, *path), grants, entry["origin_cut"], now, reused=entry["reused"])
        require(permitted is not MISSING and canonical_bytes(permitted) == canonical_bytes(value)
                and deadline <= until)
        result[label] = {"state": "DISPONIVEL", "data": value, "origin_cut": entry["origin_cut"],
                         "valid_until": deadline, "projection": projection, "reused": entry["reused"]}
    return result
