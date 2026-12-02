import json
import unittest
from copy import deepcopy
from dataclasses import replace
from math import fsum, isclose, sqrt
from pathlib import Path
from statistics import variance
from unittest.mock import Mock, patch

from crypto_radar import beta
from crypto_radar.analysis import Settings
from crypto_radar.avwap import anchored_slots, context_size
from crypto_radar.dependence_extra import analyze_extra, common_matrix, daily_residual, exact_window, portfolio_diagnostic
from crypto_radar.indicators import atr_wilder
from crypto_radar.kraken import FUNDING, SYMBOLS, TICKERS, collect_kraken
from crypto_radar.market import BITSTAMP, BITSTAMP_OHLC, DAY, PERIODS, SPOT_KLINES, Candle, MarketError, period_boundary, timestamp, utc_text
from crypto_radar.premium import mark_index
from crypto_radar.report import build_pulse, build_report, summarize
from crypto_radar.report_quality import derivatives_status
from crypto_radar.rotation import ASSETS
from crypto_radar.structure import Pivot, price_pivots, swing_structure


AS_OF = timestamp("2030-01-02T12:00:00Z")
DAILY_END = period_boundary(AS_OF, "1d")
BTC, ETH, PENDLE, FET = ASSETS.values()
SETTINGS = Settings()
SYMBOL = SYMBOLS["BTC"]
SERVER_TIME = "2030-01-02T12:00:00.250Z"
SERVER_EPOCH = AS_OF + 0.25
TICKER = {"symbol": SYMBOL, "tag": "perpetual", "suspended": False, "markPrice": "100.2", "indexPrice": 100}


def quote_bar(start, period, price=100, volume=1, closed=True):
    return Candle(start, start + PERIODS[period], price, price + 1, price - 1, price,
                  volume, closed, price * volume)


def before(end, period, count):
    step = PERIODS[period]
    return [quote_bar(end - i * step, period) for i in range(count, 0, -1)]


def event(at, *, resolution=None, kind="BOS", market=BTC, direction="altista"):
    return {"id": f"{market}/1h/estrutura/topo/{at - 3600}/{at}", "direcao": direction,
            "tipo": kind, "ocorrido_em_utc": utc_text(at), "confirmado_em_utc": utc_text(at + 3600),
            "acompanhamento": {"estado": "INVALIDADO" if resolution else "EM FORMAÇÃO",
                               "resolvido_em_utc": utc_text(resolution) if resolution else None}}


def daily_bars(returns, first=100):
    price = first
    start = DAILY_END - (len(returns) + 1) * DAY
    bars = [quote_bar(start, "1d", price)]
    for value in returns:
        start += DAY
        price *= 1 + value
        bars.append(quote_bar(start, "1d", price))
    return bars


def btc_returns(count):
    return [0.01 if i % 2 == 0 else -0.01 for i in range(count)]


def model_series():
    x = btc_returns(97)
    return {market: {"1d": daily_bars([weight * value for value in x])}
            for market, weight in zip(ASSETS.values(), (1, 2, -1, 0.5))}


def diagnostic_book():
    return {"versao": 2, "estado_dados": "ATUALIZADO", "referencia_utc": utc_text(AS_OF),
            "caixa_usd": 700, "patrimonio_usd": 1000, "exposicao_usd": 300,
            "posicoes": {market: {"quantidade": 1} for market in (ETH, PENDLE, FET)},
            "marcacoes_usd": {market: 100 for market in (ETH, PENDLE, FET)}}


def kraken_response(url, query):
    if url == TICKERS:
        return {"result": "success", "serverTime": SERVER_TIME,
                "tickers": [{**TICKER, "symbol": symbol, "openInterest": 10} for symbol in SYMBOLS.values()]}
    if url == FUNDING:
        return {"result": "success", "rates": []}
    return {"result": {"timestamp": [], "data": []}}


class FullMarket:
    def candles(self, market, period, history, as_of, include_open=True):
        if period == "1M":
            return [Candle(period_boundary(as_of, period, offset), period_boundary(as_of, period, offset + 1),
                           100, 101, 99, 100, 1, offset < 0, 100)
                    for offset in range(-history, int(include_open))]
        end, step = period_boundary(as_of, period), PERIODS[period]
        if period == "1d":
            weight = {BTC: 1, ETH: 2, PENDLE: -1, FET: 0.5, BITSTAMP: 1}[market]
            return daily_bars([weight * value for value in btc_returns(history - 1)]) + (
                [quote_bar(end, period, closed=False)] if include_open else [])
        return [quote_bar(end + i * step, period, 100 + 0.1 * i + 5 * (i % 5 == 0), 1, i < 0)
                for i in range(-history, int(include_open))]


class AnalyticsAssertions(unittest.TestCase):
    def near(self, actual, expected):
        self.assertTrue(isclose(actual, expected, rel_tol=1e-9, abs_tol=1e-9), (actual, expected))


class AnchoredVwapTests(AnalyticsAssertions):
    def avwap(self, bars, events=(), *, pivots=(), cut=AS_OF, period="1h", source=SPOT_KLINES, market=BTC):
        return anchored_slots(bars, market, source, period, cut, SETTINGS, pivots, events)["slots"]

    def test_weighted_quote_math_and_same_anchor_crossing(self):
        end, step = AS_OF, PERIODS["1h"]
        bars = before(end, "1h", 90)
        first = end - 3 * step
        bars[-3:] = [quote_bar(first + i * step, "1h", p, q) for i, (p, q) in enumerate(((100, 10), (110, 30), (120, 10)))]
        row = self.avwap(bars, [event(first)])["ruptura_altista_1h"]
        self.assertEqual(row["estado"], "CALCULADO")
        self.assertEqual((row["candles_validos"], row["volume_base_total"], row["volume_cotacao_total"]), (3, 50, 5500))
        self.near(row["valor"], 110)
        self.near(row["inclinacao_pct_1bar"], 100 * (110 / 107.5 - 1))
        self.near(row["distancia_pct"], 100 * (120 / 110 - 1))
        second = end - 2 * step
        bars[-2:] = [quote_bar(second, "1h", 100, 1), quote_bar(second + step, "1h", 120, 9)]
        row = self.avwap(bars, [event(second)])["ruptura_altista_1h"]
        self.near(row["valor"], 118)
        self.assertEqual(row["cruzamento"], "ACIMA")
        row = self.avwap(bars, [event(second), event(end - step)])["ruptura_altista_1h"]
        self.assertIsNone(row["cruzamento"])
        self.assertIsNone(row["inclinacao_pct_1bar"])

    def test_pivot_is_causal_and_first_publication_has_no_slope(self):
        step = PERIODS["4h"]
        bars = before(AS_OF, "4h", 80)
        start = AS_OF - 3 * step
        pivot = Pivot(len(bars) - 3, start, 99, "fundo", AS_OF)
        early = self.avwap(bars, pivots=[pivot], cut=AS_OF - step, period="4h")["fundo_4h"]
        self.assertEqual(early["estado"], "SEM_ANCORA")
        row = self.avwap(bars, pivots=[pivot], period="4h")["fundo_4h"]
        self.assertEqual(row["known_at_utc"], utc_text(AS_OF))
        self.assertEqual(row["valor"], 100)
        self.assertIsNone(row["inclinacao_pct_1bar"])
        older = Pivot(0, start - step, 99, "fundo", AS_OF - step)
        row = self.avwap(bars, pivots=[older, replace(pivot, confirmed_at=AS_OF - step)], period="4h")["fundo_4h"]
        self.assertEqual(row["estado"], "DADOS_INVALIDOS")
        expired = Pivot(0, AS_OF - (SETTINGS.janela_pivos + 1) * step, 99, "fundo", AS_OF - 59 * step)
        self.assertEqual(self.avwap(bars, pivots=[expired], period="4h")["fundo_4h"]["estado"], "SEM_ANCORA")

    def test_invalidated_event_preserves_anchor_and_no_future_resolution(self):
        bars = before(AS_OF, "1h", 90)
        start = AS_OF - 2 * 3600
        old = self.avwap(bars, [event(start)], cut=AS_OF - 3600)["ruptura_altista_1h"]
        self.assertIsNone(old["cruzamento"])
        current = self.avwap(bars, [event(start, resolution=AS_OF)])["ruptura_altista_1h"]
        self.assertEqual(current["id_ancora"], old["id_ancora"])
        self.assertEqual(current["estado_ruptura"], "INVALIDADO")
        self.assertEqual(self.avwap(bars, [event(start, resolution=AS_OF + 3600)])["ruptura_altista_1h"]["estado"], "DADOS_INVALIDOS")
        self.assertEqual(self.avwap(bars, [event(start - 3600), event(start, market=FET)])["ruptura_altista_1h"]["estado"], "DADOS_INVALIDOS")
        self.assertEqual(self.avwap(bars, [event(start, direction="baixista"), event(start, kind="PAVIO")])[
            "ruptura_altista_1h"]["estado"], "SEM_ANCORA")

    def test_volume_time_and_source_failures(self):
        bars = before(AS_OF, "1h", 90)
        anchor = [event(AS_OF - 3600)]
        for mutation, reason in (({"volume": 0, "volume_quote": 0}, "ZERO_VOLUME"),
                                 ({"volume_quote": None}, "SEM_VOLUME_COTACAO"),
                                 ({"volume_quote": 0}, "DADOS_INVALIDOS"),
                                 ({"volume_quote": 105}, "DADOS_INVALIDOS"),
                                 ({"volume_quote": float("nan")}, "DADOS_INVALIDOS"),
                                 ({"closed": False}, "DADOS_INVALIDOS"),
                                 ({"end": AS_OF + 1}, "DADOS_INVALIDOS")):
            with self.subTest(mutation=mutation):
                row = self.avwap(bars[:-1] + [replace(bars[-1], **mutation)], anchor)["ruptura_altista_1h"]
                self.assertEqual(row["estado"], reason)
                self.assertIsNone(row["valor"])
        for rows, reason in ((bars[:-1], "DADOS_ATRASADOS"), (bars[:-2] + bars[-1:], "DADOS_INSUFICIENTES"),
                             (bars + bars[-1:], "DADOS_INVALIDOS")):
            self.assertEqual(self.avwap(rows, anchor)["ruptura_altista_1h"]["estado"], reason)
        self.assertEqual(self.avwap(bars, anchor, source="outra")["ruptura_altista_1h"]["estado"], "DADOS_INVALIDOS")
        self.assertEqual(self.avwap(bars, anchor, market=BITSTAMP, source=BITSTAMP_OHLC)[
            "ruptura_altista_1h"]["estado"], "SEM_VOLUME_COTACAO")
        future = quote_bar(AS_OF, "1h", 200, closed=False)
        self.assertEqual(self.avwap(bars, anchor), self.avwap(bars + [future], anchor))
        now_only = before(AS_OF, "1h", context_size(SETTINGS, "1h"))
        row = self.avwap(now_only, [event(AS_OF - 7200)])["ruptura_altista_1h"]
        self.assertEqual(row["estado"], "CALCULADO")
        self.assertIsNone(row["inclinacao_pct_1bar"])

    def test_event_sink_complete_copied_and_structure_prefix_causal(self):
        bars = before(AS_OF, "1h", 90)
        step = 3600
        for i in range(23, 85, 10):
            start = bars[i].start
            bars[i] = quote_bar(start, "1h", 80 - i / 5)
            bars[i + 4] = quote_bar(start + 4 * step, "1h", 72 - i / 5)
        bars[-7] = quote_bar(bars[-7].start, "1h", 150)
        bars[-5] = quote_bar(bars[-5].start, "1h", 60)

        def structure(rows, sink=None, *, detailed=False):
            return swing_structure(rows, list(price_pivots(rows, 2)), atr_wilder(rows), BTC, "1h",
                                   detailed=detailed, events_out=sink)

        sink = []
        before_bars = bars[:]
        ordinary = structure(bars)
        self.assertEqual(ordinary, structure(bars, sink))
        detailed = structure(bars, detailed=True)
        self.assertEqual(detailed["eventos"], sink)
        self.assertEqual(ordinary["eventos"], sink[-5:])
        self.assertTrue(sink)
        sink[-1]["acompanhamento"].clear()
        self.assertEqual(bars, before_bars)
        self.assertTrue(ordinary["eventos"][-1]["acompanhamento"])
        cut, prefix = AS_OF - 6 * step, bars[:-6]
        past = []
        structure(prefix, past)
        truncated = [bar for bar in bars if bar.end <= cut]
        same_past = []
        structure(truncated, same_past)
        self.assertEqual(self.avwap(prefix, past, cut=cut), self.avwap(truncated, same_past, cut=cut))
        # An older bullish event remains eligible even if five later bearish events fill the report excerpt.
        events = [event(AS_OF - 7 * step)] + [event(AS_OF - i * step, direction="baixista") for i in range(5, 0, -1)]
        self.assertEqual(self.avwap(bars, events[-5:])["ruptura_altista_1h"]["estado"], "SEM_ANCORA")
        self.assertEqual(self.avwap(bars, events)["ruptura_altista_1h"]["estado"], "CALCULADO")


class DependenceTests(AnalyticsAssertions):
    def test_exact_window_priority_alignment_and_finiteness(self):
        bars = before(AS_OF, "1h", 4)
        for bad, state in (([], "DADOS_INSUFICIENTES"), (bars[:-1], "DADOS_ATRASADOS"),
                           (bars[1:], "DADOS_INSUFICIENTES"), (bars[:1] + bars[2:], "DADOS_INSUFICIENTES"),
                           (bars[:-1] + bars[:1], "DADOS_INVALIDOS"), (bars[::-1], "DADOS_INVALIDOS"),
                           (bars[:1] + [replace(bars[1], start=bars[1].start + 1)] + bars[2:], "DADOS_INVALIDOS"),
                           (bars[:-1] + [replace(bars[-1], open=True, low=1)], "DADOS_INVALIDOS"),
                           (bars[:-1] + [replace(bars[-1], closed=1)], "DADOS_INVALIDOS")):
            with self.subTest(state=state, bad=bad):
                actual, _, window = exact_window(bad, "1h", AS_OF, 4)
                self.assertEqual((actual, window), (state, []))
        self.assertEqual(exact_window(bars + [quote_bar(AS_OF, "1h", closed=False)], "1h", AS_OF, 4),
                         ("CALCULADO", None, bars))
        self.assertEqual(exact_window(bars, "1h", AS_OF, True)[0], "DADOS_INVALIDOS")

    def test_residual_training_causal_and_scale_invariant(self):
        x = btc_returns(97)
        y = [0.001 + 1.8 * r + (0.002 if i >= 90 else 0) for i, r in enumerate(x)]
        bars, basis = daily_bars(y), daily_bars(x)
        with patch("crypto_radar.dependence_extra.beta.regression", wraps=beta.regression) as fit:
            out = daily_residual(bars, basis, ETH, AS_OF)
        self.assertEqual(fit.call_count, 1)
        self.assertTrue(fit.call_args.kwargs["hac"])
        self.assertEqual(out["estado"], "CALCULADO")
        self.assertTrue(out["elegivel_r1"])
        self.near(out["regressao"]["beta"], 1.8)
        self.near(out["regressao"]["intercepto_pct"], 0.1)
        self.near(out["residual_7d_pp"], 1.4)
        self.near(out["relativa_7d_pct"], 100 * ((bars[-1].close / bars[90].close) / (basis[-1].close / basis[90].close) - 1))
        changed = daily_residual(daily_bars(y[:90] + [v + 0.003 for v in y[90:]]), basis, ETH, AS_OF)
        self.assertEqual(changed["regressao"], out["regressao"])
        self.near(changed["residual_7d_pp"], 3.5)
        scaled = daily_residual(daily_bars(y, 1000), daily_bars(x, 250), ETH, AS_OF)
        self.near(scaled["residual_7d_pp"], out["residual_7d_pp"])
        self.assertEqual(out, daily_residual(bars + [quote_bar(DAILY_END, "1d", 200, closed=False)], basis, ETH, AS_OF))
        extrapolated = daily_residual(bars, daily_bars(x[:-1] + [0.02]), ETH, AS_OF)
        self.assertEqual(extrapolated["estado"], "EXTRAPOLACAO")
        self.assertFalse(extrapolated["elegivel_r1"])
        self.assertIsNotNone(extrapolated["residual_7d_pp"])

    def test_residual_rejects_missing_and_degenerate_inputs_before_regression(self):
        basis = daily_bars(btc_returns(97))
        malformed = replace(basis[-1], start=basis[-1].start + 1)
        with patch("crypto_radar.dependence_extra.beta.regression") as fit:
            for asset, btc, status in (
                (basis[1:], basis, "DADOS_INSUFICIENTES"), (basis[:-1], basis, "DADOS_ATRASADOS"),
                (basis[:-2] + basis[-1:], basis[:-2] + basis[-1:], "DADOS_INSUFICIENTES"),
                (basis[:-1] + [malformed], basis, "DADOS_INVALIDOS"), (basis + basis[-1:], basis, "DADOS_INVALIDOS"),
                (basis, daily_bars([0] * 97), "INCONCLUSIVO"),
                (basis, daily_bars([r * 1e-5 for r in btc_returns(97)]), "INCONCLUSIVO"),
            ):
                out = daily_residual(asset, btc, ETH, AS_OF)
                self.assertEqual(out["estado"], status)
                self.assertIsNone(out["residual_7d_pp"])
            fit.assert_not_called()
        with patch("crypto_radar.dependence_extra.beta.regression", return_value={"beta": float("inf"), "intercepto_pct": 0}):
            self.assertEqual(daily_residual(basis, basis, ETH, AS_OF)["estado"], "INCONCLUSIVO")

    def test_matrix_requires_complete_same_market_windows_and_matches_weighted_variance(self):
        series = model_series()
        expected_betas = [1, 2, -1, 0.5]
        for days in (30, 90):
            matrix = common_matrix(series, AS_OF, days)
            self.assertEqual(matrix["estado"], "CALCULADO")
            self.assertEqual(matrix["mercados"], list(ASSETS.values()))
            self.assertEqual(matrix["n"], days)
            cov, pearson = matrix["covariancia_diaria"], matrix["pearson"]
            self.near(cov[0][0], days * 0.01 ** 2 / (days - 1))
            for i, betai in enumerate(expected_betas):
                self.near(matrix["beta_btc"][i], betai)
                for j, betaj in enumerate(expected_betas):
                    self.assertEqual(cov[i][j], cov[j][i])
                    self.near(pearson[i][j], 1 if betai * betaj > 0 else -1)
            w = (0.15, 0.2, 0.4, 0.25)
            value = fsum(wi * cov[i][j] * wj for i, wi in enumerate(w) for j, wj in enumerate(w))
            self.near(value, variance(fsum(wi * bi * r for wi, bi in zip(w, expected_betas)) for r in btc_returns(days)))
        constant = common_matrix({**series, FET: {"1d": daily_bars([0] * 97)}}, AS_OF, 30)
        self.assertEqual(constant["estado"], "PARCIAL")
        self.assertIsNone(constant["pearson"][3][3])
        self.near(constant["covariancia_diaria"][3][3], 0)
        missing = common_matrix({key: value for key, value in series.items() if key != PENDLE}, AS_OF, 30)
        self.assertEqual(missing["estado"], "DADOS_INSUFICIENTES")
        self.assertIn(PENDLE, missing["motivo"])
        self.assertIsNone(missing["covariancia_diaria"])
        self.assertEqual(analyze_extra(series, AS_OF)["residuais"].keys(), {"ETH", "PENDLE", "FET"})

    def test_portfolio_weights_proxy_cash_and_validation(self):
        matrix = common_matrix(model_series(), AS_OF, 30)
        book = diagnostic_book()
        before_inputs = deepcopy((matrix, book))
        result = portfolio_diagnostic(matrix, book, validated=True, as_of=AS_OF)
        self.assertEqual(result["estado"], "CALCULADO")
        self.near(result["peso_caixa"], 0.7)
        self.assertEqual(result["pesos_por_mercado"], dict(zip(ASSETS.values(), (0, 0.1, 0.1, 0.1))))
        self.near(result["beta_carteira"], 0.15)
        self.near(result["volatilidade_diaria_pct"], 100 * 0.15 * sqrt(30 * 0.01 ** 2 / 29))
        cash = portfolio_diagnostic(None, {**book, "posicoes": {}, "caixa_usd": 1000, "exposicao_usd": 0}, validated=True, as_of=AS_OF)
        self.assertEqual((cash["beta_carteira"], cash["volatilidade_diaria_pct"], cash["peso_caixa"]), (0, 0, 1))
        proxy = portfolio_diagnostic(matrix, {**book, "posicoes": {BITSTAMP: {"quantidade": 3}},
                                             "marcacoes_usd": {BITSTAMP: 100}}, validated=True, as_of=AS_OF)
        self.assertTrue(proxy["proxy_btc_usd"])
        self.near(proxy["pesos_por_mercado"][BTC], 0.3)
        for invalid, validated in ((book, False), ({**book, "estado_dados": "ATRASADO"}, True),
                                   ({**book, "referencia_utc": utc_text(AS_OF - 60)}, True),
                                   ({**book, "marcacoes_usd": {}}, True), ({**book, "exposicao_usd": 299}, True),
                                   ({**book, "posicoes": {"BITSTAMP:ETHUSD": {"quantidade": 3}}}, True)):
            self.assertIsNone(portfolio_diagnostic(matrix, invalid, validated=validated, as_of=AS_OF)["beta_carteira"])
        for broken in ({**matrix, "mercados": matrix["mercados"][::-1]}, {**matrix, "n": 20},
                       {**matrix, "fim_utc": utc_text(DAILY_END - DAY)}, {**matrix, "covariancia_diaria": [[1]]}):
            self.assertEqual(portfolio_diagnostic(broken, book, validated=True, as_of=AS_OF)["estado"], "DADOS_INVALIDOS")
        asymmetric = deepcopy(matrix)
        asymmetric["covariancia_diaria"][0][1] = 0
        self.assertEqual(portfolio_diagnostic(asymmetric, book, validated=True, as_of=AS_OF)["estado"], "DADOS_INVALIDOS")
        negative = {**matrix, "covariancia_diaria": [[0 if i == j else -1 for j in range(4)] for i in range(4)]}
        self.assertEqual(portfolio_diagnostic(negative, book, validated=True, as_of=AS_OF)["estado"], "DADOS_INVALIDOS")
        partial = portfolio_diagnostic({**matrix, "beta_btc": [1, None, -1, 0.5]}, book, validated=True, as_of=AS_OF)
        self.assertEqual(partial["estado"], "PARCIAL")
        self.assertIsNone(partial["beta_carteira"])
        self.assertIsNotNone(partial["volatilidade_diaria_pct"])
        self.assertEqual((matrix, book), before_inputs)


class PremiumAndIntegrationTests(AnalyticsAssertions):
    def test_premium_signed_values_fractions_and_age_boundaries(self):
        for price, expected in ((100.2, 20), (99.8, -20), (100, 0)):
            row = mark_index({**TICKER, "markPrice": price}, SYMBOL, SERVER_TIME, SERVER_EPOCH + 0.5, AS_OF)
            self.assertEqual(row["estado"], "CALCULADO")
            self.near(row["premium_mark_index_bps"], expected)
            self.near(row["premium_mark_index_pct"], expected / 100)
            self.assertEqual(row["server_time_utc"], "2030-01-02T12:00:00.250000Z")
            self.assertEqual(row["conhecido_em_utc"], "2030-01-02T12:00:00.750000Z")
            self.assertEqual(row["idade_segundos"], 0.5)
            self.assertTrue(row["snapshot_posterior_ao_corte"])
            self.assertFalse({"markPrice", "indexPrice"} & row.keys())
        for age, state in ((120, "CALCULADO"), (120.001, "DADOS_ATRASADOS"),
                           (-5, "CALCULADO"), (-5.001, "DADOS_INVALIDOS")):
            self.assertEqual(mark_index(TICKER, SYMBOL, SERVER_TIME, SERVER_EPOCH + age, AS_OF + 120)["estado"], state)
        fractional = mark_index(TICKER, SYMBOL, SERVER_TIME.replace(".250", ".2501"), SERVER_EPOCH, AS_OF + 1)
        self.near(fractional["idade_segundos"], -0.0001)
        self.assertFalse(fractional["snapshot_posterior_ao_corte"])

    def test_premium_requires_exact_contract_and_valid_prices(self):
        for changes, status in [
            ({"indexPrice": None}, "DADOS_INSUFICIENTES"), ({"indexPrice": 0}, "DADOS_INVALIDOS"),
            ({"indexPrice": -1}, "DADOS_INVALIDOS"), ({"indexPrice": "NaN"}, "DADOS_INVALIDOS"),
            ({"indexPrice": True}, "DADOS_INVALIDOS"), ({"symbol": SYMBOLS["ETH"]}, "DADOS_INVALIDOS"),
            ({"tag": "spot"}, "DADOS_INVALIDOS"), ({"suspended": None}, "DADOS_INSUFICIENTES"),
            ({"suspended": True}, "FONTE_INDISPONIVEL"),
        ]:
            row = mark_index({**TICKER, **changes}, SYMBOL, SERVER_TIME, SERVER_EPOCH, AS_OF)
            self.assertEqual(row["estado"], status)
            self.assertIsNone(row["premium_mark_index_bps"])
        self.assertEqual(mark_index(TICKER, SYMBOL, SERVER_TIME.replace("Z", "+01:00"), SERVER_EPOCH, AS_OF)[
            "estado"], "DADOS_INVALIDOS")

    @patch("crypto_radar.kraken.time", return_value=SERVER_EPOCH)
    def test_kraken_opt_in_keeps_calls_and_legacy_status(self, clock):
        legacy_request, opt_request = Mock(side_effect=kraken_response), Mock(side_effect=kraken_response)
        legacy = collect_kraken(AS_OF, legacy_request, directional=False)
        opt = collect_kraken(AS_OF, opt_request, directional=False, p04=True)
        self.assertEqual(legacy_request.call_count, opt_request.call_count)
        self.assertEqual(opt_request.call_args_list[0].args[0], TICKERS)
        self.assertEqual(clock.call_count, 2 * len(SYMBOLS) + 1)
        self.assertEqual(derivatives_status(legacy), derivatives_status(opt))
        premium = opt.pop("premium_mark_index")
        self.assertEqual(opt, legacy)
        self.assertEqual(premium.keys(), set(SYMBOLS.values()))
        self.assertTrue(all(row["estado"] == "CALCULADO" for row in premium.values()))
        self.assertNotIn("premium_mark_index", json.dumps(derivatives_status(legacy)))

    @patch("crypto_radar.kraken.time", return_value=SERVER_EPOCH)
    def test_kraken_bad_payload_duplicate_or_unavailable_request(self, _clock):
        def duplicated(url, query):
            value = kraken_response(url, query)
            if url == TICKERS:
                value["tickers"].append({**TICKER, "tag": "spot"})
            return value

        opt = collect_kraken(AS_OF, duplicated, directional=False, p04=True)
        self.assertEqual(opt["premium_mark_index"][SYMBOL]["estado"], "DADOS_INVALIDOS")
        self.assertEqual(opt["premium_mark_index"][SYMBOLS["ETH"]]["estado"], "CALCULADO")
        for source, status in ((Mock(return_value={"result": "error"}), "DADOS_INVALIDOS"),
                               (Mock(side_effect=MarketError("fixture")), "FONTE_INDISPONIVEL")):
            output = collect_kraken(AS_OF, source, p04=True)
            self.assertEqual(set(output["premium_mark_index"]), set(SYMBOLS.values()))
            self.assertTrue(all(row["estado"] == status for row in output["premium_mark_index"].values()))
        with patch("crypto_radar.kraken.get_json") as network:
            with self.assertRaises(ValueError):
                collect_kraken(AS_OF, p04=True)
            network.assert_not_called()

    def test_report_rejects_non_memory_modes_before_collection(self):
        client = Mock()
        premium = {"premium_mark_index": {}}
        for kwargs in ({"public": True, "p04": True}, {"include_history": True, "p04": True},
                       {"archive_dir": Path("fixture"), "p04": True}, {"derivatives": premium},
                       {"derivatives": premium, "public": True}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                build_report(client, AS_OF, SETTINGS, **kwargs)
        self.assertEqual(client.mock_calls, [])

    def test_report_additive_and_pulse_ignores_p04(self):
        derivatives = {"estado": "INCONCLUSIVO"}
        opt_derivatives = {**derivatives, "premium_mark_index": {SYMBOL: mark_index(TICKER, SYMBOL, SERVER_TIME, SERVER_EPOCH, AS_OF)}}
        before_derivatives = deepcopy(opt_derivatives)
        pulse = build_pulse(FullMarket(), AS_OF, SETTINGS)
        legacy = build_report(FullMarket(), AS_OF, SETTINGS, derivatives=deepcopy(derivatives))
        opt = build_report(FullMarket(), AS_OF, SETTINGS, derivatives=opt_derivatives, p04=True)
        self.assertEqual(opt_derivatives, before_derivatives)
        self.assertIsNot(opt["derivativos"], opt_derivatives)
        self.assertEqual(build_pulse(FullMarket(), AS_OF, SETTINGS), pulse)
        self.assertNotIn("avwap", json.dumps(pulse))
        self.assertEqual(opt["rotacao_mercado"]["analitica_p04"]["matrizes"]["30d"]["estado"], "CALCULADO")
        json.dumps(opt, allow_nan=False)
        for instrument in opt["mercados"].values():
            self.assertEqual([period for period, row in instrument["periodos"].items() if "avwap" in row], ["1h", "4h"])
            for row in instrument["periodos"].values():
                row.pop("avwap", None)
        opt["rotacao_mercado"].pop("analitica_p04")
        opt["derivativos"].pop("premium_mark_index")
        self.assertEqual(opt, legacy)

    def test_report_schema_or_required_fields_when_validator_unavailable(self):
        report = build_report(FullMarket(), AS_OF, SETTINGS, p04=True)
        path = Path(__file__).resolve().parents[1] / "schemas" / "radar.schema.json"
        schema = json.loads(path.read_text(encoding="utf-8"))
        self.assertTrue(set(schema["required"]).issubset(report))
        self.assertTrue(set(schema["properties"]["rotacao_mercado"]["required"]).issubset(report["rotacao_mercado"]))
        json.dumps(report, ensure_ascii=False, allow_nan=False).encode("utf-8")
        try:
            from jsonschema import Draft202012Validator
        except ImportError:
            self.skipTest("jsonschema ausente; campos obrigatórios e serialização conferidos")
        Draft202012Validator(schema).validate(report)

    def test_report_checks_raw_window_and_structural_prefix(self):
        bars = before(AS_OF, "1h", 90)
        duplicate = bars[:40] + bars[39:]
        malformed_prefix = [replace(bars[0], start=bars[0].start + 1)] + bars[1:]
        future_false_closed = bars + [quote_bar(AS_OF, "1h")]
        for invalid in (duplicate, malformed_prefix, future_false_closed):
            row, returned = summarize(invalid, BTC, "1h", AS_OF, SETTINGS, None, p04=True)
            legacy, closed = summarize(invalid, BTC, "1h", AS_OF, SETTINGS, None)
            self.assertEqual(row.pop("avwap")["slots"]["ruptura_altista_1h"]["estado"], "DADOS_INVALIDOS")
            self.assertEqual((row, returned), (legacy, closed))

    def test_report_does_not_fill_or_clean_daily_inputs_for_p04(self):
        class DailyDefects(FullMarket):
            def candles(self, market, period, history, as_of, include_open=True):
                bars = super().candles(market, period, history, as_of, include_open)
                if period == "1d" and market == ETH:
                    return bars[:-40] + bars[-41:]
                if period == "1d" and market == PENDLE:
                    return bars[:-2]
                return bars

        with self.assertLogs("crypto_radar.report", level="WARNING"):
            report = build_report(DailyDefects(), AS_OF, SETTINGS, p04=True)
        self.assertEqual(report["mercados"][ETH]["periodos"]["1d"]["situacao"], "atualizado")
        self.assertEqual(report["mercados"][PENDLE]["periodos"]["1d"]["situacao"], "atrasado")
        extra = report["rotacao_mercado"]["analitica_p04"]
        self.assertEqual(extra["residuais"]["ETH"]["estado"], "DADOS_INVALIDOS")
        self.assertEqual(extra["residuais"]["PENDLE"]["estado"], "DADOS_INSUFICIENTES")
        self.assertIsNone(extra["matrizes"]["90d"]["covariancia_diaria"])
