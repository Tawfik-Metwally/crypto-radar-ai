"""Composição incremental opt-in com evidência FULL fornecida pelo chamador."""

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from dataclasses import dataclass
from hashlib import sha256
from itertools import combinations, permutations
from math import fsum, isclose, prod, sqrt
import os
from pathlib import Path
from stat import S_ISREG
from time import time

from . import private_delivery as legacy
from .dependence_extra import (
    BENCHMARK, CALCULATED, INSUFFICIENT, INVALID, MARKETS as MODEL_MARKETS, STALE, VAR_FLOOR, finite, paper_confirmed,
    portfolio_diagnostic, validate_matrix,
)
from .incremental_pulse import PULSE_PERIODS, build_private_pulse
from .informational_evidence import informational_lines
from .market import DAY, period_boundary, utc_text
from .report import normalize_p04_scopes, p04_metadata
from .report_export import p04_lines
from .rotation import ASSETS
from .storage import write_bytes, write_json
from .strategic_context import (
    MAX_CONTEXT_BYTES, ContextRejected, build_context, canonical_bytes, check_candles, check_origin, config_hash,
    cut_epoch, decode, epoch, exact, hex_digest, validate_context,
)

MANIFEST = "manifesto_incremental.json"
CONTEXT = "contexto_estrategico.json"
MAX_MANIFEST_BYTES = 128 * 1024
MAX_RADAR_BYTES = 16 * 1024 * 1024
MAX_PULSE_BYTES = 1024 * 1024
MODES = ("FULL", "PULSE", "AUTO")
SIDE_FILES = ("kraken.json", "coinalyze.json", "carteira.json")
FULL_FILES = ("radar.json", "radar.md", *SIDE_FILES, "market_data_manifest.json", "market_data.json.gz")
PULSE_FILES = ("pulso_privado.json", "pulso_privado.md", *SIDE_FILES)
CURRENT = ("spot", "kraken", "coinalyze", "dominancia", "coinmarketcap", "contexto_institucional", "carteira")
REFERENCE = ("historico_licenciado", "historico_operacional", "paridade_spot", "swing_trade")
PREFLIGHT_REASONS = ("SEM_CONTEXTO", "EVIDENCIA_INVALIDA", "CONTEXTO_INVALIDO", "HASH_DIVERGENTE",
                     "PROVENIENCIA_DIVERGENTE", "CONFIGURACAO_DIVERGENTE", "CONTEXTO_EXPIRADO",
                     "NOVO_FECHAMENTO", "COBERTURA_INSUFICIENTE")
MODEL_REL_TOL = 1e-10
MODEL_ABS_TOL = 1e-12
PSD_TOL = 1e-10  # Adimensional, aplicado após normalizar a covariância.


@dataclass(frozen=True)
class VerifiedFull:
    """Recibo injetado. A autenticidade da plataforma é responsabilidade do chamador."""

    repo: str
    workflow: str
    branch: str
    conclusion: str
    event: str
    run_id: int
    artifact_id: int
    artifact_sha256: str
    artifact_expires_at: int
    manifest_sha256: str
    origin: dict
    manifest_raw: bytes
    context_raw: bytes
    radar_raw: bytes


def require(condition, code="EVIDENCIA_INVALIDA"):
    if not condition:
        raise ValueError(code)


def positive_id(value):
    return type(value) is int and value > 0


def revisions_valid(revisions):
    exact(revisions, "motor", "workflow")
    for value in revisions.values():
        hex_digest(value, 40)


def module_map(mode, current, reference, confirmed, comparison_failed=False, *, p04_active=False):
    modules = {name: {"estado": "COLETADO_ATUAL", "referencia_utc": current} for name in CURRENT}
    for name in REFERENCE:
        modules[name] = ({"estado": "REFERENCIA_FULL", "referencia_utc": reference} if mode == "PULSE"
                         else {"estado": "COLETADO_ATUAL", "referencia_utc": current})
    modules["p04"] = ({"estado": "COLETADO_ATUAL", "referencia_utc": current} if p04_active
                      else {"estado": "NAO_AVALIADO", "referencia_utc": None})
    modules["comparacao_sqlite"] = (
        {"estado": "NAO_AVALIADO", "referencia_utc": None} if mode == "PULSE" else
        {"estado": "INDISPONIVEL" if comparison_failed else "COLETADO_ATUAL", "referencia_utc": current})
    if not confirmed:
        modules["carteira"]["estado"] = "INDISPONIVEL"
    return modules


def full_coverage(report):
    coverage = report.get("cobertura")
    return type(coverage) is dict and all(type(coverage.get(key)) is int and coverage[key] == 45
                                          for key in ("atualizados", "esperados"))


def check_full_manifest(value, receipt):
    exact(value, "versao", "tipo", "modo_solicitado", "modo", "motivo_modo", "run_id", "referencia_utc",
          "revisoes", "status_coleta", "estado_carteira", "contexto", "modulos", "arquivos")
    require(type(value["versao"]) is int and value["versao"] == 1 and value["tipo"] == "entrega_incremental_v1"
            and value["modo"] == "FULL" and value["estado_carteira"] == "CONFIRMADO"
            and type(value["status_coleta"]) is int and value["status_coleta"] == 0
            and positive_id(value["run_id"]) and value["run_id"] == receipt.run_id)
    requested, reason = value["modo_solicitado"], value["motivo_modo"]
    require((requested == "FULL" and reason == "FORCADO_FULL") or
            (requested == "AUTO" and reason in PREFLIGHT_REASONS))
    reference = value["referencia_utc"]
    epoch(reference)
    revisions_valid(value["revisoes"])
    modules = value["modulos"]
    require(any(modules == module_map("FULL", reference, None, True, comparison_failed, p04_active=active)
                for comparison_failed in (False, True) for active in (False, True)))
    item = value["contexto"]
    exact(item, "estado", "motivo", "origem", "referencia_utc", "expira_em_utc", "sha256", "artefato_origem")
    check_origin(item["origem"])
    require(item["estado"] == "DISPONIVEL" and item["motivo"] is None and item["artefato_origem"] is None
            and item["origem"] == receipt.origin and item["referencia_utc"] == reference)
    epoch(item["expira_em_utc"])
    hex_digest(item["sha256"], 64)
    entries = value["arquivos"]
    exact(entries, *FULL_FILES, CONTEXT)
    for entry in entries.values():
        exact(entry, "sha256", "bytes")
        hex_digest(entry["sha256"], 64)
        require(type(entry["bytes"]) is int and entry["bytes"] > 0)
    require(entries[CONTEXT]["sha256"] == item["sha256"])
    require(value["revisoes"] == {"motor": receipt.origin["motor_sha"], "workflow": receipt.origin["workflow_sha"]})


def check_evidence(receipt, as_of, engine_sha, run_id):
    require(isinstance(receipt, VerifiedFull))
    for actual, expected in ((receipt.repo, "Tawfik-Metwally/crypto-radar-data"),
                             (receipt.workflow, "kraken-privado.yml"), (receipt.branch, "main"),
                             (receipt.conclusion, "success"), (receipt.event, "workflow_dispatch")):
        require(type(actual) is str and actual == expected)
    require(all(positive_id(value) and value != run_id for value in (receipt.run_id, receipt.artifact_id)))
    cut_epoch(receipt.artifact_expires_at)
    require(receipt.artifact_expires_at > as_of)
    hex_digest(receipt.artifact_sha256, 64)
    hex_digest(receipt.manifest_sha256, 64)
    check_origin(receipt.origin)
    require(receipt.origin["run_id"] == receipt.run_id and receipt.origin["motor_sha"] == engine_sha)
    raw = receipt.manifest_raw
    require(type(raw) is bytes and 0 < len(raw) <= MAX_MANIFEST_BYTES and sha256(raw).hexdigest() == receipt.manifest_sha256)
    manifest = decode(raw)
    require(raw == canonical_bytes(manifest))
    check_full_manifest(manifest, receipt)
    require(type(receipt.radar_raw) is bytes and 0 < len(receipt.radar_raw) <= MAX_RADAR_BYTES
            and type(receipt.context_raw) is bytes and 0 < len(receipt.context_raw) <= MAX_CONTEXT_BYTES)
    entries = manifest["arquivos"]
    for name, body in (("radar.json", receipt.radar_raw), (CONTEXT, receipt.context_raw)):
        require(entries[name] == {"sha256": sha256(body).hexdigest(), "bytes": len(body)})
    require(entries["radar.json"]["sha256"] == receipt.origin["radar_sha256"])
    radar = decode(receipt.radar_raw)
    require(type(radar) is dict and type(radar.get("versao")) is int and radar["versao"] == 1
            and radar.get("versao_algoritmo") == "2.2" and full_coverage(radar)
            and radar.get("referencia_utc") == manifest["referencia_utc"] and radar.get("revisoes") == manifest["revisoes"])
    active = manifest["modulos"]["p04"]["estado"] == "COLETADO_ATUAL"
    require(active == ("analitica_p04_entrega" in radar))
    if active:
        metadata = radar["analitica_p04_entrega"]
        require(type(metadata) is dict)
        scopes = normalize_p04_scopes(metadata.get("escopos"))
        require(bool(scopes) and metadata == p04_metadata(scopes, radar["referencia_utc"]))
    return manifest, radar


def model_close(value, expected):
    return finite(value) and finite(expected) and isclose(value, expected, rel_tol=MODEL_REL_TOL, abs_tol=MODEL_ABS_TOL)


def check_residual_values(row):
    measures = [row[key] for key in ("retorno_ativo_7d_pct", "retorno_btc_7d_pct", "relativa_7d_pct", "residual_7d_pp")]
    state, regression, reason = row["estado"], row["regressao"], row["motivo"]
    if state not in (CALCULATED, "EXTRAPOLACAO"):
        require(all(value is None for value in measures) and regression is None and row["extrapolacao"] is None
                and row["elegivel_r1"] is False and type(reason) in (str, dict) and bool(reason))
        return
    outside = state == "EXTRAPOLACAO"
    require(all(finite(value) for value in measures) and row["extrapolacao"] is outside
            and row["elegivel_r1"] is (not outside)
            and (type(reason) is str and bool(reason) if outside else reason is None))
    exact(regression, "amostra", "beta", "intercepto_pct", "r2", "erro_residual_pct", "variancia_btc",
          "beta_ic95_hac", "beta_winsorizado", "beta_sem_maior_movimento_btc", "dominio_btc_pct")
    r2 = regression["r2"]
    require(type(regression["amostra"]) is int and regression["amostra"] == 90
            and all(finite(regression[key]) for key in ("beta", "intercepto_pct", "erro_residual_pct", "variancia_btc"))
            and regression["variancia_btc"] > VAR_FLOOR and regression["erro_residual_pct"] >= 0
            and (r2 is None or finite(r2) and 0 <= r2 <= 1)
            and all(regression[key] is None or finite(regression[key])
                    for key in ("beta_winsorizado", "beta_sem_maior_movimento_btc")))
    for bounds in (regression["beta_ic95_hac"], regression["dominio_btc_pct"]):
        require(type(bounds) is list and len(bounds) == 2 and all(finite(value) for value in bounds)
                and bounds[0] <= bounds[1])
    low, high = regression["beta_ic95_hac"]
    beta = regression["beta"]
    require((low <= beta or model_close(beta, low)) and (beta <= high or model_close(beta, high)))


def principal_determinant(matrix, indices):
    terms = []
    for columns in permutations(indices):
        inversions = sum(left > right for left, right in combinations(columns, 2))
        term = prod(matrix[i, j] for i, j in zip(indices, columns))
        terms.append(-term if inversions % 2 else term)
    return fsum(terms)


def check_covariance(cov):
    positive = {i: sqrt(row[i]) for i, row in enumerate(cov) if row[i] > 0}
    require(all(all(value == 0 for value in row) for i, row in enumerate(cov) if i not in positive))
    normalized = {(i, j): 1.0 if i == j else cov[i][j] / left / right
                  for i, left in positive.items() for j, right in positive.items()}
    require(all(finite(value) and abs(value) <= 1 + PSD_TOL for value in normalized.values()))
    for order in range(1, len(positive) + 1):
        require(all(principal_determinant(normalized, indices) >= -PSD_TOL
                    for indices in combinations(positive, order)))


def check_matrix_values(row, finish):
    cov, betas = validate_matrix(row, finish)
    deviation = [sqrt(values[i]) if values[i] > VAR_FLOOR else None for i, values in enumerate(cov)]
    reason = row["motivo"]
    if None in deviation:
        require(row["estado"] == "PARCIAL" and type(reason) in (str, dict) and bool(reason))
    else:
        require(row["estado"] == CALCULATED and reason is None)
    for values, beta in zip(cov, betas):
        require(beta is None if deviation[0] is None else model_close(beta, values[0] / cov[0][0]))
    pearson = row["pearson"]
    size = len(deviation)
    require(type(pearson) is list and len(pearson) == size
            and all(type(values) is list and len(values) == size for values in pearson))
    for i, left in enumerate(deviation):
        for j, right in enumerate(deviation):
            value = pearson[i][j]
            if left is None or right is None:
                require(value is None)
            else:
                expected = 1.0 if i == j else cov[i][j] / left / right
                require(finite(expected) and model_close(value, max(-1.0, min(1.0, expected))) and -1 <= value <= 1)
    check_covariance(cov)


def check_model(block, end):
    require(type(block) is dict and block.keys() in (
        {"versao_metodologia", "residuais", "matrizes"}, {"versao_metodologia", "residuais", "matrizes", "carteira"}))
    require(block["versao_metodologia"] == "p04_dependence_v1")
    residuals, matrices = block["residuais"], block["matrizes"]
    assets = {asset: market for asset, market in ASSETS.items() if asset != "BTC"}
    exact(residuals, *assets)
    exact(matrices, "30d", "90d")
    split, finish = utc_text(end - 7 * DAY), utc_text(end)
    for asset, market in assets.items():
        row = residuals[asset]
        exact(row, "estado", "motivo", "mercado", "benchmark", "periodo", "fim_utc", "treino_inicio_utc",
              "treino_fim_utc", "avaliacao_inicio_utc", "avaliacao_fim_utc", "n_treino", "n_avaliacao",
              "regressao", "hac_lags", "retorno_ativo_7d_pct", "retorno_btc_7d_pct", "relativa_7d_pct",
              "residual_7d_pp", "extrapolacao", "elegivel_r1")
        require(row["mercado"] == market and row["benchmark"] == BENCHMARK and row["periodo"] == "1d"
                and row["fim_utc"] == row["avaliacao_fim_utc"] == finish
                and row["treino_inicio_utc"] == utc_text(end - 97 * DAY)
                and row["treino_fim_utc"] == row["avaliacao_inicio_utc"] == split
                and type(row["n_treino"]) is int and row["n_treino"] == 90
                and type(row["n_avaliacao"]) is int and row["n_avaliacao"] == 7
                and row["estado"] in (CALCULATED, "EXTRAPOLACAO", "INCONCLUSIVO", INVALID, INSUFFICIENT, STALE)
                and type(row["hac_lags"]) is int and row["hac_lags"] == 3)
        check_residual_values(row)
    for days in (30, 90):
        row = matrices[f"{days}d"]
        exact(row, "estado", "motivo", "mercados", "n", "periodo", "inicio_utc", "fim_utc",
              "covariancia_diaria", "pearson", "beta_btc")
        require(type(row["n"]) is int and row["n"] == days and row["mercados"] == list(MODEL_MARKETS)
                and row["periodo"] == "1d" and row["fim_utc"] == finish and row["inicio_utc"] == utc_text(end - days * DAY))
        if row["estado"] in (CALCULATED, "PARCIAL"):
            check_matrix_values(row, finish)
        else:
            require(row["estado"] in (INVALID, INSUFFICIENT, STALE)
                    and all(row[key] is None for key in ("covariancia_diaria", "pearson", "beta_btc")))


def model_reference(radar, origin):
    reference = radar["referencia_utc"]
    pointer = {"estado": "INDISPONIVEL", "motivo": "ESCOPO_FULL_AUSENTE", "origem": dict(origin),
               "referencia_utc": reference, "fim_modelo_utc": None, "versao_metodologia": None,
               "sha256_modelo": None, "estados_residuais": None, "estados_matrizes": None}
    result = {"publica": pointer, "matrizes": {}}
    if "binance_analytics" not in radar.get("analitica_p04_entrega", {}).get("escopos", ()):
        return result
    rotation = radar.get("rotacao_mercado")
    if type(rotation) is not dict or "analitica_p04" not in rotation:
        pointer["motivo"] = "SEM_MODELO_FULL"
        return result
    block = rotation["analitica_p04"]
    end = period_boundary(epoch(reference), "1d")
    try:
        check_model(block, end)
    except (ArithmeticError, ValueError):
        pointer["motivo"] = "MODELO_FULL_INCOMPATIVEL"
        return result
    model = {key: block[key] for key in ("versao_metodologia", "residuais", "matrizes")}
    pointer.update(estado="REFERENCIA_FULL", motivo=None, fim_modelo_utc=utc_text(end),
                   versao_metodologia=model["versao_metodologia"], sha256_modelo=sha256(canonical_bytes(model)).hexdigest(),
                   estados_residuais={key: row["estado"] for key, row in model["residuais"].items()},
                   estados_matrizes={key: row["estado"] for key, row in model["matrizes"].items()})
    result["matrizes"] = deepcopy(model["matrizes"])
    return result


def context_inputs(receipt, as_of, settings, engine_sha, run_id, *, p04_scopes=()):
    try:
        manifest, radar = check_evidence(receipt, as_of, engine_sha, run_id)
    except ValueError as error:
        raise ValueError("EVIDENCIA_INVALIDA") from error
    item = manifest["contexto"]
    inputs = {"context_raw": receipt.context_raw, "expected_sha256": manifest["arquivos"][CONTEXT]["sha256"],
              "expected_origin": dict(receipt.origin), "engine_sha": engine_sha}
    context = validate_context(receipt.context_raw, expected_sha256=inputs["expected_sha256"],
                               expected_origin=inputs["expected_origin"], engine_sha=engine_sha, as_of=as_of,
                               settings=settings)
    require(all(context[key] == item[key] for key in ("referencia_utc", "expira_em_utc")))
    configuration = radar.get("configuracao")
    require(paper_confirmed(radar.get("carteira_simulada"), epoch(radar["referencia_utc"]))
            and type(configuration) is dict
            and sha256(canonical_bytes(configuration)).hexdigest() == context["configuracao_sha256"])
    if p04_scopes:
        inputs["p04_reference"] = model_reference(radar, receipt.origin) if "binance_analytics" in p04_scopes else None
    return inputs


def plan_mode(mode, verified_full, as_of, settings, engine_sha, run_id, *, p04_scopes=()):
    require(type(mode) is str and mode in MODES, "MODO_INVALIDO")
    if mode == "FULL":
        return "FULL", "FORCADO_FULL", None
    try:
        require(verified_full is not None, "SEM_CONTEXTO")
        return "PULSE", "CONTEXTO_VALIDO", context_inputs(verified_full, as_of, settings, engine_sha, run_id,
                                                         p04_scopes=p04_scopes)
    except ValueError as error:
        if mode == "PULSE":
            raise
        return "FULL", error.code if isinstance(error, ContextRejected) else str(error), None


def check_directory(directory):
    require(not directory.is_symlink(), "DIRETORIO_INVALIDO")
    if directory.exists():
        require(directory.is_dir(), "DIRETORIO_INVALIDO")
        for item in directory.iterdir():
            require(item.name == "historico.sqlite3" and S_ISREG(item.lstat().st_mode), "DIRETORIO_INVALIDO")


def file_measurement(path, *, optional=False):
    try:
        require(S_ISREG(path.lstat().st_mode), "ARQUIVO_INVALIDO")
    except FileNotFoundError:
        if optional:
            return None
        raise
    digest, size = sha256(), 0
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0))
    with os.fdopen(fd, "rb") as stream:
        require(S_ISREG(os.fstat(stream.fileno()).st_mode), "ARQUIVO_INVALIDO")
        for chunk in iter(lambda: stream.read(65536), b""):
            digest.update(chunk)
            size += len(chunk)
    return {"sha256": digest.hexdigest(), "bytes": size}


def write_manifest(directory, manifest):
    raw = canonical_bytes(manifest)
    require(len(raw) <= MAX_MANIFEST_BYTES, "TAMANHO_MANIFESTO_EXCEDIDO")
    write_bytes(directory / MANIFEST, raw)


def assemble_manifest(requested, mode, reason, run_id, reference, revisions, status, confirmed, context, files,
                      comparison_failed=False, *, p04_active=False):
    return {"versao": 1, "tipo": "entrega_incremental_v1", "modo_solicitado": requested, "modo": mode,
            "motivo_modo": reason, "run_id": run_id, "referencia_utc": reference, "revisoes": revisions,
            "status_coleta": status, "estado_carteira": "CONFIRMADO" if confirmed else "NAO_CONFIRMADO",
            "contexto": context, "arquivos": files, "modulos":
                module_map(mode, reference, context["referencia_utc"], confirmed, comparison_failed, p04_active=p04_active)}


def full_completion(directory, report, observed, status, *, as_of, settings, revisions, requested, reason, run_id,
                    coverage):
    files = {}
    for name in FULL_FILES:
        entry = file_measurement(directory / name, optional=True)
        if entry is not None:
            files[name] = entry
    confirmed = paper_confirmed(report.get("carteira_simulada"), as_of)
    item = {"estado": "INDISPONIVEL", "motivo": None, "origem": None, "referencia_utc": None,
            "expira_em_utc": None, "sha256": None, "artefato_origem": None}
    if status != 0:
        item["motivo"] = "FULL_STATUS_NAO_ZERO"
    elif not confirmed:
        item["motivo"] = "CARTEIRA_NAO_CONFIRMADA"
    elif not full_coverage(report) or len(files) != len(FULL_FILES) or any(not entry["bytes"] for entry in files.values()):
        item["motivo"] = "COBERTURA_INSUFICIENTE"
    elif files["radar.json"]["bytes"] > MAX_RADAR_BYTES:
        item["motivo"] = "TAMANHO_RADAR_EXCEDIDO"
    else:
        try:
            context = build_context((directory / "radar.json").read_bytes(), observed, settings, run_id=run_id,
                                    engine_sha=revisions["motor"], workflow_sha=revisions["workflow"])
        except ContextRejected as error:
            item["motivo"] = error.code
        else:
            raw = canonical_bytes(context)
            write_bytes(directory / CONTEXT, raw)
            files[CONTEXT] = file_measurement(directory / CONTEXT)
            item.update(estado="DISPONIVEL", origem=context["origem"], referencia_utc=context["referencia_utc"],
                        expira_em_utc=context["expira_em_utc"], sha256=files[CONTEXT]["sha256"])
    manifest = assemble_manifest(requested, "FULL", reason, run_id, report["referencia_utc"], revisions, status,
                                 confirmed, item, files, report["comparacao"]["estado"] == "FONTE INDISPONÍVEL",
                                 p04_active="analitica_p04_entrega" in report)
    write_manifest(directory, manifest)


def pulse_markdown(report, coverage):
    ref = report["contexto_estrategico_ref"]
    lines = ["# PULSE privado", "", f"Modo PULSE · {report['referencia_utc']} · {report['estado']}",
             f"FULL de origem {ref['origem']['run_id']} · {ref['referencia_utc']} · SHA-256 {ref['sha256']}",
             f"Contexto expira em {ref['expira_em_utc']} · artefato expira em {ref['artefato_origem']['expira_em_utc']}",
             f"Cobertura spot {coverage['spot']}/{coverage['spot_esperado']} · Kraken {coverage['kraken']}",
             "Carteira confirmada" if coverage["carteira_confirmada"] else "Carteira indisponível",
             f"Solicitar FULL: {', '.join(report['motivos_full']) or 'não'}",
             f"Coinalyze: {coverage['coinalyze']} · CoinMarketCap: {coverage['coinmarketcap']}",
             f"Cesta de dominância: {coverage['dominancia_cesta']} · histórico: REFERENCIA_FULL",
             "Contexto institucional: " + ", ".join(
                 f"{key} {row.get('estado', 'NA')}" for key, row in report["contexto_institucional"].items()
                 if isinstance(row, dict)),
             "Arquivos: " + ", ".join((*PULSE_FILES, MANIFEST)), "", report["limitacao"]]
    if report["tecnico"] is None:
        lines.append(report["motivo"])
    else:
        def display(value):
            return "NA" if value is None else str(value)

        for market, instrument in report["tecnico"]["mercados"].items():
            lines.extend(("", f"## {market}", "", "| Período | Fechamento | Preliminar | RSI | RVOL |",
                          "|---|---:|---:|---:|---:|"))
            for period in PULSE_PERIODS:
                row = instrument["periodos"][period]
                closed = (row["ultimo_fechado"] or {}).get("fechamento") if row["situacao"] == "atualizado" else None
                values = closed, row["intrabar"]["preco_recente"], row["rsi14"], row["volume_relativo"]
                lines.append(f"| {period} | " + " | ".join(map(display, values)) + " |")
            for period, observation in instrument["macro_observacao"].items():
                lines.append(f"- {period} · {observation['estado_fundo_protegido_referencia']} · "
                             f"observação preliminar {observation['estado_observacao']}")
    if "analitica_p04_entrega" in report:
        lines.extend(p04_lines(report, "PULSE"))
    if report["tecnico"] is not None:
        lines.extend(informational_lines(report["tecnico"]["mercados"]))
    return ("\n".join(lines) + "\n").encode("utf-8")


def valid_observed(spot, pulse, as_of):
    valid = {}
    for (market, period), bars in spot.observed.items():
        if not bars or pulse["mercados"][market]["periodos"][period]["situacao"] != "atualizado":
            continue
        try:
            check_candles(bars, period, as_of)
        except ContextRejected:
            continue
        valid[market, period] = bars
    return valid


def collect_pulse(directory, as_of, settings, source, *, portfolio, coinalyze_key, cmc_key, permissions, revisions,
                  requested, reason, run_id, receipt, inputs, p04_scopes=()):
    spot = legacy.ObservedSpot(source)
    shared = legacy.Client(coinalyze_key) if coinalyze_key else None
    ts = utc_text(as_of)
    pulse_inputs = dict(inputs)
    model = pulse_inputs.pop("p04_reference", None)
    if "binance_analytics" in p04_scopes:
        pulse_inputs["p04_spot"] = True
    directory.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=6) as pool:
        kraken_job = (pool.submit(legacy.collect_kraken_private, as_of, p04_premium=True)
                      if "kraken_premium" in p04_scopes else pool.submit(legacy.collect_kraken, as_of))
        dominance_job = pool.submit(legacy.dominance, as_of)
        aggregate_job = pool.submit(legacy.collect_coinalyze, as_of, coinalyze_key, client=shared)
        paper_job = pool.submit(portfolio, as_of)
        context_job = pool.submit(legacy.collect_context, as_of)
        cmc_job = pool.submit(legacy.coinmarketcap.collect, as_of, cmc_key, "coinmarketcap" in permissions)
        pulse = build_private_pulse(spot, as_of, settings, informational=True, **pulse_inputs)
        kraken, shares, context = kraken_job.result(), dominance_job.result(), context_job.result()
        aggregate = legacy.optional_result(aggregate_job, {"fonte": "Coinalyze", "estado": "FONTE INDISPONÍVEL",
            "ativos": {}, "escopo": "Indicadores agregados sem cobertura nesta execução.", "referencia_utc": ts})
        paper = legacy.optional_result(paper_job, {"estado_dados": "FONTE INDISPONÍVEL",
            "motivo": "Estado da carteira não pôde ser validado."})
        cmc = legacy.optional_result(cmc_job, {"fonte": "CoinMarketCap", "autorizacao": "PENDENTE", "series": {},
                                              "estado": "FONTE INDISPONÍVEL", "motivo": "Não foi possível validar a resposta."})

    covered = [symbol for symbol in legacy.SYMBOLS.values()
               if legacy.has_derivative_value(kraken["mercados"].get(symbol, {}))]
    kraken.update(versao=1, modo="numerico_privado", mercados_com_valores=covered,
                  escopo="Perpétuos lineares da Kraken Futures.")
    confirmed = paper_confirmed(paper, as_of)
    dominance_ok, global_ok = legacy.dominance_gate(shares, cmc, max(as_of, int(time())))
    size_ok = len(canonical_bytes(pulse)) <= MAX_PULSE_BYTES
    technical = pulse["cobertura"]
    status = int(not (size_ok and technical["atualizados"] == technical["esperados"] == 30
                      and len(covered) == len(legacy.SYMBOLS) and dominance_ok and confirmed))
    coverage = {"modo": "PULSE", "spot": technical["atualizados"], "spot_esperado": 30, "kraken": len(covered),
                "dominancia_dias": shares.get("amostras", 0), "dominancia_cesta": shares["estado"],
                "dominancia_global_atualizada": global_ok, "coinalyze": aggregate["estado"], "coinmarketcap": cmc["estado"],
                "historico_licenciado": "NAO_AVALIADO_NESTA_COLETA", "historico_operacional_exportados": None,
                "carteira_confirmada": confirmed}
    compare = (legacy.spot_futures_comparison(valid_observed(spot, pulse, as_of), aggregate) if size_ok else
               {"estado": "NAO_AVALIADO", "motivo": "TAMANHO_PULSO_EXCEDIDO"})
    ref = {**pulse["contexto_estrategico_ref"], "artefato_origem": {"id": receipt.artifact_id,
           "sha256": receipt.artifact_sha256, "expira_em_utc": utc_text(receipt.artifact_expires_at)}}
    preliminary = any(row["estado_observacao"] in ("ABAIXO_PRELIMINAR", "RECUPERACAO_PRELIMINAR")
                      for market in pulse["mercados"].values() for row in market["macro_observacao"].values())
    reasons = (["COBERTURA_PULSO_INCOMPLETA"] if status else []) + (["OBSERVACAO_MACRO_PRELIMINAR"] if preliminary else [])
    if model is not None and model["publica"]["estado"] == "INDISPONIVEL":
        reasons.append("P04_REFERENCIA_INDISPONIVEL")
    report = {"versao": 1, "tipo": "entrega_pulso_privado_v1", "referencia_utc": ts, "revisoes": revisions,
              "tecnico": pulse if size_ok else None, "estado": "PULSE_INCOMPLETO" if status else "PULSE_COMPLETO",
              "motivo": "TAMANHO_PULSO_EXCEDIDO" if not size_ok else "COBERTURA_PULSO_INCOMPLETA" if status else None,
              "contexto_estrategico_ref": ref, "derivativos": kraken,
              "derivativos_agregados": {**{key: aggregate[key] for key in ("fonte", "estado", "escopo", "referencia_utc")},
                  "arquivo": "coinalyze.json", "comparacao_cvd_spot_futures_1h": compare},
              "dominancia": shares, "mercado_global_coinmarketcap": cmc, "contexto_institucional": context,
              "carteira_simulada": paper, "sincronizacao_fontes": legacy.timeline(pulse, kraken, shares, paper, as_of),
              "comparacao": {"estado": "NAO_AVALIADO", "explicacao": "PULSE não integra a série comparável FULL."},
              "historico_referencia": {"estado": "REFERENCIA_FULL", "referencia_utc": ref["referencia_utc"],
                                       "run_id": ref["origem"]["run_id"]},
              "solicitar_full": bool(reasons), "motivos_full": reasons,
              "limitacao": "Atualização incremental, não é radar completo nem autorização de execução."}
    if p04_scopes:
        report["analitica_p04_entrega"] = p04_metadata(p04_scopes, ts)
    if model is not None:
        report["analitica_p04_referencia"] = model["publica"]
    if "portfolio_diagnostic" in p04_scopes:
        pointer = model["publica"]
        compatible = (pointer["estado"] == "REFERENCIA_FULL"
                      and pointer["fim_modelo_utc"] == utc_text(period_boundary(as_of, "1d")))
        diagnostics = {}
        for name in ("30d", "90d"):
            result = portfolio_diagnostic(model["matrizes"].get(name) if compatible else None, paper,
                                          validated=compatible and confirmed, as_of=as_of)
            if not compatible:
                result["motivo"] = pointer["motivo"] or "MODELO_FULL_INCOMPATIVEL"
            diagnostics[name] = {"origem_modelo": "REFERENCIA_FULL" if compatible else "INDISPONIVEL",
                                 "referencia_full_utc": pointer["referencia_utc"],
                                 "fim_modelo_utc": pointer["fim_modelo_utc"] if compatible else None,
                                 "diagnostico": result}
        report["analitica_p04_carteira"] = diagnostics
    write_json(directory / "kraken.json", kraken, indent=None)
    write_json(directory / "coinalyze.json", aggregate, indent=None)
    write_json(directory / "carteira.json", paper)
    write_json(directory / "pulso_privado.json", report, indent=None)
    write_bytes(directory / "pulso_privado.md", pulse_markdown(report, coverage))
    files = {name: file_measurement(directory / name) for name in PULSE_FILES}
    item = {"estado": "REFERENCIA_FULL", "motivo": None, **ref}
    write_manifest(directory, assemble_manifest(requested, "PULSE", reason, run_id, ts, revisions, status,
                                                confirmed, item, files, p04_active=bool(p04_scopes)))
    return coverage, status


def collect_incremental_report(directory, as_of, settings, source, *, portfolio, coinalyze_key=None, cmc_key=None,
                               permissions=(), revisions=None, mode="FULL", enabled=False, run_id=None,
                               verified_full=None, p04_scopes=(), book_capture=None, slow_context=False, trades_capture=None, btc_fundamentals_capture=None, community_liquidity_capture=None, fet_capture=None, pendle_capture=None):
    scopes = normalize_p04_scopes(p04_scopes)
    require(type(mode) is str and mode in MODES and type(enabled) is bool and type(slow_context) is bool, "PARAMETROS_INVALIDOS")
    legacy_options = {"portfolio": portfolio, "coinalyze_key": coinalyze_key, "cmc_key": cmc_key,
                      "permissions": permissions, "revisions": revisions}
    if not enabled:
        require(mode == "FULL" and run_id is None and verified_full is None and not scopes, "INCREMENTAL_DESABILITADO")
        return legacy.collect_report(directory, as_of, settings, source, **legacy_options)
    require(positive_id(run_id) and callable(portfolio), "PARAMETROS_INVALIDOS")
    cut_epoch(as_of)
    config_hash(settings)
    revisions_valid(revisions)
    options = {"p04_scopes": scopes} if scopes else {}
    selected, reason, inputs = plan_mode(mode, verified_full, as_of, settings, revisions["motor"], run_id, **options)
    require(isinstance(directory, (str, os.PathLike)), "DIRETORIO_INVALIDO")
    directory = Path(directory)
    check_directory(directory)
    if selected == "PULSE":
        return collect_pulse(directory, as_of, settings, source, requested=mode, reason=reason, run_id=run_id,
                             receipt=verified_full, inputs=inputs, **legacy_options, **options)

    def completed(**result):
        full_completion(**result, as_of=as_of, settings=settings, revisions=revisions, requested=mode, reason=reason,
                        run_id=run_id)

    if book_capture is not None:
        options["book_capture"] = book_capture
    if slow_context:
        options["slow_context"] = True
    if trades_capture is not None:
        options["trades_capture"] = trades_capture
    if btc_fundamentals_capture is not None:
        options["btc_fundamentals_capture"] = btc_fundamentals_capture
    if community_liquidity_capture is not None:
        options["community_liquidity_capture"] = community_liquidity_capture
    if fet_capture is not None:
        options["fet_capture"] = fet_capture
    if pendle_capture is not None:
        options["pendle_capture"] = pendle_capture
    return legacy.collect_report(directory, as_of, settings, source, on_full_complete=completed, informational=True,
                                 **legacy_options, **options)
