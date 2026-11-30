# Arquitetura e auditoria inicial

## Base auditada

O commit `a4e0128` contém uma CLI Python sem dependências externas, dois clientes HTTP no módulo `market`, cálculo determinístico em `analysis`, relatórios em `report` e CI em Python 3.11/3.13. A suíte offline da base tem 15 testes. O teste público é opt-in. O GitHub publica artefatos com retenção de sete dias, consumidos pelo ChatGPT.

| Área | Estado inicial em `a4e0128` | Impacto |
| --- | --- | --- |
| OHLCV | Cinco mercados, cinco períodos e agregação semanal da Bitstamp | Boa base UTC. Faltam períodos abaixo de 1h. |
| Indicadores e sinais | RSI14 Wilder, volume relativo, força vs BTC, cinco estados com base 1h e confirmação 4h | Preservar cálculo e interface. Os níveis atuais são referências configuráveis de uma tese. |
| Estrutura | Pivôs estritos e triângulo projetado a partir de fechamentos anteriores | Faltam timestamps de confirmação, BOS/CHoCH e evidências por evento. |
| Proveniência | Mercado, par, horários, cobertura e motivos de algumas lacunas | Cobertura precisa ficar separada de quantidade de histórico e qualidade dos módulos. |
| Integração | Coleta manual no GitHub verificada. O agendamento já deixou de disparar dentro da janela pretendida | Validação do código e pontualidade do agendamento são verificações independentes. |
| Histórico durável | Ausente | Relatórios de execuções independentes e artefatos temporários. |
| Derivativos, fluxo e institucional | Ausentes no Python | O ChatGPT busca contexto complementar de forma seletiva. |
| Validação retrospectiva | Casos unitários e confronto pontual com o TradingView | A capacidade preditiva dos sinais permanece por medir. |

## Divisão dos componentes

```text
APIs → candles normalizados → indicadores e pivôs → evidências → relatório
                                                          ↓
                                                SQLite local ou volume durável
                                                          ↓
                                               comparação e auditoria temporal
```

- Adaptadores identificam exchange, produto, símbolo, período e endpoint. Uma falha complementar tem status próprio.
- Indicadores e estruturas operam sobre a sequência contínua mais recente de candles fechados. Eventos carregam horário de ocorrência e de confirmação.
- `radar.json` mantém os campos da versão 1. Extensões ficam em namespaces adicionais, com metodologia explícita. `radar.md` resume as mesmas evidências para leitura humana.
- A coleta do GitHub roda com acesso de leitura. Cada executor temporário começa com uma base vazia. Para comparação entre coletas na nuvem, as alternativas estão em [Status](PROJECT_STATUS.md#persistência-fora-da-máquina-local).

O [roteiro](ROADMAP.md) contém os critérios verificáveis de cada etapa. A [metodologia](INDICATOR_METHODOLOGY.md) detalha os cálculos e os limites de interpretação.
