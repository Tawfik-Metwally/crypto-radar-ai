"""Deterministic evidence planner. Actions are descriptions, never executions."""

import heapq
import json
import re

_FAMILIES = (
    "SOURCE", "SOURCE", "SOURCE", "SOURCE", "DERIVED", "DERIVED", "DERIVED", "DERIVED",
    "DERIVED", "DERIVED", "DERIVED", "DERIVED", "SOURCE", "SOURCE", "SOURCE",
    "EXTERNAL", "EXTERNAL", "DERIVED",
)
_HEX = re.compile(r"[a-fA-F0-9]{64}")
_ID = re.compile(r"[A-Za-z0-9_.:-]{1,100}")
_PENDING = ("CONSULTAR", "RECALCULAR", "RECALCULAR_CONDICIONAL")
_REFERENCE_POLICIES = ("ESTRATEGICO_V1", "SINTETICO_FIXTURE")
_DAY = 86400


def _int(value):
    return type(value) is int


def _text(value):
    return isinstance(value, str) and bool(value.strip()) and len(value) <= 256


def _id(value):
    return isinstance(value, str) and _ID.fullmatch(value) is not None


def _digest(value):
    return isinstance(value, str) and _HEX.fullmatch(value) is not None


def _graph(nodes):
    table, edge_count = {}, 0
    for node in nodes:
        if not isinstance(node, dict):
            raise ValueError("NO_INVALIDO")
        key, family, deps = (node.get(k) for k in ("id", "family", "deps"))
        if (not _id(key) or key in table or family not in tuple(f"D{i:02}" for i in range(1, 19))
                or node.get("kind") != _FAMILIES[int(family[1:]) - 1]
                or any(not _text(node.get(k)) for k in ("identity", "config_id", "method_id", "permission_scope_id"))
                or any(type(node.get(k)) is not bool for k in
                       ("required", "clock_sensitive", "consult_allowed", "reuse_allowed"))
                or node.get("expected_end") is not None and not _int(node["expected_end"])
                or not _int(node.get("cost")) or node["cost"] < 0 or not isinstance(deps, list)):
            raise ValueError("NO_INVALIDO")
        edge_count += len(deps)
        if edge_count > 1024:
            raise ValueError("LIMITE_ARESTAS")
        ids = set()
        for dep in deps:
            if (not isinstance(dep, dict) or not _id(dep.get("id"))
                    or type(dep.get("required")) is not bool or dep["id"] in ids):
                raise ValueError("ARESTAS_INVALIDAS")
            ids.add(dep["id"])
        table[key] = node
    for node in nodes:
        if any(dep["id"] not in table for dep in node["deps"]):
            raise ValueError("DEPENDENCIA_AUSENTE")
    needed = {key for key, node in table.items() if node["required"]}
    stack = list(needed)
    while stack:
        for dep in table[stack.pop()]["deps"]:
            if dep["required"] and dep["id"] not in needed:
                needed.add(dep["id"])
                stack.append(dep["id"])
    children = {key: [] for key in table}
    degrees = {key: len(node["deps"]) for key, node in table.items()}
    for key, node in table.items():
        for dep in node["deps"]:
            children[dep["id"]].append(key)
    todo = [(key not in needed, key) for key, degree in degrees.items() if not degree]
    heapq.heapify(todo)
    order = []
    while todo:
        _, key = heapq.heappop(todo)
        order.append(table[key])
        for child in children[key]:
            degrees[child] -= 1
            if not degrees[child]:
                heapq.heappush(todo, (child not in needed, child))
    if len(order) != len(nodes):
        raise ValueError("CICLO")
    return table, order


def _validate(node, record, market_cut, decision_cut, reuse):
    if record is None:
        return "AUSENTE", None, False
    if (record.get("kind") not in ("CURRENT", "REFERENCE")
            or any(node[k] != record.get(k) for k in ("identity", "config_id", "method_id", "permission_scope_id"))
            or record.get("integrity_ok") is not True or not _digest(record.get("input_digest"))
            or not _id(record.get("origin_id"))):
        return "INTEGRIDADE_OU_IDENTIDADE", None, True
    if (record.get("rights_use") is not True
            or record["kind"] == "REFERENCE" and reuse
            and (not node["reuse_allowed"] or record.get("rights_reuse") is not True)):
        return "DIREITO_PENDENTE", None, True
    if record["kind"] == "REFERENCE" and not reuse:
        return "REFERENCIA_DESABILITADA", None, False
    reference_policy = record.get("reference_policy") if record["kind"] == "REFERENCE" else None
    if record["kind"] == "REFERENCE" and (
            reference_policy not in _REFERENCE_POLICIES or node.get("reference_policy") != reference_policy):
        return "POLITICA_REFERENCIA_INVALIDA", None, True
    known, observed, expiry, origin, clock = (record.get(k) for k in
                                                  ("known_at", "observed_at", "valid_until", "as_of_origin", "clock_cut"))
    if (not all(map(_int, (known, expiry, origin, clock))) or known > decision_cut
            or (observed is not None and (not _int(observed) or observed > known))
            or origin > market_cut or clock > decision_cut
            or record["kind"] == "CURRENT" and origin != market_cut):
        return "NA_CAUSALIDADE", None, False
    if reference_policy == "ESTRATEGICO_V1":
        expiry = min(expiry, origin + _DAY, (origin // _DAY + 1) * _DAY)
    if expiry <= decision_cut:
        return "EXPIRADO", None, False
    if node["clock_sensitive"] and clock != decision_cut:
        return "RELOGIO_ALTERADO", None, False
    end = record.get("closed_end")
    if ((end is not None and (not _int(end) or end > market_cut))
            or (node["expected_end"] is not None and end != node["expected_end"])):
        return "FECHAMENTO_INCOMPATIVEL", None, False
    if record.get("revision_current") is not True or record.get("sufficient") is not True:
        return "REVISAO_OU_INSUFICIENCIA", None, False
    return None, expiry, False


def _accept(row, record, action, expiry):
    row.update(acao=action, estado="EVIDENCIA_VALIDA", motivo=None, origem=record["origin_id"],
               valid_until=expiry, known_at=record["known_at"], input_digest=record["input_digest"],
               evidence_kind=record["kind"], as_of_origin=record["as_of_origin"],
               reference_policy=record.get("reference_policy") if record["kind"] == "REFERENCE" else None)


def plan(nodes, evidence, *, mode, reuse, market_cut, decision_cut, budget):
    """Topologically plan a decision against immutable evidence and a residual budget."""
    if (not isinstance(nodes, (list, tuple)) or len(nodes) > 256
            or not isinstance(evidence, (list, tuple)) or len(evidence) > 256
            or mode not in ("FULL", "AUTO") or type(reuse) is not bool
            or not all(map(_int, (market_cut, decision_cut, budget))) or market_cut > decision_cut or budget < 0):
        raise ValueError("PARAMETROS_PLANO")
    table, order = _graph(nodes)
    trusted = {}
    for record in evidence:
        key = record.get("node_id") if isinstance(record, dict) else None
        if not _id(key) or key not in table or key in trusted:
            raise ValueError("EVIDENCIA_INVALIDA")
        trusted[key] = record
    effective = "AUTO" if mode == "AUTO" and reuse else "FULL"
    remaining, results = budget, {}
    for node in order:
        key = node["id"]
        dependency = [
            {"id": dep["id"], "required": dep["required"], "estado": results[dep["id"]]["estado"],
             "acao": results[dep["id"]]["acao"], "digest": results[dep["id"]]["input_digest"]}
            for dep in sorted(node["deps"], key=lambda d: d["id"])
        ]
        signature = [{"id": dep["id"], "evidencia": dep["digest"] or dep["estado"]} for dep in dependency]
        row = {"id": key, "family": node["family"], "acao": "INDISPONIVEL", "motivo": None,
               "origem": None, "valid_until": None, "known_at": None, "decision_cut": decision_cut,
               "evidence_kind": None, "as_of_origin": None, "market_cut": market_cut, "reference_policy": None,
               "input_digest": None, "input_signature": signature, "cost_reserved": 0,
               "dependencias": dependency, "estado": "NA"}
        record = trusted.get(key)
        if node["family"] == "D16" and record is not None and record.get("kind") == "REFERENCE":
            row.update(acao="EXTERNO", estado="BLOQUEADO", motivo="REFERENCIA_CARTEIRA_PROIBIDA")
            results[key] = row
            continue
        ignore_reference = record is not None and record.get("kind") == "REFERENCE" and effective == "FULL"
        cause, expiry, hard = _validate(node, None if ignore_reference else record,
                                        market_cut, decision_cut, effective == "AUTO")
        required_deps = [dep for dep in dependency if dep["required"]]
        # Pending work has no consumable evidence. Required missing and hard failures
        # take precedence over a planned acquisition or recalculation.
        failed_deps = [dep for dep in required_deps if dep["estado"] != "EVIDENCIA_VALIDA"]
        blocked_dep = any(dep["estado"] == "BLOQUEADO" for dep in failed_deps)
        if node["kind"] == "EXTERNAL":
            if hard or blocked_dep:
                row.update(acao="EXTERNO", motivo=cause if hard else "DEPENDENCIA_BLOQUEADA", estado="BLOQUEADO")
            elif not cause and not failed_deps:
                _accept(row, record, "EXTERNO", expiry)
            else:
                row.update(acao="EXTERNO", motivo=cause or "NA_DEPENDENCIA")
        elif hard or blocked_dep:
            row.update(acao="BLOQUEADO", estado="BLOQUEADO", motivo=cause if hard else "DEPENDENCIA_BLOQUEADA")
        elif node["kind"] == "SOURCE":
            if not cause and effective == "AUTO" and not failed_deps:
                _accept(row, record, "REUTILIZAR" if record["kind"] == "REFERENCE" else "MANTER_ATUAL", expiry)
            elif any(dep["acao"] not in _PENDING for dep in failed_deps):
                row.update(motivo="NA_DEPENDENCIA")
            elif not node["consult_allowed"]:
                row.update(motivo=cause or "CONSULTA_NAO_PERMITIDA")
            elif remaining < node["cost"]:
                row.update(motivo="NA_ORCAMENTO")
            else:
                remaining -= node["cost"]
                row.update(acao="CONSULTAR", estado="PLANEJADO", motivo=cause or "FULL",
                           cost_reserved=node["cost"])
        elif any(dep["acao"] not in _PENDING for dep in failed_deps):
            row.update(acao="NA_DEPENDENCIA", motivo="NA_DEPENDENCIA")
        elif failed_deps:
            row.update(acao="RECALCULAR_CONDICIONAL", estado="PLANEJADO", motivo="DEPENDENCIA_PLANEJADA")
        elif (node["family"] != "D18" and not cause and record.get("input_signature") == signature
              and not any(dep["acao"] in _PENDING for dep in dependency)):
            limits = [results[dep["id"]]["valid_until"] for dep in dependency if dep["estado"] == "EVIDENCIA_VALIDA"]
            _accept(row, record, "MANTER_RESULTADO_VALIDADO", min(expiry, *limits) if limits else expiry)
        else:
            row.update(acao="RECALCULAR", estado="PLANEJADO",
                       motivo=cause or "ASSINATURA_OU_SUFICIENCIA_PLANEJADA")
        results[key] = row
    out = {"versao": 1, "modo_solicitado": mode, "modo_planejado": effective,
           "budget": {"inicial": budget, "usado": budget - remaining, "restante": remaining},
           "nos": list(results.values())}
    if len(json.dumps(out, allow_nan=False, sort_keys=True, separators=(",", ":")).encode()) > 256 * 1024:
        raise ValueError("LIMITE_PLANO")
    return out


def revalidate(record, *, consumption_cut):
    """Check expiry and causality of a previously validated planner record."""
    if not isinstance(record, dict) or not _int(consumption_cut):
        raise ValueError("PARAMETROS_CONSUMO")
    known, decision, expiry = (record.get(k) for k in ("known_at", "decision_cut", "valid_until"))
    d16 = record.get("family") == "D16"
    origin, market_cut = (record.get(k) for k in ("as_of_origin", "market_cut"))
    if d16 and record.get("evidence_kind") == "REFERENCE":
        reason = "REFERENCIA_CARTEIRA_PROIBIDA"
    elif (record.get("estado") != "EVIDENCIA_VALIDA"
            or record.get("acao") not in ("REUTILIZAR", "MANTER_ATUAL", "MANTER_RESULTADO_VALIDADO", "EXTERNO")
            or not _digest(record.get("input_digest")) or not _id(record.get("origem"))
            or not all(map(_int, (known, decision, expiry)))
            or d16 and (record.get("evidence_kind") != "CURRENT" or not _int(origin)
                        or not _int(market_cut) or origin != market_cut)):
        reason = "EVIDENCIA_NAO_VALIDADA"
    elif not known <= decision <= consumption_cut:
        reason = "NA_CAUSALIDADE"
    elif consumption_cut >= expiry:
        reason = "EXPIRADO"
    else:
        reason = None
    return {"estado": "EVIDENCIA_VALIDA" if reason is None else "NA", "motivo": reason,
            "valid_until": expiry if _int(expiry) else None}
