import tempfile
import unittest
from pathlib import Path

from crypto_radar.delivery import ARCHIVE, check, generate
from crypto_radar.report import derivative_availability
from experiments.open_source.coinalyze_probe import STEP, aggression, catalog, cvd, history, variations


class DeliveryTests(unittest.TestCase):
    def test_numeric_delivery_requires_values_and_the_reader_verifies_access(self):
        row = {"estado": "INCONCLUSIVO", "mercados": {"PF_XBTUSD": {"fontes": {}}}}
        empty = derivative_availability(row)
        self.assertEqual(empty["acesso_api"], "RESPONDEU")
        self.assertFalse(empty["entrega"]["valores_no_relatorio"])
        self.assertFalse(empty["entrega"]["acessivel_ia"])
        row["mercados"]["PF_XBTUSD"]["funding"] = {"ultimo_liquidado": {"taxa": 0}}
        local = derivative_availability(row)
        self.assertTrue(local["entrega"]["valores_no_relatorio"])
        self.assertIsNone(local["entrega"]["acessivel_ia"])

    def test_reads_compressed_prices_and_sqlite_with_checksum(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            generate(directory)
            receipt = check(directory)
            self.assertEqual(receipt["variacao_oi_sintetico_pct"], 2.5)
            self.assertEqual(receipt["fechados_1h"], 250)
            self.assertTrue(receipt["etapas"]["acessivel_ao_leitor"])
            with (directory / ARCHIVE).open("ab") as stream:
                stream.write(b"bad")
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                check(directory)

    def test_coinalyze_selects_distinct_exchanges_and_does_not_override_coverage_flags(self):
        selected = [{"symbol": "B" + str(i), "exchange": exchange, "base_asset": "BTC",
                     "quote_asset": quote, "is_perpetual": True, "margined": "STABLE"} for i, (exchange, quote) in enumerate(
                         (("b", "USDC"), ("b", "USDT"), ("c", "USDT"), ("d", "USD")))]
        names = [{"code": "b", "name": "Binance"}, {"code": "c", "name": "Bybit"}]
        inventory, checked = catalog(selected, names, 2)
        self.assertEqual(len(inventory["BTC"]), 4)
        self.assertEqual([entry["id"] for entry in checked], ["B1", "B2"])
        self.assertFalse(checked[0]["agressor_anunciado"])
        self.assertEqual(inventory["FET"], [])

    def test_coinalyze_validates_utc_comparison_and_never_claims_delivery(self):
        stop = 800 * STEP
        sample = [{"t": t, "v": 20, "bv": 11, "c": 9}
                  for t in range(stop - 8 * 86400, stop, STEP)]
        stats, validated = history([*sample, {"t": stop, "v": 4, "bv": 10}], sample[0]["t"], stop, STEP,
                                   aggression, "CONTRACTS")
        self.assertTrue(stats["validado"])
        self.assertTrue(variations(validated, stop, 168, "CONTRACTS")["validado"])
        self.assertTrue(cvd(validated, stop, True, "CONTRACTS")["validado"])
        self.assertFalse(cvd(validated, stop, False, "CONTRACTS")["validado"])
        self.assertFalse(cvd(validated, stop, True, "CONTRACTS")["valor_acessivel_ia"])
        self.assertNotIn("valor", cvd(validated, stop, True, "CONTRACTS"))
        del validated[stop - STEP]
        self.assertFalse(variations(validated, stop, 1, "CONTRACTS")["validado"])
        self.assertFalse(cvd(validated, stop, True, "CONTRACTS")["validado"])
        bad = {**sample[-1], "bv": 12}
        stats, validated = history([*sample, bad], sample[0]["t"], stop, STEP, aggression, "CONTRACTS")
        self.assertFalse(stats["validado"])
        self.assertEqual(validated, {})
