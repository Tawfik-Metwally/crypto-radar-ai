from collections import Counter
from contextlib import ExitStack, contextmanager
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
import json
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter, process_time, thread_time
import unittest
from unittest.mock import Mock, patch

from crypto_radar import incremental_delivery as delivery, kraken, private_delivery as legacy, report, report_export
from crypto_radar import premium
from crypto_radar.dependence_extra import BENCHMARK, common_matrix, daily_residual, paper_confirmed, portfolio_diagnostic
from crypto_radar.incremental_pulse import build_private_pulse
from crypto_radar.market import BITSTAMP, MarketError, floor_period, period_boundary, utc_text
from test_incremental_core import CUT, ENGINE, ETH, SETTINGS, SyntheticSpot
from test_incremental_delivery import (
    CURRENT, FULL_ONLY, NEW_CUT, NEW_REVISIONS, REVISIONS, changed_manifest, paper, read, rebound_full, receipt,
    sqlite_projection, world,
)
from test_p04_analytics import (
    AS_OF, DAILY_END, FullMarket, btc_returns, daily_bars, diagnostic_book, kraken_response, model_series,
)

SCOPES = ("binance_analytics", "kraken_premium", "portfolio_diagnostic")


class P04Market(SyntheticSpot):
    def candles(self, market, period, history, as_of, include_open=True):
        candles = super().candles(market, period, history, as_of, include_open)
        if period != "1d" or (market, period) in self.changes:
            return candles
        shift = period_boundary(as_of, period) - DAILY_END
        rows = FullMarket().candles(market, period, history, AS_OF, include_open)
        return [replace(row, start=row.start + shift, end=row.end + shift) for row in rows]


def book(cut):
    original = diagnostic_book()
    cash = 700 if cut == CUT else 850
    positions = original["posicoes"] if cut == CUT else {ETH: {"quantidade": 1.5}}
    return {**original, **paper(cut), "posicoes": positions, "caixa_usd": cash, "caixa_reservado_usd": 100,
            "caixa_disponivel_usd": cash - 100, "exposicao_usd": 1000 - cash,
            "risco_operacional": {"sintetico": True}}


def exchange(cut, url, query):
    payload = kraken_response(url, query)
    if url == kraken.TICKERS:
        payload["serverTime"] = utc_text(cut).replace("Z", ".250Z")
        for row in payload["tickers"]:
            row["markPrice"] = "100.2" if cut == CUT else "100.3"
    if url.endswith("/cvd"):
        step = query["interval"]
        times = list(range(max(query["since"], query["to"] - 7200), query["to"], step))
        return {"result": {"timestamp": times, "data": {"buy_volume": [3] * len(times),
                                                         "sell_volume": [2] * len(times)}}}
    return payload


@contextmanager
def analytic_world(cut, *, overrides=None):
    with world(cut, overrides={"portfolio": book, **(overrides or {})}) as calls, ExitStack() as stack:
        requests = Mock(side_effect=lambda url, query: exchange(cut, url, query))
        calls["collect_kraken"].side_effect = lambda as_of: kraken.collect_kraken(as_of, requests)
        calls["kraken_private"] = stack.enter_context(patch.object(legacy, "collect_kraken_private",
            side_effect=lambda as_of, **options: kraken.collect_kraken_private(as_of, requests, **options)))
        calls["build_private_report"] = stack.enter_context(patch.object(legacy, "build_private_report",
                                                                        wraps=legacy.build_private_report))
        stack.enter_context(patch.object(kraken, "time", return_value=cut + 0.5))
        yield calls, requests


def run_delivery(directory, cut, mode, source, calls, *, scopes=(), evidence=None, **options):
    return delivery.collect_incremental_report(directory, cut, SETTINGS, source, portfolio=calls["portfolio"],
        revisions=REVISIONS if cut == CUT else NEW_REVISIONS, enabled=True, mode=mode, run_id=42 if cut == CUT else 43,
        verified_full=evidence, p04_scopes=scopes, **options)


def domain_calls(calls, requests, source):
    groups = {name: calls[name].call_count for name in (*CURRENT, *FULL_ONLY, "spot_futures_comparison")}
    groups["collect_kraken"] += calls["kraken_private"].call_count
    groups["build_report"] += calls["build_private_report"].call_count
    groups["kraken_requests"] = requests.call_count
    groups["kraken_tickers"] = sum(call.args[0] == kraken.TICKERS for call in requests.call_args_list)
    groups["candles"] = len(source.calls)
    groups["ticks"] = source.ticks
    return groups


def strip_extensions(value):
    value = deepcopy(value)
    value.pop("analitica_p04_entrega", None)
    value.get("rotacao_mercado", {}).pop("analitica_p04", None)
    value.get("derivativos", {}).pop("premium_mark_index", None)
    for market in value["mercados"].values():
        for row in market["periodos"].values():
            row.pop("avwap", None)
    return value


def bind_model(evidence, edit):
    return rebound_full(evidence, lambda radar: edit(radar["rotacao_mercado"]["analitica_p04"]))


def off_fingerprints(backend=delivery):
    hashes = {}
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        evidence = None
        for mode, cut in (("FULL", CUT), ("PULSE", NEW_CUT)):
            path, source = root / mode, SyntheticSpot()
            with world(cut) as calls:
                result = backend.collect_incremental_report(path, cut, SETTINGS, source, enabled=True, mode=mode,
                    revisions=REVISIONS if mode == "FULL" else NEW_REVISIONS, run_id=42 if mode == "FULL" else 43,
                    verified_full=evidence, portfolio=calls["portfolio"])
                metadata = {"result": list(result), "calls": {key: mock.call_count for key, mock in calls.items()},
                            "candles": [list(item) for item in sorted(source.calls)], "ticks": source.ticks}
            files = {item.name: item.read_bytes() for item in path.iterdir() if item.suffix != ".sqlite3"}
            files["metadata"] = delivery.canonical_bytes(metadata)
            if mode == "FULL":
                evidence = backend.VerifiedFull(**vars(receipt(path)))
                files["sqlite"] = delivery.canonical_bytes([list(row) for row in sqlite_projection(path / "historico.sqlite3")])
            hashes[mode] = {key: sha256(data).hexdigest() for key, data in sorted(files.items())}
    return hashes


def on_fingerprints(backend=delivery):
    hashes = {}
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        evidence = None
        for mode, cut in (("FULL", CUT), ("PULSE", NEW_CUT)):
            path, source = root / mode, P04Market()
            with analytic_world(cut) as (calls, requests), patch.object(backend, "time", return_value=cut):
                result = backend.collect_incremental_report(path, cut, SETTINGS, source, enabled=True, mode=mode,
                    revisions=REVISIONS if mode == "FULL" else NEW_REVISIONS, run_id=42 if mode == "FULL" else 43,
                    verified_full=evidence, portfolio=calls["portfolio"], p04_scopes=SCOPES)
                counts = domain_calls(calls, requests, source)
            if mode == "FULL":
                evidence = backend.VerifiedFull(**vars(receipt(path)))
            stem = "radar" if mode == "FULL" else "pulso_privado"
            files = {name: (path / name).read_bytes() for name in (stem + ".json", stem + ".md", delivery.MANIFEST)}
            files["chamadas"] = delivery.canonical_bytes({"result": list(result), "counts": counts,
                                                         "candles": [list(call) for call in sorted(source.calls)]})
            hashes[mode] = {name: sha256(raw).hexdigest() for name, raw in files.items()}
    return hashes


def profile_calls(stack, timings, group, owner, name):
    target = getattr(owner, name)

    def measure(*args, **kwargs):
        start, cpu = perf_counter(), thread_time()
        try:
            return target(*args, **kwargs)
        finally:
            # Uma amostra por chamada, inclusive os cálculos feitos em threads de coleta.
            timings[group].append((perf_counter() - start, thread_time() - cpu))

    stack.enter_context(patch.object(owner, name, side_effect=measure))


def size_groups(path, mode):
    full = mode == "FULL"
    name = "radar" if full else "pulso_privado"
    body = read(path, name + ".json")
    core = body if full else body["tecnico"]
    avwap = [row["avwap"] for market in core["mercados"].values() for row in market["periodos"].values() if "avwap" in row]
    extra = body["rotacao_mercado"].get("analitica_p04") if full else body.get("analitica_p04_carteira")
    mark = body["derivativos"].get("premium_mark_index")

    def size(value):
        return len(delivery.canonical_bytes(value)) if value is not None else 0

    return {"avwap_compacto": size(avwap or None), "b12_compacto": size(extra) + size(mark),
            "metadata_compacto": size(body.get("analitica_p04_entrega")),
            "referencia_compacta": size(body.get("analitica_p04_referencia")),
            "kraken_premium_duplicado": size(read(path, "kraken.json").get("premium_mark_index")),
            "core_pulse_compacto": size(core) if not full else 0,
            "json": (path / (name + ".json")).stat().st_size, "markdown": (path / (name + ".md")).stat().st_size,
            "kraken_json": (path / "kraken.json").stat().st_size, "manifesto": (path / delivery.MANIFEST).stat().st_size,
            "contexto": (path / delivery.CONTEXT).stat().st_size if full else 0,
            "total_diretorio": sum(item.stat().st_size for item in path.iterdir())}


def measurements_p04():
    result = {}
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        with analytic_world(CUT) as (calls, _):
            run_delivery(root / "reference", CUT, "FULL", P04Market(), calls, scopes=SCOPES)
        evidence = receipt(root / "reference")
        for mode, cut in (("FULL", CUT), ("PULSE", NEW_CUT)):
            pairs = []
            for index in range(5):
                pair = {}
                for label, scopes in (("off", ()), ("on", SCOPES)):
                    path, source = root / f"{mode}-{index}-{label}", P04Market()
                    timings = {key: [] for key in ("avwap", "b12", "metadata", "serializacao_escrita")}
                    with analytic_world(cut) as (calls, requests), ExitStack() as stack:
                        for group, owner, names in (
                            ("avwap", report, ("anchored_slots", "unavailable_slots")),
                            ("b12", report, ("analyze_extra",)),
                            ("b12", premium, ("premium_map",)),
                            ("b12", legacy, ("portfolio_diagnostic",)),
                            ("b12", delivery, ("portfolio_diagnostic", "model_reference")),
                            ("metadata", legacy, ("p04_metadata",)),
                            ("metadata", delivery, ("p04_metadata",)),
                            ("serializacao_escrita", legacy, ("save_report", "write_json")),
                            ("serializacao_escrita", delivery, ("write_json", "pulse_markdown", "write_bytes")),
                        ):
                            for name in names:
                                profile_calls(stack, timings, group, owner, name)
                        start, cpu = perf_counter(), process_time()
                        _, status = run_delivery(path, cut, mode, source, calls, scopes=scopes,
                                                 evidence=evidence if mode == "PULSE" else None)
                        total = [perf_counter() - start, process_time() - cpu]
                        assert status == 0
                        assert calls["portfolio"].call_count == 1
                        pair[label] = {"total": [round(1000 * v, 3) for v in total],
                                       "groups": {key: [round(1000 * sum(row[i] for row in samples), 3) for i in range(2)]
                                                  for key, samples in timings.items()},
                                       "calls": domain_calls(calls, requests, source), "bytes": size_groups(path, mode)}
                assert pair["off"]["calls"] == pair["on"]["calls"], pair
                pairs.append(pair)
            result[mode] = {"pairs": pairs, "summary": {
                label: {"total": [median(pair[label]["total"][i] for pair in pairs) for i in range(2)],
                        "groups": {key: [median(pair[label]["groups"][key][i] for pair in pairs) for i in range(2)]
                                   for key in pairs[0][label]["groups"]},
                        "calls": pairs[0][label]["calls"], "bytes": pairs[0][label]["bytes"]}
                for label in ("off", "on")}}
    return result


class P04IncrementalDeliveryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.full = {}
        for scopes in ((), SCOPES):
            with TemporaryDirectory() as tmp, analytic_world(CUT) as (calls, requests):
                path = Path(tmp)
                source = P04Market()
                result = run_delivery(path, CUT, "FULL", source, calls, scopes=scopes)
                cls.full[scopes] = (receipt(path), result, {f.name: f.read_bytes() for f in path.iterdir()
                                    if f.suffix != ".sqlite3"}, sqlite_projection(path / "historico.sqlite3"),
                                    domain_calls(calls, requests, source))

    def test_scope_guards_before_side_effects_and_public_guards_preserved(self):
        self.assertEqual(report.normalize_p04_scopes(["kraken_premium", "binance_analytics", "kraken_premium"]),
                         SCOPES[:2])
        for invalid in (True, "binance_analytics", None, ("missing",), (True,), (["binance_analytics"],), (SCOPES[-1],)):
            with self.subTest(invalid=invalid), TemporaryDirectory() as tmp, analytic_world(CUT) as (calls, requests):
                path, source = Path(tmp) / "out", P04Market()
                with self.assertRaises(ValueError):
                    run_delivery(path, CUT, "FULL", source, calls, scopes=invalid)
                with self.assertRaises(ValueError):
                    legacy.collect_report(path, CUT, SETTINGS, source, portfolio=calls["portfolio"], p04_scopes=invalid)
                self.assertFalse(path.exists())
                self.assertEqual((source.calls, source.ticks, requests.call_count), ([], 0, 0))
                calls["portfolio"].assert_not_called()
        with TemporaryDirectory() as tmp, analytic_world(CUT) as (calls, _):
            path, source = Path(tmp) / "out", P04Market()
            with self.assertRaises(ValueError):
                delivery.collect_incremental_report(path, CUT, SETTINGS, source, portfolio=calls["portfolio"],
                                                    p04_scopes=SCOPES)
            with self.assertRaises(ValueError):
                report.build_report(source, CUT, SETTINGS, public=True, p04=True)
            with self.assertRaises(ValueError):
                report.build_report(source, CUT, SETTINGS, derivatives={"premium_mark_index": {}})
            with self.assertRaises(ValueError):
                report.build_private_report(source, CUT, SETTINGS, derivatives={"premium_mark_index": {}},
                                            p04_scopes=(SCOPES[0],))
            with self.assertRaises(ValueError):
                build_private_pulse(source, CUT, SETTINGS, context_raw=b"", expected_sha256="", expected_origin={},
                                    engine_sha=ENGINE, p04_spot=1)
            self.assertEqual((source.calls, source.ticks), ([], 0))
            self.assertFalse(path.exists())

    def test_full_extensions_by_scope_and_final_radar_binding(self):
        _, base_result, base, base_sql, base_calls = self.full[()]
        for scopes in ((SCOPES[0],), (SCOPES[1],), SCOPES[:2], (SCOPES[0], SCOPES[2]), SCOPES):
            with self.subTest(scopes=scopes), TemporaryDirectory() as tmp, analytic_world(CUT) as (calls, requests):
                path, source = Path(tmp), P04Market()
                self.assertEqual(run_delivery(path, CUT, "FULL", source, calls, scopes=scopes), base_result)
                self.assertEqual(domain_calls(calls, requests, source), base_calls)
                self.assertEqual(sqlite_projection(path / "historico.sqlite3"), base_sql)
                for name in ("carteira.json", "coinalyze.json", "market_data.json.gz", "market_data_manifest.json"):
                    self.assertEqual((path / name).read_bytes(), base[name])
                radar, side = read(path, "radar.json"), read(path, "kraken.json")
                self.assertEqual(strip_extensions(radar), json.loads(base["radar.json"]))
                self.assertEqual(radar["derivativos"], side)
                match = side["mercados"][kraken.SYMBOLS["BTC"]]["comparacao_spot_futures"]["janelas"]["1h"]
                self.assertEqual(match["estado"], "CONFIRMADO")
                self.assertIn("spot_base", match)
                self.assertEqual(radar["analitica_p04_entrega"], report.p04_metadata(scopes, utc_text(CUT)))
                evidence = receipt(path)
                manifest = read(path)
                self.assertEqual(evidence.origin["radar_sha256"], sha256((path / "radar.json").read_bytes()).hexdigest())
                self.assertEqual(manifest["contexto"]["origem"], evidence.origin)
                self.assertEqual(manifest["modulos"]["p04"]["estado"], "COLETADO_ATUAL")
                self.assertNotIn(b"analitica_p04", evidence.context_raw)
                model = radar["rotacao_mercado"].get("analitica_p04")
                markdown = (path / "radar.md").read_text(encoding="utf-8")
                if SCOPES[0] in scopes:
                    self.assertEqual(model["matrizes"]["30d"]["estado"], "CALCULADO")
                    self.assertEqual(model["residuais"]["ETH"]["estado"], "CALCULADO")
                    slots = radar["mercados"][ETH]["periodos"]["4h"]["avwap"]["slots"]
                    self.assertTrue(any(slot["estado"] == "CALCULADO" for slot in slots.values()))
                    self.assertEqual(radar["mercados"][BITSTAMP]["periodos"]["4h"]["avwap"]["slots"]["topo_4h"]["estado"],
                                     "SEM_VOLUME_COTACAO")
                    self.assertEqual("carteira" in model, SCOPES[2] in scopes)
                    self.assertIn("Matriz 30d", markdown)
                else:
                    self.assertIsNone(model)
                    self.assertNotIn("Matriz 30d", markdown)
                self.assertEqual("premium_mark_index" in side, SCOPES[1] in scopes)
                if SCOPES[1] in scopes:
                    premium_row = side["premium_mark_index"][kraken.SYMBOLS["BTC"]]
                    self.assertTrue(premium_row["snapshot_posterior_ao_corte"])
                    self.assertEqual(premium_row["estado"], "CALCULADO")
                    self.assertNotIn("markPrice", premium_row)
                    self.assertIn("Premium", markdown)
                calls["portfolio"].assert_called_once_with(CUT)

    def test_private_kraken_unavailable_and_invalid_snapshots_keep_single_tickers_call(self):
        def bad_payload(state):
            data = exchange(CUT, kraken.TICKERS, {})
            token = next(row for row in data["tickers"] if row["symbol"] == kraken.SYMBOLS["BTC"])
            if state == "duplicada":
                data["tickers"].append(dict(token))
            elif state == "sem_indice":
                token.pop("indexPrice")
            elif state == "atrasado":
                data["serverTime"] = utc_text(CUT - 121)
            elif state == "suspenso":
                token["suspended"] = True
            return data

        for case, state in (("duplicada", "DADOS_INVALIDOS"), ("sem_indice", "DADOS_INSUFICIENTES"),
                            ("atrasado", "DADOS_ATRASADOS"), ("suspenso", "FONTE_INDISPONIVEL"),
                            ("falha", "FONTE_INDISPONIVEL")):
            with self.subTest(case=case), patch.object(kraken, "time", return_value=CUT + .5):
                def get(url, query):
                    if url == kraken.TICKERS:
                        if case == "falha":
                            raise MarketError("indisponível")
                        return bad_payload(case)
                    return exchange(CUT, url, query)
                source = Mock(side_effect=get)
                output = kraken.collect_kraken_private(CUT, source, p04_premium=True, directional=False)
                self.assertEqual(output["premium_mark_index"][kraken.SYMBOLS["BTC"]]["estado"], state)
                self.assertEqual(sum(call.args[0] == kraken.TICKERS for call in source.call_args_list), 1)
        with self.assertRaises(ValueError):
            kraken.collect_kraken_private(CUT, Mock(), p04_premium=1)

    def test_v3_reserves_and_existing_diagnostic_gates(self):
        matrix = common_matrix(model_series(), AS_OF, 30)
        v2 = diagnostic_book()
        v3 = book(CUT)
        v3["referencia_utc"] = utc_text(AS_OF)
        before = deepcopy((v3, matrix))
        r2 = portfolio_diagnostic(matrix, v2, validated=True, as_of=AS_OF)
        r3 = portfolio_diagnostic(matrix, v3, validated=True, as_of=AS_OF)
        for key in ("estado", "beta_carteira", "volatilidade_diaria_pct", "pesos_por_mercado", "peso_caixa"):
            self.assertEqual(r2[key], r3[key])
        self.assertEqual((r3["peso_caixa_disponivel"], r3["peso_caixa_reservado"]), (0.6, 0.1))
        self.assertEqual((v3, matrix), before)
        cash = {**v3, "caixa_usd": 1000, "caixa_disponivel_usd": 900, "posicoes": {}, "exposicao_usd": 0}
        zero = portfolio_diagnostic(None, cash, validated=True, as_of=AS_OF)
        self.assertEqual((zero["beta_carteira"], zero["peso_caixa_disponivel"], zero["peso_caixa_reservado"]), (0, .9, .1))
        for reserved in (101, True, float("nan"), -1):
            result = portfolio_diagnostic(matrix, {**v3, "caixa_reservado_usd": reserved}, validated=True, as_of=AS_OF)
            self.assertEqual(result["estado"], "DADOS_INVALIDOS")
            self.assertIsNone(result["pesos_por_mercado"])
        for broken in ({"marcacoes_usd": {}}, {"posicoes": {"BITSTAMP:ETHUSD": {}}}):
            self.assertIsNone(portfolio_diagnostic(matrix, {**v3, **broken}, validated=True, as_of=AS_OF)["beta_carteira"])
        self.assertEqual(portfolio_diagnostic({**matrix, "n": 1}, v3, validated=True, as_of=AS_OF)["estado"],
                         "DADOS_INVALIDOS")
        partial = {**matrix, "estado": "PARCIAL", "beta_btc": [1, None, -1, .5]}
        self.assertEqual(portfolio_diagnostic(partial, v3, validated=True, as_of=AS_OF)["estado"], "PARCIAL")
        for key, val in (("estado", "NAO_CONFIRMADO"), ("provas_estado", "DEGRADADO"),
                         ("temporal", {"estado": "VERIFICADO"})):
            invalid = {**v3, "integridade_operacional": {**v3["integridade_operacional"], key: val}}
            self.assertFalse(paper_confirmed(invalid, AS_OF))
            self.assertIsNone(portfolio_diagnostic(matrix, invalid, validated=paper_confirmed(invalid, AS_OF),
                                                   as_of=AS_OF)["beta_carteira"])
        self.assertFalse(paper_confirmed(v3, AS_OF + 60))

    def test_pulse_fresh_calculations_and_original_model_without_daily_calls(self):
        evidence, _, _, _, _ = self.full[SCOPES]
        with TemporaryDirectory() as tmp, analytic_world(NEW_CUT) as (calls, requests), patch.object(
                report, "analyze_extra", side_effect=AssertionError("PULSE não calcula modelos")):
            path, source = Path(tmp), P04Market()
            (path / "historico.sqlite3").write_bytes(b"anterior")
            result = run_delivery(path, NEW_CUT, "PULSE", source, calls, scopes=SCOPES, evidence=evidence)
            self.assertEqual(result[1], 0)
            self.assertEqual((path / "historico.sqlite3").read_bytes(), b"anterior")
            counts = domain_calls(calls, requests, source)
            self.assertEqual((counts["candles"], counts["ticks"], counts["kraken_tickers"]), (30, 1, 1))
            self.assertEqual({p for _, p, _, _ in source.calls}, set(delivery.PULSE_PERIODS))
            self.assertTrue(all(counts[key] == 0 for key in FULL_ONLY))
            self.assertTrue(all(counts[key] == 1 for key in CURRENT))
            pulse = read(path, "pulso_privado.json")
            old = json.loads(evidence.radar_raw)
            self.assertNotEqual(pulse["derivativos"]["premium_mark_index"], old["derivativos"]["premium_mark_index"])
            full_model = old["rotacao_mercado"]["analitica_p04"]
            model = {key: full_model[key] for key in ("versao_metodologia", "residuais", "matrizes")}
            pointer = pulse["analitica_p04_referencia"]
            self.assertEqual(pointer["sha256_modelo"], sha256(delivery.canonical_bytes(model)).hexdigest())
            self.assertEqual(pointer["origem"], evidence.origin)
            self.assertEqual(pointer["estados_matrizes"], {"30d": "CALCULADO", "90d": "CALCULADO"})
            self.assertEqual(pulse["analitica_p04_carteira"]["30d"]["fim_modelo_utc"], pointer["fim_modelo_utc"])
            now = pulse["analitica_p04_carteira"]["30d"]["diagnostico"]
            self.assertAlmostEqual(now["peso_caixa_disponivel"], .75)
            self.assertNotEqual(now["beta_carteira"], full_model["carteira"]["30d"]["beta_carteira"])
            self.assertEqual(read(path, "carteira.json"), book(NEW_CUT))
            self.assertNotIn("matrizes", pointer)
            self.assertNotIn("residuais", pointer)
            bars = P04Market().candles(ETH, "4h", SETTINGS.historico, NEW_CUT)
            row, _ = report.summarize(bars, ETH, "4h", NEW_CUT, SETTINGS, None, p04=True)
            self.assertEqual(pulse["tecnico"]["mercados"][ETH]["periodos"]["4h"]["avwap"], row["avwap"])
            self.assertEqual(read(path)["modulos"]["p04"]["estado"], "COLETADO_ATUAL")

    def test_model_incompatibility_is_local_and_scope_controls_output(self):
        ev = self.full[SCOPES][0]
        mutations = (
            self.full[()][0],
            rebound_full(ev, lambda radar: radar["rotacao_mercado"].pop("analitica_p04")),
            bind_model(ev, lambda model: model.update(versao_metodologia="outra")),
            bind_model(ev, lambda model: model["matrizes"]["30d"].update(fim_utc=utc_text(CUT))),
            bind_model(ev, lambda model: model["matrizes"]["30d"]["mercados"].reverse()),
            bind_model(ev, lambda model: model["matrizes"]["30d"].update(pearson=[[2]])),
        )
        for evidence, reason in zip(mutations, ["ESCOPO_FULL_AUSENTE", "SEM_MODELO_FULL"] + ["MODELO_FULL_INCOMPATIVEL"] * 4):
            with self.subTest(reason=reason), TemporaryDirectory() as tmp, analytic_world(NEW_CUT) as (calls, _):
                path = Path(tmp)
                result = run_delivery(path, NEW_CUT, "AUTO", P04Market(), calls, scopes=SCOPES, evidence=evidence)
                self.assertEqual(result[1], 0)
                pulse = read(path, "pulso_privado.json")
                self.assertEqual(pulse["analitica_p04_referencia"]["motivo"], reason)
                self.assertIn("P04_REFERENCIA_INDISPONIVEL", pulse["motivos_full"])
                self.assertIsNone(pulse["analitica_p04_carteira"]["30d"]["diagnostico"]["beta_carteira"])
                calls["portfolio"].assert_called_once_with(NEW_CUT)
                calls["build_report"].assert_not_called()
        for scopes in ((), (SCOPES[1],)):
            with TemporaryDirectory() as tmp, analytic_world(NEW_CUT) as (calls, _):
                path = Path(tmp)
                run_delivery(path, NEW_CUT, "PULSE", P04Market(), calls, scopes=scopes, evidence=ev)
                pulse = read(path, "pulso_privado.json")
                self.assertNotIn("analitica_p04_referencia", pulse)
                self.assertNotIn("analitica_p04_carteira", pulse)
                self.assertNotIn("avwap", pulse["tecnico"]["mercados"][ETH]["periodos"]["4h"])
                self.assertEqual("analitica_p04_entrega" in pulse, bool(scopes))
                self.assertEqual("premium_mark_index" in pulse["derivativos"], bool(scopes))

    def test_metadata_mismatch_invalid_context_and_legitimate_na_window(self):
        evidence = self.full[SCOPES][0]
        conflicting = changed_manifest(evidence, lambda manifest: manifest["modulos"].update(
            p04={"estado": "NAO_AVALIADO", "referencia_utc": None}))
        wrong = rebound_full(evidence, lambda radar: radar["analitica_p04_entrega"].update(referencia_utc=utc_text(NEW_CUT)))
        for item in (conflicting, wrong, replace(evidence, artifact_expires_at=NEW_CUT)):
            with TemporaryDirectory() as tmp, analytic_world(NEW_CUT) as (calls, requests):
                path, source = Path(tmp) / "out", P04Market()
                with self.assertRaisesRegex(ValueError, "EVIDENCIA_INVALIDA"):
                    run_delivery(path, NEW_CUT, "PULSE", source, calls, scopes=SCOPES, evidence=item)
                self.assertEqual((source.calls, source.ticks, requests.call_count), ([], 0, 0))
                self.assertFalse(path.exists())
                calls["portfolio"].assert_not_called()
                self.assertEqual(delivery.plan_mode("AUTO", item, NEW_CUT, SETTINGS, ENGINE, 43, p04_scopes=SCOPES)[:2],
                                 ("FULL", "EVIDENCIA_INVALIDA"))
        available = bind_model(evidence, lambda model: model["matrizes"]["30d"].update(
            estado="DADOS_INSUFICIENTES", pearson=None, covariancia_diaria=None, beta_btc=None))
        with TemporaryDirectory() as tmp, analytic_world(NEW_CUT) as (calls, _):
            path = Path(tmp)
            run_delivery(path, NEW_CUT, "PULSE", P04Market(), calls, scopes=SCOPES, evidence=available)
            pulse = read(path, "pulso_privado.json")
            self.assertEqual(pulse["analitica_p04_referencia"]["estado"], "REFERENCIA_FULL")
            self.assertEqual(pulse["analitica_p04_referencia"]["estados_matrizes"]["30d"], "DADOS_INSUFICIENTES")
            self.assertIsNone(pulse["analitica_p04_carteira"]["30d"]["diagnostico"]["beta_carteira"])

    def test_rehashed_inconsistent_models_preserve_valid_context(self):
        evidence = self.full[SCOPES][0]
        impossible = [[1, .9, .9, 0], [.9, 1, -.9, 0], [.9, -.9, 1, 0], [0, 0, 0, 1]]
        negative_fourth = [[1 if i == j else -.4 for j in range(4)] for i in range(4)]
        zero_row = [[1, .1, 0, 0], [.1, 0, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]]
        small = [[value * 1e-16 for value in row] for row in impossible]
        extreme = [[1e-300, 1e300, 0, 0], [1e300, 1e-300, 0, 0], [0, 0, 1e-300, 0], [0, 0, 0, 1e-300]]
        matrices = {
            "beta": lambda row: row["beta_btc"].__setitem__(1, 999),
            "beta nulo": lambda row: row["beta_btc"].__setitem__(1, None),
            "pearson": lambda row: row["pearson"][0].__setitem__(1, .25),
            "pearson nulo": lambda row: row["pearson"][0].__setitem__(1, None),
            "estado parcial": lambda row: row.update(estado="PARCIAL", motivo="constante"),
            "estado calculado": lambda row: row.update(covariancia_diaria=[[0] * 4 for _ in range(4)],
                pearson=[[None] * 4 for _ in range(4)], beta_btc=[None] * 4),
            "diagonal zero": lambda row: row.update(covariancia_diaria=zero_row, beta_btc=[1, .1, 0, 0],
                pearson=[[None if 1 in (i, j) else int(i == j) for j in range(4)] for i in range(4)],
                estado="PARCIAL", motivo="constante"),
            "menor negativo": lambda row: row.update(covariancia_diaria=impossible, pearson=impossible,
                                                       beta_btc=impossible[0]),
            "menor de ordem quatro negativo": lambda row: row.update(covariancia_diaria=negative_fourth,
                pearson=negative_fourth, beta_btc=negative_fourth[0]),
            "menor negativo abaixo do piso": lambda row: row.update(covariancia_diaria=small,
                pearson=[[None] * 4 for _ in range(4)], beta_btc=[None] * 4, estado="PARCIAL", motivo="piso"),
            "covariância fora de escala": lambda row: row.update(
                covariancia_diaria=extreme, pearson=[[None] * 4 for _ in range(4)],
                beta_btc=[None] * 4, estado="PARCIAL", motivo="piso"),
        }
        residuals = {
            "sem regressão": lambda row: row.update(regressao=None),
            "sem medida": lambda row: row.update(residual_7d_pp=None),
            "chave extra": lambda row: row["regressao"].update(extra=0),
            "amostra float": lambda row: row["regressao"].update(amostra=90.0),
            "variância no piso": lambda row: row["regressao"].update(variancia_btc=delivery.VAR_FLOOR),
            "R² inválido": lambda row: row["regressao"].update(r2=True),
            "HAC não contém beta": lambda row: row["regressao"].update(beta_ic95_hac=[-4, -3]),
            "domínio invertido": lambda row: row["regressao"].update(dominio_btc_pct=[1, -1]),
            "extrapolação elegível": lambda row: row.update(estado="EXTRAPOLACAO", extrapolacao=True, motivo="teste"),
            "calculado extrapolado": lambda row: row.update(extrapolacao=True),
            "NA com medida": lambda row: row.update(estado="INCONCLUSIVO", motivo="teste", regressao=None,
                extrapolacao=None, elegivel_r1=False, retorno_ativo_7d_pct=None, retorno_btc_7d_pct=None,
                relativa_7d_pct=None),
        }
        for group, key, mutations in (("matrizes", "30d", matrices), ("residuais", "ETH", residuals)):
            for name, edit in mutations.items():
                with self.subTest(name=name):
                    changed = bind_model(evidence, lambda model: edit(model[group][key]))
                    selected, _, inputs = delivery.plan_mode("AUTO", changed, NEW_CUT, SETTINGS, ENGINE, 43,
                                                              p04_scopes=SCOPES)
                    self.assertEqual(selected, "PULSE")
                    reference = inputs["p04_reference"]
                    pointer = reference["publica"]
                    self.assertEqual((pointer["estado"], pointer["motivo"], reference["matrizes"]),
                                     ("INDISPONIVEL", "MODELO_FULL_INCOMPATIVEL", {}))
                    for field in ("fim_modelo_utc", "versao_metodologia", "sha256_modelo", "estados_residuais",
                                  "estados_matrizes"):
                        self.assertIsNone(pointer[field])

    def test_invalid_model_pulse_and_auto_keep_core_and_never_recollect(self):
        evidence = self.full[SCOPES][0]
        invalid = bind_model(evidence, lambda model: model["matrizes"]["30d"]["beta_btc"].__setitem__(1, 999))
        cash = {**book(NEW_CUT), "caixa_usd": 1000, "caixa_disponivel_usd": 900, "posicoes": {}, "exposicao_usd": 0}
        with TemporaryDirectory() as tmp, analytic_world(NEW_CUT, overrides={"portfolio": lambda _: cash}) as (calls, _):
            path = Path(tmp)
            run_delivery(path, NEW_CUT, "PULSE", P04Market(), calls, scopes=SCOPES, evidence=evidence)
            valid = read(path, "pulso_privado.json")
            self.assertEqual(valid["analitica_p04_carteira"]["30d"]["diagnostico"]["beta_carteira"], 0)
        for mode in ("PULSE", "AUTO"):
            with self.subTest(mode=mode), TemporaryDirectory() as tmp, analytic_world(
                    NEW_CUT, overrides={"portfolio": lambda _: cash}) as (calls, requests), patch.object(
                    report, "analyze_extra", side_effect=AssertionError("PULSE não recalcula modelos")):
                path, source = Path(tmp), P04Market()
                sqlite = path / "historico.sqlite3"
                sqlite.write_bytes(b"anterior")
                self.assertEqual(run_delivery(path, NEW_CUT, mode, source, calls, scopes=SCOPES, evidence=invalid)[1], 0)
                pulse = read(path, "pulso_privado.json")
                self.assertEqual(pulse["tecnico"]["mercados"], valid["tecnico"]["mercados"])
                self.assertEqual(pulse["tecnico"]["cobertura"], valid["tecnico"]["cobertura"])
                self.assertEqual(pulse["estado"], valid["estado"])
                self.assertEqual(read(path)["modo"], "PULSE")
                self.assertEqual(sqlite.read_bytes(), b"anterior")
                self.assertTrue(pulse["solicitar_full"])
                self.assertEqual(pulse["motivos_full"].count("P04_REFERENCIA_INDISPONIVEL"), 1)
                for window in pulse["analitica_p04_carteira"].values():
                    self.assertIsNone(window["diagnostico"]["beta_carteira"])
                    self.assertEqual(window["diagnostico"]["motivo"], "MODELO_FULL_INCOMPATIVEL")
                counts = domain_calls(calls, requests, source)
                self.assertEqual((counts["candles"], counts["ticks"]), (30, 1))
                self.assertEqual({period for _, period, _, _ in source.calls}, set(delivery.PULSE_PERIODS))
                self.assertTrue(all(counts[key] == 0 for key in FULL_ONLY))
                calls["portfolio"].assert_called_once_with(NEW_CUT)
        for scopes in ((), (SCOPES[1],)):
            with patch.object(delivery, "check_model", side_effect=AssertionError("Escopo não avalia o modelo")):
                self.assertEqual(delivery.plan_mode("PULSE", invalid, NEW_CUT, SETTINGS, ENGINE, 43,
                                                    p04_scopes=scopes)[0], "PULSE")

    def test_producer_models_allow_singular_constant_and_unavailable_windows(self):
        ev = self.full[SCOPES][0]
        day = period_boundary(CUT, "1d")
        shift = day - DAILY_END

        def aligned(bars):
            return [replace(bar, start=bar.start + shift, end=bar.end + shift) for bar in bars]

        series = {market: {"1d": aligned(periods["1d"])} for market, periods in model_series().items()}
        flat = {"1d": aligned(daily_bars([0] * 97))}
        matrices = [common_matrix(data, day, 30) for data in (
            series, {**series, ETH: flat}, {**series, BENCHMARK: flat}, dict.fromkeys(series, flat), {},
        )]
        self.assertEqual([matrix["estado"] for matrix in matrices],
                         ["CALCULADO", "PARCIAL", "PARCIAL", "PARCIAL", "DADOS_INSUFICIENTES"])
        self.assertEqual(matrices[2]["beta_btc"], [None] * 4)
        self.assertEqual(matrices[3]["covariancia_diaria"], [[0] * 4 for _ in range(4)])
        asset, btc = series[ETH]["1d"], series[BENCHMARK]["1d"]
        extrapolated = aligned(daily_bars(btc_returns(96) + [.02]))
        residuals = [daily_residual(asset, base, ETH, day) for base in (btc, extrapolated, flat["1d"], [])]
        self.assertEqual([row["estado"] for row in residuals],
                         ["CALCULADO", "EXTRAPOLACAO", "INCONCLUSIVO", "DADOS_INSUFICIENTES"])
        for index, matrix in enumerate(matrices):
            residual = residuals[index % len(residuals)]

            def use_producer(model):
                model["matrizes"]["30d"] = matrix
                model["residuais"]["ETH"] = residual

            with self.subTest(matrix=index, residual=residual["estado"]):
                changed = bind_model(ev, use_producer)
                inputs = delivery.plan_mode("PULSE", changed, NEW_CUT, SETTINGS, ENGINE, 43, p04_scopes=SCOPES)[2]
                model = inputs["p04_reference"]
                self.assertEqual(model["publica"]["estado"], "REFERENCIA_FULL")
                self.assertEqual(model["publica"]["estados_matrizes"]["30d"], matrix["estado"])
                self.assertEqual(model["publica"]["estados_residuais"]["ETH"], residual["estado"])
                self.assertEqual(model["matrizes"]["30d"], matrix)

    def test_pulse_invalid_candles_missing_window_and_size_gate(self):
        evidence = self.full[SCOPES][0]
        def invalid(bars):
            return bars[:-1] + [replace(bars[-1], taker_buy_base=bars[-1].volume + 1)]
        source = P04Market({(ETH, "1h"): invalid, (ETH, "4h"): lambda bars: bars[:-3] + bars[-2:]})
        with TemporaryDirectory() as tmp, analytic_world(NEW_CUT) as (calls, _):
            path = Path(tmp)
            run_delivery(path, NEW_CUT, "PULSE", source, calls, scopes=SCOPES, evidence=evidence)
            periods = read(path, "pulso_privado.json")["tecnico"]["mercados"][ETH]["periodos"]
            self.assertEqual(periods["1h"]["avwap"]["slots"]["ruptura_altista_1h"]["estado"], "DADOS_INVALIDOS")
            self.assertEqual(periods["4h"]["avwap"]["slots"]["topo_4h"]["estado"], "DADOS_INSUFICIENTES")
        with TemporaryDirectory() as tmp, analytic_world(NEW_CUT) as (calls, _), patch.object(delivery, "MAX_PULSE_BYTES", 1):
            path = Path(tmp)
            self.assertEqual(run_delivery(path, NEW_CUT, "AUTO", P04Market(), calls, scopes=SCOPES, evidence=evidence)[1], 1)
            pulse = read(path, "pulso_privado.json")
            self.assertIsNone(pulse["tecnico"])
            self.assertEqual(pulse["motivo"], "TAMANHO_PULSO_EXCEDIDO")
            self.assertEqual(pulse["carteira_simulada"], book(NEW_CUT))
            calls["portfolio"].assert_called_once_with(NEW_CUT)
            calls["build_report"].assert_not_called()

    def test_full_existing_schema_if_validator_available(self):
        try:
            from jsonschema import validate
        except ImportError:
            self.skipTest("jsonschema ausente; schema formal não executado")
        schema = Path(__file__).resolve().parents[1] / "schemas" / "radar.schema.json"
        validate(json.loads(self.full[SCOPES][0].radar_raw), json.loads(schema.read_bytes()))
