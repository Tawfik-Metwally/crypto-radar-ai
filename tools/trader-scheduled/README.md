# DEC-276 scheduled consumer candidate — diagnostic only

Pure ECMAScript, no Node/browser/WebCrypto/TextEncoder/network/filesystem/Python dependencies. Factory createVerifier() is in verifier.js; tests.js exports the standalone runTests(createVerifier) function by declaration. In an approved JS runner paste both declarations and call runTests(createVerifier); no eval/downloaded code execution required. The production caller must establish the independent anchors first; the function does not establish trust merely because an input is named anchor.

## Runtime boundary
Use authenticated native GitHub calls restricted to the private Data repository. Get repo identity/private flag, branch trader-view ref, selected immutable commit and its tree, complete recursive tree listing (reject truncated or missing), official workflow and first-attempt completed/success manual main run, independent latest eligible run, complete artifact list and per-id detail. Map repository response to meta.repo {full_name,id,private}, ref to meta.ref {ref,object:{sha,type}}, commit to meta.commit (REST commit shape), recursive tree to meta.tree (REST tree shape). Never use a branch-relative blob read. Independently validate selected dispatcher/motor/tree and trusted workflow/launcher digests, manifest/legacy measurements and purpose-specific policy bytes/digests against reviewed release authority outside producer; supply anchor.identity and anchor.engineTree/workflowHash/launcherHash/policyRaw/latestRunId, provenance INDEPENDENT_PIN only after those checks. For F5 supply anchor.f5 {authority,policyRaw,gitPolicyRaw,gitPolicyHash,legacy}. Do not infer these anchors from receipt, current branch, or unverified JSON. No anchor => no consumption. Read each requested file with native fetch_file pinned to commit, raw UTF-8 and Git SHA; adapt as readBlob(commit,path) => {commit,path,oid,raw}. Core expects synchronous callback: an async connector host must bridge by bounded prefetch of authorized pages or iterative read requests, never invent raw bytes. UTF-8 response must roundtrip to authenticated Git blob SHA; index and selected payload SHA256/size checked. No writing APIs in core. Supply trusted UTC now and independently persisted seenRuns; no replay cursor mutation here. Verify current state before reporting; no financial authority, no ZIP hash/CRC claim, no V3 or CR-PROOF-V1 equivalence.

## Scope and limits
Base allows DEC271 A2 exact leaves on FULL only; broader base sections, PULSE and SQLite are NA (not complete reader parity). F5 supports normalized 4h/1d technical series, Q1 and NA; no L6 textual authorization. V2 extension failure isolated. Strict JSON parser rejects duplicate keys and unsafe integers; binary float shortest representation uses JS/Python-compatible formatting for common forms, rejecting mismatches rather than silently normalizing. Full Python repr equivalence is not proven. Runtime input must be UTF-8 lossless. Producer overview is guidance, not a provenance anchor. All data used by tests invented. Test execution in isolated JS code mode, no scheduled probe. Test fixture is deliberately simplified and not proof of reference-reader equivalence. No new grants, activation, real data or finance.

## Evidence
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
    "measure": 27227,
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
  }
]
