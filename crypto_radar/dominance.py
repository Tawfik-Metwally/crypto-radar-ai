import json
import sqlite3
from contextlib import closing
from datetime import datetime
from math import isfinite

from .analysis import closed_tail
from .market import DAY, Candle, MarketError, floor_period, get_json, utc_text
from .rotation import ratio_period


GLOBAL = "https://api.coingecko.com/api/v3/global"
CATEGORIES = "https://api.coingecko.com/api/v3/coins/categories"
ATTRIBUTION = "https://www.coingecko.com/en/api"
KEYS = ("btc_pct", "eth_pct", "usdt_pct", "stablecoins_pct")
MAX_AGE = 3600
METHOD = "coingecko-global-categoria-stablecoins-v1"


def numeric(value, lower, upper):
    return value if type(value) in (int, float) and isfinite(value) and lower <= value <= upper else None


def observation(payload, categories, now):
    data = payload["data"]
    stamp = data["updated_at"]
    if type(stamp) is not int or not 0 < stamp <= now + 60:
        raise ValueError("Horário global ausente ou no futuro.")
    total = numeric(data["total_market_cap"].get("usd"), 1, 10**18)
    if total is None:
        raise ValueError("Capitalização global em USD ausente ou inválida.")
    share = {coin: numeric(data["market_cap_percentage"].get(coin), 0, 100) for coin in ("btc", "eth", "usdt")}
    btc, eth, usdt = (total * share[key] / 100 if share[key] is not None else None for key in ("btc", "eth", "usdt"))
    others = total - btc - eth if btc is not None and eth is not None and btc + eth <= total else None
    stable_row = next((row for row in categories if row.get("id") == "stablecoins"), None) if isinstance(categories, list) else None
    stable_cap, stable_stamp = None, None
    if stable_row and stable_row.get("updated_at"):
        point = datetime.fromisoformat(stable_row["updated_at"].replace("Z", "+00:00"))
        if point.utcoffset() is not None and abs(int(point.timestamp()) - stamp) <= 1800:
            stable_stamp = int(point.timestamp())
            stable_cap = numeric(stable_row.get("market_cap"), usdt or 0, others if others is not None else total)
    return stamp, {"btc_pct": share["btc"], "eth_pct": share["eth"], "usdt_pct": share["usdt"],
                   "stablecoins_pct": 100 * stable_cap / total if stable_cap is not None else None,
                   "capitalizacao_total_usd": total, "capitalizacao_sem_btc_usd": total - btc if btc is not None else None,
                   "capitalizacao_sem_btc_eth_usd": others, "categoria_stablecoins_usd": stable_cap,
                   "capitalizacao_sem_stablecoins_usd": total - stable_cap if stable_cap is not None else None,
                   "capitalizacao_sem_btc_eth_stablecoins_usd": others - stable_cap if others is not None and stable_cap is not None else None,
                   "categoria_stablecoins_observada_em_utc": utc_text(stable_stamp) if stable_stamp is not None else None}


def history_changes(history, stamp, current):
    result = {}
    for name, seconds in (("24h", DAY), ("7d", 7 * DAY), ("30d", 30 * DAY), ("90d", 90 * DAY)):
        goal = stamp - seconds
        earlier = next(((ts, row) for ts, row in reversed(history) if ts <= goal), None)
        within = earlier and goal - earlier[0] <= (10800 if name == "24h" else DAY)
        changes = {key: current[key] - earlier[1][key] if within and current[key] is not None and earlier[1][key] is not None else None
                   for key in KEYS}
        result[name] = {"estado": "CALCULADO" if any(value is not None for value in changes.values()) else "DADOS INSUFICIENTES",
                        "anterior_utc": utc_text(earlier[0]) if within else None, "variacao_pp": changes}
    return result


def daily_context(history, as_of, settings):
    completed = floor_period(as_of, DAY)
    daily = {floor_period(stamp, DAY): row for stamp, row in history if stamp < completed}
    result = {}
    for key in KEYS:
        bars = [Candle(start, start + DAY, share, share, share, share, 0.0, True)
                for start, row in daily.items() if (share := row.get(key)) is not None and share > 0]
        continuous = closed_tail(bars)
        if not continuous or continuous[-1].end != completed:
            result[key] = {"estado": "DADOS INSUFICIENTES", "motivo": "Faltam snapshots de dias UTC encerrados e consecutivos."}
            continue
        unity = [Candle(bar.start, bar.end, 1, 1, 1, 1, 0, True) for bar in continuous]
        result[key] = ratio_period(continuous, unity, f"COINGECKO:{key}", "1d", settings)
    return result


def collect_dominance(path, now, settings, key=None, request=get_json):
    base = {"versao_metodologia": "1.0", "metodologia": METHOD, "fonte": "CoinGecko", "link_fonte": ATTRIBUTION,
            "referencia_utc": utc_text(now), "dados": None, "amostras": 0, "uso": "Consulta local para análise pessoal",
            "limite": "Estáveis seguem a categoria CoinGecko. Exclusões são índices derivados, distintos dos índices TradingView."}
    headers = {"x-cg-demo-api-key": key} if key else {}
    fresh, source_error = None, None
    try:
        payload = request(GLOBAL, {}, headers=headers)
        try:
            categories = request(CATEGORIES, {}, headers=headers)
        except MarketError:
            categories = []
        fresh = observation(payload, categories, now)
    except (MarketError, KeyError, ValueError, TypeError, AttributeError) as error:
        source_error = str(error)
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path, timeout=10)) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS dominance (metodo TEXT, ts INTEGER, snapshot TEXT NOT NULL, PRIMARY KEY (metodo, ts))")
        db.execute("BEGIN IMMEDIATE")
        if fresh and 0 <= now - fresh[0] <= MAX_AGE:
            db.execute("INSERT OR IGNORE INTO dominance VALUES (?, ?, ?)", (METHOD, fresh[0], json.dumps(fresh[1], allow_nan=False)))
        rows = db.execute("SELECT ts, snapshot FROM dominance WHERE metodo=? AND ts<=? ORDER BY ts", (METHOD, now)).fetchall()
    if not fresh and not rows:
        return {**base, "estado": "FONTE INDISPONÍVEL", "motivo": source_error}
    history = [(stamp, json.loads(data)) for stamp, data in rows]
    using_cache = fresh is None or (history and fresh[0] < history[-1][0])
    stamp, current = history[-1] if using_cache else fresh
    state = "CALCULADO" if 0 <= now - stamp <= MAX_AGE else "DESATUALIZADO"
    changes = history_changes(history, stamp, current)
    daily = {floor_period(observed, DAY): {"observado_em_utc": utc_text(observed), **row}
             for observed, row in history if observed < floor_period(now, DAY)}
    return {**base, "estado": state, "observado_em_utc": utc_text(stamp), "dados": current,
            "motivo": "Snapshot validado." if state == "CALCULADO" else "Último snapshot está fora da janela de frescor.",
            "falha_na_consulta": source_error, "snapshot_de_cache": bool(using_cache),
            "lacuna_categoria": "Falta capitalização sincronizada da categoria stablecoins." if current["stablecoins_pct"] is None else None,
            "amostras": len(history), "primeira_amostra_utc": utc_text(history[0][0]) if history else None,
            "mudancas": changes, "historico_diario": daily_context(history, now, settings),
            "observacoes_diarias": list(daily.values()),
            "observacoes_recentes": [{"observado_em_utc": utc_text(observed), **row}
                                     for observed, row in history if observed >= stamp - 7 * DAY],
            "origem_do_historico": "Último snapshot realmente observado por dia UTC. Lacunas permanecem sem preenchimento."}


def dominance_regime(module, prices):
    week = module.get("mudancas", {}).get("7d", {}).get("variacao_pp", {})
    if module["estado"] != "CALCULADO" or any(week.get(k) is None for k in ("btc_pct", "eth_pct", "stablecoins_pct")):
        return {"estado": "INDETERMINADO", "motivo": "Faltam variações sincronizadas de dominância em sete dias."}
    if week["stablecoins_pct"] > 0.2 and prices.startswith("QUEDA"):
        state = "GANHO DE PARTICIPAÇÃO DAS STABLECOINS EM QUEDA"
    elif week["btc_pct"] > 0.2 and prices.startswith("BTC LIDERANDO"):
        state = "BTC LIDERANDO COM DOMINÂNCIA EM ALTA"
    elif week["eth_pct"] > 0.15 and prices.startswith("ETH LIDERANDO"):
        state = "ETH LIDERANDO COM DOMINÂNCIA EM ALTA"
    elif week["btc_pct"] < -0.2 and prices.startswith("ALTCOINS LIDERANDO"):
        state = "ALTCOINS LIDERANDO COM DOMINÂNCIA BTC EM QUEDA"
    else:
        state = "ROTAÇÃO SEM CONFLUÊNCIA CLARA"
    return {"estado": state, "delta_pp_7d": week, "motivo": "Capitalização relativa e retornos. Fluxos financeiros permanecem separados."}
