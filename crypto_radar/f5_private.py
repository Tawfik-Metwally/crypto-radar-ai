"""Opt-in composition of a synthetic private supplement alongside legacy delivery."""

from decimal import Decimal
from hashlib import sha256
from math import isfinite
import os
from pathlib import Path
import re
from stat import S_ISDIR, S_ISLNK, S_ISREG
from threading import Lock

_SCOPE = "G2B_SINTETICO_PRIVADO"
_ENGINE = "c52bc305d83715179cb95bc1281385049da8324e"
_SIDECAR = "fase5_privado.json"
_PERIODS = ("4h", "1d", "1w", "1M")
_OHLC = ("open", "high", "low", "close")
_SPOT = {f"BINANCE:{base}USDT": ("BINANCE_SPOT_KLINES", base+"USDT", base, "USDT")
         for base in ("BTC", "ETH", "PENDLE", "FET")}
_SPOT["BITSTAMP:BTCUSD"] = ("BITSTAMP_SPOT_OHLC", "BTC/USD", "BTC", "USD")
_MAX_CLOCK = 253402300799
_HEX40 = re.compile(r"[a-f0-9]{40}")
_HEX64 = re.compile(r"[a-f0-9]{64}")
_L6_PRICE = re.compile(r"(?:0|[1-9][0-9]{0,11})(?:\.[0-9]{1,12})?")
_POLICY_CAP = 64*1024
_CAPTURE_CAP = 4*1024**2
_OPTIONAL_CAP = 2*1024**2
_QUALITY_CAP = 64*1024
_SERIES_CAP = 32*1024
_SIDECAR_CAP = 512*1024


class _Binding(ValueError):
    """Expected failure to bind an original delivery file."""


class _Limit(ValueError):
    """A size exceeded an explicit local budget."""


def _require(test, code="F5_PARAMETROS_INVALIDOS"):
    if not test:
        raise ValueError(code)


def _exact(value, *keys):
    return type(value) is dict and value.keys() == set(keys)


def _hex(value, pattern):
    return type(value) is str and pattern.fullmatch(value) is not None


def _epoch(value):
    return type(value) is int and 0 <= value <= _MAX_CLOCK


def _bool_or_none(value):
    return value is None or type(value) is bool


def _allowed(record):
    return record["rights_use"] is True and record["rights_export"] is True


def _digest(data):
    return sha256(data).hexdigest()


def _mapping(value):
    return value if type(value) is dict else {}


def _identity(market, period):
    source, product, base, quote = _SPOT[market]
    return dict(market=market, source=source, product=product, base=base, quote=quote, period=period)


def _check_cap(data, cap):
    if len(data) > cap:
        raise _Limit("LIMITE_EXCEDIDO")
    return data


def _policy(raw, digest, as_of, run_id, revisions):
    _require(type(raw) is bytes and _hex(digest, _HEX64))
    _check_cap(raw, _POLICY_CAP)
    _require(_digest(raw) == digest, "HASH_DIVERGENTE")
    from .strategic_context import canonical_bytes, decode

    try:
        value = decode(raw)
        _require(canonical_bytes(value) == raw)
    except (ValueError, TypeError, ArithmeticError, RecursionError):
        raise ValueError("F5_PARAMETROS_INVALIDOS") from None
    _require(_exact(value, "scope", "engine_sha", "workflow_sha", "run_id", "market_cut_s",
                    "issued_at_s", "valid_until_s", "quality", "series"))
    _require(value["scope"] == _SCOPE)
    _require(type(value["run_id"]) is int and all(_epoch(value[k]) for k in
                                                  ("market_cut_s", "issued_at_s", "valid_until_s")))
    _require((value["engine_sha"], value["workflow_sha"], value["run_id"], value["market_cut_s"]) ==
             (_ENGINE, revisions["workflow"], run_id, as_of), "IDENTIDADE_DIVERGENTE")
    _require(value["issued_at_s"] <= as_of < value["valid_until_s"])
    quality = value["quality"]
    _require(_exact(quality, "rights_use", "rights_export", "coinalyze", "kraken")
             and all(_bool_or_none(flag) for flag in quality.values()))
    rows = value["series"]
    keys = [(market, period) for market in sorted(_SPOT) for period in _PERIODS]
    _require(type(rows) is list and len(rows) == len(keys))
    for row, (market, period) in zip(rows, keys):
        _require(_exact(row, "identity", "rights_use", "rights_export")
                 and all(_bool_or_none(row[key]) for key in ("rights_use", "rights_export")))
        _require(row["identity"] == _identity(market, period), "IDENTIDADE_DIVERGENTE")
    return value, dict(zip(keys, rows))


def _path_mode(path):
    try:
        return path.lstat().st_mode
    except FileNotFoundError:
        return None


def _real_parent(path):
    for parent in path.parents:
        mode = _path_mode(parent)
        if mode is None or not S_ISDIR(mode) or S_ISLNK(mode):
            return False
        if hasattr(parent, "is_junction") and parent.is_junction():
            return False
    return True


def _paths(legacy, sidecar, run_id):
    _require(isinstance(legacy, (str, Path)) and isinstance(sidecar, (str, Path)))
    try:
        _require(all(".." not in Path(path).parts and str(path) for path in (legacy, sidecar)))
        original, target = (Path(path).absolute() for path in (legacy, sidecar))
        _require(original != target and original.parent == target.parent and target.name == f"fase5-{run_id}"
                 and _real_parent(target) and _path_mode(target) is None)
        legacy_mode = _path_mode(original)
        _require(legacy_mode is None or S_ISDIR(legacy_mode)
                 and not (hasattr(original, "is_junction") and original.is_junction()))
    except (OSError, ValueError):
        raise ValueError("F5_PARAMETROS_INVALIDOS") from None
    return original, target


def _clock_value(clock):
    try:
        stamp = clock()
    except (ValueError, TypeError, ArithmeticError, OSError):
        return None
    return stamp if _epoch(stamp) else None


def _capture_rows(rows, market_cut, period, candle_type, boundary):
    if not isinstance(rows, (list, tuple)):
        return "NA_INVALIDO", ()
    if len(rows) > 251:
        return "NA_LIMITE", ()
    closed = []
    opened = False
    previous = 0
    future = False
    for row in rows:
        if (not isinstance(row, candle_type) or not _epoch(row.start) or not _epoch(row.end)
                or not previous <= row.start < row.end or type(row.closed) is not bool or opened):
            return "NA_INVALIDO", ()
        try:
            aligned = boundary(row.end, period) == row.end and boundary(row.end, period, -1) == row.start
            values = tuple(getattr(row, key) for key in (*_OHLC, "volume"))
            valid = all(type(value) in (int, float) and isfinite(value) for value in values)
        except (ValueError, ArithmeticError, OSError):
            return "NA_INVALIDO", ()
        if not aligned or not valid:
            return "NA_INVALIDO", ()
        open_, high, low, close, volume = values
        if not (0 < low <= min(open_, close) <= max(open_, close) <= high and volume >= 0):
            return "NA_INVALIDO", ()
        previous = row.end
        if not row.closed:
            if row.end <= market_cut:
                return "NA_INVALIDO", ()
            opened = True
            continue
        future |= row.end > market_cut
        closed.append((row.start, row.end, *values, True))
    if len(closed) > 250:
        return "NA_LIMITE", ()
    if future:
        return "NA_CAUSALIDADE", ()
    return None, tuple(closed)


class _Capture:
    """A source proxy returning the same objects while observing authorized targets."""

    def __init__(self, source, policy, market_cut, clock):
        from .market import Candle, MarketError, period_boundary

        self._source = source
        self._policy = policy
        self._cut = market_cut
        self._clock = clock
        self._candle_type = Candle
        self._market_error = MarketError
        self._boundary = period_boundary
        self._records = {}
        self._lock = Lock()

    def price_ticks(self):
        method = getattr(self._source, "price_ticks", None)
        return method() if method else {}

    def _store(self, key, reason, known=None, rows=()):
        with self._lock:
            self._records[key] = (("NA_CONFLITO", None, ()) if key in self._records else (reason, known, rows))

    def candles(self, market, period, history, as_of, include_open=True):
        key = market, period
        allowed = key in self._policy and _allowed(self._policy[key])
        try:
            result = self._source.candles(market, period, history, as_of, include_open)
        except self._market_error:
            if allowed:
                self._store(key, "NA_FONTE")
            raise
        if allowed:
            known = _clock_value(self._clock)
            if known is None:
                self._store(key, "NA_RELOGIO")
            elif as_of != self._cut:
                self._store(key, "NA_CAUSALIDADE")
            else:
                reason, rows = _capture_rows(result, self._cut, period, self._candle_type, self._boundary)
                if reason is None and rows and rows[-1][1] > known:
                    reason = "NA_CAUSALIDADE"
                self._store(key, reason, known if reason is None else None, rows if reason is None else ())
        return result

    def snapshot(self):
        with self._lock:
            return dict(self._records)


def _metadata(raw):
    return dict(sha256=_digest(raw), bytes=len(raw))


def _bounded(path, cap):
    """Read only the observed regular file, with identity and size checks around the read."""
    before = path.lstat()
    if not S_ISREG(before.st_mode):
        raise _Binding("VINCULO_INVALIDO")
    if before.st_size > cap:
        raise _Limit("LIMITE_EXCEDIDO")
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
    with os.fdopen(os.open(path, flags), "rb") as handle:
        opened = os.fstat(handle.fileno())
        if not S_ISREG(opened.st_mode) or not os.path.samestat(before, opened):
            raise _Binding("VINCULO_INVALIDO")
        data = _check_cap(handle.read(cap+1), cap)
        after = os.fstat(handle.fileno())
    last = path.lstat()
    if (not S_ISREG(last.st_mode) or not os.path.samestat(opened, last) or len(data) != before.st_size
            or len(data) != after.st_size or len(data) != last.st_size
            or before.st_mtime_ns != after.st_mtime_ns or after.st_mtime_ns != last.st_mtime_ns):
        raise _Binding("VINCULO_INVALIDO")
    return data


def _original(directory, file, entries, cap, decode):
    raw = _bounded(directory/file, cap)
    expected = entries.get(file)
    actual = _metadata(raw)
    if (not _exact(expected, "sha256", "bytes") or type(expected["bytes"]) is not int or actual != expected):
        raise _Binding("VINCULO_INVALIDO")
    value = decode(raw)
    if type(value) is not dict:
        raise _Binding("VINCULO_INVALIDO")
    return value, actual


def _bind(directory, as_of, run_id, requested, revisions, rights):
    from .incremental_delivery import MANIFEST, MAX_MANIFEST_BYTES, MAX_PULSE_BYTES, MAX_RADAR_BYTES
    from .market import utc_text
    from .strategic_context import canonical_bytes, decode

    if not _real_parent(directory) or _path_mode(directory) is None or not S_ISDIR(directory.lstat().st_mode):
        raise _Binding("VINCULO_INVALIDO")
    if hasattr(directory, "is_junction") and directory.is_junction():
        raise _Binding("VINCULO_INVALIDO")
    raw = _bounded(directory/MANIFEST, MAX_MANIFEST_BYTES)
    manifest = decode(raw)
    reference = utc_text(as_of)
    if (type(manifest) is not dict or canonical_bytes(manifest) != raw or manifest.get("tipo") != "entrega_incremental_v1"
            or type(manifest.get("versao")) is not int or manifest["versao"] != 1
            or type(manifest.get("run_id")) is not int or manifest["run_id"] != run_id
            or type(manifest.get("status_coleta")) is not int or manifest["status_coleta"] != 0
            or manifest.get("referencia_utc") != reference or manifest.get("revisoes") != revisions
            or manifest.get("modo_solicitado") != requested or manifest.get("modo") not in ("FULL", "PULSE")
            or requested != "AUTO" and manifest.get("modo") != requested):
        raise _Binding("VINCULO_INVALIDO")
    mode = manifest["modo"]
    entries = _mapping(manifest.get("arquivos"))
    file, cap = ("radar.json", MAX_RADAR_BYTES) if mode == "FULL" else ("pulso_privado.json", MAX_PULSE_BYTES)
    report, principal = _original(directory, file, entries, cap, decode)
    if (report.get("referencia_utc") != reference or report.get("revisoes") != revisions
            or mode == "PULSE" and report.get("tipo") != "entrega_pulso_privado_v1"
            or mode == "FULL" and report.get("tipo") == "entrega_pulso_privado_v1"):
        raise _Binding("VINCULO_INVALIDO")
    refs = {file: principal}
    sources, loaded = {}, {}
    for provider in ("coinalyze", "kraken"):
        loaded[provider] = None
        if not _allowed(rights) or rights[provider] is not True:
            sources[provider] = "NA_DIREITO_PENDENTE"
            continue
        name = provider + ".json"
        try:
            loaded[provider], refs[name] = _original(directory, name, entries, _OPTIONAL_CAP, decode)
        except _Limit:
            sources[provider] = "NA_LIMITE"
        except (ValueError, OSError, TypeError, RecursionError, ArithmeticError):
            sources[provider] = "NA_VINCULO_INVALIDO"
        else:
            sources[provider] = "AVALIADO"
    if mode == "FULL":
        technical = _mapping(report.get("cobertura_modulos")).get("tecnico_principal")
        operational = _mapping(report.get("series_historicas")).get("historico_operacional")
    else:
        technical = _mapping(report.get("tecnico")).get("cobertura")
        operational = None
    return mode, dict(manifesto=_metadata(raw), arquivos=refs), technical, operational, loaded, sources


def _quality(mode, technical, operational, loaded, sources, rights, cut, decision, canonical):
    result = dict(estado="NA", motivo="NA_DIREITO_PENDENTE", known_at_s=None, valor=None, fontes=sources)
    if not _allowed(rights):
        return result
    from .f5_integration import quality_checked

    try:
        checked = quality_checked(mode=mode, as_of=cut, technical=technical, operational=operational,
                                  permissions={provider: rights[provider] is True for provider in sources},
                                  reference=None, **loaded)
        _check_cap(canonical(checked), _QUALITY_CAP)
    except (ValueError, ArithmeticError):
        result["motivo"] = "NA_MODULO_Q1"
    else:
        result.update(estado="AVALIADO_SINTETICO", motivo=None, known_at_s=decision, valor=checked)
    return result


def _projection(rows):
    keys = ("start", "end", *_OHLC, "volume", "closed")
    return [dict(zip(keys, row)) for row in rows]


def _as_l6(rows, identity, received):
    converted = []
    for row in rows:
        prices = {key: format(Decimal(str(row[key])), "f") for key in _OHLC}
        prices = {key: value.rstrip("0").rstrip(".") if "." in value else value for key, value in prices.items()}
        if any(_L6_PRICE.fullmatch(value) is None for value in prices.values()):
            return None
        converted.append(dict(identity=identity, start_s=row["start"], end_s=row["end"], known_at_s=received,
                              closed=True, **prices))
    return dict(identity=identity, rights_use=True, candles=converted)


def _series(entry, captured, market, decision, mode, canonical):
    identity = entry["identity"]
    period = identity["period"]
    result = dict(identity=identity, estado="NA", motivo=None, known_at_s=None, input_sha256=None,
                  n_fechados=None, tecnica_l1=None, tecnica_l6=None)
    if not _allowed(entry):
        return dict(result, motivo="NA_DIREITO_PENDENTE")
    if captured is None or mode == "PULSE" and period != "4h":
        return dict(result, motivo="NA_NAO_COLETADO")
    reason, received, snapshot = captured
    if reason is not None:
        return dict(result, motivo=reason)
    if received > decision:
        return dict(result, motivo="NA_CAUSALIDADE")
    rows = _projection(snapshot)
    l1 = l6 = None
    l1_failed = False
    if period in ("4h", "1d"):
        from .f5_technical import technical_snapshot

        try:
            l1 = technical_snapshot(rows, market=identity["market"], period=period, as_of=market,
                                    known_at=received, decision_cut=decision)
        except (ValueError, ArithmeticError):
            l1_failed = True
    adapter = _as_l6(rows, identity, received)
    l6_reason = "NA_PRECISAO_L6" if adapter is None else None
    if adapter is not None:
        from .f5_complement import technical_context

        try:
            l6 = technical_context(adapter, expected_identity=identity, market_cut_s=market, decision_cut_s=decision)
        except (ValueError, ArithmeticError):
            l6_reason = "NA_MODULO_L6"
    reason = "NA_MODULOS" if l1_failed and l6_reason else "NA_MODULO_L1" if l1_failed else l6_reason
    if l1 is None and l6 is None:
        return dict(result, motivo=reason)
    measured = dict(result, estado="AVALIADO_SINTETICO", motivo=reason, known_at_s=received,
                    input_sha256=_digest(canonical(rows)), n_fechados=len(rows), tecnica_l1=l1, tecnica_l6=l6)
    if len(canonical(measured)) > _SERIES_CAP:
        return dict(result, motivo="NA_LIMITE")
    return measured


def _capture_cap(captured, canonical):
    # Count the actual closed-candle projections, using immutable snapshots and stable key order.
    data = [_projection(record[2]) for _, record in sorted(captured.items()) if record[0] is None]
    _check_cap(canonical(data), _CAPTURE_CAP)


def _write_sidecar(path, raw):
    from .storage import write_bytes

    file = path/_SIDECAR
    if not _real_parent(path):
        raise _Binding("FALHA_ESCRITA")
    path.mkdir(exist_ok=False)
    # A file whose identity is uncertain is not removed automatically.
    owned = None
    try:
        write_bytes(file, raw)
        owned = file.lstat()
        if _bounded(file, _SIDECAR_CAP) != raw:
            raise _Binding("FALHA_ESCRITA")
    except (OSError, ValueError):
        if owned is not None:
            try:
                if _real_parent(file) and S_ISREG(owned.st_mode) and os.path.samestat(owned, file.lstat()):
                    file.unlink()
            except OSError:
                pass
        try:
            path.rmdir()
        except OSError:
            pass
        raise
    return _metadata(raw)


def _completion(legacy, reason, measurement=None):
    measured = measurement or {}
    return dict(legado=legacy, fase5={"estado": "GRAVADO" if measurement else "NA", "motivo": reason,
                "arquivo": _SIDECAR if measurement else None, "sha256": measured.get("sha256"),
                "bytes": measured.get("bytes")})


def _supplement(legacy, origin_dir, target, captures, policy, policy_digest, revisions, mode, clock):
    from .strategic_context import canonical_bytes

    market, run_id = policy["market_cut_s"], policy["run_id"]
    decision = _clock_value(clock)
    if decision is None or decision < market:
        return _completion(legacy, "VINCULO_INVALIDO")
    if decision >= policy["valid_until_s"]:
        return _completion(legacy, "POLITICA_EXPIRADA")
    captured = captures.snapshot()
    try:
        _capture_cap(captured, canonical_bytes)
    except _Limit:
        return _completion(legacy, "LIMITE_EXCEDIDO")
    rights = policy["quality"]
    try:
        effective, origin, technical, operational, loaded, sources = _bind(
            origin_dir, market, run_id, mode, revisions, rights)
    except (ValueError, OSError, TypeError, ArithmeticError, RecursionError):
        return _completion(legacy, "VINCULO_INVALIDO")
    quality = _quality(effective, technical, operational, loaded, sources, rights, market, decision, canonical_bytes)
    rows = [_series(entry, captured.get((entry["identity"]["market"], entry["identity"]["period"])),
                    market, decision, effective, canonical_bytes) for entry in policy["series"]]
    evaluated = sum(row["estado"] == "AVALIADO_SINTETICO" for row in rows)
    payload = dict(versao=1, escopo=_SCOPE, autorizacao_operacional=False, exportacao_real_autorizada=False,
                   estado="PREVIEW_PRIVADO_SINTETICO", run_id=run_id, engine_sha=_ENGINE, workflow_sha=revisions["workflow"],
                   market_cut_s=market, decision_cut_s=decision, modo_solicitado=mode, modo=effective,
                   policy_sha256=policy_digest, origem=origin, qualidade=quality, series=rows,
                   bloqueados={**dict.fromkeys(("L3", "L4", "L5", "MS08"), "NA_FONTE_NAO_AUTORIZADA"),
                               "D16": "EXTERNO_NAO_AVALIADO"},
                   cobertura=dict(esperados=20, avaliados=evaluated, na=20-evaluated))
    inner = _metadata(canonical_bytes(payload))
    outer = canonical_bytes(dict(payload=payload, manifesto_f5=dict(
        versao=1, payload_sha256=inner["sha256"], payload_bytes=inner["bytes"])))
    try:
        _check_cap(outer, _SIDECAR_CAP)
    except _Limit:
        return _completion(legacy, "LIMITE_EXCEDIDO")
    try:
        measurement = _write_sidecar(target, outer)
    except (OSError, ValueError):
        return _completion(legacy, "FALHA_ESCRITA")
    return _completion(legacy, None, measurement)


def collect_f5_private(directory, as_of, settings, source, *, portfolio, coinalyze_key=None, cmc_key=None,
                       permissions=(), revisions=None, mode="FULL", enabled=False, run_id=None, verified_full=None,
                       p04_scopes=(), f5_enabled=False, f5_directory=None, f5_policy=None,
                       f5_expected_sha256=None, f5_clock=None):
    """Delegate legacy collection and optionally write one separately bound synthetic sidecar."""
    from .f5_integration import collect_f5_local

    _require(type(f5_enabled) is bool)
    legacy_options = dict(portfolio=portfolio, coinalyze_key=coinalyze_key, cmc_key=cmc_key, permissions=permissions,
                          revisions=revisions, mode=mode, enabled=enabled, run_id=run_id, verified_full=verified_full,
                          p04_scopes=p04_scopes)
    if not f5_enabled:
        _require(all(value is None for value in (f5_directory, f5_policy, f5_expected_sha256, f5_clock)))
        return collect_f5_local(directory, as_of, settings, source, **legacy_options)
    _require(enabled is True and type(run_id) is int and run_id > 0 and _epoch(as_of) and callable(f5_clock)
             and type(mode) is str and mode in ("FULL", "AUTO", "PULSE")
             and _exact(revisions, "motor", "workflow") and _hex(revisions["workflow"], _HEX40))
    _require(revisions["motor"] == _ENGINE, "IDENTIDADE_DIVERGENTE")
    policy, eligibility = _policy(f5_policy, f5_expected_sha256, as_of, run_id, revisions)
    origin, target = _paths(directory, f5_directory, run_id)
    captures = _Capture(source, eligibility, as_of, f5_clock)
    legacy = collect_f5_local(directory, as_of, settings, captures, **legacy_options)
    if legacy[1] != 0:
        return _completion(legacy, "LEGADO_INCOMPLETO")
    try:
        return _supplement(legacy, origin, target, captures, policy, f5_expected_sha256, revisions, mode, f5_clock)
    except Exception as exc:
        if hasattr(exc, "add_note"):
            exc.add_note("LEGADO_CONCLUIDO; SUPLEMENTO_INTERROMPIDO")
        else:
            exc.legacy_completed = True
        raise
