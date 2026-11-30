import json
import logging
import os
import tempfile
from dataclasses import asdict

from .analysis import classify, closed_tail, market_structure, relative_strength, relative_volume, rsi_wilder
from .market import BENCHMARK, BITSTAMP, MARKETS, PERIODS, MarketError, floor_period, utc_text

LOG = logging.getLogger(__name__)
RADAR_PERIOD = "1h"
CONFIRMATION_PERIOD = "4h"


def candle_data(candle):
    if candle is None:
        return None
    return {"inicio_utc": utc_text(candle.start), "fim_exclusivo_utc": utc_text(candle.end),
            "abertura": candle.open, "maxima": candle.high, "minima": candle.low,
            "fechamento": candle.close, "volume_base": candle.volume,
            "situacao": "fechado" if candle.closed else "em formação"}


def summarize(candles, period, as_of, settings, error):
    closed = closed_tail(candles)
    latest = closed[-1] if closed else None
    opened = next((candle for candle in candles if not candle.closed), None)
    current_start = floor_period(as_of, PERIODS[period])
    reasons = {}
    rsi = [None, None]
    volume = None
    structure = None
    if opened is None:
        reasons["em_formacao"] = "Candle em formação ausente na API ou incompleto na agregação."
    if latest is None or latest.end != current_start:
        state = "indisponível" if latest is None else "atrasado"
        reasons["dados"] = error or "Candle fechado esperado ausente."
        reasons["indicadores"] = "Candle fechado atualizado necessário."
    else:
        state = "atualizado"
        if len(closed) >= settings.minimo_rsi:
            rsi = rsi_wilder([candle.close for candle in closed])
        else:
            reasons["rsi14"] = f"{len(closed)} fechados consecutivos de {settings.minimo_rsi} exigidos."
        volume = relative_volume(closed, settings.janela_volume)
        if volume is None:
            reasons["volume_relativo"] = "Histórico contínuo insuficiente ou média de volume igual a zero."
        structure = market_structure(closed, settings.janela_pivos, settings.lados_pivo)
    return {"situacao": state, "fechados_consecutivos": len(closed),
            "inicio_fechado_esperado_utc": utc_text(current_start - PERIODS[period]),
            "ultimo_fechado": candle_data(latest), "em_formacao": candle_data(opened),
            "rsi14": rsi[-1], "rsi14_anterior": rsi[-2], "volume_relativo": volume,
            "estrutura": structure, "ausencias": reasons}, closed


def build_report(client, as_of, settings, include_history=False):
    instruments = {}
    benchmark = {}
    updated = 0
    for market, (exchange, pair) in MARKETS.items():
        periods = {}
        # Buscar 1w antes de 1d reaproveita os candles diários da Bitstamp.
        for period in reversed(PERIODS):
            error = None
            try:
                candles = client.candles(market, period, settings.historico, as_of)
            except MarketError as failed:
                candles = []
                error = str(failed)
            row, closed = summarize(candles, period, as_of, settings, error)
            if row["situacao"] == "atualizado":
                updated += 1
                LOG.debug("%s %s: %s candles fechados consecutivos, último em %s", market, period,
                          row["fechados_consecutivos"], row["ultimo_fechado"]["inicio_utc"])
            else:
                LOG.warning("%s %s: %s", market, period, row["ausencias"]["dados"])
                closed = []
            if market == BENCHMARK:
                benchmark[period] = closed
            elif market != BITSTAMP:
                row["forca_vs_btc"] = relative_strength(closed, benchmark[period], settings.janela_forca)
                if row["forca_vs_btc"] is None:
                    row["ausencias"]["forca_vs_btc"] = "Séries atuais, contínuas e sincronizadas da Binance necessárias."
            if include_history:
                row["ohlcv"] = [candle_data(candle) for candle in candles]
            periods[period] = row
        instruments[market] = {"exchange": exchange, "par": pair,
                               "periodos": {period: periods[period] for period in PERIODS}}

    reference = instruments[BITSTAMP]["periodos"]
    state, reason = classify(reference[RADAR_PERIOD], reference[CONFIRMATION_PERIOD], settings)
    expected = len(MARKETS) * len(PERIODS)
    return {"versao": 1, "referencia_utc": utc_text(as_of),
            "cobertura": {"atualizados": updated, "esperados": expected},
            "radar_btc": {"mercado": BITSTAMP, "periodo_base": RADAR_PERIOD,
                          "periodo_confirmacao": CONFIRMATION_PERIOD, "estado": state, "motivo": reason},
            "configuracao": asdict(settings), "mercados": instruments}


def decimal(value, digits=2):
    if value is None:
        return "—"
    return f"{value:,.{digits}f}".translate(str.maketrans(",.", ".,"))


def markdown(report):
    radar, coverage, settings = report["radar_btc"], report["cobertura"], report["configuracao"]
    lines = ["# Crypto Radar AI", "", f"Referência UTC **{report['referencia_utc']}**",
             f"Cobertura de candles fechados **{coverage['atualizados']}/{coverage['esperados']}**", "",
             f"## {radar['estado']}", "", radar["motivo"], "",
             f"Período base **{radar['periodo_base']}** e confirmação altista **{radar['periodo_confirmacao']}**.", "",
             f"Níveis do BTC na Bitstamp em USD. Resistência {decimal(settings['resistencia_usd'])}, "
             f"suporte {decimal(settings['suporte_inferior_usd'])}–{decimal(settings['suporte_superior_usd'])} "
             f"e invalidação {decimal(settings['invalidacao_usd'])}.", ""]
    for market, data in report["mercados"].items():
        lines.extend([f"## {data['exchange']} · {data['par']}", "",
                      "| Período | Abertura → fim UTC do fechado | Fechamento | RSI14 | Volume relativo | Δ vs. BTC | Em formação (UTC) |",
                      "|---|---|---:|---:|---:|---:|---|"])
        notes = []
        for period, row in data["periodos"].items():
            candle, opened = row["ultimo_fechado"], row["em_formacao"]
            strength = row.get("forca_vs_btc")
            span = f"{candle['inicio_utc']} → {candle['fim_exclusivo_utc']}" if candle else "—"
            close = decimal(candle["fechamento"]) if candle else "—"
            live = f"{opened['inicio_utc']} · {decimal(opened['fechamento'])}" if opened else "—"
            change = f"{decimal(strength['variacao_pct'])}%" if strength else "—"
            lines.append(f"| {period} | {span} | {close} | {decimal(row['rsi14'])} | "
                         f"{decimal(row['volume_relativo'])} | {change} | {live} |")
            for field, reason in row["ausencias"].items():
                notes.append(f"- **{period} · {field.replace('_', ' ')}**. {reason}")
            if market == BITSTAMP and row["estrutura"]:
                structure = row["estrutura"]
                triangle = structure["triangulo"]
                description = structure["situacao"]
                if triangle:
                    description += (f". Linhas em USD: {decimal(triangle['linha_inferior'])} / "
                                    f"{decimal(triangle['linha_superior'])}. Fechamento {triangle['fechamento']}")
                notes.append(f"- **{period} · estrutura**. {description}.")
        lines.extend(["", *notes, ""])
    return "\n".join(lines)


def save_report(report, directory):
    directory.mkdir(parents=True, exist_ok=True)
    outputs = {"radar.json": json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
               "radar.md": markdown(report)}
    for name, content in outputs.items():
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="\n", dir=directory,
                                         prefix=f".{name}.", delete=False) as output:
            temp_path = output.name
            try:
                output.write(content)
                output.close()
                os.replace(temp_path, directory / name)
            finally:
                if os.path.exists(temp_path):
                    os.unlink(temp_path)
