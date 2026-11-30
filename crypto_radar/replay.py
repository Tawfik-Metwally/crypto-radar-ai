from bisect import bisect_right
from collections import Counter
from datetime import datetime
from statistics import mean

from .analysis import Settings
from .market import BITSTAMP, PERIODS, Candle, normalize, utc_text
from .report import CONFIRMATION_PERIOD, RADAR_PERIOD, evaluate_btc, summarize


HOUR = PERIODS[RADAR_PERIOD]
HORIZONS = (1, 4, 12, 24)
DIRECTIONS = {"ALERTA ALTISTA INICIAL": 1, "SETUP ALTISTA CONFIRMADO": 1, "ALERTA BAIXISTA": -1}


def timestamp(text):
    parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    if parsed.utcoffset() is None or parsed.utcoffset().total_seconds() != 0 or parsed.microsecond:
        raise ValueError("A série precisa usar timestamps UTC de segundos inteiros.")
    return int(parsed.timestamp())


def read_series(export, period, as_of):
    rows = export["mercados"][BITSTAMP]["periodos"][period]["ohlcv"]
    data = [Candle(timestamp(row["inicio_utc"]), timestamp(row["fim_exclusivo_utc"]),
                   row["abertura"], row["maxima"], row["minima"], row["fechamento"], row["volume_base"], True)
            for row in rows if row["situacao"] == "fechado" and timestamp(row["fim_exclusivo_utc"]) <= as_of]
    return normalize(data, PERIODS[period], as_of)


def outcome(entry, future, direction, hours):
    bars = future[:hours]
    if len(bars) != hours or any(bar.start != entry.end + i * HOUR for i, bar in enumerate(bars)):
        return None
    raw = 100 * (bars[-1].close / entry.close - 1)
    high = 100 * (max(bar.high for bar in bars) / entry.close - 1)
    low = 100 * (min(bar.low for bar in bars) / entry.close - 1)
    favorable, adverse = (high, -low) if direction == 1 else (-low, high)
    return {"retorno_direcional_pct": direction * raw, "retorno_btc_pct": raw,
            "mfe_pct": max(0.0, favorable), "mae_pct": max(0.0, adverse),
            "fechamento_observado_utc": utc_text(bars[-1].end)}


def replay(export, start, end, config=None):
    source_cutoff = timestamp(export["referencia_utc"])
    if start >= end or start % HOUR or end % HOUR or end > source_cutoff:
        raise ValueError("Informe uma janela de fechamentos de 1h em UTC contida na exportação.")
    settings = Settings(**(export["configuracao"] if config is None else config))
    hourly = read_series(export, RADAR_PERIOD, source_cutoff)
    four_hourly = read_series(export, CONFIRMATION_PERIOD, source_cutoff)
    four_ends = [bar.end for bar in four_hourly]
    previous = None
    last_end = None
    coverage = 0
    records = []
    states = Counter()
    for index, entry in enumerate(hourly):
        if entry.end > end:
            break
        if entry.end < start - HOUR:
            continue
        k = bisect_right(four_ends, entry.end)
        inputs = {RADAR_PERIOD: hourly[max(0, index + 1 - settings.historico):index + 1],
                  CONFIRMATION_PERIOD: four_hourly[max(0, k - settings.historico):k]}
        rows = {period: summarize(candles, BITSTAMP, period, entry.end, settings, None)[0]
                for period, candles in inputs.items()}
        reference = utc_text(entry.end)
        state, reason, _, _ = evaluate_btc(rows, settings, reference)
        if entry.end >= start:
            coverage += 1
            states[state] += 1
            if state in DIRECTIONS and last_end == entry.start and previous != state:
                future = hourly[index + 1:index + 1 + max(HORIZONS)]
                records.append({"estado": state, "confirmado_em_utc": reference, "fechamento_usd": entry.close,
                                "motivo": reason, "fechamento_4h_utilizado_utc": utc_text(four_ends[k-1]) if k else None,
                                "horizontes": {f"{h}h": outcome(entry, future, DIRECTIONS[state], h) for h in HORIZONS}})
        previous, last_end = state, entry.end

    metrics = {}
    for state in DIRECTIONS:
        observations = [r for r in records if r["estado"] == state]
        metrics[state] = {"transicoes": len(observations), "horizontes": {}}
        for hours in HORIZONS:
            name = f"{hours}h"
            returns = [r["horizontes"][name] for r in observations if r["horizontes"][name] is not None]
            metrics[state]["horizontes"][name] = {"amostra": len(returns), "sem_cobertura": len(observations) - len(returns),
                "media_retorno_direcional_pct": mean(r["retorno_direcional_pct"] for r in returns) if returns else None,
                "media_retorno_btc_pct": mean(r["retorno_btc_pct"] for r in returns) if returns else None,
                "media_mfe_pct": mean(r["mfe_pct"] for r in returns) if returns else None,
                "media_mae_pct": mean(r["mae_pct"] for r in returns) if returns else None}
    return {"mercado": BITSTAMP, "estado": "CONFIRMADO" if coverage == (end - start) // HOUR + 1 else "DADOS INSUFICIENTES",
            "inicio_utc": utc_text(start), "fim_utc": utc_text(end), "fechamentos_observados": coverage,
            "fechamentos_esperados": (end - start) // HOUR + 1, "frequencia_estados": dict(states),
            "referencia_exportacao_utc": utc_text(source_cutoff), "versao_algoritmo": export.get("versao_algoritmo"),
            "amostra": "Replay descritivo de transições observadas. Os retornos usam o fechamento do sinal.",
            "metricas": metrics, "sinais": records}
