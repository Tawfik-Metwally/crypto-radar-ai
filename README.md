# Crypto Radar AI

**Entenda o mercado de criptoativos antes de tomar decisões.**

Radar de mercado em Python, desenvolvido com apoio de agentes de IA e validação progressiva. Reúne dados, calcula indicadores, organiza evidências e apoia a pesquisa de estratégias de investimento simulado.

**Python 3.11+ · Código aberto MIT · Simulação, sem dinheiro real**

[Como funciona](docs/guia/COMO_FUNCIONA.md) · [Equipe de agentes](docs/guia/EQUIPE.md) · [Fases e validação](docs/guia/EVOLUCAO.md) · [Guia técnico](docs/guia/USO.md)

---

## O problema que queremos resolver

Há muitos gráficos, indicadores e fontes de informação no mercado. O desafio não é apenas ter mais dados, mas saber o que eles significam, quais são confiáveis e se realmente ajudam a tomar decisões melhores.

O Crypto Radar busca organizar essa informação para estudar oportunidades de compra e venda ao longo de dias ou semanas (**swing trade**), sem alavancagem e sem executar ordens reais. Bitcoin é a referência de mercado; Ethereum, PENDLE e FET também fazem parte do universo acompanhado.

## Do dado à decisão

```mermaid
flowchart LR
    A["Mercado<br/>Preços e volume"] --> B["Motor Python<br/>Cálculos verificáveis"]
    B --> C["Radar<br/>Relatórios e evidências"]
    C --> D["Análise assistida<br/>Cenários e riscos"]
    D --> E["Simulação<br/>Decisões registradas"]
    E --> F["Validação<br/>Aprendizado"]
```

O Python realiza os cálculos; a IA interpreta evidências e explica cenários. O resultado é registrado e pode ser revisado. Dados ausentes são identificados, não inventados.

## O que o radar observa

| Pergunta | Informações utilizadas |
| --- | --- |
| Qual é a direção do mercado? | Tendência, estrutura de preços, médias e força relativa |
| Existe pressão de compra ou venda? | Volume, momentum e fluxo de negociação |
| Onde estão regiões importantes? | Suportes, resistências, preço médio e concentração de volume |
| Como está o contexto geral? | Derivativos, liquidez, macroeconomia e fundamentos, conforme cobertura |
| Qual é o risco? | Volatilidade, cenários, invalidação e gestão simulada |

Nem toda informação está disponível em todas as fontes ou versões. O [mapa de evolução](docs/guia/EVOLUCAO.md) distingue o que foi implementado, testado e o que ainda precisa ser validado.

## Um projeto desenvolvido por papéis especializados

```mermaid
flowchart TD
    U["Pessoa responsável<br/>Objetivos e autorizações"] --> C["Coordenador<br/>Pesquisa e arquitetura"]
    C --> I["Implementação<br/>Código e testes"]
    I --> V["Auditor<br/>Revisão independente"]
    V --> C
    C --> T["Trader<br/>Análise e simulação"]
    T --> C
```

A equipe divide planejamento, implementação, análise e auditoria. Existe ainda um ambiente experimental isolado para testar decisões sem revelar resultados futuros. [Conheça os papéis e os limites de acesso.](docs/guia/EQUIPE.md)

## Comece por aqui

| Quero entender... | Leia |
| --- | --- |
| O projeto sem precisar saber programação ou cripto | [Como funciona](docs/guia/COMO_FUNCIONA.md) |
| Como os agentes colaboram e como o projeto está organizado | [Equipe e arquitetura de trabalho](docs/guia/EQUIPE.md) |
| O que já foi entregue e o que ainda falta | [Fases, evidências e próximos objetivos](docs/guia/EVOLUCAO.md) |
| Como instalar, executar e testar o motor | [Guia técnico](docs/guia/USO.md) |

### Executar localmente

Com Python 3.11 ou superior, na raiz do repositório:

```sh
python -m crypto_radar relatorio
```

O comando consulta fontes de mercado e grava relatórios em `relatorios/`. Para executar os testes offline:

```sh
python -m unittest discover -s tests -v
```

## Estado e transparência

O motor possui testes automatizados e uma rotina de geração de relatórios. Há também pesquisa de estratégias e validação experimental em andamento. **Testes técnicos e simulações não demonstram, por si só, rentabilidade futura.** A vantagem econômica da estratégia ainda precisa ser estabelecida.

O código público está separado dos dados restritos, das decisões operacionais privadas e das evidências experimentais. O MIT cobre o software deste repositório, não concede direitos sobre dados de terceiros.

[Licença MIT](LICENSE) · [Fontes](docs/DATA_SOURCES.md) · [Permissões de dados](docs/PERMISSOES_DADOS.md)

*Projeto de pesquisa e simulação educacional, não serviço de investimento ou promessa de retorno.*
