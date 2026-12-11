"""Exercise the real Coinalyze aggregate with a synthetic endpoint client."""
from collections import Counter
from tempfile import TemporaryDirectory
from pathlib import Path
import unittest
from unittest.mock import patch

from crypto_radar import coinalyze_aggregate as aggregate, trader_analytics as a, trader_view as v
from crypto_radar.market import utc_text
from crypto_radar.strategic_context import canonical_bytes, decode
from test_dec277_analytics import CUT, build, fixture_sources, patch_source, policy, read


SOURCE = "coinalyze.json"
STOP = CUT - CUT % 900
DAY_CLOSE = CUT - CUT % 86400
DISPLAY = {"A": "Binance", "6": "Bybit", "3": "OKX", "H": "Hyperliquid"}
VENUES = {asset: ("A", "6", "3") for asset in a.ASSETS}
EXCLUDED = {"liquidacoes_15m", "oi_historico_15m"}
PATHS = tuple(key for key in a.SPECS if key[0] == SOURCE and key[3] not in EXCLUDED)


def collect_fixture(*, sparse=False, funding_weights=None):
    calls = Counter()
    instruments = {f"{asset}USDT.{code}": (asset, code) for asset, codes in VENUES.items() for code in codes}
    markets = [dict(symbol=symbol, symbol_on_exchange=f"{asset}USDT", base_asset=asset, exchange=code,
                    is_perpetual=True, quote_asset="USDT", margined="STABLE", oi_lq_vol_denominated_in="BASE_ASSET",
                    has_ohlcv_data=True, has_buy_sell_data=True) for symbol, (asset, code) in instruments.items()]

    def client(endpoint, params):
        calls[endpoint] += 1
        if endpoint == "future-markets":
            return {}, markets
        if endpoint == "exchanges":
            return {}, [dict(code=code, name=name) for code, name in DISPLAY.items()]
        result = []
        for symbol in params["symbols"].split(","):
            asset, code = instruments[symbol]
            points = []
            if endpoint in ("open-interest", "funding-rate", "predicted-funding-rate"):
                if endpoint != "predicted-funding-rate" or code != "3":
                    result.append(dict(symbol=symbol, update=CUT*1000,
                                       value=200 if endpoint == "open-interest" else 0.01))
                continue
            if endpoint == "open-interest-history":
                anchors = set(range(STOP-767*900, STOP+900, 900))
                if asset == "FET" and code == "6":
                    anchors.difference_update(range(STOP-767*900, STOP-690*900, 900))
                    anchors.add(STOP-604800)
                if sparse and asset == "ETH":
                    anchors.discard(STOP-604800)
                points = [dict(t=end-900, o=value, h=value, l=value, c=value)
                          for end in sorted(anchors)
                          for value in [funding_weights[code] if funding_weights is not None
                                        and asset == "ETH" and end == DAY_CLOSE-2*86400
                                        else 200 if end == STOP else 100]]
            elif endpoint == "funding-rate-history" and not (sparse and asset == "PENDLE"):
                days = 8 if funding_weights is not None and asset == "ETH" else 1
                points = [dict(t=DAY_CLOSE-day*86400, o=0.01, h=0.01, l=0.01, c=0.01)
                          for day in range(days, 0, -1)]
            elif endpoint == "ohlcv-history":
                span = 3600 if sparse and asset == "PENDLE" else 8*86400
                points = [dict(t=start, o=10, h=10, l=10, c=10, v=5, bv=3)
                          for start in range(STOP-span, STOP, 900)
                          if not (asset == "FET" and code == "6" and start < STOP-691*900)]
            elif endpoint == "liquidation-history":
                points = [dict(t=STOP-900, l=20, s=10)]
            result.append(dict(symbol=symbol, history=points))
        return {}, result

    def interval(row, *, as_of):
        if row["contrato"].startswith(("PENDLE", "FET")) and row["exchange"] != "OKX":
            return None
        return {"minutos": 480, "historico": True}

    with patch.object(aggregate, "funding_interval", side_effect=interval) as intervals, patch("crypto_radar.coinalyze.time", return_value=CUT):
        doc = aggregate.collect(CUT, None, client=client)
    return doc, sum(calls.values()), intervals.call_count


class CoinalyzeProjection(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc, cls.calls, cls.intervals = collect_fixture()
        with TemporaryDirectory() as directory:
            cls.source, _ = fixture_sources(Path(directory))
        cls.source = patch_source(cls.source, SOURCE, lambda obj: obj.update(cls.doc))
        cls.raw = policy(*PATHS)
        cls.labels = ["coinalyze/" + asset for asset in VENUES]

    def view(self, source, labels):
        files, auth = build(source, self.raw)
        return read(files, auth, self.raw, labels)[0]

    def test_producer_to_reader_all_assets_preserves_values_and_legacy(self):
        before = dict(self.source)
        self.assertEqual((len(PATHS), self.calls, self.intervals), (28, 10, 12))
        legacy_policy = policy(version=1)
        baseline_labels = ["report/cobertura", "market/BINANCE:ETHUSDT/1h", "kraken/ETH"]
        with patch.object(a, "coinalyze_projection", side_effect=lambda key, value, doc: value):
            legacy_before = build(self.source, legacy_policy)[0]
            original = self.view(self.source, self.labels + baseline_labels)
        legacy_after = build(self.source, legacy_policy)[0]
        self.assertEqual(legacy_before, legacy_after)
        result = self.view(self.source, self.labels + baseline_labels)
        for label in baseline_labels:
            self.assertEqual(original[label], result[label])
        for asset, codes in VENUES.items():
            with self.subTest(asset=asset):
                label = "coinalyze/" + asset
                canonical = sorted(DISPLAY[code].lower() for code in codes)
                row = self.doc["ativos"][asset]
                self.assertEqual(row["cvd_futures_1h"]["exchanges"], sorted(DISPLAY[code] for code in codes))
                self.assertEqual(original[label], {"state": "NA", "reason": "NA_VALIDACAO"})
                got = result[label]["data"]
                self.assertEqual(set(got), {"cvd_futures_1h", "variacoes_oi", "cvd_futures_4h", "funding_historico_ponderado_diario"})
                self.assertEqual(got["cvd_futures_1h"], dict(row["cvd_futures_1h"], exchanges=canonical))
                self.assertEqual(got["cvd_futures_1h"]["delta_base"], 4 * len(codes))
                self.assertEqual(got["cvd_futures_4h"]["delta_base"], 16 * len(codes))
                funding, = got["funding_historico_ponderado_diario"]
                major = asset in ("BTC", "ETH")
                funding_venues = canonical if major else ["okx"]
                self.assertEqual(funding, dict(row["funding_historico_ponderado_diario"][0], exchanges=funding_venues))
                self.assertAlmostEqual(funding["valor_pct_8h_estimado"], 0.01)
                self.assertAlmostEqual(funding["participacao_no_oi_observado_pct"], 100 if major else 100/3)
                self.assertEqual(row["funding_previsto"]["exchanges"], ["Binance", "Bybit"] if major else [])
                self.assertEqual(row["funding_atual"]["exchanges"], sorted(DISPLAY[code] for code in codes) if major else ["OKX"])
                self.assertEqual(row["funding_previsto"]["valor_pct_8h_estimado"] is None, not major)
                self.assertNotIn("funding_previsto", got)
                self.assertNotIn("funding_atual", got)
                horizons = ("1h", "4h", "24h", "168h")
                self.assertEqual(got["variacoes_oi"], {hour: dict(row["variacoes_oi"][hour], exchanges=canonical)
                                                     for hour in horizons})
                self.assertTrue(all(item["variacao_pct"] == 100 for item in got["variacoes_oi"].values()))
        self.assertEqual(before, self.source)
        fet = self.doc["ativos"]["FET"]
        for series in ("oi_historico_15m", "delta_futures_15m"):
            self.assertEqual(Counter(tuple(row["exchanges"]) for row in fet[series]),
                             {("Binance", "Bybit", "OKX"): 691, ("Binance", "OKX"): 77})

    def test_legitimate_producer_gaps_remain_absent(self):
        doc, _, _ = collect_fixture(sparse=True)
        source = patch_source(self.source, SOURCE, lambda target: target.update(doc))
        result = self.view(source, self.labels)
        eth = result["coinalyze/ETH"]["data"]
        pendle = result["coinalyze/PENDLE"]["data"]
        self.assertNotIn("168h", eth["variacoes_oi"])
        self.assertNotIn("cvd_futures_4h", pendle)
        self.assertNotIn("funding_historico_ponderado_diario", pendle)

    def test_rejects_entire_aggregate_if_provenance_or_window_is_invalid(self):
        label = "coinalyze/BTC"
        baseline = self.view(self.source, self.labels)
        edits = (
            ("unknown", {"exchanges": ["Binance US"]}, ["Binance", "Bybit", "OKX", "Binance US"]),
            ("duplicate", {"exchanges": ["Binance", "Binance"]}, None),
            ("alias collision", {"exchanges": ["Binance", "binance"]}, None),
            ("selected collision", {}, ["Binance", "binance", "Bybit", "OKX"]),
            ("Kraken", {"exchanges": ["Binance", "Kraken"]}, ["Binance", "Bybit", "Kraken", "OKX"]),
            ("wrong provenance", {"exchanges": ["Hyperliquid"]}, None),
            ("future", {"fim_exclusivo_utc": utc_text(STOP+900)}, None),
            ("wrong window", {"ancora_utc": utc_text(STOP-7200)}, None),
            ("empty venues", {"exchanges": []}, None),
            ("null", {"delta_base": None}, None),
            ("wrong units", {"unidade": "USD"}, None),
        )
        for name, changes, selected in edits:
            with self.subTest(name=name):
                def edit(doc):
                    row = doc["ativos"]["BTC"]
                    row["cvd_futures_1h"].update(changes)
                    if selected is not None:
                        row["exchanges_selecionadas"] = selected
                source = patch_source(self.source, SOURCE, edit)
                result = self.view(source, self.labels)
                if name == "selected collision":
                    self.assertEqual(result[label], {"state": "NA", "reason": "NA_VALIDACAO"})
                else:
                    expected = {key: value for key, value in baseline[label]["data"].items() if key != "cvd_futures_1h"}
                    self.assertEqual(result[label]["data"], expected)
                for other in set(self.labels) - {label}:
                    self.assertEqual(result[other], baseline[other])

    def test_rejects_wrong_source_metadata_and_noncanonical_reader_input(self):
        for field, value in (("fonte", "outra"), ("referencia_utc", utc_text(CUT-1))):
            with self.subTest(field=field):
                source = patch_source(self.source, SOURCE, lambda doc: doc.update({field: value}))
                result = self.view(source, self.labels)
                self.assertTrue(all(row == {"state": "NA", "reason": "NA_VALIDACAO"} for row in result.values()))
        key = (SOURCE, "ativos", "BTC", "cvd_futures_1h")
        row = self.doc["ativos"]["BTC"][key[-1]]
        self.assertIs(a.select(key, row, CUT, reader=True), a.ABSENT)
        self.assertEqual(a.select(key, dict(row, exchanges=["binance", "okx"]), CUT, reader=True),
                         dict(row, exchanges=["binance", "okx"]))
