"""Cobertura e política de saída dos indicadores do relatório."""

from math import isfinite


def module_quality(report):
    rows = [row for market in report["mercados"].values() for row in market["periodos"].values()]
    flows = [market["fluxo_cvd"]["janelas"]["4h"] for market in report["mercados"].values() if "fluxo_cvd" in market]
    count = len(rows)
    derivatives = report["derivativos"]
    comparison = report.get("comparacao", {})
    context = report["contexto_institucional"]
    news = context.get("noticias", {})
    aggregate = report.get("derivativos_agregados", {})
    return {"referencia_utc": report["referencia_utc"], "ohlcv": report["cobertura"],
            "rsi14": {"disponiveis": sum(row["rsi14"] is not None for row in rows), "esperados": count},
            "estrutura": {"disponiveis": sum(row["estrutura"] is not None for row in rows), "esperados": count},
            "divergencia_rsi14": {"pares_avaliados": sum(row["divergencias"]["rsi14"].get("pares_avaliados", 0) for row in rows),
                                  "periodos_avaliados": sum(row["divergencias"]["rsi14"].get("pares_avaliados", 0) > 0 for row in rows),
                                  "esperados": count},
            "cvd_spot_4h": {"disponiveis": sum(row["estado"] == "CONFIRMADO" for row in flows), "esperados": len(flows)},
            "forca_relativa": {"pares": len(report["rotacao_mercado"]["pares_relativos"]), "fonte": "Binance Spot"},
            "derivativos": derivative_availability(derivatives),
            "comparacao": comparison.get("estado", "NÃO VERIFICADO"),
            "dominancia": report["rotacao_mercado"]["dominancia"]["estado"],
            "etfs_macro_noticias": context["estado"],
            "noticias_macro": news.get("macro", {}).get("estado", "NÃO VERIFICADO"),
            "noticias_cripto": news.get("cripto", {}).get("estado", "NÃO VERIFICADO"),
            "derivativos_agregados": aggregate.get("estado", "NÃO VERIFICADO"),
            "historico_operacional_exportado": report.get("series_historicas", {}).get("historico_operacional", {}).get("exportados"),
            "backtest_de_swing": "NÃO VERIFICADO FORA DA AMOSTRA"}


def has_derivative_value(market):
    funding = market.get("funding", {})
    oi = market.get("open_interest", {})
    flow = market.get("fluxo_cvd", {})
    liquidations = market.get("liquidacoes", {})
    values = ((funding.get("ultimo_liquidado") or {}).get("taxa"),
              (funding.get("previsto") or {}).get("taxa"),
              (funding.get("referencia_mark_price") or {}).get("taxa_referencia"),
              (oi.get("atual") or {}).get("base"),
              *(row.get("base_pct") for row in oi.get("variacoes", {}).values()),
              *(row.get("cvd_base") for row in flow.get("janelas", {}).values()),
              *(row.get("volume_base") for row in liquidations.get("janelas", {}).values()))
    return any(type(value) in (int, float) and isfinite(value) for value in values)


def derivative_availability(derivatives):
    markets = derivatives.get("mercados", {})
    numeric = sum(has_derivative_value(row) for row in markets.values())
    masked = derivatives.get("modo") == "somente_status"
    checks = derivatives.get("validacao_por_mercado", {})
    reachable = bool(numeric or any("fontes" in row for row in markets.values())
                     or any(row.get("estado") != "FONTE INDISPONÍVEL" for row in checks.values()))
    if derivatives["estado"] == "FONTE INDISPONÍVEL":
        access = "INDISPONÍVEL"
    else:
        access = "RESPONDEU" if reachable else "NÃO VERIFICADO"
    retrieved = any("CONFIRMADO" in row.values() for row in checks.values()) if masked else bool(numeric)
    return {"estado_coleta": derivatives["estado"], "modo": derivatives.get("modo"), "acesso_api": access,
            "indicadores_validados": derivatives["estado"] == "CONFIRMADO" if reachable else None,
            "valores_recuperados": retrieved,
            "armazenamento_operacional": "SOMENTE COBERTURA" if masked else "CONFORME CONFIGURAÇÃO E TERMOS DA FONTE",
            "escopo_publicacao": "SOMENTE COBERTURA" if masked else "PROVENIÊNCIA DO PROVEDOR",
            "analise_numerica": "DISPONÍVEL POR MERCADO" if numeric else "INDISPONÍVEL",
            "mercados_com_metricas_publicadas": numeric,
            "entrega": {"coletado": retrieved, "validado": derivatives["estado"] == "CONFIRMADO" if reachable else None,
                        "valores_no_relatorio": bool(numeric), "armazenado_remotamente": None if numeric else False,
                        "acessivel_ia": None if numeric else False,
                        "evidencia_acesso": "A descoberta e a leitura pelo consumidor ocorrem depois da coleta."},
            "capacidades_fonte": ({"funding": True, "open_interest": True, "cvd_de_agressao": True, "historico": True,
                                    "ohlcv": derivatives.get("rede") != "Kraken Futures",
                                    "liquidacoes": derivatives.get("rede") == "Kraken Futures"}
                                   if derivatives.get("rede") in ("Kraken Futures", "Binance USDⓈ-M Futures") else None)}


def derivatives_status(derivatives):
    """Descreve validação pública sem incluir valores de mercado do provedor."""
    markets = {}
    for symbol, entry in derivatives.get("mercados", {}).items():
        if "fontes" not in entry:
            markets[symbol] = {"mercado": entry.get("mercado", symbol), "estado": entry["estado"]}
            continue
        markets[symbol] = {name: entry[name]["estado"] for name in ("funding", "open_interest", "fluxo_cvd", "liquidacoes")
                           if name in entry}
    return {"estado": derivatives["estado"], "rede": derivatives.get("rede"),
            "referencia_utc": derivatives.get("referencia_utc"), "modo": "somente_status",
            "validacao_por_mercado": markets,
            "explicacao": "O relatório público apresenta o resultado da coleta, sem os valores de mercado dos derivativos."}
