# DEC-276 — consumidor seletivo candidato (diagnóstico)

Base AI: dd14ac23e64a3b563b225e0d82e4a1b08381bb51. Somente código público/fixtures inventadas. Não é release nem autorização operacional.

## Arquivos e execução

- `verifier.js`: `createVerifier()`, verificador ECMAScript puro, assíncrono, SHA-1 Git blob/SHA-256, UTF-8, JSON canônico estrito, catálogo, grants, validade, reconstrução seletiva e extensão F5.
- `connector.js`: `createConnectorConsumer(createVerifier).consume(options)`, adaptador somente leitura para respostas nativas GitHub. Sem Node, browser, WebCrypto, TextEncoder, rede direta ou Python no consumo. O host fornece duas funções autenticadas.
- `tests.js`: `await runTests(createVerifier, createConnectorConsumer)`; executar as três declarações revisadas no runner JS isolado, e chamar a função. Nunca executar código recebido de dados/payload; só este código pinado, revisado. A disponibilidade do runner e funções no agendamento não foi comprovada nesta tarefa. Se indisponíveis, NA; não usar outro ambiente para fingir prova.

## Fronteira de confiança (obrigatória)

`options`: {fetch, fetchFile, release, evidence, now, clock, seenRuns, labels, f5Labels}. Use funções nativas GitHub `fetch({url})` e `fetch_file({repository_full_name,path,ref,encoding})`; preserve `result.content` integral e `result.sha`. Não transcrever/normalizar bytes. `now` deve vir de relógio UTC confiável e `clock` deve fornecer leitura atual de segundos UTC confiáveis no início/fim; `seenRuns` é cursor independente autenticado/persistido pelo Coordenador (IDs já consumidos; não o inventar/vazio por padrão). Código não grava cursor.

`release`: {engine, engineTree, dispatcher, workflowHash, launcherHash, basePolicyHash, f5PolicyHash, f5GitPolicyHash} obtidos do release aceito independentemente, não do recibo. `evidence`: {identity, manifest:{sha256,bytes}, provenance:"INDEPENDENT_PIN", f5?, policyRaw?}. identity tem campos exatos SourceAuthority do leitor Python. Exigir run_id, modo solicitado/efetivo, corte, validade, manifesto e vínculo financeiro provenientes de evidência independente autorizada. `evidence.f5`: {authority:RunAuthority, policyRaw?, gitPolicyRaw?, gitPolicyHash, legacy:{manifesto_incremental.json:{sha256,bytes}, radar.json ou pulso_privado.json:{sha256,bytes}}}. A autoridade e os hashes esperados permanecem independentes. Os bytes A1/A2/A3 são recuperados do launcher pinado autenticado (blob Git e SHA256 independente), nunca do recibo. Fornecimento de `policyRaw`, `f5.policyRaw`, `f5.gitPolicyRaw` é opcional e, se presente, exige igualdade exata. A2 inválida bloqueia base; A1/A3 inválidas isolam F5. Não há interpretação de Python: gramática restrita a literais ASCII concatenados e `inflate(b64decode(...))`, base64 estrito e zlib/DEFLATE limitado (128 KiB launcher/input, 2 MiB A2, 64 KiB A1/A3). Validador de grants anterior permanece intacto. O literal provenance não comprova origem; quem chama deve verificá-la. Se manifest/corte/commit financeiro/principal não puderem ser estabelecidos independentemente sem ZIP, o objetivo real fica bloqueado (base ou extensão conforme dependência). Não preencher por observação visual. A interface não é prova CR-PROOF-V1/V3.

O adaptador consulta ref da branch trader-view por lista de branches (falha fechada se lista pode estar incompleta), commit→tree recursiva, repo privado, workflow por nome e lista geral Actions filtrada branch/main + workflow_dispatch (seleciona primeiro workflow id, não fallback ao run anterior; rota workflow-specific foi rejeitada neste chat), detalhe do run, commit motor/tree, bytes workflow/launcher pinados e seus hashes/literais, lista completa por run e segunda listagem geral paginada de artefatos, cruzadas por ID real. Ao final reconcilia latest/ref. Leitura de conteúdo exclusivamente no commit imutável. F5 metadata/falhas opcionais isoladas. Sem escrever nada. Não baixa ZIP; digest API não prova bytes do ZIP. Sem consulta financeira, dados reais, ordens ou prova. Para rodada futura, se algum recurso/âncora não estiver disponível, não analisar dados como atuais.

## Escopo

Política inicial A2 apenas FULL/AUTO→FULL (542 folhas possíveis), contagens técnicas e indicadores/tendência explícitos; PULSE base, SQLite, contexto, carteira, quaisquer outros grants/folhas são recusados ou NA. Catálogo PULSE e metadados de validade reconhecidos; F5 normalizado 4h/1d (PULSE apenas 4h). F5 A1/A3, L1 e Q1/NA; L6 textual não autorizado. Não é paridade completa do relatório. Base sem equivalência financeira, V3 e CR-PROOF-V1 pendentes, nenhuma autorização_operacional. Número inteiro seguro; float Python/JS compatível nas formas verificadas, rejeitar representação divergente, não presumir equivalência universal de binary64. Inventário ≤512 arquivos/4 MiB, index ≤2 MiB, páginas ≤128 KiB, limites específicos F5. Uma resposta incompleta/truncada não equivale a conteúdo lido. Sem nova dependência ou serviço.

## Testes e evidência

Validação residual DEC-276 em cima da árvore completa de `09a9cac7`: execute
`python -I -B -X utf8 tools/trader-scheduled/oracle_compare.py` com o Node
já disponível. O comparativo focal executa as quatro fixtures sobre
`read_committed` e uma quinta no sentido produtor Python → leitor JS, usando
somente dados sintéticos. O código JS roda em contexto sem APIs do host.
A reconciliação final aplica a validade global verificada do F5, inclusive
quando a seção solicitada é NA ou vence depois do complemento.

Entrega inicial: JS V8 isolado, respostas sintéticas, sem nova sonda ou agendamento. Os grupos e medidas daquele ensaio seguem abaixo. Naquela sessão a árvore integral não estava acessível.

Oráculo focal inicial em CPython 3.13.5 Linux: recuperado `trader_view.py` do pacote anteriormente aprovado e aplicados exclusivamente os deltas do pin; blob Git ef48b754da43f5f6f9d2d91198190de13f0d6fdb recalculado. Carregada função real read_sections isoladamente, imports relativos não usados removidos do AST, helpers necessários de JSON/catálogo/tempo injetados conforme fonte inspecionada. Fixture V1 index SHA256 51771eb736d7ca31b6c99d509a85d008a76668d5c5ed140c8508d80bc18e9845 (25.515 B) e resultado canônico SHA256 7675388bc85a745ebf1c08b192cf474b2d7634a864b2819e6887f80f08120f55 coincidem byte a byte com JS. 5/5 controles: positivo e seleção uma página, truncamento, expiração, política alterada, JSON UTF-8 floats. Corpus separado 523 binary64 finitos, 12.081 B, SHA256 5689938fdc878a3ea50b1c9cf3148a9f73a9ab3dd9a2dc31f36a671d5451e3f5 calculado em Python e conferido em JS. A equivalência fica limitada aos cenários validados. Disponibilidade de JS e âncoras no agendamento ainda depende de prova operacional.

[
  {
    "name": "hash vectors",
    "pass": true
  },
  {
    "name": "canonical types and Unicode",
    "pass": true
  },
  {
    "measure": 27580,
    "reads": [
      "recibo_transporte.json",
      "index.json",
      "overview.json",
      "parts/00000.json"
    ]
  },
  {
    "name": "FULL/AUTO selective",
    "pass": true
  },
  {
    "name": "tamper/truncated",
    "pass": true
  },
  {
    "name": "invalid run",
    "pass": true
  },
  {
    "name": "expiry/replay",
    "pass": true
  },
  {
    "name": "extra/path/truncated tree",
    "pass": true
  },
  {
    "name": "identity/grant",
    "pass": true
  },
  {
    "name": "malformed V2 isolated",
    "pass": true
  },
  {
    "name": "reconstruct",
    "pass": true
  },
  {
    "f5_measure": 32728,
    "reads": [
      "recibo_transporte.json",
      "index.json",
      "overview.json",
      "parts/00000.json",
      "f5/index.json",
      "f5/series/00000.json"
    ]
  },
  {
    "name": "V2 F5 positive and extension-only failure",
    "pass": true
  },
  {
    "native": {
      "metadataCalls": 12,
      "metadataBytes": 3705,
      "codeCalls": 2,
      "codeBytes": 166,
      "viewCalls": 4
    },
    "viewBytes": 27580
  },
  {
    "name": "native connector adapter with authenticated response shapes (synthetic)",
    "pass": true
  },
  {
    "name": "Python binary64 canonical corpus",
    "pass": true
  },
  {
    "mode": "FULL",
    "q1": 10,
    "reads": [
      "recibo_transporte.json",
      "index.json",
      "overview.json",
      "parts/00000.json",
      "f5/index.json",
      "f5/series/00000.json",
      "f5/quality.json"
    ],
    "bytes": 33216
  },
  {
    "mode": "PULSE",
    "q1": 5,
    "reads": [
      "recibo_transporte.json",
      "index.json",
      "overview.json",
      "f5/index.json",
      "f5/series/00000.json",
      "f5/quality.json"
    ],
    "bytes": 35266
  },
  {
    "name": "FULL and PULSE F5 Q1, selective and extra-path isolation",
    "pass": true
  },
  {
    "name": "float leaves return numbers; stale cursor and missing anchor block",
    "pass": true
  }
]

## Delta DEC276 — políticas autenticadas

Teste focal em V8 isolado com vetores gerados por CPython 3.13.5 stdlib zlib (stored/fixed/dynamic), política inventada de 381 bytes, SHA256 comparado pelo verificador. Não contém nenhum grant/digest operacional. O comparativo Python integral aceito anteriormente permanece inalterado; não reexecutado. Comando focal: `runTests(createVerifier, createConnectorConsumer, false, ["native connector adapter with authenticated response shapes (synthetic)","Global F5 expiry during final reconciliation","FULL and PULSE F5 Q1, selective and extra-path isolation","Authenticated policy recovery — Python stored/fixed/dynamic","Authenticated ASCII literals and rejection of ambiguous syntax"])`. A API externa conserva as demais âncoras, relógio, cursor e proveniência. Nenhum agendamento, produção, coleta, V3 ou escrita. Resultados medidos:

[
  {
    "native": {
      "metadataCalls": 12,
      "metadataBytes": 3705,
      "codeCalls": 2,
      "viewCalls": 4
    },
    "viewBytes": 27580
  },
  {
    "name": "native connector adapter with authenticated response shapes (synthetic)",
    "pass": true
  },
  {
    "mode": "FULL",
    "q1": 10,
    "reads": [
      "recibo_transporte.json",
      "index.json",
      "overview.json",
      "parts/00000.json",
      "f5/index.json",
      "f5/series/00000.json",
      "f5/quality.json"
    ],
    "bytes": 33216
  },
  {
    "policyBytes": {
      "A1": 3936,
      "A2": 381,
      "A3": 3498
    },
    "launcherBytes": 8814
  },
  {
    "name": "Global F5 expiry during final reconciliation",
    "pass": true
  },
  {
    "mode": "PULSE",
    "q1": 5,
    "reads": [
      "recibo_transporte.json",
      "index.json",
      "overview.json",
      "f5/index.json",
      "f5/series/00000.json",
      "f5/quality.json"
    ],
    "bytes": 35266
  },
  {
    "name": "FULL and PULSE F5 Q1, selective and extra-path isolation",
    "pass": true
  },
  {
    "compression": "stored",
    "compressedBytes": 392,
    "canonicalBytes": 381
  },
  {
    "compression": "fixed",
    "compressedBytes": 280,
    "canonicalBytes": 381
  },
  {
    "compression": "dynamic",
    "compressedBytes": 249,
    "canonicalBytes": 381
  },
  {
    "name": "Authenticated policy recovery — Python stored/fixed/dynamic",
    "pass": true
  },
  {
    "name": "Authenticated ASCII literals and rejection of ambiguous syntax",
    "pass": true
  }
]

## Delta DEC276 B2 — metadados oficiais

As duas consultas são distintas e autenticadas, porém da mesma autoridade GitHub. Não se chama o endpoint individual indisponível nem se duplica a primeira resposta. Cada snapshot lê a lista do run (até 10) e TODAS as páginas gerais (10 por página, máximo 10 páginas/100 registros); rejeita total_count incoerente, truncamento, duplicação e ausência/divergência de ID relevante. Cada resposta tem limite de 2 MiB, cada snapshot até 4 MiB de UTF-8 efetivamente recebido; até dois snapshots (pré/pós), 22 chamadas de metadados de artefatos no pior caso. Outros runs são permitidos; novos artefatos relevantes do mesmo run ausentes da primeira lista são divergência. Compara campos id/name/size_in_bytes/digest/expired/created_at/expires_at/workflow_run completo e updated_at quando presente em qualquer resposta (presença, valor e formato). Mantém norm do verificador, não substitui ZIP digest por prova dos bytes ZIP. Reconcilia ambos snapshots e valida frescor com o relógio final. Falha de completude global bloqueia base; divergência exclusivamente F5 isola F5. A interface de fixture do verificador não mudou. 

Testes focais V8 com dados inteiramente inventados: `runTests(createVerifier, createConnectorConsumer, false, ["B2 independent responses pagination and metadata gates","B2 F5 isolation in real adapter path"])`. Os testes antigos do adaptador tiveram somente rotas sintéticas atualizadas. Não reexecutados oráculos/corpus/políticas aceitos.

[
  {
    "b2F5Transport": {
      "metadataCalls": 14,
      "metadataBytes": 7659,
      "codeCalls": 2,
      "viewCalls": 6,
      "artifactRepoPages": 2,
      "artifactMetadataBytes": 3076
    }
  },
  {
    "name": "B2 F5 isolation in real adapter path",
    "pass": true
  },
  {
    "b2Pages": 2,
    "b2Calls": 3,
    "b2Bytes": 4861
  },
  {
    "name": "B2 independent responses pagination and metadata gates",
    "pass": true
  }
]

## DEC276 — leitor B1 autônomo e sessão limitada
O leitor usa release pins/cursor fornecidos por autoridade independente, último run manual main success tentativa1 e lista REST jobs completa (um job coletar), autentica código antes de logs, identifica steps e limites temporais e grupos do runner (comando exato do workflow, fim de grupo, marcador único, resumo sucesso e grupo upload radar posterior). Exige linha ASCII canônica <=2048B, logs <=2MiB/40000 linhas, término esperado do job, rejeita ambiguidade, eco/ANSI, linha NA, truncamento observável, incompatibilidade de formato. Confronta ID/digest/bytes ZIP e intervalo de upload com B2 pré/pós. Logs e metadados são da mesma autoridade; marcador não é assinatura, não prova membros ZIP/V3, nem autenticidade contra produtor/runner comprometido ou uma injeção perfeita de stdout dentro do step confiável. Se essa fronteira não for aceitável, não consumir. O conector não fornece checksum/completude criptográfica dos logs; limites e sentinelas não provam ausência de truncamento interno invisível. Sem fallback assistido.
 
API `startAutonomous({fetch,fetchFile,fetchJobLogs,readCursor,release,now,clock,seenRuns,labels,f5Labels,fixture:false})` retorna sessão opaca; `await session.advance()` até resultado final; `abort()` encerra. Quatro fases: preflight, âncoras, seleção, reconciliação. Checkpoints retornados são descritores informativos, jamais credenciais; não há import/resume de JSON nem API que aceite checkpoint de terceiros. O estado vive exclusivamente no gerador/closure original autenticado pelo host; cursor reconsultado e relógio/deadline/release/request vinculados, checks finais sempre novos. Sem armazenamento de payload ou escrita de cursor. Limites 14 chamadas/8MiB por fase, 60 chamadas/16MiB por sessão, deadline de 600s ou TTL menor; readCursor é uma callback confiável do host, contabilizada uma chamada e bytes da projeção do cursor, não mede resposta externa bruta. O host deve garantir custo real de suas callbacks (uma chamada por callback); não esconder múltiplas chamadas. Commit via Git data /git/commits (sem diff REST) no modo autônomo. O host Chat Code Mode com isolates descartáveis entre invocações não oferece continuidade autenticada da closure: nesse host, se limite agregado interromper a sessão, NA_HOST_CONTINUIDADE; não transportar checkpoint por texto/modelo, não contornar limites. Sessão sintética validada, prova real pós-publicação e host persistente pendentes. API assistida original mantida, sem repetição de run aceito.
 
Teste focal: `runTests(createVerifier, createConnectorConsumer,false,["B1 autonomous log and bounded session integration"])`.
 
[
  {
    "autonomous": {
      "metadataCalls": 15,
      "metadataBytes": 5562,
      "codeCalls": 2,
      "viewCalls": 4,
      "artifactRepoPages": 2,
      "artifactMetadataBytes": 1600,
      "codeBytes": 570,
      "logCalls": 1,
      "logBytes": 2266,
      "cursorCalls": 6,
      "callCount": 28,
      "byteCount": 35990,
      "phases": 4,
      "finalPhaseCalls": 6,
      "finalPhaseBytes": 1448
    },
    "phases": [
      {
        "stage": "PREFLIGHT",
        "calls": 11,
        "bytes": 2843
      },
      {
        "stage": "ANCHORS",
        "calls": 6,
        "bytes": 4117
      },
      {
        "stage": "SELECTED",
        "calls": 5,
        "bytes": 27582
      }
    ],
    "viewBytes": 27580
  },
  {
    "name": "B1 autonomous log and bounded session integration",
    "pass": true
  }
]

Complemento focal do leitor B1: a primeira fixture com saída float expôs `NUMBER_UNTYPED` no descritor SELECTED (canon aceita ints e Float interno, mas resultado público usa números JS). Corrigido para SHA256 da serialização JSON JS do resultado, meramente informativo, não autentica checkpoint nem substitui hashes canônicos da View. Relógio reavaliado após leitura do cursor. Testes afetados com F5 positiva/isolada pré/pós, float, NA seletivo, regressão de relógio e cap de chamadas. Falha original preservada; nenhum teste antigo aceito repetido. 

{
  "before": [
    {
      "name": "B1 autonomous F5, float checkpoint and host caps",
      "pass": false,
      "error": "Error: NUMBER_UNTYPED"
    }
  ],
  "after": [
    {
      "autonomous": {
        "metadataCalls": 15,
        "metadataBytes": 5562,
        "codeCalls": 2,
        "viewCalls": 4,
        "artifactRepoPages": 2,
        "artifactMetadataBytes": 1600,
        "codeBytes": 570,
        "logCalls": 1,
        "logBytes": 2266,
        "cursorCalls": 6,
        "callCount": 28,
        "byteCount": 35990,
        "phases": 4,
        "finalPhaseCalls": 6,
        "finalPhaseBytes": 1448
      },
      "phases": [
        {
          "stage": "PREFLIGHT",
          "calls": 11,
          "bytes": 2843
        },
        {
          "stage": "ANCHORS",
          "calls": 6,
          "bytes": 4117
        },
        {
          "stage": "SELECTED",
          "calls": 5,
          "bytes": 27582
        }
      ],
      "viewBytes": 27580
    },
    {
      "name": "B1 autonomous log and bounded session integration",
      "pass": true
    },
    {
      "floatF5": {
        "metadataCalls": 15,
        "metadataBytes": 8684,
        "codeCalls": 2,
        "viewCalls": 7,
        "artifactRepoPages": 2,
        "artifactMetadataBytes": 3076,
        "codeBytes": 8846,
        "logCalls": 1,
        "logBytes": 2265,
        "cursorCalls": 6,
        "callCount": 31,
        "byteCount": 53025,
        "phases": 4,
        "finalPhaseCalls": 6,
        "finalPhaseBytes": 2186
      },
      "viewBytes": 33218
    },
    {
      "name": "B1 autonomous F5, float checkpoint and host caps",
      "pass": true
    }
  ]
}

## DEC276 — autoridade de dispatcher V1 (candidata; exige aceite antes de uso real)
Modo autônomo novo: em vez de `release.dispatcher`, fornecer `release.codeAuthority={version:1,baselineCommit,baselineTree}` junto aos sete pins independentes engine, engineTree, workflowHash, launcherHash, basePolicyHash, f5PolicyHash, f5GitPolicyHash. Fonte de confiança: Coordenador/host autenticado, não log, View, main atual, caller não confiável ou lista arbitrária. Schema fechado, sem dispatcher simultâneo ou allowlist extensível. A API exact-pin anterior continua disponível no modo assistido e autônomo.
 
Último run oficial, detail/list, repo privado, workflow, tempo/attempt e cursor são verificados. Resolve o SHA efetivo exclusivamente de run.head_sha; cadeia autenticada Git /git/commits com até 8 arestas, um pai por descendente, sem merges/ciclos, baseline tree independente exata. Inventários recursivos completos (<=512 entradas, caminhos UTF8 <=512B), reconstituição SHA1 de cada subtree e root Git, igualdade paths/modos/tipos/blobs e tamanhos de blobs idênticos, única exceção os três blobs regulares 100644 existentes carteira/checkpoint.json, carteira/integridade.json, carteira/decisoes-adicionais.json. Subtrees só diferem se ancestrais de blob autorizado alterado. Rejeita symlink, submodule, execução inesperada, adição/remoção/rename, código/config/pins/políticas/decisão inicial alterados. Nenhuma leitura de conteúdo financeiro, nenhum diff REST. A prova compara endpoints e ancestralidade linear: não audita deltas intermediários restaurados nem autoriza conteúdo financeiro, V3/CR-PROOF-V1 ou release novo. Confia na API autenticada para commit/pais, SHA1 Git para inventário e SHA256 independente para workflow/launcher. Código efetivo lido pelo SHA real e blob vinculado à árvore, hashes/políticas mantidos; release efetivo congelado em closure, identidade real no atestado/recibo/verificador. Divergência NA_RELEASE, sem autopin.
 
Fases novas DISCOVERY/AUTHORITY antes de PREFLIGHT, total seis fases, sem ampliar 14 calls/8MiB fase, 60/16MiB global, prazo600s/TTL. Até 11 GETs no resolver (9 commits+2 árvores), mais uma leitura cursor na fase; todos via get com orçamento existente, métricas authorityCalls/authorityBytes. Cursor no modo dinâmico: fetchFile diretamente no Knowledge main research/DEC276_CURSOR_DIAGNOSTICO.json, blob UTF8 SHA1 e schema/namespace/seenRuns, limite128KiB, contabiliza bytes reais (não projeção); sem callback IO escondido. Reconciliação final mantém consultas novas, sem leitura de main financeira. Closure original obrigatória; sem import de checkpoint. Host Chat/agendado não comprovado. Candidato sintético, sem execução real paralela ao Agente.
 
Testes focais V8 novos: ["Dispatcher authority V1 complete Git trees and bounded ancestry","Dispatcher authority V1 autonomous integration and final gates"].
 
[
  {
    "authorityEqualCalls": 2,
    "authorityDescendantCalls": 4,
    "changed": [
      "carteira/checkpoint.json",
      "carteira/decisoes-adicionais.json",
      "carteira/integridade.json"
    ],
    "entries": 15
  },
  {
    "name": "Dispatcher authority V1 complete Git trees and bounded ancestry",
    "pass": true
  },
  {
    "dynamicTransport": {
      "metadataCalls": 19,
      "metadataBytes": 12620,
      "codeCalls": 2,
      "viewCalls": 7,
      "artifactRepoPages": 2,
      "artifactMetadataBytes": 3076,
      "codeBytes": 8846,
      "logCalls": 1,
      "logBytes": 2265,
      "cursorCalls": 8,
      "callCount": 37,
      "byteCount": 57749,
      "phases": 6,
      "finalPhaseCalls": 6,
      "finalPhaseBytes": 2382,
      "authorityCalls": 4,
      "authorityBytes": 3936,
      "cursorBytes": 800
    },
    "stages": [
      "DISCOVERY",
      "AUTHORITY",
      "PREFLIGHT",
      "ANCHORS",
      "SELECTED"
    ],
    "viewBytes": 33218
  },
  {
    "name": "Dispatcher authority V1 autonomous integration and final gates",
    "pass": true
  }
]

## DEC276 — Escala V2 (candidata; aceite material obrigatório)
V1 linear e exact-pin seguem opções explícitas, sem fallback automático. V2: escolher `release.codeAuthority.version=2` por autoridade independente, mantendo todos os pins anteriores. Prova compacta DAG: GET exato `/compare/<baseline>...<dispatcher>?per_page=1&page=2`; documentação oficial informa files/patches somente na primeira página paginada. Rejeita presença de files, truncamento explícito, URL divergente, base/merge base não idênticas ao baseline, behind!=0, contagens incoerentes, status inválido, página vazia se total>=2 ou não vazia se total<2. 0/1 commits: página 2 vazia esperada, se API retornar erro => NA_RELEASE, sem retry página 1. Commit Git efetivo e baseline consultados separadamente, baseline tree pinada, inventários completos e reconstrução SHA1 de todas subtrees/root, allowlist fixa intacta. Lista parcial não prova linearidade; V2 aceita merges no DAG desde que endpoints equivalentes, não audita deltas intermediários revertidos. V1 rejeita merges e >8 arestas. V2 remove limite histórico de oito arestas, mas não garante API disponível para qualquer tamanho. 3 GETs igualdade, 4 árvores iguais/commits diferentes, 5 árvores diferentes, independentemente de ahead_by. Nenhum repin.
 
### B2 escala limitada por orçamento
Em V2 somente, enumeração geral completa usa per_page=100 (máximo documentado GitHub), até 9 páginas/900 registros. Lista do run mantém cap10 e rota original. Mesmo algoritmo de completude/count/duplicatas/ID e correspondência integral, inclusive registros relevantes do mesmo run ausentes da lista; mesmos 2MiB/resposta e 4MiB/snapshot; 9 páginas derivadas de 14 calls/fase: anchors 1 cursor+1 jobs+1 log+1 cursor+1 run list+9 repo=14; final 1 cursor+1 run list+9 repo+1 latest+1 ref+1 cursor=14. V1/exact-pin mantêm 10 por página/100 registros. Acima de 900 ou bytes/calls insuficientes: fail closed, não capacidade infinita. GET individual ID oficial não demonstra ausência de outro relevante omitido na lista por run; indisponível no Chat observado. Filtro oficial name pode reduzir irrelevantes mas cresce com histórico dos três nomes e requer completude de cada nome inclusive ausências e duplicatas interlistas. Nenhum filtro run_id documentado para listagem geral; não presumir. Futuro: prova escopada ao run com garantia oficial de completude equivalente, ou retenção existente auditada (não alterar aqui). Não substituir lista geral por três GETs/IDs apenas. Fontes: https://docs.github.com/en/rest/commits/commits#compare-two-commits e https://docs.github.com/en/rest/actions/artifacts#list-artifacts-for-a-repository. Nenhuma sonda real nova.
 
### Contrato host alvo (não ativado)
`runAutonomous(options)` executa até seis fases no mesmo processo/closure; retorna somente resultado final; aborta em falha. Mantém startAutonomous/advance/abort para host persistente confiável. Sem importação checkpoint, cache reconciliação ou write cursor. V2 verifica relógio local puro antes de GET/blob/log e nos guards originais; limites14/8MiB fase,60/16MiB global,600s/TTL intactos. Compare via get REST sem callback opaco; bytes são corpos UTF8 entregues, não overhead HTTP/envelope/bootstrap/redirect. Host alvo deve autenticar release privada independente, carregar fontes por SHA/OID, credencial existente de leitura mínima; GET api.github.com rota/repo exatos, TLS, redirect logs HTTPS temporário sem Authorization/cookies no segundo host, sem registrar URL assinada; bytes originais UTF8 estrito, limite por corpo e timeout antes de retornar, contabilizar GETs físicos inclusive redirect/preparação, falhar se orçamento não suportar sessão única. Nenhum segredo/log/payload real no AI público. Capacidade ferramentas/continuidade agendada a provar em delta autorizado: fixture no adaptador alvo sem rede/efeitos, depois única run natural elegível/reconciliação/oráculo independente; cursor somente Coordenador. Sem sessão persistente ou orçamento suficiente, NA_HOST_CONTINUIDADE/NA_HOST_BUDGET. Não criar serviço/token/instalação ou agendamento. Host local exact-pin anterior não demonstra V2 ou agendamento.
 
Registro de desenvolvimento: primeira montagem da fixture não compilou por declaração duplicada de rows; corrigida antes de execução. Alterada apenas expectativa de versão inválida do grupo V1 de 2 para 3 (V2 agora reconhecida); grupo V1 aceito não reexecutado.
Testes focais novos V8:
[
  {
    "dagAhead": 12000,
    "dagCalls": 5,
    "mergeAcceptedExplicitly": true
  },
  {
    "dagIdenticalCalls": 3,
    "dagDirectCalls": 5
  },
  {
    "name": "Dispatcher V2 compact DAG ancestry and exact endpoints",
    "pass": true
  },
  {
    "scaledRows": 900,
    "scaledPages": 9,
    "scaledCalls": 10,
    "scaledBytes": 329601
  },
  {
    "name": "B2 scaled full pagination and unchanged gates",
    "pass": true
  },
  {
    "v2Scale": {
      "metadataCalls": 36,
      "metadataBytes": 674709,
      "codeCalls": 2,
      "viewCalls": 7,
      "artifactRepoPages": 18,
      "artifactMetadataBytes": 664732,
      "codeBytes": 8846,
      "logCalls": 1,
      "logBytes": 2265,
      "cursorCalls": 8,
      "callCount": 54,
      "byteCount": 719838,
      "phases": 6,
      "finalPhaseCalls": 14,
      "finalPhaseBytes": 333210,
      "authorityCalls": 5,
      "authorityBytes": 4369,
      "cursorBytes": 800
    },
    "stages": [
      {
        "stage": "DISCOVERY",
        "calls": 9,
        "bytes": 4017
      },
      {
        "stage": "AUTHORITY",
        "calls": 6,
        "bytes": 4469
      },
      {
        "stage": "PREFLIGHT",
        "calls": 3,
        "bytes": 8946
      },
      {
        "stage": "ANCHORS",
        "calls": 14,
        "bytes": 335878
      },
      {
        "stage": "SELECTED",
        "calls": 8,
        "bytes": 33318
      }
    ],
    "viewBytes": 33218
  },
  {
    "v2Small": {
      "metadataCalls": 20,
      "metadataBytes": 13053,
      "codeCalls": 2,
      "viewCalls": 7,
      "artifactRepoPages": 2,
      "artifactMetadataBytes": 3076,
      "codeBytes": 8846,
      "logCalls": 1,
      "logBytes": 2265,
      "cursorCalls": 8,
      "callCount": 38,
      "byteCount": 58182,
      "phases": 6,
      "finalPhaseCalls": 6,
      "finalPhaseBytes": 2382,
      "authorityCalls": 5,
      "authorityBytes": 4369,
      "cursorBytes": 800
    }
  },
  {
    "name": "Dispatcher V2 persistent host integration and limits",
    "pass": true
  }
]

## DEC277 — explicit analytical policy/index/overview v2 (candidate)
Consumer base DEC276 unchanged connector and oracle_compare.py. FULL and AUTO->FULL only; policy 1/index 1/overview 1 and receipt 1/2 discrimination by F5 preserved. Independently pinned policy required; all 542 baseline paths must be present in V2, up to 493 additional exact typed paths (1035 max). Catalog 171 incl four per-asset sections for each of Coinalyze/Kraken. Structural rules generated in ECMAScript from the frozen Python implementation, not a runtime private matrix or inherited/root grant. Exact records, array cardinality/ordering, enums, safe ints, finite typed floats, UTC, monthly/weekly boundaries, pivots with three boundaries and forming checks, IDs, price-volume variants, AVWAP, strength, flow, derivatives, counts and venues. No discarded/raw keys. The reader validates projected records, not unexported source/producer/algorithm testimony. Source provenance validation remains the producer's responsibility, independent B1/release and integrity gates remain obligatory. No grant for portfolio/history/raw/context, no new rights activated. V3 remains independently NA. V2 claims sorted unique relative grant_paths, exactly min(index TTL, granted deadlines) at cut, no page for all-expired, reconstruct/hash full original, validate all claimed leaves before filtering current grants, remaining TTL capped by receipt/artifact, never renew global TTL. Exposes separate section_limits map for limited true; NA_LIMITE and NA_VALIDACAO retained. Receipt F5 extension unchanged and isolated.
 
Schema-only comparison in authenticated V8: 493/493 new paths and 542/542 baseline paths match the approved map; all 493 corresponding structural descriptions match (52 source shapes). Initial comparison found 12 AVWAP source literal differences, corrected to exact public Binance URL; final zero mismatches. No private matrix, actual rights evidence or policy copied. Synthetic path classification subset matches counts 214/279; this is a fixture selection, not operational license. 
Focal groups (new only):
- 493 positive paths / 502 negative cases including causal monthly pivots, unit/source/extra raw/venue; PASS.
- 756 invented grants, 64 available sections, 17 view blobs/121112B, largest page10902B, all projected values match invented fixtures; all 279 denied claims across 49 sections read only three metadata blobs, mixed expiry/shortened TTL/no-live/duplicate claims, V1 compatibility and isolated F5 invalid; PASS.
- Authenticated synthetic V2 compressed policy227469B, launcher17802B; four spot assets + coverage + F5: 42 logical calls142920B, 11 View blobs107533B, selection phase12 calls, 6 phases; four assets both derivative sidecars+coverage:44 calls120028B,13 View blobs84641B, selection phase14 calls; all64 selection fails HOST_CALL_BUDGET before final, 38 physical mock calls/13 View reads. No widening of caps. Mock wall times 1435/1337ms, not live network/host measurements. 
- Additional affected focal results: [{"fixtureGrants":756,"sections":64,"blobs":17,"bytes":121112,"largestPage":10902,"elapsedMs":2051},{"withheldClaims":279,"withheldSections":49,"withheldReadBlobs":3},{"name":"DEC277 full grants, selective four assets, expiry and isolation","pass":true},{"allStructuralGrants":1035,"availableSections":64,"viewBytes":237792,"viewBlobs":17,"elapsedMs":1618},{"name":"DEC277 structural cap, fragments and sorted denied rights","pass":true}].
 
Independent Python->JS parity gate: NOT executed here. Authenticated Python sources were read and checked at the frozen producer, but no Python-capable checkout/corpus was accessible to this session (public raw transfer failed). New `dec277_oracle.py` is a test-only corpus generator from the actual pinned clean producer checkout and its invented sources, with independent Python transport outputs; `runDEC277Oracle` compares sections, selected reads and separate limited metadata without evaluating fixture data. Run with existing Python and Node:
`python tools/trader-scheduled/dec277_oracle.py --producer /path/to/existing/pinned/producer --compare`
or emit JSON without --compare for a V8 host. Script has not been executed against the producer in this session. Do not treat structural equivalence or JS fixtures as independent numerical/semantic parity. No prior oracle/corpus tests rerun; no publication/repin/production or collection. Candidate awaits independent corpus and review.
### Integrated DEC-277 candidate

The offline parity harness uses the complete synthetic Git ref from the
producer transport constant. This corrects a duplicated ref prefix in the
test setup. The independently reviewed five-case parity report and synthetic
corpus are retained in the private audit repository. The workflow and runtime
entry points are unchanged.

## DEC277 derived signals — explicit profile 3 candidate
Base frozen Python 4372a93, no producer change. Profile 3 FULL/AUTO->FULL: 216 labels, 45 separate derived/<market>/<period> sections. Mandatory 542 baseline and 214 prior analytic paths; optional 271 exact new grants. All 279 withheld original paths rejected in V3; V1/V2 behavior preserved. No raw price, pivot indicator value, margin, threshold, numeric price-volume observations, text or arbitrary extras in derived records. Observable temporal/type/identity/state checks follow frozen Python, not proof of hidden geometry or origin. No authorization by schema, inherited grant, raw source or automatic repin. Virtual grants cannot be projected into ordinary market sections. Receipt versions 1/2 and F5 index1 remain independent. B1/B2/authority/clock/cursor/inventory/reconciliation and all caps unchanged; connector unchanged.
 
Structural comparison against frozen schema: 271/271 paths,22/22 descriptions, no differences; mandatory756 and excluded279 exact. V8 focal new only: 
- derived schema and observable causal states: 45 combinations,271 paths,946 positive and1686 negative assertions, all pass.
- grants/namespace/expiry/baseline: 1027 invented grants, policy313511B,109 sections,22 View blobs239817B, max page18993B,4301ms; 279 excluded individually rejected before reads, V2/V3 prior64 sections equal; mixed expiry, all expired, altered deadline, malformed nested data, grant paths, versions, NA_LIMITE, rights and cross-section isolation PASS.
- authenticated transport: synthetic A2 313511B, launcher21014B, View250165B/34 files incl receipt and F5; 4 assets derived+coverage/F5 42 calls208944B, 11 View blobs169745B,6 phases,2047ms; mixed 9 labels 43 calls224552B,12 View blobs185353B,2109ms; selected phase12/13 calls; final F5 mutation isolated; broad109 selection HOST_CALL_BUDGET,38 callbacks/13 View, no final diagnostic. All synthetic measurements, not actual launcher/host/network. 
Independent Python->JS gate NOT executed in this Chat: frozen checkout unavailable, direct raw DNS failed, no V3 corpus found in frozen sources. New dec277_derived_oracle.py produces independent synthetic vectors and full Python producer/transport corpus including V2 delta, V3 all/expiry/pressure/F5. Run with existing Python/Node and exact clean checkout:
`python tools/trader-scheduled/dec277_derived_oracle.py --producer /path/to/frozen/producer --compare`
Without --compare emit JSON to privately retained evidence, runDEC277DerivedOracle consumes data in V8. Harness not executed against producer here; no independent parity claim, may need focal fixes. No real data or private matrix/policy/pins included. No CI, main, repin, activation, collection or scheduling.


## Trader integral sem ZIP (candidate, DEC276/277)

Offline diagnostic only. No schedule, dispatch, financial writes, real portfolio
read, issue access, ZIP download, grant, or policy change. The existing accepted
consumer remains the default; the integral option is opt-in and requires dynamic
authority, FULL and analytical profile 3. Do not treat this as a deployed Trader.

- `integral.js`: closed requirement map, deterministic four-asset priority,
  explicit unavailable requirements, read-only routine triggered by exactly
  "coleta nova", context/coverage/report and memory drafts. 1,027 allowed paths,
  109 section labels, 13 essential sections (a descriptive minimum, not a
  strategy), 5 F5 selections and 200 requirement records, 50 action blockers.
  No exact price/level inference from excluded signals; news and prior plan are
  fixture-only, not GitHub evidence. No strategy sufficiency or action permission.
- `verifier.js`: optional whole-section admission based on authenticated
  inventory and cached pages, with core priority and F5 reserve; explicit
  NA_HOST_BUDGET before reading a section that does not fit. Existing hashes,
  rights, lineage and TTL checks unchanged. F5 independent.
- `connector.js`: authenticated bootstrap costs included in global budget;
  at most one extra selected phase, preserving the original closure, new cursor
  guard and final reconciliation; reserve an entire final phase. No imported
  continuation or increased cap. Per-phase counters and initial/final main head
  metadata are returned only for integral mode.
- `financial-diagnostic.js`: invented canonical bytes ONLY, independently
  supplied fixture pin, up to five immutable synthetic snapshots, Git tree/blob
  hashes, CP/guard/ledger linkage and exact appended proof suffix. It is NOT
  the official Python financial validator. Real scope returns NA without
  reading a portfolio. Even a passing fixture returns NA_MOTOR_ORACULO,
  financial_equivalence=false and execution_proof=false. Member-level ZIP
  equivalence, historical proofs, risk and reservations are not established.
- `integral-recovery.js`: in-memory CAS model, separate diagnostic identity,
  owner lock, prospective E, persisted-intent model and exact reconciliation;
  ambiguous outcomes block, no blind retry. No real persistence capability.
- `tests.js`: new focal groups only, no repeat of accepted 2,928 vectors/7
  cases. No public real policies, private release pins or financial inputs.

Run with an already available Node/V8, from the candidate checkout, without
dependencies/network. Concatenate trusted candidate sources in the following
order in an isolated runtime; no runtime evaluation of producer payloads.
For a local Node reproduction:

```sh
node - <<'NODE'
const fs = require('node:fs');
const vm = require('node:vm');
const root = 'tools/trader-scheduled/';
const names = ['verifier.js','connector.js','integral.js','financial-diagnostic.js','integral-recovery.js','tests.js'];
const script = names.map(n => fs.readFileSync(root+n,'utf8')).join('\n');
const context = vm.createContext({console});
vm.runInContext(script + '\nrunTests(createVerifier,createConnectorConsumer,false,[' +
  JSON.stringify('Integral A/B closed requirement map and whole-section admission')+','+
  JSON.stringify('Integral C independent fixture bytes and proof boundary')+','+
  JSON.stringify('Integral D synthetic CAS and ambiguity recovery')+','+
  JSON.stringify('Integral E end-to-end selected batches and measured bootstrap')+','+
  JSON.stringify('Integral E fail-closed eligibility and reconciliation')+
  ']).then(r=>{console.log(JSON.stringify(r,null,2));if(r.some(x=>x.pass===false))throw Error("FOCAL_FAILED")})',context)
  .catch(e=>{console.error(e);process.exitCode=1});
NODE
```

Observed in isolated V8 (invented callbacks): 5/5 focal groups PASS, end-to-end
52 calls / 246761 UTF-8 bytes (bootstrap 2 / 1065 B), 18 unique View reads,
13/13 essential sections, 82/109 available, 27 NA_HOST_BUDGET, 29/47 context
requirements available, F5 DISPONIVEL, 2871 ms observed wall time. Phase calls
2/9/6/3/6/14/6/6 including bootstrap. Physical requests and preloaded source
bootstrap unobserved; no claim about ChatGPT Tasks capability. Financial fixture
2 snapshots / 8 blobs / one proof / 8191 B, 16 negative cases; even coherently
rehashing incorrect reserves does not upgrade financial NA. PULSE mock blocked
at log identity before View reads (not proof of a fully valid PULSE fixture).
No Python financial parity executed in this runtime. A separate private contract
and focal harness are required for authentic motor evidence, independently pinned
member equivalence, and prospective shadow verification. No automatic promotion.


### Integral C/E — independent focal Python receipt comparison
New optional group `Integral C frozen Python V3 proof corpus comparison` accepts
exact independently generated Python JSON bytes and their SHA256 via fifth
`runTests` argument `{raw,sha256}`. It does not run without a corpus.
Observed Python 3.13.5 execution of six hash-verified frozen function blocks
with reconstructed imports/constants namespace: 12 receipt cases and pure
reservation/risk checks. 10/10 overlapping proof transport classifications
matched in isolated V8, using actual Python canonical decision bytes and proof.
Two non-comparable cases (unknown commit and invalid financial geometry) remain
blocked for financial action. Python risk is not a JS numerical parity claim.
Full motor, CP/guard, historical and ZIP equivalence remain NA. No previous
suite repeated, no production code changed, no private corpus bundled here.
Offline invocation with private corpus bytes and independently pinned digest:
`runTests(createVerifier,createConnectorConsumer,false,["Integral C frozen Python V3 proof corpus comparison"],{raw:corpusText,sha256:corpusSha256})`.
No auto-promotion.


## Independent authentic V3 oracle — synthetic reference-only candidate

The full Python motor is NOT ported or rerun. The approved original, complete
and proof-transition outputs are read unchanged by immutable ref with
independent external file SHA256/OID/byte pins. `financial-oracle.js` checks
the pinned source/evidence manifests (24 source records, 22 evidence entries),
the 30 recorded outcomes, 14 internal fingerprints, CP/guard/account/ledger
bindings, historical projection/accepted prefix, eight post-transitions and
idempotence, and three proof witnesses. Pretty Python JSON uses a separate
bounded duplicate-rejecting parser. For canonical comparisons of typed
financial JSON, the original number lexemes are preserved by the existing
Python-compatible verifier. All measured byte digests use raw bytes; no
reserialized checkpoint, ledger, report or evidence file is measured.
Financial semantics/risk/execution are external reference outcomes, never
recalculated in JS.

The externally supplied synthetic oracle pin contains version/scope/authority,
immutable corpus ref/tree, frozen motor engine/tree, Data base and reference
base, exact five file measurements and independent envelope ref/measurement.
The closed envelope binds the synthetic authenticated target (run/attempt/cut,
mode/request, portfolio head, engine/dispatcher/View/tree, policy/manifest/code
pins, artifact and initial/final head), synthetic clock/validity, explicit
field grants (no persist/reuse/operations), distinct authentic reference
measurements, proof-transition and transition input/pre/post pointers and
gate sources. Neither envelope nor publisher supplies its own trusted pin.
The reference has no authority to attest a different snapshot. Its ZIP
witness is a CHECKPOINT_FIXTURE_NOT_PRODUCTION named carteira.json, not the
production report; ZIP bytes were not supplied to JS. The corpus proof
ancestry and clock are synthetic, not live GitHub witnesses. Even an intact
envelope yields NA_SNAPSHOT_ORACLE_BINDING, financial_equivalence=false,
execution_proof=false, zip_production_equivalence=false, auth=false.

Opt-in `integral.run({...,fixture:true,oraclePin,oracleBudget})` fetches only
the fixed private synthetic envelope and the five frozen oracle files,
before the existing authenticated consumer, so all callbacks/bytes enter
bootstrap and global accounting. No old financialFixture can be supplied
with oraclePin. oracleBudget optionally lowers the six-call/four-MiB
admission ceiling; insufficient budget yields NA_HOST_BUDGET without
financial reads. Missing/invalid witness isolates finance. Real scope with
oracle options returns NA_DIREITOS_E_EVIDENCIA_FINANCEIRA before any read.
No real portfolio, issue, ZIP, publisher, grant or authority change.

Synthetic oracle-only FINAL reserve is initial authenticated repository
artifact pages + five callbacks (two cursor guards, run artifact listing,
latest and branch reconciliation), at most 14. A final listing exceeding
the reserved page count fails closed NA_FINAL_PAGINATION_CHANGED before
extra pages; normal full pagination/stability still required on success.
8 MiB byte reserve, global 60/16 MiB and phase 14/8 MiB, 600s/TTL, selected
whole sections, closure and F5 isolation unchanged. Non-oracle reserve
remains 14 calls. An interrupted oracle bootstrap is not replayed or resumed
from text; the fresh read-only session reauthenticates pins and cursor.
No cursor writes, no persistence or financial effects.

New focal groups, optional sixth runTests argument `{pin,raws,envelope}`:
- Oracle A accepted complete Python corpus: PASS, 10 raw/parser negatives.
- Oracle A2 authentic original proof transport differential: PASS 9/9,
  including the original positive plus seven exact negative mutations from
  the authentic harness and FUTURE_PROOF. Code names may differ by layer;
  later raw checkpoint absent for cursor rollback, motor semantics not compared.
- Oracle B externally pinned reference envelope and mutations: PASS, 29
  unchanged-pin rejections and 29 independently repinned malformed fixture
  rejections, six further context/type checks.
- Oracle C integrated fixture budget and reconciliation: PASS. Initial
  conservative selection 51 calls/383482 B/13 available. Final bounded
  reconciliation 60 calls/484779 B, 8 bootstrap calls/213580 B incl six
  oracle reads/212515 B; 20 unique View reads; 13/13 core, 35/47 context,
  101/109 sections, 8 budget NA, F5 available, wall 4855ms. Final phase
  6 calls, all phase/global caps met. Budget, hash, main/View/cursor race,
  pagination growth, interrupted bootstrap/fresh session and real scope tested.
  Zero real financial reads/effects. Source text 360112 B (seven files,
  including tests) preloaded by the test host, not charged as routine callbacks;
  physical requests and scheduled-host bootstrap NA. No call headroom.
  No prior Python/5+1/2928+7 suite rerun.

Offline reproduction: load trusted verifier.js, connector.js, integral.js,
financial-diagnostic.js, integral-recovery.js, financial-oracle.js, tests.js
into an isolated V8/Node VM. Supply the private fixture pin independently
from the received envelope, exact raw envelope and five oracle files
(keyed by basename, no JSON reserialization), then call
`runTests(createVerifier,createConnectorConsumer,false,[...newGroupNames],null,{pin,raws,envelope})`.
Private mock-pin envelope ref is invented for the callback fixture; it is not
a real Git commit or production authority. The private integration branch
documents how to supply the actual immutable fixture ref independently.
No automatically trusted external result, no operation or schedule.
