"""Guard oficial e planejamento temporal da carteira. Sem I/O."""

import re
from copy import deepcopy

from .paper import MINUTE
from .paper_integrity import (
    IntegrityError, canonical, decision_minute, git_hex, identifier, nonnegative_int, receipt_body, require,
    restore_official, sha256_bytes, strict_load, time_utc, validate_checkpoint, validate_transition,
    verify_batch, verify_receipt,
)


GUARD_CAP = 1024 * 1024
PROOF_HEADER = "CR-PROOF-V1\n"
GUARD_FIELDS = {"version", "anchor", "checkpoint_sha256", "decision_count", "decision_prefix_sha256", "accepted"}
ANCHOR_FIELDS = {"head", "account_sha256", "decisions_sha256", "checkpoint_sha256", "cursor",
                 "decision_count", "decision_prefix_sha256", "policy_sha256"}
ACCEPTED_FIELDS = {"start", "count", "comment_id", "comment_sha256", "commit", "document_sha256", "created_at", "user_id"}
VERDICT_FIELDS = {"state", "reason", "comment_id", "commit", "created_at"}


def digest(value):
    return sha256_bytes(canonical(value))


def positive_int(value):
    return type(value) is int and value > 0


def validate_policy(policy):
    require(type(policy) is dict and policy.keys() == {"version", "repo", "issue_url", "allowed_user_ids"},
            "ANCHOR_INVALID")
    repo, url, users = policy["repo"], policy["issue_url"], policy["allowed_user_ids"]
    require(policy["version"] == "P01C_V1" and type(repo) is str
            and re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repo) is not None
            and type(url) is str and re.fullmatch(rf"https://api\.github\.com/repos/{re.escape(repo)}/issues/[1-9][0-9]*", url)
            is not None and type(users) is list and bool(users) and all(positive_int(user) for user in users)
            and users == sorted(set(users)), "ANCHOR_INVALID")


def guard_size(guard):
    require(len(canonical(guard)) + 1 <= GUARD_CAP, "GUARD_INVALID")


def buys_use_v2(decisions):
    return all(decision["lado"] != "COMPRA_SPOT" or
               (type(decision.get("versao_execucao")) is int and decision["versao_execucao"] == 2
                and decision.get("execucao") == "ABERTURA_1M") for decision in decisions)


def make_guard(head, account_raw, decisions_raw, checkpoint_raw, markets, policy):
    validate_policy(policy)
    require(git_hex(head, 40), "ANCHOR_INVALID")
    account, decisions, book = map(strict_load, (account_raw, decisions_raw, checkpoint_raw))
    validate_checkpoint(book, account, decisions, markets)
    count = len(decisions)
    require(len(book["decisoes_processadas"]) == 1 + count, "ANCHOR_PENDING")
    anchor = {"head": head, "account_sha256": sha256_bytes(account_raw), "decisions_sha256": sha256_bytes(decisions_raw),
              "checkpoint_sha256": sha256_bytes(checkpoint_raw), "cursor": book["referencia_utc"], "decision_count": count,
              "decision_prefix_sha256": digest(decisions), "policy_sha256": digest(policy)}
    guard = {"version": 1, "anchor": anchor, "checkpoint_sha256": anchor["checkpoint_sha256"],
             "decision_count": count, "decision_prefix_sha256": anchor["decision_prefix_sha256"], "accepted": []}
    guard_size(guard)
    return guard


def validate_accepted(accepted, anchor_count, guard_count, decisions, users):
    require(type(accepted) is list, "GUARD_INVALID")
    end, comments, covered = anchor_count, set(), set()
    for row in accepted:
        require(type(row) is dict and row.keys() == ACCEPTED_FIELDS, "GUARD_INVALID")
        start, count, comment_id = (row[key] for key in ("start", "count", "comment_id"))
        require(nonnegative_int(start) and positive_int(count) and end <= start and start + count <= guard_count
                and positive_int(comment_id) and comment_id not in comments and positive_int(row["user_id"])
                and row["user_id"] in users and git_hex(row["commit"], 40)
                and all(git_hex(row[key], 64) for key in ("comment_sha256", "document_sha256")), "GUARD_INVALID")
        try:
            created = time_utc(row["created_at"])
            batch = decisions[start:start + count]
            require(buys_use_v2(batch) and all(created < decision_minute(item) for item in batch), "GUARD_INVALID")
        except IntegrityError as error:
            raise IntegrityError("GUARD_INVALID") from error
        end = start + count
        covered.update(range(start, end))
        comments.add(comment_id)
    return covered


def validate_guard(guard, *, expected_anchor_digest, policy, account_raw, decisions_raw, checkpoint_raw, markets):
    validate_policy(policy)
    require(type(guard) is dict and guard.keys() == GUARD_FIELDS and type(guard["version"]) is int
            and guard["version"] == 1 and nonnegative_int(guard["decision_count"])
            and all(git_hex(guard[key], 64) for key in ("checkpoint_sha256", "decision_prefix_sha256")), "GUARD_INVALID")
    guard_size(guard)
    anchor = guard["anchor"]
    require(type(anchor) is dict and anchor.keys() == ANCHOR_FIELDS and git_hex(anchor["head"], 40)
            and nonnegative_int(anchor["decision_count"])
            and all(git_hex(anchor[key], 64) for key in ANCHOR_FIELDS if key.endswith("_sha256"))
            and git_hex(expected_anchor_digest, 64) and digest(anchor) == expected_anchor_digest
            and digest(policy) == anchor["policy_sha256"] and type(account_raw) is bytes
            and sha256_bytes(account_raw) == anchor["account_sha256"], "ANCHOR_INVALID")
    try:
        anchor_time = time_utc(anchor["cursor"], minute=True)
    except IntegrityError as error:
        raise IntegrityError("ANCHOR_INVALID") from error
    account, decisions = strict_load(account_raw), strict_load(decisions_raw)
    first, count = anchor["decision_count"], guard["decision_count"]
    require(type(decisions) is list and first <= count <= len(decisions)
            and digest(decisions[:first]) == anchor["decision_prefix_sha256"]
            and digest(decisions[:count]) == guard["decision_prefix_sha256"], "DECISION_PREFIX")
    book = restore_official(checkpoint_raw, guard["checkpoint_sha256"], account, decisions, markets)
    receipts = book["decisoes_processadas"][1:]
    require(first <= len(receipts) <= count and time_utc(book["referencia_utc"], minute=True) >= anchor_time,
            "GUARD_INVALID")
    covered = validate_accepted(guard["accepted"], first, count, decisions, policy["allowed_user_ids"])
    require(all(receipt["estado"] == "RECUSADA" or index in covered
                for index, receipt in enumerate(receipts[first:], start=first)), "GUARD_INVALID")
    return account, decisions, book


def stable_comment(row):
    return {"id": row["id"], "issue_url": row["issue_url"], "user_id": row["user"]["id"],
            "created_at": row["created_at"], "updated_at": row["updated_at"], "body": row["body"]}


def listing_rows(comments, issue_url):
    require(type(comments) is list, "INCOMPLETE_LIST")
    last = 0
    for row in comments:
        data = stable_comment(row)
        require(positive_int(data["id"]) and data["id"] > last and data["issue_url"] == issue_url
                and positive_int(data["user_id"]) and type(data["body"]) is str, "INCOMPLETE_LIST")
        time_utc(data["created_at"])
        time_utc(data["updated_at"])
        canonical(data)
        last = data["id"]
    return {row["id"]: row for row in comments}


def proof_claim(row, repo, count):
    payload = receipt_body(row["body"], repo)
    start, items = payload["start"], payload["items"]
    require(nonnegative_int(start) and start < count and type(items) is list and bool(items), "UNATTRIBUTABLE_PROOF")
    return start, start + len(items), payload


def verdict(state, reason, *, comment_id=None, commit=None, created_at=None):
    return {"state": state, "reason": reason, "comment_id": comment_id, "commit": commit, "created_at": created_at}


def accepted_entry(row, payload):
    return {"start": payload["start"], "count": len(payload["items"]), "comment_id": row["id"],
            "comment_sha256": digest(stable_comment(row)), "commit": payload["commit"], "document_sha256": payload["sha256"],
            "created_at": row["created_at"], "user_id": row["user"]["id"]}


def historical_proofs(accepted, rows, policy, decisions, observed):
    for entry in accepted:
        try:
            row = rows[entry["comment_id"]]
            start, end, body = proof_claim(row, policy["repo"], len(decisions))
            require(accepted_entry(row, body) == entry and row["user"]["id"] in policy["allowed_user_ids"]
                    and row["created_at"] == row["updated_at"] and time_utc(row["created_at"]) <= observed,
                    "HISTORICAL_PROOF_CHANGED")
            batch = verify_batch(body, decisions, start, pending=True)
            require(end <= len(decisions) and buys_use_v2(batch)
                    and all(time_utc(entry["created_at"]) < decision_minute(item) for item in batch),
                    "HISTORICAL_PROOF_CHANGED")
        except (IntegrityError, KeyError):
            return False
    return True


def proof_claims(rows, policy, count, accepted_ids):
    claims, unattributable = [], False
    for row in rows.values():
        if row["id"] in accepted_ids or not row["body"].startswith(PROOF_HEADER):
            continue
        try:
            start, end, body = proof_claim(row, policy["repo"], count)
        except IntegrityError:
            unattributable |= row["user"]["id"] in policy["allowed_user_ids"]
            continue
        claims.append((start, end, row, body))
    return claims, unattributable


def check_new_lot(claim, decisions, guard, policy, processed, observed_at, commit_evidence):
    start, end, row, body = claim
    metadata = {"comment_id": row["id"], "commit": body["commit"], "created_at": row["created_at"]}
    if start < guard["anchor"]["decision_count"] or start < processed or end > len(decisions):
        return verdict("RECUSADA", "BATCH_MISMATCH", **metadata), None
    evidence = commit_evidence.get(body["commit"], {})
    outcomes = [verify_receipt(row, expected_repo=policy["repo"], expected_issue_url=policy["issue_url"],
                               allowed_user_ids=set(policy["allowed_user_ids"]), current_decisions=decisions,
                               index=index, commit_raw=evidence.get("raw"), is_ancestor=evidence.get("is_ancestor"),
                               listing_complete=True, observed_at=observed_at)
                for index in range(start, end)]
    for state in ("RECUSADA", "PENDENTE"):
        failed = next((outcome for outcome in outcomes if outcome["state"] == state), None)
        if failed is not None:
            return failed, None
    if not buys_use_v2(decisions[start:end]):
        return verdict("RECUSADA", "MARKET_V2_REQUIRED", **metadata), None
    return outcomes[0], accepted_entry(row, body)


def plan_temporal(book, decisions, guard, policy, *, comments, listing_complete, observed_at, absence_cut, commit_evidence):
    processed = len(book["decisoes_processadas"]) - 1
    unprocessed = decisions[processed:]
    accepted = deepcopy(guard["accepted"])

    def unavailable(state, reason):
        return {"state": state, "reason": reason, "by_id": {item["id"]: verdict("PENDENTE", reason)
                                                           for item in unprocessed}, "accepted": accepted}

    if listing_complete is not True:
        return unavailable("DEGRADED", "INCOMPLETE_LIST")
    try:
        observed = time_utc(observed_at)
        absent = time_utc(absence_cut) if absence_cut is not None else None
        require(absent is None or absent <= observed, "INCOMPLETE_LIST")
        rows = listing_rows(comments, policy["issue_url"])
    except (IntegrityError, KeyError, TypeError):
        return unavailable("DEGRADED", "INCOMPLETE_LIST")
    if not historical_proofs(accepted, rows, policy, decisions, observed):
        return unavailable("BLOCKED", "HISTORICAL_PROOF_CHANGED")
    old_ids = {entry["comment_id"] for entry in accepted}
    claims, unattributable = proof_claims(rows, policy, len(decisions), old_ids)
    old_indices = {index: entry for entry in accepted for index in range(entry["start"], entry["start"] + entry["count"])}
    if any(any(index in old_indices for index in range(start, min(end, len(decisions)))) for start, end, *_ in claims):
        return unavailable("BLOCKED", "HISTORICAL_PROOF_CONFLICT")
    by_index = {}
    for index, entry in old_indices.items():
        if index >= processed:
            by_index[index] = verdict("VALIDA", "OK", comment_id=entry["comment_id"], commit=entry["commit"],
                                      created_at=entry["created_at"])
    claims = [claim for claim in claims if claim[1] > processed]
    coverage = {}
    for claim in claims:
        for index in range(max(claim[0], processed), min(claim[1], len(decisions))):
            coverage.setdefault(index, []).append(claim[2]["id"])
    ambiguous = {token for tokens in coverage.values() if len(tokens) > 1 for token in tokens}
    for claim in claims:
        start, end, row, _ = claim
        if row["id"] in ambiguous:
            outcome, new_entry = verdict("PENDENTE", "AMBIGUOUS_PROOF"), None
        elif unattributable:
            outcome, new_entry = verdict("PENDENTE", "UNATTRIBUTABLE_PROOF"), None
        else:
            outcome, new_entry = check_new_lot(claim, decisions, guard, policy, processed, observed_at, commit_evidence)
        if new_entry is not None:
            accepted.append(new_entry)
        for index in range(max(start, processed), min(end, len(decisions))):
            by_index[index] = outcome.copy()
    results = {}
    for index, item in enumerate(unprocessed, start=processed):
        outcome = by_index.get(index)
        if outcome is None:
            if unattributable:
                outcome = verdict("PENDENTE", "UNATTRIBUTABLE_PROOF")
            elif absent is not None and absent >= decision_minute(item) + MINUTE:
                outcome = verify_receipt(None, expected_repo=policy["repo"], expected_issue_url=policy["issue_url"],
                                         allowed_user_ids=set(policy["allowed_user_ids"]), current_decisions=decisions,
                                         index=index, commit_raw=None, is_ancestor=None, listing_complete=True,
                                         observed_at=absence_cut)
            else:
                outcome = verdict("PENDENTE", "BEFORE_ABSENCE_CUTOFF")
        results[item["id"]] = outcome
    return {"state": "OK", "reason": None, "by_id": results, "accepted": sorted(accepted, key=lambda entry: entry["start"])}


def validate_plan(plan, pending):
    require(type(plan) is dict and plan.keys() == {"state", "reason", "by_id", "accepted"}
            and plan["state"] in ("OK", "BLOCKED", "DEGRADED") and type(plan["accepted"]) is list
            and (plan["reason"] is None if plan["state"] == "OK" else identifier(plan["reason"]))
            and type(plan["by_id"]) is dict and plan["by_id"].keys() == {item["id"] for _, item in pending},
            "PLAN_INVALID")
    for _, decision in pending:
        row = plan["by_id"][decision["id"]]
        require(type(row) is dict and row.keys() == VERDICT_FIELDS and row["state"] in ("VALIDA", "RECUSADA", "PENDENTE")
                and identifier(row["reason"]) and (plan["state"] == "OK" or row["state"] == "PENDENTE")
                and (row["state"] != "VALIDA" or buys_use_v2([decision])), "PLAN_INVALID")


def next_guard(previous_guard, account_raw, current_decisions_raw, previous_checkpoint_raw, new_checkpoint_raw, plan, markets,
               *, expected_anchor_digest, policy):
    arguments = {"expected_anchor_digest": expected_anchor_digest, "policy": policy,
                 "account_raw": account_raw, "decisions_raw": current_decisions_raw, "markets": markets}
    account, decisions, before = validate_guard(previous_guard, checkpoint_raw=previous_checkpoint_raw, **arguments)
    pending = [(decision_minute(item), item) for item in decisions[len(before["decisoes_processadas"]) - 1:]]
    validate_plan(plan, pending)
    require(plan["state"] != "BLOCKED", "GUARD_INVALID")
    after = strict_load(new_checkpoint_raw)
    validate_transition(before, after, account, decisions[:previous_guard["decision_count"]], decisions, markets)
    accepted = plan["accepted"]
    require(type(accepted) is list and all(type(entry) is dict and entry.keys() == ACCEPTED_FIELDS
                                          and positive_int(entry["comment_id"]) for entry in accepted), "GUARD_INVALID")
    by_comment = {entry["comment_id"]: entry for entry in accepted}
    require(all(canonical(entry) == canonical(by_comment.get(entry["comment_id"])) for entry in previous_guard["accepted"]),
            "GUARD_INVALID")
    raw = previous_checkpoint_raw if canonical(before) == canonical(after) else new_checkpoint_raw
    guard = {"version": 1, "anchor": deepcopy(previous_guard["anchor"]), "checkpoint_sha256": sha256_bytes(raw),
             "decision_count": len(decisions), "decision_prefix_sha256": digest(decisions), "accepted": deepcopy(accepted)}
    validate_guard(guard, checkpoint_raw=raw, **arguments)
    return guard
