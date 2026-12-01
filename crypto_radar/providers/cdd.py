"""Leitura dos CSVs licenciados da CryptoDataDownload."""

import csv
from email.utils import parsedate_to_datetime
from math import isfinite
from urllib.request import Request, urlopen

from ..market import Candle, normalize, utc_text


CDD_CSV = "https://www.cryptodatadownload.com/cdd/"
CDD_MARKETS = {
    "BITSTAMP:BTCUSD": ("Bitstamp_BTCUSD", "BTC/USD", "BTC", "USD"),
    "BINANCE:BTCUSDT": ("Binance_BTCUSDT", "BTCUSDT", "BTC", "USDT"),
    "BINANCE:ETHUSDT": ("Binance_ETHUSDT", "ETHUSDT", "ETH", "USDT"),
    "BINANCE:FETUSDT": ("Binance_FETUSDT", "FETUSDT", "FET", "USDT"),
}
CDD_LICENSE = "https://creativecommons.org/licenses/by-nc-sa/4.0/"


def read_cdd(url, seconds, symbol, base, quote, as_of):
    with urlopen(Request(url, headers={"User-Agent": "CryptoRadarAI/2.2"}), timeout=15) as response:
        if "cryptodatadownload.com" not in response.readline().decode("utf-8-sig").strip().lower():
            raise ValueError("Cabeçalho de origem inesperado.")
        raw = response.read(12_000_001)
        modified = response.headers.get("Last-Modified")
    published = int(parsedate_to_datetime(modified).timestamp()) if modified else None
    cutoff = min(as_of, published) if published else as_of
    if len(raw) > 12_000_000:
        raise ValueError("CSV excedeu o tamanho esperado.")
    candles, discarded, open_at_source = [], 0, 0
    for source in csv.DictReader(raw.decode("utf-8-sig").splitlines()):
        row = {key.lower(): value for key, value in source.items()}
        if row["symbol"] != symbol:
            raise ValueError("Símbolo inesperado no CSV.")
        start = int(row["unix"])
        stamp_ms = start if start >= 10**12 else start * 1000
        if stamp_ms % (1000 * seconds):
            discarded += 1
            continue
        start = stamp_ms // 1000
        end = start + seconds
        if start <= cutoff < end:
            open_at_source += 1
        if end <= cutoff:
            volume_quote = float(row[f"volume {quote.lower()}"])
            if not isfinite(volume_quote) or volume_quote < 0:
                raise ValueError("Volume em cotação inválido.")
            candles.append(Candle(start, end, *(float(row[field]) for field in ("open", "high", "low", "close")),
                                  float(row[f"volume {base.lower()}"]), True, volume_quote))
    return normalize(candles, seconds, as_of), {"linhas_fora_da_grade_na_origem": discarded,
        "linhas_em_formacao_na_publicacao": open_at_source,
        "ultima_modificacao_csv_utc": utc_text(published) if published else None}
