# Crypto Radar AI

[Português](README.md) · [English](README.en.md)

[![CI](https://github.com/Tawfik-Metwally/crypto-radar-ai/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Tawfik-Metwally/crypto-radar-ai/actions/workflows/ci.yml)
[![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB)](docs/guia/USO.md)
[![MIT](https://img.shields.io/badge/License-MIT-green)](LICENSE)

**Motor de análise de mercado em Python, desenvolvido com engenharia assistida por IA e memória de projeto versionada.**

Integra APIs, normaliza séries temporais, calcula indicadores e gera relatórios com evidências, horários e lacunas explícitas. Apoia a pesquisa de estratégias e a simulação de operações, sem dinheiro real.

**Python · JavaScript · SQLite · JSON Schema · unittest · GitHub Actions**

| Ativos | Mercados spot | Períodos | CI de referência |
| :---: | :---: | :---: | :---: |
| 4 | 5 | 9 | 437 casos |
| BTC, ETH, PENDLE, FET | Bitstamp e Binance | 5 min a 1 mês | 434 aprovados, 3 opt-in ignorados |

45 combinações de mercado e período esperadas; a disponibilidade depende da fonte. [Evidências e escopo](docs/guia/EVOLUCAO.md).

## Painel do BTC

Página única, sem servidor e sem chave. Resume a situação numa olhada, com os caminhos possíveis e suas chances, a faixa normal em 7 dias e o que mudaria o cenário. A análise completa, do primeiro ciclo do BTC até as velas de 4 horas, fica a um clique. Depois o painel confere as próprias previsões.

[![Painel do BTC com dados inventados](docs/imagens/painel-demo.png)](painel/README.md)

*Imagem com mercado inventado.* Para ver funcionando sem internet, baixe o repositório e abra `painel/demo.html`. [Como usar, fontes e limites](painel/README.md).

## O que a pesquisa mostrou

Entre 19 e 24/12/2026 testei regras de tendência, movimentos curtos, padrões gráficos e IA como analista. Quase todos os testes tinham critério escrito antes de rodar. **Nenhuma estratégia foi aprovada para operar.**

- A direção do BTC em 1, 3 e 7 dias não foi previsível. O acerto ficou entre 48% e 52%.
- A faixa de preço foi. A meta era cobrir 80% dos casos, e a cobertura ficou entre 79% e 81% no estudo.
- A IA decidindo a cada 2 horas perdeu mais que entradas sorteadas.
- Uma regra de tendência ficou como a melhor pista e é acompanhada em dados novos, sem dinheiro.

[Todos os estudos, inclusive os que falharam e os erros corrigidos](docs/pesquisa/ESTUDOS.md).

## Demonstração do motor

Markdown para leitura humana e JSON estruturado para análise por programas. O score é descritivo, não uma probabilidade de lucro.

**Dados sintéticos.** Trecho fiel de [`radar-exemplo.md`](docs/demonstracao/radar-exemplo.md), gerado pelo motor com séries fictícias e corte fixo em 2026-12-01T12:00:00Z. Não descreve nenhum mercado real.

| Ativo | Regime macro | Leitura do setup | Referência 1h | Stop técnico | Invalidação | Espaço técnico | Score |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| PENDLE | LATERALIZAÇÃO | ESPERA — SETUP EM FORMAÇÃO | 4,236 | 4,132 | 4,051 | 1,98% | 78,17 |
| FET | TENDÊNCIA PRIMÁRIA BAIXISTA | ALERTA ALTISTA INICIAL | 1,0848 | 1,0619 | 1,0602 | 0,40% | 55,20 |
| ETH | TENDÊNCIA PRIMÁRIA ALTISTA | ESPERA — SETUP EM FORMAÇÃO | 2.881,14 | 2.860,54 | 2.834,63 | 0,08% | 47,83 |
| BTC | LATERALIZAÇÃO | ESPERA — SEM SETUP | 72.774,02 | 71.499,74 | 70.955,87 | 0,77% | 45,97 |


Cada leitura vem acompanhada de entradas condicionais, alvos, caminho até o objetivo e critérios marcados como atingidos, não atingidos ou não verificados. Para reproduzir sem rede, execute `python docs/demonstracao/gerar_demonstracao.py`. [Detalhes da demonstração e recorte JSON](docs/demonstracao/README.md).

## Executar e testar

Na raiz do repositório clonado, com Python 3.11+. O núcleo da CLI usa a biblioteca padrão.

```sh
python -m crypto_radar --config config.demo.json relatorio
python -m pip install -r requirements-dev.txt
python -m unittest discover -s tests -v
```

A primeira linha consulta APIs públicas e grava em `relatorios/`. O `config.demo.json` usa níveis dinâmicos e não tem cenários de preço absolutos; sem `--config`, valem os padrões históricos de `Settings`. Os testes padrão não precisam de rede, e os três testes externos são opt-in. [Guia técnico](docs/guia/USO.md).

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

O motor e o painel não chamam modelos de linguagem para fazer cálculos. A IA apoia o desenvolvimento e a interpretação de evidências em sessões especializadas, não em um orquestrador multiagente no software.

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
| Implementado | Coleta, indicadores, histórico, simulação, extensões analíticas e painel do BTC |
| Validado tecnicamente | Cálculos, integração, integridade e recuperação em escopos definidos |
| Implantado | Motor público e rotinas privadas selecionadas; cobertura variável |
| Validado cientificamente | Faixa de preço do painel conferida em período separado. Vantagem econômica de estratégia não demonstrada |

O [benchmark walk-forward com Freqtrade](experiments/open_source/README.md) exemplifica pesquisa temporal; não comprova a estratégia completa. [Oito fases e evidências](docs/guia/EVOLUCAO.md).

## Documentação

[Painel do BTC](painel/README.md) · [Estudos](docs/pesquisa/ESTUDOS.md) · [Para iniciantes](docs/guia/COMO_FUNCIONA.md) · [Método](docs/guia/METODO.md) · [Fases e validação](docs/guia/EVOLUCAO.md) · [Guia técnico](docs/guia/USO.md) · [Changelog](CHANGELOG.md)

[Licença MIT](LICENSE) · [Fontes](docs/DATA_SOURCES.md) · [Permissões de dados](docs/PERMISSOES_DADOS.md)

Código aberto não concede direitos de redistribuição de dados de terceiros. Projeto de pesquisa e simulação, sem ordens reais nem promessa de retorno.
