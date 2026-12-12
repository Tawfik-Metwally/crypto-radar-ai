// Independent, pinned synthetic financial-oracle evidence. Not a motor.
// The historical corpus and the current diagnostic snapshot are distinct.
function createFinancialOracleEvidence(v){
  "use strict";
  const M=1024*1024,REPO=v.constants.REPO,ROOT="experiments/trader_integral_nozip/",
    names=["source-manifest.json","evidence.sha256","original-output.json","complete-output.json","proof-output.json"],
    fields=["account","checkpoint","guard","ledger","proofs","risk","transitions","zip_member"],
    transitions=["admission","expiry","cancellation","limit_execution","sale","stop","market_entry","idempotence"];
  const own=(o,k)=>Object.prototype.hasOwnProperty.call(o,k),obj=o=>o&&typeof o==="object"&&!Array.isArray(o),
    exact=(o,k)=>obj(o)&&Object.keys(o).length===k.length&&k.every(x=>own(o,x)),int=Number.isSafeInteger,
    hex=(x,n)=>typeof x==="string"&&x.length===n&&/^[0-9a-f]+$/.test(x),need=(p,c)=>{if(!p)throw Error(c)},
    eq=(a,b)=>v.canon(a)===v.canon(b),sha=s=>v.digest(s),
    measure=s=>({bytes:v.utf8(s).length,sha256:sha(s),git_oid:v.oid(s)});
  const na=(reason,extra={})=>({state:"NA",reason,authorization_operational:false,financial_equivalence:false,execution_proof:false,zip_production_equivalence:false,...extra});
  // Pretty-printed Python output is NOT the canonical View wire format.
  // Parse bounded grammar, reject duplicate decoded keys (including escapes),
  // preserve raw strings; NEVER hash a reserialization of a measured file.
  function strict(raw,cap=512*1024,typed=false){
    need(typeof raw==="string"&&raw.length>0&&raw.length<=cap&&v.utf8(raw).length<=cap,"ORACLE_JSON_SIZE");
    let i=0,nodes=0;const ws=()=>{while(i<raw.length&&/[ \t\r\n]/.test(raw[i]))i++};
    function str(){need(raw[i]==='"',"ORACLE_JSON_STRING");let s=i++;while(i<raw.length){let c=raw[i++];if(c==="\\"){need(i<raw.length,"ORACLE_JSON_STRING");i++;continue}if(c==='"'){let x=JSON.parse(raw.slice(s,i));v.utf8(x);return x}}throw Error("ORACLE_JSON_STRING")}
    function val(d){ws();need(d<=80&&++nodes<=100000,"ORACLE_JSON_DEPTH");let c=raw[i];if(c==='"')return str();
      if(c==="{"||c==="["){i++;ws();let o=c==="{"?Object.create(null):[],end=c==="{"?"}":"]";if(raw[i]===end){i++;return o}
        while(true){if(c==="{"){ws();let k=str();need(!own(o,k),"ORACLE_JSON_DUPLICATE");ws();need(raw[i++]===":","ORACLE_JSON");o[k]=val(d+1)}else o.push(val(d+1));ws();let sep=raw[i++];if(sep===end)return o;need(sep===",","ORACLE_JSON")}}
      for(let [w,x] of [["true",true],["false",false],["null",null]])if(raw.startsWith(w,i)){i+=w.length;return x}
      let m=/^-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?/.exec(raw.slice(i,i+350));need(m,"ORACLE_JSON_NUMBER");i+=m[0].length;let x=Number(m[0]);need(Number.isFinite(x)&&(/[.eE]/.test(m[0])||int(x)),"ORACLE_JSON_NUMBER");if(typed&&/[.eE]/.test(m[0]))return v.parse('{"value":'+m[0]+"}",512).value;return x
    }
    let x=val(0);ws();need(i===raw.length,"ORACLE_JSON_TRAILING");return x
  }
  function inner(raw,array=false){need(typeof raw==="string"&&raw.endsWith("\n")&&v.utf8(raw).length<=M,"ORACLE_WITNESS_BYTES");let p=strict(raw,M,true);need(array?Array.isArray(p):obj(p),"ORACLE_WITNESS_TYPE");return p}
  function measured(raw,m){need(exact(m,["bytes","sha256","git_oid"])&&int(m.bytes)&&m.bytes>0&&m.bytes<=M&&hex(m.sha256,64)&&hex(m.git_oid,40)&&eq(measure(raw),m),"ORACLE_MEASUREMENT");return raw}
  function matchRaw(raw,m){return measured(raw,{bytes:m.bytes,sha256:m.sha256,git_oid:m.git_oid})}
  function utc(s){need(typeof s==="string"&&/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$/.test(s),"ORACLE_CLOCK");let n=Date.parse(s)/1000;need(int(n)&&n>=0&&new Date(n*1000).toISOString().replace(".000Z","Z")===s,"ORACLE_CLOCK");return n}
  function prefix(a,b){need(Array.isArray(a)&&Array.isArray(b)&&a.length<=b.length&&eq(a,b.slice(0,a.length)),"ORACLE_PREFIX")}
  function guard(raw,cp,ledger,account=null){let g=inner(raw),c=inner(cp),l=inner(ledger,true);need(g.version===2&&c.versao===3&&g.checkpoint_sha256===sha(cp)&&int(g.decision_count)&&g.decision_count>=0&&g.decision_count<=l.length&&g.decision_prefix_sha256===sha(v.canon(l.slice(0,g.decision_count))),"ORACLE_GUARD");
    if(account!==null)need(g.anchor.account_sha256===sha(account),"ORACLE_ACCOUNT");
    let m=g.migration;need(int(m.decision_count)&&m.decision_count>=0&&m.decision_count<=g.decision_count&&m.decision_prefix_sha256===sha(v.canon(l.slice(0,m.decision_count)))&&int(m.accepted_count)&&m.accepted_count>=0&&m.accepted_count<=g.accepted.length&&m.accepted_prefix_sha256===sha(v.canon(g.accepted.slice(0,m.accepted_count))),"ORACLE_MIGRATION");
    need(int(g.anchor.decision_count)&&g.anchor.decision_count>=0&&g.anchor.decision_count<=m.decision_count&&g.anchor.decision_prefix_sha256===sha(v.canon(l.slice(0,g.anchor.decision_count))),"ORACLE_ANCHOR");
    return {g,c,l}
  }
  function proof(row,ledger,policy,accepted=null,observed=null){
    let l=inner(ledger,true);need(exact(row,["id","issue_url","user","created_at","updated_at","body"])&&int(row.id)&&row.id>0&&row.issue_url===policy.issue_url&&exact(row.user,["id"])&&policy.allowed_user_ids.includes(row.user.id)&&row.created_at===row.updated_at,"ORACLE_PROOF_AUTHOR");
    let created=utc(row.created_at);if(observed!==null)need(created<=utc(observed),"ORACLE_PROOF_CLOCK");
    need(typeof row.body==="string"&&row.body.startsWith("CR-PROOF-V1\n")&&row.body.split("\n").length===2,"ORACLE_PROOF_BODY");let p=v.parse(row.body.slice(12),M);
    need(exact(p,["repo","path","commit","sha256","start","items"])&&p.repo===policy.repo&&p.path==="carteira/decisoes-adicionais.json"&&hex(p.commit,40)&&p.sha256===sha(ledger)&&int(p.start)&&p.start>=0&&p.start<l.length&&Array.isArray(p.items)&&p.items.length===l.length-p.start,"ORACLE_PROOF_SUFFIX");
    for(let [i,x] of p.items.entries()){let d=l[p.start+i],e=d.lado==="COMPRA_SPOT"?d.entrada_utc:d.decidido_utc;need(exact(x,["id","execution_utc"])&&x.id===d.id&&x.execution_utc===e&&utc(e)%60===0&&created<utc(e),"ORACLE_PROOF_ITEM")}
    if(accepted){let stable={id:row.id,issue_url:row.issue_url,user_id:row.user.id,created_at:row.created_at,updated_at:row.updated_at,body:row.body};need(eq(accepted,{start:p.start,count:p.items.length,comment_id:row.id,comment_sha256:sha(v.canon(stable)),commit:p.commit,document_sha256:p.sha256,created_at:row.created_at,user_id:row.user.id}),"ORACLE_PROOF_ACCEPTED")}
    return {commit:p.commit,start:p.start,count:p.items.length}
  }
  // Shared transport-only differential for the accepted original proof
  // fixture. The caller's list/ancestry/clock are invented inputs, not
  // authenticated server observations. No financial semantics are evaluated.
  function receiptTransport({rows,ledger,policy,listingComplete,observed,ancestry}){
    need(listingComplete===true&&Array.isArray(rows)&&rows.length>0&&rows.length<=300,"ORACLE_PROOF_LIST");
    need(ancestry===true,"ORACLE_PROOF_ANCESTRY");
    let ids=new Set(),covered=new Set();
    for(let row of rows){
      need(!ids.has(row.id),"ORACLE_PROOF_DUPLICATE");ids.add(row.id);
      let p=proof(row,ledger,policy,null,observed);
      for(let n=p.start;n<p.start+p.count;n++){need(!covered.has(n),"ORACLE_PROOF_OVERLAP");covered.add(n)}
    }
    return {state:"PASS_TRANSPORT_FIXTURE",count:covered.size,authorization_operational:false,financial_equivalence:false,execution_proof:false}
  }
  function validatePin(p){
    need(exact(p,["version","scope","authority","corpus_ref","corpus_tree","engine","engine_tree","data_base","reference_base","files","envelope"])&&p.version===1&&p.scope==="SINTETICO_TESTE"&&typeof p.authority==="string"&&p.authority.startsWith("fixture:")&&p.authority.length<=96&&["corpus_ref","corpus_tree","engine","engine_tree","data_base","reference_base"].every(k=>hex(p[k],40))&&exact(p.files,names)&&exact(p.envelope,["ref","measurement"])&&hex(p.envelope.ref,40),"ORACLE_PIN");
    for(let m of [...Object.values(p.files),p.envelope.measurement])need(exact(m,["bytes","sha256","git_oid"])&&int(m.bytes)&&m.bytes>0&&m.bytes<=512*1024&&hex(m.sha256,64)&&hex(m.git_oid,40),"ORACLE_PIN_MEASUREMENT");return p
  }
  async function load(pin,fetchFile){
    validatePin(pin);let raws=Object.create(null),read=async(ref,path,m)=>{
      let b=(await fetchFile({repository_full_name:REPO,ref,path,encoding:"utf-8"}))?.result;
      need(b&&b.encoding==="utf-8"&&!b.git_lfs_pointer&&b.sha===m.git_oid,"ORACLE_BLOB");return measured(b.content,m)
    };
    // No arbitrary path, branch, private portfolio, issue, artifact or ZIP access.
    const envelope=await read(pin.envelope.ref,ROOT+"integration/envelope.json",pin.envelope.measurement);
    for(let n of names)raws[n]=await read(pin.corpus_ref,ROOT+"oracle_complete/"+n,pin.files[n]);
    return {envelope,raws}
  }
  function inspect(raws,pin){
    validatePin(pin);need(exact(raws,names),"ORACLE_CORPUS_FILES");
    for(let n of names)measured(raws[n],pin.files[n]);
    const manifest=strict(raws[names[0]]),lines=raws[names[1]].trimEnd().split(/\r?\n/),evidence=new Map();
    for(let line of lines){let m=/^([a-f0-9]{64})  ([A-Za-z0-9._-]+)$/.exec(line);need(m&&!evidence.has(m[2]),"ORACLE_MANIFEST");evidence.set(m[2],m[1])}
    need(evidence.size===22&&names.filter(n=>n!=="evidence.sha256").every(n=>evidence.get(n)===pin.files[n].sha256),"ORACLE_MANIFEST");
    need(Array.isArray(manifest)&&manifest.length===24&&new Set(manifest.map(x=>x.local)).size===24&&manifest.every(x=>exact(x,["commit","path","local","blob","sha256","bytes"])&&[pin.engine,pin.data_base,pin.reference_base].includes(x.commit)&&hex(x.blob,40)&&hex(x.sha256,64)&&int(x.bytes)&&x.bytes>0),"ORACLE_SOURCE_MANIFEST");
    need(manifest.filter(x=>x.commit===pin.engine).length===16&&manifest.filter(x=>x.commit===pin.data_base).length===2&&manifest.filter(x=>x.commit===pin.reference_base).length===6,"ORACLE_SOURCE_MANIFEST");
    let o=strict(raws[names[2]]),c=strict(raws[names[3]]),q=strict(raws[names[4]]);
    need([o,c,q].every(x=>x.scope==="SINTETICO_TESTE"&&x.authorization_operational===false)&&o.ai===pin.engine&&o.data===pin.data_base&&o.real_data===false&&o.js_financial_equivalence===false&&o.zip_equivalence===false&&c.js_financial_equivalence===false&&c.real_zip_equivalence===false,"ORACLE_CORPUS_SCOPE");
    const expectedO={migration_restore:"PASS",proof_valid:"PASS",pending_limit_risk_reservation:"PASS",cp_exact_bytes:"REJECTED",guard_pin:"REJECTED",rehash_incorrect_reservation:"REJECTED",mutated_pending_order:"REJECTED",incomplete_listing:"INCOMPLETE_LIST",late_proof:"LATE_PROOF",edited_proof:"EDITED",wrong_author:"AUTHOR_MISMATCH",wrong_hash:"HASH_MISMATCH",not_ancestor:"NOT_ANCESTOR",overlap:"AMBIGUOUS_PROOF"};
    need(eq(o.results,expectedO)&&eq(o.rejection_reasons,{cp_exact_bytes:"CHECKPOINT_HASH",guard_pin:"MIGRATION_INVALID",mutated_pending_order:"CHECKPOINT_INVALID",rehash_incorrect_reservation:"CHECKPOINT_INVALID"}),"ORACLE_RESULTS");
    const expectedC=[...transitions,"history_migration_restore","coherent_rehash_wrong_reserve","cursor_regression","publication_race","synthetic_zip_member"];
    need(exact(c.results,expectedC)&&expectedC.every(n=>c.results[n].status==="PASS")&&c.results.coherent_rehash_wrong_reserve.rejected==="CHECKPOINT_INVALID"&&c.results.cursor_regression.rejected==="DECISION_PREFIX"&&c.results.publication_race.rejected==="SNAPSHOT_CHANGED"&&eq(q.results,{proof_transition:"PASS",future_clock:"FUTURE_PROOF",cursor_rollback:"CURSOR_REGRESSION"}),"ORACLE_RESULTS");
    // Authentic witness bytes; 6 historical + 8 post-transition fingerprints.
    const w=c.witnesses;for(let n of ["account","ledger","v2","v1_guard","v3","v3_guard"])matchRaw(w[n].text,w[n]);
    let hist=guard(w.v3_guard.text,w.v3.text,w.ledger.text,w.account.text),g1=inner(w.v1_guard.text),old=inner(w.v2.text);
    need(g1.version===1&&old.versao===2&&eq(g1.anchor,hist.g.anchor)&&eq(g1.accepted,hist.g.accepted)&&g1.checkpoint_sha256===sha(w.v2.text)&&hist.g.migration.checkpoint_v2_sha256===sha(w.v2.text)&&hist.g.migration.guard_v1_sha256===sha(w.v1_guard.text)&&hist.g.migration.decisions_sha256===sha(w.ledger.text)&&sha(v.canon(hist.g.anchor))===c.results.history_migration_restore.pins&&sha(v.canon(hist.g.migration))===c.results.history_migration_restore.migration,"ORACLE_HISTORY");
    let projection=Object.fromEntries(Object.entries(hist.c).filter(([k])=>!["ordens_limite","eventos_ordens","caixa_reservado_usd","caixa_disponivel_usd"].includes(k)));projection.versao=2;
    need(eq(old,projection)&&hist.l.length===c.results.history_migration_restore.preserved_decisions&&hist.g.accepted.length===c.results.history_migration_restore.accepted_lots,"ORACLE_HISTORY");
    // The author policy is a fixture identity witnessed by the accepted corpus,
    // not a live authorization or an authenticated GitHub comment.
    const hp={repo:"synthetic-owner/paper-model",issue_url:"https://api.github.com/repos/synthetic-owner/paper-model/issues/6",allowed_user_ids:[7]};
    const op={repo:REPO,issue_url:"https://api.github.com/repos/"+REPO+"/issues/1",allowed_user_ids:[123]};
    let historyProof=proof(w.historical_proof,w.ledger.text,hp,hist.g.accepted[0]);
    const om=o.witnesses.migration,og=guard(om.guard_v3,om.checkpoint_v3,om.ledger,om.account);
    need(sha(v.canon(og.g.anchor))===om.anchor&&sha(v.canon(og.g.migration))===om.migration&&og.g.migration.checkpoint_v2_sha256===sha(om.checkpoint_v2)&&og.g.migration.guard_v1_sha256===sha(om.guard_v1),"ORACLE_ORIGINAL_MIGRATION");
    let pr=proof(o.witnesses.proof.comment,o.witnesses.proof.decisions,op,null,o.witnesses.proof.observed_at);
    need(o.witnesses.proof.ancestry_fixture===true&&o.witnesses.proof.result.state==="VALIDA"&&o.witnesses.proof.result.commit===pr.commit,"ORACLE_ORIGINAL_PROOF");
    let transitionMeasurements=Object.create(null);
    for(let n of transitions){let t=w[n],before=inner(t.before),after=inner(t.after),l=inner(t.ledger,true),p=inner(t.previous_ledger,true);prefix(p,l);matchRaw(t.after,t.checkpoint);
      need(before.versao===3&&after.versao===3&&utc(after.referencia_utc)===t.end&&utc(before.referencia_utc)<=t.end,"ORACLE_TRANSITION");
      prefix(before.decisoes_processadas,after.decisoes_processadas);prefix(before.eventos_ordens,after.eventos_ordens);
      // Compare recorded order states, not financial arithmetic.
      need(eq(Object.fromEntries(Object.entries(after.ordens_limite).map(([k,x])=>[k,x.estado])),c.results[n].orders),"ORACLE_TRANSITION_ORDER");
      transitionMeasurements[n]={before:measure(t.before),after:measure(t.after),ledger:measure(t.ledger),previous_ledger:measure(t.previous_ledger),source:"complete-output.json",witness:n}
    }
    need(w.idempotence.before===w.idempotence.after&&w.idempotence.ledger===w.idempotence.previous_ledger&&w.idempotence.before===w.limit_execution.after&&w.sale.before===w.limit_execution.after&&w.expiry.before===w.admission.after&&w.cancellation.before===w.admission.after,"ORACLE_TRANSITION_LINK");
    const pg=guard(q.guard_v3,q.checkpoint,q.ledger);need(sha(q.checkpoint)===q.checkpoint_sha256&&pg.g.accepted.length===1&&utc(q.final_cursor)>utc(pg.c.referencia_utc),"ORACLE_PROOF_TRANSITION");
    let pp=proof(q.proof,q.ledger,hp,pg.g.accepted[0]);need(pp.start===pg.g.migration.decision_count,"ORACLE_PROOF_TRANSITION");
    const zip=c.results.synthetic_zip_member;need(zip.production_equivalence===false&&zip.identity.scope==="SINTETICO_TESTE"&&eq(zip.member,measure(w.v3.text))&&hex(zip.artifact.sha256,64)&&hex(zip.artifact.git_oid,40)&&int(zip.artifact.bytes)&&zip.artifact.bytes>0,"ORACLE_ZIP_REFERENCE");
    // ZIP bytes, a real artifact ID, actual portfolio tree, server headers
    // and a single common input snapshot are absent from this corpus.
    return {reference:{case:"history_migration_restore",identity:zip.identity,artifact:zip.artifact,member:{path:"carteira.json",kind:"CHECKPOINT_FIXTURE_NOT_PRODUCTION",measurement:zip.member},account:measure(w.account.text),ledger:measure(w.ledger.text),guard:measure(w.v3_guard.text),checkpoint:measure(w.v3.text),anchor_sha256:sha(v.canon(hist.g.anchor)),migration_sha256:sha(v.canon(hist.g.migration)),policy_sha256:hist.g.anchor.policy_sha256,limit_policy_sha256:hist.g.migration.limit_policy_sha256,checkpoint_cursor:hist.c.referencia_utc,proof:historyProof},
      proof_transition:{checkpoint:measure(q.checkpoint),guard:measure(q.guard_v3),ledger:measure(q.ledger),proof:pp,cursor:pg.c.referencia_utc,final_cursor:q.final_cursor},
      transitions:transitionMeasurements,summary:{files:5,source_records:24,fingerprints:14,results:30,proofs:3,transitions:8,history_decisions:hist.l.length,engine:pin.engine,engine_tree:pin.engine_tree,semantic_reference:"PASS_ACCEPTED_CORPUS",risk_reference:"PASS_ACCEPTED_CORPUS",execution_reference:"PASS_ACCEPTED_CORPUS",zip_reference:"PASS_REPORTED_SYNTHETIC_CP_MEMBER",snapshot_applicability:"NA_SNAPSHOT_ORACLE_BINDING"}}
  }
  function checkEnvelope(raw,pin,target,now,validUntil,seenRuns,corpus){
    measured(raw,pin.envelope.measurement);let e=strict(raw,128*1024,true);
    need(exact(e,["version","scope","authorization_operational","authority","corpus","target","clock","grants","reference","proof_transition","transition_inputs","gates","binding"])&&e.version===1&&e.scope==="SINTETICO_TESTE"&&e.authorization_operational===false&&e.authority===pin.authority&&e.binding==="REFERENCE_ONLY","ORACLE_ENVELOPE");
    need(eq(e.corpus,{ref:pin.corpus_ref,tree:pin.corpus_tree,engine:pin.engine,engine_tree:pin.engine_tree,files:pin.files}),"ORACLE_AUTHORITY");
    need(target.scope==="SINTETICO_TESTE"&&target.mode==="FULL"&&target.attempt===1&&eq(e.target,target),"ORACLE_TARGET");
    need(target.financial_head.stable===true&&target.financial_head.initial===target.portfolio_head&&target.financial_head.final===target.portfolio_head&&!seenRuns.some(n=>n>=target.run_id),"ORACLE_REPLAY_OR_RACE");
    let clock=e.clock;need(exact(clock,["source","observed_at","server_date","valid_until"])&&clock.source==="SYNTHETIC_CLOCK_NOT_SERVER_PROOF"&&int(clock.observed_at)&&clock.observed_at===clock.server_date&&int(clock.valid_until)&&target.cut<=clock.observed_at&&clock.observed_at<=now&&now<clock.valid_until&&clock.valid_until<=Math.min(validUntil,target.artifact.expires),"ORACLE_TTL");
    need(eq(e.grants,{scope:"SINTETICO_TESTE",fields,analysis:true,transport:true,persist:false,reuse:false,operational:false}),"ORACLE_RIGHTS");
    need(eq(e.reference,corpus.reference)&&eq(e.proof_transition,corpus.proof_transition)&&eq(e.transition_inputs,corpus.transitions),"ORACLE_REFERENCE");
    need(eq(e.gates,{migration:"original-output.json",history:"complete-output.json",risk:"original-output.json",transitions:"complete-output.json",proof:"proof-output.json",zip:"complete-output.json",negative:"ALL_THREE"}),"ORACLE_GATES");
    return na("NA_SNAPSHOT_ORACLE_BINDING",{oracle_transport:"PASS_SYNTHETIC_PINNED",...corpus.summary,valid_until:clock.valid_until,reference_binding:"REFERENCE_ONLY",member_binding:"NA_BYTES_CARTEIRA_MANIFESTADA",historical_ancestry:"NA_REAL_SERVER_WITNESS",snapshot_semantics:"NA_SNAPSHOT_ORACLE_BINDING"})
  }
  function diagnose({fixture,target,now,validUntil,seenRuns,pin,loaded}){
    if(!fixture||target?.scope!=="SINTETICO_TESTE")return na("NA_DIREITOS_E_EVIDENCIA_FINANCEIRA");
    if(!loaded)return na("NA_ENVELOPE_INDEPENDENTE");
    try{let corpus=inspect(loaded.raws,pin);return checkEnvelope(loaded.envelope,pin,target,now,validUntil,seenRuns,corpus)}
    catch(e){let reason=String(e).replace(/^Error: /,"");return na(/^[A-Z0-9_:]+$/.test(reason)?reason:"NA_ORACLE_FORMAT_UNSUPPORTED")}
  }
  return {validatePin,load,inspect,diagnose,strict,measure,checkEnvelope,receiptTransport,fields:[...fields],fileNames:[...names]}
}
