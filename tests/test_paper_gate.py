import unittest
from copy import deepcopy

from crypto_radar.market import utc_text
from crypto_radar.paper_gate import digest, make_guard, next_guard, plan_temporal, validate_guard
from crypto_radar.paper_integrity import DECISIONS_PATH, IntegrityError, canonical, decision_minute, sha256_bytes, validate_transition
from crypto_radar.paper_portfolio import advance
from crypto_radar.paper_runner import update_protected
from test_paper_execution import ACCOUNT, BITSTAMP, ENTRY, ETH, FX, INITIAL, MARKETS, PENDLE, action, bar, checkpoint, order, series


HEAD = "a" * 40
REPO = "synthetic-owner/paper-model"
POLICY = {"version": "P01C_V1", "repo": REPO, "issue_url": f"https://api.github.com/repos/{REPO}/issues/6",
          "allowed_user_ids": [7, 19]}


def raw(value):
    return canonical(value) + b"\n"


def comment(decisions, *, start=0, token=1, commit="b" * 40, document=None, user=7, created=ENTRY - 1):
    body_raw = raw(decisions) if document is None else document
    body = {"repo": REPO, "path": DECISIONS_PATH, "start": start, "commit": commit, "sha256": sha256_bytes(body_raw),
            "items": [{"id": item["id"], "execution_utc": utc_text(decision_minute(item))} for item in decisions[start:]]}
    row = {"id": token, "issue_url": POLICY["issue_url"], "user": {"id": user}, "body": "CR-PROOF-V1\n" + canonical(body).decode(),
           "created_at": utc_text(created), "updated_at": utc_text(created)}
    return row, {commit: {"raw": body_raw, "is_ancestor": True}}


class Source:
    def __init__(self, candles):
        self.data, self.calls = candles, {}

    def candles(self, market, start, end, as_of):
        self.calls[market] = (start, end, as_of)
        return [row for row in self.data.get(market, []) if start <= row.start < end]


class GateTests(unittest.TestCase):
    def setUp(self):
        self.book, _ = checkpoint()
        self.account, self.original = raw(ACCOUNT), raw(self.book)
        self.guard = make_guard(HEAD, self.account, raw([]), self.original, MARKETS, POLICY)
        self.anchor = digest(self.guard["anchor"])

    def args(self):
        return {"expected_anchor_digest": self.anchor, "policy": POLICY}

    def verify_guard(self, guard, decisions, book=None, **kwargs):
        settings = {**self.args(), "account_raw": self.account, "decisions_raw": raw(decisions),
                    "checkpoint_raw": self.original if book is None else raw(book), "markets": MARKETS}
        return validate_guard(guard, **{**settings, **kwargs})

    def plan(self, decisions, rows=(), evidence=None, *, book=None, guard=None, listed=True, absent=None, observed=None):
        arguments = (self.book if book is None else book, decisions, self.guard if guard is None else guard, POLICY)
        inputs = deepcopy((arguments, rows, evidence))
        plan = plan_temporal(*arguments, comments=list(rows), listing_complete=listed,
                             observed_at=observed or utc_text(ENTRY + 600),
                             absence_cut=utc_text(absent) if absent is not None else None, commit_evidence=evidence or {})
        self.assertEqual((arguments, rows, evidence), inputs)
        return plan

    def next(self, decisions, next_book, plan, *, old=None, old_raw=None, **kwargs):
        return next_guard(self.guard if old is None else old, self.account, raw(decisions),
                          self.original if old_raw is None else old_raw, raw(next_book), plan, MARKETS,
                          **{**self.args(), **kwargs})

    def test_anchor_and_hashes_require_exact_official_bytes_and_no_pending(self):
        self.assertEqual(self.verify_guard(self.guard, []), (ACCOUNT, [], self.book))
        self.assertEqual(self.guard["anchor"]["checkpoint_sha256"], sha256_bytes(self.original))
        with self.assertRaisesRegex(IntegrityError, "ANCHOR_PENDING"):
            make_guard(HEAD, self.account, raw([order(ETH)]), self.original, MARKETS, POLICY)
        for name, wanted, params in [
            ("anchor", "ANCHOR_INVALID", {"expected_anchor_digest": "0" * 64}),
            ("policy", "ANCHOR_INVALID", {"policy": {**POLICY, "allowed_user_ids": [7]}}),
            ("account", "ANCHOR_INVALID", {"account_raw": canonical(ACCOUNT)}),
            ("checkpoint", "CHECKPOINT_HASH", {"checkpoint_raw": canonical(self.book)}),
            ("missing", "CHECKPOINT_MISSING", {"checkpoint_raw": None}),
        ]:
            with self.subTest(name=name), self.assertRaisesRegex(IntegrityError, wanted):
                self.verify_guard(self.guard, [], **params)
        with self.assertRaisesRegex(IntegrityError, "GUARD_INVALID"):
            self.verify_guard({**self.guard, "accepted": ["oversized" * 150000]}, [])

    def test_committed_batch_is_atomic_and_v1_new_buys_are_refused(self):
        decisions = [order(ETH), action("ESPERA", ETH, ENTRY + 60, "obs")]
        row, evidence = comment(decisions)
        plan = self.plan(decisions, [row], evidence)
        self.assertEqual([v["state"] for v in plan["by_id"].values()], ["VALIDA", "VALIDA"])
        self.assertEqual(len(plan["accepted"]), 1)
        legacy = {**decisions[0]}
        for field in ("versao_execucao", "preco_min_usdt", "preco_max_usdt"):
            legacy.pop(field)
        mixed = [legacy, decisions[1]]
        old_row, old_evidence = comment(mixed)
        rejected = self.plan(mixed, [old_row], old_evidence)
        self.assertEqual({v["reason"] for v in rejected["by_id"].values()}, {"MARKET_V2_REQUIRED"})
        self.assertEqual(rejected["accepted"], [])
        for evidence_change, outcome in (({"raw": b"[]"}, "HASH_MISMATCH"), ({"is_ancestor": False}, "NOT_ANCESTOR"),
                                         ({"is_ancestor": None}, "UNVERIFIED_COMMIT"), ({"raw": None}, "UNVERIFIED_COMMIT")):
            altered = {"b" * 40: {**evidence["b" * 40], **evidence_change}}
            self.assertEqual({r["reason"] for r in self.plan(decisions, [row], altered)["by_id"].values()}, {outcome})
        late, data = comment(decisions, created=ENTRY)
        self.assertEqual({r["reason"] for r in self.plan(decisions, [late], data)["by_id"].values()}, {"LATE_PROOF"})
        self.assertEqual(self.plan(decisions, [row], evidence, observed=utc_text(ENTRY - 2))["by_id"][decisions[0]["id"]]
                         ["reason"], "FUTURE_PROOF")

    def test_incomplete_absence_author_and_unattributable_proofs(self):
        decision = order(ETH)
        row, data = comment([decision])
        probe = {**row, "body": "CR-PROBE-V1\n{}"}
        malformed = {**row, "body": "CR-PROOF-V1\n{}"}
        for listed, rows in ((False, [row]), (True, [row, row]), (True, [{**row, "created_at": "anterior"}])):
            self.assertEqual(self.plan([decision], rows, data, listed=listed)["reason"], "INCOMPLETE_LIST")
        self.assertEqual(self.plan([decision], [probe], absent=ENTRY + 59)["by_id"][decision["id"]]["reason"],
                         "BEFORE_ABSENCE_CUTOFF")
        self.assertEqual(self.plan([decision], [probe], absent=ENTRY + 60)["by_id"][decision["id"]]["reason"], "MISSING_PROOF")
        self.assertEqual(self.plan([decision], [malformed], absent=ENTRY + 60)["by_id"][decision["id"]]["reason"],
                         "UNATTRIBUTABLE_PROOF")
        self.assertEqual(self.plan([decision], [{**malformed, "user": {"id": 999}}], absent=ENTRY + 60)
                         ["by_id"][decision["id"]]["reason"], "MISSING_PROOF")
        wrong_user, data = comment([decision], user=999)
        self.assertEqual(self.plan([decision], [wrong_user], data)["by_id"][decision["id"]]["reason"], "AUTHOR_MISMATCH")

    def test_overlapping_batches_conflict_and_historical_accepted_must_stay_identical(self):
        decisions = [order(ETH, token=f"compra-{i}") for i in range(4)]
        r1, d1 = comment(decisions[:2], token=1)
        r2, d2 = comment(decisions[:3], start=1, token=2, commit="c" * 40)
        r3, d3 = comment(decisions, start=2, token=3, commit="d" * 40)
        ambiguous = self.plan(decisions, [r1, r2, r3], {**d1, **d2, **d3})
        self.assertEqual({r["reason"] for r in ambiguous["by_id"].values()}, {"AMBIGUOUS_PROOF"})
        history = self.next(decisions, self.book, self.plan(decisions, [r1], d1))
        self.assertEqual(self.plan(decisions, [r1], guard=history)["by_id"][decisions[1]["id"]]["state"], "VALIDA")
        self.assertEqual(self.plan(decisions, [], guard=history)["reason"], "HISTORICAL_PROOF_CHANGED")
        edited = {**r1, "updated_at": utc_text(ENTRY)}
        self.assertEqual(self.plan(decisions, [edited], guard=history)["reason"], "HISTORICAL_PROOF_CHANGED")
        self.assertEqual(self.plan(decisions, [r1, r2], guard=history)["reason"], "HISTORICAL_PROOF_CONFLICT")
        changed = deepcopy(history)
        changed["accepted"].append(deepcopy(changed["accepted"][0]))
        with self.assertRaisesRegex(IntegrityError, "GUARD_INVALID"):
            self.verify_guard(changed, decisions)
        with self.assertRaisesRegex(IntegrityError, "DECISION_PREFIX"):
            self.verify_guard(history, [{**decisions[0], "taxa_pct": 5}, *decisions[1:]])
        amended = self.plan(decisions, [r1], guard=history)
        amended["accepted"][0]["comment_sha256"] = "0" * 64
        with self.assertRaisesRegex(IntegrityError, "GUARD_INVALID"):
            self.next(decisions, self.book, amended, old=history)
        excessive_claim, data = comment(decisions + [order(ETH, token="plus")])
        self.assertEqual({v["reason"] for v in self.plan(decisions, [excessive_claim], data)["by_id"].values()},
                         {"BATCH_MISMATCH"})

    def test_accepted_mapping_and_guard_keeps_original_checkpoint_bytes_on_noop(self):
        decisions = [order(ETH)]
        row, data = comment(decisions)
        plan = self.plan(decisions, [row], data)
        filled = advance(self.book, series(), ENTRY + 60, decisions, MARKETS, execution_v2=True)
        confirmed = self.next(decisions, filled, plan)
        self.assertEqual(self.verify_guard(confirmed, decisions, filled)[2], filled)
        with self.assertRaisesRegex(IntegrityError, "GUARD_INVALID"):
            self.verify_guard({**confirmed, "accepted": []}, decisions, filled)
        with self.assertRaisesRegex(IntegrityError, "GUARD_INVALID"):
            self.verify_guard({**confirmed, "accepted": [{**confirmed["accepted"][0], "created_at": utc_text(ENTRY)}]},
                              decisions, filled)
        with self.assertRaisesRegex(IntegrityError, "GUARD_INVALID"):
            self.verify_guard({**confirmed, "accepted": [{**confirmed["accepted"][0], "user_id": 8}]}, decisions, filled)
        same = next_guard(self.guard, self.account, raw([]), self.original, canonical(self.book), self.plan([]), MARKETS,
                          **self.args())
        self.assertEqual(same, self.guard)
        after = self.plan(decisions, [], guard=confirmed, book=filled)
        self.assertEqual(after["state"], "BLOCKED")
        with self.assertRaisesRegex(IntegrityError, "GUARD_INVALID"):
            self.next(decisions, filled, after, old=confirmed, old_raw=raw(filled))

    def test_pending_freezes_minute_and_runner_avoids_pricing_until_recovered(self):
        decisions = [action("ESPERA", ETH, ENTRY, "espera"), order(ETH)]
        early, verified_early = comment(decisions[:1])
        incomplete = self.plan(decisions, [early], verified_early)
        src = Source(series())
        book, result = update_protected(self.book, ACCOUNT, decisions, ENTRY + 60, src, MARKETS, incomplete)
        self.assertEqual(src.calls, {})
        self.assertEqual(book["decisoes_processadas"], self.book["decisoes_processadas"])
        self.assertEqual(book["referencia_utc"], utc_text(ENTRY))
        self.assertEqual(result["ids"], [decisions[1]["id"]])
        self.assertIsNone(book["candle_faltante_utc"])
        self.assertEqual(book["estado_dados"], "COBERTURA INCOMPLETA")
        at_cut, held = update_protected(self.book, ACCOUNT, decisions, ENTRY, src, MARKETS, incomplete)
        self.assertEqual(at_cut["estado_dados"], "ATUALIZADO")
        self.assertEqual(held["state"], "BLOQUEADO")
        row, data = comment(decisions)
        ready = self.plan(decisions, [row], data)
        resumed, result = update_protected(book, ACCOUNT, decisions, ENTRY + 60, src, MARKETS, ready)
        expected = advance(self.book, series(), ENTRY + 60, decisions, MARKETS, execution_v2=True)
        self.assertEqual(resumed["decisoes_processadas"], expected["decisoes_processadas"])
        self.assertEqual(resumed["posicoes"], expected["posicoes"])
        self.assertEqual(result["state"], "VERIFICADO")
        self.assertEqual(set(src.calls), {BITSTAMP, ETH, FX})
        validate_transition(book, resumed, ACCOUNT, decisions, decisions, MARKETS)
        with self.assertRaisesRegex(ValueError, "TEMPORAL"):
            advance(self.book, {}, ENTRY, decisions, MARKETS, temporal=ready, temporal_result={})

    def test_rejected_market_needs_no_candle_but_real_gaps_and_postfill_duplicates_block(self):
        decisions = [order(ETH)]
        absent = self.plan(decisions, absent=ENTRY + 60)
        src = Source({BITSTAMP: [bar(low=89)]})
        at_cut, result = update_protected(self.book, ACCOUNT, decisions, ENTRY, src, MARKETS, absent)
        self.assertEqual(at_cut, self.book)
        self.assertEqual(result["state"], "VERIFICADO")
        stopped, _ = update_protected(self.book, ACCOUNT, decisions, ENTRY + 60, src, MARKETS, absent)
        self.assertEqual(set(src.calls), {BITSTAMP})
        self.assertEqual(stopped["decisoes_processadas"][-1]["motivo"], "INTEGRIDADE:MISSING_PROOF")
        self.assertEqual(stopped["operacoes_encerradas"][0]["saida"]["motivo"], "STOP")
        row, data = comment(decisions)
        ready = self.plan(decisions, [row], data)
        gap, _ = update_protected(self.book, ACCOUNT, decisions, ENTRY + 60, Source({**series(), FX: []}), MARKETS, ready)
        self.assertEqual(gap["mercados_com_lacuna"], [FX])
        prices = {market: [*rows, bar(ENTRY + 60, price=1 if market == FX else 100)] for market, rows in series().items()}
        prices[ETH].append(prices[ETH][-1])
        partial, result = update_protected(self.book, ACCOUNT, decisions, ENTRY + 120, Source(prices), MARKETS, ready)
        self.assertEqual(partial["referencia_utc"], utc_text(ENTRY + 60))
        self.assertEqual(partial["mercados_com_lacuna"], [ETH])
        self.assertEqual(result["state"], "VERIFICADO")
        self.assertEqual(partial["decisoes_processadas"][-1]["estado"], "APLICADA")
        guard = self.next(decisions, partial, ready)
        prices[ETH].pop()
        current = self.plan(decisions, [row], guard=guard, book=partial)
        resumed, _ = update_protected(partial, ACCOUNT, decisions, ENTRY + 120, Source(prices), MARKETS, current)
        complete, _ = update_protected(self.book, ACCOUNT, decisions, ENTRY + 120, Source(prices), MARKETS, ready)
        self.assertEqual(canonical(complete), canonical(resumed))

    def test_runner_fetches_only_prefix_and_protects_against_old_checkpoint_rewind(self):
        future = [order(PENDLE, ENTRY + 120)]
        src = Source({BITSTAMP: [bar(), bar(ENTRY + 60)]})
        incomplete = self.plan(future, listed=False)
        result, temporal = update_protected(self.book, ACCOUNT, future, ENTRY + 300, src, MARKETS, incomplete)
        self.assertEqual(src.calls, {BITSTAMP: (ENTRY, ENTRY + 120, ENTRY + 300)})
        self.assertEqual(result["referencia_utc"], utc_text(ENTRY + 120))
        self.assertEqual(temporal["state"], "BLOQUEADO")
        with self.assertRaisesRegex(ValueError, "REFERENCE_BEFORE_CHECKPOINT"):
            update_protected(self.book, ACCOUNT, future, ENTRY - 60, src, MARKETS, incomplete)
        late_book, late = update_protected(result, ACCOUNT, [order(ETH)], ENTRY + 120, Source({}), MARKETS,
                                           self.plan([order(ETH)], listed=False))
        self.assertEqual(late_book["decisoes_processadas"][-1]["motivo"],
                         "A decisão chegou após o fechamento já processado.")
        self.assertEqual(late["state"], "DEGRADADO")
