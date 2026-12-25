# Fases, entregas e validação

[← Início](../../README.md) · [Como funciona](COMO_FUNCIONA.md) · [Método](METODO.md)

**Panorama público, 24/12/2026.** Este mapa descreve o projeto completo, incluindo atividades de pesquisa separadas do código público. Não implica que todas as funções estejam disponíveis em uma instalação local.

## 1. Roadmap

| Fase | Objetivo | Situação |
| --- | --- | --- |
| 1 | Motor e fontes básicas | Operacional |
| 2 | Carteira e integridade da simulação | Operacional no ambiente próprio |
| 3 | Análise técnica e contexto estratégico | Operacional |
| 4 | Eficiência e qualidade das coletas | Integração técnica concluída, avaliação de suficiência com ressalvas |
| 5 | Inteligência de mercado | Módulos selecionados implantados. O painel do BTC reúne preço, futuros, livro, liquidações, notícias, ETFs, juros e dólar |
| 6 | Aperfeiçoamento da estratégia | Busca no histórico encerrada em 24/12/2026. Nenhuma estratégia aprovada |
| 7 | Validação científica | Estudos com critério prévio concluídos no histórico. Duas pistas em observação em dados novos |
| 8 | Automação e monitoramento | Coleta local de hora em hora em uso. Sem envio de ordens |

```mermaid
flowchart LR
    A["1–4<br/>Base operacional"] --> B["5<br/>Inteligência de mercado"]
    B --> C["6<br/>Hipóteses de estratégia"]
    C --> D["7<br/>Validação científica"]
    D -->|"Aprendizado"| C
    D --> E["8<br/>Coleta local e painel"]
```

As fases podem avançar em paralelo quando independentes. Não são percentuais de conclusão.

## 2. Quatro níveis de maturidade

| Nível | Significado |
| --- | --- |
| Implementado | Código existente para a capacidade |
| Validado tecnicamente | Evidência de funcionamento no escopo testado |
| Implantado | Integrado ao ambiente correspondente, sem presumir cobertura contínua |
| Validado cientificamente | Evidência suficiente para a hipótese avaliada. Vale para a faixa de preço do painel, no período medido, e não para uma estratégia |

## 3. Capacidades e limites

| Área | Entregas | Limites relevantes |
| --- | --- | --- |
| Análise técnica | Indicadores, estrutura, força relativa e cenários | Não constituem prova de vantagem econômica |
| Fluxo e derivativos | Volume, CVD, funding, OI e liquidações conforme fonte | Cobertura e comparabilidade variam |
| Microestrutura | Métodos de Order Book, Volume Profile e Footprint; observações reais no ambiente autorizado | Snapshot não garante execução; cobertura parcial explícita |
| Fundamentos e macro | Integrações selecionadas de contexto e métricas on-chain | Algumas séries e fundamentos ainda pendentes |
| Simulação | Gestão de posição, registros e verificações de integridade | Não há ordens reais |
| Pesquisa científica | [Estudos 6 a 37](../pesquisa/ESTUDOS.md) com dados históricos, incluindo os que falharam | Muitas ideias nos mesmos anos. A confirmação depende de dados novos |
| Painel do BTC | [Faixa de preço, chance por nível, fases e conferência das previsões](../../painel/README.md) | Não prevê direção. Níveis distantes têm erro maior |

## 4. O que significa validar?

```mermaid
flowchart TD
    A["Hipótese definida"] --> B["Teste de cálculo<br/>A fórmula funciona?"]
    B --> C["Teste de integração<br/>Os componentes se comunicam?"]
    C --> D["Observação real autorizada<br/>O dado tem qualidade?"]
    D --> E["Experimento controlado<br/>A hipótese funciona?"]
    E --> F["Avaliação independente<br/>Risco, retorno e limites"]
```

Cada tipo de teste responde a uma pergunta diferente. Aprovar um cálculo não prova rentabilidade; aprovar uma recuperação de dados não prova uma estratégia.

### Evidência pública verificável

- [CI do motor em 14/12/2026](https://github.com/Tawfik-Metwally/crypto-radar-ai/actions/runs/49305659534): commit `90515027f5252082e200ac495141604d95efed1d`, 437 casos contabilizados por versão Python (3.11 e 3.13), 434 aprovados e três testes externos opt-in ignorados, zero falhas. Evidência histórica datada, não afirmação sobre todos os commits futuros.
- [Estudos de estratégia](../pesquisa/ESTUDOS.md): perguntas, resultados e erros corrigidos, em números agregados.
- [Demonstração do painel](../../painel/README.md): funciona sem internet, com dados inventados, e tem testes próprios.
- [CI atual](https://github.com/Tawfik-Metwally/crypto-radar-ai/actions/workflows/ci.yml): consulte o resultado mais recente e seu commit.
- [Benchmark Freqtrade](../../experiments/open_source/README.md): 405 candles diários, três janelas de treino de 180 dias e três blocos de teste de 60 dias; 11 operações nos blocos de teste e auditoria temporal sem lookahead detectado na amostra examinada, conforme documentação do benchmark. Não é validação da estratégia completa.
- [Validação e replay do motor](../VALIDATION.md): metodologia e escopos de validação documentados.
- [Validação operacional histórica](../VALIDACAO_OPERACIONAL.md): comparação de cálculos, fontes e sinais com os limites de cada teste.

Os resultados dos estudos são publicados em números agregados. Dados de terceiros, registros de operação e documentos internos continuam fora daqui.

## 5. Próximos objetivos

Acompanhar em dados novos as duas regras em observação e a faixa de preço do painel, sem mudar os números delas no caminho. Guardar dados que não existem no passado, como liquidações e notícias, para estudos futuros.

A coleta incremental e a entrega privada já possuem implementações e aceites técnicos; não são somente intenções futuras. Nenhuma estratégia tem eficácia demonstrada.

Automação avançada fica condicionada à utilidade, segurança e autorização. O projeto busca custo adicional zero, mas a disponibilidade de fontes e franquias precisa ser conferida.

*Estado de pesquisa, não promessa de desempenho nem autorização de execução.*
