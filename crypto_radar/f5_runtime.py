"""Candidate-only F5 orchestration around one unchanged incremental collection."""
from dataclasses import asdict, dataclass
from pathlib import Path

from .f5_private import _clock_value
from .f5_runtime_capture import Observation
from .f5_runtime_delivery import legacy_binding, read_verified, write_sidecar
from .f5_runtime_metrics import MODULES, TTL, quality, series
from .f5_runtime_policy import CATALOG, LIVE, authorized, verify_policy
from .incremental_delivery import collect_incremental_report


@dataclass(frozen=True)
class Supplement:
    reason: str
    directory: Path | None = None
    size: int = 0
    publishable: bool = False


@dataclass(frozen=True)
class Collection:
    legacy: tuple
    supplement: Supplement


def collect_f5_runtime(directory, as_of, settings, source, *, requested=False, authority=None,
                       policy_bytes=None, clock=None, **options):
    """Call the legacy entry point exactly once and preserve its tuple and exceptions."""
    if requested is not True:
        return Collection(collect_incremental_report(directory, as_of, settings, source, **options),
                          Supplement("NA_DESABILITADO"))
    try:
        grants = verify_policy(policy_bytes, authority)
        if (authority.cut != as_of or authority.run_id != options.get("run_id")
                or options.get("enabled") is not True
                or options.get("mode", "FULL") not in ("AUTO", authority.mode)
                or options.get("revisions") != {"motor": authority.engine, "workflow": authority.dispatcher}
                or not callable(clock)):
            raise ValueError("NA_AUTORIDADE")
        grants = {k: v for k, v in grants.items() if authorized(v, as_of)
                  and (authority.mode == "FULL" or k[1] == "4h")}
    except (ValueError, OSError, TypeError, KeyError, RecursionError, ArithmeticError):
        return Collection(collect_incremental_report(directory, as_of, settings, source, **options),
                          Supplement("NA_AUTORIDADE"))
    if not grants:
        return Collection(collect_incremental_report(directory, as_of, settings, source, **options),
                          Supplement("NA_DIREITO_PENDENTE"))
    observation = Observation(source, grants, as_of, authority.mode, clock)
    with observation.observe():
        legacy = collect_incremental_report(directory, as_of, settings, observation, **options)
    if type(legacy[1]) is not int or legacy[1] != 0:
        return Collection(legacy, Supplement("NA_LEGADO"))
    reason = "NA_SUPLEMENTO"
    try:
        target = Path(directory).absolute()
        decision = _clock_value(clock)
        if decision is None or not as_of <= decision or decision - as_of > 360:
            return Collection(legacy, Supplement("NA_CAUSALIDADE"))
        if not any(authorized(grant, decision) for grant in grants.values()):
            return Collection(legacy, Supplement("NA_DIREITO_PENDENTE"))
        expiry = decision + TTL
        reason = "NA_VINCULO_INVALIDO"
        binding = legacy_binding(target, authority, options.get("mode", "FULL"))
        reason = "NA_COMPOSICAO"
        rows = {k: series(k, observation.records.get(k, (None, 0))[0], grants.get(k),
                          authority, decision, expiry) for k in CATALOG}
        q1 = quality(rows, grants, authority, decision, expiry)
        envelope = dict(version=1, identity=asdict(authority), legacy=binding, decision_s=decision,
                        valid_until_s=expiry, series={"/".join(k): v for k, v in rows.items()},
                        quality=q1, modules=MODULES)
        reason = "NA_SUPLEMENTO"
        path, size = write_sidecar(target, authority, binding, envelope)
    except (ValueError, OSError, TypeError, KeyError, IndexError, RecursionError, ArithmeticError):
        return Collection(legacy, Supplement(reason))
    return Collection(legacy, Supplement("DISPONIVEL", path, size, authority.scope == LIVE))


__all__ = ("collect_f5_runtime", "read_verified")
