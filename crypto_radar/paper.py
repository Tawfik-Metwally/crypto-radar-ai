"""Simula decisões spot imutáveis e avança somente por fechamentos observados."""

from copy import deepcopy
from math import isfinite

from .market import BITSTAMP, timestamp, utc_text


MINUTE = 60


def validate_decision(decision):
    if (decision["mercado"] != BITSTAMP or decision["lado"] != "COMPRA_SPOT"
            or not isinstance(decision["id"], str) or not decision["id"].strip()
            or not isinstance(decision["justificativa"], str) or not decision["justificativa"].strip()):
        raise ValueError("Informe uma decisão spot BTC/USD Bitstamp identificada e justificada.")
    fields = ("entrada_usd", "alocado_usd", "taxa_pct", "stop_usd", "alvo_inicial_usd", "alvo_estendido_usd")
    if any(type(decision[key]) not in (int, float) or not isfinite(decision[key]) for key in fields):
        raise ValueError("Parâmetros financeiros devem ser números finitos.")
    if (decision["alocado_usd"] <= 0 or not 0 <= decision["taxa_pct"] < 100 or
            not 0 < decision["stop_usd"] < decision["entrada_usd"] < decision["alvo_inicial_usd"] <= decision["alvo_estendido_usd"]):
        raise ValueError("Alocação, taxa ou níveis fora das regras de compra spot.")
    entry = timestamp(decision["entrada_utc"])
    if entry <= 0 or entry % MINUTE:
        raise ValueError("A entrada declarada precisa estar alinhada ao minuto UTC.")
    return entry


def start_book(capital, decision):
    entry = validate_decision(decision)
    amount = decision["alocado_usd"]
    price = decision["entrada_usd"]
    fee_rate = decision["taxa_pct"] / 100
    fee = amount * fee_rate
    if type(capital) not in (int, float) or not isfinite(capital) or capital < amount + fee:
        raise ValueError("Caixa insuficiente para o valor da compra e sua taxa.")
    return {"versao": 1, "moeda": "USD", "capital_inicial_usd": capital, "caixa_usd": capital - amount - fee,
            "quantidade_btc": amount / price, "taxas_usd": fee, "realizado_usd": 0.0,
            "referencia_utc": utc_text(entry), "pico_patrimonio_usd": capital, "drawdown_max_pct": 0.0,
            "decisao": deepcopy(decision), "saida": None, "candles_verificados": 0,
            "criterios": {"periodo": "1m", "entrada": "Preço da decisão histórica. Quantidade é alocação dividida pelo preço. Taxa debita o caixa.",
                          "alvo": "Fecha a posição no alvo inicial. O alvo estendido permanece como referência da decisão.",
                          "stop": "Stop tem precedência em candle ambíguo. Abertura abaixo do stop usa o preço de abertura.",
                          "drawdown": "Medido nos fechamentos de 1m e na saída.",
                          "benchmark": "100% do capital em BTC na entrada, incluindo a mesma taxa percentual de compra."}}


def simulate(book, candles, as_of):
    book = deepcopy(book)
    decision = book["decisao"]
    rate = decision["taxa_pct"] / 100
    start = timestamp(book["referencia_utc"])
    end = as_of - as_of % MINUTE
    close = book.get("ultimo_fechamento_usd", decision["entrada_usd"])
    for candle in candles:
        if candle.start < start:
            continue
        if candle.start != start or candle.end != start + MINUTE or not candle.closed or candle.end > end:
            break
        close = candle.close
        quantity = book["quantidade_btc"]
        if quantity:
            stop, target = decision["stop_usd"], decision["alvo_inicial_usd"]
            if candle.low <= stop or candle.high >= target:
                stopped = candle.low <= stop
                price = min(stop, candle.open) if stopped else target
                gross, fee = price * quantity, price * quantity * rate
                book["caixa_usd"] += gross - fee
                book["taxas_usd"] += fee
                book["realizado_usd"] = book["caixa_usd"] - book["capital_inicial_usd"]
                book["quantidade_btc"] = 0.0
                book["saida"] = {"motivo": "STOP" if stopped else "ALVO INICIAL", "preco_usd": price,
                                 "inicio_candle_utc": utc_text(candle.start), "confirmado_em_utc": utc_text(candle.end),
                                 "ambiguidade_intrabar": candle.low <= stop and candle.high >= target}
        equity = book["caixa_usd"] + book["quantidade_btc"] * close
        peak = max(book["pico_patrimonio_usd"], equity)
        book["pico_patrimonio_usd"] = peak
        book["drawdown_max_pct"] = max(book["drawdown_max_pct"], 100 * (1 - equity / peak))
        start = candle.end
        book["candles_verificados"] += 1
    capital = book["capital_inicial_usd"]
    exposure = book["quantidade_btc"] * close
    equity = book["caixa_usd"] + exposure
    benchmark = capital / (1 + rate) / decision["entrada_usd"] * close
    book.update(referencia_utc=utc_text(start), ultimo_fechamento_usd=close, patrimonio_usd=equity,
                exposicao_usd=exposure, resultado_nao_realizado_usd=equity - capital - book["realizado_usd"],
                retorno_pct=100 * (equity / capital - 1), buy_and_hold_usd=benchmark,
                buy_and_hold_pct=100 * (benchmark / capital - 1),
                excesso_vs_buy_and_hold_usd=equity - benchmark,
                estado_dados="ATUALIZADO" if start == end else "COBERTURA INCOMPLETA",
                candle_faltante_utc=utc_text(start) if start < end else None)
    return book
