# Auditoria e refatoração do Crypto Radar AI

O repositório público contém o motor. O repositório privado fixa o SHA do motor e guarda a configuração, as decisões, o checkpoint e os artefatos autorizados. A coleta começa em **Actions → Coleta privada do radar → Run workflow**. Ao terminar, informe ao chat de análise o link da execução. [Workflow privado](https://github.com/Tawfik-Metwally/crypto-radar-data/actions/workflows/kraken-privado.yml).

## Auditoria do motor

| Responsabilidade | Módulos e decisão |
|---|---|
| Orquestração | `__main__` preserva a CLI. `report` compõe o relatório operacional. `private_delivery` recebe o coletor Spot e a função da carteira. O script privado fornece as revisões, o segredo Coinalyze e os caminhos. |
| Provedores e normalização | `market` concentra o contrato `CandleSource`, o calendário UTC e a validação OHLCV. `derivatives`, `kraken` e `coinalyze` mantêm os contratos nativos. `providers` contém as fronteiras novas de I/O para CryptoDataDownload, Coin Metrics, funding, contexto e preços de simulação. |
| Indicadores e fluxo | `indicators`, `series`, `strength`, `beta`, `flow` e `price_volume` mantêm aquecimento, distinção intrabar, unidades e alinhamento. `parity` cruza candles do arquivo e da operação sobre o mesmo intervalo. |
| Estrutura e análise | `structure`, `divergence`, `rebounds`, `analysis` e `swing` geram pivôs confirmados e eventos. `checklist`, `rotation`, `dominance` e `dominance_basket` descrevem regimes. `operational`, `replay` e `trade_path` avaliam regras e trajetórias na janela observável. |
| Derivativos | `coinalyze_aggregate` separa as regras puras da aquisição. A variação de OI usa a mesma seleção de exchanges nos dois extremos. `flow_comparison` exige janela UTC de 1h e volume no ativo base nos dois lados. |
| Carteira | `paper_runner` migra e carrega decisões e séries de minuto. `paper_portfolio` mantém caixa, posições e livro de decisões. `paper` fornece a regra de saída legada reaproveitada. |
| Armazenamento e exportação | `storage` escreve atomicamente. `historical_archive` produz o arquivo autorizado com frescor e gaps. `history` guarda snapshots SQLite. `report_export`, `report_quality`, `formatting`, `delivery` e `github` cuidam da apresentação, cobertura, integridade e artefatos. |

O maior ponto de complexidade continua sendo `swing_decision`. Alterações nas regras desse ponto exigem comparação de eventos por timestamp e preservação do contrato do relatório.

## Alternativas open source

| Candidato | Resultado |
|---|---|
| CCXT | Executado via Freqtrade em pesquisa. O OHLCV unificado de seis campos é adequado ao benchmark. A API nativa retém os campos de agressão necessários ao CVD Spot. [Manual CCXT](https://github.com/ccxt/ccxt/wiki/manual#ohlcv-candlestick-charts). |
| TA-Lib e pandas-ta-classic | TA-Lib foi referência independente em 155 observações após 250 candles de aquecimento. Os erros máximos foram 2,49 × 10⁻¹⁴ no RSI, 9,33 × 10⁻⁷ no ATR e 2,91 × 10⁻¹¹ no MACD. O motor mantém o contrato do RSI Wilder e o tratamento próprio de aquecimento e gaps. pandas-ta-classic introduziria um modelo DataFrame para o caminho operacional. [TA-Lib](https://github.com/TA-Lib/ta-lib-python) e [pandas-ta-classic](https://github.com/xgboosted/pandas-ta-classic). |
| smartmoneyconcepts, PyIndicators e trendln | smartmoneyconcepts marca pivôs usando candles posteriores. PyIndicators também oferece swings marcados na confirmação, BOS e CHoCH. A troca exige verificar empates, invalidação, divergências e vida útil de triângulos. trendln ajusta linhas de suporte e resistência, com contrato distinto dos estados do triângulo. [smartmoneyconcepts](https://github.com/joshyattridge/smart-money-concepts), [PyIndicators](https://github.com/coding-kitties/PyIndicators) e [trendln](https://github.com/GregoryMorse/trendln). |
| Freqtrade e NautilusTrader | Freqtrade 2026.11 com CCXT 4.5.95 executou o benchmark BTC/USD Bitstamp, com 405 candles, três janelas fora da amostra e 11 posições fora da amostra. NautilusTrader oferece simulação por eventos com modelo operacional além do livro necessário às quatro posições. [Rotina de pesquisa](../experiments/open_source/README.md), [Freqtrade](https://github.com/freqtrade/freqtrade) e [NautilusTrader](https://github.com/nautechsystems/nautilus_trader). |
| Agregadores de derivativos | predicted-funding-aggregator serve de referência para normalização. DaruFinance e MarketBridge foram comparados pelos contratos de ingestão e distribuição. A composição existente preserva identidade das exchanges e só usa intervalos com confirmação operacional. [Agregador de funding](https://github.com/tarikcaykara/predicted-funding-aggregator), [DaruFinance](https://github.com/DaruFinance/crypto-data-aggregator) e [MarketBridge](https://github.com/tianrking/MarketBridge). |
| DuckDB e Parquet | O teste com DuckDB 2.0.1 usou 5.440 candles. O filtro devolveu as mesmas 250 linhas. Medianas de 50,4 ms para descomprimir e filtrar JSON em Python e 1,94 ms para consultar Parquet em 11 iterações. A projeção ficou em 148.090 bytes e o gzip completo, com eventos e proveniência, em 585.382 bytes. O ganho é local à consulta. A entrega permanece em gzip, já lido pelo chat. [DuckDB Parquet](https://duckdb.org/docs/stable/data/parquet/overview). |

## Indicadores antes e depois

| Medida | Antes | Depois |
|---|---:|---:|
| Linhas de Python operacional nos dois repositórios | 4.871 | 5.238 |
| Linhas no repositório privado | 539 | 51 |
| Linhas no orquestrador `report.py` | 613 | 311 |
| Funções operacionais | 228 | 266 |
| Complexidade média por função | 10,79 | 9,82 |
| Funções com complexidade estimada ≥ 10 | 99 | 102 |
| Maior complexidade estimada | 75 | 75 |
| Dependências de produção adicionadas ou removidas | 0 | 0 |

A contagem exclui testes, experimentos, linhas em branco e comentários isolados. A métrica aproxima a complexidade ciclomática por AST e conta desvios, compreensões e operadores booleanos. A carteira, o contexto e a medição de cobertura aumentaram o código total. A mudança reduziu o código privado mantido à parte. TA-Lib e DuckDB rodaram isolados do ambiente de produção.

## Dados e limites

| Item | Entrega e limite |
|---|---|
| Dominância | Cesta fixa de dez ativos com 120 dias e denominador explícito. Coinranking documenta um snapshot global e reserva o histórico de dominância BTC ao plano Professional. Ainda falta uma fonte global atual e histórica com acesso gratuito e termos compatíveis com o artefato privado. [Estatísticas globais](https://coinranking.com/api/features/global-market-stats) e [histórico](https://coinranking.com/api/documentation/stats/bitcoin-dominance-history). |
| OHLCV bruto | CryptoDataDownload cobre Bitstamp BTC/USD e Binance BTC/USDT, ETH/USDT e FET/USDT no arquivo autorizado. O manifesto mede atraso e lacunas por mercado e período. O histórico bruto de PENDLE e os períodos de 5m, 15m e 30m seguem pendentes. A leitura operacional já inclui todos eles. [Entrega e fontes](ENTREGA_PRIVADA.md). |
| Funding e CVD | Coinalyze fornece a amostra autenticada. Kraken complementa. O funding exige intervalo nativo conhecido e pesos OI comparáveis. CVD exige janela contínua e volume no ativo base. Cada observação identifica as exchanges incluídas. |
| ETFs e on-chain | TFTC entrega fluxo líquido dos ETFs spot BTC dos EUA em USD, sob CC BY 4.0. Coin Metrics Community entrega transações e oferta circulante diárias de BTC e ETH. [TFTC](https://www.tftc.io/bitcoin-etf-flows/methodology) e [Coin Metrics](https://github.com/coinmetrics/data/blob/master/LICENSE). |
| Notícias e macroeconomia | O radar guarda links e horários. O feed do Federal Reserve funciona como contingência quando a busca GDELT falha. O adaptador de juros busca DGS2 e DGS10 e sinaliza indisponibilidade em caso de falha. [GDELT](https://blog.gdeltproject.org/gdelt-doc-2-0-api-debuts/), [comunicados do Fed](https://www.federalreserve.gov/feeds/press_all.xml) e [FRED DGS10](https://fred.stlouisfed.org/series/DGS10). |

A carteira preserva a operação inicial. O chat decide e justifica novas posições. O motor verifica o caixa, reconhece uma decisão por ID, calcula taxas e só avança cada minuto com candles fechados de todos os mercados ativos. BTC/USD Bitstamp permanece como referência técnica e do benchmark Buy and Hold. O teste de quatro posições simultâneas usa candles sintéticos. O backtest fora da amostra cobre a estratégia de referência BTC. A avaliação histórica da tomada de decisão da IA e da carteira com quatro ativos segue pendente.

## Validação em produção

| Medida | Execução anterior | Execução refatorada |
|---|---:|---:|
| Tempo do job GitHub Actions | 2min44s | 4min37s |
| Leituras operacionais atualizadas | 45/45 | 45/45 |
| Candles fechados no histórico | 5.440 | 5.440 |

O tempo do job inclui rede, restauração, exportação e uploads. A comparação dos ZIPs encontrou os mesmos OHLCV nos 5.440 candles, com diferença máxima de RSI igual a zero nas 2.910 observações numéricas em comum. No confronto do histórico com a operação Bitstamp BTC/USD 1h, os 231 candles em comum tiveram os mesmos preços e volumes. RSI, MACD, ATR e volume relativo coincidiram após o mesmo aquecimento. O SHA-256 do gzip conferiu e o SQLite passou no teste de integridade com 12 snapshots. [Execução anterior](https://github.com/Tawfik-Metwally/crypto-radar-data/actions/runs/46726616802) e [execução refatorada](https://github.com/Tawfik-Metwally/crypto-radar-data/actions/runs/46732288792).

No ZIP refatorado, as janelas de CVD Spot e Futures de 1h alinharam nos quatro ativos. PENDLE teve funding atual de OKX e ficou sem funding previsto e histórico elegíveis. FET teve funding atual de Hyperliquid e OKX, com previsão de Hyperliquid. O contexto entregou cinco sessões de ETFs BTC, dois comunicados do Fed e 12 observações on-chain BTC/ETH. A consulta macro FRED expirou no runner. A dominância global segue indisponível.

A suíte local encontrou 75 testes, com 71 aprovados e quatro opt-ins pulados no ambiente padrão. A suíte Spot/Kraken foi executada separadamente com rede e aprovou os dois testes habilitados. O teste de Binance Futures permaneceu opt-in.
