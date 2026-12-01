# Cobertura analítica e validação operacional

O fluxo privado é manual. `radar.json` identifica os fechamentos e a cobertura. `kraken.json` e `coinalyze.json` contêm derivativos. `market_data.json.gz` guarda candles autorizados de fontes identificadas pelo manifesto. `carteira.json` e o checkpoint privado registram o estado e as decisões. O conector precisa abrir o artefato de cada execução para confirmar que aquele conteúdo chegou ao chat. [Entrega privada](ENTREGA_PRIVADA.md).

## Matriz de cobertura analítica

| Metodologia | Evidência disponível | Lacuna ou limite de inferência |
|---|---|---|
| Técnica clássica e Fibonacci | OHLCV fechado, RSI Wilder, MACD, ATR, médias, pivôs e níveis. Os pontos e horários dos pivôs permitem traçar retrações e extensões escolhidas pelo analista. | A validade do ponto de ancoragem é uma hipótese. O arquivo bruto licenciado oferece menos cobertura que a leitura operacional. |
| Dow | Pivôs estritos, topos e fundos ascendentes ou descendentes, regimes em múltiplos períodos e força relativa. | Confirmação entre índices representativos independentes exige séries externas compatíveis. |
| Wyckoff | Ranges, volume relativo, rompimentos, retestes, falsas rupturas e CVD para comparação. | Acumulação, distribuição e a identidade dos participantes são interpretações. Uma vela ou divergência isolada não demonstra a fase. |
| Smart Money Concepts | BOS, CHoCH, pivôs com horário de confirmação, extremos, rompimentos por pavio e invalidações observáveis. | Um sinal estrutural permite formular hipóteses de liquidez. Ordens institucionais, inventário e intenção exigem evidência independente. |
| Padrões gráficos | Triângulo, pivôs e distância dos níveis. Acompanhamento da quebra por fechamento, reteste e falsa ruptura. | A biblioteca de padrões ainda não abrange todas as formações. Confirmar causalidade e timestamps antes de ampliar. |
| Volume Profile, POC, VAH e VAL | Há OHLCV e volume total por intervalo. | Um perfil por preço precisa de trades e quantidades por nível ou de um feed de perfil autorizado. Distribuir volume do candle pela faixa produz aproximação e não comprova POC, VAH ou VAL. |
| VWAP e Anchored VWAP | As velas operacionais Binance têm volume na moeda base e na cotação. Em janela completa, a divisão das somas permite reproduzir o VWAP daquele venue e âncora. | A série licenciada não entrega os dois campos de forma uniforme. VWAP exato para todas as âncoras, venues e timeframes segue parcial. |
| Divergências | Preço e pivôs confirmados, RSI, MACD, volume relativo e CVD nas janelas elegíveis. | Disponibilidade do CVD depende da unidade, continuidade e venue. Divergência é evidência de desacordo, sem causalidade garantida. |
| Order Flow | Volume agressor e CVD de Spot e Futures, com unidade e alinhamento. | Absorção e exaustão requerem repetição, resposta do preço e evidência como ticks e profundidade. O radar não contém um histórico de livro de ofertas. |
| OI, funding e liquidações | Coinalyze agregado e Kraken complementar, conjuntos por métrica, timestamps e lados das liquidações. | Amostra por contrato e exchange. Intervalos de funding e volume elegível variam. Ausência de liquidações observadas não é saldo zero. |
| Força, dominância e rotação | Razões sincronizadas frente ao BTC, cesta Coin Metrics e contribuição das stablecoins da cesta. | Dominância e capitalização globais de BTC, ETH, altcoins e stablecoins precisam de denominador global autorizado. |
| Volatilidade e regimes | ATR, compressão, amplitude, múltiplas janelas, condições tendenciais e repiques. | Eventos de baixa frequência e regimes extremos exigem cobertura histórica maior. |
| Macro, institucional e on-chain | H.15/FRED, ETFs spot BTC dos EUA, referências de notícias e séries Coin Metrics de BTC/ETH. | Fluxos dos demais ETFs, contexto on-chain de FET/PENDLE, surpresas macro e disponibilidade histórica point-in-time permanecem parciais. |
| Estudos históricos | Pesquisa diária de eventos do motor em quatro ativos, repiques, horizontes de preço e custo de esperar reteste. | Derivativos históricos alinhados para cada data e análise intradiária ampla ainda precisam de fonte autorizada. A pesquisa de regras não mede decisões discricionárias do chat. |

## Fontes consultadas e decisão de integração

| Lacuna | Evidência | Resultado operacional |
|---|---|---|
| Global, altcoins e stablecoins | O Basic da CoinMarketCap documenta estatísticas atuais e até um ano diário com chave. O endpoint público é apresentado para avaliação. A licença comercial descreve cache local e restringe disponibilizar o conteúdo a terceiros. DefiLlama §§ 7–8 limita cópia, espelhamento e republicação. CoinLore anuncia estatística global atual, mas o teste encontrou certificado vencido e o histórico equivalente ficou sem confirmação. | O artefato mantém a cesta licenciada. Permissão para a entrega privada e uma autenticação válida são necessárias para o candidato global. [CMC global](https://coinmarketcap.com/api/documentation/pro-api-reference/global-metrics/) · [CMC licenciamento](https://coinmarketcap.com/api/resources/best-institutional-crypto-data-apis-2026-2027-slas-and-licensing/) · [DefiLlama](https://defillama.com/terms) · [CoinLore](https://www.coinlore.com/cryptocurrency-data-api). |
| PENDLE e OHLCV de 5m, 15m e 30m | O CSV público de PENDLE devolveu 404. A API CDD de um minuto devolveu 401 sem token e o plano gratuito documenta acesso ao catálogo. Os CSVs gratuitos de minuto encontrados terminavam em 2022 em Binance BTC/ETH e em 2021 em Bitstamp BTC. | Binance Spot alimenta o radar operacional e a pesquisa diária onde disponível. O arquivo bruto autorizado mantém seus períodos, atraso e gaps. [Catálogo CDD](https://api.cryptodatadownload.com/static/catalog/CDD_Data_Catalog.html) · [Licença e CSVs](https://www.cryptodatadownload.com/data/) · [Termos Binance Vision](https://github.com/binance/binance-public-data/blob/master/TERMS_AND_CONDITIONS.md). |
| Funding de PENDLE e FET | A consulta aos pagamentos de funding da Bybit e OKX respondeu para PENDLE. A normalização usa o horário oficial do próprio instrumento e limita o histórico à faixa de cadência verificada. Se o acesso regional impedir consulta, a fonte fica fora dessa faixa. | A cobertura passa a indicar a origem e a validade do intervalo. Kraken permanece separada. A quantidade de exchanges que entra no agregado é observada por execução. [Bybit](https://bybit-exchange.github.io/docs/v5/market/history-fund-rate) · [OKX](https://www.okx.com/docs-v5/en/#public-data-rest-api-get-funding-rate-history) · [Coinalyze](https://api.coinalyze.net/v1/doc/). |
| Macro | O pacote Treasury Constant Maturities do Federal Reserve respondeu com os identificadores H.15 de 2 e 10 anos. | O radar usa H.15 como fonte primária, FRED como contingência e data da série como referência. [Federal Reserve H.15](https://www.federalreserve.gov/datadownload/Download.aspx?rel=H15). |

## Build vs. Reuse

| Módulo | Decisão e fundamento |
|---|---|
| Spot, normalização e tempo | Manter adaptadores HTTP nativos e tipos já usados. CCXT é maduro e roda no fluxo de pesquisa via Freqtrade. A estrutura unificada de seis campos perderia o volume agressor e o volume na cotação, além de exigir um segundo caminho nativo para CVD. [CCXT](https://github.com/ccxt/ccxt/wiki/manual). |
| Indicadores técnicos | Manter RSI, MACD, ATR e volume no motor. TA-Lib foi a referência numérica em 155 pontos com aquecimento controlado. TA-Lib e pandas-ta-classic servem pesquisa vetorizada, com diferenças de inicialização e dependências de arrays ou DataFrame frente ao contrato atual. [TA-Lib](https://github.com/TA-Lib/ta-lib-python) · [pandas-ta-classic](https://github.com/xgboosted/pandas-ta-classic) · [Paridade registrada](REFATORACAO.md). |
| Pivôs, estrutura, padrões e divergências | Manter regras causais atuais. smart-money-concepts, PyIndicators e trendln são referências de estrutura e geometria, com convenções diferentes para pivôs, empates, confirmações e falsos rompimentos. A auditoria compara prefixos do próprio motor antes de considerar uma troca. [SMC](https://github.com/joshyattridge/smart-money-concepts) · [PyIndicators](https://github.com/coding-kitties/PyIndicators) · [trendln](https://github.com/GregoryMorse/trendln). |
| Derivativos | Reusar a API Coinalyze para catálogos, OI, CVD, funding e liquidações. Manter a matemática de elegibilidade/sincronização do radar. Os agregadores open source avaliados usam universos e regras de normalização distintos. [Coinalyze](https://api.coinalyze.net/v1/doc/) · [Levantamento anterior](architecture/open_source_assessment.md). |
| Carteira e pesquisa | Reusar as regras de saída do motor na pesquisa real. Freqtrade/CCXT integram o benchmark separado. Backtesting.py oferece simulação por barra sob AGPL e vectorbt faz grades vetorizadas sob licença com Commons Clause. Nenhum deles substitui por si o livro de decisões com recibos, caixas e gates da carteira. [Freqtrade](https://github.com/freqtrade/freqtrade) · [Backtesting.py](https://github.com/kernc/backtesting.py) · [vectorbt](https://github.com/polakowo/vectorbt). |
| Estatística | QuantStats exporta relatórios de retornos regulares. SciPy oferece inferência e bootstrap, que exigiriam blocos adequados à dependência temporal. As janelas e amostras atuais justificam estatísticas descritivas. O pesquisador reutiliza `statistics` para médias e medianas sem dependência adicional. [QuantStats](https://github.com/ranaroussi/quantstats) · [SciPy](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.bootstrap.html). |
| Armazenamento | Manter SQLite e gzip. DuckDB/Parquet em prova reduziram a mediana da consulta filtrada de 50,4 ms para 1,94 ms. Esse tempo é pequeno no job dominado por rede e tamanho de janelas. O SQLite mantém a comparação incremental. Uma cache de CSV por validação HTTP requer tratar correções em dados antigos e a expiração dos ZIPs. [Prova anterior](REFATORACAO.md). |

Reuso efetivo nesta etapa inclui o pacote H.15 do Fed, o cliente e dados Coinalyze existentes, os adaptadores dos venues, a validação UTC, os indicadores, pivôs, divergências, gatilhos de repique e o simulador de stop/alvo do próprio motor. As bibliotecas opcionais de pesquisa continuam fora do job manual. A busca, a carteira, o histórico, a dominância e as fontes de contexto já rodam em paralelo quando independentes.

## Resultados da pesquisa dos sinais reais

A execução usou 990 candles diários consecutivos por BTC, ETH e PENDLE e 852 para FET a partir de 1º de agosto de 2024, com referência de 1º de dezembro de 2026 em UTC. BTC usou Bitstamp. Os outros ativos usaram seu mercado de sinal Binance Spot em USDT. A regra executável usa a abertura seguinte ao evento confirmado, stop de 1 ATR, alvo de 1,5 R, até 30 dias, taxa de 0,10% e slippage de 0,05% por lado na entrada, na saída a mercado e no stop. OHLC diário sem sequência intrabar prioriza o stop. Os testes foram por ativo e regra, com uma posição por estratégia e mercado e sinais sobrepostos contados separadamente.

| Ativo | Entrada antecipada no holdout, operações e expectativa | Reteste no holdout, operações e expectativa | PF antecipada / reteste | Drawdown antecipada / reteste |
|---|---:|---:|---:|---:|
| BTC | 11 / −1,54% | 2 / −3,29% | 0,43 / 0,00 | 19,66% / 8,51% |
| ETH | 7 / −0,60% | 3 / +2,80% | 0,81 / 3,08 | 14,20% / 4,08% |
| PENDLE | 9 / −0,22% | 6 / +0,68% | 0,95 / 1,16 | 16,11% / 12,09% |
| FET | 10 / −2,71% | 2 / −7,80% | 0,48 / 0,00 | 31,72% / 14,99% |

O JSON local registra acerto, expectativa, fator de lucro, drawdown, risco/retorno, MFE/MAE, frequência, alvos de 5%, 10%, 15% e 20% e custo da espera. Um exemplo de custo é PENDLE, com seis pares no holdout, 2,5 dias de espera em mediana e cinco casos com toque em +5% antes da confirmação. A diferença é observacional. As amostras de retestes são pequenas. Sinais baixistas geram linhas de observação, sem simular shorts. Faltam séries sincronizadas de derivativos nas datas antigas para avaliar combinações com funding e OI.

Foram verificadas 20 comparações de prefixos com zero divergência e rodadas nove janelas avançadas para BTC, ETH e PENDLE e oito para FET. Cada janela usa 180 dias anteriores e até 90 de teste. Nenhum parâmetro foi ajustado por janela. O histórico de cada bloco é purgado pelo horizonte de 30 dias. Os resultados descrevem o ensaio, sem estimar probabilidades futuras.

```powershell
python -m experiments.open_source.radar_signals relatorios/pesquisa-sinais-reais.json --referencia 2026-12-01T00:00:00Z
```

## Performance e complexidade

Usando a mesma contagem de Python operacional nos dois repositórios, excluindo testes, pesquisa, comentários isolados e linhas vazias, houve 5.238 → 5.378 linhas e 266 → 273 funções. A complexidade ciclomática estimada por AST varia de 9,86 → 9,89 por função. O maior valor permaneceu 75. O crescimento vem do livro de decisões e da validação das fontes. Nenhuma dependência operacional nova é obrigatória.

O job anterior levou 4min37s. O job desta etapa levou 2min39s, com 45/45 leituras operacionais atualizadas e 5.440 candles licenciados. Esses tempos são observações em momentos diferentes e incluem rede, restauração, upload e checkpoint. A leitura real confirmou 16 snapshots descompactados, o SHA-256 do gzip e a persistência do checkpoint no Git. Entre os 230 candles Bitstamp BTC/USD de 1h em comum, OHLCV coincidiu. O erro absoluto na paridade de RSI, MACD, ATR e volume relativo foi zero com o mesmo aquecimento. [Antes](https://github.com/Tawfik-Metwally/crypto-radar-data/actions/runs/46732288792) · [Execução desta etapa](https://github.com/Tawfik-Metwally/crypto-radar-data/actions/runs/46737526763) · [CI do motor](https://github.com/Tawfik-Metwally/crypto-radar-ai/actions/runs/46737457979).

A fonte macro H.15 entregou 15 observações. O CVD Spot/Futures de 1h alinhou nos quatro ativos. PENDLE passou de zero para oito dias de funding por OKX. O funding atual cobriu 16,4% do OI observado de PENDLE e 19,2% do de FET. PENDLE continuou sem funding previsto elegível. O agregado BTC e ETH incluiu Binance, Bybit e OKX no funding atual. Esses percentuais têm como denominador o OI dos contratos observados, identificado dentro do artefato. [Anexos da execução privada](https://github.com/Tawfik-Metwally/crypto-radar-data/actions/runs/46737526763#artifacts).
