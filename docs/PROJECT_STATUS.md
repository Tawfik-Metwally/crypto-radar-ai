# Status do projeto

## Entregas e limites

| Fase | Implementado | Pendências |
| --- | --- | --- |
| 1. Técnico | 5min/15min/30min, divergências RSI e MACD, pivôs causais, BOS/CHoCH, perfil fixo ou dinâmico, checklist, comparação SQLite por configuração | Histórico de longo prazo no executor de nuvem e registro completo do ciclo de cada setup. |
| 2. Fluxo e derivativos | CVD Spot e Futures, funding liquidado, referência mark price, OI e leitura cruzada de preço/OI na Binance. A Kraken oferece funding liquidado e previsto, OI, CVD e volume agregado de liquidações em quatro contratos. | Persistência de eventos individuais de liquidação e entrega automatizada dos valores completos da Kraken em um canal de acesso restrito. |
| 3. Estrutura | Retestes, falsas rupturas e hipóteses de Spring, Upthrust, clímax e absorção | Fases completas de Wyckoff, confirmação posterior das hipóteses de preço e volume e teste de episódios de squeeze. |
| 4. Contexto | Ponto de extensão e critérios de reavaliação no JSON | Conectores e cache de ETFs, dominância, macro, notícias, desbloqueios e heatmaps. |
| 5. Validação | Replay offline dos cinco estados com frequência e retornos, MFE e MAE em 1h, 4h, 12h e 24h | Backtests dos eventos individuais, bases históricas longas, baselines, análise por regime e validação fora da amostra. |

O ranking de altcoins já inclui retorno absoluto, força relativa e correlação/beta nas janelas documentadas. Detecção de mudanças de liderança e rupturas do par relativo permanecem pendentes. O replay descritivo ainda não fornece avaliação de precisão ou rentabilidade.

## Persistência fora da máquina local

| Alternativa | Operação e custo | Limite |
| --- | --- | --- |
| SQLite em pasta local ou executor durável | Sem serviço de banco. Reusa a base com `--historico`. Banco coordena leitores e escritores. | Um executor durável precisa estar online. Um runner temporário do GitHub perde o banco após a execução. |
| Armazenamento de objetos versionado e escrita restrita | Cobrança por bytes e requisições conforme a conta. A integração pode usar identidade federada e gravações por timestamp. | Requer escolha de conta, política de retenção e controle de concorrência. |
| Cache/artefatos do Actions | Operação simples. Uso adequado para distribuir o relatório de cada execução. | Retenção e evicção impedem usá-los como base histórica de longo prazo. |
| Adicionar cada relatório ao Git | Histórico acessível pelo repositório. | Crescimento contínuo e permissão de escrita na execução. Complica concorrência, retenção e uso como arquivo de portfólio. |

O SQLite atual guarda indicadores comparáveis, classificação e estados dos eventos selecionados. Para replay, preserve as séries exportadas com `--incluir-ohlcv`. A opção de nuvem ainda depende de definir a conta de armazenamento e o período de retenção. [Artefatos e dados de workflows no GitHub Actions](https://docs.github.com/en/actions/concepts/workflows-and-actions/workflow-artifacts).

## Consumo no ChatGPT

1. Confirme que o fechado de 1h da Bitstamp termina na hora esperada. Observe a referência UTC e o status do período.
2. Use `radar_btc` e `sintese` para ler a classificação, a estrutura e as evidências. Consulte o JSON detalhado para timestamps de pivôs, divergências e derivados.
3. Use `comparacao` para distinguir mudanças de ciclo, novas evidências e repetição de candles. Se faltar histórico persistente, declare a lacuna.
4. Consulte fontes externas quando aparecer uma mudança relevante de cenário ou quando o contexto ausente for necessário para decidir se a tese segue válida. Registre a fonte, a hora da observação e, para ETF, o pregão e o estado de divulgação. Campos em branco ficam sem valor.
5. Compare CVD, funding e OI na mesma janela e mercado contratual quando aplicável. Trate hipóteses de absorção, capitulação e short covering com a evidência e as condições descritas em [Regras dos sinais](SIGNAL_RULES.md).

A configuração do chat de análise vive fora deste repositório. As chaves `radar_btc`, `mercados`, `periodos` e `ultimo_fechado` seguem disponíveis aos consumidores do JSON. Confira o `estado` de cada módulo. [Metodologia](INDICATOR_METHODOLOGY.md).
