# Changelog

## Unreleased — evolução após os marcos 2.2

- **Painel resumido, 25/12/2026.** A tela mostra só o essencial, e a análise completa fica fechada. Entraram os caminhos em ordem de chance, a comparação com todos os ciclos desde 2010, dominância, USDT.D e on-chain. A IA agora lê a mesma análise que o motor da tela calcula.
- **Painel do BTC, 24/12/2026.** Faixa de preço de 1 a 7 dias, chance por nível, leitura de Wyckoff, SMC e Elliott, dados de mercado e conferência das próprias previsões. Abre no navegador, sem servidor nem chave, e tem [demonstração com dados inventados](painel/README.md).
- Coletor local em Node para dados sem histórico, com ETFs, juros e dólar, e diário que confere os palpites da IA por prazo.
- [Resumo dos estudos de estratégia](docs/pesquisa/ESTUDOS.md), com o que falhou, as pistas em observação e os erros corrigidos. Nenhuma estratégia aprovada.
- Integrações de coleta incremental, qualidade, seleção e verificação de entregas privadas.
- Extensões de microestrutura (Order Book, Volume Profile e Footprint), contexto e fundamentos selecionados, com cobertura e limites próprios.
- Evolução da simulação: integridade de checkpoints e execução simulada de decisões e ordens limitadas.
- Consumidores e verificadores auxiliares em JavaScript, com contratos e testes em escopos definidos.
- [Mapa de fases e evidências](docs/guia/EVOLUCAO.md) e [método de desenvolvimento](docs/guia/METODO.md). A apresentação não altera versões do algoritmo ou autorizações operacionais.

O agrupamento Unreleased documenta entregas posteriores ao registro anterior sem atribuir uma nova versão formal; implantação e validação dependem do componente.

## 2.2 · Coleta para análise por IA

- Histórico compactado local com indicadores, fluxo e eventos, mais manifesto de cobertura no GitHub.
- Indicadores intrabar, retestes 15min/1h/4h e análise de ciclos mensais.
- Kraken com OI de sete dias e leitura sincronizada Spot/Futures. Histórico de dominância alimentado por observações de uso local.
- Leitura automatizável dos artefatos com verificação de idade e piloto de coleta leve.

## 2.2 · Caminho até alvos e risco por entrada

- Resistências agrupadas e avaliação do caminho até o objetivo líquido, com alvos matemáticos e técnicos separados.
- Risco por faixa de entrada, precisão nativa no Markdown e mapa operacional por ativo.
- Dominância local, auditoria de beta, estudo temporal de repiques e teste isolado da Coinalyze.
- Metodologias versionadas e comparação de fluxo, zonas, stops e alvos entre coletas compatíveis.

## 2.1 · Swing spot

- Revisão de reuso e testes isolados de histórico, CCXT e Freqtrade.
- Camada independente para regime, setup, timing e classificação de BTC, ETH, PENDLE e FET.
- Ranking explicável, alvos técnicos e matemáticos, pares relativos, beta condicional e cenários.
- Schema aditivo e comparação de swing com retomada recente no runner do GitHub.

## Kraken Futures

- Integração sem credenciais para funding liquidado e previsto, open interest, CVD e liquidações em BTC, ETH, PENDLE e FET.
- Seleção explícita de fonte no CLI e no GitHub Actions. O relatório público publica o status da coleta Kraken por mercado.

## Evolução 2.0 do algoritmo

- Cobertura de 40 combinações de mercado e período com 5m, 15m e 30m.
- ATR, MACD, divergências causais, BOS/CHoCH, retestes, falsas rupturas e hipóteses de preço/volume.
- CVD de Binance Spot e perpétuos, funding, open interest, força relativa sincronizada e ranking de altcoins.
- Modos de nível fixo e dinâmico, checklist de evidências e comparação SQLite.
- Replay descritivo de 1h e 4h, com validação unitária e pública opt-in.
- Relatórios continuam disponíveis em `radar.json` e `radar.md` com campos complementares. Derivativos podem ser solicitados na execução manual do GitHub.
