import tempfile
import unittest
from pathlib import Path

from crypto_radar.analysis import Settings
from crypto_radar.beta import regression, stability
from crypto_radar.dominance import collect_dominance, dominance_regime, history_changes
from crypto_radar.formatting import price_formatter
from crypto_radar.history import compare_snapshots
from crypto_radar.market import DAY, Candle, timestamp, utc_text
from crypto_radar.rebounds import event_result
from crypto_radar.report import derivative_availability
from crypto_radar.swing import swing_ranking
from crypto_radar.trade_path import VIABLE_PATHS, entry_scenarios, target_path


AS_OF = timestamp("2026-11-30T23:32:29Z")


def pivot(value, period, kind="topo", age=8):
    start = utc_text(AS_OF - age * DAY)
    return {"preco": value, "periodo": period, "tipo": kind, "inicio_utc": start, "confirmado_em_utc": start,
            "pavio_superior_fracao": 0.3, "volume_relativo": 1.0}


def context(atr):
    return {"referencia": AS_OF, "cobertura": True, "atr4": atr, "estrutura_4h": "altista",
            "estrutura_diaria": "lateralizada", "rompimento_4h": None}


class Swing22Tests(unittest.TestCase):
    def test_fet_nearby_resistance_keeps_a_real_distant_target(self):
        prices = [pivot(0.1249, "4h"), pivot(0.125, "1h"), pivot(0.1316, "1d"), pivot(0.1544, "1d")]
        data = target_path(prices, 0.1236, context(0.001), Settings())
        objective = data["objetivo_configurado"]
        self.assertEqual(len(data["resistencias_agrupadas"]), 3)
        self.assertLess(data["primeira_resistencia"]["distancia_pct"], 2)
        self.assertEqual(objective["obstaculos_ate_objetivo"], 2)
        self.assertIn(objective["estado"], VIABLE_PATHS)
        self.assertEqual(objective["alvo_tecnico"]["preco"], 0.1544)

    def test_mathematical_target_never_creates_a_pivot(self):
        data = target_path([pivot(105, "4h"), pivot(108, "1d")], 100, context(2), Settings())
        self.assertAlmostEqual(data["objetivo_configurado"]["objetivo_matematico"], 110)
        self.assertIsNone(data["objetivo_configurado"]["alvo_tecnico"])
        self.assertEqual(data["objetivo_configurado"]["estado"], "POTENCIAL TÉCNICO INSUFICIENTE")

    def test_each_range_and_stop_has_its_own_risk_and_target(self):
        pivots = [pivot(99, "1h", "fundo"), pivot(95, "4h", "fundo"), pivot(89, "1d", "fundo"),
                  pivot(80, "1w", "fundo"), pivot(130, "1d")]
        zones = {"antecipada": {"de": 100, "ate": 102}, "confirmacao": {"de": 105, "ate": 107}, "reteste": None}
        result = entry_scenarios(zones, pivots, 110, {"1h": 1, "4h": 2, "1d": 3}, context(2), Settings())
        early = result["antecipada"]
        confirmed = result["confirmacao"]
        self.assertEqual(early["stop_operacional"]["preco"], 98)
        self.assertEqual(confirmed["stop_operacional"]["preco"], 93)
        self.assertEqual(confirmed["invalidacao_macro"]["preco"], 80)
        self.assertLess(early["pontos"]["inferior"]["risco_pct"], early["pontos"]["superior"]["risco_pct"])
        self.assertNotEqual(early["pontos"]["medio"]["alvos"][0]["matematico"], confirmed["pontos"]["medio"]["alvos"][0]["matematico"])
        self.assertGreater(early["pontos"]["medio"]["risco_pct"], early["pontos"]["medio"]["risco_sem_custos_pct"])
        self.assertIsNone(result["reteste"]["zona"])

    def test_markdown_keeps_native_and_close_price_granularity(self):
        fet = price_formatter([0.1233, 0.1243, 0.1232], "0.00010000")
        self.assertEqual([fet(value) for value in (0.1233, 0.1243, 0.1232)], ["0,1233", "0,1243", "0,1232"])
        pendle = price_formatter([1.194, 1.1942], "0.00100000")
        self.assertNotEqual(pendle(1.194), pendle(1.1942))
        self.assertEqual(price_formatter([59529.85], "0.01")(59529.85), "59.529,85")

    def test_beta_intercept_and_sign_reversal(self):
        btc = [i / 100 for i in range(-15, 16)]
        results = regression([0.01 + 1.8 * value for value in btc], btc, hac=True)
        self.assertAlmostEqual(results["beta"], 1.8)
        self.assertAlmostEqual(results["intercepto_pct"], 1.0)
        self.assertAlmostEqual(results["r2"], 1.0)
        self.assertAlmostEqual(results["beta_ic95_hac"][0], 1.8)
        windows = {name: {"beta_alta": beta, "observacoes_alta": n} for name, beta, n in
                   (("30d", -0.029, 14), ("90d", 0.937, 42), ("180d", 1.395, 88))}
        self.assertEqual(stability(windows, "alta")["estado"], "ALTAMENTE INSTÁVEL")
        windows["30d"]["observacoes_alta"] = 4
        self.assertEqual(stability(windows, "alta")["estado"], "AMOSTRA INSUFICIENTE")

    def test_dominance_store_keeps_missing_category_without_fabricating_history(self):
        def source(url, _, headers):
            if url.endswith("/categories"):
                return []
            return {"data": {"updated_at": AS_OF, "total_market_cap": {"usd": 1000.0},
                             "market_cap_percentage": {"btc": 52.0, "eth": 10.0, "usdt": 4.0}}}

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "dom.db"
            row = collect_dominance(path, AS_OF + 30, Settings(), request=source)
            self.assertEqual(row["dados"]["capitalizacao_sem_btc_eth_usd"], 380)
            self.assertIsNone(row["dados"]["stablecoins_pct"])
            again = collect_dominance(path, AS_OF + 60, Settings(), request=source)
        self.assertEqual(again["amostras"], 1)
        self.assertIsNone(again["mudancas"]["7d"]["variacao_pp"]["btc_pct"])
        self.assertEqual(dominance_regime(row, "QUEDA GENERALIZADA")["estado"], "INDETERMINADO")
        current = row["dados"]
        prior = {**current, "btc_pct": 50.0}
        self.assertEqual(history_changes([(AS_OF - DAY, prior)], AS_OF, current)["24h"]["variacao_pp"]["btc_pct"], 2)

    def test_derivatives_public_status_does_not_claim_numeric_data(self):
        d = {"estado": "CONFIRMADO", "modo": "somente_status", "validacao_por_mercado": {"PF_XBTUSD": {"funding": "CONFIRMADO"}}}
        result = derivative_availability(d)
        self.assertEqual(result["acesso_api"], "RESPONDEU")
        self.assertEqual(result["analise_numerica"], "INDISPONÍVEL")
        self.assertTrue(result["valores_recuperados"])

    def test_same_candle_revision_is_not_a_new_market_event(self):
        ref = utc_text(AS_OF)
        old = {"mercados": {"X": {"1h": {"fim_utc": ref, "rsi14": 55}}}, "eventos": {}, "estado_btc": "ESPERA"}
        new = {**old, "mercados": {"X": {"1h": {"fim_utc": ref, "rsi14": 56}}}}
        result = compare_snapshots(old, new, ref)
        self.assertEqual(result["novos_fechamentos_por_periodo"]["1h"], 0)
        self.assertEqual(len(result["revisoes_no_mesmo_fechamento"]), 1)

    def test_same_daily_candle_target_stop_is_treated_conservatively(self):
        start = 40 * DAY
        bars = {index * DAY: Candle(index * DAY, (index+1) * DAY, 100, 101, 99, 100, 10, True) for index in range(10, 40)}
        bars[start] = Candle(start, start + DAY, 100, 115, 96, 111, 10, True)
        result = event_result(start, bars, 1, Settings())
        threshold = result["alvos"]["10"]
        self.assertEqual(threshold["dias_ate_toque"], 1)
        self.assertEqual(threshold["evento_primeiro"], "STOP")
        self.assertTrue(threshold["fechou_acima"])

    def test_score_does_not_select_an_asset_outside_entry_criteria(self):
        settings = Settings()
        assets = {}
        for name, score in (("FET", 1.0), ("ETH", 0.9), ("BTC", 0.6), ("PENDLE", 0.4)):
            assets[name] = {"estado": "COMPRA CONFIRMADA EM AVALIAÇÃO" if name == "BTC" else "ESPERA — SETUP EM FORMAÇÃO",
                            "componentes": dict.fromkeys(settings.swing_pesos, score),
                            "medidas_ranking": dict.fromkeys(("potencial_tecnico", "entrada_ajustada_ao_risco", "forca_relativa"), 1),
                            "mapa_operacional": {"distancia_zona_atr_1h": 0}}
        ranks = swing_ranking(assets, settings.swing_pesos)
        self.assertEqual(ranks["primeiro_no_score"], "FET")
        self.assertEqual(ranks["melhor_candidato"], "BTC")
        self.assertEqual(ranks["configuracoes_sensibilidade"], 135)
