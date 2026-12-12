// Durable CAS and ambiguity recovery MODEL, synthetic memory only.
function createIntegralRecoveryFixture(createVerifier,initial,expected){
  "use strict";
  const v=createVerifier(),clone=x=>JSON.parse(JSON.stringify(x)),need=(p,c)=>{if(!p)throw Error(c)},int=Number.isSafeInteger,
    hex=(s,n)=>typeof s==="string"&&s.length===n&&/^[0-9a-f]+$/.test(s),effects=["APPEND","PROOF","MEMORY"];
  if(initial!=null)need(hex(expected,64)&&v.digest(v.canon(initial))===expected,"JOURNAL_RESTORE_PIN");
  let store=initial==null?{version:1,namespace:"TRADER-INTEGRAL-NOZIP-SYNTHETIC",revision:0,last:null,active:null,authorization_operational:false}:clone(initial);
  need(store.namespace==="TRADER-INTEGRAL-NOZIP-SYNTHETIC"&&store.version===1&&store.authorization_operational===false&&int(store.revision)&&store.revision>=0,"JOURNAL_FIXTURE");
  const read=()=>clone(store);
  function cas(revision,update){need(int(revision)&&revision===store.revision,"JOURNAL_CAS");let next=clone(store);update(next);next.revision++;need(next.authorization_operational===false,"JOURNAL_AUTH");store=next;return read()}
  function key(i){need(i&&int(i.run_id)&&i.run_id>0&&i.attempt===1&&hex(i.commit,40)&&int(i.cut)&&i.cut>=0,"JOURNAL_ID");return v.digest(v.canon([i.run_id,i.attempt,i.commit,i.cut]))}
  function begin(revision,identity,owner,now,validUntil){
    const token=key(identity);need(typeof owner==="string"&&owner.startsWith("fixture:")&&int(now)&&int(validUntil)&&identity.cut<=now&&now<validUntil,"JOURNAL_CLOCK");
    return cas(revision,s=>{need(!s.active,"JOURNAL_BUSY");if(s.last)need(identity.run_id>s.last.identity.run_id&&identity.cut>s.last.identity.cut,"JOURNAL_DUPLICATE_OR_STALE");
      s.active={key:token,identity:clone(identity),owner,stage:"RESERVED",validUntil,draft:null,prospectiveE:null,intent:null,confirmed:[],reason:null}})
  }
  function owned(s,owner){need(s.active&&s.active.owner===owner&&s.active.key===key(s.active.identity),"JOURNAL_OWNER");return s.active}
  function draft(revision,owner,hash){return cas(revision,s=>{let a=owned(s,owner);need(a.stage==="RESERVED"&&hex(hash,64),"JOURNAL_DRAFT");a.draft=hash;a.stage="DRAFT"})}
  function prospective(revision,owner,now,lastExecution,cursor){return cas(revision,s=>{let a=owned(s,owner);need(a.stage==="DRAFT"&&a.prospectiveE===null&&[now,lastExecution,cursor].every(int)&&now>=a.identity.cut&&now<a.validUntil,"JOURNAL_CLOCK");a.prospectiveE=Math.ceil(Math.max(now+120,lastExecution,cursor)/60)*60;need(int(a.prospectiveE)&&a.prospectiveE<a.validUntil,"JOURNAL_PROSPECTIVE");a.stage="E_CHOSEN"})}
  function intent(revision,owner,kind,hash,now){return cas(revision,s=>{let a=owned(s,owner),i=a.confirmed.length;need(effects[i]===kind&&!a.intent&&hex(hash,64)&&int(now)&&now>=a.identity.cut&&now<a.validUntil&&(kind==="MEMORY"||now<a.prospectiveE)&&(i===0?a.stage==="E_CHOSEN":a.stage===effects[i-1]+"_CONFIRMED"),"JOURNAL_INTENT");a.intent={kind,hash,token:v.digest(v.canon([a.key,kind,hash,a.prospectiveE]))};a.stage=kind+"_PENDING"})}
  function reconcile(revision,owner,observed,now){return cas(revision,s=>{let a=owned(s,owner),i=a.intent;need(i&&a.stage===i.kind+"_PENDING"&&int(now)&&now>=a.identity.cut,"JOURNAL_RECONCILE");
    if(!observed||observed.state!=="EXACT"||observed.token!==i.token||observed.hash!==i.hash||
      (i.kind==="PROOF"&&(!int(observed.server_created_at)||observed.server_created_at>=a.prospectiveE||observed.server_created_at>now))||
      (i.kind==="APPEND"&&now>=a.prospectiveE)||(i.kind!=="MEMORY"&&now>=a.validUntil)){
      a.stage="BLOCKED";a.reason="AMBIGUOUS_OR_DIVERGENT_EFFECT_NO_RETRY";return}
    a.confirmed.push({kind:i.kind,hash:i.hash,token:i.token});a.intent=null;a.stage=i.kind+"_CONFIRMED";if(i.kind==="MEMORY"){a.stage="DONE";s.last=clone(a);s.active=null}
  })}
  function finishReadOnly(revision,owner){return cas(revision,s=>{let a=owned(s,owner);need(a.stage==="DRAFT"&&!a.intent&&!a.confirmed.length,"JOURNAL_READONLY");a.stage="DONE";s.last=clone(a);s.active=null})}
  return {read,begin,draft,prospective,intent,reconcile,finishReadOnly}
}
