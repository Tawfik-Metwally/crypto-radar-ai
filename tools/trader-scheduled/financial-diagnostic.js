// Fixture-only transport/proof diagnostic. Not a financial engine.
function createIntegralFinancialDiagnostic(createVerifier){
  "use strict";
  const v=createVerifier(),M=1024*1024,REPO=v.constants.REPO,LEDGER="carteira/decisoes-adicionais.json",CP="carteira/checkpoint.json",
    GUARD="carteira/integridade.json",ACCOUNT="carteira/decisao-inicial.json",paths=[ACCOUNT,LEDGER,CP,GUARD];
  const own=(o,k)=>Object.prototype.hasOwnProperty.call(o,k),obj=o=>o&&typeof o==="object"&&!Array.isArray(o),
    exact=(o,k)=>obj(o)&&Object.keys(o).length===k.length&&k.every(x=>own(o,x)),int=Number.isSafeInteger,
    hex=(s,n)=>typeof s==="string"&&s.length===n&&/^[0-9a-f]+$/.test(s),need=(x,c)=>{if(!x)throw Error(c)},equal=(a,b)=>v.canon(a)===v.canon(b),
    na=(reason,extra={})=>({state:"NA",reason,authorization_operational:false,financial_equivalence:false,execution_proof:false,...extra});
  function utc(s,minute=false){
    need(typeof s==="string"&&/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$/.test(s),"FIN_CLOCK");
    let n=Date.parse(s)/1000;need(int(n)&&n>=0&&new Date(n*1000).toISOString().replace(".000Z","Z")===s&&(!minute||n%60===0),"FIN_CLOCK");return n
  }
  function fixtureJson(raw,array=false){
    // Deliberately canonical fixture bytes only, not the live ledger parser.
    need(typeof raw==="string"&&raw.length<=M&&v.utf8(raw).length<=M&&raw.endsWith("\n"),"FIN_FIXTURE_ENCODING");
    let val=v.parse('{"value":'+raw.slice(0,-1)+'}',M+20).value;need(array?Array.isArray(val):obj(val),"FIN_FIXTURE_ENCODING");return val
  }
  function prefix(old,next){return old.length<=next.length&&old.every((x,i)=>equal(x,next[i]))}
  function checkRecord(a,view,head,now,raw,pin){
    need(a.scope==="SINTETICO_TESTE"&&a.mode==="FULL"&&a.attempt===1&&hex(view,40)&&int(now)&&a.cut<=now&&now<a.expires_at,"FIN_FIXTURE_SCOPE");
    // Exact bytes, rather than reserializing caller JSON or accepting its selfhash.
    need(hex(pin,64)&&typeof raw==="string"&&raw.length<=4*M&&v.utf8(raw).length<=4*M&&v.digest(raw)===pin,"FIN_INDEPENDENT_FIXTURE_PIN");
    const record=v.parse(raw,4*M);
    need(record.scope==="SINTETICO_TESTE"&&record.version===1&&equal(record.identity,{run_id:a.run_id,attempt:a.attempt,cut:a.cut,portfolio_head:a.portfolio_head})&&record.view===view,"FIN_IDENTITY");
    need(Array.isArray(record.snapshots)&&record.snapshots.length<=5&&Array.isArray(record.comments)&&record.comments.length<=300,"FIN_SNAPSHOT_LIMIT");
    need(exact(record,["version","scope","identity","view","snapshots","policy","limit_policy","anchor_sha256","migration_sha256","listing","comments"]),"FIN_ENVELOPE");
    need(head?.stable===true&&head.initial===head.final&&head.final===a.portfolio_head,"FIN_CONCURRENT_HEAD");
    const snapshots=record.snapshots;
    need(Array.isArray(snapshots)&&snapshots.length>=1&&snapshots.length<=5&&hex(record.anchor_sha256,64)&&hex(record.migration_sha256,64),"FIN_SNAPSHOT_LIMIT");
    const authority=createDispatcherAuthority(v),byCommit=new Map();let prior=null,baseInventory=null,ledger=null;
    for(let s of snapshots){
      need(exact(s,["commit","tree","inventory","files"])&&exact(s.commit,["sha","tree","parents"])&&hex(s.commit.sha,40)&&hex(s.tree,40)&&s.commit.tree===s.tree&&Array.isArray(s.commit.parents)&&s.commit.parents.every(x=>hex(x,40))&&!byCommit.has(s.commit.sha)&&exact(s.files,paths),"FIN_SNAPSHOT");
      let inv=authority.inventory(s.inventory,s.tree);if(baseInventory)authority.equivalence(baseInventory,inv);else baseInventory=inv;
      if(prior)need(s.commit.parents.length===1&&s.commit.parents[0]===prior.sha,"FIN_ANCESTRY");
      for(let p of paths){let e=inv.get(p),raw=s.files[p];need(e?.mode==="100644"&&typeof raw==="string"&&v.utf8(raw).length===e.size&&e.size<=M&&v.oid(raw)===e.sha,"FIN_BLOB_INTEGRITY")}
      fixtureJson(s.files[ACCOUNT]);let next=fixtureJson(s.files[LEDGER],true),guard=fixtureJson(s.files[GUARD]),cp=fixtureJson(s.files[CP]);
      need(guard.version===2&&cp.versao===3&&guard.anchor?.policy_sha256===v.digest(v.canon(record.policy))&&guard.migration?.limit_policy_sha256===v.digest(v.canon(record.limit_policy))&&guard.checkpoint_sha256===v.digest(s.files[CP])&&v.digest(v.canon(guard.anchor))===record.anchor_sha256&&v.digest(v.canon(guard.migration))===record.migration_sha256&&guard.anchor.account_sha256===v.digest(s.files[ACCOUNT]),"FIN_CP_GUARD");
      need(int(guard.decision_count)&&guard.decision_count>=0&&guard.decision_count<=next.length&&guard.decision_prefix_sha256===v.digest(v.canon(next.slice(0,guard.decision_count))),"FIN_LEDGER_PREFIX");
      let ac=guard.anchor.decision_count,mc=guard.migration.decision_count;
      need(int(ac)&&int(mc)&&0<=ac&&ac<=mc&&mc<=guard.decision_count&&guard.anchor.decision_prefix_sha256===v.digest(v.canon(next.slice(0,ac)))&&guard.migration.decision_prefix_sha256===v.digest(v.canon(next.slice(0,mc)))&&Array.isArray(guard.accepted)&&int(guard.migration.accepted_count)&&guard.migration.accepted_count>=0&&guard.migration.accepted_count<=guard.accepted.length&&guard.migration.accepted_prefix_sha256===v.digest(v.canon(guard.accepted.slice(0,guard.migration.accepted_count))),"FIN_LEDGER_PREFIX");
      if(ledger)need(prefix(ledger,next),"FIN_LEDGER_PREFIX");let start=ledger?ledger.length:next.length;
      need(next.every(x=>obj(x)&&typeof x.id==="string"&&x.id.length>0)&&new Set(next.map(x=>x.id)).size===next.length,"FIN_LEDGER_IDS");
      let es=next.map(x=>utc(x.lado==="COMPRA_SPOT"?x.entrada_utc:x.decidido_utc,true));need(es.every((n,i)=>!i||es[i-1]<=n),"FIN_LEDGER_ORDER");
      byCommit.set(s.commit.sha,{raw:s.files[LEDGER],rows:next,start,es});prior=s.commit;ledger=next
    }
    need(prior.sha===a.portfolio_head,"FIN_PORTFOLIO_HEAD");
    const pol=record.policy;need(exact(pol,["version","repo","issue_url","allowed_user_ids"])&&pol.version==="P01C_V1"&&pol.repo===REPO&&pol.issue_url==="https://api.github.com/repos/"+REPO+"/issues/1"&&Array.isArray(pol.allowed_user_ids)&&pol.allowed_user_ids.length>0&&pol.allowed_user_ids.every(x=>int(x)&&x>0),"FIN_PROOF_POLICY");
    const listing=record.listing;need(exact(listing,["complete","observed_at","server_date"])&&listing.complete===true&&utc(listing.observed_at)===utc(listing.server_date)&&utc(listing.observed_at)<=now&&Array.isArray(record.comments)&&record.comments.length<=300,"FIN_PROOF_LIST");
    let covered=new Set(),ids=new Set();
    for(let row of record.comments){
      need(exact(row,["id","issue_url","user","created_at","updated_at","body"])&&int(row.id)&&row.id>0&&!ids.has(row.id)&&row.issue_url===pol.issue_url&&exact(row.user,["id"])&&pol.allowed_user_ids.includes(row.user.id)&&row.created_at===row.updated_at&&utc(row.created_at)<=utc(listing.observed_at),"FIN_COMMENT_IDENTITY");ids.add(row.id);
      need(typeof row.body==="string"&&row.body.startsWith("CR-PROOF-V1\n")&&row.body.split("\n").length===2,"FIN_PROOF_BODY");
      let p=v.parse(row.body.slice("CR-PROOF-V1\n".length),M);need(exact(p,["repo","path","commit","sha256","start","items"])&&p.repo===REPO&&p.path===LEDGER&&byCommit.has(p.commit),"FIN_PROOF_BODY");
      let c=byCommit.get(p.commit);need(p.sha256===v.digest(c.raw)&&p.start===c.start&&p.start<c.rows.length&&Array.isArray(p.items)&&p.items.length===c.rows.length-p.start&&prefix(c.rows,ledger),"FIN_PROOF_SUFFIX");
      let created=utc(row.created_at);for(let [i,x] of p.items.entries()){let index=p.start+i;need(exact(x,["id","execution_utc"])&&x.id===c.rows[index].id&&utc(x.execution_utc,true)===c.es[index]&&created<c.es[index]&&!covered.has(index),"FIN_PROOF_TIME_OR_OVERLAP");covered.add(index)}
    }
    let start=byCommit.get(snapshots[0].commit.sha).rows.length;need(ledger.slice(start).every((_,i)=>covered.has(i+start)),"FIN_PROOF_MISSING");
    return {snapshots:snapshots.length,blobs:snapshots.length*4,proofs:ids.size,suffix_items:covered.size,bytes:v.utf8(raw).length,
      transport_integrity:"PASS_SYNTHETIC",proof_suffix:"PASS_SYNTHETIC",motor_semantics:"NA_MOTOR_ORACULO",risk_reservation:"NA_MOTOR_ORACULO",
      legacy_member_binding:"NA_BYTES_CARTEIRA_MANIFESTADA",historical_proofs:"NA_MOTOR_ORACULO",anchor_ancestry:"NA_MOTOR_ORACULO"}
  }
  function diagnose({a,view,head,now,fixture=false,record=null,pin=null}){
    if(!fixture||a?.scope!=="SINTETICO_TESTE")return na("NA_DIREITOS_E_EVIDENCIA_FINANCEIRA",{detail:["NA_ENVELOPE_INDEPENDENTE","NA_BYTES_CARTEIRA_MANIFESTADA","NA_MOTOR_ORACULO","NA_CR_PROOF_SERVER_WITNESS"],financial_head_stable:head?.stable===true});
    if(!record)return na("NA_ENVELOPE_INDEPENDENTE",{financial_head_stable:head?.stable===true});
    try{return na("NA_MOTOR_ORACULO",checkRecord(a,view,head,now,record,pin))}
    catch(e){let reason=String(e).replace(/^Error: /,"");return {state:"BLOCKED",reason:/^[A-Z0-9_:]+$/.test(reason)?reason:"FIN_FIXTURE_INVALID",authorization_operational:false,financial_equivalence:false,execution_proof:false}}
  }
  return {diagnose}
}
