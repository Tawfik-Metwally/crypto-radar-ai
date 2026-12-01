"""Gera e verifica o artefato sintético usado na prova de entrega privada."""

import argparse
import gzip
import hashlib
import json
import sqlite3
import zlib
from contextlib import closing
from pathlib import Path

from .analysis import Settings
from .history import record_report
from .market import BITSTAMP, MARKETS, Candle, period_boundary, timestamp
from .report import build_report, save_report
from .series import ARCHIVE


REFERENCE = timestamp("2026-01-15T12:07:00Z")
MANIFEST = "entrega.json"
DATABASE = "historico.sqlite3"
PAYLOADS = ("radar.json", ARCHIVE, DATABASE)
SYNTHETIC_MARKET = "BINANCE:BTCUSDT"
SYNTHETIC_FIELDS = {"funding": 0.013, "oi_atual": 410.0, "oi_anterior": 400.0,
                    "cvd_futures": 23.0, "liquidacoes_longs": 2.5, "liquidacoes_shorts": 4.0,
                    "dominancia": 54.0, "capitalizacao_usd": 1_000_000}


class SyntheticCandles:
    def candles(self, market, period, history, as_of, include_open=True):
        base = 200 - list(MARKETS).index(market) * 10
        rows = []
        for offset in range(-history, int(include_open)):
            close = base + (offset + history) / 10 + (offset % 9) / 2
            rows.append(Candle(period_boundary(as_of, period, offset), period_boundary(as_of, period, offset + 1),
                               close - 1, close + 1, close - 2, close, 12, offset < 0,
                               *((12 * close, 7, 7 * close) if market != BITSTAMP else ())))
        return rows


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def generate(directory):
    report = build_report(SyntheticCandles(), REFERENCE, Settings(), archive_dir=directory)
    report["dados_sinteticos"] = True
    report["prova_metricas_sinteticas"] = SYNTHETIC_FIELDS
    record_report(directory / DATABASE, report)
    save_report(report, directory)
    manifest = {"versao": 1, "dados_sinteticos": True, "referencia_utc": report["referencia_utc"],
                "arquivos_sha256": {name: digest(directory / name) for name in PAYLOADS},
                "etapas": {"coletado": True, "validado": None, "armazenado": True, "acessivel_ia": None},
                "escopo": "Amostra gerada pelo radar, sem consulta a provedores. A leitura verifica a entrega."}
    (directory / MANIFEST).write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def check(directory):
    manifest = json.loads((directory / MANIFEST).read_text(encoding="utf-8"))
    if manifest.get("dados_sinteticos") is not True or set(manifest["arquivos_sha256"]) != set(PAYLOADS):
        raise ValueError("Manifesto sintético inválido.")
    for name in PAYLOADS:
        if digest(directory / name) != manifest["arquivos_sha256"][name]:
            raise ValueError(f"SHA-256 divergente em {name}.")
    report = json.loads((directory / "radar.json").read_text(encoding="utf-8"))
    with gzip.open(directory / ARCHIVE, "rt", encoding="utf-8") as stream:
        archive = json.load(stream)
    if {manifest["referencia_utc"], report["referencia_utc"], archive["referencia_utc"]} != {report["referencia_utc"]}:
        raise ValueError("Referências incompatíveis entre os arquivos.")
    metrics = report["prova_metricas_sinteticas"]
    if report.get("dados_sinteticos") is not True or metrics != SYNTHETIC_FIELDS:
        raise ValueError("Dados de teste inesperados.")
    market = archive["mercados"][SYNTHETIC_MARKET]["periodos"]["1h"]["candles"]
    closed, live = market[-2:]
    if not closed["fechado"] or live["fechado"] or closed["fim_exclusivo_utc"] != live["inicio_utc"]:
        raise ValueError("Prova incapaz de reconstituir os dois últimos candles.")
    if (len(market) < 100 or closed["rsi14"] is None or closed["macd_sinal"] is None
            or closed["cvd_base"] is None or live["rsi14"] is None):
        raise ValueError("Séries ou indicadores com cobertura insuficiente.")
    with closing(sqlite3.connect((directory / DATABASE).resolve().as_uri() + "?mode=ro", uri=True)) as db:
        if db.execute("PRAGMA quick_check").fetchone() != ("ok",):
            raise ValueError("Falha de integridade SQLite.")
        snapshots = [json.loads(zlib.decompress(row[0])) for row in db.execute("SELECT dados FROM snapshots")]
    technical = next((row for row in snapshots if "mercados" in row), {})
    spot = technical.get("mercados", {}).get(SYNTHETIC_MARKET, {}).get("1h", {})
    if spot.get("preco") != closed["fechamento"] or spot.get("fim_utc") != closed["fim_exclusivo_utc"]:
        raise ValueError("SQLite diverge do arquivo OHLCV.")
    return {"estado": "VERIFICADO PELO LEITOR", "dados_sinteticos": True, "referencia_utc": manifest["referencia_utc"],
            "fechados_1h": len(market) - 1, "snapshots_sqlite": len(snapshots),
            "fechamento_sintetico": closed["fechamento"], "rsi14_sintetico": closed["rsi14"],
            "variacao_oi_sintetico_pct": round(100 * (metrics["oi_atual"] / metrics["oi_anterior"] - 1), 6),
            "campos_sinteticos_lidos": sorted(metrics), "arquivos_sha256": manifest["arquivos_sha256"],
            "etapas": {"coletado": True, "validado": True, "armazenado": True, "acessivel_ao_leitor": True}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("acao", choices=("gerar", "verificar"))
    parser.add_argument("diretorio", type=Path)
    args = parser.parse_args()
    if args.acao == "gerar":
        generate(args.diretorio)
    else:
        print(json.dumps(check(args.diretorio), indent=2, ensure_ascii=True))


if __name__ == "__main__":
    main()
