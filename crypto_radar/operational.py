from statistics import mean

from .analysis import rsi_wilder
from .flow import candle_delta, sum_delta
from .market import PERIODS, period_boundary, timestamp, utc_text
from .series import indicator_series
from .structure import price_pivots


def intrabar(candles, closed, period, as_of, settings):
    start = period_boundary(as_of, period)
    bar = next((bar for bar in candles if not bar.closed and bar.start == start), None)
    reference = closed[-1] if closed and closed[-1].end == start else None
    base = {"estado": "DADOS INSUFICIENTES", "preliminar": True, "observado_em_utc": utc_text(as_of),
            "preco_recente": None, "rsi14": None, "macd": None, "delta_agressao": None,
            "fechamento_anterior": reference.close if reference else None,
            "variacao_desde_fechamento_pct": None, "volume_acumulado_base": None,
            "inicio_utc": utc_text(start), "fim_exclusivo_utc": utc_text(period_boundary(start, period, 1)),
            "decorridos_segundos": as_of - start, "restantes_segundos": period_boundary(start, period, 1) - as_of}
    if bar is None:
        return {**base, "motivo": "Candle em formação atualizado indisponível."}
    base.update(estado="PRELIMINAR", preco_recente=bar.close, volume_acumulado_base=bar.volume,
                delta_agressao=candle_delta(bar),
                motivo=None if reference else "Histórico contínuo até a abertura indisponível.")
    if not reference:
        return base
    indicators = indicator_series([*closed, bar], settings.janela_volume)
    base.update(rsi14=indicators["rsi14"][-1],
                macd={name: indicators[f"macd_{name}"][-1] for name in ("linha", "sinal", "histograma")},
                variacao_desde_fechamento_pct=100 * (bar.close / reference.close - 1))
    return base


def retest_timeline(closed, breakout_at, low, high, period, as_of, settings):
    end = period_boundary(as_of, period)
    lookback = [bar for bar in closed if breakout_at <= bar.start and bar.end <= end]
    base = {"estado": "AGUARDANDO APROXIMAÇÃO", "eventos": [], "ate_utc": utc_text(end), "fluxo_e_volume": None}
    if end > breakout_at and (not lookback or lookback[0].start != breakout_at or lookback[-1].end != end
                              or any(a.end != b.start for a, b in zip(lookback, lookback[1:]))):
        return {**base, "estado": "DADOS INSUFICIENTES", "motivo": "Falta sequência fechada desde o rompimento."}
    if not lookback:
        return base
    touch = recovery = rejection = trigger = None
    recorded = set()
    pivots_by_end = {pivot.confirmed_at: pivot for pivot in price_pivots(lookback, settings.lados_pivo)
                     if pivot.kind == "fundo" and pivot.confirmed_at is not None}
    last_bottom = None

    def record(state, candle, level=None):
        if state in recorded:
            return
        recorded.add(state)
        base["eventos"].append({"estado": state, "inicio_utc": utc_text(candle.start),
                                "confirmado_em_utc": utc_text(candle.end), "nivel": level})
        base["estado"] = state

    for bar in lookback:
        if bar.close < low:
            record("RETESTE INVALIDADO", bar, low)
            break
        if trigger is not None:
            continue  # Um gatilho só é revogado por fechamento abaixo da zona.
        if high < bar.low <= high + (high - low) and touch is None:
            record("APROXIMAÇÃO DA ZONA", bar, high)
        if bar.low <= high and bar.high >= low and touch is None:
            touch = bar
            record("TOQUE NA ZONA", bar, high)
        if touch is None:
            continue
        if bar.low < low:
            record("PERDA TEMPORÁRIA POR PAVIO", bar, low)
        if bar.close > high and recovery is None:
            recovery = bar
            record("RECUPERAÇÃO DO SUPORTE", bar, high)
        if (recovery is not None and rejection is None and bar.close > max(bar.open, high)
                and bar.close - bar.low >= 2 * (bar.high - bar.close)):
            rejection = bar
            record("REJEIÇÃO COMPRADORA", bar, bar.high)
        pivot = pivots_by_end.get(bar.end)
        if pivot is not None and pivot.start >= touch.start:
            if last_bottom is not None and pivot.price > last_bottom.price:
                record("FUNDO ASCENDENTE", bar, pivot.price)
            last_bottom = pivot
        if rejection is not None and bar.start >= rejection.end and bar.close > rejection.high:
            trigger = bar
            record("ROMPIMENTO DA MÁXIMA DA REJEIÇÃO", bar, rejection.high)
            record(f"CONFIRMAÇÃO EM {period.upper()}", bar, bar.close)
    if touch is not None:
        correction = [bar for bar in lookback if bar.end <= touch.end and (rejection is None or bar.end < rejection.end)]
        rebound = [bar for bar in lookback if rejection and rejection.start <= bar.start <= (trigger or lookback[-1]).start
                   and (base["estado"] != "RETESTE INVALIDADO" or bar.end < timestamp(base["eventos"][-1]["confirmado_em_utc"]))]
        a = mean(bar.volume for bar in correction) if correction else None
        b = mean(bar.volume for bar in rebound) if rebound else None
        rsi = dict(zip((bar.end for bar in closed), rsi_wilder([bar.close for bar in closed])))
        base["fluxo_e_volume"] = {"volume_medio_correcao": a, "volume_medio_retomada": b,
                                  "razao_retomada_correcao": b / a if a and b is not None else None,
                                  "rsi14_no_toque": rsi.get(touch.end),
                                  "rsi14_na_retomada": rsi.get(rebound[-1].end) if rebound else None,
                                  "cvd_correcao": sum_delta(correction, correction[0].start, correction[-1].end) if correction else None,
                                  "cvd_retomada": sum_delta(rebound, rebound[0].start, rebound[-1].end) if rebound else None}
    return base


def assess_retest(breakout, series, as_of, settings):
    base = {"estado": "SEM ROMPIMENTO 4H ATIVO", "rompimento_id": None, "zona": None, "periodos": {},
            "entrada_antecipada": False, "entrada_conservadora": False}
    if not breakout or breakout["direcao"] != "altista":
        return base
    start = timestamp(breakout["confirmado_em_utc"])
    if not 0 <= as_of - start <= 3 * PERIODS["4h"]:
        return base
    price = breakout["pivo"]["preco"]
    margin = abs(breakout["limiar"] - price)
    low, high = price - margin, price + margin
    periods = {period: retest_timeline(series[period], start, low, high, period, as_of, settings)
               for period in ("15m", "1h", "4h")}
    states = {period: row["estado"] for period, row in periods.items()}
    invalid = any(states[period] == "RETESTE INVALIDADO" for period in ("1h", "4h"))
    early = (states["15m"] == "CONFIRMAÇÃO EM 15M" and states["1h"] != "DADOS INSUFICIENTES"
             and not invalid)
    conservative = states["4h"] == "CONFIRMAÇÃO EM 4H" and not invalid
    state = ("RETESTE INVALIDADO" if invalid else "CONFIRMAÇÃO NO TIMEFRAME ORIGINAL" if conservative
             else "CONFIRMAÇÃO EM 1H" if states["1h"] == "CONFIRMAÇÃO EM 1H"
             else states["15m"])
    return {"estado": state, "rompimento_id": breakout["id"], "rompimento_confirmado_em_utc": utc_text(start),
            "zona": {"de": low, "ate": high}, "periodos": periods, "entrada_antecipada": early or (
                states["1h"] == "CONFIRMAÇÃO EM 1H" and not invalid), "entrada_conservadora": conservative}


def price_distance(price, level):
    return None if price is None else 100 * (price / level - 1)


def assess_live_price(price, levels, retest, atr, settings):
    entry = retest["zona"] or levels.get("entradas", {}).get(levels.get("cenario_em_foco"))
    stop = (levels.get("stop_operacional") or {}).get("preco")
    if price is None:
        state = "PREÇO ATUAL INDISPONÍVEL"
    elif stop and price <= stop:
        state = "PREÇO NO STOP OU ABAIXO"
    elif not entry:
        state = "SEM ZONA DE ENTRADA"
    elif price < entry["de"]:
        state = "PREÇO ABAIXO DA ZONA"
    elif price <= entry["ate"]:
        state = "PREÇO NA ZONA"
    elif atr and (price - entry["ate"]) / atr > settings.swing_atr_extensao:
        state = "PREÇO ESTENDIDO"
    else:
        state = "PREÇO ACIMA DA ZONA"
    return {"estado": state, "preliminar": True, "preco": price, "zona": entry, "stop_referencia": stop,
            "entrada_antecipada_em_avaliacao": retest["entrada_antecipada"] and state in (
                "PREÇO NA ZONA", "PREÇO ACIMA DA ZONA"),
            "entrada_conservadora_em_avaliacao": retest["entrada_conservadora"] and state in (
                "PREÇO NA ZONA", "PREÇO ACIMA DA ZONA")}


def operational_context(instrument, series, levels, as_of, settings):
    rows = instrument["periodos"]
    latest = next((rows[p]["intrabar"] for p in ("5m", "15m", "1h")
                   if rows[p]["intrabar"]["preco_recente"] is not None), None)
    price = latest["preco_recente"] if latest else None
    latest_closed = rows["1h"]["intrabar"]["fechamento_anterior"]
    structure = (rows["4h"]["estrutura"] or {}).get("estrutura_pivos") or {}
    events = structure.get("eventos", [])
    retest = assess_retest(events[-1] if events else None, series, as_of, settings)
    zone = retest["zona"]
    preliminary = None
    if zone and price is not None:
        live = rows["15m"]["em_formacao"]
        if price < zone["de"]:
            preliminary = "PREÇO ABAIXO DA ZONA"
        elif live and live["minima"] < zone["de"] and price > zone["ate"]:
            preliminary = "PERDA POR PAVIO E RECUPERAÇÃO PRELIMINAR"
        elif zone["de"] <= price <= zone["ate"]:
            preliminary = "PREÇO NA ZONA"
        elif live and live["minima"] <= zone["ate"] and price > zone["ate"]:
            preliminary = "RECUPERAÇÃO PRELIMINAR ACIMA DA ZONA"
        elif price <= zone["ate"] + (zone["ate"] - zone["de"]):
            preliminary = "APROXIMAÇÃO PRELIMINAR"
        else:
            preliminary = "PREÇO ACIMA DA ZONA"
    observed_15m = rows["15m"]["intrabar"]
    delta = observed_15m["delta_agressao"]
    buying = None
    if zone and observed_15m["preco_recente"] is not None and rows["15m"]["em_formacao"]:
        live = rows["15m"]["em_formacao"]
        buying = (observed_15m["preco_recente"] > max(zone["ate"], live["abertura"]) and live["minima"] <= zone["ate"])
    return {"preco_recente": price, "observacao": latest["observado_em_utc"] if latest else None,
            "periodo_do_preco": next((p for p in ("5m", "15m", "1h") if rows[p]["intrabar"] is latest), None),
            "fechamento_1h": latest_closed,
            "variacao_desde_fechamento_1h_pct": price_distance(price, latest_closed) if latest_closed else None,
            "reteste_fechado": retest, "reteste_intrabar": preliminary,
            "retomada_compradora_intrabar": {"preliminar": True, "preco_sugere": buying,
                                             "delta_15m_positivo": delta["delta_base"] > 0 if delta else None},
            "avaliacao_preco": assess_live_price(price, levels, retest, rows["1h"]["atr14"], settings),
            "distancias_pct": {"entradas": {name: {"de": price_distance(price, band["de"]),
                                                  "ate": price_distance(price, band["ate"])}
                                           for name, band in levels.get("entradas", {}).items() if band},
                               **{group: [{"preco": entry["preco"], "periodo": entry["periodo"],
                                           "distancia_pct": price_distance(price, entry["preco"])}
                                          for entry in levels.get(group, [])] for group in ("suportes", "resistencias")}}}
