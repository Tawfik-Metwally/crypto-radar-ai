"""Compara Spot e perpétuos em janelas e unidades de base equivalentes."""

from math import fsum, isclose

from .flow import sum_delta
from .market import timestamp, utc_text


def oi_on_flow_sample(derivative, exchanges, start, end):
    matched = {}
    venues = {row["exchange"]: row for row in derivative.get("por_exchange", ())}
    for exchange in exchanges:
        values = {row["fim_exclusivo_utc"]: row["oi_usd"]
                  for row in venues.get(exchange, {}).get("series", {}).get("oi_usd", ())}
        before, after = values.get(start), values.get(end)
        if before is not None and after is not None:
            matched[exchange] = before, after
    old = fsum(pair[0] for pair in matched.values())
    valid = bool(exchanges) and len(matched) == len(exchanges) and old > 0
    return {"estado": "ALINHADO" if valid else "COBERTURA INSUFICIENTE NA AMOSTRA CVD",
            "inicio_utc": start, "fim_utc": end, "exchanges_cvd": exchanges,
            "exchanges_com_oi_em_ambas_pontas": sorted(matched),
            "variacao_usd_pct": 100 * (fsum(pair[1] for pair in matched.values()) / old - 1) if valid else None}


def in_window(bars, start, end):
    return [bar for bar in bars if bar.closed and start <= bar.start and bar.end <= end]


def verify_native_flow(spot, short, start, end, comparable):
    reconstructed = sum_delta(short, start, end)
    parity = {"estado": "JANELA COMUM INSUFICIENTE", "periodos_nativos": ["5m", "15m"],
              "inicio_utc": utc_text(start), "fim_utc": utc_text(end)}
    if reconstructed["estado"] != "CONFIRMADO" or comparable["estado"] != "CONFIRMADO":
        return parity
    differences = {name: reconstructed[name] - comparable[name] for name in ("cvd_base", "cvd_cotacao")}
    scale = {"cvd_base": fsum(bar.volume for bar in spot), "cvd_cotacao": fsum(bar.volume_quote for bar in spot)}
    matches = all(isclose(value, 0, abs_tol=max(1e-9, scale[name] * 1e-9)) for name, value in differences.items())
    return {**parity, "estado": "COINCIDE" if matches else "DIVERGENTE", "delta_5m_menos_15m": differences}


def spot_futures_comparison(observed, aggregates):
    results = {}
    for asset, derivative in aggregates.get("ativos", {}).items():
        market = f"BINANCE:{asset}USDT"
        spot = observed.get((market, "15m"), ())
        futures = derivative.get("cvd_futures_1h", {})
        start = timestamp(futures["ancora_utc"])
        end = timestamp(futures["fim_exclusivo_utc"])
        bars = in_window(spot, start, end)
        comparable = sum_delta(bars, start, end)
        short = in_window(observed.get((market, "5m"), ()), start, end)
        price = {"abertura": bars[0].open, "fechamento": bars[-1].close,
                 "retorno_pct": 100 * (bars[-1].close / bars[0].open - 1)} if comparable["estado"] == "CONFIRMADO" else None
        results[asset] = {"spot_mercado": market, "unidade": asset, "spot": comparable, "futuros": futures,
            "inicio_utc": futures["ancora_utc"], "fim_utc": futures["fim_exclusivo_utc"],
            "preco_spot_na_janela": price, "paridade_cvd_nativo": verify_native_flow(bars, short, start, end, comparable),
            "oi_na_amostra_cvd": oi_on_flow_sample(derivative, futures.get("exchanges", []),
                                                 futures["ancora_utc"], futures["fim_exclusivo_utc"]),
            "estado": "ALINHADO" if comparable["estado"] == "CONFIRMADO" and futures["delta_base"] is not None
                      else "DADOS INSUFICIENTES"}
    return results
