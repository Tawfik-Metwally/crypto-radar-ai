# Guia técnico — executar e explorar

[← Início](../../README.md) · [Como funciona](COMO_FUNCIONA.md) · [Evolução](EVOLUCAO.md)

## Pré-requisitos

Python 3.11 ou superior. O núcleo da CLI utiliza a biblioteca padrão; integrações específicas e testes de desenvolvimento podem exigir dependências opcionais documentadas.

```sh
git clone https://github.com/Tawfik-Metwally/crypto-radar-ai.git
cd crypto-radar-ai
python -m crypto_radar --help
python -m crypto_radar relatorio
```

A geração do relatório consulta APIs públicas e depende de conectividade e disponibilidade da fonte. Não executa ordens reais.

## Comandos úteis

```sh
# Relatório com a configuração de exemplo
python -m crypto_radar --config config.exemplo.json relatorio

# Cobertura de dados e derivativos complementares
python -m crypto_radar relatorio --exigir-dados --derivativos kraken

# Consultar opções da CLI
python -m crypto_radar relatorio --help

# Testes offline
python -m unittest discover -s tests -v
```

## Saídas

| Arquivo | Utilidade |
| --- | --- |
| `relatorios/radar.md` | Relatório de leitura humana |
| `relatorios/radar.json` | Evidências estruturadas, horários, metodologia e estados |
| `relatorios/historico.sqlite3` | Comparação local entre coletas compatíveis |
| `relatorios/market_data.json.gz` | Exportação histórica opcional, conforme configuração e direitos |

Confira os horários UTC, a fonte, o estado de cada módulo e a cobertura antes de interpretar os dados. Não compartilhe dados de terceiros sem autorização aplicável.

## Execução no GitHub

O workflow público **Coleta do radar** permite execução manual e gera artefatos conforme seu contrato de publicação. O workflow **CI** testa o motor em Python 3.11 e 3.13. A rotina privada de pesquisa e simulação é separada; este guia não fornece acesso a ela.

## Documentação de referência

| Tema | Documento |
| --- | --- |
| Arquitetura e decisões técnicas | [Arquitetura](../ARCHITECTURE.md), [refatoração](../REFATORACAO.md) |
| Cálculos e sinais | [Indicadores](../INDICATOR_METHODOLOGY.md), [sinais](../SIGNAL_RULES.md), [swing](../SWING_SPOT.md) |
| Fontes e direitos | [Fontes](../DATA_SOURCES.md), [permissões](../PERMISSOES_DADOS.md) |
| Formatos e entrega | [Coleta para IA](../COLETA_PARA_IA.md), [entrega privada](../ENTREGA_PRIVADA.md) |
| Validação | [Validação](../VALIDATION.md), [validação operacional](../VALIDACAO_OPERACIONAL.md) |
| Referências anteriores | [README técnico histórico](../../README-HISTORICO.md), [status histórico](../PROJECT_STATUS.md), [roadmap técnico](../ROADMAP.md) |

O README histórico preserva os comandos, parâmetros e exemplos anteriores. Níveis de preço de exemplos antigos não são sinais atuais; os documentos descrevem versões e escopos específicos.
