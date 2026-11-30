# Experimentos de reuso

Execute os comandos na raiz do projeto. A prova de fontes salva só metadados das amostras em `relatorios/`. Testa arquivos com limite de tamanho e checksum. Consulte as condições de uso em [revisão Open Source First](../../docs/architecture/open_source_assessment.md).

```sh
python experiments/open_source/probe_sources.py

python experiments/open_source/freqtrade_input.py --saida relatorios/freqtrade/data/binance/BTC_USDT-1d.json

uv run --no-project --python 3.12 --with freqtrade==2026.11 freqtrade backtesting --config experiments/open_source/freqtrade.sample.json --userdir relatorios/freqtrade --strategy-path experiments/open_source --strategy RadarBenchmark --timerange 20260620-20261130 --cache none --export none

uv run --no-project --python 3.12 --with freqtrade==2026.11 freqtrade lookahead-analysis --config experiments/open_source/freqtrade.sample.json --userdir relatorios/freqtrade --strategy-path experiments/open_source --strategy RadarBenchmark --timerange 20260620-20261130 --minimum-trade-amount 3 --targeted-trade-amount 11
```

O benchmark spot usa cruzamento da SMA20, stop fixo ilustrativo e taxa simulada de 0,1% para verificar execução e auditoria temporal do motor. Os resultados desta amostra curta não validam o radar de swing.
