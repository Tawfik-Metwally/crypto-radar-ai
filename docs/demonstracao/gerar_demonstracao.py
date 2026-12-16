"""Gera a demonstração offline do radar com dados sintéticos e corte fixo.

Executar na raiz do repositório:

    python docs/demonstracao/gerar_demonstracao.py

Nenhuma API é consultada. As séries são fictícias, geradas por uma função
determinística do tempo, e passam pelo mesmo caminho do comando `relatorio`
(build_report, histórico SQLite temporário, qualidade, síntese e exportação).
Os resultados não descrevem nenhum mercado real.

Saídas versionadas: radar-exemplo.md (radar.md com uma nota de dados sintéticos
no topo) e radar-exemplo.json (seções selecionadas do radar.json, sem
alteração). O relatório completo fica em relatorios/demonstracao/.
"""

import hashlib
import json
import math
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from crypto_radar.analysis import Settings  # noqa: E402
from crypto_radar.history import record_report  # noqa: E402
from crypto_radar.market import MONTH, PERIODS, Candle, MarketError, floor_period, period_boundary, timestamp  # noqa: E402
from crypto_radar.report import build_report, consolidate, module_quality  # noqa: E402
from crypto_radar.report_export import save_report  # noqa: E402
from crypto_radar.storage import write_bytes, write_json  # noqa: E402

AS_OF = timestamp("2026-12-01T12:00:00Z")
OUTPUT = ROOT / "docs" / "demonstracao"
FULL = ROOT / "relatorios" / "demonstracao"  # Ignorado pelo Git.
CONFIG = ROOT / "config.demo.json"
BANNER = ("> **Dados sintéticos.** Saída do motor gerada por `docs/demonstracao/gerar_demonstracao.py` "
          "com séries fictícias e corte fixo. Não descreve nenhum mercado real; o score é descritivo, "
          "não uma probabilidade de lucro. Esta nota é o único acréscimo ao `radar.md` gerado.\n\n")
# Seções do radar.json copiadas sem alteração para o recorte versionado.
EXCERPT_KEYS = ("versao", "versao_algoritmo", "referencia_utc", "versoes_metodologia", "cobertura",
                "cobertura_modulos", "radar_btc", "swing_trade", "qualidade", "comparacao")

# Preço base fictício, deriva anual e semente de cada série sintética.
SERIES = {
    "BITSTAMP:BTCUSD": (80000.0, 0.10, "btc"),
    "BINANCE:BTCUSDT": (80040.0, 0.10, "btc"),
    "BINANCE:ETHUSDT": (3000.0, 0.18, "eth"),
    "BINANCE:PENDLEUSDT": (4.0, 0.05, "pendle"),
    "BINANCE:FETUSDT": (1.2, -0.08, "fet"),
}
YEAR = 365 * 86400
NOISE_SCALES = ((3600, 0.004), (6 * 3600, 0.010), (86400, 0.025), (7 * 86400, 0.06), (30 * 86400, 0.12))


def _unit(seed, scale, index):
    digest = hashlib.sha256(f"{seed}:{scale}:{index}".encode()).digest()
    return int.from_bytes(digest[:8], "big") / 2 ** 64 * 2 - 1


def _noise(seed, stamp):
    total = 0.0
    for scale, amplitude in NOISE_SCALES:
        index, rest = divmod(stamp, scale)
        weight = rest / scale
        total += amplitude * ((1 - weight) * _unit(seed, scale, index) + weight * _unit(seed, scale, index + 1))
    return total


def price(market, stamp):
    base, drift, seed = SERIES[market]
    years = (stamp - AS_OF) / YEAR
    cycle = 0.15 * math.sin(2 * math.pi * stamp / (90 * 86400)) + 0.05 * math.sin(2 * math.pi * stamp / (9 * 86400))
    return base * math.exp(drift * years + cycle + _noise(seed, stamp))


def candle(market, start, end, closed, last):
    seed = SERIES[market][2]
    step = max((last - start) // 6, 1)
    samples = [price(market, stamp) for stamp in range(start, last, step)] + [price(market, last)]
    opened, close = samples[0], samples[-1]
    spread = 1 + 0.0015 * (1 + abs(_unit(seed, "range", start)))
    high, low = max(samples) * spread, min(samples) / spread
    hours = (last - start) / 3600
    change = close / opened - 1
    volume = 40 * hours * (1 + 0.5 * abs(_unit(seed, "volume", start)) + 20 * abs(change)) * 80000 / SERIES[market][0]
    buy_share = min(max(0.5 + 3 * change + 0.05 * _unit(seed, "flow", start), 0.05), 0.95)
    return Candle(start, end, opened, high, low, close, volume, closed, volume_quote=volume * close,
                  taker_buy_base=volume * buy_share, taker_buy_quote=volume * buy_share * close,
                  trades=int(hours * 900) + 1, taker_buy_trades=int(hours * 900 * buy_share))


class SyntheticMarket:
    """Implementa a interface CandleSource do motor com séries fictícias."""

    def candles(self, market, period, history, as_of, include_open=True):
        if market not in SERIES:
            raise MarketError(f"Mercado sem série sintética: {market}")
        if period == MONTH:
            bounds = [period_boundary(as_of, MONTH, offset) for offset in range(-history, 1)]
            current, following = bounds[-1], period_boundary(as_of, MONTH, 1)
        else:
            seconds = PERIODS[period]
            current = floor_period(as_of, seconds)
            following = current + seconds
            bounds = [current - offset * seconds for offset in range(history, -1, -1)]
        result = [candle(market, start, end, True, end) for start, end in zip(bounds, bounds[1:])]
        if include_open and as_of > current:
            result.append(candle(market, current, following, False, as_of))
        return result


def main():
    settings = Settings(**json.loads(CONFIG.read_text(encoding="utf-8")))
    report = build_report(SyntheticMarket(), AS_OF, settings)
    with tempfile.TemporaryDirectory() as scratch:
        report["comparacao"] = record_report(Path(scratch) / "historico.sqlite3", report, None)
    report["qualidade"] = module_quality(report)
    report["sintese"] = consolidate(report)
    FULL.mkdir(parents=True, exist_ok=True)
    save_report(report, FULL)
    write_bytes(OUTPUT / "radar-exemplo.md", BANNER.encode("utf-8") + (FULL / "radar.md").read_bytes())
    full = json.loads((FULL / "radar.json").read_text(encoding="utf-8"))
    excerpt = {key: full[key] for key in EXCERPT_KEYS}
    excerpt["swing_trade"] = {key: value for key, value in full["swing_trade"].items() if key != "ativos"}
    write_json(OUTPUT / "radar-exemplo.json", excerpt)
    coverage = report["cobertura"]
    print(f"Demonstração sintética com {coverage['atualizados']}/{coverage['esperados']} fechamentos.")
    print(f"Recorte em {OUTPUT}; relatório completo em {FULL}.")


if __name__ == "__main__":
    main()
