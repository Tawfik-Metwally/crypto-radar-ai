# Swing spot · método da 2.2

O bloco `swing_trade` avalia BTC, ETH, PENDLE e FET. O bloco `radar_btc` continua disponível com a leitura de 1h/4h. O BTC estrutural usa Bitstamp BTC/USD. CVD e relações de preço usam Binance Spot. Os setups são avaliações do cenário com candles fechados. O sistema aceita deixar `melhor_candidato` vazio.

## Camadas

| Camada | Dados e regra |
| --- | --- |
| Regime | Semanal e diário. A direção dos pivôs e o evento estrutural vigente ficam separados. A EMA50 semanal participa da leitura de transição. RSI, MACD, EMA20/50, volatilidade e distância ao máximo recente ficam no contexto. |
| Setup | Diário, 4h e 2h. Uma quebra de 4h é recente por três candles. Uma divergência confirmada é ativa por até dez candles, desde que não tenha sido invalidada. Hipóteses de preço/volume usam os eventos existentes. |
| Timing | 1h, 30min e 15min. Observa recuperação da estrutura de fechamentos. A extensão é medida em ATR de 1h. |
| Estado operacional | Uma candidatura exige espaço, invalidação e agressão spot na janela de 4h. Confirmação em avaliação exige reteste, rompimento ativo e timing. Dados ausentes, falsa ruptura e quebra baixista recente têm tratamento próprio. |

## Níveis e alvos

O preço de referência é o fechamento de 1h da fonte técnica. As áreas usam pivôs confirmados e ATR de 1h. Stop operacional é o fundo de 1h menos o múltiplo configurado do ATR. A invalidação usa um fundo de 4h ou diário abaixo ou no nível do stop ilustrativo. A primeira resistência de 4h, diário ou semanal define o espaço técnico usado no filtro. Níveis de 1h anteriores ao objetivo ficam visíveis como obstáculos intermediários.

Os alvos de 10%, 20%, 30% e 50% na referência horária são preços aritméticos. Os cenários de entrada comparam o alvo matemático de 10%, 20% e 30% ao caminho de pivôs confirmados, agrupados por preço e avaliados com custos. Os extremos e o ponto médio da faixa usam preços próprios para risco e retorno. A primeira resistência é um obstáculo de percurso. A confirmação operacional usa o caminho selecionado e o saldo de agressão. Uma entrada hipotética pode ser acompanhada com `--posicoes posicoes.local.json`. O arquivo recebe um objeto por ativo com `preco_entrada` e `entrada_utc`. MFE e MAE exigem cobertura integral de candles após a entrada. O exemplo abaixo é fictício.

```json
{"BTC": {"preco_entrada": 58000, "entrada_utc": "2026-11-30T16:00:00Z"}}
```

## Ranking

O score usa `swing_pesos` da configuração. Estrutura altista, lateral e baixista são mapeadas para 1, 0,5 e 0. Variações relativas longas e curtas são normalizadas em torno de zero usando escalas de 40 e 20 pontos percentuais. CVD normalizado é mapeado de −1 a 1 para 0 a 1. Espaço técnico atinge 1 em duas vezes o objetivo. Risco-retorno atinge 1 na razão 4. A liquidez usa o logaritmo do volume de cotação das últimas 24h da Binance Spot, com escala 4–9. Essa referência não mede spread ou slippage.

O score divide apenas pelos pesos observados e aplica uma penalidade de até 25 pontos pela cobertura faltante. O relatório registra as contribuições, a penalidade, a grade simultânea de variações de ±20% e exclusões de componentes. Potencial e risco-retorno vêm do alvo técnico líquido no ponto médio da faixa em foco. O estado de setup e a cobertura mínima de 65% determinam se entra na lista de candidatos. Pontuação não representa probabilidade de ganho.

## Rotação, cenários e histórico

`rotacao_mercado` usa os fechamentos sincronizados de seis pares relativos. Os indicadores e extremos são da série de razões de fechamentos. A liderança de preço considera os últimos sete dias apenas nos quatro ativos. `beta_correlacao` usa retornos diários sincronizados nas janelas de 7 a 180 dias e separa amostras de alta e baixa do BTC. Pearson, Spearman, volatilidade, tracking error e drawdown são descritivos.

`cenarios_btc` permite configurar percentuais ou preços hipotéticos de BTC. A família matemática compõe o movimento de BTC com força relativa em três hipóteses. A regressão usa retornos de sete dias sem sobreposição e exclui movimentos fora do domínio histórico da amostra. A família empírica é opcional e vem do estudo de repiques. O beta diário permanece como diagnóstico descritivo, com estabilidade separada.

O SQLite compara módulos separadamente. A assinatura técnica permanece compatível com a geração anterior. O histórico de swing usa versão, configuração e proveniência próprias. No GitHub, o banco compacto viaja num artefato com sete dias de retenção para comparação recente. A pesquisa de longo prazo usa arquivos autorizados e ambiente separado. [Revisão da arquitetura](architecture/open_source_assessment.md).
