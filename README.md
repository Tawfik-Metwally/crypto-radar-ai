# Crypto Radar AI

[![CI](https://github.com/Tawfik-Metwally/crypto-radar-ai/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Tawfik-Metwally/crypto-radar-ai/actions/workflows/ci.yml)

Radar de mercado cripto em Python. Coleta candles de APIs públicas, calcula indicadores de forma determinística e gera um relatório em Markdown e JSON com evidências, horários e lacunas explícitas. É um projeto de pesquisa e simulação, sem dinheiro real e sem execução de ordens.

**Python 3.11+ · biblioteca padrão no núcleo · SQLite · JSON Schema · GitHub Actions · licença MIT**

---

## Em um minuto

- **O que faz.** Acompanha o BTC (Bitstamp e Binance) como referência e mede ETH, PENDLE e FET contra ele, do intradiário ao semanal.
- **Como calcula.** RSI e ATR de Wilder, EMA, MACD, volume relativo, força relativa contra o BTC, pivôs, estrutura de mercado (BOS/CHoCH) e divergências. A mesma entrada gera sempre o mesmo resultado.
- **O que entrega.** `radar.md` para leitura humana e `radar.json` validado por JSON Schema, com fonte, horário UTC e motivo de cada dado ausente.
- **Como foi testado.** Mais de 400 testes com `unittest`, todos offline, e CI em Python 3.11 e 3.13.
- **Como foi construído.** Com assistência de IA em papéis separados e uma memória de projeto independente de modelo ([detalhes abaixo](#como-este-projeto-é-construído)).

## Executar

Na raiz do repositório, com Python 3.11 ou superior. O núcleo não tem dependências externas.

```sh
python -m crypto_radar relatorio            # consulta APIs públicas e grava em relatorios/
python -m crypto_radar relatorio --derivativos kraken   # acrescenta funding, open interest e CVD
python -m crypto_radar --help               # outros comandos (pulso, replay, repiques, validar-rsi)
```

Os testes rodam sem acesso à rede. Os que consultam APIs reais só rodam se você ativar `RUN_LIVE_TESTS=1`.

```sh
pip install -r requirements-dev.txt         # só jsonschema, para validar o schema nos testes
python -m unittest discover -s tests
```

## Exemplo de saída

Trecho real do `radar.md` gerado em 16/12/2026 (ilustração do formato, não é recomendação).

```text
Referência UTC 2026-12-16T02:27:41Z
Cobertura de candles fechados 45/45

| Ativo | Regime macro                 | Leitura do setup           | Referência 1h | Stop técnico | Espaço técnico | Score |
| BTC   | POSSÍVEL TRANSIÇÃO DE REGIME | ESPERA — SEM SETUP         | 44.553,12     | 43.096,32    | 3,52%          | 49,43 |
| ETH   | POSSÍVEL TRANSIÇÃO DE REGIME | ESPERA — SETUP EM FORMAÇÃO | 1.390,60      | 1.355,13     | 5,51%          | 49,40 |

- Divergência altista ativa · VERIFICADO E NÃO ATINGIDO
- CVD Spot positivo · VERIFICADO E ATINGIDO
- Stop e invalidação disponíveis · NÃO VERIFICADO
```

Cada critério aparece como atingido, não atingido ou não verificado. Um dado ausente nunca vira zero.

## Arquitetura do motor

```mermaid
flowchart LR
    A["APIs públicas<br/>Bitstamp, Binance, Kraken"] --> B["market<br/>candles normalizados em UTC"]
    B --> C["analysis · indicators<br/>structure · divergence"]
    C --> D["swing<br/>regime, setup, cenários"]
    D --> E["report<br/>radar.md e radar.json"]
    E --> F["history<br/>SQLite e comparação entre coletas"]
```

| Módulo | Responsabilidade |
| --- | --- |
| `market` | Clientes HTTP, normalização de candles e fronteiras de período em UTC |
| `analysis`, `indicators` | RSI e ATR de Wilder, EMA, MACD, volume relativo, força relativa, pivôs |
| `structure`, `divergence` | Tendência por pivôs, rompimentos e divergências com horário de confirmação |
| `swing` | Regime por horizonte, níveis técnicos, cenários e ranking explicável |
| `report` | Coleta paralela dos mercados, consolidação e gravação dos relatórios |
| `history`, `replay` | Comparação com coletas anteriores em SQLite e replay dos estados de 1h |
| `storage` | Escrita atômica, o arquivo completo é gravado antes de substituir o destino |
| `paper*` | Carteira simulada que só avança com candles já fechados |

Algumas decisões que valem citar.

- **Determinismo e causalidade.** Indicadores usam só candles fechados, e eventos como divergências carregam o horário em que foram confirmados, para evitar lookahead.
- **Proveniência.** Cada número traz mercado, endpoint e horário. Cobertura e qualidade de cada módulo aparecem separadas.
- **Contratos versionados.** `schemas/radar.schema.json` valida o relatório e continua aceitando a versão anterior do arquivo.
- **Validação externa.** Um estudo walk-forward com Freqtrade em [`experiments/open_source`](experiments/open_source/README.md) checa a auditoria temporal com uma ferramenta de mercado.

## Como este projeto é construído

O motor é Python puro e determinístico, sem chamadas a modelos de IA em tempo de execução. A IA entra no processo de desenvolvimento.

```mermaid
flowchart TD
    U["Eu<br/>objetivos, aprovação e decisões"] --> C["Coordenador<br/>pesquisa e especificação"]
    C --> I["Implementador<br/>código e testes"]
    I --> A["Auditor<br/>revisão independente"]
    A --> U
    K[("Repositório de conhecimento<br/>contexto, decisões, estado, prompts")] -.-> C
    K -.-> I
    K -.-> A
```

**Papéis separados.** Uso o ChatGPT em conversas separadas, cada uma com um papel fixo. Uma conversa planeja e especifica, outra implementa e testa, e outra audita a entrega sem ter participado dela. Quem implementa não aprova o próprio trabalho.

**Custo controlado.** Quase tudo roda em modo chat, sem custo de API. O modo agente só entra quando o chat não consegue fazer a tarefa.

**Memória fora do modelo.** As conversas de IA chegam a um limite e perdem o contexto. Para não depender disso, cada papel registra o andamento num repositório privado de conhecimento, com o contexto do projeto, o registro de decisões, o estado atual, o backlog e um prompt padrão por papel. Quando uma conversa acaba, eu abro outra, envio esse prompt e o agente assume o papel e continua de onde o anterior parou. Como o papel está nos arquivos e não no modelo, qualquer IA consegue fazer essa função.

Eu defino os objetivos, reviso cada entrega e decido o que entra no código. [Mais sobre os papéis e os limites de acesso.](docs/guia/EQUIPE.md)

## Estado do projeto

- **Pronto e testado.** Coleta, indicadores, estrutura de mercado, relatórios, histórico SQLite, derivativos opcionais e carteira simulada.
- **Em pesquisa.** Fontes adicionais de contexto, coleta incremental para um ambiente privado e um protocolo de replay cego para testar decisões sem informação futura.
- **Ainda não demonstrado.** Que a estratégia gere vantagem econômica. Testes de cálculo e simulações não provam rentabilidade.

O código público fica separado dos dados licenciados, das decisões da carteira simulada e das evidências experimentais, que ficam em repositórios privados.

## Mais documentação

[Como funciona, para quem não é da área](docs/guia/COMO_FUNCIONA.md) · [Fases e validação](docs/guia/EVOLUCAO.md) · [Guia técnico](docs/guia/USO.md) · [Metodologia dos indicadores](docs/INDICATOR_METHODOLOGY.md) · [Fontes](docs/DATA_SOURCES.md) · [Permissões de dados](docs/PERMISSOES_DADOS.md)

*Projeto de pesquisa e simulação educacional. Não é serviço de investimento nem promessa de retorno.*
