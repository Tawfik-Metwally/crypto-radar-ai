# Demonstração reproduzível com dados sintéticos

[← Início](../../README.md) · [English](../../README.en.md#demo)

Esta pasta mostra uma saída real do motor sem depender de APIs, chaves ou dados de terceiros. As séries de preço e volume são **fictícias**, geradas por uma função determinística do tempo, e o corte temporal é fixo em `2026-12-01T12:00:00Z`. Nada aqui descreve um mercado real. O score é descritivo e não representa probabilidade de lucro.

## Reproduzir

Na raiz do repositório, com Python 3.11 ou superior e sem dependências externas.

```sh
python docs/demonstracao/gerar_demonstracao.py
```

O script leva poucos segundos e não acessa a rede.

## O que o script faz

1. Implementa a interface `CandleSource` do motor (`crypto_radar/market.py`) com séries sintéticas para os cinco mercados spot e os nove períodos.
2. Carrega `config.demo.json`, com níveis dinâmicos e sem cenários de preço absolutos.
3. Segue o mesmo caminho do comando `relatorio`. Chama `build_report`, registra o histórico num SQLite temporário, calcula qualidade e síntese e exporta com `save_report`.
4. Grava as saídas abaixo.

| Arquivo | Conteúdo |
| --- | --- |
| [radar-exemplo.md](radar-exemplo.md) | `radar.md` gerado pelo motor, com uma nota de dados sintéticos no topo como único acréscimo |
| [radar-exemplo.json](radar-exemplo.json) | Recorte do `radar.json` com as seções `versao`, `versao_algoritmo`, `referencia_utc`, `versoes_metodologia`, `cobertura`, `cobertura_modulos`, `radar_btc`, `swing_trade` (sem o detalhamento por ativo), `qualidade` e `comparacao`, copiadas sem alteração |
| `relatorios/demonstracao/` | Relatório completo (cerca de 2,8 MB), não versionado |

## Conferência

Duas execuções seguidas geram arquivos idênticos byte a byte. O `radar.json` completo passa na validação do [schema](../../schemas/radar.schema.json). Valores de referência obtidos no Windows 11 com Python 3.13.

| Arquivo | SHA-256 |
| --- | --- |
| `radar-exemplo.md` | `85e6484602b6cd6ac4b4e706160c7c6d9a27d8f5876da89ca4a0fc3c85cb84e0` |
| `radar-exemplo.json` | `ea19dd58e56817565934883a0ee655cb3080d77dd3a988961472c4c34e19b03a` |

Os preços sintéticos usam `math.sin` e `math.exp`. Em outra plataforma ou versão do Python, as últimas casas decimais podem variar, e com elas os hashes. A estrutura e as leituras do relatório devem se manter.

## Limites

- As séries não imitam a estatística de nenhum ativo real. Servem para exercitar o motor de ponta a ponta.
- Derivativos, dominância e contexto institucional ficam fora da demonstração, como numa execução sem as opções correspondentes.
- O resultado não é sinal, recomendação nem evidência de desempenho da estratégia.
