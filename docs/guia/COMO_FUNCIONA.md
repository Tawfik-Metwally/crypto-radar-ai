# Como funciona o Crypto Radar

[← Início](../../README.md) · [Método](METODO.md) · [Evolução](EVOLUCAO.md) · [Uso técnico](USO.md)

## 1. A ideia em linguagem simples

Imagine que você precisa comparar o comportamento de vários ativos. Em vez de abrir dezenas de gráficos e copiar números manualmente, o radar reúne informações disponíveis, realiza cálculos padronizados e produz uma leitura organizada.

Ele não prevê o futuro. Ajuda a formular cenários: o que está acontecendo, o que confirmaria uma hipótese e o que a invalidaria.

## 2. Arquitetura do sistema

```mermaid
flowchart TD
    A["Fontes autorizadas"] --> B["Coleta e normalização"]
    B --> C["Qualidade, horários e lacunas"]
    C --> D["Indicadores e estrutura de mercado"]
    D --> E["Relatórios JSON e Markdown"]
    E --> F["Leitura humana ou assistida por IA"]
    E --> H["Histórico SQLite"]
    H --> F
    F --> G["Decisão simulada e revisão"]
```

- **Coleta:** recupera dados identificando a fonte, o ativo e o horário.
- **Qualidade:** verifica cobertura e registra ausências. Uma informação atrasada não é tratada como atual.
- **Motor:** calcula indicadores de forma determinística — a mesma entrada e configuração produzem o mesmo cálculo.
- **Entrega:** gera um relatório legível e outro estruturado para programas e IA.
- **Histórico:** permite comparar coletas compatíveis, respeitando os limites de retenção e origem.
- **Análise:** interpreta o conjunto de evidências, sem transformar um indicador isolado em ordem.

## 3. Um exemplo didático (inventado)

Suponha que um ativo esteja caindo e seu preço se aproxime de uma região em que anteriormente houve reação compradora. O radar pode mostrar a região, a intensidade do movimento, o volume e o comportamento relativo ao Bitcoin.

Isso não basta para afirmar que a queda acabou. A análise precisa considerar sinais de confirmação, possibilidade de continuação da queda, risco e condições de invalidação. O exemplo é apenas ilustrativo, não um sinal atual.

## 4. Pequeno glossário

| Termo | Em palavras simples |
| --- | --- |
| BTC / altcoin | Bitcoin / outro criptoativo |
| Candle | Resumo de preço e volume de um intervalo |
| Spot | Mercado à vista, sem alavancagem no modelo do projeto |
| Swing trade | Operações que procuram movimentos de dias ou semanas |
| Suporte e resistência | Regiões onde o preço pode encontrar reação |
| Momentum | Intensidade de um movimento |
| Order Book | Ofertas de compra e venda disponíveis em um instante |
| Volume Profile | Distribuição do volume negociado por faixa de preço |
| Paper trading | Simulação de operações sem dinheiro real |
| Backtest | Teste de uma regra sobre dados históricos |
| Blind replay | Simulação histórica que limita a informação ao que o participante pode conhecer naquele momento |
| Drawdown | Queda a partir de um pico de patrimônio |
| NA | Informação não disponível ou não avaliável; não significa zero |

## 5. Onde aprofundar

[Arquitetura técnica inicial](../ARCHITECTURE.md) · [Metodologia de indicadores](../INDICATOR_METHODOLOGY.md) · [Swing spot](../SWING_SPOT.md) · [Regras dos sinais](../SIGNAL_RULES.md)

Os documentos técnicos históricos descrevem suas respectivas versões; o [mapa de evolução](EVOLUCAO.md) resume o recorte atual.
