from .market import BITSTAMP, BITSTAMP_OHLC


def check(period, row, as_of, name, value, reference, matched, explanation):
    candle = row["ultimo_fechado"]
    if row["situacao"] == "atrasado":
        state = "DADOS ATRASADOS"
        explanation = row["ausencias"]["dados"]
    elif row["situacao"] == "indisponível":
        state = row["qualidade_dados"]
        explanation = row["ausencias"]["dados"]
    elif value is None:
        state = "DADOS INSUFICIENTES"
    else:
        state = "CONFIRMADO" if matched else "NÃO ATINGIDO"
    return {"condicao": name, "estado": state, "valor": value, "criterio": reference,
            "referencia_utc": as_of, "fechamento_utc": candle["fim_exclusivo_utc"] if candle else None,
            "fonte": BITSTAMP_OHLC, "mercado": BITSTAMP, "periodo": period, "explicacao": explanation,
            "evidencia_contraria": explanation if state == "NÃO ATINGIDO" else None}


def btc_checklist(rows, settings, reference, use_resistance=True):
    result = []
    for period, minimum in (("1h", settings.rsi_confirmacao), ("4h", settings.rsi_alerta)):
        row = rows[period]
        candle = row["ultimo_fechado"]
        close = candle["fechamento"] if row["situacao"] == "atualizado" else None
        volume, rsi = row["volume_relativo"], row["rsi14"]
        resistance = settings.resistencia_usd if use_resistance else None
        result.append(check(period, row, reference, "fechamento_acima_da_resistencia", close if use_resistance else None,
                            {"operador": ">", "valor": resistance},
                            close is not None and resistance is not None and close > resistance,
                            "O fechamento precisa superar a resistência." if use_resistance else "Resistência indisponível."))
        result.append(check(period, row, reference, "rsi_para_confirmacao", rsi,
                            {"operador": ">=", "valor": minimum}, rsi is not None and rsi >= minimum,
                            row["ausencias"].get("rsi14", "RSI14 precisa atingir o mínimo de confirmação.")))
        if period == "1h":
            threshold = settings.volume_confirmacao
            result.append(check(period, row, reference, "volume_para_confirmacao", volume,
                                {"operador": ">=", "valor": threshold}, volume is not None and volume >= threshold,
                                row["ausencias"].get("volume_relativo", "Volume relativo precisa atingir o múltiplo mínimo.")))
    return result
