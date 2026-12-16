# Guia técnico — executar e explorar

[← Início](../../README.md) · [Como funciona](COMO_FUNCIONA.md) · [Evolução](EVOLUCAO.md)

## Pré-requisitos

Python 3.11 ou superior. O núcleo da CLI utiliza a biblioteca padrão; integrações específicas e testes de desenvolvimento podem exigir dependências opcionais documentadas.

```sh
git clone https://github.com/Tawfik-Metwally/crypto-radar-ai.git
cd crypto-radar-ai
python -m crypto_radar --help
python -m crypto_radar --config config.demo.json relatorio
```

A configuração `config.demo.json` usa níveis dinâmicos causais e apenas cenários percentuais (`swing_cenarios_preco_btc` vazio). Pode resultar em ausência de níveis ou invalidação legítima. Sem `--config`, a CLI usa os padrões fixos históricos de `Settings`. O `config.exemplo.json` também contém níveis e cenários absolutos de uma tese histórica, não parâmetros atuais de negociação. A configuração operacional permanece inalterada.

A geração do relatório consulta APIs públicas e depende de conectividade e disponibilidade da fonte. Não executa ordens reais.

## Comandos úteis

```sh
# Relatório com a configuração demo
python -m crypto_radar --config config.demo.json relatorio

# Cobertura de dados e derivativos complementares
python -m crypto_radar --config config.demo.json relatorio --exigir-dados --derivativos kraken

# Consultar opções da CLI
python -m crypto_radar relatorio --help

# Testes padrão e validação do schema
python -m pip install -r requirements-dev.txt
python -m unittest discover -s tests -v
```

Os três testes de integração real são opt-in independentes: `RUN_LIVE_TESTS=1` (spot), `RUN_LIVE_FUTURES=1` (Binance Futures), `RUN_LIVE_KRAKEN=1` (Kraken Futures). Deixe-os desativados na avaliação offline. O JSON Schema é validado por testes; a CLI não faz essa validação formal a cada relatório.

Para reproduzir a demonstração sintética sem APIs, execute `python docs/demonstracao/gerar_demonstracao.py`. Detalhes em [demonstração](../demonstracao/README.md).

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
| Referências anteriores | [README técnico histórico](../historico/README-ANTERIOR.md), [status histórico](../PROJECT_STATUS.md), [roadmap técnico](../ROADMAP.md) |

O README histórico preserva os comandos, parâmetros e exemplos anteriores. Níveis de preço de exemplos antigos não são sinais atuais; os documentos descrevem versões e escopos específicos.
