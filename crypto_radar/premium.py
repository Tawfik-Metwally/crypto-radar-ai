"""Premium entre mark e índice no snapshot de perpétuos Kraken."""

import re
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from .dependence_extra import CALCULATED, INVALID, INSUFFICIENT, STALE, finite
from .kraken import SYMBOLS, TICKERS
from .market import utc_text


UNAVAILABLE = "FONTE_INDISPONIVEL"
UTC_SNAPSHOT = re.compile(r"([0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2})(\.[0-9]+)?(?:Z|\+00:00)")


def premium_row(symbol, as_of, state, reason):
    return {"estado": state, "motivo": reason, "mercado": symbol, "produto": "perpetual", "fonte": TICKERS,
            "unidade_cotacao": "USD", "server_time_utc": None, "conhecido_em_utc": None,
            "referencia_candles_utc": utc_text(as_of), "idade_segundos": None, "snapshot_posterior_ao_corte": None,
            "premium_mark_index_bps": None, "premium_mark_index_pct": None}


def iso_utc(value):
    return value.isoformat(timespec="microseconds").replace("+00:00", "Z")


def price(value):
    if type(value) is str:
        value = float(value)
    if not finite(value) or value <= 0:
        raise ValueError("Preço inválido.")
    return value


def mark_index(ticker, expected_symbol, server_time, received_at, as_of):
    out = premium_row(expected_symbol, as_of, INVALID, "Timestamp do snapshot ou recepção inválido.")
    try:
        match = UTC_SNAPSHOT.fullmatch(server_time) if type(server_time) is str else None
        if match is None or not finite(received_at):
            return out
        second = datetime.fromisoformat(match[1] + "+00:00")
        fraction = Decimal(match[2] or 0)
        server = second + timedelta(microseconds=round(fraction * 1_000_000))
        reception = datetime.fromtimestamp(received_at, timezone.utc)
        server_epoch = Decimal(int(second.timestamp())) + fraction
        age = Decimal(str(received_at)) - server_epoch
    except (ValueError, ArithmeticError, OSError):
        return out
    out.update(server_time_utc=iso_utc(server), conhecido_em_utc=iso_utc(reception), idade_segundos=float(age),
               snapshot_posterior_ao_corte=server_epoch > as_of or received_at > as_of)
    if age < -5:
        return {**out, "motivo": "Horário do servidor mais de cinco segundos à frente da recepção."}
    if age > 120:
        return {**out, "estado": STALE, "motivo": "Snapshot com mais de 120 segundos na recepção."}
    if (not isinstance(ticker, dict) or ticker.get("symbol") != expected_symbol
            or expected_symbol not in SYMBOLS.values() or ticker.get("tag") != "perpetual"):
        return {**out, "motivo": "Símbolo ou tipo de contrato incompatível."}
    if ticker.get("suspended") is True:
        return {**out, "estado": UNAVAILABLE, "motivo": "Contrato suspenso."}
    if ticker.get("suspended") is not False:
        return {**out, "estado": INSUFFICIENT, "motivo": "Estado de suspensão não confirmado."}
    if ticker.get("markPrice") is None or ticker.get("indexPrice") is None:
        return {**out, "estado": INSUFFICIENT, "motivo": "Mark ou índice ausente."}
    try:
        bps = 10000 * (price(ticker["markPrice"]) / price(ticker["indexPrice"]) - 1)
        if not finite(bps):
            raise ValueError("Premium não finito.")
    except (ArithmeticError, ValueError):
        return {**out, "motivo": "Mark, índice ou premium inválido."}
    return {**out, "estado": CALCULATED, "motivo": None, "premium_mark_index_bps": bps, "premium_mark_index_pct": bps / 100}


def premium_map(payload, received_at, as_of):
    if payload is None:
        state, reason = ((UNAVAILABLE, "Consulta de tickers indisponível.") if received_at is None
                         else (INVALID, "Resposta de tickers inválida."))
        return {symbol: premium_row(symbol, as_of, state, reason) for symbol in SYMBOLS.values()}
    out = {}
    for symbol in SYMBOLS.values():
        rows = [row for row in payload["tickers"] if row.get("symbol") == symbol]
        if len(rows) > 1:
            out[symbol] = premium_row(symbol, as_of, INVALID, "Símbolo repetido no snapshot.")
        elif not rows:
            out[symbol] = premium_row(symbol, as_of, UNAVAILABLE, "Símbolo ausente no snapshot.")
        else:
            out[symbol] = mark_index(rows[0], symbol, payload["serverTime"], received_at, as_of)
    return out
