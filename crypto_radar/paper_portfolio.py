"""Carteira spot multiactivo em USD com avanço estritamente por minuto fechado."""

from collections import deque
from copy import deepcopy
from math import fsum, isfinite

from .market import BITSTAMP, floor_period, timestamp, utc_text
from .paper import MINUTE, exit_fill, validate_decision


SIGNAL_MARKETS = {BITSTAMP: (BITSTAMP, "BINANCE:BTCUSDT"), "BITSTAMP:ETHUSD": ("BINANCE:ETHUSDT",),
                  "BITSTAMP:FETUSD": ("BINANCE:FETUSDT",), "KRAKEN:PENDLEUSD": ("BINANCE:PENDLEUSDT",)}
OBSERVATIONS = {"ESPERA", "OPORTUNIDADE_PERDIDA"}


def validate_instruction(decision, markets):
    side = decision["lado"]
    if side == "COMPRA_SPOT":
        entry = validate_decision(decision, markets)
        if decision.get("execucao") not in (None, "ABERTURA_1M"):
            raise ValueError("Modo de execução desconhecido.")
    else:
        entry = timestamp(decision["decidido_utc"])
        if (side not in OBSERVATIONS | {"VENDA_SPOT"} or decision["mercado"] not in markets or entry <= 0
                or entry % MINUTE or any(not isinstance(decision.get(k), str) or not decision[k].strip()
                                        for k in ("id", "justificativa"))):
            raise ValueError("Decisão precisa de mercado, lado, hora UTC no minuto, ID e justificativa.")
    signal = decision.get("mercado_sinal")
    if signal is not None and signal not in SIGNAL_MARKETS.get(decision["mercado"], ()):
        raise ValueError("O mercado do sinal é incompatível com o ativo da execução em USD.")
    if signal is not None and signal != decision["mercado"] and side == "COMPRA_SPOT" and not decision.get("execucao"):
        raise ValueError("Sinal de outro mercado exige execução pelo preço do mercado USD.")
    for field, low, high in (("slippage_bps", 0, 1000), ("risco_max_pct", 0, 100), ("limite_desvio_pct", 0, 100)):
        value = decision.get(field)
        if field in decision and (type(value) not in (int, float) or not isfinite(value) or not low <= value < high):
            raise ValueError(f"{field} fora do intervalo permitido.")
    return entry


def needs_open(decision):
    return decision["lado"] == "VENDA_SPOT" or decision.get("execucao") == "ABERTURA_1M"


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
    times = [validate_instruction(item, markets) for item in published]
    receipts = [row["decisao"] for row in book["decisoes_processadas"]]
    if (not receipts or published[:len(receipts)] != receipts or times != sorted(times)
            or len({row["id"] for row in published}) != len(published)):
        raise ValueError("Histórico de decisões deve ser somente aditivo, cronológico e com IDs únicos.")
    return list(zip(times[len(receipts):], published[len(receipts):]))


def buy(book, decision, candle):
    amount, rate = decision["alocado_usd"], decision["taxa_pct"] / 100
    market = decision["mercado"]
    fee = amount * rate
    if market in book["posicoes"]:
        return "Já existe posição aberta nesse mercado.", None
    if amount + fee > book["caixa_usd"]:
        return "Caixa insuficiente para a alocação e a taxa.", None
    price = decision["entrada_usd"] if candle is None else candle.open * (1 + decision.get("slippage_bps", 0) / 10000)
    stop, target = decision["stop_usd"], decision["alvo_inicial_usd"]
    if not stop < price < target:
        return "Preço de abertura fora do intervalo de risco da compra.", None
    if candle is not None and "limite_desvio_pct" in decision:
        if abs(price / decision["entrada_usd"] - 1) * 100 > decision["limite_desvio_pct"]:
            return "Desvio do preço USD de referência excede o limite aprovado.", None
    risk_usd = amount * (1 - stop / price * (1 - rate)) + fee
    equity = book["caixa_usd"] + exposure(book)
    if "risco_max_pct" in decision and 100 * risk_usd / equity > decision["risco_max_pct"]:
        return "Risco até o stop excede o limite declarado.", None
    book["caixa_usd"] -= amount + fee
    book["taxas_usd"] += fee
    position = {"decisao": deepcopy(decision), "quantidade": amount / price}
    book["posicoes"][market] = position
    book["marcacoes_usd"][market] = price
    fill = None
    if candle is not None:
        fill = {"mercado": market, "preco_usd": price, "abertura_usd": candle.open, "risco_ate_stop_usd": risk_usd,
                "inicio_candle_utc": utc_text(candle.start), "confirmado_em_utc": utc_text(candle.end)}
        position["entrada_simulada"] = fill
    return None, fill


def close_position(book, market, fill):
    position = book["posicoes"].pop(market)
    decision = position["decisao"]
    gross = fill["preco_usd"] * position["quantidade"]
    rate = decision["taxa_pct"] / 100
    fee = gross * rate
    realized = gross - fee - decision["alocado_usd"] * (1 + rate)
    book["taxas_usd"] += fee
    book["realizado_usd"] += realized
    book["caixa_usd"] += gross - fee
    operation = {"decisao": decision, "saida": fill, "realizado_usd": realized}
    if "entrada_simulada" in position:
        operation["entrada_simulada"] = position["entrada_simulada"]
    book["operacoes_encerradas"].append(operation)


def apply_decision(book, decision, reason=None, candle=None):
    side, market = decision["lado"], decision["mercado"]
    fill = None
    if reason is None and side == "COMPRA_SPOT":
        reason, fill = buy(book, decision, candle)
    if reason is None and side == "VENDA_SPOT":
        if market not in book["posicoes"]:
            reason = "Sem posição comprada para encerrar."
        else:
            price = candle.open * (1 - decision.get("slippage_bps", 0) / 10000)
            fill = {"motivo": "VENDA DECLARADA", "preco_usd": price, "abertura_usd": candle.open,
                    "inicio_candle_utc": utc_text(candle.start), "confirmado_em_utc": utc_text(candle.end),
                    "decisao_id": decision["id"]}
            close_position(book, market, fill)
    state = "RECUSADA" if reason else "REGISTRADA" if side in OBSERVATIONS else "APLICADA"
    receipt = {"decisao": deepcopy(decision), "estado": state, "motivo": reason}
    if fill is not None:
        receipt["execucao"] = fill
    book["decisoes_processadas"].append(receipt)


def process_minute(book, candles):
    for market, candle in candles.items():
        book["marcacoes_usd"][market] = candle.close
        book["candles_por_mercado"][market] = book["candles_por_mercado"].get(market, 0) + 1
        position = book["posicoes"].get(market)
        if position is None:
            continue
        fill = exit_fill(position["decisao"], candle)
        if fill is not None:
            if fill["motivo"] == "STOP" and "entrada_simulada" in position:
                fill["preco_usd"] *= 1 - position["decisao"].get("slippage_bps", 0) / 10000
            close_position(book, market, fill)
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
                        resultado_nao_realizado_usd=value - decision["alocado_usd"] * (1 + decision["taxa_pct"] / 100),
                        risco_ate_stop_usd=position["quantidade"] * max(0, book["marcacoes_usd"][market] - decision["stop_usd"]))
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
    pending = deque(pending_decisions(book, decisions, markets))
    missing = set()
    while cursor <= end:
        while pending and pending[0][0] <= cursor and (pending[0][0] < cursor or not needs_open(pending[0][1])):
            entry, decision = pending.popleft()
            reason = "A decisão chegou após o fechamento já processado." if entry < cursor else None
            apply_decision(book, decision, reason)
        if cursor == end:
            break
        required = {BITSTAMP, *book["posicoes"]}
        for entry, decision in pending:
            if entry != cursor:
                break
            if needs_open(decision):
                required.add(decision["mercado"])
        bars = {market: indexed.get(market, {}).get(cursor) for market in sorted(required)}
        missing = {market for market, bar in bars.items() if bar is None}
        if missing:
            break
        while pending and pending[0][0] == cursor:
            _, decision = pending.popleft()
            apply_decision(book, decision, candle=bars[decision["mercado"]] if needs_open(decision) else None)
        process_minute(book, bars)
        cursor += MINUTE
    return valuation(book, cursor, end, missing)
