from hashlib import sha256
from math import isfinite
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from crypto_radar import incremental_delivery as delivery, report
from crypto_radar.informational_evidence import (
    FIELD, LEVEL_PERIODS, classify_levels, level_evidence, macro_trajectory, price_evidence, validated_bars,
)
from crypto_radar.market import BITSTAMP, MARKETS, Candle, period_boundary, utc_text
from crypto_radar.operational import intrabar
from crypto_radar.strategic_context import config_hash, native_source
from test_incremental_core import CUT, SETTINGS, SyntheticSpot
from test_incremental_delivery import NEW_CUT, make_full, read, world
from test_p04_incremental_delivery import P04Market, SCOPES, analytic_world, run_delivery
from test_private_artifacts import Fixture


class InformationalEvidenceTests(unittest.TestCase):
    def test_T1_preliminary_price_classifies_levels_with_explicit_window_and_truncation(self):
        cut = NEW_CUT
        start = period_boundary(cut, "5m")
        live = Candle(start, start + 300, 101, 102, 100, 101, 1, False)
        rows = {"5m": [live]}
        for period in ("1h", "4h"):
            rows[period] = [
                Candle(period_boundary(cut, period, i), period_boundary(cut, period, i + 1),
                       110, 111, 109, 110, 1, True)
                for i in range(-64, 0)
            ]
        instrument = {
            "fonte_ohlcv": native_source(BITSTAMP),
            "operacional": {"preco_recente": 101, "periodo_do_preco": "5m",
                            "observacao": utc_text(cut), "fechamento_1h": 110},
            "periodos": {
                "5m": {"intrabar": intrabar([live], [], "5m", cut, SETTINGS),
                       "em_formacao": report.candle_data(live)},
                "1h": {"ultimo_fechado": report.candle_data(rows["1h"][-1])},
            },
        }
        reference = {"periodos": {
            period: {"fechados_consecutivos": 64, "fim_fechado_utc": utc_text(period_boundary(CUT, period))}
            for period in ("1d", "1w")
        }}
        tops = [{"tipo": "topo", "preco": value, "periodo": "1h", "origem": "ATUAL",
                 "inicio_utc": utc_text(period_boundary(cut, "1h", -4)),
                 "confirmado_em_utc": utc_text(period_boundary(cut, "1h", -1))}
                for value in (102, 103, 104, 105, 106, 107, 108)]
        top_108 = tops[-1]
        self.assertEqual(classify_levels([top_108], 101)[1]["resistencias"], [top_108])
        self.assertEqual(classify_levels([top_108], 110)[1]["resistencias"], [])

        price = price_evidence(BITSTAMP, instrument, rows, cut)
        self.assertEqual((price["estado"], price["valor"], price["observado_em_utc"]),
                         ("PRELIMINAR_DISPONIVEL", 101, utc_text(cut)))
        levels = level_evidence(instrument, rows, cut, price, tops, reference, CUT, SETTINGS)
        self.assertEqual((levels["ancora_legada"]["preco"], levels["ancora_preliminar"]["preco"]), (110, 101))
        self.assertEqual(levels["estado"], "COMPLETO_NA_JANELA")
        self.assertEqual(tuple(levels["por_periodo"]), LEVEL_PERIODS)
        hourly = levels["por_periodo"]["1h"]
        self.assertEqual((hourly["origem"], hourly["fechados_consecutivos"]), ("ATUAL", 64))
        self.assertEqual(hourly["inicio_janela_pivos_utc"], utc_text(period_boundary(cut, "1h", -60)))
        self.assertEqual(levels["por_periodo"]["1w"]["corte_fonte_utc"], utc_text(CUT))
        self.assertEqual(levels["por_periodo"]["1w"]["origem"], "REFERENCIA_FULL")
        self.assertEqual([item["preco"] for item in levels["resistencias"]], [102, 103, 104, 105, 106])
        self.assertEqual(levels["contagens"]["resistencias"],
                         {"elegiveis": 7, "exibidos": 5, "omitidos": 2, "truncado": True})

        instrument["operacional"].update(preco_recente=None, periodo_do_preco=None)
        unavailable = price_evidence(BITSTAMP, instrument, rows, cut)
        levels = level_evidence(instrument, rows, cut, unavailable, tops, reference, CUT, SETTINGS)
        self.assertEqual((unavailable["estado"], unavailable["valor"]), ("INDISPONIVEL", None))
        self.assertEqual((levels["estado"], levels["ancora_preliminar"]), ("INDISPONIVEL", None))
        self.assertEqual(levels["contagens"]["universo"], 7)
        self.assertIsNone(levels["contagens"]["fora_da_classificacao"])
        for group in ("suportes", "resistencias", "coincidentes"):
            self.assertEqual(levels[group], [])
            self.assertTrue(all(value is None for value in levels["contagens"][group].values()))

    def test_T2_trajectory_distinguishes_close_partial_and_incomplete_coverage(self):
        start = period_boundary(CUT, "5m")
        origin = start + 150
        pivot = {"preco": 96, "inicio_utc": utc_text(start - 86400),
                 "confirmado_em_utc": utc_text(start - 3600)}
        reference = {"periodos": {"1d": {"ultimo_fundo_protegido": {"pivo": pivot, "perdido_em_utc": None},
                                         "fim_fechado_utc": utc_text(period_boundary(CUT, "1d")),
                                         "estado_fundo_protegido": "PRESERVADO_NO_CORTE"}}}

        def bar(offset, low, close=101, closed=True):
            return Candle(start + offset, start + offset + 300, 101, 103, low, close, 1, closed)

        safe = bar(300, 96)
        cases = (
            ("crossing_close_below", 600, [bar(0, 90, 92), safe],
             "VARREDURA_NO_INTERVALO", "COMPLETA", "FECHAMENTO_ABAIXO", 92, True),
            ("crossing_low_only", 600, [bar(0, 90), safe],
             "INDETERMINADO_CANDLE_CRUZA_T0", "COMPLETA", "MINIMA_CANDLE_CRUZA_T0", 101, True),
            ("crossing_partial_below", 240, [bar(0, 90, 92, False)],
             "VARREDURA_NO_INTERVALO", "COMPLETA", "PRELIMINAR_ABAIXO", 92, False),
            ("gap_no_proof", 900, [bar(0, 90), bar(600, 98)],
             "DADOS_INSUFICIENTES", "PARCIAL", None, None, None),
            ("no_sweep", 600, [bar(0, 96), safe],
             "SEM_VARREDURA_PROVADA", "COMPLETA", "MINIMA_COBERTA", 101, True),
            ("gap_with_inner_proof", 900, [bar(0, 98), bar(300, 90)],
             "VARREDURA_NO_INTERVALO", "PARCIAL", "MINIMA_NO_INTERVALO", 101, True),
        )
        for name, offset, bars, state, coverage, kind, close, closed in cases:
            with self.subTest(name=name):
                cut = start + offset
                valid = validated_bars(bars, None, "5m", cut)
                self.assertEqual(valid, bars)
                trajectory = macro_trajectory(reference, valid, origin, cut)
                self.assertEqual(trajectory["cobertura"]["estado"], coverage)
                interval = trajectory["por_periodo"]["1d"]
                self.assertEqual(interval["estado_trajetoria"], state)
                self.assertEqual(interval["pivo_protegido"]["preco"], 96)
                evidence = interval["evidencia"]
                if kind is None:
                    self.assertIsNone(evidence)
                else:
                    self.assertEqual((evidence["tipo"], evidence["fechamento"], evidence["fechado"]),
                                     (kind, close, closed))
                    if not closed:
                        self.assertEqual(evidence["fim_observado_utc"], utc_text(cut))

    def test_T3_full_pulse_delivery_and_scope_guards(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            full, pulse = root / "full", root / "pulse"
            full_source, pulse_source = P04Market(), P04Market()
            with analytic_world(CUT) as (calls, _):
                self.assertEqual(run_delivery(full, CUT, "FULL", full_source, calls, scopes=SCOPES)[1], 0)
                calls["portfolio"].assert_called_once_with(CUT)
            original = Fixture({name: (full / name).read_bytes()
                                for name in (*delivery.FULL_FILES, delivery.CONTEXT, delivery.MANIFEST)})
            verified = original.read()
            self.assertEqual(verified.reason, "REFERENCIA_VERIFICADA")
            with analytic_world(NEW_CUT) as (calls, _):
                self.assertEqual(run_delivery(pulse, NEW_CUT, "PULSE", pulse_source, calls, scopes=SCOPES,
                                              evidence=verified.receipt)[1], 0)
                calls["portfolio"].assert_called_once_with(NEW_CUT)
            self.assertEqual((len(full_source.calls), len(pulse_source.calls)), (45, 30))
            self.assertTrue((full / "historico.sqlite3").exists())
            self.assertEqual({p.name for p in pulse.iterdir()}, {*delivery.PULSE_FILES, delivery.MANIFEST})

            full_doc, pulse_doc = read(full, "radar.json"), read(pulse, "pulso_privado.json")
            full_manifest, pulse_manifest = read(full), read(pulse)
            context = read(full, delivery.CONTEXT)
            pointer = pulse_doc["contexto_estrategico_ref"]
            self.assertEqual(pointer["origem"], context["origem"])
            self.assertEqual(pointer["artefato_origem"]["sha256"], sha256(original.raw).hexdigest())
            self.assertEqual(context["origem"]["radar_sha256"], sha256((full / "radar.json").read_bytes()).hexdigest())
            self.assertEqual(pointer["sha256"], sha256((full / delivery.CONTEXT).read_bytes()).hexdigest())
            self.assertEqual((full_manifest["modo"], pulse_manifest["modo"], pulse_manifest["motivo_modo"]),
                             ("FULL", "PULSE", "CONTEXTO_VALIDO"))
            for directory, manifest in ((full, full_manifest), (pulse, pulse_manifest)):
                for name, measurement in manifest["arquivos"].items():
                    data = (directory / name).read_bytes()
                    self.assertEqual(measurement, {"sha256": sha256(data).hexdigest(), "bytes": len(data)})
            self.assertEqual(full_doc["analitica_p04_entrega"]["escopos"], list(SCOPES))
            self.assertEqual(pulse_doc["analitica_p04_entrega"]["escopos"], list(SCOPES))
            self.assertEqual(pulse_doc["tecnico"]["configuracao_sha256"], config_hash(SETTINGS))
            self.assertEqual((pulse_doc["solicitar_full"], pulse_doc["motivos_full"]), (False, []))
            self.assertEqual(set(full_doc["mercados"]), set(MARKETS))
            self.assertEqual(set(pulse_doc["tecnico"]["mercados"]), set(MARKETS))
            for market in MARKETS:
                with self.subTest(market=market):
                    a = full_doc["mercados"][market][FIELD]
                    b = pulse_doc["tecnico"]["mercados"][market][FIELD]
                    self.assertEqual(a["trajetoria_macro"]["estado"], "NAO_APLICAVEL_SEM_ORIGEM")
                    path = b["trajetoria_macro"]
                    self.assertEqual((path["origem_utc"], path["corte_utc"]), (utc_text(CUT), utc_text(NEW_CUT)))
                    self.assertEqual(b["niveis"]["por_periodo"]["1d"]["origem"], "REFERENCIA_FULL")
                    self.assertEqual(b["fonte_ohlcv"], native_source(market))
                    self.assertEqual(b["preco"]["estado"], "PRELIMINAR_DISPONIVEL")
                    self.assertEqual(b["preco"]["observado_em_utc"], utc_text(NEW_CUT))
                    witness = path["cobertura"]["minima_observada"]
                    self.assertTrue(isfinite(witness["fechamento"]))
                    self.assertGreaterEqual(witness["fechamento"], witness["minima"])

            disabled = root / "disabled"
            with world(CUT) as calls:
                self.assertEqual(make_full(disabled, SyntheticSpot(), calls, enabled=False)[1], 0)
                calls["portfolio"].assert_called_once_with(CUT)
            public = report.build_report(SyntheticSpot(), CUT, SETTINGS, public=True)
            for result in (read(disabled, "radar.json"), public):
                self.assertTrue(all(FIELD not in market for market in result["mercados"].values()))


if __name__ == "__main__":
    unittest.main()
