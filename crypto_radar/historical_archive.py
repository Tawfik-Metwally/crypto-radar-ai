"""Monta o arquivo licenciado a partir de candles normalizados."""

from concurrent.futures import ThreadPoolExecutor
from itertools import groupby
from math import fsum

from .market import MARKETS, MONTH, PERIODS, Candle, aggregate_daily, aggregate_months, floor_period, period_boundary, timestamp, utc_text
from .providers.cdd import CDD_CSV, CDD_LICENSE, CDD_MARKETS, read_cdd
from .series import ARCHIVE, archive_data, save_archive, series_data


def aggregate_hours(candles, period):
    hour = PERIODS["1h"]
    seconds = PERIODS[period]
    for start, bucket in groupby(candles, key=lambda candle: floor_period(candle.start, seconds)):
        bars = list(bucket)
        if [bar.start for bar in bars] == list(range(start, start + seconds, hour)):
            yield Candle(start, start + seconds, bars[0].open, max(bar.high for bar in bars),
                         min(bar.low for bar in bars), bars[-1].close, fsum(bar.volume for bar in bars), True,
                         fsum(bar.volume_quote for bar in bars))


def gap_metrics(candles, period, as_of):
    gaps = total = 0
    recent = []
    for left, right in zip(candles, candles[1:]):
        if left.end == right.start:
            continue
        gaps += 1
        stamp = left.end
        while stamp < right.start:
            total += 1
            recent.append(utc_text(stamp))
            if len(recent) > 12:
                recent.pop(0)
            stamp = period_boundary(stamp, period, 1)
    return {"lacunas": gaps, "candles_ausentes": total, "ultimas_aberturas_ausentes_utc": recent,
            "atraso_fechamento_segundos": period_boundary(as_of, period) - candles[-1].end if candles else None}


def research_archive(as_of, settings):
    inputs = [(market, period, f"{CDD_CSV}{prefix}_{suffix}.csv", symbol, base, quote)
              for market, (prefix, symbol, base, quote) in CDD_MARKETS.items()
              for period, suffix in (("1h", "1h"), ("1d", "d"))]

    def fetch(item):
        market, period, url, symbol, base, quote = item
        try:
            bars, publication = read_cdd(url, PERIODS[period], symbol, base, quote, as_of)
            return market, period, url, bars, publication, None
        except (OSError, ValueError, TypeError, KeyError, AttributeError) as error:
            return market, period, url, [], {}, str(error)

    manifest = {"versao": 1, "referencia_utc": utc_text(as_of), "arquivo": ARCHIVE, "mercados": {},
                "estado": "EXPORTAÇÃO PRIVADA", "janela_volume": settings.janela_volume,
                "metodologia": "Candles fechados da CryptoDataDownload em UTC. Agregações usam intervalos completos.",
                "lacunas": {"BINANCE:PENDLEUSDT": "CSV licenciado indisponível no catálogo verificado.",
                        "5m/15m/30m": "Sem CSV validado no histórico de pesquisa. Consulte o histórico operacional."}}
    datasets = {market: {} for market in CDD_MARKETS}
    with ThreadPoolExecutor(max_workers=4) as pool:
        for market, period, url, bars, publication, error in pool.map(fetch, inputs):
            if period == "1h":
                periods = {period: bars, "2h": aggregate_hours(bars, "2h"), "4h": aggregate_hours(bars, "4h")}
            else:
                periods = {period: bars, "1w": (bar for bar in aggregate_daily(bars, as_of) if bar.closed),
                           MONTH: (bar for bar in aggregate_months(bars, as_of) if bar.closed)}
            entry = manifest["mercados"].setdefault(market, {"fonte": "CryptoDataDownload", "exchange": MARKETS[market][0],
                "atribuicao": "CryptoDataDownload.com", "licenca": CDD_LICENSE, "produto": "spot",
                "agressao_nativa": False, "periodos": {}})
            for name, series in periods.items():
                selected = list(series)[-settings.historico:]
                entry["periodos"][name] = {"origem": url, "fechados": len(selected), "em_formacao": False,
                    "primeiro_fechado_utc": utc_text(selected[0].start) if selected else None,
                    "ultimo_fim_utc": utc_text(selected[-1].end) if selected else None,
                    **gap_metrics(selected, name, as_of),
                    **publication,
                    "motivo": error or ("Sem candles completos." if not selected else None)}
                datasets[market][name] = (selected, error)
    return manifest, datasets


def save_private_archive(directory, research, operational, settings):
    manifest, datasets = research
    status, markets, operational_datasets = operational
    manifest["finalidade"] = "HISTÓRICO DE PESQUISA LICENCIADO"
    manifest["historico_operacional"] = status
    content = archive_data(manifest, datasets, settings)
    content["operacional"] = archive_data({"mercados": markets, "finalidade": status["finalidade"]},
                                          operational_datasets, settings)
    manifest["pesquisa_reconstrucao"], content["pesquisa_complementos"] = research_complements(
        datasets, operational_datasets, markets, manifest["referencia_utc"], settings)
    manifest.update(save_archive(content, directory))
    return manifest


def research_complements(research, operational, markets, reference, settings):
    """Referências a velas autorizadas da mesma chave, preservando a série original CDD."""
    as_of = timestamp(reference)
    coverage, details = {}, {}
    for market, periods in operational.items():
        originals = research.get(market, {})
        candidates = {name: (bars, markets[market]["periodos"][name]["fonte"])
                      for name, (bars, _) in periods.items() if name in ("1h", "2h", "4h", "1d")}
        if "1d" in candidates:
            days, source = candidates["1d"]
            candidates.update({"1w": ([bar for bar in aggregate_daily(days, as_of) if bar.closed], source),
                               MONTH: ([bar for bar in aggregate_months(days, as_of) if bar.closed], source)})
        for period, (available, source) in candidates.items():
            old = originals.get(period, ([], None))[0]
            originals_by_time = {bar.start: bar for bar in old}
            missing = [bar for bar in available if (not old or bar.start >= old[0].start) and bar.start not in originals_by_time]
            combined = sorted([*old, *missing], key=lambda bar: bar.start)
            coverage.setdefault(market, {})[period] = {"candles_base_cdd": len(old), "candles_complementares": len(missing),
                "fechados_reconstruiveis": len(combined), "antes": gap_metrics(old, period, as_of),
                "depois": gap_metrics(combined, period, as_of), "fonte_complementar": source}
            if missing:
                entry = {"fonte": source, "aberturas_utc": [utc_text(bar.start) for bar in missing]}
                if period in ("1w", MONTH):
                    entry.update(origem="AGREGADO DE DIÁRIOS AUTORIZADOS", candles=series_data(missing, market, period, settings)["candles"])
                else:
                    entry["origem"] = f"operacional.mercados.{market}.periodos.{period}.candles"
                details.setdefault(market, {})[period] = entry
    return coverage, details
