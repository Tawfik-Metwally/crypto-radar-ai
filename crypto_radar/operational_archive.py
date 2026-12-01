"""Seleciona histórico fechado por mercado, período, paridade e autorização."""

from .historical_archive import gap_metrics
from .market import BITSTAMP, MARKETS, period_boundary, utc_text
from .parity import compare_candles, same
from .providers import coinalyze_spot as provider


def selection_plan(observed, as_of, permissions):
    native, requested = {}, set()
    for market in provider.MARKET_IDENTITIES:
        source = "bitstamp_spot" if market == BITSTAMP else "binance_spot"
        for period in provider.INTERVALS:
            cutoff = period_boundary(as_of, period)
            series = [bar for bar in observed.get((market, period), ()) if bar.closed and bar.end <= cutoff]
            native[market, period] = source, series
            if not (source in permissions and len(series) >= provider.MIN_CLOSED and series[-1].end == cutoff):
                requested.add((market, period))
    return native, requested


def describe(bars, period, as_of):
    return {"fechados": len(bars), "primeiro_fechado_utc": utc_text(bars[0].start) if bars else None,
            "ultimo_fim_utc": utc_text(bars[-1].end) if bars else None,
            "minimo_atingido": len(bars) >= provider.MIN_CLOSED,
            "campos_disponiveis": {name: sum(getattr(bar, field) is not None for bar in bars)
                                   for name, field in (("bv", "taker_buy_base"), ("tx", "trades"), ("btx", "taker_buy_trades"))},
            **gap_metrics(bars, period, as_of)}


def aux_parity(native, candidate):
    by_start = {bar.start: bar for bar in native}
    out = {}
    for name, field in (("bv", "taker_buy_base"), ("tx", "trades")):
        pairs = [(getattr(by_start[bar.start], field), getattr(bar, field)) for bar in candidate
                 if bar.start in by_start and by_start[bar.start].end == bar.end]
        compared = [(left, right) for left, right in pairs if left is not None and right is not None]
        out[name] = {"comparadas": len(compared), "divergencias": sum(not same(left, right) for left, right in compared)}
    return out


def candidate_status(native, raw, period, as_of, settings):
    bars, meta = raw
    comparison = compare_candles(native, bars, settings)
    counts = comparison["divergencias"]
    enough_overlap = comparison["sobreposicao_ohlcv"] >= settings.minimo_rsi
    consistent = enough_overlap and not any(counts.values()) and comparison["estado_indicadores"] == "COMPARADO"
    consistent = consistent and all(row["coincide"] for row in comparison["indicadores"].values())
    quality = describe(bars, period, as_of)
    volume_verified = enough_overlap and not counts["volume"]
    validation = "VALIDADO" if consistent and not meta["invalidos"] and not meta["conflitos"] else (
        "DIVERGENTE" if any(counts.values()) else "PARIDADE INSUFICIENTE")
    if not bars:
        validation = "SEM CANDLES VÁLIDOS"
    return {"fonte": "Coinalyze", **meta, **quality, "estado_validacao": validation,
            "volume_unidade": "ATIVO BASE" if volume_verified else "SEM CONFIRMAÇÃO DE UNIDADE",
            "unidades_campos": {"bv": "MESMA UNIDADE DE v", "tx": "CONTAGEM DE TRADES", "btx": "CONTAGEM DE TRADES COMPRADORES"},
            "paridade_nativa": comparison, "paridade_campos_opcionais": aux_parity(native, bars)}


def consolidate(native, coinalyze, catalog, receipts, as_of, settings, permissions):
    report = {"finalidade": "HISTÓRICO OPERACIONAL RECENTE", "mercados": {}, "requisicoes_coinalyze": receipts,
              "atribuicao_coinalyze": "Dados fornecidos pela Coinalyze.com", "fechados_minimos": provider.MIN_CLOSED,
              "janela_consultada_coinalyze": provider.REQUESTED,
              "atualizacao": "Candles fechados, com corte no as_of da coleta. Sem junção entre provedores."}
    markets, datasets = {}, {}
    for (market, period), (native_source, bars) in native.items():
        _, symbol = MARKETS[market]
        venue = provider.MARKET_IDENTITIES[market][0].title()
        status = report["mercados"].setdefault(market, {"exchange": venue, "par": symbol, "produto": "spot", "periodos": {}})
        native_meta = {"fonte": venue, **describe(bars, period, as_of), "volume_unidade": "ATIVO BASE",
                       "coletado": bool(bars), "recebidos": len(bars),
                       "estado_validacao": "NORMALIZADO" if bars else "SEM CANDLES VÁLIDOS",
                       "autorizacao": "AUTORIZADA" if native_source in permissions else "PENDENTE"}
        candidate = coinalyze.get((market, period))
        proof = (candidate_status(bars, candidate, period, as_of, settings) if candidate else
                 {"fonte": "Coinalyze", "estado_validacao": "CONSULTA NÃO NECESSÁRIA" if native_source in permissions and
                    len(bars) >= provider.MIN_CLOSED and not native_meta["atraso_fechamento_segundos"] else
                    "SEM CONTRATO VALIDADO" if market not in catalog else "SEM OBSERVAÇÕES"})
        proof["autorizacao"] = "AUTORIZADA" if "coinalyze_spot" in permissions else "PENDENTE"
        if candidate and proof["autorizacao"] == "PENDENTE":
            comparison = proof["paridade_nativa"]
            comparison["indicadores"] = {name: {"coincide": result["coincide"]}
                                        for name, result in comparison["indicadores"].items()}
        selected = None
        if native_source in permissions and len(bars) >= provider.MIN_CLOSED and not native_meta["atraso_fechamento_segundos"]:
            selected = bars, native_meta
        elif (candidate and "coinalyze_spot" in permissions and proof["estado_validacao"] == "VALIDADO"
              and proof["fechados"] >= provider.MIN_CLOSED and not proof["atraso_fechamento_segundos"]):
            selected = candidate[0], proof
        row = {"esperados": provider.MIN_CLOSED, "fonte_nativa": native_meta, "coinalyze": proof,
               "exportado": bool(selected), "fonte_exportada": selected[1]["fonte"] if selected else None}
        status["periodos"][period] = row
        if selected:
            entry = markets.setdefault(market, {"exchange": venue, "par": symbol, "produto": "spot", "periodos": {}})
            entry["periodos"][period] = {**selected[1], "exportado": True}
            datasets.setdefault(market, {})[period] = selected[0], None
    report["coinalyze_custo_em_simbolos"] = sum(row["custo_em_simbolos"] for row in receipts)
    report["exportados"] = sum(len(row["periodos"]) for row in markets.values())
    return report, markets, datasets
