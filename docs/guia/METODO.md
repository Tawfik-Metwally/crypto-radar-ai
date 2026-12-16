# Engenharia assistida por IA e memória de projeto

[← Início](../../README.md) · [Software](COMO_FUNCIONA.md) · [Fases e evidências](EVOLUCAO.md)

## Duas arquiteturas

O motor calcula indicadores e simula regras com software determinístico. As sessões de IA apoiam pesquisa, especificação, implementação, revisão e interpretação. Não há orquestrador multiagente executado pelo motor.

Como autor, defino objetivos, prioridades, questiono propostas, comparo alternativas, reviso entregas e decido sobre mudanças materiais. A assistência de IA é explícita; não equivale à autoria manual de todo o código.

```mermaid
flowchart LR
    U["Autor<br/>Objetivo e critérios"] --> C["Coordenação<br/>Pesquisa e contrato"]
    C --> I["Executor técnico<br/>Implementação e testes"]
    I --> E["Entrega versionada<br/>Evidências"]
    E --> A["Revisão independente<br/>Quando aplicável"]
    A --> U
```

## Papéis especializados

| Papel | Responsabilidade |
| --- | --- |
| Autor e responsável | Objetivos, revisão de entregas, prioridades e decisões materiais |
| Coordenador Arquiteto | Pesquisa, arquitetura, contratos, aceite técnico e continuidade |
| Chat Implementador | Código e testes de objetivos delimitados |
| Agente Work | Integração técnica quando o ambiente de trabalho é necessário |
| Auditor | Revisão independente de evidências, metodologia e limites |
| Trader | Análise de relatórios e decisões simuladas |
| Controlador experimental | Relógio, pacotes autorizados, execução e registros do replay |
| Analista cego | Decisões somente com as informações permitidas pelo experimento |

Implementação em Chat ou Work são alternativas técnicas. O executor resolve dificuldades incidentais dentro do escopo, sem ampliar estratégia, acesso ou custos. A revisão é proporcional ao risco; nem toda mudança exige todos os papéis.

## Knowledge: continuidade entre sessões

Projetos longos podem exceder o contexto de uma sessão. O conhecimento é registrado num repositório privado versionado, separado do código público.

```mermaid
flowchart TD
    A["Sessão autorizada"] --> E["Pesquisa, entrega ou parecer"]
    E --> K[("Knowledge<br/>Contexto e arquitetura<br/>Decisões e backlog<br/>Contratos e handoffs")]
    K --> P["Prompt de retomada<br/>Papel e limites"]
    P --> N["Nova sessão ou modelo compatível"]
    N --> V["Conferir versões e pendências"]
    V --> T["Retomar objetivo existente"]
    T --> E
```

O contexto mestre identifica missão e limites; decisões registram escolhas e justificativas; o backlog organiza prioridades. Contratos definem objetivos e critérios de aceite; handoffs preservam o último estado e referências verificáveis. A nova sessão confere a revisão vigente e recupera o checkpoint antes de trabalhar.

Isso reduz a dependência de uma conversa ou modelo específico, sem prometer compatibilidade universal: são necessárias competências, ferramentas e permissões adequadas. As setas descrevem trabalho coordenado pelo autor, não comunicação automática entre chats.

## Exemplo fictício de continuidade

Registros didáticos, não documentos internos ou evidência de uma entrega real.

```yaml
# Contrato
objetivo: tornar a leitura de um relatório de exemplo portátil
escopo: testes de leitura de arquivos
restricoes: não alterar o cálculo dos indicadores
aceite: verificar o comportamento em dois sistemas operacionais
```

```yaml
# Decisão
decisao: usar UTF-8 explícito para arquivos de exemplo
motivo: evitar dependência da codificação padrão
efeito: preservar conteúdo e metodologia
```

```yaml
# Handoff
estado: implementação candidata entregue
evidencia: referência da revisão e registros de teste
pendencia: revisão no ambiente alvo
proxima_acao: conferir evidência antes de promover a mudança
```

Em registros reais, a revisão identifica o commit e, quando necessário, hashes e manifestos. O sucessor distingue relato de prova e evita repetir pesquisas e testes já aprovados sem mudança material.

## Separação de ambientes

```mermaid
flowchart TD
    A["Motor público<br/>Código e testes"]
    subgraph P["Ambientes privados com escopos próprios"]
        B["Dados e operação simulada"]
        K["Conhecimento e coordenação"]
        R["Replay isolado"]
        C["Custódia experimental"]
    end
    A --> B
    K -->|"Contratos autorizados"| B
    K -->|"Material mínimo autorizado"| R
    B -->|"Evidências permitidas"| K
    R -->|"Relato permitido"| K
    C -->|"Referências verificadas"| K
```

Controlador e Analista Cego não recebem o Knowledge privado. No replay, decisões usam apenas o pacote permitido, sem informação futura ou auditorias intermediárias. A separação de papéis é uma política de trabalho, não garantia de isolamento administrativo absoluto.

Dados licenciados, carteira, credenciais, identidades protegidas e registros experimentais não são publicados como exemplos. Um cálculo validado, uma integração implantada e uma hipótese econômica comprovada são resultados distintos. [Fases e evidências](EVOLUCAO.md).
