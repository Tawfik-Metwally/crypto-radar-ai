from math import log10
from statistics import fmean, pstdev

from .indicators import ema
from .market import BENCHMARK, BITSTAMP, PERIODS, timestamp, utc_text
from .structure import price_pivots


SWING_MARKETS = {"BTC": BITSTAMP, "ETH": "BINANCE:ETHUSDT", "PENDLE": "BINANCE:PENDLEUSDT", "FET": "BINANCE:FETUSDT"}
TECHNICAL_PERIODS = ("1w", "1d", "4h", "2h", "1h", "30m", "15m")
REACHED = "VERIFICADO E ATINGIDO"
UNREACHED = "VERIFICADO E NÃO ATINGIDO"
UNKNOWN = "NÃO VERIFICADO"


def change(last, first):
    return 100 * (last / first - 1)


def evidence(name, result, detail, period, end, observed=None):
    return {"criterio": name, "estado": UNKNOWN if result is None else REACHED if result else UNREACHED,
            "explicacao": detail, "periodo": period, "fim_utc": end, "observado": observed}


def period_context(row, series, period, now):
    if not series:
        return {"estado": row["qualidade_dados"], "motivo": row["ausencias"].get("dados"), "fim_utc": None,
                "tendencia_pivos": None, "estado_estrutural": None, "ultimo_rompimento": None,
                "ultimo_bos": None, "ultimo_choch": None, "divergencias": [], "setup_preco_volume": []}
    structure = row["estrutura"]["estrutura_pivos"]
    tail = structure["eventos"]
    last = tail[-1] if tail else None
    active = next((event for event in reversed(tail) if event["acompanhamento"]["estado"] != "INVALIDADO"), None)
    divergences = []
    for module in row["divergencias"].values():
        for item in module["eventos"]:
            confirmation = item["pivos"][1]["confirmado_em_utc"]
            age = (now - timestamp(confirmation)) // PERIODS[period] if confirmation else None
            state = item["estado"]
            if state == "CONFIRMADO" and age > 10:
                state = "EXPIRADO"
            divergences.append({**item, "estado": state, "idade_candles": age,
                                "direcao": item["tipo"].split("_", 1)[0], "confirmado_em_utc": confirmation})
    prices = [c.close for c in series]
    returns = [change(b, a) for a, b in zip(prices[-31:], prices[-30:])] if len(prices) >= 31 else []
    return {"estado": "ATUALIZADO", "fim_utc": utc_text(series[-1].end), "preco": prices[-1],
            "tendencia_pivos": structure["tendencia"], "sequencia": structure["sequencia"],
            "estado_estrutural": active["direcao"] if active else structure["tendencia"],
            "estrutura_em_uso": "Última quebra ainda sem falsa ruptura" if active else "Sequência de pivôs confirmados",
            "evento_estrutural_em_uso": active["id"] if active else None,
            "ultimo_rompimento": last, "ultimo_bos": next((e for e in reversed(tail) if e["tipo"] == "BOS"), None),
            "ultimo_choch": next((e for e in reversed(tail) if e["tipo"] == "CHoCH"), None),
            "divergencias": divergences, "setup_preco_volume": row["preco_volume"]["eventos"],
            "rsi14": row["rsi14"], "macd": row["macd"], "atr14": row["atr14"],
            "ema20": ema(prices, 20)[-1], "ema50": ema(prices, 50)[-1],
            "distancia_maxima_60_candles_pct": change(prices[-1], max(prices[-60:])),
            "volatilidade_30_retornos_pct": pstdev(returns) if returns else None}


def macro_regime(weekly, daily):
    week, day = weekly["tendencia_pivos"], daily["estado_estrutural"]
    if weekly["estado"] != "ATUALIZADO" or daily["estado"] != "ATUALIZADO":
        return "REGIME INDETERMINADO"
    if week == "baixista" and day == "altista":
        return "RECUPERAÇÃO CONTRA TENDÊNCIA"
    if week == "altista" and day == "baixista":
        return "POSSÍVEL TRANSIÇÃO DE REGIME"
    average = weekly.get("ema50")
    latest_choch = weekly.get("ultimo_choch")
    if (average and latest_choch and weekly["estado_estrutural"] == latest_choch["direcao"]
            and ((week == "baixista" and latest_choch["direcao"] == "altista" and weekly["preco"] > average)
                 or (week == "altista" and latest_choch["direcao"] == "baixista" and weekly["preco"] < average))):
        return "POSSÍVEL TRANSIÇÃO DE REGIME"
    return {"altista": "TENDÊNCIA PRIMÁRIA ALTISTA", "baixista": "TENDÊNCIA PRIMÁRIA BAIXISTA",
            "lateralizada": "LATERALIZAÇÃO"}.get(week, "REGIME INDETERMINADO")


def technical_levels(series, price, settings):
    supports, resistances = [], []
    for period in ("1h", "4h", "1d", "1w"):
        bars = series[period]
        pivots = list(price_pivots(bars[-settings.janela_pivos:], settings.lados_pivo))
        for pivot in pivots:
            if pivot.confirmed_at is None or pivot.confirmed_at > bars[-1].end:
                continue
            if pivot.kind == "fundo" and pivot.price < price:
                supports.append({**pivot.report(), "periodo": period})
            if pivot.kind == "topo" and pivot.price > price:
                resistances.append({**pivot.report(), "periodo": period})
    supports.sort(key=lambda x: x["preco"], reverse=True)
    resistances.sort(key=lambda x: x["preco"])
    return supports, resistances


def trade_levels(series, periods, settings):
    hourly = periods["1h"]
    price = hourly.get("preco")
    result = {"referencia": price, "fim_utc": hourly["fim_utc"], "stop_operacional": None,
              "invalidacao_estrutural": None, "risco_pct": None, "espaco_ate_barreira_pct": None,
              "barreira_tecnica": None, "alvos_matematicos": [], "alvos_tecnicos": [],
              "suportes": [], "resistencias": [], "entradas": {}, "lacuna": None}
    if price is None:
        return {**result, "lacuna": "Último fechamento de 1h atualizado ausente."}
    supports, resistances = technical_levels(series, price, settings)
    stop_pivot = next((x for x in supports if x["periodo"] == "1h"), None)
    barrier = next((x for x in resistances if x["periodo"] != "1h"), None)
    atr = hourly.get("atr14")
    stop = stop_pivot["preco"] - atr * settings.swing_atr_stop if stop_pivot and atr else None
    if stop is not None and stop <= 0:
        stop = None
    invalidation = next((x for x in supports if x["periodo"] in ("4h", "1d") and x["preco"] <= (stop or price)), None)
    risk = price - stop if stop is not None else None
    targets = [{"tipo": "MATEMÁTICO", "pct": p, "preco": price * (1 + p/100),
                "risco_retorno": price * p/100 / risk if risk else None} for p in (10, 20, 30, 50)]
    chart_targets = [{**r, "tipo": "TÉCNICO", "potencial_pct": change(r["preco"], price),
                       "risco_retorno": (r["preco"] - price) / risk if risk else None}
                     for r in resistances if r["periodo"] != "1h"][:6]
    urgent_resistances = [r for r in resistances if r["preco"] < price * (1 + settings.swing_objetivo_pct/100)]
    early = {"de": stop_pivot["preco"], "ate": stop_pivot["preco"] + 0.5 * atr,
             "gatilho": "Defesa do fundo com fechamento acima da área e confirmação em 4h."} if stop_pivot and atr else None
    confirmation = {"de": barrier["preco"], "ate": barrier["preco"] + 0.5 * atr,
                    "gatilho": "Fechamento de 4h acima da resistência com agressão spot positiva."} if barrier and atr else None
    breakout = periods["4h"]["ultimo_rompimento"]
    retest = None
    if (breakout and recent(breakout, timestamp(periods["4h"]["fim_utc"]), "4h") and breakout["direcao"] == "altista"
            and breakout["acompanhamento"]["estado"] in ("EM FORMAÇÃO", "CONFIRMADO")):
        level, margin = breakout["pivo"]["preco"], breakout["acompanhamento"]["margem"]
        retest = {"de": level - margin, "ate": level + margin, "gatilho": "Toque na banda e fechamento posterior a favor.",
                  "estado": breakout["acompanhamento"]["estado"], "evento_id": breakout["id"]}
    return {**result, "stop_operacional": {"preco": stop, "pivo": stop_pivot, "atr14": atr} if stop else None,
            "invalidacao_estrutural": invalidation, "risco_pct": 100 * risk / price if risk else None,
            "espaco_ate_barreira_pct": change(barrier["preco"], price) if barrier else None,
            "barreira_tecnica": barrier, "alvos_matematicos": targets, "alvos_tecnicos": chart_targets,
            "suportes": supports[:6], "resistencias": urgent_resistances[:8],
            "entradas": {"antecipada": early, "confirmacao": confirmation, "reteste": retest},
            "lacuna": None if stop and invalidation and barrier else
                "Falta " + ", ".join(label for value, label in ((stop, "fundo de 1h com ATR"),
                (invalidation, "invalidação estrutural de 4h/1d"), (barrier, "resistência técnica acima")) if value is None) + "."}


def recent(event, now, period):
    return bool(event and 0 <= now - timestamp(event["confirmado_em_utc"]) <= 3 * PERIODS[period])


def swing_decision(periods, levels, flow, settings, now):
    hourly, four, day, two = (periods[p] for p in ("1h", "4h", "1d", "2h"))
    price = levels["referencia"]
    breakout = four["ultimo_rompimento"]
    four_fresh = four["estado"] == "ATUALIZADO"
    fresh_break = recent(breakout, now, "4h")
    active_up = fresh_break and breakout["direcao"] == "altista" and breakout["acompanhamento"]["estado"] != "INVALIDADO"
    early = any(item["direcao"] == "altista" and item["estado"] == "CONFIRMADO"
                for context in (day, four, two) for item in context["divergencias"])
    advance = any(periods[p]["estado_estrutural"] == "altista" for p in ("1h", "30m", "15m"))
    spot = flow.get("janelas", {}).get("4h", {})
    delta = spot.get("delta_normalizado") if spot.get("estado") == "CONFIRMADO" else None
    space = levels["espaco_ate_barreira_pct"]
    objective = settings.swing_objetivo_pct
    enough_space = space is not None and space >= objective
    evaluable = price is not None and four_fresh and day["estado"] == "ATUALIZADO"
    evidence_items = [
        evidence("Rompimento recente de 4h", active_up if four_fresh else None,
                 "Busca rompimento altista ativo nos últimos três candles de 4h.", "4h", four["fim_utc"], breakout),
        evidence("Divergência altista ativa", early if four_fresh and day["estado"] == "ATUALIZADO" else None,
                 "Usa eventos confirmados de 1d, 4h e 2h com até dez candles desde a confirmação.", "1d/4h/2h", four["fim_utc"]),
        evidence("Timing em recuperação", advance if hourly["estado"] == "ATUALIZADO" else None,
                 "Procura mudança estrutural altista em 1h, 30min ou 15min.", "1h/30m/15m", hourly["fim_utc"]),
        evidence("CVD Spot positivo", delta > 0 if delta is not None else None,
                 "Saldo de agressão medido na Binance Spot." if delta is not None else "CVD 4h contínuo indisponível.",
                 "4h", spot.get("fim_utc"), delta),
        evidence("Espaço até a resistência", enough_space if space is not None else None,
                 f"Exige espaço de pelo menos {objective:g}% até a primeira resistência de 4h ou superior.",
                 "4h/1d/1w", hourly["fim_utc"], space),
        evidence("Stop e invalidação disponíveis", True if levels["stop_operacional"] and levels["invalidacao_estrutural"] else None,
                 levels["lacuna"] or "Stop ancorado num fundo de 1h e invalidação em pivô de 4h ou diário.",
                 "1h/4h/1d", hourly["fim_utc"]),
    ]
    for period, context in (("1d", day), ("4h", four), ("2h", two)):
        forming = [item for item in context["divergencias"] if item["direcao"] == "altista" and item["estado"] == "EM FORMAÇÃO"]
        if forming:
            item = evidence("Divergência altista em formação", None,
                            "Faltam candles à direita do segundo pivô.", period, context["fim_utc"], forming)
            item["estado"] = "PRELIMINAR"
            evidence_items.append(item)
    if not evaluable:
        return "ESPERA — SEM SETUP", "Aguardar fechamentos atualizados de 1h, 4h e diário.", evidence_items
    if fresh_break and breakout["direcao"] == "altista" and breakout["acompanhamento"]["estado"] == "INVALIDADO":
        return "SETUP INVALIDADO", "Reavaliar após novo rompimento acima da resistência, confirmado em 4h.", evidence_items
    if fresh_break and breakout["direcao"] == "baixista" and price < breakout["pivo"]["preco"]:
        return "EVITAR ENTRADA — RISCO DE QUEDA", "Aguardar recuperação do nível rompido e fechamento de 4h acima dele.", evidence_items
    risk_ok = levels["stop_operacional"] is not None and levels["invalidacao_estrutural"] is not None
    enough = enough_space and risk_ok and delta is not None and delta > 0
    if active_up and hourly.get("atr14") and price > breakout["limiar"] + settings.swing_atr_extensao * hourly["atr14"]:
        return "ENTRADA ESTENDIDA — AGUARDAR CORREÇÃO", "Aguardar retorno à região do rompimento medido em ATR.", evidence_items
    if active_up and enough and advance:
        if breakout["acompanhamento"]["estado"] != "CONFIRMADO":
            return "AGUARDAR RETESTE", "Aguardar reteste do pivô rompido e fechamento a favor.", evidence_items
        return "COMPRA CONFIRMADA EM AVALIAÇÃO", "Preservar o reteste, a invalidação e o saldo de agressão spot.", evidence_items
    if early and enough and advance and levels["entradas"].get("antecipada") and price <= levels["entradas"]["antecipada"]["ate"]:
        return "COMPRA AGRESSIVA EM AVALIAÇÃO", "Aguardar o rompimento de 4h para mudar para confirmação.", evidence_items
    if active_up and advance:
        return "ALERTA ALTISTA INICIAL", "Aguardar espaço técnico, stop verificável e confirmação de fluxo ou reteste.", evidence_items
    if active_up or early:
        return "ESPERA — SETUP EM FORMAÇÃO", "Aguardar mudança do timing de entrada e confirmação pelo conjunto de evidências.", evidence_items
    return "ESPERA — SEM SETUP", "Aguardar divergência altista ativa ou rompimento de 4h.", evidence_items


def unit(value):
    return max(0.0, min(1.0, value))


def mean_complete(values):
    return fmean(values) if values and all(v is not None for v in values) else None


def score_components(asset, contexts, levels, technical, spot, settings):
    windows = technical.get("forca_relativa", {}).get("janelas", {}).get(BENCHMARK, {})
    flow = technical.get("fluxo_cvd", {}).get("janelas", {})
    structure_score = {"altista": 1.0, "lateralizada": 0.5, "baixista": 0.0}
    def relative(labels, scale):
        if asset == "BTC":
            return 0.5 if len(spot["1d"]) >= 31 and len(spot["1h"]) >= 49 else None
        avg = mean_complete([windows.get(label, {}).get("variacao_pct") for label in labels])
        return unit(0.5 + avg / scale) if avg is not None else None

    cvd = mean_complete([flow.get(w, {}).get("delta_normalizado") for w in ("4h", "24h", "7d")])
    room = levels["espaco_ate_barreira_pct"]
    risk = levels["risco_pct"]
    candles = spot["1h"][-24:]
    notional = sum(c.volume_quote for c in candles) if len(candles) == 24 and all(c.volume_quote is not None for c in candles) else None
    return {"estrutura": mean_complete([structure_score.get(contexts[p]["estado_estrutural"]) for p in ("1d", "4h")]),
            "relativa_longa": relative(("7d", "30d"), 40), "relativa_curta": relative(("24h", "48h"), 20),
            "cvd_spot": unit((cvd + 1) / 2) if cvd is not None else None,
            "espaco_tecnico": unit(room / (2 * settings.swing_objetivo_pct)) if room is not None else None,
            "risco_retorno": unit(room / risk / 4) if risk and room is not None else None,
            "liquidez": unit((log10(notional) - 4) / 5) if notional else None}


def rank_scores(assets, weights):
    out = []
    total = sum(weights.values())
    for asset, data in assets.items():
        components = data["componentes"]
        observed = sum(weights[name] for name, value in components.items() if value is not None)
        if not observed:
            out.append({"ativo": asset, "score": None, "cobertura_pesos": 0, "contribuicoes": {}})
            continue
        parts = {name: 100 * value * weights[name] / observed for name, value in components.items() if value is not None}
        adjustment = 25 * (1 - observed / total)
        out.append({"ativo": asset, "score": max(0, sum(parts.values()) - adjustment), "cobertura_pesos": observed / total,
                    "contribuicoes": parts, "penalidade_lacunas": adjustment,
                    "componentes_ausentes": [k for k, v in components.items() if v is None]})
    return sorted(out, key=lambda row: (row["score"] is None, -(row["score"] or 0), row["ativo"]))


def swing_ranking(assets, weights):
    ranking = rank_scores(assets, weights)
    first = ranking[0]["ativo"] if ranking[0]["score"] is not None else None
    sensitivity = set()
    for name, weight in weights.items():
        for factor in (0.8, 1.2):
            trial = rank_scores(assets, {**weights, name: weight * factor})
            if trial[0]["score"] is not None:
                sensitivity.add(trial[0]["ativo"])
    dimensions = {}
    for label in ("potencial_tecnico", "entrada_ajustada_ao_risco", "forca_relativa"):
        rows = [{"ativo": name, "valor": item["medidas_ranking"][label]} for name, item in assets.items()]
        dimensions[label] = sorted(rows, key=lambda row: (row["valor"] is None, -(row["valor"] or 0), row["ativo"]))
    candidates = [row["ativo"] for row in ranking if row["cobertura_pesos"] >= 0.65 and assets[row["ativo"]]["estado"]
                  in ("COMPRA CONFIRMADA EM AVALIAÇÃO", "COMPRA AGRESSIVA EM AVALIAÇÃO")]
    return {"pesos": weights, "qualidade_setup": ranking, **dimensions, "primeiro_no_score": first,
            "lideres_na_sensibilidade": sorted(sensitivity), "lideranca_instavel": len(sensitivity) > 1,
            "candidatos_criterios": candidates, "melhor_candidato": candidates[0] if candidates else None,
            "metodologia": "Heurística 0–100 com cobertura e penalidade separadas. Sensibilidade altera um peso por vez em ±20%."}


def position_status(position, levels, series):
    entry, open_time = position["preco_entrada"], timestamp(position["entrada_utc"])
    last, end = levels["referencia"], levels["fim_utc"]
    result = {"entrada_utc": utc_text(open_time), "preco_entrada": entry, "fim_utc": end,
              "retorno_nao_realizado_pct": None, "mfe_pct": None, "mae_pct": None, "periodo_excursao": None,
              "stop_pct_em_relacao_ao_ultimo_fechado": None, "distancia_alvos_tecnicos_pct": []}
    if end is None or timestamp(end) <= open_time:
        return {**result, "estado": "DADOS INSUFICIENTES", "motivo": "Falta fechamento posterior à entrada."}
    stop = levels["stop_operacional"]
    result.update(estado="ATUALIZADO", retorno_nao_realizado_pct=change(last, entry),
                  stop_pct_em_relacao_ao_ultimo_fechado=change(stop["preco"], last) if stop else None,
                  distancia_alvos_tecnicos_pct=[t["potencial_pct"] for t in levels["alvos_tecnicos"]])
    for period in ("1h", "4h", "1d"):
        bars = [bar for bar in series[period] if bar.start >= open_time]
        if bars and bars[0].start == open_time and bars[-1].end == timestamp(end):
            result.update(mfe_pct=max(0, change(max(bar.high for bar in bars), entry)),
                          mae_pct=min(0, change(min(bar.low for bar in bars), entry)), periodo_excursao=period)
            break
    if result["periodo_excursao"] is None:
        result["motivo_excursao"] = "A série fechada não cobre integralmente o intervalo desde o timestamp de entrada."
    return result


def analyze_swing(report, series, settings, now, positions=None):
    assets = {}
    for asset, market in SWING_MARKETS.items():
        spot_market = BENCHMARK if market == BITSTAMP else market
        spot = report["mercados"][spot_market]
        instrument = report["mercados"][market]
        contexts = {p: period_context(instrument["periodos"][p], series[market][p], p, now) for p in TECHNICAL_PERIODS}
        levels = trade_levels(series[market], contexts, settings)
        state, trigger, checks = swing_decision(contexts, levels, spot["fluxo_cvd"], settings, now)
        components = score_components(asset, contexts, levels, spot, series[spot_market], settings)
        pair = spot.get("forca_relativa", {}).get("janelas", {}).get(BENCHMARK, {})
        relative = mean_complete([pair.get(window, {}).get("variacao_pct") for window in ("7d", "30d")])
        if asset == "BTC" and components["relativa_longa"] is not None:
            relative = 0.0
        room, risk = levels["espaco_ate_barreira_pct"], levels["risco_pct"]
        assets[asset] = {"mercado_tecnico": market, "mercado_fluxo": spot_market, "estado": state,
                         "gatilho_mudanca": trigger, "regime_macro": macro_regime(contexts["1w"], contexts["1d"]),
                         "horizontes": contexts, "niveis": levels, "evidencias": checks,
                         "manutencao": "Monitorar invalidação técnica, reteste e sustentação spot nos candles fechados.",
                         "componentes": components,
                         "medidas_ranking": {"potencial_tecnico": room, "entrada_ajustada_ao_risco": room / risk
                                              if room is not None and risk else None, "forca_relativa": relative}}
        if positions and asset in positions:
            assets[asset]["posicao_informada"] = position_status(positions[asset], levels, series[market])
    status = "ATUALIZADO" if all(item["niveis"]["referencia"] is not None for item in assets.values()) else "PARCIAL"
    return {"versao_metodologia": "1.0", "estado": status, "referencia_utc": utc_text(now), "objetivo_pct": settings.swing_objetivo_pct,
            "escopo": "Swing spot de dias a semanas", "ativos": assets, "ranking": swing_ranking(assets, settings.swing_pesos),
            "limitacoes": ["Score heurístico sem calibração fora da amostra.", "A análise usa apenas candles fechados.",
                           "Dominância, derivativos e dados institucionais ficam fora do score nesta versão."]}
