"""Validadores puros para checkpoints e recibos da carteira simulada."""

import json
import re
from datetime import datetime, timezone
from hashlib import sha256
from math import isclose, isfinite
from urllib.parse import urlsplit

from .market import BITSTAMP, utc_text
from .paper_portfolio import OBSERVATIONS, exposure, needs_open, pending_decisions, validate_instruction_v2
from . import paper_limit as limits


class IntegrityError(ValueError):
    def __init__(self, code):
        super().__init__(code)
        self.code = code


INPUT_ERRORS = (ValueError, KeyError, TypeError, ArithmeticError)
BUY, SELL = "COMPRA_SPOT", "VENDA_SPOT"
INSTRUCTIONS = OBSERVATIONS | {BUY, SELL}
SNAPSHOT_FIELDS = {"head": 40, "account_sha256": 64, "decisions_sha256": 64, "checkpoint_sha256": 64}
SAME_CURSOR_FIELDS = {"estado_dados", "candle_faltante_utc", "mercados_com_lacuna", "erros_por_mercado", "decisoes_processadas"}
DECISIONS_PATH = "carteira/decisoes-adicionais.json"


def require(condition, code):
    if not condition:
        raise IntegrityError(code)


def sha256_bytes(raw):
    return sha256(raw).hexdigest()


def finite(value):
    return type(value) is int or type(value) is float and isfinite(value)


def json_types(value):
    kind = type(value)
    if kind is dict:
        for key, item in value.items():
            require(type(key) is str, "JSON_INVALID")
            json_types(item)
    elif kind is list:
        for item in value:
            json_types(item)
    else:
        require(value is None or kind in (bool, str) or finite(value), "JSON_INVALID")


def canonical(value):
    try:
        json_types(value)
        return json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8")
    except INPUT_ERRORS + (RecursionError,) as error:
        raise IntegrityError("JSON_INVALID") from error


def unique_object(pairs):
    out = {}
    for key, value in pairs:
        require(key not in out, "JSON_INVALID")
        out[key] = value
    return out


def reject_constant(_):
    raise IntegrityError("JSON_INVALID")


def strict_load(raw):
    require(type(raw) is bytes, "JSON_INVALID")
    try:
        value = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object, parse_constant=reject_constant)
        canonical(value)
        return value
    except INPUT_ERRORS + (RecursionError,) as error:
        raise IntegrityError("JSON_INVALID") from error


def prefix_of(old, new):
    require(type(old) is list and type(new) is list, "JSON_INVALID")
    left = canonical(old)
    canonical(new)
    return len(old) <= len(new) and left == canonical(new[:len(old)])


def time_utc(value, *, minute=False):
    require(type(value) is str, "TIME_INVALID")
    try:
        epoch = int(datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp())
        require(utc_text(epoch) == value and (not minute or epoch % 60 == 0), "TIME_INVALID")
        return epoch
    except INPUT_ERRORS + (OSError,) as error:
        raise IntegrityError("TIME_INVALID") from error


def git_hex(value, length):
    return type(value) is str and re.fullmatch(rf"[0-9a-f]{{{length}}}", value) is not None


def identifier(value):
    return type(value) is str and bool(value.strip())


def decision_minute(decision):
    return time_utc(decision["entrada_utc" if decision["lado"] == BUY else "decidido_utc"], minute=True)


def similar(left, right):
    return isclose(left, right, rel_tol=1e-10, abs_tol=1e-6)


def nonnegative_int(value):
    return type(value) is int and value >= 0


def check_receipts(state, published, cursor, migration_count=None):
    receipts = state["decisoes_processadas"]
    require(type(receipts) is list and bool(receipts), "CHECKPOINT_INVALID")
    buys, ids, received = {}, set(), []
    for i, receipt in enumerate(receipts):
        decision, status = receipt["decisao"], receipt["estado"]
        token, side = decision["id"], decision["lado"]
        new_limits = migration_count is not None and i > migration_count
        if new_limits and (limits.is_limit(decision) or limits.is_cancel(decision)):
            allowed = "REGISTRADA" if limits.is_limit(decision) else "APLICADA"
            reason = receipt.get("motivo")
            valid = (receipt.keys() == {"decisao","estado","motivo"} and
                     (status==allowed and reason is None or status=="RECUSADA" and identifier(reason)))
            if valid and status=="RECUSADA" and limits.is_cancel(decision):
                valid = reason.startswith("INTEGRIDADE:") or reason in {"CANCEL_UNKNOWN","CANCEL_MARKET","CANCEL_TOO_EARLY",
                    "CANCEL_TERMINAL","A decisão chegou após o fechamento já processado."}
        elif i == 0:
            valid = status == "IMPORTADA" and side == BUY
        else:
            valid = (status == "RECUSADA" and side in INSTRUCTIONS or status == "REGISTRADA" and side in OBSERVATIONS
                     or status == "APLICADA" and side in (BUY, SELL))
        require(valid and identifier(token) and token not in ids, "CHECKPOINT_INVALID")
        minute = decision_minute(decision)
        execution = needs_open(decision) or new_limits and limits.is_cancel(decision)
        require(minute <= cursor and (minute < cursor or status != "APLICADA" or not execution),
                "CHECKPOINT_INVALID")
        ids.add(token)
        received.append(decision)
        if side == BUY and status in ("IMPORTADA", "APLICADA"):
            buys[token] = canonical(decision)
    require(prefix_of(received, published), "CHECKPOINT_INVALID")
    return buys


def check_valuation(state):
    capital, cash, equity, invested = (state[key] for key in
        ("capital_inicial_usd", "caixa_usd", "patrimonio_usd", "exposicao_usd"))
    realized, unrealized, return_pct, fees, peak, drawdown = (state[key] for key in
        ("realizado_usd", "resultado_nao_realizado_usd", "retorno_pct", "taxas_usd", "pico_patrimonio_usd", "drawdown_max_pct"))
    require(all(finite(value) for value in (capital, cash, equity, invested, realized, unrealized, return_pct, fees, peak, drawdown)),
            "CHECKPOINT_INVALID")
    require(capital > 0 and min(cash, equity, invested, fees) >= 0 and peak >= capital and 0 <= drawdown <= 100,
            "CHECKPOINT_INVALID")
    current_dd = 100 * (1 - equity / peak)
    require(similar(equity, cash + invested) and similar(invested, exposure(state)) and
            similar(realized + unrealized, equity - capital) and similar(return_pct, 100 * (equity / capital - 1)) and
            (peak >= equity or similar(peak, equity)) and (drawdown >= current_dd or similar(drawdown, current_dd)),
            "CHECKPOINT_INVALID")


def validate_checkpoint(state, account, decisions, markets, *, limit_policy=None, migration_count=None):
    try:
        require(type(state) is dict and type(account) is dict and type(decisions) is list and
                all(type(decision) is dict for decision in decisions), "CHECKPOINT_INVALID")
        canonical(state)
        v3 = limit_policy is not None
        require(type(state["versao"]) is int and state["versao"] == (3 if v3 else 2) and state["moeda"] == "USD"
                and (nonnegative_int(migration_count) if v3 else migration_count is None), "CHECKPOINT_INVALID")
        require(canonical(state["capital_inicial_usd"]) == canonical(account["capital_inicial_usd"]) and
                canonical(state["decisao_inicial"]) == canonical(account["decisao"]), "CHECKPOINT_INVALID")
        cursor = time_utc(state["referencia_utc"], minute=True)
        require(decision_minute(account["decisao"]) == validate_instruction_v2(account["decisao"], markets),
                "CHECKPOINT_INVALID")
        published = [account["decisao"], *decisions]
        for decision in published:
            require(identifier(decision["id"]), "CHECKPOINT_INVALID")
            decision_minute(decision)
        buys = check_receipts(state, published, cursor, migration_count)
        pending_decisions(state, decisions, markets, limit_policy=limit_policy, migration_count=migration_count)

        positions, marks, closed, counts = (state[key] for key in
            ("posicoes", "marcacoes_usd", "operacoes_encerradas", "candles_por_mercado"))
        require(type(positions) is dict and type(marks) is dict and type(closed) is list and type(counts) is dict,
                "CHECKPOINT_INVALID")
        require(BITSTAMP in marks and all(finite(value) and value > 0 for value in marks.values()), "CHECKPOINT_INVALID")
        require(nonnegative_int(state["candles_verificados"]) and all(nonnegative_int(value) for value in counts.values()),
                "CHECKPOINT_INVALID")
        fills = limits.validate_order_state(state, decisions, migration_count, cursor) if v3 else {}
        if v3:
            require(len(state["decisoes_processadas"]) >= 1 + migration_count, "CHECKPOINT_INVALID")
            buys.update({token:canonical(state["ordens_limite"][token]["decisao"]) for token in fills})
            for receipt in state["decisoes_processadas"][1 + migration_count:]:
                decision = receipt["decisao"]
                if decision["lado"] == BUY and receipt["estado"] == "APLICADA":
                    trade = receipt.get("execucao")
                    minute = decision_minute(decision)
                    require(limits.supports_proof(decision, migration_count, limit_policy, migration_count)
                            and type(trade) is dict and finite(trade.get("preco_usd")) and trade["preco_usd"] > 0
                            and trade.get("mercado") == decision["mercado"]
                            and time_utc(trade.get("inicio_candle_utc"), minute=True) == minute
                            and time_utc(trade.get("confirmado_em_utc"), minute=True) == minute + limits.MINUTE,
                            "CHECKPOINT_INVALID")
                    fills[decision["id"]] = trade
        registered = set()
        for market, position in positions.items():
            quantity, decision = position["quantidade"], position["decisao"]
            token = decision["id"]
            require(finite(quantity) and quantity > 0 and decision["mercado"] == market and market in marks and
                    token not in registered and canonical(decision) == buys.get(token), "CHECKPOINT_INVALID")
            if token in fills:
                require(canonical(position.get("entrada_simulada"))==canonical(fills[token])
                        and similar(quantity,decision["alocado_usd"]/fills[token]["preco_usd"]),"CHECKPOINT_INVALID")
            registered.add(token)
        for operation in closed:
            decision = operation["decisao"]
            token = decision["id"]
            require(type(operation["saida"]) is dict and token not in registered and canonical(decision) == buys.get(token),
                    "CHECKPOINT_INVALID")
            if token in fills:
                require(canonical(operation.get("entrada_simulada"))==canonical(fills[token]),"CHECKPOINT_INVALID")
            registered.add(token)
        require(registered == set(buys), "CHECKPOINT_INVALID")
        check_valuation(state)
    except INPUT_ERRORS as error:
        raise IntegrityError("CHECKPOINT_INVALID") from error


def restore_official(official_raw, expected_sha256, account, decisions, markets, *, limit_policy=None, migration_count=None):
    require(official_raw is not None, "CHECKPOINT_MISSING")
    require(type(official_raw) is bytes and git_hex(expected_sha256, 64) and sha256_bytes(official_raw) == expected_sha256,
            "CHECKPOINT_HASH")
    state = strict_load(official_raw)
    validate_checkpoint(state, account, decisions, markets, limit_policy=limit_policy, migration_count=migration_count)
    return state


def validate_transition(previous, current, account, previous_decisions, current_decisions, markets, *, limit_policy=None,
                        migration_count=None):
    validate_checkpoint(previous, account, previous_decisions, markets, limit_policy=limit_policy, migration_count=migration_count)
    validate_checkpoint(current, account, current_decisions, markets, limit_policy=limit_policy, migration_count=migration_count)
    require(prefix_of(previous_decisions, current_decisions), "DECISION_PREFIX")
    require(prefix_of(previous["decisoes_processadas"], current["decisoes_processadas"]), "RECEIPT_PREFIX")
    require(prefix_of(previous["operacoes_encerradas"], current["operacoes_encerradas"]), "CLOSED_PREFIX")
    old = time_utc(previous["referencia_utc"], minute=True)
    new = time_utc(current["referencia_utc"], minute=True)
    require(new >= old, "CURSOR_REGRESSION")
    require(current["candles_verificados"] >= previous["candles_verificados"] and
            all(current["candles_por_mercado"].get(market, -1) >= count
                for market, count in previous["candles_por_mercado"].items()) and
            all(current[key] >= previous[key] or similar(current[key], previous[key])
                for key in ("taxas_usd", "pico_patrimonio_usd", "drawdown_max_pct")), "COUNTER_REGRESSION")
    if limit_policy is not None:
        limits.validate_order_transition(previous,current,old,new)
    if new == old:
        def immutable(state):
            ignored = SAME_CURSOR_FIELDS | limits.CHECKPOINT_FIELDS if limit_policy is not None else SAME_CURSOR_FIELDS
            return {key: value for key, value in state.items() if key not in ignored}

        extra = current["decisoes_processadas"][len(previous["decisoes_processadas"]):]
        require(canonical(immutable(previous)) == canonical(immutable(current)) and
                all(item["estado"] in ("RECUSADA", "REGISTRADA") and decision_minute(item["decisao"]) <= new
                    for item in extra), "SAME_CURSOR_CONFLICT")


def publication_guard(expected, observed):
    for snapshot in (expected, observed):
        require(type(snapshot) is dict and snapshot.keys() == SNAPSHOT_FIELDS.keys() and
                all(git_hex(snapshot[key], length) for key, length in SNAPSHOT_FIELDS.items()), "SNAPSHOT_INVALID")
    require(expected == observed, "SNAPSHOT_CHANGED")


def receipt_inputs(expected_repo, expected_issue_url, allowed_user_ids, decisions, index, observed_at, expected_commit,
                   is_ancestor, *, limit_policy=None, migration_count=None):
    try:
        require(type(expected_repo) is str and re.fullmatch(r"[\w.-]+/[\w.-]+", expected_repo) is not None and
                type(expected_issue_url) is str and expected_issue_url == expected_issue_url.strip(), "INPUT_INVALID")
        issue = urlsplit(expected_issue_url)
        require(issue.scheme in ("https", "http") and bool(issue.hostname) and type(allowed_user_ids) in (set, frozenset) and
                all(type(user_id) is int and user_id > 0 for user_id in allowed_user_ids) and type(decisions) is list and
                nonnegative_int(index) and index < len(decisions) and (expected_commit is None or git_hex(expected_commit, 40)) and
                (is_ancestor is None or type(is_ancestor) is bool), "INPUT_INVALID")
        canonical(decisions)
        if limit_policy is not None:
            limits.validate_limit_policy(limit_policy)
            require(nonnegative_int(migration_count) and migration_count<=len(decisions),"INPUT_INVALID")
        else:
            require(migration_count is None,"INPUT_INVALID")
        ids = set()
        for i, decision in enumerate(decisions):
            token = decision["id"]
            v3 = limit_policy is not None and i>=migration_count
            permitted = decision["lado"] in INSTRUCTIONS or v3 and limits.is_cancel(decision)
            require(permitted and identifier(token) and token not in ids, "INPUT_INVALID")
            if v3 and limits.is_limit(decision):
                limits.validate_limit_instruction(decision,limits.PREFERRED_MARKETS)
            elif v3 and limits.is_cancel(decision):
                from .providers.portfolio_spot import MARKETS
                limits.validate_cancel_instruction(decision,MARKETS)
            else:
                require(not limits.is_limit(decision),"INPUT_INVALID")
            ids.add(token)
            decision_minute(decision)
        return time_utc(observed_at), decision_minute(decisions[index])
    except INPUT_ERRORS as error:
        raise IntegrityError("INPUT_INVALID") from error


def receipt_body(body, expected_repo):
    try:
        require(type(body) is str and body.startswith("CR-PROOF-V1\n"), "BODY_INVALID")
        payload = strict_load(body[len("CR-PROOF-V1\n"):].encode("utf-8"))
        require(type(payload) is dict and payload.keys() == {"repo", "path", "commit", "sha256", "start", "items"} and
                payload["repo"] == expected_repo and payload["path"] == DECISIONS_PATH and
                git_hex(payload["commit"], 40) and git_hex(payload["sha256"], 64), "BODY_INVALID")
        return payload
    except INPUT_ERRORS as error:
        raise IntegrityError("BODY_INVALID") from error


def verify_batch(payload, decisions, index, *, pending):
    start, items = payload["start"], payload["items"]
    require(nonnegative_int(start) and type(items) is list and bool(items) and start <= index < start + len(items) <= len(decisions),
            "BATCH_MISMATCH")
    batch = decisions[start:start + len(items)] if pending else decisions[start:]
    expected = [{"id": item["id"], "execution_utc": utc_text(decision_minute(item))} for item in batch]
    require(canonical(items) == canonical(expected), "BATCH_MISMATCH")
    return batch


def verify_receipt(comment, *, expected_repo, expected_issue_url, allowed_user_ids, current_decisions, index, commit_raw,
                   is_ancestor, listing_complete, observed_at, expected_commit=None, limit_policy=None, migration_count=None):
    observed, execution = receipt_inputs(expected_repo, expected_issue_url, allowed_user_ids, current_decisions, index,
                                         observed_at, expected_commit, is_ancestor,limit_policy=limit_policy,migration_count=migration_count)
    evidence = {"comment_id": None, "commit": None, "created_at": None}

    def result(state, reason):
        return {"state": state, "reason": reason, **evidence}

    if listing_complete is not True:
        return result("PENDENTE", "INCOMPLETE_LIST")
    if comment is None:
        return result("PENDENTE", "BEFORE_EXECUTION") if observed < execution else result("RECUSADA", "MISSING_PROOF")
    try:
        require(type(comment) is dict and type(comment.get("id")) is int and comment["id"] > 0, "COMMENT_INVALID")
        evidence["comment_id"] = comment["id"]
        require(comment.get("issue_url") == expected_issue_url, "ISSUE_MISMATCH")
        user = comment.get("user")
        require(type(user) is dict and type(user.get("id")) is int, "COMMENT_INVALID")
        require(user["id"] in allowed_user_ids, "AUTHOR_MISMATCH")
        created, updated = time_utc(comment.get("created_at")), time_utc(comment.get("updated_at"))
        evidence["created_at"] = comment["created_at"]
        require(created == updated, "EDITED")
        require(created <= observed, "FUTURE_PROOF")
        require(created < execution, "LATE_PROOF")
        payload = receipt_body(comment.get("body"), expected_repo)
        evidence["commit"] = payload["commit"]
        require(expected_commit is None or expected_commit == payload["commit"], "COMMIT_MISMATCH")
        require(is_ancestor is not False, "NOT_ANCESTOR")
        unverified = is_ancestor is None or commit_raw is None
        if unverified:
            batch = verify_batch(payload, current_decisions, index, pending=True)
        else:
            require(type(commit_raw) is bytes, "BATCH_MISMATCH")
            require(sha256_bytes(commit_raw) == payload["sha256"], "HASH_MISMATCH")
            try:
                document = strict_load(commit_raw)
            except IntegrityError as error:
                raise IntegrityError("BATCH_MISMATCH") from error
            require(type(document) is list, "BATCH_MISMATCH")
            require(prefix_of(document, current_decisions), "PREFIX_MISMATCH")
            batch = verify_batch(payload, document, index, pending=False)
        require(all(created < decision_minute(item) for item in batch), "LATE_PROOF")
        start=payload["start"]
        if limit_policy is not None:
            require(not start<migration_count<start+len(batch),"BATCH_MISMATCH")
        require(all(item["lado"] != BUY or item.get("execucao") == "ABERTURA_1M"
                    or limit_policy is not None and i>=migration_count and limits.is_limit(item)
                    for i,item in enumerate(batch,start=start)), "OPEN_MODE_REQUIRED")
    except IntegrityError as error:
        return result("RECUSADA", "COMMENT_INVALID" if error.code == "TIME_INVALID" else error.code)
    if unverified:
        return result("PENDENTE", "UNVERIFIED_COMMIT")
    return result("VALIDA", "OK")
