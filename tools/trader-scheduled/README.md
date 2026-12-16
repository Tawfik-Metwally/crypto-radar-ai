# Consumidor e verificador de entregas

[← Projeto](../../README.md)

Código JavaScript e ferramentas auxiliares de pesquisa para recuperar, verificar e interpretar entregas estruturadas do radar em ambientes autorizados. **Um candidato não implica ativação de agendamento ou autorização operacional.**

```mermaid
flowchart LR
    A["Host autorizado<br/>Leitura de referências"] --> B["connector.js"]
    B --> C["verifier.js<br/>Integridade e contratos"]
    C --> D["Consumidores<br/>Diagnósticos e visões"]
    E["tests.js<br/>Fixtures sintéticas"] --> C
```

| Arquivo | Função |
| --- | --- |
| `connector.js` | Adaptação de leitura e recuperação por funções do host |
| `verifier.js` | Validação de identidade, hashes e contratos |
| `integral.js`, `integral-recovery.js` | Caminhos candidatos de leitura integral e recuperação |
| `financial-diagnostic.js`, `financial-oracle.js` | Diagnóstico e verificação financeira simulada |
| `tests.js`, oráculos Python | Fixtures e verificações de comparação |

O host, os pins, as políticas e as permissões devem corresponder ao contrato aceito da revisão aplicável. Não executar código recebido em dados, inferir autorização, preencher valores ausentes ou expor material privado.

[Referência técnica histórica completa](REFERENCIA-TECNICA.md) — contratos, deltas, testes e limitações preservados integralmente. As instruções históricas não autorizam execução.
