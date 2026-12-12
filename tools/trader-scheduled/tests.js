async function runTests(createVerifier,createConnectorConsumer,exportFixtures=false,only=null,financialCorpus=null,oracleBundle=null){
 const v=createVerifier(),{REPO,WF,REF}=v.constants,cut=1893456000,now=cut+120,commit="a".repeat(40),tree="b".repeat(40),dispatcher="c".repeat(40),engine="d".repeat(40),h="e".repeat(64);

 // Python 3.13.5 stdlib zlib vectors, invented mk() policy only.
 const compressedVectors={"stored":"eAEBfQGC/nsiZ3JhbnRzIjpbeyJldmlkZW5jZSI6ImVlZWVlZWVlZWVlZWVlZWVlZWVlZWVlZWVlZWVlZWVlZWVlZWVlZWVlZWVlZWVlZWVlZWVlZWVlZWVlZWVlZWUiLCJmcm9tX3MiOjE4OTM0NTU5MDAsInBhdGgiOlsibWVyY2Fkb3MiLCJCSVRTVEFNUDpCVENVU0QiLCJwZXJpb2RvcyIsIjRoIiwicnNpMTQiXSwicmlnaHRzIjp7ImFpX2FuYWx5c2lzIjp0cnVlLCJkZXJpdmVkX2V4cG9ydCI6dHJ1ZSwiZ2l0X3N0b3JhZ2UiOnRydWUsInJldXNlIjpmYWxzZX0sInNvdXJjZSI6InJhZGFyLmpzb24iLCJ1bnRpbF9zIjoxODkzNDU5NjAwfV0sInB1cnBvc2UiOiJUUkFERVJfUEVTU09BTF9OQU9fQ09NRVJDSUFMIiwic2NvcGUiOiJTSU5URVRJQ09fVEVTVEUiLCJ2ZXJzaW9uIjoxfWrLfto=","fixed":"eAGrVkovSswrKVayiq5WSi3LTEnNS05VslJKpRAo6SilFeXnxgMNNrSwNDYxNbU0MNBRKkgsyQBapZSbWpScmJJfDFTm5BkSHOLoG2DlFOIcGuwCFClILcrMh0iaZACJouJMQxOlWCAjMz0D5NRqpcTM+MS8xJzK4kwgt6SoNFVHKQWoqyw1JT61oiC/qAQmmp5ZEl9ckl+UmJ4KEypKLS0GctISc4pTa3WUivNLi8BeLkpMSSzSyyrOzwPaWZpXkpmDcL2lmYFBLdAFBaVFBfkg3UohQY4urkHxAa7Bwf6OPvF+jv7xzv6+rkHOno4+QP3FyfkFIGXBnn4hriGezv7xIa7BIa5AmbJUoH+AdlgZ1gIAast+2g==","dynamic":"eNqlT8FqhEAM/ZecpSh1S/Xmuh6E3XXR6amUYdCszuI6khmlRfz3xpalH9AcQvKSl/eyQEtqcBbi9wVw1g0ONUIM+M8AD65k7pIPB6/Rc7jbRb7vwahcx1JwR6pVYyyv7XNRieR0ifcifasOjIxI2vwOw44TWR2E8MGFbrvN6gJKSzWo/stqbh1N6EHDrBkbiZ+jIfdAW+2kdYZUiw+IcLLcXFVvcfXAmol+XibVKHq6WTOw5jQ43f+5j158f2UH40Sj2dggyuSQlfKSVVWRHOU5KWRanLIyzZMj821txm2tys8iE3laSJFVIuPJjPwPa8TB+g1qy37a"};
 const declaration=(name,raw,compressed=false)=>name+(compressed?" = inflate(b64decode(":" = (")+"\n"+(raw.match(/.{1,96}/g)||[]).map(chunk=>"    b'"+chunk+"'").join("\n")+"\n"+(compressed?"))":")")+"\n";
 const baseBlock=()=>declaration("TRADER_POLICY",compressedVectors.dynamic,true);
 const mk=()=>{const a={repo:REPO,workflow:WF,branch:"main",run_id:101,attempt:1,engine,dispatcher,cut,expires_at:cut+86400,mode:"FULL",requested:"AUTO",scope:"SINTETICO_TESTE",manifest_sha256:h,policy_sha256:"",portfolio_head:"f".repeat(40),sqlite_sha256:null};let path=["mercados","BITSTAMP:BTCUSD","periodos","4h","rsi14"],label="market/BITSTAMP:BTCUSD/4h",policy={version:1,scope:a.scope,purpose:"TRADER_PESSOAL_NAO_COMERCIAL",grants:[{source:"radar.json",path,from_s:cut-100,until_s:cut+3600,rights:{git_storage:true,ai_analysis:true,derived_export:true,reuse:false},evidence:h}]};let pr=v.canon(policy);a.policy_sha256=v.digest(pr);let repo={full_name:REPO,private:true,id:10},time=n=>new Date(n*1000).toISOString().replace(".000Z","Z"),run={id:101,workflow_id:5,path:WF,head_branch:"main",event:"workflow_dispatch",status:"completed",conclusion:"success",run_attempt:1,head_sha:dispatcher,repository:repo,head_repository:repo,created_at:time(cut-10),run_started_at:time(cut-5),updated_at:time(cut+100)},art={id:102,name:"radar-privado",size_in_bytes:123,expired:false,digest:"sha256:"+h,created_at:time(cut+60),expires_at:time(cut+86400),workflow_run:{id:101,repository_id:10,head_repository_id:10,head_branch:"main",head_sha:dispatcher}},meta={repo,ref:{ref:"refs/heads/"+REF,object:{sha:commit,type:"commit"}},commit:{sha:commit,commit:{tree:{sha:tree}}},tree:{sha:tree,truncated:false,tree:[]},workflow:{id:5,path:WF},run,list:{total_count:1,artifacts:[art]},details:{102:art}},anchor={identity:a,manifest:{sha256:h,bytes:100},policyRaw:pr,engineTree:tree,workflowHash:h,launcherHash:h,provenance:"INDEPENDENT_PIN",latestRunId:101};let value={rsi14:42},cat=v.catalog("FULL"),sections=Object.fromEntries(Object.entries(cat).map(([k,p])=>[k,{source:p[0],path:p.slice(1),state:"NA",reason:"NA_DIREITO_PENDENTE"}])),files={},over={version:1,identity:a,authorization_operational:false,producer_status:"PROVISORIO",valid_until:cut+3600,coverage:{section:"report/cobertura",state:"NA",reason:"NA_DIREITO_PENDENTE"},context:{estado:"INDISPONIVEL"},families:{},limitations:["SEM_AUTORIZACAO_OPERACIONAL"],detailed_index:"index.json",page_pattern:"parts/NNNNN.json"},part="parts/00000.json";files["overview.json"]=v.canon(over);files[part]=v.canon({items:[{section:label,path:["rsi14"],value:42}]});files["parts/00001.json"]=v.canon({items:[]});sections[label]={source:"radar.json",path:cat[label].slice(1),state:"DISPONIVEL",reason:null,origin_cut:cut,valid_until:cut+3600,reused:false,projection:"PARCIAL",value:v.measure(v.canon(value)),parts:[{file:part,item:0,path:["rsi14"]}]};let index={version:1,scope:a.scope,identity:a,authorization_operational:false,producer_status:"PROVISORIO",valid_until:cut+3600,legacy_manifest:{sha256:h,bytes:100},coverage:over.coverage,modules:{},limitations:over.limitations,overview:v.measure(files["overview.json"]),files:Object.fromEntries([part,"parts/00001.json"].map(p=>[p,v.measure(files[p])])),sections,context:{estado:"INDISPONIVEL"}};let receipt={version:1,status:"PROVISORIO",identity:a,index:null,overview:index.overview,artifacts:v.artifacts(a,meta,now),valid_until:cut+3600};function seal(){files["index.json"]=v.canon(index);receipt.index=v.measure(files["index.json"]);files["recibo_transporte.json"]=v.canon(receipt);meta.tree.tree=[...(Object.keys(files).some(p=>p.startsWith("parts/"))?[{path:"parts",type:"tree",mode:"040000",sha:tree}]:[]),...Object.entries(files).map(([path,raw])=>({path,type:"blob",mode:"100644",sha:v.oid(raw),size:v.measure(raw).bytes}))];if(Object.keys(files).some(x=>x.startsWith("f5/")))meta.tree.tree.push({path:"f5",type:"tree",mode:"040000",sha:tree},{path:"f5/series",type:"tree",mode:"040000",sha:tree})}
 function readBlob(c,p){return {commit:c,path:p,oid:v.oid(files[p]),raw:files[p]}}seal();return {anchor,meta,now,seenRuns:[],labels:[label,"report/cobertura"],readBlob,fixture:true,files,index,receipt,seal,part,label}}
 let results=[],fixtures=[];function capture(name,x,o){if(exportFixtures)fixtures.push(JSON.parse(JSON.stringify({name,anchor:x.anchor,meta:x.meta,now:x.now,labels:x.labels,f5Labels:x.f5Labels||[],files:x.files,expected:o.sections,expectedF5:o.fase5,reads:o.reads})));}async function test(name,fn){if(only&&!only.includes(name))return;try{await fn();results.push({name,pass:true})}catch(e){results.push({name,pass:false,error:String(e)})}}const yes=x=>{if(!x)throw Error("assert")},reject=async fn=>{let failed=false;try{await fn()}catch(e){failed=true}yes(failed)};
 await test("hash vectors",async()=>{yes(v.selfCheck());yes(v.digest("")==="e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855");yes(v.oid("hello\n")==="ce013625030ba8dba906f756967f9e9ca394464a")});
 await test("canonical types and Unicode",async()=>{let s='{"a":1.0,"b":1e-05,"c":"á😀","z":-0.0}';yes(v.canon(v.parse(s,128))===s);await reject(()=>v.parse('{"a":1,"a":2}',128));await reject(()=>v.parse('{"a":1e-5}',128));await reject(()=>v.parse('{"a":9007199254740993}',128));await reject(()=>v.parse('{"z":1,"a":2}',128))});
 await test("FULL/AUTO selective",async()=>{let x=mk(),o=await v.verify(x);yes(o.sections[x.label].data.rsi14===42&&o.sections["report/cobertura"].state==="NA"&&o.authorization_operational===false&&o.reads.length===4&&!o.reads.includes("parts/00001.json"));results.push({measure:o.bytes,reads:o.reads});capture("V1_AUTO_FULL",x,o)});
 await test("tamper/truncated",async()=>{let x=mk();x.files[x.part]=x.files[x.part].slice(0,-1);await reject(()=>v.verify(x))});
 await test("invalid run",async()=>{let x=mk();x.meta.run.run_attempt=2;await reject(()=>v.verify(x))});
 await test("expiry/replay",async()=>{let x=mk();x.now=cut+86400;await reject(()=>v.verify(x));x=mk();x.seenRuns=[101];await reject(()=>v.verify(x))});
 await test("extra/path/truncated tree",async()=>{let x=mk();x.meta.tree.tree.push({path:"../bad",type:"blob",mode:"100644",sha:tree,size:1});await reject(()=>v.verify(x));x=mk();x.meta.tree.truncated=true;await reject(()=>v.verify(x))});
 await test("identity/grant",async()=>{let x=mk();x.anchor.identity.dispatcher="0".repeat(40);await reject(()=>v.verify(x));x=mk();let p=JSON.parse(x.anchor.policyRaw);p.grants[0].path.push("unexpected");x.anchor.policyRaw=v.canon(p);x.anchor.identity.policy_sha256=v.digest(x.anchor.policyRaw);x.seal();await reject(()=>v.verify(x))});
 await test("malformed V2 isolated",async()=>{let x=mk();x.receipt.version=2;x.receipt.fase5={};x.seal();let o=await v.verify(x);yes(o.sections[x.label].data.rsi14===42&&o.fase5.reason==="NA_VINCULO_INVALIDO")});
 await test("reconstruct",async()=>{yes(v.canon(v.restored([[["b",1],2],[["b",0],1],[["a"],3]]))==='{"a":3,"b":[1,2]}');await reject(()=>v.restored([[[1],1]]));await reject(()=>v.restored([[[],1],[[],2]]))});
 
 await test("V2 F5 positive and extension-only failure",async()=>{
  let x=mk(),a=x.anchor.identity,art={...x.meta.list.artifacts[0],id:103,name:"fase5-privado"};
  x.meta.list.artifacts.push(art);x.meta.list.total_count++;x.meta.details[103]=art;
  let id=v.series[0],label=v.fLabels[0],path=v.seriesPath(0),decision=cut+20,side=decision+86400,until=cut+3600;
  let fGrant={identity:id,from_s:cut-20000,until_s:until,decision_sha256:h,rights:{calculation:true,derived:true,private_export:true,ai:true,textual:false,quality:true,reuse:false}};
  let gGrant={identity:id,from_s:cut-20000,until_s:until,evidence:h,rights:{git_storage:true,ai_analysis:true,derived_export:true,reuse:false}};
  let fPolicy=v.canon({version:1,scope:a.scope,purpose:"ANALISE_PESSOAL_NAO_COMERCIAL",grants:[fGrant]});
  let gPolicy=v.canon({version:1,scope:a.scope,purpose:"TRADER_F5_PESSOAL_NAO_COMERCIAL",grants:[gGrant]});
  let auth={repo:REPO,workflow:WF,engine,tree,dispatcher,workflow_sha256:h,launcher_sha256:h,run_id:a.run_id,cut,mode:a.mode,scope:a.scope,policy_sha256:v.digest(fPolicy)};
  let legacy={"manifesto_incremental.json":{sha256:h,bytes:100},"radar.json":{sha256:h,bytes:200}};
  let gitHash=v.digest(gPolicy),dig={f5_policy_sha256:auth.policy_sha256,git_policy_sha256:gitHash};
  x.anchor.f5={authority:auth,policyRaw:fPolicy,gitPolicyRaw:gPolicy,gitPolicyHash:gitHash,legacy};
  let last=v.boundary(cut,id.period),units={di_mais:"percentual",di_menos:"percentual",dx:"pontos",adx:"pontos",adx_delta3:"pontos",bb_media:"preco",bb_sigma:"preco",bb_superior:"preco",bb_inferior:"preco",bb_largura_pct:"percentual",bb_percent_b:"razao",bb_percentil_largura:"percentil",atr:"preco",natr:"percentual"};
  let value={estado:"AVALIADO",identity:id,known_at_s:decision,valid_until_s:until,first_s:last-14400,last_s:last,count:1,input_sha256:h,decision_sha256:h,l1:{metodologia:"v1",campos:Object.fromEntries(Object.entries(units).map(([k,u])=>[k,{estado:"CALCULADO",unidade:u,valor:1,known_at_s:decision}]))},l6:{estado:"NA",motivo:"NA_DIREITO_PENDENTE"}};
  x.files[path]=v.canon(value);let rows=Object.fromEntries(v.fLabels.map(k=>[k,{state:"NA",reason:"NA_DIREITO_PENDENTE"}]));
  rows[label]={state:"DISPONIVEL",path,measurement:v.measure(x.files[path]),known_at_s:decision,valid_until:until};
  let d={version:1,status:"PROVISORIO",authorization_operational:false,identity:auth,legacy,local_original:{payload:{sha256:h,bytes:100},manifest:{sha256:h,bytes:100}},decision_s:decision,sidecar_until:side,valid_until:until,sections:rows,quality:{state:"NA",reason:"NA_DIREITO_PENDENTE"},...dig};
  x.files["f5/index.json"]=v.canon(d);x.receipt.version=2;x.receipt.fase5={index:v.measure(x.files["f5/index.json"]),artifact:v.artifacts(a,x.meta,now,true)["fase5-privado"],valid_until:until,...dig};x.f5Labels=[label,"quality"];x.seal();
  let o=await v.verify(x);yes(o.fase5.state==="DISPONIVEL"&&o.fase5.sections[label].data.l1.campos.adx.valor===1&&o.fase5.sections.quality.state==="NA"&&o.reads.length===6);
  results.push({f5_measure:o.bytes,reads:o.reads});capture("V2_PARTIAL_FULL",x,o);
  x.meta.details[103]={...art,digest:"sha256:"+"0".repeat(64)};o=await v.verify(x);yes(o.sections[x.label].data.rsi14===42&&o.fase5.reason==="NA_VINCULO_INVALIDO");
  x.meta.details[103]=art;x.files[path]=x.files[path].slice(0,-1);o=await v.verify(x);yes(o.fase5.reason==="NA_VINCULO_INVALIDO"&&o.sections[x.label].data.rsi14===42);
 });

 await test("native connector adapter with authenticated response shapes (synthetic)",async()=>{
  let x=mk(),a=x.anchor.identity,release={engine,dispatcher,engineTree:tree,basePolicyHash:a.policy_sha256};
  const workflowCode="synthetic workflow only\n";let launcherCode='ENGINE = "'+engine+'"\nTRADER_POLICY_SHA256 = "'+a.policy_sha256+'"\n'+baseBlock();
  release.workflowHash=v.digest(workflowCode);release.launcherHash=v.digest(launcherCode);
  const root="https://api.github.com/repos/"+REPO,ai="https://api.github.com/repos/Tawfik-Metwally/crypto-radar-ai";
  const routes={[root]:x.meta.repo,[root+"/branches?per_page=100"]:[{name:REF,commit:{sha:commit}}],[root+"/commits/"+commit]:x.meta.commit,[root+"/git/trees/"+tree+"?recursive=1"]:x.meta.tree,[root+"/actions/workflows/kraken-privado.yml"]:x.meta.workflow,[root+"/actions/runs?branch=main&event=workflow_dispatch&per_page=10&page=1"]:{total_count:1,workflow_runs:[x.meta.run]},[root+"/actions/runs/101"]:x.meta.run,[ai+"/commits/"+engine]:{sha:engine,commit:{tree:{sha:tree}}},[root+"/actions/runs/101/artifacts?per_page=10&page=1"]:x.meta.list,[root+"/actions/artifacts?per_page=10&page=1"]:{total_count:1,artifacts:[x.meta.details[102]]}};
  let calls=[],fetch=async({url})=>{calls.push(url);if(!Object.hasOwn(routes,url))throw Error("unexpected route");return {result:{content:JSON.stringify(routes[url])}}};
  let fetchFile=async({repository_full_name,path,ref,encoding})=>{yes(repository_full_name===REPO&&encoding==="utf-8");calls.push(path);let raw;if(ref===dispatcher&&path===WF)raw=workflowCode;else if(ref===dispatcher&&path==="scripts/coletar-radar.py")raw=launcherCode;else if(ref===commit&&Object.hasOwn(x.files,path))raw=x.files[path];else throw Error("unexpected blob");return {result:{content:raw,sha:v.oid(raw),encoding:"utf-8"}}};
  const {policyRaw:external,...evidence}=x.anchor;const args={fetch,fetchFile,release,evidence,now,clock:()=>now,seenRuns:[],labels:x.labels,fixture:true};
  let o=await createConnectorConsumer(createVerifier).consume(args);yes(o.sections[x.label].data.rsi14===42&&o.transport.viewCalls===4&&o.transport.codeCalls===2&&!calls.includes("parts/00001.json")&&o.authorization_operational===false);
  results.push({native:o.transport,viewBytes:o.bytes});
  let compatible=await createConnectorConsumer(createVerifier).consume({...args,evidence:{...evidence,policyRaw:external}});yes(v.canon(compatible.sections)===v.canon(o.sections));
  await reject(()=>createConnectorConsumer(createVerifier).consume({...args,evidence:{...evidence,policyRaw:external+" "}}));
  let original=launcherCode;launcherCode=original+baseBlock();release.launcherHash=v.digest(launcherCode);await reject(()=>createConnectorConsumer(createVerifier).consume(args));
  launcherCode=original.replace("inflate(b64decode(","eval(b64decode(");release.launcherHash=v.digest(launcherCode);await reject(()=>createConnectorConsumer(createVerifier).consume(args));
  launcherCode=original+"# tamper\n";release.launcherHash=v.digest(original);await reject(()=>createConnectorConsumer(createVerifier).consume(args));launcherCode=original;
  let prior=calls.length;await reject(()=>createConnectorConsumer(createVerifier).consume({...args,evidence:null}));yes(calls.length===prior);
  routes[root+"/actions/runs?branch=main&event=workflow_dispatch&per_page=10&page=1"]={total_count:1,workflow_runs:[{...x.meta.run,id:104}]};await reject(()=>createConnectorConsumer(createVerifier).consume(args));
 });
 
 await test("Python binary64 canonical corpus",async()=>{
  let x=0x12345678,values=[0,-0,1,-1,1e-4,1e-5,1e15,1e16,1.2345678901234567,5e-324,1.7976931348623157e308],dv=new DataView(new ArrayBuffer(8));
  for(let i=0;i<512;i++){x=(Math.imul(1664525,x)+1013904223)>>>0;dv.setUint32(0,x);x=(Math.imul(1664525,x)+1013904223)>>>0;dv.setUint32(4,x);let n=dv.getFloat64(0);if(Number.isFinite(n))values.push(n)}
  let raw='{"v":['+values.map(v.floatRepr).join(",")+']}';yes(values.length===523&&v.measure(raw).bytes===12081&&v.digest(raw)==="5689938fdc878a3ea50b1c9cf3148a9f73a9ab3dd9a2dc31f36a671d5451e3f5"&&v.canon(v.parse(raw,20000))===raw);
 });
 await test("FULL and PULSE F5 Q1, selective and extra-path isolation",async()=>{
  for(let mode of ["FULL","PULSE"]){
   let x=mk(),a=x.anchor.identity,decision=cut+20,side=decision+86400,until=cut+3600;
   if(mode==="PULSE"){
    a.mode=mode;a.requested="AUTO";
    let cat=v.catalog(mode);x.index.sections=Object.fromEntries(Object.entries(cat).map(([k,p])=>[k,{source:p[0],path:p.slice(1),state:"NA",reason:"NA_DIREITO_PENDENTE"}]));
    x.index.files={};delete x.files[x.part];delete x.files["parts/00001.json"];
    x.index.coverage={section:"technical/cobertura",state:"NA",reason:"NA_DIREITO_PENDENTE"};
    let dt=new Date((cut+7200)*1000).toISOString().replace(".000Z","Z");
    x.index.context={estado:"REFERENCIA_FULL",referencia_utc:new Date((cut-3600)*1000).toISOString().replace(".000Z","Z"),expira_em_utc:dt,artefato_origem:{id:99,sha256:h,expira_em_utc:dt},origem:{run_id:99,motor_sha:engine,workflow_sha:dispatcher,radar_sha256:h},sha256:h};
    let o=JSON.parse(x.files["overview.json"]);o.identity=a;o.context=x.index.context;o.coverage=x.index.coverage;x.files["overview.json"]=v.canon(o);x.index.overview=v.measure(x.files["overview.json"]);x.receipt.overview=x.index.overview;x.labels=["technical/cobertura"];
   }else{a.requested="FULL";let o=JSON.parse(x.files["overview.json"]);o.identity=a;x.files["overview.json"]=v.canon(o);x.index.overview=v.measure(x.files["overview.json"]);x.receipt.overview=x.index.overview}
   let ids=v.series.map((id,i)=>({id,i})).filter(({id})=>id.period==="4h"||mode==="FULL"&&id.period==="1d"),all=v.series.filter(id=>["4h","1d"].includes(id.period));
   let fPolicy=v.canon({version:1,scope:a.scope,purpose:"ANALISE_PESSOAL_NAO_COMERCIAL",grants:all.map(identity=>({identity,from_s:cut-2*86400,until_s:until,decision_sha256:h,rights:{calculation:true,derived:true,private_export:true,ai:true,textual:false,quality:true,reuse:false}}))});
   let gPolicy=v.canon({version:1,scope:a.scope,purpose:"TRADER_F5_PESSOAL_NAO_COMERCIAL",grants:all.map(identity=>({identity,from_s:cut-2*86400,until_s:until,evidence:h,rights:{git_storage:true,ai_analysis:true,derived_export:true,reuse:false}}))});
   let auth={repo:REPO,workflow:WF,engine,tree,dispatcher,workflow_sha256:h,launcher_sha256:h,run_id:a.run_id,cut,mode:a.mode,scope:a.scope,policy_sha256:v.digest(fPolicy)},gitHash=v.digest(gPolicy),dig={f5_policy_sha256:auth.policy_sha256,git_policy_sha256:gitHash},legacy={"manifesto_incremental.json":{sha256:h,bytes:100},[mode==="FULL"?"radar.json":"pulso_privado.json"]:{sha256:h,bytes:200}};
   x.anchor.f5={authority:auth,policyRaw:fPolicy,gitPolicyRaw:gPolicy,gitPolicyHash:gitHash,legacy};
   let art={...x.meta.list.artifacts[0],id:103,name:"fase5-privado"};x.meta.list.artifacts.push(art);x.meta.list.total_count++;x.meta.details[103]=art;
   let rows=Object.fromEntries(v.fLabels.map((label,i)=>[label,{state:"NA",reason:mode==="PULSE"&&v.series[i].period!=="4h"?"NA_NAO_COLETADO":"NA_DIREITO_PENDENTE"}]));
   for(let {id,i} of ids){let last=v.boundary(cut,id.period),path=v.seriesPath(i),value={estado:"AVALIADO",identity:id,known_at_s:decision,valid_until_s:until,first_s:v.boundary(cut,id.period,-1),last_s:last,count:1,input_sha256:h,decision_sha256:h,l1:{estado:"NA",motivo:"NA_AQUECIMENTO"},l6:{estado:"NA",motivo:"NA_DIREITO_PENDENTE"}};x.files[path]=v.canon(value);rows[v.fLabels[i]]={state:"DISPONIVEL",path,measurement:v.measure(x.files[path]),known_at_s:decision,valid_until:until}}
   let quality={escopo:"COBERTURA_TECNICA_F5",tecnico:{estado:"COMPLETO",atualizados:ids.length,esperados:ids.length},known_at_s:decision,valid_until_s:until};
   x.files["f5/quality.json"]=v.canon(quality);
   let d={version:1,status:"PROVISORIO",authorization_operational:false,identity:auth,legacy,local_original:{payload:{sha256:h,bytes:100},manifest:{sha256:h,bytes:100}},decision_s:decision,sidecar_until:side,valid_until:until,sections:rows,quality:{state:"DISPONIVEL",path:"f5/quality.json",measurement:v.measure(x.files["f5/quality.json"]),valid_until:until},...dig};
   x.files["f5/index.json"]=v.canon(d);x.receipt.version=2;x.receipt.fase5={index:v.measure(x.files["f5/index.json"]),artifact:v.artifacts(a,x.meta,now,true)["fase5-privado"],valid_until:until,...dig};let l=v.fLabels[ids[0].i];x.f5Labels=[l,"quality",v.fLabels[2]];x.seal();
   let o=await v.verify(x);yes(o.fase5.state==="DISPONIVEL"&&o.fase5.sections.quality.data.tecnico.esperados===ids.length&&o.fase5.sections[l].state==="DISPONIVEL"&&o.fase5.sections[v.fLabels[2]].state==="NA"&&o.reads.filter(p=>p.startsWith("f5/series/")).length===1);capture("V2_Q1_"+mode,x,o);results.push({mode,q1:ids.length,reads:o.reads,bytes:o.bytes});
   x.meta.tree.tree.push({...x.meta.tree.tree.find(z=>z.path===v.seriesPath(ids[0].i))});o=await v.verify(x);yes(o.fase5.reason==="NA_VINCULO_INVALIDO"&&o.state==="DIAGNOSTICO");
   x.meta.tree.tree.pop();
   if(mode==="FULL")await test("Global F5 expiry during final reconciliation",async()=>{
    const shortened=cut+180, omitted=ids[1], omittedLabel=v.fLabels[omitted.i];
    let grants=v.parse(gPolicy,65536);
    grants.grants.find(row=>row.identity.market===omitted.id.market&&row.identity.period===omitted.id.period).until_s=shortened;
    const gitRaw=v.canon(grants), gitDigest=v.digest(gitRaw);
    d.sections[omittedLabel].valid_until=shortened;
    d.quality.valid_until=shortened;
    d.valid_until=shortened;d.git_policy_sha256=gitDigest;
    const wf="synthetic workflow\n";
    const launch=Object.entries({ENGINE:engine,TRADER_POLICY_SHA256:a.policy_sha256,
      F5_POLICY_SHA256:auth.policy_sha256,F5_GIT_POLICY_SHA256:gitDigest}).map(([k,val])=>k+' = "'+val+'"\n').join("")+baseBlock()+declaration("F5_POLICY",fPolicy)+declaration("F5_GIT_POLICY",gitRaw);
    auth.workflow_sha256=v.digest(wf);auth.launcher_sha256=v.digest(launch);
    x.anchor.f5={...x.anchor.f5,gitPolicyRaw:gitRaw,gitPolicyHash:gitDigest};
    x.files["f5/index.json"]=v.canon(d);
    Object.assign(x.receipt.fase5,{index:v.measure(x.files["f5/index.json"]),valid_until:shortened,git_policy_sha256:gitDigest});
    x.seal();
    const release={engine,dispatcher,engineTree:tree,basePolicyHash:a.policy_sha256,workflowHash:auth.workflow_sha256,
      launcherHash:auth.launcher_sha256,f5PolicyHash:auth.policy_sha256,f5GitPolicyHash:gitDigest};
    const root="https://api.github.com/repos/"+REPO, ai="https://api.github.com/repos/Tawfik-Metwally/crypto-radar-ai";
    const routes={[root]:x.meta.repo,[root+"/branches?per_page=100"]:[{name:REF,commit:{sha:commit}}],
      [root+"/commits/"+commit]:x.meta.commit,[root+"/git/trees/"+tree+"?recursive=1"]:x.meta.tree,
      [root+"/actions/workflows/kraken-privado.yml"]:x.meta.workflow,
      [root+"/actions/runs?branch=main&event=workflow_dispatch&per_page=10&page=1"]:{total_count:1,workflow_runs:[x.meta.run]},
      [root+"/actions/runs/101"]:x.meta.run,[ai+"/commits/"+engine]:{sha:engine,commit:{tree:{sha:tree}}},
      [root+"/actions/runs/101/artifacts?per_page=10&page=1"]:x.meta.list,
      [root+"/actions/artifacts?per_page=10&page=1"]:{total_count:2,artifacts:[x.meta.details[102],art]}};
    const fetch=async({url})=>{yes(Object.hasOwn(routes,url));return {result:{content:JSON.stringify(routes[url])}}};
    const fetchFile=async({path,ref})=>{const raw=ref===dispatcher?(path===WF?wf:launch):x.files[path];
      return {result:{content:raw,sha:v.oid(raw),encoding:"utf-8"}}};
    const native=createConnectorConsumer(createVerifier);
    const {policyRaw:legacyBase,...externalEvidence}=x.anchor;const {policyRaw:legacyF5,gitPolicyRaw:legacyGit,...externalF5}=x.anchor.f5;externalEvidence.f5=externalF5;
    for(const f5Labels of [[l],[v.fLabels[2]]]){
      for(const end of [shortened-1,shortened]){
        const times=[now,end];
        const result=await native.consume({fetch,fetchFile,release,evidence:externalEvidence,now,clock:()=>times.shift(),
          seenRuns:[],labels:x.labels,f5Labels,fixture:true});
        yes(times.length===0&&result.sections[x.label].data.rsi14===42);
        yes(!result.reads.includes(v.seriesPath(omitted.i)));
        if(end<shortened){
          yes(result.fase5.state==="DISPONIVEL"&&result.fase5.sections[f5Labels[0]].state===(f5Labels[0]===l?"DISPONIVEL":"NA"));
        }else yes(result.fase5.state==="NA"&&result.fase5.reason==="NA_VINCULO_INVALIDO");
      }
    }
    const invalidF5={...externalEvidence,f5:{...externalF5,policyRaw:legacyF5+" "}};
    const isolated=await native.consume({fetch,fetchFile,release,evidence:invalidF5,now,clock:()=>now,seenRuns:[],labels:x.labels,f5Labels:[l],fixture:true});
    yes(isolated.sections[x.label].data.rsi14===42&&isolated.fase5.reason==="NA_VINCULO_INVALIDO"&&!isolated.reads.some(p=>p.startsWith("f5/")));
    results.push({policyBytes:{A1:v.utf8(fPolicy).length,A2:v.utf8(legacyBase).length,A3:v.utf8(gitRaw).length},launcherBytes:v.utf8(launch).length});
   });

  }
 });
 await test("B2 F5 isolation in real adapter path",async()=>{
  for(let mode of ["FULL"]){
   let x=mk(),a=x.anchor.identity,decision=cut+20,side=decision+86400,until=cut+3600;
   if(mode==="PULSE"){
    a.mode=mode;a.requested="AUTO";
    let cat=v.catalog(mode);x.index.sections=Object.fromEntries(Object.entries(cat).map(([k,p])=>[k,{source:p[0],path:p.slice(1),state:"NA",reason:"NA_DIREITO_PENDENTE"}]));
    x.index.files={};delete x.files[x.part];delete x.files["parts/00001.json"];
    x.index.coverage={section:"technical/cobertura",state:"NA",reason:"NA_DIREITO_PENDENTE"};
    let dt=new Date((cut+7200)*1000).toISOString().replace(".000Z","Z");
    x.index.context={estado:"REFERENCIA_FULL",referencia_utc:new Date((cut-3600)*1000).toISOString().replace(".000Z","Z"),expira_em_utc:dt,artefato_origem:{id:99,sha256:h,expira_em_utc:dt},origem:{run_id:99,motor_sha:engine,workflow_sha:dispatcher,radar_sha256:h},sha256:h};
    let o=JSON.parse(x.files["overview.json"]);o.identity=a;o.context=x.index.context;o.coverage=x.index.coverage;x.files["overview.json"]=v.canon(o);x.index.overview=v.measure(x.files["overview.json"]);x.receipt.overview=x.index.overview;x.labels=["technical/cobertura"];
   }else{a.requested="FULL";let o=JSON.parse(x.files["overview.json"]);o.identity=a;x.files["overview.json"]=v.canon(o);x.index.overview=v.measure(x.files["overview.json"]);x.receipt.overview=x.index.overview}
   let ids=v.series.map((id,i)=>({id,i})).filter(({id})=>id.period==="4h"||mode==="FULL"&&id.period==="1d"),all=v.series.filter(id=>["4h","1d"].includes(id.period));
   let fPolicy=v.canon({version:1,scope:a.scope,purpose:"ANALISE_PESSOAL_NAO_COMERCIAL",grants:all.map(identity=>({identity,from_s:cut-2*86400,until_s:until,decision_sha256:h,rights:{calculation:true,derived:true,private_export:true,ai:true,textual:false,quality:true,reuse:false}}))});
   let gPolicy=v.canon({version:1,scope:a.scope,purpose:"TRADER_F5_PESSOAL_NAO_COMERCIAL",grants:all.map(identity=>({identity,from_s:cut-2*86400,until_s:until,evidence:h,rights:{git_storage:true,ai_analysis:true,derived_export:true,reuse:false}}))});
   let auth={repo:REPO,workflow:WF,engine,tree,dispatcher,workflow_sha256:h,launcher_sha256:h,run_id:a.run_id,cut,mode:a.mode,scope:a.scope,policy_sha256:v.digest(fPolicy)},gitHash=v.digest(gPolicy),dig={f5_policy_sha256:auth.policy_sha256,git_policy_sha256:gitHash},legacy={"manifesto_incremental.json":{sha256:h,bytes:100},[mode==="FULL"?"radar.json":"pulso_privado.json"]:{sha256:h,bytes:200}};
   x.anchor.f5={authority:auth,policyRaw:fPolicy,gitPolicyRaw:gPolicy,gitPolicyHash:gitHash,legacy};
   let art={...x.meta.list.artifacts[0],id:103,name:"fase5-privado"};x.meta.list.artifacts.push(art);x.meta.list.total_count++;x.meta.details[103]=art;
   let rows=Object.fromEntries(v.fLabels.map((label,i)=>[label,{state:"NA",reason:mode==="PULSE"&&v.series[i].period!=="4h"?"NA_NAO_COLETADO":"NA_DIREITO_PENDENTE"}]));
   for(let {id,i} of ids){let last=v.boundary(cut,id.period),path=v.seriesPath(i),value={estado:"AVALIADO",identity:id,known_at_s:decision,valid_until_s:until,first_s:v.boundary(cut,id.period,-1),last_s:last,count:1,input_sha256:h,decision_sha256:h,l1:{estado:"NA",motivo:"NA_AQUECIMENTO"},l6:{estado:"NA",motivo:"NA_DIREITO_PENDENTE"}};x.files[path]=v.canon(value);rows[v.fLabels[i]]={state:"DISPONIVEL",path,measurement:v.measure(x.files[path]),known_at_s:decision,valid_until:until}}
   let quality={escopo:"COBERTURA_TECNICA_F5",tecnico:{estado:"COMPLETO",atualizados:ids.length,esperados:ids.length},known_at_s:decision,valid_until_s:until};
   x.files["f5/quality.json"]=v.canon(quality);
   let d={version:1,status:"PROVISORIO",authorization_operational:false,identity:auth,legacy,local_original:{payload:{sha256:h,bytes:100},manifest:{sha256:h,bytes:100}},decision_s:decision,sidecar_until:side,valid_until:until,sections:rows,quality:{state:"DISPONIVEL",path:"f5/quality.json",measurement:v.measure(x.files["f5/quality.json"]),valid_until:until},...dig};
   x.files["f5/index.json"]=v.canon(d);x.receipt.version=2;x.receipt.fase5={index:v.measure(x.files["f5/index.json"]),artifact:v.artifacts(a,x.meta,now,true)["fase5-privado"],valid_until:until,...dig};let l=v.fLabels[ids[0].i];x.f5Labels=[l,"quality",v.fLabels[2]];x.seal();
      {
    const wf="synthetic workflow B2\n";
    const launch=Object.entries({ENGINE:engine,TRADER_POLICY_SHA256:a.policy_sha256,F5_POLICY_SHA256:auth.policy_sha256,F5_GIT_POLICY_SHA256:gitHash}).map(([k,val])=>k+' = "'+val+'"\n').join("")+baseBlock()+declaration("F5_POLICY",fPolicy)+declaration("F5_GIT_POLICY",gPolicy);
    auth.workflow_sha256=v.digest(wf);auth.launcher_sha256=v.digest(launch);
    x.files["f5/index.json"]=v.canon(d);x.receipt.fase5.index=v.measure(x.files["f5/index.json"]);x.seal();
    const release={engine,dispatcher,engineTree:tree,basePolicyHash:a.policy_sha256,workflowHash:auth.workflow_sha256,launcherHash:auth.launcher_sha256,f5PolicyHash:auth.policy_sha256,f5GitPolicyHash:gitHash};
    const root="https://api.github.com/repos/"+REPO,ai="https://api.github.com/repos/Tawfik-Metwally/crypto-radar-ai",general=root+"/actions/artifacts?per_page=10&page=1";
    const routes={[root]:x.meta.repo,[root+"/branches?per_page=100"]:[{name:REF,commit:{sha:commit}}],[root+"/commits/"+commit]:x.meta.commit,[root+"/git/trees/"+tree+"?recursive=1"]:x.meta.tree,[root+"/actions/workflows/kraken-privado.yml"]:x.meta.workflow,[root+"/actions/runs?branch=main&event=workflow_dispatch&per_page=10&page=1"]:{total_count:1,workflow_runs:[x.meta.run]},[root+"/actions/runs/101"]:x.meta.run,[ai+"/commits/"+engine]:{sha:engine,commit:{tree:{sha:tree}}},[root+"/actions/runs/101/artifacts?per_page=10&page=1"]:x.meta.list};
    const fetchFile=async({path,ref})=>{let raw=ref===dispatcher?(path===WF?wf:launch):x.files[path];return {result:{content:raw,sha:v.oid(raw),encoding:"utf-8"}}};
    let phase=0,mutate=(rows)=>rows,which=0;
    const fetch=async({url})=>{if(url===general){phase++;let rows=JSON.parse(JSON.stringify(x.meta.list.artifacts));if(which===0||which===phase)rows=mutate(rows);return {result:{content:JSON.stringify({total_count:rows.length,artifacts:rows})}}}yes(Object.hasOwn(routes,url));return {result:{content:JSON.stringify(routes[url])}}};
    const native=createConnectorConsumer(createVerifier),args={fetch,fetchFile,release,evidence:x.anchor,now,clock:()=>now,seenRuns:[],labels:x.labels,f5Labels:[l],fixture:true};
    let o=await native.consume(args);yes(o.fase5.state==="DISPONIVEL"&&o.sections[x.label].state==="DISPONIVEL"&&o.transport.artifactRepoPages===2&&phase===2);
    results.push({b2F5Transport:o.transport});
    for(let initial of [true,false]){phase=0;which=initial?1:2;mutate=rows=>rows.map(r=>r.name==="fase5-privado"?{...r,digest:"sha256:"+"0".repeat(64)}:r);o=await native.consume(args);yes(o.fase5.reason==="NA_VINCULO_INVALIDO"&&o.sections[x.label].state==="DISPONIVEL");if(initial)yes(!o.reads.some(p=>p.startsWith("f5/")))}
    phase=0;which=2;mutate=rows=>rows.filter(r=>r.name!=="fase5-privado");o=await native.consume(args);yes(o.fase5.reason==="NA_VINCULO_INVALIDO"&&o.sections[x.label].state==="DISPONIVEL");
    phase=0;which=2;mutate=rows=>rows.map(r=>r.name==="radar-privado"?{...r,expired:true}:r);await reject(()=>native.consume(args));
   }
  }
 });
 await test("float leaves return numbers; stale cursor and missing anchor block",async()=>{
  let x=mk(),val=v.parse('{"rsi14":42.5}',128);x.files[x.part]=v.canon({items:[{section:x.label,path:["rsi14"],value:val.rsi14}]});x.index.files[x.part]=v.measure(x.files[x.part]);x.index.sections[x.label].value=v.measure(v.canon(val));x.seal();let o=await v.verify(x);yes(o.sections[x.label].data.rsi14===42.5&&typeof o.sections[x.label].data.rsi14==="number");
  x.seenRuns=[102];await reject(()=>v.verify(x));x.seenRuns=[];delete x.anchor.manifest;await reject(()=>v.verify(x));
 });

 await test("Authenticated policy recovery — Python stored/fixed/dynamic",async()=>{
   const recovery=createPolicyRecovery(v),x=mk(),raw=x.anchor.policyRaw,hash=v.digest(raw);
   for(let [kind,encoded] of Object.entries(compressedVectors)){
     let packed=recovery.base64(encoded),type=(packed[2]>>1)&3;
     yes(type===({stored:0,fixed:1,dynamic:2})[kind]);
     let launcher=declaration("TRADER_POLICY",encoded,true)+'TRADER_POLICY_SHA256 = "'+hash+'"\n';
     yes(recovery.recover(launcher,"TRADER_POLICY",hash)===raw);
     yes(recovery.recover(launcher.replaceAll("\n","\r\n"),"TRADER_POLICY",hash,raw)===raw);
     yes(recovery.utf8Text(recovery.inflate(packed,raw.length))===raw);
     await reject(()=>recovery.inflate(packed,raw.length-1));
     let checksum=packed.slice();checksum[checksum.length-1]^=1;await reject(()=>recovery.inflate(checksum));
     await reject(()=>recovery.inflate(packed.slice(0,-1)));
     let extra=new Uint8Array(packed.length+1);extra.set(packed.slice(0,-4));extra.set(packed.slice(-4),packed.length-3);await reject(()=>recovery.inflate(extra));
     let dict=packed.slice();dict[1]=32;while(((dict[0]<<8)|dict[1])%31)dict[1]++;await reject(()=>recovery.inflate(dict));
     let badHeader=packed.slice();badHeader[0]^=1;await reject(()=>recovery.inflate(badHeader));
     await reject(()=>recovery.recover(launcher+launcher,"TRADER_POLICY",hash));
     await reject(()=>recovery.recover(launcher,"TRADER_POLICY","0".repeat(64)));
     await reject(()=>recovery.recover(launcher,"TRADER_POLICY",hash,raw+" "));
     await reject(()=>recovery.recover(launcher.replace("inflate(b64decode(","inflate(other("),"TRADER_POLICY",hash));
     await reject(()=>recovery.recover(launcher.replace("))\n",""),"TRADER_POLICY",hash));
     results.push({compression:kind,compressedBytes:packed.length,canonicalBytes:raw.length});
   }
   for(let x of ["eA===","eA=A","eB==","eA\n=","eA==AAAA","====",""]){await reject(()=>recovery.base64(x))}
   let stored=recovery.base64(compressedVectors.stored),bad=stored.slice();bad[5]^=1;await reject(()=>recovery.inflate(bad));
   bad=stored.slice();bad[2]=7;await reject(()=>recovery.inflate(bad));
   let f=recovery.base64(compressedVectors.fixed);await reject(()=>recovery.inflate(f.slice(0,5)));
   await reject(()=>recovery.utf8Text(new Uint8Array([0xc0,0x80])));
   await reject(()=>recovery.utf8Text(new Uint8Array([0xed,0xa0,0x80])));
 });
 await test("Authenticated ASCII literals and rejection of ambiguous syntax",async()=>{
   const recovery=createPolicyRecovery(v),raw=v.canon({grants:[],purpose:"ANALISE_PESSOAL_NAO_COMERCIAL",scope:"SINTETICO_TESTE",version:1}),h=v.digest(raw);
   for(let name of ["F5_POLICY","F5_GIT_POLICY"]){
     const pin=name+'_SHA256 = "'+h+'"\n',block=declaration(name,raw),source=block+pin;
     yes(recovery.recover(source,name,h)===raw);
     yes(recovery.recover(name+" = b'"+raw+"'\n"+pin,name,h)===raw);
     await reject(()=>recovery.recover(source+pin,name,h));
     await reject(()=>recovery.recover(source+" "+name+" = b'bad'\n",name,h));
     await reject(()=>recovery.recover(source.replace("    b'","    b'\\x41"),name,h));
     await reject(()=>recovery.recover(source.replace("    b'","    b'").replace(")'","x'")+name+" = dynamic()\n",name,h));
     await reject(()=>recovery.recover(source.replace(")\n",") + b'bad'\n"),name,h));
     await reject(()=>recovery.recover(source,name,h,null));
     await reject(()=>recovery.recover(source+"#".repeat(128*1024),name,h));
     let huge="x".repeat(64*1024+1);await reject(()=>recovery.recover(declaration(name,huge)+pin,name,h));
     let notCanonical='{"z":1,"a":2}';await reject(()=>recovery.recover(declaration(name,notCanonical)+name+'_SHA256 = "'+v.digest(notCanonical)+'"\n',name,v.digest(notCanonical)));
   }
 });

 await test("B2 independent responses pagination and metadata gates",async()=>{
   const x=mk(),a=x.anchor.identity,meta={repo:x.meta.repo,workflow:x.meta.workflow,run:x.meta.run},am=createArtifactMetadata(v),art=x.meta.list.artifacts[0],copy=y=>JSON.parse(JSON.stringify(y));
   const other=Array.from({length:11},(_,i)=>({...copy(art),id:200+i,name:i%2?"unrelated":"radar-privado",workflow_run:{...art.workflow_run,id:55}}));
   const list={total_count:1,artifacts:[copy(art)]},all=[...other,copy(art)];
   let calls=[],shape=(page,rows,total=rows.length)=>({total_count:total,artifacts:rows.slice((page-1)*10,page*10)});
   async function read(general=all,first=list,transform=p=>p){
     calls=[];return am.read(async(path,budget)=>{calls.push(path);let p=path.includes("/runs/")?copy(first):transform(shape(Number(path.split("=").pop()),general),Number(path.split("=").pop()));let raw=JSON.stringify(p);budget.remaining-=v.utf8(raw).length;yes(budget.remaining>=0);return JSON.parse(raw)},101);
   }
   let snapshot=await read();yes(snapshot.pages===2&&snapshot.repoTotal===12&&calls.length===3&&snapshot.details[102]!==snapshot.list.artifacts[0]&&am.validate(a,meta,snapshot,now)["radar-privado"].id===102);
   results.push({b2Pages:snapshot.pages,b2Calls:calls.length,b2Bytes:snapshot.bytes});
   for(let mutate of [
      (p,n)=>n===2?{...p,total_count:p.total_count+1}:p,
      (p,n)=>n===2?{...p,artifacts:p.artifacts.slice(1)}:p,
      (p,n)=>n===1?{...p,truncated:true}:p,
      (p,n)=>n===1?{...p,total_count:101}:p,
      (p,n)=>n===2?{...p,artifacts:[p.artifacts[0],all[0]]}:p
   ])await reject(()=>read(all,list,mutate));
   await reject(()=>read(all,{...list,total_count:2}));
   await reject(()=>read(all,{total_count:2,artifacts:[copy(art),copy(art)]}));
   await reject(()=>am.read(async()=>{throw Error("unavailable")},101));
   let missing=await read(other);await reject(()=>am.validate(a,meta,missing,now));
   for(let changes of [{digest:"sha256:"+"0".repeat(64)},{size_in_bytes:124},{name:"other"},{expired:true},{expires_at:new Date((cut+100)*1000).toISOString().replace(".000Z","Z")},{workflow_run:{...art.workflow_run,id:999}},{workflow_run:{...art.workflow_run,head_sha:"0".repeat(40)}},{workflow_run:{...art.workflow_run,head_branch:"review"}},{workflow_run:{...art.workflow_run,repository_id:999}},{created_at:new Date((cut+61)*1000).toISOString().replace(".000Z","Z")},{updated_at:art.created_at}]){
     let r=await read([...other,{...copy(art),...changes}]);await reject(()=>am.validate(a,meta,r,now));
   }
   let extra=await read([...all,{...copy(art),id:400,name:"historico-radar-privado"}]);await reject(()=>am.validate(a,meta,extra,now));
   // Equal but invalid in both sources still fails original norm.
   let expired={...art,expired:true};let bad=await read([...other,expired],{total_count:1,artifacts:[expired]});await reject(()=>am.validate(a,meta,bad,now));
   let stable=await read();yes(am.stable(a,meta,snapshot,stable,now)["radar-privado"].id===102);
   let changed={...art,updated_at:art.created_at},after=await read([...other,changed],{total_count:1,artifacts:[changed]});await reject(()=>am.stable(a,meta,snapshot,after,now));
   await reject(()=>am.stable(a,meta,snapshot,missing,now));
   await reject(()=>am.stable(a,meta,snapshot,stable,cut+86400));
 });

 await test("B1 autonomous log and bounded session integration",async()=>{
   const x=mk(),a=x.anchor.identity,copy=o=>JSON.parse(JSON.stringify(o)),time=n=>new Date(n*1000).toISOString().replace(".000Z","Z");
   const wf="synthetic pinned workflow\n",launch='ENGINE = "'+engine+'"\nTRADER_POLICY_SHA256 = "'+a.policy_sha256+'"\n'+baseBlock();
   const release={engine,dispatcher,engineTree:tree,basePolicyHash:a.policy_sha256,workflowHash:v.digest(wf),launcherHash:v.digest(launch),f5PolicyHash:h,f5GitPolicyHash:h};
   const payload={version:1,type:"legacy_upload_inputs",identity:a,release:{workflow_sha256:release.workflowHash,launcher_sha256:release.launcherHash,f5_policy_sha256:h,f5_git_policy_sha256:h},files:{"manifesto_incremental.json":x.anchor.manifest,"radar.json":{sha256:h,bytes:1000}},artifact:{name:"radar-privado",producer_step:"coleta",upload_step:"artefato_radar"}};
   const marker="RADAR_LEGACY_ATTESTATION_V1 "+v.canon(payload);
   let step=(number,name,s,e)=>({number,name,status:"completed",conclusion:"success",started_at:time(cut+s),completed_at:time(cut+e)});
   let jobs={total_count:1,jobs:[{id:501,name:"coletar",run_id:101,run_attempt:1,head_sha:dispatcher,head_branch:"main",status:"completed",conclusion:"success",run_url:"https://api.github.com/repos/"+REPO+"/actions/runs/101",started_at:time(cut-5),completed_at:time(cut+100),steps:[step(1,"Set up job",-5,-3),step(2,"Gerar relatório sincronizado e histórico licenciado",-3,55),step(3,"Run actions/upload-artifact@v7",55,70),step(4,"Complete job",70,100)]}]};
   let logLines=[[-5,"Setup"],[-3,"##[group]Run set -euo pipefail"],[-2,"\x1b[36;1mpython scripts/coletar-radar.py relatorios || status=$?\x1b[0m"],[-1,"##[endgroup]"],[20,marker],[54,"fase=geracao_relatorio segundos=57 status=0"],[55,"##[group]Run actions/upload-artifact@v7"],[56,"  name: radar-privado"],[57,"##[endgroup]"],[61,"SHA256 digest of uploaded artifact is "+h],[62,"Artifact radar-privado successfully finalized. Artifact ID 102"],[63,"Artifact radar-privado has been successfully uploaded! Final size is 123 bytes. Artifact ID is 102"],[99,"Cleaning up orphan processes"]];
   const log=(rows=logLines)=>rows.map(([n,s])=>time(cut+n).replace("Z",".1234567Z")+" "+s).join("\n")+"\n";
   const reader=createLegacyLogReader(v),job=reader.jobs(jobs,x.meta.run,now);
   let good=reader.parseLog(log(),job,x.meta.run,release,now,[],true);yes(good.evidence.identity.run_id===101&&good.evidence.manifest.bytes===100);
   reader.bind(good,v.artifacts(a,x.meta,now));
   const root="https://api.github.com/repos/"+REPO,ai="https://api.github.com/repos/Tawfik-Metwally/crypto-radar-ai",general=root+"/actions/artifacts?per_page=10&page=1",listPath=root+"/actions/runs?branch=main&event=workflow_dispatch&per_page=10&page=1",branchPath=root+"/branches?per_page=100";
   const routes={[root]:x.meta.repo,[branchPath]:[{name:REF,commit:{sha:commit}}],[root+"/git/commits/"+commit]:{sha:commit,tree:{sha:tree}},[root+"/git/trees/"+tree+"?recursive=1"]:x.meta.tree,[root+"/actions/workflows/kraken-privado.yml"]:x.meta.workflow,[listPath]:{total_count:1,workflow_runs:[x.meta.run]},[root+"/actions/runs/101"]:x.meta.run,[ai+"/git/commits/"+engine]:{sha:engine,tree:{sha:tree}},[root+"/actions/runs/101/jobs?filter=latest&per_page=10&page=1"]:jobs,[root+"/actions/runs/101/artifacts?per_page=10&page=1"]:x.meta.list,[general]:copy(x.meta.list)};
   let calls=[],cursor=[],tick=now,raw=log(),transform=(url,r)=>r;
   const opts={release,seenRuns:[],now,clock:()=>tick,readCursor:async()=>{calls.push("cursor");return [...cursor]},labels:x.labels,fixture:true,fetch:async({url})=>{calls.push(url);yes(Object.hasOwn(routes,url));return {result:{content:JSON.stringify(transform(url,copy(routes[url])))}}},fetchFile:async({path,ref})=>{calls.push(path);let s=ref===dispatcher?(path===WF?wf:launch):x.files[path];return {result:{content:s,sha:v.oid(s),encoding:"utf-8"}}},fetchJobLogs:async({repo_full_name,job_id})=>{yes(repo_full_name===REPO&&job_id===501);calls.push("log");return {result:{content:raw}}}};
   const consumer=createConnectorConsumer(createVerifier);
   async function complete(session){let checkpoints=[],out;do{out=await session.advance();if(out.state==="CONTINUE"){yes(out.digest===v.digest(v.canon(out.descriptor))&&out.descriptor.phaseCalls<=14);checkpoints.push(out.descriptor)}}while(out.state==="CONTINUE");return {out,checkpoints}}
   let s=consumer.startAutonomous(opts),r=await complete(s);yes(r.out.state==="DIAGNOSTICO"&&r.out.sections[x.label].data.rsi14===42&&r.out.authorization_operational===false&&r.out.legacy_anchor.source==="AUTHENTICATED_JOB_LOG"&&r.checkpoints.length===3&&r.out.transport.callCount===calls.length&&r.out.transport.finalPhaseCalls<=14);
   results.push({autonomous:r.out.transport,phases:r.checkpoints.map(x=>({stage:x.stage,calls:x.phaseCalls,bytes:x.phaseBytes})),viewBytes:r.out.bytes});
   await reject(()=>s.advance());
   s=consumer.startAutonomous(opts);let p=await s.advance();await reject(()=>s.advance({...p,digest:"0".repeat(64)}));await reject(()=>s.advance());
   // An untrusted checkpoint cannot construct a continuation in a fresh session.
   await reject(()=>consumer.startAutonomous({...opts,evidence:good.evidence}).advance());
   s=consumer.startAutonomous(opts);await s.advance();cursor=[101];await reject(()=>s.advance());cursor=[];
   s=consumer.startAutonomous(opts);await s.advance();tick=now+600;await reject(()=>s.advance());tick=now;
   s=consumer.startAutonomous(opts);await s.advance();await s.advance();await s.advance();transform=(url,r)=>url===branchPath?[{name:REF,commit:{sha:"0".repeat(40)}}]:r;await reject(()=>s.advance());transform=(url,r)=>r;
   s=consumer.startAutonomous(opts);await s.advance();await s.advance();await s.advance();transform=(url,r)=>url===listPath?{...r,workflow_runs:[{...r.workflow_runs[0],id:104}]}:r;await reject(()=>s.advance());transform=(url,r)=>r;
   s=consumer.startAutonomous(opts);await s.advance();await s.advance();await s.advance();transform=(url,r)=>url===general?{...r,artifacts:[{...r.artifacts[0],expired:true}]}:r;await reject(()=>s.advance());transform=(url,r)=>r;
   s=consumer.startAutonomous(opts);await s.advance();await s.abort();await reject(()=>s.advance());
   // First anchor failure must not fetch any View payload.
   raw=log().replace(marker,"missing");calls=[];s=consumer.startAutonomous(opts);await s.advance();await reject(()=>s.advance());yes(!calls.includes("recibo_transporte.json"));raw=log();
   for(let bad of [
     log().replace(marker,"echo "+marker),log().replace(marker,"\x1b[0m"+marker),log().replace(marker,marker+" "),
     log().replace(marker,marker+"\n"+time(cut+21)+" "+marker),log().replace(marker,""),
     log().replace(marker,"").replace("Cleaning up orphan processes",marker),log().replace("##[endgroup]","missing end"),log().slice(0,-1),
     log().replace("Final size is 123","Final size is 124").replace("Artifact ID is 102","Artifact ID is 999"),
     log().replace(marker,marker+"x".repeat(2048)),log()+"x".repeat(2*1024*1024)
   ])await reject(()=>reader.parseLog(bad,job,x.meta.run,release,now,[],true));
   for(let mutate of [p=>p.identity.attempt=2,p=>p.identity.cut=cut+30,p=>p.identity.expires_at=cut+60,p=>p.identity.requested="PULSE",p=>p.identity.sqlite_sha256=h,p=>p.release.launcher_sha256=h,p=>p.files["radar.json"].bytes=16*1024*1024+1,p=>p.files["manifesto_incremental.json"].bytes=128*1024+1,p=>p.files["manifesto_incremental.json"].sha256="0".repeat(64),p=>p.artifact.upload_step="artefato_f5",p=>p.extra=true]){
     let p=copy(payload);mutate(p);await reject(()=>reader.parseLog(log().replace(marker,"RADAR_LEGACY_ATTESTATION_V1 "+v.canon(p)),job,x.meta.run,release,now,[],true));
   }
   for(let mutate of [p=>p.total_count=2,p=>p.jobs[0].run_attempt=2,p=>p.jobs[0].head_sha="0".repeat(40),p=>p.jobs[0].steps[1].conclusion="failure",p=>p.jobs[0].steps[2].conclusion="skipped"]){let p=copy(jobs);mutate(p);await reject(()=>reader.jobs(p,x.meta.run,now))}
   await reject(()=>reader.parseLog(log(),job,x.meta.run,release,now,[101],true));
   await reject(()=>reader.bind(good,{"radar-privado":{...v.artifacts(a,x.meta,now)["radar-privado"],bytes:124}}));
 });

 await test("B1 autonomous F5, float checkpoint and host caps",async()=>{
  const mode="FULL",time=n=>new Date(n*1000).toISOString().replace(".000Z","Z"),copy=o=>JSON.parse(JSON.stringify(o));
   let x=mk(),a=x.anchor.identity,decision=cut+20,side=decision+86400,until=cut+3600;
   if(mode==="PULSE"){
    a.mode=mode;a.requested="AUTO";
    let cat=v.catalog(mode);x.index.sections=Object.fromEntries(Object.entries(cat).map(([k,p])=>[k,{source:p[0],path:p.slice(1),state:"NA",reason:"NA_DIREITO_PENDENTE"}]));
    x.index.files={};delete x.files[x.part];delete x.files["parts/00001.json"];
    x.index.coverage={section:"technical/cobertura",state:"NA",reason:"NA_DIREITO_PENDENTE"};
    let dt=new Date((cut+7200)*1000).toISOString().replace(".000Z","Z");
    x.index.context={estado:"REFERENCIA_FULL",referencia_utc:new Date((cut-3600)*1000).toISOString().replace(".000Z","Z"),expira_em_utc:dt,artefato_origem:{id:99,sha256:h,expira_em_utc:dt},origem:{run_id:99,motor_sha:engine,workflow_sha:dispatcher,radar_sha256:h},sha256:h};
    let o=JSON.parse(x.files["overview.json"]);o.identity=a;o.context=x.index.context;o.coverage=x.index.coverage;x.files["overview.json"]=v.canon(o);x.index.overview=v.measure(x.files["overview.json"]);x.receipt.overview=x.index.overview;x.labels=["technical/cobertura"];
   }else{a.requested="FULL";let o=JSON.parse(x.files["overview.json"]);o.identity=a;x.files["overview.json"]=v.canon(o);x.index.overview=v.measure(x.files["overview.json"]);x.receipt.overview=x.index.overview}
   let ids=v.series.map((id,i)=>({id,i})).filter(({id})=>id.period==="4h"||mode==="FULL"&&id.period==="1d"),all=v.series.filter(id=>["4h","1d"].includes(id.period));
   let fPolicy=v.canon({version:1,scope:a.scope,purpose:"ANALISE_PESSOAL_NAO_COMERCIAL",grants:all.map(identity=>({identity,from_s:cut-2*86400,until_s:until,decision_sha256:h,rights:{calculation:true,derived:true,private_export:true,ai:true,textual:false,quality:true,reuse:false}}))});
   let gPolicy=v.canon({version:1,scope:a.scope,purpose:"TRADER_F5_PESSOAL_NAO_COMERCIAL",grants:all.map(identity=>({identity,from_s:cut-2*86400,until_s:until,evidence:h,rights:{git_storage:true,ai_analysis:true,derived_export:true,reuse:false}}))});
   let auth={repo:REPO,workflow:WF,engine,tree,dispatcher,workflow_sha256:h,launcher_sha256:h,run_id:a.run_id,cut,mode:a.mode,scope:a.scope,policy_sha256:v.digest(fPolicy)},gitHash=v.digest(gPolicy),dig={f5_policy_sha256:auth.policy_sha256,git_policy_sha256:gitHash},legacy={"manifesto_incremental.json":{sha256:h,bytes:100},[mode==="FULL"?"radar.json":"pulso_privado.json"]:{sha256:h,bytes:200}};
   x.anchor.f5={authority:auth,policyRaw:fPolicy,gitPolicyRaw:gPolicy,gitPolicyHash:gitHash,legacy};
   let art={...x.meta.list.artifacts[0],id:103,name:"fase5-privado"};x.meta.list.artifacts.push(art);x.meta.list.total_count++;x.meta.details[103]=art;
   let rows=Object.fromEntries(v.fLabels.map((label,i)=>[label,{state:"NA",reason:mode==="PULSE"&&v.series[i].period!=="4h"?"NA_NAO_COLETADO":"NA_DIREITO_PENDENTE"}]));
   for(let {id,i} of ids){let last=v.boundary(cut,id.period),path=v.seriesPath(i),value={estado:"AVALIADO",identity:id,known_at_s:decision,valid_until_s:until,first_s:v.boundary(cut,id.period,-1),last_s:last,count:1,input_sha256:h,decision_sha256:h,l1:{estado:"NA",motivo:"NA_AQUECIMENTO"},l6:{estado:"NA",motivo:"NA_DIREITO_PENDENTE"}};x.files[path]=v.canon(value);rows[v.fLabels[i]]={state:"DISPONIVEL",path,measurement:v.measure(x.files[path]),known_at_s:decision,valid_until:until}}
   let quality={escopo:"COBERTURA_TECNICA_F5",tecnico:{estado:"COMPLETO",atualizados:ids.length,esperados:ids.length},known_at_s:decision,valid_until_s:until};
   x.files["f5/quality.json"]=v.canon(quality);
   let d={version:1,status:"PROVISORIO",authorization_operational:false,identity:auth,legacy,local_original:{payload:{sha256:h,bytes:100},manifest:{sha256:h,bytes:100}},decision_s:decision,sidecar_until:side,valid_until:until,sections:rows,quality:{state:"DISPONIVEL",path:"f5/quality.json",measurement:v.measure(x.files["f5/quality.json"]),valid_until:until},...dig};
   x.files["f5/index.json"]=v.canon(d);x.receipt.version=2;x.receipt.fase5={index:v.measure(x.files["f5/index.json"]),artifact:v.artifacts(a,x.meta,now,true)["fase5-privado"],valid_until:until,...dig};let l=v.fLabels[ids[0].i];x.f5Labels=[l,"quality",v.fLabels[2]];x.seal();

   let val=v.parse('{"rsi14":42.5}',128);x.files[x.part]=v.canon({items:[{section:x.label,path:["rsi14"],value:val.rsi14}]});x.index.files[x.part]=v.measure(x.files[x.part]);x.index.sections[x.label].value=v.measure(v.canon(val));
   const wf="synthetic pinned workflow B1 F5\n",launch=Object.entries({ENGINE:engine,TRADER_POLICY_SHA256:a.policy_sha256,F5_POLICY_SHA256:auth.policy_sha256,F5_GIT_POLICY_SHA256:gitHash}).map(([k,z])=>k+' = "'+z+'"\n').join("")+baseBlock()+declaration("F5_POLICY",fPolicy)+declaration("F5_GIT_POLICY",gPolicy);
   auth.workflow_sha256=v.digest(wf);auth.launcher_sha256=v.digest(launch);x.files["f5/index.json"]=v.canon(d);x.receipt.fase5.index=v.measure(x.files["f5/index.json"]);x.seal();
   const release={engine,dispatcher,engineTree:tree,basePolicyHash:a.policy_sha256,workflowHash:auth.workflow_sha256,launcherHash:auth.launcher_sha256,f5PolicyHash:auth.policy_sha256,f5GitPolicyHash:gitHash};
   const payload={version:1,type:"legacy_upload_inputs",identity:a,release:{workflow_sha256:release.workflowHash,launcher_sha256:release.launcherHash,f5_policy_sha256:release.f5PolicyHash,f5_git_policy_sha256:release.f5GitPolicyHash},files:legacy,artifact:{name:"radar-privado",producer_step:"coleta",upload_step:"artefato_radar"}};
   const marker="RADAR_LEGACY_ATTESTATION_V1 "+v.canon(payload);
   let step=(number,name,s,e)=>({number,name,status:"completed",conclusion:"success",started_at:time(cut+s),completed_at:time(cut+e)});
   const jobs={total_count:1,jobs:[{id:501,name:"coletar",run_id:101,run_attempt:1,head_sha:dispatcher,head_branch:"main",status:"completed",conclusion:"success",run_url:"https://api.github.com/repos/"+REPO+"/actions/runs/101",started_at:time(cut-5),completed_at:time(cut+100),steps:[step(1,"Set up job",-5,-3),step(2,"Gerar relatório sincronizado e histórico licenciado",-3,55),step(3,"Run actions/upload-artifact@v7",55,70),step(4,"Complete job",70,100)]}]};
   const raw=[[-5,"Setup"],[-3,"##[group]Run set -euo pipefail"],[-2,"\x1b[36;1mpython scripts/coletar-radar.py relatorios || status=$?\x1b[0m"],[-1,"##[endgroup]"],[20,marker],[54,"fase=geracao_relatorio segundos=57 status=0"],[55,"##[group]Run actions/upload-artifact@v7"],[56,"  name: radar-privado"],[57,"##[endgroup]"],[61,"SHA256 digest of uploaded artifact is "+h],[62,"Artifact radar-privado successfully finalized. Artifact ID 102"],[63,"Artifact radar-privado has been successfully uploaded! Final size is 123 bytes. Artifact ID is 102"],[99,"Cleaning up orphan processes"]].map(([n,s])=>time(cut+n).replace("Z",".1234567Z")+" "+s).join("\n")+"\n";
   const root="https://api.github.com/repos/"+REPO,ai="https://api.github.com/repos/Tawfik-Metwally/crypto-radar-ai",general=root+"/actions/artifacts?per_page=10&page=1",listPath=root+"/actions/runs?branch=main&event=workflow_dispatch&per_page=10&page=1",branchPath=root+"/branches?per_page=100";
   const routes={[root]:x.meta.repo,[branchPath]:[{name:REF,commit:{sha:commit}}],[root+"/git/commits/"+commit]:{sha:commit,tree:{sha:tree}},[root+"/git/trees/"+tree+"?recursive=1"]:x.meta.tree,[root+"/actions/workflows/kraken-privado.yml"]:x.meta.workflow,[listPath]:{total_count:1,workflow_runs:[x.meta.run]},[root+"/actions/runs/101"]:x.meta.run,[ai+"/git/commits/"+engine]:{sha:engine,tree:{sha:tree}},[root+"/actions/runs/101/jobs?filter=latest&per_page=10&page=1"]:jobs,[root+"/actions/runs/101/artifacts?per_page=10&page=1"]:x.meta.list,[general]:copy(x.meta.list)};
   let calls=[],phase=0,change=0,tick=now,reads=0;
   const opts={release,seenRuns:[],now,clock:()=>tick,readCursor:async()=>{calls.push("cursor");return []},labels:x.labels,f5Labels:[l,"quality",v.fLabels[2]],fixture:true,fetch:async({url})=>{calls.push(url);yes(Object.hasOwn(routes,url));let r=copy(routes[url]);if(url===general){phase++;if(phase===change)r.artifacts=r.artifacts.map(a=>a.name==="fase5-privado"?{...a,expired:true}:a)}return {result:{content:JSON.stringify(r)}}},fetchFile:async({path,ref})=>{calls.push(path);let s=ref===dispatcher?(path===WF?wf:launch):x.files[path];if(ref===commit)reads++;return {result:{content:s,sha:v.oid(s),encoding:"utf-8"}}},fetchJobLogs:async()=>{calls.push("log");return {result:{content:raw}}}};
   const consumer=createConnectorConsumer(createVerifier);
   async function complete(s){let out;do{out=await s.advance()}while(out.state==="CONTINUE");return out}
   const result=await complete(consumer.startAutonomous(opts));yes(result.sections[x.label].data.rsi14===42.5&&result.fase5.state==="DISPONIVEL"&&result.fase5.sections[l].state==="DISPONIVEL"&&result.fase5.sections.quality.state==="DISPONIVEL"&&result.fase5.sections[v.fLabels[2]].state==="NA"&&result.transport.callCount===calls.length);
   results.push({floatF5:result.transport,viewBytes:result.bytes});
   for(let n of [1,2]){phase=0;change=n;let isolated=await complete(consumer.startAutonomous(opts));yes(isolated.sections[x.label].data.rsi14===42.5&&isolated.fase5.reason==="NA_VINCULO_INVALIDO");if(n===1)yes(!isolated.reads.some(p=>p.startsWith("f5/")))}
   phase=0;change=0;let s=consumer.startAutonomous(opts);await s.advance();tick=now-1;await reject(()=>s.advance());tick=now;
   // Missing tool / release fail before I/O.
   let n=calls.length;await reject(()=>consumer.startAutonomous({...opts,fetchJobLogs:null}).advance());yes(calls.length===n);
   // 100 repository records force 10 pages; phase budget stops before excess.
   const full=Array.from({length:98},(_,i)=>({...copy(x.meta.list.artifacts[0]),id:200+i,workflow_run:{...x.meta.list.artifacts[0].workflow_run,id:9}})).concat(copy(x.meta.list.artifacts));
   const original=opts.fetch;let capCalls=0,capReads=0;
   s=consumer.startAutonomous({...opts,fetch:async q=>{if(q.url.includes("/actions/artifacts?")){capCalls++;let p=Number(q.url.split("=").pop());return {result:{content:JSON.stringify({total_count:full.length,artifacts:full.slice((p-1)*10,p*10)})}}}return original(q)},fetchFile:async q=>{if(q.ref===commit)capReads++;return opts.fetchFile(q)}});
   await s.advance();let e="";try{await s.advance()}catch(err){e=String(err)}yes(e.includes("HOST_CALL_BUDGET")&&capCalls===10-1&&capReads===0);
 });

 function dispatcherFixture(wf,launch){
   const files={
    [WF]:wf,"scripts/coletar-radar.py":launch,"carteira/checkpoint.json":"cp",
    "carteira/integridade.json":"guard","carteira/decisoes-adicionais.json":"ledger",
    "carteira/decisao-inicial.json":"initial","config/settings.json":"config","scripts/other.py":"other",
    "scripts/policy.json":"policy","scripts/pin.txt":"pin"
   };
   function build(f=files,modes={}){
     const dirs=new Map([["",[]]]),out=[];
     for(let [path,raw] of Object.entries(f)){
       const bits=path.split("/");for(let i=1;i<bits.length;i++){let p=bits.slice(0,i).join("/");if(!dirs.has(p))dirs.set(p,[])}
       out.push({path,type:"blob",mode:modes[path]||"100644",sha:v.oid(raw),size:v.utf8(raw).length})
     }
     function add(e){let i=e.path.lastIndexOf("/");dirs.get(i<0?"":e.path.slice(0,i)).push(e)}
     out.forEach(add);
     for(let dir of [...dirs.keys()].sort((a,b)=>b.split("/").length-a.split("/").length||b.length-a.length)){
       let body=[];for(let e of dirs.get(dir).sort((a,b)=>{let x=a.path+(a.type==="tree"?"/":""),y=b.path+(b.type==="tree"?"/":"");return x<y?-1:x>y?1:0})){
         let name=e.path.split("/").pop();body=body.concat(v.utf8((e.type==="tree"?"40000":e.mode)+" "+name+"\0"),e.sha.match(/../g).map(x=>Number.parseInt(x,16)))
       }
       const sha=v.hash(v.utf8("tree "+body.length+"\0").concat(body),true);
       if(!dir)return {sha,truncated:false,tree:out};
       let e={path:dir,type:"tree",mode:"040000",sha};out.push(e);add(e)
     }
   }
   const baseline="1".repeat(40),b=build(),next=build({...files,"carteira/checkpoint.json":"cp2","carteira/integridade.json":"guard2","carteira/decisoes-adicionais.json":"ledger2"});
   return {files,build,baseline,b,next,policy:{version:1,baselineCommit:baseline,baselineTree:b.sha}};
 }

 await test("Dispatcher authority V1 complete Git trees and bounded ancestry",async()=>{
   const f=dispatcherFixture("wf","launcher"),auth=createDispatcherAuthority(v),copy=x=>JSON.parse(JSON.stringify(x));
   const roots={[f.b.sha]:f.b,[f.next.sha]:f.next};
   const commits={[f.baseline]:{sha:f.baseline,tree:{sha:f.b.sha},parents:[]},[dispatcher]:{sha:dispatcher,tree:{sha:f.next.sha},parents:[{sha:f.baseline}]}};
   let calls=[];
   async function get(path){calls.push(path);let m=/^\/git\/commits\/([a-f0-9]{40})$/.exec(path);if(m)return copy(commits[m[1]]);m=/^\/git\/trees\/([a-f0-9]{40})\?recursive=1$/.exec(path);if(m)return copy(roots[m[1]]);throw Error("unexpected route")}
   let a=await auth.resolve({get,policy:f.policy,dispatcher:f.baseline});yes(a.proof.hops===0&&a.proof.changedPaths.length===0&&calls.length===2);
   calls=[];a=await auth.resolve({get,policy:f.policy,dispatcher});yes(a.proof.hops===1&&a.proof.dispatcher===dispatcher&&a.proof.baselineCommit===f.baseline&&a.proof.changedPaths.length===3&&calls.length===4);
   results.push({authorityEqualCalls:2,authorityDescendantCalls:calls.length,changed:a.proof.changedPaths,entries:f.b.tree.length});
   for(let path of [WF,"scripts/coletar-radar.py","scripts/pin.txt","scripts/policy.json","config/settings.json","carteira/decisao-inicial.json","scripts/other.py"]){
     let x=f.build({...f.files,[path]:"changed"});await reject(()=>auth.equivalence(auth.inventory(f.b,f.b.sha),auth.inventory(x,x.sha)))
   }
   for(let x of [f.build({...f.files,"new.txt":"add"}),f.build(Object.fromEntries(Object.entries(f.files).filter(([p])=>p!=="scripts/other.py"))),f.build({...Object.fromEntries(Object.entries(f.files).filter(([p])=>p!=="scripts/other.py")),"scripts/renamed.py":"other"}),f.build(f.files,{"carteira/checkpoint.json":"100755"})]){
     await reject(()=>auth.equivalence(auth.inventory(f.b,f.b.sha),auth.inventory(x,x.sha)))
   }
   for(let change of [x=>x.truncated=true,x=>x.tree.push(x.tree[0]),x=>x.tree.pop(),x=>x.tree.find(e=>e.path===WF).sha="0".repeat(40),x=>x.tree.find(e=>e.path===WF).mode="120000",x=>{let e=x.tree.find(e=>e.path===WF);e.mode="160000";e.type="commit"},x=>x.tree.find(e=>e.path==="carteira").sha="0".repeat(40),x=>x.tree.find(e=>e.path===WF).path="../escape",x=>x.tree.find(e=>e.path===WF).size=-1]){
     let x=copy(f.b);change(x);await reject(()=>auth.inventory(x,f.b.sha))
   }
   let save=commits[dispatcher];for(let parents of [[],[{sha:dispatcher}],[{sha:f.baseline},{sha:"2".repeat(40)}],[{sha:"2".repeat(40)}]]){
     commits[dispatcher]={...save,parents};await reject(()=>auth.resolve({get,policy:f.policy,dispatcher}))
   }
   commits[dispatcher]=save;await reject(()=>auth.resolve({get,policy:{...f.policy,baselineTree:f.next.sha},dispatcher}));
   // 8 linear edges fit the authority phase; ninth fails closed.
   let parent=f.baseline;for(let i=0;i<9;i++){let id=(i+16).toString(16).padStart(40,"0");commits[id]={sha:id,tree:{sha:f.next.sha},parents:[{sha:parent}]};parent=id;if(i===7){calls=[];let r=await auth.resolve({get,policy:f.policy,dispatcher:id});yes(r.proof.hops===8&&calls.length===11)}}
   await reject(()=>auth.resolve({get,policy:f.policy,dispatcher:parent}));
   const pins={codeAuthority:f.policy,engine,engineTree:tree,workflowHash:h,launcherHash:h,basePolicyHash:h,f5PolicyHash:h,f5GitPolicyHash:h};
   yes(auth.policy(pins).version===1);
   for(let bad of [{...pins,dispatcher},{...pins,allowlist:["anything"]},{...pins,codeAuthority:{...f.policy,version:3}},{...pins,codeAuthority:{...f.policy,allowlist:[WF]}}])await reject(()=>auth.policy(bad));
 });

 await test("Dispatcher authority V1 autonomous integration and final gates",async()=>{
  const mode="FULL",time=n=>new Date(n*1000).toISOString().replace(".000Z","Z"),copy=o=>JSON.parse(JSON.stringify(o));
   let x=mk(),a=x.anchor.identity,decision=cut+20,side=decision+86400,until=cut+3600;
   if(mode==="PULSE"){
    a.mode=mode;a.requested="AUTO";
    let cat=v.catalog(mode);x.index.sections=Object.fromEntries(Object.entries(cat).map(([k,p])=>[k,{source:p[0],path:p.slice(1),state:"NA",reason:"NA_DIREITO_PENDENTE"}]));
    x.index.files={};delete x.files[x.part];delete x.files["parts/00001.json"];
    x.index.coverage={section:"technical/cobertura",state:"NA",reason:"NA_DIREITO_PENDENTE"};
    let dt=new Date((cut+7200)*1000).toISOString().replace(".000Z","Z");
    x.index.context={estado:"REFERENCIA_FULL",referencia_utc:new Date((cut-3600)*1000).toISOString().replace(".000Z","Z"),expira_em_utc:dt,artefato_origem:{id:99,sha256:h,expira_em_utc:dt},origem:{run_id:99,motor_sha:engine,workflow_sha:dispatcher,radar_sha256:h},sha256:h};
    let o=JSON.parse(x.files["overview.json"]);o.identity=a;o.context=x.index.context;o.coverage=x.index.coverage;x.files["overview.json"]=v.canon(o);x.index.overview=v.measure(x.files["overview.json"]);x.receipt.overview=x.index.overview;x.labels=["technical/cobertura"];
   }else{a.requested="FULL";let o=JSON.parse(x.files["overview.json"]);o.identity=a;x.files["overview.json"]=v.canon(o);x.index.overview=v.measure(x.files["overview.json"]);x.receipt.overview=x.index.overview}
   let ids=v.series.map((id,i)=>({id,i})).filter(({id})=>id.period==="4h"||mode==="FULL"&&id.period==="1d"),all=v.series.filter(id=>["4h","1d"].includes(id.period));
   let fPolicy=v.canon({version:1,scope:a.scope,purpose:"ANALISE_PESSOAL_NAO_COMERCIAL",grants:all.map(identity=>({identity,from_s:cut-2*86400,until_s:until,decision_sha256:h,rights:{calculation:true,derived:true,private_export:true,ai:true,textual:false,quality:true,reuse:false}}))});
   let gPolicy=v.canon({version:1,scope:a.scope,purpose:"TRADER_F5_PESSOAL_NAO_COMERCIAL",grants:all.map(identity=>({identity,from_s:cut-2*86400,until_s:until,evidence:h,rights:{git_storage:true,ai_analysis:true,derived_export:true,reuse:false}}))});
   let auth={repo:REPO,workflow:WF,engine,tree,dispatcher,workflow_sha256:h,launcher_sha256:h,run_id:a.run_id,cut,mode:a.mode,scope:a.scope,policy_sha256:v.digest(fPolicy)},gitHash=v.digest(gPolicy),dig={f5_policy_sha256:auth.policy_sha256,git_policy_sha256:gitHash},legacy={"manifesto_incremental.json":{sha256:h,bytes:100},[mode==="FULL"?"radar.json":"pulso_privado.json"]:{sha256:h,bytes:200}};
   x.anchor.f5={authority:auth,policyRaw:fPolicy,gitPolicyRaw:gPolicy,gitPolicyHash:gitHash,legacy};
   let art={...x.meta.list.artifacts[0],id:103,name:"fase5-privado"};x.meta.list.artifacts.push(art);x.meta.list.total_count++;x.meta.details[103]=art;
   let rows=Object.fromEntries(v.fLabels.map((label,i)=>[label,{state:"NA",reason:mode==="PULSE"&&v.series[i].period!=="4h"?"NA_NAO_COLETADO":"NA_DIREITO_PENDENTE"}]));
   for(let {id,i} of ids){let last=v.boundary(cut,id.period),path=v.seriesPath(i),value={estado:"AVALIADO",identity:id,known_at_s:decision,valid_until_s:until,first_s:v.boundary(cut,id.period,-1),last_s:last,count:1,input_sha256:h,decision_sha256:h,l1:{estado:"NA",motivo:"NA_AQUECIMENTO"},l6:{estado:"NA",motivo:"NA_DIREITO_PENDENTE"}};x.files[path]=v.canon(value);rows[v.fLabels[i]]={state:"DISPONIVEL",path,measurement:v.measure(x.files[path]),known_at_s:decision,valid_until:until}}
   let quality={escopo:"COBERTURA_TECNICA_F5",tecnico:{estado:"COMPLETO",atualizados:ids.length,esperados:ids.length},known_at_s:decision,valid_until_s:until};
   x.files["f5/quality.json"]=v.canon(quality);
   let d={version:1,status:"PROVISORIO",authorization_operational:false,identity:auth,legacy,local_original:{payload:{sha256:h,bytes:100},manifest:{sha256:h,bytes:100}},decision_s:decision,sidecar_until:side,valid_until:until,sections:rows,quality:{state:"DISPONIVEL",path:"f5/quality.json",measurement:v.measure(x.files["f5/quality.json"]),valid_until:until},...dig};
   x.files["f5/index.json"]=v.canon(d);x.receipt.version=2;x.receipt.fase5={index:v.measure(x.files["f5/index.json"]),artifact:v.artifacts(a,x.meta,now,true)["fase5-privado"],valid_until:until,...dig};let l=v.fLabels[ids[0].i];x.f5Labels=[l,"quality",v.fLabels[2]];x.seal();

   let val=v.parse('{"rsi14":42.5}',128);x.files[x.part]=v.canon({items:[{section:x.label,path:["rsi14"],value:val.rsi14}]});x.index.files[x.part]=v.measure(x.files[x.part]);x.index.sections[x.label].value=v.measure(v.canon(val));
   const wf="synthetic pinned workflow B1 F5\n",launch=Object.entries({ENGINE:engine,TRADER_POLICY_SHA256:a.policy_sha256,F5_POLICY_SHA256:auth.policy_sha256,F5_GIT_POLICY_SHA256:gitHash}).map(([k,z])=>k+' = "'+z+'"\n').join("")+baseBlock()+declaration("F5_POLICY",fPolicy)+declaration("F5_GIT_POLICY",gPolicy);
   auth.workflow_sha256=v.digest(wf);auth.launcher_sha256=v.digest(launch);x.files["f5/index.json"]=v.canon(d);x.receipt.fase5.index=v.measure(x.files["f5/index.json"]);x.seal();
   const release={engine,dispatcher,engineTree:tree,basePolicyHash:a.policy_sha256,workflowHash:auth.workflow_sha256,launcherHash:auth.launcher_sha256,f5PolicyHash:auth.policy_sha256,f5GitPolicyHash:gitHash};
   const payload={version:1,type:"legacy_upload_inputs",identity:a,release:{workflow_sha256:release.workflowHash,launcher_sha256:release.launcherHash,f5_policy_sha256:release.f5PolicyHash,f5_git_policy_sha256:release.f5GitPolicyHash},files:legacy,artifact:{name:"radar-privado",producer_step:"coleta",upload_step:"artefato_radar"}};
   const marker="RADAR_LEGACY_ATTESTATION_V1 "+v.canon(payload);
   let step=(number,name,s,e)=>({number,name,status:"completed",conclusion:"success",started_at:time(cut+s),completed_at:time(cut+e)});
   const jobs={total_count:1,jobs:[{id:501,name:"coletar",run_id:101,run_attempt:1,head_sha:dispatcher,head_branch:"main",status:"completed",conclusion:"success",run_url:"https://api.github.com/repos/"+REPO+"/actions/runs/101",started_at:time(cut-5),completed_at:time(cut+100),steps:[step(1,"Set up job",-5,-3),step(2,"Gerar relatório sincronizado e histórico licenciado",-3,55),step(3,"Run actions/upload-artifact@v7",55,70),step(4,"Complete job",70,100)]}]};
   const raw=[[-5,"Setup"],[-3,"##[group]Run set -euo pipefail"],[-2,"\x1b[36;1mpython scripts/coletar-radar.py relatorios || status=$?\x1b[0m"],[-1,"##[endgroup]"],[20,marker],[54,"fase=geracao_relatorio segundos=57 status=0"],[55,"##[group]Run actions/upload-artifact@v7"],[56,"  name: radar-privado"],[57,"##[endgroup]"],[61,"SHA256 digest of uploaded artifact is "+h],[62,"Artifact radar-privado successfully finalized. Artifact ID 102"],[63,"Artifact radar-privado has been successfully uploaded! Final size is 123 bytes. Artifact ID is 102"],[99,"Cleaning up orphan processes"]].map(([n,s])=>time(cut+n).replace("Z",".1234567Z")+" "+s).join("\n")+"\n";
   const root="https://api.github.com/repos/"+REPO,ai="https://api.github.com/repos/Tawfik-Metwally/crypto-radar-ai",general=root+"/actions/artifacts?per_page=10&page=1",listPath=root+"/actions/runs?branch=main&event=workflow_dispatch&per_page=10&page=1",branchPath=root+"/branches?per_page=100";
   const routes={[root]:x.meta.repo,[branchPath]:[{name:REF,commit:{sha:commit}}],[root+"/git/commits/"+commit]:{sha:commit,tree:{sha:tree}},[root+"/git/trees/"+tree+"?recursive=1"]:x.meta.tree,[root+"/actions/workflows/kraken-privado.yml"]:x.meta.workflow,[listPath]:{total_count:1,workflow_runs:[x.meta.run]},[root+"/actions/runs/101"]:x.meta.run,[ai+"/git/commits/"+engine]:{sha:engine,tree:{sha:tree}},[root+"/actions/runs/101/jobs?filter=latest&per_page=10&page=1"]:jobs,[root+"/actions/runs/101/artifacts?per_page=10&page=1"]:x.meta.list,[general]:copy(x.meta.list)};

   const f=dispatcherFixture(wf,launch),pins={...release,codeAuthority:f.policy};delete pins.dispatcher;
   routes[root+"/git/commits/"+f.baseline]={sha:f.baseline,tree:{sha:f.b.sha},parents:[]};
   routes[root+"/git/commits/"+dispatcher]={sha:dispatcher,tree:{sha:f.next.sha},parents:[{sha:f.baseline}]};
   routes[root+"/git/trees/"+f.b.sha+"?recursive=1"]=f.b;
   routes[root+"/git/trees/"+f.next.sha+"?recursive=1"]=f.next;
   let calls=[],stages=[],tick=now,cursor=[],log=raw,change=0,phase=0,modify=(url,r)=>r,viewReads=0;
   const consumer=createConnectorConsumer(createVerifier),opts={release:pins,seenRuns:[],now,clock:()=>tick,labels:x.labels,f5Labels:[l,"quality",v.fLabels[2]],fixture:true,
     readCursor:()=>{throw Error("must use authenticated cursor file")},
     fetch:async({url})=>{calls.push(url);yes(Object.hasOwn(routes,url));let r=modify(url,copy(routes[url]));if(url===general){phase++;if(phase===change)r.artifacts=r.artifacts.map(a=>a.name==="fase5-privado"?{...a,expired:true}:a)}return {result:{content:JSON.stringify(r)}}},
     fetchFile:async({repository_full_name,path,ref})=>{calls.push(path);let s;if(repository_full_name==="Tawfik-Metwally/crypto-radar-knowledge"){yes(ref==="main"&&path==="research/DEC276_CURSOR_DIAGNOSTICO.json");s=JSON.stringify({version:1,namespace:"DEC276-CONSUMO-REAL-DIAG",authorization_operational:false,seenRuns:cursor})}else if(ref===dispatcher){s=path===WF?wf:launch}else{yes(ref===commit);viewReads++;s=x.files[path]}return {result:{content:s,sha:v.oid(s),encoding:"utf-8"}}},
     fetchJobLogs:async()=>{calls.push("log");return {result:{content:log}}}};
   async function complete(s){let o;do{o=await s.advance();if(o.state==="CONTINUE"){yes(o.descriptor.phaseCalls<=14&&o.descriptor.phaseBytes<=8*1024*1024);stages.push(o.descriptor.stage)}}while(o.state==="CONTINUE");return o}
   let out=await complete(consumer.startAutonomous(opts));yes(out.state==="DIAGNOSTICO"&&out.sections[x.label].data.rsi14===42.5&&out.fase5.state==="DISPONIVEL"&&out.dispatcher_authority.dispatcher===dispatcher&&out.dispatcher_authority.baselineCommit===f.baseline&&out.dispatcher_authority.changedPaths.length===3&&out.transport.authorityCalls===4&&out.transport.callCount===calls.length&&out.transport.cursorBytes>0&&out.authorization_operational===false&&stages.join(",")==="DISCOVERY,AUTHORITY,PREFLIGHT,ANCHORS,SELECTED");
   results.push({dynamicTransport:out.transport,stages:[...stages],viewBytes:out.bytes});
   // Forged baseline in log: actual official run identity must prevail.
   log=raw.replace(marker,"RADAR_LEGACY_ATTESTATION_V1 "+v.canon({...payload,identity:{...a,dispatcher:f.baseline}}));viewReads=0;await reject(()=>complete(consumer.startAutonomous(opts)));yes(viewReads===0);log=raw;
   log=raw.replace(marker,"RADAR_LEGACY_ATTESTATION_V1 "+v.canon({...payload,release:{...payload.release,launcher_sha256:h}}));await reject(()=>complete(consumer.startAutonomous(opts)));yes(viewReads===0);log=raw;
   // Authority failures stop before launcher, log and View.
   let changed=f.build({...f.files,[WF]:"bad"});routes[root+"/git/trees/"+changed.sha+"?recursive=1"]=changed;
   modify=(url,r)=>url===root+"/git/commits/"+dispatcher?{...r,tree:{sha:changed.sha}}:r;
   let n=calls.length;await reject(()=>complete(consumer.startAutonomous(opts)));yes(!calls.slice(n).includes("log")&&!calls.slice(n).includes(WF)&&viewReads===0);modify=(url,r)=>r;
   for(let p of [listPath,branchPath]){
     let s=consumer.startAutonomous(opts);for(let i=0;i<5;i++)await s.advance();modify=(url,r)=>url!==p?r:p===listPath?{...r,workflow_runs:[{...r.workflow_runs[0],head_sha:f.baseline}]}:[{name:REF,commit:{sha:"0".repeat(40)}}];await reject(()=>s.advance());modify=(url,r)=>r
   }
   for(let kind of ["clock","cursor"]){let s=consumer.startAutonomous(opts);await s.advance();if(kind==="clock")tick=now+600;else cursor=[101];await reject(()=>s.advance());tick=now;cursor=[]}
   for(let n of [1,2]){phase=0;change=n;let r=await complete(consumer.startAutonomous(opts));yes(r.sections[x.label].data.rsi14===42.5&&r.fase5.reason==="NA_VINCULO_INVALIDO");if(n===1)yes(!r.reads.some(p=>p.startsWith("f5/")))}
   phase=0;change=0;
   // Oversize metadata on authority path: no parsing or View.
   modify=(url,r)=>url===root+"/git/trees/"+f.b.sha+"?recursive=1"?{...r,padding:"x".repeat(2*1024*1024)}:r;
   let s=consumer.startAutonomous(opts);await s.advance();viewReads=0;await reject(()=>s.advance());yes(viewReads===0);modify=(url,r)=>r;
   // Exact-pin compatibility is exercised with the new synthetic fixture,
   // no rerun of accepted groups. The old assisted path is unchanged.
   const exactRoutes={...routes,[root+"/commits/"+commit]:x.meta.commit,[ai+"/commits/"+engine]:{sha:engine,commit:{tree:{sha:tree}}}};
   const assisted=await consumer.consume({fetch:async({url})=>({result:{content:JSON.stringify(exactRoutes[url])}}),fetchFile:opts.fetchFile,release,evidence:x.anchor,now,clock:()=>now,seenRuns:[],labels:x.labels,f5Labels:[l],fixture:true});
   yes(assisted.sections[x.label].data.rsi14===42.5&&assisted.fase5.state==="DISPONIVEL"&&!assisted.dispatcher_authority);
 });

 await test("Dispatcher V2 compact DAG ancestry and exact endpoints",async()=>{
   const f=dispatcherFixture("wf","launcher"),auth=createDispatcherAuthority(v),copy=x=>JSON.parse(JSON.stringify(x)),p={...f.policy,version:2};
   const root="https://api.github.com/repos/"+REPO,cmp="/compare/"+f.baseline+"..."+dispatcher,other="2".repeat(40);
   let compare={url:root+cmp,base_commit:{sha:f.baseline},merge_base_commit:{sha:f.baseline},status:"ahead",ahead_by:12000,behind_by:0,total_commits:12000,commits:[{sha:other}]};
   let headCommit={sha:dispatcher,tree:{sha:f.next.sha},parents:[{sha:other},{sha:"3".repeat(40)}]},baseCommit={sha:f.baseline,tree:{sha:f.b.sha},parents:[]};
   let calls=[],b=f.b,d=f.next;
   const get=async path=>{calls.push(path);if(path===cmp+"?per_page=1&page=2")return copy(compare);if(path==="/git/commits/"+f.baseline)return copy(baseCommit);if(path==="/git/commits/"+dispatcher)return copy(headCommit);if(path==="/git/trees/"+b.sha+"?recursive=1")return copy(b);if(path==="/git/trees/"+d.sha+"?recursive=1")return copy(d);throw Error("route")};
   const resolve=()=>auth.resolve({get,policy:p,dispatcher});
   let r=await resolve();yes(r.proof.version===2&&r.proof.ancestry==="GITHUB_COMPARE_DAG"&&r.proof.linearHistoryProven===false&&r.proof.aheadBy===12000&&r.proof.changedPaths.length===3&&calls.length===5);
   results.push({dagAhead:r.proof.aheadBy,dagCalls:calls.length,mergeAcceptedExplicitly:true});
   await reject(()=>auth.resolve({get,policy:f.policy,dispatcher}));
   const saved=copy(compare),hc=copy(headCommit);
   for(let mutate of [x=>x.behind_by=1,x=>x.status="diverged",x=>x.merge_base_commit.sha=other,x=>x.base_commit.sha=other,x=>x.total_commits=1,x=>x.ahead_by=0,x=>x.ahead_by=1.5,x=>delete x.total_commits,x=>x.truncated=true,x=>x.too_large=true,x=>x.files=[],x=>x.url=root+"/compare/main..."+dispatcher,x=>x.commits=[],x=>x.commits.push({sha:dispatcher}),x=>x.commits[0].sha=f.baseline]){
     compare=copy(saved);mutate(compare);await reject(resolve)
   }
   compare=copy(saved);compare.ahead_by=compare.total_commits=1;compare.commits=[];headCommit={...hc,parents:[{sha:f.baseline}]};calls=[];r=await resolve();yes(r.proof.aheadBy===1&&calls.length===5);
   compare.commits=[{sha:dispatcher}];await reject(resolve);compare.commits=[];headCommit=hc;await reject(resolve);
   compare=copy(saved);compare.ahead_by=compare.total_commits=2;compare.commits=[{sha:dispatcher}];r=await resolve();yes(r.proof.aheadBy===2);compare.commits=[{sha:other}];await reject(resolve);
   compare=copy(saved);headCommit=hc;
   await reject(()=>auth.resolve({get:async path=>{if(path.startsWith("/compare/"))throw Error("422");return get(path)},policy:p,dispatcher}));
   for(let path of [WF,"scripts/coletar-radar.py","scripts/pin.txt","scripts/policy.json","config/settings.json","carteira/decisao-inicial.json"]){
     d=f.build({...f.files,[path]:"changed"});headCommit={...hc,tree:{sha:d.sha}};await reject(resolve)
   }
   d=f.next;headCommit=hc;
   let orig=copy(d);for(let mut of [x=>x.truncated=true,x=>x.tree.pop(),x=>x.tree.push(x.tree[0]),x=>x.tree.find(e=>e.path===WF).mode="100755",x=>x.tree.find(e=>e.path===WF).sha=other]){d=copy(orig);mut(d);await reject(resolve)}
   d=orig;baseCommit={...baseCommit,tree:{sha:d.sha}};await reject(resolve);baseCommit={sha:f.baseline,tree:{sha:b.sha},parents:[]};
   const identicalPath="/compare/"+f.baseline+"..."+f.baseline;
   calls=[];const equal=await auth.resolve({policy:p,dispatcher:f.baseline,get:async path=>{if(path===identicalPath+"?per_page=1&page=2"){calls.push(path);return {url:root+identicalPath,base_commit:{sha:f.baseline},merge_base_commit:{sha:f.baseline},status:"identical",ahead_by:0,behind_by:0,total_commits:0,commits:[]}}return get(path)}});
   yes(equal.proof.aheadBy===0&&equal.proof.changedPaths.length===0&&calls.length===3);
   results.push({dagIdenticalCalls:calls.length,dagDirectCalls:5});
 });
 await test("B2 scaled full pagination and unchanged gates",async()=>{
   const x=mk(),a=x.anchor.identity,meta={repo:x.meta.repo,workflow:x.meta.workflow,run:x.meta.run},am=createArtifactMetadata(v),art=x.meta.list.artifacts[0],copy=y=>JSON.parse(JSON.stringify(y));
   let others=Array.from({length:899},(_,i)=>({...copy(art),id:200+i,name:i%3?"unrelated":"radar-privado",workflow_run:{...art.workflow_run,id:55}})),all=[...others,copy(art)],calls=0;
   async function read(rows=all,mut=(p)=>p,scale=true){
     calls=0;return am.read(async(path,budget)=>{
       calls++;let p;if(path.includes("/runs/"))p=copy(x.meta.list);else{let m=/per_page=(\d+)&page=(\d+)$/.exec(path),size=+m[1],page=+m[2];p=mut({total_count:rows.length,artifacts:copy(rows.slice((page-1)*size,page*size))},page)}
       budget.remaining-=v.utf8(JSON.stringify(p)).length;yes(budget.remaining>=0);return p
     },a.run_id,scale)
   }
   let first=await read();yes(first.pages===9&&first.repoTotal===900&&calls===10&&am.validate(a,meta,first,now)["radar-privado"].id===102);
   results.push({scaledRows:first.repoTotal,scaledPages:first.pages,scaledCalls:calls,scaledBytes:first.bytes});
   await reject(()=>read([...all,{...art,id:2000}]));
   await reject(()=>read(all,(p,page)=>page===2?{...p,total_count:901}:p));
   await reject(()=>read(all,(p,page)=>page===9?{...p,artifacts:p.artifacts.slice(1)}:p));
   await reject(()=>read(all,(p,page)=>page===9?{...p,artifacts:[all[0],...p.artifacts.slice(1)]}:p));
   await reject(()=>read(all,(p,page)=>page===1?{...p,truncated:true}:p));
   let missing=await read(others);await reject(()=>am.validate(a,meta,missing,now));
   let extra=await read([...others.slice(1),art,{...art,id:2000,name:"historico-radar-privado"}]);await reject(()=>am.validate(a,meta,extra,now));
   let changed=await read([...others,{...art,expired:true}]);await reject(()=>am.stable(a,meta,first,changed,now));
   let same=await read();yes(am.stable(a,meta,first,same,now)["radar-privado"].id===102);
   await reject(()=>read(all,undefined,false));
 });

 await test("Dispatcher V2 persistent host integration and limits",async()=>{
  const mode="FULL",time=n=>new Date(n*1000).toISOString().replace(".000Z","Z"),copy=o=>JSON.parse(JSON.stringify(o));
   let x=mk(),a=x.anchor.identity,decision=cut+20,side=decision+86400,until=cut+3600;
   if(mode==="PULSE"){
    a.mode=mode;a.requested="AUTO";
    let cat=v.catalog(mode);x.index.sections=Object.fromEntries(Object.entries(cat).map(([k,p])=>[k,{source:p[0],path:p.slice(1),state:"NA",reason:"NA_DIREITO_PENDENTE"}]));
    x.index.files={};delete x.files[x.part];delete x.files["parts/00001.json"];
    x.index.coverage={section:"technical/cobertura",state:"NA",reason:"NA_DIREITO_PENDENTE"};
    let dt=new Date((cut+7200)*1000).toISOString().replace(".000Z","Z");
    x.index.context={estado:"REFERENCIA_FULL",referencia_utc:new Date((cut-3600)*1000).toISOString().replace(".000Z","Z"),expira_em_utc:dt,artefato_origem:{id:99,sha256:h,expira_em_utc:dt},origem:{run_id:99,motor_sha:engine,workflow_sha:dispatcher,radar_sha256:h},sha256:h};
    let o=JSON.parse(x.files["overview.json"]);o.identity=a;o.context=x.index.context;o.coverage=x.index.coverage;x.files["overview.json"]=v.canon(o);x.index.overview=v.measure(x.files["overview.json"]);x.receipt.overview=x.index.overview;x.labels=["technical/cobertura"];
   }else{a.requested="FULL";let o=JSON.parse(x.files["overview.json"]);o.identity=a;x.files["overview.json"]=v.canon(o);x.index.overview=v.measure(x.files["overview.json"]);x.receipt.overview=x.index.overview}
   let ids=v.series.map((id,i)=>({id,i})).filter(({id})=>id.period==="4h"||mode==="FULL"&&id.period==="1d"),all=v.series.filter(id=>["4h","1d"].includes(id.period));
   let fPolicy=v.canon({version:1,scope:a.scope,purpose:"ANALISE_PESSOAL_NAO_COMERCIAL",grants:all.map(identity=>({identity,from_s:cut-2*86400,until_s:until,decision_sha256:h,rights:{calculation:true,derived:true,private_export:true,ai:true,textual:false,quality:true,reuse:false}}))});
   let gPolicy=v.canon({version:1,scope:a.scope,purpose:"TRADER_F5_PESSOAL_NAO_COMERCIAL",grants:all.map(identity=>({identity,from_s:cut-2*86400,until_s:until,evidence:h,rights:{git_storage:true,ai_analysis:true,derived_export:true,reuse:false}}))});
   let auth={repo:REPO,workflow:WF,engine,tree,dispatcher,workflow_sha256:h,launcher_sha256:h,run_id:a.run_id,cut,mode:a.mode,scope:a.scope,policy_sha256:v.digest(fPolicy)},gitHash=v.digest(gPolicy),dig={f5_policy_sha256:auth.policy_sha256,git_policy_sha256:gitHash},legacy={"manifesto_incremental.json":{sha256:h,bytes:100},[mode==="FULL"?"radar.json":"pulso_privado.json"]:{sha256:h,bytes:200}};
   x.anchor.f5={authority:auth,policyRaw:fPolicy,gitPolicyRaw:gPolicy,gitPolicyHash:gitHash,legacy};
   let art={...x.meta.list.artifacts[0],id:103,name:"fase5-privado"};x.meta.list.artifacts.push(art);x.meta.list.total_count++;x.meta.details[103]=art;
   let rows=Object.fromEntries(v.fLabels.map((label,i)=>[label,{state:"NA",reason:mode==="PULSE"&&v.series[i].period!=="4h"?"NA_NAO_COLETADO":"NA_DIREITO_PENDENTE"}]));
   for(let {id,i} of ids){let last=v.boundary(cut,id.period),path=v.seriesPath(i),value={estado:"AVALIADO",identity:id,known_at_s:decision,valid_until_s:until,first_s:v.boundary(cut,id.period,-1),last_s:last,count:1,input_sha256:h,decision_sha256:h,l1:{estado:"NA",motivo:"NA_AQUECIMENTO"},l6:{estado:"NA",motivo:"NA_DIREITO_PENDENTE"}};x.files[path]=v.canon(value);rows[v.fLabels[i]]={state:"DISPONIVEL",path,measurement:v.measure(x.files[path]),known_at_s:decision,valid_until:until}}
   let quality={escopo:"COBERTURA_TECNICA_F5",tecnico:{estado:"COMPLETO",atualizados:ids.length,esperados:ids.length},known_at_s:decision,valid_until_s:until};
   x.files["f5/quality.json"]=v.canon(quality);
   let d={version:1,status:"PROVISORIO",authorization_operational:false,identity:auth,legacy,local_original:{payload:{sha256:h,bytes:100},manifest:{sha256:h,bytes:100}},decision_s:decision,sidecar_until:side,valid_until:until,sections:rows,quality:{state:"DISPONIVEL",path:"f5/quality.json",measurement:v.measure(x.files["f5/quality.json"]),valid_until:until},...dig};
   x.files["f5/index.json"]=v.canon(d);x.receipt.version=2;x.receipt.fase5={index:v.measure(x.files["f5/index.json"]),artifact:v.artifacts(a,x.meta,now,true)["fase5-privado"],valid_until:until,...dig};let l=v.fLabels[ids[0].i];x.f5Labels=[l,"quality",v.fLabels[2]];x.seal();

   let val=v.parse('{"rsi14":42.5}',128);x.files[x.part]=v.canon({items:[{section:x.label,path:["rsi14"],value:val.rsi14}]});x.index.files[x.part]=v.measure(x.files[x.part]);x.index.sections[x.label].value=v.measure(v.canon(val));
   const wf="synthetic pinned workflow B1 F5\n",launch=Object.entries({ENGINE:engine,TRADER_POLICY_SHA256:a.policy_sha256,F5_POLICY_SHA256:auth.policy_sha256,F5_GIT_POLICY_SHA256:gitHash}).map(([k,z])=>k+' = "'+z+'"\n').join("")+baseBlock()+declaration("F5_POLICY",fPolicy)+declaration("F5_GIT_POLICY",gPolicy);
   auth.workflow_sha256=v.digest(wf);auth.launcher_sha256=v.digest(launch);x.files["f5/index.json"]=v.canon(d);x.receipt.fase5.index=v.measure(x.files["f5/index.json"]);x.seal();
   const release={engine,dispatcher,engineTree:tree,basePolicyHash:a.policy_sha256,workflowHash:auth.workflow_sha256,launcherHash:auth.launcher_sha256,f5PolicyHash:auth.policy_sha256,f5GitPolicyHash:gitHash};
   const payload={version:1,type:"legacy_upload_inputs",identity:a,release:{workflow_sha256:release.workflowHash,launcher_sha256:release.launcherHash,f5_policy_sha256:release.f5PolicyHash,f5_git_policy_sha256:release.f5GitPolicyHash},files:legacy,artifact:{name:"radar-privado",producer_step:"coleta",upload_step:"artefato_radar"}};
   const marker="RADAR_LEGACY_ATTESTATION_V1 "+v.canon(payload);
   let step=(number,name,s,e)=>({number,name,status:"completed",conclusion:"success",started_at:time(cut+s),completed_at:time(cut+e)});
   const jobs={total_count:1,jobs:[{id:501,name:"coletar",run_id:101,run_attempt:1,head_sha:dispatcher,head_branch:"main",status:"completed",conclusion:"success",run_url:"https://api.github.com/repos/"+REPO+"/actions/runs/101",started_at:time(cut-5),completed_at:time(cut+100),steps:[step(1,"Set up job",-5,-3),step(2,"Gerar relatório sincronizado e histórico licenciado",-3,55),step(3,"Run actions/upload-artifact@v7",55,70),step(4,"Complete job",70,100)]}]};
   const raw=[[-5,"Setup"],[-3,"##[group]Run set -euo pipefail"],[-2,"\x1b[36;1mpython scripts/coletar-radar.py relatorios || status=$?\x1b[0m"],[-1,"##[endgroup]"],[20,marker],[54,"fase=geracao_relatorio segundos=57 status=0"],[55,"##[group]Run actions/upload-artifact@v7"],[56,"  name: radar-privado"],[57,"##[endgroup]"],[61,"SHA256 digest of uploaded artifact is "+h],[62,"Artifact radar-privado successfully finalized. Artifact ID 102"],[63,"Artifact radar-privado has been successfully uploaded! Final size is 123 bytes. Artifact ID is 102"],[99,"Cleaning up orphan processes"]].map(([n,s])=>time(cut+n).replace("Z",".1234567Z")+" "+s).join("\n")+"\n";
   const root="https://api.github.com/repos/"+REPO,ai="https://api.github.com/repos/Tawfik-Metwally/crypto-radar-ai",general=root+"/actions/artifacts?per_page=10&page=1",listPath=root+"/actions/runs?branch=main&event=workflow_dispatch&per_page=10&page=1",branchPath=root+"/branches?per_page=100";
   const routes={[root]:x.meta.repo,[branchPath]:[{name:REF,commit:{sha:commit}}],[root+"/git/commits/"+commit]:{sha:commit,tree:{sha:tree}},[root+"/git/trees/"+tree+"?recursive=1"]:x.meta.tree,[root+"/actions/workflows/kraken-privado.yml"]:x.meta.workflow,[listPath]:{total_count:1,workflow_runs:[x.meta.run]},[root+"/actions/runs/101"]:x.meta.run,[ai+"/git/commits/"+engine]:{sha:engine,tree:{sha:tree}},[root+"/actions/runs/101/jobs?filter=latest&per_page=10&page=1"]:jobs,[root+"/actions/runs/101/artifacts?per_page=10&page=1"]:x.meta.list,[general]:copy(x.meta.list)};

   const f=dispatcherFixture(wf,launch),pins={...release,codeAuthority:{...f.policy,version:2}};delete pins.dispatcher;
   routes[root+"/git/commits/"+f.baseline]={sha:f.baseline,tree:{sha:f.b.sha},parents:[]};
   routes[root+"/git/commits/"+dispatcher]={sha:dispatcher,tree:{sha:f.next.sha},parents:[{sha:f.baseline}]};
   routes[root+"/git/trees/"+f.b.sha+"?recursive=1"]=f.b;
   routes[root+"/git/trees/"+f.next.sha+"?recursive=1"]=f.next;

   const comparePath=root+"/compare/"+f.baseline+"..."+dispatcher+"?per_page=1&page=2";
   routes[comparePath]={url:comparePath.split("?")[0],base_commit:{sha:f.baseline},merge_base_commit:{sha:f.baseline},status:"ahead",ahead_by:12345,behind_by:0,total_commits:12345,commits:[{sha:"2".repeat(40)}]};
   const baseRows=copy(x.meta.list.artifacts),others=Array.from({length:898},(_,i)=>({...copy(baseRows[0]),id:200+i,workflow_run:{...baseRows[0].workflow_run,id:55}}));
   let repoRows=[...others,...baseRows],calls=[],bytes=0,stages=[],tick=now,cursor=[],log=raw,change=0,snapshot=0,modify=(url,r)=>r,viewReads=0;
   const consumer=createConnectorConsumer(createVerifier);
   function response(s,blob=false){bytes+=v.utf8(s).length;return blob?{result:{content:s,sha:v.oid(s),encoding:"utf-8"}}:{result:{content:s}}}
   const opts={release:pins,seenRuns:[],now,clock:()=>tick,labels:x.labels,f5Labels:[l,"quality",v.fLabels[2]],fixture:true,
     fetch:async({url})=>{calls.push(url);let r;if(url.includes("/actions/artifacts?per_page=100&page=")){let page=Number(url.split("=").pop());if(page===1)snapshot++;r={total_count:repoRows.length,artifacts:copy(repoRows.slice((page-1)*100,page*100))};if(snapshot===change)r.artifacts=r.artifacts.map(a=>a.name==="fase5-privado"&&a.workflow_run.id===101?{...a,expired:true}:a)}else{yes(Object.hasOwn(routes,url));r=copy(routes[url])}return response(JSON.stringify(modify(url,r)))},
     fetchFile:async({repository_full_name,path,ref})=>{calls.push(path);let s;if(repository_full_name==="Tawfik-Metwally/crypto-radar-knowledge"){yes(ref==="main"&&path==="research/DEC276_CURSOR_DIAGNOSTICO.json");s=JSON.stringify({version:1,namespace:"DEC276-CONSUMO-REAL-DIAG",authorization_operational:false,seenRuns:cursor})}else if(ref===dispatcher){s=path===WF?wf:launch}else{yes(ref===commit);viewReads++;s=x.files[path]}return response(s,true)},
     fetchJobLogs:async()=>{calls.push("log");return response(log)}};
   async function complete(s){let o;do{o=await s.advance();if(o.state==="CONTINUE"){yes(o.descriptor.phaseCalls<=14&&o.descriptor.phaseBytes<=8*1024*1024);stages.push({stage:o.descriptor.stage,calls:o.descriptor.phaseCalls,bytes:o.descriptor.phaseBytes})}}while(o.state==="CONTINUE");return o}
   let out=await complete(consumer.startAutonomous(opts));
   yes(out.state==="DIAGNOSTICO"&&out.sections[x.label].data.rsi14===42.5&&out.fase5.state==="DISPONIVEL"&&out.dispatcher_authority.version===2&&out.dispatcher_authority.dispatcher===dispatcher&&out.dispatcher_authority.aheadBy===12345&&out.transport.authorityCalls===5&&out.transport.callCount===calls.length&&out.transport.byteCount===bytes&&out.transport.finalPhaseCalls===14&&out.transport.callCount<=60&&out.transport.artifactRepoPages===18&&!out.authorization_operational);
   results.push({v2Scale:out.transport,stages,viewBytes:out.bytes});
   repoRows=baseRows;calls=[];bytes=0;snapshot=0;
   out=await consumer.runAutonomous(opts);yes(out.state==="DIAGNOSTICO"&&out.transport.phases===6&&out.transport.callCount===calls.length&&out.transport.byteCount===bytes);
   results.push({v2Small:out.transport});
   snapshot=0;change=2;out=await consumer.runAutonomous(opts);yes(out.sections[x.label].data.rsi14===42.5&&out.fase5.reason==="NA_VINCULO_INVALIDO");change=0;snapshot=0;
   log=raw.replace(marker,"RADAR_LEGACY_ATTESTATION_V1 "+v.canon({...payload,identity:{...a,dispatcher:f.baseline}}));viewReads=0;await reject(()=>consumer.runAutonomous(opts));yes(viewReads===0);log=raw;
   for(let p of [listPath,branchPath]){
     let s=consumer.startAutonomous(opts);for(let i=0;i<5;i++)await s.advance();modify=(url,r)=>url!==p?r:p===listPath?{...r,workflow_runs:[{...r.workflow_runs[0],head_sha:f.baseline}]}:[{name:REF,commit:{sha:"0".repeat(40)}}];await reject(()=>s.advance());modify=(url,r)=>r
   }
   let s=consumer.startAutonomous(opts);await s.advance();cursor=[101];await reject(()=>s.advance());cursor=[];
   s=consumer.startAutonomous(opts);await s.advance();tick=now+600;await reject(()=>s.advance());tick=now;
   repoRows=[...others,...baseRows,{...baseRows[0],id:9999}];viewReads=0;await reject(()=>consumer.runAutonomous(opts));yes(viewReads===0);repoRows=baseRows;
   modify=(url,r)=>url===comparePath?{...r,padding:"x".repeat(2*1024*1024)}:r;
   viewReads=0;await reject(()=>consumer.runAutonomous(opts));yes(viewReads===0);
 });

 // DEC277 invented records; these are JS fixtures, not Python oracle outputs.
 const raw277=x=>JSON.stringify(x,(k,y)=>y&&typeof y==="object"&&!Array.isArray(y)?Object.fromEntries(Object.keys(y).sort().map(k=>[k,y[k]])):y);
 const typed277=x=>v.parse(raw277({value:x}),2*1024*1024).value;
 const time277=n=>new Date(n*1000).toISOString().replace(".000Z","Z");
 const clone277=x=>JSON.parse(JSON.stringify(x));
 const windows277={"15m":["5m",3],"1h":["5m",12],"4h":["5m",48],"12h":["5m",144],"24h":["15m",96],"7d":["1h",168]},horizons277={"1h":["1h",1],"4h":["1h",4],"12h":["1h",12],"24h":["1h",24],"48h":["1h",48],"7d":["1h",168],"30d":["1d",30]};
 const eligible277=p=>!(p.includes("divergencias")||p.includes("estrutura_pivos")||p.includes("preco_volume")||p.includes("niveis_dinamicos")||["liquidacoes_15m","oi_historico_15m"].includes(p.at(-1)));
 function sample277(p){
   let s=p[0],k=p.at(-1),m=p[2],period=p[4],end=q=>v.boundary(cut,q),at=(q,j)=>time277(v.boundary(cut,q,j)),ev=epoch=>time277(epoch);
   function pivot(q,kind,offset=-6,price=100){return {inicio_utc:at(q,offset),preco:price,tipo:kind,confirmado_em_utc:at(q,offset+3)}}
   if(p.includes("divergencias")){
     let a={...pivot(period,"fundo",-9,100),indicador:25},b={...pivot(period,"fundo",-5,95),indicador:40},x=Date.parse(a.inicio_utc)/1000,y=Date.parse(b.inicio_utc)/1000;
     return {estado:"CONFIRMADO",pares_avaliados:2,eventos:[{id:m+"/"+period+"/"+k+"/altista_classica/"+x+"/"+y,periodo:period,indicador:k,tipo:"altista_classica",estado:"CONFIRMADO",pivos:[a,b],distancia_barras:4,distancia_segundos:y-x,nivel_invalidacao:95,invalidado_em_utc:null}]};
   }
   if(p.includes("estrutura_pivos")){
     if(k!=="eventos")return pivot(period,k==="resistencia"?"topo":"fundo");
     let pv=pivot(period,"topo",-6,100),start=v.boundary(cut,period,-1),x=Date.parse(pv.inicio_utc)/1000;
     return [{id:m+"/"+period+"/estrutura/topo/"+x+"/"+start,tipo:"BOS",direcao:"altista",tendencia_anterior:"altista",ocorrido_em_utc:ev(start),confirmado_em_utc:at(period,0),pivo:pv,limiar:101,atr_anterior:2,acompanhamento:{estado:"EM FORMAÇÃO",janela_candles:12,margem:1,toque_em_utc:null,resolvido_em_utc:null}}]
   }
   if(k==="triangulo")return {linha_superior:110,linha_inferior:90,fechamento:"dentro"};
   if(k==="preco_volume")return {estado:"HIPÓTESE",eventos:[{tipo:"SPRING",direcao:"altista",estado:"HIPÓTESE",ocorrido_em_utc:at(period,-1),observado_em_utc:at(period,0),pivo_referencia:pivot(period,"fundo")}],observacoes:{volume_relativo:2,amplitude_atr_anterior:1.25,posicao_fechamento:0.5,delta_normalizado_base:m.startsWith("BITSTAMP")?null:0.25},cobertura_agressao:m.startsWith("BITSTAMP")?"DADOS INSUFICIENTES":"CONFIRMADO"};
   if(k==="niveis_dinamicos")return {resistencia_usd:120,suporte_inferior_usd:100,suporte_superior_usd:101,invalidacao_usd:96,atr_anterior:4,topo:pivot(period,"topo",-6,120),fundo:pivot(period,"fundo",-6,100),disponiveis_em_utc:at(period,-1)};
   if(p.includes("avwap")){
     let kind=k.replace(/_(1h|4h)$/,""),start=v.boundary(cut,period,-5),known=v.boundary(start,period,period==="4h"?3:1);
     return {estado:"CALCULADO",mercado:m,fonte:"https://data-api.binance.vision/api/v3/klines",produto:"spot",periodo:period,unidade_base:m.split(":")[1].slice(0,-4),unidade_cotacao:"USDT",tipo:kind,id_ancora:m+"/"+period+"/"+kind+"/"+start+"/"+known,anchor_start_utc:ev(start),known_at_utc:ev(known),fim_exclusivo_utc:at(period,0),candles_esperados:5,candles_validos:5,valor:100.25,distancia_pct:1.5,inclinacao_pct_1bar:null,cruzamento:"NENHUM"}
   }
   if(p.includes("fluxo_cvd")){
     let [q,c]=windows277[k];if(s==="kraken.json"&&k==="24h"){q="5m";c=288}
     return {estado:"CONFIRMADO",ancora_utc:at(q,-c),fim_utc:at(q,0),cvd_base:2.5,delta_normalizado:0.25,...(s==="kraken.json"?{esperados:c,observados:c,cvd_cotacao:null}:{periodo_fonte:q,cvd_cotacao:250,cvd_base_por_hora:1.25})}
   }
   if(p.includes("forca_relativa")){let [q,c]=horizons277[k];return {estado:"CONFIRMADO",periodo_fonte:q,razao:1.25,variacao_pct:2.5,janela:c,inicio_referencia_utc:at(q,-1-c),inicio_candle_utc:at(q,-1),fim_candle_utc:at(q,0),retorno_ativo_pct:3,retorno_referencia_pct:0.5}}
   if(p[1]==="ranking_altcoins")return [{mercado:"BINANCE:ETHUSDT",variacao_relativa_pct:2.5,retorno_absoluto_pct:3,fim_utc:at("1h",0)}];
   if(p[1]==="analitica_p04_entrega")return "HABILITADO";
   if(p[1]==="cobertura_modulos")return {tecnico_principal:25,tecnico_intradiario:15,tecnico_mensal:5}[p[2]];
   if(s==="coinalyze.json"){
     if(k==="funding_historico_ponderado_diario")return [{fim_exclusivo_utc:at("1d",0),valor_pct_8h_estimado:0.25,exchanges:["binance","okx"],oi_elegivel_usd:1000,participacao_no_oi_observado_pct:75,escopo:"AMOSTRA DE PERPÉTUOS",representatividade:"MAIORIA DO OI OBSERVADO"}];
     if(p.includes("variacoes_oi"))return {exchanges:["binance","okx"],fim_exclusivo_utc:at("15m",0),variacao_pct:1.5};
     if(k.startsWith("cvd_futures_"))return {delta_base:2.5,ancora_utc:at("15m",k.includes("1h")?-4:-16),fim_exclusivo_utc:at("15m",0),exchanges:["binance","okx"]};
     return [{fim_exclusivo_utc:at("15m",0),exchanges:["binance","okx"],...(k==="liquidacoes_15m"?{longs_usd:25,shorts_usd:10}:{oi_usd:1000})}]
   }
   if(s==="kraken.json"){
     if(p.includes("open_interest"))return {estado:"CONFIRMADO",inicio_utc:at("15m",-{"15m":1,"1h":4,"4h":16,"24h":96,"7d":672}[k]),fim_utc:at("15m",0),base_pct:2.5,cotacao_pct:null};
     let c={"15m":3,"1h":12,"4h":48,"24h":288}[k];return {estado:"CONFIRMADO",ancora_utc:at("5m",-c),fim_utc:at("5m",0),esperados:c,observados:c,volume_base:3.5,longs_base:2.5,shorts_base:1,estado_lado:"CONFIRMADO"}
   }
   throw Error("fixture path");
 }
 function base277(p){let k=p.at(-1);if(p[1]==="cobertura")return 45;if(k==="situacao")return "atualizado";if(k==="qualidade_dados")return "CONFIRMADO";if(k==="inicio_fechado_esperado_utc")return time277(v.boundary(cut,p[4],-1));if(k==="tendencia")return "altista";return k.startsWith("rsi")?42.5:2}
 function set277(obj,path,value){let x=obj;for(let k of path.slice(0,-1)){if(!Object.hasOwn(x,k))x[k]={};x=x[k]}x[path.at(-1)]=value}
 function fixture277(selected=v.analyticPaths().filter(eligible277),opts={}){
   let x=mk(),a=x.anchor.identity,cat=v.catalog("FULL",2),policy={version:2,scope:a.scope,purpose:"TRADER_PESSOAL_NAO_COMERCIAL",grants:[...v.baselinePaths(),...selected].map(p=>({source:p[0],path:p.slice(1),from_s:cut-1,until_s:opts.expired?.has(JSON.stringify(p))?cut+110:cut+3600,rights:{git_storage:true,ai_analysis:true,derived_export:true,reuse:false},evidence:h}))};
   if(opts.editPolicy)opts.editPolicy(policy);
   x.anchor.policyRaw=v.canon(policy);a.policy_sha256=v.digest(x.anchor.policyRaw);
   let sections=Object.fromEntries(Object.entries(cat).map(([k,p])=>[k,{source:p[0],path:p.slice(1),state:"NA",reason:"NA_DIREITO_PENDENTE"}])),values={},paths={},deadline={},grants=new Map(policy.grants.map(r=>[JSON.stringify([r.source,...r.path]),r]));
   for(let p of [...v.baselinePaths(),...selected]){
     let label=Object.keys(cat).find(l=>cat[l].every((k,i)=>p[i]===k));if(!label)throw Error("catalog");
     if(opts.only&&!opts.only.includes(label))continue;
     let rel=p.slice(cat[label].length),val=v.analyticPaths().some(q=>JSON.stringify(q)===JSON.stringify(p))?sample277(p):base277(p);
     if(!values[label]){values[label]={};paths[label]=[];deadline[label]=cut+3600}
     set277(values[label],rel,val);paths[label].push(rel);deadline[label]=Math.min(deadline[label],grants.get(JSON.stringify(p))?.until_s??cut+3600);
   }
   // Group pages by market / sidecar asset. No payload for NA rows.
   let buckets=new Map();for(let [l,val] of Object.entries(values)){let key=l.startsWith("market/")?l.split("/").slice(0,2).join("/"):l.startsWith("report/")?"report":l;
     if(!buckets.has(key))buckets.set(key,[]);buckets.get(key).push({section:l,path:[],value:val})}
   for(let k of Object.keys(x.files))delete x.files[k];let measures={},n=0;
   for(let rows of buckets.values()){
     let name="parts/"+String(n++).padStart(5,"0")+".json",raw=raw277({items:rows});x.files[name]=raw;measures[name]=v.measure(raw);
     rows.forEach((o,i)=>{let l=o.section;sections[l]={...sections[l],state:"DISPONIVEL",reason:null,origin_cut:cut,valid_until:deadline[l],reused:false,projection:"PARCIAL",value:v.measure(raw277(o.value)),parts:[{file:name,item:i,path:[]}],grant_paths:paths[l].sort((a,b)=>{for(let i=0;i<Math.min(a.length,b.length);i++){if(a[i]!==b[i])return a[i]<b[i]?-1:1}return a.length-b.length}),limited:false}})
   }
   x.index.version=2;x.index.sections=sections;x.index.files=measures;x.index.coverage={section:"report/cobertura",state:sections["report/cobertura"].state,reason:sections["report/cobertura"].reason};
   const over={version:2,identity:a,authorization_operational:false,producer_status:"PROVISORIO",valid_until:x.index.valid_until,coverage:x.index.coverage,context:x.index.context,families:{},limitations:x.index.limitations,detailed_index:"index.json",page_pattern:"parts/NNNNN.json"};
   x.files["overview.json"]=v.canon(over);x.index.overview=v.measure(x.files["overview.json"]);x.receipt.overview=x.index.overview;
   x.labels=Object.keys(values);x.values=values;x.policy=policy;x.seal();
   x.repack=(label,mutate)=>{let row=sections[label],part=row.parts[0],page=JSON.parse(x.files[part.file]);mutate(page.items[part.item].value);let raw=raw277(page);x.files[part.file]=raw;measures[part.file]=v.measure(raw);row.value=v.measure(raw277(page.items[part.item].value));x.seal()};
   return x
 }
 await test("DEC277 typed analytical paths and causal semantic fixtures",async()=>{
   let positives=0,negatives=0,families={};
   for(let p of v.analyticPaths()){
     let x=sample277(p),shape=v.analyticShape(p),key=p[0]==="radar.json"?p.includes("periodos")?p[5]:p[3]??p[1]:p[0]+"/"+p[3];
     try{yes(v.validateAnalytic(p,raw277({value:x}),cut))}catch(e){throw Error(p.join("/")+" "+e)}
     positives++;families[key]=(families[key]||0)+1;
     let bad=shape.type==="record"||shape.type==="record_union"&&!Array.isArray(x)?{...x,raw:"invented"}:Array.isArray(x)?[...x,...Array(769).fill(null)]:true;
     await reject(()=>v.validateAnalytic(p,raw277({value:bad}),cut));negatives++;
   }
   let p=v.analyticPaths().find(p=>p.includes("1M")&&p.includes("divergencias")),x=sample277(p);
   for(let d of [-1,1]){let y=clone277(x),b=y.eventos[0].pivos[1];b.confirmado_em_utc=time277(v.boundary(Date.parse(b.confirmado_em_utc)/1000,"1M",d));await reject(()=>v.validateAnalytic(p,raw277({value:y}),cut));negatives++}
   for(let state of ["NÃO ATINGIDO","DADOS INSUFICIENTES"])yes(v.validateAnalytic(p,raw277({value:{estado:state,pares_avaliados:state==="NÃO ATINGIDO"?1:0,eventos:[]}}),cut));
   let pv=v.analyticPaths().find(p=>p.includes("preco_volume"));yes(v.validateAnalytic(pv,raw277({value:{estado:"DADOS INSUFICIENTES",eventos:[]}}),cut));
   let q=v.analyticPaths().find(p=>p.includes("avwap"));for(let bad of [{unidade_cotacao:"USD"},{known_at_utc:sample277(q).anchor_start_utc},{fonte:"invented"},{volume_base_total:5}]){await reject(()=>v.validateAnalytic(q,raw277({value:{...sample277(q),...bad}}),cut));negatives++}
   let co=v.analyticPaths().find(p=>p.at(-1)==="funding_historico_ponderado_diario");for(let bad of [["okx","binance"],["binance","binance"],["kraken"]]){let y=sample277(co);y[0].exchanges=bad;await reject(()=>v.validateAnalytic(co,raw277({value:y}),cut));negatives++}
   results.push({analyticalPositivePaths:positives,analyticalNegativeCases:negatives,families});
 });
 await test("DEC277 full grants, selective four assets, expiry and isolation",async()=>{
   let start=Date.now(),x=fixture277(),o=await v.verify(x);
   yes(v.baselinePaths().length===542&&v.analyticPaths().length===493&&x.policy.grants.length===756&&Object.keys(x.index.sections).length===171);
   yes(x.labels.every(l=>o.sections[l].state==="DISPONIVEL"&&raw277(o.sections[l].data)===raw277(x.values[l]))&&o.authorization_operational===false&&o.v3==="NA_VERIFICACAO_INDEPENDENTE");
   results.push({fixtureGrants:x.policy.grants.length,sections:x.labels.length,blobs:o.reads.length,bytes:o.bytes,largestPage:Math.max(...Object.values(x.index.files).map(m=>m.bytes)),elapsedMs:Date.now()-start});
   // Every withheld structural path fails at claim, without reading its section.
   let withheld=v.analyticPaths().filter(p=>!eligible277(p)),groups={};for(let p of withheld){let label=Object.keys(x.index.sections).find(l=>{let r=x.index.sections[l];return [r.source,...r.path].every((s,i)=>p[i]===s)});(groups[label]??=[]).push(p)}
   yes(withheld.length===279);
   for(let [label,ps] of Object.entries(groups)){let row=x.index.sections[label];row.grant_paths.push(...ps.map(p=>p.slice(row.path.length+1)));row.grant_paths.sort((a,b)=>{for(let i=0;i<Math.min(a.length,b.length);i++){if(a[i]!==b[i])return a[i]<b[i]?-1:1}return a.length-b.length})}
   x.seal();let out=await v.verify({...x,labels:Object.keys(groups)});yes(Object.values(out.sections).every(r=>r.reason==="NA_VALIDACAO")&&out.reads.length===3);
   results.push({withheldClaims:withheld.length,withheldSections:Object.keys(groups).length,withheldReadBlobs:out.reads.length});
   let p=v.analyticPaths().find(p=>p.includes("avwap")),label="market/"+p[2]+"/"+p[4],expired=new Set([JSON.stringify(p)]);
   x=fixture277([p],{expired,only:[label]});x.index.sections[label].limited=true;x.seal();out=await v.verify(x);yes(out.sections[label].state==="DISPONIVEL"&&!Object.hasOwn(out.sections[label].data,"avwap")&&out.sections[label].data.rsi14===42.5&&out.sections[label].valid_until===cut+3600&&out.section_limits[label]==="NA_LIMITE");
   x.receipt.artifacts["radar-privado"].expires=cut+200;x.meta.list.artifacts[0].expires_at=time277(cut+200);x.receipt.valid_until=cut+200;x.seal();out=await v.verify(x);yes(out.sections[label].valid_until===cut+200);
   x=fixture277([p],{expired,only:[label]});x.index.sections[label].valid_until=cut+109;x.seal();out=await v.verify(x);yes(out.sections[label].reason==="NA_VALIDACAO"&&out.reads.length===3);
   x=fixture277([p],{expired,only:[label]});x.repack(label,value=>{value.avwap.slots[p.at(-1)].raw="forbidden"});out=await v.verify(x);yes(out.sections[label].reason==="NA_VALIDACAO");
   x=fixture277([p],{only:[label]});x.index.sections[label].grant_paths.pop();x.seal();out=await v.verify(x);yes(out.sections[label].reason==="NA_VALIDACAO");
   x=fixture277([p],{only:[label]});x.index.sections[label].grant_paths.push(x.index.sections[label].grant_paths[0]);x.seal();out=await v.verify(x);yes(out.sections[label].reason==="NA_VALIDACAO"&&out.reads.length===3);
   let only=v.analyticPaths().find(p=>p[1]==="analitica_p04_entrega");x=fixture277([only],{expired:new Set([JSON.stringify(only)]),only:["report/analitica_p04_entrega"]});out=await v.verify(x);yes(out.sections[x.labels[0]].reason==="NA_EXPIRADO"&&out.reads.length===3);
   for(let edit of [d=>d.grants.shift(),d=>d.grants.push(d.grants[0]),d=>d.grants[0].rights.reuse=true,d=>d.grants.push({...d.grants[0],path:["mercados"]}),d=>d.grants.push({...d.grants[0],source:"carteira.json",path:["patrimonio_usd"]})]){x=fixture277([],{only:["report/cobertura"],editPolicy:edit});await reject(()=>v.verify(x))}
   x=fixture277([],{only:["report/cobertura"]});x.receipt.version=2;x.receipt.fase5={};x.seal();out=await v.verify(x);yes(out.sections["report/cobertura"].state==="DISPONIVEL"&&out.fase5.reason==="NA_VINCULO_INVALIDO");
   x=fixture277([],{only:["report/cobertura"]});x.index.version=1;x.seal();await reject(()=>v.verify(x));
   x=mk();out=await v.verify(x);yes(out.sections[x.label].data.rsi14===42&&!Object.hasOwn(out,"section_limits"));
 });

 // Test-only fixed DEFLATE encoder, no host dependency. Production decoder
 // and all resource caps stay unchanged. Synthetic ASCII grant JSON only.
 function compress277(raw){
   let a=v.utf8(raw),out=[0x78,0x01],bits=0,n=0;
   function put(x,k){bits|=x<<n;n+=k;while(n>=8){out.push(bits&255);bits>>>=8;n-=8}}
   function rev(x,k){let r=0;while(k--){r=(r<<1)|(x&1);x>>>=1}return r}
   function lit(x){let c,k;if(x<144){c=0x30+x;k=8}else if(x<256){c=0x190+x-144;k=9}else if(x<280){c=x-256;k=7}else{c=0xc0+x-280;k=8}put(rev(c,k),k)}
   const lb=[3,4,5,6,7,8,9,10,11,13,15,17,19,23,27,31,35,43,51,59,67,83,99,115,131,163,195,227,258],le=[0,0,0,0,0,0,0,0,1,1,1,1,2,2,2,2,3,3,3,3,4,4,4,4,5,5,5,5,0],db=[1,2,3,4,5,7,9,13,17,25,33,49,65,97,129,193,257,385,513,769,1025,1537,2049,3073,4097,6145,8193,12289,16385,24577],de=[0,0,0,0,1,1,2,2,3,3,4,4,5,5,6,6,7,7,8,8,9,9,10,10,11,11,12,12,13,13];
   put(1,1);put(1,2);let seen=new Map();
   const key=i=>a[i]*65536+a[i+1]*256+a[i+2];
   for(let i=0;i<a.length;){let last=seen.get(key(i)),len=0;
     if(last!==undefined&&i-last<=32768){while(len<258&&i+len<a.length&&a[last+len]===a[i+len])len++}
     if(len>=3){let l=lb.findLastIndex(x=>x<=len),d=db.findLastIndex(x=>x<=i-last);lit(257+l);put(len-lb[l],le[l]);put(rev(d,5),5);put(i-last-db[d],de[d]);for(let j=0;j<len;j++)if(i+j+2<a.length)seen.set(key(i+j),i+j);i+=len}
     else{lit(a[i]);if(i+2<a.length)seen.set(key(i),i);i++}
   }
   lit(256);if(n)out.push(bits&255);let s1=1,s2=0;for(let x of a){s1=(s1+x)%65521;s2=(s2+s1)%65521}out.push(s2>>8,s2&255,s1>>8,s1&255);
   const chars="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";let b64="";for(let i=0;i<out.length;i+=3){let x=out[i]*65536+(out[i+1]||0)*256+(out[i+2]||0);b64+=chars[x>>18]+chars[x>>12&63]+(i+1<out.length?chars[x>>6&63]:"=")+(i+2<out.length?chars[x&63]:"=")}return b64
 }

 await test("DEC277 authenticated V2 policy, four asset host budget and F5",async()=>{
  const mode="FULL",time=n=>new Date(n*1000).toISOString().replace(".000Z","Z"),copy=o=>JSON.parse(JSON.stringify(o));
   let x=fixture277(),a=x.anchor.identity,decision=cut+20,side=decision+86400,until=cut+3600;
   if(mode==="PULSE"){
    a.mode=mode;a.requested="AUTO";
    let cat=v.catalog(mode);x.index.sections=Object.fromEntries(Object.entries(cat).map(([k,p])=>[k,{source:p[0],path:p.slice(1),state:"NA",reason:"NA_DIREITO_PENDENTE"}]));
    x.index.files={};delete x.files[x.part];delete x.files["parts/00001.json"];
    x.index.coverage={section:"technical/cobertura",state:"NA",reason:"NA_DIREITO_PENDENTE"};
    let dt=new Date((cut+7200)*1000).toISOString().replace(".000Z","Z");
    x.index.context={estado:"REFERENCIA_FULL",referencia_utc:new Date((cut-3600)*1000).toISOString().replace(".000Z","Z"),expira_em_utc:dt,artefato_origem:{id:99,sha256:h,expira_em_utc:dt},origem:{run_id:99,motor_sha:engine,workflow_sha:dispatcher,radar_sha256:h},sha256:h};
    let o=JSON.parse(x.files["overview.json"]);o.identity=a;o.context=x.index.context;o.coverage=x.index.coverage;x.files["overview.json"]=v.canon(o);x.index.overview=v.measure(x.files["overview.json"]);x.receipt.overview=x.index.overview;x.labels=["technical/cobertura"];
   }else{a.requested="FULL";let o=JSON.parse(x.files["overview.json"]);o.identity=a;x.files["overview.json"]=v.canon(o);x.index.overview=v.measure(x.files["overview.json"]);x.receipt.overview=x.index.overview}
   let ids=v.series.map((id,i)=>({id,i})).filter(({id})=>id.period==="4h"||mode==="FULL"&&id.period==="1d"),all=v.series.filter(id=>["4h","1d"].includes(id.period));
   let fPolicy=v.canon({version:1,scope:a.scope,purpose:"ANALISE_PESSOAL_NAO_COMERCIAL",grants:all.map(identity=>({identity,from_s:cut-2*86400,until_s:until,decision_sha256:h,rights:{calculation:true,derived:true,private_export:true,ai:true,textual:false,quality:true,reuse:false}}))});
   let gPolicy=v.canon({version:1,scope:a.scope,purpose:"TRADER_F5_PESSOAL_NAO_COMERCIAL",grants:all.map(identity=>({identity,from_s:cut-2*86400,until_s:until,evidence:h,rights:{git_storage:true,ai_analysis:true,derived_export:true,reuse:false}}))});
   let auth={repo:REPO,workflow:WF,engine,tree,dispatcher,workflow_sha256:h,launcher_sha256:h,run_id:a.run_id,cut,mode:a.mode,scope:a.scope,policy_sha256:v.digest(fPolicy)},gitHash=v.digest(gPolicy),dig={f5_policy_sha256:auth.policy_sha256,git_policy_sha256:gitHash},legacy={"manifesto_incremental.json":{sha256:h,bytes:100},[mode==="FULL"?"radar.json":"pulso_privado.json"]:{sha256:h,bytes:200}};
   x.anchor.f5={authority:auth,policyRaw:fPolicy,gitPolicyRaw:gPolicy,gitPolicyHash:gitHash,legacy};
   let art={...x.meta.list.artifacts[0],id:103,name:"fase5-privado"};x.meta.list.artifacts.push(art);x.meta.list.total_count++;x.meta.details[103]=art;
   let rows=Object.fromEntries(v.fLabels.map((label,i)=>[label,{state:"NA",reason:mode==="PULSE"&&v.series[i].period!=="4h"?"NA_NAO_COLETADO":"NA_DIREITO_PENDENTE"}]));
   for(let {id,i} of ids){let last=v.boundary(cut,id.period),path=v.seriesPath(i),value={estado:"AVALIADO",identity:id,known_at_s:decision,valid_until_s:until,first_s:v.boundary(cut,id.period,-1),last_s:last,count:1,input_sha256:h,decision_sha256:h,l1:{estado:"NA",motivo:"NA_AQUECIMENTO"},l6:{estado:"NA",motivo:"NA_DIREITO_PENDENTE"}};x.files[path]=v.canon(value);rows[v.fLabels[i]]={state:"DISPONIVEL",path,measurement:v.measure(x.files[path]),known_at_s:decision,valid_until:until}}
   let quality={escopo:"COBERTURA_TECNICA_F5",tecnico:{estado:"COMPLETO",atualizados:ids.length,esperados:ids.length},known_at_s:decision,valid_until_s:until};
   x.files["f5/quality.json"]=v.canon(quality);
   let d={version:1,status:"PROVISORIO",authorization_operational:false,identity:auth,legacy,local_original:{payload:{sha256:h,bytes:100},manifest:{sha256:h,bytes:100}},decision_s:decision,sidecar_until:side,valid_until:until,sections:rows,quality:{state:"DISPONIVEL",path:"f5/quality.json",measurement:v.measure(x.files["f5/quality.json"]),valid_until:until},...dig};
   x.files["f5/index.json"]=v.canon(d);x.receipt.version=2;x.receipt.fase5={index:v.measure(x.files["f5/index.json"]),artifact:v.artifacts(a,x.meta,now,true)["fase5-privado"],valid_until:until,...dig};let l=v.fLabels[ids[0].i];x.f5Labels=[l,"quality",v.fLabels[2]];x.seal();

   const wf="synthetic pinned workflow B1 F5\n",launch=Object.entries({ENGINE:engine,TRADER_POLICY_SHA256:a.policy_sha256,F5_POLICY_SHA256:auth.policy_sha256,F5_GIT_POLICY_SHA256:gitHash}).map(([k,z])=>k+' = "'+z+'"\n').join("")+declaration("TRADER_POLICY",compress277(x.anchor.policyRaw),true)+declaration("F5_POLICY",fPolicy)+declaration("F5_GIT_POLICY",gPolicy);
   auth.workflow_sha256=v.digest(wf);auth.launcher_sha256=v.digest(launch);x.files["f5/index.json"]=v.canon(d);x.receipt.fase5.index=v.measure(x.files["f5/index.json"]);x.seal();
   const release={engine,dispatcher,engineTree:tree,basePolicyHash:a.policy_sha256,workflowHash:auth.workflow_sha256,launcherHash:auth.launcher_sha256,f5PolicyHash:auth.policy_sha256,f5GitPolicyHash:gitHash};
   const payload={version:1,type:"legacy_upload_inputs",identity:a,release:{workflow_sha256:release.workflowHash,launcher_sha256:release.launcherHash,f5_policy_sha256:release.f5PolicyHash,f5_git_policy_sha256:release.f5GitPolicyHash},files:legacy,artifact:{name:"radar-privado",producer_step:"coleta",upload_step:"artefato_radar"}};
   const marker="RADAR_LEGACY_ATTESTATION_V1 "+v.canon(payload);
   let step=(number,name,s,e)=>({number,name,status:"completed",conclusion:"success",started_at:time(cut+s),completed_at:time(cut+e)});
   const jobs={total_count:1,jobs:[{id:501,name:"coletar",run_id:101,run_attempt:1,head_sha:dispatcher,head_branch:"main",status:"completed",conclusion:"success",run_url:"https://api.github.com/repos/"+REPO+"/actions/runs/101",started_at:time(cut-5),completed_at:time(cut+100),steps:[step(1,"Set up job",-5,-3),step(2,"Gerar relatório sincronizado e histórico licenciado",-3,55),step(3,"Run actions/upload-artifact@v7",55,70),step(4,"Complete job",70,100)]}]};
   const raw=[[-5,"Setup"],[-3,"##[group]Run set -euo pipefail"],[-2,"\x1b[36;1mpython scripts/coletar-radar.py relatorios || status=$?\x1b[0m"],[-1,"##[endgroup]"],[20,marker],[54,"fase=geracao_relatorio segundos=57 status=0"],[55,"##[group]Run actions/upload-artifact@v7"],[56,"  name: radar-privado"],[57,"##[endgroup]"],[61,"SHA256 digest of uploaded artifact is "+h],[62,"Artifact radar-privado successfully finalized. Artifact ID 102"],[63,"Artifact radar-privado has been successfully uploaded! Final size is 123 bytes. Artifact ID is 102"],[99,"Cleaning up orphan processes"]].map(([n,s])=>time(cut+n).replace("Z",".1234567Z")+" "+s).join("\n")+"\n";
   const root="https://api.github.com/repos/"+REPO,ai="https://api.github.com/repos/Tawfik-Metwally/crypto-radar-ai",general=root+"/actions/artifacts?per_page=10&page=1",listPath=root+"/actions/runs?branch=main&event=workflow_dispatch&per_page=10&page=1",branchPath=root+"/branches?per_page=100";
   const routes={[root]:x.meta.repo,[branchPath]:[{name:REF,commit:{sha:commit}}],[root+"/git/commits/"+commit]:{sha:commit,tree:{sha:tree}},[root+"/git/trees/"+tree+"?recursive=1"]:x.meta.tree,[root+"/actions/workflows/kraken-privado.yml"]:x.meta.workflow,[listPath]:{total_count:1,workflow_runs:[x.meta.run]},[root+"/actions/runs/101"]:x.meta.run,[ai+"/git/commits/"+engine]:{sha:engine,tree:{sha:tree}},[root+"/actions/runs/101/jobs?filter=latest&per_page=10&page=1"]:jobs,[root+"/actions/runs/101/artifacts?per_page=10&page=1"]:x.meta.list,[general]:copy(x.meta.list)};

   const f=dispatcherFixture(wf,launch),pins={...release,codeAuthority:{...f.policy,version:2}};delete pins.dispatcher;
   routes[root+"/git/commits/"+f.baseline]={sha:f.baseline,tree:{sha:f.b.sha},parents:[]};
   routes[root+"/git/commits/"+dispatcher]={sha:dispatcher,tree:{sha:f.next.sha},parents:[{sha:f.baseline}]};
   routes[root+"/git/trees/"+f.b.sha+"?recursive=1"]=f.b;
   routes[root+"/git/trees/"+f.next.sha+"?recursive=1"]=f.next;

   const comparePath=root+"/compare/"+f.baseline+"..."+dispatcher+"?per_page=1&page=2";
   routes[comparePath]={url:comparePath.split("?")[0],base_commit:{sha:f.baseline},merge_base_commit:{sha:f.baseline},status:"ahead",ahead_by:12345,behind_by:0,total_commits:12345,commits:[{sha:"2".repeat(40)}]};

   const baseRows=copy(x.meta.list.artifacts);let calls=[],bytes=0,stages=[],tick=now,viewReads=0;
   const consumer=createConnectorConsumer(createVerifier);
   function response(s,blob=false){bytes+=v.utf8(s).length;return blob?{result:{content:s,sha:v.oid(s),encoding:"utf-8"}}:{result:{content:s}}}
   const opts={release:pins,seenRuns:[],now,clock:()=>tick,labels:x.labels,f5Labels:[l,"quality",v.fLabels[2]],fixture:true,
     fetch:async({url})=>{calls.push(url);let r;if(url.includes("/actions/artifacts?per_page=100&page=")){r={total_count:baseRows.length,artifacts:copy(baseRows)}}else{yes(Object.hasOwn(routes,url));r=copy(routes[url])}return response(JSON.stringify(r))},
     fetchFile:async({repository_full_name,path,ref})=>{calls.push(path);let s;if(repository_full_name==="Tawfik-Metwally/crypto-radar-knowledge"){yes(ref==="main"&&path==="research/DEC276_CURSOR_DIAGNOSTICO.json");s=JSON.stringify({version:1,namespace:"DEC276-CONSUMO-REAL-DIAG",authorization_operational:false,seenRuns:[]})}else if(ref===dispatcher){s=path===WF?wf:launch}else{yes(ref===commit);viewReads++;s=x.files[path]}return response(s,true)},
     fetchJobLogs:async()=>{calls.push("log");return response(raw)}};
   async function complete(options){calls=[];bytes=0;stages=[];viewReads=0;let s=consumer.startAutonomous(options),o;do{o=await s.advance();if(o.state==="CONTINUE")stages.push({stage:o.descriptor.stage,calls:o.descriptor.phaseCalls,bytes:o.descriptor.phaseBytes})}while(o.state==="CONTINUE");return o}
   let labels=["BTC","ETH","PENDLE","FET"].map(a=>"market/BINANCE:"+a+"USDT/4h").concat("report/cobertura"),start=Date.now();
   let out=await complete({...opts,labels});yes(labels.every(l=>out.sections[l].state==="DISPONIVEL")&&out.fase5.state==="DISPONIVEL"&&out.fase5.sections[l].state==="DISPONIVEL"&&out.fase5.sections.quality.state==="DISPONIVEL"&&out.transport.callCount===calls.length&&out.transport.byteCount===bytes&&out.transport.phases===6&&out.authorization_operational===false);
   results.push({spotFourAssets:{labels:labels.length,transport:out.transport,stages,viewBytes:out.bytes,elapsedMs:Date.now()-start},policyBytes:v.utf8(x.anchor.policyRaw).length,launcherBytes:v.utf8(launch).length});
   labels=["BTC","ETH","PENDLE","FET"].flatMap(a=>["coinalyze/"+a,"kraken/"+a]).concat("report/cobertura");start=Date.now();out=await complete({...opts,labels,f5Labels:[]});
   yes(labels.every(l=>out.sections[l].state==="DISPONIVEL")&&out.transport.callCount===calls.length&&out.transport.byteCount===bytes&&out.fase5.state==="DISPONIVEL");
   results.push({derivativesFourAssets:{labels:labels.length,transport:out.transport,stages,viewBytes:out.bytes,elapsedMs:Date.now()-start}});
   let err="";try{await complete(opts)}catch(e){err=String(e)}yes(err.includes("HOST_CALL_BUDGET"));results.push({broadSelectionBlocked:err,actualCalls:calls.length,viewReads});
 });

 await test("DEC277 structural cap, fragments and sorted denied rights",async()=>{
   let x=fixture277(v.analyticPaths()),start=Date.now(),o=await v.verify(x);
   yes(x.policy.grants.length===1035&&Object.keys(o.sections).length===x.labels.length&&x.labels.every(l=>o.sections[l].state==="DISPONIVEL"&&raw277(o.sections[l].data)===raw277(x.values[l])));
   results.push({allStructuralGrants:1035,availableSections:x.labels.length,viewBytes:o.bytes,viewBlobs:o.reads.length,elapsedMs:Date.now()-start});
   // Split a typed array across fragments, including a float. The complete
   // canonical value has to match before authorization or expiry filtering.
   let path=v.analyticPaths().find(p=>p.at(-1)==="funding_historico_ponderado_diario"),label="coinalyze/"+path[2];
   x=fixture277([path],{only:[label]});let row=x.index.sections[label],file=row.parts[0].file,record=x.values[label][path.at(-1)][0];
   let items=Object.entries(record).map(([k,value])=>({section:label,path:[path.at(-1),0,k],value}));
   x.files[file]=raw277({items});x.index.files[file]=v.measure(x.files[file]);row.parts=items.map((item,i)=>({file,item:i,path:item.path}));x.seal();o=await v.verify(x);yes(raw277(o.sections[label].data)===raw277(x.values[label]));
   let gap=clone277(items);gap.forEach(r=>r.path[1]=1);x.files[file]=raw277({items:gap});x.index.files[file]=v.measure(x.files[file]);row.parts=gap.map((item,i)=>({file,item:i,path:item.path}));x.seal();await reject(()=>v.verify(x));
   x=fixture277([path],{only:[label],editPolicy:d=>{d.grants.at(-1).rights.ai_analysis=false}});o=await v.verify(x);yes(o.sections[label].reason==="NA_VALIDACAO"&&o.reads.length===3);
   // Explicit NA_LIMITE and NA_VALIDACAO index states are not payloads.
   x=fixture277([],{only:["report/cobertura"]});
   x.index.sections["coinalyze/BTC"].reason="NA_LIMITE";x.index.sections["kraken/BTC"].reason="NA_VALIDACAO";x.seal();
   o=await v.verify({...x,labels:["coinalyze/BTC","kraken/BTC","portfolio/patrimonio_usd","history/technical"]});
   yes(o.sections["coinalyze/BTC"].reason==="NA_LIMITE"&&o.sections["kraken/BTC"].reason==="NA_VALIDACAO"&&o.sections["portfolio/patrimonio_usd"].state==="NA"&&o.sections["history/technical"].state==="NA"&&o.reads.length===3);
 });

 // V3 synthetic samples: no price, indicator reading, or price proxy.
 const derived277=(p,variant="CONFIRMADO")=>{
   const m=p[2],q=p[4],k=p.at(-1),at=i=>time277(v.boundary(cut,q,i)),stamp=i=>v.boundary(cut,q,i);
   const pivot=(kind,offset=-7,forming=false)=>({inicio_utc:at(offset),tipo:kind,confirmado_em_utc:forming?null:at(offset+3)});
   if(k.startsWith("divergencias_")){
     if(["NÃO ATINGIDO","DADOS INSUFICIENTES"].includes(variant))return {estado:variant,pares_avaliados:variant==="NÃO ATINGIDO"?3:0,eventos:[]};
     let b=variant==="EM FORMAÇÃO"?-1:-4,a=b-4,i=k.slice("divergencias_".length),tipo="altista_classica";
     return {estado:variant,pares_avaliados:2,eventos:[{id:m+"/"+q+"/"+i+"/"+tipo+"/"+stamp(a)+"/"+stamp(b),periodo:q,indicador:i,tipo,estado:variant,pivos:[pivot("fundo",a),pivot("fundo",b,variant==="EM FORMAÇÃO")],distancia_barras:4,distancia_segundos:stamp(b)-stamp(a),invalidado_em_utc:variant==="INVALIDADO"?at(0):null}]};
   }
   if(k==="rompimentos"){
     let trend=variant==="CHoCH"?"baixista":variant==="ROMPIMENTO"?"lateralizada":"altista",state=variant==="RETESTE"?"CONFIRMADO":variant==="FALSA RUPTURA"?"INVALIDADO":variant==="SEM CONFIRMAÇÃO NA JANELA"?variant:"EM FORMAÇÃO";
     let follow={estado:state,janela_candles:12,toque_em_utc:state==="CONFIRMADO"?at(-1):null,resolvido_em_utc:state==="EM FORMAÇÃO"?null:at(0)};
     if(state==="CONFIRMADO")follow.tipo="RETESTE";if(state==="INVALIDADO")follow.tipo="FALSA RUPTURA";
     let tipo=trend==="altista"?"BOS":trend==="baixista"?"CHoCH":"ROMPIMENTO";
     return [{id:m+"/"+q+"/estrutura/topo/"+stamp(-8)+"/"+stamp(-3),tipo,direcao:"altista",tendencia_anterior:trend,ocorrido_em_utc:at(-3),confirmado_em_utc:at(-2),pivo:pivot("topo",-8),acompanhamento:follow}];
   }
   if(k==="preco_volume"){
     let state=variant==="DADOS INSUFICIENTES"?variant:variant==="SEM PADRÃO"?variant:"HIPÓTESE";
     if(state==="DADOS INSUFICIENTES")return {estado:state,eventos:[]};
     return {estado:state,eventos:state==="HIPÓTESE"?[{tipo:"SPRING",direcao:"altista",estado:"HIPÓTESE",ocorrido_em_utc:at(-1),observado_em_utc:at(0),pivo_referencia:pivot("fundo")}]:[],cobertura_agressao:m.startsWith("BITSTAMP")?"DADOS INSUFICIENTES":"CONFIRMADO"};
   }
   if(k==="niveis_dinamicos")return {topo:pivot("topo"),fundo:pivot("fundo"),disponiveis_em_utc:at(-1)};
   return pivot(k==="resistencia"?"topo":"fundo");
 };
 function fixtureV3(selected=v.derivedPaths(),opts={}){
   let x=fixture277(v.priorAnalyticPaths()),a=x.anchor.identity,cat=v.catalog("FULL",3);
   let rows=x.policy.grants.concat(selected.map(p=>({source:p[0],path:p.slice(1),from_s:cut-1,until_s:opts.expired?.has(JSON.stringify(p))?cut+110:cut+3600,rights:{git_storage:true,ai_analysis:true,derived_export:true,reuse:false},evidence:h})));
   let policy={...x.policy,version:3,grants:rows};
   if(opts.editPolicy)opts.editPolicy(policy);
   x.policy=policy;x.anchor.policyRaw=v.canon(policy);a.policy_sha256=v.digest(x.anchor.policyRaw);
   x.index.version=3;
   for(let [l,p] of Object.entries(cat))if(!Object.hasOwn(x.index.sections,l))x.index.sections[l]={source:p[0],path:p.slice(1),state:"NA",reason:"NA_DIREITO_PENDENTE"};
   let buckets=new Map(),deadline={},paths={};
   for(let p of selected){
     let l="derived/"+p[2]+"/"+p[4];if(opts.only&&!opts.only.includes(l))continue;
     if(!Object.hasOwn(x.values,l)){x.values[l]={};paths[l]=[];deadline[l]=x.index.valid_until}
     x.values[l][p.at(-1)]=derived277(p);paths[l].push([p.at(-1)]);
     deadline[l]=Math.min(deadline[l],rows.find(r=>JSON.stringify([r.source,...r.path])===JSON.stringify(p))?.until_s??cut+3600);
   }
   for(let l of Object.keys(paths)){let k=l.split("/").slice(0,2).join("/");if(!buckets.has(k))buckets.set(k,[]);buckets.get(k).push({section:l,path:[],value:x.values[l]})}
   let n=Object.keys(x.index.files).length;
   for(let items of buckets.values()){
     let file="parts/"+String(n++).padStart(5,"0")+".json",raw=raw277({items});x.files[file]=raw;x.index.files[file]=v.measure(raw);
     items.forEach((o,i)=>{let l=o.section;x.index.sections[l]={...x.index.sections[l],state:"DISPONIVEL",reason:null,origin_cut:cut,valid_until:deadline[l],reused:false,projection:"PARCIAL",value:v.measure(raw277(o.value)),parts:[{file,item:i,path:[]}],grant_paths:paths[l].sort((a,b)=>a[0]<b[0]?-1:a[0]>b[0]?1:0),limited:false}})
   }
   let over=JSON.parse(x.files["overview.json"]);over.version=3;over.identity=a;x.files["overview.json"]=v.canon(over);x.index.overview=v.measure(x.files["overview.json"]);x.receipt.overview=x.index.overview;
   x.labels=Object.keys(x.values);x.seal();
   return x
 }
 await test("DEC277 V3 derived schema and observable causal states",async()=>{
   let all=v.derivedPaths(),labels=new Set(all.map(p=>p[2]+"/"+p[4])),families={},positive=0,negative=0;
   yes(all.length===271&&labels.size===45&&v.priorAnalyticPaths().length===214&&Object.keys(v.catalog("FULL",3)).length===216&&Object.keys(v.catalog("FULL",2)).length===171);
   const validate=(p,x)=>v.validateAnalytic(p,raw277({value:x}),cut),deny=async(p,x)=>{await reject(()=>validate(p,x));negative++};
   for(let p of all){let x=derived277(p);try{yes(validate(p,x))}catch(e){throw Error(p.join("/")+" "+e)}positive++;families[p.at(-1)]=(families[p.at(-1)]||0)+1;
     await deny(p,Array.isArray(x)?[{...x[0],limiar:1}]:{...x,preco:1});
     if(p.at(-1).startsWith("divergencias_")){
       for(let state of ["EM FORMAÇÃO","INVALIDADO","NÃO ATINGIDO","DADOS INSUFICIENTES"]){yes(validate(p,derived277(p,state)));positive++}
       let z=clone277(x);z.eventos[0].pivos[1].indicador=12;await deny(p,z);
       z=clone277(x);z.eventos[0].id+="x";await deny(p,z);
       z=clone277(x);z.eventos.push(z.eventos[0]);await deny(p,z);
       z=clone277(x);z.eventos[0].pivos[1].confirmado_em_utc=time277(v.boundary(Date.parse(z.eventos[0].pivos[1].confirmado_em_utc)/1000,p[4],-1));await deny(p,z);
       z=clone277(x);z.eventos[0].distancia_barras=2;await deny(p,z);
       z=clone277(x);z.estado="DADOS INSUFICIENTES";await deny(p,z);
       z=clone277(x);z.pares_avaliados=2147483648;await deny(p,z);
       z=clone277(x);z.eventos[0].pivos[1].confirmado_em_utc=null;z.estado=z.eventos[0].estado="EM FORMAÇÃO";await deny(p,z);
     }else if(p.at(-1)==="rompimentos"){
       for(let state of ["CHoCH","ROMPIMENTO","RETESTE","FALSA RUPTURA","SEM CONFIRMAÇÃO NA JANELA"]){yes(validate(p,derived277(p,state)));positive++}
       let z=clone277(x);z[0].acompanhamento.margem=0;await deny(p,z);
       z=clone277(x);z[0].acompanhamento.janela_candles=13;await deny(p,z);
       z=clone277(x);z[0].tipo="CHoCH";await deny(p,z);
       z=derived277(p,"RETESTE");z[0].acompanhamento.toque_em_utc=null;await deny(p,z);
       z=derived277(p,"FALSA RUPTURA");z[0].acompanhamento.tipo="RETESTE";await deny(p,z);
       await deny(p,[...x,...x]);
     }else if(p.at(-1)==="preco_volume"){
       for(let state of ["SEM PADRÃO","DADOS INSUFICIENTES"]){yes(validate(p,derived277(p,state)));positive++}
       let z=clone277(x);z.observacoes={volume_relativo:1};await deny(p,z);
       z=clone277(x);z.eventos[0].pivo_referencia.preco=2;await deny(p,z);
       z=clone277(x);z.eventos.push(z.eventos[0]);await deny(p,z);
       z=clone277(x);z.estado="SEM PADRÃO";await deny(p,z);
       z=clone277(x);z.eventos[0].observado_em_utc=z.eventos[0].ocorrido_em_utc;await deny(p,z);
       if(p[2].startsWith("BITSTAMP")){z=clone277(x);z.eventos[0].tipo="POSSÍVEL ABSORÇÃO";await deny(p,z);z=clone277(x);z.cobertura_agressao="CONFIRMADO";await deny(p,z)}
     }else{
       let z=clone277(x);let pv=p.at(-1)==="niveis_dinamicos"?z.fundo:z;pv.confirmado_em_utc=null;await deny(p,z);
       z=clone277(x);pv=p.at(-1)==="niveis_dinamicos"?z.topo:z;pv.tipo=pv.tipo==="topo"?"fundo":"topo";await deny(p,z);
     }
   }
   results.push({paths:all.length,combinations:labels.size,positive,negative,families});
 });
 await test("DEC277 V3 grants, namespace, expiry and baseline preservation",async()=>{
   let start=Date.now(),x=fixtureV3(),o=await v.verify(x);
   yes(x.policy.grants.length===1027&&x.labels.length===109&&x.labels.every(l=>o.sections[l].state==="DISPONIVEL"&&raw277(o.sections[l].data)===raw277(x.values[l])));
   results.push({grants:x.policy.grants.length,policyBytes:v.utf8(x.anchor.policyRaw).length,sections:x.labels.length,blobs:o.reads.length,bytes:o.bytes,largestPage:Math.max(...Object.values(x.index.files).map(m=>m.bytes)),elapsedMs:Date.now()-start});
   let original=fixture277(v.priorAnalyticPaths()),old=await v.verify(original);
   yes(original.labels.every(l=>raw277(old.sections[l])===raw277(o.sections[l]))&&!Object.keys(v.catalog("FULL",2)).some(l=>l.startsWith("derived/")));
   const p=v.derivedPaths().find(p=>p[2]==="BINANCE:ETHUSDT"&&p[4]==="1h"&&p.at(-1)==="divergencias_rsi14"),label="derived/"+p[2]+"/"+p[4],market="market/"+p[2]+"/"+p[4],other=v.derivedPaths().find(q=>q[2]===p[2]&&q[4]===p[4]&&q.at(-1)==="preco_volume");
   // Every excluded origin reaches GRANT_SCOPE, before a payload is read.
   let denied=v.analyticPaths().filter(p=>!eligible277(p));yes(denied.length===279);
   for(let path of denied){let a={...x.anchor.identity},grant={...x.policy.grants[0],source:path[0],path:path.slice(1)},raw=v.canon({...x.policy,grants:[grant]});a.policy_sha256=v.digest(raw);
     let err="";try{await v.verify({...x,anchor:{...x.anchor,identity:a,policyRaw:raw},readBlob:()=>{throw Error("UNEXPECTED_READ")}})}catch(e){err=String(e)}yes(err.includes("GRANT_SCOPE"))}
   results.push({deniedOrigins:denied.length,readPayload:0,priorEqual:original.labels.length});
   // Virtual grant cannot leak into a legacy section, even with correct scope.
   x=fixtureV3([p]);let r=x.index.sections[market];r.grant_paths.push(["sinais_derivados",p.at(-1)]);r.grant_paths.sort((a,b)=>JSON.stringify(a)<JSON.stringify(b)?-1:1);x.seal();o=await v.verify({...x,labels:[market,label]});yes(o.sections[market].reason==="NA_VALIDACAO"&&o.sections[label].state==="DISPONIVEL");
   x=fixtureV3([p]);x.repack(market,val=>{val.sinais_derivados={[p.at(-1)]:derived277(p)}});o=await v.verify({...x,labels:[market]});yes(o.sections[market].reason==="NA_VALIDACAO");
   x=fixtureV3([p,other],{expired:new Set([JSON.stringify(p)])});x.index.sections[label].limited=true;x.seal();o=await v.verify({...x,labels:[label]});yes(o.sections[label].state==="DISPONIVEL"&&Object.keys(o.sections[label].data).length===1&&o.sections[label].data.preco_volume&&o.sections[label].valid_until===cut+3600&&o.section_limits[label]==="NA_LIMITE");
   x.receipt.artifacts["radar-privado"].expires=cut+200;x.meta.list.artifacts[0].expires_at=time277(cut+200);x.receipt.valid_until=cut+200;x.seal();o=await v.verify({...x,labels:[label]});yes(o.sections[label].valid_until===cut+200);
   x=fixtureV3([p],{expired:new Set([JSON.stringify(p)])});o=await v.verify({...x,labels:[label]});yes(o.sections[label].reason==="NA_EXPIRADO"&&o.reads.length===3);
   x.index.sections[label].valid_until=cut+109;x.seal();o=await v.verify({...x,labels:[label]});yes(o.sections[label].reason==="NA_VALIDACAO"&&o.reads.length===3);
   x=fixtureV3([p,other]);x.index.sections[label].grant_paths.pop();x.seal();o=await v.verify({...x,labels:[label]});yes(o.sections[label].reason==="NA_VALIDACAO");
   x=fixtureV3([p]);x.index.sections[label].grant_paths.push(x.index.sections[label].grant_paths[0]);x.seal();o=await v.verify({...x,labels:[label]});yes(o.sections[label].reason==="NA_VALIDACAO"&&o.reads.length===3);
   x=fixtureV3([p]);let part=x.index.sections[label].parts[0],page=JSON.parse(x.files[part.file]);page.items[part.item].value[p.at(-1)].eventos[0].pivos[0].preco=1;let raw=raw277(page);x.files[part.file]=raw;x.index.files[part.file]=v.measure(raw);x.index.sections[label].value=v.measure(raw277(page.items[part.item].value));x.seal();o=await v.verify({...x,labels:[label,"report/cobertura"]});yes(o.sections[label].reason==="NA_VALIDACAO"&&o.sections["report/cobertura"].state==="DISPONIVEL");
   for(let editPolicy of [d=>d.grants.shift(),d=>d.grants.splice(542,1),d=>d.grants.at(-1).rights.reuse=true,d=>d.grants.at(-1).path.pop(),d=>d.version=2,d=>d.grants.push(d.grants.at(-1))]){
     x=fixtureV3([p],{editPolicy});await reject(()=>v.verify({...x,labels:[label]}))
   }
   x=fixtureV3([p]);x.anchor.identity.mode="PULSE";x.anchor.identity.requested="AUTO";await reject(()=>v.verify({...x,labels:[label]}));
   x=fixtureV3([p]);x.index.version=2;x.seal();await reject(()=>v.verify({...x,labels:[label]}));
   x=fixtureV3([]);x.index.sections[label].reason="NA_LIMITE";x.seal();o=await v.verify({...x,labels:[label,"report/cobertura"]});yes(o.sections[label].reason==="NA_LIMITE"&&raw277(o.sections["report/cobertura"])===raw277(old.sections["report/cobertura"]));
 });

 await test("DEC277 V3 authenticated transport derived plus F5 and capacity",async()=>{
  const mode="FULL",time=n=>new Date(n*1000).toISOString().replace(".000Z","Z"),copy=o=>JSON.parse(JSON.stringify(o));
   let x=fixtureV3(),a=x.anchor.identity,decision=cut+20,side=decision+86400,until=cut+3600;
   if(mode==="PULSE"){
    a.mode=mode;a.requested="AUTO";
    let cat=v.catalog(mode);x.index.sections=Object.fromEntries(Object.entries(cat).map(([k,p])=>[k,{source:p[0],path:p.slice(1),state:"NA",reason:"NA_DIREITO_PENDENTE"}]));
    x.index.files={};delete x.files[x.part];delete x.files["parts/00001.json"];
    x.index.coverage={section:"technical/cobertura",state:"NA",reason:"NA_DIREITO_PENDENTE"};
    let dt=new Date((cut+7200)*1000).toISOString().replace(".000Z","Z");
    x.index.context={estado:"REFERENCIA_FULL",referencia_utc:new Date((cut-3600)*1000).toISOString().replace(".000Z","Z"),expira_em_utc:dt,artefato_origem:{id:99,sha256:h,expira_em_utc:dt},origem:{run_id:99,motor_sha:engine,workflow_sha:dispatcher,radar_sha256:h},sha256:h};
    let o=JSON.parse(x.files["overview.json"]);o.identity=a;o.context=x.index.context;o.coverage=x.index.coverage;x.files["overview.json"]=v.canon(o);x.index.overview=v.measure(x.files["overview.json"]);x.receipt.overview=x.index.overview;x.labels=["technical/cobertura"];
   }else{a.requested="FULL";let o=JSON.parse(x.files["overview.json"]);o.identity=a;x.files["overview.json"]=v.canon(o);x.index.overview=v.measure(x.files["overview.json"]);x.receipt.overview=x.index.overview}
   let ids=v.series.map((id,i)=>({id,i})).filter(({id})=>id.period==="4h"||mode==="FULL"&&id.period==="1d"),all=v.series.filter(id=>["4h","1d"].includes(id.period));
   let fPolicy=v.canon({version:1,scope:a.scope,purpose:"ANALISE_PESSOAL_NAO_COMERCIAL",grants:all.map(identity=>({identity,from_s:cut-2*86400,until_s:until,decision_sha256:h,rights:{calculation:true,derived:true,private_export:true,ai:true,textual:false,quality:true,reuse:false}}))});
   let gPolicy=v.canon({version:1,scope:a.scope,purpose:"TRADER_F5_PESSOAL_NAO_COMERCIAL",grants:all.map(identity=>({identity,from_s:cut-2*86400,until_s:until,evidence:h,rights:{git_storage:true,ai_analysis:true,derived_export:true,reuse:false}}))});
   let auth={repo:REPO,workflow:WF,engine,tree,dispatcher,workflow_sha256:h,launcher_sha256:h,run_id:a.run_id,cut,mode:a.mode,scope:a.scope,policy_sha256:v.digest(fPolicy)},gitHash=v.digest(gPolicy),dig={f5_policy_sha256:auth.policy_sha256,git_policy_sha256:gitHash},legacy={"manifesto_incremental.json":{sha256:h,bytes:100},[mode==="FULL"?"radar.json":"pulso_privado.json"]:{sha256:h,bytes:200}};
   x.anchor.f5={authority:auth,policyRaw:fPolicy,gitPolicyRaw:gPolicy,gitPolicyHash:gitHash,legacy};
   let art={...x.meta.list.artifacts[0],id:103,name:"fase5-privado"};x.meta.list.artifacts.push(art);x.meta.list.total_count++;x.meta.details[103]=art;
   let rows=Object.fromEntries(v.fLabels.map((label,i)=>[label,{state:"NA",reason:mode==="PULSE"&&v.series[i].period!=="4h"?"NA_NAO_COLETADO":"NA_DIREITO_PENDENTE"}]));
   for(let {id,i} of ids){let last=v.boundary(cut,id.period),path=v.seriesPath(i),value={estado:"AVALIADO",identity:id,known_at_s:decision,valid_until_s:until,first_s:v.boundary(cut,id.period,-1),last_s:last,count:1,input_sha256:h,decision_sha256:h,l1:{estado:"NA",motivo:"NA_AQUECIMENTO"},l6:{estado:"NA",motivo:"NA_DIREITO_PENDENTE"}};x.files[path]=v.canon(value);rows[v.fLabels[i]]={state:"DISPONIVEL",path,measurement:v.measure(x.files[path]),known_at_s:decision,valid_until:until}}
   let quality={escopo:"COBERTURA_TECNICA_F5",tecnico:{estado:"COMPLETO",atualizados:ids.length,esperados:ids.length},known_at_s:decision,valid_until_s:until};
   x.files["f5/quality.json"]=v.canon(quality);
   let d={version:1,status:"PROVISORIO",authorization_operational:false,identity:auth,legacy,local_original:{payload:{sha256:h,bytes:100},manifest:{sha256:h,bytes:100}},decision_s:decision,sidecar_until:side,valid_until:until,sections:rows,quality:{state:"DISPONIVEL",path:"f5/quality.json",measurement:v.measure(x.files["f5/quality.json"]),valid_until:until},...dig};
   x.files["f5/index.json"]=v.canon(d);x.receipt.version=2;x.receipt.fase5={index:v.measure(x.files["f5/index.json"]),artifact:v.artifacts(a,x.meta,now,true)["fase5-privado"],valid_until:until,...dig};let l=v.fLabels[ids[0].i];x.f5Labels=[l,"quality",v.fLabels[2]];x.seal();

   const wf="synthetic pinned workflow B1 F5\n",launch=Object.entries({ENGINE:engine,TRADER_POLICY_SHA256:a.policy_sha256,F5_POLICY_SHA256:auth.policy_sha256,F5_GIT_POLICY_SHA256:gitHash}).map(([k,z])=>k+' = "'+z+'"\n').join("")+declaration("TRADER_POLICY",compress277(x.anchor.policyRaw),true)+declaration("F5_POLICY",fPolicy)+declaration("F5_GIT_POLICY",gPolicy);
   auth.workflow_sha256=v.digest(wf);auth.launcher_sha256=v.digest(launch);x.files["f5/index.json"]=v.canon(d);x.receipt.fase5.index=v.measure(x.files["f5/index.json"]);x.seal();
   const release={engine,dispatcher,engineTree:tree,basePolicyHash:a.policy_sha256,workflowHash:auth.workflow_sha256,launcherHash:auth.launcher_sha256,f5PolicyHash:auth.policy_sha256,f5GitPolicyHash:gitHash};
   const payload={version:1,type:"legacy_upload_inputs",identity:a,release:{workflow_sha256:release.workflowHash,launcher_sha256:release.launcherHash,f5_policy_sha256:release.f5PolicyHash,f5_git_policy_sha256:release.f5GitPolicyHash},files:legacy,artifact:{name:"radar-privado",producer_step:"coleta",upload_step:"artefato_radar"}};
   const marker="RADAR_LEGACY_ATTESTATION_V1 "+v.canon(payload);
   let step=(number,name,s,e)=>({number,name,status:"completed",conclusion:"success",started_at:time(cut+s),completed_at:time(cut+e)});
   const jobs={total_count:1,jobs:[{id:501,name:"coletar",run_id:101,run_attempt:1,head_sha:dispatcher,head_branch:"main",status:"completed",conclusion:"success",run_url:"https://api.github.com/repos/"+REPO+"/actions/runs/101",started_at:time(cut-5),completed_at:time(cut+100),steps:[step(1,"Set up job",-5,-3),step(2,"Gerar relatório sincronizado e histórico licenciado",-3,55),step(3,"Run actions/upload-artifact@v7",55,70),step(4,"Complete job",70,100)]}]};
   const raw=[[-5,"Setup"],[-3,"##[group]Run set -euo pipefail"],[-2,"\x1b[36;1mpython scripts/coletar-radar.py relatorios || status=$?\x1b[0m"],[-1,"##[endgroup]"],[20,marker],[54,"fase=geracao_relatorio segundos=57 status=0"],[55,"##[group]Run actions/upload-artifact@v7"],[56,"  name: radar-privado"],[57,"##[endgroup]"],[61,"SHA256 digest of uploaded artifact is "+h],[62,"Artifact radar-privado successfully finalized. Artifact ID 102"],[63,"Artifact radar-privado has been successfully uploaded! Final size is 123 bytes. Artifact ID is 102"],[99,"Cleaning up orphan processes"]].map(([n,s])=>time(cut+n).replace("Z",".1234567Z")+" "+s).join("\n")+"\n";
   const root="https://api.github.com/repos/"+REPO,ai="https://api.github.com/repos/Tawfik-Metwally/crypto-radar-ai",general=root+"/actions/artifacts?per_page=10&page=1",listPath=root+"/actions/runs?branch=main&event=workflow_dispatch&per_page=10&page=1",branchPath=root+"/branches?per_page=100";
   const routes={[root]:x.meta.repo,[branchPath]:[{name:REF,commit:{sha:commit}}],[root+"/git/commits/"+commit]:{sha:commit,tree:{sha:tree}},[root+"/git/trees/"+tree+"?recursive=1"]:x.meta.tree,[root+"/actions/workflows/kraken-privado.yml"]:x.meta.workflow,[listPath]:{total_count:1,workflow_runs:[x.meta.run]},[root+"/actions/runs/101"]:x.meta.run,[ai+"/git/commits/"+engine]:{sha:engine,tree:{sha:tree}},[root+"/actions/runs/101/jobs?filter=latest&per_page=10&page=1"]:jobs,[root+"/actions/runs/101/artifacts?per_page=10&page=1"]:x.meta.list,[general]:copy(x.meta.list)};

   const f=dispatcherFixture(wf,launch),pins={...release,codeAuthority:{...f.policy,version:2}};delete pins.dispatcher;
   routes[root+"/git/commits/"+f.baseline]={sha:f.baseline,tree:{sha:f.b.sha},parents:[]};
   routes[root+"/git/commits/"+dispatcher]={sha:dispatcher,tree:{sha:f.next.sha},parents:[{sha:f.baseline}]};
   routes[root+"/git/trees/"+f.b.sha+"?recursive=1"]=f.b;
   routes[root+"/git/trees/"+f.next.sha+"?recursive=1"]=f.next;

   const comparePath=root+"/compare/"+f.baseline+"..."+dispatcher+"?per_page=1&page=2";
   routes[comparePath]={url:comparePath.split("?")[0],base_commit:{sha:f.baseline},merge_base_commit:{sha:f.baseline},status:"ahead",ahead_by:12345,behind_by:0,total_commits:12345,commits:[{sha:"2".repeat(40)}]};


   const baseRows=copy(x.meta.list.artifacts);let calls=[],bytes=0,stages=[],tick=now,viewReads=0,snapshot=0,changeF5=false;
   const consumer=createConnectorConsumer(createVerifier);
   function response(s,blob=false){bytes+=v.utf8(s).length;return blob?{result:{content:s,sha:v.oid(s),encoding:"utf-8"}}:{result:{content:s}}}
   const opts={release:pins,seenRuns:[],now,clock:()=>tick,labels:x.labels,f5Labels:[l,"quality",v.fLabels[2]],fixture:true,
     fetch:async({url})=>{calls.push(url);let r;if(url.includes("/actions/artifacts?per_page=100&page=")){snapshot++;r={total_count:baseRows.length,artifacts:copy(baseRows)};if(changeF5&&snapshot===2)r.artifacts=r.artifacts.map(a=>a.name==="fase5-privado"?{...a,expired:true}:a)}else{yes(Object.hasOwn(routes,url));r=copy(routes[url])}return response(JSON.stringify(r))},
     fetchFile:async({repository_full_name,path,ref})=>{calls.push(path);let s;if(repository_full_name==="Tawfik-Metwally/crypto-radar-knowledge"){yes(ref==="main"&&path==="research/DEC276_CURSOR_DIAGNOSTICO.json");s=JSON.stringify({version:1,namespace:"DEC276-CONSUMO-REAL-DIAG",authorization_operational:false,seenRuns:[]})}else if(ref===dispatcher){s=path===WF?wf:launch}else{yes(ref===commit);viewReads++;s=x.files[path]}return response(s,true)},
     fetchJobLogs:async()=>{calls.push("log");return response(raw)}};
   async function complete(options){calls=[];bytes=0;stages=[];viewReads=0;snapshot=0;let s=consumer.startAutonomous(options),o;do{o=await s.advance();if(o.state==="CONTINUE")stages.push({stage:o.descriptor.stage,calls:o.descriptor.phaseCalls,bytes:o.descriptor.phaseBytes})}while(o.state==="CONTINUE");return o}
   let labels=["BTC","ETH","PENDLE","FET"].map(a=>"derived/BINANCE:"+a+"USDT/4h").concat("report/cobertura"),start=Date.now();
   let out=await complete({...opts,labels});yes(labels.every(l=>out.sections[l].state==="DISPONIVEL"&&raw277(out.sections[l].data)===raw277(x.values[l]))&&out.fase5.state==="DISPONIVEL"&&out.fase5.sections[l].state==="DISPONIVEL"&&out.fase5.sections.quality.state==="DISPONIVEL"&&out.transport.callCount===calls.length&&out.transport.byteCount===bytes&&out.transport.phases===6&&!out.authorization_operational);
   results.push({derivedFourAssetsF5:{labels:labels.length,transport:out.transport,stages,viewBytes:out.bytes,elapsedMs:Date.now()-start},policyBytes:v.utf8(x.anchor.policyRaw).length,launcherBytes:v.utf8(launch).length,publishedViewBytes:Object.values(x.files).reduce((n,s)=>n+v.utf8(s).length,0),publishedFiles:Object.keys(x.files).length});
   // Four markets, two periods and baseline/spot from two of them: 7 unique
   // base buckets at most, so F5 selection may hit the existing budget.
   let mix=labels.concat(["derived/BINANCE:BTCUSDT/1d","derived/BINANCE:ETHUSDT/1d","market/BINANCE:BTCUSDT/4h","market/BINANCE:ETHUSDT/4h"]);
   start=Date.now();out=await complete({...opts,labels:mix,f5Labels:[l]});
   yes(mix.every(l=>out.sections[l].state==="DISPONIVEL")&&out.transport.callCount===calls.length&&out.transport.byteCount===bytes&&out.fase5.state==="DISPONIVEL");
   results.push({mixedDerivedAndBaseline:{labels:mix.length,transport:out.transport,stages,viewBytes:out.bytes,elapsedMs:Date.now()-start}});
   changeF5=true;out=await complete({...opts,labels});yes(labels.every(l=>out.sections[l].state==="DISPONIVEL")&&out.fase5.reason==="NA_VINCULO_INVALIDO");changeF5=false;
   // Oversize broad selection: no final diagnostic result, no partial release.
   let err="";try{await complete(opts)}catch(e){err=String(e)}yes(err.includes("HOST_CALL_BUDGET"));results.push({broadSelectionBlocked:err,actualCalls:calls.length,viewReads});
 });

 const integralFactory=()=>createIntegralTrader(createVerifier,createConnectorConsumer);
 function financialRecordFixture(a,view){
   const pack=x=>v.canon(x)+"\n",ACCOUNT="carteira/decisao-inicial.json",LEDGER="carteira/decisoes-adicionais.json",CP="carteira/checkpoint.json",GUARD="carteira/integridade.json";
   const f=dispatcherFixture("invented workflow","invented launcher"),first="7".repeat(40),pol={version:"P01C_V1",repo:REPO,issue_url:"https://api.github.com/repos/"+REPO+"/issues/1",allowed_user_ids:[123]},lp=v.parse('{"aggregate_max_pct":1.5,"individual_max_pct":1,"max_validity_minutes":1440,"version":"LIVE_LIMIT_V1"}',1024);
   const account=pack({fixture:"transport only"}),cp=pack({versao:3,caixa_usd:1000,caixa_reservado_usd:0,caixa_disponivel_usd:1000,ordens_limite:{},posicoes:{}}),
     anchor={head:first,account_sha256:v.digest(account),policy_sha256:v.digest(v.canon(pol)),decision_count:0,decision_prefix_sha256:v.digest("[]")},
     migration={head:first,limit_policy_sha256:v.digest(v.canon(lp)),decision_count:0,decision_prefix_sha256:v.digest("[]"),accepted_count:0,accepted_prefix_sha256:v.digest("[]")},
     guard=pack({version:2,anchor,migration,checkpoint_sha256:v.digest(cp),decision_count:0,decision_prefix_sha256:v.digest("[]"),accepted:[]});
   // This is a byte/proof fixture, intentionally NOT a valid engine checkpoint.
   const decision={id:"fixture-observation",lado:"ESPERA",mercado:"BINANCE:ETHUSDT",decidido_utc:time277(a.cut+180),justificativa:"fixture only"};
   function snapshot(sha,parents,rows){
     const files={[ACCOUNT]:account,[LEDGER]:pack(rows),[CP]:cp,[GUARD]:guard},inventory=f.build({...f.files,...files});
     return {commit:{sha,tree:inventory.sha,parents},tree:inventory.sha,inventory,files}
   }
   const record={version:1,scope:"SINTETICO_TESTE",identity:{run_id:a.run_id,attempt:a.attempt,cut:a.cut,portfolio_head:a.portfolio_head},view,snapshots:[snapshot(first,[],[]),snapshot(a.portfolio_head,[first],[decision])],
     policy:pol,limit_policy:lp,anchor_sha256:v.digest(v.canon(anchor)),migration_sha256:v.digest(v.canon(migration)),listing:{complete:true,observed_at:time277(a.cut+100),server_date:time277(a.cut+100)},comments:[]};
   let body={repo:REPO,path:LEDGER,commit:a.portfolio_head,sha256:v.digest(record.snapshots[1].files[LEDGER]),start:0,items:[{id:decision.id,execution_utc:decision.decidido_utc}]};
   record.comments=[{id:1,issue_url:pol.issue_url,user:{id:123},created_at:time277(a.cut+90),updated_at:time277(a.cut+90),body:"CR-PROOF-V1\n"+v.canon(body)}];
   function refresh(s){s.inventory=f.build({...f.files,...s.files});s.tree=s.inventory.sha;s.commit.tree=s.tree}
   return {record,refresh,pack,paths:{ACCOUNT,LEDGER,CP,GUARD}}
 }
 await test("Integral A/B closed requirement map and whole-section admission",async()=>{
   const trader=integralFactory(),plan=trader.plan(),keys=paths=>paths.map(JSON.stringify).sort();
   let actual=plan.requirements.filter(r=>r.selection==="VIEW_IMMUTABLE").flatMap(r=>r.paths.map(p=>[r.source,...r.source_path,...p]));
   yes(JSON.stringify(keys(actual))===JSON.stringify(keys([...v.baselinePaths(),...v.priorAnalyticPaths(),...v.derivedPaths()]))&&new Set(plan.labels).size===109&&plan.coreCount===13&&plan.f5Labels.length===5);
   const priority=trader.plan({fixture:true,exposure:{positions:["BINANCE:ETHUSDT"],orders:["BINANCE:FETUSDT"]}});
   yes(priority.markets[0].market==="BINANCE:FETUSDT"&&priority.markets[1].market==="BINANCE:ETHUSDT"&&new Set(priority.labels).size===109&&plan.markets[0].quote==="USD");
   await reject(()=>trader.plan({exposure:{positions:[],orders:[]}}));
   let x=fixtureV3(),o=await v.verify({...x,labels:plan.labels,readBudget:{calls:26,bytes:4*1024*1024,coreLabels:plan.labels.slice(0,plan.coreCount)}}),s=trader.summarize(plan,o,now);
   yes(s.core.available===13&&s.core.total===13&&s.state==="CONTEXTO_TECNICO_CORE_DISPONIVEL"&&!s.sufficient_for_action&&s.action_blockers.length>0);
   const broad=o.reads.length,small=await v.verify({...x,labels:plan.labels,readBudget:{calls:4,bytes:4*1024*1024,coreLabels:plan.labels.slice(0,plan.coreCount)}});
   yes(small.reads.length===4&&new Set(small.reads).size===4&&small.sections["report/cobertura"].state==="DISPONIVEL"&&Object.values(small.sections).some(r=>r.reason==="NA_HOST_BUDGET"));
   s=trader.summarize(plan,small,now);yes(s.core.available<13&&s.state==="CONTEXTO_TECNICO_PARCIAL"&&!s.sufficient_for_action);
   const core=plan.labels[1],changed=clone277(o);changed.sections[core].data.qualidade_dados="DADOS ATRASADOS";s=trader.summarize(plan,changed,now);yes(s.core.available===12&&s.coverage.find(r=>r.id===core).reason==="NA_QUALIDADE_CORE");
   let a=x.anchor.identity,ext={scope:"SINTETICO_TESTE",news:[{source:"fixture:news",id:"one",published_at:cut-2,known_at:cut-1}],prior_plan:{version:1,source:"fixture:plan",published_at:cut-5,known_at:cut-4,valid_until:cut+600}},r=trader.externalFixture(a,ext,v.digest(v.canon(ext)));
   yes(r.news.state==="DISPONIVEL_FIXTURE"&&r.prior_plan.state==="DISPONIVEL_FIXTURE");
   ext.news[0].known_at=cut+1;r=trader.externalFixture(a,ext,v.digest(v.canon(ext)));yes(r.news.reason==="NA_NOTICIAS_CAUSALIDADE"&&r.prior_plan.state==="DISPONIVEL_FIXTURE");
   results.push({map:{paths:actual.length,requirements:plan.requirements.length,labels:plan.labels.length,core:plan.coreCount,actionBlockers:s.action_blockers.length},broadReadBlobs:broad,smallReadBlobs:small.reads.length,budgetNA:Object.values(small.sections).filter(r=>r.reason==="NA_HOST_BUDGET").length});
 });
 await test("Integral C independent fixture bytes and proof boundary",async()=>{
   const a=mk().anchor.identity,head={initial:a.portfolio_head,final:a.portfolio_head,stable:true},d=createIntegralFinancialDiagnostic(createVerifier);
   const run=(f,opts={})=>d.diagnose({a,view:commit,head,now,fixture:true,record:v.canon(f.record),pin:v.digest(v.canon(f.record)),...opts});
   let f=financialRecordFixture(a,commit),r=run(f);
   yes(r.state==="NA"&&r.reason==="NA_MOTOR_ORACULO"&&r.transport_integrity==="PASS_SYNTHETIC"&&r.proof_suffix==="PASS_SYNTHETIC"&&r.suffix_items===1&&!r.financial_equivalence&&!r.authorization_operational);
   results.push({financialFixture:{snapshots:r.snapshots,blobs:r.blobs,proofs:r.proofs,suffixItems:r.suffix_items,bytes:r.bytes,engine:r.motor_semantics}});
   const failures=[
     ["FIN_IDENTITY",f=>f.record.identity.run_id++],
     ["FIN_BLOB_INTEGRITY",f=>f.record.snapshots[1].files[f.paths.CP]+=" "],
     ["FIN_CP_GUARD",f=>{let s=f.record.snapshots[1];s.files[f.paths.CP]=f.pack({versao:3,fixture:"changed"});f.refresh(s)}],
     ["FIN_LEDGER_PREFIX",f=>{let s=f.record.snapshots[0];s.files[f.paths.LEDGER]=f.pack([{id:"other",lado:"ESPERA",decidido_utc:time277(cut+60)}]);f.refresh(s)}],
     ["FIN_ANCESTRY",f=>f.record.snapshots[1].commit.parents=["8".repeat(40)]],
     ["FIN_PROOF_LIST",f=>f.record.listing.complete=false],
     ["FIN_COMMENT_IDENTITY",f=>f.record.comments[0].user.id=124],
     ["FIN_COMMENT_IDENTITY",f=>f.record.comments[0].updated_at=time277(cut+91)],
     ["FIN_PROOF_MISSING",f=>f.record.comments=[]],
     ["FIN_PROOF_SUFFIX",f=>{let r=f.record.comments[0],p=JSON.parse(r.body.split("\n")[1]);p.items=[];r.body="CR-PROOF-V1\n"+v.canon(p)}],
     ["FIN_PROOF_SUFFIX",f=>{let r=f.record.comments[0],p=JSON.parse(r.body.split("\n")[1]);p.sha256="0".repeat(64);r.body="CR-PROOF-V1\n"+v.canon(p)}],
     ["FIN_PROOF_TIME_OR_OVERLAP",f=>f.record.comments.push({...f.record.comments[0],id:2})],
     ["NA_RELEASE:TREE_INCOMPLETE",f=>f.record.snapshots[1].inventory.truncated=true]
   ];
   for(let [expected,mutate] of failures){f=financialRecordFixture(a,commit);mutate(f);r=run(f);yes(r.state==="BLOCKED"&&r.reason===expected)}
   f=financialRecordFixture(a,commit);r=run(f,{pin:"0".repeat(64)});yes(r.reason==="FIN_INDEPENDENT_FIXTURE_PIN");
   r=run(f,{head:{...head,final:"9".repeat(40),stable:false}});yes(r.reason==="FIN_CONCURRENT_HEAD");
   f=financialRecordFixture(a,commit);f.record.comments[0].created_at=f.record.comments[0].updated_at=time277(cut+180);f.record.listing.observed_at=f.record.listing.server_date=time277(cut+190);r=run(f,{now:cut+200});yes(r.reason==="FIN_PROOF_TIME_OR_OVERLAP");
   // Even coherently rehashed but economically false reservations do not
   // become a motor pass. The genuine Python oracle remains required.
   f=financialRecordFixture(a,commit);let snap=f.record.snapshots[1],cp=JSON.parse(snap.files[f.paths.CP]),guard=JSON.parse(snap.files[f.paths.GUARD]);cp.caixa_disponivel_usd=-1;cp.caixa_reservado_usd=1001;snap.files[f.paths.CP]=f.pack(cp);guard.checkpoint_sha256=v.digest(snap.files[f.paths.CP]);snap.files[f.paths.GUARD]=f.pack(guard);f.refresh(snap);r=run(f);yes(r.reason==="NA_MOTOR_ORACULO"&&r.risk_reservation==="NA_MOTOR_ORACULO"&&!r.financial_equivalence);
   r=run(f,{fixture:false});yes(r.reason==="NA_DIREITOS_E_EVIDENCIA_FINANCEIRA"&&!r.transport_integrity);
   results.push({financialNegativeCases:failures.length+3,rehashDoesNotProveRisk:true,realReads:0});
 });
 await test("Integral D synthetic CAS and ambiguity recovery",async()=>{
   const owner="fixture:manual",other="fixture:scheduled",id={run_id:101,attempt:1,commit,cut,portfolio_head:"f".repeat(40)},j=createIntegralRecoveryFixture(createVerifier);
   let s=j.begin(0,id,owner,now,cut+3600);await reject(()=>j.begin(0,id,other,now,cut+3600));await reject(()=>j.begin(s.revision,id,other,now,cut+3600));
   s=j.draft(s.revision,owner,h);let ro=createIntegralRecoveryFixture(createVerifier,s,v.digest(v.canon(s))),rd=ro.finishReadOnly(s.revision,owner);
   yes(rd.active===null&&rd.last.stage==="DONE"&&!rd.authorization_operational);
   await reject(()=>ro.begin(rd.revision,id,owner,now,cut+3600));
   await reject(()=>ro.begin(rd.revision,{...id,run_id:102,cut:cut-1},owner,now,cut+3600));
   s=j.prospective(s.revision,owner,now,cut+60,cut);yes(s.active.prospectiveE>=now+120&&s.active.prospectiveE%60===0);
   s=j.intent(s.revision,owner,"APPEND",h,now);let crash=createIntegralRecoveryFixture(createVerifier,s,v.digest(v.canon(s)));
   let blocked=crash.reconcile(s.revision,owner,null,now);yes(blocked.active.stage==="BLOCKED"&&blocked.active.intent.kind==="APPEND");
   await reject(()=>crash.intent(blocked.revision,owner,"APPEND",h,now));
   const exact=state=>({state:"EXACT",token:state.active.intent.token,hash:state.active.intent.hash,server_created_at:now});
   s=j.reconcile(s.revision,owner,exact(s),now);yes(s.active.stage==="APPEND_CONFIRMED");
   s=j.intent(s.revision,owner,"PROOF",h,now);
   let late=createIntegralRecoveryFixture(createVerifier,s,v.digest(v.canon(s))),bad=late.reconcile(s.revision,owner,{...exact(s),server_created_at:s.active.prospectiveE},s.active.prospectiveE);yes(bad.active.stage==="BLOCKED"&&bad.active.confirmed.length===1);
   s=j.reconcile(s.revision,owner,exact(s),now);s=j.intent(s.revision,owner,"MEMORY",h,now);
   let absent=createIntegralRecoveryFixture(createVerifier,s,v.digest(v.canon(s)));blocked=absent.reconcile(s.revision,owner,{state:"UNKNOWN"},now);yes(blocked.active.stage==="BLOCKED"&&blocked.active.confirmed.length===2);
   let recovered=createIntegralRecoveryFixture(createVerifier,s,v.digest(v.canon(s)));s=recovered.reconcile(s.revision,owner,exact(s),now);yes(s.active===null&&s.last.stage==="DONE"&&s.last.confirmed.length===3&&!s.authorization_operational);
   await reject(()=>createIntegralRecoveryFixture(createVerifier,s,"0".repeat(64)));
   results.push({journal:{cas:true,mutualExclusion:true,readOnly:true,prospective:true,ambiguousAppendBlocked:true,lateProofBlocked:true,ambiguousMemoryBlocked:true,exactRecovery:3,externalEffects:0}});
 });
 function integralHost(mode="FULL",fault=null){
  const time=n=>new Date(n*1000).toISOString().replace(".000Z","Z"),copy=o=>JSON.parse(JSON.stringify(o));
   let x=fixtureV3(),a=x.anchor.identity,decision=cut+20,side=decision+86400,until=cut+3600;
   if(mode==="PULSE"){
    a.mode=mode;a.requested="AUTO";
    let cat=v.catalog(mode);x.index.sections=Object.fromEntries(Object.entries(cat).map(([k,p])=>[k,{source:p[0],path:p.slice(1),state:"NA",reason:"NA_DIREITO_PENDENTE"}]));
    x.index.files={};delete x.files[x.part];delete x.files["parts/00001.json"];
    x.index.coverage={section:"technical/cobertura",state:"NA",reason:"NA_DIREITO_PENDENTE"};
    let dt=new Date((cut+7200)*1000).toISOString().replace(".000Z","Z");
    x.index.context={estado:"REFERENCIA_FULL",referencia_utc:new Date((cut-3600)*1000).toISOString().replace(".000Z","Z"),expira_em_utc:dt,artefato_origem:{id:99,sha256:h,expira_em_utc:dt},origem:{run_id:99,motor_sha:engine,workflow_sha:dispatcher,radar_sha256:h},sha256:h};
    let o=JSON.parse(x.files["overview.json"]);o.identity=a;o.context=x.index.context;o.coverage=x.index.coverage;x.files["overview.json"]=v.canon(o);x.index.overview=v.measure(x.files["overview.json"]);x.receipt.overview=x.index.overview;x.labels=["technical/cobertura"];
   }else{a.requested="FULL";let o=JSON.parse(x.files["overview.json"]);o.identity=a;x.files["overview.json"]=v.canon(o);x.index.overview=v.measure(x.files["overview.json"]);x.receipt.overview=x.index.overview}
   let ids=v.series.map((id,i)=>({id,i})).filter(({id})=>id.period==="4h"||mode==="FULL"&&id.period==="1d"),all=v.series.filter(id=>["4h","1d"].includes(id.period));
   let fPolicy=v.canon({version:1,scope:a.scope,purpose:"ANALISE_PESSOAL_NAO_COMERCIAL",grants:all.map(identity=>({identity,from_s:cut-2*86400,until_s:until,decision_sha256:h,rights:{calculation:true,derived:true,private_export:true,ai:true,textual:false,quality:true,reuse:false}}))});
   let gPolicy=v.canon({version:1,scope:a.scope,purpose:"TRADER_F5_PESSOAL_NAO_COMERCIAL",grants:all.map(identity=>({identity,from_s:cut-2*86400,until_s:until,evidence:h,rights:{git_storage:true,ai_analysis:true,derived_export:true,reuse:false}}))});
   let auth={repo:REPO,workflow:WF,engine,tree,dispatcher,workflow_sha256:h,launcher_sha256:h,run_id:a.run_id,cut,mode:a.mode,scope:a.scope,policy_sha256:v.digest(fPolicy)},gitHash=v.digest(gPolicy),dig={f5_policy_sha256:auth.policy_sha256,git_policy_sha256:gitHash},legacy={"manifesto_incremental.json":{sha256:h,bytes:100},[mode==="FULL"?"radar.json":"pulso_privado.json"]:{sha256:h,bytes:200}};
   x.anchor.f5={authority:auth,policyRaw:fPolicy,gitPolicyRaw:gPolicy,gitPolicyHash:gitHash,legacy};
   let art={...x.meta.list.artifacts[0],id:103,name:"fase5-privado"};x.meta.list.artifacts.push(art);x.meta.list.total_count++;x.meta.details[103]=art;
   let rows=Object.fromEntries(v.fLabels.map((label,i)=>[label,{state:"NA",reason:mode==="PULSE"&&v.series[i].period!=="4h"?"NA_NAO_COLETADO":"NA_DIREITO_PENDENTE"}]));
   for(let {id,i} of ids){let last=v.boundary(cut,id.period),path=v.seriesPath(i),value={estado:"AVALIADO",identity:id,known_at_s:decision,valid_until_s:until,first_s:v.boundary(cut,id.period,-1),last_s:last,count:1,input_sha256:h,decision_sha256:h,l1:{estado:"NA",motivo:"NA_AQUECIMENTO"},l6:{estado:"NA",motivo:"NA_DIREITO_PENDENTE"}};x.files[path]=v.canon(value);rows[v.fLabels[i]]={state:"DISPONIVEL",path,measurement:v.measure(x.files[path]),known_at_s:decision,valid_until:until}}
   let quality={escopo:"COBERTURA_TECNICA_F5",tecnico:{estado:"COMPLETO",atualizados:ids.length,esperados:ids.length},known_at_s:decision,valid_until_s:until};
   x.files["f5/quality.json"]=v.canon(quality);
   let d={version:1,status:"PROVISORIO",authorization_operational:false,identity:auth,legacy,local_original:{payload:{sha256:h,bytes:100},manifest:{sha256:h,bytes:100}},decision_s:decision,sidecar_until:side,valid_until:until,sections:rows,quality:{state:"DISPONIVEL",path:"f5/quality.json",measurement:v.measure(x.files["f5/quality.json"]),valid_until:until},...dig};
   x.files["f5/index.json"]=v.canon(d);x.receipt.version=2;x.receipt.fase5={index:v.measure(x.files["f5/index.json"]),artifact:v.artifacts(a,x.meta,now,true)["fase5-privado"],valid_until:until,...dig};let l=v.fLabels[ids[0].i];x.f5Labels=[l,"quality",v.fLabels[2]];x.seal();

   const wf="synthetic pinned workflow B1 F5\n",launch=Object.entries({ENGINE:engine,TRADER_POLICY_SHA256:a.policy_sha256,F5_POLICY_SHA256:auth.policy_sha256,F5_GIT_POLICY_SHA256:gitHash}).map(([k,z])=>k+' = "'+z+'"\n').join("")+declaration("TRADER_POLICY",compress277(x.anchor.policyRaw),true)+declaration("F5_POLICY",fPolicy)+declaration("F5_GIT_POLICY",gPolicy);
   auth.workflow_sha256=v.digest(wf);auth.launcher_sha256=v.digest(launch);x.files["f5/index.json"]=v.canon(d);x.receipt.fase5.index=v.measure(x.files["f5/index.json"]);x.seal();
   const release={engine,dispatcher,engineTree:tree,basePolicyHash:a.policy_sha256,workflowHash:auth.workflow_sha256,launcherHash:auth.launcher_sha256,f5PolicyHash:auth.policy_sha256,f5GitPolicyHash:gitHash};
   const payload={version:1,type:"legacy_upload_inputs",identity:a,release:{workflow_sha256:release.workflowHash,launcher_sha256:release.launcherHash,f5_policy_sha256:release.f5PolicyHash,f5_git_policy_sha256:release.f5GitPolicyHash},files:legacy,artifact:{name:"radar-privado",producer_step:"coleta",upload_step:"artefato_radar"}};
   const marker="RADAR_LEGACY_ATTESTATION_V1 "+v.canon(payload);
   let step=(number,name,s,e)=>({number,name,status:"completed",conclusion:"success",started_at:time(cut+s),completed_at:time(cut+e)});
   const jobs={total_count:1,jobs:[{id:501,name:"coletar",run_id:101,run_attempt:1,head_sha:dispatcher,head_branch:"main",status:"completed",conclusion:"success",run_url:"https://api.github.com/repos/"+REPO+"/actions/runs/101",started_at:time(cut-5),completed_at:time(cut+100),steps:[step(1,"Set up job",-5,-3),step(2,"Gerar relatório sincronizado e histórico licenciado",-3,55),step(3,"Run actions/upload-artifact@v7",55,70),step(4,"Complete job",70,100)]}]};
   const raw=[[-5,"Setup"],[-3,"##[group]Run set -euo pipefail"],[-2,"\x1b[36;1mpython scripts/coletar-radar.py relatorios || status=$?\x1b[0m"],[-1,"##[endgroup]"],[20,marker],[54,"fase=geracao_relatorio segundos=57 status=0"],[55,"##[group]Run actions/upload-artifact@v7"],[56,"  name: radar-privado"],[57,"##[endgroup]"],[61,"SHA256 digest of uploaded artifact is "+h],[62,"Artifact radar-privado successfully finalized. Artifact ID 102"],[63,"Artifact radar-privado has been successfully uploaded! Final size is 123 bytes. Artifact ID is 102"],[99,"Cleaning up orphan processes"]].map(([n,s])=>time(cut+n).replace("Z",".1234567Z")+" "+s).join("\n")+"\n";
   const root="https://api.github.com/repos/"+REPO,ai="https://api.github.com/repos/Tawfik-Metwally/crypto-radar-ai",general=root+"/actions/artifacts?per_page=10&page=1",listPath=root+"/actions/runs?branch=main&event=workflow_dispatch&per_page=10&page=1",branchPath=root+"/branches?per_page=100";
   const routes={[root]:x.meta.repo,[branchPath]:[{name:REF,commit:{sha:commit}}],[root+"/git/commits/"+commit]:{sha:commit,tree:{sha:tree}},[root+"/git/trees/"+tree+"?recursive=1"]:x.meta.tree,[root+"/actions/workflows/kraken-privado.yml"]:x.meta.workflow,[listPath]:{total_count:1,workflow_runs:[x.meta.run]},[root+"/actions/runs/101"]:x.meta.run,[ai+"/git/commits/"+engine]:{sha:engine,tree:{sha:tree}},[root+"/actions/runs/101/jobs?filter=latest&per_page=10&page=1"]:jobs,[root+"/actions/runs/101/artifacts?per_page=10&page=1"]:x.meta.list,[general]:copy(x.meta.list)};

   const f=dispatcherFixture(wf,launch),pins={...release,codeAuthority:{...f.policy,version:2}};delete pins.dispatcher;
   routes[root+"/git/commits/"+f.baseline]={sha:f.baseline,tree:{sha:f.b.sha},parents:[]};
   routes[root+"/git/commits/"+dispatcher]={sha:dispatcher,tree:{sha:f.next.sha},parents:[{sha:f.baseline}]};
   routes[root+"/git/trees/"+f.b.sha+"?recursive=1"]=f.b;
   routes[root+"/git/trees/"+f.next.sha+"?recursive=1"]=f.next;

   const comparePath=root+"/compare/"+f.baseline+"..."+dispatcher+"?per_page=1&page=2";
   routes[comparePath]={url:comparePath.split("?")[0],base_commit:{sha:f.baseline},merge_base_commit:{sha:f.baseline},status:"ahead",ahead_by:12345,behind_by:0,total_commits:12345,commits:[{sha:"2".repeat(40)}]};



   const baseRows=copy(x.meta.list.artifacts);routes[branchPath].push({name:"main",commit:{sha:a.portfolio_head}});
   const authRaw=JSON.stringify({version:2,authorization_operational:false,candidate:{commit:pins.engine,tree:pins.engineTree},release:pins,provenance:{analyticalProfile:3,derivedGrantFromS:fault==="cut"?cut+1:cut-1,cursor:"research/DEC276_CURSOR_DIAGNOSTICO.json"}});
   const pin={ref:"9".repeat(40),oid:v.oid(authRaw),sha256:fault==="authority"?h:v.digest(authRaw)};
   const calls=[],readPaths=[];let bytes=0,snapshots=0,branches=0,latest=0,cursors=0,tick=now;
   function response(s,blob=false){yes(typeof s==="string");bytes+=v.utf8(s).length;return blob?{result:{content:s,sha:v.oid(s),encoding:"utf-8"}}:{result:{content:s}}}
   const host={clock:()=>tick,fetch:async({url})=>{calls.push(url);let r;if(url.includes("/actions/artifacts?per_page=100&page=")){snapshots++;r={total_count:baseRows.length,artifacts:copy(baseRows)};if(fault==="f5"&&snapshots===2)r.artifacts=r.artifacts.map(z=>z.name==="fase5-privado"?{...z,expired:true}:z);if(fault==="artifact-growth"&&snapshots===2){r.total_count=101;while(r.artifacts.length<100)r.artifacts.push({id:200+r.artifacts.length,name:"unrelated",workflow_run:{id:1}})}}else{yes(Object.hasOwn(routes,url));r=copy(routes[url]);if(url===listPath){latest++;if(fault==="in_progress"||fault==="run-race"&&latest===2)r.workflow_runs[0].status="in_progress"}if(url===branchPath){branches++;if(branches===2&&fault==="view-race")r.find(z=>z.name===REF).commit.sha="8".repeat(40);if(branches===2&&fault==="main-race")r.find(z=>z.name==="main").commit.sha="8".repeat(40)}if(fault==="tree"&&url===root+"/git/trees/"+tree+"?recursive=1")r.truncated=true}return response(JSON.stringify(r))},
   fetchFile:async({repository_full_name,path,ref})=>{calls.push(path);let s;if(repository_full_name==="Tawfik-Metwally/crypto-radar-knowledge"){if(path.endsWith("AUTORIDADE_RELEASE_DIAGNOSTICA_V2.json")){yes(ref===pin.ref);s=authRaw}else{yes(ref==="main"&&path==="research/DEC276_CURSOR_DIAGNOSTICO.json");cursors++;s=JSON.stringify({version:1,namespace:"DEC276-CONSUMO-REAL-DIAG",authorization_operational:false,seenRuns:fault==="duplicate"||fault==="cursor-race"&&cursors>=7?[101]:[]})}}else if(ref===dispatcher){s=path===WF?wf:launch;if(fault==="code")s+="changed"}else{yes(ref===commit);readPaths.push(path);s=x.files[path]}return response(s,true)},
   fetchJobLogs:async()=>{calls.push("log");return response(fault==="anchor"?raw.replace(marker,"NO_ATTESTATION"):raw)}};
   const record=financialRecordFixture(a,commit),financialFixture=v.canon(record.record);
   const oracleTarget={scope:a.scope,repo:a.repo,workflow:a.workflow,branch:a.branch,run_id:a.run_id,attempt:a.attempt,cut:a.cut,expires_at:a.expires_at,mode:a.mode,requested:a.requested,portfolio_head:a.portfolio_head,view:commit,view_tree:tree,engine:a.engine,engine_tree:pins.engineTree,dispatcher:a.dispatcher,dispatcher_tree:f.next.sha,baseline_commit:f.baseline,baseline_tree:f.b.sha,policy_sha256:a.policy_sha256,manifest_sha256:a.manifest_sha256,workflow_sha256:pins.workflowHash,launcher_sha256:pins.launcherHash,artifact:v.artifacts(a,x.meta,now)["radar-privado"],financial_head:{initial:a.portfolio_head,final:a.portfolio_head,stable:true}};
   return {host,pin,calls,readPaths,financialFixture,financialPin:v.digest(financialFixture),bytes:()=>bytes,oracleTarget};
 }
 await test("Integral E end-to-end selected batches and measured bootstrap",async()=>{
   const f=integralHost(),started=Date.now(),r=await integralFactory().run({message:"coleta nova",host:f.host,pin:f.pin,fixture:true,financialFixture:f.financialFixture,financialPin:f.financialPin});
   if(r.state!=="DIAGNOSTICO_PARCIAL")throw Error(JSON.stringify(r));
   yes(r.analysis.core.available===13&&r.analysis.core.total===13&&r.finance.transport_integrity==="PASS_SYNTHETIC"&&!r.finance.financial_equivalence&&!r.authorization_operational&&!r.cursor_write_performed);
   yes(r.verified_context.fase5.state==="DISPONIVEL"&&r.metrics.logical_calls===f.calls.length&&r.metrics.logical_bytes===f.bytes()&&r.metrics.bootstrap_calls===2&&r.transport.phases===7&&r.transport.callCount<=60&&new Set(f.readPaths).size===f.readPaths.length);
   yes(r.transport.integralPhases.every(p=>p.calls<=14&&p.bytes<=8*1024*1024)&&r.transport.integralPhases.reduce((n,p)=>n+p.calls,0)===f.calls.length&&r.transport.integralPhases.reduce((n,p)=>n+p.bytes,0)===f.bytes());
   yes(r.memory_draft.report_sha256===v.digest(JSON.stringify(r.report_draft))&&r.report_draft.decision==="NA_NENHUMA_INSTRUCAO_GERADA");
   results.push({integralEndToEnd:{calls:f.calls.length,bytes:f.bytes(),bootstrap:r.metrics.bootstrap_bytes,phases:r.transport.integralPhases,viewReads:f.readPaths.length,elapsedMs:Date.now()-started,core:r.analysis.core,context:r.analysis.context,available:Object.values(r.verified_context.sections).filter(z=>z.state==="DISPONIVEL").length,budgetNA:Object.values(r.verified_context.sections).filter(z=>z.reason==="NA_HOST_BUDGET").length,finance:r.finance.reason,financialBytes:r.finance.bytes,f5:r.verified_context.fase5.state}});
 });
 await test("Integral E fail-closed eligibility and reconciliation",async()=>{
   const outcomes=[];
   for(let fault of ["authority","duplicate","in_progress","tree","code","anchor","cut","run-race","view-race","cursor-race","main-race","f5"]){
     const f=integralHost("FULL",fault),r=await integralFactory().run({message:"coleta nova",host:f.host,pin:f.pin,fixture:true,financialFixture:f.financialFixture,financialPin:f.financialPin});
     if(fault==="main-race"){yes(r.state==="DIAGNOSTICO_PARCIAL"&&r.finance.reason==="FIN_CONCURRENT_HEAD")}else if(fault==="f5"){yes(r.state==="DIAGNOSTICO_PARCIAL"&&r.verified_context.fase5.state==="NA"&&r.analysis.core.available===13)}else{if(r.state!=="NA")throw Error(fault+":"+r.state);yes(!r.verified_context)}
     yes(!r.authorization_operational&&!r.cursor_write_performed);outcomes.push({fault,state:r.state,reason:r.reason||r.finance.reason,calls:f.calls.length,reads:f.readPaths.length})
   }
   const f=integralHost("PULSE"),r=await integralFactory().run({message:"coleta nova",host:f.host,pin:f.pin,fixture:true});
   yes(r.state==="NA"&&f.readPaths.length===0);outcomes.push({fault:"PULSE",state:r.state,reason:r.reason,calls:f.calls.length,reads:0});results.push({integralFaults:outcomes});
 });


 // New independent corpus gate, never part of earlier suites. The caller
 // passes exact Python-emitted bytes and their independently measured digest.
 if(financialCorpus!==null)await test("Integral C frozen Python V3 proof corpus comparison",async()=>{
   const {raw,sha256}=financialCorpus;yes(v.digest(raw)===sha256);
   const c=JSON.parse(raw);
   yes(c.scope==="SINTETICO_TESTE"&&c.authorization_operational===false&&c.full_engine_executed===false&&c.source_commit==="974c835b9955fe9919887d47224b76c6d234089a"&&v.digest(c.ledger_raw)===c.ledger_sha256);
   const a=mk().anchor.identity,head={initial:a.portfolio_head,final:a.portfolio_head,stable:true},d=createIntegralFinancialDiagnostic(createVerifier);
   const make=()=>{let f=financialRecordFixture(a,commit),s=f.record.snapshots[1];s.files[f.paths.LEDGER]=c.ledger_raw;f.refresh(s);f.record.comments[0].body=c.proof_body;return f};
   const run=(f,at=now)=>{let raw=v.canon(f.record);return d.diagnose({a,view:commit,head,now:at,fixture:true,record:raw,pin:v.digest(raw)})};
   const body=(f,change)=>{let r=f.record.comments[0],b=JSON.parse(r.body.split("\n")[1]);change(b);r.body="CR-PROOF-V1\n"+v.canon(b)};
   const table=[
    ["valid_limit","NA_MOTOR_ORACULO",()=>{}],
    ["wrong_author","FIN_COMMENT_IDENTITY",f=>f.record.comments[0].user.id=124],
    ["edited","FIN_COMMENT_IDENTITY",f=>f.record.comments[0].updated_at=time277(cut+91)],
    ["late","FIN_PROOF_TIME_OR_OVERLAP",f=>{f.record.comments[0].created_at=f.record.comments[0].updated_at=time277(cut+180);f.record.listing.observed_at=f.record.listing.server_date=time277(cut+190)}],
    ["future","FIN_COMMENT_IDENTITY",f=>f.record.comments[0].created_at=f.record.comments[0].updated_at=time277(cut+110)],
    ["hash","FIN_PROOF_SUFFIX",f=>body(f,b=>b.sha256="0".repeat(64))],
    ["suffix","FIN_PROOF_SUFFIX",f=>body(f,b=>b.items=[])],
    ["wrong_commit","FIN_PROOF_BODY",f=>body(f,b=>b.commit="8".repeat(40))],
    ["not_ancestor","FIN_ANCESTRY",f=>f.record.snapshots[1].commit.parents=["8".repeat(40)]],
    ["incomplete","FIN_PROOF_LIST",f=>f.record.listing.complete=false]
   ];
   let outcomes=[];
   for(let [name,reason,mutate] of table){
     let f=make();mutate(f);let r=run(f,name==="late"?cut+200:now),p=c.proofs.find(x=>x.name===name);
     yes(p&&r.reason===reason&&r.authorization_operational===false&&!r.financial_equivalence&&!r.execution_proof);
     const transportPass=r.proof_suffix==="PASS_SYNTHETIC";yes(transportPass===(p.state==="VALIDA"));
     outcomes.push({name,python:p.state,python_reason:p.reason,js:r.state,js_reason:r.reason,proof_transport_match:true});
   }
   // Python permits a pending unverified witness; the JS envelope cannot
   // represent unknown commit bytes. Explicitly block, never mark as equal.
   let f=make();delete f.record.snapshots[1].files[f.paths.LEDGER];let r=run(f);
   yes(r.state==="BLOCKED"&&!r.financial_equivalence);
   // A coherently hashed invalid limit geometry is outside the JS proof
   // validator's economic semantics. This is a known boundary, not parity.
   f=make();let s=f.record.snapshots[1];s.files[f.paths.LEDGER]=c.ledger_raw.replace('"stop_usdt":92','"stop_usdt":101');f.refresh(s);body(f,b=>b.sha256=v.digest(s.files[f.paths.LEDGER]));r=run(f);
   yes(r.reason==="NA_MOTOR_ORACULO"&&r.proof_suffix==="PASS_SYNTHETIC"&&!r.financial_equivalence&&!r.authorization_operational);
   results.push({pythonProofCorpus:{sha256,commonCases:outcomes.length,matched:outcomes.length,outcomes,nonComparable:["unverified_commit","invalid_limit_geometry"],riskPythonOnly:c.risk,fullFinancialParity:false}});
 });

 // Opt-in new oracle-only tests; private fixture bundle supplied externally.
 // Export synthetic mock context without running any prior test.
 if(only?.includes("Oracle fixture target export"))fixtures.push(integralHost().oracleTarget);
 if(oracleBundle!==null){
   const o=createFinancialOracleEvidence(v),{pin:authority,raws,envelope}=oracleBundle;
   let inspected=null;
   const inspect=()=>inspected||(inspected=o.inspect(raws,authority));
   await test("Oracle A accepted complete Python corpus",async()=>{
     const t0=Date.now(),c=inspect();
     yes(c.summary.results===30&&c.summary.fingerprints===14&&c.summary.proofs===3&&c.summary.transitions===8&&c.summary.history_decisions===5&&c.summary.source_records===24);
     yes(c.summary.semantic_reference==="PASS_ACCEPTED_CORPUS"&&c.summary.snapshot_applicability==="NA_SNAPSHOT_ORACLE_BINDING");
     yes(c.reference.member.kind==="CHECKPOINT_FIXTURE_NOT_PRODUCTION"&&c.reference.member.measurement.sha256===c.reference.checkpoint.sha256&&c.proof_transition.checkpoint.sha256!==c.reference.checkpoint.sha256);
     yes(c.transitions.idempotence.before.sha256===c.transitions.idempotence.after.sha256);
     let cases=0;for(let name of o.fileNames){let altered={...raws,[name]:raws[name]+" "};await reject(()=>o.inspect(altered,authority));cases++}
     for(let raw of ['{"x":1,"x":2}','{"x":1,"\\u0078":2}','{"x":1e999}','{"x":1}x','['.repeat(82)+'0'+']'.repeat(82)]){await reject(()=>o.strict(raw));cases++}
     results.push({oracleCorpus:c.summary,negativeRawCases:cases,wallMs:Date.now()-t0,rawHashes:o.fileNames.map(n=>({name:n,bytes:authority.files[n].bytes}))})
   });

   await test("Oracle A2 authentic original proof transport differential",async()=>{
     const c=inspect(),original=o.strict(raws["original-output.json"]),w=original.witnesses.proof;
     const policy={repo:REPO,issue_url:"https://api.github.com/repos/"+REPO+"/issues/1",allowed_user_ids:[123]};
     const execution=o.strict(w.decisions)[0].entrada_utc,base={rows:[w.comment],ledger:w.decisions,policy,listingComplete:true,observed:w.observed_at,ancestry:w.ancestry_fixture};
     const cases=[
       ["proof_valid",{},null],
       ["incomplete_listing",{listingComplete:false},"ORACLE_PROOF_LIST"],
       ["late_proof",{rows:[{...w.comment,created_at:execution,updated_at:execution}]},"ORACLE_PROOF_ITEM"],
       ["edited_proof",{rows:[{...w.comment,updated_at:execution}]},"ORACLE_PROOF_AUTHOR"],
       ["wrong_author",{rows:[{...w.comment,user:{id:999}}]},"ORACLE_PROOF_AUTHOR"],
       ["wrong_hash",{ledger:"[]"},"ORACLE_WITNESS_BYTES"],
       ["not_ancestor",{ancestry:false},"ORACLE_PROOF_ANCESTRY"],
       ["overlap",{rows:[w.comment,{...w.comment,id:2}]},"ORACLE_PROOF_OVERLAP"]
     ];
     let outcomes=[];
     for(let [name,delta,reason] of cases){let js=null;try{let r=o.receiptTransport({...base,...delta});yes(!r.authorization_operational&&!r.execution_proof);js=r.state}catch(e){js=String(e).replace(/^Error: /,"")}
       yes(js===(reason||"PASS_TRANSPORT_FIXTURE")&&((original.results[name]==="PASS")===(reason===null)));
       outcomes.push({case:name,python:original.results[name],js,match:"TRANSPORT_CLASSIFICATION"})
     }
     const q=o.strict(raws["proof-output.json"]),at=new Date(Date.parse(q.proof.created_at)-1000).toISOString().replace(".000Z","Z");
     let code=null;try{o.receiptTransport({rows:[q.proof],ledger:q.ledger,policy:{repo:"synthetic-owner/paper-model",issue_url:"https://api.github.com/repos/synthetic-owner/paper-model/issues/6",allowed_user_ids:[7]},listingComplete:true,observed:at,ancestry:true})}catch(e){code=String(e).replace(/^Error: /,"")}
     yes(q.results.future_clock==="FUTURE_PROOF"&&code==="ORACLE_PROOF_CLOCK");
     outcomes.push({case:"future_clock",python:q.results.future_clock,js:code,match:"TRANSPORT_CLASSIFICATION"});
     results.push({authenticProofDifferential:{matched:outcomes.length,cases:outcomes,notCompared:["cursor_rollback:no_later_checkpoint_bytes","financial_semantics:external_motor_only"],priorCorpusRerun:false}})
   });
   await test("Oracle B externally pinned reference envelope and mutations",async()=>{
     let c=inspect(),f=integralHost(),target=f.oracleTarget,e=o.strict(envelope),limit=e.clock.valid_until,check=(raw=envelope,pin=authority,t=target,at=now,seen=[])=>o.checkEnvelope(raw,pin,t,at,limit,seen,c);
     let r=check();yes(r.reason==="NA_SNAPSHOT_ORACLE_BINDING"&&r.oracle_transport==="PASS_SYNTHETIC_PINNED"&&r.semantic_reference==="PASS_ACCEPTED_CORPUS"&&!r.financial_equivalence&&!r.execution_proof&&!r.zip_production_equivalence&&!r.authorization_operational);
     // An adversary cannot update the external pin. Independently authored
     // malformed fixtures below are additionally tested with a fixture pin,
     // to exercise semantic binding after the outer digest check.
     let mutations=[
       ["run",e=>e.target.run_id++],["attempt",e=>e.target.attempt++],["cut",e=>e.target.cut++],
       ["commit",e=>e.target.view="8".repeat(40)],["tree",e=>e.target.view_tree="8".repeat(40)],
       ["portfolio",e=>e.target.portfolio_head="8".repeat(40)],["artifact",e=>e.target.artifact.id++],
       ["artifact_digest",e=>e.target.artifact.sha="8".repeat(64)],["policy",e=>e.target.policy_sha256="8".repeat(64)],
       ["engine",e=>e.target.engine="8".repeat(40)],["dispatcher_tree",e=>e.target.dispatcher_tree="8".repeat(40)],
       ["authority",e=>e.authority="fixture:publisher"],["corpus_ref",e=>e.corpus.ref="8".repeat(40)],
       ["member",e=>e.reference.member.measurement.sha256="8".repeat(64)],["guard",e=>e.reference.guard.sha256="8".repeat(64)],
       ["ledger",e=>e.reference.ledger.sha256="8".repeat(64)],["migration",e=>e.reference.migration_sha256="8".repeat(64)],
       ["proof",e=>delete e.proof_transition.proof],["author",e=>e.authority="fixture:wrong-author"],
       ["clock",e=>e.clock.server_date++],["stale",e=>e.clock.valid_until=now],
       ["reuse",e=>e.grants.reuse=true],["scope",e=>e.scope="PRIVADO"],["field_grant",e=>e.grants.fields.pop()],
       ["risk_witness",e=>e.gates.risk="complete-output.json"],
       ["post_state",e=>e.transition_inputs.sale.after.sha256="8".repeat(64)],
       ["prefix",e=>e.transition_inputs.admission.previous_ledger.sha256="8".repeat(64)],
       ["promote",e=>e.binding="SNAPSHOT_APPLICABLE"],["auth",e=>e.authorization_operational=true]
     ];
     let checks=[];
     for(let [name,mut] of mutations){let x=JSON.parse(envelope);mut(x);let raw=JSON.stringify(x),p={...authority,envelope:{...authority.envelope,measurement:o.measure(raw)}};
       await reject(()=>check(raw));await reject(()=>check(raw,p));checks.push(name)}
     // Lexically fractional version is not an integer even when Number(1.0)=1.
     let fractional=envelope.replace(/"version"\s*:\s*1,/, '"version": 1.0,');
     yes(fractional!==envelope);await reject(()=>check(fractional,{...authority,envelope:{...authority.envelope,measurement:o.measure(fractional)}}));
     await reject(()=>check(envelope,authority,target,limit));await reject(()=>check(envelope,authority,target,now,[target.run_id]));
     let race=JSON.parse(JSON.stringify(target));race.financial_head.final="8".repeat(40);race.financial_head.stable=false;await reject(()=>check(envelope,authority,race));
     let changed={...authority,authority:"fixture:other"};await reject(()=>check(envelope,changed));
     // A rehashed result in the data file still fails the independent corpus
     // digest, even when syntactically valid and internally coherent.
     let changedRisk=JSON.parse(raws["original-output.json"]);changedRisk.witnesses.pending_limit.risk.risco_reservado_usd=0;
     await reject(()=>o.inspect({...raws,"original-output.json":JSON.stringify(changedRisk)},authority));
     results.push({envelopeMutations:checks.length,independentPinRejections:checks.length,repinnedFixtureRejections:checks.length,extraContextChecks:6,allBlocked:true,referenceOnly:true})
   });
   await test("Oracle C integrated fixture budget and reconciliation",async()=>{
     function host(fault=null,oracleFault=null){
       let f=integralHost("FULL",fault),fetch=f.host.fetchFile,extraCalls=0,extraBytes=0,reads=[];
       f.host.fetchFile=async args=>{
         if(args.path.startsWith("experiments/trader_integral_nozip/")){
           extraCalls++;reads.push(args.path);let name=args.path.split("/").at(-1),raw=name==="envelope.json"?envelope:raws[name],ref=name==="envelope.json"?authority.envelope.ref:authority.corpus_ref;
           yes(args.repository_full_name===REPO&&args.ref===ref&&typeof raw==="string"&&args.encoding==="utf-8");
           if(oracleFault==="interrupt"&&name==="original-output.json")throw Error("ORACLE_INTERRUPTED");
           if(oracleFault==="hash"&&name==="complete-output.json")raw+=" ";
           extraBytes+=v.utf8(raw).length;
           return {result:{content:raw,sha:v.oid(raw),encoding:"utf-8"}}
         }
         return fetch(args)
       };
       return {...f,extra:()=>({calls:extraCalls,bytes:extraBytes,reads})}
     }
     async function execute(f,opts={}){
       const start=Date.now(),r=await integralFactory().run({message:"coleta nova",host:f.host,pin:f.pin,fixture:true,oraclePin:authority,...opts});
       yes(!r.authorization_operational&&!r.cursor_write_performed);
       if(r.state==="DIAGNOSTICO_PARCIAL"){
         yes(r.metrics.logical_calls===f.calls.length+f.extra().calls&&r.metrics.logical_bytes===f.bytes()+f.extra().bytes&&r.transport.callCount===r.metrics.logical_calls&&r.transport.byteCount===r.metrics.logical_bytes);
         yes(r.transport.integralPhases.every(p=>p.calls<=14&&p.bytes<=8*1024*1024)&&r.transport.integralPhases.reduce((n,p)=>n+p.calls,0)===r.metrics.logical_calls&&r.transport.integralPhases.reduce((n,p)=>n+p.bytes,0)===r.metrics.logical_bytes&&r.metrics.logical_calls<=60&&r.metrics.logical_bytes<=16*1024*1024);
         yes(new Set(f.readPaths).size===f.readPaths.length&&new Set(f.extra().reads).size===f.extra().reads.length&&!r.finance.financial_equivalence&&!r.finance.execution_proof);
       }
       return {r,elapsedMs:Date.now()-start}
     }
     let f=host(),{r,elapsedMs}=await execute(f);
     if(r.state!=="DIAGNOSTICO_PARCIAL"||r.finance.reason!=="NA_SNAPSHOT_ORACLE_BINDING")throw Error(JSON.stringify({state:r.state,reason:r.reason,finance:r.finance,metrics:r.metrics}));
     yes(r.transport.oracleFinalReserve===6&&r.transport.oracleFinalPageBound===1&&r.finance.semantic_reference==="PASS_ACCEPTED_CORPUS"&&f.extra().calls===6&&r.metrics.bootstrap_calls===8&&r.analysis.core.available===13&&r.report_draft.oracle_envelope_sha256===authority.envelope.measurement.sha256&&r.memory_draft.report_sha256===v.digest(JSON.stringify(r.report_draft)));
     results.push({oracleIntegrated:{calls:r.metrics.logical_calls,bytes:r.metrics.logical_bytes,bootstrapCalls:r.metrics.bootstrap_calls,bootstrapBytes:r.metrics.bootstrap_bytes,extraCalls:f.extra().calls,extraBytes:f.extra().bytes,phases:r.transport.integralPhases,viewReads:f.readPaths.length,core:r.analysis.core,context:r.analysis.context,available:Object.values(r.verified_context.sections).filter(x=>x.state==="DISPONIVEL").length,budgetNA:Object.values(r.verified_context.sections).filter(x=>x.reason==="NA_HOST_BUDGET").length,f5:r.verified_context.fase5.state,finance:r.finance.reason,elapsedMs}});
     f=host();({r}=await execute(f,{oracleBudget:{calls:5,bytes:4*1024*1024}}));yes(r.state==="DIAGNOSTICO_PARCIAL"&&r.finance.reason==="NA_HOST_BUDGET"&&f.extra().calls===0&&r.analysis.core.available===13);
     f=host(null,"hash");({r}=await execute(f));yes(r.state==="DIAGNOSTICO_PARCIAL"&&r.finance.reason==="ORACLE_BLOB"&&f.extra().calls===5&&!r.report_draft.oracle_envelope_sha256);
     f=host("main-race");({r}=await execute(f));yes(r.state==="DIAGNOSTICO_PARCIAL"&&r.finance.reason==="ORACLE_TARGET"&&!r.finance.semantic_reference);
     f=host("view-race");({r}=await execute(f));yes(r.state==="NA"&&r.reason==="VIEW_CHANGED_AFTER_READ"&&!r.verified_context);
     f=host("cursor-race");({r}=await execute(f));yes(r.state==="NA"&&r.reason==="HOST_CURSOR_CHANGED"&&!r.verified_context);
     f=host("artifact-growth");({r}=await execute(f));yes(r.state==="NA"&&r.reason==="NA_FINAL_PAGINATION_CHANGED"&&!r.verified_context&&f.calls.length+f.extra().calls<=60);
     f=host(null,"interrupt");({r}=await execute(f));yes(r.state==="DIAGNOSTICO_PARCIAL"&&r.finance.reason==="ORACLE_INTERRUPTED"&&f.extra().calls===4&&!r.report_draft.oracle_envelope_sha256);
     f=host();({r}=await execute(f));yes(r.state==="DIAGNOSTICO_PARCIAL"&&r.finance.oracle_transport==="PASS_SYNTHETIC_PINNED"&&f.extra().calls===6&&!r.cursor_write_performed);
     f=host();({r}=await execute(f,{fixture:false}));yes(r.reason==="NA_DIREITOS_E_EVIDENCIA_FINANCEIRA"&&f.extra().calls===0&&f.calls.length===0);
     results.push({oracleIntegratedNegatives:["budget_before_read","corpus_blob_mismatch","main_race","view_race","cursor_race","final_pagination_growth","interrupted_bootstrap_fresh_session","real_scope"],realFinancialReads:0,externalEffects:0})
   });
 }
 return exportFixtures?{results,fixtures}:results;
}

// External Python-generated corpus runner. Data is JSON, not executable JS.
// No source evaluation, network or writes; the caller supplies the verifier.
async function runDEC277Oracle(createVerifier,bundle){
 const v=createVerifier(),sort=x=>Array.isArray(x)?x.map(sort):x&&typeof x==="object"?Object.fromEntries(Object.keys(x).sort().map(k=>[k,sort(x[k])])):x;
 const same=(a,b)=>JSON.stringify(sort(a))===JSON.stringify(sort(b)),need=(p,msg)=>{if(!p)throw Error(msg)};
 need(bundle&&bundle.version===1&&bundle.producer==="edaafbe46c4d305d3b426df728a20cf3e1e457f8"&&Array.isArray(bundle.cases)&&bundle.cases.length>0,"ORACLE_BUNDLE");
 const results=[];
 for(let c of bundle.cases){
   let output=await v.verify({anchor:c.anchor,meta:c.meta,now:c.now,labels:c.labels,fixture:true,seenRuns:[],readBlob:(commit,path)=>{need(Object.hasOwn(c.files,path),"ORACLE_MISSING_BLOB");let raw=c.files[path];return {commit,path,raw,oid:v.oid(raw)}}});
   need(output.authorization_operational===false&&output.v3==="NA_VERIFICACAO_INDEPENDENTE"&&same(output.sections,c.expected),"ORACLE_SECTIONS:"+c.name);
   need(same(output.section_limits||{},c.limited),"ORACLE_LIMITED:"+c.name);
   need(same([...new Set(output.reads.filter(p=>p!=="overview.json"))].sort(),[...new Set(c.pythonReads)].sort()),"ORACLE_READS:"+c.name);
   results.push({name:c.name,sections:c.labels.length,available:Object.values(output.sections).filter(r=>r.state==="DISPONIVEL").length,viewBytes:output.bytes,reads:output.reads.length,pass:true});
 }
 return results
}

 // Independent Python corpus only. A JSON bundle is data, never evaluated as code.
 async function runDEC277DerivedOracle(createVerifier,bundle){
   const v=createVerifier(),sort=x=>Array.isArray(x)?x.map(sort):x&&typeof x==="object"?Object.fromEntries(Object.keys(x).sort().map(k=>[k,sort(x[k])])):x;
   const same=(a,b)=>JSON.stringify(sort(a))===JSON.stringify(sort(b)),need=(p,msg)=>{if(!p)throw Error(msg)};
   need(bundle?.version===1&&bundle.producer==="4372a93ba27d45e91fea53622fb92bfaa5d75eb2"&&Array.isArray(bundle.cases)&&Array.isArray(bundle.vectors),"ORACLE_V3_BUNDLE");
   let out=[],counts={};
   for(let c of bundle.vectors){
     let ok=false;try{ok=v.validateAnalytic(c.path,c.raw,c.cut)}catch(e){}
     need(ok===c.accepted,"ORACLE_V3_RULE:"+c.name+":"+c.path.join("/"));
     let k=c.path.at(-1),r=counts[k]??{positive:0,negative:0};r[c.accepted?"positive":"negative"]++;counts[k]=r;
   }
   for(let c of bundle.cases){
     let r=await v.verify({anchor:c.anchor,meta:c.meta,now:c.now,labels:c.labels,f5Labels:c.f5Labels||[],fixture:true,seenRuns:[],
       readBlob:(commit,path)=>{need(Object.hasOwn(c.files,path),"ORACLE_MISSING_BLOB");return {commit,path,raw:c.files[path],oid:v.oid(c.files[path])}}});
     need(r.authorization_operational===false&&r.v3==="NA_VERIFICACAO_INDEPENDENTE"&&same(r.sections,c.expected),"ORACLE_V3_SECTIONS:"+c.name);
     need(same(r.section_limits||{},c.limited),"ORACLE_V3_LIMITED:"+c.name);
     need(same([...new Set(r.reads.filter(p=>p!=="overview.json"))].sort(),[...new Set(c.pythonReads)].sort()),"ORACLE_V3_READS:"+c.name);
     if(c.expectedF5)need(same(r.fase5,c.expectedF5),"ORACLE_V3_F5:"+c.name);
     out.push({name:c.name,sections:c.labels.length,available:Object.values(r.sections).filter(x=>x.state==="DISPONIVEL").length,reads:r.reads.length,bytes:r.bytes,pass:true});
   }
   return {vectors:bundle.vectors.length,families:counts,cases:out}
 }
