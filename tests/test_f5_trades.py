"""Frozen synthetic trade and independent kline fixtures for DEC-220/221."""

from copy import deepcopy
from decimal import Context, Decimal, ROUND_HALF_EVEN, getcontext, localcontext
from fractions import Fraction
import json
import unittest

from crypto_radar.f5_trades import _check_size, trade_profile

S, E, WINDOW = 1_800_000_000, 2_700_000_000, 900_000_000
DECISION = E + 2_000_000
BTC = "BINANCE:BTCUSDT"
BASES = ("BTC", "ETH", "PENDLE", "FET")
TRADES, KLINES, EXCHANGE = "BINANCE_SPOT_AGGTRADES", "BINANCE_SPOT_KLINES", "BINANCE_SPOT_EXCHANGE_INFO"
SIDES = ("buy_base", "buy_quote", "sell_base", "sell_quote", "delta_base", "delta_quote", "delta_pct")
OUTPUT = {"versao", "escopo", "autorizacao_operacional", "identidade", "tempo", "cobertura",
          "estado_vp", "estado_footprint", "grade", "perfil", "footprint", "bins"}


def identity(base, source):
    return dict(market=f"BINANCE:{base}USDT", source=source, product=base + "USDT", base=base, quote="USDT")


def trade(agg, price, qty, event, maker):
    return [agg, price, qty, agg + 100, agg + 100, event, maker]


def page(base, rows, *, unit="us", known=E + 1000):
    return dict(identity=identity(base, TRADES), time_unit=unit, known_at_us=known, rows=deepcopy(rows))


def snapshot(rows, candle, *, base="BTC"):
    return {
        "identity": identity(base, TRADES), "rights_use": True, "pages": [page(base, rows)],
        "kline": dict(identity=identity(base, KLINES), start_us=S, end_us=E, known_at_us=E, closed=True,
                      **dict(zip(("open", "high", "low", "close", "base_volume", "quote_volume",
                                  "buy_base", "buy_quote"), candle))),
        "reference": dict(identity=identity(base, KLINES), start_us=S-WINDOW, end_us=S, known_at_us=S,
                          closed=True, close="100"),
        "tick": dict(identity=identity(base, EXCHANGE), known_at_us=0, valid_from_us=0, valid_until_us=E+WINDOW,
                     value="1"),
    }


def fixture(base="BTC"):
    prices = ("100", "100", "101", "101", "102", "102", "103")
    quantities = ("5", "5", "20", "10", "10", "5", "5")
    sellers = (False, True, False, True, False, True, True)
    rows = [trade(i+10, p, q, S+i*1000, maker)
            for i, (p, q, maker) in enumerate(zip(prices, quantities, sellers))]
    return snapshot([trade(9, "100", "1", S-1000, None), *rows, trade(17, "999", "99", E, None)],
                    ("100", "103", "100", "103", "60", "6075", "35", "3540"), base=base)


def exact_string(amount):
    with localcontext(Context(prec=100)):
        value = format(Decimal(amount.numerator) / Decimal(amount.denominator), "f")
    return value.rstrip("0").rstrip(".") if "." in value else value


def derived(prices, quantities, makers=None):
    """Construct a candle oracle directly from the invented price and size vectors."""
    if makers is None:
        makers = [False] * len(prices)
    rows = [trade(i+10, p, q, S+i*1000, m) for i, (p, q, m) in enumerate(zip(prices, quantities, makers))]
    trades = [(Fraction(p), Fraction(q), m) for p, q, m in zip(prices, quantities, makers)]
    values = [p for p, _, _ in trades]
    volumes = (sum(q for _, q, _ in trades), sum(p*q for p, q, _ in trades),
               sum(q for _, q, m in trades if m is False), sum(p*q for p, q, m in trades if m is False))
    ohlc = (values[0], max(values), min(values), values[-1])
    return snapshot([trade(9, "100", "1", S-1000, None), *rows,
                     trade(10+len(rows), "999", "99", E, None)], tuple(map(exact_string, ohlc+volumes)))


def run(payload=None, *, market=BTC, start=S, end=E, cut=E, decision=DECISION):
    return trade_profile(fixture() if payload is None else payload, expected_market=market, start_us=start,
                         end_us=end, market_cut_us=cut, decision_cut_us=decision)


def ratio(n, d):
    with localcontext(Context(prec=24, rounding=ROUND_HALF_EVEN)):
        return format(Decimal(n) / Decimal(d), "f")


def canonical(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def in_ms(row):
    assert row[5] % 1000 == 0
    changed = row.copy()
    changed[5] //= 1000
    return changed


class TradeProfileTests(unittest.TestCase):
    def error(self, code, payload=None, **kwargs):
        with self.assertRaisesRegex(ValueError, f"^{code}$"):
            run(payload, **kwargs)

    def blocked(self, result, state, *, covered=False):
        self.assertEqual(set(result), OUTPUT)
        self.assertFalse(result["autorizacao_operacional"])
        self.assertEqual((result["estado_vp"], result["estado_footprint"]), (state, state))
        self.assertTrue(all(result[k] is None for k in ("grade", "perfil", "footprint", "bins")))
        self.assertIsNone(result["tempo"]["known_at_us"])
        self.assertIsNone(result["tempo"]["posterior_ao_corte"])
        for key in ("duplicates", "agg_count", "predecessor_id", "successor_id"):
            self.assertEqual(result["cobertura"][key] is not None, covered)

    def test_V01_identity_scope_and_isolation(self):
        original = run()
        for base in BASES:
            with self.subTest(base=base):
                result = run(fixture(base), market=f"BINANCE:{base}USDT")
                self.assertEqual(result["identidade"], identity(base, TRADES))
                self.assertEqual({k: v for k, v in result.items() if k != "identidade"},
                                 {k: v for k, v in original.items() if k != "identidade"})
                self.assertEqual((result["versao"], result["escopo"], result["autorizacao_operacional"]),
                                 (1, "L4_SINTETICO_OFFLINE", False))
        for market in ("BITSTAMP:BTCUSD", "BINANCE_FUTURES:BTCUSDT", "BINANCE:XRPUSDT", "BINANCE:ETHUSDT"):
            with self.subTest(market=market):
                self.error("IDENTIDADE_DIVERGENTE", market=market)
        for component in ("root", "page", "kline", "reference", "tick"):
            for field, value in (("market", "BINANCE:ETHUSDT"), ("source", "OTHER"), ("product", "ETHUSDT"),
                                 ("base", "ETH"), ("quote", "USD")):
                with self.subTest(component=component, field=field):
                    data = fixture()
                    obj = {"root": data, "page": data["pages"][0], "kline": data["kline"],
                           "reference": data["reference"], "tick": data["tick"]}[component]
                    obj["identity"][field] = value
                    self.error("IDENTIDADE_DIVERGENTE", data)

    def test_V02_schema_and_rights(self):
        bad = {0: (True, -1, 2**63), 1: (1.0, "0", "NaN", "inf", "1e2", " 1", "1 ",
                                         "0.0000000000001", "01", "１"),
               2: ("0", "-1", True), 3: (False, 9999), 4: (False,), 5: (True, -1), 6: (0, "false")}
        for column, values in bad.items():
            for value in values:
                with self.subTest(column=column, value=value):
                    data = fixture()
                    data["pages"][0]["rows"][1][column] = value
                    self.error("ESQUEMA_INVALIDO", data)
        for component, key, value in (
            ("page", "time_unit", "ns"), ("page", "extra", "x"), ("kline", "high", "99"),
            ("kline", "low", "104"), ("kline", "buy_base", "61"), ("kline", "buy_quote", "6076"),
            ("kline", "base_volume", None), ("kline", "closed", 1), ("tick", "valid_until_us", 0),
            ("tick", "value", "0"), ("root", "rights_use", None), ("root", "extra", "x"),
        ):
            with self.subTest(component=component, key=key):
                data = fixture()
                obj = {"page": data["pages"][0], "root": data}.get(component) or data[component]
                obj[key] = value
                self.error("ESQUEMA_INVALIDO", data)
        for kwargs in ({"start": S+1, "end": E+1}, {"start": True}, {"end": E+1}):
            with self.subTest(window=kwargs):
                self.error("ESQUEMA_INVALIDO", **kwargs)
        data = fixture()
        data["rights_use"] = False
        self.blocked(run(data, cut=E-1), "DIREITO_PENDENTE")
        data["identity"]["quote"] = "USD"
        self.error("IDENTIDADE_DIVERGENTE", data)
        data["identity"]["quote"] = "USDT"
        data["pages"][0]["rows"][0][1] = "bad synthetic literal"
        self.error("ESQUEMA_INVALIDO", data)

    def test_V03_causal_window_and_explicit_units(self):
        r = run()
        self.assertEqual(r["tempo"], {"start_us": S, "end_us": E, "market_cut_us": E,
                                     "decision_cut_us": DECISION, "known_at_us": E+1000, "posterior_ao_corte": True})
        self.assertEqual(r["cobertura"], {"pages": 1, "rows_received": 9, "duplicates": 0, "agg_count": 7,
                                         "predecessor_id": 9, "successor_id": 17})
        self.assertEqual((r["perfil"]["base_volume"], r["perfil"]["quote_volume"]), ("60", "6075"))
        for same_stamp in (False, True):
            with self.subTest(same_stamp=same_stamp):
                data = fixture()
                if same_stamp:
                    data["pages"][0]["rows"][2][5] = S  # Only a11's timestamp changes.
                self.assertEqual(canonical(run(data)), canonical(r))
                data["pages"][0] = page("BTC", list(map(in_ms, data["pages"][0]["rows"])), unit="ms")
                self.assertEqual(canonical(run(data)), canonical(r))
        for options in ({"decision": E+999}, {"cut": E-1}, {"cut": DECISION+1}):
            with self.subTest(options=options):
                self.blocked(run(**options), "NA_CAUSALIDADE")
        for case in ("row after known", "unscaled ms", "open kline", "late kline", "early kline", "unordered pages"):
            with self.subTest(case=case):
                data = fixture()
                if case == "row after known":
                    data["pages"][0]["rows"][-1][5] = E+1001
                elif case == "unscaled ms":
                    data["pages"][0]["time_unit"] = "ms"
                elif case == "open kline":
                    data["kline"]["closed"] = False
                elif case == "late kline":
                    data["kline"]["known_at_us"] = DECISION+1
                elif case == "early kline":
                    data["kline"]["known_at_us"] = E-1
                else:
                    data["pages"].append(page("BTC", [], known=E))
                self.blocked(run(data), "NA_CAUSALIDADE")
        data = fixture()
        data["pages"][0]["rows"][-1][5] = E+1
        data["pages"].append(page("BTC", [], known=DECISION))
        self.assertEqual(run(data)["tempo"]["known_at_us"], DECISION)
        self.assertFalse(run(data, cut=DECISION)["tempo"]["posterior_ao_corte"])

    def test_V04_pagination_overlap_and_boundary_proofs(self):
        data = fixture()
        rows = data["pages"][0]["rows"]
        rows[4][5] = rows[3][5]  # a12 and a13 have the same timestamp across pages.
        for overlap in (False, True):
            with self.subTest(overlap=overlap):
                split = 3 if overlap else 4
                tail = list(map(in_ms, rows[split:]))
                if overlap:
                    tail[0][1:3] = ["101.00", "20.000"]
                data["pages"] = [page("BTC", rows[:4]), page("BTC", tail, unit="ms")]
                r = run(data)
                self.assertEqual(r["perfil"], run()["perfil"])
                self.assertEqual(r["cobertura"], {"pages": 2, "rows_received": 9+overlap, "duplicates": int(overlap),
                                                 "agg_count": 7, "predecessor_id": 9, "successor_id": 17})
        for case in ("conflict", "gap", "reverse", "repeat", "no predecessor", "no successor", "short", "empty",
                     "within-page duplicate", "backdated id", "second predecessor", "second successor"):
            with self.subTest(case=case):
                data = fixture()
                rows = data["pages"][0]["rows"]
                if case == "conflict":
                    tail = deepcopy(rows[3:])
                    tail[0][1] = "102"
                    pages = [rows[:4], tail]
                elif case == "gap":
                    pages = [rows[:4], rows[5:]]
                elif case == "reverse":
                    pages = [rows[::-1]]
                elif case == "repeat":
                    pages = [rows[:4], rows[:4], rows[4:]]
                elif case == "no predecessor":
                    pages = [rows[1:]]
                elif case == "no successor":
                    pages = [rows[:-1]]
                elif case == "short":
                    pages = [rows[2:6]]
                elif case == "empty":
                    pages = [[], []]
                elif case == "within-page duplicate":
                    pages = [rows[:4]+rows[3:]]
                elif case == "backdated id":
                    rows[4][5] = S-1
                    pages = [rows[:4], rows[4:]]
                elif case == "second predecessor":
                    pages = [[trade(8, "100", "1", S-2000, None), *rows]]
                else:
                    pages = [rows, [trade(18, "100", "1", E+1, None)]]
                data["pages"] = [page("BTC", part) for part in pages]
                self.blocked(run(data), "NA_COBERTURA")
        data = fixture()
        rows = data["pages"][0]["rows"]
        rows[1][3:5] = [10, 10000]  # Internal trade IDs are not the aggTrade cursor or a fill count.
        data["pages"] = [page("BTC", rows[:1]), page("BTC", rows[1:-1]), page("BTC", rows[-1:])]
        self.assertEqual(run(data)["cobertura"]["agg_count"], 7)

    def test_V05_ohlc_and_total_parity(self):
        for field, value in (("open", "101"), ("high", "104"), ("low", "99"), ("close", "102"),
                             ("base_volume", "59"), ("quote_volume", "6074"), ("quote_volume", None),
                             ("start_us", S+1)):
            with self.subTest(field=field, value=value):
                data = fixture()
                data["kline"][field] = value
                self.blocked(run(data), "NA_PARIDADE_TOTAL", covered=True)
        data = fixture()
        data["kline"] = None
        self.blocked(run(data), "NA_PARIDADE_TOTAL", covered=True)
        data = fixture()
        del data["pages"][0]["rows"][4]  # Missing a13 sold 10 at 101.
        data["kline"].update(base_volume="50", quote_volume="5065")
        self.blocked(run(data), "NA_COBERTURA")

    def test_V06_side_parity_is_independent(self):
        original = run()
        self.assertEqual(original["footprint"], dict(zip(SIDES, ("35", "3540", "25", "2535", "10", "1005",
                                                               ratio(50, 3)))))
        expected_bins = [
            ("5", "500", "5", "500", "0", "0", "0"),
            ("20", "2020", "10", "1010", "10", "1010", ratio(100, 3)),
            ("10", "1020", "5", "510", "5", "510", ratio(100, 3)),
            ("0", "0", "5", "515", "-5", "-515", "-100"),
        ]
        for b, expected in zip(original["bins"], expected_bins):
            with self.subTest(bin=b["index"]):
                self.assertEqual(tuple(b[k] for k in SIDES), expected)
        for key, value in (("maker", None), ("buy_base", None), ("buy_quote", None),
                           ("buy_base", "34"), ("buy_quote", "3539")):
            with self.subTest(key=key, value=value):
                data = fixture()
                if key == "maker":
                    data["pages"][0]["rows"][1][6] = None
                else:
                    data["kline"][key] = value
                r = run(data)
                self.assertEqual((r["estado_vp"], r["estado_footprint"]), ("CALCULADO", "NA_PARIDADE_LADO"))
                self.assertEqual(r["perfil"], original["perfil"])
                self.assertIsNone(r["footprint"])
                self.assertEqual(r["bins"], [b | dict.fromkeys(SIDES) for b in original["bins"]])

    def test_V07_bins_poc_and_value_area(self):
        r = run()
        self.assertEqual(r["grade"], {"metodo": "REF_10BPS_TICK_CEIL", "reference_close": "100", "tick": "1",
                                      "width": "1", "reference_end_us": S, "tick_valid_from_us": 0,
                                      "tick_valid_until_us": E+WINDOW})
        self.assertEqual(r["perfil"], dict(base_volume="60", quote_volume="6075", poc_index=101,
                                          poc_low="101", poc_high="102", poc_center="101.5",
                                          val="101", vah="103", va_base="45", va_pct="75"))
        expected = ("10", "30", "15", "5"), ("1000", "3030", "1530", "515")
        self.assertEqual(len(r["bins"]), 4)
        for i, row in enumerate(r["bins"], 100):
            with self.subTest(index=i):
                self.assertEqual(set(row), {"index", "low", "high", "base_volume", "quote_volume", *SIDES})
                self.assertEqual((row["index"], row["low"], row["high"], row["base_volume"], row["quote_volume"]),
                                 (i, str(i), str(i+1), expected[0][i-100], expected[1][i-100]))
        self.assertEqual(sum(Fraction(b["base_volume"]) for b in r["bins"]), 60)
        self.assertEqual(sum(Fraction(b["quote_volume"]) for b in r["bins"]), 6075)

    def test_V08_ties_and_empty_bins(self):
        cases = (
            ((100, 101, 102), (10, 10, 1), (10, 10, 1), (100, "100", "102", "20", ratio(2000, 21))),
            ((100, 101, 102), (5, 10, 5), (5, 10, 5), (101, "101", "103", "15", "75")),
            ((100, 101), (8, 2), (8, 2), (100, "100", "101", "8", "80")),
            ((100, 103), (5, 5), (5, 0, 0, 5), (100, "100", "104", "10", "100")),
            ((100, 101, 102, 103, 104), (6, 4, 10, 4, 6), (6, 4, 10, 4, 6), (102, "101", "105", "24", "80")),
            ((100, 101, 102, 103, 104), (5, 5, 12, 6, 5), (5, 5, 12, 6, 5),
             (102, "101", "105", "28", ratio(2800, 33))),
        )
        for prices, sizes, bins, expected in cases:
            with self.subTest(prices=prices, sizes=sizes):
                r = run(derived(list(map(str, prices)), list(map(str, sizes))))
                self.assertEqual(tuple(r["perfil"][key] for key in ("poc_index", "val", "vah", "va_base", "va_pct")),
                                 expected)
                self.assertEqual(tuple(row["base_volume"] for row in r["bins"]), tuple(map(str, bins)))
                for row in r["bins"]:
                    if row["base_volume"] == "0":
                        self.assertEqual(tuple(row[key] for key in SIDES), ("0",)*6+(None,))

    def test_V09_ohlcv_cannot_reconstruct_distribution(self):
        a = derived(("100", "110", "90", "100"), ("1", "1", "1", "7"))
        b = derived(("100", "110", "90", "100"), ("1", "4", "4", "1"))
        self.assertEqual(a["kline"], b["kline"])
        r1, r2 = run(a), run(b)
        self.assertEqual(r1["footprint"], r2["footprint"])
        for r, poc, size in ((r1, 100, "8"), (r2, 90, "4")):
            with self.subTest(poc=poc):
                self.assertEqual(r["perfil"]["poc_index"], poc)
                self.assertEqual(next(row["base_volume"] for row in r["bins"] if row["index"] == poc), size)
                self.assertEqual((r["perfil"]["base_volume"], r["perfil"]["quote_volume"],
                                  r["footprint"]["delta_base"], r["footprint"]["buy_quote"]), ("10", "1000", "10", "1000"))

    def test_V10_grade_causality_and_limits(self):
        data = derived(("0.11", "0.22"), ("1", "1"))
        data["reference"]["close"] = "101"
        data["tick"].update(value="0.01", known_at_us=S, valid_until_us=E)
        r = run(data)
        self.assertEqual(r["grade"]["width"], "0.11")
        self.assertEqual([(b["index"], b["low"], b["high"]) for b in r["bins"]],
                         [(1, "0.11", "0.22"), (2, "0.22", "0.33")])
        for section, updates in (("reference", {"known_at_us": S+1}),
                                 ("reference", {"start_us": S, "end_us": E, "known_at_us": E}),
                                 ("reference", {"known_at_us": S-1}), ("reference", {"closed": False}),
                                 ("reference", None), ("tick", {"known_at_us": S+1}),
                                 ("tick", {"valid_until_us": E-1}), ("tick", {"valid_from_us": S+1}),
                                 ("tick", None)):
            with self.subTest(section=section, updates=updates):
                data = fixture()
                data[section] = data[section] | updates if updates is not None else None
                self.blocked(run(data), "NA_GRADE", covered=True)
        for high in (2000, 2001):
            with self.subTest(bins=high):
                r = run(derived(("1", str(high)), ("1", "1")))
                if high == 2001:
                    self.blocked(r, "NA_GRADE_LIMITE", covered=True)
                else:
                    self.assertEqual(len(r["bins"]), high)
                    self.assertEqual((r["bins"][0]["index"], r["bins"][-1]["index"]), (1, 2000))
                    measured = len(canonical(r))
                    self.assertLessEqual(measured, 1024**2)
                    print(f"L4_BYTES V10 2000 bins {measured}", flush=True)

    def test_V11_verified_zero_and_missing_side(self):
        data = snapshot([trade(9, "100", "1", S-1000, None), trade(10, "999", "99", E, None)],
                        ("100", "101", "99", "100", "0", "0", "0", "0"))
        r = run(data)
        self.assertEqual((r["estado_vp"], r["estado_footprint"]), ("SEM_VOLUME_CONFIRMADO",)*2)
        self.assertEqual(r["bins"], [])
        self.assertEqual(r["perfil"], dict(base_volume="0", quote_volume="0", poc_index=None, poc_low=None,
                                          poc_high=None, poc_center=None, val=None, vah=None, va_base="0", va_pct=None))
        self.assertEqual(r["footprint"], dict(zip(SIDES, ("0",)*6+(None,))))
        for case, state, covered in (("no proof", "NA_COBERTURA", False), ("id gap", "NA_COBERTURA", False),
                                     ("base nonzero", "NA_PARIDADE_TOTAL", True),
                                     ("quote nonzero", "NA_PARIDADE_TOTAL", True)):
            with self.subTest(case=case):
                mutated = deepcopy(data)
                if case == "no proof":
                    mutated["pages"][0]["rows"].pop()
                elif case == "id gap":
                    mutated["pages"][0]["rows"][-1][0] += 1
                else:
                    mutated["kline"]["base_volume" if case == "base nonzero" else "quote_volume"] = "1"
                self.blocked(run(mutated), state, covered=covered)
        for key in ("buy_base", "buy_quote"):
            with self.subTest(missing=key):
                mutated = deepcopy(data)
                mutated["kline"][key] = None
                result = run(mutated)
                self.assertEqual((result["estado_vp"], result["estado_footprint"]),
                                 ("SEM_VOLUME_CONFIRMADO", "NA_PARIDADE_LADO"))
                self.assertIsNone(result["footprint"])
                self.assertEqual(result["bins"], [])

    def test_V12_exact_precision_ERRATA_DEC221(self):
        unit = "0.000000000001"
        tiny = "0.000000000000000000000001"
        prices = (unit, "0.000000000002")
        data = snapshot([trade(9, "100", "1", S-1000, None), trade(10, prices[0], unit, S, False),
                         trade(11, prices[1], unit, S+1000, True), trade(12, "999", "99", E, None)],
                        (prices[0], prices[1], prices[0], prices[1], "0.000000000002",
                         "0.000000000000000000000003", unit, tiny))
        data["reference"]["close"] = "0.000000001"
        data["tick"]["value"] = unit
        original = deepcopy(data)
        expected = None
        outside = getcontext().copy()
        for precision in (6, 28):
            with self.subTest(precision=precision), localcontext() as ctx:
                ctx.prec = precision
                initial = repr(ctx)
                r = run(data)
                self.assertEqual(repr(ctx), initial)
                raw = canonical(r)
                if expected is None:
                    expected = raw
                self.assertEqual(raw, expected)
        self.assertEqual(repr(getcontext()), repr(outside))
        self.assertEqual(data, original)
        self.assertEqual(r["grade"]["width"], unit)
        self.assertEqual(r["perfil"]["quote_volume"], "0.000000000000000000000003")
        self.assertEqual([b["index"] for b in r["bins"]], [1, 2])
        self.assertEqual(r["bins"][0]["quote_volume"], tiny)
        self.assertEqual((r["footprint"]["delta_base"], r["footprint"]["delta_quote"]), ("0", "-" + tiny))
        self.assertNotRegex(expected.decode(), r":-?\d+\.\d|\d[Ee][+-]\d")
        data["reference"]["close"] += "0"
        data["pages"][0]["rows"][0][1] = "100.00"
        data["tick"]["known_at_us"] = 0
        self.assertEqual(canonical(run(data)), expected)
        for key in ("quote_volume", "buy_quote", "base_volume", "buy_base"):
            with self.subTest(overprecision=key):
                changed = deepcopy(data)
                changed["kline"][key] = "0." + "0"*(24 if "quote" in key else 12) + "1"
                self.error("ESQUEMA_INVALIDO", changed)
        for component, key in (("reference", "close"), ("tick", "value"), ("kline", "open")):
            with self.subTest(component=component):
                changed = deepcopy(data)
                changed[component][key] = "0.0000000000001"
                self.error("ESQUEMA_INVALIDO", changed)

    def test_V13_caps_and_one_thousand_same_time_ids(self):
        data = fixture()
        data["pages"] = [page("BTC", []) for _ in range(41)]
        self.error("LIMITE_EXCEDIDO", data)
        data["pages"] = [page("BTC", [trade(9, "100", "1", S, False)]*1001)]
        self.error("LIMITE_EXCEDIDO", data)
        for cap in (1024**2, 16*1024**2):
            with self.subTest(serialized_cap=cap):
                exact = "a"*(cap-2)
                _check_size(exact, cap)
                with self.assertRaisesRegex(ValueError, "^LIMITE_EXCEDIDO$"):
                    _check_size(exact+"a", cap)
        _check_size("é", 4)
        with self.assertRaisesRegex(ValueError, "^LIMITE_EXCEDIDO$"):
            _check_size("é", 3)
        rows = [trade(9, "1", "1", S-1000, None),
                *(trade(i, "100", "1", S, False) for i in range(10, 1011)),
                trade(1011, "999", "99", E, None)]
        data = snapshot([], ("100", "100", "100", "100", "1001", "100100", "1001", "100100"))
        data["pages"] = [page("BTC", rows[:1000]), page("BTC", rows[1000:])]
        r = run(data)
        self.assertEqual(r["cobertura"], dict(pages=2, rows_received=1003, duplicates=0, agg_count=1001,
                                              predecessor_id=9, successor_id=1011))
        self.assertEqual(r["perfil"]["quote_volume"], "100100")
        self.assertEqual(r["footprint"]["delta_base"], "1001")
        measured = len(canonical(r))
        self.assertLessEqual(measured, 1024**2)
        print(f"L4_BYTES V13 1001 aggTrades {measured}", flush=True)

    def test_V14_blocked_envelopes_and_proof_surface(self):
        for state, change, kwargs, covered in (
            ("DIREITO_PENDENTE", {"rights_use": False, "pages": []}, {"decision": E-1}, False),
            ("NA_CAUSALIDADE", {"pages": []}, {"decision": E-1}, False),
            ("NA_COBERTURA", {"pages": [], "kline": None}, {}, False),
            ("NA_PARIDADE_TOTAL", {"kline": None, "reference": None}, {}, True),
            ("NA_GRADE", {"reference": None}, {}, True),
        ):
            with self.subTest(state=state):
                self.blocked(run(fixture() | change, **kwargs), state, covered=covered)
        r = run()
        self.assertEqual(set(r), OUTPUT)
        self.assertEqual(set(r["cobertura"]), {"pages", "rows_received", "duplicates", "agg_count",
                                              "predecessor_id", "successor_id"})
        out = canonical(r).decode()
        for key in ("rows", "raw", "order", "cache", "score", "heatmap", "cvd"):
            with self.subTest(forbidden_output=key):
                self.assertNotIn(f'"{key}"', out)
