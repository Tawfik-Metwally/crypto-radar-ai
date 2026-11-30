# Validação

## Como repetir

```sh
python -m unittest discover -s tests -v
RUN_LIVE_TESTS=1 RUN_LIVE_FUTURES=1 python -m unittest discover -s tests -p test_live.py -v
python -m crypto_radar relatorio --derivativos --incluir-ohlcv --exigir-dados
```

Em PowerShell, defina `RUN_LIVE_TESTS` e `RUN_LIVE_FUTURES` em `$env:` antes do comando e remova as variáveis ao terminar. A integração Spot verifica alinhamento e frescor dos 40 pares de mercado e período. A integração de derivativos verifica funding, OI e CVD nos quatro perpétuos. A CI padrão usa os testes offline. Os testes sintéticos cobrem ausência de fonte, lacunas, invalidação de divergências, fechamento posterior para retestes e separação dos dados futuros no replay.

## Execuções de referência da evolução

- Em 30/11/2026, a validação local às 18h10 em São Paulo registrou 40/40 fechamentos atualizados. BTCUSDT, ETHUSDT, PENDLEUSDT e FETUSDT reportaram funding, OI atual e CVD Futures com dados válidos. Essa medição verifica coleta, integridade e cobertura no ambiente de desenvolvimento.
- Em 30/11/2026, a coleta manual no GitHub às 18h17 em São Paulo entregou 40/40 fechamentos e o candle Bitstamp de 1h encerrado às 18h00 locais. O executor recebeu HTTP 451 do endpoint Binance Futures, e o JSON publicou `FONTE INDISPONÍVEL` para esse módulo. A CI passou em Python 3.11 e 3.13. [Coleta manual e artefato](https://github.com/Tawfik-Metwally/crypto-radar-ai/actions/runs/46515062911). [CI](https://github.com/Tawfik-Metwally/crypto-radar-ai/actions/runs/46515024923).
- O replay de 24/11/2026 às 00h UTC a 29/11/2026 às 20h UTC reproduziu 141/141 fechamentos e encontrou 12 transições dos estados direcionais. Serve como teste de processamento do histórico. A amostra é curta e não foi separada para validação estatística fora da amostra.
- A validação anterior com o TradingView conferiu dois fechamentos de 1h da Bitstamp. O cálculo de RSI14 permanece o mesmo. Os novos períodos, padrões e métricas não foram confrontados com o TradingView nesta evolução. [Valores e procedimento de conferência](../README.md#conferir-um-fechamento-com-o-tradingview).

## Replay reprodutível

```sh
python -m crypto_radar replay --entrada relatorios/radar.json --inicio-utc "$INICIO_UTC" --fim-utc "$FIM_UTC"
```

Use o JSON gerado com `--incluir-ohlcv`. Os limites selecionam fechamentos de 1h e são inclusivos. Reserve candles anteriores para aquecer os indicadores e posteriores para medir os horizontes. O replay calcula cada estado com dados disponíveis até aquele fechamento, aplica a configuração exportada por padrão e conta transições em candles consecutivos. A avaliação do resultado usa dados posteriores da mesma exportação. Se faltarem candles nessa janela, o horizonte fica vazio.

As métricas incluem retorno da Bitstamp, retorno na direção do sinal e as excursões favorável e adversa no horizonte. Usam o fechamento do sinal como referência de preço. Descrevem movimento observado e não simulam execução, custos ou slippage. Para medir capacidade preditiva, separe desenvolvimento, calibração e validação cronologicamente, compare contra um baseline e observe a cobertura por regime.
