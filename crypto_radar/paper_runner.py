"""Coordena a restauração e a leitura de candles da carteira simulada."""

import json
from concurrent.futures import ThreadPoolExecutor

from . import paper_limit as limits
from .market import BITSTAMP, MarketError, floor_period, timestamp
from .paper import MINUTE, start_book
from .paper_gate import validate_plan
from .paper_integrity import validate_checkpoint
from .paper_portfolio import OBSERVATIONS, advance, migrate_book, needs_open, pending_decisions
from .providers.portfolio_spot import FX, PREFERRED_MARKETS, USDT_MARKETS


def read_state(state_path, account):
    if not state_path.is_file():
        return migrate_book(start_book(account["capital_inicial_usd"], account["decisao"]))
    state = migrate_book(json.loads(state_path.read_text(encoding="utf-8")))
    if state["decisao_inicial"] != account["decisao"] or state["capital_inicial_usd"] != account["capital_inicial_usd"]:
        raise ValueError("O checkpoint diverge da decisão histórica imutável.")
    return state


def update_portfolio(state_path, account, decisions, as_of, source, markets):
    if not isinstance(decisions, list) or any(not isinstance(decision, dict) for decision in decisions):
        raise ValueError("A lista de decisões precisa conter objetos JSON.")
    state = read_state(state_path, account)
    boundary = floor_period(as_of, MINUTE)
    cursor = timestamp(state["referencia_utc"])
    if cursor > boundary:
        return {"estado_dados": "REFERÊNCIA ANTERIOR À CARTEIRA", "decisao": state["decisao"]}
    end = min(boundary, cursor + 3000 * MINUTE)
    pending = pending_decisions(state, decisions, markets)
    required = {market: cursor for market in (BITSTAMP, *state["posicoes"])}
    for entry, decision in pending:
        if cursor <= entry < end and decision["lado"] not in OBSERVATIONS:
            required.setdefault(decision["mercado"], entry)
    conversions = [start for market, start in required.items() if market in USDT_MARKETS]
    if conversions:
        required[FX] = min(conversions)

    def fetch(market):
        try:
            return source.candles(market, required[market], end, as_of), None
        except (MarketError, OSError, ValueError, KeyError, TypeError) as error:
            return [], str(error)

    with ThreadPoolExecutor(max_workers=len(required)) as pool:
        replies = dict(zip(required, pool.map(fetch, required)))
    book = advance(state, {market: bars for market, (bars, _) in replies.items()}, as_of, decisions, markets,
                   requested_end=end)
    book["mercados_habilitados"] = list(markets)
    book["mercados_preferenciais"] = [market for market in PREFERRED_MARKETS if market in markets]
    book["erros_por_mercado"] = {market: error for market, (_, error) in replies.items() if error}
    return book


def update_protected(state, account, decisions, as_of, source, markets, plan, *, limit_policy=None, migration_count=None):
    options = {"limit_policy":limit_policy,"migration_count":migration_count}
    validate_checkpoint(state, account, decisions, markets, **options)
    pending = pending_decisions(state, decisions, markets, **options)
    validate_plan(plan, pending, start_index=len(state["decisoes_processadas"])-1, **options)
    boundary = floor_period(as_of, MINUTE)
    cursor = timestamp(state["referencia_utc"])
    if cursor > boundary:
        raise ValueError("REFERENCE_BEFORE_CHECKPOINT")
    temporal_result = {}
    orders = limits.pending_orders(state) if limit_policy is not None else ()
    if plan["state"] == "BLOCKED" or orders and plan["state"] == "DEGRADED":
        return advance(state, {}, as_of, decisions, markets, execution_v2=True, temporal=plan,
                       temporal_result=temporal_result,**options), temporal_result
    statuses = plan["by_id"]
    end = min(boundary, cursor + 3000 * MINUTE)
    first_pending = next((entry for entry, item in pending
                          if entry >= cursor and statuses[item["id"]]["state"] == "PENDENTE"), end)
    end = min(end, first_pending)
    replies = {}
    if end > cursor:
        required = {market: cursor for market in (BITSTAMP, *state["posicoes"])}
        required.update((row["decisao"]["mercado"],cursor) for row in orders)
        for entry, decision in pending:
            if (cursor <= entry < end and statuses[decision["id"]]["state"] == "VALIDA"
                    and (needs_open(decision) or limit_policy is not None and limits.is_limit(decision))):
                required.setdefault(decision["mercado"], entry)
        conversions = [start for market, start in required.items() if market in USDT_MARKETS]
        if conversions:
            required[FX] = min(conversions)

        def fetch(market):
            try:
                return source.candles(market, required[market], end, as_of), None
            except (MarketError, OSError, ValueError, KeyError, TypeError):
                return [], "FONTE_INDISPONIVEL"

        with ThreadPoolExecutor(max_workers=len(required)) as pool:
            replies = dict(zip(required, pool.map(fetch, required)))
    book = advance(state, {market: bars for market, (bars, _) in replies.items()}, as_of, decisions, markets,
                   execution_v2=True, temporal=plan, temporal_result=temporal_result,
                   requested_end=end, **options)
    if replies:
        book["erros_por_mercado"] = {market: error for market, (_, error) in replies.items() if error}
    return book, temporal_result
