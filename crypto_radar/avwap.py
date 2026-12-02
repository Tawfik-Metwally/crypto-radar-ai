"""VWAP ancorado sobre candles fechados e volume de cotação nativo."""

from math import fsum

from .dependence_extra import CALCULATED, INVALID, MARKETS, exact_window, finite, valid_bar
from .market import BITSTAMP, BITSTAMP_OHLC, PERIODS, SPOT_KLINES, period_boundary, timestamp, utc_text


SLOTS = {"4h": {"fundo_4h": "fundo", "topo_4h": "topo"}, "1h": {"ruptura_altista_1h": "ruptura_altista"}}
NO_QUOTE = "SEM_VOLUME_COTACAO"
STRUCTURE_TYPES = {"BOS", "CHoCH", "ROMPIMENTO"}


def context_size(settings, period):
    wings = settings.lados_pivo
    return settings.janela_pivos + (wings if period == "4h" else max(15, 2 * wings + 1))


def unavailable_slots(market, source, period, as_of, state, reason):
    end = utc_text(period_boundary(as_of, period))
    base = market.split(":")[-1].removesuffix("USD" if market == BITSTAMP else "USDT")
    slots = {}
    for name, kind in SLOTS.get(period, {}).items():
        slots[name] = {"estado": state, "motivo": reason, "mercado": market, "fonte": source, "produto": "spot",
                       "periodo": period, "unidade_base": base, "unidade_cotacao": "USD" if market == BITSTAMP else "USDT",
                       "tipo": kind, "id_ancora": None, "anchor_start_utc": None, "known_at_utc": None,
                       "fim_exclusivo_utc": end, "candles_esperados": None, "candles_validos": None,
                       "volume_base_total": None, "volume_cotacao_total": None, "valor": None,
                       "fechamento_referencia": None, "distancia_pct": None, "inclinacao_pct_1bar": None,
                       "cruzamento": None, "estado_ruptura": None, "resolvido_em_utc": None}
    return {"versao_metodologia": "avwap_v1", "slots": slots}


def causal_prefix(closed, period, end):
    step = PERIODS[period]
    return all(valid_bar(bar, step) and bar.end <= end
               and (not i or closed[i - 1].end == bar.start) for i, bar in enumerate(closed))


def event_time(text):
    parsed = timestamp(text)
    if utc_text(parsed) != text:
        raise ValueError("Timestamp de evento não canônico.")
    return parsed


def pivot_anchor(pivots, kind, earliest, end, step, wings):
    recent = [pivot for pivot in pivots if pivot.kind == kind and earliest <= pivot.start < end
              and pivot.confirmed_at is not None and pivot.confirmed_at <= end]
    if not recent:
        return None
    latest = max(recent, key=lambda pivot: pivot.start)
    if (type(latest.start) is not int or type(latest.confirmed_at) is not int
            or latest.confirmed_at != latest.start + (wings + 1) * step):
        raise ValueError("Confirmação do pivô incompatível com a janela.")
    return latest.start, latest.confirmed_at, None, None


def event_anchor(events, market, period, earliest, end, step):
    recent = []
    for event in events:
        if event.get("direcao") == "altista" and event.get("tipo") in STRUCTURE_TYPES:
            start = event_time(event["ocorrido_em_utc"])
            if earliest <= start < end:
                recent.append((start, event))
    if not recent:
        return None
    start, event = max(recent, key=lambda item: item[0])
    known = event_time(event["confirmado_em_utc"])
    if not event["id"].startswith(f"{market}/{period}/estrutura/") or known != start + step or known > end:
        raise ValueError("Evento fora do mercado ou com confirmação inválida.")
    followup = event["acompanhamento"]
    resolution = followup["resolvido_em_utc"]
    state = followup["estado"]
    if (state not in ("EM FORMAÇÃO", "INVALIDADO", "CONFIRMADO", "SEM CONFIRMAÇÃO NA JANELA")
            or (resolution is None) != (state == "EM FORMAÇÃO")
            or resolution is not None and not known < event_time(resolution) <= end):
        raise ValueError("Acompanhamento da ruptura fora do corte.")
    return start, known, state, resolution


def volumes(bars):
    for bar in bars:
        base, quote = bar.volume, bar.volume_quote
        if not finite(base) or base < 0:
            return INVALID, "Volume base inválido.", None
        if quote is None:
            continue
        if not finite(quote) or quote < 0 or (base == 0) != (quote == 0):
            return INVALID, "Volumes base e de cotação incompatíveis.", None
        if base:
            tolerance = max(1e-8 * max(abs(bar.low), abs(bar.high)), 1e-12)
            price = quote / base
            if not finite(price) or not bar.low - tolerance <= price <= bar.high + tolerance:
                return INVALID, "Preço médio implícito fora dos extremos do candle.", None
    if any(bar.volume_quote is None for bar in bars):
        return NO_QUOTE, "Volume de cotação ausente.", None
    try:
        base = fsum(bar.volume for bar in bars)
        if base == 0:
            return "ZERO_VOLUME", "Volume base total igual a zero.", (0, 0, None)
        quote = fsum(bar.volume_quote for bar in bars)
        value = quote / base
        if not finite(value) or value <= 0:
            raise ValueError("AVWAP inválido.")
    except (ArithmeticError, ValueError):
        return INVALID, "Volume ou preço fora do intervalo numérico.", None
    return CALCULATED, None, (base, quote, value)


def variation(slot, bars, window_before, known, end, step, value):
    if not window_before or known > end - step or len(bars) < 2:
        return
    state, _, totals = volumes(bars[:-1])
    if state != CALCULATED:
        return
    previous = totals[2]
    slope = 100 * (value / previous - 1)
    if not finite(slope):
        return
    old_close, close = bars[-2].close, bars[-1].close
    cross = "ACIMA" if old_close <= previous and close > value else (
        "ABAIXO" if old_close >= previous and close < value else "NENHUM")
    slot.update(inclinacao_pct_1bar=slope, cruzamento=cross)


def anchored_slots(closed, market, source, period, as_of, settings, pivots, events):
    def unavailable(state, reason):
        return unavailable_slots(market, source, period, as_of, state, reason)

    if period not in SLOTS:
        return unavailable(INVALID, "Período sem âncoras.")
    if market == BITSTAMP and source == BITSTAMP_OHLC:
        return unavailable(NO_QUOTE, "A fonte Bitstamp não fornece volume de cotação.")
    if market not in MARKETS or source != SPOT_KLINES:
        return unavailable(INVALID, "Mercado ou fonte incompatível com a metodologia.")
    count = context_size(settings, period)
    state, reason, bars = exact_window(closed, period, as_of, count)
    if state != CALCULATED:
        return unavailable(state, reason)
    out = unavailable("SEM_ANCORA", "Nenhuma âncora confirmada na janela.")
    end, step = period_boundary(as_of, period), PERIODS[period]
    first = end - settings.janela_pivos * step
    previous_window = exact_window(closed, period, end - step, count)[2]
    for slot in out["slots"].values():
        kind = slot["tipo"]
        try:
            anchor = (pivot_anchor(pivots, kind, first, end, step, settings.lados_pivo) if period == "4h"
                      else event_anchor(events, market, period, first, end, step))
            if anchor is None:
                continue
            start, known, followup, resolution = anchor
            expected = int((end - start) // step)
            anchored = bars[-expected:] if expected else []
            if not anchored or anchored[0].start != start:
                raise ValueError("Candle da âncora não pertence à janela.")
        except (AttributeError, KeyError, TypeError, ValueError, OverflowError):
            slot.update(estado=INVALID, motivo="Âncora ou acompanhamento inválido.")
            continue
        slot.update(id_ancora=f"{market}/{period}/{kind}/{start}/{known}",
                    anchor_start_utc=utc_text(start), known_at_utc=utc_text(known),
                    candles_esperados=expected, candles_validos=len(anchored),
                    estado_ruptura=followup, resolvido_em_utc=resolution)
        state, reason, totals = volumes(anchored)
        slot.update(estado=state, motivo=reason)
        if totals is not None:
            slot.update(volume_base_total=totals[0], volume_cotacao_total=totals[1])
        if state != CALCULATED:
            continue
        value = totals[2]
        distance = 100 * (anchored[-1].close / value - 1)
        if not finite(distance):
            slot.update(estado=INVALID, motivo="Distância fora do intervalo numérico.")
            continue
        slot.update(valor=value, fechamento_referencia=anchored[-1].close, distancia_pct=distance)
        variation(slot, anchored, previous_window, known, end, step, value)
    return out
