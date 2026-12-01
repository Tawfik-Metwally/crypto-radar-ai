"""Histórico Spot autenticado. Política de entrega fica fora do adaptador."""

import re

from ..coinalyze import aggression, by_symbol, candle_values, finite, history, nonnegative
from ..market import BITSTAMP, PERIODS, Candle, period_boundary


INTERVALS = {"5m": "5min", "15m": "15min", "30m": "30min", "1h": "1hour", "2h": "2hour", "4h": "4hour", "1d": "daily"}
MARKET_IDENTITIES = {"BINANCE:PENDLEUSDT": ("binance", "PENDLE", "USDT"),
                     "BINANCE:BTCUSDT": ("binance", "BTC", "USDT"),
                     "BINANCE:ETHUSDT": ("binance", "ETH", "USDT"),
                     "BINANCE:FETUSDT": ("binance", "FET", "USDT"),
                     BITSTAMP: ("bitstamp", "BTC", "USD")}
REQUESTED = 500
MIN_CLOSED = 250


def spot_catalog(markets, exchanges):
    names = {row["code"]: row["name"].casefold() for row in exchanges if isinstance(row, dict)
             and isinstance(row.get("name"), str) and isinstance(row.get("code"), str)}
    by_identity = {}
    for row in markets:
        if not isinstance(row, dict):
            continue
        symbol = row.get("symbol")
        if isinstance(symbol, str) and re.fullmatch(r"[A-Za-z0-9_.:-]{1,100}", symbol):
            identity = (names.get(row.get("exchange")), row.get("base_asset"), row.get("quote_asset"))
            by_identity.setdefault(identity, []).append(row)
    return {market: matches[0] for market, identity in MARKET_IDENTITIES.items()
            if len(matches := by_identity.get(identity, ())) == 1}


def make_bar(row, step, buyer):
    tx = row.get("tx")
    btx = row.get("btx")
    trades = tx if type(tx) is int and tx >= 0 else None
    buys = btx if buyer and type(btx) is int and trades is not None and 0 <= btx <= trades else None
    stamp = row["t"]
    return Candle(stamp, stamp + step, row["o"], row["h"], row["l"], row["c"], row["v"], True,
                  taker_buy_base=row["bv"] if buyer and aggression(row) else None,
                  trades=trades, taker_buy_trades=buys)


def collect(client, as_of, requested, deadline):
    receipts = []

    def query(endpoint, **parameters):
        receipt, data = client(endpoint, parameters, deadline=deadline)
        receipts.append(receipt)
        return data

    if not requested or client is None:
        return {}, {}, receipts
    markets = query("spot-markets")
    exchanges = query("exchanges") if isinstance(markets, list) else None
    catalog = spot_catalog(markets, exchanges) if isinstance(exchanges, list) else {}
    datasets = {}
    for period, interval in INTERVALS.items():
        eligible = {market: item for market, item in catalog.items() if (market, period) in requested}
        if not eligible:
            continue
        step = PERIODS[period]
        stop = period_boundary(as_of, period)
        start = stop - REQUESTED * step
        symbols = ",".join(row["symbol"] for row in eligible.values())
        responses = by_symbol(query("ohlcv-history", symbols=symbols, interval=interval, **{"from": start, "to": stop - 1}))
        for market, item in eligible.items():
            rows = responses.get(item["symbol"], {}).get("history")
            raw = [row for row in rows if isinstance(row, dict)] if isinstance(rows, list) else []
            quality, validated = history(raw, start, stop, step,
                lambda row: candle_values(row, lambda value: finite(value) and value > 0) and nonnegative(row.get("v")),
                "BASE A VERIFICAR CONTRA O VENUE")
            buyer = item.get("has_buy_sell_data") is True
            bars = [make_bar(row, step, buyer) for _, row in sorted(validated.items())]
            receipt = receipts[-1]
            datasets[market, period] = (bars, {"coletado": bool(raw), "recebidos": len(rows) if isinstance(rows, list) else 0,
                "invalidos": quality["invalidos"] + (len(rows) - len(raw) if isinstance(rows, list) else 0),
                "conflitos": quality["conflitos"], "http": receipt["http"], "motivo": receipt.get("motivo"),
                "interrompido_apos_http": receipt.get("interrompido_apos_http"), "intervalo_api": interval,
                "identificador_coinalyze": item["symbol"], "agressao_anunciada": buyer})
    return datasets, catalog, receipts
