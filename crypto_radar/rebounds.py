"""Estudo observacional de repiques com amostras temporais separadas."""

import json
import sqlite3
from contextlib import closing
from dataclasses import astuple
from statistics import median, quantiles

from .analysis import rsi_wilder
from .indicators import atr_wilder, ema
from .market import BENCHMARK, BITSTAMP, DAY, MARKETS, Candle, MarketError, floor_period, timestamp, utc_text


HORIZONS = (3, 5, 7, 14, 21, 30)
THRESHOLDS = (10, 20, 30)
MONITORED = {"BTC": BENCHMARK, "ETH": "BINANCE:ETHUSDT", "PENDLE": "BINANCE:PENDLEUSDT", "FET": "BINANCE:FETUSDT"}
FET_START = timestamp("2024-08-01T00:00:00Z")


def update_daily_cache(path, client, as_of, count):
    path.parent.mkdir(parents=True, exist_ok=True)
    datasets, quality = {}, {}
    with closing(sqlite3.connect(path, timeout=10)) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS diarios (mercado TEXT, inicio INTEGER, observado INTEGER, dado TEXT, "
                   "PRIMARY KEY (mercado,inicio))")
        db.execute("CREATE TABLE IF NOT EXISTS revisoes (mercado TEXT, inicio INTEGER, observado INTEGER, dado TEXT, "
                   "PRIMARY KEY (mercado,inicio,observado))")
        for market in MARKETS:
            try:
                data = client.candles(market, "1d", count, as_of, include_open=False)
                error = None
            except MarketError as failure:
                data, error = [], str(failure)
            changed = 0
            for item in data:
                if not item.closed or item.end > as_of:
                    continue
                body = json.dumps(astuple(item), allow_nan=False, separators=(",", ":"))
                old = db.execute("SELECT dado FROM diarios WHERE mercado=? AND inicio=?", (market, item.start)).fetchone()
                if old is None:
                    db.execute("INSERT INTO diarios VALUES (?,?,?,?)", (market, item.start, as_of, body))
                elif old[0] != body:
                    changed += 1
                    db.execute("INSERT OR IGNORE INTO revisoes VALUES (?,?,?,?)", (market, item.start, as_of, body))
            rows = db.execute("SELECT dado FROM diarios WHERE mercado=? AND inicio+?<=? ORDER BY inicio", (market, DAY, as_of)).fetchall()
            series = [Candle(*json.loads(body)) for (body,) in rows]
            if market == MONITORED["FET"]:
                series = [bar for bar in series if bar.start >= FET_START]
            dataset = {bar.start: bar for bar in series}
            datasets[market] = dataset
            gaps = sum(b.start - a.start != DAY for a, b in zip(series, series[1:]))
            quality[market] = {"coleta": len(data), "arquivo": len(dataset), "lacunas_detectadas": gaps,
                               "revisoes_detectadas": changed, "erro_consulta": error,
                               "primeira_utc": utc_text(series[0].start) if series else None,
                               "ultima_utc": utc_text(series[-1].end) if series else None}
    return datasets, quality


def signal_dates(reference):
    """Um evento por janela máxima. Tenha somente dados conhecidos na data do sinal."""
    bars = list(reference.values())
    closes = [bar.close for bar in bars]
    averages, rsi = ema(closes, 50), rsi_wilder(closes)
    next_start = 0
    signals = []
    for index in range(120, len(bars)):
        day = bars[index]
        if day.end < next_start or day.end - bars[index - 120].end != 120 * DAY:
            continue
        over_recent_high = day.close > max(bar.high for bar in bars[index-5:index])
        prior_bear = closes[index-1] < averages[index-1] and closes[index-1] / max(closes[index-120:index]) <= 0.80
        oversold = min(rsi[index-20:index]) < 35
        if over_recent_high and prior_bear and oversold:
            signals.append(day.end)
            next_start = day.end + max(HORIZONS) * DAY
    return signals


def event_result(entry_at, index, days, settings):
    before = [index.get(entry_at - offset * DAY) for offset in range(30, 0, -1)]
    future = [index.get(entry_at + offset * DAY) for offset in range(days)]
    if any(item is None for item in before + future):
        return None
    price = future[0].open
    stop = min(bar.low for bar in before[-10:]) - 0.5 * atr_wilder(before)[-1]
    valid_stop = 0 < stop < price
    fee, slip = settings.swing_taxa_lado_pct / 100, settings.swing_slippage_lado_pct / 100
    bought, sell_factor = price * (1 + fee) * (1 + slip), (1 - fee) * (1 - slip)
    def paid(exit_price):
        return 100 * (exit_price * sell_factor / bought - 1)

    def percent(exit_price):
        return 100 * (exit_price / price - 1)

    high, drawdown = price, 0.0
    for item in future:
        high = max(high, item.close)
        drawdown = min(drawdown, 100 * (item.close / high - 1))
    targets = {}
    for threshold in THRESHOLDS:
        target = price * (1 + threshold / 100)
        reached = next((i + 1 for i, bar in enumerate(future) if bar.high >= target), None)
        first_hit = None
        result_with_stop = None
        if valid_stop:
            first_hit, result_with_stop = "FIM DA JANELA", paid(future[-1].close)
            for bar in future:
                if bar.low <= stop:
                    first_hit, result_with_stop = "STOP", paid(min(bar.open, stop))
                    break
                if bar.high >= target:
                    first_hit, result_with_stop = "ALVO", paid(target)
                    break
        targets[str(threshold)] = {"dias_ate_toque": reached, "evento_primeiro": first_hit,
                                  "retorno_liquido_pct": result_with_stop,
                                  "fechou_acima": future[-1].close >= target}
    return {"entrada_na_abertura": price, "retorno_pct": percent(future[-1].close),
            "retorno_liquido_compra_manter_pct": paid(future[-1].close),
            "mfe_pct": max(0, percent(max(bar.high for bar in future))),
            "mae_pct": min(0, percent(min(bar.low for bar in future))), "drawdown_fechamentos_pct": drawdown,
            "stop": stop if valid_stop else None, "alvos": targets}


def distribution(values):
    if len(values) < 5:
        return {"amostra": len(values), "estado": "AMOSTRA INSUFICIENTE", "mediana": None, "p25": None, "p75": None}
    lo, _, hi = quantiles(values, n=4, method="inclusive")
    return {"amostra": len(values), "estado": "DESCRITIVO", "mediana": median(values), "p25": lo, "p75": hi}


def cohort(episodes, days):
    sample = [row["horizontes"][f"{days}d"] for row in episodes
              if all(state is not None for state in row["horizontes"][f"{days}d"].values())]
    result = {"amostra_comum": len(sample), "ativos": {}}
    for asset in MONITORED:
        stats = {"retorno_pct": distribution([case[asset]["retorno_pct"] for case in sample]),
                 "mae_pct": distribution([case[asset]["mae_pct"] for case in sample]),
                 "superou_btc": sum(case[asset]["retorno_pct"] > case["BTC"]["retorno_pct"] for case in sample)}
        stats["condicional_btc"] = {}
        for goal in THRESHOLDS:
            group = [case for case in sample if case["BTC"]["alvos"][str(goal)]["dias_ate_toque"] is not None]
            stats["condicional_btc"][str(goal)] = {"retorno_pct": distribution([case[asset]["retorno_pct"] for case in group]),
                                                  "mae_pct": distribution([case[asset]["mae_pct"] for case in group]),
                                                  "superou_btc": sum(case[asset]["retorno_pct"] > case["BTC"]["retorno_pct"] for case in group)}
        result["ativos"][asset] = stats
    return result


def walk_forward(episodes, start, end):
    """Janelas deslizantes com regra congelada e purga nas fronteiras."""
    folds = []
    cursor = floor_period(start, DAY) + 180 * DAY
    observed = [(timestamp(item["sinal_utc"]), item) for item in episodes]
    while cursor + 90 * DAY <= end:
        test_end = cursor + 90 * DAY
        train = [e for ts, e in observed if cursor - 180 * DAY <= ts and ts + 30 * DAY <= cursor]
        test = [e for ts, e in observed if cursor <= ts and ts + 30 * DAY <= test_end]
        stats = cohort(test, 30)
        folds.append({"inicio_treino_utc": utc_text(cursor - 180 * DAY), "inicio_teste_utc": utc_text(cursor),
                      "fim_teste_utc": utc_text(test_end), "treino": len(train), "teste": len(test),
                      "horizonte_teste_dias": 30, "amostra_comum": stats["amostra_comum"],
                      "retorno_btc_teste": stats["ativos"]["BTC"]["retorno_pct"]})
        cursor = test_end
    return {"estado": "DESCRITIVO" if folds else "DADOS INSUFICIENTES", "janelas": folds,
            "metodologia": "180 dias de referência e 90 de teste. Regra fixa e purga de 30 dias nas fronteiras."}


def study(datasets, coverage, as_of, split, settings):
    episodes = []
    for stamp in signal_dates(datasets[BITSTAMP]):
        partition = "pesquisa" if stamp < split else "teste_temporal"
        if partition == "pesquisa" and stamp + max(HORIZONS) * DAY > split:
            continue
        horizons = {f"{days}d": {asset: event_result(stamp, datasets[market], days, settings)
                                 for asset, market in MONITORED.items()} for days in HORIZONS}
        episodes.append({"sinal_utc": utc_text(stamp), "particao": partition, "horizontes": horizons})
    return {"versao_metodologia": "1.0", "referencia_utc": utc_text(as_of), "corte_temporal_utc": utc_text(split),
            "metodologia": "Drawdown anterior >=20% e abaixo da EMA50, RSI14 <35 nos 20 dias anteriores e fechamento acima da máxima dos 5 dias anteriores.",
            "benchmark": "Compra e manutenção de BTC/USDT Binance Spot no mesmo episódio e horizonte.",
            "cobertura": coverage, "amostras": len(episodes), "episodios": episodes,
            "walk_forward": walk_forward(episodes, min(datasets[BITSTAMP], default=as_of), as_of),
            "estatisticas": {part: {f"{days}d": cohort([item for item in episodes if item["particao"] == part], days)
                                    for days in HORIZONS} for part in ("pesquisa", "teste_temporal")},
            "limitacoes": ["Estudo de eventos isolado. O setup completo do radar ainda precisa de walk-forward.",
                           "Abertura subsequente com custo e slippage configuráveis. Se alvo e stop tocam no mesmo dia, stop primeiro.",
                           "FET/USDT desde agosto de 2024. Séries AGIX e OCEAN não são combinadas.",
                           "Histórico retido pelo primeiro valor observado. Versões e datas de publicação originais não são conhecidas."]}
