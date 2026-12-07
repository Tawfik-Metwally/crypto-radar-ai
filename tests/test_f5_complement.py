"""Independent synthetic fixtures and DEC-226/227 oracles for L6."""

from copy import deepcopy
from datetime import datetime, timezone
from decimal import Context, Decimal, ROUND_HALF_EVEN, getcontext, localcontext
from fractions import Fraction
import json
from math import isclose
import unittest
from unittest.mock import patch

from crypto_radar import f5_complement as subject
from crypto_radar.f5_trades import trade_profile as original_profile
from crypto_radar.indicators import ema as original_ema

D = 86400
MONDAY = 4*D
BTC = "BINANCE:BTCUSDT"
BITSTAMP = "BITSTAMP:BTCUSD"
S, E = 1_800_000_000, 2_700_000_000
CUTS = dict(expected_market=BTC, start_us=S, end_us=E, market_cut_us=E, decision_cut_us=E+2000)
SCOPED = dict(versao=1, escopo="L6_SINTETICO_OFFLINE", autorizacao_operacional=False)
DRAW = dict(peak_close="quote", peak_close_end_s="UTC_S", peak_high="quote", peak_high_end_s="UTC_S",
            drawdown_close_pct="pct", drawdown_high_pct="pct")
DAILY = dict(ema200="quote", ema_distance_pct="pct", ema_slope_5_pct="pct")
CHANNEL = dict(donchian_upper="quote", donchian_lower="quote", donchian_width="quote",
               donchian_position="ratio", donchian_relation="enum")
STREAK = dict(streak_down_count="count", streak_down_censored="flag")
UNITS = {**DAILY, **CHANNEL, **STREAK, **DRAW}
TECH_KEYS = {*SCOPED, "identity", "market_cut_s", "decision_cut_s", "expected_end_s", "tail_count", "tail_start_s",
             "tail_end_s", "tail_stop", "ema_maturidade", "campos"}
PROFILE_KEYS = {*SCOPED, "identidade", "tempo", "estado_nodes", "estado_diagonal", "nodes", "diagonal", "stacked"}
BASIS_KEYS = {*SCOPED, "market", "market_cut_s", "decision_cut_s", "estado", "end_s", "known_at_s", "basis_pct",
              "basis_bps"}


def identity(period, market=BTC):
    if market == BITSTAMP:
        return dict(market=market, source="BITSTAMP_SPOT_OHLC", product="BTC/USD", base="BTC", quote="USD",
                    period=period)
    symbol = market.split(":")[1]
    return dict(market=market, source="BINANCE_SPOT_KLINES", product=symbol, base=symbol[:-4], quote="USDT",
                period=period)


def instant(year, month, day=1):
    return int(datetime(year, month, day, tzinfo=timezone.utc).timestamp())


def tech(period, values, *, highs=None, lows=None, opens=None, market=BTC, boundaries=None):
    values = list(values)
    ident = identity(period, market)
    if boundaries is None:
        start = MONDAY if period == "1w" else D
        width = {"1w": 7*D, "1d": D, "4h": 14400}[period]
        boundaries = [start+i*width for i in range(len(values)+1)]
    candles = []
    for i, close in enumerate(values):
        end = boundaries[i+1]
        candles.append(dict(identity=ident.copy(), start_s=boundaries[i], end_s=end, known_at_s=end+1,
                            closed=True, open=str(opens[i] if opens is not None else close),
                            high=str(highs[i] if highs is not None else close),
                            low=str(lows[i] if lows is not None else close), close=str(close)))
    return dict(identity=ident, rights_use=True, candles=candles)


def technical(data, *, cut=None, decision=None, expected=None):
    if cut is None:
        cut = data["candles"][-1]["end_s"]
    return subject.technical_context(data, expected_identity=data["identity"] if expected is None else expected,
                                     market_cut_s=cut, decision_cut_s=cut+2 if decision is None else decision)


def channel(close=115, length=21, *, flat=False):
    prior = 100 if flat else None
    return tech("4h", [100]*(length-1)+[close], opens=[100]*length,
                highs=[prior or 110]*(length-1)+[max(120, close)],
                lows=[prior or 90]*(length-1)+[90 if close >= 90 else 80])


def canonical(value):
    return json.dumps(value, allow_nan=False, separators=(",", ":"), ensure_ascii=False, sort_keys=True).encode("utf-8")


def oracle_rational(num, den, *, prec=24):
    with localcontext(Context(prec=prec, rounding=ROUND_HALF_EVEN)):
        text = format(Decimal(num) / Decimal(den), "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def fixture_profile(volumes=None, *, buyers=None, sellers=None, first=100, close=None, empty=False):
    """Build one synthetic tape and an independent exact OHLC/volume witness."""
    ident = dict(market=BTC, source="BINANCE_SPOT_AGGTRADES", product="BTCUSDT", base="BTC", quote="USDT")
    k_ident = ident | {"source": "BINANCE_SPOT_KLINES"}
    tick_ident = ident | {"source": "BINANCE_SPOT_EXCHANGE_INFO"}
    if volumes is not None:
        buyers, sellers = volumes, [0]*len(volumes)
    tape = [(str(first+i), str(qty), maker) for maker, amounts in ((False, buyers or ()), (True, sellers or ()))
            for i, qty in enumerate(amounts) if Fraction(qty)]
    tape.sort(key=lambda row: Fraction(row[0]))
    if close is not None:
        i = next(i for i, row in enumerate(tape) if int(Fraction(row[0])) == int(Fraction(close)))
        _, qty, maker = tape.pop(i)
        tape.append((str(close), qty, maker))
    if empty:
        assert not tape
    values = [(Fraction(p), Fraction(q), m) for p, q, m in tape]
    witness = ("100",)*4 if empty else (
        tape[0][0], max((row[0] for row in tape), key=Fraction),
        min((row[0] for row in tape), key=Fraction), tape[-1][0],
    )
    # The input vectors use at most 12 fractional places, hence quote has at most 24.
    amounts = (sum(q for _, q, _ in values), sum(p*q for p, q, _ in values),
               sum(q for _, q, m in values if not m), sum(p*q for p, q, m in values if not m))
    a = [oracle_rational(Fraction(v).numerator, Fraction(v).denominator, prec=80) for v in amounts]
    rows = [[9, "100", "1", 109, 109, S-1000, None]]
    rows.extend([i+10, p, q, i+110, i+110, S+i*1000, m] for i, (p, q, m) in enumerate(tape))
    successor = len(tape)+10
    rows.append([successor, "999", "99", successor+100, successor+100, E, None])
    return dict(identity=ident, rights_use=True,
                pages=[dict(identity=ident.copy(), known_at_us=E+1000, time_unit="us", rows=rows)],
                kline=dict(identity=k_ident, start_us=S, end_us=E, known_at_us=E, closed=True,
                           **dict(zip(("open", "high", "low", "close"), witness)),
                           **dict(zip(("base_volume", "quote_volume", "buy_base", "buy_quote"), a))),
                reference=dict(identity=k_ident.copy(), start_us=S-(E-S), end_us=S, known_at_us=S,
                               closed=True, close="100"),
                tick=dict(identity=tick_ident, valid_from_us=0, valid_until_us=E+(E-S), known_at_us=0, value="1"))


def basis(price="101"):
    row = dict(product="BTCUSDT", base="BTC", quote="USDT", price_type="TRADE_CLOSE", start_s=D, end_s=D+3600,
               known_at_s=D+3601, closed=True)
    return dict(rights_use=True, spot=dict(row, market=BTC, source="BINANCE_SPOT_KLINES", price="100"),
                perp=dict(row, market="BINANCE_PERP:BTCUSDT", source="BINANCE_LINEAR_PERP_KLINES",
                          price=price, known_at_s=D+3602))


def run_basis(data, *, cut=D+3600, decision=D+3603, market=BTC):
    return subject.basis_context(data, expected_market=market, market_cut_s=cut, decision_cut_s=decision)


class ComplementTests(unittest.TestCase):
    def field(self, result, key, value, known=None, state="CALCULADO"):
        units = UNITS[key]
        self.assertEqual(result["campos"][key],
                         dict(estado=state, valor=value, unidade=result["identity"]["quote"] if units == "quote" else units,
                              known_at_s=known))

    def block_tech(self, result, applicable, state):
        self.assertEqual(set(result), TECH_KEYS)
        self.assertEqual(result["campos"].keys(), UNITS.keys())
        for key in UNITS:
            self.field(result, key, None, state=state if key in applicable else "NA_NAO_APLICAVEL")
        self.assertEqual((result["tail_count"], result["tail_start_s"], result["tail_end_s"], result["tail_stop"]),
                         (0, None, None, None))
        self.assertEqual(result["ema_maturidade"], "NA")

    def error(self, reason, target, *args, **kwargs):
        with self.assertRaisesRegex(ValueError, f"^{reason}$"):
            target(*args, **kwargs)

    def test_C01_identity_schema_and_calendar(self):
        for market in (BTC, "BINANCE:ETHUSDT", "BINANCE:PENDLEUSDT", "BINANCE:FETUSDT", BITSTAMP):
            with self.subTest(market=market):
                r = technical(tech("1d", [100], market=market))
                self.assertEqual(r["identity"], identity("1d", market))
                self.assertEqual({key: r[key] for key in SCOPED}, SCOPED)
                self.field(r, "peak_close", "100", 2*D+1)
                self.field(r, "streak_down_count", None, state="NA_NAO_APLICAVEL")
        for key, value in (("quote", "USD"), ("source", "BITSTAMP_SPOT_OHLC"), ("product", "ETHUSDT"),
                           ("base", "ETH"), ("market", BITSTAMP), ("period", "4h")):
            with self.subTest(identity_key=key):
                data = tech("1d", [100])
                data["candles"][0]["identity"][key] = value
                self.error("IDENTIDADE_DIVERGENTE", technical, data)
        for key, value in (("end_s", True), ("known_at_s", False), ("start_s", D+1), ("open", "01"),
                           ("low", "0"), ("close", "NaN"), ("close", "1e1"), ("high", "99"), ("low", "101"),
                           ("high", 100), ("closed", 1)):
            with self.subTest(schema=key, value=value):
                data = tech("1d", [100])
                data["candles"][0][key] = value
                self.error("ESQUEMA_INVALIDO", technical, data)
        for scenario in ("duplicate", "reverse", "week shifted", "artificial month", "extra key"):
            with self.subTest(scenario=scenario):
                data = tech("1w", [100, 101])
                if scenario == "duplicate":
                    data["candles"].append(deepcopy(data["candles"][-1]))
                elif scenario == "reverse":
                    data["candles"].reverse()
                elif scenario == "week shifted":
                    data["candles"][0].update(start_s=MONDAY+D, end_s=MONDAY+8*D)
                elif scenario == "artificial month":
                    jan = instant(2024, 1)
                    data = tech("1M", [100], boundaries=[jan, jan+30*D])
                else:
                    data["extra"] = "SINTETICO"
                self.error("ESQUEMA_INVALIDO", technical, data)
        for year, feb_days in ((2023, 28), (2024, 29)):
            with self.subTest(calendar_year=year):
                dates = [instant(year, month) for month in (1, 2, 3)]
                self.assertEqual([b-a for a, b in zip(dates, dates[1:])], [31*D, feb_days*D])
                r = technical(tech("1M", [100, 90], boundaries=dates))
                self.assertEqual((r["tail_count"], r["expected_end_s"]), (2, dates[-1]))
                self.field(r, "streak_down_count", "1", dates[-1]+1)
        for rights in (False, None):
            with self.subTest(rights=rights):
                self.block_tech(technical(tech("1d", [100]) | {"rights_use": rights}, decision=D),
                                DAILY | DRAW, "DIREITO_PENDENTE")
        self.block_tech(technical(tech("1d", [100]), decision=2*D-1), DAILY | DRAW, "NA_CAUSALIDADE")

    def test_C02_closed_prefix_tail_and_clocks(self):
        data = channel()
        cut = data["candles"][-1]["end_s"]
        before = technical(data)
        future = channel(length=22)["candles"][-1]
        future.update(closed=False, known_at_s=None)
        self.assertEqual(canonical(technical(data | {"candles": [*data["candles"], future]}, cut=cut)), canonical(before))
        self.assertEqual(technical(data, cut=cut+1)["expected_end_s"], cut)
        self.block_tech(technical(data | {"candles": data["candles"][:-1]}, cut=cut), CHANNEL, "NA_COBERTURA")
        for delta in ({"closed": False}, {"known_at_s": None}, {"known_at_s": cut+3}, {"known_at_s": cut-1}):
            with self.subTest(latest=delta):
                copy = deepcopy(data)
                copy["candles"][-1].update(delta)
                self.block_tech(technical(copy), CHANNEL, "NA_CAUSALIDADE")
        for removed, count, state in ((1, 21, "CALCULADO"), (2, 20, "NA_COBERTURA")):
            with self.subTest(removed=removed):
                amended = channel(length=23)
                del amended["candles"][removed]
                r = technical(amended)
                self.assertEqual((r["tail_count"], r["tail_stop"]), (count, "LACUNA"))
                self.assertEqual(r["campos"]["donchian_upper"]["estado"], state)
        copy = channel(length=23)
        copy["candles"][3]["closed"] = False
        r = technical(copy)
        self.assertEqual((r["tail_count"], r["tail_stop"]), (19, "NA_CAUSALIDADE"))
        self.field(r, "donchian_upper", None, state="NA_CAUSALIDADE")
        data["candles"][0]["known_at_s"] = cut+2
        for key, value in (("donchian_upper", "110"), ("donchian_position", "1.25")):
            self.field(technical(data), key, value, cut+2)

    def test_C03_ema_warmup_and_authentic_call(self):
        for length in (199, 200, 204, 205, 250):
            with self.subTest(candles=length), patch.object(subject, "ema", wraps=original_ema) as spy:
                data = tech("1d", [100]*length)
                r = technical(data)
                known = data["candles"][-1]["known_at_s"]
                if length == 199:
                    spy.assert_not_called()
                    for key in DAILY:
                        self.field(r, key, None, state="NA_COBERTURA")
                    self.assertEqual(r["ema_maturidade"], "NA")
                else:
                    spy.assert_called_once_with([100.0]*length, 200)
                    self.field(r, "ema200", 100, known)
                    self.field(r, "ema_distance_pct", 0, known)
                    self.assertEqual(r["ema_maturidade"], "SEED_FINITO_ESTABILIDADE_NAO_COMPROVADA")
                    if length < 205:
                        self.field(r, "ema_slope_5_pct", None, state="NA_COBERTURA")
                    else:
                        self.field(r, "ema_slope_5_pct", 0, known)

    def test_C04_ema_nonconstant_seed_dependence_and_reset(self):
        for seed in (100, 120):
            with self.subTest(seed=seed), patch.object(subject, "ema", wraps=original_ema) as spy:
                data = tech("1d", [seed]*200+[201]*5)
                closes = [float(row["close"]) for row in data["candles"]]
                pin = original_ema(closes, 200)
                r = technical(data)
                spy.assert_called_once_with(closes, 200)
                independent = 201-(201-seed)*Fraction(199, 201)**5
                expect = (float(independent), float(100*(Fraction(201)/independent-1)),
                          float(100*(independent/seed-1)))
                for key, value in zip(DAILY, expect):
                    got = r["campos"][key]
                    self.assertTrue(isclose(got["valor"], value, rel_tol=1e-12, abs_tol=1e-12), key)
                    self.assertEqual(got["known_at_s"], 206*D+1)
                self.assertEqual(r["campos"]["ema200"]["valor"], pin[-1])
                self.assertTrue(isclose(pin[200], seed+(201-seed)*2/201, rel_tol=1e-12, abs_tol=1e-12))
        data = tech("1d", [999, 999]+[100]*200+[201]*5)
        del data["candles"][1]
        end = data["candles"][-1]["end_s"]
        data["candles"][0]["known_at_s"] = end+2
        r = technical(data)
        self.assertEqual((r["tail_count"], r["tail_stop"]), (205, "LACUNA"))
        self.assertEqual(r["campos"]["ema200"]["known_at_s"], end+1)
        self.assertTrue(isclose(r["campos"]["ema200"]["valor"], float(201-101*Fraction(199, 201)**5),
                                rel_tol=1e-12, abs_tol=1e-12))

    def test_C05_donchian_preceding_twenty(self):
        for close, pos, rel in ((115, "1.25", "ACIMA"), (85, "-0.25", "ABAIXO"), (110, "1", "LIMITE_SUPERIOR"),
                                (90, "0", "LIMITE_INFERIOR"), (100, "0.5", "DENTRO")):
            with self.subTest(close=close):
                data = channel(close)
                r = technical(data)
                known = data["candles"][-1]["known_at_s"]
                for key, value in zip(CHANNEL, ("110", "90", "20", pos, rel)):
                    self.field(r, key, value, known-(14400 if key in ("donchian_upper", "donchian_lower",
                                                                    "donchian_width") else 0))
        data = channel(100, flat=True)
        r = technical(data)
        self.field(r, "donchian_width", "0", data["candles"][-2]["known_at_s"])
        self.field(r, "donchian_position", None, state="NA_DOMINIO")
        self.field(r, "donchian_relation", "LIMITE_UNICO", data["candles"][-1]["known_at_s"])
        self.field(technical(channel(length=20)), "donchian_upper", None, state="NA_COBERTURA")

    def test_C06_weekly_and_monthly_close_streak(self):
        for values, days, censored in (([100, 90, 95, 90, 80], "2", "0"), ([100, 90, 80], "2", "1"),
                                        ([100, 90, 90], "0", "0")):
            with self.subTest(values=values):
                data = tech("1w", values)
                r = technical(data)
                known = data["candles"][-1]["known_at_s"]
                self.field(r, "streak_down_count", days, known)
                self.field(r, "streak_down_censored", censored, known)
        boundaries = [instant(2024, m) for m in (1, 2, 3, 4)]
        data = tech("1M", [100, 90, 80], opens=[100, 80, 80], highs=[100, 90, 80], lows=[100, 80, 80],
                    boundaries=boundaries)
        r = technical(data)
        self.field(r, "streak_down_count", "2", boundaries[-1]+1)
        self.field(r, "streak_down_censored", "1", boundaries[-1]+1)
        gap = deepcopy(data)
        del gap["candles"][1]
        r = technical(gap)
        self.assertEqual((r["tail_count"], r["tail_stop"]), (1, "LACUNA"))
        self.field(r, "streak_down_count", None, state="NA_COBERTURA")
        data["candles"][-1].update(closed=False, known_at_s=None)
        self.field(technical(data, cut=boundaries[-2]), "streak_down_count", "1", boundaries[-2]+1)
        self.field(technical(tech("1w", [100])), "streak_down_count", None, state="NA_COBERTURA")

    def test_C07_drawdown_sample_maxima(self):
        data = tech("1d", [100, 120, 110, 90], highs=[105, 125, 130, 100], market=BITSTAMP)
        r = technical(data)
        for key, value in zip(DRAW, ("120", str(3*D), "130", str(4*D), "-25", oracle_rational(-400, 13))):
            self.field(r, key, value, 5*D+1)
        tied = tech("1d", [100, 120, 120], highs=[125, 125, 125])
        r = technical(tied)
        self.field(r, "peak_close_end_s", str(3*D), 4*D+1)
        self.field(r, "peak_high_end_s", str(2*D), 4*D+1)
        self.field(r, "drawdown_close_pct", "0", 4*D+1)
        del data["candles"][2]
        r = technical(data)
        self.assertEqual((r["tail_count"], r["tail_stop"]), (1, "LACUNA"))
        self.field(r, "peak_close", "90", 5*D+1)
        self.field(r, "drawdown_close_pct", "0", 5*D+1)

    def test_C08_profile_authentic_reuse_and_gate_propagation(self):
        # A new wrapper fixture reproduces the DEC-220 F price and side totals.
        data = fixture_profile(buyers=[5, 20, 10, 0], sellers=[5, 10, 5, 5])
        with patch.object(subject, "trade_profile", wraps=original_profile) as spy:
            r = subject.profile_context(data, **CUTS)
            spy.assert_called_once_with(data, **CUTS)
            self.assertIs(spy.call_args.args[0], data)
        self.assertEqual(set(r), PROFILE_KEYS)
        self.assertEqual({key: r[key] for key in SCOPED}, SCOPED)
        self.assertEqual(r["identidade"], data["identity"])
        self.assertEqual(r["tempo"], {key: CUTS[key] for key in ("start_us", "end_us", "market_cut_us",
                                                                "decision_cut_us")}
                         | {"known_at_us": E+1000, "posterior_ao_corte": True})
        self.assertEqual((r["estado_nodes"], r["estado_diagonal"], r["nodes"]), ("NA_COBERTURA", "CALCULADO", None))
        self.assertEqual([row["index"] for row in r["diagonal"]], [100, 101, 102, 103])
        for case, state in (("gap", "NA_COBERTURA"), ("rights", "DIREITO_PENDENTE"), ("total", "NA_PARIDADE_TOTAL"),
                            ("grade", "NA_GRADE"), ("grade cap", "NA_GRADE_LIMITE"), ("late", "NA_CAUSALIDADE")):
            with self.subTest(case=case), patch.object(subject, "trade_profile", wraps=original_profile) as spy:
                changed = deepcopy(data)
                if case == "gap":
                    del changed["pages"][0]["rows"][2]
                elif case == "rights":
                    changed["rights_use"] = False
                elif case == "total":
                    changed["kline"]["base_volume"] = "59"
                elif case == "grade":
                    changed["reference"] = None
                elif case == "grade cap":
                    changed = fixture_profile([1]+[0]*1999+[1], first=1)
                else:
                    changed["pages"][0]["known_at_us"] = E+2001
                r = subject.profile_context(changed, **CUTS)
                spy.assert_called_once_with(changed, **CUTS)
                self.assertEqual((r["estado_nodes"], r["estado_diagonal"]), (state, state))
                self.assertEqual((r["nodes"], r["diagonal"], r["stacked"]), (None,)*3)
        varied = fixture_profile([1, 1, 1, 9, 1, 1, 0, 1, 1, 9, 1, 1, 1])
        nodes = subject.profile_context(varied, **CUTS)["nodes"]
        varied["kline"]["buy_base"] = None
        r = subject.profile_context(varied, **CUTS)
        self.assertEqual((r["estado_nodes"], r["estado_diagonal"], r["diagonal"], r["stacked"]),
                         ("CALCULADO", "NA_PARIDADE_LADO", None, None))
        self.assertEqual(r["nodes"], nodes)
        empty = fixture_profile(empty=True)
        r = subject.profile_context(empty, **CUTS)
        self.assertEqual((r["estado_nodes"], r["estado_diagonal"]), ("SEM_VOLUME_CONFIRMADO",)*2)
        self.assertEqual((r["nodes"], r["diagonal"], r["stacked"]), ([], [], []))
        empty["kline"]["buy_quote"] = None
        r = subject.profile_context(empty, **CUTS)
        self.assertEqual((r["estado_nodes"], r["estado_diagonal"], r["nodes"], r["diagonal"], r["stacked"]),
                         ("SEM_VOLUME_CONFIRMADO", "NA_PARIDADE_LADO", [], None, None))
        malformed = deepcopy(data)
        malformed["pages"][0]["rows"][1][2] = "0"
        self.error("ESQUEMA_INVALIDO", subject.profile_context, malformed, **CUTS)

    def test_C09_nodes_nearest_rank_plateaus_and_support(self):
        sizes = [1, 1, 1, 9, 1, 1, 0, 1, 1, 9, 1, 1, 1]
        for extended, expected in (
            (False, [("LVN", 105, 107, oracle_rational(2, 3), "4")]),
            (True, [("HVN", 102, 104, oracle_rational(11, 3), "7"),
                    ("HVN", 108, 110, oracle_rational(11, 3), "1"),
                    ("LVN", 105, 107, oracle_rational(2, 3), "4")]),
        ):
            with self.subTest(extended=extended):
                data = fixture_profile([1, 1]+sizes+[1, 1] if extended else sizes,
                                       first=98 if extended else 100, close=112)
                snapshot = canonical(data)
                authentic_results = []

                def capture(*args, **kwargs):
                    raw = original_profile(*args, **kwargs)
                    authentic_results.append((raw, canonical(raw)))
                    return raw

                with patch.object(subject, "trade_profile", wraps=capture) as spy:
                    r = subject.profile_context(data, **CUTS)
                    spy.assert_called_once_with(data, **CUTS)
                self.assertEqual(r["estado_nodes"], "CALCULADO")
                self.assertEqual(r["nodes"], [
                    dict(kind=kind, first_index=a, last_index=b, low=str(a), high=str(b+1),
                         smoothed_base=v, relation="ABAIXO", distance_quote=d) for kind, a, b, v, d in expected
                ])
                self.assertEqual(canonical(data), snapshot)
                raw, before = authentic_results[0]
                self.assertEqual(canonical(raw), before)
                self.assertNotIn("perfil", r)

    def test_C10_node_ranking_zero_valley_and_exclusive_high(self):
        for case, values, expected, nodes in (
            ("constant", [1]*7, "NA_SEM_VARIACAO", None),
            ("edge only", [1, 9, 1, 1, 1, 1, 1], "CALCULADO", []),
            ("zero valley", [1]*4+[0]*3+[1]*4, "CALCULADO",
             [dict(kind="LVN", first_index=105, last_index=105, low="105", high="106", smoothed_base="0",
                   relation="ABAIXO", distance_quote="4")]),
        ):
            with self.subTest(case=case):
                r = subject.profile_context(fixture_profile(values), **CUTS)
                self.assertEqual((r["estado_nodes"], r["nodes"]), (expected, nodes))
        # Peaks span center±1 at centers 106,112,118,124,130. Interior
        # valleys span three bins between peaks. p25=1 and p75=11/3.
        volumes = [1]*4+[1, 1, 9, 1, 1, 1]*5+[1]*4
        for close, wanted in (
            ("137", [("HVN", 123, "ABAIXO", "11"), ("HVN", 129, "ABAIXO", "5"),
                     ("LVN", 120, "ABAIXO", "14"), ("LVN", 126, "ABAIXO", "8")]),
            ("120", [("HVN", 111, "ABAIXO", "6"), ("HVN", 117, "ABAIXO", "0"),
                     ("HVN", 123, "ACIMA", "3"), ("HVN", 129, "ACIMA", "9"),
                     ("LVN", 108, "ABAIXO", "9"), ("LVN", 114, "ABAIXO", "3"),
                     ("LVN", 120, "CONTEM", "0"), ("LVN", 126, "ACIMA", "6")]),
            ("121.5", [("HVN", 111, "ABAIXO", "7.5"), ("HVN", 117, "ABAIXO", "1.5"),
                       ("HVN", 123, "ACIMA", "1.5"), ("HVN", 129, "ACIMA", "7.5"),
                       ("LVN", 108, "ABAIXO", "10.5"), ("LVN", 114, "ABAIXO", "4.5"),
                       ("LVN", 120, "CONTEM", "0"), ("LVN", 126, "ACIMA", "4.5")]),
        ):
            with self.subTest(close=close):
                r = subject.profile_context(fixture_profile(volumes, close=close), **CUTS)
                self.assertEqual(r["estado_nodes"], "CALCULADO")
                self.assertEqual([(n["kind"], n["first_index"], n["relation"], n["distance_quote"])
                                  for n in r["nodes"]], wanted)

    def test_C11_diagonal_ratios_and_symmetric_stacked(self):
        for side, buy, sell in (("BUY", [0, 3, 3, 3, 0], [1]*5), ("SELL", [1]*5, [0, 3, 3, 3, 0])):
            with self.subTest(side=side):
                r = subject.profile_context(fixture_profile(buyers=buy, sellers=sell), **CUTS)
                self.assertEqual(r["estado_diagonal"], "CALCULADO")
                self.assertEqual(r["stacked"], [dict(side=side, first_index=101, last_index=103, count=3)])
                bin_ = {row["index"]: row for row in r["diagonal"]}
                self.assertEqual(set(bin_[100]), {"index", "buy_ratio", "sell_ratio", "buy_state", "sell_state",
                                                   "buy_imbalance", "sell_imbalance"})
                for k in (101, 102, 103):
                    self.assertEqual(tuple(bin_[k][f"{side.lower()}_{m}"] for m in ("ratio", "state", "imbalance")),
                                     ("3", "CALCULADO", True))
                self.assertEqual(tuple(bin_[100][f"buy_{m}"] for m in ("ratio", "state", "imbalance")),
                                 (None, "NA_COBERTURA", None))
                self.assertEqual(tuple(bin_[104][f"sell_{m}"] for m in ("ratio", "state", "imbalance")),
                                 (None, "NA_COBERTURA", None))
                if side == "BUY":
                    self.assertEqual(tuple(bin_[103][f"sell_{m}"] for m in ("ratio", "state", "imbalance")),
                                     (None, "NA_DOMINIO", None))
                    for k in (100, 101, 102):
                        self.assertEqual((bin_[k]["sell_ratio"], bin_[k]["sell_imbalance"]),
                                         (oracle_rational(1, 3), False))

    def test_C12_exact_volume_filter_and_maximal_runs(self):
        for far, eligible in ((296, True), (1000, False)):
            with self.subTest(far=far):
                data = fixture_profile(buyers=[0, 3, 0, far], sellers=[1, 0, 0, 0])
                r = subject.profile_context(data, **CUTS)
                self.assertEqual(r["diagonal"][1]["buy_ratio"], "3")
                self.assertIs(r["diagonal"][1]["buy_imbalance"], eligible)
                self.assertEqual(r["stacked"], [])
        buyers = [0, 3, 3, 3, 3, 0, 3, 3, 3, 0, 0, 1, 1, 1, 1]
        for separator in (1, 0):
            with self.subTest(separator=separator):
                sellers = [1]*9+[0, 0, 3, 3, 3, 0]
                sellers[4] = separator
                r = subject.profile_context(fixture_profile(buyers=buyers, sellers=sellers), **CUTS)
                self.assertEqual(r["stacked"], [dict(side="BUY", first_index=101, last_index=104, count=4),
                                                dict(side="BUY", first_index=106, last_index=108, count=3),
                                                dict(side="SELL", first_index=111, last_index=113, count=3)])
                self.assertIs(r["diagonal"][5]["buy_imbalance"], False if separator else None)

    def test_C13_basis_trade_close_comparability(self):
        for price, pct, bps in (("101", "1", "100"), ("99", "-1", "-100"), ("100", "0", "0")):
            with self.subTest(perp=price):
                r = run_basis(basis(price))
                self.assertEqual(r, {**SCOPED, "market": BTC, "market_cut_s": D+3600, "decision_cut_s": D+3603,
                                     "estado": "CALCULADO", "end_s": D+3600, "known_at_s": D+3602,
                                     "basis_pct": pct, "basis_bps": bps})
        for key, value in (("market", "BITSTAMP:BTCUSD"), ("source", "BINANCE_SPOT_KLINES"), ("quote", "USD"),
                           ("base", "ETH"), ("product", "ETHUSDT")):
            with self.subTest(identity_field=key):
                data = basis()
                data["perp"][key] = value
                self.error("IDENTIDADE_DIVERGENTE", run_basis, data)
        for case, status in (("MARK", "NA_INCOMPATIVEL"), ("INDEX", "NA_INCOMPATIVEL"), ("stale", "NA_COBERTURA"),
                             ("mismatch", "NA_COBERTURA"), ("open", "NA_CAUSALIDADE"),
                             ("future receipt", "NA_CAUSALIDADE"), ("unknown receipt", "NA_CAUSALIDADE"),
                             ("cut", "NA_CAUSALIDADE"), (False, "DIREITO_PENDENTE"), (None, "DIREITO_PENDENTE")):
            with self.subTest(case=case):
                data = basis()
                options = {}
                if case in ("MARK", "INDEX"):
                    data["perp"]["price_type"] = case
                elif case == "stale":
                    options.update(cut=D+7200, decision=D+7203)
                elif case == "mismatch":
                    data["perp"].update(start_s=D-3600, end_s=D)
                elif case == "open":
                    data["spot"]["closed"] = False
                elif case == "future receipt":
                    data["perp"]["known_at_s"] = D+3604
                elif case == "unknown receipt":
                    data["perp"]["known_at_s"] = None
                elif case == "cut":
                    options["decision"] = D
                else:
                    data["rights_use"] = case
                r = run_basis(data, **options)
                self.assertEqual(set(r), BASIS_KEYS)
                self.assertEqual((r["estado"], r["end_s"], r["known_at_s"], r["basis_pct"], r["basis_bps"]),
                                 (status, None, None, None, None))

    def test_C14_precision_scaling_and_immutability(self):
        tiny = fixture_profile(buyers=[0, "0.000000000003"], sellers=["0.000000000001", 0])
        original = deepcopy(tiny)
        ordinary = channel()
        outcomes = []
        before = repr(getcontext())
        for prec in (6, 28):
            with self.subTest(prec=prec), localcontext() as ctx:
                ctx.prec = prec
                state = repr(ctx)
                r = subject.profile_context(tiny, **CUTS)
                self.assertEqual((r["diagonal"][1]["buy_ratio"], r["diagonal"][1]["buy_imbalance"]), ("3", True))
                outcomes.append((canonical(r), canonical(technical(ordinary)), canonical(run_basis(basis()))))
                self.assertEqual(repr(ctx), state)
        self.assertEqual(outcomes[0], outcomes[1])
        self.assertEqual(tiny, original)
        self.assertEqual(repr(getcontext()), before)
        for dataset, keys in (
            (ordinary, ("donchian_position",)),
            (tech("1d", [100]*200+[201]*5, highs=[110]*200+[220]*5),
             ("drawdown_close_pct", "drawdown_high_pct", "ema_distance_pct", "ema_slope_5_pct")),
        ):
            with self.subTest(keys=keys):
                previous = deepcopy(dataset)
                scaled = deepcopy(dataset)
                for candle in scaled["candles"]:
                    for name in ("open", "high", "low", "close"):
                        candle[name] = str(10*int(candle[name]))
                left, right = technical(dataset), technical(scaled)
                for key in keys:
                    a, b = (obj["campos"][key]["valor"] for obj in (left, right))
                    if key.startswith("ema_"):
                        self.assertTrue(isclose(a, b, rel_tol=1e-12, abs_tol=1e-12))
                    else:
                        self.assertEqual(a, b)
                self.assertEqual(dataset, previous)

    def test_C15_limits_and_extreme_boundaries(self):
        self.error("LIMITE_EXCEDIDO", technical, tech("1d", [100]*251))
        for cap in (256*1024, 1024**2, 16*1024**2):
            with self.subTest(serialized_cap=cap):
                raw = "a"*(cap-2)
                subject._check_size(raw, cap)
                self.error("LIMITE_EXCEDIDO", subject._check_size, raw+"a", cap)
        for count in (2000, 2001):
            with self.subTest(bins=count):
                data = fixture_profile([1]+[0]*(count-2)+[1], first=1)
                r = subject.profile_context(data, **CUTS)
                if count == 2000:
                    self.assertEqual(len(r["diagonal"]), count)
                    size = len(canonical(r))
                    self.assertLessEqual(size, 1024**2)
                    print(f"L6_BYTES C15 profile2000 {size}", flush=True)
                else:
                    self.assertEqual((r["estado_nodes"], r["estado_diagonal"], r["nodes"], r["diagonal"]),
                                     ("NA_GRADE_LIMITE", "NA_GRADE_LIMITE", None, None))
        max_time = 253402300799
        december = instant(9999, 12)
        data = tech("1M", [100], boundaries=[instant(9999, 11), december])
        self.assertEqual(technical(data, cut=max_time, decision=max_time)["expected_end_s"], december)
        impossible = tech("1M", [100], boundaries=[december, max_time])
        impossible["candles"][0]["known_at_s"] = max_time
        self.error("ESQUEMA_INVALIDO", technical, impossible, cut=max_time, decision=max_time)

    def test_C16_verified_dependencies_and_proof_surface(self):
        self.assertIs(subject.ema, original_ema)
        self.assertIs(subject.trade_profile, original_profile)
        data = tech("1d", [100]*200)
        tape = fixture_profile([1, 2, 3, 4, 5, 6, 7])
        with patch.object(subject, "ema", wraps=original_ema) as ema_spy, patch.object(
                subject, "trade_profile", wraps=original_profile) as profile_spy:
            technical_output = technical(data)
            profile_output = subject.profile_context(tape, **CUTS)
            ema_spy.assert_called_once_with([100.0]*200, 200)
            profile_spy.assert_called_once_with(tape, **CUTS)
        self.assertEqual(technical_output["campos"]["ema200"]["valor"], 100)
        self.assertEqual(profile_output["estado_diagonal"], "CALCULADO")
        self.assertEqual(len(profile_output["diagonal"]), 7)
        print("L6_AUTHENTIC_SPY ema=1 trade_profile=1", flush=True)
        for forbidden in ('"ATUAL"', '"score"', '"ordem"', '"V3"', '"cvd"', '"poc_index"', '"raw"'):
            with self.subTest(forbidden=forbidden):
                for output in (technical_output, profile_output, run_basis(basis())):
                    self.assertNotIn(forbidden, canonical(output).decode())
