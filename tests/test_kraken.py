import unittest
from unittest.mock import patch

from crypto_radar.kraken import (FUNDING, SYMBOLS, TICKERS, chart_values, collect_kraken, cvd_window,
                                  historical_funding, open_interest_variations)
from crypto_radar.market import MarketError, utc_text
from crypto_radar.report import derivatives_status


REFERENCE = 1796076000


class KrakenTests(unittest.TestCase):
    def test_cvd_uses_closed_aggressor_buckets_and_a_gap_is_not_zero(self):
        start = REFERENCE - 900
        payload = {"result": {"timestamp": [1000 * t for t in range(start, REFERENCE + 300, 300)],
                              "data": {"buy_volume": ["4", "0", "6", "100"],
                                       "sell_volume": ["2", "0", "1", "0"], "cvd": [100, 100, 105, 205]}}}
        series = chart_values(payload, 300, start, REFERENCE, "cvd")
        result = cvd_window(series, start, REFERENCE, 300, "CONFIRMADO")
        self.assertEqual((result["estado"], result["observados"], result["cvd_base"]), ("CONFIRMADO", 3, 7))
        self.assertIsNone(result["cvd_cotacao"])
        self.assertNotIn(REFERENCE, series)
        payload["result"]["data"]["buy_volume"][1] = None
        partial = chart_values(payload, 300, start, REFERENCE, "cvd")
        self.assertEqual(cvd_window(partial, start, REFERENCE, 300, "CONFIRMADO")["estado"], "DADOS INSUFICIENTES")

    def test_open_interest_uses_the_close_of_each_bucket(self):
        series = {REFERENCE - 5 * 900: 100.0, REFERENCE - 900: 125.0, REFERENCE: 200.0}
        rows = open_interest_variations(series, REFERENCE, "CONFIRMADO")
        self.assertEqual(rows["1h"]["base_pct"], 25)
        self.assertEqual(rows["15m"]["estado"], "DADOS INSUFICIENTES")
        self.assertEqual(open_interest_variations(series, REFERENCE + 1800, "CONFIRMADO")["1h"]["estado"], "DADOS ATRASADOS")

    def test_historical_funding_uses_relative_settled_rate_and_cutoff(self):
        payload = {"result": "success", "rates": [
            {"timestamp": utc_text(REFERENCE - 3600), "fundingRate": 2, "relativeFundingRate": 0.00002},
            {"timestamp": utc_text(REFERENCE + 3600), "fundingRate": 3, "relativeFundingRate": 0.00003}]}
        self.assertEqual(historical_funding(payload, REFERENCE), [((REFERENCE - 3600) * 1000, 0.00002)])

    @patch("crypto_radar.kraken.time", return_value=REFERENCE)
    def test_collects_each_native_contract_and_masks_values_in_public_summary(self, _time):
        def request(url, query):
            if url == TICKERS:
                return {"serverTime": utc_text(REFERENCE), "result": "success", "tickers": [
                    {"symbol": symbol, "tag": "perpetual", "markPrice": 10, "openInterest": 50,
                     "relativeFundingRate": 0.0001, "relativeFundingRatePrediction": 0.0002}
                    for symbol in SYMBOLS.values()]}
            if url == FUNDING:
                if query["symbol"] == "PF_FETUSD":
                    raise MarketError("Fonte de funding fora do ar")
                return {"result": "success", "rates": [
                    {"timestamp": utc_text(REFERENCE - 3600 * i), "relativeFundingRate": 0.0001} for i in (2, 1, 0)]}
            times = list(range(query["since"], query["to"], query["interval"]))
            if url.endswith("cvd"):
                data = {"buy_volume": [2] * len(times), "sell_volume": [1] * len(times)}
            elif url.endswith("open-interest"):
                data = [[10, 11, 9, 10]] * len(times)
            else:
                data = [1] * len(times)
            return {"result": {"timestamp": times, "data": data}}

        report = collect_kraken(REFERENCE, request=request)
        self.assertEqual(report["estado"], "INCONCLUSIVO")
        btc = report["mercados"]["PF_XBTUSD"]
        self.assertEqual(btc["funding"]["previsto"]["taxa"], 0.0002)
        self.assertEqual(btc["fluxo_cvd"]["janelas"]["1h"]["cvd_base"], 12)
        self.assertEqual(btc["liquidacoes"]["janelas"]["1h"]["volume_base"], 12)
        self.assertEqual(report["mercados"]["PF_FETUSD"]["funding"]["estado"], "FONTE INDISPONÍVEL")
        summary = derivatives_status(report)
        self.assertNotIn("mercados", summary)
        self.assertEqual(summary["validacao_por_mercado"]["PF_XBTUSD"],
                         {"funding": "CONFIRMADO", "open_interest": "CONFIRMADO",
                          "fluxo_cvd": "CONFIRMADO", "liquidacoes": "CONFIRMADO"})
