"""Offline synthetic reassembly of the existing analytical input surface.

The manifest binds the inputs to a trusted fixture. It grants no operational
rights and cannot turn projections or trading records into complete candles.
"""

from collections import Counter
from collections.abc import Mapping
from copy import deepcopy
from dataclasses import asdict
from hashlib import sha256
from math import isfinite
import re

from .analysis import Settings
from .f5_planner import plan, revalidate
from .informational_evidence import attach_full_evidence
from .market import BITSTAMP, DAY, MARKETS, REPORT_PERIODS, Candle, period_boundary, utc_text
from .parity import ObservedSpot
from .report import build_private_report, build_report
from .strategic_context import (ContextRejected, MACRO_PERIODS, canonical_bytes,
                                check_candles, config_hash, cut_epoch, native_source)

_ENGINE = "c52bc305d83715179cb95bc1281385049da8324e"
_KEYS = tuple((market, period) for market in MARKETS for period in REPORT_PERIODS)
_MACRO_KEYS = tuple(key for key in _KEYS if key[1] in MACRO_PERIODS)
_CAP = 8 * 1024 * 1024
_HEX = re.compile(r"[0-9a-f]{64}")
_ORIGIN = re.compile(r"[A-Za-z0-9_.:-]{1,100}")
_CURRENT_FIELDS = ("market", "period", "source", "observed_at", "known_at", "bars")
_REF_FIELDS = _CURRENT_FIELDS + ("origin_id", "origin_cut", "valid_until", "revision_current",
                                "rights_use", "rights_reuse", "config_sha256", "engine_sha")
_EXPECTED_FIELDS = ("market", "period", "source", "current_digest", "reference_digest",
                    "config_sha256", "engine_sha")


def _check(condition, code="ESQUEMA_INVALIDO"):
    if not condition:
        raise ValueError(code)


def _bytes(value):
    try:
        return canonical_bytes(value)
    except (ValueError, ArithmeticError, TypeError):
        raise ValueError("ESQUEMA_INVALIDO") from None


def _bounded(raw):
    _check(len(raw) <= _CAP, "LIMITE_EXCEDIDO")


def _canonical_size(arrays, ticks, settings, market_cut, decision_cut, profile):
    # Account for the exact enclosing canonical bytes without retaining OHLCV JSON.
    envelope = dict(current=[], references=[], expected=[], ticks={key: list(tick) for key, tick in ticks.items()},
                    settings=asdict(settings), market_cut=market_cut, decision_cut=decision_cut, profile=profile)
    size = len(_bytes(envelope))
    for lengths in arrays:
        size += sum(lengths) + max(0, len(lengths) - 1)
    _check(size <= _CAP, "LIMITE_EXCEDIDO")


def _by_key(rows, fields, keys, *, reference=False):
    _check(type(rows) is list)
    _check(len(rows) <= len(keys), "LIMITE_EXCEDIDO")
    _check(len(rows) == len(keys), "REFERENCIA_INSUFICIENTE" if reference else "ESQUEMA_INVALIDO")
    table = {}
    for row in rows:
        _check(type(row) is dict)
        if reference:
            _check("bars" in row, "REFERENCIA_INSUFICIENTE")
        _check(row.keys() == set(fields))
        key = (row["market"], row["period"])
        _check(all(type(value) is str for value in key))
        _check(key in keys and row["source"] == native_source(key[0]), "IDENTIDADE_DIVERGENTE")
        _check(key not in table, "IDENTIDADE_DIVERGENTE")
        table[key] = row
    return table


def _tick_map(ticks):
    _check(isinstance(ticks, Mapping) and ticks.keys() == MARKETS.keys(), "IDENTIDADE_DIVERGENTE")
    result = {}
    for market in MARKETS:
        pair = ticks[market]
        _check(type(pair) in (tuple, list) and len(pair) == 2 and pair[1] == "sintetico")
        tick = pair[0]
        try:
            _check(type(tick) in (int, float) and tick > 0 and isfinite(tick))
        except OverflowError:
            raise ValueError("ESQUEMA_INVALIDO") from None
        result[market] = (tick, "sintetico")
    return result


def _record_bytes(row):
    return _bytes({**row, "bars": [asdict(bar) for bar in row["bars"]]})


def _descriptor(row, config, *, macro):
    _check(row["config_sha256"] == config and row["engine_sha"] == _ENGINE, "IDENTIDADE_DIVERGENTE")
    current, reference = row["current_digest"], row["reference_digest"]
    _check(type(current) is str and _HEX.fullmatch(current), "HASH_DIVERGENTE")
    if macro:
        _check(type(reference) is str and _HEX.fullmatch(reference), "HASH_DIVERGENTE")
    else:
        _check(reference is None, "HASH_DIVERGENTE")


def _integer_clocks(*values):
    # Existing UTC validator also rejects seconds outside the calendar range.
    try:
        for value in values:
            cut_epoch(value)
    except (ValueError, ArithmeticError, OSError):
        raise ValueError("NA_CAUSALIDADE") from None


def _bars(value, market, period, observed, maximum):
    _check(type(value) is list)
    _check(len(value) <= maximum, "LIMITE_EXCEDIDO")
    _check(all(type(bar) is Candle and type(bar.closed) is bool for bar in value))
    for bar in value:
        _check(type(bar.start) is int and type(bar.end) is int)
        _check(bar.end <= observed if bar.closed else bar.start <= observed < bar.end, "NA_CAUSALIDADE")
    try:
        check_candles(value, period, observed)
        if value:
            utc_text(value[0].start)
            utc_text(value[-1].end)
    except (ContextRejected, OSError, ArithmeticError, ValueError):
        raise ValueError("ESQUEMA_INVALIDO") from None
    for bar in value:
        counts = (bar.trades, bar.taker_buy_trades)
        _check(all(n is None or type(n) is int and n >= 0 for n in counts))
        if all(n is not None for n in counts):
            _check(counts[1] <= counts[0])
        _check(bar.taker_buy_quote is None or bar.volume_quote is not None)
        if market == BITSTAMP:
            _check(all(n is None for n in (*counts, bar.volume_quote, bar.taker_buy_base,
                                          bar.taker_buy_quote)), "IDENTIDADE_DIVERGENTE")


def _check_current(row, key, market_cut, decision_cut, history):
    _integer_clocks(row["observed_at"], row["known_at"])
    _check(row["observed_at"] == market_cut <= row["known_at"] <= decision_cut, "NA_CAUSALIDADE")
    macro = key[1] in MACRO_PERIODS
    bars = row["bars"]
    _bars(bars, *key, market_cut, 1 if macro else history + 1)
    closed = sum(bar.closed for bar in bars)
    _check(not macro or not closed, "ESQUEMA_INVALIDO")
    _check(closed <= history, "LIMITE_EXCEDIDO")


def _check_reference(row, key, market_cut, decision_cut, history, config):
    _check(row["config_sha256"] == config and row["engine_sha"] == _ENGINE, "IDENTIDADE_DIVERGENTE")
    _check(type(row["origin_id"]) is str and _ORIGIN.fullmatch(row["origin_id"]), "IDENTIDADE_DIVERGENTE")
    _check(row["rights_use"] is True and row["rights_reuse"] is True, "DIREITO_PENDENTE")
    _check(row["revision_current"] is True, "REFERENCIA_INSUFICIENTE")
    origin, observed, known, expiry = (row[name] for name in ("origin_cut", "observed_at", "known_at", "valid_until"))
    _integer_clocks(origin, observed, known)
    _check(type(expiry) is int, "REFERENCIA_EXPIRADA")
    _integer_clocks(expiry)
    _check(origin == observed == known <= market_cut, "NA_CAUSALIDADE")
    _check(decision_cut < min(expiry, origin + DAY, period_boundary(origin, "1d", 1)), "REFERENCIA_EXPIRADA")
    bars = row["bars"]
    _check(type(bars) is list and bars, "REFERENCIA_INSUFICIENTE")
    _bars(bars, *key, observed, history)
    _check(all(bar.closed for bar in bars), "REFERENCIA_INSUFICIENTE")
    period = key[1]
    _check(bars[-1].end == period_boundary(origin, period) == period_boundary(market_cut, period),
           "REFERENCIA_INSUFICIENTE")


def _planner_expiries(refs, descriptors, market_cut, decision_cut, config):
    nodes, evidence = [], []
    cuts = {}
    for key in _MACRO_KEYS:
        ref = refs[key]
        market, period = key
        identifier = f"{market}:{period}"
        common = dict(identity=f"{ref['source']}|spot|{market}|{period}", config_id=config,
                      method_id="L2_SERIE_COMPLETA_V1", permission_scope_id="L2_SYNTHETIC_ONLY",
                      reference_policy="ESTRATEGICO_V1")
        end = period_boundary(market_cut, period)
        nodes.append(dict(common, id=identifier, family="D02", kind="SOURCE", deps=[], required=True,
                          clock_sensitive=False, expected_end=end, consult_allowed=False, reuse_allowed=True, cost=0))
        origin = ref["origin_cut"]
        evidence.append(dict(common, node_id=identifier, origin_id=ref["origin_id"], known_at=ref["known_at"],
                             observed_at=ref["observed_at"], closed_end=end, valid_until=ref["valid_until"],
                             as_of_origin=origin, clock_cut=origin, kind="REFERENCE", input_signature=[],
                             input_digest=descriptors[key]["reference_digest"], integrity_ok=True,
                             rights_use=True, rights_reuse=True, sufficient=True, revision_current=True))
        cuts[identifier] = (key, min(ref["valid_until"], origin + DAY, period_boundary(origin, "1d", 1)))
    try:
        result = plan(nodes, evidence, mode="AUTO", reuse=True, market_cut=market_cut,
                      decision_cut=decision_cut, budget=0)
        _check(result["budget"] == {"inicial": 0, "usado": 0, "restante": 0}, "PLANO_INVALIDO")
        _check(len(result["nos"]) == len(cuts) and {n["id"] for n in result["nos"]} == cuts.keys(),
               "PLANO_INVALIDO")
        for row in result["nos"]:
            _, expiry = cuts[row["id"]]
            _check((row["acao"], row["estado"], row["valid_until"], row["cost_reserved"]) ==
                   ("REUTILIZAR", "EVIDENCIA_VALIDA", expiry, 0), "PLANO_INVALIDO")
            _check(revalidate(row, consumption_cut=decision_cut)["estado"] == "EVIDENCIA_VALIDA", "PLANO_INVALIDO")
    except (ValueError, TypeError, KeyError):
        raise ValueError("PLANO_INVALIDO") from None
    return dict(cuts.values())


class _MemorySource:
    def __init__(self, series, ticks, history, cut):
        self._series, self._ticks, self._history, self._cut = series, ticks, history, cut
        self.candle_calls = []
        self.ticks_calls = 0

    def candles(self, market, period, history, as_of, include_open=True):
        key = market, period
        _check(history == self._history and as_of == self._cut and key in self._series
               and type(include_open) is bool, "IDENTIDADE_DIVERGENTE")
        self.candle_calls.append(key)
        return [bar for bar in self._series[key] if include_open or bar.closed]

    def price_ticks(self):
        self.ticks_calls += 1
        return dict(self._ticks)


def recompose_report(*, current, references, expected, ticks, market_cut, decision_cut, settings, profile="CORE"):
    """Compose complete synthetic series and evaluate the unchanged legacy core."""
    _check(profile in ("CORE", "P04_SPOT") and type(settings) is Settings)
    _integer_clocks(market_cut, decision_cut)
    _check(market_cut <= decision_cut, "NA_CAUSALIDADE")
    _check(type(settings.historico) is int and 100 <= settings.historico <= 250, "LIMITE_EXCEDIDO")
    settings = deepcopy(settings)
    try:
        config = config_hash(settings)
        # Monthly bars require both surrounding calendar boundaries to exist.
        period_boundary(market_cut, "1M", -1)
        period_boundary(market_cut, "1M", 1)
    except (ValueError, OSError, ArithmeticError):
        raise ValueError("ESQUEMA_INVALIDO") from None
    ticks = _tick_map(ticks)
    descriptors = _by_key(expected, _EXPECTED_FIELDS, _KEYS)
    currents = _by_key(current, _CURRENT_FIELDS, _KEYS)
    refs = _by_key(references, _REF_FIELDS, _MACRO_KEYS, reference=True)
    sizes = ([], [], [])
    total = 0
    for key in _KEYS:
        descriptor = descriptors[key]
        row = currents[key]
        ref = refs.get(key)
        _descriptor(descriptor, config, macro=key in refs)
        _check_current(row, key, market_cut, decision_cut, settings.historico)
        if ref is not None:
            _check_reference(ref, key, market_cut, decision_cut, settings.historico, config)
            reference_raw = _record_bytes(ref)
            _check(sha256(reference_raw).hexdigest() == descriptor["reference_digest"], "HASH_DIVERGENTE")
            sizes[1].append(len(reference_raw))
        current_raw = _record_bytes(row)
        _check(sha256(current_raw).hexdigest() == descriptor["current_digest"], "HASH_DIVERGENTE")
        sizes[0].append(len(current_raw))
        sizes[2].append(len(_bytes(descriptor)))
        total += len(row["bars"]) + (len(ref["bars"]) if ref is not None else 0)
    _check(total <= min(45 * (settings.historico + 1), 11295), "LIMITE_EXCEDIDO")
    _canonical_size(sizes, ticks, settings, market_cut, decision_cut, profile)
    expiries = _planner_expiries(refs, descriptors, market_cut, decision_cut, config)

    provenance, series, available = [], {}, 0
    for key in _KEYS:
        row, desc, ref = currents[key], descriptors[key], refs.get(key)
        combined = tuple(ref["bars"]) + tuple(row["bars"]) if ref is not None else tuple(row["bars"])
        closed = [bar for bar in combined if bar.closed]
        opened = bool(combined and not combined[-1].closed)
        available += bool(ref is not None and opened)
        series[key] = combined
        provenance.append({**desc, "closed_kind": "REFERENCE" if ref is not None else "CURRENT",
                           "closed_digest": sha256(_bytes([asdict(bar) for bar in closed])).hexdigest(),
                           "origin_id": ref["origin_id"] if ref is not None else None,
                           "origin_cut": ref["origin_cut"] if ref is not None else None,
                           "known_at": ref["known_at"] if ref is not None else None, "valid_until": expiries.get(key),
                           "current_known_at": row["known_at"], "current_open": "CURRENT" if opened else "NA",
                           "fim_fechado": closed[-1].end if closed else None, "contagem_fechados": len(closed)})

    adapter = _MemorySource(series, ticks, settings.historico, market_cut)
    observed = ObservedSpot(adapter)
    if profile == "CORE":
        report = build_report(observed, market_cut, settings, include_history=False, positions=None,
                              archive_dir=None, derivatives=None, public=True)
    else:
        report = build_private_report(observed, market_cut, settings, derivatives=None,
                                      p04_scopes=("binance_analytics",))
    attach_full_evidence(report, observed.observed, market_cut, settings)
    _check(Counter(adapter.candle_calls) == Counter(_KEYS) and adapter.ticks_calls == 1, "PLANO_INVALIDO")
    result = {"versao": 1, "escopo": "L2_SINTETICO_OFFLINE", "autorizacao_operacional": False, "relatorio": report,
              "proveniencia": {"market_cut": market_cut, "decision_cut": decision_cut, "engine_sha": _ENGINE,
                               "config_sha256": config, "profile": profile, "series": provenance},
              "acessos_logicos": {"current_intraday": 30, "reference_macro": 15,
                                 "current_macro_open_available": available,
                                 "adapter_candles": len(adapter.candle_calls), "adapter_ticks": adapter.ticks_calls}}
    _bounded(_bytes(result))
    return result
