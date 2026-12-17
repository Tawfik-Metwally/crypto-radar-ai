"""P0: uma janela de 3.000 minutos não prova falta do candle seguinte.

Fixtures determinísticas, sem rede, ordens reais ou custo de aquisição.
"""

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from crypto_radar.market import timestamp, utc_text
from crypto_radar.paper_integrity import canonical, validate_checkpoint, validate_transition
from crypto_radar.paper_portfolio import advance
from crypto_radar.paper_runner import update_portfolio, update_protected
from test_paper_execution import ACCOUNT, BITSTAMP, ENTRY, ETH, FX, MARKETS, bar, checkpoint
from test_paper_limit import POLICY, Source, limit, plan_for, start_v3


MINUTE = 60
CAP = 3000
REMAINING = 2461


def btc(minutes, *, start=ENTRY):
    return [bar(start + offset * MINUTE, price=100) for offset in range(minutes)]


class WindowCoverageTests(unittest.TestCase):
    def setup_v3(self):
        initial, decisions = start_v3(flat=True)
        opts = {"limit_policy": POLICY, "migration_count": len(decisions)}
        return initial, decisions, opts

    def test_exact_3000_are_verified_without_inventing_missing_market_candle(self):
        initial, decisions, opts = self.setup_v3()
        cutoff = ENTRY + (CAP + REMAINING) * MINUTE
        source = Source({BITSTAMP: btc(CAP + REMAINING)})
        partial, temporal = update_protected(initial, ACCOUNT, decisions, cutoff, source, MARKETS,
                                             plan_for(initial, decisions), **opts)
        self.assertEqual(source.calls, [(BITSTAMP, ENTRY, ENTRY + CAP * MINUTE, cutoff)])
        self.assertEqual(partial["referencia_utc"], utc_text(ENTRY + CAP * MINUTE))
        self.assertEqual(partial["candles_verificados"] - initial["candles_verificados"], CAP)
        self.assertEqual(partial["estado_dados"], "COBERTURA INCOMPLETA")
        self.assertEqual(partial["mercados_com_lacuna"], [])
        self.assertIsNone(partial["candle_faltante_utc"])
        self.assertEqual(temporal["state"], "VERIFICADO")
        self.assertEqual(temporal["cobertura"], {
            "estado": "JANELA_LIMITADA", "proximo_nao_solicitado_utc": utc_text(ENTRY + CAP * MINUTE),
            "corte_utc": utc_text(cutoff)})
        self.assertEqual(partial["erros_por_mercado"], {})
        validate_checkpoint(partial, ACCOUNT, decisions, MARKETS, **opts)
        validate_transition(initial, partial, ACCOUNT, decisions, decisions, MARKETS, **opts)

        complete, rest = update_protected(partial, ACCOUNT, decisions, cutoff, source, MARKETS,
                                          plan_for(partial, decisions), **opts)
        self.assertEqual(source.calls[-1], (BITSTAMP, ENTRY + CAP * MINUTE, cutoff, cutoff))
        self.assertEqual(complete["estado_dados"], "ATUALIZADO")
        self.assertEqual(complete["referencia_utc"], utc_text(cutoff))
        self.assertEqual(complete["candles_verificados"] - partial["candles_verificados"], REMAINING)
        self.assertIsNone(complete["candle_faltante_utc"])
        self.assertNotIn("cobertura", rest)
        validate_transition(partial, complete, ACCOUNT, decisions, decisions, MARKETS, **opts)

        expected = advance(initial, source.series, cutoff, decisions, MARKETS, execution_v2=True,
                           temporal=plan_for(initial, decisions), temporal_result={}, **opts)
        expected["erros_por_mercado"] = {}
        self.assertEqual(canonical(complete), canonical(expected))
        again, _ = update_protected(complete, ACCOUNT, decisions, cutoff, source, MARKETS,
                                     plan_for(complete, decisions), **opts)
        self.assertEqual(canonical(again), canonical(complete))
        self.assertEqual(len(source.calls), 2)

    def test_real_missing_minute_inside_requested_window_still_blocks(self):
        initial, decisions, opts = self.setup_v3()
        missing = ENTRY + 12 * MINUTE
        rows = [row for row in btc(25) if row.start != missing]
        partial, temporal = update_protected(initial, ACCOUNT, decisions, ENTRY + 25 * MINUTE,
                                             Source({BITSTAMP: rows}), MARKETS,
                                             plan_for(initial, decisions), **opts)
        self.assertEqual(partial["referencia_utc"], utc_text(missing))
        self.assertEqual(partial["candles_verificados"] - initial["candles_verificados"], 12)
        self.assertEqual(partial["candle_faltante_utc"], utc_text(missing))
        self.assertEqual(partial["mercados_com_lacuna"], [BITSTAMP])
        self.assertEqual(partial["estado_dados"], "COBERTURA INCOMPLETA")
        self.assertNotIn("cobertura", temporal)
        validate_transition(initial, partial, ACCOUNT, decisions, decisions, MARKETS, **opts)

    def test_missing_at_first_minute_and_duplicate_are_not_mislabeled_as_capacity(self):
        initial, decisions, opts = self.setup_v3()
        for rows in ([], [bar(), bar()]):
            with self.subTest(rows=len(rows)):
                partial, temporal = update_protected(initial, ACCOUNT, decisions, ENTRY + 5 * MINUTE,
                                                     Source({BITSTAMP: rows}), MARKETS,
                                                     plan_for(initial, decisions), **opts)
                self.assertEqual(partial["referencia_utc"], utc_text(ENTRY))
                self.assertEqual(partial["candle_faltante_utc"], utc_text(ENTRY))
                self.assertEqual(partial["mercados_com_lacuna"], [BITSTAMP])
                self.assertNotIn("cobertura", temporal)

    def test_bad_explicit_window_is_rejected_before_any_processing(self):
        initial, decisions, opts = self.setup_v3()
        cutoff = ENTRY + 5 * MINUTE
        for window in (True, float(ENTRY + MINUTE), ENTRY - MINUTE, ENTRY + 5 * MINUTE + 1,
                       ENTRY + 6 * MINUTE, -1):
            with self.subTest(window=window), self.assertRaisesRegex(ValueError, "REQUESTED_WINDOW_INVALID"):
                advance(initial, {BITSTAMP: btc(5)}, cutoff, decisions, MARKETS, execution_v2=True,
                        temporal=plan_for(initial, decisions), temporal_result={}, requested_end=window, **opts)

    def test_unverified_future_order_still_freezes_and_does_not_create_capacity_notice(self):
        initial, past, opts = self.setup_v3()
        due = ENTRY + 20 * MINUTE
        command = limit(ETH, entry=due, token="pending-proof")
        decisions = past + [command]
        plan = plan_for(initial, decisions, {command["id"]: ("PENDENTE", "UNVERIFIED_COMMIT")}, state="DEGRADED")
        partial, temporal = update_protected(initial, ACCOUNT, decisions, ENTRY + 3020 * MINUTE,
                                             Source({BITSTAMP: btc(20)}), MARKETS, plan, **opts)
        self.assertEqual(partial["referencia_utc"], utc_text(due))
        self.assertIsNone(partial["candle_faltante_utc"])
        self.assertEqual(temporal["state"], "BLOQUEADO")
        self.assertEqual(temporal["ids"], [command["id"]])
        self.assertNotIn("cobertura", temporal)

    def test_limit_order_across_cap_is_single_filled_and_reconcilable(self):
        initial, past, opts = self.setup_v3()
        new = limit(ETH, entry=ENTRY + (CAP - 1) * MINUTE, minutes=4, token="caporder")
        decisions = past + [new]
        cutoff = ENTRY + (CAP + 6) * MINUTE
        candles = {
            BITSTAMP: btc(CAP + 6),
            ETH: [bar(ENTRY + (CAP - 1) * MINUTE, price=103, low=102),
                  bar(ENTRY + CAP * MINUTE, price=99, low=98),
                  *[bar(ENTRY + (CAP + i) * MINUTE, price=103) for i in range(1, 6)]],
            FX: [bar(ENTRY + (CAP - 1 + i) * MINUTE, price=1) for i in range(7)]}
        source = Source(candles)
        partial, temporal = update_protected(initial, ACCOUNT, decisions, cutoff, source, MARKETS,
                                             plan_for(initial, decisions), **opts)
        self.assertEqual(partial["referencia_utc"], utc_text(ENTRY + CAP * MINUTE))
        self.assertEqual(partial["ordens_limite"]["caporder"]["estado"], "PENDENTE")
        self.assertEqual(temporal["cobertura"]["estado"], "JANELA_LIMITADA")
        self.assertEqual(partial["mercados_com_lacuna"], [])
        validate_transition(initial, partial, ACCOUNT, past, decisions, MARKETS, **opts)
        completed, _ = update_protected(partial, ACCOUNT, decisions, cutoff, source, MARKETS,
                                        plan_for(partial, decisions), **opts)
        self.assertEqual(completed["estado_dados"], "ATUALIZADO")
        self.assertEqual(completed["ordens_limite"]["caporder"]["estado"], "EXECUTADA")
        self.assertEqual(len([e for e in completed["eventos_ordens"] if e["ordem_id"] == "caporder" and
                              e["razao"].startswith("LIMIT_FILLED")]), 1)
        validate_transition(partial, completed, ACCOUNT, decisions, decisions, MARKETS, **opts)
        expected = advance(initial, candles, cutoff, decisions, MARKETS, execution_v2=True,
                           temporal=plan_for(initial, decisions), temporal_result={}, **opts)
        expected["erros_por_mercado"] = {}
        self.assertEqual(canonical(completed), canonical(expected))

    def test_legacy_runner_obeys_cap_without_fabricating_market_gap(self):
        initial, past = checkpoint(flat=True)
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "checkpoint.json"
            path.write_text(json.dumps(initial), encoding="utf-8")
            cutoff = ENTRY + (CAP + 1) * MINUTE
            src = Source({BITSTAMP: btc(CAP + 1)})
            partial = update_portfolio(path, ACCOUNT, past, cutoff, src, MARKETS)
            self.assertEqual(partial["referencia_utc"], utc_text(ENTRY + CAP * MINUTE))
            self.assertEqual(partial["estado_dados"], "COBERTURA INCOMPLETA")
            self.assertIsNone(partial["candle_faltante_utc"])
            self.assertEqual(partial["mercados_com_lacuna"], [])
            self.assertEqual(src.calls, [(BITSTAMP, ENTRY, ENTRY + CAP * MINUTE, cutoff)])


    def test_prior_false_gap_checkpoint_resumes_without_resetting_history(self):
        initial, decisions, opts = self.setup_v3()
        cutoff = ENTRY + (CAP + 11) * MINUTE
        rows = btc(CAP + 11)
        # Exact legacy failure: the old loop looked beyond 3,000 requested bars.
        old = advance(initial, {BITSTAMP: rows[:CAP]}, cutoff, decisions, MARKETS,
                      execution_v2=True, temporal=plan_for(initial, decisions),
                      temporal_result={}, **opts)
        self.assertEqual(old["candle_faltante_utc"], utc_text(ENTRY + CAP * MINUTE))
        self.assertEqual(old["mercados_com_lacuna"], [BITSTAMP])
        self.assertEqual(old["candles_verificados"] - initial["candles_verificados"], CAP)
        validate_checkpoint(old, ACCOUNT, decisions, MARKETS, **opts)
        source = Source({BITSTAMP: rows})
        resumed, verdict = update_protected(old, ACCOUNT, decisions, cutoff, source, MARKETS,
                                            plan_for(old, decisions), **opts)
        self.assertEqual(source.calls, [(BITSTAMP, ENTRY + CAP * MINUTE, cutoff, cutoff)])
        self.assertEqual(resumed["estado_dados"], "ATUALIZADO")
        self.assertEqual(resumed["candles_verificados"] - old["candles_verificados"], 11)
        self.assertEqual(resumed["mercados_com_lacuna"], [])
        self.assertIsNone(resumed["candle_faltante_utc"])
        self.assertEqual(verdict["state"], "VERIFICADO")
        validate_transition(old, resumed, ACCOUNT, decisions, decisions, MARKETS, **opts)
        expected = advance(initial, {BITSTAMP: rows}, cutoff, decisions, MARKETS,
                           execution_v2=True, temporal=plan_for(initial, decisions),
                           temporal_result={}, **opts)
        expected["erros_por_mercado"] = {}
        self.assertEqual(canonical(resumed), canonical(expected))

    def test_last_requested_minute_absent_is_a_true_market_gap(self):
        initial, decisions, opts = self.setup_v3()
        cutoff = ENTRY + (CAP + 15) * MINUTE
        missing = ENTRY + (CAP - 1) * MINUTE
        rows = [c for c in btc(CAP + 15) if c.start != missing]
        partial, temporal = update_protected(initial, ACCOUNT, decisions, cutoff,
                                             Source({BITSTAMP: rows}), MARKETS,
                                             plan_for(initial, decisions), **opts)
        self.assertEqual(partial["referencia_utc"], utc_text(missing))
        self.assertEqual(partial["candle_faltante_utc"], utc_text(missing))
        self.assertEqual(partial["mercados_com_lacuna"], [BITSTAMP])
        self.assertNotIn("cobertura", temporal)
        validate_transition(initial, partial, ACCOUNT, decisions, decisions, MARKETS, **opts)

    def test_provider_exception_is_source_failure_not_window_capacity(self):
        initial, decisions, opts = self.setup_v3()
        class FailingSource:
            def candles(self, market, start, end, as_of):
                raise OSError("offline fixture: unavailable")
        partial, temporal = update_protected(initial, ACCOUNT, decisions,
                                             ENTRY + (CAP + 7) * MINUTE,
                                             FailingSource(), MARKETS,
                                             plan_for(initial, decisions), **opts)
        self.assertEqual(partial["referencia_utc"], utc_text(ENTRY))
        self.assertEqual(partial["candle_faltante_utc"], utc_text(ENTRY))
        self.assertEqual(partial["mercados_com_lacuna"], [BITSTAMP])
        self.assertEqual(partial["erros_por_mercado"], {BITSTAMP: "FONTE_INDISPONIVEL"})
        self.assertNotIn("cobertura", temporal)


    def test_deterministic_gap_and_window_matrix(self):
        """160 permutations prove no artificial gaps beyond the requested cap.

        The deterministic matrix also covers true gaps just before/at/after
        batch boundaries and read-only resumptions over as many as 3 passes.
        It cannot claim market availability; Source is an offline fixture.
        """
        lengths = (1, 2, 37, 2999, 3000, 3001, 3002, 5461, 5999, 6000, 6001, 8987)
        gaps = caps = transitions = verified_minutes = 0
        max_passes = 0
        for case in range(160):
            count = lengths[case % len(lengths)]
            candidates = (-1, 0, 1, count // 2, 2998, 2999, 3000, 3001, count - 1)
            missing = candidates[(case * 13 + case // 7 + 5) % len(candidates)]
            missing = missing if 0 <= missing < count else -1
            initial, decisions, opts = self.setup_v3()
            rows = [bar(ENTRY + i * MINUTE) for i in range(count) if i != missing]
            source = Source({BITSTAMP: rows})
            cutoff = ENTRY + count * MINUTE
            previous = initial
            processed = passes = 0
            with self.subTest(case=case, count=count, missing=missing):
                while processed < count:
                    book, result = update_protected(previous, ACCOUNT, decisions, cutoff, source,
                                                    MARKETS, plan_for(previous, decisions), **opts)
                    passes += 1
                    self.assertLessEqual(passes, 4)
                    validate_checkpoint(book, ACCOUNT, decisions, MARKETS, **opts)
                    validate_transition(previous, book, ACCOUNT, decisions, decisions, MARKETS, **opts)
                    transitions += 1
                    current = (timestamp(book["referencia_utc"]) - ENTRY) // MINUTE
                    expected = min(count, processed + CAP)
                    if processed <= missing < expected:
                        expected = missing
                    self.assertEqual(current, expected)
                    self.assertEqual(book["candles_verificados"] - initial["candles_verificados"], expected)
                    self.assertEqual(book["caixa_usd"], initial["caixa_usd"])
                    self.assertEqual(len(book["operacoes_encerradas"]), len(initial["operacoes_encerradas"]))
                    self.assertEqual(len(book["eventos_ordens"]), len(initial["eventos_ordens"]))
                    self.assertEqual(book["erros_por_mercado"], {})
                    self.assertEqual(source.calls[-1],
                                     (BITSTAMP, ENTRY + processed * MINUTE,
                                      ENTRY + min(count, processed + CAP) * MINUTE, cutoff))
                    if current < count:
                        self.assertEqual(book["estado_dados"], "COBERTURA INCOMPLETA")
                        if missing == current and missing < processed + CAP:
                            self.assertEqual(book["candle_faltante_utc"], utc_text(ENTRY + current * MINUTE))
                            self.assertEqual(book["mercados_com_lacuna"], [BITSTAMP])
                            self.assertNotIn("cobertura", result)
                            gaps += 1
                            break
                        self.assertEqual(current, processed + CAP)
                        self.assertIsNone(book["candle_faltante_utc"])
                        self.assertEqual(book["mercados_com_lacuna"], [])
                        self.assertEqual(result["cobertura"]["estado"], "JANELA_LIMITADA")
                        self.assertEqual(result["cobertura"]["proximo_nao_solicitado_utc"],
                                         utc_text(ENTRY + current * MINUTE))
                        if passes == 1:
                            caps += 1
                    else:
                        self.assertEqual(book["estado_dados"], "ATUALIZADO")
                        self.assertIsNone(book["candle_faltante_utc"])
                        self.assertEqual(book["mercados_com_lacuna"], [])
                        self.assertNotIn("cobertura", result)
                    verified_minutes += current - processed
                    processed = current
                    previous = book
                max_passes = max(max_passes, passes)
        self.assertEqual(transitions, 212)
        self.assertEqual(verified_minutes, 194321)
        self.assertEqual(gaps, 111)
        self.assertEqual(caps, 50)
        self.assertEqual(max_passes, 3)


if __name__ == "__main__":
    unittest.main()
