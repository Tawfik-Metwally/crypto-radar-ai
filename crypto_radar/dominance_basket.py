"""Dominância dentro da cesta fixa de dez ativos."""

from math import fsum, isfinite

from .dominance import history_changes
from .market import DAY, MarketError, floor_period, utc_text
from .providers.coin_metrics import COMMUNITY, LICENSE, daily_rows


ASSETS = ("ada", "bnb", "btc", "doge", "eth", "sol", "trx", "usdc", "usdt", "xrp")


def dominance(as_of):
    boundary = floor_period(as_of, DAY)
    base = {
        "fonte": "Coin Metrics Community API", "link_fonte": COMMUNITY,
        "licenca": LICENSE,
        "metrica_fonte": "CapMrktEstUSD", "referencia_utc": utc_text(as_of), "metodologia": "cesta-coin-metrics-1.0",
        "escopo": "CESTA FIXA DE 10 ATIVOS", "ativos": [asset.upper() for asset in ASSETS],
        "limite": "Participação sobre a soma da cesta em USD. Stablecoins nesta cesta incluem USDT e USDC.",
        "amostras": 0,
        "dominancia_global": {"estado": "FONTE INDISPONÍVEL", "dados": None},
    }
    try:
        start = boundary - 120 * DAY
        caps = {}
        for stamp, row in daily_rows(ASSETS, ("CapMrktEstUSD",), start, 2000):
            asset = row["asset"]
            value = float(row.get("CapMrktEstUSD") or 0)
            if start <= stamp < boundary and isfinite(value) and value > 0:
                daily = caps.setdefault(stamp, {})
                if asset in daily and daily[asset] != value:
                    raise ValueError("Capitalizações conflitantes para o mesmo ativo e dia.")
                daily[asset] = value
    except (MarketError, ValueError, TypeError, KeyError) as error:
        return {**base, "estado": "FONTE INDISPONÍVEL", "dados": None, "observacoes_diarias": [], "motivo": str(error)}

    history = []
    for stamp, row in sorted(caps.items()):
        if len(row) != len(ASSETS):
            continue
        total = fsum(row.values())
        history.append((stamp, {"btc_pct": 100 * row["btc"] / total, "eth_pct": 100 * row["eth"] / total,
                                "usdt_pct": 100 * row["usdt"] / total, "usdc_pct": 100 * row["usdc"] / total,
                                "stablecoins_pct": 100 * (row["usdt"] + row["usdc"]) / total,
                                "capitalizacao_cesta_usd": total}))
    if not history:
        return {**base, "estado": "DADOS INSUFICIENTES", "dados": None, "observacoes_diarias": [],
                "motivo": "Nenhum dia fechado publicou capitalização dos dez ativos."}
    stamp, current = history[-1]
    return {**base, "estado": "CALCULADO" if stamp == boundary - DAY else "DESATUALIZADO",
            "dados": current, "observado_em_utc": utc_text(stamp), "amostras": len(history),
            "motivo": "A participação diária usa somente datas com capitalização dos dez ativos.",
            "dias_sem_cobertura_completa": (boundary - history[0][0]) // DAY - len(history),
            "observacoes_diarias": [{"dia_utc": utc_text(day), **data} for day, data in history],
            "mudancas": history_changes(history[:-1], stamp, current)}
