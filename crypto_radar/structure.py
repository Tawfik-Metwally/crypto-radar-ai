from copy import deepcopy
from dataclasses import dataclass

from .market import utc_text


@dataclass(frozen=True)
class Pivot:
    index: int
    start: int
    price: float
    kind: str
    confirmed_at: int = None

    def report(self):
        return {"inicio_utc": utc_text(self.start), "preco": self.price, "tipo": self.kind,
                "confirmado_em_utc": utc_text(self.confirmed_at) if self.confirmed_at is not None else None}


def price_pivots(closed, wings):
    """Extremos estritos. Um candidato só é confirmado após todos os vizinhos à direita."""
    for index in range(wings, len(closed)):
        candle = closed[index]
        neighbors = closed[index-wings:index] + closed[index+1:index+wings+1]
        right = index + wings
        confirmed_at = closed[right].end if right < len(closed) else None
        if all(candle.high > other.high for other in neighbors):
            yield Pivot(index, candle.start, candle.high, "topo", confirmed_at)
        if all(candle.low < other.low for other in neighbors):
            yield Pivot(index, candle.start, candle.low, "fundo", confirmed_at)


def pivot_relation(current, previous):
    if current.price == previous.price:
        return "igual"
    if current.kind == "topo":
        return "HH" if current.price > previous.price else "LH"
    return "HL" if current.price > previous.price else "LL"


def swing_trend(relations):
    top, bottom = relations["topo"], relations["fundo"]
    if top is None or bottom is None:
        return "indeterminada"
    if (top, bottom) == ("HH", "HL"):
        return "altista"
    if (top, bottom) == ("LH", "LL"):
        return "baixista"
    return "lateralizada"


def breakout_followup(event, index, closed, window):
    sign = 1 if event["direcao"] == "altista" else -1
    level = event["pivo"]["preco"]
    margin = abs(event["limiar"] - level)
    touch = None
    bars = closed[index + 1:index + window + 1]
    outcome = {"estado": "EM FORMAÇÃO", "janela_candles": window, "margem": margin,
               "toque_em_utc": None, "resolvido_em_utc": None}
    for candle in bars:
        displacement = sign * (candle.close - level)
        if displacement < -margin:
            return {**outcome, "estado": "INVALIDADO", "tipo": "FALSA RUPTURA",
                    "resolvido_em_utc": utc_text(candle.end), "fechamento": candle.close}
        if touch is not None and displacement > margin:
            return {**outcome, "estado": "CONFIRMADO", "tipo": "RETESTE",
                    "resolvido_em_utc": utc_text(candle.end), "fechamento": candle.close}
        if touch is None and candle.low <= level + margin and candle.high >= level - margin:
            touch = candle
            outcome["toque_em_utc"] = utc_text(candle.end)
    if len(bars) == window:
        outcome.update(estado="SEM CONFIRMAÇÃO NA JANELA", resolvido_em_utc=utc_text(bars[-1].end))
    return outcome


def swing_structure(closed, pivots, atr, market, period, tolerance=0.1, retest_window=12, *, detailed=False, events_out=None):
    """Confirma quebras por fechamento e usa só pivôs disponíveis antes do fechamento."""
    confirmed_by_end = {}
    for pivot in pivots:
        if pivot.confirmed_at is not None:
            confirmed_by_end.setdefault(pivot.confirmed_at, []).append(pivot)
    latest = {"topo": None, "fundo": None}
    relations = {"topo": None, "fundo": None}
    broken = set()
    swept = set()
    events = []
    wick_events = []
    protected = None
    protections = []
    for index, candle in enumerate(closed):
        trend = swing_trend(relations)
        prior_atr = atr[index - 1] if index else None
        if prior_atr is not None:
            margin = prior_atr * tolerance
            for kind, direction, sign in (("topo", "altista", 1), ("fundo", "baixista", -1)):
                pivot = latest[kind]
                if pivot is None or pivot in broken:
                    continue
                threshold = pivot.price + sign * margin
                if sign * (candle.close - threshold) <= 0:
                    extreme = candle.high if sign > 0 else candle.low
                    if detailed and pivot not in swept and sign * (extreme - threshold) > 0:
                        wick_events.append({"pivo": pivot.report(), "limiar": threshold, "extremo": extreme,
                                            "direcao": direction, "ocorrido_em_utc": utc_text(candle.start),
                                            "observado_no_fechamento_utc": utc_text(candle.end)})
                        swept.add(pivot)
                    continue
                event_type = "BOS" if trend == direction else "CHoCH" if trend in ("altista", "baixista") else "ROMPIMENTO"
                event = {"id": f"{market}/{period}/estrutura/{kind}/{pivot.start}/{candle.start}",
                               "tipo": event_type, "direcao": direction, "tendencia_anterior": trend,
                               "ocorrido_em_utc": utc_text(candle.start), "confirmado_em_utc": utc_text(candle.end),
                               "pivo": pivot.report(), "fechamento": candle.close,
                               "limiar": threshold, "atr_anterior": prior_atr}
                event["acompanhamento"] = breakout_followup(event, index, closed, retest_window)
                events.append(event)
                broken.add(pivot)
                if detailed and kind == "topo" and latest["fundo"] is not None:
                    protected = {"pivo": latest["fundo"].report(), "protegido_em_utc": utc_text(candle.end),
                                 "rompimento_id": event["id"], "perdido_em_utc": None}
                    protections.append(protected)
        if protected and not protected["perdido_em_utc"] and candle.close < protected["pivo"]["preco"]:
            protected["perdido_em_utc"] = utc_text(candle.end)
        for pivot in confirmed_by_end.get(candle.end, ()):
            previous = latest[pivot.kind]
            if previous is not None:
                relations[pivot.kind] = pivot_relation(pivot, previous)
            latest[pivot.kind] = pivot
    result = {"tendencia": swing_trend(relations), "sequencia": relations,
            "resistencia": latest["topo"].report() if latest["topo"] else None,
            "suporte": latest["fundo"].report() if latest["fundo"] else None,
            "eventos": events[-5:], "tolerancia_atr": tolerance}
    if detailed:
        result.update(eventos=events, rompimentos_por_pavio=wick_events,
                      fundos_protegidos=protections, ultimo_fundo_protegido=protected)
    if events_out is not None:
        events_out.extend(deepcopy(events))
    return result
