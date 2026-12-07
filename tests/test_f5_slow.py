"""DEC-223/224 synthetic oracles, independent of the candidate's schema tables."""

from copy import deepcopy
from datetime import datetime, timezone
from decimal import Context, Decimal, ROUND_HALF_EVEN, getcontext, localcontext
import json
import unittest

from crypto_radar.f5_slow import _check_size, slow_event, slow_metrics

D = 86400
TOP = {"versao", "escopo", "autorizacao_operacional", "operation", "identity", "market_cut_s", "decision_cut_s",
       "estado", "campos", "evidencias"}
META = ("metric", "member", "start_s", "end_s", "revision", "published_s", "received_s")
EVENT_META = META[-3:]
EVENT_UNITS = dict(status_evento="enum", scheduled_s="UTC_S", event_s="UTC_S", surprise_pp="pp")
VALUE_UNITS = dict(MC_USD="USD", RC_USD="USD", SUPPLY="BTC", PRICE="USD_PER_BTC")
VALUE_OUT = dict(mvrv="ratio", nupl="ratio", realized_price="USD_PER_BTC", discount_pct="pct")
TVL_OUT = dict.fromkeys(("tvl_before", "tvl_after", "delta_tvl", "quantity_effect", "price_effect"), "USD")
ETF_OUT = dict(latest_flow_usd="USD", total_flow_usd="USD", latest_partial_usd="USD", flow_aum_pct="pct")
STABLE_OUT = dict(supply_change_pct="pct", value_before="USD", value_after="USD", value_change_pct="pct", depeg_pct="pct")


def w(i):
    return [i*D, (i+1)*D]


def identity(operation, asset, population):
    return dict(asset=asset, provider="SINTETICO", population=population, method=operation, version="teste.v1")


def packet(operation, asset, units, data, *, windows=None, population="POP_SINTETICA", **params):
    """data contains (window, member, metric, literal) rows with declared units."""
    id_ = identity(operation, asset, population)
    return dict(identity=id_, rights_use=True, catalog=dict.fromkeys(units, "PERMITIDO"), complete=True,
                next_page_token=False, next_page_url=False, params=dict(windows=windows or [w(1)], **params),
                records=[record(id_, window, member, metric, units[metric], value)
                         for window, member, metric, value in data])


def record(id_, window, member, metric, unit, value):
    start, end = window
    return dict(identity=id_.copy(), metric=metric, member=member, unit=unit, start_s=start, end_s=end,
                published_s=end+10, received_s=end+20, revision=0, value=value)


def single(operation, asset, units, values, **kwargs):
    return packet(operation, asset, units, [(w(1), "TOTAL", key, value) for key, value in values.items()], **kwargs)


def value_packet(prices=("15",), realized=("100",)):
    windows = [w(i) for i in range(1, len(prices)+1)]
    rows = [(window, "TOTAL", key, val)
            for window, price, rc in zip(windows, prices, realized)
            for key, val in zip(VALUE_UNITS, (str(10*int(price)), rc, "10", price))]
    operation = "BTC_VALUATION" if len(windows) == 1 else "BTC_RP_HISTORY"
    return packet(operation, "BTC", VALUE_UNITS, rows, windows=windows)


def observe(asset="US_MACRO", metric="NFCI", unit="INDEX", value="0.2"):
    return single("OBSERVACAO", asset, {metric: unit}, {metric: value}, metric=metric)


def supply():
    units = dict.fromkeys(("ISSUED", "BURNED", "SUPPLY_OPEN", "SUPPLY_CLOSE", "TIPS"), "ETH")
    return single("ETH_SUPPLY", "ETH", units, dict(ISSUED="10", BURNED="4", SUPPLY_OPEN="100",
                  SUPPLY_CLOSE="106", TIPS="2"), population="EXAUSTIVO_SINTETICO")


def tvl(q0="10", p0="2", q1="10", p1="3"):
    units = dict(QTY="BASE_UNIT", PRICE="USD_PER_BASE_UNIT")
    rows = [(w(i), "TOTAL", key, val) for i, values in enumerate(((q0, p0), (q1, p1)), 1)
            for key, val in zip(units, values)]
    return packet("PENDLE_TVL", "PENDLE", units, rows, windows=[w(1), w(2)])


def etf(days=(1, 2, 5, 6, 8), members=("A", "B", "C"), flows=("10", "-3", "0"), aum="100", asset="BTC"):
    units = dict(FLOW_USD_M="USD_M", AUM_PREV_USD_M="USD_M")
    windows = [w(day) for day in days]
    rows = [(window, member, "FLOW_USD_M", val) for window in windows for member, val in zip(members, flows)]
    if aum is not None:
        rows.append((windows[-2], "TOTAL", "AUM_PREV_USD_M", aum))
    rows.append((windows[-1], "TOTAL", "AUM_PREV_USD_M", "110"))
    return packet("ETF_FLOW", asset, units, rows, windows=windows, members=list(members), calendar_known_at_s=0)


def event_packet(asset="US_MACRO"):
    return dict(identity=identity("EVENT", asset, "AGENDA_SINTETICA"), rights_use=True,
                complete=True, event_id="evento-1", versions=[])


def version(data, *, status="PLANEJADO", revision=0, publication=D+10, receipt=D+20, **changes):
    return dict(identity=data["identity"].copy(), event_id=data["event_id"], revision=revision,
                published_s=publication, received_s=receipt, status=status, scheduled_s=2*D, event_s=None,
                actual=None, actual_first_published_s=None, consensus=None, consensus_known_s=None) | changes


def run(data, *, expected=None, cut=None, decision=None):
    id_ = data["identity"]
    if cut is None:
        cut = 2*D if "versions" in data else data["params"]["windows"][-1][1]
    if decision is None:
        decision = cut + 1000
    options = dict(expected_identity=id_ if expected is None else expected, market_cut_s=cut, decision_cut_s=decision)
    if "versions" in data:
        return slow_event(data, **options)
    return slow_metrics(id_["method"], data, **options)


def canonical(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def ratio(a, b):
    with localcontext(Context(prec=24, rounding=ROUND_HALF_EVEN)):
        value = format(Decimal(a)/Decimal(b), "f")
    return value.rstrip("0").rstrip(".") if "." in value else value


def changed(data, metric, value, *, member=None, window=None):
    data = deepcopy(data)
    row = next(r for r in data["records"] if r["metric"] == metric and (member is None or r["member"] == member)
               and (window is None or [r["start_s"], r["end_s"]] == window))
    row["value"] = value
    return data


def relabel(data, field, value):
    copy = deepcopy(data)
    copy["identity"][field] = value
    for row in copy.get("records", []) + copy.get("versions", []):
        row["identity"][field] = value
    return copy


class SlowSourceTests(unittest.TestCase):
    def error(self, reason, data, **kwargs):
        with self.assertRaisesRegex(ValueError, f"^{reason}$"):
            run(data, **kwargs)

    def check(self, result, units, values, *, envelope="CALCULADO", known=None, observed=()):
        self.assertEqual(set(result), TOP)
        self.assertEqual((result["estado"], result["versao"], result["escopo"], result["autorizacao_operacional"]),
                         (envelope, 1, "L5_SINTETICO_OFFLINE", False))
        self.assertEqual(result["campos"].keys(), units.keys())
        for key, unit in units.items():
            stored = values[key]
            if isinstance(stored, str) and (stored.startswith("NA_") or stored == "DIREITO_PENDENTE"):
                status, value, timestamp = stored, None, None
            else:
                status = "OBSERVADO" if key in observed else "CALCULADO"
                value = stored
                timestamp = known[key] if isinstance(known, dict) else known
                self.assertIs(type(timestamp), int)
            self.assertEqual(result["campos"][key], dict(estado=status, valor=value, unidade=unit, known_at_s=timestamp),
                             key)

    def blocked(self, result, units, state):
        self.check(result, units, dict.fromkeys(units, state), envelope=state)
        self.assertEqual(result["evidencias"], [])

    def evidence(self, result, rows, *, event=False):
        keys = EVENT_META if event else META
        by_key = {(r["revision"] if event else tuple(r[k] for k in META[:4])): r for r in rows}
        self.assertEqual(result["evidencias"], [{k: by_key[index][k] for k in keys} for index in sorted(by_key)])

    def test_S01_schema_identity_and_units(self):
        examples = (value_packet(), supply(), tvl(), observe(), observe("ETH", "TXCNT", "COUNT", "12"),
                    single("FET_NATIVE", "FET", {"AFET": "AFET"}, {"AFET": "1"},
                           population="FETCHHUB4_NATIVE_SINTETICO"),
                    packet("STABLECOIN_USD", "USD_PEG", dict(SUPPLY_UNITS="USD_PEG_UNITS", PRICE="USD_PER_UNIT"),
                           [(w(i), "TOTAL", key, "1") for i in (1, 2) for key in ("SUPPLY_UNITS", "PRICE")],
                           windows=[w(1), w(2)], population="USD_PEG_RECONCILIADO_SINTETICO"))
        for example in examples:
            with self.subTest(asset=example["identity"]["asset"], method=example["identity"]["method"]):
                result = run(example)
                self.assertEqual(result["identity"], example["identity"])
                self.assertEqual(result["estado"], "CALCULADO")
        for key, literal in (("asset", "ETH"), ("provider", "OUTRO"), ("population", "OUTRA"),
                             ("method", "BTC_SOPR"), ("version", "v2")):
            with self.subTest(identity_key=key):
                data = value_packet()
                data["records"][0]["identity"][key] = literal
                self.error("IDENTIDADE_DIVERGENTE", data)
                data = value_packet()
                self.error("IDENTIDADE_DIVERGENTE", data, expected=data["identity"] | {key: literal})
        for key, literal in (("unit", "USDT"), ("unit", "USD_M"), ("start_s", True), ("end_s", False),
                             ("published_s", True), ("revision", False), ("revision", 2**31),
                             ("value", "NaN"), ("value", "Inf"), ("value", 1.2), ("value", "1e2"),
                             ("value", "+1"), ("value", "-1"), ("value", "01"), ("value", " 1"),
                             ("value", "１"), ("value", "9"*37), ("value", "0."+"0"*24+"1")):
            with self.subTest(field=key, literal=literal):
                data = value_packet()
                data["records"][0][key] = literal
                self.error("ESQUEMA_INVALIDO", data)
        for kind in ("root", "row", "params", "unaligned", "flag"):
            with self.subTest(extra=kind):
                data = value_packet()
                if kind == "unaligned":
                    data["params"]["windows"] = [[D+1, 2*D+1]]
                elif kind == "flag":
                    data["next_page_url"] = "synthetic"
                else:
                    {"root": data, "row": data["records"][0], "params": data["params"]}[kind]["extra"] = 1
                self.error("ESQUEMA_INVALIDO", data)
        self.error("ESQUEMA_INVALIDO", changed(examples[5], "AFET", "1.0"))

    def test_S02_rights_catalog_coverage_and_precedence(self):
        for right in (False, None):
            with self.subTest(right=right):
                self.blocked(run(value_packet() | {"rights_use": right}, cut=D, decision=D),
                             VALUE_OUT, "DIREITO_PENDENTE")
        for field, value in (("next_page_token", True), ("next_page_url", True), ("complete", False)):
            with self.subTest(coverage=field):
                self.blocked(run(value_packet() | {field: value}), VALUE_OUT, "NA_COBERTURA")
        for state in ("NEGADO", "PENDENTE"):
            with self.subTest(catalog=state):
                data = value_packet()
                data["catalog"]["MC_USD"] = state
                data["records"][0]["received_s"] = None
                self.blocked(run(data), VALUE_OUT, "NA_CATALOGO")
        obs = observe("BTC", "TXCNT", "COUNT", "6")
        self.assertEqual(run(obs)["campos"]["observation"]["estado"], "OBSERVADO")
        self.error("IDENTIDADE_DIVERGENTE", value_packet(), expected=obs["identity"])
        self.error("ESQUEMA_INVALIDO", value_packet() | {"rights_use": False, "catalog": {"MC_USD": "PERMITIDO"}})

    def test_S03_point_in_time_revisions_and_receipts(self):
        data = observe()
        original = data["records"][0]
        future = original | dict(revision=1, value="0.4", received_s=2*D+2000, published_s=2*D+1990)
        data["records"].append(future)
        before = deepcopy(data)
        for revision, row, decision in ((0, original, 2*D+1000), (1, future, 2*D+3000)):
            with self.subTest(revision=revision):
                r = run(data, decision=decision)
                self.check(r, {"observation": "INDEX"}, {"observation": row["value"]},
                           known=row["received_s"], observed=("observation",))
                self.evidence(r, [row])
                self.assertEqual(r["market_cut_s"], 2*D)
        self.assertEqual(data, before)
        self.blocked(run(data | {"records": [future]}), {"observation": "INDEX"}, "NA_CAUSALIDADE")
        for changes in ({"published_s": None}, {"received_s": None}, {"published_s": 2*D-1},
                        {"published_s": 2*D+21}):
            with self.subTest(clocks=changes):
                result = run(data | {"records": [original | changes, future]})
                self.blocked(result, {"observation": "INDEX"}, "NA_CAUSALIDADE")
        # The known future receipt excludes this version before semantic publication checks.
        self.evidence(run(data | {"records": [original, future | {"published_s": None}]}), [original])
        self.blocked(run(data | {"records": [original, future | {"value": None}]}, decision=2*D+3000),
                     {"observation": "INDEX"}, "NA_AUSENTE")

    def test_S04_duplicates_conflicts_and_no_window_substitution(self):
        data = observe(value="1")
        original = data["records"][0]
        duplicate = original | {"value": "1.0"}
        second = original | dict(revision=1, value="2", received_s=2*D+100, published_s=2*D+90)
        result = run(data | {"records": [original, duplicate, second]})
        self.evidence(result, [second])
        self.assertEqual(canonical(result), canonical(run(data | {"records": [second, duplicate, original]})))
        for conflict in (original | {"value": "3"}, original | {"received_s": 2*D+21},
                         second | {"published_s": 2*D+10, "received_s": 2*D+19}):
            with self.subTest(conflict_rev=conflict["revision"], changed=conflict["value"]):
                rows = [original, conflict] if conflict["revision"] == 1 else [original, conflict, second]
                self.blocked(run(data | {"records": rows}), {"observation": "INDEX"}, "NA_CONFLITO")
        future = original | dict(received_s=2*D+3000, value="999")
        self.evidence(run(data | {"records": [original, future, future | {"value": "888"}]}), [original])
        outside = original | dict(start_s=2*D, end_s=3*D, published_s=3*D+10, received_s=3*D+20)
        for rows in ([], [outside]):
            with self.subTest(outside=bool(rows)):
                self.blocked(run(data | {"records": rows}), {"observation": "INDEX"}, "NA_AUSENTE")

    def test_S05_btc_valuation_exact_parity(self):
        for price, values in (("15", ("1.5", ratio(1, 3), "10", "50")),
                              ("8", ("0.8", "-0.25", "10", "-20")), ("10", ("1", "0", "10", "0"))):
            with self.subTest(price=price):
                data = value_packet((price,))
                r = run(data)
                self.check(r, VALUE_OUT, dict(zip(VALUE_OUT, values)), known=2*D+20)
                self.evidence(r, data["records"])
        for metric in VALUE_UNITS:
            with self.subTest(zero=metric):
                self.blocked(run(changed(value_packet(), metric, "0")), VALUE_OUT, "NA_DOMINIO")
        self.blocked(run(changed(value_packet(), "MC_USD", "149")), VALUE_OUT, "NA_INCOMPATIVEL")
        data = value_packet()
        data["records"][0]["metric"] = "CapMrktEstUSD"
        self.error("ESQUEMA_INVALIDO", data)

    def test_S06_realized_price_history_and_censoring(self):
        units = dict(rp_change_30d_pct="pct", below_rp_days="days", below_rp_censored="flag")
        rc = ("100",)*30+("110",)
        baseline = ("12",)*28+("9",)*3
        for prices, days, censored in ((baseline, "3", "0"), (("9",)*31, "31", "1"),
                                       (baseline[:-1]+("11",), "0", "0")):
            with self.subTest(days=days):
                data = value_packet(prices, rc)
                r = run(data)
                self.check(r, units, dict(rp_change_30d_pct="10", below_rp_days=days,
                                         below_rp_censored=censored), known=32*D+20)
                self.evidence(r, data["records"])
        data = value_packet(baseline, rc)
        self.blocked(run(data | {"records": data["records"][1:]}), units, "NA_AUSENTE")
        data["records"][-1]["received_s"] = 32*D+2000
        self.blocked(run(data), units, "NA_CAUSALIDADE")

    def test_S07_puell_all_days_required(self):
        units = {"puell": "ratio"}
        windows = [w(i) for i in range(1, 366)]
        for earlier, last, want in (("100", "200", ratio(365, 183)), ("100", "100", "1"), ("100", "0", "0"),
                                     ("0", "0", "NA_DOMINIO")):
            with self.subTest(earlier=earlier, last=last):
                data = packet("BTC_PUELL", "BTC", {"ISSUANCE_USD": "USD"},
                              [(window, "TOTAL", "ISSUANCE_USD", val)
                               for window, val in zip(windows, (earlier,)*364+(last,))], windows=windows)
                r = run(data)
                if last == earlier == "0":
                    self.blocked(r, units, want)
                else:
                    self.check(r, units, {"puell": want}, known=366*D+20)
                    self.evidence(r, data["records"])
                    if last == "200":
                        print(f"L5_BYTES S07 Puell365 {len(canonical(r))}", flush=True)
        self.blocked(run(data | {"records": data["records"][1:]}), units, "NA_AUSENTE")
        data["records"][-1]["received_s"] = 366*D+2000
        self.blocked(run(data), units, "NA_CAUSALIDADE")
        data["records"][-1]["metric"] = "FEES"
        self.error("ESQUEMA_INVALIDO", data)

    def test_S08_weighted_sopr_and_netflow(self):
        data = single("BTC_SOPR", "BTC", dict(SPENT_USD="USD", CREATED_USD="USD"),
                      dict(SPENT_USD="30", CREATED_USD="25"))
        self.check(run(data), {"sopr": "ratio"}, {"sopr": "1.2"}, known=2*D+20)
        self.blocked(run(changed(data, "CREATED_USD", "0")), {"sopr": "ratio"}, "NA_DOMINIO")
        for out, want in (("7", "5"), ("0", "12"), (None, "NA_AUSENTE")):
            with self.subTest(out=out):
                flow = single("BTC_NETFLOW", "BTC", dict(INFLOW="BTC", OUTFLOW="BTC"), dict(INFLOW="12", OUTFLOW=out))
                if out is None:
                    self.blocked(run(flow), {"netflow": "BTC"}, want)
                else:
                    self.check(run(flow), {"netflow": "BTC"}, {"netflow": want}, known=2*D+20)
        self.error("IDENTIDADE_DIVERGENTE", flow, expected=flow["identity"] | {"population": "OUTRO_UNIVERSO"})

    def test_S09_eth_emission_and_staking(self):
        data = supply()
        data["catalog"]["TIPS"] = "NEGADO"
        r = run(data)
        self.check(r, {"net_issuance": "ETH"}, {"net_issuance": "6"}, known=2*D+20)
        self.evidence(r, data["records"][:-1])
        self.blocked(run(changed(data, "SUPPLY_CLOSE", "108")), {"net_issuance": "ETH"}, "NA_INCOMPATIVEL")
        self.blocked(run(relabel(data, "population", "INCOMPLETO")), {"net_issuance": "ETH"}, "NA_INCOMPATIVEL")
        stake = single("ETH_STAKE", "ETH", dict.fromkeys(("ACTIVE_STAKE", "SUPPLY_TOTAL", "LST"), "ETH"),
                       dict(ACTIVE_STAKE="20", SUPPLY_TOTAL="100", LST="5"))
        r = run(stake)
        self.check(r, {"stake_pct": "pct"}, {"stake_pct": "20"}, known=2*D+20)
        self.evidence(r, stake["records"][:-1])
        for total, state in (("0", "NA_DOMINIO"), ("19", "NA_INCOMPATIVEL")):
            with self.subTest(total=total):
                self.blocked(run(changed(stake, "SUPPLY_TOTAL", total)), {"stake_pct": "pct"}, state)

    def test_S10_decompose_tvl_without_inferring_flow(self):
        for q1, values in (("10", ("20", "30", "10", "0", "10")), ("12", ("20", "36", "16", "4", "12"))):
            with self.subTest(q1=q1):
                data = tvl(q1=q1)
                r = run(data)
                self.check(r, TVL_OUT, dict(zip(TVL_OUT, values)), known=3*D+20)
                self.evidence(r, data["records"])
        self.blocked(run(tvl(p1="0")), TVL_OUT, "NA_DOMINIO")
        data["records"][-1]["identity"]["population"] = "OUTRA_POSICAO"
        self.error("IDENTIDADE_DIVERGENTE", data)

    def test_S11_fee_split_and_earnings(self):
        data = single("PENDLE_FEES", "PENDLE", dict.fromkeys(("FEES", "SUPPLIERS", "REVENUE", "INCENTIVES"), "USD"),
                      dict(FEES="100", SUPPLIERS="60", REVENUE="40", INCENTIVES="50"), population="FEES_SPLIT_SINTETICO")
        self.check(run(data), {"earnings": "USD"}, {"earnings": "-10"}, known=2*D+20)
        for bad in (changed(data, "SUPPLIERS", "59"), relabel(data, "population", "INCOMPLETO")):
            with self.subTest(population=bad["identity"]["population"]):
                self.blocked(run(bad), {"earnings": "USD"}, "NA_INCOMPATIVEL")

    def test_S12_maturity_bucket_boundaries_and_full_universe(self):
        names = ("tvl_7d", "tvl_8_30d", "tvl_31_90d", "tvl_gt90d", "tvl_expired", "tvl_active")
        units = dict.fromkeys(names, "USD")
        members = [f"chain:{i}" for i in range(6)]
        for first_day in (5, 7):
            with self.subTest(first_maturity_day=first_day):
                data = packet("PENDLE_MATURITY", "PENDLE", dict(MATURITY_S="UTC_S", TVL="USD"),
                              [(w(1), member, metric, value)
                               for member, days, tvl_value in zip(members, (first_day, 8, 30, 90, 91, 0),
                                                                  ("10", "20", "3", "7", "2", "5"))
                               for metric, value in (("MATURITY_S", str((days+2)*D)), ("TVL", tvl_value))],
                              members=members)
                copy = deepcopy(data["records"][0])
                r = run(data | {"records": [copy, *data["records"]]})
                self.check(r, units, dict(zip(names, ("10", "23", "7", "2", "5", "42"))), known=2*D+20)
                self.evidence(r, data["records"])
        self.blocked(run(data | {"records": data["records"][1:]}), units, "NA_AUSENTE")
        for invalid in (["chain:0", "chain:0"], ["chain:0:x"], ["chain:"]):
            with self.subTest(members=invalid):
                self.error("ESQUEMA_INVALIDO", data | {"params": {"windows": [w(1)], "members": invalid}})

    def test_S13_native_supply_and_governance_at_cut(self):
        data = single("FET_NATIVE", "FET", {"AFET": "AFET"}, {"AFET": "1000000000000000000"},
                      population="FETCHHUB4_NATIVE_SINTETICO")
        self.check(run(data), {"fet_native": "FET"}, {"fet_native": "1"}, known=2*D+20)
        data = changed(data, "AFET", "100000000000000000000")
        self.check(run(data), {"fet_native": "FET"}, {"fet_native": "100"}, known=2*D+20)
        for pop in ("ERC20_BACKED", "ESCROW"):
            with self.subTest(population=pop):
                self.blocked(run(relabel(data, "population", pop)), {"fet_native": "FET"}, "NA_INCOMPATIVEL")
        data["records"][0]["metric"] = "ERC20"
        self.error("ESQUEMA_INVALIDO", data)
        event = event_packet("FET")
        v0 = version(event, status="APROVADO")
        v1 = version(event, status="EXECUTADO", revision=1, publication=2*D+1500, receipt=2*D+1600, event_s=2*D)
        event["versions"] = [v0, v1]
        observed = ("status_evento", "scheduled_s", "event_s")
        for revision, row, decision in ((0, v0, 2*D+1000), (1, v1, 2*D+2000)):
            with self.subTest(revision=revision):
                r = run(event, decision=decision)
                self.check(r, EVENT_UNITS, dict(status_evento=row["status"], scheduled_s=str(2*D),
                                               event_s="NA_AUSENTE" if revision == 0 else str(2*D),
                                               surprise_pp="NA_AUSENTE"), envelope="PARCIAL",
                           known=row["received_s"], observed=observed)
                self.evidence(r, [row], event=True)
        for status in ("CANCELADO", "REJEITADO"):
            with self.subTest(latest=status):
                last = version(event, status=status, revision=2, publication=2*D+2100, receipt=2*D+2200)
                packet_ = event | {"versions": [v0, v1, last]}
                self.assertEqual(run(packet_, decision=2*D+2000)["campos"]["status_evento"]["valor"], "EXECUTADO")
                final = run(packet_, decision=2*D+3000)
                self.check(final, EVENT_UNITS, dict(status_evento=status, scheduled_s=str(2*D),
                                                   event_s="NA_AUSENTE", surprise_pp="NA_AUSENTE"),
                           envelope="PARCIAL", known=2*D+2200, observed=observed)
                self.evidence(final, [last], event=True)
        self.error("ESQUEMA_INVALIDO", event | {"versions": [v1 | {"actual": "1"}]})

    def test_S14_etf_total_partial_and_prior_aum(self):
        data = etf(days=(1, 2, 3, 4, 5))
        end = 6*D
        r = run(data)
        self.check(r, ETF_OUT, dict(zip(ETF_OUT, ("7000000", "35000000", "7000000", "7"))), known=end+20)
        self.evidence(r, data["records"][:-1])
        missing = changed(data, "FLOW_USD_M", None, member="C", window=w(5))
        r = run(missing)
        self.check(r, ETF_OUT, dict(zip(ETF_OUT, ("NA_AUSENTE", "NA_AUSENTE", "7000000", "NA_AUSENTE"))),
                   known=end+20, envelope="PARCIAL")
        self.evidence(r, [row for row in missing["records"] if row["end_s"] == end and row["member"] in ("A", "B")])
        zero = etf(days=(1, 2, 3, 4, 5), flows=("0", "0", "0"), asset="ETH")
        self.check(run(zero), ETF_OUT, dict.fromkeys(ETF_OUT, "0"), known=end+20)
        data = changed(data, "AUM_PREV_USD_M", "0")
        self.check(run(data), ETF_OUT, dict(zip(ETF_OUT, ("7000000", "35000000", "7000000", "NA_DOMINIO"))),
                   known=end+20, envelope="PARCIAL")
        for literal in ("+10", "-0.0"):
            with self.subTest(decimal=literal):
                self.error("ESQUEMA_INVALIDO", changed(data, "FLOW_USD_M", literal))

    def test_S15_etf_sessions_calendar_and_revisions(self):
        data = etf()
        self.check(run(data), ETF_OUT, dict(zip(ETF_OUT, ("7000000", "35000000", "7000000", "7"))), known=9*D+20)
        data["params"]["calendar_known_at_s"] = 9*D+1001
        self.blocked(run(data), ETF_OUT, "NA_CAUSALIDADE")
        for declared in (5, 20):
            with self.subTest(sessions=declared):
                days = range(1, declared+1)
                d = etf(days=days, aum=None)
                if declared == 20:
                    d["records"] = [r for r in d["records"] if r["start_s"] != 2*D]
                self.check(run(d), ETF_OUT, dict(zip(ETF_OUT, ("7000000", "NA_AUSENTE" if declared == 20 else "35000000",
                                                              "7000000", "NA_AUSENTE"))),
                           known=(declared+1)*D+20, envelope="PARCIAL")
        d = etf()
        old = next(r for r in d["records"] if r["start_s"] == 8*D and r["member"] == "A")
        v1 = old | dict(revision=1, published_s=9*D+1490, received_s=9*D+1500, value="11")
        d["records"].extend([v1, deepcopy(v1)])
        for cut, v, day in ((9*D+1000, old, ("7000000", "35000000", "7000000", "7")),
                            (9*D+2000, v1, ("8000000", "36000000", "8000000", "8"))):
            with self.subTest(revision=v["revision"]):
                r = run(d, decision=cut)
                self.check(r, ETF_OUT, dict(zip(ETF_OUT, day)), known=v["received_s"])
                row = next(row for row in r["evidencias"] if row["start_s"] == 8*D and row["member"] == "A")
                self.assertEqual(row["revision"], v["revision"])
                self.assertEqual(len(r["evidencias"]), 16)

    def test_S16_stablecoin_units_values_and_independent_fields(self):
        units = dict(SUPPLY_UNITS="USD_PEG_UNITS", PRICE="USD_PER_UNIT")
        data = packet("STABLECOIN_USD", "USD_PEG", units, [(w(i), "TOTAL", key, val)
                      for i, values in enumerate((("100", "1"), ("110", "0.9")), 1)
                      for key, val in zip(units, values)], windows=[w(1), w(2)],
                      population="USD_PEG_RECONCILIADO_SINTETICO")
        known = dict.fromkeys(STABLE_OUT, 3*D+20) | {"value_before": 2*D+20}
        for case, modified, values, state in (
            ("base", data, ("10", "100", "99", "-1", "-10"), "CALCULADO"),
            ("no price", changed(data, "PRICE", None, window=w(2)),
             ("10", "100", "NA_AUSENTE", "NA_AUSENTE", "NA_AUSENTE"), "PARCIAL"),
            ("depeg", changed(data, "PRICE", "0.98", window=w(2)), ("10", "100", "107.8", "7.8", "-2"), "CALCULADO"),
            ("zero opening", changed(data, "SUPPLY_UNITS", "0", window=w(1)),
             ("NA_DOMINIO", "0", "99", "NA_DOMINIO", "-10"), "PARCIAL"),
            ("zero closing", changed(data, "SUPPLY_UNITS", "0", window=w(2)),
             ("-100", "100", "0", "-100", "-10"), "CALCULADO"),
        ):
            with self.subTest(case=case):
                self.check(run(modified), STABLE_OUT, dict(zip(STABLE_OUT, values)), known=known, envelope=state)
        self.blocked(run(relabel(data, "population", "NAO_RECONCILIADO")), STABLE_OUT, "NA_INCOMPATIVEL")
        self.error("IDENTIDADE_DIVERGENTE", relabel(data, "asset", "EUR_PEG"))
        r = run(changed(changed(data, "PRICE", None, window=w(2)), "SUPPLY_UNITS", None, window=w(2)))
        self.evidence(r, data["records"][:2])

    def test_S17_yields_and_publication_lags(self):
        units = dict(slope_pp="pp", change_10y_bps="bps")
        base = packet("MACRO_YIELDS", "US_MACRO", dict(DGS2="PCT_PA", DGS10="PCT_PA"),
                      [(w(1), "TOTAL", "DGS10", "4.2"), (w(5), "TOTAL", "DGS10", "4.3"),
                       (w(5), "TOTAL", "DGS2", "3.8")], windows=[w(1), w(5)])
        self.check(run(base), units, dict(slope_pp="0.5", change_10y_bps="10"), known=6*D+20)
        negative = changed(changed(changed(base, "DGS10", "-0.2", window=w(1)), "DGS10", "-0.1", window=w(5)),
                           "DGS2", "-0.6")
        self.check(run(negative), units, dict(slope_pp="0.5", change_10y_bps="10"), known=6*D+20)
        for absent, values in ((0, dict(slope_pp="0.5", change_10y_bps="NA_AUSENTE")),
                               (2, dict(slope_pp="NA_AUSENTE", change_10y_bps="10"))):
            with self.subTest(absent=absent):
                r = run(base | {"records": [row for i, row in enumerate(base["records"]) if i != absent]})
                self.check(r, units, values, known=6*D+20, envelope="PARCIAL")
        h10 = observe("US_MACRO", "DTWEXBGS", "INDEX", "110")
        h10["records"][0].update(published_s=9*D, received_s=9*D+20)
        self.blocked(run(h10), {"observation": "INDEX"}, "NA_CAUSALIDADE")
        self.check(run(h10, decision=9*D+20), {"observation": "INDEX"}, {"observation": "110"},
                   known=9*D+20, observed=("observation",))
        self.blocked(run(changed(h10, "DTWEXBGS", "0"), decision=9*D+20), {"observation": "INDEX"}, "NA_DOMINIO")
        for asset, metric, unit, val in (("US_MACRO", "DFII10", "PCT_PA", "-0.4"),
                                        ("US_MACRO", "NFCI", "INDEX", "-0.2"),
                                        ("US_MACRO", "WRBWFRBL", "USD_M", "120"),
                                        ("BTC", "TXCNT", "COUNT", "10"), ("ETH", "SUPPLY", "ETH", "20")):
            with self.subTest(metric=metric):
                self.check(run(observe(asset, metric, unit, val)), {"observation": unit}, {"observation": val},
                           known=2*D+20, observed=("observation",))

    def test_S18_schedule_first_release_and_consensus(self):
        for offset, utc, brt_s in (("2026-01-15T08:30:00-05:00", "2026-01-15T13:30:00Z", "10:30"),
                                   ("2026-07-15T08:30:00-04:00", "2026-07-15T12:30:00Z", "09:30")):
            with self.subTest(offset=offset):
                instant = datetime.fromisoformat(offset)
                stamp = int(instant.timestamp())
                self.assertEqual(instant.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), utc)
                self.assertEqual(f"{(instant.astimezone(timezone.utc).hour-3):02}:30", brt_s)
                d = event_packet()
                d["versions"] = [version(d, scheduled_s=stamp)]
                r = run(d)
                self.check(r, EVENT_UNITS, dict(status_evento="PLANEJADO", scheduled_s=str(stamp),
                                               event_s="NA_AUSENTE", surprise_pp="NA_AUSENTE"),
                           envelope="PARCIAL", known=D+20, observed=("status_evento", "scheduled_s"))
                later = version(d, revision=1, publication=2*D+1990, receipt=2*D+2000, scheduled_s=stamp+3600)
                d["versions"].append(later)
                self.evidence(run(d), d["versions"][:1], event=True)
                after = run(d, decision=2*D+2000)
                self.assertEqual(after["campos"]["scheduled_s"]["valor"], str(stamp+3600))
                self.assertEqual(after["campos"]["status_evento"]["valor"], "PLANEJADO")
                self.evidence(after, [later], event=True)
        d = event_packet()
        first = version(d, status="EXECUTADO", publication=2*D+10, receipt=2*D+20, event_s=2*D,
                        actual="3.1", actual_first_published_s=2*D+10, consensus="3.0", consensus_known_s=2*D-1)
        revision = first | dict(revision=1, published_s=2*D+2100, received_s=2*D+2200, actual="3.2")
        for rows, decision in (([first], 2*D+1000), ([first, revision], 2*D+1000), ([revision, first], 2*D+2300)):
            with self.subTest(release=decision, n=len(rows)):
                r = run(d | {"versions": rows}, decision=decision)
                latest = revision if decision > 2*D+2200 else first
                self.check(r, EVENT_UNITS, dict(status_evento="EXECUTADO", scheduled_s=str(2*D), event_s=str(2*D),
                                               surprise_pp="0.1"), known=latest["received_s"],
                           observed=("status_evento", "event_s", "scheduled_s"))
                self.evidence(r, [first, latest], event=True)
        for rows, reason in (([revision], "NA_CAUSALIDADE"),
                             ([first, revision | {"actual_first_published_s": 2*D+11}], "NA_CAUSALIDADE"),
                             ([first | {"consensus_known_s": 2*D+11}], "NA_CAUSALIDADE"),
                             ([first | {"consensus_known_s": 2*D+10}], "NA_CAUSALIDADE"),
                             ([first | {"consensus": None}], "NA_AUSENTE")):
            with self.subTest(reason=reason, count=len(rows)):
                r = run(d | {"versions": rows}, decision=2*D+2300)
                self.check(r, EVENT_UNITS, dict(status_evento="EXECUTADO", scheduled_s=str(2*D), event_s=str(2*D),
                                               surprise_pp=reason), known=rows[-1]["received_s"], envelope="PARCIAL",
                           observed=("status_evento", "event_s", "scheduled_s"))
                self.evidence(r, [rows[-1]], event=True)
        r = run(d | {"versions": [first]}, cut=2*D-1, decision=2*D+1000)
        self.check(r, EVENT_UNITS, dict(status_evento="NA_CAUSALIDADE", scheduled_s=str(2*D), event_s="NA_CAUSALIDADE",
                                       surprise_pp="NA_CAUSALIDADE"), envelope="PARCIAL", known=2*D+20,
                   observed=("scheduled_s",))
        invalid = first | {"published_s": None}
        self.blocked(run(d | {"versions": [invalid]}), EVENT_UNITS, "NA_CAUSALIDADE")
        future_invalid = invalid | {"received_s": 2*D+2000, "revision": 1}
        self.evidence(run(d | {"versions": [first, future_invalid]}), [first], event=True)

    def test_S19_precision_sizes_and_determinism(self):
        for case in ("tiny TVL", "rational BTC"):
            with self.subTest(case=case):
                small = "0.000000000001"
                data = tvl(q0=small, p0=small, q1=small, p1=small) if case == "tiny TVL" else value_packet()
                key = "tvl_after" if case == "tiny TVL" else "nupl"
                expected = "0.000000000000000000000001" if case == "tiny TVL" else ratio(1, 3)
                original = deepcopy(data)
                outside = repr(getcontext())
                outputs = []
                for prec in (6, 28):
                    with self.subTest(prec=prec), localcontext() as ctx:
                        ctx.prec = prec
                        before = repr(ctx)
                        r = run(data)
                        self.assertEqual(r["campos"][key]["valor"], expected)
                        outputs.append(canonical(r))
                        self.assertEqual(repr(ctx), before)
                self.assertEqual(outputs[0], outputs[1])
                self.assertEqual(outputs[0], canonical(run(data | {"records": list(reversed(data["records"]))})))
                self.assertEqual(data, original)
                self.assertEqual(repr(getcontext()), outside)
        data = value_packet()
        for payload in (data | {"records": [data["records"][0]]*4097},
                        data | {"params": {"windows": [w(i) for i in range(1, 368)]}},
                        etf() | {"params": etf()["params"] | {"members": [f"F{i:02d}" for i in range(51)]}},
                        event_packet() | {"versions": [None]*401}):
            with self.subTest(cap=next(k for k in ("versions", "records", "params") if k in payload)):
                self.error("LIMITE_EXCEDIDO", payload)
        for cap in (4*1024**2, 256*1024):
            with self.subTest(byte_cap=cap):
                text = "a"*(cap-2)
                _check_size(text, cap)
                with self.assertRaisesRegex(ValueError, "^LIMITE_EXCEDIDO$"):
                    _check_size(text+"a", cap)
        _check_size("é", 4)
        with self.assertRaisesRegex(ValueError, "^LIMITE_EXCEDIDO$"):
            _check_size("é", 3)
        data = etf(days=range(1, 21), members=[f"F{i:02d}" for i in range(50)], flows=["1"]*50)
        r = run(data)
        self.check(r, ETF_OUT, dict(zip(ETF_OUT, ("50000000", "1000000000", "50000000", "50"))), known=21*D+20)
        self.assertEqual(len(r["evidencias"]), 1001)
        self.assertLessEqual(len(canonical(r)), 256*1024)
        print(f"L5_BYTES S19 ETF20x50 {len(canonical(r))}", flush=True)

    def test_S20_proof_surface_blocked_fields_and_priority(self):
        self.blocked(run(event_packet()), EVENT_UNITS, "NA_AUSENTE")
        self.blocked(run(event_packet() | {"complete": False}), EVENT_UNITS, "NA_COBERTURA")
        self.blocked(run(event_packet() | {"rights_use": None}), EVENT_UNITS, "DIREITO_PENDENTE")
        data = value_packet()
        for cause in ("NA_CATALOGO", "NA_CAUSALIDADE", "NA_CONFLITO", "NA_AUSENTE", "NA_DOMINIO"):
            with self.subTest(precedence=cause):
                d = changed(data, "PRICE", "0")
                if cause in ("NA_CATALOGO", "NA_CAUSALIDADE", "NA_CONFLITO", "NA_AUSENTE"):
                    d["records"] = [row for row in d["records"] if row["metric"] != "RC_USD"]
                if cause in ("NA_CATALOGO", "NA_CAUSALIDADE", "NA_CONFLITO"):
                    d["records"].append(d["records"][0] | {"value": "151"})
                if cause in ("NA_CATALOGO", "NA_CAUSALIDADE"):
                    next(row for row in d["records"] if row["metric"] == "SUPPLY")["received_s"] = None
                if cause == "NA_CATALOGO":
                    d["catalog"]["PRICE"] = "PENDENTE"
                self.blocked(run(d), VALUE_OUT, cause)
        for literal in ('"ATUAL"', '"raw"', '"score"', '"ordem"', '"V3"', '"direito_real"'):
            with self.subTest(forbidden_output=literal):
                self.assertNotIn(literal, canonical(run(data)).decode("utf-8"))
