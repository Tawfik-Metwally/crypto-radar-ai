# Crypto Radar AI

[Português](README.md) · [English](README.en.md)

[![CI](https://github.com/Tawfik-Metwally/crypto-radar-ai/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Tawfik-Metwally/crypto-radar-ai/actions/workflows/ci.yml)
[![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB)](docs/guia/USO.md)
[![MIT](https://img.shields.io/badge/License-MIT-green)](LICENSE)

**Motor de análise de mercado em Python, desenvolvido com engenharia assistida por IA e memória de projeto versionada.**

Integra APIs, normaliza séries temporais, calcula indicadores e gera relatórios com evidências, horários e lacunas explícitas. Apoia a pesquisa de estratégias e a simulação de operações, sem dinheiro real.

**Python · SQLite · JSON Schema · unittest · GitHub Actions**

| Ativos | Mercados spot | Períodos | CI de referência |
| :---: | :---: | :---: | :---: |
| 4 | 5 | 9 | 437 casos |
| BTC, ETH, PENDLE, FET | Bitstamp e Binance | 5 min a 1 mês | 434 aprovados, 3 opt-in ignorados |

45 combinações de mercado e período esperadas; a disponibilidade depende da fonte. [Evidências e escopo](docs/guia/EVOLUCAO.md).

## Demonstração

Markdown para leitura humana e JSON estruturado para análise por programas. O score é descritivo, não uma probabilidade de lucro.

**Candidato editorial:** o exemplo sintético gerado pelo motor será incorporado após validação técnica. [Demonstração offline](docs/demonstracao/README.md).

## Executar e testar

Na raiz do repositório clonado, com Python 3.11+. O núcleo da CLI usa a biblioteca padrão.

```sh
python -m crypto_radar --config config.demo.json relatorio
python -m pip install -r requirements-dev.txt
python -m unittest discover -s tests -v
```

A primeira linha consulta APIs públicas e grava em `relatorios/`. Os testes padrão não precisam dessas APIs. A configuração demo ainda será adicionada nesta branch candidata. [Guia técnico](docs/guia/USO.md).

## Arquitetura do software

```mermaid
flowchart LR
    S["APIs spot"] --> M["market<br/>Normalização UTC"]
    M --> C["analysis · indicators<br/>structure · divergence"]
    C --> W["swing<br/>Cenários e risco"]
    F["Derivativos opcionais"] --> R["report"]
    W --> R
    R --> H[("history<br/>SQLite")]
    H --> E["report_export<br/>JSON e Markdown"]
    R --> E
```

| Camada | Módulos |
| --- | --- |
| Coleta e qualidade | [market](crypto_radar/market.py), [report_quality](crypto_radar/report_quality.py) |
| Indicadores e causalidade | [analysis](crypto_radar/analysis.py), [indicators](crypto_radar/indicators.py), [structure](crypto_radar/structure.py), [divergence](crypto_radar/divergence.py) |
| Cenários e ranking | [swing](crypto_radar/swing.py), [rotation](crypto_radar/rotation.py) |
| Relatórios e persistência | [report](crypto_radar/report.py), [report_export](crypto_radar/report_export.py), [history](crypto_radar/history.py), [storage](crypto_radar/storage.py) |
| Simulação e replay | [paper_runner](crypto_radar/paper_runner.py), [paper_integrity](crypto_radar/paper_integrity.py), [replay](crypto_radar/replay.py) |

Cálculos determinísticos sob entradas, configuração e corte equivalentes; eventos confirmados separados de informações preliminares; proveniência por mercado/período; escrita atômica por arquivo. O [JSON Schema](schemas/radar.schema.json) é exercitado por testes, não validado automaticamente em toda execução.

## Engenharia assistida por IA

O motor não chama modelos de linguagem para calcular indicadores. A IA apoia o desenvolvimento e a interpretação de evidências em sessões especializadas, não em um orquestrador multiagente no software.

```mermaid
flowchart TD
    U["Autor e responsável<br/>Objetivos, revisão e decisões"] --> C["Coordenação<br/>Pesquisa e contrato"]
    C --> I["Implementação<br/>Código e testes"]
    I --> A["Revisão e auditoria<br/>Evidências e limites"]
    A --> U
    C --> K[("Knowledge privado<br/>Decisões, prompts, checkpoints")]
    I --> K
    A --> K
    K --> N["Nova sessão autorizada<br/>Retoma papel e contexto"]
```

Como autor, defino objetivos, questiono propostas, comparo alternativas, reviso entregas e decido sobre mudanças materiais. Organizei uma memória externa no GitHub para permitir a continuidade entre sessões e modelos compatíveis, sem depender exclusivamente do histórico de um chat.

[Conheça o método, a divisão de tarefas e exemplos de continuidade](docs/guia/METODO.md).

## Estado e maturidade

| Nível | Situação |
| --- | --- |
| Implementado | Coleta, indicadores, histórico, simulação e extensões analíticas |
| Validado tecnicamente | Cálculos, integração, integridade e recuperação em escopos definidos |
| Implantado | Motor público e rotinas privadas selecionadas; cobertura variável |
| Validado cientificamente | Vantagem econômica da estratégia ainda não demonstrada |

O [benchmark walk-forward com Freqtrade](experiments/open_source/README.md) exemplifica pesquisa temporal; não comprova a estratégia completa. [Oito fases e evidências](docs/guia/EVOLUCAO.md).

## Documentação

[Para iniciantes](docs/guia/COMO_FUNCIONA.md) · [Método](docs/guia/METODO.md) · [Fases e validação](docs/guia/EVOLUCAO.md) · [Guia técnico](docs/guia/USO.md) · [Changelog](CHANGELOG.md)

[Licença MIT](LICENSE) · [Fontes](docs/DATA_SOURCES.md) · [Permissões de dados](docs/PERMISSOES_DADOS.md)

Código aberto não concede direitos de redistribuição de dados de terceiros. Projeto de pesquisa e simulação, sem ordens reais nem promessa de retorno.
