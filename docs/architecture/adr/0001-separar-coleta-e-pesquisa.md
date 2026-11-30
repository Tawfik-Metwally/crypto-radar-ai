# ADR 0001 — Separar coleta operacional, dados licenciados e pesquisa

**Estado** · aceito em 30/11/2026.

O radar opera num repositório público e gratuito. A coleta precisa conservar os campos nativos de volume agressor e a identidade da fonte. O ambiente de pesquisa precisa de históricos mais longos, simulação de custos e verificação temporal.

Mantemos Bitstamp BTC/USD como série técnica de BTC e Binance Spot para força relativa e CVD. Adaptadores podem ser substituídos se normalizarem os mesmos campos, comprovarem cobertura equivalente e respeitarem os termos da fonte. `CCXT` permanece opcional para novas integrações. O `Binance Vision` entra na pesquisa histórica, com licenciamento e proveniência separados. Freqtrade é o motor escolhido para o piloto de pesquisa isolada, sem credenciais de negociação. O benchmark validou o motor, e a pesquisa da estratégia permanece uma etapa própria.

Cada saída indica sua fonte, horário e escopo. Os dados da Kraken ficam completos no modo pessoal, e a saída pública divulga a cobertura. Coinalyze é candidata até que se confirmem o acesso autenticado e as permissões de armazenamento/publicação. Uma mudança no catálogo de derivações não deve invalidar a comparação de indicadores calculados pela mesma versão da metodologia.
