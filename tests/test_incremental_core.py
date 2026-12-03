from collections import Counter
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
import json
from math import sin
from statistics import median
from time import perf_counter, process_time
import unittest

from crypto_radar.analysis import Settings, closed_tail
from crypto_radar.incremental_pulse import PULSE_PERIODS, build_private_pulse
from crypto_radar.indicators import atr_wilder
from crypto_radar.market import BENCHMARK, BITSTAMP, MARKETS, Candle, MarketError, period_boundary, timestamp, utc_text
from crypto_radar.parity import ObservedSpot
from crypto_radar.report import build_pulse, build_report
from crypto_radar.report_export import markdown
from crypto_radar.strategic_context import MACRO_PERIODS, MAX_CONTEXT_BYTES, ContextRejected, build_context, canonical_bytes, validate_context
from crypto_radar.structure import price_pivots, swing_structure

ENGINE = "a" * 40
WORKFLOW = "b" * 40
CUT = timestamp("2030-12-31T18:02:30Z")
SETTINGS = Settings()
ETH = "BINANCE:ETHUSDT"


class SyntheticSpot:
    def __init__(self, changes=None):
        self.calls = []
        self.ticks = 0
        self.changes = changes or {}

    def price_ticks(self):
        self.ticks += 1
        return {market: (0.01, "sintético") for market in MARKETS}

    def candles(self, market, period, history, as_of, include_open=True):
        self.calls.append((market, period, history, as_of))
        count = min(history, 12) if (market, period) == (ETH, "1M") else history
        scale = 1 + tuple(MARKETS).index(market) / 10
        bars = []
        for i in range(-count, int(include_open)):
            price = scale * (190 + i * 0.24 + 7 * sin(i / 2.4))
            volume = 50 + i % 13
            bars.append(Candle(period_boundary(as_of, period, i), period_boundary(as_of, period, i + 1),
                               price - 0.1, price + 1, price - 1, price, volume, i < 0,
                               volume * price, volume * 0.6, volume * price * 0.6))
        change = self.changes.get((market, period))
        return change(bars) if change is not None else bars


def full_fixture(cut=CUT, settings=SETTINGS, source=None):
    source = SyntheticSpot() if source is None else source
    observed = ObservedSpot(source)
    report = build_report(observed, cut, settings, public=True)
    report["revisoes"] = {"motor": ENGINE, "workflow": WORKFLOW}
    raw = json.dumps(report, ensure_ascii=False, allow_nan=False).encode("utf-8")
    return source, observed, report, raw


def context_from(raw, observed, settings=SETTINGS):
    return build_context(raw, observed, settings, run_id=42, engine_sha=ENGINE, workflow_sha=WORKFLOW)


def proof(context, raw=None):
    raw = canonical_bytes(context) if raw is None else raw
    return {"expected_sha256": sha256(raw).hexdigest(), "expected_origin": deepcopy(context["origem"]),
            "engine_sha": ENGINE}, raw


def legacy_fingerprints():
    source, _, report, raw = full_fixture()
    public_source = SyntheticSpot()
    public = build_pulse(public_source, CUT, SETTINGS)
    return {name: sha256(data).hexdigest() for name, data in {
        "full_json": raw, "full_md": markdown(report).encode(),
        "public_json": (json.dumps(public, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n").encode(),
        "full_calls": canonical_bytes([list(call) for call in sorted(source.calls)]),
        "public_calls": canonical_bytes([list(call) for call in sorted(public_source.calls)]),
    }.items()}


def measurements():
    rows = []
    for _ in range(5):
        wall, cpu = perf_counter(), process_time()
        source, observed, _, report_raw = full_fixture()
        context = context_from(report_raw, observed.observed)
        kwargs, context_raw = proof(context)
        full = [perf_counter() - wall, process_time() - cpu]
        pulse_source = SyntheticSpot()
        wall, cpu = perf_counter(), process_time()
        pulse = build_private_pulse(pulse_source, CUT, SETTINGS, context_raw=context_raw, **kwargs)
        pulsed = [perf_counter() - wall, process_time() - cpu]
        rows.append({"full_ms": [round(s * 1000, 3) for s in full], "pulse_ms": [round(s * 1000, 3) for s in pulsed],
                     "full_calls": dict(Counter(call[1] for call in source.calls)),
                     "pulse_calls": dict(Counter(call[1] for call in pulse_source.calls)),
                     "ticks": [source.ticks, pulse_source.ticks],
                     "bytes": [len(report_raw), len(context_raw), len(canonical_bytes(pulse)),
                               len(json.dumps(pulse, ensure_ascii=False, allow_nan=False).encode("utf-8"))]})
    return {"pares": rows, "medianas_ms": {key: [median(row[key][i] for row in rows) for i in range(2)]
                                         for key in ("full_ms", "pulse_ms")}}


class IncrementalCoreTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source, cls.observed, cls.report, cls.raw = full_fixture()
        cls.context = context_from(cls.raw, cls.observed.observed)

    def validate(self, value=None, *, raw=None, as_of=CUT, settings=SETTINGS, **override):
        kwargs, data = proof(self.context if value is None else value, raw)
        return validate_context(data, as_of=as_of, settings=settings, **{**kwargs, **override})

    def pulse(self, source, context=None, *, as_of=CUT, settings=SETTINGS, **override):
        kwargs, raw = proof(self.context if context is None else context)
        return build_private_pulse(source, as_of, settings, context_raw=raw, **{**kwargs, **override})

    def test_closed_context_matches_detail_without_extra_fetch_or_alias(self):
        self.assertEqual(len(self.source.calls), 45)
        self.assertEqual(self.context["origem"]["radar_sha256"], sha256(self.raw).hexdigest())
        restored = self.validate(as_of=CUT + 120)
        for market, instrument in restored["mercados"].items():
            self.assertEqual(set(instrument["periodos"]), set(MACRO_PERIODS))
            for period, row in instrument["periodos"].items():
                tail = closed_tail(self.observed.observed[market, period])
                detail = swing_structure(tail, list(price_pivots(tail, SETTINGS.lados_pivo)), atr_wilder(tail),
                                         market, period, detailed=True)
                self.assertEqual(row["ultimo_fundo_protegido"], detail["ultimo_fundo_protegido"])
                self.assertEqual(row["ultimo_pavio"], next(iter(detail["rompimentos_por_pavio"][-1:]), None))
                self.assertEqual(row["ultimo_rompimento"], next(iter(detail["eventos"][-1:]), None))
                self.assertEqual(row["sequencia"], detail["sequencia"])
        young = restored["mercados"][ETH]["periodos"]["1M"]
        self.assertEqual(young["fechados_consecutivos"], 12)
        self.assertIsNone(young["rsi14"])
        daily = restored["mercados"][BITSTAMP]["periodos"]["1d"]
        self.assertEqual(daily["sequencia"], {"topo": "HH", "fundo": "HL"})
        self.assertEqual(daily["ultimo_rompimento"]["tipo"], "BOS")
        self.assertIsNotNone(daily["ultimo_pavio"])
        restored["mercados"].clear()
        self.assertEqual(len(self.context["mercados"]), 5)
        self.assertEqual(len(self.validate()["mercados"]), 5)
        self.assertNotIn(b'"ohlcv":', canonical_bytes(self.context))
        self.assertNotIn(b'"intrabar":', canonical_bytes(self.context))
        self.assertNotIn(b'"carteira":', canonical_bytes(self.context))
        self.assertLessEqual(len(canonical_bytes(self.context)), MAX_CONTEXT_BYTES)

    def test_observed_mismatch_and_candle_rejections(self):
        key = BITSTAMP, "1d"
        bars = self.observed.observed[key]
        for broken, code in (
            (bars[:-2], "COBERTURA_INSUFICIENTE"),
            (bars[:-3] + bars[-2:], "COBERTURA_INSUFICIENTE"),
            (bars[:-1] + [bars[-2]], "CONTEXTO_INVALIDO"),
            (bars[:-1] + [replace(bars[-1], closed=True)], "CONTEXTO_INVALIDO"),
            (bars[:-1] + [replace(bars[-1], start=bars[-1].start + 1)], "CONTEXTO_INVALIDO"),
        ):
            with self.subTest(code=code), self.assertRaisesRegex(ContextRejected, code):
                context_from(self.raw, {**self.observed.observed, key: broken})
        altered = deepcopy(self.report)
        altered["mercados"][BITSTAMP]["periodos"]["1d"]["estrutura"]["estrutura_pivos"]["tendencia"] = "inválida"
        with self.assertRaisesRegex(ContextRejected, "CONTEXTO_INVALIDO"):
            context_from(canonical_bytes(altered), self.observed.observed)

    def test_gap_before_tail_and_settings_history_are_preserved(self):
        key = BITSTAMP, "1d"
        settings = replace(SETTINGS, historico=200)
        source = SyntheticSpot({key: lambda bars: bars[:-151] + bars[-150:]})
        _, seen, _, raw = full_fixture(settings=settings, source=source)
        context = context_from(raw, seen.observed, settings)
        self.assertEqual(context["mercados"][key[0]]["periodos"][key[1]]["fechados_consecutivos"], 149)
        source = SyntheticSpot()
        self.pulse(source, context, settings=settings)
        self.assertEqual(len(source.calls), 30)
        self.assertEqual({call[2] for call in source.calls}, {200})

    def test_validation_hash_schema_origin_settings_and_cut(self):
        kwargs, raw = proof(self.context)
        with self.assertRaisesRegex(ContextRejected, "HASH_DIVERGENTE"):
            self.validate(expected_sha256="0" * 64)
        for mutation in (b"\xff", b'{"a":1,"a":2}', b'{"a":NaN}', b'{"a":Infinity}', b'{"a":1e400}',
                         raw + b"\n", b" " * (MAX_CONTEXT_BYTES + 1)):
            with self.subTest(length=len(mutation)), self.assertRaisesRegex(ContextRejected, "CONTEXTO_INVALIDO"):
                self.validate(raw=mutation)
        for override in ({"expected_origin": {**kwargs["expected_origin"], "run_id": 43}},
                         {"expected_origin": {**kwargs["expected_origin"], "workflow_sha": "c" * 40}},
                         {"engine_sha": "d" * 40}):
            with self.assertRaisesRegex(ContextRejected, "PROVENIENCIA_DIVERGENTE"):
                self.validate(**override)
        with self.assertRaisesRegex(ContextRejected, "CONFIGURACAO_DIVERGENTE"):
            self.validate(settings=replace(SETTINGS, historico=251))
        with self.assertRaisesRegex(ContextRejected, "CONTEXTO_INVALIDO"):
            self.validate(as_of=CUT - 1)
        boundary = period_boundary(CUT, "1d", 1)
        self.validate(as_of=boundary - 1)
        for end in (boundary, period_boundary(CUT, "1w", 1), period_boundary(CUT, "1M", 1)):
            with self.assertRaisesRegex(ContextRejected, "NOVO_FECHAMENTO"):
                self.validate(as_of=end)

    def test_nested_schema_and_dates_reject_mutations(self):
        for key, value in (("extra", 1), ("fechamento", True), ("atr14", False),
                           ("suporte", {"tipo": "fundo", "preco": 120, "inicio_utc": "2031-01-02T00:00:00Z",
                                        "confirmado_em_utc": "2031-01-03T00:00:00Z"})):
            altered = deepcopy(self.context)
            altered["mercados"][BITSTAMP]["periodos"]["1d"][key] = value
            with self.subTest(key=key), self.assertRaisesRegex(ContextRejected, "CONTEXTO_INVALIDO"):
                self.validate(altered)
        for key, field in (("ultimo_rompimento", "confirmado_em_utc"), ("ultimo_fundo_protegido", "protegido_em_utc"),
                           ("ultimo_pavio", "observado_no_fechamento_utc")):
            altered = deepcopy(self.context)
            values = [i["periodos"]["1d"] for i in altered["mercados"].values() if i["periodos"]["1d"][key] is not None]
            self.assertTrue(values, key)
            values[0][key][field] = "2031-01-03T00:00:00Z"
            with self.subTest(key=key), self.assertRaisesRegex(ContextRejected, "CONTEXTO_INVALIDO"):
                self.validate(altered)
        with self.assertRaisesRegex(ContextRejected, "CONTEXTO_INVALIDO"):
            self.validate({**self.context, "versao": True})

    def test_all_pivot_paths_reject_confirmation_before_right_wings(self):
        settings = replace(SETTINGS, lados_pivo=3)
        _, observed, _, raw = full_fixture(settings=settings)
        monthly = context_from(raw, observed.observed, settings)
        paths = {
            "suporte": ("suporte",), "resistencia": ("resistencia",),
            "rompimento": ("ultimo_rompimento", "pivo"),
            "pavio": ("ultimo_pavio", "pivo"),
            "protecao": ("ultimo_fundo_protegido", "pivo"),
        }
        for name, path in (*paths.items(), ("nivel", ()), ("mensal", ("suporte",))):
            with self.subTest(path=name):
                period = "1M" if name == "mensal" else "1d"
                context = monthly if name == "mensal" else self.context
                config = settings if name == "mensal" else SETTINGS
                altered = deepcopy(context)
                instrument = altered["mercados"][BITSTAMP]
                row = instrument["periodos"][period]
                pivot = row
                for segment in path:
                    pivot = pivot[segment]
                if name == "nivel":
                    pivot = next(level for level in instrument["niveis_1d_1w"] if level["periodo"] == period)
                start = timestamp(pivot["inicio_utc"])
                self.assertEqual(timestamp(pivot["confirmado_em_utc"]),
                                 period_boundary(start, period, config.lados_pivo + 1))
                early = period_boundary(start, period, 1)
                if name in ("rompimento", "pavio", "protecao"):
                    parent, event_time = {
                        "rompimento": ("ultimo_rompimento", "ocorrido_em_utc"),
                        "pavio": ("ultimo_pavio", "ocorrido_em_utc"),
                        "protecao": ("ultimo_fundo_protegido", "protegido_em_utc"),
                    }[name]
                    self.assertLess(early, timestamp(row[parent][event_time]))
                pivot["confirmado_em_utc"] = utc_text(early)
                source = SyntheticSpot()
                with self.assertRaisesRegex(ContextRejected, "^CONTEXTO_INVALIDO$"):
                    self.pulse(source, altered, settings=config)
                self.assertEqual((source.calls, source.ticks), ([], 0))

    def test_choch_and_explicit_absence_of_protection(self):
        def bearish_then_break(bars):
            output = []
            for i, bar in enumerate(bars):
                close = 240 - i * 0.24 + 7 * sin(i / 2.4)
                if i == len(bars) - 2:
                    close += 30
                output.append(replace(bar, open=close, high=close + 1, low=close - 1, close=close))
            return output

        def flat(bars):
            return [replace(bar, open=120, high=121, low=119, close=120) for bar in bars]

        source = SyntheticSpot({(BITSTAMP, "1d"): bearish_then_break, (ETH, "1d"): flat})
        _, observed, _, raw = full_fixture(source=source)
        context = context_from(raw, observed.observed)
        tail = closed_tail(observed.observed[BITSTAMP, "1d"])
        detail = swing_structure(tail, list(price_pivots(tail, SETTINGS.lados_pivo)), atr_wilder(tail),
                                 BITSTAMP, "1d", detailed=True)
        daily = context["mercados"][BITSTAMP]["periodos"]["1d"]
        event = daily["ultimo_rompimento"]
        self.assertEqual(event, detail["eventos"][-1])
        self.assertEqual((event["tipo"], event["tendencia_anterior"], event["direcao"]),
                         ("CHoCH", "baixista", "altista"))
        self.assertEqual(event["confirmado_em_utc"], utc_text(tail[-1].end))
        self.assertEqual(daily["ultimo_fundo_protegido"], detail["ultimo_fundo_protegido"])
        self.assertEqual(daily["ultimo_fundo_protegido"]["rompimento_id"], event["id"])
        eth = context["mercados"][ETH]["periodos"]["1d"]
        self.assertIsNone(eth["ultimo_fundo_protegido"])
        self.assertEqual(eth["estado_fundo_protegido"], "AUSENTE")
        observed_now = self.pulse(SyntheticSpot(), context)["mercados"][ETH]["macro_observacao"]["1d"]
        self.assertEqual(observed_now["estado_observacao"], "SEM_FUNDO_PROTEGIDO")

    def test_out_of_range_aggressor_volume_is_invalid_in_closed_and_live_candles(self):
        for index in (-2, -1):
            for field, total in (("taker_buy_base", "volume"), ("taker_buy_quote", "volume_quote")):
                with self.subTest(index=index, field=field):
                    def excessive(bars):
                        bar = bars[index]
                        bars[index] = replace(bar, **{field: getattr(bar, total) + 1})
                        return bars

                    macro_key = ETH, "1d"
                    with self.assertRaisesRegex(ContextRejected, "^CONTEXTO_INVALIDO$"):
                        context_from(self.raw, {**self.observed.observed,
                                                 macro_key: excessive(list(self.observed.observed[macro_key]))})
                    source = SyntheticSpot({(ETH, "5m"): excessive})
                    pulse = self.pulse(source)
                    self.assertEqual(pulse["cobertura"], {"atualizados": 29, "esperados": 30})
                    eth = pulse["mercados"][ETH]
                    slot = eth["periodos"]["5m"]
                    self.assertIsNone(slot["ultimo_fechado"])
                    self.assertIsNone(slot["em_formacao"])
                    self.assertIsNone(eth["fluxo_cvd"]["ultimo_delta_5m"])
                    self.assertNotEqual(eth["fluxo_cvd"]["janelas"]["12h"]["estado"], "CONFIRMADO")
                    self.assertEqual(len(source.calls), 30)
                    self.assertEqual(source.ticks, 1)

    def test_missing_and_exact_aggressor_volume_remain_valid(self):
        def adjust(bars):
            closed, live = bars[-2:]
            return [*bars[:-2], replace(closed, taker_buy_base=closed.volume, taker_buy_quote=closed.volume_quote),
                    replace(live, volume_quote=None, taker_buy_base=None)]

        pulse = self.pulse(SyntheticSpot({(ETH, "5m"): adjust}))
        self.assertEqual(pulse["cobertura"]["atualizados"], 30)
        eth = pulse["mercados"][ETH]
        self.assertEqual(eth["periodos"]["5m"]["ultimo_fechado"]["fluxo"]["proporcao_compra_agressora"], 1)
        self.assertIsNone(eth["periodos"]["5m"]["intrabar"]["delta_agressao"])
        self.assertEqual(eth["fluxo_cvd"]["janelas"]["12h"]["estado"], "CONFIRMADO")

        def missing_closed(bars):
            bars[-2] = replace(bars[-2], taker_buy_quote=None)
            return bars

        pulse = self.pulse(SyntheticSpot({(ETH, "5m"): missing_closed}))
        self.assertEqual(pulse["cobertura"]["atualizados"], 30)
        eth = pulse["mercados"][ETH]
        self.assertNotIn("fluxo", eth["periodos"]["5m"]["ultimo_fechado"])
        self.assertNotEqual(eth["fluxo_cvd"]["janelas"]["12h"]["estado"], "CONFIRMADO")

    def test_pulse_matches_full_intraday_flow_and_strength(self):
        source = SyntheticSpot()
        pulse = self.pulse(source)
        self.assertEqual(Counter(source.calls), Counter((market, p, 250, CUT) for market in MARKETS for p in PULSE_PERIODS))
        self.assertEqual(source.ticks, 1)
        self.assertEqual(pulse["cobertura"], {"atualizados": 30, "esperados": 30})
        self.assertEqual(pulse["estado"], "TECNICO_COMPLETO")
        self.assertNotIn("swing_trade", pulse)
        self.assertNotIn("carteira", pulse)
        for market, row in pulse["mercados"].items():
            full = self.report["mercados"][market]
            self.assertEqual(row["periodos"], {p: full["periodos"][p] for p in PULSE_PERIODS})
            if market == BITSTAMP:
                self.assertNotIn("fluxo_cvd", row)
            else:
                self.assertEqual(row["fluxo_cvd"], full["fluxo_cvd"])
                for window in ("12h", "7d"):
                    self.assertEqual(row["fluxo_cvd"]["janelas"][window]["estado"], "CONFIRMADO")
            if market not in (BITSTAMP, BENCHMARK):
                self.assertEqual(row["forca_relativa"]["janelas"], {
                    ref: {key: val for key, val in windows.items() if key != "30d"}
                    for ref, windows in full["forca_relativa"]["janelas"].items()})
            for level in row["niveis_referencia"]["suportes"] + row["niveis_referencia"]["resistencias"]:
                self.assertEqual(level["origem"], "REFERENCIA_FULL" if level["periodo"] in MACRO_PERIODS else "ATUAL")

    def test_bad_context_blocks_calls_and_bad_series_does_not_inherit(self):
        source = SyntheticSpot()
        with self.assertRaisesRegex(ContextRejected, "HASH_DIVERGENTE"):
            self.pulse(source, expected_sha256="0" * 64)
        self.assertEqual((source.calls, source.ticks), ([], 0))

        def unavailable(_):
            raise MarketError("segredo de fixture")

        source = SyntheticSpot({(ETH, "5m"): unavailable, (ETH, "1h"): lambda bars: bars[:-2],
                                (ETH, "2h"): lambda bars: bars[:-1] + [replace(bars[-1], closed=True)],
                                (ETH, "4h"): lambda bars: [replace(bars[0], taker_buy_quote=float("nan")), *bars[1:]],
                                (ETH, "15m"): lambda bars: bars[:-3] + bars[-2:]})
        pulse = self.pulse(source)
        self.assertEqual(pulse["cobertura"]["atualizados"], 26)
        self.assertEqual(pulse["estado"], "TECNICO_INCOMPLETO")
        eth = pulse["mercados"][ETH]
        self.assertEqual(eth["periodos"]["15m"]["fechados_consecutivos"], 1)
        self.assertIsNone(eth["periodos"]["1h"]["rsi14"])
        self.assertEqual(eth["niveis_referencia"], {"suportes": [], "resistencias": []})
        self.assertNotIn("segredo de fixture", str(pulse))

    def test_preliminary_observation_never_becomes_macro_confirmation(self):
        key = BITSTAMP, "1d"
        reference = self.context["mercados"][key[0]]["periodos"][key[1]]
        pivot = reference["ultimo_fundo_protegido"]["pivo"]["preco"]
        for value, low, status in ((pivot - 1, pivot - 2, "ABAIXO_PRELIMINAR"),
                                   (pivot, pivot - 1, "RECUPERACAO_PRELIMINAR"),
                                   (pivot + 1, pivot, "ACIMA_OU_NO_NIVEL_OBSERVADO"),
                                   (None, None, "DADOS_INSUFICIENTES")):
            def change(bars):
                return bars[:-1] if value is None else bars[:-1] + [
                    replace(bars[-1], open=value, close=value, low=low, high=value + 1)]
            source = SyntheticSpot({(key[0], "5m"): change})
            result = self.pulse(source)["mercados"][key[0]]["macro_observacao"][key[1]]
            self.assertEqual(result["estado_observacao"], status)
            self.assertEqual(result["fim_fechado_referencia_utc"], reference["fim_fechado_utc"])
            self.assertEqual(result["estado_fundo_protegido_referencia"], "PRESERVADO_NO_CORTE")
        old = self.observed.observed[key]
        cut = period_boundary(CUT, key[1], 1) + 120
        new = replace(old[-1], open=pivot - 2, close=pivot - 2, low=pivot - 3, high=pivot - 1, closed=True)
        market = SyntheticSpot({key: lambda _: old[:-1] + [new]})
        _, seen, _, raw = full_fixture(cut, source=market)
        lost = context_from(raw, seen.observed)
        daily = lost["mercados"][key[0]]["periodos"][key[1]]
        self.assertEqual(daily["ultimo_fundo_protegido"]["perdido_em_utc"], utc_text(new.end))
        result = self.pulse(SyntheticSpot(), lost, as_of=cut)["mercados"][key[0]]["macro_observacao"][key[1]]
        self.assertEqual(result["estado_observacao"], "PROTECAO_JA_PERDIDA")
