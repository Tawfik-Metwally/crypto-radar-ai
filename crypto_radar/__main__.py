import argparse
import json
import logging
import math
import sqlite3
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

from .analysis import Settings, closed_tail, rsi_wilder
from .derivatives import collect_derivatives
from .history import record_report
from .kraken import collect_kraken
from .market import MARKETS, PERIODS, MarketData, MarketError, floor_period, timestamp, utc_text
from .replay import replay
from .report import build_report, consolidate, derivatives_status, module_quality, save_report
from .swing import SWING_MARKETS

LOG = logging.getLogger("crypto_radar")


def utc_argument(value):
    try:
        stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if stamp.utcoffset() == timedelta(0) and stamp.microsecond == 0:
            return int(stamp.timestamp())
    except (ValueError, OverflowError, OSError):
        pass
    raise argparse.ArgumentTypeError("Use um horário UTC de segundo inteiro, por exemplo 2026-01-01T12:00:00Z")


def comparison(args, client, settings, now):
    seconds = PERIODS[args.periodo]
    start = args.inicio_utc
    end = start + seconds
    if start != floor_period(start, seconds) or end > now:
        raise ValueError("Informe a abertura UTC alinhada de um candle já fechado.")
    for value, label, minimum, maximum in (
        (args.rsi_tv, "RSI do TradingView", 0, 100),
        (args.fechamento_tv, "fechamento do TradingView", 0, math.inf),
        (args.tolerancia_rsi, "tolerância de RSI", 0, math.inf),
        (args.tolerancia_preco, "tolerância de preço", 0, math.inf),
    ):
        if not math.isfinite(value) or not minimum <= value <= maximum:
            raise ValueError(f"Valor inválido para {label}.")
    if args.fechamento_tv == 0:
        raise ValueError("O fechamento do TradingView deve ser positivo.")
    candles = closed_tail(client.candles(args.mercado, args.periodo, settings.historico, end, include_open=False))
    if not candles or candles[-1].start != start or len(candles) < settings.minimo_rsi:
        raise MarketError("Candle solicitado ausente ou histórico contínuo insuficiente para validar o RSI14.")
    api_close = candles[-1].close
    api_rsi = rsi_wilder([candle.close for candle in candles])[-1]
    delta_price = abs(api_close - args.fechamento_tv)
    delta_rsi = abs(api_rsi - args.rsi_tv)
    price_matches = delta_price <= args.tolerancia_preco
    matches = price_matches and delta_rsi <= args.tolerancia_rsi
    outcome = "compatível" if matches else "divergência de RSI" if price_matches else "divergência de fechamento"
    print(json.dumps({"mercado": args.mercado, "periodo": args.periodo,
                      "inicio_utc": utc_text(start), "fim_exclusivo_utc": utc_text(end),
                      "fechamento_api": api_close, "fechamento_tradingview": args.fechamento_tv,
                      "rsi14_api": api_rsi, "rsi14_tradingview": args.rsi_tv,
                      "diferenca_preco": delta_price, "diferenca_rsi": delta_rsi,
                      "tolerancia_preco": args.tolerancia_preco, "tolerancia_rsi": args.tolerancia_rsi,
                      "fechados_consecutivos": len(candles), "resultado": outcome}, ensure_ascii=False, indent=2))
    return 0 if matches else 1


def read_positions(path, now):
    positions = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(positions, dict) or not set(positions).issubset(SWING_MARKETS):
        raise ValueError("Use um objeto com BTC, ETH, PENDLE ou FET em --posicoes.")
    for asset, row in positions.items():
        if not isinstance(row, dict) or not {"preco_entrada", "entrada_utc"}.issubset(row):
            raise ValueError(f"Informe preco_entrada e entrada_utc em {asset}.")
        price = row["preco_entrada"]
        if type(price) not in (int, float) or not math.isfinite(price) or price <= 0:
            raise ValueError(f"Preço de entrada inválido em {asset}.")
        if not isinstance(row["entrada_utc"], str) or not 0 < timestamp(row["entrada_utc"]) <= now:
            raise ValueError(f"Data de entrada inválida em {asset}.")
    return positions


def parser():
    cli = argparse.ArgumentParser(description="Radar cripto com dados públicos de mercado.")
    cli.add_argument("--config", type=Path, help="Arquivo JSON opcional com parâmetros do radar")
    cli.add_argument("--verbose", action="store_true", help="Ativa logs de depuração")
    commands = cli.add_subparsers(dest="command", required=True)
    report = commands.add_parser("relatorio", help="Gera radar JSON e Markdown")
    report.add_argument("--saida", type=Path, default=Path("relatorios"))
    report.add_argument("--incluir-ohlcv", action="store_true", help="Inclui as séries OHLCV no JSON")
    report.add_argument("--exigir-dados", action="store_true", help="Retorna erro se faltar um fechamento principal")
    report.add_argument("--historico", type=Path, help="Caminho do SQLite persistente (padrão: na pasta de saída)")
    report.add_argument("--historico-retencao-dias", type=int, help="Limita a retenção do SQLite quando definido")
    report.add_argument("--derivativos", nargs="?", const="binance", choices=("binance", "kraken"),
                        help="Consulta dados de perpétuos. Sem argumento, seleciona Binance.")
    report.add_argument("--somente-status-derivativos", action="store_true",
                        help="Publica a cobertura dos derivativos, sem reproduzir os valores do provedor.")
    report.add_argument("--posicoes", type=Path, help="Arquivo local com posições hipotéticas ou informadas")

    compare = commands.add_parser("validar-rsi", help="Compara um candle fechado com valores observados no TradingView")
    compare.add_argument("--mercado", choices=MARKETS, required=True)
    compare.add_argument("--periodo", choices=PERIODS, required=True)
    compare.add_argument("--inicio-utc", type=utc_argument, required=True)
    compare.add_argument("--rsi-tv", type=float, required=True)
    compare.add_argument("--fechamento-tv", type=float, required=True)
    compare.add_argument("--tolerancia-rsi", type=float, default=0.02)
    compare.add_argument("--tolerancia-preco", type=float, default=0.005000001)

    historical = commands.add_parser("replay", help="Reproduz os estados de 1h com um radar.json com OHLCV")
    historical.add_argument("--entrada", type=Path, required=True)
    historical.add_argument("--inicio-utc", type=utc_argument, required=True, help="Primeiro fechamento de 1h a avaliar")
    historical.add_argument("--fim-utc", type=utc_argument, required=True, help="Último fechamento de 1h a avaliar")
    historical.add_argument("--saida", type=Path, default=Path("relatorios/replay.json"))
    return cli


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    args = parser().parse_args()
    logging.Formatter.converter = time.gmtime
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(asctime)sZ %(levelname)s %(message)s", datefmt="%Y-%m-%dT%H:%M:%S")
    try:
        config = json.loads(args.config.read_text(encoding="utf-8")) if args.config else {}
        if args.command == "replay":
            export = json.loads(args.entrada.read_text(encoding="utf-8"))
            try:
                result = replay(export, args.inicio_utc, args.fim_utc, config if args.config else None)
            except KeyError as error:
                raise ValueError("Use um radar.json gerado com --incluir-ohlcv e dados Bitstamp de 1h e 4h.") from error
            args.saida.parent.mkdir(parents=True, exist_ok=True)
            args.saida.write_text(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
            LOG.info("Replay com %s/%s fechamentos. Resultado em %s.", result["fechamentos_observados"],
                     result["fechamentos_esperados"], args.saida)
            return int(result["estado"] != "CONFIRMADO")
        settings = Settings(**config)
        client = MarketData()
        as_of = int(time.time())
        if args.command == "validar-rsi":
            return comparison(args, client, settings, as_of)
        if args.historico_retencao_dias is not None and args.historico_retencao_dias < 1:
            raise ValueError("--historico-retencao-dias precisa ser positivo.")
        positions = read_positions(args.posicoes, as_of) if args.posicoes else None
        report = build_report(client, as_of, settings, args.incluir_ohlcv, positions)
        if args.derivativos:
            derivatives = collect_kraken(as_of) if args.derivativos == "kraken" else collect_derivatives(settings, as_of)
            LOG.info("Derivativos %s. Estado da coleta %s.", args.derivativos, derivatives["estado"])
            report["derivativos"] = derivatives_status(derivatives) if args.somente_status_derivativos else derivatives
        try:
            report["comparacao"] = record_report(args.historico or args.saida / "historico.sqlite3", report,
                                                  args.historico_retencao_dias)
        except (OSError, sqlite3.Error, ValueError) as error:
            LOG.warning("Histórico indisponível: %s", error)
            report["comparacao"] = {"estado": "FONTE INDISPONÍVEL", "explicacao": "Falha ao abrir ou gravar o histórico."}
        report["qualidade"] = module_quality(report)
        report["sintese"] = consolidate(report)
        save_report(report, args.saida)
        coverage = report["cobertura"]
        LOG.info("%s/%s fechamentos atualizados. Relatórios em %s.",
                 coverage["atualizados"], coverage["esperados"], args.saida)
        primary = report["cobertura_modulos"]["tecnico_principal"]
        return int(args.exigir_dados and primary["atualizados"] != primary["esperados"])
    except (MarketError, OSError, ValueError, TypeError) as error:
        LOG.error("%s", error)
        return 2


if __name__ == "__main__":
    sys.exit(main())
