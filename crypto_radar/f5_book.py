"""Pure order-book diagnostics over normalized synthetic snapshots."""

from decimal import Context, Decimal, ROUND_HALF_EVEN, localcontext
from fractions import Fraction
import json
import re

_IDENTITIES = {
    "BITSTAMP:BTCUSD": ("BITSTAMP_SPOT_ORDER_BOOK", "btcusd", "BTC", "USD", None),
    "BINANCE:BTCUSDT": ("BINANCE_SPOT_DEPTH", "BTCUSDT", "BTC", "USDT", 100),
    "BINANCE:ETHUSDT": ("BINANCE_SPOT_DEPTH", "ETHUSDT", "ETH", "USDT", 100),
    "BINANCE:PENDLEUSDT": ("BINANCE_SPOT_DEPTH", "PENDLEUSDT", "PENDLE", "USDT", 100),
    "BINANCE:FETUSDT": ("BINANCE_SPOT_DEPTH", "FETUSDT", "FET", "USDT", 100),
}
_IDENTITY = ("source", "product", "base", "quote", "requested_limit")
_TIME_FIELDS = ("request_start_us", "received_us", "rtt_us", "last_update_id", "timestamp_s", "microtimestamp_us")
_DERIVED_TIMES = ("known_at_us", "posterior_ao_corte_mercado", "idade_observacao_us",
                  "idade_evento_recebimento_us", "idade_evento_decisao_us", "clock_skew_tolerado")
_INPUT_KEYS = frozenset((*_IDENTITY, *_TIME_FIELDS, "market", "bids", "asks", "rights_use"))
_DECIMAL = re.compile(r"(?:0|[1-9][0-9]{0,11})(?:\.[0-9]{1,12})?")
_BANDS = (10, 25, 50, 100)
_BPS = 10000
_SECOND = 1_000_000
_MAX_UTC = 253402300799999999
_MAX_INPUT = 1024 * 1024
_MAX_OUTPUT = 25 * 1024


def _require(condition, code="ESQUEMA_INVALIDO"):
    if not condition:
        raise ValueError(code)


def _integer(value, maximum):
    return type(value) is int and 0 <= value <= maximum


def _positive_decimal(value):
    _require(type(value) is str and len(value) <= 25 and _DECIMAL.fullmatch(value) is not None)
    parsed = Fraction(Decimal(value))
    _require(parsed > 0)
    return parsed


def _render(value):
    if value is None:
        return None
    if value == 0:
        return "0"
    # Explicit precision and rounding keep display independent of the caller's context.
    ctx = Context(prec=24, rounding=ROUND_HALF_EVEN, Emin=-999999, Emax=999999,
                  capitals=1, clamp=0, flags=[], traps=[])
    with localcontext(ctx):
        text = format(Decimal(value.numerator) / Decimal(value.denominator), "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def _check_size(value, maximum):
    raw = json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8")
    _require(len(raw) <= maximum, "LIMITE_EXCEDIDO")


def _identity(snapshot, expected_market):
    market = snapshot["market"]
    _require(type(expected_market) is str and expected_market in _IDENTITIES, "IDENTIDADE_DIVERGENTE")
    _require(type(market) is str and all(type(snapshot[key]) is str for key in _IDENTITY[:-1]))
    limit = snapshot["requested_limit"]
    _require(limit is None or type(limit) is int)
    _require(market == expected_market
             and tuple(snapshot[key] for key in _IDENTITY) == _IDENTITIES[expected_market],
             "IDENTIDADE_DIVERGENTE")
    return {"market": market, **{key: snapshot[key] for key in _IDENTITY}}


def _times(snapshot, market_cut, decision_cut):
    request, received, rtt, update_id, stamp, event = (snapshot[key] for key in _TIME_FIELDS)
    _require(all(_integer(value, _MAX_UTC) for value in (market_cut, decision_cut, request, received)))
    _require(_integer(rtt, 60 * _SECOND))
    if snapshot["market"] == "BITSTAMP:BTCUSD":
        _require(update_id is None and _integer(stamp, _MAX_UTC // _SECOND) and _integer(event, _MAX_UTC))
        _require(stamp == event // _SECOND)
    else:
        _require(_integer(update_id, 2**63 - 1) and stamp is None and event is None)
    return {"market_cut_us": market_cut, "decision_cut_us": decision_cut,
            **{key: snapshot[key] for key in _TIME_FIELDS}, **dict.fromkeys(_DERIVED_TIMES)}


def _classify_time(times):
    cut, decision, request, received, rtt = (times[k] for k in
        ("market_cut_us", "decision_cut_us", "request_start_us", "received_us", "rtt_us"))
    event = times["microtimestamp_us"]
    if request > received or cut > decision or received > decision:
        return None, {}
    if event is not None and (event > decision or event > received + _SECOND):
        return None, {}
    age_receive = received - event if event is not None else None
    age_decision = decision - event if event is not None else None
    skew = age_receive is not None and age_receive < 0
    age = decision - received
    delayed = (rtt > 2 * _SECOND or age > 60 * _SECOND
               or age_receive is not None and (age_receive > 5 * _SECOND or age_decision > 5 * _SECOND))
    if delayed or skew:
        state = "OBSERVACIONAL"
    elif event is None:
        state = "IDADE_EVENTO_DESCONHECIDA"
    else:
        state = "DENTRO_LIMITES_SINTETICOS"
    return state, {
        "known_at_us": received, "posterior_ao_corte_mercado": received > cut, "idade_observacao_us": age,
        "idade_evento_recebimento_us": age_receive, "idade_evento_decisao_us": age_decision,
        "clock_skew_tolerado": skew,
    }


def _levels(raw, maximum):
    _require(type(raw) is list)
    _require(len(raw) <= maximum, "LIMITE_EXCEDIDO")
    result = []
    for pair in raw:
        _require(type(pair) is list and len(pair) == 2)
        result.append(tuple(_positive_decimal(value) for value in pair))
    return result


def _valid_book(bids, asks):
    return (bool(bids and asks) and bids[0][0] < asks[0][0]
            and all(left[0] > right[0] for left, right in zip(bids, bids[1:]))
            and all(left[0] < right[0] for left, right in zip(asks, asks[1:])))


def _depth(levels, bound, *, bid):
    base = quote = Fraction(0)
    for price, quantity in levels:
        if (price < bound if bid else price > bound):
            break
        base += quantity
        quote += price * quantity
    return base, quote


def _bands(bids, asks, mid, bid_reach, ask_reach):
    result = []
    for band in _BANDS:
        width = mid * Fraction(band, _BPS)
        bid_base, bid_quote = _depth(bids, mid - width, bid=True)
        ask_base, ask_quote = _depth(asks, mid + width, bid=False)
        bid_full, ask_full = bid_reach >= band, ask_reach >= band
        imbalance = ((bid_quote - ask_quote) / (bid_quote + ask_quote)
                     if bid_full and ask_full and bid_quote + ask_quote else None)
        result.append({
            "bps": band, "bid_base": _render(bid_base), "bid_quote": _render(bid_quote),
            "ask_base": _render(ask_base), "ask_quote": _render(ask_quote),
            "cobertura_bid": "COMPLETA" if bid_full else "LIMITE_INFERIOR",
            "cobertura_ask": "COMPLETA" if ask_full else "LIMITE_INFERIOR",
            "imbalance": _render(imbalance),
        })
    return result


def _walk(levels, mid, target, quote_reference, *, buy):
    remaining = target
    filled_base = filled_quote = Fraction(0)
    for price, available in levels:
        quantity = min(available, remaining / price if buy else remaining)
        quote = quantity * price
        filled_base += quantity
        filled_quote += quote
        remaining -= quote if buy else quantity
        if not remaining:
            break
    average = slip = mid_cost = None
    if filled_base:
        average = filled_quote / filled_base
        side = 1 if buy else -1
        slip = side * _BPS * (average / levels[0][0] - 1)
        mid_cost = side * _BPS * (average / mid - 1)
    return {
        "lado": "BUY" if buy else "SELL", "alvo_unidade": "QUOTE" if buy else "BASE", "alvo": _render(target),
        "referencia_quote": _render(quote_reference),
        "estado": "LIQUIDEZ_EXIBIDA_INSUFICIENTE" if remaining else "COMPLETO",
        "base_preenchivel": _render(filled_base), "quote_preenchivel": _render(filled_quote),
        "fracao_preenchivel": _render((target - remaining) / target), "preco_medio_observado": _render(average),
        "slippage_bps": _render(slip), "custo_mid_bps": _render(mid_cost),
        "custo_apenas_parcela": bool(remaining), "fee_incluida": False,
    }


def _metrics(bids, asks, quote_sizes, sell_base):
    best_bid, best_ask = bids[0][0], asks[0][0]
    mid = (best_bid + best_ask) / 2
    bid_reach = _BPS * (mid - bids[-1][0]) / mid
    ask_reach = _BPS * (asks[-1][0] - mid) / mid
    walks = []
    for size in quote_sizes:
        walks.append(_walk(asks, mid, size, size, buy=True))
        walks.append(_walk(bids, mid, size / mid, size, buy=False))
    if sell_base is not None:
        walks.append(_walk(bids, mid, sell_base, None, buy=False))
    return {
        "best_bid": _render(best_bid), "best_ask": _render(best_ask), "mid": _render(mid),
        "spread_bps": _render(_BPS * (best_ask - best_bid) / mid),
        "alcance_bid_bps": _render(bid_reach), "alcance_ask_bps": _render(ask_reach),
        "bandas": _bands(bids, asks, mid, bid_reach, ask_reach), "walks": walks,
    }


def book_snapshot(snapshot, *, expected_market, market_cut_us, decision_cut_us,
                  quote_sizes=("500", "1000", "2000"), sell_base=None):
    """Describe displayed liquidity in one market and at its declared cut."""
    _require(type(snapshot) is dict and snapshot.keys() == _INPUT_KEYS)
    _require(type(snapshot["rights_use"]) is bool)
    identity = _identity(snapshot, expected_market)
    times = _times(snapshot, market_cut_us, decision_cut_us)
    _require(type(quote_sizes) in (tuple, list) and 1 <= len(quote_sizes) <= 3)
    targets = tuple(map(_positive_decimal, quote_sizes))
    _require(len(set(targets)) == len(targets))
    sell = _positive_decimal(sell_base) if sell_base is not None else None
    level_cap = identity["requested_limit"] or 5000
    bids = _levels(snapshot["bids"], level_cap)
    asks = _levels(snapshot["asks"], level_cap)
    _check_size({"snapshot": snapshot, "expected_market": expected_market, "market_cut_us": market_cut_us,
                 "decision_cut_us": decision_cut_us, "quote_sizes": quote_sizes, "sell_base": sell_base}, _MAX_INPUT)

    temporal, metrics = None, None
    if not snapshot["rights_use"]:
        state = "DIREITO_PENDENTE"
    else:
        time_state, derived_times = _classify_time(times)
        if time_state is None:
            state = "NA_CAUSALIDADE"
        elif not _valid_book(bids, asks):
            state = "LIVRO_INVALIDO"
        else:
            state, temporal = "CALCULADO", time_state
            times.update(derived_times)
            metrics = _metrics(bids, asks, targets, sell)

    output = {
        "versao": 1, "escopo": "L3_SINTETICO_OFFLINE", "autorizacao_operacional": False,
        "estado": state, "estado_temporal": temporal, "identidade": identity, "tempo": times,
        "niveis_recebidos": {"bids": len(bids), "asks": len(asks)}, "metricas": metrics,
    }
    _check_size(output, _MAX_OUTPUT)
    return output
