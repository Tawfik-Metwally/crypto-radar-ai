import unittest
from copy import deepcopy
from dataclasses import replace
from math import isclose

from crypto_radar.market import BITSTAMP, Candle, timestamp, utc_text
from crypto_radar.paper import start_book
from crypto_radar.paper_execution import evaluate_market_v2, validate_market_v2
from crypto_radar.paper_integrity import canonical, sha256_bytes, validate_checkpoint, validate_transition
from crypto_radar.paper_portfolio import advance, validate_instruction
from crypto_radar.providers.portfolio_spot import FX, MARKETS, PREFERRED_MARKETS


START = timestamp("2030-01-01T12:00:00Z")
ENTRY = START + 60
ETH = "BINANCE:ETHUSDT"
PENDLE = "BINANCE:PENDLEUSDT"
INITIAL = {"id": "inicial-sintetica", "lado": "COMPRA_SPOT", "mercado": BITSTAMP, "justificativa": "Fixture",
           "entrada_utc": utc_text(START), "entrada_usd": 100, "alocado_usd": 2000, "taxa_pct": 0,
           "stop_usd": 90, "alvo_inicial_usd": 110, "alvo_estendido_usd": 120}
ACCOUNT = {"capital_inicial_usd": 10000, "decisao": INITIAL}


def order(market=BITSTAMP, minute=ENTRY, *, token="compra-v2", **overrides):
    quote = "usd" if market == BITSTAMP else "usdt"
    return {"id": token, "lado": "COMPRA_SPOT", "mercado": market, "justificativa": "Fixture V2",
            "execucao": "ABERTURA_1M", "versao_execucao": 2, "entrada_utc": utc_text(minute),
            "alocado_usd": 1000, "taxa_pct": 0.1, "slippage_bps": 10, "risco_max_pct": 1,
            f"entrada_{quote}": 100, f"stop_{quote}": 96, f"alvo_inicial_{quote}": 115,
            f"alvo_estendido_{quote}": 115, f"preco_min_{quote}": 98, f"preco_max_{quote}": 104, **overrides}


def action(side, market, minute, token):
    return {"id": token, "lado": side, "mercado": market, "decidido_utc": utc_text(minute), "justificativa": "Fixture"}


def bar(minute=ENTRY, price=100, *, close=None, low=None, high=None, volume=1000, closed=True):
    final = price if close is None else close
    return Candle(minute, minute + 60, price, max(price, final) * 1.005 if high is None else high,
                  min(price, final) * 0.995 if low is None else low, final, volume, closed)


def checkpoint(*, flat=False):
    decisions = [action("VENDA_SPOT", BITSTAMP, START, "zerar-inicial")] if flat else []
    state = advance(start_book(10000, INITIAL), {BITSTAMP: [bar(START)]}, ENTRY, decisions, MARKETS)
    validate_checkpoint(state, ACCOUNT, decisions, MARKETS)
    return state, decisions


def series(spot=None, fx=None):
    return {BITSTAMP: [bar()], ETH: [spot if spot is not None else bar(price=99.5)],
            FX: [fx if fx is not None else bar(price=0.98, close=1.01)]}


class ExecutionAssertions(unittest.TestCase):
    def near(self, actual, expected):
        self.assertTrue(isclose(actual, expected, rel_tol=1e-9, abs_tol=1e-9), (actual, expected))

    def code(self, expected, fn, *args, **kwargs):
        with self.assertRaisesRegex(ValueError, f"^{expected}$"):
            fn(*args, **kwargs)


class MarketExecutionTests(ExecutionAssertions):
    def evaluate(self, opening, *, equity=10000, volume=1, **fields):
        decision = order(**fields)
        result = evaluate_market_v2(decision, "usd", opening, equity, volume=volume)
        self.assertEqual(decision, order(**fields))
        self.assertEqual(result[0], result[1]["codigo_recusa"])
        return result

    def test_reference_math_and_signed_deviation(self):
        reason, diag = self.evaluate(99.5)
        self.assertIsNone(reason)
        for key, expected in {"preco_candidato_quote": 99.5995, "teto_liquido_quote": 104.33657251839071,
                              "teto_risco_quote": 106.33528967813541, "teto_efetivo_quote": 104,
                              "risco_inicial_usd": 39.0664963177525, "potencial_liquido_pct": 15.2317328603355,
                              "desvio_assinado_pct": -0.4005, "equity_pre_usd": 10000,
                              "risco_inicial_pct": 0.390664963177525}.items():
            self.near(diag[key], expected)
        self.assertIsNone(diag["inicio_candle_utc"])
        self.assertIsNone(diag["confirmado_em_utc"])
        _, tighter = self.evaluate(99.5, risco_max_pct=0.5)
        self.near(tighter["teto_risco_quote"], 100.74458044164038)
        _, at_104 = self.evaluate(104, slippage_bps=0)
        self.near(at_104["potencial_liquido_pct"], 10.3559901636825)

    def test_refusal_precedence_and_inviable_risk(self):
        for opening, options, expected in [
            (104.1, {}, "MARKET_V2_TECH_CAP"),
            (104.5, {"preco_max_usd": 106}, "MARKET_V2_NET"),
            (101, {"risco_max_pct": 0.5}, "MARKET_V2_RISK"),
            (97.99, {"slippage_bps": 100}, "MARKET_V2_FLOOR"),
            (90, {}, "MARKET_V2_FLOOR"),
            (116, {}, "MARKET_V2_GEOMETRY"),
            (116, {"equity": 0}, "MARKET_V2_EQUITY"),
            (116, {"equity": -10, "volume": 0}, "MARKET_V2_NO_TRADES"),
        ]:
            with self.subTest(expected=expected, options=options):
                self.assertEqual(self.evaluate(opening, **options)[0], expected)
        _, below_stop = self.evaluate(90)
        self.assertIsNone(below_stop["risco_inicial_usd"])
        self.assertIsNone(below_stop["risco_inicial_pct"])
        _, no_equity = self.evaluate(99.5, equity=0)
        self.assertIsNone(no_equity["risco_inicial_pct"])
        self.assertIsNone(no_equity["teto_risco_quote"])
        reason, low_risk_cap = self.evaluate(98, risco_max_pct=0.05)
        self.assertLess(low_risk_cap["teto_efetivo_quote"], low_risk_cap["preco_min_quote"])
        self.assertEqual(reason, "MARKET_V2_RISK")

    def test_equality_float_tolerance_and_explicit_zero_costs(self):
        self.assertIsNone(self.evaluate(98)[0])
        self.assertIsNone(self.evaluate(104, slippage_bps=0)[0])
        self.assertEqual(self.evaluate(104 + 1e-11, slippage_bps=0)[0], "MARKET_V2_TECH_CAP")
        pnet = self.evaluate(100)[1]["teto_liquido_quote"]
        self.assertIsNone(self.evaluate(pnet / 1.001, preco_max_usd=106)[0])
        self.assertEqual(self.evaluate((pnet + 1e-8) / 1.001, preco_max_usd=106)[0], "MARKET_V2_NET")
        prisk = self.evaluate(100, risco_max_pct=0.5)[1]["teto_risco_quote"]
        self.assertIsNone(self.evaluate(prisk / 1.001, risco_max_pct=0.5)[0])
        self.assertEqual(self.evaluate((prisk + 1e-8) / 1.001, risco_max_pct=0.5)[0], "MARKET_V2_RISK")
        reason, zero_cost = self.evaluate(100, slippage_bps=0, taxa_pct=0, risco_max_pct=20)
        self.assertIsNone(reason)
        self.assertIsNone(zero_cost["teto_risco_quote"])
        self.near(zero_cost["risco_inicial_usd"], 40)
        self.near(zero_cost["potencial_liquido_pct"], 15)

    def test_invalid_market_data_and_overflow(self):
        for opening, equity, volume in (
            (0, 10000, 1), (True, 10000, 1), (float("inf"), 10000, 1),
            (100, float("nan"), 1), (100, 10000, -1), (100, 10000, True), (100, 10000, float("nan")),
        ):
            self.code("MARKET_V2_DATA", evaluate_market_v2, order(), "usd", opening, equity, volume=volume)
        for fx in (None, 0, -1, True, float("inf")):
            self.code("MARKET_V2_DATA", evaluate_market_v2, order(ETH), "usdt", 100, 10000, volume=1, fx_open=fx)
        self.code("MARKET_V2_DATA", evaluate_market_v2, order(slippage_bps=999), "usd", 1.79e308, 10000, volume=1)
        self.code("MARKET_V2_DATA", evaluate_market_v2, order(alocado_usd=1e-310), "usd", 100, 10000, volume=1)

    def test_schema_invalid_fields_and_canonical_time(self):
        for key in ("preco_min_usd", "preco_max_usd", "slippage_bps", "risco_max_pct", "stop_usd"):
            incomplete = order()
            incomplete.pop(key)
            self.code("MARKET_V2_SCHEMA", validate_market_v2, incomplete, "usd", PREFERRED_MARKETS)
            self.code("MARKET_V2_SCHEMA", validate_instruction, incomplete, MARKETS)
        for fields in ({"versao_execucao": True}, {"versao_execucao": 2.0}, {"versao_execucao": 1},
                       {"limite_desvio_pct": 0.2}, {"preco_min_usdt": 98}, {"entrada_usdt": 100},
                       {"preco_min_usd": float("nan")}, {"alocado_usd": True}, {"taxa_pct": float("inf")},
                       {"slippage_bps": 1000}, {"risco_max_pct": 0}, {"risco_max_pct": 100}, {"execucao": None}):
            self.code("MARKET_V2_SCHEMA", validate_instruction, order(**fields), MARKETS)
        for fields in ({"preco_min_usd": 96}, {"preco_min_usd": 101}, {"preco_max_usd": 115},
                       {"stop_usd": 0}, {"alvo_estendido_usd": 114}):
            self.code("MARKET_V2_LEVELS", validate_instruction, order(**fields), MARKETS)
        for invalid in ("2030-01-01T12:01:00+00:00", "2030-01-01T12:01:00.000Z", "2030-01-01T12:01:01Z",
                        "2030-01-01 12:01:00Z", "2030-02-30T12:01:00Z", 100):
            self.code("MARKET_V2_TIME", validate_instruction, order(entrada_utc=invalid), MARKETS)
        self.code("MARKET_V2_SCHEMA", validate_market_v2, order(ETH), "usd", PREFERRED_MARKETS)
        self.code("MARKET_V2_SCHEMA", validate_instruction, order(ETH, preco_max_usd=104), MARKETS)
        self.code("MARKET_V2_SCHEMA", validate_instruction, {**order(), "mercado": "BITSTAMP:ETHUSD"}, MARKETS)
        self.code("MARKET_V2_SCHEMA", validate_instruction, order(ETH), (BITSTAMP,))
        for side in ("VENDA_SPOT", "ESPERA"):
            self.code("MARKET_V2_SCHEMA", validate_instruction,
                      {**action(side, BITSTAMP, ENTRY, "sem-marcador"), "versao_execucao": 2}, MARKETS)
        self.code("MARKET_V2_SCHEMA", validate_instruction, {**INITIAL, "preco_max_usd": 104}, MARKETS)
        self.assertEqual(validate_instruction(order(nota="Informação livre"), MARKETS), ENTRY)


class PortfolioExecutionTests(ExecutionAssertions):
    def test_volume_in_base_units_limits_entries_without_changing_book(self):
        for market, fx_open in ((BITSTAMP, 1), (ETH, 0.98)):
            state, previous = checkpoint(flat=market == BITSTAMP)
            decision = order(market)
            quantity = decision["alocado_usd"] / (99.5 * 1.001 * fx_open)
            for volume in (quantity * 0.99, quantity * (1 - 1e-13), quantity, quantity * 1.01):
                with self.subTest(market=market, volume=volume):
                    prices = series()
                    prices[market] = [bar(price=99.5, volume=volume)]
                    out = advance(state, prices, ENTRY + 60, [*previous, decision], MARKETS, execution_v2=True)
                    receipt = out["decisoes_processadas"][-1]
                    self.near(receipt["avaliacao_execucao"]["quantidade_candidata_base"], quantity)
                    if volume == quantity * 0.99:
                        control = advance(state, prices, ENTRY + 60, previous, MARKETS)
                        self.assertEqual(receipt["motivo"], "MARKET_V2_VOLUME_INSUFFICIENT")
                        self.assertEqual(receipt["avaliacao_execucao"]["codigo_recusa"], receipt["motivo"])
                        self.assertNotIn("execucao", receipt)
                        for field in ("caixa_usd", "taxas_usd", "posicoes"):
                            self.assertEqual(out[field], control[field])
                    else:
                        self.assertEqual(receipt["estado"], "APLICADA")

    def test_usd_and_usdt_fills_use_only_opening_for_decision(self):
        for market in (BITSTAMP, ETH):
            with self.subTest(market=market):
                state, previous = checkpoint(flat=market == BITSTAMP)
                decision = order(market)
                prior = deepcopy((state, decision))
                prices = series()
                prices[market] = [bar(price=99.5, close=101)]
                out = advance(state, prices, ENTRY + 60, [*previous, decision], MARKETS, execution_v2=True)
                receipt = out["decisoes_processadas"][-1]
                self.assertEqual(receipt["decisao"], decision)
                self.assertEqual(receipt["estado"], "APLICADA")
                diag, fill = receipt["avaliacao_execucao"], receipt["execucao"]
                self.assertIsNone(diag["codigo_recusa"])
                self.assertEqual(diag["inicio_candle_utc"], utc_text(ENTRY))
                self.assertEqual(diag["confirmado_em_utc"], utc_text(ENTRY + 60))
                self.near(diag["equity_pre_usd"], 10000)
                self.near(diag["preco_candidato_quote"], 99.5995)
                self.near(diag["risco_inicial_usd"], fill["risco_ate_stop_usd"])
                self.near(out["caixa_usd"], state["caixa_usd"] - 1001)
                self.near(out["taxas_usd"], state["taxas_usd"] + 1)
                fx = 1 if market == BITSTAMP else 0.98
                self.assertEqual(diag["fx_abertura_usd"], fx)
                self.assertEqual(diag["moeda_cotacao"], "USD" if market == BITSTAMP else "USDT")
                self.near(fill["preco_usd"], 99.5995 * fx)
                self.near(out["posicoes"][market]["quantidade"], 1000 / fill["preco_usd"])
                if market == ETH:
                    self.near(fill["preco_usdt"], 99.5995)
                    self.near(fill["abertura_usdt"], 99.5)
                other_close = {**prices, market: [bar(price=99.5, close=100)]}
                alternate = advance(state, other_close, ENTRY + 60, [*previous, decision], MARKETS, execution_v2=True)
                self.assertEqual(alternate["decisoes_processadas"][-1], receipt)
                self.assertEqual((state, decision), prior)
                validate_checkpoint(out, ACCOUNT, [*previous, decision], MARKETS)
                validate_transition(state, out, ACCOUNT, previous, [*previous, decision], MARKETS)

    def test_refusals_preserve_cash_positions_and_original_reasons(self):
        state, _ = checkpoint()
        control = advance(state, series(), ENTRY + 60, [], MARKETS)
        for market, data, fields, expected, text in (
            (ETH, series(bar(price=105)), {}, "MARKET_V2_TECH_CAP", "MARKET_V2_TECH_CAP"),
            (ETH, series(bar(volume=0)), {}, "MARKET_V2_NO_TRADES", "MARKET_V2_NO_TRADES"),
            (BITSTAMP, series(), {}, "MARKET_V2_DUPLICATE", "Já existe posição aberta nesse mercado."),
            (ETH, series(), {"alocado_usd": 10000, "risco_max_pct": 20}, "MARKET_V2_CASH", "Caixa insuficiente para a alocação e a taxa."),
        ):
            with self.subTest(expected=expected):
                decision = order(market, **fields)
                out = advance(state, data, ENTRY + 60, [decision], MARKETS, execution_v2=True)
                receipt = out["decisoes_processadas"][-1]
                self.assertEqual((receipt["estado"], receipt["motivo"]), ("RECUSADA", text))
                diag = receipt["avaliacao_execucao"]
                self.assertEqual(diag["codigo_recusa"], expected)
                self.assertEqual((diag["preco_min_quote"], diag["preco_max_tecnico_quote"]), (98, 104))
                self.near(diag["desvio_assinado_pct"], 100 * (diag["preco_candidato_quote"] / 100 - 1))
                self.assertNotIn("execucao", receipt)
                for key in ("caixa_usd", "taxas_usd", "posicoes"):
                    self.assertEqual(out[key], control[key])
                validate_checkpoint(out, ACCOUNT, [decision], MARKETS)

    def test_minute_group_waits_for_valid_unique_market_and_fx_candles(self):
        state, _ = checkpoint()
        wait = action("ESPERA", ETH, ENTRY, "observacao")
        legacy = {**INITIAL, "id": "legada", "entrada_utc": utc_text(ENTRY), "mercado": "BITSTAMP:FETUSD"}
        decisions = [wait, legacy, order(ETH), action("VENDA_SPOT", ETH, ENTRY, "venda-posterior")]
        malformed = deepcopy(bar())
        object.__setattr__(malformed, "high", 99)
        duplicate = [bar(), bar(closed=False)]
        for market, invalid in ((FX, []), (ETH, []), (BITSTAMP, []), (FX, duplicate), (ETH, duplicate),
                                (ETH, [bar(closed=False)]), (ETH, [replace(bar(), closed=1)]), (ETH, [malformed]),
                                (ETH, [replace(bar(), end=ENTRY + 61)]), (ETH, [replace(bar(), start=float(ENTRY))])):
            with self.subTest(market=market, invalid=invalid):
                out = advance(state, {**series(), market: invalid}, ENTRY + 60, decisions, MARKETS, execution_v2=True)
                self.assertEqual(out["mercados_com_lacuna"], [market])
                self.assertEqual(out["referencia_utc"], utc_text(ENTRY))
                self.assertEqual(out["decisoes_processadas"], state["decisoes_processadas"])
                self.assertEqual(out["posicoes"], state["posicoes"])
        at_end = advance(state, series(), ENTRY, decisions, MARKETS, execution_v2=True)
        self.assertEqual(at_end, state)
        out = advance(state, series(), ENTRY + 60, decisions, MARKETS, execution_v2=True)
        receipts = out["decisoes_processadas"][1:]
        self.assertEqual([r["decisao"]["id"] for r in receipts], [d["id"] for d in decisions])
        self.assertEqual([r["estado"] for r in receipts], ["REGISTRADA", "APLICADA", "APLICADA", "APLICADA"])
        self.assertNotIn("avaliacao_execucao", receipts[1])
        self.assertNotIn("avaliacao_execucao", receipts[3])
        validate_checkpoint(out, ACCOUNT, decisions, MARKETS)

    def test_pending_flag_future_and_late_execution(self):
        state, _ = checkpoint()
        future = order(ETH, ENTRY + 120)
        for disabled in (False, 1):
            snapshot = deepcopy(state)
            self.code("MARKET_V2_DISABLED", advance, state, series(), ENTRY + 60, [future], MARKETS, execution_v2=disabled)
            self.assertEqual(state, snapshot)
        after = advance(state, series(), ENTRY + 60, [future], MARKETS, execution_v2=True)
        self.assertEqual(after["decisoes_processadas"], state["decisoes_processadas"])
        decision = order(ETH)
        late = advance(after, {}, ENTRY + 60, [decision], MARKETS, execution_v2=True)
        receipt = late["decisoes_processadas"][-1]
        self.assertEqual(receipt["estado"], "RECUSADA")
        self.assertEqual(receipt["motivo"], "A decisão chegou após o fechamento já processado.")
        self.assertNotIn("avaliacao_execucao", receipt)
        self.assertNotIn("execucao", receipt)
        self.assertEqual(advance(late, {}, ENTRY + 60, [decision], MARKETS), late)

    def test_unexpected_conversion_overflow_aborts_the_candidate(self):
        state, _ = checkpoint()
        decisions = [action("ESPERA", ETH, ENTRY, "observar"), order(ETH)]
        prices = series(fx=bar(price=1e307))
        snapshot = deepcopy((state, decisions, prices))
        self.code("MARKET_V2_DATA", advance, state, prices, ENTRY + 60, decisions, MARKETS, execution_v2=True)
        self.assertEqual((state, decisions, prices), snapshot)

    def test_ambiguous_entry_candle_preserves_stop_first(self):
        state, previous = checkpoint(flat=True)
        decision = order()
        prices = {BITSTAMP: [bar(price=100, low=95, high=116)]}
        out = advance(state, prices, ENTRY + 60, [*previous, decision], MARKETS, execution_v2=True)
        self.assertNotIn(BITSTAMP, out["posicoes"])
        closure = out["operacoes_encerradas"][-1]
        self.assertEqual(closure["decisao"], decision)
        self.assertEqual(closure["saida"]["motivo"], "STOP")
        self.assertTrue(closure["saida"]["ambiguidade_intrabar"])
        self.near(closure["saida"]["preco_usd"], 96 * 0.999)
        validate_checkpoint(out, ACCOUNT, [*previous, decision], MARKETS)

    def test_partition_and_gap_recovery_preserve_canonical_checkpoint(self):
        state, _ = checkpoint()
        decisions = [action("ESPERA", ETH, ENTRY, "observar"), order(ETH),
                     action("VENDA_SPOT", ETH, ENTRY + 60, "vender-eth"),
                     order(PENDLE, ENTRY + 60, token="comprar-pendle")]
        prices = {BITSTAMP: [bar(ENTRY + i * 60) for i in range(3)], ETH: [bar(), bar(ENTRY + 60, price=105)],
                  FX: [bar(ENTRY + i * 60, price=1) for i in range(3)],
                  PENDLE: [bar(ENTRY + 60), bar(ENTRY + 120, low=94)]}
        end = ENTRY + 180
        full = advance(state, prices, end, decisions, MARKETS, execution_v2=True)
        partial = advance(state, {}, ENTRY, decisions, MARKETS, execution_v2=True)
        gap = advance(partial, {**prices, FX: prices[FX][1:]}, end, decisions, MARKETS, execution_v2=True)
        self.assertEqual(gap["mercados_com_lacuna"], [FX])
        self.assertEqual(gap["decisoes_processadas"], state["decisoes_processadas"])
        part = gap
        for cut in (ENTRY + 60, ENTRY + 120, end):
            next_state = advance(part, prices, cut, decisions, MARKETS, execution_v2=True)
            validate_transition(part, next_state, ACCOUNT, decisions, decisions, MARKETS)
            part = next_state
        self.assertEqual(canonical(part), canonical(full))
        self.assertEqual(sha256_bytes(canonical(part)), sha256_bytes(canonical(full)))
        self.assertEqual(len(full["decisoes_processadas"]), 5)
        self.assertEqual(len(full["operacoes_encerradas"]), 2)
        before_second_trade = full["decisoes_processadas"][-1]["avaliacao_execucao"]["equity_pre_usd"]
        realized_sale = full["operacoes_encerradas"][0]["realizado_usd"]
        self.near(before_second_trade, 10000 + realized_sale)
        self.assertEqual(advance(full, {}, end, decisions, MARKETS), full)

    def test_default_legacy_deviation_rule_stays_bilateral(self):
        state, _ = checkpoint()
        legacy = order(ETH)
        for key in ("versao_execucao", "preco_min_usdt", "preco_max_usdt"):
            legacy.pop(key)
        legacy["limite_desvio_pct"] = 0.2
        default = advance(state, series(), ENTRY + 60, [legacy], MARKETS)
        self.assertEqual(default, advance(state, series(), ENTRY + 60, [legacy], MARKETS, execution_v2=True))
        receipt = default["decisoes_processadas"][-1]
        self.assertEqual(receipt["motivo"], "Desvio do preço de referência excede o limite aprovado.")
        self.assertNotIn("avaliacao_execucao", receipt)
