from statistics import fmean

from .market import DAY, PERIODS, timestamp
from .structure import price_pivots


SWING_PERIODS = ("4h", "1d", "1w")
STRENGTH = {"1h": 1, "4h": 2, "1d": 3, "1w": 4}
VIABLE_PATHS = ("CAMINHO FAVORÁVEL", "CAMINHO COM OBSTÁCULOS INTERMEDIÁRIOS")
PERCENTAGES = (10, 20, 30)


def percent(last, first):
    return 100 * (last / first - 1)


def confirmed_levels(series, settings):
    levels = []
    for period in STRENGTH:
        bars = series[period]
        cutoff = max(0, len(bars) - settings.janela_pivos)
        for pivot in price_pivots(bars, settings.lados_pivo):
            if pivot.index < cutoff or pivot.confirmed_at is None:
                continue
            bar = bars[pivot.index]
            earlier = bars[max(0, pivot.index - settings.janela_volume):pivot.index]
            benchmark = fmean(item.volume for item in earlier) if len(earlier) == settings.janela_volume else None
            upper_wick = (bar.high - max(bar.open, bar.close)) / (bar.high - bar.low) if bar.high > bar.low else None
            levels.append({**pivot.report(), "periodo": period, "pavio_superior_fracao": upper_wick,
                           "volume_relativo": bar.volume / benchmark if benchmark else None})
    return levels


def cluster_resistances(levels, entry, atr4, reference):
    tops = sorted((level for level in levels if level["tipo"] == "topo" and level["preco"] > entry),
                  key=lambda level: level["preco"])
    band = max(entry * 0.001, (atr4 or 0) * 0.2)
    groups = []
    for level in tops:
        if not groups or level["preco"] - groups[-1][0]["preco"] > band:
            groups.append([])
        groups[-1].append(level)
    result = []
    for group in groups:
        strongest = max(group, key=lambda r: (STRENGTH[r["periodo"]], r["confirmado_em_utc"], r["preco"]))
        freshest = max(timestamp(row["confirmado_em_utc"]) for row in group)
        tests = {timestamp(row["inicio_utc"]) // DAY for row in group}
        periods = sorted({row["periodo"] for row in group}, key=STRENGTH.get)
        rejected = {timestamp(row["inicio_utc"]) // DAY for row in group if (row.get("pavio_superior_fracao") or 0) >= 0.4}
        volume_rejections = {timestamp(row["inicio_utc"]) // DAY for row in group if
                             (row.get("volume_relativo") or 0) >= 1.3 and (row.get("pavio_superior_fracao") or 0) >= 0.4}
        age = max(0, reference - freshest) / DAY
        weight = (STRENGTH[strongest["periodo"]] + min(len(tests) - 1, 2) + int(len(periods) > 1)
                  + int(bool(rejected)) + int(bool(volume_rejections)) + int(age <= 3))
        bottom, top = group[0]["preco"], group[-1]["preco"]
        result.append({"preco": strongest["preco"], "periodo": strongest["periodo"],
                       "confirmado_em_utc": strongest["confirmado_em_utc"], "faixa": {"de": bottom, "ate": top},
                       "distancia_pct": percent(bottom, entry), "distancia_atr_4h": (bottom - entry) / atr4 if atr4 else None,
                       "idade_dias": age, "testes_em_dias_distintos": len(tests), "periodos": periods,
                       "rejeicoes_em_dias_distintos": len(rejected), "rejeicoes_com_volume": len(volume_rejections),
                       "relevancia": "FORTE" if weight >= 6 else "MODERADA" if weight >= 4 else "LOCAL",
                       "pontuacao_heuristica": weight})
    return result


def target_path(levels, entry, context, settings, stop=None):
    reference, atr4, four = context["referencia"], context["atr4"], context["estrutura_4h"]
    obstacles = cluster_resistances(levels, entry, atr4, reference)
    technical = [row for row in obstacles if row["periodo"] in SWING_PERIODS]
    objectives = sorted({*PERCENTAGES, settings.swing_objetivo_pct})
    fee, slip = settings.swing_taxa_lado_pct / 100, settings.swing_slippage_lado_pct / 100
    effective = entry * (1 + fee) * (1 + slip)
    proceeds = (1 - fee) * (1 - slip)
    rr_floor = (effective + settings.swing_rr_minimo * (effective - stop * proceeds)) / proceeds if stop is not None else 0
    outcomes = []
    for goal in objectives:
        price = entry * (1 + goal / 100)
        gross_floor = max(rr_floor, effective * (1 + goal / 100) / proceeds)
        anchor = next((row for row in technical if row["faixa"]["de"] >= gross_floor), None)
        between = [row for row in obstacles if row["faixa"]["de"] < price]
        before_anchor = [row for row in obstacles if row["faixa"]["de"] < anchor["faixa"]["de"]] if anchor else between
        strong = [row for row in before_anchor if row["relevancia"] == "FORTE" and row["periodo"] in SWING_PERIODS]
        near_rejection = any(row["distancia_atr_4h"] is not None and row["distancia_atr_4h"] <= 1
                             and row["rejeicoes_com_volume"] for row in strong)
        if not context["cobertura"]:
            state, reason = "DADOS INSUFICIENTES", "Faltam candles fechados suficientes de 4h e diário."
        elif not anchor:
            state, reason = "POTENCIAL TÉCNICO INSUFICIENTE", "Os pivôs observados não sustentam o objetivo líquido e o risco do cenário."
        elif near_rejection and four == "baixista":
            state, reason = "CAMINHO BLOQUEADO POR RESISTÊNCIA RELEVANTE", "Rejeição com volume perto da entrada e estrutura de 4h baixista."
        elif strong and four != "altista":
            state, reason = "DEPENDENTE DE ROMPIMENTO ESTRUTURAL", "A travessia de uma resistência forte depende de melhora na estrutura de 4h."
        elif before_anchor:
            state, reason = "CAMINHO COM OBSTÁCULOS INTERMEDIÁRIOS", "Existe um alvo técnico além do objetivo, condicionado aos rompimentos intermediários."
        else:
            state, reason = "CAMINHO FAVORÁVEL", "Existe um alvo técnico e nenhum obstáculo intermediário foi identificado na janela."
        outcomes.append({"objetivo_pct": goal, "objetivo_matematico": price, "alvo_tecnico": anchor,
                         "preco_minimo_com_custos_e_rr": gross_floor,
                         "estado": state, "motivo": reason, "obstaculos_ate_objetivo": len(between),
                         "obstaculos_ate_alvo_tecnico": len(before_anchor) if anchor else None, "obstaculos_fortes": len(strong)})
    return {"versao_metodologia": "1.0", "preco_entrada": entry, "resistencias_agrupadas": obstacles,
            "primeira_resistencia": obstacles[0] if obstacles else None, "objetivos": outcomes,
            "objetivo_configurado": next(row for row in outcomes if row["objetivo_pct"] == settings.swing_objetivo_pct),
            "evidencias_travessia": {"estrutura_4h": four, "estrutura_diaria": context["estrutura_diaria"],
                                    "ultimo_rompimento_4h": context["rompimento_4h"]},
            "condicoes_continuidade": ["Superar as faixas intermediárias por fechamento de 4h e sustentar a estrutura.",
                                       "Reavaliar após perda do fundo que sustenta o cenário ou falsa ruptura."]}


def stop_from(pivots, entry, atrs, periods, settings):
    choices = [p for p in pivots if p["tipo"] == "fundo" and p["periodo"] in periods and
               p["preco"] < entry and atrs.get(p["periodo"])]
    pivot = max(choices, key=lambda p: p["preco"], default=None)
    if not pivot:
        return None
    atr = atrs[pivot["periodo"]]
    value = pivot["preco"] - settings.swing_atr_stop * atr
    return {"preco": value, "pivo": pivot, "atr": atr, "periodo": pivot["periodo"],
            "fator_atr": settings.swing_atr_stop} if value > 0 else None


def evaluate_price(entry, stop, objectives, settings):
    fee, slippage = settings.swing_taxa_lado_pct / 100, settings.swing_slippage_lado_pct / 100
    effective = entry * (1 + fee) * (1 + slippage)
    proceeds = (1 - fee) * (1 - slippage)
    risk = effective - stop * proceeds if stop is not None and stop < entry else None
    return {"entrada": entry, "entrada_com_custos": effective,
            "risco_pct": 100 * risk / effective if risk is not None else None,
            "risco_sem_custos_pct": 100 * (entry - stop) / entry if risk is not None else None,
            "alvos": [{"objetivo_pct": target["objetivo_pct"], "matematico": target["objetivo_matematico"],
                       "tecnico": target["alvo_tecnico"]["preco"] if target["alvo_tecnico"] else None,
                       "retorno_tecnico_liquido_pct": percent(target["alvo_tecnico"]["preco"] * proceeds, effective)
                           if target["alvo_tecnico"] else None,
                       "retorno_matematico_liquido_pct": percent(target["objetivo_matematico"] * proceeds, effective),
                       "rr_tecnico": (target["alvo_tecnico"]["preco"] * proceeds - effective) / risk
                           if risk and target["alvo_tecnico"] else None,
                       "rr_matematico": (target["objetivo_matematico"] * proceeds - effective) / risk if risk else None,
                       "estado_caminho": target["estado"]} for target in objectives]}


def entry_scenarios(zones, levels, price, atrs, context, settings):
    result = {}
    for name in ("antecipada", "confirmacao", "reteste"):
        zone = zones.get(name)
        if zone is None or not 0 < zone["de"] <= zone["ate"]:
            result[name] = {"estado": "DADOS INSUFICIENTES", "motivo": "A zona depende de pivô, ATR ou evento recente.", "zona": None}
            continue
        lo, hi = zone["de"], zone["ate"]
        midpoint = (lo + hi) / 2
        tactical = stop_from(levels, lo, atrs, ("1h",), settings) if name == "antecipada" else None
        swing = stop_from(levels, lo, atrs, ("4h", "1d"), settings)
        operational = tactical or swing
        structural = max((x for x in levels if x["tipo"] == "fundo" and x["periodo"] in ("4h", "1d") and
                          x["preco"] < (operational["preco"] if operational else lo)), key=lambda x: x["preco"], default=None)
        macro = max((x for x in levels if x["tipo"] == "fundo" and x["periodo"] == "1w" and
                     x["preco"] < (structural["preco"] if structural else lo)), key=lambda x: x["preco"], default=None)
        evaluations = {}
        for label, value in (("inferior", lo), ("medio", midpoint), ("superior", hi)):
            path = target_path(levels, value, context, settings, operational["preco"] if operational else None)
            evaluation = evaluate_price(value, operational["preco"] if operational else None, path["objetivos"], settings)
            evaluation["status_caminho"] = path["objetivo_configurado"]["estado"]
            if label == "medio":
                evaluation["caminho"] = path
            evaluations[label] = evaluation
        distance = price - min(hi, max(lo, price))
        result[name] = {"estado": "CALCULADO" if operational and structural else "DADOS INSUFICIENTES",
                        "motivo": None if operational and structural else "Falta stop verificável ou fundo estrutural abaixo do stop.",
                        "zona": zone, "stop_operacional": operational, "stop_antecipado": tactical, "stop_swing": swing,
                        "invalidacao_estrutural": structural, "invalidacao_macro": macro,
                        "custos_por_lado_pct": {"taxa": settings.swing_taxa_lado_pct, "slippage": settings.swing_slippage_lado_pct},
                        "pontos": evaluations, "distancia_zona_pct": 100 * distance / price,
                        "distancia_zona_atr_1h": distance / atrs["1h"] if atrs.get("1h") else None,
                        "distancia_invalidacao_pct": percent(structural["preco"], price) if structural else None,
                        "retorno_restante_pct": [{"preco": row["tecnico"], "retorno_pct": percent(row["tecnico"], price)}
                                                for row in evaluations["medio"]["alvos"] if row["tecnico"] is not None]}
    return result
