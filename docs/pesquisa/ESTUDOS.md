# Estudos de estratégia, dezembro de 2026

[← Início](../../README.md) · [Painel do BTC](../../painel/README.md) · [Evolução](../guia/EVOLUCAO.md)

**Nenhuma estratégia foi aprovada para operar.** Esta página conta o que foi testado, o que falhou e o que sobrou. A numeração de 6 a 37 é a dos estudos e não corresponde às oito fases do projeto. São simulações sobre o passado, sem dinheiro real, e não são recomendação de investimento.

## Como foram feitos

- O critério de aprovação foi escrito antes de rodar. As exceções são os estudos 15, 19 e 29, que foram análises abertas.
- Sinais só com informação que já existia na hora, compra e venda depois do sinal, custo de 0,15% por lado na maior parte dos estudos.
- Comparação com segurar as moedas e com o mesmo sinal deslocado no tempo, para medir sorte.
- Quando algo passava, era testado em moedas ou períodos que não participaram da escolha.
- O que foi percebido só depois do resultado está marcado como pista, nunca como aprovação.

**R** é o risco inicial de uma operação. +0,50 R quer dizer ganhar metade do que se arriscou.

## Regras de preço e tendência

| Estudo | Pergunta | Resultado |
| --- | --- | --- |
| 6 e 6B | Outra saída ou outro filtro salva a entrada por cruzamento de médias em 4 horas? | Não. Em sete ativos novos ela perdeu 0,15 R por operação |
| 6C e 6I | Comprar rompimentos de 50 dias ou as moedas mais fortes da semana funciona? | Passou em 2019 a 2022 e em 201 moedas novas. Mas depende das grandes altas, espera semanas, e a carteira de rompimentos perdeu em 2024, 2025 e 2026 |
| 6D | Dá para prever quais repiques continuam? | Não. Com 25 dados históricos, nenhuma das 36 regras foi elegível |
| 6E a 6H | Dá para terminar todo ano no positivo só comprando? | Não. A melhor regra ainda perdeu 2,4% em 2018, com o BTC em −72% |
| 6J | Entradas de 5 minutos com SMC têm vantagem? | Não. O ganho antes do custo é zero |
| 9 | Uma regra para cada cenário, tempo gráfico, compra e venda? | 960 combinações, nenhuma carteira passou em 244 moedas novas |
| 11 | Um filtro de mercado melhora os rompimentos? | Não passou em 2018 a 2020 |
| 12 | Regras fixas pegam as altas curtas? | 240 combinações, nenhuma passou |
| 17 | Vale comprar só quando o BTC arranca? | Melhor pista até ali, reprovada por perder 11% em 2026 |
| 18 e 19 | Como aproveitar uma altseason? | Regras fortes em 2021, com quedas de 63% ou mais. O resultado muda muito com pequenos ajustes |
| 20 a 23 | Wyckoff, SMC, Elliott ou uma regra para a queda melhoram? | Nenhuma versão passou. Na queda, ficar em caixa foi melhor |

## IA como analista

As IAs receberam casos sem nome da moeda nem data. Alguns analistas ainda disseram suspeitar da época, e isso foi registrado.

| Estudo | Pergunta | Resultado |
| --- | --- | --- |
| 7A | A IA separa bons repiques? | Não. Ficou em 0,44, onde 0,50 é sorte |
| 7B a 7D | A IA escolhe melhor o tamanho da operação? | Um teste passou, com +0,50 R, e o seguinte, em 2025 e 2026, não confirmou |
| 10 | A IA vende melhor que a regra? | Não. Vendeu cedo demais as maiores altas |
| 13 e 14 | A IA opera bem a cada 2 horas? | Não. Perdeu 32% e 37%, pior que entradas sorteadas |
| 15 e 16 | Corrigir os erros dela ajuda? | Reduziu a perda, sem mostrar vantagem sobre o sorteio |
| 24 e 25 | A IA melhora uma regra pronta? | Empatou. Recusar compras pareceu útil e não se confirmou em outras moedas |

## Movimentos curtos

| Estudo | Pergunta | Resultado |
| --- | --- | --- |
| 26 | Livro, futuros e fluxo avisam o movimento em até 12 horas? | Nenhum sinal cobriu o custo |
| 27 | E de 1 a 3 dias? | Não passou |
| 28 | Comprar depois da expulsão de posições alavancadas funciona? | Não se confirmou. A carteira perdeu 20,5%, com queda de 58% |
| 29 | Por que as altas de dezembro não viraram lucro? | Só ficam claras depois. As melhores regras de uma quinzena perderam na seguinte |

## O que levou ao painel

| Estudo | Pergunta | Resultado |
| --- | --- | --- |
| 30 | O que é previsível no BTC? | A direção não, com acerto de 48% a 52%. **A faixa de preço sim**, com cobertura de 79% a 81% para uma meta de 80% |
| 31 e 32 | As escolas gráficas mudam as chances? | Não o bastante. Entraram no painel só como leitura |
| 33 a 35 | Algum padrão funciona só no mercado recente? | O rompimento de faixa se destacou desde 2024 e não se confirmou em 30 moedas novas |
| 36 | Fluxo dos ETFs, juros e dólar antecipam a direção? | Não. O fluxo segue o preço. Comprar só com 5 pregões de entrada positiva ficou como pista |
| 37 | A regra do estudo 17 resiste a moedas novas? | Quase. É a pista mais forte, detalhada abaixo |

## Depois do painel, 25/12/2026

Perguntas sobre como ler o cenário, não sobre operar. Não têm número porque não testam estratégia.

| Pergunta | Resultado |
| --- | --- |
| O desenho da faixa diz por que lado o preço sai? | Não mais que a posição do preço. Em 111 casos de 14 moedas guardadas para a prova, a melhor regra com desenho e cenário acertou 77, e só a posição acertou 79 |
| Sair da faixa por cima quer dizer que o fundo foi feito? | Não. Em 35 moedas, sair, falhar e perder o fundo depois é um caminho comum. O caminho mais provável acertou 57% das vezes em 1 ano |
| O que os ciclos desde 2010 dizem de um fundo? | Em quedas de 60% ou mais com repique, o fundo foi renovado em 14 de 19 vezes. Os 3 que vieram depois da semana 50 seguraram, mas são só 3 |
| Dominância e on-chain antecipam o preço? | Nenhum avisou do mesmo jeito até 2022 e de 2023 para cá. Entraram como contexto |
| O USDT.D desempata quando o BTC está indefinido? | Não. É quase o inverso do BTC. Quando saiu da própria faixa antes de BTC e ETH, desde 2023, acertou 13 de 21, 62%, e só a posição do preço dava 71% |

## A pista mais forte, ainda não aprovada

Compra as 3 moedas mais fortes quando o BTC sobe mais de 5% em 3 dias e está acima da média de 50 dias. Sai quando ele perde força. Regra sem nenhuma mudança em relação ao estudo 17.

| 2024 a 2026, com custo | 9 moedas do projeto | 30 moedas novas |
| --- | ---: | ---: |
| Regra | +119% | +84% |
| Pior queda | 15% | 22% |
| Filtro simples com a mesma exposição | +10% | −1% |
| Segurar todas em partes iguais, refeitas todo dia e sem custo | −52% | −75% |

**Por que não foi aprovada.** Sem as 5 melhores entradas, as 30 moedas novas ficam em −14%, e o critério exigia continuar no positivo. São só 48 entradas em 3 anos, e o período já tinha sido visto no estudo 17. Desde 26/12/2026 ela é acompanhada no painel, sem dinheiro e sem mudar os números.

## Erros encontrados no caminho

- Nos estudos 26 a 28, o total da carteira era calculado de forma errada quando havia operações ao mesmo tempo. No 28, a perda correta é de 20,5%, e não 10,4%. As conclusões não mudaram.
- Na primeira versão do painel, a chance de níveis distantes parecia mais segura do que era. Agora ele avisa.
- Os erros da carteira e do painel apareceram numa revisão pedida a outra IA e foram conferidos com contas refeitas.

## Limites

- A lista de 9 moedas foi escolhida em 2026, então o passado delas é otimista.
- Muitas ideias foram testadas nos mesmos anos. Isso aumenta a chance de algo parecer bom por sorte, e por isso a busca no histórico foi encerrada.
- Os dados brutos não são publicados, por causa das licenças das fontes. O [código do painel](../../painel/README.md) está aqui, e o dos estudos fica num repositório privado.
