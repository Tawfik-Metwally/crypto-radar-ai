import gzip
import hashlib
import json
import os
import tempfile
from statistics import fmean

from .analysis import rsi_wilder
from .divergence import find_divergences
from .flow import candle_delta
from .indicators import atr_wilder, ema, macd
from .market import BITSTAMP, MONTH, utc_text
from .structure import price_pivots, swing_structure


ARCHIVE = "market_data.json.gz"
MANIFEST = "market_data_manifest.json"
RSI_AVERAGE = 14
MOVING_AVERAGES = (20, 50, 200)


def sma(values, period):
    result = [None] * min(period - 1, len(values))
    for end in range(period, len(values) + 1):
        window = values[end-period:end]
        result.append(fmean(window) if None not in window else None)
    return result


def indicator_series(candles, volume_period, *, averages=False):
    closes = [candle.close for candle in candles]
    line, signal, histogram = macd(closes)
    volume = [bar.volume for bar in candles]
    baseline = sma(volume, volume_period)
    ratios = [observed / previous if previous else None for observed, previous in zip(volume, [None, *baseline])]
    result = {"rsi14": rsi_wilder(closes), "macd_linha": line, "macd_sinal": signal,
              "macd_histograma": histogram, "atr14": atr_wilder(candles), "volume_relativo": ratios}
    if averages:
        result["rsi14_sma14"] = sma(result["rsi14"], RSI_AVERAGE)
        for period in MOVING_AVERAGES:
            result[f"sma{period}"] = sma(closes, period)
            result[f"ema{period}"] = ema(closes, period)
    return result


def months_context(closed, market, settings):
    pivots = list(price_pivots(closed, settings.lados_pivo))
    indicators = indicator_series(closed, settings.janela_volume)
    patterns = []
    for index, candle in enumerate(closed[1:], 1):
        direction = (candle.close > candle.open) - (candle.close < candle.open)
        length = 0
        for previous in reversed(closed[:index]):
            if direction * (previous.open - previous.close) <= 0:
                break
            edge_open = direction * (candle.open - previous.close)
            edge_close = direction * (candle.close - previous.open)
            if edge_open > 0 or edge_close < 0 or edge_open == edge_close == 0:
                break
            length += 1
        if length:
            patterns.append({"tipo": "ENGOLFO" if length == 1 else "DEVOLUÇÃO DE MÚLTIPLOS CANDLES",
                             "direcao": "altista" if direction > 0 else "baixista", "corpos_engolidos": length,
                             "inicio_utc": utc_text(candle.start), "confirmado_em_utc": utc_text(candle.end)})
    wide_wings = 2 * settings.lados_pivo + 1
    external = list(price_pivots(closed, wide_wings))
    return {"estado": "CALCULADO" if len(closed) >= 2 else "DADOS INSUFICIENTES",
            "historico_consecutivo": len(closed), "primeiro_mes_utc": utc_text(closed[0].start) if closed else None,
            "interna": swing_structure(closed, pivots, indicators["atr14"], market, MONTH, detailed=True),
            "externa": swing_structure(closed, external, indicators["atr14"], market, MONTH, detailed=True),
            "lados_pivo_interno": settings.lados_pivo, "lados_pivo_externo": wide_wings,
            "padroes": patterns,
            "retornos": [{"fim_exclusivo_utc": utc_text(bar.end), "pct": 100 * (bar.close / prev.close - 1)}
                         for prev, bar in zip(closed, closed[1:])],
            "divergencias_longo_prazo": {
                name: find_divergences(closed, external, indicators[key], market, MONTH, name, len(closed),
                                       wide_wings, full=True)
                for name, key in (("rsi14", "rsi14"), ("macd", "macd_linha"))}}


def split_contiguous(candles):
    # Um gap inicia outro aquecimento. O candle vivo pode estender apenas o último segmento contíguo.
    segment = []
    for bar in candles:
        if segment and segment[-1].end != bar.start:
            yield segment
            segment = []
        segment.append(bar)
    if segment:
        yield segment


def series_data(candles, market, period, settings):
    rows, pivots, events, wicks = [], [], [], []
    for segment in split_contiguous(candles):
        indicators = indicator_series(segment, settings.janela_volume, averages=True)
        cumulative = anchor = None
        for i, bar in enumerate(segment):
            delta = candle_delta(bar)
            if delta is None:
                cumulative = anchor = None
            elif cumulative is None:
                cumulative, anchor = delta["delta_base"], utc_text(bar.start)
            else:
                cumulative += delta["delta_base"]
            rows.append({"inicio_utc": utc_text(bar.start), "fim_exclusivo_utc": utc_text(bar.end),
                         "fechado": bar.closed, "abertura": bar.open, "maxima": bar.high, "minima": bar.low,
                         "fechamento": bar.close, "volume_base": bar.volume, "volume_cotacao": bar.volume_quote,
                         "volume_compra_agressora_base": bar.taker_buy_base,
                         "volume_compra_agressora_cotacao": bar.taker_buy_quote, "fluxo": delta,
                         "cvd_base": cumulative, "ancora_cvd_utc": anchor,
                         **{name: values[i] for name, values in indicators.items()}})
        closed = [bar for bar in segment if bar.closed]
        known = list(price_pivots(closed, settings.lados_pivo))
        structure = swing_structure(closed, known, indicators["atr14"][:len(closed)], market, period, detailed=True)
        pivots.extend(pivot.report() for pivot in known)
        events.extend(structure["eventos"])
        wicks.extend(structure["rompimentos_por_pavio"])
    return {"candles": rows, "pivos": pivots, "eventos": events, "rompimentos_por_pavio": wicks}


def series_manifest(report, datasets, include_archive):
    markets = {}
    for market, rows in datasets.items():
        instrument = report["mercados"][market]
        periods = {}
        for period, (candles, error) in rows.items():
            closed = [bar for bar in candles if bar.closed]
            summary = instrument["periodos"][period]
            periods[period] = {"qualidade": summary["qualidade_dados"], "fechados": len(closed),
                               "esperado_abertura_utc": summary["inicio_fechado_esperado_utc"],
                               "primeiro_fechado_utc": utc_text(closed[0].start) if closed else None,
                               "ultimo_fim_utc": utc_text(closed[-1].end) if closed else None,
                               "em_formacao": any(not bar.closed for bar in candles),
                               "lacunas": sum(previous.end != current.start for previous, current in zip(closed, closed[1:])),
                               "motivo": error or summary["ausencias"].get("dados")}
        markets[market] = {"fonte": instrument["fonte_ohlcv"], "produto": instrument["produto"],
                           "agressao_nativa": market != BITSTAMP, "periodos": periods}
    return {"versao": 1, "referencia_utc": report["referencia_utc"], "mercados": markets,
            "arquivo": ARCHIVE if include_archive else None,
            "estado": "EXPORTAÇÃO LOCAL" if include_archive else "SOMENTE METADADOS",
            "motivo": None if include_archive else "Séries completas exigem acesso direto ou permissão de redistribuição.",
            "metodologia": {"rsi14_sma14": "SMA(14) dos valores válidos de RSI14",
                            "medias": "SMA e EMA de fechamento de 20, 50 e 200 períodos",
                            "volume_relativo": "Volume observado dividido pela média dos N candles anteriores",
                            "janela_volume": report["configuracao"]["janela_volume"],
                            "cvd_base": "Soma em unidades do ativo, reiniciada após lacuna ou ausência de delta",
                            "situacao": "fechado=false marca observação preliminar, com volume ainda acumulando"}}


def archive_data(manifest, datasets, settings):
    markets = {market: {**manifest["mercados"][market],
                       "periodos": {period: {**manifest["mercados"][market]["periodos"][period],
                                             **series_data(candles, market, period, settings)}
                                    for period, (candles, _) in rows.items()}}
               for market, rows in datasets.items()}
    return {**manifest, "mercados": markets}


def save_archive(data, directory):
    directory.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8")
    packed = gzip.compress(raw, compresslevel=6, mtime=0)
    with tempfile.NamedTemporaryFile(dir=directory, prefix=f".{ARCHIVE}.", delete=False) as tmp:
        path = tmp.name
    try:
        with open(path, "wb") as output:
            output.write(packed)
        os.replace(path, directory / ARCHIVE)
    finally:
        if os.path.exists(path):
            os.unlink(path)
    return {"bytes_json": len(raw), "bytes_gzip": len(packed), "sha256_gzip": hashlib.sha256(packed).hexdigest()}
