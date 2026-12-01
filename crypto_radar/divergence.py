from .market import utc_text

METHOD = "Pivôs estritos de preço e valor do indicador na mesma barra, com invalidação por fechamento"


def divergence_type(kind, before, after, earlier_indicator, indicator):
    price_change = after - before
    indicator_change = indicator - earlier_indicator
    if price_change * indicator_change >= 0:
        return None
    if kind == "fundo":
        return "altista_classica" if price_change < 0 else "altista_oculta"
    return "baixista_classica" if price_change > 0 else "baixista_oculta"


def find_divergences(closed, pivots, values, market, period, indicator, window, wings, *, full=False):
    if not closed or values[-1] is None:
        return {"estado": "DADOS INSUFICIENTES", "pares_avaliados": 0, "eventos": [], "metodologia": METHOD}
    previous = {}
    events = {}
    compared = 0
    cutoff = max(0, len(closed) - window)
    for pivot in pivots:
        if pivot.index < cutoff or values[pivot.index] is None:
            continue
        first = previous.get(pivot.kind)
        if pivot.confirmed_at is not None:
            previous[pivot.kind] = pivot
        if first is None or pivot.index - first.index <= wings:
            continue
        compared += 1
        a, b = values[first.index], values[pivot.index]
        category = divergence_type(pivot.kind, first.price, pivot.price, a, b)
        if category is None:
            continue
        invalidated_at = None
        if pivot.confirmed_at is not None:
            sign = 1 if pivot.kind == "fundo" else -1
            invalidated_at = next((bar.end for bar in closed[pivot.index + wings + 1:]
                                   if sign * (bar.close - pivot.price) < 0), None)
        state = "EM FORMAÇÃO" if pivot.confirmed_at is None else "INVALIDADO" if invalidated_at else "CONFIRMADO"
        event = {"id": f"{market}/{period}/{indicator}/{category}/{first.start}/{pivot.start}",
                 "periodo": period, "indicador": indicator, "tipo": category, "estado": state,
                 "pivos": [dict(first.report(), indicador=a), dict(pivot.report(), indicador=b)],
                 "distancia_barras": pivot.index - first.index, "distancia_segundos": pivot.start - first.start,
                 "nivel_invalidacao": pivot.price,
                 "invalidado_em_utc": utc_text(invalidated_at) if invalidated_at else None,
                 "evidencias": {"favoravel": "Preço e indicador divergem entre os mesmos pivôs.",
                                "contraria": "Houve fechamento além do nível de invalidação." if invalidated_at
                                else "Faltam candles à direita para confirmar o segundo pivô." if pivot.confirmed_at is None
                                else None}, "metodologia": METHOD}
        events[event["id"] if full else (category, state)] = event
    states = {value["estado"] for value in events.values()}
    fallback = "NÃO ATINGIDO" if compared else "DADOS INSUFICIENTES"
    return {"estado": next((state for state in ("CONFIRMADO", "EM FORMAÇÃO", "INVALIDADO") if state in states), fallback),
            "pares_avaliados": compared, "eventos": list(events.values()), "metodologia": METHOD}
