"""Seleção privada anterior a qualquer efeito de coleta."""

from dataclasses import dataclass, field
from typing import Optional

from . import private_artifacts as artifacts
from .dependence_extra import paper_confirmed
from .incremental_delivery import (
    MAX_PULSE_BYTES, MODES, PREFLIGHT_REASONS, VerifiedFull, assemble_manifest, context_inputs, positive_id,
)
from .market import MARKETS, period_boundary, utc_text
from .report import normalize_p04_scopes, p04_metadata
from .strategic_context import MACRO_PERIODS, ContextRejected, canonical_bytes, check_origin, config_hash, expires

WAITING = ("queued", "pending", "waiting", "requested")
PRELIMINARY = ("ABAIXO_PRELIMINAR", "RECUPERACAO_PRELIMINAR")
OBSERVATION = (*PRELIMINARY, "SEM_FUNDO_PROTEGIDO", "PROTECAO_JA_PERDIDA", "DADOS_INSUFICIENTES",
               "ACIMA_OU_NO_NIVEL_OBSERVADO")
CONTEXT_KEYS = ("origem", "referencia_utc", "expira_em_utc", "sha256")
ARTIFACT_KEY = "artefato_origem"
MODEL_KEYS = ("estado", "motivo", "origem", "referencia_utc", "fim_modelo_utc", "versao_metodologia",
              "sha256_modelo", "estados_residuais", "estados_matrizes")
require = artifacts.require


@dataclass(frozen=True)
class Selection:
    mode: Optional[str]
    reason: str
    receipt: Optional[VerifiedFull] = field(repr=False)
    latest_run_id: Optional[int]
    api_calls: int
    downloaded_bytes: int


def exact_keys(value, *keys):
    require(type(value) is dict and value.keys() == set(keys))


def versioned(value, kind):
    return type(value) is dict and type(value.get("versao")) is int and value["versao"] == 1 and value.get("tipo") == kind


def predecessor_page(read):
    page = read.get(artifacts.RUNS_PAGE)
    count, rows = page.get("total_count"), page.get("workflow_runs")
    require(type(count) is int and count >= 0 and type(rows) is list and len(rows) == min(count, 10)
            and all(type(row) is dict and positive_id(row.get("id")) and positive_id(row.get("run_number")) for row in rows))
    require(len({row["id"] for row in rows}) == len(rows)
            and all(a["run_number"] > b["run_number"] for a, b in zip(rows, rows[1:])))
    matches = [i for i, row in enumerate(rows) if row["id"] == read.current_run_id]
    require(matches, "SEM_CONTEXTO")
    index = matches[0]
    current = rows[index]
    workflow_id = current.get("workflow_id")
    current_run = artifacts.run_identity(current, read.current_run_id, workflow_id)
    for row in rows:
        require(artifacts.run_identity(row, row["id"], workflow_id)["repo_id"] == current_run["repo_id"])
    require(current.get("status") == "in_progress" and current.get("conclusion", "missing") is None
            and artifacts.first_attempt(current))
    started = artifacts.timestamp(current.get("run_started_at"))
    require(artifacts.timestamp(current.get("created_at")) <= started <= read.as_of
            and started <= artifacts.timestamp(current.get("updated_at")))
    for newer in rows[:index]:
        require(newer.get("status") in WAITING and newer.get("conclusion", "missing") is None
                and "run_started_at" in newer)
        if newer["run_started_at"] is not None:
            require(artifacts.timestamp(newer["run_started_at"]) >= started)
    require(index + 1 < len(rows), "SEM_CONTEXTO")
    return rows[index + 1]


def checked_scopes(report, manifest, requested):
    reference = manifest["referencia_utc"]
    scopes = ()
    if "analitica_p04_entrega" in report:
        metadata = report["analitica_p04_entrega"]
        require(type(metadata) is dict)
        try:
            scopes = normalize_p04_scopes(metadata.get("escopos"))
        except ValueError:
            raise artifacts.ArtifactRejected("EVIDENCIA_INVALIDA") from None
        require(bool(scopes) and metadata == p04_metadata(scopes, reference))
    modules = manifest.get("modulos")
    expected = ({"estado": "COLETADO_ATUAL", "referencia_utc": reference} if scopes else
                {"estado": "NAO_AVALIADO", "referencia_utc": None})
    require(type(modules) is dict and modules.get("p04") == expected)
    require(scopes == requested, "ESCOPO_P04_DIVERGENTE")
    return scopes


def pulse_pointer(item, read, manifest, cut):
    exact_keys(item, "estado", "motivo", *CONTEXT_KEYS, ARTIFACT_KEY)
    require(item["estado"] == "REFERENCIA_FULL" and item["motivo"] is None)
    origin = item["origem"]
    try:
        check_origin(origin)
    except ContextRejected:
        raise artifacts.ArtifactRejected("EVIDENCIA_INVALIDA") from None
    require(origin["run_id"] not in (manifest["run_id"], read.current_run_id) and origin["motor_sha"] == read.trust.engine_sha)
    proof = item[ARTIFACT_KEY]
    exact_keys(proof, "id", "sha256", "expira_em_utc")
    require(positive_id(proof["id"]) and proof["id"] != read.current_run_id)
    artifacts.validate_sha(proof["sha256"], 64)
    artifacts.validate_sha(item["sha256"], 64)
    full_cut = artifacts.timestamp(item["referencia_utc"])
    expiry = artifacts.timestamp(item["expira_em_utc"])
    require(0 <= full_cut <= cut < expiry and expiry == expires(full_cut)
            and artifacts.timestamp(proof["expira_em_utc"]) > cut)
    return {key: item[key] for key in (*CONTEXT_KEYS, ARTIFACT_KEY)}


def preliminary_observation(technical, pointer, reference, settings):
    context_ref = {key: pointer[key] for key in CONTEXT_KEYS}
    require(versioned(technical, "pulso_privado_tecnico_v1") and technical.get("referencia_utc") == reference
            and technical.get("estado") == "TECNICO_COMPLETO"
            and canonical_bytes(technical.get("contexto_estrategico_ref")) == canonical_bytes(context_ref))
    coverage = technical.get("cobertura")
    require(type(coverage) is dict and all(type(coverage.get(key)) is int and coverage[key] == 30
                                          for key in ("atualizados", "esperados")), "COBERTURA_INSUFICIENTE")
    require(len(canonical_bytes(technical)) <= MAX_PULSE_BYTES, "LIMITE_TAMANHO")
    require(technical.get("configuracao_sha256") == config_hash(settings), "CONFIGURACAO_DIVERGENTE")
    markets = technical.get("mercados")
    exact_keys(markets, *MARKETS)
    preliminary = False
    for row in markets.values():
        require(type(row) is dict)
        macro = row.get("macro_observacao")
        exact_keys(macro, *MACRO_PERIODS)
        for observation in macro.values():
            require(type(observation) is dict and observation.get("estado_observacao") in OBSERVATION)
            preliminary |= observation["estado_observacao"] in PRELIMINARY
    return preliminary


def pulse_model(report, scopes, pointer):
    model = report.get("analitica_p04_referencia")
    if "binance_analytics" not in scopes:
        require("analitica_p04_referencia" not in report)
        return None
    exact_keys(model, *MODEL_KEYS)
    require(canonical_bytes(model["origem"]) == canonical_bytes(pointer["origem"])
            and model["referencia_utc"] == pointer["referencia_utc"])
    if model["estado"] == "INDISPONIVEL":
        require(model["motivo"] in ("SEM_MODELO_FULL", "ESCOPO_FULL_AUSENTE", "MODELO_FULL_INCOMPATIVEL")
                and all(model[key] is None for key in MODEL_KEYS[4:]))
    else:
        end = period_boundary(artifacts.timestamp(pointer["referencia_utc"]), "1d")
        require(model["estado"] == "REFERENCIA_FULL" and model["motivo"] is None and model["fim_modelo_utc"] == utc_text(end)
                and model["versao_metodologia"] == "p04_dependence_v1" and type(model["estados_residuais"]) is dict
                and type(model["estados_matrizes"]) is dict)
        artifacts.validate_sha(model["sha256_modelo"], 64)
    return model


def verified_pulse(envelope, read, settings, scopes):
    manifest, run = envelope.manifest, envelope.run
    reference = manifest["referencia_utc"]
    cut = artifacts.timestamp(reference)
    revisions = {"motor": read.trust.engine_sha, "workflow": run["head_sha"]}
    requested, item = manifest.get("modo_solicitado"), manifest.get("contexto")
    require(requested in ("AUTO", "PULSE") and positive_id(manifest.get("run_id"))
            and type(manifest.get("versao")) is int and type(manifest.get("status_coleta")) is int)
    pointer = pulse_pointer(item, read, manifest, cut)
    report = artifacts.load_json(envelope.members["pulso_privado.json"])
    require(versioned(report, "entrega_pulso_privado_v1") and report.get("referencia_utc") == reference
            and report.get("revisoes") == revisions and report.get("estado") == "PULSE_COMPLETO"
            and "motivo" in report and report["motivo"] is None and paper_confirmed(report.get("carteira_simulada"), cut)
            and canonical_bytes(report.get("contexto_estrategico_ref")) == canonical_bytes(pointer)
            and canonical_bytes(report.get("historico_referencia")) == canonical_bytes({
                "estado": "REFERENCIA_FULL", "referencia_utc": pointer["referencia_utc"], "run_id": pointer["origem"]["run_id"],
            }))
    actual_scopes = checked_scopes(report, manifest, scopes)
    require(manifest == assemble_manifest(requested, "PULSE", "CONTEXTO_VALIDO", run["id"], reference, revisions, 0,
                                          True, item, envelope.measurements, p04_active=bool(actual_scopes)))
    preliminary = preliminary_observation(report.get("tecnico"), pointer, reference, settings)
    model = pulse_model(report, scopes, pointer)
    reasons = ["OBSERVACAO_MACRO_PRELIMINAR"] if preliminary else []
    if model is not None and model["estado"] == "INDISPONIVEL":
        reasons.append("P04_REFERENCIA_INDISPONIVEL")
    require(report.get("solicitar_full") is bool(reasons) and report.get("motivos_full") == reasons)
    require(not reasons, "PULSE_SOLICITOU_FULL")
    return pointer, model, cut


def verified_full(envelope, read, settings, scopes, *, pointer=None, pulse_reference=None):
    receipt = envelope.full_receipt(read.trust)
    radar = artifacts.load_json(receipt.radar_raw)
    checked_scopes(radar, envelope.manifest, scopes)
    inputs = context_inputs(receipt, read.as_of, settings, read.trust.engine_sha, read.current_run_id, p04_scopes=scopes)
    if pointer is not None:
        item = envelope.manifest["contexto"]
        require(receipt.origin == pointer["origem"] and all(item[key] == pointer[key] for key in CONTEXT_KEYS)
                and pointer[ARTIFACT_KEY] == {"id": receipt.artifact_id, "sha256": receipt.artifact_sha256,
                                              "expira_em_utc": utc_text(receipt.artifact_expires_at)}, "PROVENIENCIA_DIVERGENTE")
    if "binance_analytics" in scopes:
        model = inputs["p04_reference"]["publica"]
        require(model["estado"] == "REFERENCIA_FULL", "P04_REFERENCIA_INDISPONIVEL")
        require(pointer is None or model == pulse_reference, "PROVENIENCIA_DIVERGENTE")
    return receipt


def select_private_mode(client, *, as_of, settings, current_run_id, trust, requested="AUTO", reuse_authorized=False,
                        p04_scopes=()):
    if type(requested) is not str or requested not in MODES:
        raise ValueError("MODO_INVALIDO")
    scopes = artifacts.validate_parameters(as_of, settings, current_run_id, trust, reuse_authorized, p04_scopes)
    if requested == "FULL":
        return Selection("FULL", "FORCADO_FULL", None, None, 0, 0)
    fallback = "FULL" if requested == "AUTO" else None
    if not reuse_authorized:
        return Selection(fallback, "REUSO_NAO_AUTORIZADO", None, None, 0, 0)
    read = artifacts._ArtifactRead(client, as_of, current_run_id, trust)
    latest = None
    try:
        prior = predecessor_page(read)
        latest, workflow_id = prior["id"], prior["workflow_id"]
        require(prior.get("status") == "completed" and prior.get("conclusion") == "success"
                and artifacts.first_attempt(prior), "EXECUCAO_ANTERIOR_INCOMPATIVEL")
        predecessor = artifacts.run_metadata(prior, latest, workflow_id, as_of, numbered=True)
        envelope = read.envelope(latest, allow_pulse=True, predecessor=predecessor, workflow_hint=workflow_id)
        if envelope.manifest["modo"] == "PULSE":
            pointer, model, cut = verified_pulse(envelope, read, settings, scopes)
            del envelope
            original = read.envelope(pointer["origem"]["run_id"], workflow_hint=workflow_id, ended_by=cut)
            require(original.run["repo_id"] == predecessor["repo_id"], "PROVENIENCIA_DIVERGENTE")
            receipt = verified_full(original, read, settings, scopes, pointer=pointer, pulse_reference=model)
        else:
            receipt = verified_full(envelope, read, settings, scopes)
        read.check_time()
    except artifacts.ArtifactRejected as error:
        reason = error.reason
    except ContextRejected as error:
        reason = error.code
    except ValueError as error:
        if str(error) not in PREFLIGHT_REASONS:
            raise
        reason = str(error)
    else:
        return Selection("PULSE", "CONTEXTO_VALIDO", receipt, latest, read.calls, read.downloaded)
    return Selection(fallback, reason, None, latest, read.calls, read.downloaded)
