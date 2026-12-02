import unittest
from copy import deepcopy

from crypto_radar.market import BITSTAMP, Candle, timestamp, utc_text
from crypto_radar.paper import start_book
from crypto_radar.paper_integrity import (
    DECISIONS_PATH, IntegrityError, canonical, prefix_of, publication_guard, restore_official,
    sha256_bytes, strict_load, time_utc, validate_checkpoint, validate_transition, verify_receipt,
)
from crypto_radar.paper_portfolio import advance, migrate_book
from crypto_radar.providers.portfolio_spot import FX, MARKETS


START = timestamp("2030-01-01T12:00:00Z")
ETH = "BINANCE:ETHUSDT"
INITIAL = {"id": "btc-ficticio", "lado": "COMPRA_SPOT", "mercado": BITSTAMP, "justificativa": "Fixture",
           "entrada_utc": utc_text(START), "entrada_usd": 100, "alocado_usd": 2000, "taxa_pct": 0.1,
           "stop_usd": 90, "alvo_inicial_usd": 110, "alvo_estendido_usd": 120}
ACCOUNT = {"capital_inicial_usd": 10000, "decisao": INITIAL}
BUY = {key + "t" if key.endswith("_usd") and key != "alocado_usd" else key: value for key, value in INITIAL.items()}
BUY.update(id="eth-ficticio", mercado=ETH, entrada_utc=utc_text(START + 120), execucao="ABERTURA_1M", alocado_usd=1000)
WAIT = {"id": "espera", "lado": "ESPERA", "mercado": ETH, "justificativa": "Fixture", "decidido_utc": utc_text(START + 180)}
ISSUE = "https://api.github.com/repos/synthetic/radar/issues/7"
COMMIT = "a" * 40


def bar(t, *, low=98, fx=False):
    return Candle(t, t + 60, 1, 1.01, 0.99, 1, 20, True) if fx else Candle(t, t + 60, 100, 104, low, 100, 20, True)


def checkpoints():
    genesis = migrate_book(start_book(10000, INITIAL))
    initial = advance(genesis, {BITSTAMP: [bar(START), bar(START + 60)]}, START + 120, [BUY], MARKETS)
    opened = advance(initial, {BITSTAMP: [bar(START + 120)], ETH: [bar(START + 120)],
                               FX: [bar(START + 120, fx=True)]}, START + 180, [BUY], MARKETS)
    stopped = advance(opened, {BITSTAMP: [bar(START + 180)], ETH: [bar(START + 180, low=89)],
                               FX: [bar(START + 180, fx=True)]}, START + 240, [BUY], MARKETS)
    return initial, opened, stopped


def receipt(decisions):
    raw = canonical(decisions)
    payload = {"repo": "synthetic/radar", "path": DECISIONS_PATH, "commit": COMMIT, "sha256": sha256_bytes(raw), "start": 0,
               "items": [{"id": row["id"], "execution_utc": row.get("entrada_utc", row.get("decidido_utc"))}
                         for row in decisions]}
    return {"id": 8, "issue_url": ISSUE, "user": {"id": 7}, "created_at": utc_text(START + 119),
            "updated_at": utc_text(START + 119)}, payload, raw


class IntegrityTests(unittest.TestCase):
    def assert_code(self, code, function, *args, **kwargs):
        with self.assertRaises(IntegrityError) as caught:
            function(*args, **kwargs)
        self.assertEqual(caught.exception.code, code)

    def test_strict_bytes_and_minute(self):
        self.assertEqual(sha256_bytes(b"abc"), "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad")
        self.assertEqual(canonical({"b": 2, "a": 1}), b'{"a":1,"b":2}')
        self.assertEqual(strict_load(canonical({"ação": [None, True, 1.0]})), {"ação": [None, True, 1.0]})
        for old, new in [([1], [1.0]), ([True], [1]), ([1, 2], [2, 1]), ([1], [])]:
            self.assertFalse(prefix_of(old, new))
        self.assertTrue(prefix_of([1], [1, 2]))
        for raw in (b'{"a":{"b":0,"b":1}}', b"NaN", b"-Infinity", b"[1e999]", b'"\xff"', b"\xef\xbb\xbf{}", b"{} {}"):
            with self.subTest(raw=raw):
                self.assert_code("JSON_INVALID", strict_load, raw)
        for invalid in ({0: True}, (1,), float("nan"), float("inf")):
            self.assert_code("JSON_INVALID", canonical, invalid)
        for invalid in ("2030-1-01T12:00:00Z", "2030-02-31T12:00:00Z", "2030-01-01T12:00:01Z", True):
            self.assert_code("TIME_INVALID", time_utc, invalid, minute=True)
        self.assertEqual(time_utc(utc_text(START), minute=True), START)

    def test_official_restore_only_with_exact_bytes(self):
        state = checkpoints()[1]
        raw = canonical(state) + b"\n"
        expected = sha256_bytes(raw)
        restored = restore_official(raw, expected, ACCOUNT, [BUY], MARKETS)
        self.assertEqual(restored, state)
        restored["posicoes"].clear()
        self.assertIn(ETH, state["posicoes"])
        self.assert_code("CHECKPOINT_MISSING", restore_official, None, expected, ACCOUNT, [BUY], MARKETS)
        self.assert_code("CHECKPOINT_HASH", restore_official, raw.rstrip(), expected, ACCOUNT, [BUY], MARKETS)
        self.assert_code("CHECKPOINT_HASH", restore_official, raw, expected.upper(), ACCOUNT, [BUY], MARKETS)

    def test_checkpoint_rejects_incoherent_states_without_mutation(self):
        initial, opened, stopped = checkpoints()
        for state in (initial, opened, stopped):
            before = deepcopy((state, ACCOUNT, [BUY], MARKETS))
            validate_checkpoint(state, ACCOUNT, [BUY], MARKETS)
            self.assertEqual((state, ACCOUNT, [BUY], MARKETS), before)
        self.assertIn(ETH, opened["posicoes"])
        self.assertNotIn(ETH, stopped["posicoes"])
        self.assertAlmostEqual(stopped["taxas_usd"], 3.9)
        changes = {
            "version": lambda s: s.update(versao=1),
            "time": lambda s: s.update(referencia_utc=utc_text(START + 181)),
            "initial": lambda s: s["decisao_inicial"].update(entrada_usd=100.0),
            "receipt": lambda s: s["decisoes_processadas"][1]["decisao"].update(entrada_usdt=100.0),
            "missing": lambda s: s.pop("patrimonio_usd"),
            "quantity": lambda s: s["posicoes"][ETH].update(quantidade=0),
            "mark": lambda s: s["marcacoes_usd"].pop(ETH),
            "cash": lambda s: s.update(caixa_usd=-1),
            "equity": lambda s: s.update(patrimonio_usd=1),
            "exposure": lambda s: s.update(exposicao_usd=1),
            "return": lambda s: s.update(retorno_pct=1),
            "drawdown": lambda s: s.update(drawdown_max_pct=101),
            "orphan": lambda s: s["posicoes"][ETH]["decisao"].update(id="orphan"),
            "duplicate": lambda s: s["operacoes_encerradas"].append({"decisao": BUY, "saida": {}}),
            "count": lambda s: s["candles_por_mercado"].update({ETH: True}),
        }
        for name, change in changes.items():
            with self.subTest(name=name):
                bad = deepcopy(opened)
                change(bad)
                before = deepcopy(bad)
                self.assert_code("CHECKPOINT_INVALID", validate_checkpoint, bad, ACCOUNT, [BUY], MARKETS)
                self.assertEqual(bad, before)
        self.assert_code("CHECKPOINT_INVALID", validate_checkpoint, {**opened, "caixa_usd": float("nan")}, ACCOUNT, [BUY], MARKETS)
        self.assert_code("CHECKPOINT_INVALID", validate_checkpoint, {**stopped, "drawdown_max_pct": 0}, ACCOUNT, [BUY], MARKETS)

    def test_checkpoint_rejects_receipts_beyond_the_processed_cutoff(self):
        _, opened, _ = checkpoints()
        future = {**WAIT, "decidido_utc": utc_text(START + 240)}
        with_future_receipt = deepcopy(opened)
        with_future_receipt["decisoes_processadas"].append({"decisao": future, "estado": "REGISTRADA"})
        self.assert_code("CHECKPOINT_INVALID", validate_checkpoint, with_future_receipt, ACCOUNT, [BUY, future], MARKETS)
        at_purchase = {**opened, "referencia_utc": BUY["entrada_utc"]}
        self.assert_code("CHECKPOINT_INVALID", validate_checkpoint, at_purchase, ACCOUNT, [BUY], MARKETS)

    def test_checkpoint_accepts_legacy_purchase_and_observation_at_the_cutoff(self):
        initial, _, _ = checkpoints()
        at_cursor = initial["referencia_utc"]
        legacy = {**INITIAL, "id": "eth-legada", "mercado": "BITSTAMP:ETHUSD", "entrada_utc": at_cursor, "taxa_pct": 0}
        observation = {**WAIT, "decidido_utc": at_cursor}
        future = {**WAIT, "id": "futura", "decidido_utc": utc_text(START + 240)}
        state = advance(initial, {}, timestamp(at_cursor), [legacy, observation], MARKETS)
        self.assertEqual([row["estado"] for row in state["decisoes_processadas"]], ["IMPORTADA", "APLICADA", "REGISTRADA"])
        validate_checkpoint(state, ACCOUNT, [legacy, observation, future], MARKETS)

    def test_checkpoint_requires_a_position_or_closure_for_every_accepted_purchase(self):
        initial, opened, stopped = checkpoints()
        missing_closure = deepcopy(stopped)
        self.assertEqual(missing_closure["operacoes_encerradas"].pop()["decisao"], BUY)
        self.assert_code("CHECKPOINT_INVALID", validate_checkpoint, missing_closure, ACCOUNT, [BUY], MARKETS)

        missing_position = deepcopy(opened)
        removed = missing_position["posicoes"].pop(ETH)
        value = removed["quantidade"] * missing_position["marcacoes_usd"][ETH]
        missing_position["caixa_usd"] += value
        missing_position["exposicao_usd"] -= value
        self.assert_code("CHECKPOINT_INVALID", validate_checkpoint, missing_position, ACCOUNT, [BUY], MARKETS)

        refused = deepcopy(initial)
        refused["decisoes_processadas"].append({"decisao": BUY, "estado": "RECUSADA"})
        self.assertNotIn(ETH, refused["posicoes"])
        self.assertEqual(refused["operacoes_encerradas"], [])
        validate_checkpoint(refused, ACCOUNT, [BUY], MARKETS)

    def test_transitions_preserve_history_counters_and_same_cursor(self):
        initial, opened, stopped = checkpoints()

        def compare(old, new, previous=None, current=None):
            validate_transition(old, new, ACCOUNT, [BUY] if previous is None else previous,
                                [BUY] if current is None else current, MARKETS)

        compare(initial, deepcopy(initial))
        compare(initial, opened)
        compare(opened, stopped)
        refusal = {**BUY, "id": "recusada"}
        at_cursor = deepcopy(stopped)
        at_cursor["decisoes_processadas"].extend([{"decisao": refusal, "estado": "RECUSADA"},
                                                 {"decisao": WAIT, "estado": "REGISTRADA"}])
        at_cursor["estado_dados"] = "ATUALIZADO"
        compare(stopped, at_cursor, current=[BUY, refusal, WAIT])
        self.assert_code("DECISION_PREFIX", compare, initial, initial, [BUY], [])
        self.assert_code("DECISION_PREFIX", compare, initial, initial, [BUY], [{**BUY, "id": "editada"}])
        altered = deepcopy(opened)
        altered["decisoes_processadas"][0]["motivo"] = "editado"
        self.assert_code("RECEIPT_PREFIX", compare, opened, altered)
        altered = deepcopy(stopped)
        altered["operacoes_encerradas"][0]["saida"]["motivo"] = "editado"
        self.assert_code("CLOSED_PREFIX", compare, stopped, altered)
        earlier = advance(start_book(10000, INITIAL), {BITSTAMP: [bar(START)]}, START + 60, [BUY], MARKETS)
        self.assert_code("CURSOR_REGRESSION", compare, initial, earlier)
        for key in ("candles_verificados", "taxas_usd", "pico_patrimonio_usd", "drawdown_max_pct"):
            previous = {**opened, key: opened[key] + 1}
            current = opened
            if key == "pico_patrimonio_usd":
                previous["drawdown_max_pct"] = 1
                current = {**opened, "drawdown_max_pct": 1}
            self.assert_code("COUNTER_REGRESSION", compare, previous, current)
        self.assert_code("COUNTER_REGRESSION", compare, opened, {**opened, "candles_por_mercado": {}})
        before_buy = advance(initial, {BITSTAMP: [bar(START + 120)]}, START + 180, [], MARKETS)
        self.assert_code("SAME_CURSOR_CONFLICT", compare, before_buy, opened, previous=[])
        altered = {**initial, "caixa_usd": initial["caixa_usd"] - 1, "patrimonio_usd": initial["patrimonio_usd"] - 1,
                   "realizado_usd": initial["realizado_usd"] - 1, "retorno_pct": initial["retorno_pct"] - 0.01,
                   "drawdown_max_pct": 1}
        self.assert_code("SAME_CURSOR_CONFLICT", compare, initial, altered)

    def test_publication_guard_checks_head_and_every_hash(self):
        snapshot = {"head": COMMIT, "account_sha256": "a" * 64, "decisions_sha256": "b" * 64, "checkpoint_sha256": "c" * 64}
        publication_guard(snapshot, deepcopy(snapshot))
        for name, value in snapshot.items():
            self.assert_code("SNAPSHOT_CHANGED", publication_guard, snapshot, {**snapshot, name: "d" * len(value)})
        self.assert_code("SNAPSHOT_INVALID", publication_guard, snapshot, {**snapshot, "extra": "a"})

    def verify(self, decisions=None, *, comment_changes=None, payload_changes=None, missing=False, **overrides):
        decisions = deepcopy([BUY, WAIT] if decisions is None else decisions)
        comment, payload, raw = receipt(decisions)
        payload.update(payload_changes or {})
        comment["body"] = "CR-PROOF-V1\n" + canonical(payload).decode()
        comment.update(comment_changes or {})
        if missing:
            comment = None
        arguments = {"expected_repo": "synthetic/radar", "expected_issue_url": ISSUE, "allowed_user_ids": {7},
                     "current_decisions": decisions, "index": 0, "commit_raw": raw, "is_ancestor": True,
                     "listing_complete": True, "observed_at": utc_text(START + 300), **overrides}
        before = deepcopy((comment, arguments))
        try:
            result = verify_receipt(comment, **arguments)
        finally:
            self.assertEqual((comment, arguments), before)
        return result["state"], result["reason"]

    def test_timestamp_proof_is_independent_of_prices_and_collection_delay(self):
        self.assertEqual(self.verify(), ("VALIDA", "OK"))
        self.assertEqual(self.verify(index=1), ("VALIDA", "OK"))
        self.assertEqual(self.verify(comment_changes={"committed_at": utc_text(START + 600)}), ("VALIDA", "OK"))
        self.assertEqual(self.verify([{"id": "sem-preco", "lado": "COMPRA_SPOT", "entrada_utc": BUY["entrada_utc"],
                                       "execucao": "ABERTURA_1M"}]), ("VALIDA", "OK"))
        for options, expected in [
            ({"listing_complete": False}, "INCOMPLETE_LIST"),
            ({"commit_raw": None}, "UNVERIFIED_COMMIT"),
            ({"is_ancestor": None}, "UNVERIFIED_COMMIT"),
            ({"missing": True, "observed_at": utc_text(START + 119)}, "BEFORE_EXECUTION"),
        ]:
            self.assertEqual(self.verify(**options), ("PENDENTE", expected))
        self.assertEqual(self.verify(missing=True, observed_at=BUY["entrada_utc"]), ("RECUSADA", "MISSING_PROOF"))
        self.assert_code("INPUT_INVALID", self.verify, index=True)

    def test_rejects_modified_late_or_unlinked_proofs(self):
        _, payload, _ = receipt([BUY, WAIT])
        items = payload["items"]
        for options, expected in [
            ({"comment_changes": {"created_at": BUY["entrada_utc"], "updated_at": BUY["entrada_utc"]}}, "LATE_PROOF"),
            ({"comment_changes": {"created_at": WAIT["decidido_utc"], "updated_at": WAIT["decidido_utc"]}}, "LATE_PROOF"),
            ({"comment_changes": {"updated_at": BUY["entrada_utc"]}}, "EDITED"),
            ({"comment_changes": {"issue_url": ISSUE + "0"}}, "ISSUE_MISMATCH"),
            ({"comment_changes": {"user": {"id": 9}}}, "AUTHOR_MISMATCH"),
            ({"comment_changes": {"id": True}}, "COMMENT_INVALID"),
            ({"comment_changes": {"body": "sem-prova"}}, "BODY_INVALID"),
            ({"observed_at": utc_text(START + 118)}, "FUTURE_PROOF"),
            ({"expected_commit": "b" * 40}, "COMMIT_MISMATCH"),
            ({"commit_raw": b"[]"}, "HASH_MISMATCH"),
            ({"current_decisions": [{**BUY, "alocado_usd": 9}, WAIT]}, "PREFIX_MISMATCH"),
            ({"payload_changes": {"items": items[:1]}}, "BATCH_MISMATCH"),
            ({"payload_changes": {"items": items[::-1]}}, "BATCH_MISMATCH"),
            ({"payload_changes": {"items": [{**items[0], "execution_utc": WAIT["decidido_utc"]}, items[1]]}}, "BATCH_MISMATCH"),
            ({"payload_changes": {"items": [{**items[0], "id": "outro"}, items[1]]}, "commit_raw": None}, "BATCH_MISMATCH"),
            ({"payload_changes": {"start": 1}, "is_ancestor": None}, "BATCH_MISMATCH"),
            ({"is_ancestor": False}, "NOT_ANCESTOR"),
        ]:
            with self.subTest(expected=expected, options=options):
                self.assertEqual(self.verify(**options), ("RECUSADA", expected))
        self.assertEqual(self.verify([{**BUY, "execucao": None}, WAIT]), ("RECUSADA", "OPEN_MODE_REQUIRED"))
        self.assertEqual(self.verify([BUY, {**WAIT, "decidido_utc": utc_text(START + 60)}]), ("RECUSADA", "LATE_PROOF"))

    def test_unverified_commit_still_checks_all_execution_minutes_and_purchase_modes(self):
        legacy = {**INITIAL, "id": "legada", "entrada_utc": BUY["entrada_utc"]}
        for unavailable in ({"commit_raw": None}, {"is_ancestor": None}, {"commit_raw": None, "is_ancestor": None}):
            for entry in (utc_text(START + 60), BUY["entrada_utc"]):
                with self.subTest(unavailable=unavailable, entry=entry):
                    created = BUY["entrada_utc"]
                    self.assertEqual(self.verify([{**BUY, "entrada_utc": entry}, WAIT], index=1,
                                                 comment_changes={"created_at": created, "updated_at": created},
                                                 **unavailable), ("RECUSADA", "LATE_PROOF"))
            with self.subTest(unavailable=unavailable):
                self.assertEqual(self.verify([legacy, WAIT], index=1, **unavailable), ("RECUSADA", "OPEN_MODE_REQUIRED"))
                self.assertEqual(self.verify(index=1, **unavailable), ("PENDENTE", "UNVERIFIED_COMMIT"))
