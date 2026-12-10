function createPolicyRecovery(v){
  "use strict";
  const K=1024, LAUNCHER=128*K, BASE=2*K*K, F5=64*K;
  const need=(ok,code)=>{if(!ok)throw Error(code)};
  const alphabet="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
  function base64(s){
    need(typeof s==="string"&&s.length>0&&s.length<=LAUNCHER&&s.length%4===0&&/^[A-Za-z0-9+/]+={0,2}$/.test(s),"POLICY_BASE64");
    let padding=s.endsWith("==")?2:s.endsWith("=")?1:0,n=s.length/4*3-padding;
    const out=new Uint8Array(n);let pos=0;
    for(let i=0;i<s.length;i+=4){
      let a=alphabet.indexOf(s[i]),b=alphabet.indexOf(s[i+1]),c=s[i+2]==="="?0:alphabet.indexOf(s[i+2]),d=s[i+3]==="="?0:alphabet.indexOf(s[i+3]);
      need(a>=0&&b>=0&&c>=0&&d>=0,"POLICY_BASE64");
      if(i+4===s.length)need(padding===0||padding===1&&(c&3)===0||padding===2&&(b&15)===0,"POLICY_BASE64_PAD");
      let word=(a<<18)|(b<<12)|(c<<6)|d;
      if(pos<n)out[pos++]=word>>>16;if(pos<n)out[pos++]=word>>>8;if(pos<n)out[pos++]=word;
    }
    return out;
  }
  // RFC 1950/1951, one bounded zlib stream; no dictionary, no trailing stream.
  function inflate(input,cap=BASE){
    need(input instanceof Uint8Array&&input.length>=8&&input.length<=LAUNCHER&&Number.isSafeInteger(cap)&&cap>0&&cap<=BASE,"POLICY_ZLIB_SIZE");
    let cmf=input[0],flg=input[1];
    need((cmf&15)===8&&(cmf>>>4)<=7&&((cmf<<8)|flg)%31===0&&!(flg&32),"POLICY_ZLIB_HEADER");
    let window=1<<((cmf>>>4)+8),end=input.length-4,bit=16,pos=0,out=new Uint8Array(cap),a=1,b=0;
    function bits(n){need(bit+n<=end*8,"POLICY_DEFLATE_EOF");let x=0;for(let i=0;i<n;i++,bit++)x|=((input[bit>>>3]>>>(bit&7))&1)<<i;return x}
    function put(x){need(pos<cap,"POLICY_OUTPUT_LIMIT");out[pos++]=x;a=(a+x)%65521;b=(b+a)%65521}
    function tree(lengths,kind){
      let counts=new Int32Array(16),max=0,used=0;
      for(let n of lengths){need(Number.isInteger(n)&&n>=0&&n<=15,"POLICY_HUFFMAN_LENGTH");if(n){counts[n]++;used++;max=Math.max(max,n)}}
      if(!used){need(kind==="dist","POLICY_HUFFMAN_EMPTY");return {max:0,codes:[]}}
      let left=1;for(let i=1;i<=15;i++){left=left*2-counts[i];need(left>=0,"POLICY_HUFFMAN_OVERSUBSCRIBED")}
      need(left===0||kind!=="code"&&used===1&&max===1,"POLICY_HUFFMAN_INCOMPLETE");
      let next=new Int32Array(16),code=0,codes=Array.from({length:max+1},()=>new Map());
      for(let i=1;i<=15;i++){code=(code+counts[i-1])*2;next[i]=code}
      for(let i=0;i<lengths.length;i++)if(lengths[i])codes[lengths[i]].set(next[lengths[i]]++,i);
      return {max,codes};
    }
    function symbol(t){let code=0;for(let n=1;n<=t.max;n++){code=code*2+bits(1);let x=t.codes[n].get(code);if(x!==undefined)return x}throw Error("POLICY_HUFFMAN_SYMBOL")}
    const lb=[3,4,5,6,7,8,9,10,11,13,15,17,19,23,27,31,35,43,51,59,67,83,99,115,131,163,195,227,258],
      le=[0,0,0,0,0,0,0,0,1,1,1,1,2,2,2,2,3,3,3,3,4,4,4,4,5,5,5,5,0],
      db=[1,2,3,4,5,7,9,13,17,25,33,49,65,97,129,193,257,385,513,769,1025,1537,2049,3073,4097,6145,8193,12289,16385,24577],
      de=[0,0,0,0,1,1,2,2,3,3,4,4,5,5,6,6,7,7,8,8,9,9,10,10,11,11,12,12,13,13],
      order=[16,17,18,0,8,7,9,6,10,5,11,4,12,3,13,2,14,1,15];
    const fixedL=tree(Array.from({length:288},(_,i)=>i<144?8:i<256?9:i<280?7:8),"lit"),fixedD=tree(Array(32).fill(5),"dist");
    let final=0,blocks=0;
    while(!final){
      // Each block consumes at least three input bits; no unbounded empty-block loop.
      need(++blocks<=input.length*8/3,"POLICY_BLOCK_LIMIT");final=bits(1);let type=bits(2);
      if(type===0){bit=(bit+7)&~7;let n=bits(16),inv=bits(16);need((n^inv)===65535,"POLICY_STORED_LENGTH");need(n<=cap-pos,"POLICY_OUTPUT_LIMIT");for(let i=0;i<n;i++)put(bits(8));continue}
      need(type!==3,"POLICY_BLOCK_TYPE");let lt=fixedL,dt=fixedD;
      if(type===2){
        let nl=bits(5)+257,nd=bits(5)+1,nc=bits(4)+4;need(nl<=286,"POLICY_HLIT");
        let cl=Array(19).fill(0);for(let i=0;i<nc;i++)cl[order[i]]=bits(3);
        let ct=tree(cl,"code"),lens=[];
        while(lens.length<nl+nd){let z=symbol(ct),n=1,value=z;
          if(z===16){need(lens.length>0,"POLICY_REPEAT");n=bits(2)+3;value=lens[lens.length-1]}
          else if(z===17){n=bits(3)+3;value=0}else if(z===18){n=bits(7)+11;value=0}
          need(lens.length+n<=nl+nd,"POLICY_REPEAT_LIMIT");for(let j=0;j<n;j++)lens.push(value);
        }
        need(lens[256]>0,"POLICY_EOB");lt=tree(lens.slice(0,nl),"lit");dt=tree(lens.slice(nl),"dist");
      }
      for(;;){let z=symbol(lt);if(z<256){put(z);continue}if(z===256)break;
        need(z>=257&&z<=285,"POLICY_LENGTH_CODE");let n=lb[z-257]+bits(le[z-257]),d=symbol(dt);need(d<30,"POLICY_DISTANCE_CODE");
        let distance=db[d]+bits(de[d]);need(distance<=pos&&distance<=window,"POLICY_DISTANCE");need(n<=cap-pos,"POLICY_OUTPUT_LIMIT");
        for(let i=0;i<n;i++)put(out[pos-distance]);
      }
    }
    need(Math.ceil(bit/8)===end,"POLICY_ZLIB_TRAILING");let adler=(input[end]*16777216+input[end+1]*65536+input[end+2]*256+input[end+3])>>>0;
    need(((b*65536+a)>>>0)===adler,"POLICY_ADLER32");return out.subarray(0,pos);
  }
  function utf8Text(bytes){
    let chunks=[],part="";
    for(let i=0;i<bytes.length;){let c=bytes[i++],n=c,more=0,min=0;
      if(c<128){}else if(c>=194&&c<=223){n=c&31;more=1;min=128}
      else if(c>=224&&c<=239){n=c&15;more=2;min=2048}
      else if(c>=240&&c<=244){n=c&7;more=3;min=65536}else throw Error("POLICY_UTF8");
      for(let j=0;j<more;j++){need(i<bytes.length&&(bytes[i]&192)===128,"POLICY_UTF8");n=n*64+(bytes[i++]&63)}
      need(n>=min&&n<=0x10ffff&&(n<0xd800||n>0xdfff),"POLICY_UTF8");part+=String.fromCodePoint(n);
      if(part.length>=4096){chunks.push(part);part=""}
    }chunks.push(part);return chunks.join("");
  }
  // Exact production grammar: top-level declarations, one assignment each.
  // This is not a Python interpreter: release hashes authenticate the source,
  // and no expressions, escapes, comments inside declarations, or other forms run.
  function linesOf(source){
    need(typeof source==="string"&&source.length<=LAUNCHER&&v.utf8(source).length<=LAUNCHER,"POLICY_LAUNCHER_CAP");
    need(!source.includes("\0")&&!/\r(?!\n)/.test(source),"POLICY_LAUNCHER_TEXT");return source.split(/\r?\n/);
  }
  function locate(lines,name){
    let rx=new RegExp("\\b"+name+"\\s*(?::[^=\\n]+)?\\s*(?:[+*/%&|^<>-]{0,2}=)(?!=)");
    let hits=[];for(let i=0;i<lines.length;i++)if(rx.test(lines[i])&&!/^\s*#/.test(lines[i]))hits.push(i);
    need(hits.length===1&&lines[hits[0]].startsWith(name+" = "),"POLICY_LITERAL_UNIQUE");return hits[0];
  }
  function pin(lines,name,expected,n=64){
    need(typeof expected==="string"&&expected.length===n&&/^[0-9a-f]+$/.test(expected),"POLICY_RELEASE_PIN");
    let i=locate(lines,name);need(lines[i]===name+' = "'+expected+'"',"POLICY_PIN_MISMATCH");
  }
  function byteLiteral(line,indent){
    let m=(indent?/^ {4}b'([^'\\\x00-\x1f\x7f-\uffff]*)'$/:/^b'([^'\\\x00-\x1f\x7f-\uffff]*)'$/).exec(line);
    need(m,"POLICY_LITERAL_GRAMMAR");return m[1];
  }
  function readBlock(lines,name,compressed){
    let i=locate(lines,name),head=lines[i],start=name+(compressed?" = inflate(b64decode(":" = ("),close=compressed?"))":")";
    if(!compressed&&head.startsWith(name+" = b'"))return byteLiteral(head.slice(name.length+3),false);
    need(head===start,"POLICY_LITERAL_GRAMMAR");
    let chunks=[],size=0;
    for(i++;i<lines.length&&lines[i]!==close;i++){let value=byteLiteral(lines[i],true);size+=value.length;need(size<=LAUNCHER&&(compressed||size<=F5),"POLICY_INPUT_LIMIT");chunks.push(value)}
    need(i<lines.length&&chunks.length>0&&size>0,"POLICY_LITERAL_EOF");return chunks.join("");
  }
  function recover(source,name,expected,external){
    need(["TRADER_POLICY","F5_POLICY","F5_GIT_POLICY"].includes(name),"POLICY_NAME");
    const lines=linesOf(source),compressed=name==="TRADER_POLICY",cap=compressed?BASE:F5;
    pin(lines,name+"_SHA256",expected);
    let encoded=readBlock(lines,name,compressed),raw=compressed?utf8Text(inflate(base64(encoded),cap)):encoded;
    need(raw.length>0&&raw.length<=cap&&v.utf8(raw).length<=cap,"POLICY_BYTES_LIMIT");
    need(v.digest(raw)===expected,"POLICY_DIGEST");
    if(external!==undefined)need(typeof external==="string"&&external===raw,"POLICY_EXTERNAL_MISMATCH");
    v.parse(raw,cap); // canonical strict; semantic grants remain in approved verifier.
    return raw;
  }
  return {recover,base64,inflate,utf8Text,linesOf,pin};
}

function createConnectorConsumer(createVerifier){
  "use strict";
  const v=createVerifier(),policies=createPolicyRecovery(v),{REPO,WF,REF}=v.constants,AI="Tawfik-Metwally/crypto-radar-ai",ROOT="https://api.github.com/repos/",M=1024*1024;
  const need=(x,c)=>{if(!x)throw Error(c)}, hex=(x,n)=>typeof x==="string"&&x.length===n&&/^[0-9a-f]+$/.test(x), pos=x=>Number.isSafeInteger(x)&&x>0,eq=(a,b)=>v.canon(a)===v.canon(b);
  const own=(o,k)=>Object.prototype.hasOwnProperty.call(o,k);
  // No I/O until an independent run authority, release pins, clock and replay cursor are present.
  async function consume({fetch,fetchFile,release,evidence,now,clock,seenRuns,labels,f5Labels=[],fixture=false}){
    need(typeof fetch==="function"&&typeof fetchFile==="function"&&typeof clock==="function"&&release&&evidence&&evidence.identity&&Array.isArray(seenRuns)&&seenRuns.every(pos)&&Number.isSafeInteger(now),"NA_ANCORAS_OU_FERRAMENTAS");
    const a=evidence.identity;v.identity(a,fixture);let start=await clock();need(Number.isSafeInteger(start)&&now<=start&&start<Math.min(a.expires_at,a.cut+86400),"NA_CLOCK");now=start;
    need(evidence.provenance==="INDEPENDENT_PIN"&&evidence.manifest&&evidence.manifest.sha256===a.manifest_sha256&&pos(evidence.manifest.bytes)&&evidence.manifest.bytes<=128*1024,"NA_ANCORAS");
    need(release.engine===a.engine&&release.dispatcher===a.dispatcher&&release.basePolicyHash===a.policy_sha256&&hex(release.engineTree,40)&&hex(release.workflowHash,64)&&hex(release.launcherHash,64)&&now>=a.cut&&now<Math.min(a.expires_at,a.cut+86400)&&!seenRuns.some(id=>id>=a.run_id),"NA_RELEASE_OU_REPLAY");
    let metadataCalls=0,codeCalls=0,viewCalls=0,metadataBytes=0,codeBytes=0;
    async function get(repo,path){need([REPO,AI].includes(repo)&&typeof path==="string"&&path.startsWith("/"),"META_PATH");let r=await fetch({url:ROOT+repo+path});let s=r?.result?.content;need(typeof s==="string"&&s.length<=2*M&&v.utf8(s).length<=2*M,"META_LIMIT_OR_TRUNCATION");metadataCalls++;metadataBytes+=v.utf8(s).length;return JSON.parse(s)}
    async function blob(repo,ref,path,category){let r=await fetchFile({repository_full_name:repo,path,ref,encoding:"utf-8"});let b=r?.result;need(b&&b.encoding==="utf-8"&&!b.git_lfs_pointer&&hex(b.sha,40)&&typeof b.content==="string"&&b.content.length<=2*M,"NATIVE_BLOB");let limit=category==="code"?128*1024:2*M;need(b.content.length<=limit,"NATIVE_BLOB_SIZE");let size=v.utf8(b.content).length;need(size<=limit&&v.oid(b.content)===b.sha,"NATIVE_BLOB_HASH");if(category==="code"){codeCalls++;codeBytes+=size}else viewCalls++;return {commit:ref,path,oid:b.sha,raw:b.content}}
    const repo=await get(REPO,"/branches?per_page=100").then(async list=>{need(Array.isArray(list)&&list.length<100,"BRANCH_INVENTORY");let matches=list.filter(x=>x.name===REF);need(matches.length===1&&hex(matches[0].commit.sha,40),"NO_CURRENT_VIEW");let info=await fetch({url:ROOT+REPO});let raw=info?.result?.content;need(typeof raw==="string"&&raw.length<=2*M,"REPO_RESPONSE");metadataCalls++;metadataBytes+=v.utf8(raw).length;let rep=JSON.parse(raw);need(rep.full_name===REPO&&rep.private===true&&pos(rep.id),"PRIVATE_REPO");return {rep,oid:matches[0].commit.sha}});
    const ref={ref:"refs/heads/"+REF,object:{type:"commit",sha:repo.oid}};
    const commit=await get(REPO,"/commits/"+repo.oid);need(commit.sha===repo.oid&&hex(commit.commit.tree.sha,40),"COMMIT_TREE");
    const tree=await get(REPO,"/git/trees/"+commit.commit.tree.sha+"?recursive=1");need(tree.sha===commit.commit.tree.sha&&tree.truncated===false&&Array.isArray(tree.tree),"TREE_RESPONSE");
    const workflow=await get(REPO,"/actions/workflows/kraken-privado.yml");need(workflow.path===WF&&pos(workflow.id),"WORKFLOW_ID");
    async function latest(){let p=await get(REPO,"/actions/runs?branch=main&event=workflow_dispatch&per_page=10&page=1");need(Number.isSafeInteger(p.total_count)&&p.total_count>0&&Array.isArray(p.workflow_runs)&&p.workflow_runs.length===Math.min(10,p.total_count),"RUN_LIST_INCOMPLETE");let rows=p.workflow_runs;for(let i=0;i<rows.length;i++){let r=rows[i];need(pos(r.id)&&r.head_branch==="main"&&r.event==="workflow_dispatch"&&typeof r.created_at==="string"&&Number.isFinite(Date.parse(r.created_at))&&(i===0||Date.parse(rows[i-1].created_at)>=Date.parse(r.created_at)),"RUN_LIST_ORDER")}let found=rows.filter(r=>r.workflow_id===workflow.id);need(found.length>0&&found[0].id===a.run_id&&found[0].head_sha===a.dispatcher&&found[0].run_attempt===1&&found[0].status==="completed"&&found[0].conclusion==="success"&&(found.length===1||found[0].created_at!==found[1].created_at),"NA_RUN_NOT_CURRENT");return found[0]}
    const listed=await latest(),run=await get(REPO,"/actions/runs/"+a.run_id);const runFields=["id","workflow_id","path","head_branch","event","head_sha","run_attempt","status","conclusion","created_at","run_started_at","updated_at"];need(runFields.every(k=>run[k]===listed[k]),"RUN_CHANGED");
    const motor=await get(AI,"/commits/"+a.engine);need(motor.sha===a.engine&&motor.commit.tree.sha===release.engineTree,"ENGINE_TREE");
    // Pins are supplied by reviewed release authority, not scraped from the view.
    const workflowCode=await blob(REPO,a.dispatcher,WF,"code"),launcherCode=await blob(REPO,a.dispatcher,"scripts/coletar-radar.py","code");need(v.digest(workflowCode.raw)===release.workflowHash&&v.digest(launcherCode.raw)===release.launcherHash,"DISPATCHER_HASH");
    policies.pin(policies.linesOf(launcherCode.raw),"ENGINE",a.engine,40);
    const basePolicy=policies.recover(launcherCode.raw,"TRADER_POLICY",release.basePolicyHash,evidence.policyRaw);
    const anchor={identity:a,manifest:evidence.manifest,policyRaw:basePolicy,engineTree:release.engineTree,workflowHash:release.workflowHash,launcherHash:release.launcherHash,provenance:"INDEPENDENT_PIN",latestRunId:listed.id};
    if(evidence.f5){try{let f=evidence.f5;need(f.authority.policy_sha256===release.f5PolicyHash&&f.gitPolicyHash===release.f5GitPolicyHash,"F5_RELEASE");let policyRaw=policies.recover(launcherCode.raw,"F5_POLICY",release.f5PolicyHash,f.policyRaw),gitPolicyRaw=policies.recover(launcherCode.raw,"F5_GIT_POLICY",release.f5GitPolicyHash,f.gitPolicyRaw);anchor.f5={...f,policyRaw,gitPolicyRaw}}catch(e){/* base remains eligible; F5 stays NA */}}
    let list=await get(REPO,"/actions/runs/"+a.run_id+"/artifacts?per_page=10&page=1");need(Number.isSafeInteger(list.total_count)&&list.total_count>0&&list.total_count<=10&&Array.isArray(list.artifacts)&&list.artifacts.length===list.total_count,"ARTIFACT_LIST");let details=Object.create(null);for(let x of list.artifacts){if(["radar-privado","historico-radar-privado"].includes(x.name)){need(pos(x.id)&&!own(details,x.id),"ARTIFACT_ID");details[x.id]=await get(REPO,"/actions/artifacts/"+x.id)}else if(x.name==="fase5-privado"&&anchor.f5){try{need(pos(x.id)&&!own(details,x.id),"F5_ARTIFACT_ID");details[x.id]=await get(REPO,"/actions/artifacts/"+x.id)}catch(e){/* F5 fails closed in core */}}}
    const result=await v.verify({anchor,meta:{repo:repo.rep,ref,commit,tree,workflow,run,list,details},now,labels,f5Labels,fixture,seenRuns,readBlob:(c,p)=>{need(c===repo.oid,"IMMUTABLE_COMMIT");return blob(REPO,c,p,"view")}});
    const finalRun=await latest();need(runFields.every(k=>finalRun[k]===listed[k]),"RUN_CHANGED_AFTER_READ");let finalBranches=await get(REPO,"/branches?per_page=100");need(Array.isArray(finalBranches)&&finalBranches.length<100&&finalBranches.filter(x=>x.name===REF&&x.commit.sha===repo.oid).length===1,"VIEW_CHANGED_AFTER_READ");
    let end=await clock();need(Number.isSafeInteger(end)&&end>=now&&end<result.valid_until&&Object.values(result.sections).every(row=>row.state!=="DISPONIVEL"||end<row.valid_until),"NA_EXPIRED_DURING_READ");
    const {f5_valid_until,...output}=result;
    if(output.fase5.state==="DISPONIVEL"&&(!Number.isSafeInteger(f5_valid_until)||end>=f5_valid_until))output.fase5={state:"NA",reason:"NA_VINCULO_INVALIDO"};
    return {...output,transport:{metadataCalls,metadataBytes,codeCalls,viewCalls},cursor_write_performed:false,cursor_requires_independent_persistence:true};
  }
  return {consume};
}
