import contextlib
import io
import json
import tempfile
import unittest
from argparse import Namespace
from pathlib import Path

from crypto_radar.__main__ import comparison
from crypto_radar.analysis import Settings
from crypto_radar.market import BENCHMARK, BITSTAMP, MONTH, PERIODS, Candle, MarketError, floor_period, period_boundary
from crypto_radar.report import build_report, save_report

NOW = 1704067200 + 300


class FakeMarket:
    def candles(self, market, period, history, as_of, include_open=True):
        if market == "BINANCE:FETUSDT":
            raise MarketError("Fonte de teste indisponível")
        if market == BITSTAMP and period == "2h" and include_open:
            return []
        if period == MONTH:
            return [Candle(period_boundary(as_of, MONTH, offset), period_boundary(as_of, MONTH, offset + 1),
                           60000, 61000, 59000, 60000, 2, offset < 0)
                    for offset in range(-min(history, 130), int(include_open))]
        seconds = PERIODS[period]
        current = floor_period(as_of, seconds)
        if market == BENCHMARK and period == "4h":
            current -= seconds
        closed = [Candle(start, start + seconds, 60000, 61000, 59000, 60000, 2, True)
                  for start in range(current - history * seconds, current, seconds)]
        if include_open:
            closed.append(Candle(current, current + seconds, 60000, 90000, 60000, 90000, 500, False))
        return closed


class ReportTests(unittest.TestCase):
    def test_report_preserves_failure_staleness_and_open_bar(self):
        with self.assertLogs("crypto_radar.report", level="WARNING"):
            report = build_report(FakeMarket(), NOW, Settings(), include_history=True)
        self.assertEqual(report["cobertura"], {"atualizados": 34, "esperados": 45})
        self.assertEqual(report["cobertura_modulos"]["tecnico_mensal"], {"atualizados": 4, "esperados": 5})
        self.assertEqual(report["cobertura_modulos"]["tecnico_principal"], {"atualizados": 18, "esperados": 25})
        self.assertEqual(report["cobertura_modulos"]["tecnico_intradiario"], {"atualizados": 12, "esperados": 15})
        self.assertEqual(report["radar_btc"]["estado"], "ESPERA")
        self.assertEqual(report["radar_btc"]["periodo_base"], "1h")
        self.assertEqual(report["radar_btc"]["periodo_confirmacao"], "4h")
        self.assertEqual(report["radar_btc"]["motivo"], "Aguardando fechamento que satisfaça os critérios do radar.")
        markets = report["mercados"]
        self.assertIn("Fonte de teste", markets["BINANCE:FETUSDT"]["periodos"]["1h"]["ausencias"]["dados"])
        self.assertEqual(markets[BENCHMARK]["periodos"]["4h"]["situacao"], "atrasado")
        self.assertIsNone(markets["BINANCE:ETHUSDT"]["periodos"]["4h"]["forca_vs_btc"])
        self.assertEqual(markets["BINANCE:ETHUSDT"]["periodos"]["1h"]["forca_vs_btc"]["variacao_pct"], 0)
        row = markets[BITSTAMP]["periodos"]["1h"]
        self.assertEqual(row["ultimo_fechado"]["fechamento"], 60000)
        self.assertEqual(row["em_formacao"]["fechamento"], 90000)
        self.assertEqual(row["volume_relativo"], 1)
        self.assertEqual(row["historico_solicitado"], 250)
        self.assertEqual(row["fechados_recebidos"], 250)
        self.assertEqual(row["divergencias"]["rsi14"]["estado"], "DADOS INSUFICIENTES")
        self.assertTrue(any(item["estado"] == "NÃO ATINGIDO" for item in report["checklist"]))
        self.assertEqual(len(row["ohlcv"]), 251)
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            save_report(report, directory)
            self.assertEqual(json.loads((directory / "radar.json").read_text(encoding="utf-8")), report)
            self.assertIn("Fonte de teste indisponível", (directory / "radar.md").read_text(encoding="utf-8"))

    def test_comparison_checks_price_and_rsi_separately(self):
        args = Namespace(mercado=BITSTAMP, periodo="1h", inicio_utc=floor_period(NOW, 3600) - 3600,
                         fechamento_tv=60000, rsi_tv=100, tolerancia_rsi=0.02, tolerancia_preco=0.005)
        for price, rsi, code, result in ((60000, 100, 0, "compatível"), (60000, 97, 1, "divergência de RSI"),
                                         (60001, 100, 1, "divergência de fechamento")):
            args.fechamento_tv, args.rsi_tv = price, rsi
            with contextlib.redirect_stdout(io.StringIO()) as output:
                self.assertEqual(comparison(args, FakeMarket(), Settings(), NOW), code)
            self.assertEqual(json.loads(output.getvalue())["resultado"], result)
        args.inicio_utc += 3600
        with self.assertRaisesRegex(ValueError, "já fechado"):
            comparison(args, FakeMarket(), Settings(), NOW)
