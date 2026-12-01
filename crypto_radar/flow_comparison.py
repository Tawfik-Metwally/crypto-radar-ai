"""Compara Spot e perpétuos em janelas e unidades de base equivalentes."""

from .flow import sum_delta
from .market import timestamp


def spot_futures_comparison(observed, aggregates):
    results = {}
    for asset, derivative in aggregates.get("ativos", {}).items():
        market = f"BINANCE:{asset}USDT"
        spot = observed.get((market, "15m"), ())
        futures = derivative.get("cvd_futures_1h", {})
        start = timestamp(futures["ancora_utc"])
        end = timestamp(futures["fim_exclusivo_utc"])
        bars = [bar for bar in spot if bar.closed and start <= bar.start and bar.end <= end]
        comparable = sum_delta(bars, start, end)
        results[asset] = {"spot_mercado": market, "unidade": asset, "spot": comparable, "futuros": futures,
            "inicio_utc": futures["ancora_utc"], "fim_utc": futures["fim_exclusivo_utc"],
            "estado": "ALINHADO" if comparable["estado"] == "CONFIRMADO" and futures["delta_base"] is not None
                      else "DADOS INSUFICIENTES"}
    return results
