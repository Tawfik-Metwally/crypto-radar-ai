"""Renderização e persistência atômica dos relatórios."""

from .formatting import decimal, price_formatter
from .market import BITSTAMP
from .series import MANIFEST
from .storage import write_bytes, write_json


LEVEL_FIELDS = ("resistencia_usd", "suporte_inferior_usd", "suporte_superior_usd", "invalidacao_usd")


def swing_prices(item):
    levels = item["niveis"]
    out = [levels["referencia"], (levels["stop_operacional"] or {}).get("preco"),
           (levels["invalidacao_estrutural"] or {}).get("preco"), (levels["barreira_tecnica"] or {}).get("preco")]
    out.extend(target["preco"] for target in levels["alvos_matematicos"])
    out.extend(value for area in levels["entradas"].values() if area for value in (area["de"], area["ate"]))
    path = levels.get("caminho_alvos") or {}
    target = path.get("objetivo_configurado", {}).get("alvo_tecnico") or {}
    out.append(target.get("preco"))
    out.extend(row["preco"] for row in path.get("resistencias_agrupadas", ())[:3])
    for scenario in levels.get("cenarios_entrada", {}).values():
        out.extend((scenario.get(key) or {}).get("preco") for key in ("stop_operacional", "invalidacao_estrutural"))
    return out


def swing_markdown(report):
    swing = report["swing_trade"]
    ranking = swing["ranking"]
    candidate = ranking["melhor_candidato"]
    price_text = {asset: price_formatter(swing_prices(item), report["mercados"][item["mercado_tecnico"]].get("tick_preco"))
                  for asset, item in swing["ativos"].items()}
    intro = (f"{candidate} atende aos critérios técnicos deste ciclo." if candidate else
             f"Nenhum ativo atende ao conjunto de critérios para buscar {swing['objetivo_pct']:g}% nesta coleta.")
    lines = ["## Swing spot · dias a semanas", "", intro, "",
             "| Ativo | Regime macro | Leitura do setup | Referência 1h | Stop técnico | Invalidação | Espaço técnico | Score |",
             "| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |"]
    for item in ranking["qualidade_setup"]:
        current = swing["ativos"][item["ativo"]]
        fmt = price_text[item["ativo"]]
        levels = current["niveis"]
        stop = (levels["stop_operacional"] or {}).get("preco")
        invalidation = (levels["invalidacao_estrutural"] or {}).get("preco")
        lines.append(f"| {item['ativo']} | {current['regime_macro']} | {current['estado']} | "
                     f"{fmt(levels['referencia'])} | {fmt(stop)} | {fmt(invalidation)} | "
                     f"{decimal(levels['espaco_ate_barreira_pct'])}% | {decimal(item['score'])} |")
    lines.append("")
    for label, key in (("Potencial até o alvo técnico", "potencial_tecnico"),
                       ("Entrada ajustada ao risco", "entrada_ajustada_ao_risco"), ("Força relativa de 7 e 30 dias", "forca_relativa")):
        ordered = [row["ativo"] for row in ranking[key] if row["valor"] is not None]
        lines.append(f"- **{label}** · {' → '.join(ordered) or 'dados insuficientes'}.")
    for name, item in swing["ativos"].items():
        fmt = price_text[name]
        levels = item["niveis"]
        lines.extend(["", f"### {name} · {item['mercado_tecnico']}", "", item["gatilho_mudanca"]])
        operational = item.get("mapa_operacional", {})
        if operational:
            lines.append(f"- **Estrutura** · 4h {operational['estado_tecnico_4h'] or '—'} e diário "
                         f"{operational['estado_tecnico_diario'] or '—'}. Cenário em foco {operational['cenario_em_foco'] or '—'}.")
        if levels["lacuna"]:
            lines.append(levels["lacuna"])
        entries = [f"{label} {fmt(area['de'])}–{fmt(area['ate'])} ({area['gatilho']})"
                   for label, area in levels["entradas"].items() if area is not None]
        if entries:
            lines.extend(["", "- **Entradas condicionais** · " + " | ".join(entries)])
        if levels["alvos_matematicos"]:
            targets = ", ".join(f"{target['pct']}% em {fmt(target['preco'])}" for target in levels["alvos_matematicos"])
            lines.append(f"- **Alvos matemáticos** · {targets}.")
        if levels["barreira_tecnica"]:
            barrier = levels["barreira_tecnica"]
            lines.append(f"- **Primeira barreira de swing** · {fmt(barrier['preco'])} em {barrier['periodo']}.")
        if levels.get("caminho_alvos"):
            path = levels["caminho_alvos"]
            goal = path["objetivo_configurado"]
            target = goal["alvo_tecnico"]
            label = f"Alvo técnico {fmt(target['preco'])} em {target['periodo']}." if target else "Alvo técnico indisponível."
            obstacles = ", ".join(f"{fmt(row['preco'])} ({row['relevancia'].lower()})" for row in path["resistencias_agrupadas"][:3])
            lines.append(f"- **Caminho até {goal['objetivo_pct']:g}%** · {goal['estado']}. {label} "
                         f"Obstáculos até o objetivo {goal['obstaculos_ate_objetivo']}. Primeiras faixas {obstacles or '—'}.")
        for key, scenario in levels.get("cenarios_entrada", {}).items():
            points = scenario.get("pontos")
            if not points:
                continue
            risks = " / ".join(decimal(points[p]["risco_pct"]) for p in ("inferior", "medio", "superior"))
            stop = fmt((scenario.get("stop_operacional") or {}).get("preco"))
            invalidation = fmt((scenario.get("invalidacao_estrutural") or {}).get("preco"))
            goal = next((row for row in points["medio"]["alvos"] if row["objetivo_pct"] == swing["objetivo_pct"]), {})
            lines.append(f"- **Cenário {key}** · stop {stop}, invalidação {invalidation}, "
                         f"risco líquido na zona {risks}% e R/R técnico no ponto médio {decimal(goal.get('rr_tecnico'))}.")
        for check in item["evidencias"]:
            lines.append(f"- **{check['criterio']} · {check['estado']}**. {check['explicacao']}")
        position = item.get("posicao_informada")
        if position:
            lines.append(f"- **Posição informada** · {position['estado_manutencao']}. Retorno no fechamento "
                         f"{decimal(position['retorno_nao_realizado_pct'])}%.")
    rotation = report["rotacao_mercado"]
    dominance = rotation["dominancia"]
    lines.extend(["", "## Rotação no universo monitorado", "", rotation["regime_precos_7d"] + ".",
                  dominance["motivo"], "",
                  "Pontuações descritivas. O detalhamento dos componentes, da cobertura e dos pares relativos está no JSON.", ""])
    if dominance.get("dados"):
        row = dominance["dados"]
        scope = dominance.get("escopo", "Mercado global")
        lines.extend([f"**Dominância · {dominance['estado']}** · BTC {decimal(row['btc_pct'])}%, ETH {decimal(row['eth_pct'])}%, "
                      f"USDT {decimal(row['usdt_pct'])}% e stablecoins {decimal(row['stablecoins_pct'])}%.",
                      f"{scope}. Observação {dominance['observado_em_utc']}. "
                      f"Fonte [{dominance['fonte']}]({dominance['link_fonte']}).", ""])
    return lines


def p04_lines(report, mode):
    meta = report["analitica_p04_entrega"]
    lines = ["", "## Analítica complementar P04", "", meta["limitacao"], f"Corte: {meta['referencia_utc']}."]
    lines.extend(f"- {scope} · {meta['estado_por_escopo'][scope]}" for scope in meta["escopos"])

    def number(value):
        return "NA" if value is None else decimal(value)

    def show(value):
        return "NA" if value is None else str(value)

    def percentage(value):
        return "NA" if value is None else f"{decimal(100 * value)}%"

    full = mode == "FULL"
    analytics = report["rotacao_mercado"].get("analitica_p04", {}) if full else {}
    if "binance_analytics" in meta["escopos"]:
        instruments = report["mercados"] if full else (report["tecnico"] or {}).get("mercados", {})
        if not instruments:
            lines.append("- AVWAP · NA")
        for instrument in instruments.values():
            for row in instrument["periodos"].values():
                for slot in row.get("avwap", {}).get("slots", {}).values():
                    lines.append(f"- AVWAP {slot['mercado']} {slot['periodo']} ({slot['unidade_cotacao']}) · "
                                 f"{slot['estado']} · âncora {show(slot['id_ancora'])} · "
                                 f"conhecida em {show(slot['known_at_utc'])} · corte {slot['fim_exclusivo_utc']} · "
                                 f"valor {number(slot['valor'])} · distância {number(slot['distancia_pct'])}%.")
        if full:
            for asset, row in analytics["residuais"].items():
                lines.append(f"- Residual {asset} · {row['estado']} · corte {row['fim_utc']} · "
                             f"{number(row['residual_7d_pp'])} pp · extrapolação {show(row['extrapolacao'])}.")
            for name, row in analytics["matrizes"].items():
                betas = ", ".join(f"{market} {number(value)}" for market, value in
                                  zip(row["mercados"], row["beta_btc"] or (None,) * len(row["mercados"])))
                lines.append(f"- Matriz {name} · {row['estado']} · n={row['n']} · corte {row['fim_utc']} · betas {betas}.")
        else:
            ref = report["analitica_p04_referencia"]
            lines.append(f"- Modelo FULL {ref['origem']['run_id']} · {ref['estado']} · motivo {show(ref['motivo'])} · "
                         f"origem {ref['referencia_utc']} · corte {show(ref['fim_modelo_utc'])} · SHA-256 {show(ref['sha256_modelo'])}.")
            for name in ("estados_residuais", "estados_matrizes"):
                states = ", ".join(f"{key} {value}" for key, value in (ref[name] or {}).items()) or "NA"
                lines.append(f"  - {name.removeprefix('estados_')} · {states}")
    if "kraken_premium" in meta["escopos"]:
        for symbol, row in report["derivativos"].get("premium_mark_index", {}).items():
            lines.append(f"- Premium {symbol} · {row['estado']} · {number(row['premium_mark_index_bps'])} bps · "
                         f"servidor {show(row['server_time_utc'])} · recebido {show(row['conhecido_em_utc'])} · "
                         f"snapshot posterior ao corte {show(row['snapshot_posterior_ao_corte'])}.")
    if "portfolio_diagnostic" in meta["escopos"]:
        rows = analytics["carteira"] if full else report["analitica_p04_carteira"]
        for name, entry in rows.items():
            data = entry if full else entry["diagnostico"]
            end = data["fim_modelo_utc"] if full else entry["fim_modelo_utc"]
            lines.append(f"- Carteira {name} · {data['estado']} · modelo {show(end)} · "
                         f"carteira {show(data['referencia_carteira_utc'])} · beta {number(data['beta_carteira'])} · "
                         f"volatilidade diária {number(data['volatilidade_diaria_pct'])}% · "
                         f"caixa livre {percentage(data.get('peso_caixa_disponivel'))} · "
                         f"reservado {percentage(data.get('peso_caixa_reservado'))}.")
            lines.append(f"  - {data['limitacao']}.")
    return [*lines, ""]


def markdown(report):
    radar, coverage = report["radar_btc"], report["cobertura"]
    levels = radar["niveis"]
    lines = ["# Crypto Radar AI", "", f"Referência UTC **{report['referencia_utc']}**",
             f"Cobertura de candles fechados **{coverage['atualizados']}/{coverage['esperados']}**", "",
             f"## {radar['estado']}", "", radar["motivo"], "",
             f"Período base **{radar['periodo_base']}** e confirmação altista **{radar['periodo_confirmacao']}**.", ""]
    lines.extend([f"Níveis do BTC na Bitstamp em USD · modo {levels['modo']} · {levels['estado']}.", ""])
    if levels["estado"] == "CONFIRMADO":
        fmt = price_formatter([levels[k] for k in LEVEL_FIELDS], report["mercados"][BITSTAMP].get("tick_preco"))
        lines.extend([f"Resistência {fmt(levels['resistencia_usd'])}, "
                      f"suporte {fmt(levels['suporte_inferior_usd'])}–{fmt(levels['suporte_superior_usd'])} "
                      f"e invalidação {fmt(levels['invalidacao_usd'])}.", ""])
    comparison = report.get("comparacao")
    if comparison:
        message = comparison.get("explicacao") or (
            f"Referência anterior **{comparison['referencia_anterior_utc']}**, "
            f"{comparison['candles_repetidos']} fechamentos repetidos, "
            f"{len(comparison['mudancas'])} atualizados e {len(comparison['eventos'])} mudanças de eventos."
        )
        lines.extend(["## Comparação com a coleta anterior", "", message, ""])
        swing_comparison = comparison.get("swing_trade", {})
        if swing_comparison.get("estado") == "CONFIRMADO":
            lines.extend([f"Swing spot comparado com **{swing_comparison['referencia_anterior_utc']}**. "
                          f"{len(swing_comparison['mudancas'])} mudanças de setup ou regime.", ""])
    if "swing_trade" in report:
        lines.extend(swing_markdown(report))
    if "series_historicas" in report:
        manifest = report["series_historicas"]
        lines.extend(["## Séries para análise", "", f"**{manifest['estado']}**. "
                      f"{manifest['arquivo'] or manifest['motivo']} Consulte `{MANIFEST}` para ver a cobertura.", "",
                      "## Preço e reteste", ""])
        for market, item in report["mercados"].items():
            current = item["operacional"]
            fmt = price_formatter([current["preco_recente"], current["fechamento_1h"]], item.get("tick_preco"))
            lines.append(f"- **{market}** · preço preliminar {fmt(current['preco_recente'])} · "
                         f"fechamento 1h {fmt(current['fechamento_1h'])} · {current['avaliacao_preco']['estado']} · "
                         f"reteste {current['reteste_fechado']['estado']}.")
        lines.append("")
    lines.extend(["## Checklist técnico", ""])
    for item in report["checklist"]:
        lines.append(f"- **{item['periodo']} · {item['condicao'].replace('_', ' ')} · {item['estado']}**. "
                     f"Observado {decimal(item['valor'])}. Critério {item['criterio']['operador']} "
                     f"{decimal(item['criterio']['valor'])}. {item['explicacao']}")
    lines.append("")
    ranking = report["ranking_altcoins"]
    if ranking["ativos"]:
        lines.extend(["## Força das altcoins em 24h contra BTC Spot", ""])
        for asset in ranking["ativos"]:
            lines.append(f"- **{asset['mercado']}**. Variação relativa {decimal(asset['variacao_relativa_pct'])}% e "
                         f"retorno absoluto {decimal(asset['retorno_absoluto_pct'])}% até {asset['fim_utc']}.")
        lines.append("")
    futures = report["derivativos"]
    provider = f" · {futures['rede']}" if futures.get("rede") else ""
    lines.extend([f"## Derivativos{provider}", "", f"**{futures['estado']}**. {futures.get('explicacao', '')}", ""])
    for symbol, metrics in futures.get("validacao_por_mercado", {}).items():
        labels = ", ".join(f"{name.replace('_', ' ')} {state}" for name, state in metrics.items() if name != "mercado")
        lines.append(f"- **{symbol}**. {labels}.")
    for symbol, entry in futures.get("mercados", {}).items():
        if "funding" in entry:
            funding_rate = (entry["funding"]["ultimo_liquidado"] or {}).get("taxa")
            open_interest = entry["open_interest"]["variacoes"]["1h"]
            futures_cvd = entry["fluxo_cvd"]["janelas"]["1h"]
            lines.append(f"- **{symbol}**. Funding {entry['funding']['estado']}, "
                         f"taxa liquidada {decimal(funding_rate * 100 if funding_rate is not None else None, 4)}%. "
                         f"OI 1h {open_interest['estado']} com variação em base {decimal(open_interest.get('base_pct'))}%. "
                         f"CVD 1h {futures_cvd['estado']} em {decimal(futures_cvd.get('cvd_base'))} {entry['fluxo_cvd']['unidade_base']}.")
            if "janelas" in entry.get("liquidacoes", {}):
                liquidation = entry["liquidacoes"]["janelas"]["1h"]
                lines.append(f"  - Liquidações 1h {liquidation['estado']} em {decimal(liquidation['volume_base'])} "
                             f"{entry['liquidacoes']['unidade_base']}.")
        else:
            lines.append(f"- **{symbol}**. {entry['estado']}. {entry['explicacao']}")
    lines.append("")
    for market, data in report["mercados"].items():
        visible_prices = [candle["fechamento"] for row in data["periodos"].values()
                          for key in ("ultimo_fechado", "em_formacao") if (candle := row[key])]
        fmt = price_formatter(visible_prices, data.get("tick_preco"))
        lines.extend([f"## {data['exchange']} · {data['par']}", "",
                      "| Período | Abertura → fim UTC do fechado | Fechamento | RSI14 | Volume relativo | Δ vs. BTC | Em formação (UTC) |",
                      "|---|---|---:|---:|---:|---:|---|"])
        notes = []
        for period, row in data["periodos"].items():
            candle, opened = row["ultimo_fechado"], row["em_formacao"]
            strength = row.get("forca_vs_btc")
            span = f"{candle['inicio_utc']} → {candle['fim_exclusivo_utc']}" if candle else "—"
            close = fmt(candle["fechamento"]) if candle else "—"
            live = f"{opened['inicio_utc']} · {fmt(opened['fechamento'])}" if opened else "—"
            change = f"{decimal(strength['variacao_pct'])}%" if strength else "—"
            lines.append(f"| {period} | {span} | {close} | {decimal(row['rsi14'])} | "
                         f"{decimal(row['volume_relativo'])} | {change} | {live} |")
            for field, reason in row["ausencias"].items():
                notes.append(f"- **{period} · {field.replace('_', ' ')}**. {reason}")
            if market == BITSTAMP and row["estrutura"]:
                structure = row["estrutura"]
                trend = structure["estrutura_pivos"]["tendencia"]
                triangle = structure["triangulo"]
                description = structure["situacao"]
                if triangle:
                    description += (f". Linhas em USD: {decimal(triangle['linha_inferior'])} / "
                                    f"{decimal(triangle['linha_superior'])}. Fechamento {triangle['fechamento']}")
                notes.append(f"- **{period} · estrutura**. Tendência por pivôs {trend}. {description}.")
                for name, divergence in row["divergencias"].items():
                    notes.append(f"- **{period} · divergência {name}**. {divergence['estado']}.")
            for pattern in row["preco_volume"]["eventos"]:
                notes.append(f"- **{period} · {pattern['tipo']} · {pattern['estado']}**. "
                             f"Candle fechado em {pattern['observado_em_utc']}.")
        spot = data.get("fluxo_cvd")
        if spot:
            window = spot["janelas"]["1h"]
            notes.append(f"- **CVD spot 1h · {window['estado']}**. "
                         f"{decimal(window.get('cvd_base'))} {spot['unidade_base']} até {window.get('fim_utc', '—')}.")
        lines.extend(["", *notes, ""])
    if "analitica_p04_entrega" in report:
        lines.extend(p04_lines(report, "FULL"))
    if any("evidencia_informacional" in item for item in report["mercados"].values()):
        from .informational_evidence import informational_lines

        lines.extend(informational_lines(report["mercados"]))
    if "order_book_v1" in report:
        lines.extend(order_book_lines(report["order_book_v1"]))
    if "slow_context_v1" in report:
        lines.extend(slow_context_lines(report["slow_context_v1"]))
    if "microestrutura_trades_v1" in report:
        lines.extend(trades_lines(report["microestrutura_trades_v1"]))
    if "btc_fundamentals_v1" in report:
        lines.extend(btc_fundamentals_lines(report["btc_fundamentals_v1"]))
    if "community_liquidity_v1" in report:
        lines.extend(community_liquidity_lines(report["community_liquidity_v1"]))
    if "fet_fundamentals_v1" in report:
        from .fet_full import lines as fet_lines
        lines.extend(fet_lines(report["fet_fundamentals_v1"]))
    if "pendle_fundamentals_v1" in report:
        from .pendle_full import lines as pendle_lines
        lines.extend(pendle_lines(report["pendle_fundamentals_v1"]))
    return "\n".join(lines)


def community_liquidity_lines(block):
    lines=["","## Liquidez de stablecoins e ETH — revisão observada","",
           "Coin Metrics Community: populações por ID do fornecedor, não oferta global reconciliada nem fluxo de USD.",
           f"Dia: {block.get('latest_day','NA')}. Estado: {block.get('state','NA')}."]
    modules=block["modules"]
    for asset in ("usdt","usdc","eth","eth_cl"):
        row=modules.get(asset,{})
        fields=row.get("fields",{})
        lines.append(f"### {asset.upper()} — {row.get('state','NA')}")
        labels=[("SplyCur","Oferta registrada"),("PriceUSD","Preço diário USD"),
                ("covered_value_usd","Valor da oferta coberta USD"),("daily_price_deviation_pct","Desvio da paridade diária %")]
        if asset=="eth":
            labels=[("SplyCur","Oferta registrada ETH"),("IssTotNtv","Emissão bruta ETH"),
                    ("SplyBurntNtv","Queima de taxas-base ETH"),("issuance_minus_base_fee_burn_eth","Emissão menos queima observada (parcial)"),
                    ("stock_minus_partial_flow_eth","Residual diagnóstico"),("net_issuance_reconciled_eth","Emissão líquida reconciliada")]
        if asset=="eth_cl":
            labels=[("SplyStkedNtv","Oferta staked registrada ETH")]
        else:
            for n in (1,7,30):
                labels.extend([(f"supply_delta_{n}d",f"Variação oferta {n}d"),(f"supply_change_{n}d_pct",f"Variação oferta {n}d %")])
                if asset!="eth":
                    labels.extend([(f"covered_value_delta_{n}d_usd",f"Variação valor coberto {n}d USD"),
                                   (f"covered_value_change_{n}d_pct",f"Variação valor coberto {n}d %")])
        for key,label in labels:
            value=fields.get(key,{}).get("value")
            lines.append(f"- {label}: {value if value is not None else 'NA'}.")
    lines.append("Oferta global reconciliada e proporção ativa em staking: NA. Variações exigem janelas contíguas; dados de revisão atual, não PIT.")
    return lines


def btc_fundamentals_lines(block):
    lines = ["", "## Fundamentos BTC — revisão observada", "",
             "Coin Metrics Community; dados diários de revisão atual, não vintage histórico.",
             "RP implícito = preço/MVRV; não é capitalização realizada observada. Indicadores relacionados não são votos independentes.",
             f"Dia: {block.get('latest_day', 'NA')}. Estado: {block.get('state', 'NA')}."]
    modules = block["modules"]
    for name, labels in (("valuation", (("mvrv","MVRV"),("nupl","NUPL (razão)"),
                          ("realized_price_usd","RP direto USD"),("realized_price_implied_usd","RP implícito USD"),
                          ("discount_implied_pct","Desconto implícito %"),("rp_implied_change_30d_pct","RP implícito variação 30d %"),
                          ("below_rp_implied_days","Dias abaixo RP implícito (máx.31)"))),
                         ("issuance", (("puell","Puell emissão contínua 365d"),("puell_native","Puell contínuo nativo"),
                                       ("puell_total","Puell emissão bruta total 365d"),("puell_total_native","Puell total nativo")))):
        row = modules.get(name, {})
        fields = row.get("fields", {})
        for key,label in labels:
            value = fields.get(key, {}).get("value")
            lines.append(f"- {label}: {value if value is not None else 'NA'}.")
        if name=="valuation" and row.get("implicit_below_rp_censored") is True:
            lines.append("- Duração censurada: pelo menos 31 dias.")
    lines.append("Puell total e contínuo são variantes da mesma família; emissão bruta não inclui taxas de mineração nem usa variação líquida da oferta.")
    lines.append("O módulo lento original não incorpora estas consultas; métodos e cobertura em btc_fundamentals_v1.")
    return lines


def trades_lines(block):
    lines = ["", "## Volume Profile e Footprint — observacional", "",
             "Última janela 15m fechada no corte FULL. Grade decimal de 10 bps do fechamento anterior, observado posteriormente.",
             "Não é grade histórica certificada nem sinal/execução; preços em USDT, VAH exclusivo, NA não é zero.",
             f"Estado: {block.get('state', 'NA')}", "",
             "| Mercado | VP | Footprint | POC central | VAL | VAH | Delta base (%) |",
             "|---|---|---|---:|---:|---:|---:|"]
    def shown(value):
        return str(value) if value is not None else "NA"
    for market, row in block["markets"].items():
        profile = row.get("profile") or {}
        footprint = row.get("footprint") or {}
        lines.append(f"| {market} | {row.get('state', 'NA')} | {row.get('footprint_state', 'NA')} | "
                     f"{shown(profile.get('poc_center'))} | {shown(profile.get('val'))} | "
                     f"{shown(profile.get('vah'))} | {shown(footprint.get('delta_pct'))} |")
    lines.append("Relógios, cobertura, grade e faixas principais: microestrutura_trades_v1 em radar.json.")
    return lines


def slow_context_lines(block):
    lines = ["", "## Contexto lento — revisão observada", "",
             "Dados já coletados; não representam vintage histórico nem autorização operacional.",
             f"Observado até: {block.get('observado_ate_utc') or 'NA'}.",
             "NA significa indisponível, não zero."]
    mods = block["modulos"]
    def shown(value):
        return str(value) if value is not None else "NA"
    etf = mods.get("etfs_btc", {})
    data = etf.get("dados") or {}
    lines.append(f"- ETF BTC ({etf.get('estado', 'NA')}): último fluxo USD {shown(data.get('ultimo_fluxo_usd'))}; "
                 f"soma de cinco sessões recebidas USD {shown(data.get('soma_5_sessoes_recebidas_usd'))}; "
                 "calendário/membros/AUM não confirmados.")
    macro = mods.get("macro_us", {})
    data = macro.get("dados") or {}
    lines.append(f"- Tesouro EUA ({macro.get('estado', 'NA')}, {shown(data.get('dia'))}): "
                 f"2a {shown(data.get('tesouro_2a_pct'))}%, 10a {shown(data.get('tesouro_10a_pct'))}%; "
                 f"inclinação {shown(data.get('inclinacao_pp'))} pp; variação 10a {shown(data.get('variacao_10a_bps'))} bps.")
    chain = mods.get("onchain", {})
    for asset in ("BTC", "ETH"):
        fields = (chain.get("dados") or {}).get(asset, {})
        tx = fields.get("transacoes") or {}
        supply = fields.get("oferta_circulante_base") or {}
        lines.append(f"- {asset} on-chain: transações {shown(tx.get('valor'))} ({shown(tx.get('dia_utc'))}); "
                     f"oferta {shown(supply.get('valor'))} {asset} ({shown(supply.get('dia_utc'))}).")
    for key in ("valoracao_onchain", "surpresa_macro", "stablecoins"):
        lines.append(f"- {key}: {mods.get(key, {}).get('estado', 'NA')}.")
    lines.append("Fontes, datas recebidas e limites de cobertura: slow_context_v1 em radar.json.")
    return lines


def order_book_lines(block):
    lines = ["", "## Order Book Spot — observacional", "",
             "Snapshots com relógio próprio, não sinal direcional, cotação atual ou garantia de execução.",
             "Spread e slippage em bps; slippage vs melhor preço, sem taxas. Consulte radar.json para tempos e profundidade.",
             f"Estado: {block.get('state', 'NA')}", "",
             "| Mercado | Estado | Spread (bps) | Imbalance ±10 bps | Compra/Venda 2000 (bps) |",
             "|---|---|---:|---:|---:|"]
    def shown(value):
        try:
            return format(float(value), ".5g") if value is not None else "NA"
        except (ValueError, TypeError, OverflowError):
            return "NA"
    for market, row in block.get("markets", {}).items():
        metrics = (row.get("calculation") or {}).get("metricas") or {}
        band = next((b for b in metrics.get("bandas", ()) if b.get("bps") == 10), {})
        walks = {w["lado"]: w.get("slippage_bps") for w in metrics.get("walks", ())
                 if w.get("referencia_quote") == "2000" and w.get("estado") == "COMPLETO"}
        imbalance = shown(band.get("imbalance")) if band.get("imbalance") is not None else ("NA (cobertura)" if band else "NA")
        lines.append(f"| {market} | {row.get('state', 'NA')} | {shown(metrics.get('spread_bps'))} | "
                     f"{imbalance} | {shown(walks.get('BUY'))} / {shown(walks.get('SELL'))} |")
    return lines


def save_report(report, directory):
    rendered = markdown(report)
    write_json(directory / "radar.json", report)
    write_bytes(directory / "radar.md", rendered.encode("utf-8"))
    if "series_historicas" in report:
        write_json(directory / MANIFEST, report["series_historicas"])
