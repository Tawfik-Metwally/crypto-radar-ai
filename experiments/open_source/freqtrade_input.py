"""Carrega candles públicos spot para a prova de conceito offline do simulador."""

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--saida", type=Path, required=True)
    parser.add_argument("--ate-utc", default="2026-11-30T00:00:00Z")
    args = parser.parse_args()
    date = datetime.fromisoformat(args.ate_utc.replace("Z", "+00:00"))
    if date.utcoffset() != timezone.utc.utcoffset(date):
        parser.error("Use um horário UTC em --ate-utc.")
    cutoff = int(date.timestamp()) * 1000
    parameters = {"symbol": "BTCUSDT", "interval": "1d", "endTime": cutoff - 1, "limit": 220}
    with urlopen("https://data-api.binance.vision/api/v3/klines?" + urlencode(parameters), timeout=10) as response:
        rows = json.load(response)
    data = [[row[0], *(float(value) for value in row[1:6])] for row in rows if row[6] < cutoff]
    if len(data) != 220 or any(new[0] - old[0] != 86400000 for old, new in zip(data, data[1:])):
        raise ValueError("A prova requer 220 candles fechados consecutivos.")
    args.saida.parent.mkdir(parents=True, exist_ok=True)
    args.saida.write_text(json.dumps(data), encoding="utf-8")
    print(f"{len(data)} candles fechados. BTC/USDT Binance Spot.")


if __name__ == "__main__":
    main()
