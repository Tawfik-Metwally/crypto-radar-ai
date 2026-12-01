"""Carteira spot multiactivo em USD com avanço estritamente por minuto fechado."""

from copy import deepcopy
from math import fsum

from .market import BITSTAMP, floor_period, timestamp, utc_text
from .paper import MINUTE, exit_fill, validate_decision


def migrate_book(saved):
    book = deepcopy(saved)
    if book["versao"] == 2:
        return book
    if book["versao"] != 1:
        raise ValueError("Versão desconhecida do checkpoint simulado.")

    last = book["decisao"]
    book.setdefault("decisao_inicial", deepcopy(last))
    book.setdefault("decisoes_processadas", [{"decisao": deepcopy(book["decisao_inicial"]), "estado": "IMPORTADA"}])
    book.setdefault("operacoes_encerradas", [])
    book["posicoes"] = {}
    if book["quantidade_btc"]:
        book["posicoes"][BITSTAMP] = {"decisao": last, "quantidade": book["quantidade_btc"]}
    elif book["saida"]:
        book["operacoes_encerradas"].append({"decisao": last, "saida": book["saida"]})
    book["marcacoes_usd"] = {BITSTAMP: book.get("ultimo_fechamento_usd", last["entrada_usd"])}
    book["candles_por_mercado"] = {BITSTAMP: book["candles_verificados"]}
    book["criterios"]["posicoes"] = "Uma posição comprada por mercado, com caixa em USD compartilhado."
    book["versao"] = 2
    return book


def pending_decisions(book, decisions, markets):
    published = [book["decisao_inicial"], *decisions]
    times = [validate_decision(item, markets) for item in published]
    receipts = [row["decisao"] for row in book["decisoes_processadas"]]
    if (not receipts or published[:len(receipts)] != receipts or times != sorted(times)
            or len({row["id"] for row in published}) != len(published)):
        raise ValueError("Histórico de decisões deve ser somente aditivo, cronológico e com IDs únicos.")
    return list(zip(times[len(receipts):], published[len(receipts):]))


def apply_decision(book, decision, reason=None):
    amount, rate = decision["alocado_usd"], decision["taxa_pct"] / 100
    market = decision["mercado"]
    fee = amount * rate
    if reason is None:
        if market in book["posicoes"]:
            reason = "Já existe posição aberta nesse mercado."
        elif amount + fee > book["caixa_usd"]:
            reason = "Caixa insuficiente para a alocação e a taxa."
        else:
            book["caixa_usd"] -= amount + fee
            book["taxas_usd"] += fee
            book["posicoes"][market] = {"decisao": deepcopy(decision), "quantidade": amount / decision["entrada_usd"]}
            book["marcacoes_usd"][market] = decision["entrada_usd"]
    book["decisoes_processadas"].append({"decisao": deepcopy(decision), "estado": "RECUSADA" if reason else "APLICADA",
                                        "motivo": reason})


def process_minute(book, candles):
    for market, candle in candles.items():
        book["marcacoes_usd"][market] = candle.close
        book["candles_por_mercado"][market] = book["candles_por_mercado"].get(market, 0) + 1
        position = book["posicoes"].get(market)
        if position is None:
            continue
        decision = position["decisao"]
        fill = exit_fill(decision, candle)
        if fill is None:
            continue
        gross = fill["preco_usd"] * position["quantidade"]
        rate = decision["taxa_pct"] / 100
        fee = gross * rate
        net = gross - fee
        realized = net - decision["alocado_usd"] * (1 + rate)
        book["taxas_usd"] += fee
        book["realizado_usd"] += realized
        book["caixa_usd"] += net
        book["operacoes_encerradas"].append({"decisao": decision, "saida": fill, "realizado_usd": realized})
        del book["posicoes"][market]
    book["candles_verificados"] += 1
    equity = book["caixa_usd"] + exposure(book)
    peak = max(book["pico_patrimonio_usd"], equity)
    book["pico_patrimonio_usd"] = peak
    book["drawdown_max_pct"] = max(book["drawdown_max_pct"], 100 * (1 - equity / peak))


def exposure(book):
    return fsum(position["quantidade"] * book["marcacoes_usd"][market] for market, position in book["posicoes"].items())


def valuation(book, cursor, end, missing):
    exposure_usd = exposure(book)
    equity = book["caixa_usd"] + exposure_usd
    capital = book["capital_inicial_usd"]
    initial = book["decisao_inicial"]
    close = book["marcacoes_usd"][BITSTAMP]
    benchmark = capital / (1 + initial["taxa_pct"] / 100) / initial["entrada_usd"] * close
    btc = book["posicoes"].get(BITSTAMP)
    closed_btc = next((row for row in reversed(book["operacoes_encerradas"]) if row["decisao"]["mercado"] == BITSTAMP), None)
    for market, position in book["posicoes"].items():
        decision = position["decisao"]
        value = position["quantidade"] * book["marcacoes_usd"][market]
        position.update(exposicao_usd=value,
                        resultado_nao_realizado_usd=value - decision["alocado_usd"] * (1 + decision["taxa_pct"] / 100))
    book.update(referencia_utc=utc_text(cursor), ultimo_fechamento_usd=close, patrimonio_usd=equity,
                exposicao_usd=exposure_usd, resultado_nao_realizado_usd=equity - capital - book["realizado_usd"],
                retorno_pct=100 * (equity / capital - 1), buy_and_hold_usd=benchmark,
                buy_and_hold_pct=100 * (benchmark / capital - 1), excesso_vs_buy_and_hold_usd=equity - benchmark,
                estado_dados="ATUALIZADO" if cursor == end else "COBERTURA INCOMPLETA",
                candle_faltante_utc=utc_text(cursor) if cursor < end else None, mercados_com_lacuna=sorted(missing),
                quantidade_btc=btc["quantidade"] if btc else 0.0,
                decisao=(btc or closed_btc or {"decisao": initial})["decisao"],
                saida=closed_btc["saida"] if closed_btc and not btc else None)
    return book


def advance(saved, series, as_of, decisions, markets):
    book = migrate_book(saved)
    cursor = timestamp(book["referencia_utc"])
    end = floor_period(as_of, MINUTE)
    if cursor > end:
        raise ValueError("A referência da coleta antecede o checkpoint da carteira.")
    indexed = {market: {bar.start: bar for bar in bars if bar.closed and bar.end == bar.start + MINUTE}
               for market, bars in series.items()}
    pending = iter(pending_decisions(book, decisions, markets))
    item = next(pending, None)
    missing = set()
    while cursor <= end:
        while item and item[0] <= cursor:
            entry, decision = item
            reason = "A decisão chegou após o fechamento já processado." if entry < cursor else None
            apply_decision(book, decision, reason)
            item = next(pending, None)
        if cursor == end:
            break
        required = {BITSTAMP, *book["posicoes"]}
        bars = {market: indexed.get(market, {}).get(cursor) for market in sorted(required)}
        missing = {market for market, bar in bars.items() if bar is None}
        if missing:
            break
        process_minute(book, bars)
        cursor += MINUTE
    return valuation(book, cursor, end, missing)
