# Painel do BTC

[← Início](../README.md) · [Estudos que levaram a ele](../docs/pesquisa/ESTUDOS.md)

Página única que mostra onde o preço costuma terminar, qual nível costuma vir primeiro e o que mudaria o cenário. Não diz se o preço vai subir ou cair, porque nos estudos isso não foi previsível. **Não envia ordens, não usa chave e não é recomendação de investimento.**

![Painel com dados inventados](../docs/imagens/painel-demo.png)

*Imagem de `demo.html`, com mercado inventado.*

## Ver funcionando

| Quero | Como |
| --- | --- |
| Só conhecer | Baixe o repositório e abra `painel/demo.html`. Funciona sem internet, com dados inventados |
| Ver o mercado de agora | Abra `painel/index.html`. Consulta a API pública da Binance a cada minuto enquanto a página está aberta |
| Guardar dados que não têm histórico | `node painel/coletar.js`, com Node 22 ou mais novo. A primeira vez pode passar de 1 minuto, depois leva cerca de 10 segundos |
| Coletar de hora em hora no Windows | Leia e rode `painel/agendar.ps1`. Só funciona com o PC ligado |

## O que aparece

| Parte | De onde vem | Limite conhecido |
| --- | --- | --- |
| Sombra de 1 a 7 dias | Oscilação atual e movimentos de 2024 para cá | No teste, a sombra de 80% cobriu 78%, 80% e 76% em 1, 3 e 7 dias. Em 7 dias, o preço furou para baixo em 19% das vezes e para cima em 5% |
| Qual nível vem primeiro | Distância até cada nível, medida em oscilações diárias | Confiável até 4 oscilações. Mais longe, errou até 16 pontos, e o painel avisa |
| Fases e eventos | Regras fixas para Wyckoff, SMC e Elliott | Só leitura. Nos testes elas não melhoraram as porcentagens |
| Regras em observação | Duas regras que não passaram no critério, comparadas com segurar | Conta sem dinheiro, com custo de 0,15% por compra ou venda |
| Trader IA | Leitura escrita por uma IA a partir de [INSTRUCOES.md](INSTRUCOES.md) | Cada palpite fica guardado com a foto dos dados e é conferido depois |

O painel também confere a si mesmo. Ele refaz cada previsão só com o que existia no dia e compara com o que aconteceu.

## Arquivos

| Arquivo | Papel |
| --- | --- |
| `modelo.html`, `calc.js`, `tabelas.json` | Tela, cálculos e tabelas |
| `montar.js` | Junta tudo em `index.html` e `demo.html` |
| `demo.js` | Mercado inventado da demonstração |
| `coletar.js` | Livro de ofertas, open interest, comprados e vendidos, liquidações, notícias, ETFs, juros e dólar |
| `diario.js` | Foto dos dados, registro dos palpites da IA e placar por prazo |
| `calibrar.py` | Refaz `tabelas.json` com velas de 4 horas da Binance Vision. Precisa de NumPy e Numba |
| `testes.js` | `node --test painel/testes.js` |

`dados/`, `diario/` e `leituras.js` ficam só no computador de quem usa e estão no `.gitignore`.

## Fontes e licenças

Preços e futuros da Binance, liquidações da OKX, ETFs por [The Commoner Bitcoin ETF Tracker by TFTC](https://www.tftc.io/bitcoin-etf-flows/) com dados da SoSoValue, juros do Tesouro dos EUA, câmbio do Banco Central Europeu pelo Frankfurter, medo e ganância da Alternative.me e títulos da CoinDesk e da Cointelegraph. Cada fonte tem seus termos, e nenhum dado bruto é publicado aqui. Veja [permissões de dados](../docs/PERMISSOES_DADOS.md).

`tabelas.json` traz só estatísticas calculadas a partir dos arquivos da [Binance Vision](https://github.com/binance/binance-public-data), sob CC BY-NC-SA 4.0. A licença MIT vale para o código.
