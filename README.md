# Crypto Radar AI

Radar técnico em Python para acompanhar o BTC de referência e medir a força relativa de ETH, PENDLE e FET. Os cálculos são determinísticos. O radar consulta APIs públicas de mercado e gera relatórios em português para leitura humana ou análise posterior no ChatGPT. A execução usa apenas a biblioteca padrão do Python.

A camada de [swing spot](docs/SWING_SPOT.md) acrescenta regimes por horizonte, setups dos quatro ativos, ranking explicável e cenários condicionais. A [revisão da 2.2](docs/REVISAO_2_2.md) documenta caminho até alvos, risco por entrada, dominância local e estudo de repiques. A [revisão Open Source First](docs/architecture/open_source_assessment.md) explica as escolhas de reuso.

O [guia de coleta para IA](docs/COLETA_PARA_IA.md) documenta o arquivo histórico compactado, a leitura de candles em formação, os retestes de 15min, 1h e 4h, os ciclos mensais e o acesso a cada fonte.

A [prova de entrega privada](docs/ENTREGA_PRIVADA.md) documenta a leitura dos artefatos sintéticos, a validação da Coinalyze e as alternativas por indicador. Consulte a [matriz de permissões](docs/PERMISSOES_DADOS.md) antes de habilitar entrega de valores reais.

## Executar

Use Python 3.11 ou superior e execute os comandos na raiz do repositório.

```sh
python -m crypto_radar relatorio
python -m crypto_radar --config config.exemplo.json relatorio --incluir-ohlcv --exigir-dados
python -m crypto_radar relatorio --derivativos
python -m crypto_radar relatorio --derivativos kraken
python -m crypto_radar relatorio --dominancia
python -m crypto_radar relatorio --exportar-series --derivativos kraken --dominancia
python -m crypto_radar baixar-relatorio
python -m crypto_radar pulso
python -m crypto_radar repiques --dias 900 --corte-utc 2026-02-01T00:00:00Z
python -m crypto_radar relatorio --estudo-repiques relatorios/estudo-repiques.json
```

- `relatorios/radar.md` resume o estado do BTC, as métricas por período e as lacunas.
- `relatorios/radar.json` inclui a proveniência, a configuração, o OHLCV dos últimos candles fechados e em formação, os pivôs, os horários e os motivos de ausência. `--incluir-ohlcv` acrescenta a série recuperada por mercado e período.
- `--exigir-dados` retorna código 1 quando falta um dos 25 fechamentos de 1h a 1w e ainda grava o relatório parcial. Cobertura intradiária e de derivativos aparece separadamente. Erros de configuração, consulta de comparação ou gravação retornam código 2. Os logs usam UTC. Para diagnósticos adicionais, use `--verbose` antes de `relatorio`.
- Para ajustar os parâmetros, copie `config.exemplo.json` para `config.local.json` e passe `--config config.local.json` antes de `relatorio`.
- `--derivativos` acrescenta funding, OI e CVD dos perpétuos Binance USDⓈ-M. `--derivativos kraken` usa o feed público da Kraken para os perpétuos de BTC, ETH, PENDLE e FET e acrescenta funding previsto e volume de liquidações. O CVD Binance Spot já está na coleta padrão.
- `relatorios/historico.sqlite3` viabiliza a comparação com a coleta local anterior. Use `--historico` para manter a mesma base ao variar a pasta de saída.
- `sintese` consolida as evidências do cenário e aponta quais dados ainda faltam. Veja [arquitetura](docs/ARCHITECTURE.md), [indicadores](docs/INDICATOR_METHODOLOGY.md), [regras dos sinais](docs/SIGNAL_RULES.md), [fontes](docs/DATA_SOURCES.md), [validação e replay](docs/VALIDATION.md) e [status por fase](docs/PROJECT_STATUS.md).
- `swing_trade`, `rotacao_mercado` e `cenarios_btc` trazem a leitura adicional de swing. `schemas/radar.schema.json` valida o novo contrato, incluindo relatórios anteriores da versão de arquivo 1.
- `--dominancia` habilita o snapshot CoinGecko e o histórico SQLite de uso local. O relatório público segue separado. A chave Demo opcional vai em `COINGECKO_DEMO_API_KEY`.
- `--exportar-series` grava o histórico local `relatorios/market_data.json.gz` e seu manifesto com cobertura, qualidade e SHA-256. O JSON descompactado segue `schemas/market_data.schema.json`. O workflow distribui o manifesto e o relatório resumido.

## Mercados e metodologia

| Fonte | Mercado | Períodos |
| --- | --- | --- |
| Bitstamp | `BITSTAMP:BTCUSD` | `5m`, `15m`, `30m`, `1h`, `2h`, `4h`, `1d` nativos, `1w` e `1M` agregados de candles diários |
| Binance Spot | `BINANCE:BTCUSDT`, `BINANCE:ETHUSDT`, `BINANCE:PENDLEUSDT`, `BINANCE:FETUSDT` | `5m`, `15m`, `30m`, `1h`, `2h`, `4h`, `1d`, `1w`, `1M` nativos |

- O início e o fim exclusivo de cada candle ficam em UTC. Semanas começam segunda-feira e meses no primeiro dia às 00:00 UTC. Uma semana ou um mês agregado e fechado exige todos os dias consecutivos. O OHLCV provisório alimenta o bloco intrabar. A classificação central usa candles fechados.
- O RSI14 usa o preço de fechamento e RMA de Wilder com `α = 1/14`. A primeira média usa a SMA das 14 primeiras variações. A coleta pede 250 candles fechados por padrão. O relatório usa uma janela configurável de 100 fechamentos consecutivos. O RSI mensal indica quando foi possível calculá-lo com um aquecimento menor. Séries planas retornam 100 quando a perda média é zero.
- O volume relativo divide o volume do candle fechado pela média dos 20 candles fechados anteriores. A força relativa divide o fechamento da altcoin pelo fechamento de `BINANCE:BTCUSDT` e informa a variação percentual dessa razão em 12 períodos. O cálculo exige timestamps e janelas contínuas coincidentes nas duas séries.
- Um pivô precisa superar os dois vizinhos de cada lado para um topo, ou ficar abaixo deles para um fundo. A heurística projeta linhas pelos dois topos descendentes e pelos dois fundos ascendentes mais recentes da janela dos últimos 60 candles anteriores ao candle avaliado. As linhas precisam convergir e ainda manter a superior acima da inferior. O relatório informa a posição do fechamento em relação às linhas projetadas.
- Quando a API falha ou o fechamento esperado está atrasado, o relatório registra o motivo e deixa os indicadores correspondentes vazios. Lacunas interrompem a janela de cálculo. A Binance pode retornar histórico semanal curto para mercados listados mais recentemente.

Fontes oficiais [Bitstamp OHLC](https://www.bitstamp.net/api/#tag/Market-info/operation/GetOHLCData), [Binance Spot](https://developers.binance.com/en/docs/catalog/core-trading-spot-trading/api/rest-api/market) e [RSI no TradingView](https://www.tradingview.com/support/solutions/43000502338-relative-strength-index-rsi/).

## Estados do BTC/USD

As regras são avaliadas em ordem de prioridade com o último fechamento Bitstamp de 1h. A confirmação também usa o último fechamento Bitstamp de 4h. As faixas em USD pertencem à configuração inicial da tese, com resistência em 61.000, suporte em 58.500–58.800 e invalidação em 55.000. Os estados classificam a leitura atual a cada execução.

O exemplo usa `modo_niveis: "fixo"` para preservar essa tese. O modo `dinamico` usa pivôs e ATR anteriores ao candle avaliado. [Regras de níveis e invalidação](docs/SIGNAL_RULES.md#níveis).

| Estado | Critério padrão |
| --- | --- |
| **ESPERA** | Fechamento de 1h ausente ou atrasado, lacuna que impede avaliar o RSI, preço dentro da faixa de suporte ou nenhum gatilho atingido. |
| **SETUP INVALIDADO** | Fechamento de 1h abaixo de 55.000 USD. |
| **ALERTA BAIXISTA** | Fechamento de 1h abaixo de 58.500 USD ou abaixo da linha inferior do triângulo detectado. |
| **ALERTA ALTISTA INICIAL** | Fechamento acima da faixa de suporte e RSI14 cruzando 50, rompimento da linha superior com RSI14 a partir de 50 ou rompimento de 61.000 USD que ainda aguarda confirmação. |
| **SETUP ALTISTA CONFIRMADO** | Fechamentos de 1h e 4h acima de 61.000 USD, com fechamento acima da linha superior de 1h quando houver triângulo, RSI14 de 1h ≥ 55, RSI14 de 4h ≥ 50 e volume relativo de 1h ≥ 1,2. |

## Conferir um fechamento com o TradingView

1. Abra `BITSTAMP:BTCUSD` em candles convencionais de `1h`, configure o fuso UTC e adicione o RSI integrado com comprimento 14 e fonte `Close`. Leia a série principal `RSI` na Janela de Dados.
2. Selecione um candle já fechado. Anote o horário UTC de **abertura**, o fechamento e o RSI exibido. Compare períodos maiores ou outros símbolos repetindo o procedimento com o mesmo mercado.
3. Passe os três valores observados. As variáveis abaixo representam valores a preencher, com ponto como separador decimal.

```sh
python -m crypto_radar validar-rsi --mercado BITSTAMP:BTCUSD --periodo 1h --inicio-utc "$CANDLE_UTC" --fechamento-tv "$FECHAMENTO_TV" --rsi-tv "$RSI_TV"
```

O comando baixa o histórico até o candle escolhido e verifica primeiro se os fechamentos conferem. A tolerância padrão é 0,02 ponto para RSI e aproximadamente 0,005 unidade de preço, adequada a uma cotação exibida com dois decimais. Se a interface exibir BTC/USD em dólares inteiros, passe `--tolerancia-preco 0.5` ou ajuste a precisão da série na interface. Para símbolos que exigem mais casas, informe `--tolerancia-preco` compatível com a precisão exibida. Uma divergência retorna código 1. Assim a conferência permanece reproduzível depois da coleta original.

### Validação inicial

Em 30/11/2026, dois candles fechados de `BITSTAMP:BTCUSD` em `1h` foram conferidos no TradingView Desktop com RSI14 sobre o fechamento. O radar usou 250 candles fechados e consecutivos em cada comparação. Os preços abaixo refletem a precisão exibida pelo gráfico.

| Abertura UTC | Fim exclusivo UTC | Fechamento API / TradingView (USD) | RSI do radar | RSI TradingView |
| --- | --- | --- | --- | --- |
| 11:00 | 12:00 | 59.304,29 / 59.304 | 43,86860 | 43,87 |
| 12:00 | 13:00 | 59.540,62 / 59.541 | 47,59679 | 47,60 |

A execução manual em nuvem recuperou os 25 fechamentos esperados e gerou os dois formatos. A comparação visual de RSI desta rodada cobre os dois candles acima. [Execução de coleta no GitHub Actions](https://github.com/Tawfik-Metwally/crypto-radar-ai/actions/runs/46432032382).

## Testes

```sh
python -m unittest discover -s tests -v
```

Os testes unitários cobrem seed e suavização do RSI, limites UTC, agregação com lacunas, força sincronizada, estados e geração de relatórios. As integrações opt-in verificam os últimos fechamentos dos 45 conjuntos e as fontes de funding, OI e CVD Futures.

```sh
RUN_LIVE_TESTS=1 RUN_LIVE_FUTURES=1 python -m unittest discover -s tests -p test_live.py -v
```

Em PowerShell, defina `$env:RUN_LIVE_TESTS = '1'` e `$env:RUN_LIVE_FUTURES = '1'` antes do comando e remova as variáveis ao terminar.

## GitHub Actions e ChatGPT

- O workflow **CI** executa os testes offline no Python 3.11 e 3.13. O workflow **Coleta do radar** admite execução manual e anexa os dois relatórios ao resultado, com retenção de sete dias. A coleta informa falha em caso de cobertura parcial e preserva os arquivos para diagnóstico.
- Para testar Futures no executor do GitHub, marque **Incluir funding, open interest e CVD Futures** ao clicar em **Run workflow** e selecione a fonte. A Kraken é a opção padrão. A Binance Futures retornou HTTP 451 no runner hospedado testado. Com a Kraken, o artefato do repositório público informa a cobertura da fonte. Para obter os valores completos para uso pessoal, execute `python -m crypto_radar relatorio --derivativos kraken` ou use um executor com saída de acesso restrito. [Avisos de uso da API Kraken](https://docs-legacy.kraken.com/api/docs/guides/global-intro/#notices).
- O GitHub restaura o SQLite compacto de uma execução recente e publica o histórico de comparação com retenção de sete dias. A coleta local mantém sua própria base.
- A coleta recorrente está prevista para o minuto 01 de cada hora UTC, após o fechamento do candle de 1h. O job agendado depende de `RADAR_SCHEDULE_ENABLED=true`. `RADAR_DERIVATIVOS_ENABLED=false` desativa a consulta de perpétuos agendada. `RADAR_DERIVATIVOS_SOURCE` seleciona a fonte do agendamento, com `kraken` como padrão. A tarefa de análise deve conferir que o candle de 1h encerrou na hora esperada. Eventos agendados do GitHub podem atrasar ou ser descartados. [Documentação de agendamento do GitHub](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule).
- A leitura sob demanda pelo GitHub foi verificada no Codex. O conector localizou e baixou o artefato da execução manual. Em outro chat, a recuperação depende das operações e permissões do conector disponível. Também é possível anexar o JSON baixado da execução. Um fluxo via Gmail acrescentaria um canal de entrega e permissões de leitura em uma caixa de e-mail.

Licença [MIT](LICENSE).
