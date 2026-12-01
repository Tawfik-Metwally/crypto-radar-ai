# Validação

## Swing spot 2.2

As coletas manuais de **21h00min39s** e **21h02min08s** em São Paulo em 30/11/2026 entregaram **40/40 séries**. Os dois `radar.json` e o artefato 2.1 passaram pelo mesmo schema. O Markdown 2.2 distinguiu preços próximos de FET e apresentou risco por zona. O primeiro ciclo recuperou a comparação técnica do SQLite sem atribuir a mudança de metodologia ao mercado. O segundo recuperou a comparação de swing 2.2 com **40 fechamentos repetidos** e nenhum candidato operacional. [Primeira coleta](https://github.com/Tawfik-Metwally/crypto-radar-ai/actions/runs/46541544599) · [Segunda coleta](https://github.com/Tawfik-Metwally/crypto-radar-ai/actions/runs/46541745617).

O reprocessamento da coleta de 20h32 usou somente candles fechados e encontrou os mesmos quatro preços de referência. A FET tinha primeira resistência a 1,05%, mas na 2.2 aparecem três faixas antes de 10% e alvo técnico no topo de `0,1544`. O estado de avaliação agressiva nesse recorte decorre das regras da nova versão. O relatório real de 21h02 não apontou candidato. [Coleta 2.1 usada como referência](https://github.com/Tawfik-Metwally/crypto-radar-ai/actions/runs/46537490006).

A validação local gerou valores Kraken para uso pessoal, dois snapshots de dominância e o estudo com cinco episódios em oito janelas deslizantes. Quatro episódios couberam nos blocos de teste da análise deslizante; três couberam na partição fixa de teste. As duas análises usam fronteiras distintas. Os 53 testes passaram com as integrações públicas e o schema. [CI do código validado](https://github.com/Tawfik-Metwally/crypto-radar-ai/actions/runs/46541545430).

## Swing spot 2.1

Em 30/11/2026 foram validadas duas coletas manuais publicadas no GitHub, às 20h20min46s e 20h21min18s em São Paulo. Ambas recuperaram 40/40 séries. Os dois relatórios 2.1 e o relatório 2.0 de referência passaram pelo mesmo JSON Schema. A segunda coleta restaurou o SQLite da primeira, comparou as assinaturas técnica e swing e contou 40 fechamentos repetidos. O banco tinha dois snapshots por assinatura. [Primeira coleta](https://github.com/Tawfik-Metwally/crypto-radar-ai/actions/runs/46535739524) · [Segunda coleta](https://github.com/Tawfik-Metwally/crypto-radar-ai/actions/runs/46535820569).

O artefato de 20h21 manteve o `ALERTA ALTISTA INICIAL` da leitura técnica de BTC. A leitura independente de swing reportou BTC em espera sem setup e ETH, PENDLE e FET em formação. FET obteve o maior score, mas nenhum ativo passou pelo conjunto de critérios de candidatura. A leitura vale para o horário do artefato.

Os 43 testes passaram localmente com validação de schema e as integrações públicas habilitadas. A CI fez a matriz Python 3.11 e 3.13. O agendamento por `schedule` é avaliado separadamente, pois as duas execuções acima usaram `workflow_dispatch`. [Execução de CI](https://github.com/Tawfik-Metwally/crypto-radar-ai/actions/runs/46535740015).

O benchmark Freqtrade verificou viabilidade do motor e indicou ausência de look-ahead nas 11 ocorrências analisadas. A amostra não é uma validação dos setups de swing. [Provas de conceito](architecture/open_source_assessment.md#provas-de-conceito-e-cobertura).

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
