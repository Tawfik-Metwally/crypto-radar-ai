"""Focal private FULL projection; existing sources, no added acquisition."""
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from copy import deepcopy
from datetime import datetime, timezone, timedelta
from inspect import signature

from crypto_radar import incremental_delivery as delivery
from crypto_radar.f5_integration import collect_f5_local
from crypto_radar.market import utc_text
from crypto_radar.slow_observed import project
from test_incremental_core import CUT, SETTINGS, SyntheticSpot
from test_incremental_delivery import NEW_CUT, NEW_REVISIONS, REVISIONS, read, receipt, sqlite_projection, world


def context(cut):
    d = datetime.fromtimestamp(cut, timezone.utc).date()
    days = [(d - timedelta(days=i)).isoformat() for i in range(5, 0, -1)]
    return {"estado": "DISPONÍVEL", "referencia_utc": utc_text(cut),
            "etfs_btc": {"estado": "DISPONÍVEL", "fonte": "The Commoner Bitcoin ETF Tracker by TFTC",
                         "licenca": "https://creativecommons.org/licenses/by/4.0/",
                         "link_fonte": "https://www.tftc.io/bitcoin-etf-flows", "publicado_utc": utc_text(cut),
                         "sessoes": [{"sessao": day, "fluxo_liquido_usd": n} for day, n in zip(days, [1, -2, 0, 4, 5])]},
            "macro_us": {"estado": "DISPONÍVEL", "fonte": "Federal Reserve Board H.15",
                         "observacoes": [{"dia": days[-2], "tesouro_2a_pct": 4, "tesouro_10a_pct": 4.1},
                                         {"dia": days[-1], "tesouro_2a_pct": 4, "tesouro_10a_pct": 4.2}]},
            "onchain": {"estado": "DISPONÍVEL", "fonte": "Coin Metrics Community API",
                        "licenca": "https://creativecommons.org/licenses/by-nc/4.0/",
                        "link_fonte": "https://community-api.coinmetrics.io/v4/timeseries/asset-metrics",
                        "observacoes": [{"ativo": asset, "dia_utc": days[-1] + "T00:00:00Z",
                                         "transacoes": 8, "oferta_circulante_base": 9} for asset in ("BTC", "ETH")]},
            "noticias": {"estado": "SINTÉTICO", "macro": {"estado": "SINTÉTICO"}}}


class SlowDelivery(TestCase):
    def test_observed_projection_independent_fields_and_na(self):
        data = context(CUT)
        before = deepcopy(data)
        result = project(data, report_cut_utc=utc_text(CUT), observed_by_utc=utc_text(CUT+1))
        self.assertEqual(data, before)
        mods = result["modulos"]
        self.assertFalse(result["pit_historico"])
        self.assertIsNone(result["known_at_individual"])
        self.assertEqual(mods["etfs_btc"]["dados"]["soma_5_sessoes_recebidas_usd"], "8")
        self.assertIsNone(mods["etfs_btc"]["flow_aum_pct"])
        self.assertEqual(mods["macro_us"]["dados"]["variacao_10a_bps"], "10.0")
        data["etfs_btc"]["sessoes"].append(data["etfs_btc"]["sessoes"][0])
        data["macro_us"]["observacoes"][-1]["tesouro_2a_pct"] = "invalid"
        data["onchain"]["observacoes"][0]["transacoes"] = -1
        mods = project(data, report_cut_utc=utc_text(CUT), observed_by_utc=utc_text(CUT+1))["modulos"]
        self.assertIsNone(mods["etfs_btc"]["dados"])
        self.assertIsNone(mods["macro_us"]["dados"]["inclinacao_pp"])
        self.assertEqual(mods["macro_us"]["dados"]["variacao_10a_bps"], "10.0")
        self.assertIsNone(mods["onchain"]["dados"]["BTC"]["transacoes"])
        self.assertEqual(mods["onchain"]["dados"]["BTC"]["oferta_circulante_base"]["valor"], "9")
        self.assertIsNone(mods["valoracao_onchain"]["dados"])

    def test_full_seal_unchanged_baseline_and_pulse(self):
        self.assertEqual(signature(collect_f5_local), signature(delivery.collect_incremental_report))
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            outcomes = []
            for name, enabled in (("ordinary", False), ("enriched", True), ("fallback", True)):
                with world(overrides={"collect_context": context(CUT)}) as calls:
                    with patch("crypto_radar.slow_observed.project", side_effect=ValueError("test")) if name == "fallback" else __import__("contextlib").nullcontext():
                        outcomes.append(delivery.collect_incremental_report(root/name, CUT, SETTINGS, SyntheticSpot(),
                            portfolio=calls["portfolio"], revisions=REVISIONS, enabled=True, run_id=42, slow_context=enabled))
                    calls["collect_context"].assert_called_once()
                    calls["portfolio"].assert_called_once()
            self.assertEqual(outcomes[0], outcomes[1])
            self.assertEqual(outcomes[0], outcomes[2])
            ordinary = read(root/"ordinary", "radar.json")
            enriched = read(root/"enriched", "radar.json")
            self.assertEqual(enriched.pop("slow_context_v1")["modulos"]["etfs_btc"]["dados"]["ultimo_fluxo_usd"], "5")
            self.assertEqual(enriched, ordinary)
            fallback = read(root/"fallback", "radar.json")
            self.assertEqual(fallback.pop("slow_context_v1")["estado"], "NA_L5_RESULTADO")
            self.assertEqual(fallback, ordinary)
            self.assertEqual(sqlite_projection(root/"ordinary"/"historico.sqlite3"),
                             sqlite_projection(root/"enriched"/"historico.sqlite3"))
            manifest = read(root/"enriched")
            for name in ("radar.json", "radar.md"):
                raw = (root/"enriched"/name).read_bytes()
                self.assertEqual(manifest["arquivos"][name], {"bytes": len(raw), "sha256": sha256(raw).hexdigest()})
            self.assertIn("Contexto lento", (root/"enriched"/"radar.md").read_text(encoding="utf-8"))
            with world(NEW_CUT) as calls:
                with patch("crypto_radar.slow_observed.project") as hook:
                    result = delivery.collect_incremental_report(root/"pulse", NEW_CUT, SETTINGS, SyntheticSpot(),
                        portfolio=calls["portfolio"], revisions=NEW_REVISIONS, enabled=True, mode="PULSE",
                        run_id=43, verified_full=receipt(root/"enriched"), slow_context=True)
                    hook.assert_not_called()
            self.assertEqual(result[1], 0)
            self.assertNotIn("slow_context_v1", read(root/"pulse", "pulso_privado.json"))
