# Metodologia dos indicadores

## Tempo e proveniência

Cada coleta fixa uma referência UTC comum para os candles das duas exchanges. O fim do candle é exclusivo. Uma lacuna interrompe o histórico contínuo. Um candle em formação pode aparecer no relatório para acompanhamento, mas só entra nos cálculos após o fechamento. Funding e OI instantâneos registram também a hora própria de consulta e observação. Consulte [as fontes e as restrições](DATA_SOURCES.md).

## Indicadores e força relativa

| Indicador | Uso e regra |
| --- | --- |
| RSI14 Wilder | Compara momentum a partir dos fechamentos. Seed por média simples de 14 ganhos e perdas e suavização com peso `1/14`. Exige 100 fechados consecutivos por padrão. |
| MACD 12/26/9 | Condensa a diferença entre a EMA12 e a EMA26 do fechamento. A EMA9 da linha é o sinal. Cada EMA começa pela média simples da janela. A divergência usa a linha MACD. |
| ATR14 | Mede a amplitude real e suas lacunas em relação ao fechamento anterior. Aplica RMA com seed por média simples. O ATR disponível antes da barra avaliada fornece a margem do rompimento e dos níveis. |
| Volume relativo | Divide o volume do fechado atual pela média dos fechados anteriores, 20 por padrão. Um volume de referência igual a zero deixa a métrica indisponível. |
| Força relativa | Compara as razões de preços em janelas equivalentes de 1h, 4h, 12h, 24h, 48h, 7d e 30d. Usa Binance Spot e exige alinhamento. O ranking mostra retorno absoluto e variação da razão. Correlação de Pearson e beta usam 30 retornos diários alinhados contra BTC. |

EMA longa, Bollinger, ADX, OBV e Fibonacci estão fora do conjunto atual. VWAP e volume por faixa de preço exigem dados e metodologia próprios. O volume agregado por tempo tem informação insuficiente para reconstruir um perfil de volume negociado por preço.

## Divergências

O detector compara pares consecutivos de topos ou fundos do preço dentro da janela de pivôs. Lê o oscilador exatamente nos candles desses pivôs. Usa o mesmo detector para RSI, linha MACD e CVD em base.

| Padrão | Preço | Oscilador |
| --- | --- | --- |
| Altista clássica | Fundo mais baixo | Valor mais alto nos fundos |
| Altista oculta | Fundo mais alto | Valor mais baixo nos fundos |
| Baixista clássica | Topo mais alto | Valor mais baixo nos topos |
| Baixista oculta | Topo mais baixo | Valor mais alto nos topos |

O segundo pivô começa como candidato. A confirmação exige o número configurado de candles fechados à sua direita. Um fechamento posterior abaixo do segundo fundo invalida a divergência altista. Um fechamento acima do segundo topo invalida a baixista. Os timestamps e o identificador do par permitem observar a transição. A invalidação descreve o que aconteceu depois da confirmação. A seleção retorna o evento mais recente de cada padrão e estado dentro da janela.

## Fluxo e derivativos

- CVD de Binance Spot e Binance Futures usa `2 × volume comprador agressor − volume total` nas unidades da fonte. Registra base e USDT separadamente. A soma exige cobertura contínua e explicita a âncora e o fim. As janelas intradiárias podem ter horários finais diferentes dos da janela semanal. A âncora diária é 00h UTC. O OHLCV da Bitstamp tem volume total e não atribui agressão.
- Funding registra os pagamentos liquidados, a referência publicada no mark price e a próxima cobrança como campos distintos. A taxa efetivamente prevista permanece indisponível nesta integração. Tolerância de cinco minutos admite pequeno desvio de relógio nas janelas com intervalos conhecidos. Mudança de calendário ou lacuna deixa o acumulado indisponível quando a cobertura não pode ser comprovada.
- OI registra timestamp, variação na unidade do contrato e variação nocional publicada. O nocional instantâneo estimado exige um mark price recente no mesmo contrato e amostras separadas por até 60 segundos. A leitura preço/OI compara fechamentos dos perpétuos com os timestamps correspondentes das estatísticas de OI.

Compare os módulos pela entidade, unidade, âncora e ponta da janela. O CVD cobre os trades representados nas klines da Binance. OI não identifica os participantes e a combinação com preço gera hipóteses.

Na Kraken, funding liquidado usa a taxa relativa do histórico horário. A taxa prevista usa o ticker e carrega o horário da observação. O OI histórico usa o fechamento de cada intervalo de analytics em base. O nocional instantâneo é uma estimativa a partir do mark price do mesmo ticker. O CVD soma compras agressoras menos vendas agressoras em base, com intervalos de 5min e, para 7 dias, de 1h. As liquidações são o volume agregado informado pela Kraken, sem inferência de direção ou extrapolação para outras corretoras. Janelas com lacunas ficam marcadas explicitamente. [Analytics da Kraken](https://docs.kraken.com/api-reference/analytics/market-analytics).
