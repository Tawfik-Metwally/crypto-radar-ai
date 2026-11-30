# Regras dos sinais

Os cinco estados do radar continuam usando o BTC/USD da Bitstamp em 1h, com 4h como confirmação altista. A ordem e as regras do perfil fixo estão no [README](../README.md#estados-do-btcusd). `sintese` apresenta os critérios atingidos, os contrariados e as lacunas para o setup altista. Estrutura, momentum, fluxo, derivativos, contexto institucional e força relativa mantêm evidências independentes. A classificação é determinística e dispensa pontuação de confiança.

## Níveis

O perfil `fixo` usa os níveis da tese configurada. O perfil `dinamico` usa o último topo e fundo de 1h confirmados até a abertura do candle avaliado e dentro da janela de pivôs. A resistência corresponde ao topo. A faixa de suporte vai do fundo até `fundo + 0,25 × ATR anterior`. A invalidação fica em `fundo − ATR anterior`. Se faltar uma entrada ou os níveis ficarem fora de ordem, o resultado é `ESPERA` com lacuna explícita. O JSON registra os níveis efetivamente usados, os pivôs e o ATR de referência.

## Estrutura e acompanhamento

Pivôs de preço são extremos estritos. A tendência fica altista com topo e fundo ascendentes (`HH/HL`) e baixista com topo e fundo descendentes (`LH/LL`). Sequências mistas são laterais. A quebra exige fechamento além do pivô já conhecido e de uma margem de 0,1 ATR anterior. A favor da tendência anterior é `BOS`, contra ela é `CHoCH` e, sem tendência definida, é `ROMPIMENTO`.

O acompanhamento observa até 12 candles após a quebra. Um fechamento de volta além da banda produz `FALSA RUPTURA`. O reteste exige um toque na banda e um fechamento posterior no sentido da quebra. Antes disso, fica `EM FORMAÇÃO`. O término da janela sem resolução aparece explicitamente. O primeiro desfecho encerra o acompanhamento desse rompimento.

## Evidências e hipóteses

- Spring e Upthrust são candidatos quando há varredura de pivô já conhecido, recuperação por fechamento, pavio de pelo menos 40% e volume relativo ≥ 1,2. A duração e a estrutura de uma fase Wyckoff permanecem em avaliação.
- Selling Climax e Buying Climax acrescentam amplitude ≥ 1,5 ATR anterior e volume relativo ≥ 2 a essa rejeição. Descrevem possível exaustão.
- Absorção exige volume relativo ≥ 1,5, agressão contrária de pelo menos 20% do volume e recuperação do pivô com pavio de rejeição ou pequeno deslocamento entre abertura e fechamento. Assim, a hipótese só aparece quando os volumes agressores da própria fonte estão disponíveis.
- OI em queda com preço em alta é compatível com fechamento líquido de posições durante a alta. A identificação de short covering permanece uma hipótese. Um short squeeze exige evidência adicional de liquidações e sequência do preço.

Cada hipótese de preço e volume informa o candle, o pivô utilizado, as evidências e o limite de invalidação. As hipóteses são observações do último candle fechado. Seus resultados posteriores ainda precisam de análise histórica.
