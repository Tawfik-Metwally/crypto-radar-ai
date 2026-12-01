import unittest

from crypto_radar.market import BITSTAMP, Candle, timestamp
from crypto_radar.paper import advance_book, simulate, start_book


ENTRY = "2026-12-01T18:01:00Z"
START = timestamp(ENTRY)
DECISION = {"mercado": BITSTAMP, "lado": "COMPRA_SPOT", "id": "teste", "justificativa": "Caso unitário",
            "entrada_utc": ENTRY, "entrada_usd": 100, "alocado_usd": 2000, "taxa_pct": 0.1,
            "stop_usd": 90, "alvo_inicial_usd": 110, "alvo_estendido_usd": 120}


class PaperTests(unittest.TestCase):
    def test_uses_only_post_entry_closed_candles_and_prefers_stop_on_ambiguity(self):
        book = start_book(10000, DECISION)
        prior = Candle(START - 60, START, 100, 112, 88, 99, 1, True)
        current = Candle(START, START + 60, 100, 115, 88, 103, 1, True)
        self.assertIsNone(simulate(book, [prior, current], START)["saida"])
        result = simulate(book, [prior, current], START + 60)
        self.assertTrue(result["saida"]["ambiguidade_intrabar"])
        self.assertEqual(result["saida"]["preco_usd"], 90)
        self.assertAlmostEqual(result["taxas_usd"], 3.8)
        self.assertAlmostEqual(result["realizado_usd"], -203.8)
        self.assertAlmostEqual(result["resultado_nao_realizado_usd"], 0)
        self.assertEqual(result["decisao"], DECISION)

    def test_gap_stops_replay_and_checkpoint_does_not_charge_twice(self):
        book = start_book(10000, DECISION)
        first = Candle(START, START + 60, 100, 103, 99, 102, 1, True)
        later = Candle(START + 120, START + 180, 89, 92, 87, 91, 1, True)
        result = simulate(book, [first, later], START + 180)
        self.assertEqual(result["candles_verificados"], 1)
        self.assertEqual(result["taxas_usd"], 2)
        self.assertIsNone(result["saida"])
        self.assertEqual(result, simulate(result, [first, later], START + 180))

    def test_records_next_decision_in_order_and_preserves_original(self):
        book = start_book(10000, DECISION)
        stop = Candle(START, START + 60, 100, 103, 89, 92, 1, True)
        new = {**DECISION, "id": "teste-2", "entrada_utc": "2026-12-01T18:02:00Z"}
        next_candle = Candle(START + 60, START + 120, 100, 104, 95, 98, 1, True)
        updated = advance_book(book, [stop, next_candle], START + 120, [new])
        self.assertEqual(updated["decisao"], new)
        self.assertEqual(updated["operacoes_encerradas"][0]["decisao"], DECISION)
        self.assertEqual(updated["decisoes_processadas"][-1]["estado"], "APLICADA")
        self.assertAlmostEqual(updated["taxas_usd"], 5.8)
        self.assertAlmostEqual(updated["realizado_usd"], -203.8)
        with self.assertRaisesRegex(ValueError, "somente aditivo"):
            advance_book(updated, [], START + 120, [{**new, "alocado_usd": 1000}])
