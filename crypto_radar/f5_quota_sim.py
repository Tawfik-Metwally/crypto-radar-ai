"""Virtual, shared Coinalyze quota. This simulation never issues requests."""

from collections import deque
import json

_ENDPOINTS = (
    "future-markets", "exchanges", "spot-markets", "funding-rate", "predicted-funding-rate",
    "open-interest", "open-interest-history", "funding-rate-history", "liquidation-history",
    "long-short-ratio-history", "ohlcv-history",
)
_WINDOW = 60100
_SLOTS = 36


def _integer(value, minimum=0):
    return type(value) is int and value >= minimum


def _id(value):
    return isinstance(value, str) and 0 < len(value) <= 100 and all(
        c.isascii() and (c.isalnum() or c in "_.:-") for c in value)


def _ordered(tasks):
    table = {}
    for task in tasks:
        if not isinstance(task, dict):
            raise ValueError("TAREFA_INVALIDA")
        key, cost, endpoint = (task.get(k) for k in ("id", "cost", "endpoint"))
        deps = task.get("requires")
        http, retry, deadline = (task.get(k) for k in ("http", "retry_after_s", "deadline_ms"))
        if (not _id(key) or key in table or not _integer(cost) or cost > 20
                or cost == 0 and endpoint != "exchanges" or endpoint not in _ENDPOINTS
                or endpoint in _ENDPOINTS[:3] and cost > 1
                or task.get("group") not in ("DERIVATIVOS", "SPOT")
                or not isinstance(deps, list) or len(deps) > 256
                or not all(map(_id, deps)) or len(deps) != len(set(deps))
                or not _integer(task.get("duration_ms")) or type(task.get("priority")) is not int
                or http is not None and not (_integer(http, 100) and http <= 599)
                or retry is not None and not _integer(retry)
                or deadline is not None and not _integer(deadline)):
            raise ValueError("TAREFA_INVALIDA")
        table[key] = task
    done, remaining, order = set(), set(table), []
    while remaining:
        eligible = [k for k in remaining if set(table[k]["requires"]) <= done]
        if not eligible:
            raise ValueError("DEPENDENCIAS_INVALIDAS")
        first = min(eligible, key=lambda k: (table[k]["priority"], k))
        remaining.remove(first)
        done.add(first)
        order.append(table[first])
    return order


def simulate(tasks, *, start_ms, deadline_ms, policy):
    """Schedule fixed-priority synthetic tasks on a single virtual clock."""
    if (not isinstance(tasks, (list, tuple)) or len(tasks) > 256 or not _integer(start_ms)
            or not _integer(deadline_ms, start_ms) or policy not in ("LEGADO_MODELO", "PROTEGE_HIST_MODELO")):
        raise ValueError("PARAMETROS_QUOTA")
    order = _ordered(tasks)
    t, cooldown = start_ms, start_ms
    reservations, ready, entries = deque(), {}, []
    exchanges_cached, stop, total = False, None, 0
    for task in order:
        key, cost, endpoint = task["id"], task["cost"], task["endpoint"]
        deadline = task.get("deadline_ms")
        deadline = min(deadline_ms, deadline) if deadline is not None else deadline_ms
        duration = task["duration_ms"]
        row = {"id": key, "endpoint": endpoint, "group": task["group"], "start_ms": None,
               "end_ms": None, "duration_ms": None, "http": None, "units": 0,
               "cooldown_until_ms": None, "retry_after_s": None, "potencial": False, "motivo": None}
        if not all(ready[dep] for dep in task["requires"]):
            row.update(estado="NA_DEPENDENCIA", motivo="PREREQUISITO")
        elif stop is not None:
            row.update(estado="BLOQUEADO_HTTP", motivo=stop)
        elif endpoint == "exchanges" and exchanges_cached and t < deadline:
            row.update(estado="CACHE", start_ms=t, end_ms=t, duration_ms=0, potencial=True)
        else:
            if cost == 0:
                # Unprimed cache placeholders cannot create an uncharged request.
                row.update(estado="NA_DEPENDENCIA", motivo="CACHE_NAO_DISPONIVEL")
                entries.append(row)
                ready[key] = False
                continue
            proposed = max(t, cooldown)
            live = deque(reservations)
            while True:
                while live and proposed - live[0][0] >= _WINDOW:
                    live.popleft()
                if sum(units for _, units in live) + cost <= _SLOTS:
                    break
                proposed = live[0][0] + _WINDOW
            if proposed >= deadline or proposed + duration > deadline:
                row.update(estado="OMITIDO_ORCAMENTO", motivo="PRAZO")
            else:
                http, retry = task.get("http"), task.get("retry_after_s")
                live.append((proposed, cost))
                reservations = live
                total += cost
                t = proposed + duration
                row.update(estado="RESERVADO", start_ms=proposed, end_ms=t, duration_ms=duration,
                           http=http, units=cost, potencial=http == 200, retry_after_s=retry)
                if http == 200 and endpoint == "exchanges":
                    exchanges_cached = True
                if http in (401, 403, 451):
                    stop = "HTTP_" + str(http)
                elif http == 429:
                    if retry is not None and retry > 60:
                        stop = "RETRY_AFTER_EXCESSIVO"
                    else:
                        cooldown = t + 1000 * (60 if retry is None else retry)
                        row["cooldown_until_ms"] = cooldown
                if http is None:
                    row["motivo"] = "HTTP_INDETERMINADO"
        entries.append(row)
        ready[key] = row["potencial"]
    out = {"versao": 1, "policy": policy, "start_ms": start_ms, "deadline_ms": deadline_ms,
           "end_ms": t, "janela_ms": _WINDOW, "slots": _SLOTS, "units": total,
           "reservas": sum(r["estado"] == "RESERVADO" for r in entries),
           "cache": sum(r["estado"] == "CACHE" for r in entries),
           "omitidas": sum(not r["potencial"] and r["estado"] != "RESERVADO" for r in entries),
           "stop": stop, "tarefas": entries}
    if len(json.dumps(out, allow_nan=False, sort_keys=True, separators=(",", ":")).encode()) > 256 * 1024:
        raise ValueError("LIMITE_QUOTA")
    return out
