from .flow import candle_delta
from .market import utc_text


def price_volume(closed, pivots, previous_atr, volume_ratio):
    """Hipóteses no último fechado, com referência conhecida na abertura."""
    if not closed or not previous_atr or volume_ratio is None:
        return {"estado": "DADOS INSUFICIENTES", "eventos": []}
    bar = closed[-1]
    spread = bar.high - bar.low
    delta = candle_delta(bar)
    numbers = {"volume_relativo": volume_ratio, "amplitude_atr_anterior": spread / previous_atr,
               "posicao_fechamento": (bar.close - bar.low) / spread if spread else None,
               "delta_normalizado_base": delta["delta_normalizado"] if delta else None}
    known = {p.kind: p for p in pivots if p.confirmed_at is not None and p.confirmed_at <= bar.start}
    margin = previous_atr * 0.1
    events = []

    def event(name, direction, pivot, evidence, counter):
        events.append({"tipo": name, "direcao": direction, "estado": "HIPÓTESE",
                       "ocorrido_em_utc": utc_text(bar.start), "observado_em_utc": utc_text(bar.end),
                       "evidencia_favoravel": evidence, "evidencia_contraria": counter,
                       "pivo_referencia": pivot.report() if pivot else None,
                       "invalidacao_por_fechamento": bar.low if direction == "altista" else bar.high})

    for kind, sign, sweep, climax in (("fundo", 1, "SPRING", "SELLING CLIMAX"),
                                      ("topo", -1, "UPTHRUST", "BUYING CLIMAX")):
        pivot = known.get(kind)
        if not pivot or not spread:
            continue
        extreme = bar.low if sign > 0 else bar.high
        recovery = sign * (bar.close - pivot.price) >= 0
        swept = sign * (extreme - pivot.price) < -margin
        wick = (min(bar.open, bar.close) - bar.low) if sign > 0 else (bar.high - max(bar.open, bar.close))
        rejection = wick >= 0.4 * spread
        if swept and recovery and rejection and volume_ratio >= 1.2:
            event(sweep, "altista" if sign > 0 else "baixista", pivot,
                  ["Extremo superou o pivô anterior e o fechamento retornou.", "Pavio de pelo menos 40% e volume relativo de pelo menos 1,2."],
                  ["A leitura de fase Wyckoff requer confirmação em candles seguintes."])
            if spread >= 1.5 * previous_atr and volume_ratio >= 2:
                event(climax, "altista" if sign > 0 else "baixista", pivot,
                      ["Varredura com rejeição, amplitude de pelo menos 1,5 ATR e volume relativo de pelo menos 2."],
                      ["Continuidade do movimento além do extremo invalida a hipótese de exaustão."])
        normalized = numbers["delta_normalizado_base"]
        near = sign * (extreme - pivot.price) <= margin
        if (normalized is not None and sign * normalized <= -0.2 and near and recovery
                and volume_ratio >= 1.5 and (rejection or abs(bar.close - bar.open) <= 0.35 * previous_atr)):
            event("POSSÍVEL ABSORÇÃO", "altista" if sign > 0 else "baixista", pivot,
                  ["Agressão de pelo menos 20% contra a recuperação em nível conhecido.",
                   "Volume relativo de pelo menos 1,5 e resultado limitado ou rejeição."],
                  ["OHLCV e agressão agregados não observam a execução das ordens passivas."])
    return {"estado": "HIPÓTESE" if events else "SEM PADRÃO", "eventos": events, "observacoes": numbers,
            "cobertura_agressao": "CONFIRMADO" if delta else "DADOS INSUFICIENTES"}
