import unittest
from copy import deepcopy

from crypto_radar.market import utc_text
from crypto_radar.paper_gate import digest, make_guard, migrate_guard_v3, next_guard, plan_temporal, validate_guard
from crypto_radar.paper_integrity import IntegrityError, canonical, sha256_bytes, strict_load, validate_checkpoint, validate_transition
from crypto_radar.paper_limit import CHECKPOINT_FIELDS
from crypto_radar.paper_portfolio import advance
from test_paper_execution import ACCOUNT, BITSTAMP, ENTRY, ETH, MARKETS, PENDLE, action, bar, checkpoint, order
from test_paper_gate import HEAD, POLICY as PROOF_POLICY, comment, raw
from test_paper_limit import POLICY, cancel, limit, plan_for, prices, start_v3


CUT = ENTRY + 180
BEFORE = "c" * 40


def history():
    book, _ = checkpoint()
    account = raw(ACCOUNT)
    guard = make_guard(HEAD, account, raw([]), raw(book), MARKETS, PROOF_POLICY)
    proof_options = {"expected_anchor_digest": digest(guard["anchor"]), "policy": PROOF_POLICY}
    decisions = [
        order(ETH, token="historica-eth"), action("ESPERA", ETH, ENTRY, "observacao"),
        order(PENDLE, ENTRY + 60, token="historica-pendle"),
        action("VENDA_SPOT", ETH, ENTRY + 120, "fechada"),
        action("ESPERA", PENDLE, ENTRY + 120, "nota"),
    ]
    row, evidence = comment(decisions)
    plan = plan_temporal(book, decisions, guard, PROOF_POLICY, comments=[row], listing_complete=True,
                         observed_at=utc_text(CUT), absence_cut=None, commit_evidence=evidence)
    decision_prices = prices(3)
    decision_prices[BITSTAMP] = [bar(ENTRY + 60*i, price=92) for i in range(3)]
    filled = advance(book, decision_prices, CUT, decisions, MARKETS, execution_v2=True, temporal=plan, temporal_result={})
    guard = next_guard(guard, account, raw(decisions), raw(book), raw(filled), plan, MARKETS, **proof_options)
    return filled, decisions, guard, row, proof_options


class LimitIntegrityTests(unittest.TestCase):
    def setUp(self):
        self.before, self.history, self.guard1, self.old_row, self.options = history()
        self.book_raw, self.guard, self.migration = self.migrate()
        self.book = strict_load(self.book_raw)
        self.settings = {**self.options, "limit_policy": POLICY, "expected_migration_digest": self.migration}

    def migrate(self, *, guard=None, decisions=None, checkpoint_raw=None, guard_raw=None, **options):
        value = self.guard1 if guard is None else guard
        return migrate_guard_v3(BEFORE, value, raw(ACCOUNT), raw(self.history if decisions is None else decisions),
                                raw(self.before) if checkpoint_raw is None else checkpoint_raw,
                                raw(value) if guard_raw is None else guard_raw, MARKETS,
                                **{**self.options, "limit_policy": POLICY, **options})

    def verify(self, guard, values=None, checkpoint_raw=None, **options):
        return validate_guard(guard, account_raw=raw(ACCOUNT), decisions_raw=raw(self.history if values is None else values),
                              checkpoint_raw=self.book_raw if checkpoint_raw is None else checkpoint_raw,
                              markets=MARKETS, **{**self.settings, **options})

    def plan(self, decisions, rows, evidence=None, *, book=None, guard=None):
        return plan_temporal(self.book if book is None else book, decisions, self.guard if guard is None else guard,
                             PROOF_POLICY, comments=rows, listing_complete=True, observed_at=utc_text(CUT + 600),
                             absence_cut=None, commit_evidence=evidence or {}, limit_policy=POLICY)

    def test_migration_preserves_history_and_binds_exact_bytes(self):
        self.assertEqual(len(self.before["decisoes_processadas"]), 6)
        self.assertIn(PENDLE, self.before["posicoes"])
        self.assertEqual(self.before["operacoes_encerradas"][-1]["decisao"]["mercado"], ETH)
        metadata = self.guard["migration"]
        self.assertEqual(metadata["head"], BEFORE)
        self.assertEqual(metadata["checkpoint_v2_sha256"], sha256_bytes(raw(self.before)))
        self.assertEqual(metadata["guard_v1_sha256"], sha256_bytes(raw(self.guard1)))
        self.assertEqual(metadata["decisions_sha256"], sha256_bytes(raw(self.history)))
        self.assertEqual(metadata["limit_policy_sha256"], digest(POLICY))
        self.assertEqual(self.guard["anchor"], self.guard1["anchor"])
        self.assertEqual(self.guard["accepted"], self.guard1["accepted"])
        projected = {k: v for k, v in self.book.items() if k not in CHECKPOINT_FIELDS}
        projected["versao"] = 2
        self.assertEqual(canonical(projected), canonical(self.before))
        self.assertEqual(self.verify(self.guard)[2], self.book)
        empty_plan = self.plan(self.history, [self.old_row])
        self.assertEqual(next_guard(self.guard, raw(ACCOUNT), raw(self.history), self.book_raw, raw(self.book), empty_plan,
                                    MARKETS, **self.settings), self.guard)
        for kwargs in (
            {"decisions": self.history + [limit(entry=CUT)]},
            {"guard_raw": raw({**self.guard1, "version": 8})},
            {"checkpoint_raw": canonical(self.before)},
            {"expected_anchor_digest": "0" * 64},
            {"limit_policy": {**POLICY, "max_validity_minutes": 0}},
        ):
            with self.subTest(kwargs=tuple(kwargs)), self.assertRaises(IntegrityError):
                self.migrate(**kwargs)
        for field, value in (("head", "e" * 40), ("decision_count", 4), ("decision_prefix_sha256", "0" * 64),
                             ("accepted_count", 0), ("accepted_prefix_sha256", "0" * 64)):
            change = {**self.guard, "migration": {**metadata, field: value}}
            with self.subTest(field=field), self.assertRaises(IntegrityError):
                self.verify(change)
        with self.assertRaises(IntegrityError):
            self.verify(self.guard, limit_policy=None, expected_migration_digest=None)

    def test_new_limit_and_cancel_proof_preserves_old_proof_and_rejects_bad_evidence(self):
        choices = self.history + [limit(entry=CUT, alocado_usd=250), cancel("limite", at=CUT + 60)]
        row, evidence = comment(choices, start=len(self.history), token=2, commit=BEFORE, created=CUT - 1)
        plan = self.plan(choices, [self.old_row, row], evidence)
        self.assertEqual([item["state"] for item in plan["by_id"].values()], ["VALIDA", "VALIDA"])
        decision_prices = prices(5)
        decision_prices[BITSTAMP] = [bar(ENTRY + 60*i, price=92) for i in range(5)]
        decision_prices[PENDLE][3:] = [bar(CUT + 60*i, price=97) for i in range(2)]
        updated = advance(self.book, decision_prices, CUT + 120, choices, MARKETS, execution_v2=True, temporal=plan,
                           temporal_result={}, limit_policy=POLICY, migration_count=len(self.history))
        guard = next_guard(self.guard, raw(ACCOUNT), raw(choices), self.book_raw, raw(updated), plan, MARKETS, **self.settings)
        self.assertEqual(self.verify(guard, choices, raw(updated))[2], updated)
        self.assertEqual(updated["ordens_limite"]["limite"]["estado"], "CANCELADA")
        self.assertEqual(guard["accepted"][:1], self.guard1["accepted"])
        self.assertEqual(guard["migration"], self.guard["migration"])
        edited = {**self.old_row, "updated_at": utc_text(ENTRY)}
        for rows in ([row], [edited, row]):
            self.assertEqual(self.plan(choices, rows, evidence)["reason"], "HISTORICAL_PROOF_CHANGED")
        for changes, reason in (({"raw": b"[]"}, "HASH_MISMATCH"), ({"is_ancestor": False}, "NOT_ANCESTOR"),
                                ({"is_ancestor": None}, "UNVERIFIED_COMMIT")):
            supplied = {BEFORE: {**evidence[BEFORE], **changes}}
            self.assertEqual(self.plan(choices, [self.old_row, row], supplied)["by_id"]["limite"]["reason"], reason)
        for created in (CUT, CUT + 1):
            late, data = comment(choices, start=len(self.history), token=2, commit=BEFORE, created=created)
            self.assertEqual(self.plan(choices, [self.old_row, late], data)["by_id"]["limite"]["reason"], "LATE_PROOF")
        for change, reason in (({"user": {"id": 999}}, "AUTHOR_MISMATCH"),
                               ({"updated_at": utc_text(CUT)}, "EDITED")):
            rejected = self.plan(choices, [self.old_row, {**row, **change}], evidence)
            self.assertEqual(rejected["by_id"]["limite"]["reason"], reason)
        duplicate, data = comment(choices, start=len(self.history), token=3, commit="d" * 40, created=CUT - 1)
        ambiguous = self.plan(choices, [self.old_row, row, duplicate], {**evidence, **data})
        self.assertEqual(ambiguous["by_id"]["limite"]["reason"], "AMBIGUOUS_PROOF")
        crossing, data = comment(choices, start=len(self.history) - 1, token=3, commit="d" * 40)
        self.assertFalse(any(item["state"] == "VALIDA" for item in self.plan(
            choices, [self.old_row, crossing], data)["by_id"].values()))

    def test_mutated_journal_receipts_fills_and_money_fail(self):
        official, earlier = start_v3()
        decision = limit()
        choices = earlier + [decision]
        opts = {"limit_policy": POLICY, "migration_count": len(earlier)}
        data = prices(2, **{ETH: [bar(price=103, low=91), bar(ENTRY + 60)]})
        candidate = advance(official, data, ENTRY + 120, choices, MARKETS, execution_v2=True,
                            temporal=plan_for(official, choices), temporal_result={}, **opts)
        validate_transition(official, candidate, ACCOUNT, earlier, choices, MARKETS, **opts)
        mutations = [
            lambda b: b["ordens_limite"]["limite"].update(reserva_usd=5),
            lambda b: b["eventos_ordens"].pop(),
            lambda b: b["eventos_ordens"].append(deepcopy(b["eventos_ordens"][-1])),
            lambda b: b["eventos_ordens"][-1].update(minuto_utc=decision["expira_utc"]),
            lambda b: b["eventos_ordens"][-1]["execucao"].update(preco_usdt=101),
            lambda b: b["eventos_ordens"][-1].update(comando_id="fabricado"),
            lambda b: b["operacoes_encerradas"].pop(),
            lambda b: b["decisoes_processadas"][-1].update(estado="APLICADA"),
            lambda b: b.update(caixa_disponivel_usd=b["caixa_disponivel_usd"] - 1),
        ]
        for index, mutate in enumerate(mutations):
            changed = deepcopy(candidate)
            mutate(changed)
            with self.subTest(mutation=index), self.assertRaises(IntegrityError):
                validate_checkpoint(changed, ACCOUNT, choices, MARKETS, **opts)
        for field in ("caixa_usd", "taxas_usd", "realizado_usd"):
            changed = {**candidate, field: candidate[field] + 1}
            with self.subTest(field=field), self.assertRaises(IntegrityError):
                validate_transition(official, changed, ACCOUNT, earlier, choices, MARKETS, **opts)
        changed = deepcopy(candidate)
        changed["eventos_ordens"][0]["diagnostico"]["patrimonio_base_usd"] += 1
        with self.assertRaises(IntegrityError):
            validate_transition(candidate, changed, ACCOUNT, choices, choices, MARKETS, **opts)
