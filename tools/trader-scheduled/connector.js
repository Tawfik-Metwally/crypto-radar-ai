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

function createArtifactMetadata(v){
  "use strict";
  const PAGE=10,MAX_PAGES=10,MAX_BYTES=4*1024*1024;
  const need=(ok,code)=>{if(!ok)throw Error(code)},pos=x=>Number.isSafeInteger(x)&&x>0,own=(x,k)=>Object.prototype.hasOwnProperty.call(x,k);
  const baseNames=["radar-privado","historico-radar-privado"],f5Names=["fase5-privado"],names=[...baseNames,...f5Names];
  const fields=["id","name","size_in_bytes","digest","expired","created_at","expires_at","workflow_run"];
  function projection(x){
    need(x&&fields.every(k=>own(x,k)),"ARTIFACT_FIELDS");
    let p=Object.fromEntries(fields.map(k=>[k,x[k]]));
    if(own(x,"updated_at")){
      need(typeof x.updated_at==="string"&&/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$/.test(x.updated_at)&&Number.isFinite(Date.parse(x.updated_at))&&new Date(Date.parse(x.updated_at)).toISOString().replace(".000Z","Z")===x.updated_at&&Date.parse(x.updated_at)>=Date.parse(x.created_at),"ARTIFACT_UPDATED");
      p.updated_at=x.updated_at;
    }
    return v.canon(p);
  }
  function same(x,y){try{return projection(x)===projection(y)}catch(e){return false}}
  function page(p,index,limit,total,seen,pageSize=PAGE){
    need(p&&(!own(p,"truncated")||p.truncated===false)&&Number.isSafeInteger(p.total_count)&&p.total_count>=0&&p.total_count<=limit&&(total===null||total===p.total_count)&&Array.isArray(p.artifacts)&&p.artifacts.length===Math.min(pageSize,Math.max(0,p.total_count-(index-1)*pageSize)),"ARTIFACT_PAGINATION");
    for(let x of p.artifacts){need(x&&pos(x.id)&&!seen.has(x.id),"ARTIFACT_DUPLICATE_ID");seen.add(x.id)}
    return p.total_count;
  }
  // get(path,budget) must charge actual raw UTF-8 bytes to budget.remaining
  // and preserve the existing 2 MiB per response limit, before parsing.
  async function read(get,runId,scale=false,finalPageBound=null){
    need(finalPageBound===null||scale&&Number.isSafeInteger(finalPageBound)&&finalPageBound>=1&&finalPageBound<=9,"FINAL_PAGE_BOUND");
    const pageSize=scale?100:PAGE,maxPages=finalPageBound??(scale?9:MAX_PAGES);
    need(pos(runId),"ARTIFACT_RUN_ID");
    let budget={remaining:MAX_BYTES},runSeen=new Set();
    let list=await get("/actions/runs/"+runId+"/artifacts?per_page=10&page=1",budget);
    need(page(list,1,PAGE,null,runSeen)>0,"ARTIFACT_LIST");
    let seen=new Set(),general=new Map(),total=null,pages=0;
    do{
      let n=++pages;need(n<=maxPages,"ARTIFACT_PAGE_LIMIT");
      let p=await get("/actions/artifacts?per_page="+pageSize+"&page="+n,budget);
      if(finalPageBound!==null)need(Number.isSafeInteger(p?.total_count)&&p.total_count<=pageSize*finalPageBound,"NA_FINAL_PAGINATION_CHANGED");
      total=page(p,n,pageSize*maxPages,total,seen,pageSize);
      for(let x of p.artifacts)general.set(x.id,x);
    }while(pages*pageSize<total);
    need(seen.size===total,"ARTIFACT_REPO_INCOMPLETE");
    let details=Object.create(null),bad=new Set();
    for(let x of list.artifacts){
      if(!names.includes(x.name))continue;
      let y=general.get(x.id);
      if(y&&same(x,y))details[x.id]=y;else bad.add(x.name);
    }
    // Do not impose target-run identity on unrelated repository artifacts.
    // A relevant same-run row missing from the run listing is a contradiction.
    for(let y of general.values())if(y.workflow_run?.id===runId&&names.includes(y.name)&&!runSeen.has(y.id))bad.add(y.name);
    for(let x of list.artifacts)if(bad.has(x.name))delete details[x.id];
    // A repo-only relevant row must also fail when the original run list has no
    // row of that name (including optional history), rather than disappear.
    return {list,details,bad:[...bad],pages,repoTotal:total,bytes:MAX_BYTES-budget.remaining};
  }
  function validate(a,meta,snapshot,now,f5=false){
    let selected=f5?f5Names:baseNames;
    need(!snapshot.bad.some(n=>selected.includes(n)),"ARTIFACT_DETAIL");
    // Keep every approved norm / identity / temporal / required gate.
    return v.artifacts(a,{...meta,list:snapshot.list,details:snapshot.details},now,f5);
  }
  function stable(a,meta,before,after,now,f5=false){
    let selected=f5?f5Names:baseNames;
    let x=validate(a,meta,before,now,f5),y=validate(a,meta,after,now,f5);
    need(v.canon(x)===v.canon(y),"ARTIFACT_CHANGED");
    let rows=s=>s.list.artifacts.filter(r=>selected.includes(r.name)).sort((l,r)=>l.id-r.id);
    let l=rows(before),r=rows(after);
    need(l.length===r.length&&l.every((row,i)=>same(row,r[i])),"ARTIFACT_CHANGED");
    return y;
  }
  return {read,validate,stable,limits:{page:PAGE,maxPages:MAX_PAGES,maxBytes:MAX_BYTES}};
}

function createLegacyLogReader(v){
  "use strict";
  const {REPO,WF}=v.constants, PREFIX="RADAR_LEGACY_ATTESTATION_V1 ", MAX=2*1024*1024;
  const need=(ok,c)=>{if(!ok)throw Error(c)},pos=x=>Number.isSafeInteger(x)&&x>0,hex=(x,n)=>typeof x==="string"&&x.length===n&&/^[a-f0-9]+$/.test(x);
  const exact=(o,ks)=>o&&typeof o==="object"&&!Array.isArray(o)&&Object.keys(o).length===ks.length&&ks.every(k=>Object.hasOwn(o,k));
  const utc=s=>{need(typeof s==="string"&&/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$/.test(s)&&Number.isFinite(Date.parse(s))&&new Date(Date.parse(s)).toISOString().replace(".000Z","Z")===s,"LOG_TIME");return Date.parse(s)/1000};
  function jobs(response,run,now){
    need(response&&(!Object.hasOwn(response,"truncated")||response.truncated===false)&&response.total_count===1&&Array.isArray(response.jobs)&&response.jobs.length===1,"LOG_JOBS_INCOMPLETE");
    let j=response.jobs[0];
    need(pos(j.id)&&j.name==="coletar"&&j.run_id===run.id&&j.run_attempt===1&&j.head_branch==="main"&&j.head_sha===run.head_sha&&j.status==="completed"&&j.conclusion==="success"&&j.run_url==="https://api.github.com/repos/"+REPO+"/actions/runs/"+run.id,"LOG_JOB");
    need(utc(run.run_started_at)<=utc(j.started_at)&&utc(j.started_at)<=utc(j.completed_at)&&utc(j.completed_at)<=utc(run.updated_at)&&utc(run.updated_at)<=now,"LOG_JOB_TIME");
    need(Array.isArray(j.steps)&&j.steps.length>0&&j.steps.length<=64,"LOG_STEPS");
    let prior=0,last=utc(j.started_at);
    for(let s of j.steps){let start=utc(s.started_at),end=utc(s.completed_at);need(pos(s.number)&&s.number>prior&&start>=last&&end>=start&&end<=utc(j.completed_at)&&s.status==="completed"&&typeof s.name==="string","LOG_STEP_ORDER");prior=s.number;last=end}
    let gen=j.steps.filter(s=>s.name==="Gerar relatório sincronizado e histórico licenciado"),uploads=j.steps.filter(s=>s.name==="Run actions/upload-artifact@v7"),finish=j.steps.filter(s=>s.name==="Complete job");
    need(gen.length===1&&uploads.length>=1&&uploads.length<=3&&finish.length===1,"LOG_STEP_IDENTITY");
    let g=gen[0],u=uploads[0],f=finish[0];
    need(g.conclusion==="success"&&u.conclusion==="success"&&f.conclusion==="success"&&u.number>g.number&&f.number>u.number&&utc(g.completed_at)<=utc(u.started_at)&&utc(u.completed_at)<=utc(f.started_at),"LOG_STEP_SUCCESS");
    return {id:j.id,job:j,g,u,f};
  }
  function parseLog(raw,job,run,release,now,seenRuns,fixture=false){
    need(typeof raw==="string"&&raw.length<=MAX&&v.utf8(raw).length<=MAX&&raw.endsWith("\n")&&!raw.includes("\0")&&!raw.includes("\ufffd")&&!/\r(?!\n)/.test(raw),"LOG_CAP_OR_TRUNCATION");
    const rows=raw.split(/\r?\n/).slice(0,-1).map((line,i)=>{
      let m=/^(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)(?:\.(\d{1,7}))?Z (.*)$/.exec(line);
      return {i,raw:line,body:m?m[3]:null,sec:m?utc(m[1]+"Z"):null,stamp:m?m[1]+"."+(m[2]||"").padEnd(7,"0")+"Z":null};
    });
    need(rows.length>0&&rows.length<=40000,"LOG_LINES");
    let first=rows.find(x=>x.stamp),last=rows[rows.length-1];
    need(first&&first.sec>=utc(job.job.started_at)&&last.body==="Cleaning up orphan processes"&&last.sec>=utc(job.f.started_at)&&last.sec<=utc(job.f.completed_at),"LOG_INCOMPLETE");
    let marks=rows.filter(x=>x.raw.includes("RADAR_LEGACY_ATTESTATION_V1")||x.raw.includes("fase=ancora_legada motivo=NA_ATESTADO"));
    need(marks.length===1&&marks[0].body?.startsWith(PREFIX),"LOG_ATTESTATION_UNIQUE");
    let mark=marks[0],line=mark.body;
    need(line.length<=2048&&/^[\x20-\x7e]+$/.test(line),"LOG_LINE_ASCII");
    function within(r,s){return r.sec!==null&&r.sec>=utc(s.started_at)&&r.sec<=utc(s.completed_at)}
    const groups=rows.filter(r=>r.body?.startsWith("##[group]Run "));
    function bounds(group){let next=groups.find(r=>r.i>group.i)?.i??rows.length,close=rows.filter(r=>r.i>group.i&&r.i<next&&r.body==="##[endgroup]");need(close.length>=1,"LOG_GROUP_END");return {group,next,close:close[0],header:rows.slice(group.i+1,close[0].i),output:rows.slice(close[0].i+1,next)}}
    // Exact runner command header from the independently pinned workflow.
    const generation=groups.filter(r=>r.body==="##[group]Run set -euo pipefail"&&within(r,job.g)).map(bounds).filter(b=>b.header.some(r=>r.body==="\x1b[36;1mpython scripts/coletar-radar.py relatorios || status=$?\x1b[0m"));
    need(generation.length===1,"LOG_GENERATION_GROUP");
    const g=generation[0];
    need(within(g.close,job.g)&&within(mark,job.g)&&mark.i>g.close.i&&mark.i<g.next&&mark.stamp>g.close.stamp,"LOG_ATTESTATION_STEP");
    const summaries=g.output.filter(r=>/^fase=geracao_relatorio segundos=\d+ status=0$/.test(r.body||""));
    need(summaries.length===1&&within(summaries[0],job.g)&&summaries[0].i>mark.i&&summaries[0].stamp>mark.stamp,"LOG_GENERATION_END");
    const upload=groups.filter(r=>r.body==="##[group]Run actions/upload-artifact@v7"&&within(r,job.u)).map(bounds).filter(b=>b.header.some(r=>r.body==="  name: radar-privado"));
    need(upload.length===1&&upload[0].group.i===g.next&&upload[0].group.stamp>summaries[0].stamp,"LOG_UPLOAD_GROUP");
    const u=upload[0];need(within(u.close,job.u),"LOG_UPLOAD_HEADER");
    function one(pattern){let hits=u.output.filter(r=>pattern.test(r.body||""));need(hits.length===1&&within(hits[0],job.u),"LOG_UPLOAD_RECORD");return {row:hits[0],match:pattern.exec(hits[0].body)}}
    let hash=one(/^SHA256 digest of uploaded artifact is ([a-f0-9]{64})$/),fin=one(/^Artifact radar-privado successfully finalized\. Artifact ID ([1-9]\d*)$/),done=one(/^Artifact radar-privado has been successfully uploaded! Final size is ([1-9]\d*) bytes\. Artifact ID is ([1-9]\d*)$/);
    need(hash.row.i<fin.row.i&&fin.row.i<done.row.i&&hash.row.stamp<fin.row.stamp&&fin.row.stamp<done.row.stamp&&fin.match[1]===done.match[2],"LOG_UPLOAD_ORDER");
    let zip={id:Number(done.match[2]),bytes:Number(done.match[1]),sha:hash.match[1],start:utc(job.u.started_at),end:utc(job.u.completed_at)};
    need(pos(zip.id)&&pos(zip.bytes)&&zip.bytes<=128*1024*1024,"LOG_UPLOAD_SIZE");
    let p=v.parse(line.slice(PREFIX.length),2048);
    need(exact(p,["version","type","identity","release","files","artifact"])&&p.version===1&&p.type==="legacy_upload_inputs","LOG_SCHEMA");
    let a=p.identity;v.identity(a,fixture);
    need(a.mode==="FULL"&&["FULL","AUTO"].includes(a.requested)&&a.expires_at===a.cut+86400&&a.sqlite_sha256===null&&a.run_id===run.id&&a.dispatcher===release.dispatcher&&a.dispatcher===run.head_sha&&a.engine===release.engine&&a.policy_sha256===release.basePolicyHash&&utc(job.g.started_at)<=a.cut&&a.cut<=mark.sec&&mark.sec<=now&&now<a.expires_at&&!seenRuns.some(id=>id>=a.run_id),"LOG_IDENTITY");
    need(exact(p.release,["workflow_sha256","launcher_sha256","f5_policy_sha256","f5_git_policy_sha256"])&&p.release.workflow_sha256===release.workflowHash&&p.release.launcher_sha256===release.launcherHash&&p.release.f5_policy_sha256===release.f5PolicyHash&&p.release.f5_git_policy_sha256===release.f5GitPolicyHash,"LOG_RELEASE");
    need(exact(p.files,["manifesto_incremental.json","radar.json"])&&exact(p.artifact,["name","producer_step","upload_step"])&&p.artifact.name==="radar-privado"&&p.artifact.producer_step==="coleta"&&p.artifact.upload_step==="artefato_radar","LOG_FILES");
    for(let [name,cap] of [["manifesto_incremental.json",128*1024],["radar.json",16*1024*1024]]){let m=p.files[name];need(exact(m,["bytes","sha256"])&&pos(m.bytes)&&m.bytes<=cap&&hex(m.sha256,64),"LOG_MEASUREMENT")}
    let manifest=p.files["manifesto_incremental.json"];need(manifest.sha256===a.manifest_sha256,"LOG_MANIFEST");
    // Optional producer statement. Keep V1 legacy parsing and fail closed only here.
    let finance=null;
    try {
      const fm=rows.filter(x=>x.raw.includes("RADAR_FINANCE_ANCHOR_V1")), prefix="RADAR_FINANCE_ANCHOR_V1 ";
      need(fm.length===1&&fm[0].body?.startsWith(prefix)&&fm[0].body.length<=2048&&
        within(fm[0],job.g)&&fm[0].i>mark.i&&fm[0].i<summaries[0].i&&fm[0].stamp>=mark.stamp&&
        fm[0].stamp<summaries[0].stamp,"FINANCE_LOG");
      const q=v.parse(fm[0].body.slice(prefix.length),2048);
      need(exact(q,["version","identity","pre","manifest","member","policy_sha256"])&&q.version===1&&
        v.canon(q.identity)===v.canon(a)&&v.canon(q.manifest)===v.canon(manifest)&&hex(q.pre,40)&&
        hex(q.policy_sha256,64)&&exact(q.member,["bytes","sha256"])&&pos(q.member.bytes)&&
        q.member.bytes<=16*1024*1024&&hex(q.member.sha256,64),"FINANCE_LOG_SCHEMA");
      finance=q;
    }catch(e){/* legacy anchor remains valid */}
    return {evidence:{identity:a,manifest,finance,provenance:"INDEPENDENT_PIN",f5:{authority:{repo:REPO,workflow:WF,engine:a.engine,tree:release.engineTree,dispatcher:a.dispatcher,workflow_sha256:release.workflowHash,launcher_sha256:release.launcherHash,run_id:a.run_id,cut:a.cut,mode:a.mode,scope:a.scope,policy_sha256:release.f5PolicyHash},gitPolicyHash:release.f5GitPolicyHash,legacy:p.files}},zip,jobId:job.id,lineHash:v.digest(line),logHash:v.digest(raw),logBytes:v.utf8(raw).length};
  }
  function bind(attested,normalized){
    let x=normalized["radar-privado"],z=attested.zip;
    need(x&&x.id===z.id&&x.bytes===z.bytes&&x.sha===z.sha&&x.created>=z.start&&x.created<=z.end,"LOG_UPLOAD_BINDING");
  }
  return {jobs,parseLog,bind};
}

function createDispatcherAuthority(v){
  "use strict";
  const allowed=Object.freeze(["carteira/checkpoint.json","carteira/integridade.json","carteira/decisoes-adicionais.json"]);
  const MAX_HOPS=8,MAX_ENTRIES=512;
  const need=(ok,c)=>{if(!ok)throw Error("NA_RELEASE:"+c)},hex=x=>typeof x==="string"&&/^[a-f0-9]{40}$/.test(x),own=(x,k)=>Object.prototype.hasOwnProperty.call(x,k);
  const exact=(o,ks)=>o&&typeof o==="object"&&!Array.isArray(o)&&Object.keys(o).length===ks.length&&ks.every(k=>own(o,k));
  function policy(release){
    need(exact(release,["codeAuthority","engine","engineTree","workflowHash","launcherHash","basePolicyHash","f5PolicyHash","f5GitPolicyHash"]),"AUTHORITY_SCHEMA");
    let p=release.codeAuthority;need(exact(p,["version","baselineCommit","baselineTree"])&&[1,2].includes(p.version)&&hex(p.baselineCommit)&&hex(p.baselineTree),"AUTHORITY_VERSION");
    return Object.freeze({...p});
  }
  function inventory(response,sha){
    need(response&&response.sha===sha&&response.truncated===false&&Array.isArray(response.tree)&&response.tree.length<=MAX_ENTRIES,"TREE_INCOMPLETE");
    const entries=new Map(),children=new Map([["",[]]]);
    for(let e of response.tree){
      need(e&&typeof e.path==="string"&&e.path.length>0&&v.utf8(e.path).length<=512&&!/[\x00-\x1f\x7f\\]/.test(e.path)&&e.path.split("/").every(p=>p&&p!=="."&&p!==".."&&p.toLowerCase()!==".git")&&hex(e.sha)&&!entries.has(e.path),"TREE_ENTRY");
      const dir=e.type==="tree"&&e.mode==="040000";
      need(dir?!own(e,"size"):e.type==="blob"&&["100644","100755"].includes(e.mode)&&Number.isSafeInteger(e.size)&&e.size>=0,"TREE_MODE_TYPE");
      entries.set(e.path,{path:e.path,sha:e.sha,mode:e.mode,type:e.type,...(dir?{}:{size:e.size})});
      if(dir)children.set(e.path,[]);
    }
    for(let e of entries.values()){
      let i=e.path.lastIndexOf("/"),parent=i<0?"":e.path.slice(0,i),name=e.path.slice(i+1);
      need(children.has(parent),"TREE_PARENT");
      children.get(parent).push({name,e,sort:v.utf8(name+(e.type==="tree"?"/":""))});
    }
    const cmp=(a,b)=>{for(let i=0;i<Math.min(a.length,b.length);i++)if(a[i]!==b[i])return a[i]-b[i];return a.length-b.length};
    // Git tree object: ASCII mode, space, UTF-8 name, NUL, 20 raw SHA bytes.
    // Rebuild EVERY directory including root; a missing or injected entry
    // cannot pass merely because the API says truncated:false.
    for(let [path,rows] of children){
      let raw=[];
      for(let {name,e} of rows.sort((a,b)=>cmp(a.sort,b.sort))){
        raw.push(...v.utf8((e.type==="tree"?"40000":e.mode)+" "+name+"\0"));
        for(let i=0;i<40;i+=2)raw.push(parseInt(e.sha.slice(i,i+2),16));
      }
      let oid=v.hash(v.utf8("tree "+raw.length+"\0").concat(raw),true);
      need(oid===(path?entries.get(path).sha:sha),"TREE_OID");
    }
    for(let p of allowed)need(entries.get(p)?.type==="blob"&&entries.get(p)?.mode==="100644","FINANCIAL_PATH_MISSING");
    for(let p of [v.constants.WF,"scripts/coletar-radar.py","carteira/decisao-inicial.json"])need(entries.get(p)?.type==="blob"&&entries.get(p)?.mode==="100644","CODE_PATH_MISSING");
    return entries;
  }
  function equivalence(a,b){
    need(a.size===b.size,"TREE_PATH_SET");let changes=[],ancestors=new Set();
    for(let [p,x] of a){
      let y=b.get(p);need(y&&y.type===x.type&&y.mode===x.mode,"TREE_PATH_MODE");
      if(x.type==="blob"){
        if(x.sha===y.sha)need(x.size===y.size,"TREE_SIZE");
        else{need(allowed.includes(p)&&x.mode==="100644","UNAPPROVED_BLOB");changes.push(p);let parts=p.split("/");parts.pop();while(parts.length){ancestors.add(parts.join("/"));parts.pop()}}
      }
    }
    for(let [p,x] of a)if(x.type==="tree")need((x.sha!==b.get(p).sha)===ancestors.has(p),"UNAPPROVED_SUBTREE");
    return changes.sort();
  }
  async function resolve({get,policy:p,dispatcher}){
    need(hex(dispatcher),"DISPATCHER_SHA");
    if(p.version===2)return resolveDAG({get,policy:p,dispatcher});
    let chain=[],seen=new Set(),sha=dispatcher,first=null,baseline=null;
    // Linear authenticated Git parent chain; reject merges, loops and >8
    // descendant edges. No compare-diff list or portfolio payload is used.
    for(let hop=0;hop<=MAX_HOPS;hop++){
      need(!seen.has(sha),"ANCESTRY_CYCLE");seen.add(sha);
      let c=await get("/git/commits/"+sha);
      need(c&&c.sha===sha&&hex(c.tree?.sha)&&Array.isArray(c.parents)&&c.parents.every(x=>x&&hex(x.sha)),"COMMIT_ID");
      if(!first)first=c;
      chain.push({commit:c.sha,tree:c.tree.sha});
      if(sha===p.baselineCommit){need(c.tree.sha===p.baselineTree,"BASELINE_TREE");baseline=c;break}
      need(hop<MAX_HOPS&&c.parents.length===1,"ANCESTRY_LIMIT_OR_MERGE");sha=c.parents[0].sha;
    }
    need(baseline,"ANCESTRY");
    let a=inventory(await get("/git/trees/"+p.baselineTree+"?recursive=1"),p.baselineTree),b=a;
    if(first.tree.sha!==p.baselineTree)b=inventory(await get("/git/trees/"+first.tree.sha+"?recursive=1"),first.tree.sha);
    let changes=equivalence(a,b);
    const proof={version:1,baselineCommit:p.baselineCommit,baselineTree:p.baselineTree,dispatcher,dispatcherTree:first.tree.sha,hops:chain.length-1,chainSha256:v.digest(v.canon(chain)),inventorySha256:v.digest(v.canon([...b.values()].sort((x,y)=>x.path<y.path?-1:x.path>y.path?1:0))),changedPaths:changes};
    return {proof,workflowBlob:b.get(v.constants.WF).sha,launcherBlob:b.get("scripts/coletar-radar.py").sha};
  }

  // V2 proves ancestry in a DAG, not linear history. Page 2 excludes
  // the changed-files list; no fallback to page 1 or to V1.
  async function resolveDAG({get,policy:p,dispatcher}){
    const path="/compare/"+p.baselineCommit+"..."+dispatcher;
    const url="https://api.github.com/repos/"+v.constants.REPO+path;
    const c=await get(path+"?per_page=1&page=2");
    need(c&&c.url===url&&(!own(c,"truncated")||c.truncated===false)&&(!own(c,"too_large")||c.too_large===false)&&!own(c,"files")&&c.base_commit?.sha===p.baselineCommit&&c.merge_base_commit?.sha===p.baselineCommit,"COMPARE_SCOPE");
    let n=c.ahead_by;
    need(Number.isSafeInteger(n)&&n>=0&&c.behind_by===0&&c.total_commits===n&&((dispatcher===p.baselineCommit&&n===0&&c.status==="identical")||(dispatcher!==p.baselineCommit&&n>0&&c.status==="ahead")),"COMPARE_ANCESTRY");
    need(Array.isArray(c.commits)&&c.commits.length===Math.min(1,Math.max(0,n-1))&&c.commits.every(x=>x&&hex(x.sha)&&x.sha!==p.baselineCommit)&&(n!==2||c.commits[0].sha===dispatcher),"COMPARE_PAGE");
    async function commit(sha){
      let x=await get("/git/commits/"+sha);
      need(x&&x.sha===sha&&hex(x.tree?.sha)&&Array.isArray(x.parents)&&x.parents.every(y=>y&&hex(y.sha))&&new Set(x.parents.map(y=>y.sha)).size===x.parents.length&&!x.parents.some(y=>y.sha===sha),"COMMIT_ID");
      return x;
    }
    const baseline=await commit(p.baselineCommit);
    need(baseline.tree.sha===p.baselineTree,"BASELINE_TREE");
    const head=dispatcher===p.baselineCommit?baseline:await commit(dispatcher);
    if(n===1)need(head.parents.some(x=>x.sha===p.baselineCommit),"COMPARE_SINGLE_COMMIT");
    need(n===0||head.parents.length>0,"COMPARE_HEAD_PARENT");
    const a=inventory(await get("/git/trees/"+p.baselineTree+"?recursive=1"),p.baselineTree);
    const b=head.tree.sha===p.baselineTree?a:inventory(await get("/git/trees/"+head.tree.sha+"?recursive=1"),head.tree.sha);
    const changes=equivalence(a,b);
    const facts={base:p.baselineCommit,head:dispatcher,mergeBase:c.merge_base_commit.sha,status:c.status,aheadBy:n,behindBy:0,totalCommits:c.total_commits,comparePage:2};
    const proof={version:2,ancestry:"GITHUB_COMPARE_DAG",linearHistoryProven:false,baselineCommit:p.baselineCommit,baselineTree:p.baselineTree,dispatcher,dispatcherTree:head.tree.sha,aheadBy:n,mergeBase:c.merge_base_commit.sha,compareSha256:v.digest(v.canon(facts)),inventorySha256:v.digest(v.canon([...b.values()].sort((x,y)=>x.path<y.path?-1:x.path>y.path?1:0))),changedPaths:changes};
    return {proof,workflowBlob:b.get(v.constants.WF).sha,launcherBlob:b.get("scripts/coletar-radar.py").sha};
  }
  return {policy,inventory,equivalence,resolve};
}

function createConnectorConsumer(createVerifier){
  "use strict";
  const v=createVerifier(),policies=createPolicyRecovery(v),artifactMetadata=createArtifactMetadata(v),legacyLog=createLegacyLogReader(v),dispatcherAuthority=createDispatcherAuthority(v),{REPO,WF,REF}=v.constants,AI="Tawfik-Metwally/crypto-radar-ai",ROOT="https://api.github.com/repos/",M=1024*1024;
  const need=(x,c)=>{if(!x)throw Error(c)}, hex=(x,n)=>typeof x==="string"&&x.length===n&&/^[0-9a-f]+$/.test(x), pos=x=>Number.isSafeInteger(x)&&x>0,eq=(a,b)=>v.canon(a)===v.canon(b);
  const own=(o,k)=>Object.prototype.hasOwnProperty.call(o,k);
  // Autonomous execution is a single trusted in-memory session. A public
  // checkpoint is informational, never a bearer credential or resumable state.
  // The host must retain the closure; no serialized/imported state is accepted.
  async function* execute({fetch,fetchFile,fetchJobLogs,readCursor,release,evidence,now,clock,seenRuns,labels,f5Labels=[],fixture=false,integral=null},autonomous){
    need(typeof fetch==="function"&&typeof fetchFile==="function"&&typeof clock==="function"&&release&&Array.isArray(seenRuns)&&seenRuns.every(pos)&&Number.isSafeInteger(now),"NA_ANCORAS_OU_FERRAMENTAS");
    const approvedRelease=release, dynamic=Object.hasOwn(release,"codeAuthority");
    if(integral!==null)need(autonomous&&dynamic&&integral&&(["bootstrapBytes,bootstrapCalls,coreCount,minCut","bootstrapBytes,bootstrapCalls,coreCount,minCut,oracleReserve","bootstrapBytes,bootstrapCalls,coreCount,financePin,minCut","bootstrapBytes,bootstrapCalls,coreCount,financePolicy,minCut"].includes(Object.keys(integral).sort().join(","))&&(!own(integral,"financePin")||fixture)&&(!own(integral,"financePolicy")||!fixture&&hex(integral.financePolicy,64)))&&(!own(integral,"oracleReserve")||fixture&&integral.oracleReserve===true)&&Number.isSafeInteger(integral.coreCount)&&integral.coreCount>0&&integral.coreCount<=Math.min(labels.length,20)&&Number.isSafeInteger(integral.minCut)&&integral.minCut>=0&&Number.isSafeInteger(integral.bootstrapCalls)&&integral.bootstrapCalls>=0&&integral.bootstrapCalls<=14&&Number.isSafeInteger(integral.bootstrapBytes)&&integral.bootstrapBytes>=0&&integral.bootstrapBytes<=8*M,"INTEGRAL_BOOTSTRAP");
    need(!dynamic||autonomous,"NA_RELEASE:AUTONOMOUS_ONLY");
    const codePolicy=dynamic?dispatcherAuthority.policy(approvedRelease):null;
    let authorityProof=null,authorityCalls=0,authorityBytes=0,cursorBytes=0;
    let a=evidence?.identity, start=await clock();
    need(Number.isSafeInteger(start)&&now<=start,"NA_CLOCK");now=start;
    let deadline=start+600;
    if(autonomous){
      need(!evidence&&typeof fetchJobLogs==="function"&&(dynamic||typeof readCursor==="function")&&[release.engine,release.engineTree].every(x=>hex(x,40))&&(dynamic||hex(release.dispatcher,40))&&[release.workflowHash,release.launcherHash,release.basePolicyHash,release.f5PolicyHash,release.f5GitPolicyHash].every(x=>hex(x,64)),"NA_RELEASE_OU_FERRAMENTAS");
    }
    function authority(){
      v.identity(a,fixture);
      need(evidence.provenance==="INDEPENDENT_PIN"&&evidence.manifest&&evidence.manifest.sha256===a.manifest_sha256&&pos(evidence.manifest.bytes)&&evidence.manifest.bytes<=128*1024,"NA_ANCORAS");
      need(release.engine===a.engine&&release.dispatcher===a.dispatcher&&release.basePolicyHash===a.policy_sha256&&hex(release.engineTree,40)&&hex(release.workflowHash,64)&&hex(release.launcherHash,64)&&now>=a.cut&&now<Math.min(a.expires_at,a.cut+86400)&&!seenRuns.some(id=>id>=a.run_id),"NA_RELEASE_OU_REPLAY");
      deadline=Math.min(deadline,a.expires_at,a.cut+86400);
    }
    if(!autonomous){need(a,"NA_ANCORAS_OU_FERRAMENTAS");authority()}
    let metadataCalls=0,codeCalls=0,viewCalls=0,metadataBytes=0,codeBytes=0,logCalls=0,logBytes=0,cursorCalls=0,callCount=integral?.bootstrapCalls||0,byteCount=integral?.bootstrapBytes||0,phaseCalls=0,phaseBytes=0,phase=0,lastClock=start;
    const requestHash=v.digest(v.canon({release:approvedRelease,seenRuns,labels,f5Labels,fixture,...(integral?{integral}:{})}));
    async function ioClock(){if(codePolicy?.version===2){let t=await clock();need(Number.isSafeInteger(t)&&t>=lastClock&&t<deadline,"NA_HOST_DEADLINE");lastClock=t}}
    function chargeCall(){if(autonomous){need(++callCount<=60&&++phaseCalls<=14,"HOST_CALL_BUDGET")}}
    function chargeBytes(n){if(autonomous){need(Number.isSafeInteger(n)&&n>=0&&(byteCount+=n)<=16*M&&(phaseBytes+=n)<=8*M,"HOST_BYTE_BUDGET")}}
    async function guard(){
      if(!autonomous)return;
      let t=await clock();need(Number.isSafeInteger(t)&&t>=lastClock&&t<deadline,"NA_HOST_DEADLINE");lastClock=t;
      need(v.digest(v.canon({release:approvedRelease,seenRuns,labels,f5Labels,fixture,...(integral?{integral}:{})}))===requestHash,"HOST_REQUEST_CHANGED");
      chargeCall();cursorCalls++;let c;
      if(dynamic){
        let response=await fetchFile({repository_full_name:"Tawfik-Metwally/crypto-radar-knowledge",ref:"main",path:"research/DEC276_CURSOR_DIAGNOSTICO.json",encoding:"utf-8"}),b=response?.result;
        need(b&&typeof b.content==="string"&&b.content.length<=128*1024&&b.encoding==="utf-8"&&!b.git_lfs_pointer&&hex(b.sha,40),"HOST_CURSOR_SOURCE");
        let n=v.utf8(b.content).length;chargeBytes(n);cursorBytes+=n;
        need(n<=128*1024&&v.oid(b.content)===b.sha,"HOST_CURSOR_SOURCE");
        let o=JSON.parse(b.content);need(o.version===1&&o.namespace==="DEC276-CONSUMO-REAL-DIAG"&&o.authorization_operational===false,"HOST_CURSOR_SOURCE");c=o.seenRuns;
      }else{c=await readCursor();let n=v.utf8(v.canon(c)).length;chargeBytes(n);cursorBytes+=n}
      need(Array.isArray(c)&&c.every(pos)&&eq(c,seenRuns),"HOST_CURSOR_CHANGED");
      let after=await clock();need(Number.isSafeInteger(after)&&after>=lastClock&&after<deadline,"NA_HOST_DEADLINE");lastClock=after;
      if(a)need(!c.some(id=>id>=a.run_id)&&after>=a.cut&&after<a.expires_at,"NA_RELEASE_OU_REPLAY");
    }
    const integralPhases=[];
    function checkpoint(stage,context){
      if(integral)integralPhases.push({stage,calls:phaseCalls,bytes:phaseBytes});
      const descriptor={version:1,stage,phase:++phase,requestHash,started_at:start,deadline,context,callCount,byteCount,phaseCalls,phaseBytes};
      phaseCalls=0;phaseBytes=0;return {state:"CONTINUE",descriptor,digest:v.digest(v.canon(descriptor)),resumable_only_in_original_session:true};
    }
    await guard();
    async function get(repo,path,budget){need([REPO,AI].includes(repo)&&typeof path==="string"&&path.startsWith("/"),"META_PATH");await ioClock();chargeCall();let r=await fetch({url:ROOT+repo+path});let s=r?.result?.content;need(typeof s==="string"&&s.length<=2*M&&v.utf8(s).length<=2*M,"META_LIMIT_OR_TRUNCATION");let n=v.utf8(s).length;chargeBytes(n);if(budget){need(n<=budget.remaining,"ARTIFACT_METADATA_BUDGET");budget.remaining-=n}metadataCalls++;metadataBytes+=n;return JSON.parse(s)}
    async function blob(repo,ref,path,category){await ioClock();chargeCall();let r=await fetchFile({repository_full_name:repo,path,ref,encoding:"utf-8"});let b=r?.result;need(b&&b.encoding==="utf-8"&&!b.git_lfs_pointer&&hex(b.sha,40)&&typeof b.content==="string"&&b.content.length<=2*M,"NATIVE_BLOB");let limit=category==="code"?128*1024:2*M;need(b.content.length<=limit,"NATIVE_BLOB_SIZE");let size=v.utf8(b.content).length;chargeBytes(size);need(size<=limit&&v.oid(b.content)===b.sha,"NATIVE_BLOB_HASH");if(category==="code"){codeCalls++;codeBytes+=size}else viewCalls++;return {commit:ref,path,oid:b.sha,raw:b.content}}
    const repo=await get(REPO,"/branches?per_page=100").then(async list=>{need(Array.isArray(list)&&list.length<100,"BRANCH_INVENTORY");let matches=list.filter(x=>x.name===REF);need(matches.length===1&&hex(matches[0].commit.sha,40),"NO_CURRENT_VIEW");await ioClock();chargeCall();let info=await fetch({url:ROOT+REPO});let raw=info?.result?.content;need(typeof raw==="string"&&raw.length<=2*M,"REPO_RESPONSE");let n=v.utf8(raw).length;need(n<=2*M,"REPO_RESPONSE");chargeBytes(n);metadataCalls++;metadataBytes+=n;let rep=JSON.parse(raw);need(rep.full_name===REPO&&rep.private===true&&pos(rep.id),"PRIVATE_REPO");let main=null;if(integral){let heads=list.filter(x=>x.name==="main");need(heads.length===1&&hex(heads[0].commit.sha,40),"INTEGRAL_MAIN");main=heads[0].commit.sha}return {rep,oid:matches[0].commit.sha,main}});
    const ref={ref:"refs/heads/"+REF,object:{type:"commit",sha:repo.oid}};
    const gitCommit=await get(REPO,(autonomous?"/git/commits/":"/commits/")+repo.oid);const commit=autonomous?{sha:gitCommit.sha,commit:{tree:gitCommit.tree}}:gitCommit;need(commit.sha===repo.oid&&hex(commit.commit.tree.sha,40),"COMMIT_TREE");
    const tree=await get(REPO,"/git/trees/"+commit.commit.tree.sha+"?recursive=1");need(tree.sha===commit.commit.tree.sha&&tree.truncated===false&&Array.isArray(tree.tree),"TREE_RESPONSE");
    const workflow=await get(REPO,"/actions/workflows/kraken-privado.yml");need(workflow.path===WF&&pos(workflow.id),"WORKFLOW_ID");
    async function latest(){let p=await get(REPO,"/actions/runs?branch=main&event=workflow_dispatch&per_page=10&page=1");need(Number.isSafeInteger(p.total_count)&&p.total_count>0&&Array.isArray(p.workflow_runs)&&p.workflow_runs.length===Math.min(10,p.total_count),"RUN_LIST_INCOMPLETE");let rows=p.workflow_runs;for(let i=0;i<rows.length;i++){let r=rows[i];need(pos(r.id)&&r.head_branch==="main"&&r.event==="workflow_dispatch"&&typeof r.created_at==="string"&&Number.isFinite(Date.parse(r.created_at))&&(i===0||Date.parse(rows[i-1].created_at)>=Date.parse(r.created_at)),"RUN_LIST_ORDER")}let found=rows.filter(r=>r.workflow_id===workflow.id);need(found.length>0&&(a?found[0].id===a.run_id:!seenRuns.some(id=>id>=found[0].id))&&(dynamic&&!authorityProof?hex(found[0].head_sha,40):found[0].head_sha===release.dispatcher)&&found[0].run_attempt===1&&found[0].status==="completed"&&found[0].conclusion==="success"&&(found.length===1||found[0].created_at!==found[1].created_at),"NA_RUN_NOT_CURRENT");return found[0]}
    const listed=await latest(),run=await get(REPO,"/actions/runs/"+listed.id);const runFields=["id","workflow_id","path","head_branch","event","head_sha","run_attempt","status","conclusion","created_at","run_started_at","updated_at"];need(runFields.every(k=>run[k]===listed[k]),"RUN_CHANGED");
    const motor=await get(AI,(autonomous?"/git/commits/":"/commits/")+release.engine);need(motor.sha===release.engine&&(autonomous?motor.tree?.sha:motor.commit.tree.sha)===release.engineTree,"ENGINE_TREE");
    function runRepo(r){return [r.repository,r.head_repository].every(x=>x&&x.full_name===REPO&&x.private===true&&x.id===repo.rep.id)}
    if(dynamic){
      need(runRepo(run)&&runRepo(listed)&&[WF,WF+"@main"].includes(run.path)&&run.workflow_id===workflow.id,"NA_RELEASE:RUN_REPOSITORY");
      const time=s=>typeof s==="string"&&/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$/.test(s)&&Number.isFinite(Date.parse(s))&&new Date(Date.parse(s)).toISOString().replace(".000Z","Z")===s?Date.parse(s)/1000:NaN;
      need(time(run.created_at)<=time(run.run_started_at)&&time(run.run_started_at)<=time(run.updated_at)&&time(run.updated_at)<=lastClock,"NA_RELEASE:RUN_TIME");
      yield checkpoint("DISCOVERY",{run_id:listed.id,dispatcher:run.head_sha,baselineCommit:codePolicy.baselineCommit,baselineTree:codePolicy.baselineTree,view:repo.oid,tree:tree.sha});await guard();
      let beforeCalls=metadataCalls,beforeBytes=metadataBytes;
      try{authorityProof=await dispatcherAuthority.resolve({get:path=>get(REPO,path),policy:codePolicy,dispatcher:run.head_sha})}
      catch(e){if(String(e).includes("HOST_")||String(e).includes("NA_RELEASE:"))throw e;throw Error("NA_RELEASE:AUTHORITY_UNAVAILABLE")}
      authorityCalls=metadataCalls-beforeCalls;authorityBytes=metadataBytes-beforeBytes;
      // Only authenticated run.head_sha may become effective dispatcher.
      // The approved input remains unchanged, and no caller can import proof.
      release=Object.freeze({...approvedRelease,dispatcher:authorityProof.proof.dispatcher});
      yield checkpoint("AUTHORITY",{run_id:listed.id,view:repo.oid,tree:tree.sha,authority:authorityProof.proof});await guard();
    }
    // Pins are supplied by reviewed release authority, not scraped from the view.
    const workflowCode=await blob(REPO,release.dispatcher,WF,"code"),launcherCode=await blob(REPO,release.dispatcher,"scripts/coletar-radar.py","code");need(v.digest(workflowCode.raw)===release.workflowHash&&v.digest(launcherCode.raw)===release.launcherHash&&(!dynamic||workflowCode.oid===authorityProof.workflowBlob&&launcherCode.oid===authorityProof.launcherBlob),"DISPATCHER_HASH");
    policies.pin(policies.linesOf(launcherCode.raw),"ENGINE",release.engine,40);
    let attested=null;
    const context=()=>({run_id:listed.id,dispatcher:release.dispatcher,engine:release.engine,view:repo.oid,tree:tree.sha,runHash:v.digest(v.canon(runFields.map(k=>run[k]))),treeHash:v.digest(v.canon(tree)),...(dynamic?{authority:authorityProof.proof}:{}),...(attested?{job_id:attested.jobId,lineHash:attested.lineHash,logHash:attested.logHash}: {})});
    if(autonomous){
      yield checkpoint("PREFLIGHT",context());await guard();
      const jobs=legacyLog.jobs(await get(REPO,"/actions/runs/"+listed.id+"/jobs?filter=latest&per_page=10&page=1"),run,lastClock);
      await ioClock();chargeCall();logCalls++;
      const response=await fetchJobLogs({repo_full_name:REPO,job_id:jobs.id}),raw=response?.result?.content;
      need(typeof raw==="string"&&raw.length<=2*M,"LOG_RESPONSE");logBytes=v.utf8(raw).length;chargeBytes(logBytes);
      attested=legacyLog.parseLog(raw,jobs,run,release,lastClock,seenRuns,fixture);
      evidence=attested.evidence;a=evidence.identity;authority();await guard();
    }
    if(integral){need(a.mode==="FULL","NA_MODO_PULSE");need(a.cut>=integral.minCut,"NA_CUT_BEFORE_GRANTS")}
    const basePolicy=policies.recover(launcherCode.raw,"TRADER_POLICY",release.basePolicyHash,evidence.policyRaw);
    const anchor={identity:a,manifest:evidence.manifest,policyRaw:basePolicy,engineTree:release.engineTree,workflowHash:release.workflowHash,launcherHash:release.launcherHash,provenance:"INDEPENDENT_PIN",latestRunId:listed.id};
    if(evidence.f5){try{let f=evidence.f5;need(f.authority.policy_sha256===release.f5PolicyHash&&f.gitPolicyHash===release.f5GitPolicyHash,"F5_RELEASE");let policyRaw=policies.recover(launcherCode.raw,"F5_POLICY",release.f5PolicyHash,f.policyRaw),gitPolicyRaw=policies.recover(launcherCode.raw,"F5_GIT_POLICY",release.f5GitPolicyHash,f.gitPolicyRaw);anchor.f5={...f,policyRaw,gitPolicyRaw}}catch(e){/* base remains eligible; F5 stays NA */}}
    const getArtifacts=(path,budget)=>get(REPO,path,budget);
    const initialArtifacts=await artifactMetadata.read(getArtifacts,a.run_id,codePolicy?.version===2);
    const artifactContext={repo:repo.rep,workflow,run};
    const initialNorm=artifactMetadata.validate(a,artifactContext,initialArtifacts,now);if(autonomous){legacyLog.bind(attested,initialNorm);yield checkpoint("ANCHORS",{...context(),artifactHash:v.digest(v.canon(initialNorm))});await guard()}
    const {list,details}=initialArtifacts;
    if(initialArtifacts.bad.includes("fase5-privado"))delete anchor.f5;
    const verifyOptions={anchor,meta:{repo:repo.rep,ref,commit,tree,workflow,run,list,details},now,labels,f5Labels,fixture,seenRuns,financePin:integral?.financePin??null,
      financeOfficial:!fixture&&integral?.financePolicy&&evidence.finance?.policy_sha256===integral.financePolicy?
        evidence.finance:null};
    const readView=(c,p)=>{need(c===repo.oid,"IMMUTABLE_COMMIT");return blob(REPO,c,p,"view")};
    // For the opt-in synthetic oracle only, reserve the complete FINAL
    // call path (two cursor guards, run list, repo pages, latest and ref).
    // A final list growing beyond the authenticated initial page bound
    // must fail closed, never return a truncated success.
    const finalPageBound=integral?.oracleReserve||integral?.financePolicy?initialArtifacts.pages:null;
    const finalReserve=finalPageBound===null?14:finalPageBound+5;
    need(finalReserve<=14,"FINAL_RESERVE");
    let result;
    if(!integral)result=await v.verify({...verifyOptions,readBlob:readView});
    else {
      // Reserve an entire final phase and one guard for a possible second
      // selected phase. No increased call/byte/time cap or imported state.
      const readBudget={calls:Math.min(26-phaseCalls,60-callCount-finalReserve-1),bytes:Math.min(4*M,16*M-byteCount-8*M),coreLabels:labels.slice(0,integral.coreCount)};
      need(readBudget.calls>=3&&readBudget.bytes>0,"HOST_CALL_BUDGET");
      let paused=null,signal,notify,split=false;
      signal=new Promise(resolve=>{notify=resolve});
      let task=v.verify({...verifyOptions,readBudget,readBlob:async(c,p)=>{
        let e=tree.tree.find(x=>x.path===p);need(e&&Number.isSafeInteger(e.size),"INTEGRAL_READ_PATH");
        if(phaseCalls>=14||phaseBytes+e.size>8*M){
          need(!split&&!paused,"HOST_CALL_BUDGET");split=true;
          await new Promise((resolve,reject)=>{paused={resolve,reject};notify({pause:true})});
        }
        return readView(c,p)
      }}).then(value=>({value}),error=>({error}));
      try{
        let step=await Promise.race([task,signal]);
        if(step.pause){
          yield checkpoint("SELECTED_BATCH",context());await guard();
          const resume=paused;paused=null;resume.resolve();step=await task;
        }
        if(step.error)throw step.error;result=step.value;
      }finally{if(paused)paused.reject(Error("HOST_ABORTED"))}
    }
    if(autonomous){yield checkpoint("SELECTED",{...context(),resultJsonHash:v.digest(JSON.stringify(result)),reads:result.reads.length});await guard()}
    const finalArtifacts=await artifactMetadata.read(getArtifacts,a.run_id,codePolicy?.version===2,finalPageBound);
    const finalRun=await latest();need(runFields.every(k=>finalRun[k]===listed[k])&&(!dynamic||runRepo(finalRun)),"RUN_CHANGED_AFTER_READ");let finalBranches=await get(REPO,"/branches?per_page=100");need(Array.isArray(finalBranches)&&finalBranches.length<100&&finalBranches.filter(x=>x.name===REF&&x.commit.sha===repo.oid).length===1,"VIEW_CHANGED_AFTER_READ");
    let finalMain=null;if(integral){let heads=finalBranches.filter(x=>x.name==="main");need(heads.length===1&&hex(heads[0].commit.sha,40),"INTEGRAL_MAIN");finalMain=heads[0].commit.sha}
    let end=await clock();need(Number.isSafeInteger(end)&&end>=now&&end<result.valid_until&&Object.values(result.sections).every(row=>row.state!=="DISPONIVEL"||end<row.valid_until),"NA_EXPIRED_DURING_READ");
    const finalNorm=artifactMetadata.stable(a,artifactContext,initialArtifacts,finalArtifacts,end);if(autonomous){need(end>=lastClock&&end<deadline,"NA_HOST_DEADLINE");legacyLog.bind(attested,finalNorm);await guard();end=lastClock;need(end<result.valid_until&&Object.values(result.sections).every(row=>row.state!=="DISPONIVEL"||end<row.valid_until),"NA_EXPIRED_DURING_READ");artifactMetadata.stable(a,artifactContext,initialArtifacts,finalArtifacts,end)}
    const {f5_valid_until,...output}=result;
    if(["PASS_FIXTURE_TRANSPORT","PASS_OFFICIAL_TRANSPORT"].includes(output.finance?.state)&&end>=output.finance.valid_until)
      output.finance={state:"NA",reason:"NA_FINANCE_EXPIRED"};
    if(output.fase5.state==="DISPONIVEL"){
      try{artifactMetadata.stable(a,artifactContext,initialArtifacts,finalArtifacts,end,true)}
      catch(e){output.fase5={state:"NA",reason:"NA_VINCULO_INVALIDO"}}
    }
    if(output.fase5.state==="DISPONIVEL"&&(!Number.isSafeInteger(f5_valid_until)||end>=f5_valid_until))output.fase5={state:"NA",reason:"NA_VINCULO_INVALIDO"};
    return {...output,...(integral?{financial_head:{initial:repo.main,final:finalMain,stable:repo.main===finalMain},reconciled_at:end,...(fixture?{oracle_context:{scope:a.scope,repo:a.repo,workflow:a.workflow,branch:a.branch,run_id:a.run_id,attempt:a.attempt,cut:a.cut,expires_at:a.expires_at,mode:a.mode,requested:a.requested,portfolio_head:a.portfolio_head,view:repo.oid,view_tree:tree.sha,engine:a.engine,engine_tree:release.engineTree,dispatcher:a.dispatcher,dispatcher_tree:authorityProof.proof.dispatcherTree,baseline_commit:authorityProof.proof.baselineCommit,baseline_tree:authorityProof.proof.baselineTree,policy_sha256:a.policy_sha256,manifest_sha256:a.manifest_sha256,workflow_sha256:release.workflowHash,launcher_sha256:release.launcherHash,artifact:finalNorm["radar-privado"],financial_head:{initial:repo.main,final:finalMain,stable:repo.main===finalMain}}}: {})}:{}),transport:{...(integral?{bootstrapCalls:integral.bootstrapCalls,bootstrapBytes:integral.bootstrapBytes,...(integral.oracleReserve?{oracleFinalReserve:finalReserve,oracleFinalPageBound:finalPageBound}:{}),integralPhases:[{stage:"BOOTSTRAP",calls:integral.bootstrapCalls,bytes:integral.bootstrapBytes},...integralPhases,{stage:"FINAL",calls:phaseCalls,bytes:phaseBytes}]}:{}),metadataCalls,metadataBytes,codeCalls,viewCalls,artifactRepoPages:initialArtifacts.pages+finalArtifacts.pages,artifactMetadataBytes:initialArtifacts.bytes+finalArtifacts.bytes,...(autonomous?{codeBytes,logCalls,logBytes,cursorCalls,callCount,byteCount,phases:phase+1,finalPhaseCalls:phaseCalls,finalPhaseBytes:phaseBytes,...(dynamic?{authorityCalls,authorityBytes,cursorBytes}: {})}: {})},cursor_write_performed:false,cursor_requires_independent_persistence:true,...(dynamic?{dispatcher_authority:authorityProof.proof}:{}),...(autonomous?{legacy_anchor:{source:"AUTHENTICATED_JOB_LOG",job_id:attested.jobId,line_sha256:attested.lineHash,log_sha256:attested.logHash,proof_zip_members:false}}:{})};
  }
  async function consume(options){const gen=execute(options,false),out=await gen.next();need(out.done,"HOST_UNEXPECTED_PHASE");return out.value}
  function startAutonomous(options){
    // Snapshot request data (not capabilities). No imported checkpoint API.
    const request={...options,release:JSON.parse(JSON.stringify(options.release)),seenRuns:[...options.seenRuns],labels:[...options.labels],f5Labels:[...(options.f5Labels||[])],...(options.integral?{integral:JSON.parse(JSON.stringify(options.integral))}:{})};
    const gen=execute(request,true);let running=false,closed=false;
    return Object.freeze({
      async advance(...args){
        if(args.length||running||closed){closed=true;throw Error("HOST_CONTINUATION_INVALID")}
        running=true;try{const r=await gen.next();need(!closed,"HOST_CONTINUATION_INVALID");if(r.done)closed=true;return r.value}catch(e){closed=true;throw e}finally{running=false}
      },
      async abort(){closed=true;if(!running)await gen.return();return {state:"NA",reason:"HOST_ABORTED"}}
    });
  }
  async function runAutonomous(options){
    const session=startAutonomous(options);
    try{
      for(let i=0;i<(options.integral?7:6);i++){
        let out=await session.advance();
        if(out.state!=="CONTINUE")return out;
      }
      throw Error("HOST_PHASE_LIMIT");
    }catch(e){await session.abort();throw e}
  }
  return {consume,startAutonomous,runAutonomous};
}
