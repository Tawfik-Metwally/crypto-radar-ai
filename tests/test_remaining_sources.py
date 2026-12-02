import gzip
import json
import unittest
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic

from crypto_radar.analysis import Settings
from crypto_radar.coinalyze import Client
from crypto_radar.historical_archive import save_private_archive
from crypto_radar.market import BITSTAMP, Candle, timestamp
from crypto_radar.operational_archive import consolidate, selection_plan
from crypto_radar.private_delivery import dominance_gate
from crypto_radar.providers import coinalyze_spot, coinmarketcap


MARKET = "BINANCE:PENDLEUSDT"
SPOT = {"symbol": "id.catalogado", "exchange": "code-from-api", "base_asset": "PENDLE",
        "quote_asset": "USDT", "has_buy_sell_data": True}
EXCHANGES = [{"code": "code-from-api", "name": "Binance"}]
STOP = timestamp("2026-12-01T18:00:00Z")


class SpotHistoryTests(unittest.TestCase):
    def fixture(self, future=True):
        raw = [{"t": at, "o": 100 + i / 100, "h": 110, "l": 90, "c": 101, "v": 23,
                "bv": 10, "tx": 20, "btx": 6} for i, at in enumerate(range(STOP - 250 * 300, STOP, 300))]
        payload = raw + [{**raw[-1], "t": STOP}] if future else raw

        def client(endpoint, query, *, deadline):
            if endpoint == "ohlcv-history":
                self.assertEqual(query["symbols"], "id.catalogado")
                self.assertEqual(query["interval"], "5min")
                self.assertEqual(query["to"], STOP - 1)
            response = {"spot-markets": [SPOT], "exchanges": EXCHANGES,
                        "ohlcv-history": [{"symbol": SPOT["symbol"], "history": payload}]}
            return {"http": 200, "custo_em_simbolos": 1}, response[endpoint]

        native = [Candle(row["t"], row["t"]+300, row["o"], row["h"], row["l"], row["c"], row["v"], True,
                         taker_buy_base=10, trades=20) for row in raw]
        datasets, names, receipts = coinalyze_spot.collect(client, STOP, {(MARKET, "5m")}, monotonic()+5)
        return native, datasets, names, receipts

    def test_resolves_unique_catalog_market_and_ignores_future_candles(self):
        native, datasets, keys, _ = self.fixture()
        candles, _ = datasets[MARKET, "5m"]
        self.assertEqual(len(native), len(candles))
        self.assertEqual(candles[-1].end, STOP)
        self.assertEqual((candles[-1].taker_buy_base, candles[-1].trades, candles[-1].taker_buy_trades), (10, 20, 6))
        self.assertEqual(keys[MARKET]["symbol"], "id.catalogado")
        self.assertNotIn(BITSTAMP, keys)
        self.assertNotIn(MARKET, coinalyze_spot.spot_catalog([SPOT, {**SPOT, "symbol": "outro"}], EXCHANGES))

    def test_archive_requires_specific_authorization_and_exports_only_closed_validated_series(self):
        native, dataset, names, receipts = self.fixture()
        config = Settings()
        for flags, exported in (((), False), (("coinalyze_spot",), True)):
            with self.subTest(flags=flags), TemporaryDirectory() as temp:
                path = Path(temp)
                mapped, wanted = selection_plan({(MARKET, "5m"): native}, STOP, flags)
                self.assertIn((MARKET, "5m"), wanted)
                ops = consolidate(mapped, dataset, names, receipts, STOP, config, flags)
                state = ops[0]["mercados"][MARKET]["periodos"]["5m"]
                self.assertEqual(state["coinalyze"]["estado_validacao"], "VALIDADO")
                self.assertEqual(state["exportado"], exported)
                save_private_archive(path, ({"mercados": {}, "referencia_utc": "2026-12-01T18:00:00Z"}, {}), ops, config)
                with gzip.open(path / "market_data.json.gz", "rt", encoding="utf-8") as stream:
                    data = json.load(stream)
                self.assertEqual(MARKET in data["operacional"]["mercados"], exported)
                if exported:
                    candles = data["operacional"]["mercados"][MARKET]["periodos"]["5m"]["candles"]
                    self.assertEqual(candles[-1]["transacoes_compra_agressora"], 6)
                else:
                    self.assertNotIn("delta_absoluto", str(data))
        _, wanted = selection_plan({(MARKET, "5m"): native}, STOP, ("binance_spot",))
        self.assertNotIn((MARKET, "5m"), wanted)

    def test_quota_expires_without_reservation(self):
        client = Client("fixture")
        client.slots.extend([monotonic()] * 36)
        receipt, _ = client("ohlcv-history", {"symbols": "a,b"}, deadline=monotonic() + 0.1)
        self.assertEqual(receipt["custo_em_simbolos"], 0)
        self.assertEqual(len(client.slots), 36)

    def test_accepts_proven_base_unit_while_reporting_volume_divergence(self):
        native, dataset, names, receipts = self.fixture()
        bars, details = dataset[MARKET, "5m"]
        dataset[MARKET, "5m"] = ([*bars[:-1], replace(bars[-1], volume=24)], details)
        plan, _ = selection_plan({(MARKET, "5m"): native}, STOP, ())
        report, _, _ = consolidate(plan, dataset, names, receipts, STOP, Settings(), ("coinalyze_spot",))
        period = report["mercados"][MARKET]["periodos"]["5m"]
        self.assertEqual(period["coinalyze"]["estado_validacao"], "VALIDADO COM DIVERGÊNCIAS")
        self.assertEqual(period["coinalyze"]["estado_paridade"], "DIVERGENTE")
        self.assertTrue(period["exportado"])


class CoinMarketCapTests(unittest.TestCase):
    def test_requires_matching_timestamp_for_stablecoin_percentage(self):
        data = {"btc_dominance": 55, "eth_dominance": 15, "last_updated": "2026-12-01T10:00:00.123Z",
                "quote": {"USD": {"total_market_cap": 1000, "altcoin_market_cap": 450,
                                  "last_updated": "2026-12-01T10:00:01Z", "total_volume_24h": 51}},
                "stablecoin_market_cap": 50}
        point = coinmarketcap.normalize("global_atual", data, STOP)[0]
        self.assertEqual(point["btc_pct"], 55)
        self.assertEqual(point["altcoins_pct"], 45)
        self.assertIsNone(point["stablecoins_pct"])
        self.assertEqual(point["capitalizacao_stablecoins_observada_utc"], "2026-12-01T10:00:00.123Z")
        self.assertEqual(coinmarketcap.normalize("global_atual", data, STOP - 36000), [])

    def test_fear_greed_historic_supports_unix_string(self):
        data = [{"timestamp": str(STOP - 60), "value": 52}, {"timestamp": str(STOP+1), "value": 53}]
        result = coinmarketcap.normalize("fear_greed_historico", data, STOP)
        self.assertEqual([row["indice"] for row in result], [52])

    def test_sdk_historical_model_failure_uses_same_successful_http_response(self):
        def method():
            raise KeyError("active_market_pairs")

        class SDKError(Exception):
            pass

        payload = {"data": {"quotes": [{"timestamp": "2026-11-30T00:00:00Z"}]},
                   "status": {"error_code": 0, "credit_count": 1}}
        data, status = coinmarketcap.sdk_request(method, SDKError, received=[(200, payload)])
        self.assertEqual(data, payload["data"])
        self.assertEqual((status["http"], status["creditos"], status["erro_modelo_sdk"]), (200, 1, "KeyError"))


class PrivateDominanceGateTests(unittest.TestCase):
    def test_stale_basket_warns_when_global_dominance_is_current(self):
        basket = {"estado": "DESATUALIZADO", "amostras": 119}
        cmc = {"series": {"global_atual": {"validado": True, "ultimo_utc": "2026-12-01T17:58:59.999Z"}}}
        with self.assertLogs("crypto_radar.private_delivery", level="WARNING") as warning:
            self.assertEqual(dominance_gate(basket, cmc, STOP), (True, True))
        self.assertIn("DESATUALIZADO", warning.output[0])
        self.assertEqual(basket["estado"], "DESATUALIZADO")

    def test_stale_or_unvalidated_global_dominance_does_not_pass(self):
        basket = {"estado": "DESATUALIZADO", "amostras": 119}
        for snapshot in (
            {"validado": False, "ultimo_utc": "2026-12-01T17:59:00Z"},
            {"validado": True, "ultimo_utc": "2026-12-01T17:59:00Z",
             "observacoes": [{"dominancia_observada_utc": "2026-12-01T16:59:59.999Z"}]},
            {"validado": True, "ultimo_utc": "2026-12-01T18:00:01Z"},
        ):
            with self.subTest(snapshot=snapshot):
                self.assertEqual(dominance_gate(basket, {"series": {"global_atual": snapshot}}, STOP), (False, False))

    def test_current_basket_preserves_fallback_without_coinmarketcap(self):
        self.assertEqual(dominance_gate({"estado": "CALCULADO", "amostras": 90}, {"series": {}}, STOP), (True, False))
