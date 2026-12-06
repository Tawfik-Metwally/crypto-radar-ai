"""Synthetic point-in-time metrics and events, with exact arithmetic."""

from decimal import Context, Decimal, ROUND_HALF_EVEN, localcontext
from fractions import Fraction
import json
import re

_D = 86400
_MAX_CLOCK = 253402300799
_MAX_REVISION = 2**31 - 1
_INPUT_BYTES = 4 * 1024**2
_OUTPUT_BYTES = 256 * 1024
_TOKEN = re.compile(r"[A-Za-z0-9_.:-]{1,64}")
_NUMBER = re.compile(r"-?(?:0|[1-9][0-9]{0,35})(?:\.[0-9]{1,24})?")
_IDENTITY = ("asset", "provider", "population", "method", "version")
_REVISION = ("revision", "published_s", "received_s")
_METADATA = ("metric", "member", "start_s", "end_s", *_REVISION)
_REASONS = ("NA_CATALOGO", "NA_CAUSALIDADE", "NA_CONFLITO", "NA_AUSENTE", "NA_DOMINIO", "NA_INCOMPATIVEL")
_VALID = ("CALCULADO", "OBSERVADO")
_STATUSES = ("PLANEJADO", "PROPOSTO", "APROVADO", "EXECUTADO", "CANCELADO", "REJEITADO")
_SIGNED = {"FLOW_USD_M", "DGS2", "DGS10", "DFII10", "NFCI"}

_BTC_VALUE = dict(MC_USD="USD", RC_USD="USD", SUPPLY="BTC", PRICE="USD_PER_BTC")
_MATURE = dict.fromkeys(("tvl_7d", "tvl_8_30d", "tvl_31_90d", "tvl_gt90d", "tvl_expired", "tvl_active"), "USD")
_EVENT = dict(status_evento="enum", scheduled_s="UTC_S", event_s="UTC_S", surprise_pp="pp")
_OBSERVATIONS = {
    "BTC": dict(TXCNT="COUNT", SUPPLY="BTC"),
    "ETH": dict(TXCNT="COUNT", SUPPLY="ETH"),
    "US_MACRO": dict(DFII10="PCT_PA", DTWEXBGS="INDEX", NFCI="INDEX", WRBWFRBL="USD_M"),
}

# Allowed assets, window counts, input units and output units by operation.
_OPERATIONS = {
    "BTC_VALUATION": (("BTC",), (1,), _BTC_VALUE,
                      dict(mvrv="ratio", nupl="ratio", realized_price="USD_PER_BTC", discount_pct="pct")),
    "BTC_RP_HISTORY": (("BTC",), (31,), _BTC_VALUE,
                       dict(rp_change_30d_pct="pct", below_rp_days="days", below_rp_censored="flag")),
    "BTC_PUELL": (("BTC",), (365,), dict(ISSUANCE_USD="USD"), dict(puell="ratio")),
    "BTC_SOPR": (("BTC",), (1,), dict(SPENT_USD="USD", CREATED_USD="USD"), dict(sopr="ratio")),
    "BTC_NETFLOW": (("BTC",), (1,), dict(INFLOW="BTC", OUTFLOW="BTC"), dict(netflow="BTC")),
    "ETH_SUPPLY": (("ETH",), (1,), dict.fromkeys(("ISSUED", "BURNED", "SUPPLY_OPEN", "SUPPLY_CLOSE", "TIPS"), "ETH"),
                   dict(net_issuance="ETH")),
    "ETH_STAKE": (("ETH",), (1,), dict.fromkeys(("ACTIVE_STAKE", "SUPPLY_TOTAL", "LST"), "ETH"), dict(stake_pct="pct")),
    "PENDLE_TVL": (("PENDLE",), (2,), dict(QTY="BASE_UNIT", PRICE="USD_PER_BASE_UNIT"),
                   dict.fromkeys(("tvl_before", "tvl_after", "delta_tvl", "quantity_effect", "price_effect"), "USD")),
    "PENDLE_FEES": (("PENDLE",), (1,), dict.fromkeys(("FEES", "SUPPLIERS", "REVENUE", "INCENTIVES"), "USD"),
                    dict(earnings="USD")),
    "PENDLE_MATURITY": (("PENDLE",), (1,), dict(MATURITY_S="UTC_S", TVL="USD"), _MATURE),
    "FET_NATIVE": (("FET",), (1,), dict(AFET="AFET"), dict(fet_native="FET")),
    "ETF_FLOW": (("BTC", "ETH"), (5, 20), dict(FLOW_USD_M="USD_M", AUM_PREV_USD_M="USD_M"),
                 dict(latest_flow_usd="USD", total_flow_usd="USD", latest_partial_usd="USD", flow_aum_pct="pct")),
    "STABLECOIN_USD": (("USD_PEG",), (2,), dict(SUPPLY_UNITS="USD_PEG_UNITS", PRICE="USD_PER_UNIT"),
                       dict(supply_change_pct="pct", value_before="USD", value_after="USD",
                            value_change_pct="pct", depeg_pct="pct")),
    "MACRO_YIELDS": (("US_MACRO",), (2,), dict(DGS2="PCT_PA", DGS10="PCT_PA"),
                     dict(slope_pp="pp", change_10y_bps="bps")),
}


def _require(condition, code="ESQUEMA_INVALIDO"):
    if not condition:
        raise ValueError(code)


def _keys(obj, keys):
    _require(type(obj) is dict and obj.keys() == set(keys))


def _token(value):
    _require(type(value) is str and _TOKEN.fullmatch(value) is not None)
    return value


def _clock(value, *, optional=False, maximum=_MAX_CLOCK):
    if optional and value is None:
        return None
    _require(type(value) is int and 0 <= value <= maximum)
    return value


def _number(value, *, signed=False, integral=False, max_value=None):
    if value is None:
        return None
    _require(type(value) is str and len(value) <= 62 and _NUMBER.fullmatch(value) is not None)
    _require(not integral or "." not in value)
    parsed = Fraction(Decimal(value))
    _require(not value.startswith("-") or (signed and parsed < 0))
    _require(max_value is None or parsed <= max_value)
    return parsed


def _render(value):
    if value is None or type(value) is str:
        return value
    if not value:
        return "0"
    ctx = Context(prec=24, rounding=ROUND_HALF_EVEN, Emin=-999999, Emax=999999,
                  capitals=1, clamp=0, flags=[], traps=[])
    value = Fraction(value)
    with localcontext(ctx):
        text = format(Decimal(value.numerator) / Decimal(value.denominator), "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def _check_size(obj, maximum):
    raw = json.dumps(obj, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8")
    _require(len(raw) <= maximum, "LIMITE_EXCEDIDO")


def _validate_identity(identity, expected, operation, assets):
    for value in (identity, expected):
        _keys(value, _IDENTITY)
        for key in _IDENTITY:
            _token(value[key])
    _require(identity == expected and identity["provider"] == "SINTETICO" and identity["method"] == operation
             and identity["asset"] in assets, "IDENTIDADE_DIVERGENTE")


def _flags(packet):
    _require(packet["rights_use"] is None or type(packet["rights_use"]) is bool)
    _require(type(packet["complete"]) is bool)


def _windows(raw, counts, daily):
    _require(type(raw) is list)
    _require(len(raw) <= 366, "LIMITE_EXCEDIDO")
    _require(len(raw) in counts)
    windows = []
    for pair in raw:
        _require(type(pair) is list and len(pair) == 2)
        start, end = map(_clock, pair)
        _require(start < end and (not windows or windows[-1][1] <= start))
        if daily:
            _require(end - start == _D and start % _D == 0 and (not windows or windows[-1][1] == start))
        windows.append((start, end))
    return windows


def _members(raw, chain_address):
    _require(type(raw) is list)
    _require(len(raw) <= 50, "LIMITE_EXCEDIDO")
    members = list(map(_token, raw))
    _require(bool(members) and members == sorted(set(members)))
    if chain_address:
        _require(all(name.count(":") == 1 and not name.startswith(":") and not name.endswith(":") for name in members))
    return members


def _read_revision(obj):
    return dict(revision=_clock(obj["revision"], maximum=_MAX_REVISION),
                published_s=_clock(obj["published_s"], optional=True),
                received_s=_clock(obj["received_s"], optional=True))


def _read_records(records, units, identity, members, operation):
    _require(type(records) is list)
    _require(len(records) <= 4096, "LIMITE_EXCEDIDO")
    grouped = {}
    for row in records:
        _keys(row, ("identity", "metric", "member", "unit", "value", *_METADATA))
        _validate_identity(row["identity"], identity, operation, (identity["asset"],))
        metric, member = _token(row["metric"]), _token(row["member"])
        _require(metric in units and type(row["unit"]) is str and row["unit"] == units[metric])
        allowed = ["TOTAL"] if not members or metric == "AUM_PREV_USD_M" else members
        _require(member in allowed)
        start, end = _clock(row["start_s"]), _clock(row["end_s"])
        _require(start < end)
        value = _number(row["value"], signed=metric in _SIGNED, integral=metric in ("AFET", "MATURITY_S", "TXCNT"),
                        max_value=_MAX_CLOCK if metric == "MATURITY_S" else None)
        parsed = {**_read_revision(row), "metric": metric, "member": member, "start_s": start, "end_s": end,
                  "value": value}
        grouped.setdefault((metric, member, start, end), []).append(parsed)
    return grouped


def _select(versions, decision):
    if not versions:
        return "NA_AUSENTE", []
    past = {}
    conflict = False
    for version in versions:
        published, received = version["published_s"], version["received_s"]
        if received is not None and received > decision:
            continue
        if (received is None or published is None or published > received
                or published < version.get("end_s", 0)):
            return "NA_CAUSALIDADE", []
        rev = version["revision"]
        if rev in past and past[rev] != version:
            conflict = True
        past[rev] = version
    if not past:
        return "NA_CAUSALIDADE", []
    ordered = [past[rev] for rev in sorted(past)]
    if conflict or any(a["received_s"] > b["received_s"] for a, b in zip(ordered, ordered[1:])):
        return "NA_CONFLITO", []
    return None, ordered


def _reason(states):
    present = set(states)
    return next((reason for reason in _REASONS if reason in present), None)


class _Unavailable(Exception):
    pass


def _positive(*values):
    if any(v <= 0 for v in values):
        raise _Unavailable("NA_DOMINIO")


def _compatible(condition):
    if not condition:
        raise _Unavailable("NA_INCOMPATIVEL")


class _Result:
    def __init__(self, outputs, operation, identity, market_cut, decision, *, event=False):
        self.outputs = outputs
        self.provenance = {}
        self.fields = {}
        self.event = event
        self.envelope = dict(versao=1, escopo="L5_SINTETICO_OFFLINE", autorizacao_operacional=False,
                             operation=operation, identity=dict(identity), market_cut_s=market_cut,
                             decision_cut_s=decision, estado=None, campos=self.fields, evidencias=[])

    def add(self, name, value=None, rows=(), state="CALCULADO"):
        clock = None
        if state in _VALID:
            clock = max(row["received_s"] for row in rows)
            for row in rows:
                metadata = _REVISION if self.event else _METADATA
                key = row["revision"] if self.event else tuple(row[k] for k in _METADATA[:4])
                self.provenance[key] = {k: row[k] for k in metadata}
        self.fields[name] = dict(estado=state, valor=_render(value), unidade=self.outputs[name], known_at_s=clock)

    def block(self, state):
        for name in self.outputs:
            self.add(name, state=state)
        return self.finish(state)

    def finish(self, state=None):
        if state is None:
            valid = sum(field["estado"] in _VALID for field in self.fields.values())
            if valid == len(self.outputs):
                state = "CALCULADO"
            elif valid:
                state = "PARCIAL"
            else:
                state = _reason(field["estado"] for field in self.fields.values())
        self.envelope.update(estado=state, evidencias=[self.provenance[k] for k in sorted(self.provenance)])
        _check_size(self.envelope, _OUTPUT_BYTES)
        return self.envelope


class _Metrics:
    def __init__(self, catalog, grouped, decision, result):
        self.catalog = catalog
        self.grouped = grouped
        self.decision = decision
        self.result = result
        self.selected = {}

    def lookup(self, key):
        if key not in self.selected:
            if self.catalog[key[0]] != "PERMITIDO":
                outcome = "NA_CATALOGO", None
            else:
                state, timeline = _select(self.grouped.get(key), self.decision)
                if state is not None:
                    outcome = state, None
                elif timeline[-1]["value"] is None:
                    outcome = "NA_AUSENTE", None
                else:
                    outcome = None, timeline[-1]
            self.selected[key] = outcome
        return self.selected[key]

    def calculate(self, names, keys, formula, *, observed=False, partial=False):
        chosen = [self.lookup(key) for key in keys]
        rows = [row for _, row in chosen if row is not None]
        state = _reason(status for status, _ in chosen)
        if state is None or (partial and rows):
            try:
                values = formula(*(row["value"] for row in rows))
                for name, value in zip(names, values):
                    self.result.add(name, value, rows, "OBSERVADO" if observed else "CALCULADO")
                return
            except _Unavailable as exc:
                state = str(exc)
        for name in names:
            self.result.add(name, state=state)


def _key(metric, window, member="TOTAL"):
    return metric, member, *window


def _valuation(mc, rc, supply, price):
    _positive(mc, rc, supply, price)
    _compatible(mc == price * supply)
    realized = rc / supply
    return mc / rc, (mc - rc) / mc, realized, 100 * (price / realized - 1)


def _rp_history(*values):
    prices, realized = [], []
    # All dependencies have already passed selection. Evaluate every day's domain
    # before compatibility so a zero on a later day retains domain precedence.
    _positive(*values)
    for mc, rc, supply, price in zip(values[::4], values[1::4], values[2::4], values[3::4]):
        _, _, rp, _ = _valuation(mc, rc, supply, price)
        prices.append(price)
        realized.append(rp)
    below = 0
    for price, rp in reversed(list(zip(prices, realized))):
        if price >= rp:
            break
        below += 1
    return 100 * (realized[-1] / realized[0] - 1), below, int(below == len(prices))


def _scaled_ratio(numerator, denominator, *, multiplier=1):
    _positive(denominator)
    return multiplier * numerator / denominator


def _eth_supply(issued, burned, opening, closing, population):
    net = issued - burned
    _compatible(population == "EXAUSTIVO_SINTETICO" and net == closing - opening)
    return net,


def _eth_stake(active, total):
    pct = _scaled_ratio(active, total, multiplier=100)
    _compatible(active <= total)
    return pct,


def _tvl(q0, p0, q1, p1):
    _positive(p0, p1)
    v0, v1 = q0 * p0, q1 * p1
    return v0, v1, v1 - v0, (q1 - q0) * p0, q1 * (p1 - p0)


def _earnings(fees, suppliers, revenue, incentives, population):
    _compatible(population == "FEES_SPLIT_SINTETICO" and fees == suppliers + revenue)
    return revenue - incentives,


def _maturity(end, *values):
    buckets = [Fraction(0) for _ in range(5)]
    for maturity, tvl in zip(values[::2], values[1::2]):
        distance = maturity - end
        target = 4 if distance <= 0 else sum(distance > days * _D for days in (7, 30, 90))
        buckets[target] += tvl
    return *buckets, sum(buckets[:4])


def _fet(afet, population):
    _compatible(population == "FETCHHUB4_NATIVE_SINTETICO")
    return afet / 10**18,


def _etf(reader, windows, members):
    latest = [_key("FLOW_USD_M", windows[-1], member) for member in members]
    full = [_key("FLOW_USD_M", window, member) for window in windows for member in members]

    def dollars(*values):
        return 10**6 * sum(values),

    reader.calculate(("latest_flow_usd",), latest, dollars)
    reader.calculate(("total_flow_usd",), full, dollars)
    reader.calculate(("latest_partial_usd",), latest, dollars, partial=True)
    reader.calculate(("flow_aum_pct",), [*latest, _key("AUM_PREV_USD_M", windows[-2])],
                     lambda *values: (_scaled_ratio(sum(values[:-1]), values[-1], multiplier=100),))


def _stable(reader, windows, population):
    first, last = windows
    q0, q1 = _key("SUPPLY_UNITS", first), _key("SUPPLY_UNITS", last)
    p0, p1 = _key("PRICE", first), _key("PRICE", last)

    def pegged(value):
        _compatible(population == "USD_PEG_RECONCILIADO_SINTETICO")
        return value,

    def price(p):
        _positive(p)
        return p

    reader.calculate(("supply_change_pct",), (q0, q1), lambda a, b: pegged(_scaled_ratio(b, a, multiplier=100) - 100))
    reader.calculate(("value_before",), (q0, p0), lambda q, p: pegged(q * price(p)))
    reader.calculate(("value_after",), (q1, p1), lambda q, p: pegged(q * price(p)))

    def value_change(a, p, b, q):
        _positive(a, p, q)
        return pegged(100 * (b * q / (a * p) - 1))

    reader.calculate(("value_change_pct",), (q0, p0, q1, p1), value_change)
    reader.calculate(("depeg_pct",), (p1,), lambda p: pegged(100 * (price(p) - 1)))


def _calculate(operation, reader, windows, members, population, observation, units):
    final = windows[-1]
    names = tuple(reader.result.outputs)
    required = tuple(units)
    if operation == "ETF_FLOW":
        _etf(reader, windows, members)
        return
    if operation == "STABLECOIN_USD":
        _stable(reader, windows, population)
        return
    if operation == "MACRO_YIELDS":
        d10 = _key("DGS10", final)
        reader.calculate(("slope_pp",), (d10, _key("DGS2", final)), lambda a, b: (a - b,))
        reader.calculate(("change_10y_bps",), (d10, _key("DGS10", windows[0])), lambda a, b: (100 * (a - b),))
        return
    if operation == "OBSERVACAO":
        def observe(value):
            if observation == "DTWEXBGS":
                _positive(value)
            return value,
        reader.calculate(names, (_key(observation, final),), observe, observed=True)
        return
    if operation == "PENDLE_MATURITY":
        keys = [_key(metric, final, member) for member in members for metric in required]
        reader.calculate(names, keys, lambda *values: _maturity(final[1], *values))
        return
    if operation == "ETH_SUPPLY":
        required = ("ISSUED", "BURNED", "SUPPLY_OPEN", "SUPPLY_CLOSE")
    if operation == "ETH_STAKE":
        required = ("ACTIVE_STAKE", "SUPPLY_TOTAL")
    formulas = {
        "BTC_VALUATION": _valuation,
        "BTC_RP_HISTORY": _rp_history,
        "BTC_PUELL": lambda *v: (_scaled_ratio(v[-1], sum(v), multiplier=365),),
        "BTC_SOPR": lambda a, b: (_scaled_ratio(a, b),),
        "BTC_NETFLOW": lambda a, b: (a - b,),
        "ETH_SUPPLY": lambda *v: _eth_supply(*v, population),
        "ETH_STAKE": _eth_stake,
        "PENDLE_TVL": _tvl,
        "PENDLE_FEES": lambda *v: _earnings(*v, population),
        "FET_NATIVE": lambda a: _fet(a, population),
    }
    reader.calculate(names, [_key(metric, window) for window in windows for metric in required], formulas[operation])


def slow_metrics(operation, packet, *, expected_identity, market_cut_s, decision_cut_s):
    """Evaluate one method and population at the supplied synthetic cuts."""
    _require(type(operation) is str and (operation in _OPERATIONS or operation == "OBSERVACAO"))
    _keys(packet, ("identity", "rights_use", "catalog", "complete", "next_page_token", "next_page_url",
                   "params", "records"))
    identity, params = packet["identity"], packet["params"]
    extra = {"OBSERVACAO": ("metric",), "ETF_FLOW": ("members", "calendar_known_at_s"), "PENDLE_MATURITY": ("members",)}
    param_keys = extra.get(operation, ())
    _keys(params, ("windows", *param_keys))
    observation = None
    if operation == "OBSERVACAO":
        _validate_identity(identity, expected_identity, operation, _OBSERVATIONS)
        observation = _token(params["metric"])
        options = _OBSERVATIONS[identity["asset"]]
        _require(observation in options)
        units, outputs, counts = {observation: options[observation]}, {"observation": options[observation]}, (1,)
    else:
        assets, counts, units, outputs = _OPERATIONS[operation]
        _validate_identity(identity, expected_identity, operation, assets)
    _flags(packet)
    _require(type(packet["next_page_token"]) is bool and type(packet["next_page_url"]) is bool)
    catalog = packet["catalog"]
    _keys(catalog, units)
    _require(all(type(value) is str and value in ("PERMITIDO", "PENDENTE", "NEGADO") for value in catalog.values()))
    market_cut, decision = map(_clock, (market_cut_s, decision_cut_s))
    windows = _windows(params["windows"], counts, operation not in ("ETF_FLOW", "MACRO_YIELDS", "OBSERVACAO"))
    members = _members(params["members"], operation == "PENDLE_MATURITY") if "members" in param_keys else []
    calendar = _clock(params["calendar_known_at_s"]) if operation == "ETF_FLOW" else 0
    grouped = _read_records(packet["records"], units, identity, members, operation)
    _check_size(packet, _INPUT_BYTES)
    result = _Result(outputs, operation, identity, market_cut, decision)
    if packet["rights_use"] is not True:
        return result.block("DIREITO_PENDENTE")
    if not windows[-1][1] <= market_cut <= decision or calendar > decision:
        return result.block("NA_CAUSALIDADE")
    if not packet["complete"] or packet["next_page_token"] or packet["next_page_url"]:
        return result.block("NA_COBERTURA")
    reader = _Metrics(catalog, grouped, decision, result)
    _calculate(operation, reader, windows, members, identity["population"], observation, units)
    return result.finish()


def _event_versions(raw, event_id, identity):
    _require(type(raw) is list)
    _require(len(raw) <= 400, "LIMITE_EXCEDIDO")
    timeline = []
    clocks = ("scheduled_s", "event_s", "actual_first_published_s", "consensus_known_s")
    for version in raw:
        _keys(version, ("identity", "event_id", "status", "actual", "consensus", *clocks, *_REVISION))
        _validate_identity(version["identity"], identity, "EVENT", (identity["asset"],))
        _require(_token(version["event_id"]) == event_id, "IDENTIDADE_DIVERGENTE")
        status = version["status"]
        _require(type(status) is str and status in _STATUSES)
        event = dict(status=status, **_read_revision(version),
                     **{name: _clock(version[name], optional=True) for name in clocks})
        event.update(actual=_number(version["actual"], signed=True), consensus=_number(version["consensus"], signed=True))
        if identity["asset"] != "US_MACRO":
            _require(event["actual"] is None and event["consensus"] is None)
        if status != "EXECUTADO":
            _require(all(event[key] is None for key in ("event_s", "actual", "actual_first_published_s")))
        timeline.append(event)
    return timeline


def _surprise(timeline, latest, decision):
    first = next((v for v in timeline if v["actual"] is not None), None)
    if first is None:
        return ("NA_CAUSALIDADE" if latest["actual_first_published_s"] is not None else "NA_AUSENTE"), None, ()
    first_s = first["actual_first_published_s"]
    if (first_s is None or first_s != first["published_s"] or first["event_s"] is None
            or not first["event_s"] <= first_s <= decision or latest["actual_first_published_s"] != first_s
            or not latest["event_s"] <= first_s <= latest["published_s"]
            or any(v["actual"] is not None and v["actual_first_published_s"] != first_s for v in timeline)):
        return "NA_CAUSALIDADE", None, ()
    consensus, known = first["consensus"], first["consensus_known_s"]
    if consensus is None or known is None:
        return "NA_AUSENTE", None, ()
    if known >= first_s:
        return "NA_CAUSALIDADE", None, ()
    return "CALCULADO", first["actual"] - consensus, (first, latest)


def slow_event(packet, *, expected_identity, market_cut_s, decision_cut_s):
    """Evaluate a synthetic agenda or publication without looking past the decision."""
    _keys(packet, ("identity", "rights_use", "complete", "event_id", "versions"))
    identity = packet["identity"]
    _validate_identity(identity, expected_identity, "EVENT", ("FET", "PENDLE", "US_MACRO"))
    _flags(packet)
    market_cut, decision = map(_clock, (market_cut_s, decision_cut_s))
    versions = _event_versions(packet["versions"], _token(packet["event_id"]), identity)
    _check_size(packet, _INPUT_BYTES)
    result = _Result(_EVENT, "EVENT", identity, market_cut, decision, event=True)
    if packet["rights_use"] is not True:
        return result.block("DIREITO_PENDENTE")
    if market_cut > decision:
        return result.block("NA_CAUSALIDADE")
    if not packet["complete"]:
        return result.block("NA_COBERTURA")
    state, timeline = _select(versions, decision)
    if state is not None:
        return result.block(state)
    latest = timeline[-1]
    schedule, event, status = (latest[k] for k in ("scheduled_s", "event_s", "status"))
    result.add("scheduled_s", schedule, (latest,), "OBSERVADO" if schedule is not None else "NA_AUSENTE")
    if status == "EXECUTADO" and (event is None or event > min(market_cut, latest["published_s"])):
        for name in ("status_evento", "event_s", "surprise_pp"):
            result.add(name, state="NA_CAUSALIDADE")
        return result.finish()
    result.add("status_evento", status, (latest,), "OBSERVADO")
    result.add("event_s", event, (latest,), "OBSERVADO" if event is not None else "NA_AUSENTE")
    if status == "EXECUTADO" and identity["asset"] == "US_MACRO":
        state, value, rows = _surprise(timeline, latest, decision)
        result.add("surprise_pp", value, rows, state)
    else:
        result.add("surprise_pp", state="NA_AUSENTE")
    return result.finish()
