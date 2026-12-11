"""Producer and reader coverage for the historical funding rounding boundary."""
from copy import deepcopy
from math import fsum, inf, nextafter
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from crypto_radar import trader_analytics as a
from crypto_radar.market import utc_text
from crypto_radar.strategic_context import canonical_bytes
from test_dec277_analytics import build, fixture_sources, patch_source, policy, read
from test_dec277_coinalyze import CUT, DAY_CLOSE, PATHS, SOURCE, collect_fixture


KEY = (SOURCE, "ativos", "ETH", "funding_historico_ponderado_diario")
STAMP = utc_text(DAY_CLOSE-2*86400)
PCT = "participacao_no_oi_observado_pct"
EXCESS = nextafter(100.0, inf)
WEIGHTS = {"A": 21497191.54, "6": 17098783.52, "3": 25914111.07}
LABELS = ["coinalyze/" + asset for asset in a.ASSETS] + ["report/cobertura", "market/BINANCE:ETHUSDT/1h"]


def at(rows):
    return next(row for row in rows if row["fim_exclusivo_utc"] == STAMP)


class FundingPrecision(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc, cls.calls, _ = collect_fixture(funding_weights=WEIGHTS)

    def test_producer_roundtrip_changes_only_proven_full_coverage(self):
        source_doc = canonical_bytes(self.doc)
        eth = self.doc["ativos"]["ETH"]
        original = eth[KEY[-1]]
        excess = at(original)
        self.assertEqual((len(original), self.calls, len(PATHS)), (8, 10, 28))
        self.assertEqual(excess["oi_elegivel_usd"], fsum(WEIGHTS.values()))
        self.assertEqual(at(eth["oi_historico_15m"])["oi_usd"], excess["oi_elegivel_usd"])
        self.assertEqual(excess[PCT], EXCESS)
        self.assertEqual(sum(row[PCT] == EXCESS for row in original), 1)
        with TemporaryDirectory() as directory:
            source, _ = fixture_sources(Path(directory))
        source = patch_source(source, SOURCE, lambda doc: doc.update(self.doc))
        raw = policy(*PATHS)
        legacy = policy(version=1)

        def build_and_read():
            files, auth = build(source, raw)
            return read(files, auth, raw, LABELS)[0]

        # Reproduce the old projection: canonical venue IDs, untouched float.
        project = a.coinalyze_projection
        with patch.object(a, "coinalyze_projection",
                          side_effect=lambda key, value, doc: (
                              [a.coinalyze_venues(row, eth["exchanges_selecionadas"]) for row in value]
                              if key == KEY else project(key, value, doc))):
            before = build_and_read()
            legacy_before = build(source, legacy)[0]
        after = build_and_read()
        self.assertEqual(legacy_before, build(source, legacy)[0])
        label = "coinalyze/ETH"
        before_data, after_data = before[label]["data"], after[label]["data"]
        self.assertNotIn(KEY[-1], before_data)
        self.assertEqual(len(before_data), 3)  # two CVD windows and the OI group
        for name in before_data:
            self.assertEqual(before_data[name], after_data[name])
        expected = [dict(row, exchanges=["binance", "bybit", "okx"]) for row in original]
        at(expected)[PCT] = 100.0
        self.assertEqual(canonical_bytes(after_data[KEY[-1]]), canonical_bytes(expected))
        for other in set(LABELS) - {label}:
            self.assertEqual(before[other], after[other])
        for asset in a.ASSETS:
            data = after["coinalyze/" + asset]["data"]
            self.assertEqual(len(data) - 1 + len(data["variacoes_oi"]), 7)
            self.assertNotIn("oi_historico_15m", data)
            self.assertNotIn("liquidacoes_15m", data)
        self.assertEqual(canonical_bytes(self.doc), source_doc)

    def test_exact_100_and_partial_share_do_not_consult_witness(self):
        for share in (100, 100.0, 100/3):
            with self.subTest(share=share, type=type(share)):
                doc = deepcopy(self.doc)
                eth = doc["ativos"]["ETH"]
                row = at(eth[KEY[-1]])
                row[PCT] = share
                if share < 50:
                    row.update(exchanges=["OKX"], representatividade="MINORIA DO OI OBSERVADO")
                eth.pop("oi_historico_15m")
                result = a.select(KEY, eth[KEY[-1]], CUT, document=doc)
                self.assertEqual(type(at(result)[PCT]), type(share))
                self.assertEqual(at(result)[PCT], share)
                self.assertEqual(at(result)["exchanges"], ["okx"] if share < 50 else ["binance", "bybit", "okx"])

    def test_ambiguous_or_invalid_witness_rejects_the_entire_array(self):
        for name in ("two ULP", "higher", "missing", "not an array", "missing total", "different", "null", "infinite",
                     "zero", "duplicate", "time", "asset", "venue", "Kraken", "unknown", "collision", "other row",
                     "invalid composition", "invalid share evidence"):
            with self.subTest(name=name):
                doc = deepcopy(self.doc)
                eth = doc["ativos"]["ETH"]
                rows = eth[KEY[-1]]
                row = at(rows)
                history = eth["oi_historico_15m"]
                witness = at(history)
                if name in ("two ULP", "higher"):
                    row[PCT] = nextafter(EXCESS, inf) if name == "two ULP" else 101
                elif name == "missing":
                    eth.pop("oi_historico_15m")
                elif name == "not an array":
                    eth["oi_historico_15m"] = witness
                elif name == "missing total":
                    witness.pop("oi_usd")
                elif name in ("different", "null", "infinite", "zero"):
                    witness["oi_usd"] = {"different": nextafter(witness["oi_usd"], inf), "null": None,
                                         "infinite": inf, "zero": 0}[name]
                elif name == "duplicate":
                    history.append(witness.copy())
                elif name == "time":
                    witness["fim_exclusivo_utc"] = utc_text(DAY_CLOSE-2*86400+900)
                elif name == "asset":
                    eth["oi_historico_15m"] = doc["ativos"]["BTC"]["oi_historico_15m"]
                elif name in ("venue", "Kraken", "unknown", "collision"):
                    witness["exchanges"] = {"venue": ["Binance", "OKX"], "Kraken": ["Binance", "Kraken", "OKX"],
                                            "unknown": ["Binance US", "Bybit", "OKX"],
                                            "collision": ["Binance", "Bybit", "OKX", "binance"]}[name]
                elif name == "other row":
                    rows[-1]["valor_pct_8h_estimado"] = None
                elif name == "invalid composition":
                    row["exchanges"] = ["Bybit", "OKX"]
                elif name == "invalid share evidence":
                    row["oi_elegivel_usd"] = witness["oi_usd"] = 300
                self.assertIs(a.select(KEY, rows, CUT, document=doc), a.ABSENT)

    def test_python_reader_rejects_above_100_even_with_source_witness(self):
        rows = [dict(row, exchanges=["binance", "bybit", "okx"])
                for row in self.doc["ativos"]["ETH"][KEY[-1]]]
        self.assertIs(a.select(KEY, rows, CUT, reader=True, document=self.doc), a.ABSENT)
        at(rows)[PCT] = 100.0
        self.assertEqual(a.select(KEY, rows, CUT, reader=True), rows)
