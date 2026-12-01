# Revisão Open Source First do Crypto Radar AI

A [matriz Build vs. Reuse e o estudo de sinais reais](../VALIDACAO_OPERACIONAL.md) registram as decisões e a medição mais recentes. As rotinas de coleta passaram a ter acionamento manual.

## Integrações da etapa de dezembro

| Componente | Uso verificado e decisão |
| --- | --- |
| [Freqtrade](https://github.com/freqtrade/freqtrade) e [CCXT](https://github.com/ccxt/ccxt) | A rotina de pesquisa chama Freqtrade 2026.11 para treinos, testes fora da amostra e auditoria de lookahead. CCXT 4.5.95 atende às consultas de metadados do Freqtrade. O adaptador atual do radar mantém os campos de agressão nativos necessários ao CVD Spot. |
| [Predicted Funding Aggregator](https://github.com/tarikcaykara/predicted-funding-aggregator) | A calibração publicada de intervalos e o método de ponderação por OI estão referenciados no relatório privado. O cliente autenticado e o cálculo em Python rodam no job horário existente. |
| [Cryptofeed](https://github.com/bmoscon/cryptofeed) e [Cryptostore](https://github.com/bmoscon/cryptostore) | São voltados a streams e conexões persistentes. O job horário usa consultas curtas e o estado necessário já cabe no GitHub. |
| [Binance Public Data](https://github.com/binance/binance-public-data) | A evidência técnica é aproveitável para pesquisa local. As restrições de hospedagem e de uso operacional continuam aplicáveis à entrega privada. |
| [DaruFinance](https://github.com/DaruFinance/crypto-data-aggregator) e [MarketBridge](https://github.com/tianrking/MarketBridge) | Servem de referência para proveniência, consultas point-in-time e normalização. Parquet e o serviço em Rust só justificam adoção se reduzirem o custo ou resolverem uma lacuna de fonte ou retenção. |
| [TA-Lib](https://github.com/TA-Lib/ta-lib-python) e [pandas-ta-classic](https://github.com/xgboosted/pandas-ta-classic) | Podem atuar como referências independentes para indicadores e candles. O cálculo em produção usa regras verificadas no TradingView e timestamps próprios de confirmação de pivôs. Substituição depende de paridade de seed, lookback e confirmação temporal. |

No ambiente de pesquisa, TA-Lib conferiu RSI, MACD e ATR em 155 candles diários Bitstamp após 250 candles de aquecimento. As diferenças absolutas máximas foram inferiores a `3e-14`, `3e-11` e `1e-6`, respectivamente. O teste isola a paridade do cálculo das diferenças de OHLCV entre fornecedores. O pacote Smart Money Concepts calcula pivôs com candles à direita. Um uso causal exige datar a disponibilidade no candle de confirmação antes de usar os eventos. Para intervalos estatísticos sobre desempenho, SciPy oferece bootstrap, com necessidade de reamostrar blocos para preservar dependência temporal dos retornos. [Smart Money Concepts](https://github.com/joshyattridge/smart-money-concepts) e [SciPy bootstrap](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.bootstrap.html).

A atualização 2.2 conserva as escolhas de integração. A [revisão 2.2](../REVISAO_2_2.md) registra o uso opcional de CoinGecko, o acesso Coinalyze ainda não autenticado e a prova de estudo observacional com o histórico dos mercados existentes.

Revisão de 30/11/2026. Base de código `15a5e3e`. O projeto continua gratuito, para análise de swing spot e sem execução de ordens. A decisão sobre cada fonte separa acesso à API, uso de dados, retenção e publicação.

## Auditoria do radar em produção

O [artefato de 19h12 em São Paulo](https://github.com/Tawfik-Metwally/crypto-radar-ai/actions/runs/46524760856) tem referência `2026-11-30T22:12:54Z`, versão do algoritmo `2.0` e cobertura de 40/40 séries. O Markdown registra `ESPERA` com o perfil fixo. O JSON entrega RSI, MACD, ATR, pivôs, BOS/CHoCH, retestes, força relativa e CVD Spot. O ranking lista ETH, PENDLE e FET em 24h. A Kraken aparece no modo `somente_status`. A comparação informa ausência de uma execução anterior compatível.

| Área | Verificação no código e no artefato | Decisão |
| --- | --- | --- |
| Ingestão | `market.py` normaliza os candles nativos, confere UTC, agrega a semana Bitstamp e conserva os campos de agressão Binance. `report.py` já depende do comportamento de `candles()`. | Formalizar esse contrato. Manter os adaptadores usados na coleta e permitir outros mediante teste de paridade. |
| Calendário | `radar.yml` gera os relatórios em runner temporário com cron no minuto 01. A consulta ao histórico de eventos `schedule` voltou vazia na revisão. | Validar um disparo automático separadamente da validação manual e preservar o relatório técnico. |
| Classificação | `classify()` em `analysis.py` opera em 1h/4h e usa os níveis da tese. A alternativa dinâmica existe. | Preservar para o chat atual e adicionar análise de swing independente por ativo. |
| Estrutura | `structure.py` data confirmação e reteste. `divergence.py` identifica tipo e pivôs. O resumo anterior mostra somente o estado e pode ocultar direção ou idade. | Reusar os eventos detalhados, avaliar frescor por horizonte e mostrar a direção dos eventos no novo bloco. |
| Contexto | Kraken consultada de ponta a ponta. Derivativos numéricos não entram no artefato público. Dominância e ETF ainda sem fonte operacional aprovada. | Registrar a proveniência, manter escopo público por fonte e validar disponibilidade separada dos critérios técnicos. |
| Histórico | `history.py` usa SQLite local e uma assinatura comum de schema, algoritmo e configuração. A execução em nuvem perde o banco. | Separar compatibilidade por módulo e manter snapshots compactos. Persistência de poucas execuções pode usar artefatos, com retenção explícita. |
| Pesquisa | `replay.py` reproduz estados de BTC de 1h com dados exportados e mede até 24h. | Manter diagnóstico e testar motor externo para pesquisa com simulação de posições, custos e saídas. |

### Falhas de acesso e de escopo

| Sintoma | Diagnóstico verificado | Consequência |
| --- | --- | --- |
| Binance Futures HTTP 451 | A chamada pública `exchangeInfo` falhou no executor padrão. A mesma fonte respondeu localmente. A evidência aponta para restrição pela origem da requisição. País, regra exata ou classificação da faixa de IP permanecem sem confirmação. | A troca de biblioteca não muda as condições de acesso. Tratar 451 como falha permanente daquela tentativa. |
| HTTP 429 | `get_json()` limita o retry com `Retry-After` em segundos. A fonte Coinalyze documenta uma cota por chave. | Tratar cota como estado próprio. Em produção, fazer requisições em lotes e respeitar os limites de cada provedor. |
| TradingView | A referência anterior comparou visualmente dois candles Bitstamp. Os [termos do TradingView](https://www.tradingview.com/policies/) restringem uso automatizado, armazenamento e redistribuição. | Manter referência visual. Usar fontes com acesso e uso autorizados para o pipeline. |
| Kraken `somente_status` | O mesmo workflow consultou funding, OI, CVD e liquidações em quatro contratos. O modo público vem de `--somente-status-derivativos`, conforme a política de saída. | O `CONFIRMADO` descreve a coleta. Os valores ficam fora do artefato público. [Avisos da API Kraken](https://docs-legacy.kraken.com/api/docs/guides/global-intro/#notices). |
| Coinalyze HTTP 401 | A consulta sem chave foi recusada. | Validação de conectividade. Cobertura via API e publicação dos valores dependem de chave e termos verificados. |

## Matriz Build vs. Reuse

As datas abaixo são os últimos *pushes* reportados pelo GitHub na consulta de 30/11. A contagem de pendências do GitHub pode incluir PRs. A decisão considera o código e a adequação do componente, independentemente da popularidade.

| Componente | Reuso e decisão | Licença e maturidade | Custo, risco e verificação |
| --- | --- | --- | --- |
| OHLCV de produção | **Manter** `MarketData`. [CCXT](https://github.com/ccxt/ccxt) como dependência opcional para investigar outras exchanges. Os adaptadores Bitstamp e Binance têm `fetch_ohlcv`, mas o schema comum tem seis campos. | MIT, push 30/11, 822 pendências. | Sem cobrança pela biblioteca. Confirmar agregação semanal e manter campos nativos de CVD. A API de cada exchange conserva seus limites. |
| Arquivo histórico | **Integrar via arquivo** [Binance Public Data](https://github.com/binance/binance-public-data), em pesquisa isolada. Scripts oficiais ajudam no layout e verificação. [Njenjo/binance-vision](https://github.com/Njenjo/binance-vision) é candidato a baixar e transformar lote, com pandas. | Scripts MIT onde aplicável. Dados sujeitos aos termos próprios CC BY-NC-SA 4.0. Njenjo MIT, Python ≥3.9, push 20/08. | Gratuito para a pesquisa descrita nos termos. Conferir checksums e distinguir µs de ms. Evitar espelhar o dataset no Git. |
| Derivativos via agregador | **Investigar API** [Coinalyze](https://api.coinalyze.net/v1/doc/) com HTTP e autenticação por cabeçalho. [Wrapper ivarurdalen](https://github.com/ivarurdalen/coinalyze) MIT, Python ≥3.11 e push de 23/06/2025. | A licença do wrapper não concede direitos sobre os dados. | O plano anunciado é gratuito, 40 requisições por minuto por chave, cada símbolo conta, retenção intradiária de 1.500–2.000 amostras. A regra do plano diário é distinta. Falta validar o acesso autenticado e a republicação. |
| Captura contínua | **Avaliar separado** [Cryptofeed](https://github.com/bmoscon/cryptofeed) e [Cryptostore](https://github.com/bmoscon/cryptostore). FeedHandler usa reconexão e tarefas async, o armazenamento é um processo distinto. | Licenças combinadas nos próprios repositórios, com componentes GPL e aviso específico do autor. Pushes 30/11 e 15/11. Verificar a versão instalada antes de redistribuir ou copiar. | Bibliotecas sem contratação. Processo permanente, monitoração, armazenamento e recuperação de descontinuidades. Runner efêmero inadequado para 24/7. |
| Histórico point-in-time | **Reaproveitar arquitetura** [DaruFinance](https://github.com/DaruFinance/crypto-data-aggregator), Parquet particionado, proveniência e API de consulta. Usar DuckDB/Parquet em pesquisa se o volume justificar. | MIT, Python ≥3.11, pandas/pyarrow, push 25/09. | Complexidade moderada. Um tape consolidado perde identidade de exchange se virar substituto das referências do radar. SQLite atende à comparação compacta atual. |
| Pesquisa de posições | **Pilotar CLI isolada** [Freqtrade](https://github.com/freqtrade/freqtrade) para download incremental, simulação spot, taxas e [lookahead-analysis](https://www.freqtrade.io/en/stable/lookahead-analysis/). `backtesting.py` do Freqtrade define ordem de simulação em candle e saídas por stop/ROI. | GPL-3.0, versão de desenvolvimento Python ≥3.12, CCXT, TA-Lib e PyArrow. Push 30/11. | Offline, sem chaves. Comparar regras de execução do motor contra casos de stop/alvo no mesmo candle. Separar avaliação de sinal do simulador de posições. |
| Motores alternativos | [Backtesting.py](https://github.com/kernc/backtesting.py) para um ativo, [vectorbt](https://github.com/polakowo/vectorbt) para sensibilidade em grade, [Jesse](https://github.com/jesse-ai/jesse) para pesquisa de estratégia. **Adiar** até comparar utilidade com o Freqtrade. | Respectivamente AGPL-3.0, Apache 2.0 com Commons Clause e MIT. Pushes 05/08, 28/11 e 30/11. | Dependências e restrições próprias. Operação spot e causalidade precisam de teste de referência no motor escolhido. |
| Dominância e capitalização | **Provar snapshots** [CoinGecko Global](https://docs.coingecko.com/reference/crypto-global) e CoinPaprika Global. [Coin Metrics Community](https://github.com/coinmetrics/data) disponível para séries por ativo. | Coin Metrics CC BY-NC 4.0, push 24/05. CoinGecko e CoinPaprika sujeitos a termos próprios. | Os snapshots não provam cobertura histórica nem composição estável. Manter fonte, denominador e instante de observação. |
| Base comercial de longo prazo | [Tardis](https://tardis.dev/) e [Blockmetric](https://blockmetric.io/historical-data) oferecem históricos especializados. **Adiar** em razão do orçamento de R$ 0. | SDK Python Tardis MPL-2.0. Licenças de conteúdo distintas. | Amostras gratuitas não equivalem a acesso contínuo. Nenhum plano, trial ou serviço foi contratado. |
| ETFs | **Investigar** [Farside](https://farside.co.uk/bitcoin-etf-flow-all-data/), publicações dos emissores e dados regulatórios. | A tabela visível de terceiros não estabelece direito de extração e publicação automática. | Cobertura de data de pregão, campos parciais e autorização de uso ainda pendentes. |

Deribit, OKX, Bybit e Hyperliquid são candidatos à checagem futura de cobertura por contrato. Termos e acesso regional são específicos de cada API. O núcleo atual conserva Bitstamp e Binance Spot como referências.

## Provas de conceito e cobertura

Foram usados arquivos de 25/11/2026 e amostras de funding de outubro de 2026. As leituras foram limitadas a 700 kB por arquivo, e o CSV descomprimido a 8 MB. Apenas métricas do experimento constam desta avaliação. [Termos Binance Vision](https://github.com/binance/binance-public-data/blob/master/TERMS_AND_CONDITIONS.md).

| Prova | Resultado observado | Decisão |
| --- | --- | --- |
| OHLCV Spot Vision | BTC, ETH, PENDLE e FET. 24 candles consecutivos/ativo, 12 campos por candle, timestamps em µs, SHA-256 conferido. OHLCV e campos agressores conferiram com a API Spot no mesmo dia. | Aprovado como candidato offline para pesquisa não comercial. |
| OHLCV Futures Vision | Os mesmos quatro ativos. 24 candles/ativo, 12 campos, timestamp em ms, volume total e agressor válidos, SHA-256 conferido. | Pesquisa histórica. A periodicidade dos arquivos impede uso como feed ao vivo. |
| OI e funding Vision | OI em 288 observações por dia e ativo. Funding mensal com 93 observações por ativo. SHA-256 conferido em ambas. | Histórico de derivativos candidato, com horário de observação explícito. OI em unidades e notional disponível no CSV de métricas. |
| Trades Vision | PENDLE Spot com 16.188 trades e 6.097 registros agregados, ambos validados por SHA-256. A fonte retornou cabeçalhos de tamanho de 1,91 MB para trades Futures e 1,28 MB para aggTrades Futures, fora do limite do experimento. | Usar klines para o primeiro estudo. Testar arquivos de trades de baixa granularidade apenas onde houver necessidade. |
| Liquidações | O caminho testado `liquidationSnapshot` de PENDLE em 25/11 retornou 404. | Cobertura arquivada de liquidações permanece sem comprovação. |
| Coinalyze | `future-markets` devolveu 401 sem chave disponível. O site do provedor lista mercados da Binance e sua API documenta funding, OI, liquidações e dados de compra/venda por mercado. | PoC ao vivo autenticada ficou pendente. Uma conta gratuita com chave própria é uma dependência real. A exibição pública do site não comprova permissão de redistribuição e a coleta do site não substitui a API. |
| Dominância | CoinGecko `/global` retornou BTC, ETH, USDT e total USD, com timestamp `2026-11-30T22:55:43Z`. CoinPaprika retornou dominância BTC, total USD e data de atualização. | Snapshots gratuitos nesta execução. Histórico, estabilidade da composição e condições de publicação pendentes. |
| CCXT 4.5.95 | `fetch_ohlcv` retornou três candles 1h Bitstamp BTC/USD com seis campos. `publicGetKlines` retornou três candles Binance Spot PENDLEUSDT com 12 campos. `parse_ohlcv` retornou seis, omitindo os campos agressores. | Útil para novas exchanges e estudos de OHLCV. A coleta produtiva conserva o adaptador que entrega dados de agressão. |
| Freqtrade 2026.11 | Rodou em Python 3.12.13 com BTC/USDT Spot e 220 candles diários fechados de entrada e aquecimento. Janela efetiva 20/06–29/11/2026. Uma estratégia-base de cruzamento da SMA20 gerou 11 posições simuladas com 0,1% de taxa. `lookahead-analysis` não detectou viés nas 11 ocorrências desse benchmark. | Ambiente e contrato de importação aprovados para pesquisa isolada. Esse teste avalia a integração do motor. Os novos sinais do radar ainda precisam de validação histórica e fora da amostra. |
| Cryptofeed 2.5.0 | A instalação no Windows parou no build da extensão `order-book` por ausência do toolchain C++. Nenhuma assinatura nem amostra de stream foi validada. | Manter fora da coleta horária. Um piloto contínuo precisaria validar ambiente, reconexão e retenção separadamente. |

Os arquivos validados ficaram entre 863 bytes e 158 kB, com latências de 0,64 s a 2,45 s nas consultas de arquivo com validação. Uma janela anual de quatro pares em 1h tem 35.040 linhas no conjunto, muito abaixo de uma base de trades. O caso de BTC estrutural conserva Bitstamp. O arquivo Binance nunca vira um substituto silencioso dessa referência.

## Arquitetura e migração

```mermaid
flowchart LR
    A[Adaptadores atuais de mercado] --> B[Candles fechados e normalizados]
    B --> C[Indicadores e estrutura do radar]
    C --> D[Setup e ranking de swing spot]
    D --> E[JSON e Markdown versionados]
    C --> F[Snapshots SQLite]
    G[Binance Vision e histórico autorizado] --> H[Pesquisa offline com dados identificados]
    H --> I[Freqtrade isolado]
    I --> J[Resultados e avaliação fora da amostra]
```

1. Preservar o contrato de candles, o estado anterior de BTC e o ranking legado. Incluir camadas de swing que usam apenas dados fechados e mantêm separadas qualidade de dados e evidência de mercado.
2. Usar o arquivo verificado para pesquisa offline e validar stop, alvo, custos e sequência temporal num motor separado. Importar métricas da pesquisa com período e configuração. Evitar divulgar números obtidos em amostra insuficiente.
3. Validar dominância, Coinalyze e contexto com credenciais e permissões quando exigidas. Habilitar módulos apenas com mercado, unidades, frescor e política de saída definidos.
4. Manter o custo zero. GitHub Actions padrão é suficiente para consultas curtas. SQLite em disco local guarda snapshots, e artefatos temporários podem transportar uma referência curta entre execuções. Serviços permanentes, VPS ou objetos externos ficam sujeitos a disponibilidade de uma opção gratuita autorizada. [Preços e uso do GitHub Actions](https://docs.github.com/en/actions/concepts/billing-and-usage).

[ADR 0001](adr/0001-separar-coleta-e-pesquisa.md).

### Infraestrutura e complexidade

| Opção | Custo e persistência | Operação esperada |
| --- | --- | --- |
| GitHub-hosted padrão | Gratuito para jobs padrão do repositório público. Workspace efêmero. Artefato com retenção curta. | Manutenção baixa para REST e CI. Testar o disparo na virada e observar latência em produção. |
| Coletor local ou runner próprio em máquina existente | Sem novo serviço. SQLite e logs permanecem no disco. | Depende da disponibilidade da máquina e da rede. Separar runner próprio de contribuições não confiáveis em repositório público. |
| VPS ou container hospedado continuamente | Computação e armazenamento dependem do provedor. | Permite processo WebSocket, mas exige atualização, monitoramento, recuperação de falha e verificação de acesso da fonte. Excluído como contratação nesta etapa. |
| Serverless | Pode ter plano gratuito com limites de CPU, eventos e retenção. | Adequado a chamadas curtas e gatilhos. Requer conta e validação do canal de entrega. Conexões permanentes pedem outra infraestrutura. |
| Híbrido atual | GitHub para relatório público e CI, SQLite local e pesquisa offline. | Mantém os componentes independentes. O transporte de relatórios pessoais para o chat permanece uma decisão de acesso, termos e retenção. |

Estimativa relativa por integração. Adaptador REST e validação de schema têm complexidade baixa. Preservar identidade, timestamps e dados de agressão em um adaptador genérico tem complexidade média. Importação incremental com checksums, versionamento de datasets e detecção de descontinuidade tem complexidade média. Captura contínua, licenciamento de publicação e walk-forward dos quatro ativos têm complexidade alta e dependem de validação própria.
