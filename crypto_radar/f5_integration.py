"""Local integration boundaries for synthetic Phase 5 evidence."""

from copy import deepcopy
from decimal import Decimal
from hashlib import sha256
import json
import re

_ENGINE = "c52bc305d83715179cb95bc1281385049da8324e"
_SCOPE = "G2A_SINTETICO_LOCAL"
_CLOCK_MAX = 253402300799
_INPUT_LIMIT = 1024**2
_OUTPUT_LIMIT = 512*1024
_TOKEN = re.compile(r"[A-Za-z0-9_.:-]{1,100}")
_HEX = re.compile(r"[a-f0-9]{64}")
_DECIMAL = re.compile(r"(?:0|[1-9][0-9]{0,11})(?:\.[0-9]{1,12})?")
_OHLC = ("open", "high", "low", "close")
_IDENTITY = ("market", "source", "product", "base", "quote", "period")
_SPOT = {f"BINANCE:{base}USDT": ("BINANCE_SPOT_KLINES", base+"USDT", base, "USDT")
         for base in ("BTC", "ETH", "PENDLE", "FET")}
_SPOT["BITSTAMP:BTCUSD"] = ("BITSTAMP_SPOT_OHLC", "BTC/USD", "BTC", "USD")
_QUALITY = ("mode", "technical", "operational", "coinalyze", "kraken", "permissions", "reference")
_CLOCKS = ("market_cut_s", "decision_cut_s", "observed_at_s", "known_at_s", "valid_until_s")
_VALIDATION = ("NORMALIZADO", "VALIDADO", "VALIDADO COM DIVERGÊNCIAS", "SÉRIE INVÁLIDA",
               "PARIDADE INSUFICIENTE", "SEM CANDLES VÁLIDOS", "PREÇO DIVERGENTE",
               "CONSULTA NÃO NECESSÁRIA", "SEM CONTRATO VALIDADO", "SEM OBSERVAÇÕES")
_SOURCE_REASON_ORDER = ("DIREITO_PENDENTE", "ORCAMENTO", "HTTP", "INVALIDO", "INCOMPATIVEL", "ATRASO",
                        "LACUNA", "INDETERMINADO", "AUSENTE", "NAO_AVALIADO")
_SOURCE_NAMES = ("fonte_nativa", "coinalyze")


def collect_f5_local(directory, as_of, settings, source, *, portfolio, coinalyze_key=None, cmc_key=None,
                     permissions=(), revisions=None, mode="FULL", enabled=False, run_id=None,
                     verified_full=None, p04_scopes=(), book_capture=None, slow_context=False, trades_capture=None, btc_fundamentals_capture=None, community_liquidity_capture=None, fet_capture=None, pendle_capture=None):
    """Delegate the existing runtime without activating any Phase 5 analysis."""
    from .incremental_delivery import collect_incremental_report

    options = {"book_capture": book_capture} if book_capture is not None else {}
    if slow_context is not False:
        options["slow_context"] = slow_context
    if trades_capture is not None:
        options["trades_capture"] = trades_capture
    if btc_fundamentals_capture is not None:
        options["btc_fundamentals_capture"] = btc_fundamentals_capture
    if community_liquidity_capture is not None:
        options["community_liquidity_capture"] = community_liquidity_capture
    if fet_capture is not None:
        options["fet_capture"] = fet_capture
    if pendle_capture is not None:
        options["pendle_capture"] = pendle_capture
    return collect_incremental_report(
        directory, as_of, settings, source, portfolio=portfolio, coinalyze_key=coinalyze_key, cmc_key=cmc_key,
        permissions=permissions, revisions=revisions, mode=mode, enabled=enabled, run_id=run_id,
        verified_full=verified_full, p04_scopes=p04_scopes, **options,
    )


def _mapping(value):
    return value if isinstance(value, dict) else {}


def _indeterminate_source(raw, source, selected):
    validation = raw.get("estado_validacao")
    parity = raw.get("estado_paridade")
    invalid = any(value is not None and value not in allowed for value, allowed in (
        (parity, ("IDÊNTICA", "DIVERGENTE", "INSUFICIENTE")),
        (raw.get("autorizacao"), ("AUTORIZADA", "PENDENTE")),
        (validation, _VALIDATION),
    ))
    alternative = source["fonte"] == "Coinalyze"
    if alternative and ((validation == "VALIDADO" and parity not in (None, "IDÊNTICA"))
                        or (validation == "VALIDADO COM DIVERGÊNCIAS" and parity == "IDÊNTICA")):
        invalid = True
    if selected:
        states = ("VALIDADO", "VALIDADO COM DIVERGÊNCIAS") if alternative else ("NORMALIZADO",)
        invalid |= (source["autorizacao_exportacao"] == "PENDENTE" or validation not in states
                    or bool(source["invalidos"] or source["conflitos"])
                    or source["http"] is not None and source["http"] >= 300
                    or source["interrompido_apos_http"] in (401, 403, 429, 451))
    if invalid:
        reasons = set(source["motivos"])
        if reasons <= {"AUSENTE", "NAO_AVALIADO", "INDETERMINADO"}:
            reasons -= {"AUSENTE", "NAO_AVALIADO"}
        reasons.add("INDETERMINADO")
        source["motivos"] = [reason for reason in _SOURCE_REASON_ORDER if reason in reasons]
    return invalid


def _normalize_history_line(row, raw):
    sources = [_mapping(raw.get(key)) for key in _SOURCE_NAMES]
    names = [source.get("fonte") for source in sources]
    reported = row["fonte_exportada"]
    exported = row["exportado"]
    selected = [key for key, name in zip(_SOURCE_NAMES, names) if name == reported == row[key]["fonte"]]
    selected_key = selected[0] if len(selected) == 1 and names[0] != names[1] else None
    flagged = [_indeterminate_source(source, row[key], exported is True and key == selected_key)
               for key, source in zip(_SOURCE_NAMES, sources)]
    invalid = (exported is True and (selected_key is None or flagged[_SOURCE_NAMES.index(selected_key)])
               or exported is False and (raw.get("fonte_exportada") is not None or any(flagged)))
    if invalid:
        row.update(janela_minima="INDETERMINADO",
                   janela_solicitada="INDETERMINADO" if selected_key == "coinalyze" and exported is True else "NAO_AVALIADO",
                   n_tail=None, motivo="INDETERMINADO")
    return invalid


def quality_checked(*, mode, as_of, technical, operational, coinalyze, kraken, permissions, reference=None):
    """Add the bounded R1 source checks to an authentic Q1 snapshot."""
    from .f5_quality import quality_snapshot

    options = deepcopy(dict(mode=mode, as_of=as_of, technical=technical, operational=operational,
                            coinalyze=coinalyze, kraken=kraken, permissions=permissions, reference=reference))
    snapshot = quality_snapshot(**options)
    history = snapshot["historico"]
    markets = _mapping(_mapping(operational).get("mercados"))
    indeterminate = False
    for row in history["linhas"]:
        periods = _mapping(_mapping(markets.get(row["market"])).get("periodos"))
        indeterminate |= _normalize_history_line(row, _mapping(periods.get(row["periodo"])))
    if indeterminate:
        history.update(estado="INDETERMINADO", inventario_certificado=False)
    return snapshot


def _require(condition, reason="ESQUEMA_INVALIDO"):
    if not condition:
        raise ValueError(reason)


def _exact(value, keys):
    _require(type(value) is dict and value.keys() == set(keys))


def _clock(value):
    return type(value) is int and 0 <= value <= _CLOCK_MAX


def _token(value, pattern):
    return type(value) is str and pattern.fullmatch(value) is not None


def _identity(value):
    _exact(value, _IDENTITY)
    _require(all(type(item) is str for item in value.values()))
    market = value["market"]
    _require(market in _SPOT and tuple(value[key] for key in _IDENTITY[1:5]) == _SPOT[market],
             "IDENTIDADE_DIVERGENTE")
    _require(value["period"] in ("4h", "1d", "1w", "1M"))


def _validate_quality(quality):
    _exact(quality, _QUALITY)
    _require(type(quality["mode"]) is str and quality["mode"] in ("FULL", "PULSE"))
    _require(all(quality[key] is None or type(quality[key]) is dict
                 for key in ("technical", "operational", "coinalyze", "kraken", "reference")))
    permissions = quality["permissions"]
    _require(type(permissions) is dict
             and all(key not in permissions or type(permissions[key]) is bool for key in ("coinalyze", "kraken")))


def _decimal(value):
    _require(type(value) is str and len(value) <= 25 and _DECIMAL.fullmatch(value) is not None)
    return Decimal(value)


def _validate_candles(rows, identity, boundary):
    _require(type(rows) is list)
    _require(len(rows) <= 250, "LIMITE_EXCEDIDO")
    last = 0
    for row in rows:
        _exact(row, ("identity", "start_s", "end_s", "known_at_s", "closed", "volume", *_OHLC))
        _identity(row["identity"])
        _require(row["identity"] == identity, "IDENTIDADE_DIVERGENTE")
        start, end, known = (row[key] for key in ("start_s", "end_s", "known_at_s"))
        _require(_clock(start) and _clock(end) and (known is None or _clock(known))
                 and type(row["closed"]) is bool and last <= start < end)
        period = identity["period"]
        try:
            _require(boundary(end, period) == end and boundary(end, period, -1) == start)
        except (ArithmeticError, OSError):
            raise ValueError("ESQUEMA_INVALIDO") from None
        opening, high, low, close = (_decimal(row[key]) for key in _OHLC)
        _require(0 < low <= min(opening, close) <= max(opening, close) <= high)
        _decimal(row["volume"])
        last = end


def _read_packet(raw, digest, origin, identity, market, decision):
    _require(type(raw) is bytes and _token(digest, _HEX) and _token(origin, _TOKEN)
             and _clock(market) and _clock(decision))
    _require(len(raw) <= _INPUT_LIMIT, "LIMITE_EXCEDIDO")
    _require(sha256(raw).hexdigest() == digest, "HASH_DIVERGENTE")
    from .strategic_context import canonical_bytes, decode

    try:
        packet = decode(raw)
        _require(canonical_bytes(packet) == raw)
    except (ValueError, TypeError, RecursionError, OverflowError):
        raise ValueError("ESQUEMA_INVALIDO") from None
    _exact(packet, ("scope", "engine_sha", "origin_id", "identity", "rights_use", "candles", "quality", *_CLOCKS))
    _require(packet["scope"] == _SCOPE and _token(packet["origin_id"], _TOKEN))
    _identity(identity)
    _identity(packet["identity"])
    _require(packet["engine_sha"] == _ENGINE and packet["origin_id"] == origin and packet["identity"] == identity,
             "IDENTIDADE_DIVERGENTE")
    _require(all(_clock(packet[key]) for key in _CLOCKS)
             and (packet["rights_use"] is None or type(packet["rights_use"]) is bool)
             and packet["market_cut_s"] == market and packet["decision_cut_s"] == decision)
    _validate_quality(packet["quality"])
    from .market import period_boundary

    _validate_candles(packet["candles"], identity, period_boundary)
    return packet, canonical_bytes, period_boundary


def _block_reason(packet, market, decision):
    if packet["rights_use"] is not True:
        return "DIREITO_PENDENTE"
    observed, known = packet["observed_at_s"], packet["known_at_s"]
    if (market > decision or not observed <= known <= decision
            or any(not row["closed"] or row["known_at_s"] != known or row["end_s"] > min(market, observed)
                   for row in packet["candles"])):
        return "NA_CAUSALIDADE"
    if packet["valid_until_s"] <= decision:
        return "EXPIRADO"
    return None


def _plan(packet, identity, expected_end, canonical):
    from .f5_planner import plan

    market, decision = packet["market_cut_s"], packet["decision_cut_s"]
    policy = dict(identity="|".join(identity[key] for key in _IDENTITY), config_id="G2A_FIXTURE_V1",
                  method_id="G2A_LOCAL_V1", permission_scope_id="SINTETICO_LOCAL_SEM_EXPORT")

    def node(key, family, kind, deps, *, required=True, end=None, clock_sensitive=False):
        return dict(id=key, family=family, kind=kind, deps=deps, required=required, expected_end=end,
                    clock_sensitive=clock_sensitive, consult_allowed=False, reuse_allowed=False, cost=0, **policy)

    nodes = [
        node("serie", "D03" if identity["period"] == "4h" else "D02", "SOURCE", [], end=expected_end),
        node("tecnica", "D05", "DERIVED", [dict(id="serie", required=True)]),
        node("carteira", "D16", "EXTERNAL", [], required=False, clock_sensitive=True),
        node("envelope", "D18", "DERIVED", [dict(id="tecnica", required=True), dict(id="carteira", required=False)]),
    ]
    rows = packet["candles"]
    end = rows[-1]["end_s"] if rows else None
    sufficient = (len(rows) == 250 and end == expected_end
                  and all(left["end_s"] == right["start_s"] for left, right in zip(rows, rows[1:])))
    evidence = dict(node_id="serie", kind="CURRENT", origin_id=packet["origin_id"],
                    input_digest=sha256(canonical(rows)).hexdigest(), integrity_ok=True, rights_use=True,
                    rights_reuse=False, sufficient=sufficient, revision_current=True, input_signature=[],
                    observed_at=packet["observed_at_s"], known_at=packet["known_at_s"],
                    valid_until=packet["valid_until_s"], as_of_origin=market, clock_cut=decision, closed_end=end,
                    **policy)
    return plan(nodes, [evidence], mode="AUTO", reuse=True, market_cut=market, decision_cut=decision, budget=0)


def _technical(packet, identity, market, decision):
    from .f5_complement import technical_context

    rows = packet["candles"]
    period = identity["period"]
    l1 = None
    if period in ("4h", "1d"):
        from .f5_technical import technical_snapshot

        series = [dict(start=row["start_s"], end=row["end_s"], closed=row["closed"],
                       **{key: float(row[key]) for key in (*_OHLC, "volume")}) for row in rows]
        l1 = technical_snapshot(series, market=identity["market"], period=period, as_of=market,
                                known_at=packet["known_at_s"], decision_cut=decision)
    l6_packet = dict(identity=identity, rights_use=True,
                     candles=[{key: val for key, val in row.items() if key != "volume"} for row in rows])
    return l1, technical_context(l6_packet, expected_identity=identity, market_cut_s=market, decision_cut_s=decision)


def _check_output(result):
    size = len(json.dumps(result, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8"))
    _require(size <= _OUTPUT_LIMIT, "LIMITE_EXCEDIDO")


def preview_f5(raw, *, expected_sha256, expected_origin, expected_identity, market_cut_s, decision_cut_s):
    """Validate an independently anchored synthetic sample and describe its analysis."""
    market, decision = market_cut_s, decision_cut_s
    packet, canonical, boundary = _read_packet(raw, expected_sha256, expected_origin, expected_identity, market, decision)
    identity = packet["identity"]
    blocked = _block_reason(packet, market, decision)
    result = dict(versao=1, escopo=_SCOPE, autorizacao_operacional=False, exportacao_autorizada=False,
                  estado=blocked or "PREVIEW_SINTETICO", origin_id=expected_origin, identity=identity,
                  market_cut_s=market, decision_cut_s=decision, known_at_s=None, input_sha256=expected_sha256,
                  qualidade=None, tecnica_l1=None, tecnica_l6=None, plano=None)
    if blocked is None:
        try:
            planned = _plan(packet, identity, boundary(market, identity["period"]), canonical)
            quality = quality_checked(as_of=market, **packet["quality"])
            l1, l6 = _technical(packet, identity, market, decision)
        except (ValueError, TypeError, ArithmeticError, OSError, RecursionError) as exc:
            code = str(exc)
            if code.startswith("LIMITE_"):
                raise ValueError("LIMITE_EXCEDIDO") from None
            raise ValueError("ESQUEMA_INVALIDO") from None
        result.update(known_at_s=packet["known_at_s"], qualidade=quality, tecnica_l1=l1, tecnica_l6=l6, plano=planned)
    _check_output(result)
    return result
