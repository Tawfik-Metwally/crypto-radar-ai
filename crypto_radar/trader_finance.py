"""Closed, opt-in financial projection for the existing private Trader View."""
from dataclasses import asdict
from math import isfinite

from . import trader_geometry as geometry, trader_view as view
from .market import utc_text
from .paper_gate import validate_guard
from .paper_integrity import strict_load
from .paper_limit import TERMINALS, risk_summary, validate_limit_instruction
from .providers.portfolio_spot import PREFERRED_MARKETS
from .strategic_context import canonical_bytes, epoch

PATH = "financeiro_seletivo.json"
CAP = 16 * 1024
EVIDENCE = "a123160319eeac32b3e678b094d7fb245b417cfb"
EVIDENCE_BLOB = "4eb53cc4b682a93c0d35e4fa9cd16699e0ae5421"
SCALARS = frozenset("""versao referencia_utc estado_dados capital_inicial_usd caixa_usd
    caixa_reservado_usd caixa_disponivel_usd patrimonio_usd exposicao_usd resultado_nao_realizado_usd
    realizado_usd retorno_pct drawdown_max_pct taxas_usd pico_patrimonio_usd""".split())
RISK = frozenset("""risco_aberto_usd risco_reservado_usd risco_agregado_usd risco_agregado_pct
    limite_individual_pct limite_agregado_pct""".split())
POSITION = frozenset("exposicao_usd resultado_nao_realizado_usd risco_ate_stop_usd".split())
ORDER = frozenset(("estado", "reserva_usd"))
RECEIPT = frozenset("estado commit snapshot provas_estado comentarios_count alerta_capacidade".split())
STATES = frozenset(("ATUALIZADO", "COBERTURA INCOMPLETA"))
TEMPORAL = frozenset(("VERIFICADO", "BLOQUEADO", "DEGRADADO"))
SNAPSHOT = frozenset(("account", "ledger", "checkpoint", "guard"))
# Restrict the candidate to preferred markets. A legacy or unknown market
# anywhere in the state provenance closes the projection, including aggregates.
PROVENANCE = dict(state="PAPER_V3_USD", prices="BITSTAMP_BINANCE_SPOT_1M",
                  fx="BITSTAMP_USDTUSD_1M_IF_USED", costs="PAPER_POLICY_PINNED")
AUTHORITY = dict(source="carteira.json", purpose="TRADER_PESSOAL_NAO_COMERCIAL",
                 retention="GIT_PRIVADO_HISTORICO", ai_analysis=True, reuse=False,
                 evidence=EVIDENCE, evidence_blob=EVIDENCE_BLOB)
GRANTS = tuple(sorted(
    [(key,) for key in SCALARS] + [("risco_operacional", key) for key in RISK]
    + [("posicoes", market, key) for market in PREFERRED_MARKETS for key in POSITION]
    + [("ordens_limite", key) for key in ORDER]
    + [("integridade_operacional", key) for key in RECEIPT]
    + [("integridade_operacional", "temporal", "state")]))
POLICY_SHA256 = view.digest(canonical_bytes(dict(AUTHORITY, paths=[list(path) for path in GRANTS], provenance=PROVENANCE)))


# V2 adds own order metadata only. No quoted price, user ID, decision text,
# position quantity or fill is disclosed. V1 remains readable byte for byte.
ORDER_METADATA = frozenset(("market", "expires_utc", "fee_pct", "slippage_bps"))
V2_POLICY_SHA256 = view.digest(canonical_bytes({
    "base": POLICY_SHA256, "source": "PAPER_V3_OWN_INSTRUCTION",
    "order_fields": sorted(ORDER_METADATA), "positions": "BASE_ONLY", "reuse": False,
}))


def projection_policy(version, authority=None):
    require(type(version) is int and version in (1, 2, 3), "FINANCE_VERSION")
    if version == 3:
        require(type(authority) is tuple and len(authority) == 2 and view.hex_ok(authority[0], 40)
                and view.clock(authority[1]), "FINANCE_AUTHORITY")
        return geometry.policy_digest(V2_POLICY_SHA256, *authority)
    require(authority is None, "FINANCE_AUTHORITY")
    return POLICY_SHA256 if version == 1 else V2_POLICY_SHA256


def require(ok, code="FINANCE_SCHEMA"):
    view.require(ok, code)


def number(value):
    return (type(value) is int and abs(value) < 2**53
            or type(value) is float and isfinite(value))


def market_ok(decision):
    return type(decision) is dict and decision.get("mercado") in PREFERRED_MARKETS


def fields(source, names):
    require(type(source) is dict and names <= source.keys())
    return {key: source[key] for key in names}


def book_fields(book, version=1):
    require(type(version) is int and version in (1, 2), "FINANCE_VERSION")
    # Audit provenance without serializing histories, marks, prices, order IDs,
    # FX or decisions. Cap traversal before projection; omission is fail-closed.
    for journal in ("decisoes_processadas", "operacoes_encerradas"):
        rows = book[journal]
        require(type(rows) is list and len(rows) <= 4096, "FINANCE_LIMIT")
        require(all(type(row) is dict and market_ok(row.get("decisao")) for row in rows),
                "FINANCE_PROVENANCE")
    require(set(book["marcacoes_usd"]) <= set(PREFERRED_MARKETS), "FINANCE_PROVENANCE")
    positions = book["posicoes"]
    require(type(positions) is dict and set(positions) <= set(PREFERRED_MARKETS)
            and all(market_ok(row["decisao"]) and row["decisao"]["mercado"] == market
                    for market, row in positions.items()), "FINANCE_PROVENANCE")
    orders = book["ordens_limite"]
    require(type(orders) is dict and len(orders) <= 128, "FINANCE_LIMIT")
    require(all(market_ok(row.get("decisao")) for row in orders.values()), "FINANCE_PROVENANCE")
    # Only a local ordinal in original accepted order order. No user text,
    # hashes of IDs or arbitrary JSON keys cross the transport.
    rows = sorted(orders.values(), key=lambda row: row["indice_adicional"])
    projected_orders = []
    for row in rows:
        item = fields(row, ORDER)
        if version == 2:
            decision = row["decisao"]
            # Cancel/terminal instructions are not a source of active settings.
            item["market"] = decision["mercado"]
            item.update(expires_utc=None, fee_pct=None, slippage_bps=None)
            if item["estado"] == "PENDENTE":
                validate_limit_instruction(decision, PREFERRED_MARKETS)
                item.update(expires_utc=decision["expira_utc"], fee_pct=decision["taxa_pct"],
                            slippage_bps=decision["slippage_bps"])
        projected_orders.append(item)
    return dict(state=fields(book, SCALARS),
                positions={key: fields(row, POSITION) for key, row in positions.items()},
                orders=projected_orders)


def receipt_fields(receipt):
    return dict(fields(receipt, RECEIPT), temporal=fields(receipt["temporal"], {"state"}))


def check_values(data, a, version=1):
    require(type(data) is dict and data.keys() == {"state","positions","orders","risk","receipt"})
    s, p, o, r, c = (data[k] for k in ("state","positions","orders","risk","receipt"))
    require(type(s) is dict and s.keys() == SCALARS and type(s["versao"]) is int and s["versao"] == 3
            and s["estado_dados"] in STATES and utc_text(epoch(s["referencia_utc"])) == s["referencia_utc"]
            and epoch(s["referencia_utc"]) <= a.cut
            and (s["estado_dados"] != "ATUALIZADO" or epoch(s["referencia_utc"]) == a.cut-a.cut%60)
            and all(number(s[k]) for k in SCALARS-{"versao","estado_dados","referencia_utc"}))
    require(type(p) is dict and p.keys() <= set(PREFERRED_MARKETS)
            and all(type(row) is dict and row.keys() == POSITION and all(map(number,row.values()))
                    for row in p.values()))
    order_keys = ORDER if version == 1 else ORDER | ORDER_METADATA
    require(type(o) is list and len(o) <= 128
            and all(type(row) is dict and row.keys() == order_keys and row["estado"] in TERMINALS|{"PENDENTE"}
                    and number(row["reserva_usd"]) and row["reserva_usd"] >= 0
                    and (row["estado"] == "PENDENTE" or row["reserva_usd"] == 0) for row in o))
    if version == 2:
        for row in o:
            require(row["market"] in PREFERRED_MARKETS)
            if row["estado"] != "PENDENTE":
                require(all(row[key] is None for key in ORDER_METADATA - {"market"}))
                continue
            expires = epoch(row["expires_utc"])
            require(row["market"] in PREFERRED_MARKETS and expires % 60 == 0
                    and utc_text(expires) == row["expires_utc"]
                    and (row["estado"] != "PENDENTE" or expires > epoch(s["referencia_utc"]))
                    and number(row["fee_pct"]) and 0 <= row["fee_pct"] < 100
                    and number(row["slippage_bps"]) and 0 <= row["slippage_bps"] < 1000)
    require(type(r) is dict and r.keys() == RISK and all(
        (k == "risco_agregado_pct" and v is None and s["patrimonio_usd"] <= 0)
        or (number(v) and v >= 0) for k,v in r.items()))
    require(type(c) is dict and c.keys() == RECEIPT|{"temporal"} and c["estado"] == "CONFIRMADO"
            and c["commit"] == a.portfolio_head and view.hex_ok(c["snapshot"],40)
            and c["provas_estado"] in ("OK","BLOCKED","DEGRADED")
            and type(c["comentarios_count"]) is int and 0 <= c["comentarios_count"] <= 300
            and type(c["alerta_capacidade"]) is bool and c["alerta_capacidade"] == (c["comentarios_count"] >= 250)
            and type(c["temporal"]) is dict and c["temporal"].keys() == {"state"}
            and c["temporal"]["state"] in TEMPORAL)


def valid_measure(row, cap):
    return (type(row) is dict and row.keys() == {"bytes","sha256"} and view.hex_ok(row["sha256"])
            and type(row["bytes"]) is int and 0 < row["bytes"] <= cap)


def stage(files, a, now, anchor_member, pre_head, *, version=1, authority=None, limit_policy=None):
    """Use manifested, checked original inputs. No reads or market callbacks."""
    view.valid_identity(a)
    require(a.mode == "FULL" and a.cut <= now < a.expires_at and anchor_member is not None, "FINANCE_BINDING")
    policy = projection_policy(version, authority)
    manifest, sources, _, report, _ = view.checked_sources(files, a, historical_finance=version == 3)
    base_version = min(version, 2)
    paper = sources["carteira.json"]
    member = view.measure(files["carteira.json"])
    require(member == anchor_member == manifest["arquivos"]["carteira.json"], "FINANCE_MEMBER")
    data = dict(book_fields(paper, base_version), risk=fields(paper["risco_operacional"], RISK),
                receipt=receipt_fields(paper["integridade_operacional"]))
    check_values(data, a, base_version)
    require(data["receipt"]["snapshot"] == pre_head, "FINANCE_REFS")
    extension = {}
    if version == 3:
        require(manifest["estado_carteira"] != "NAO_CONFIRMADO"
                or not geometry.current_finance(data["state"], data["receipt"], a.cut), "FINANCE_GEOMETRY")
        value = geometry.project(report, paper, a, *authority, limit_policy)
        geometry.validate(value, a, data)
        extension["geometry"] = value
    raw = canonical_bytes(dict(version=version, authorization_operational=False, identity=asdict(a),
                              policy_sha256=policy, provenance=PROVENANCE, member=member,
                              manifest=view.measure(files[view.MANIFEST]), data=data, **extension))
    require(len(raw) <= CAP, "FINANCE_LIMIT")
    return raw


def validate(raw, a):
    doc = view.read_object(raw, CAP)
    version = doc.get("version")
    extra = {"geometry"} if version == 3 else set()
    extension = doc.get("geometry")
    require(canonical_bytes(doc) == raw and doc.keys() ==
            {"version","authorization_operational","identity","policy_sha256","provenance","member","manifest","data"} | extra
            and type(version) is int and version in (1, 2, 3) and doc["authorization_operational"] is False
            and doc["identity"] == asdict(a) and a.mode == "FULL"
            and (version != 3 or type(extension) is dict)
            and doc["policy_sha256"] == projection_policy(version, (extension.get("evidence"), extension.get("from_s"))
                                                           if version == 3 else None)
            and doc["provenance"] == PROVENANCE and valid_measure(doc["member"],view.MAX_RADAR_BYTES)
            and valid_measure(doc["manifest"],view.MAX_MANIFEST_BYTES)
            and doc["manifest"]["sha256"] == a.manifest_sha256, "FINANCE_BINDING")
    check_values(doc["data"], a, min(version, 2))
    if version == 3:
        geometry.validate(extension, a, doc["data"])
    return doc


def compare_fixture(raw, a, snapshots, bindings, *, now, policy, limit_policy, markets, anchor, migration):
    """Independent fixture verifier. Caller must obtain real bindings separately in a future gate."""
    require(a.scope == "SINTETICO_TESTE" and a.cut <= now < min(a.expires_at, bindings["expires"]),
            "FINANCE_FIXTURE")
    doc = validate(raw, a)
    require(bindings["identity"] == asdict(a) and bindings["measurement"] == view.measure(raw)
            and bindings["manifest"] == doc["manifest"] and bindings["member"] == doc["member"], "FINANCE_BINDING")
    states = {}
    for side, head in (("pre", doc["data"]["receipt"]["snapshot"]), ("post", a.portfolio_head)):
        ref, files = snapshots[side]
        require(ref == head == bindings[side]["ref"] and files.keys() == SNAPSHOT
                and {k: view.measure(v) for k,v in files.items()} == bindings[side]["files"], "FINANCE_REFS")
        states[side] = validate_guard(strict_load(files["guard"]), policy=policy, limit_policy=limit_policy,
            expected_anchor_digest=anchor, expected_migration_digest=migration, markets=markets,
            account_raw=files["account"], decisions_raw=files["ledger"], checkpoint_raw=files["checkpoint"])[2]
    data = doc["data"]
    require(canonical_bytes(book_fields(states["post"], min(doc["version"], 2))) == canonical_bytes(
        {k: data[k] for k in ("state","positions","orders")}), "FINANCE_STATE")
    compare_owned(doc, states["post"])
    require(canonical_bytes(risk_summary(states["post"],limit_policy)) == canonical_bytes(data["risk"]),
            "FINANCE_RISK")
    require(canonical_bytes(bindings["receipt"]) == canonical_bytes(data["receipt"]), "FINANCE_RECEIPT")
    return dict(A_prime="PASS_FIXTURE", A1="NA_ZIP_BYTES", A3="NA_CONTEMPORANEOUS",
                B="NA_MOTOR_INPUTS", C="NA_ANALYTICAL_EQUIVALENCE", D="NA_HOST_INDEPENDENTE",
                authorization_operational=False)

ANCHOR_PREFIX = "RADAR_FINANCE_ANCHOR_V1 "


def anchor_line(identity, manifest, member, pre, *, version=1, authority=None):
    require(valid_measure(manifest, view.MAX_MANIFEST_BYTES) and valid_measure(member, view.MAX_RADAR_BYTES)
            and view.hex_ok(pre, 40) and identity["manifest_sha256"] == manifest["sha256"], "FINANCE_ANCHOR")
    policy = projection_policy(version, authority)
    require(authority is None or authority[1] <= identity["cut"], "FINANCE_AUTHORITY")
    payload = dict(version=1, identity=identity, pre=pre, manifest=manifest, member=member,
                   policy_sha256=policy)
    line = ANCHOR_PREFIX + canonical_bytes(payload).decode("ascii")
    require(len(line) <= 2048, "FINANCE_ANCHOR")
    return line


def compare_owned(doc, state):
    if doc["version"] == 3:
        require(state["referencia_utc"] == doc["data"]["state"]["referencia_utc"], "FINANCE_STATE")
        expected = geometry.own_book(state, doc["data"]["receipt"])
        require(canonical_bytes(expected) == canonical_bytes({k: doc["geometry"][k] for k in expected}),
                "FINANCE_STATE")


def compare_official(doc, a, files, *, policy, limit_policy, markets, anchor, migration, before):
    """Called only by a reconciled read-only diagnostic, with exact official bytes."""
    require(a.scope == "PRIVADO" and files.keys() == SNAPSHOT, "FINANCE_OFFICIAL")
    state = validate_guard(strict_load(files["guard"]), policy=policy, limit_policy=limit_policy,
        expected_anchor_digest=anchor, expected_migration_digest=migration, markets=markets,
        account_raw=files["account"], decisions_raw=files["ledger"], checkpoint_raw=files["checkpoint"])[2]
    data = doc["data"]
    require(data["receipt"]["snapshot"] == before, "FINANCE_REFS")
    require(canonical_bytes(book_fields(state, min(doc["version"], 2))) == canonical_bytes(
        {k:data[k] for k in ("state","positions","orders")}), "FINANCE_STATE")
    compare_owned(doc, state)
    require(canonical_bytes(risk_summary(state,limit_policy)) == canonical_bytes(data["risk"]), "FINANCE_RISK")


def seal(raw, a, receipt_raw, now):
    """After upload: bind the staged projection to the existing official receipt."""
    from .trader_transport import canonical_object, MAX_RECEIPT, RADAR
    validate(raw, a)
    receipt = canonical_object(receipt_raw, MAX_RECEIPT)
    require(receipt["identity"] == asdict(a) and receipt["status"] == "PROVISORIO"
            and a.cut <= now < receipt["valid_until"], "FINANCE_RECEIPT")
    bound = dict(view.read_object(raw, CAP), artifact=receipt["artifacts"][RADAR],
                 index=receipt["index"], valid_until=receipt["valid_until"])
    out = canonical_bytes(bound)
    require(len(out) <= CAP, "FINANCE_LIMIT")
    return out


def open_sealed(raw, a, receipt, now):
    from .trader_transport import RADAR
    doc = view.read_object(raw, CAP)
    require(canonical_bytes(doc) == raw and doc.get("artifact") == receipt["artifacts"][RADAR]
            and doc.get("index") == receipt["index"] and doc.get("valid_until") == receipt["valid_until"]
            and view.clock(doc.get("valid_until")) and a.cut <= now < doc["valid_until"], "FINANCE_RECEIPT")
    projection = canonical_bytes({k:v for k,v in doc.items() if k not in ("artifact","index","valid_until")})
    return validate(projection, a)

