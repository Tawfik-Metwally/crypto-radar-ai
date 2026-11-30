# Roteiro e critérios de aceitação

## Swing spot após a revisão Open Source First

| Entrega | Critério | Situação |
| --- | --- | --- |
| Relatório operacional | Quatro ativos, estados independentes, níveis causais, score com cobertura, separação de alvos e schema. | Primeira fase disponível. Os pesos ainda são heurísticos. |
| Rotação | Pares sincronizados, relações de retorno e fontes de capitalização/dominância identificadas. | Seis pares, beta/correlação e cenários disponíveis. Dominância em prova de conceito. |
| Histórico | Comparação entre execuções e separação de compatibilidade por módulo. | SQLite local e artefato de curta retenção. Histórico durável em nuvem pendente. |
| Pesquisa | Baixar histórico autorizado, exportar entrada ao Freqtrade e comparar sinais em janelas temporais separadas. | Arquivo e motor verificados. Walk-forward, calibração e avaliação de setups completos ainda pendentes. |
| Derivativos e contexto | Permissão de uso, contratos comparáveis e timestamps atualizados. | Kraken com escopo público de cobertura. Coinalyze aguarda validação autenticada. ETFs, macro e notícias permanecem em pesquisa. |

[Decisões e provas de conceito](architecture/open_source_assessment.md).

## Entregas da base técnica

| Fase | Dependências | Critérios verificáveis |
| --- | --- | --- |
| 1. Núcleo técnico | OHLCV oficial e testes de referência | Fechamentos UTC em 5min/15min/30min, divergências RSI em quatro padrões, pivôs datados, BOS/CHoCH, checklist, comparação reproduzível e armazenamento persistente. A classificação continua em 1h/4h. |
| 2. Fluxo e derivativos | Dados de agressão e contratos identificados por mercado | CVD em base e cotação com unidade e âncora, funding liquidado e estimado separados, OI em unidades e notional separados, liquidações com cobertura explícita e janelas comparáveis. |
| 3. Inteligência estrutural | Histórico, pivôs e fluxo verificados | Retestes e falsas rupturas causais. Padrões VSA e Wyckoff acompanhados de evidência favorável, contrária e invalidação. Absorção, capitulação e short covering aparecem como hipóteses. |
| 4. Contexto externo | Fonte licenciada quando exigida, calendário de pregões e políticas de validade | ETF com data do pregão e estado de divulgação, notícias e macro com data do evento, comparação sem reuso indevido de dados velhos, heatmaps rotulados como modelos. |
| 5. Validação histórica | Séries preservadas, regras versionadas e relógio de confirmação | Reprodução passo a passo, separação cronológica de desenvolvimento/calibração/validação, comparação com baselines e métricas como frequência, MFE, MAE e latência. |

As regras atuais de RSI, pivôs e estrutura principal do BTC usam exclusivamente Bitstamp BTC/USD. A camada de fluxo pode observar Binance Spot e Futures com seus próprios mercados e horários. Uma evidência ausente fica explicitamente indisponível. O projeto continua analítico, com operações de leitura.
