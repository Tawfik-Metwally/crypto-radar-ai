# Crypto Radar AI 2.2 para análise sem capturas de tela

## Auditoria da coleta de 10h04 de 1º de dezembro de 2026

A [execução de referência](https://github.com/Tawfik-Metwally/crypto-radar-ai/actions/runs/46652457732) foi disparada manualmente às 10h03min59s de Brasília. O relatório tem referência de 10h04min12s, cinco mercados e oito períodos. O ZIP público tinha 188.209 bytes e o JSON descompactado tinha 2.041.952 bytes. JSON e Markdown traziam resumos em cada período. A opção local `--incluir-ohlcv` existia, o workflow não a usava, e o formato anterior não exportava as séries completas de indicadores. Kraken respondeu no modo `somente_status`, com zero mercados numéricos no artefato.

## Como um agente obtém os dados

1. Em um agente com acesso de leitura ao GitHub Actions e com GitHub CLI autenticado, execute `python -m crypto_radar baixar-relatorio`. Com o conector GitHub, localize a última execução de `radar.yml` e baixe o artefato `relatorios-crypto-radar`. O nome do manifesto é `market_data_manifest.json`.
2. Compare `referencia_utc` com a hora atual. O comando exige o fechamento mais recente de 1h no radar e de 15min no pulso. Retorna código 1 se a cobertura estiver parcial, se a janela já tiver virado ou se a referência ultrapassar o limite configurável de 75 minutos para o radar ou 25 minutos para o pulso. Os arquivos continuam acessíveis para inspeção e trazem a cobertura por mercado e período, lacunas e último fechamento. O link da execução e o evento `schedule` ou `workflow_dispatch` identificam o que realmente rodou.
3. Para reconstruir os gráficos, execute `python -m crypto_radar relatorio --exportar-series --derivativos kraken --dominancia` em um ambiente pessoal de execução autorizado a consultar as fontes e ler os arquivos locais. O agente pode fazer a coleta por conta própria quando tem essas capacidades. Leia `market_data.json.gz` com `gzip.open(..., "rt", encoding="utf-8")` e confira a referência e o SHA-256 com o manifesto. Para comparação com uma coleta anterior, sincronize pelo mercado, período e `fim_exclusivo_utc`. Dados e termos das fontes acompanham o uso do arquivo local.
4. Consulte `mercados[mercado].operacional` para preço e reteste. Consulte `swing_trade.ativos` para zonas, invalidação, alvos e risco-retorno. Os valores dos perpétuos aparecem em `derivativos.mercados` somente na coleta numérica autorizada. Relate os indicadores ausentes como ausentes. O padrão de acesso do conector e do agendamento deve ser testado no próprio chat antes de se depender dele.

Exemplo de leitura local, usando a biblioteca padrão do Python

```python
import gzip
import json

with gzip.open("relatorios/market_data.json.gz", "rt", encoding="utf-8") as stream:
    data = json.load(stream)

series = data["mercados"]["BITSTAMP:BTCUSD"]["periodos"]["1M"]
closed = [bar for bar in series["candles"] if bar["fechado"]]
latest = closed[-1] if closed else None
```

No JSON compactado, cada série contém OHLCV, início e fim exclusivo UTC, RSI14 Wilder, SMA14 do RSI, MACD 12/26/9, ATR14 Wilder, volume relativo e SMA/EMA de 20, 50 e 200 períodos. O volume relativo usa a média dos candles anteriores. Séries com agressão nativa incluem delta e CVD em unidades do ativo base. A âncora do CVD e o aquecimento dos indicadores reiniciam após lacunas. As últimas observações podem estar em formação. Pivôs carregam a hora da confirmação. Eventos estruturais separam fechamento e pavio. Uma execução local mediu aproximadamente 9,82 MB em JSON e 2,21 MB em gzip com 45 séries. O volume varia conforme histórico e dados presentes.

## Estrutura mensal e acompanhamento operacional

A Binance entrega o calendário mensal UTC nativamente. A Bitstamp usa agregação dos dias UTC desde o começo da série, rejeitando meses com dias fechados faltantes. O fechamento de fevereiro inclui 29 dias em ano bissexto. A estrutura usa os pivôs internos habituais e pivôs externos com uma janela maior. O último fundo confirmado antes de cada quebra altista passa a fundo protegido. A perda é marcada por fechamento abaixo dele. Também são registrados BOS, CHoCH, pavios além do limiar, engolfos de corpo, devoluções de múltiplos corpos, retornos entre fechamentos e divergências RSI/MACD nos pivôs externos. O histórico pode ser mais curto em ativos listados recentemente.

O preço intrabar vem, por ordem, do candle vivo de 5m, 15m ou 1h da mesma fonte técnica. O relógio usa a referência UTC inicial da coleta, e o snapshot pode ser observado alguns segundos depois. Cada período mantém o seu RSI, MACD, volume acumulado, tempo decorrido, tempo restante e delta agressor quando fornecido. O preço é comparado ao fechamento anterior de 1h, às zonas, aos pivôs e ao stop. Essa avaliação preliminar acompanha a classificação de candles fechados.

Um reteste parte do fechamento que confirmou o último rompimento altista de 4h. A zona usa o nível e a margem de ATR do próprio evento. As séries de 15min, 1h e 4h precisam ser contínuas a partir da quebra. Cada uma registra aproximação, toque, pavio além da borda, recuperação, rejeição, fundo ascendente confirmado e fechamento acima da máxima da rejeição. O candle de rejeição fecha em alta, acima da zona e no terço superior da sua amplitude. O fechamento abaixo da zona invalida o nível naquele período. Uma invalidação em 1h ou 4h invalida o cenário operacional. Uma confirmação em 15min ou 1h pode colocar a entrada antecipada em avaliação. A confirmação conservadora exige o próprio reteste de 4h. Preço distante ou abaixo do stop limita o candidato. Volume e RSI da correção e da reação acompanham esses eventos. A Bitstamp não fornece agressão nesses candles. A comparação com o CVD da Binance deve identificar a diferença de fonte.

## Kraken e dominância

| Opção | Uso e condição |
|---|---|
| Relatório local | Coleta numérica para uso pessoal dentro dos termos aplicáveis. O GitHub publica estados de cobertura. |
| Repositório ou armazenamento privado | Controla quem lê, mas a finalidade, armazenamento terceirizado e acesso pelo agente precisam estar no escopo autorizado pelo fornecedor. A visibilidade do repositório, por si só, não muda a política do workflow. |
| Métricas derivadas | Solicite escopo para CVD, variações de OI, taxas resumidas, gráficos e outras métricas compartilhadas. Calcular sobre a fonte não concede licença de distribuição. |
| Consulta direta por agente | Use um ambiente pessoal autorizado com acesso direto às fontes e sem transferência de dados para destinos fora da permissão. Para integração hospedada ou compartilhamento, confirme os termos da conta/região e o escopo com `marketdata@kraken.com`. |

O [aviso da Kraken para APIs](https://docs-legacy.kraken.com/api/docs/guides/global-intro/#notices) prevê autorização prévia para certos usos, incluindo uso comercial não pessoal de endpoints públicos. Os [termos globais](https://www.kraken.com/legal/global-terms) remetem a termos regionais, inclusive no Brasil. As regras do projeto tratam os volumes do mercado consultado como dados da fonte, inclusive nas exportações e derivados, até haver autorização aplicável. A [Bitstamp descreve a licença comercial de dados](https://www.bitstamp.net/api/#commercial-use-of-bitstamps-exchange-data). A [documentação Spot da Binance](https://developers.binance.com/en/docs/products/spot/rest-api) apresenta o endpoint para consulta pública. Os [termos Binance Vision](https://github.com/binance/binance-public-data/blob/master/TERMS_AND_CONDITIONS.md) têm escopo próprio para datasets, limites de finalidade e condições de atribuição e compartilhamento. O radar usa a API Spot ao vivo. A licença MIT do projeto cobre o código.

O relatório local guarda até 31 dias de funding, OI atual em base e notional USD estimado pelo mark price, e variações de OI em 1h, 4h, 24h e 7d sobre buckets fechados. O CVD de Binance Spot e Kraken Futures é comparado por intervalo UTC idêntico e normalizado pelo volume de cada mercado. Kraken representa seus próprios contratos. A separação das liquidações por lado exige histórico de execuções recentes cobrindo a janela e soma reconciliada com o agregado. Uma janela confirmada cujo volume agregado é zero registra ambos os lados como zero. Quando o endpoint de execuções trunca a janela e há volume, os lados ficam nulos. Desalavancagem, fechamento de shorts e squeeze são hipóteses condicionais. A leitura usa preço, CVD, OI e, quando disponível, liquidações por lado.

A coleta local de dominância usa a [API CoinGecko](https://www.coingecko.com/en/api_terms). O SQLite acumula snapshots reais e disponibiliza valores recentes, a última observação de cada dia UTC encerrado e variações em 24h, 7d, 30d e 90d quando existe amostra comparável. Os valores incluem capitalizações e exclusões calculadas a partir do total e das participações disponíveis. O [endpoint oficial para histórico de capitalização global é pago](https://www.coingecko.com/learn/import-crypto-prices-google-sheets). Para manter custo zero, o histórico cresce com as coletas autorizadas e preserva lacunas. A automação pública não publica snapshots CoinGecko.

## Frequência e custo

O workflow completo solicita :01 de cada hora. Na inspeção de 1º de dezembro, houve uma execução com evento real `schedule` registrada às 08h35 de Brasília, além das execuções manuais. O histórico verificado não demonstra pontualidade horária. O piloto `pulso.yml` tem disparo manual e agendamento condicionado a `RADAR_PULSE_SCHEDULE_ENABLED=true`, nos minutos :04, :19, :34 e :49. Consulta 5m, 15m, 1h e 4h, sem backfill mensal, dominância ou Kraken. O radar completo retém sete dias, o pulso retém três e cada workflow tem seu controle de concorrência.

Os [runners padrão em repositórios públicos](https://docs.github.com/en/billing/concepts/product-billing/github-actions) são gratuitos. O uso de armazenamento deve ser avaliado com a retenção e os limites da conta. A 24 coletas/dia e sete dias de retenção, um ZIP de 2,21 MB ocuparia cerca de 371 MB simultâneos somente para os históricos brutos. Esse cenário é uma estimativa de volume e não está habilitado. O limite de arquivo e o acesso a ZIP devem ser verificados antes de habilitar qualquer destino autorizado. O [GitHub documenta atrasos e descarte de eventos programados sob carga](https://docs.github.com/en/actions/how-tos/troubleshoot-workflows). Um chat que roda após o fechamento precisa conferir a hora efetiva e a cobertura antes de comentar o candle recente.

## Validação

- 61 testes passaram na execução local com as integrações Spot, Binance Futures e Kraken habilitadas. Na [execução de CI](https://github.com/Tawfik-Metwally/crypto-radar-ai/actions/runs/46658359397), a matriz padrão também passou. As integrações de rede são opt-in.
- O [radar no GitHub](https://github.com/Tawfik-Metwally/crypto-radar-ai/actions/runs/46658414114) entregou 45/45 séries. O ZIP de resumo e manifesto teve 212.774 bytes. O [pulso no GitHub](https://github.com/Tawfik-Metwally/crypto-radar-ai/actions/runs/46658414346) entregou 20/20. Desde o disparo, as execuções manuais terminaram em 26 e 14 segundos, respectivamente. Cobertura, idade e último fechamento foram conferidos após o download.
- O arquivo local passou pelo schema e pela verificação de SHA-256. O RSI foi reproduzido a partir dos fechamentos exportados em todas as séries com RSI no resumo. Bitstamp BTC/USD entregou 183 meses encerrados a partir de setembro de 2011, mais dezembro em formação. A Kraken confirmou OI de sete dias nos quatro contratos e cinco janelas sincronizadas com o Spot em cada contrato. A separação de liquidações em 1h ficou inconclusiva para BTC e ETH nessa amostra. CoinGecko tinha dois snapshots locais, insuficientes para a análise de tendência em sete dias.
- A [execução agendada observada](https://github.com/Tawfik-Metwally/crypto-radar-ai/actions/runs/46637886543) confirma que o evento automático chegou ao GitHub. O piloto de 15 minutos foi validado por disparo manual, e o consumo numérico pelo chat hospedado segue dependente de uma integração autorizada.
