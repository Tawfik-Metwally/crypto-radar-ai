# Equipe de agentes e organização do projeto

[← Início](../../README.md) · [Como funciona](COMO_FUNCIONA.md) · [Evolução](EVOLUCAO.md)

O Crypto Radar combina trabalho humano, software determinístico e sessões especializadas de IA. A divisão de responsabilidades ajuda a evitar que o mesmo participante formule uma hipótese, implemente sua solução e julgue sozinho seu resultado.

## 1. Quem faz o quê?

| Papel | Responsabilidade |
| --- | --- |
| Pessoa responsável | Define objetivos, autoriza mudanças materiais e encaminha tarefas entre ambientes |
| Coordenador / Arquiteto | Pesquisa, escolhe métodos, mantém o roadmap, especifica tarefas e avalia entregas |
| Chat Implementador | Desenvolve e testa mudanças técnicas dentro de um contrato definido |
| Agente Work | Executa tarefas técnicas que exigem um ambiente de trabalho ou execução integrada apropriado |
| Trader | Interpreta relatórios verificados e registra decisões de uma carteira simulada |
| Auditor | Revisa evidências de forma independente, aponta limites e avalia resultados |
| Controlador experimental | Mantém o relógio da simulação, entrega pacotes autorizados e preserva registros |
| Analista cego | Decide somente com as informações permitidas pelo protocolo experimental |

Os dois papéis de implementação são alternativas de execução técnica, escolhidas de acordo com a tarefa; não são estrategistas autônomos.

## 2. Ciclo de desenvolvimento

```mermaid
flowchart LR
    A["Objetivo"] --> B["Pesquisa e contrato<br/>Coordenador"]
    B --> C["Implementação e testes<br/>Executor técnico"]
    C --> D["Entrega versionada"]
    D --> E["Revisão<br/>Coordenador e Auditor"]
    E --> F["Aceite ou correção focal"]
    F --> G["Próximo objetivo"]
```

O executor trabalha por objetivo completo, com autonomia técnica dentro dos limites aprovados. A revisão separa o que foi relatado, o que foi verificado e o que ainda é hipótese. Mudanças materiais de metodologia, acesso, custo ou execução exigem autorização própria.

As setas representam o fluxo de trabalho, não uma orquestração automática entre chats. A pessoa responsável encaminha as tarefas; a documentação versionada preserva contexto e continuidade.

## 3. Arquitetura de repositórios

```mermaid
flowchart TD
    A["Motor público<br/>Código, testes e documentação"]
    subgraph P["Ambientes de acesso restrito"]
        B["Entrega e operação simulada"]
        C["Conhecimento e coordenação"]
        D["Replay experimental isolado"]
        E["Custódia de evidências"]
    end
    A --> B
    C -->|"Contratos revisados"| B
    C -->|"Instruções mínimas autorizadas"| D
    D -->|"Relatórios autorizados"| C
    E -->|"Referências verificadas"| C
```

A arquitetura separa código aberto de dados licenciados, registros operacionais, decisões internas e evidências protegidas. Esses ambientes não são replicados neste repositório. As permissões e o acesso real devem respeitar o papel de cada participante.

## 4. Por que isolar o experimento?

```mermaid
flowchart LR
    C["Controlador<br/>Relógio experimental"] -->|"Pacote permitido"| A["Analista cego"]
    A -->|"Decisão registrada"| C
    C -->|"Evidências autorizadas"| V["Auditor"]
    V -->|"Parecer"| R["Coordenação"]
```

Durante o replay, o analista não pode receber informação futura, contexto externo ou resultados da auditoria. O controlador mantém o protocolo; o auditor não orienta decisões durante o episódio. O objetivo é reduzir o risco de testar uma estratégia com conhecimento que não existia no momento da decisão.

A separação de funções é uma política de trabalho; não equivale por si só a uma garantia de isolamento técnico absoluto.
