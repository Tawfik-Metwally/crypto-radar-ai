# Fases, entregas e validação

[← Início](../../README.md) · [Como funciona](COMO_FUNCIONA.md) · [Equipe](EQUIPE.md)

**Panorama público — 15/12/2026.** Este mapa descreve o projeto completo, incluindo atividades de pesquisa separadas do código público. Não implica que todas as funções estejam disponíveis em uma instalação local.

## 1. Roadmap

| Fase | Objetivo | Situação |
| --- | --- | --- |
| 1 | Motor e fontes básicas | Operacional |
| 2 | Carteira e integridade da simulação | Operacional no ambiente próprio |
| 3 | Análise técnica e contexto estratégico | Operacional |
| 4 | Eficiência e qualidade das coletas | Integração técnica concluída, avaliação de suficiência com ressalvas |
| 5 | Inteligência de mercado | Em desenvolvimento, módulos selecionados implantados |
| 6 | Aperfeiçoamento da estratégia | Hipóteses e métodos em desenvolvimento |
| 7 | Validação científica | Infraestrutura experimental em teste; estudo completo pendente |
| 8 | Automação e monitoramento | Planejamento futuro |

```mermaid
flowchart LR
    A["1–4<br/>Base operacional"] --> B["5<br/>Inteligência de mercado"]
    B --> C["6<br/>Hipóteses de estratégia"]
    C --> D["7<br/>Validação científica"]
    D -->|"Aprendizado"| C
    D --> E["8<br/>Automação futura"]
```

As fases podem avançar em paralelo quando independentes. Não são percentuais de conclusão.

## 2. Capacidades e limites

| Área | Entregas | Limites relevantes |
| --- | --- | --- |
| Análise técnica | Indicadores, estrutura, força relativa e cenários | Não constituem prova de vantagem econômica |
| Fluxo e derivativos | Volume, CVD, funding, OI e liquidações conforme fonte | Cobertura e comparabilidade variam |
| Microestrutura | Métodos de Order Book, Volume Profile e Footprint; observações reais no ambiente autorizado | Snapshot não garante execução; cobertura parcial explícita |
| Fundamentos e macro | Integrações selecionadas de contexto e métricas on-chain | Algumas séries e fundamentos ainda pendentes |
| Simulação | Gestão de posição, registros e verificações de integridade | Não há ordens reais |
| Pesquisa científica | Motor experimental, testes sintéticos, persistência e recuperação | Teste de infraestrutura não substitui estudo com dados históricos |

## 3. O que significa validar?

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

- [CI do motor em 14/12/2026](https://github.com/Tawfik-Metwally/crypto-radar-ai/actions/runs/49305659534): jobs Python 3.11 e 3.13 concluídos com sucesso na revisão de código testada.
- [Validação e replay do motor](../VALIDATION.md): metodologia e escopos de validação documentados.
- [Validação operacional histórica](../VALIDACAO_OPERACIONAL.md): comparação de cálculos, fontes e sinais com os limites de cada teste.

Os estudos e registros restritos não são publicados aqui. A documentação pública descreve seus estágios de maturidade, não seus dados protegidos ou resultados experimentais.

## 4. Próximos objetivos

Concluir as lacunas materiais de inteligência de mercado, fechar os controles necessários ao fluxo experimental, realizar comparações causais de estratégias e avaliar os resultados antes de alterar regras operacionais.

Automação avançada fica condicionada à utilidade, segurança e autorização. O projeto busca custo adicional zero, mas a disponibilidade de fontes e franquias precisa ser conferida.

*Estado de pesquisa, não promessa de desempenho nem autorização de execução.*
