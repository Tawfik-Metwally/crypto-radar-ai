# Projeção analítica candidata da Trader View

O índice, o overview e a política A2 versionados com `2` representam uma proposta
para FULL, incluindo AUTO que resolveu para FULL. O recibo de transporte mantém
seu formato atual e continua escolhendo a versão pela presença da extensão F5.
O leitor que só entende o índice original deve rejeitar a versão 2. PULSE e a
política versão 1 continuam no caminho original. A aprovação do schema e a
paridade do leitor ECMAScript são etapas independentes.

## Matriz e esquema executável

`crypto_radar.trader_analytics.SPECS` é a matriz finita. Cada chave contém o arquivo
e o caminho JSON completos, sem curingas. Cada valor registra a fonte, a origem
no código, a unidade e a regra executada no produtor e no leitor. A tabela
resume famílias dessa matriz.

| Família | Identidade e caminho no original | Tipo e controles |
| --- | --- | --- |
| RSI/MACD | Bitstamp Spot e Binance Spot, `mercados/<mercado>/periodos/<período>/divergencias/<indicador>` | Estado, pares avaliados e até 12 eventos. Pivôs na mesma série, ID reconstituído, relação preço/indicador, confirmação e invalidação no corte. |
| Estrutura | Mesmos mercados e períodos, `estrutura/estrutura_pivos/{suporte,resistencia,eventos}` e `estrutura/triangulo` | Pivôs de tipo esperado, eventos BOS/CHoCH/rompimento ordenados, IDs reconstruídos, janela causal de acompanhamento, limites do triângulo e enum de posição. Níveis na cotação do mercado. |
| Níveis dinâmicos | Bitstamp BTC/USD 1h, `estrutura/niveis_dinamicos` | Registro em USD com pivôs, ATR anterior, ordem e relações verificadas. Disponibilidade na abertura do último fechado. |
| Preço e volume | Mesmos mercados e períodos, `preco_volume` | Estado, hipóteses no último fechado e observações quando presentes. Enum da categoria e direção, pivô anteriormente conhecido e razões limitadas. |
| AVWAP | Binance Spot 1h e 4h, `avwap/slots/<slot>` do catálogo oficial | Valor em USDT, distância/inclinação percentuais e cruzamento em enum. Identidade, cotação, âncora, tamanho e fechamento da janela conferidos. |
| CVD spot | Binance Spot, `fluxo_cvd/janelas/<janela>` de 15m a 7d | Base, cotação USDT, delta normalizado e base/h. Fonte, produto spot e unidade verificados na projeção. Janela fechada e atual. |
| Força relativa e ranking | Binance Spot ETH, PENDLE e FET contra BTC e, quando aplicável, ETH. `forca_relativa/janelas/<referência>/<janela>` e `ranking_altcoins/ativos` | Intervalo sincronizado, razão e retornos percentuais. Ranking com até três ativos únicos e ordenação decrescente. |
| Cobertura e P04 | `cobertura_modulos` e `analitica_p04_entrega/estado_por_escopo` | Contagens por módulo e enums fixos, com consistência entre seleção e status P04 no produtor. |
| Derivativos agregados | Coinalyze, `ativos/<ativo>` selecionado por `coinalyze/<ativo>` | Variações de OI, série agregada USD 15m, CVD em unidades base 1h/4h, liquidações USD e funding diário ponderado em % estimado por 8h. Distingue amostra de mercado global. Venues conhecidos, distintos, sem Kraken, com ordem e corte. |
| Derivativos Kraken | `mercados/<contrato>` selecionado por `kraken/<ativo>` | CVD e variações de OI em unidades base e liquidações direcionais somente com cobertura e soma reconciliadas. Símbolo perpétuo, ativo e USD verificados no produtor. |
| F5 | Índice e política F5 existentes, escopos técnicos 4h/1d | L1 e Q1 preservados. Q1 exige todas as identidades necessárias e direitos correspondentes. L6 conserva exigência textual e precisão original. |

Registros compostos têm chaves fechadas. Listas têm cardinalidade explícita,
ordem de origem preservada e validação por evento ou observação. Os campos
auxiliares declarados em `Rule.discarded` são descartados no produtor e proibidos
no leitor. IDs são reconstruídos, enums são fechados, números são finitos e
timestamps UTC canônicos são validados contra o corte. Registros posteriores ao
corte, dados de outra identidade, campos inesperados e arrays não tipados não
entram no resultado. A autoridade, os hashes e o inventário autenticado
continuam obrigatórios. O schema não substitui auditoria independente do
produtor, correção da fonte ou verificação financeira.

As regras de períodos desta versão admitem `lados_pivo=2` no relatório
manifestado. A confirmação ocorre na terceira fronteira após a abertura do
candle do pivô, inclusive em mensal. Formação exige que ainda faltem candles à
direita. AVWAP de ruptura 1h confirma no fechamento do candle da ruptura.
Listas vazias distinguem insuficiência de dados de ausência de sinal pelo
estado tipado do produtor, com contagem apenas quando presente.

O produtor omite campos não autorizados ou inválidos. Uma seção sem projeção
válida sinaliza o motivo aplicável, incluindo `NA_VALIDACAO`, `NA_DIREITO_PENDENTE`,
`NA_NAO_DISPONIVEL`, `NA_EXPIRADO` ou `NA_LIMITE`. Se uma concessão expirar após a
emissão, o leitor confere os bytes e o schema originais, retira os campos
expirados e preserva os campos ainda válidos naquela seção. O publicador recusa
uma página preparada que contém valores expirados no momento da entrega.
Falhas de vínculo F5 continuam isoladas da base. O índice vincula os caminhos
efetivamente projetados em `grant_paths`. A validade publicada deve ser
exatamente o mínimo dos grants vinculados e do índice. O leitor não abre
páginas quando todos esses grants venceram. A validade dos campos que
restarem continua limitada pelo recibo e pelos artefatos.

## Direitos, capacidade e lacunas

Os 542 caminhos do recorte vigente são preservados. Caminhos novos dependem
de evidência específica e vigência prospectiva no candidato privado,
para cálculo derivado, armazenamento Git privado e análise pessoal por IA.
Não há concessão herdada ou reuso. Frescor de dados e TTL continuam
independentes da vigência.

| Campo ou módulo pendente | Condição necessária |
| --- | --- |
| Preço de tick, OHLC, candle fechado/em formação, preços de marca/índice e volume original | Evidência específica para exportação de observações originais. Derivados AVWAP e níveis não incluem o fechamento original. |
| Funding atual/previsto e OI atual da Coinalyze | Vincular explicitamente e validar os timestamps de todas as observações elegíveis com o corte. O agregado atual não contém esse testemunho suficiente. |
| Long/short global e séries por contrato | Long/short agregado não é produzido. As séries por contrato misturam observações originais e convenções específicas. |
| Contexto institucional, dominância e demais fontes | Mapa de proveniência e direito por indicador, com corte e unidade verificáveis. Texto original, dados de terceiros e séries autorais não foram autorizados por extensão. |
| F5 L6, semanal/mensal, book, trades e fontes lentas | Precisão e direitos textuais independentes para L6. Sem eles, o grant técnico L1 não autoriza o resultado. Componentes sem captura elegível continuam indisponíveis. |
| Histórico SQLite | SHA256 independente, origem autenticada e escopo de retenção e reuso comprovado. O histórico agregado que acompanha a coleta corrente deriva do sidecar atual, sem leitura do SQLite nem reaproveitamento de commits anteriores. |
| Carteira, recibos financeiros, ledger e provas | Evidência de V3/CR-PROOF-V1 e direitos de preço/FX por campo. O checkpoint Git, isoladamente, não comprova esses requisitos. |

Páginas mantêm 128 KiB. O orçamento do publicador continua 4 MiB e 512 arquivos.
A projeção candidata reserva espaço para o índice, o overview, o recibo e a
extensão F5. Os campos da política anterior são reservados primeiro. Sob
pressão, um complemento omitido é indicado por `limited` na seção que mantém
campos anteriores, ou por `NA_LIMITE` se a seção inteira ficar sem espaço. Leituras
seletivas por ativo e família reduzem a necessidade de baixar páginas alheias,
mas a quantidade de chamadas e a latência do host agendado dependem de prova
específica. O prazo do runner, as reservas e os controles legados seguem vigentes.
