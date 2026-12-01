"""Usa Freqtrade CLI para pesquisa spot BTC/USD em janelas fora da amostra."""

import argparse
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from zipfile import ZipFile

from crypto_radar.market import BITSTAMP, DAY, MarketData, timestamp, utc_text


STRATEGIES = ("RadarBenchmarkFast", "RadarBenchmark", "RadarBenchmarkSlow")
ROOT = Path(__file__).resolve().parent
TRAIN_DAYS = 180
TEST_DAYS = 60
FOLDS = 3
WARMUP_DAYS = 45


def dated(stamp):
    return datetime.fromtimestamp(stamp, timezone.utc).strftime("%Y%m%d")


def run_engine(args, log):
    with log.open("w", encoding="utf-8") as handle:
        subprocess.run([sys.executable, "-m", "freqtrade", *args], check=True, stdout=handle,
                       stderr=subprocess.STDOUT, timeout=240)


def result_for(command, directory, start, end, strategies):
    directory.mkdir()
    run_engine(["backtesting", *command, "--timerange", f"{dated(start)}-{dated(end)}", "--strategy-list", *strategies,
                "--cache", "none", "--export", "trades", "--backtest-directory", str(directory)], directory / "log.txt")
    result_file, = directory.glob("backtest-result-*.zip")
    with ZipFile(result_file) as bundle:
        name = f"{result_file.stem}.json"
        return {name: {key: row[key] for key in ("profit_total", "total_trades", "max_drawdown_account")}
                for name, row in json.loads(bundle.read(name))["strategy"].items()}


def run(directory, end):
    count = TRAIN_DAYS + FOLDS * TEST_DAYS + WARMUP_DAYS
    candles = MarketData().candles(BITSTAMP, "1d", count, end, include_open=False)
    expected = list(range(end - count * DAY, end, DAY))
    if [bar.start for bar in candles] != expected:
        raise ValueError("A pesquisa precisa de candles diários fechados e consecutivos da Bitstamp.")
    data = directory / "data"
    data.mkdir(parents=True)
    (data / "BTC_USD-1d.json").write_text(json.dumps([[bar.start * 1000, bar.open, bar.high, bar.low,
        bar.close, bar.volume] for bar in candles]), encoding="utf-8")
    config = json.loads((ROOT / "freqtrade.sample.json").read_text(encoding="utf-8"))
    config.update(stake_currency="USD", dry_run_wallet=10000, stake_amount=2000, dry_run=True)
    config["exchange"].update(name="bitstamp", pair_whitelist=["BTC/USD"])
    config_file = directory / "config.json"
    config_file.write_text(json.dumps(config), encoding="utf-8")
    userdir = directory / "user_data"
    userdir.mkdir()
    defaults = ["--config", str(config_file), "--userdir", str(userdir), "--datadir", str(data),
                "--strategy-path", str(ROOT), "--timeframe", "1d", "--fee", "0.001", "--no-color"]
    folds = []
    first = end - FOLDS * TEST_DAYS * DAY
    for index in range(FOLDS):
        start = first + index * TEST_DAYS * DAY
        training = start - TRAIN_DAYS * DAY
        cutoff = start + TEST_DAYS * DAY
        train = result_for(defaults, directory / f"treino-{index + 1}", training, start - DAY, STRATEGIES)
        chosen = max(STRATEGIES, key=lambda key: train[key]["profit_total"])
        test = result_for(defaults, directory / f"teste-{index + 1}", start, cutoff - DAY, (chosen,))
        folds.append({"treino_inicio_utc": utc_text(training), "teste_inicio_utc": utc_text(start),
                      "teste_fim_exclusivo_utc": utc_text(cutoff), "estrategia_escolhida": chosen,
                      "treino": train, "teste": test[chosen]})
    audit = directory / "lookahead.csv"
    run_engine(["lookahead-analysis", *defaults, "--strategy-list", *STRATEGIES, "--minimum-trade-amount", "3",
                "--timerange", f"{dated(first - TRAIN_DAYS * DAY)}-{dated(end - DAY)}",
                "--lookahead-analysis-exportfilename", str(audit)], directory / "lookahead.log")
    summary = {"escopo": "Benchmark SMA em BTC/USD Bitstamp. A decisão histórica da carteira não treina o benchmark.",
               "fuso": "UTC", "taxa_lado_pct": 0.1, "amostras": len(candles), "janelas": folds,
               "lookahead_csv": audit.name if audit.exists() else None}
    (directory / "walk-forward.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--saida", type=Path, required=True)
    parser.add_argument("--ate-utc", required=True)
    args = parser.parse_args()
    boundary = timestamp(args.ate_utc)
    if boundary % DAY or boundary > datetime.now(timezone.utc).timestamp():
        parser.error("Use o início de um dia UTC já observado.")
    run(args.saida.resolve(), boundary)
