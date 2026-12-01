"""Compara o arquivo licenciado ao operacional sem exportar a série de origem."""

import gzip
import json
from math import isclose, ulp
from statistics import median

from .market import Candle, timestamp, utc_text
from .series import ARCHIVE, indicator_series, split_contiguous


KEYS = ("rsi14", "macd_linha", "macd_sinal", "macd_histograma", "atr14", "volume_relativo")
PRICE_FIELDS = ("open", "high", "low", "close", "volume")


class ObservedSpot:
    def __init__(self, source):
        self.source = source
        self.observed = {}
        self.ticks = {}

    def price_ticks(self):
        ticks = getattr(self.source, 'price_ticks', None)
        self.ticks = ticks() if ticks else {}
        return self.ticks

    def candles(self, market, period, history, as_of, include_open=True):
        rows = self.source.candles(market, period, history, as_of, include_open)
        self.observed[market, period] = rows
        return rows


def same(left, right):
    return left == right or (left is not None and right is not None and isclose(left, right, rel_tol=1e-9, abs_tol=1e-9))


def matched_values(native, candidate, field):
    index = {(bar.start, bar.end): bar for bar in native if bar.closed}
    pairs = [(getattr(index[bar.start, bar.end], field), getattr(bar, field)) for bar in candidate
             if bar.closed and (bar.start, bar.end) in index]
    return [(left, right) for left, right in pairs if left is not None and right is not None]


def magnitude(pairs, *, tick=None, discrete=False):
    """Mede discrepâncias sem confundir arredondamento, magnitude e equivalência da métrica."""
    tiers = dict(arredondamento=0, ate_um_tick=0, ate_1_bps=0, de_1_a_100_bps=0, acima_de_100_bps=0)
    relative, absolute = [], []
    for native, candidate in pairs:
        if native == candidate:
            continue
        error = abs(native - candidate)
        # Meio tick identifica a mesma unidade negociável. ULP trata só a representação binária.
        noise = 0 if discrete else max(8 * ulp(float(native)), 8 * ulp(float(candidate)), (tick or 0) / 2)
        bps = 10000 * error / max(abs(native), abs(candidate))
        if error <= noise:
            tiers["arredondamento"] += 1
        elif tick and error <= tick + noise:
            tiers["ate_um_tick"] += 1
        elif bps <= 1:
            tiers["ate_1_bps"] += 1
        elif bps <= 100:
            tiers["de_1_a_100_bps"] += 1
        else:
            tiers["acima_de_100_bps"] += 1
        absolute.append(error)
        relative.append(bps)
    return {"comparadas": len(pairs), "divergencias": sum(not same(a, b) for a, b in pairs),
            "magnitude": tiers, "delta_maximo_absoluto": max(absolute, default=None),
            "mediana_bps_das_diferencas": median(relative) if relative else None,
            "maximo_bps": max(relative, default=None), "coinalyze_menor": sum(b < a and not same(a, b) for a, b in pairs),
            "coinalyze_maior": sum(b > a and not same(a, b) for a, b in pairs)}


def compare(local, exported, settings):
    exported_closed = [row for row in exported if row["fechado"]]
    file_rows = [Candle(timestamp(row["inicio_utc"]), timestamp(row["fim_exclusivo_utc"]),
                        row["abertura"], row["maxima"], row["minima"], row["fechamento"], row["volume_base"], True)
                 for row in exported_closed]
    intact = {}
    if file_rows:
        tail = list(split_contiguous(file_rows))[-1]
        rebuilt = indicator_series(tail, settings.janela_volume)
        intact = {key: same(rebuilt[key][-1], exported_closed[-1][key]) for key in KEYS}
    return {**compare_candles(local, file_rows, settings), "indicadores_no_arquivo_conferem": intact}


def compare_candles(local, file_rows, settings, tick=None):
    closed = {bar.start: bar for bar in local if bar.closed}
    intersect = [bar for bar in file_rows if bar.start in closed and bar.end == closed[bar.start].end]
    counts = {field: sum(not same(getattr(bar, field), getattr(closed[bar.start], field)) for bar in intersect)
              for field in PRICE_FIELDS}
    audits = {name: magnitude([(getattr(closed[bar.start], name), getattr(bar, name)) for bar in intersect],
                              tick=tick if name != "volume" else None) for name in PRICE_FIELDS}
    spine = list(split_contiguous(intersect))
    recent = spine[-1] if spine else []
    common = next((segment for segment in reversed(spine) if len(segment) >= settings.minimo_rsi), recent)
    indicated = {}
    volume_impact = "NÃO AVALIADO"
    if len(common) >= settings.minimo_rsi:
        historical = indicator_series(common, settings.janela_volume)
        operational = indicator_series([closed[bar.start] for bar in common], settings.janela_volume)
        indicated = {key: {"coincide": same(historical[key][-1], operational[key][-1]),
                           "delta_absoluto": abs(historical[key][-1] - operational[key][-1])
                           if historical[key][-1] is not None and operational[key][-1] is not None else None}
                     for key in KEYS}
        old, live = historical["volume_relativo"][-1], operational["volume_relativo"][-1]
        if old is not None and live is not None:
            changed = (old >= settings.volume_confirmacao) != (live >= settings.volume_confirmacao)
            volume_impact = "ALTERA FILTRO DE CONFIRMAÇÃO" if changed else "SEM MUDANÇA NO FILTRO AVALIADO"
    return {"sobreposicao_ohlcv": len(intersect), "divergencias": counts,
            "magnitude_por_campo": audits, "tick_preco_nativo": tick,
            "impacto_volume": volume_impact,
            "aquecimento_comum": len(common), "candles_contiguos_mais_recentes": len(recent),
            "fim_paridade_utc": utc_text(common[-1].end) if common else None,
            "estado_indicadores": "COMPARADO" if indicated else "JANELA COMUM INSUFICIENTE", "indicadores": indicated,
            "ultimo_historico_utc": utc_text(file_rows[-1].end) if file_rows else None,
            "ultimo_operacional_utc": utc_text(max(bar.end for bar in closed.values())) if closed else None}


def check_archive(directory, spot, settings):
    with gzip.open(directory / ARCHIVE, "rt", encoding="utf-8") as stream:
        archive = json.load(stream)
    checks = {market: {period: compare(spot.observed.get((market, period), ()), data["candles"], settings)
                       for period, data in row["periodos"].items()} for market, row in archive["mercados"].items()}
    return {"metodologia": "Compara OHLCV no timestamp e recalcula indicadores com o mesmo intervalo contíguo e o mesmo motor.",
            "mercados": checks}
