# DEC-276 — consumidor seletivo candidato (diagnóstico)

Base AI: dd14ac23e64a3b563b225e0d82e4a1b08381bb51. Somente código público/fixtures inventadas. Não é release nem autorização operacional.

## Arquivos e execução

- `verifier.js`: `createVerifier()`, verificador ECMAScript puro, assíncrono, SHA-1 Git blob/SHA-256, UTF-8, JSON canônico estrito, catálogo, grants, validade, reconstrução seletiva e extensão F5.
- `connector.js`: `createConnectorConsumer(createVerifier).consume(options)`, adaptador somente leitura para respostas nativas GitHub. Sem Node, browser, WebCrypto, TextEncoder, rede direta ou Python no consumo. O host fornece duas funções autenticadas.
- `tests.js`: `await runTests(createVerifier, createConnectorConsumer)`; executar as três declarações revisadas no runner JS isolado, e chamar a função. Nunca executar código recebido de dados/payload; só este código pinado, revisado. A disponibilidade do runner e funções no agendamento não foi comprovada nesta tarefa. Se indisponíveis, NA; não usar outro ambiente para fingir prova.

## Fronteira de confiança (obrigatória)

`options`: {fetch, fetchFile, release, evidence, now, seenRuns, labels, f5Labels}. Use funções nativas GitHub `fetch({url})` e `fetch_file({repository_full_name,path,ref,encoding})`; preserve `result.content` integral e `result.sha`. Não transcrever/normalizar bytes. `now` deve vir de relógio UTC confiável; `seenRuns` é cursor independente autenticado/persistido pelo Coordenador (IDs já consumidos; não o inventar/vazio por padrão). Código não grava cursor.

`release`: {engine, engineTree, dispatcher, workflowHash, launcherHash, basePolicyHash, f5PolicyHash, f5GitPolicyHash} obtidos do release aceito independentemente, não do recibo. `evidence`: {identity, manifest:{sha256,bytes}, policyRaw, provenance:"INDEPENDENT_PIN", f5?}. identity tem campos exatos SourceAuthority do leitor Python. Exigir run_id, modo solicitado/efetivo, corte, validade, manifesto e vínculo financeiro provenientes de evidência independente autorizada. `evidence.f5`: {authority:RunAuthority, policyRaw, gitPolicyRaw, gitPolicyHash, legacy:{manifesto_incremental.json:{sha256,bytes}, radar.json ou pulso_privado.json:{sha256,bytes}}}. Autoridade/políticas devem ser estabelecidas por dispatcher e evidência externa, não pelo índice/recibo do produtor. O literal provenance não comprova origem; quem chama deve verificá-la. Se manifest/corte/commit financeiro/principal não puderem ser estabelecidos independentemente sem ZIP, o objetivo real fica bloqueado (base ou extensão conforme dependência). Não preencher por observação visual. A interface não é prova CR-PROOF-V1/V3.

O adaptador consulta ref da branch trader-view por lista de branches (falha fechada se lista pode estar incompleta), commit→tree recursiva, repo privado, workflow por nome e lista geral Actions filtrada branch/main + workflow_dispatch (seleciona primeiro workflow id, não fallback ao run anterior; rota workflow-specific foi rejeitada neste chat), detalhe do run, commit motor/tree, bytes workflow/launcher pinados e seus hashes/literais, lista completa e detalhes de artefatos. Ao final reconcilia latest/ref. Leitura de conteúdo exclusivamente no commit imutável. F5 metadata/falhas opcionais isoladas. Sem escrever nada. Não baixa ZIP; digest API não prova bytes do ZIP. Sem consulta financeira, dados reais, ordens ou prova. Para rodada futura, se algum recurso/âncora não estiver disponível, não analisar dados como atuais.

## Escopo

Política inicial A2 apenas FULL/AUTO→FULL (542 folhas possíveis), contagens técnicas e indicadores/tendência explícitos; PULSE base, SQLite, contexto, carteira, quaisquer outros grants/folhas são recusados ou NA. Catálogo PULSE e metadados de validade reconhecidos; F5 normalizado 4h/1d (PULSE apenas 4h). F5 A1/A3, L1 e Q1/NA; L6 textual não autorizado. Não é paridade completa do relatório. Base sem equivalência financeira, V3 e CR-PROOF-V1 pendentes, nenhuma autorização_operacional. Número inteiro seguro; float Python/JS compatível nas formas verificadas, rejeitar representação divergente, não presumir equivalência universal de binary64. Inventário ≤512 arquivos/4 MiB, index ≤2 MiB, páginas ≤128 KiB, limites específicos F5. Uma resposta incompleta/truncada não equivale a conteúdo lido. Sem nova dependência ou serviço.

## Testes e evidência

Execução real em ECMAScript V8 isolado, respostas sintéticas, inclusive adapter nativo simulado; nenhuma nova sonda agendada ou dado real. Testes preservados nos commits anteriores; delta corrige callback assíncrono, isolamento de metadado F5, âncora de manifesto e fronteira de conector. Sem afirmar execução do Python reader integral: DNS do sandbox não resolveu github.com; a árvore pinada só pôde ser lida via conector. Resta equivalência integral offline com referência pinada e prova de disponibilidade do JS/âncoras no ambiente agendado, sob decisão do Coordenador. Resultados/bytes abaixo são da fixture simplificada, não economia de tokens.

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
  }
]
