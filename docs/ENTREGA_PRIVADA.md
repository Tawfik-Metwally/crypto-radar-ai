# Entrega privada de dados para o Crypto Radar AI

## Repositórios e custódia

O [crypto-radar-ai](https://github.com/Tawfik-Metwally/crypto-radar-ai) abriga o motor, os testes e a documentação do portfólio. O [crypto-radar-data](https://github.com/Tawfik-Metwally/crypto-radar-data) é privado. Nele, **Coleta privada do radar → Run workflow** usa o motor fixado por SHA para reunir Spot, Kraken Futures, Coinalyze, contexto e carteira na mesma execução manual. **Prova privada do radar** é o workflow manual para testes de fontes e de acesso.

Na prova privada, `sintetico` usa candles e números fictícios, `coinalyze` mede cobertura autenticada e `fontes` verifica a disponibilidade nas fontes alternativas.

## Execução real e leitura pelo ChatGPT

Em **Coleta privada do radar**, procure o ZIP `radar-privado`. `radar.json` traz a leitura Spot e Kraken, além da dominância de BTC, ETH, USDT, USDC e stablecoins dentro de uma cesta fixa de dez ativos da Coin Metrics. Use `referencia_utc` para identificar a mesma execução e confira o timestamp de cada métrica para avaliar frescor e alinhamento. O relatório identifica a dominância global como indisponível.

`market_data.json.gz` traz candles fechados de Bitstamp BTC/USD e Binance BTC/USDT, ETH/USDT e FET/USDT a partir dos CSVs da CryptoDataDownload. Os períodos de origem são 1h e 1d. O motor agrega 2h, 4h, 1w e 1M. PENDLE e séries abaixo de 1h estão sinalizados como lacunas. O manifesto inclui horários efetivos dos candles, cobertura e SHA-256. O SQLite de comparação fica em `historico-radar-privado`.

### Histórico operacional e métricas globais

No gzip, `mercados` preserva o histórico licenciado de pesquisa. `operacional.mercados` contém as séries recentes quando a fonte tem autorização de entrega. `historico_operacional` no manifesto registra o mercado Spot exato, fonte, contagens, primeira abertura, último fechamento, lacunas, atraso, unidade, disponibilidade de `bv`/`tx`/`btx`, paridade e exportação. A leitura operacional do radar permanece disponível mesmo com o histórico bruto bloqueado.

O histórico Coinalyze consulta até 500 fechamentos em 5m, 15m, 30m, 1h, 2h, 4h e 1d. Resolve o contrato em `spot-markets` pelo código da exchange, ativo base e cotação. Uma série nativa completa e com autorização evita consulta adicional. Spot usa o mesmo limitador e catálogo de exchanges da coleta de derivativos, depois da fase Futures. Cada símbolo conta separadamente dentro do limite interno de 36 por minuto e o orçamento de tempo é registrado quando interrompe uma consulta. O volume `v` e a compra agressora `bv` entram como unidades do ativo base quando o volume confere com o venue. `tx` é a contagem total de trades e `btx` conta trades compradores. Campos ausentes ficam sem valor. [Especificação Coinalyze](https://api.coinalyze.net/v1/doc/api-spec.json).

A paridade estrita é registrada separadamente da validação. Abertura ou fechamento divergente impede selecionar o histórico Coinalyze. Uma série com máximas, mínimas ou volumes divergentes pode ficar validada com ressalvas se houver uma janela contígua suficiente para comparar indicadores e pelo menos `minimo_rsi` volumes idênticos aos nativos para verificar a unidade. O arquivo preserva o valor da fonte selecionada e as diferenças ficam no manifesto.

Em `rotacao_mercado.mercado_global_coinmarketcap`, o SDK oficial `coinmarketcap-sdk==6.0.0` consulta as séries globais, Altcoin Season e Fear and Greed. Usa `/v1/key/info` para conferir saldo e limite antes das chamadas autenticadas e registra os créditos reportados. O histórico global usa até 90 pontos diários. Sem chave, o adaptador usa os endpoints oficiais de avaliação sem chave, que excluem o histórico global. A cesta de dez ativos permanece em `rotacao_mercado.dominancia`. [Documentação de métricas](https://coinmarketcap.com/api/documentation/pro-api-reference/global-metrics/) · [Créditos e cotas](https://coinmarketcap.com/api/documentation/pro-api-reference/tools) · [SDK oficial](https://github.com/OpenCMC/coinmarketcap-api-python).

Se o modelo do SDK recusar uma resposta HTTP 200 do histórico global por campos obrigatórios ausentes ou incompatíveis, o adaptador valida o JSON da mesma resposta oficial. O manifesto distingue esse caso e não há uma segunda requisição.

As variáveis `RADAR_EXPORT_COINALYZE_SPOT`, `RADAR_EXPORT_COINMARKETCAP`, `RADAR_EXPORT_BINANCE_SPOT` e `RADAR_EXPORT_BITSTAMP_SPOT` ficam desligadas por padrão. Ative cada uma somente após confirmar o escopo descrito na matriz. Enquanto pendentes, o radar preserva metadados de cobertura e paridade, sem os novos valores nessas séries. A prova do conector verifica o arquivo que a execução realmente enviou. [Matriz de permissões](PERMISSOES_DADOS.md).

Na prova autenticada de 1º de dezembro de 2026, a Coinalyze devolveu 500 candles fechados em cada uma das 35 combinações de mercado e período. RSI e MACD coincidiram nas 35 janelas comuns, ATR em 31 e volume relativo em 16. A CoinMarketCap respondeu nos seis endpoints, com 90 pontos de histórico global e seis créditos do Basic. O job levou quatro minutos. Os dois ZIPs foram abertos pelo conector, o SHA-256 do gzip conferiu e o SQLite entregou 22 snapshots. O checkpoint da carteira foi gravado em Git. As novas séries numéricas permaneceram bloqueadas. [Execução privada validada](https://github.com/Tawfik-Metwally/crypto-radar-data/actions/runs/46747391086).

O conector GitHub da conta recuperou e leu o ZIP real da execução de 1º de dezembro de 2026, com 25/25 fechamentos técnicos, CVD Spot e Futures sincronizado em 1h nos quatro contratos, 120 observações diárias de dominância e 5.440 candles fechados no gzip. [Execução privada validada](https://github.com/Tawfik-Metwally/crypto-radar-data/actions/runs/46714609968).

## Prova sintética e interpretação dos arquivos

Escolha `sintetico` em **Actions → Prova privada do radar → Run workflow**, na branch principal. O ZIP `radar-dados-sinteticos` contém:

- `entrega.json`, com referência UTC e checksum de cada arquivo.
- `market_data.json.gz`, com candles do mesmo formato do projeto, indicadores históricos e intrabar.
- `radar.json`, com o relatório sintético e campos separados de funding, OI, CVD Futures, liquidação por lado, dominância e capitalização.
- `historico.sqlite3`, com snapshots do mesmo mecanismo de comparação do radar real.

Para validar no chat que consumirá os dados, use o conector GitHub com acesso ao repositório privado. Baixe o ZIP da execução escolhida, confira o SHA-256 e reconstrua os dois últimos candles de 1h de `BINANCE:BTCUSDT`. Verifique se o candle final em formação aparece separado, informe o CVD Spot e calcule a variação de OI a partir dos dois números fictícios. Abra o SQLite em modo de leitura, descompacte um snapshot e compare o fechamento de 1h com o JSON. O script local também verifica essa combinação com `python -m crypto_radar.delivery verificar <diretório>`.

| Etapa | Critério operacional |
|---|---|
| Coletado | A fonte ou o gerador sintético entregou a observação. |
| Validado | Unidade, timestamp, forma, integridade e cobertura passaram pelos testes da métrica. O sucesso de uma janela ou contrato não implica os demais. |
| Armazenado | O arquivo autorizado contém o valor e o manifesto identifica o conteúdo. A Coinalyze, na prova, grava apenas o resultado da validação. |
| Acessível pela IA | O chat consumidor consegue baixar a cópia autorizada, verificar referência e integridade e ler o próprio valor. Acesso ao repositório ou ao manifesto, por si só, é evidência de uma etapa anterior. |

O GitHub permite limitar o aplicativo ao repositório previsto. Essa permissão é concedida à instalação do aplicativo e à conta conectada. O teste precisa acontecer no chat de destino, pois o acesso ao aplicativo e as ferramentas disponíveis podem variar. [Acesso ao GitHub no ChatGPT](https://help.openai.com/pt-br/articles/11145903-connecting-github-to-chatgpt) e [download de artefatos no GitHub](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/download-workflow-artifacts).

## Coinalyze autenticada

A [prova autenticada](https://github.com/Tawfik-Metwally/crypto-radar-data/actions/runs/46716239269) verificou os contratos de BTC, ETH, PENDLE e FET. A [coleta integrada](https://github.com/Tawfik-Metwally/crypto-radar-data/actions/runs/46717796474) entrega `coinalyze.json` com OI em USD, participação no OI observado, funding por exchange, estimativas ponderadas elegíveis, delta, liquidações por lado e long/short por contrato. Um perpétuo por exchange entra na amostra. A Kraken fornece uma leitura complementar no mesmo ZIP.

Cada ponto identifica as exchanges que contribuíram. Mudanças de OI usam a mesma seleção nos dois fechamentos. As estimativas de funding por 8h identificam a origem do intervalo. CVD exige agressão na unidade do ativo base e janelas contíguas. Dados ausentes de liquidação ficam marcados. Sem denominadores comparáveis de contas, long/short fica por exchange. [Coinalyze API](https://api.coinalyze.net/v1/doc/) e [calibração independente de funding](https://github.com/tarikcaykara/predicted-funding-aggregator#methodology).

1. Entre ou crie conta no site da Coinalyze e, com a sessão aberta, volte à [documentação oficial da API](https://api.coinalyze.net/v1/doc/) para gerar a chave gratuita.
2. Abra a [página de segredos do repositório privado](https://github.com/Tawfik-Metwally/crypto-radar-data/settings/secrets/actions). Escolha **New repository secret**, use `COINALYZE_API_KEY` em **Name**, cole a chave em **Secret** e salve. A prova passa a chave apenas para o passo de consulta, no cabeçalho HTTP `api_key`. URLs, cabeçalhos e respostas de erro com corpo ficam fora dos logs. [GitHub Actions Secrets](https://docs.github.com/en/actions/how-tos/write-workflows/choose-what-workflows-do/use-secrets).
3. O modo `coinalyze` confirma o catálogo de perpétuos por ativo e exchange e consulta por padrão até duas exchanges por ativo. Testa funding atual, previsto e histórico de ambos, OI nativo e em USD, variações de 1h, 4h, 24h e 7d, OHLCV, volume comprador, lado das liquidações e long/short ratio. A consulta histórica usa a abertura UTC documentada e exclui o bucket ainda aberto. A prova de CVD exige 16 candles de 15min contíguos com `has_buy_sell_data` e `0 ≤ bv ≤ v`; calcula a soma de `2 × bv − v` na unidade declarada pelo mercado. Não interpreta essa unidade como unidades do ativo quando o catálogo diz contratos ou cotação.
4. O relatório registra duração e código HTTP por chamada e idade do último valor. A faixa de atualidade adotada é de até 15 minutos para o snapshot e até o último bucket fechado no histórico. A prova limita seu tráfego a 36 unidades por minuto, com folga em relação às 40 disponíveis, e respeita o custo de um por símbolo. Após 429, aplica `Retry-After` quando a espera cabe na janela da prova. Encerrará as chamadas restantes diante de espera maior ou bloqueio de acesso. Um teste pontual não estabelece SLA. A documentação informa retenção de cerca de 1.500–2.000 observações intradiárias e sem expiração diária configurada. [Contrato de campos e unidades](https://api.coinalyze.net/v1/doc/api-spec.json).

O texto da API Coinalyze descreve consulta gratuita e pede atribuição ao usar dados em gráficos e outros usos públicos. As séries nesta entrega têm atribuição, retenção de um dia e acesso privado. A matriz registra as permissões que exigem validação adicional para uso como feed ou espelhamento. [Matriz por fonte](PERMISSOES_DADOS.md).

## Carteira spot simulada e pesquisa

O ZIP inclui `carteira.json` com decisões, taxas, caixa, patrimônio, exposição, drawdown e Buy and Hold. O motor usa candles fechados de um minuto. Em candle ambíguo, prioriza o stop. Executa a saída simulada no alvo inicial e conserva o alvo estendido na decisão original. O estado atualizado segue nos artefatos e no checkpoint privado, persistido em Git quando muda.

As decisões adicionais entram no arquivo privado de decisões com ID, timestamp UTC, mercado e justificativa. A carteira compartilha caixa em USD entre até quatro posições simultâneas, uma por mercado. BTC/USD, ETH/USD e FET/USD usam Bitstamp e PENDLE/USD usa Kraken Spot. O simulador registra recusas e interrompe o avanço no minuto com lacunas em uma posição ativa. O [formato da carteira](https://github.com/Tawfik-Metwally/crypto-radar-data#registrar-uma-decis%C3%A3o) descreve compra, venda, espera e oportunidade perdida. [Estudo dos sinais reais](VALIDACAO_OPERACIONAL.md).

## Custo e retenção

A coleta privada é manual, usa um job em `ubuntu-slim` e retém os artefatos por um dia. O consumo depende de quantas vezes a coleta é acionada e da franquia compartilhada na conta. O teto de US$ 0,00 no Actions bloqueia excedentes. [Franquias](https://docs.github.com/en/billing/concepts/product-billing/github-actions) e [tarifas](https://docs.github.com/en/billing/reference/actions-runner-pricing).

## Fontes redundantes por indicador

| Indicador | Candidato gratuito e cobertura | Qualidade e limitações que impedem substituição automática |
|---|---|---|
| OHLCV e indicadores técnicos | Binance Vision fornece arquivos históricos Spot e Futures para o formato original. Coinalyze tem OHLCV por contrato quando anunciado. OKX e Hyperliquid oferecem candles dos seus próprios mercados. | Visão histórica tem atraso de publicação e termos de hospedagem próprios. Cada exchange tem preço e fluxo diferentes. Reutilizar o motor de indicadores preserva a separação entre fechado e intrabar. Freqtrade e CCXT podem ajudar a testar ou normalizar aquisições. Sua licença cobre o software. |
| Funding atual, previsto e histórico | Coinalyze oferece os quatro endpoints. OKX, Bybit e Hyperliquid fornecem financiamento com regras próprias e histórico documentado. | Comparar taxas por janela e distinguir previsto de liquidado. O funding Hyperliquid é pago de hora em hora. A OKX expõe `fundingRate` e `fundingTime`. Mapeamento do próximo funding requer validação por contrato. |
| OI atual, histórico e mudanças | Coinalyze tem histórico com conversão opcional a USD. Kraken e Binance Futures já foram testadas. OKX tem OI em contratos, unidade da moeda e USD. Bybit documenta histórico. Hyperliquid oferece snapshot por mercado. | OI de um mercado é distinto de agregado global. O histórico por instrumento precisa existir antes de calcular 1h/4h/24h/7d. O retrato atual da Hyperliquid não comprova esse histórico. A Binance Futures nativa devolveu 451 no runner anterior; a rota não foi redirecionada. |
| CVD Spot e Futures | Binance Spot entrega total e comprador agressor. Em Futures, Coinalyze anuncia `bv` por contrato quando disponível. Binance Vision Futures pode fornecer o mesmo par de campos em arquivos fechados. Kraken fornece compras e vendas agressoras. | Candles contendo só volume total não permitem reconstruir CVD. Em OKX, Hyperliquid e Bybit, uma amostra de trades com lado só serve à janela observada. Para reconstruir CVD de sessão é necessário histórico de trades contínuo, alinhado, completo e autorizado. |
| Liquidações por lado e long/short | Coinalyze documenta longs e shorts por bucket e ratio separado. Bybit oferece fluxo público de liquidações e histórico de long/short para mercados elegíveis. O histórico/execuções da Kraken pode identificar lados em parte das janelas. | Lado da ordem, lado da posição liquidada e proporção de contas precisam ficar distintos. O fluxo Bybit exige registro contínuo e termos compatíveis. Uma leitura isolada no GitHub Actions não é o total da sessão. |
| Dominância e capitalização | CoinGecko traz as participações do radar. CoinPaprika traz capitalização global e dominância BTC atuais. Coin Metrics libera métricas históricas por ativo em CSV com licença não comercial. DefiLlama é candidato para stablecoins on-chain. | Fontes têm universos distintos. Sem denominador equivalente, capitalização on-chain não substitui o total global e a dominância de ETH ou stablecoins. O arquivo Coin Metrics é útil como validação cruzada, não como série global pronta. DefiLlama restringe espelhamento e republicação. |

Referências de campo e qualidade: [Coinalyze](https://api.coinalyze.net/v1/doc/), [OKX v5](https://www.okx.com/docs-v5/en/), [funding da Hyperliquid](https://hyperliquid.gitbook.io/hyperliquid-docs/trading/funding), [dados de mercado da Bybit](https://bybit-exchange.github.io/docs/api-explorer/v5/market/market), [liquidações Bybit](https://bybit-exchange.github.io/docs/v5/websocket/public/all-liquidation), [CoinPaprika Global](https://docs.coinpaprika.com/api-reference/global/get-market-overview-data), [CSV comunitário Coin Metrics](https://github.com/coinmetrics/data) e [termos da DefiLlama](https://defillama.com/terms).

## Fontes candidatas para contexto

| Módulo | Fonte e condição de uso |
| --- | --- |
| ETFs | TFTC oferece JSON de ETFs spot BTC dos EUA e declara CC BY 4.0. As séries agregadas e por fundo têm proveniências distintas. Dia sem divulgação fica pendente. Conferir as condições das fontes subjacentes para o formato reutilizável. [Metodologia e licença](https://www.tftc.io/bitcoin-etf-flows/methodology). |
| Macro | FRED permite acesso pessoal gratuito e exige atribuição. O uso de cada série considera o produtor e a revisão publicada. [Termos do FRED](https://fred.stlouisfed.org/legal/terms/) e [dados do Federal Reserve](https://www.federalreserve.gov/data/data-download-fred-information.htm). |
| Notícias | GDELT serve como índice para descobrir notícias por URL e data. Os direitos sobre o texto das reportagens dependem do veículo. [Dados GDELT](https://gdeltproject.org/data.html). |
| Desbloqueios | Tokenomist oferece calendário autenticado. Franquia e permissão para reter séries precisam ser verificadas antes da integração. Documentos e contratos de vesting de cada projeto permitem verificações pontuais. [Tokenomist](https://docs.tokenomist.ai/overview). |
| On-chain | CSVs comunitários da Coin Metrics sob CC BY-NC 4.0 cobrem métricas por ativo. Verificar indicador, ativo e frequência no catálogo. [Dados e licença](https://github.com/coinmetrics/data). |

Para completar PENDLE e 5m/15m/30m em `market_data.json.gz`, a fonte precisa oferecer a mesma entidade spot, publicação recente e permissão de retenção no fluxo privado. Os arquivos públicos de minuto testados em CryptoDataDownload começavam por dados de 2021 ou 2022. PENDLE retornou 404 nos caminhos públicos consultados. Os termos do Binance Vision limitam o uso operacional hospedado. Para dominância global, Coinranking oferece estatísticas atuais em plano gratuito com chave e trata histórico completo como recurso de plano superior. [CryptoDataDownload](https://www.cryptodatadownload.com/data/), [Binance Vision §§ 3–4](https://github.com/binance/binance-public-data/blob/master/TERMS_AND_CONDITIONS.md#4-scope-of-non-commercial-use-and-express-prohibitions) e [Coinranking Global Market Stats](https://coinranking.com/api/features/global-market-stats).

## Evidência da prova

- Na [execução privada sintética](https://github.com/Tawfik-Metwally/crypto-radar-data/actions/runs/46664770482), o ZIP de 1.368.260 bytes foi baixado pela sua conta GitHub e pelo conector GitHub do ChatGPT. A segunda cópia também passou na verificação de SHA-256, na leitura dos 250 fechamentos de 1h e do candle vivo, e na leitura de dois snapshots SQLite. A variação calculada de OI no exemplo é 2,5%. A prova valida o caminho dos arquivos, com série e números fictícios.
- Na [verificação de fontes alternativas pelo GitHub Actions](https://github.com/Tawfik-Metwally/crypto-radar-data/actions/runs/46667519364), a OKX retornou funding e OI atual em contratos, moeda e USD para BTC, ETH, PENDLE e FET. A amostra ampliada confirmou, para cada contrato, a presença de funding histórico, âncoras de OI em 1h, 4h, 24h e 7d, OHLCV fechado, compra e venda agressoras e long/short de contas. A Hyperliquid retornou funding e OI atuais para os mesmos quatro símbolos. A CoinPaprika retornou capitalização global, dominância BTC e horário da observação. Coin Metrics confirmou capitalização histórica por ativo na amostra BTC e ETH. Foram guardados campos presentes, contagens e resultado das verificações de cobertura.
- O [radar público com Kraken](https://github.com/Tawfik-Metwally/crypto-radar-ai/actions/runs/46666520867) entregou 45/45 séries e publicou a verificação de cobertura dos derivativos. Os campos de entrega indicam valores recuperados e validados, com ausência dos números no relatório público. A [CI](https://github.com/Tawfik-Metwally/crypto-radar-ai/actions/runs/46666399365) passou e os 65 testes incluíram as verificações locais com APIs reais de Spot, Binance Futures e Kraken.
