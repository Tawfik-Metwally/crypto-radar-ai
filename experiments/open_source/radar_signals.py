"""Estudo diário dos eventos do motor. Roda localmente, fora da coleta privada."""

import argparse
import json
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from math import fsum
from pathlib import Path
from statistics import fmean, median
from time import time

from crypto_radar.analysis import Settings
from crypto_radar.divergence import find_divergences
from crypto_radar.flow import candle_delta, cumulative_series
from crypto_radar.market import BITSTAMP, DAY, MarketData, MarketError, floor_period, timestamp, utc_text
from crypto_radar.paper import exit_fill
from crypto_radar.rebounds import FET_START, MONITORED, signal_dates
from crypto_radar.series import indicator_series, split_contiguous
from crypto_radar.storage import write_json
from crypto_radar.structure import price_pivots, swing_structure


LOOKAHEAD = 30
TARGETS = (5, 10, 15, 20)
MARKETS = {**MONITORED, "BTC": BITSTAMP}


def events(bars, market, config, rebound_dates):
    indicators = indicator_series(bars, config.janela_volume)
    atr = indicators["atr14"]
    pivots = list(price_pivots(bars, config.lados_pivo))
    by_end = {bar.end: index for index, bar in enumerate(bars)}
    signals = defaultdict(set)
    pairs = []
    structures = swing_structure(bars, pivots, atr, market, "1d", detailed=True)["eventos"]
    for event in structures:
        end = timestamp(event["confirmado_em_utc"])
        side = event["direcao"]
        signals[end].add(f"{event['tipo']}_{side}")
        follow = event["acompanhamento"]
        if follow.get("tipo") in ("RETESTE", "FALSA RUPTURA"):
            signals[timestamp(follow["resolvido_em_utc"])].add(f"{follow['tipo']}_{side}")
        if side == "altista":
            signals[end].add("rompimento_antecipado")
            i = by_end[end]
            if ((indicators["volume_relativo"][i] or 0) >= config.volume_confirmacao
                    and (indicators["rsi14"][i] or 0) >= config.rsi_confirmacao
                    and (indicators["macd_histograma"][i] or 0) > 0):
                signals[end].add("rompimento_volume_rsi_macd")
                if bars[i].taker_buy_base is not None and 2 * bars[i].taker_buy_base > bars[i].volume:
                    signals[end].add("rompimento_volume_rsi_macd_delta_positivo")
        if side == "altista" and follow.get("tipo") == "RETESTE":
            resolved = timestamp(follow["resolvido_em_utc"])
            signals[resolved].add("rompimento_conservador_reteste")
            pairs.append((end, resolved))

    divergence_inputs = [(bars, pivots, indicators[key], label) for label, key in
                         (("RSI", "rsi14"), ("MACD", "macd_linha"), ("VOLUME", "volume_relativo"))]
    for contiguous in split_contiguous([bar for bar in bars if candle_delta(bar) is not None]):
        cvd_bars, cvd = cumulative_series(contiguous)
        divergence_inputs.append((cvd_bars, list(price_pivots(cvd_bars, config.lados_pivo)), cvd, "CVD"))
    for source, points, values, label in divergence_inputs:
        result = find_divergences(source, points, values, market, "1d", label, len(source), config.lados_pivo, full=True)
        for event in result["eventos"]:
            at = event["pivos"][-1]["confirmado_em_utc"]
            if at:
                signals[timestamp(at)].add(f"divergencia_{label}_{event['tipo']}")
    for day in rebound_dates:
        if day in by_end:
            signals[day].add("repique_condicao_BTC")
    return atr, signals, pairs


def timed_thresholds(path, entry):
    return {str(goal): next((i + 1 for i, bar in enumerate(path) if bar.high >= entry * (1 + goal / 100)), None)
            for goal in TARGETS}


def outcome(path, atr, config, long=True):
    price = path[0].open
    thresholds = timed_thresholds(path, price)
    if not long:
        return {"dias_alvos": thresholds, "retorno_spot_30d_pct": 100 * (path[-1].close / price - 1)}
    slippage, fee = config.swing_slippage_lado_pct / 100, config.swing_taxa_lado_pct / 100
    entry = price * (1 + slippage)
    risk = atr * config.swing_atr_stop
    if not 0 < risk < entry:
        return None
    stop, target = entry - risk, entry + config.swing_rr_minimo * risk
    exit_price, last = path[-1].close * (1 - slippage), path[-1]
    equity_path = []
    for bar in path:
        hit = exit_fill({"stop_usd": stop, "alvo_inicial_usd": target}, bar)
        if hit is not None:
            last = bar
            exit_price = hit["preco_usd"] * (1 - slippage if hit["motivo"] == "STOP" else 1)
            equity_path.append(exit_price)
            break
        equity_path.append(bar.close)
    friction = (1 - fee) / (1 + fee)
    equity_path[-1] = exit_price
    held = path[:len(equity_path)]
    # Exclui a máxima e mínima do candle da saída, pois sua ordem intrabar é desconhecida.
    seen = held[:-1]
    heat = [price, exit_price, *(bar.low for bar in seen)]
    favorable = [price, exit_price, *(bar.high for bar in seen)]
    return {"dias_alvos": timed_thresholds(path, entry), "fim_utc": last.end,
            "retorno_pct": 100 * (exit_price / entry * friction - 1),
            "mfe_pct": 100 * max(0, max(favorable) / entry - 1), "mae_pct": 100 * max(0, 1 - min(heat) / entry),
            "risco_retorno": (target - entry) / risk, "risco_pct": 100 * risk / entry,
            "equity_path": [mark / entry * friction for mark in equity_path]}


def simulate(rows):
    selected = []
    equity = peak = 1.0
    drawdown = 0.0
    for start, trade in rows:
        if "retorno_pct" not in trade or (selected and selected[-1]["fim_utc"] > start):
            continue
        for mark in trade["equity_path"]:
            peak = max(peak, equity * mark)
            drawdown = max(drawdown, 100 * (1 - equity * mark / peak))
        equity *= 1 + trade["retorno_pct"] / 100
        selected.append(trade)
    returns = [item["retorno_pct"] for item in selected]
    gross_loss = -fsum(min(0, r) for r in returns)
    return {"operacoes": len(returns), "sobrepostas_omitidas": sum("retorno_pct" in x for _, x in rows) - len(returns),
            "acerto_pct": 100 * sum(r > 0 for r in returns) / len(returns) if returns else None,
            "expectativa_pct": fmean(returns) if returns else None,
            "profit_factor": fsum(max(0, r) for r in returns) / gross_loss if gross_loss else None,
            "drawdown_pct": drawdown if returns else None,
            **{field: fmean(r[field] for r in selected) if selected else None
               for field in ("mfe_pct", "mae_pct", "risco_retorno", "risco_pct")}}


def summarize(rows, first, stop):
    available = [(t, trade) for t, trade in rows if first <= t and t + LOOKAHEAD * DAY <= stop]
    thresholds = {}
    for goal in TARGETS:
        hits = [trade["dias_alvos"][str(goal)] for _, trade in available if trade["dias_alvos"][str(goal)] is not None]
        thresholds[str(goal)] = {"atingiram": len(hits), "mediana_dias_entre_os_atingidos": median(hits) if hits else None}
    ignored = [trade["retorno_spot_30d_pct"] for _, trade in available if "retorno_spot_30d_pct" in trade]
    return {"eventos": len(available), "dias_janela": (stop - first) // DAY, "alvos_30d": thresholds,
            "retorno_spot_30d_pct_em_observacoes": fmean(ignored) if ignored else None, **simulate(available)}


def analyze(asset, series, stop, dates):
    config = Settings()
    all_rows = defaultdict(list)
    checks = violations = gaps = 0
    start = series[0].start
    # Estender o início da pesquisa amplia os folds, mantendo a janela final comparável.
    holdout_base = series[-min(len(series), 990)].start
    holdout = holdout_base + ((stop - holdout_base) // DAY * 7 // 10) * DAY
    waiting = []
    for bars in split_contiguous(series):
        gaps += 1
        atr, signals, pairs = events(bars, MARKETS[asset], config, dates)
        for index in sorted({min(90, len(bars)), min(180, len(bars)), min(360, len(bars)), len(bars) // 2, len(bars) - 1}):
            if index < 35:
                continue
            at = bars[index - 1].end
            shortened = events(bars[:index], MARKETS[asset], config, dates)[1]
            revisited = {stamp: labels for stamp, labels in signals.items() if stamp <= at}
            checks += 1
            violations += shortened != revisited
        path_by_end = {bar.end: i for i, bar in enumerate(bars)}
        for early, confirmation in pairs:
            if early < holdout or confirmation >= stop or confirmation == bars[-1].end:
                continue
            first_i, later_i = path_by_end[early] + 1, path_by_end[confirmation] + 1
            price = bars[first_i].open
            waiting.append({"dias": later_i - first_i, "premio_entrada_pct": 100 * (bars[later_i].open / price - 1),
                            "alvos_antes_do_reteste": timed_thresholds(bars[first_i:later_i], price)})
        for observed, kinds in sorted(signals.items()):
            i = path_by_end[observed]
            path = bars[i+1:i+1+LOOKAHEAD]
            if len(path) != LOOKAHEAD or not atr[i]:
                continue
            for kind in kinds:
                bearish = ("baixist" in kind and not kind.startswith("FALSA RUPTURA")) or kind == "FALSA RUPTURA_altista"
                trade = outcome(path, atr[i], config, not bearish)
                if trade:
                    all_rows[kind].append((observed, trade))
    folds = [(edge - 180 * DAY, edge, min(edge + 90 * DAY, stop))
             for edge in range(start + 180 * DAY, stop - LOOKAHEAD * DAY, 90 * DAY)]
    return {"mercado": MARKETS[asset], "candles": len(series), "segmentos": gaps, "inicio_utc": utc_text(start),
            "holdout_utc": utc_text(holdout), "prefixos_auditados": checks, "violacoes_prefixo": violations,
            "custo_espera_holdout": {"pares": len(waiting), "mediana_dias": median(row["dias"] for row in waiting) if waiting else None,
                 "premio_mediano_pct": median(row["premio_entrada_pct"] for row in waiting) if waiting else None,
                 "alvos_tocados_antes_do_reteste": {str(goal): sum(row["alvos_antes_do_reteste"][str(goal)] is not None
                                                                  for row in waiting) for goal in TARGETS}},
            "regras": {name: {"pre_holdout": summarize(rows, start, holdout), "holdout": summarize(rows, holdout, stop),
                        "walk_forward": [{"treino_inicio_utc": utc_text(train), "teste_inicio_utc": utc_text(edge),
                            "teste_fim_utc": utc_text(end), "eventos_treino": summarize(rows, train, edge)["eventos"],
                            "teste": summarize(rows, edge, end)} for train, edge, end in folds]}
                       for name, rows in sorted(all_rows.items())}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("saida", type=Path)
    parser.add_argument("--referencia", help="UTC, por padrão agora")
    parser.add_argument("--dias", type=int, default=1500, help="Tamanho máximo da janela diária por mercado")
    args = parser.parse_args()
    if not 250 <= args.dias <= 3000:
        parser.error("Informe uma janela entre 250 e 3000 dias.")
    stamp = floor_period(timestamp(args.referencia) if args.referencia else int(time()), DAY)
    markets = MarketData()
    def fetch(item):
        asset, market = item
        pages = []
        cutoff = stamp
        error_message = None
        try:
            for offset in range(0, args.dias, 990):
                if asset == "FET" and cutoff <= FET_START:
                    break
                count = min(990, args.dias - offset)
                batch = markets.candles(market, "1d", count, cutoff, False)
                if not batch:
                    break
                pages.append(batch)
                cutoff = batch[0].start
                if len(batch) < count:
                    break
        except MarketError as error:
            error_message = str(error)
        rows = [bar for page in reversed(pages) for bar in page if asset != "FET" or bar.start >= FET_START]
        return asset, rows, error_message

    with ThreadPoolExecutor(4) as pool:
        fetched = list(pool.map(fetch, MARKETS.items()))
    series = {asset: bars for asset, bars, _ in fetched}
    dates = {bar.start: bar for bar in series["BTC"]}
    rebound_dates = set(signal_dates(dates))
    results = {asset: analyze(asset, bars, stamp, rebound_dates) for asset, bars in series.items() if bars}
    report = {"referencia_utc": utc_text(stamp), "modelo": "Swing spot diário. Regras fixas, entrada na abertura posterior, saída por stop, alvo ou 30 dias.",
              "limitacao": "Pesquisa por ativo e regra. Sem derivativos point-in-time. Retornos de observações baixistas descrevem o spot. Amostras não são probabilidades.",
              "falhas": {asset: error for asset, _, error in fetched if error}, "ativos": results}
    write_json(args.saida, report)
    print(json.dumps({a: {k: v for k, v in row.items() if k != "regras"} for a, row in results.items()}, ensure_ascii=False))
    return int(set(results) != set(MARKETS) or any(item["violacoes_prefixo"] for item in results.values()))


if __name__ == "__main__":
    raise SystemExit(main())
