"""Project only the diagnostic fields that may leave the F5 runtime."""
from math import isfinite
from re import fullmatch

from .f5_complement import _UNITS as L6, technical_context
from .f5_integration import quality_checked
from .f5_private import _QUALITY_CAP, _SERIES_CAP, _digest, _epoch, _exact, _identity
from .f5_runtime_policy import CATALOG, authorized, digest_format
from .f5_technical import _UNITS as L1, technical_snapshot
from .market import period_boundary
from .strategic_context import canonical_bytes

TTL = 86400
NA = frozenset(("NA_DIREITO_PENDENTE", "NA_NAO_COLETADO", "NA_FONTE", "NA_CONFLITO", "NA_LIMITE",
                "NA_INVALIDO", "NA_COBERTURA", "NA_LACUNA", "NA_CAUSALIDADE", "NA_PRECISAO_L6",
                "NA_MODULO_L1", "NA_MODULO_L6", "NA_MODULO_Q1", "NA_NAO_APLICAVEL",
                "NA_AQUECIMENTO", "NA_NUMERICO", "NA_TR_ZERO", "NA_SIGMA_ZERO", "NA_ATRASO",
                "NA_AUSENTE", "NA_DOMINIO"))
RELATIONS = frozenset(("ACIMA", "ABAIXO", "DENTRO", "LIMITE_UNICO", "LIMITE_SUPERIOR", "LIMITE_INFERIOR"))
MODULES = dict.fromkeys(("L3", "L4", "L5", "MS08", "D16", "historico", "coinalyze", "kraken"),
                        "NA_DIREITO_PENDENTE")


def unavailable(reason):
    return dict(estado="NA", motivo=reason)


def metric_value(name, value, l6):
    if name == "donchian_relation":
        return type(value) is str and value in RELATIONS
    if type(value) in (int, float):
        return isfinite(value)
    return l6 and type(value) is str and len(value) <= 64 and fullmatch(r"-?[0-9]+(?:\.[0-9]+)?", value)


def fields_valid(fields, units, quote, known, l6):
    if not _exact(fields, *units):
        return False
    for name, unit in units.items():
        field = fields[name]
        if not _exact(field, "estado", "unidade", "valor", "known_at_s") or field["unidade"] != (unit or quote):
            return False
        if field["estado"] == "CALCULADO":
            if (not _epoch(field["known_at_s"]) or field["known_at_s"] > known
                    or not metric_value(name, field["valor"], l6)):
                return False
        elif (type(field["estado"]) is not str or field["estado"] not in NA or field["valor"] is not None
              or field["known_at_s"] is not None):
            return False
    return True


def project(result, units, quote, known, l6):
    fields = {}
    for name in units:
        field = result["campos"][name]
        state = field["estado"]
        fields[name] = dict(estado=(state if l6 or state == "CALCULADO" else field["motivo"]),
                            unidade=field["unidade"], valor=field["valor"],
                            known_at_s=(field.get("known_at_s", known) if state == "CALCULADO" else None))
    if not fields_valid(fields, units, quote, known, l6):
        raise ValueError("NA_INVALIDO")
    return fields


def series(key, record, grant, authority, decision, deadline):
    market, period = key
    identity = _identity(market, period)
    if authority.mode == "PULSE" and period != "4h":
        return unavailable("NA_NAO_COLETADO")
    if not authorized(grant, decision):
        return unavailable("NA_DIREITO_PENDENTE")
    if record is None or record["reason"] is not None:
        return unavailable("NA_NAO_COLETADO" if record is None else record["reason"])
    known, rows, exact = (record[k] for k in ("known", "rows", "exact"))
    if not grant["from_s"] <= known <= decision:
        return unavailable("NA_CAUSALIDADE")
    if rows[-1]["end"] != period_boundary(authority.cut, period):
        return unavailable("NA_ATRASO")
    cut, quote = authority.cut, identity["quote"]
    l1 = unavailable("NA_NAO_APLICAVEL")
    if period in ("4h", "1d"):
        try:
            outcome = technical_snapshot(rows, market=market, period=period, as_of=cut, known_at=known,
                                         decision_cut=decision)
            l1 = dict(metodologia="v1", campos=project(outcome, dict(L1), quote, known, False))
        except (ValueError, ArithmeticError, TypeError, KeyError, OSError):
            l1 = unavailable("NA_MODULO_L1")
    l6 = unavailable("NA_PRECISAO_L6" if grant["rights"]["textual"] else "NA_DIREITO_PENDENTE")
    if exact is not None and grant["rights"]["textual"]:
        try:
            if any(item["known_at_s"] < grant["from_s"] for item in exact):
                raise ValueError("NA_CAUSALIDADE")
            packet = dict(identity=identity, rights_use=True, candles=[dict(item, identity=identity) for item in exact])
            outcome = technical_context(packet, expected_identity=identity, market_cut_s=cut, decision_cut_s=decision)
            l6 = dict(input_sha256=_digest(canonical_bytes(exact)), metodologia="decimal_original_v1",
                      campos=project(outcome, L6, quote, known, True))
        except (ValueError, ArithmeticError, TypeError, KeyError, OSError):
            l6 = unavailable("NA_MODULO_L6")
    value = dict(estado="AVALIADO", identity=identity, known_at_s=known, valid_until_s=min(deadline, grant["until_s"]),
                 first_s=rows[0]["start"], last_s=rows[-1]["end"], count=len(rows),
                 input_sha256=_digest(canonical_bytes(rows)), decision_sha256=grant["decision_sha256"], l1=l1, l6=l6)
    return value if len(canonical_bytes(value)) <= _SERIES_CAP else unavailable("NA_LIMITE")


def na_valid(value):
    return (_exact(value, "estado", "motivo") and value["estado"] == "NA"
            and type(value["motivo"]) is str and value["motivo"] in NA)


def series_valid(value, key, grant, authority, decision, expiry, now):
    if na_valid(value):
        return True
    if (not authorized(grant, decision) or authority.mode == "PULSE" and key[1] != "4h"
            or not _exact(value, "estado", "identity", "known_at_s", "valid_until_s", "first_s", "last_s", "count",
                          "input_sha256", "decision_sha256", "l1", "l6")
            or value["identity"] != _identity(*key)
            or len(canonical_bytes(value)) > _SERIES_CAP or value["estado"] != "AVALIADO"
            or not all(_epoch(value[k]) for k in ("known_at_s", "valid_until_s", "first_s", "last_s"))
            or not value["first_s"] < value["last_s"] <= authority.cut
            or value["last_s"] != period_boundary(authority.cut, key[1])
            or not max(grant["from_s"], value["last_s"]) <= value["known_at_s"] <= decision
            or value["valid_until_s"] != min(expiry, grant["until_s"]) or not now < value["valid_until_s"]
            or type(value["count"]) is not int or not 1 <= value["count"] <= 250
            or not digest_format(value["input_sha256"]) or value["decision_sha256"] != grant["decision_sha256"]):
        return False
    first = value["first_s"]
    try:
        if period_boundary(first, key[1], value["count"]) != value["last_s"]:
            return False
    except (ValueError, ArithmeticError, OSError):
        return False
    l1, l6 = value["l1"], value["l6"]
    quote, known = _identity(*key)["quote"], value["known_at_s"]
    return ((na_valid(l1) or key[1] in ("4h", "1d") and _exact(l1, "metodologia", "campos")
             and l1["metodologia"] == "v1" and fields_valid(l1["campos"], dict(L1), quote, known, False))
            and (na_valid(l6) or grant["rights"]["textual"] and _exact(l6, "metodologia", "campos", "input_sha256")
                 and l6["metodologia"] == "decimal_original_v1" and digest_format(l6["input_sha256"])
                 and fields_valid(l6["campos"], L6, quote, known, True)))


def technical_keys(mode):
    return tuple(key for key in CATALOG if key[1] == "4h" or mode == "FULL" and key[1] == "1d")


def quality(series_by_key, grants, authority, decision, expiry):
    keys = technical_keys(authority.mode)
    if not all(authorized(grants.get(k), decision) and grants[k]["rights"]["quality"] for k in keys):
        return unavailable("NA_DIREITO_PENDENTE")
    covered = [series_by_key[k] for k in keys if series_by_key[k]["estado"] == "AVALIADO"]
    # An absent receipt cannot be assigned the collection completion clock.
    if len(covered) != len(keys):
        return unavailable("NA_COBERTURA")
    out = quality_checked(mode=authority.mode, as_of=authority.cut, technical=dict(atualizados=len(covered),
                          esperados=len(keys)), operational=None, coinalyze=None, kraken=None,
                          permissions={}, reference=None)["tecnico"]
    expected = dict(estado="COMPLETO", atualizados=len(keys), esperados=len(keys))
    if out != expected:
        return unavailable("NA_MODULO_Q1")
    value = dict(escopo="COBERTURA_TECNICA_F5", tecnico=expected, known_at_s=max(row["known_at_s"] for row in covered),
                 valid_until_s=min(expiry, *(grants[k]["until_s"] for k in keys)))
    return value if len(canonical_bytes(value)) <= _QUALITY_CAP else unavailable("NA_LIMITE")
