import unittest
from copy import deepcopy

from crypto_radar.market import utc_text
from crypto_radar.paper_gate import digest, make_guard, migrate_guard_v3, next_guard, plan_temporal, validate_guard
from crypto_radar.paper_integrity import IntegrityError, canonical, sha256_bytes, strict_load, validate_checkpoint, validate_transition
from crypto_radar.paper_limit import CHECKPOINT_FIELDS, validate_fill, validate_order_transition
from crypto_radar.paper_portfolio import advance
from test_paper_execution import ACCOUNT, BITSTAMP, ENTRY, ETH, FX, MARKETS, PENDLE, action, bar, checkpoint, order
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

    def test_transition_rejects_terminal_events_in_processed_minutes(self):
        initial, past = start_v3()
        decision = limit(minutes=4)
        choices = past + [decision]
        settings = {"limit_policy": POLICY, "migration_count": len(past)}
        market_data = prices(3)
        old, new = ENTRY + 120, ENTRY + 180

        def run(book, end, decisions, data):
            return advance(book, data, end, decisions, MARKETS, execution_v2=True, temporal=plan_for(book, decisions),
                           temporal_result={}, **settings)

        admitted = run(initial, ENTRY + 60, choices, market_data)
        pending = run(admitted, old, choices, market_data)
        for terminal, candle, additions in (
            ("EXECUTADA", bar(ENTRY + 60, price=98), []),
            ("INVALIDADA", bar(ENTRY + 60, price=93), []),
            ("CANCELADA", bar(ENTRY + 60, price=98), [cancel("limite")]),
        ):
            data = {**market_data, ETH: [market_data[ETH][0], candle, market_data[ETH][2]]}
            decisions = choices + additions
            candidate = run(admitted, new, decisions, data)
            with self.subTest(terminal=terminal):
                self.assertEqual(candidate["eventos_ordens"][-1]["estado"], terminal)
                self.assertEqual(candidate["eventos_ordens"][-1]["minuto_utc"], utc_text(old - 60))
                validate_transition(admitted, candidate, ACCOUNT, choices, decisions, MARKETS, **settings)
                with self.assertRaisesRegex(IntegrityError, "^LIMIT_EVENT_TIME$"):
                    validate_transition(pending, candidate, ACCOUNT, choices, decisions, MARKETS, **settings)

        data = {**market_data, ETH: [*market_data[ETH][:2], bar(old, price=98)]}
        executed = run(pending, new, choices, data)
        self.assertEqual(executed["eventos_ordens"][-1]["estado"], "EXECUTADA")
        validate_transition(pending, executed, ACCOUNT, choices, choices, MARKETS, **settings)

        # Um checkpoint pendente em X já é inválido. Isolar a checagem da transição na fronteira.
        short_choices = past + [limit(minutes=2)]
        short_admitted = run(initial, ENTRY + 60, short_choices, market_data)
        expired = run(short_admitted, new, short_choices, market_data)
        self.assertEqual(expired["eventos_ordens"][-1]["estado"], "EXPIRADA")
        validate_transition(short_admitted, expired, ACCOUNT, short_choices, short_choices, MARKETS, **settings)
        for boundary in (old, new):
            with self.subTest(boundary=boundary), self.assertRaisesRegex(IntegrityError, "^LIMIT_EVENT_TIME$"):
                validate_order_transition(short_admitted, expired, boundary, new)

        prior = run(initial, ENTRY + 60, past, market_data)
        skipped = run(prior, old, past, market_data)
        late = run(prior, new, choices, market_data)
        self.assertEqual(late["eventos_ordens"][-1]["razao"], "LIMIT_LATE")
        validate_transition(prior, late, ACCOUNT, past, choices, MARKETS, **settings)
        with self.assertRaisesRegex(IntegrityError, "^LIMIT_EVENT_TIME$"):
            validate_transition(skipped, late, ACCOUNT, past, choices, MARKETS, **settings)
        same_cursor = run(skipped, old, choices, {})
        self.assertEqual(same_cursor["eventos_ordens"][-1]["confirmado_em_utc"], utc_text(old))
        validate_transition(skipped, same_cursor, ACCOUNT, past, choices, MARKETS, **settings)

    def test_transition_rejects_retroactive_applied_and_registered_receipts(self):
        old, new = ENTRY + 120, ENTRY + 180
        for decision in (action("ESPERA", ETH, ENTRY + 60, "watch"),
                         action("VENDA_SPOT", BITSTAMP, ENTRY + 60, "sale"),
                         order(ETH, ENTRY + 60, token="market")):
            initial, past = start_v3(flat=decision["lado"] != "VENDA_SPOT")
            settings = {"limit_policy": POLICY, "migration_count": len(past)}
            choices = past + [decision]
            data = prices(3)
            previous = advance(initial, data, old, past, MARKETS, execution_v2=True,
                               temporal=plan_for(initial, past), temporal_result={}, **settings)
            candidate = advance(initial, data, new, choices, MARKETS, execution_v2=True,
                                temporal=plan_for(initial, choices), temporal_result={}, **settings)
            expected_status = "REGISTRADA" if decision["lado"] == "ESPERA" else "APLICADA"
            with self.subTest(side=decision["lado"]):
                self.assertEqual(candidate["decisoes_processadas"][-1]["estado"], expected_status)
                validate_transition(initial, candidate, ACCOUNT, past, choices, MARKETS, **settings)
                with self.assertRaisesRegex(IntegrityError, "^LIMIT_RECEIPT_TIME$"):
                    validate_transition(previous, candidate, ACCOUNT, past, choices, MARKETS, **settings)
                if expected_status == "REGISTRADA":
                    on_boundary = deepcopy(candidate)
                    at_new = {**decision, "decidido_utc": utc_text(new)}
                    on_boundary["decisoes_processadas"][-1]["decisao"] = at_new
                    with self.assertRaisesRegex(IntegrityError, "^LIMIT_RECEIPT_TIME$"):
                        validate_transition(previous, on_boundary, ACCOUNT, past, past + [at_new], MARKETS, **settings)

    def test_fill_validation_checks_recorded_candle_and_preserves_valid_modes(self):
        initial, past = start_v3()
        settings = {"limit_policy": POLICY, "migration_count": len(past)}
        for market in (BITSTAMP, ETH):
            decision = limit(market)
            choices = past + [decision]
            quote = "usd" if market == BITSTAMP else "usdt"
            fx = 0.98 if market == ETH else 1
            for mode, candle in (
                ("LIMITE_ABERTURA", bar(price=98)),
                ("LIMITE_INTRABAR", bar(price=99.98, close=99.97, high=116, low=99)),
            ):
                data = prices(1, **{market: [candle], FX: [bar(price=fx)]})
                candidate = advance(initial, data, ENTRY + 60, choices, MARKETS, execution_v2=True,
                                    temporal=plan_for(initial, choices), temporal_result={}, **settings)
                valid_event = candidate["eventos_ordens"][-1]
                with self.subTest(market=market, mode=mode):
                    self.assertEqual(valid_event["execucao"]["modo_execucao"], mode)
                    self.assertEqual(validate_fill(valid_event, decision), valid_event["execucao"])
                    validate_checkpoint(candidate, ACCOUNT, choices, MARKETS, **settings)
                if mode != "LIMITE_INTRABAR":
                    continue
                for mutation, fields in (
                    ("toque_sem_penetracao", {"minima_quote": 100 / 1.001}),
                    ("maxima_abaixo_do_limite", {"maxima_quote": 99.99}),
                    ("abertura_invalida", {"abertura_quote": 94, "minima_quote": 93}),
                    ("volume_zero", {"volume_base": 0}),
                    ("ohlc_invalido", {"fechamento_quote": 117}),
                    ("ohlc_bool", {"minima_quote": True}),
                    ("fx_bool", {"fx_abertura_usd": True}),
                    ("fx_invalido", {"fx_abertura_usd": 0}),
                    ("diagnostico_faltante", {}),
                    ("ohlc_nan", {"minima_quote": float("nan")}),
                    ("ambiguidade_diverge", {}),
                ):
                    changed = deepcopy(candidate)
                    event = changed["eventos_ordens"][-1]
                    fill = event["execucao"]
                    diagnostic = event["diagnostico"]
                    diagnostic.update(fields)
                    if mutation == "diagnostico_faltante":
                        del diagnostic["minima_quote"]
                    elif mutation == "abertura_invalida":
                        fill[f"abertura_{quote}"] = 94
                        fill["abertura_usd"] = 94 * fx
                    elif mutation == "ambiguidade_diverge":
                        fill["ambiguidade_alvo_intrabar"] = False
                    changed["posicoes"][market]["entrada_simulada"] = deepcopy(fill)
                    with self.subTest(market=market, mutation=mutation):
                        with self.assertRaisesRegex(IntegrityError, "^LIMIT_JOURNAL$"):
                            validate_fill(event, decision)
                        if mutation != "ohlc_nan":
                            with self.assertRaisesRegex(IntegrityError, "^CHECKPOINT_INVALID$") as caught:
                                validate_checkpoint(changed, ACCOUNT, choices, MARKETS, **settings)
                            self.assertIsInstance(caught.exception.__cause__, IntegrityError)
                            self.assertEqual(caught.exception.__cause__.code, "LIMIT_JOURNAL")
