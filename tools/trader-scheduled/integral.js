// Read-only diagnostic orchestration, not a strategy engine or writer.
function createIntegralTrader(createVerifier,createConnectorConsumer){
  "use strict";
  const v=createVerifier(),M=1024*1024,KN="Tawfik-Metwally/crypto-radar-knowledge",
    AUTH="research/DEC277_SINAIS_DERIVADOS_AUTORIDADE_RELEASE_DIAGNOSTICA_V2.json",CURSOR="research/DEC276_CURSOR_DIAGNOSTICO.json";
  const primary=["BITSTAMP:BTCUSD","BINANCE:ETHUSDT","BINANCE:PENDLEUSDT","BINANCE:FETUSDT"],cross="BINANCE:BTCUSDT",
    own=(o,k)=>Object.prototype.hasOwnProperty.call(o,k),obj=o=>o&&typeof o==="object"&&!Array.isArray(o),
    exact=(o,k)=>obj(o)&&Object.keys(o).length===k.length&&k.every(x=>own(o,x)),int=Number.isSafeInteger,
    epoch=n=>int(n)&&n>=0&&n<=253402300799,hex=(s,n)=>typeof s==="string"&&s.length===n&&/^[0-9a-f]+$/.test(s),
    need=(ok,c)=>{if(!ok)throw Error(c)},na=(reason,extra={})=>({state:"NA",reason,...extra,authorization_operational:false});
  const corePeriods=["4h","1d","1h"],macro=["1w","1M"],cat=v.catalog("FULL",3),
    baseline=v.baselinePaths(),approved=[...baseline,...v.priorAnalyticPaths(),...v.derivedPaths()];
  const venue=m=>({market:m,venue:m.split(":")[0],quote:m.startsWith("BITSTAMP:")?"USD":"USDT",product:"spot"});
  const pathsFor=(label,list=approved)=>list.filter(p=>cat[label]&&cat[label].every((s,i)=>p[i]===s)&&
    (label.startsWith("derived/")||!p.includes("sinais_derivados"))).map(p=>p.slice(cat[label].length));
  const missing=Symbol("missing");
  function get(x,p){for(let k of p){if(!obj(x)||!own(x,k))return missing;x=x[k]}return x}
  function plan({fixture=false,exposure=null}={}){
    need(typeof fixture==="boolean","INTEGRAL_SCOPE");
    if(exposure!==null)need(fixture&&exact(exposure,["positions","orders"])&&[exposure.positions,exposure.orders].every(xs=>Array.isArray(xs)&&xs.every(m=>primary.includes(m))&&new Set(xs).size===xs.length),"INTEGRAL_EXPOSURE_FIXTURE");
    const priority=m=>exposure?.orders.includes(m)?0:exposure?.positions.includes(m)?1:2;
    const order=[...primary].sort((a,b)=>priority(a)-priority(b)||primary.indexOf(a)-primary.indexOf(b));
    let labels=[],requirements=[],f5Labels=[],seen=new Set();
    function section(label,tier,description,paths=pathsFor(label)){
      need(own(cat,label)&&!seen.has(label)&&paths.length>0,"INTEGRAL_LABEL");seen.add(label);labels.push(label);
      requirements.push({id:label,label,tier,description,source:cat[label][0],source_path:cat[label].slice(1),paths,
        authorization:"EXACT_GRANT_IN_AUTHENTICATED_POLICY",validity:"CUT_GRANT_RECEIPT_ARTIFACT",selection:"VIEW_IMMUTABLE",fallback:"NA_SEM_INFERENCIA"});
    }
    section("report/cobertura","CORE","Cobertura declarada; não é suficiência financeira");
    const essential=new Set(["situacao","qualidade_dados","fechados_consecutivos","inicio_fechado_esperado_utc","rsi14","atr14","estrutura/estrutura_pivos/tendencia"]);
    for(let m of order)for(let p of corePeriods){
      let l="market/"+m+"/"+p,paths=pathsFor(l,baseline).filter(x=>essential.has(x.join("/")));
      section(l,"CORE","Qualidade, tendência, momentum e volatilidade mínimos para relatório descritivo",paths);
      requirements.push({id:l+"/complementos",label:l,tier:"COMPLEMENTARY",description:"Outros indicadores do mesmo período, incluindo MACD/RVOL/AVWAP/triângulo quando previstos",
        source:cat[l][0],source_path:cat[l].slice(1),paths:pathsFor(l).filter(x=>!paths.some(y=>v.canon(x)===v.canon(y))),
        authorization:"EXACT_GRANT_IN_AUTHENTICATED_POLICY",validity:"CUT_GRANT_RECEIPT_ARTIFACT",selection:"VIEW_IMMUTABLE",fallback:"NA_SEM_INFERENCIA"})
    }
    const coreCount=labels.length;
    for(let m of order)for(let p of ["15m","30m"])section("market/"+m+"/"+p,"CONTEXT","Timing autorizado no mesmo corte");
    for(let m of order)for(let p of [...corePeriods,"15m","30m"])section("derived/"+m+"/"+p,"CONTEXT","Divergências, rompimentos, hipóteses e pivôs causais sem preço");
    for(let p of [...corePeriods,...macro])section("market/"+cross+"/"+p,"CONTEXT","BTC referência Binance; quote distinto");
    for(let m of order)for(let p of macro){section("market/"+m+"/"+p,"CONTEXT","Contexto macro de fechamento");section("derived/"+m+"/"+p,"COMPLEMENTARY","Sinais causais macro")}
    for(let p of [...corePeriods,...macro])section("derived/"+cross+"/"+p,"COMPLEMENTARY","Confirmação cruzada BTC sem converter quote");
    for(let l of ["report/cobertura_modulos","report/analitica_p04_entrega","report/ranking_altcoins"])section(l,"CONTEXT","Cobertura, escopo, ranking");
    for(let m of [cross,...order.filter(m=>m!==primary[0])]){
      section("market/"+m+"/fluxo_cvd","CONTEXT","Fluxo spot por janela");
      if(m!==cross)section("market/"+m+"/forca_relativa","CONTEXT","Força relativa")
    }
    for(let asset of ["BTC","ETH","PENDLE","FET"]){section("coinalyze/"+asset,"COMPLEMENTARY","Amostra de perpétuos");section("kraken/"+asset,"COMPLEMENTARY","Fluxo/OI/liquidação")}
    for(let m of [...order,cross]){
      if(m===cross)for(let p of ["15m","30m"]){section("market/"+m+"/"+p,"COMPLEMENTARY","Timing da referência Binance");section("derived/"+m+"/"+p,"COMPLEMENTARY","Sinais adicionais da referência");}
      let periods=Object.keys(cat).filter(l=>l.startsWith("derived/"+m+"/")).map(l=>l.split("/").at(-1));
      for(let p of periods.filter(p=>![...corePeriods,...macro,"15m","30m"].includes(p))){
        section("market/"+m+"/"+p,"COMPLEMENTARY","Horizonte técnico adicional");section("derived/"+m+"/"+p,"COMPLEMENTARY","Sinais adicionais")
      }
    }
    for(let l of [...order.map(m=>m+"/4h"),"quality"]){
      need(l==="quality"||v.fLabels.includes(l),"INTEGRAL_F5_LABEL");f5Labels.push(l);
      requirements.push({id:"f5/"+l,tier:"COMPLEMENTARY",description:l==="quality"?"Q1":"L1 ADX/DI/ATR e L6 por estado",source:"fase5-privado",source_path:[l],
        paths:l==="quality"?[["tecnico"]]:[["l1"],["l6"]],authorization:"A1_AND_A3",validity:"F5_INDEPENDENT_TTL",selection:"F5_IMMUTABLE",fallback:"NA_F5_SEPARADO"})
    }
    function gap(id,tier,description,source,source_path,reason,validity){
      requirements.push({id,tier,description,source,source_path,paths:[],authorization:"NOT_GRANTED_OR_EXTERNAL_WITNESS_REQUIRED",validity,selection:"NO_PAYLOAD_READ",fallback:"BLOCK_AFFECTED_ACTION_OR_PARTIAL_ANALYSIS",reason})
    }
    for(let m of order){
      for(let p of corePeriods){
        let root=["mercados",m,"periodos",p];
        gap("price/"+m+"/"+p,"ACTION","Fechamento exato nativo","radar.json",[...root,"ultimo_fechado","fechamento"],"NA_PROJECAO_GEOMETRIA","FRESH_CLOSED_CANDLE");
        gap("geometry/"+m+"/"+p,"ACTION","Pivôs e níveis de preço","radar.json",[...root,"estrutura","estrutura_pivos"],"NA_PROJECAO_GEOMETRIA","SAME_CUT_NATIVE_QUOTE");
      }
      gap("tick/"+m,"ACTION","Tick e limites nativos","radar.json",["mercados",m,"tick_preco"],"NA_FORA_SCHEMA_V3","SAME_SOURCE_CUT");
      gap("native/"+m,"ACTION","Mapa operacional e níveis de referência","radar.json",["mercados",m,"operacional"],"NA_FORA_SCHEMA_V3","SAME_SOURCE_CUT");
      gap("f5/"+m+"/1d","COMPLEMENTARY","F5 diário não selecionado nesta prioridade","fase5-privado",[m+"/1d"],"NA_NAO_SELECIONADO_PRIORIDADE","F5_INDEPENDENT_TTL")
    }
    gap("btc-levels","ACTION","Níveis BTC exatos","radar.json",["radar_btc","niveis"],"NA_GEOMETRIA_BTC","NATIVE_PRICE_CUT");
    gap("prior-plan","CONTEXT","Plano anterior com versão, corte e identidade","Knowledge",["Trader","plano_anterior"],"NA_PLANO_ANTERIOR","PROSPECTIVE_PLAN_VALIDITY");
    for(let kind of ["technical","swing"])gap("history/"+kind,"CONTEXT","Histórico e comparação causal "+kind,"historico.sqlite3",[kind],"NA_DIREITO_PENDENTE","MANIFEST_HISTORY_RETENTION");
    gap("comparison","CONTEXT","Comparação oficial de coletas","radar.json",["comparacao"],"NA_FORA_SCHEMA_V3","CURRENT_PRIOR_IDENTITY");
    gap("macro-context","CONTEXT","Contexto estratégico/macro institucional","contexto_estrategico.json",[],"NA_DIREITO_PENDENTE","CONTEXT_ORIGIN_TTL");
    for(let field of ["contexto_institucional","cenarios_btc","rotacao_mercado","swing_trade","derivativos_agregados","series_historicas"])gap("report/"+field,"CONTEXT","Contexto complementar não concedido","radar.json",[field],"NA_FORA_SCHEMA_V3","CURRENT_SOURCE_WITNESS");
    gap("news","CONTEXT","Notícias causais externas, não GitHub","WEB_FUTURE_HOST",[],"NA_NOTICIAS_FONTE","PUBLISHED_KNOWN_BEFORE_CUT");
    for(let asset of ["BTC","ETH","PENDLE","FET"])for(let field of ["liquidacoes_15m","oi_historico_15m"])gap("coinalyze-history/"+asset+"/"+field,"COMPLEMENTARY","Histórico potencialmente original de venue","coinalyze.json",["ativos",asset,field],"NA_ORIGEM_MISTA_EXCLUIDA","SOURCE_HISTORY_RIGHTS");
    for(let field of ["qualidade","sincronizacao_fontes","paridade_spot"])gap("report/"+field,"ACTION","Qualidade global/sincronização/paridade","radar.json",[field],"NA_FORA_SCHEMA_V3","CURRENT_SOURCE_WITNESS");
    gap("costs-fx","ACTION","Custos, FX causal, potencial líquido e risco","MOTOR_PROTEGIDO",["paper_limit","paper_execution","portfolio_spot"],"NA_MOTOR_ORACULO","VALIDATED_POLICY_MINUTE");
    for(let field of ["caixa_usd","caixa_disponivel_usd","caixa_reservado_usd","patrimonio_usd","posicoes","ordens_limite","eventos_ordens","decisoes_processadas","risco_operacional","integridade_operacional","estado_dados","referencia_utc"])gap("portfolio/"+field,"ACTION","Estado financeiro protegido","carteira.json",[field],"NA_DIREITOS_FINANCEIROS","PORTFOLIO_HEAD_CURRENT_PROOF");
    gap("finance-proof","ACTION","CP/guard/ledger, CR-PROOF-V1 e membros do ZIP","GIT_AND_LEGACY",["checkpoint","guard","ledger","proofs"],"NA_VERIFICACAO_INDEPENDENTE","RUN_PORTFOLIO_HEAD_SERVER_TIME");
    return {version:1,profile:3,scenario:exposure===null?"EXPOSURE_UNKNOWN_ALL_FOUR":"SYNTHETIC_EXPOSURE_PRIORITY",markets:order.map(venue),cross_market:venue(cross),labels,coreCount,f5Labels,requirements,authorization_operational:false}
  }
  function summarize(selection,result,now,external=null){
    let a=result.integral_identity;
    need(a?.mode==="FULL"&&result.analytical_profile===3&&result.authorization_operational===false&&result.run_id===a.run_id&&epoch(now)&&now<result.valid_until,"INTEGRAL_RESULT");
    let coverage=[];
    for(let r of selection.requirements){
      let state="NA",reason=r.reason||"NA_CAMPO_NAO_PUBLICADO",fields=[];
      if(["VIEW_IMMUTABLE","F5_IMMUTABLE"].includes(r.selection)){
        let isF5=r.selection==="F5_IMMUTABLE",label=isF5?r.id.slice(3):r.label,row=isF5?result.fase5.sections?.[label]:result.sections[label];
        if(row?.state==="DISPONIVEL"&&now<row.valid_until&&(isF5||row.origin_cut===a.cut&&row.reused===false)){
          fields=r.paths.map(p=>{let x=get(row.data,p),absent=x===missing||(isF5&&label!=="quality"&&x?.estado==="NA");return {path:p,state:absent?"NA":"DISPONIVEL",...(absent?{reason:x!==missing&&x?.estado==="NA"?x.motivo||"NA_F5":result.section_limits?.[label]||"NA_CAMPO_NAO_PUBLICADO"}:{})}});
          let n=fields.filter(f=>f.state==="NA").length;state=n===0?"DISPONIVEL":n===fields.length?"NA":"PARCIAL";reason=n?result.section_limits?.[label]||"NA_CAMPO_NAO_PUBLICADO":null;
          if(r.tier==="CORE"&&r.id.startsWith("market/")&&(row.data.situacao!=="atualizado"||row.data.qualidade_dados!=="CONFIRMADO"||!int(row.data.fechados_consecutivos)||row.data.fechados_consecutivos<=0)){state="PARCIAL";reason="NA_QUALIDADE_CORE"}
          if(result.section_limits?.[label]){if(state==="DISPONIVEL"&&r.tier!=="CORE")state="PARCIAL";reason="NA_LIMITE"}
        }else reason=row?.reason||(row?.state==="DISPONIVEL"?"NA_EXPIRADO":isF5?result.fase5.reason:"NA_SECAO_AUSENTE")||"NA_SECAO_AUSENTE";
      }else if(result.finance?.projection_version===3&&result.finance.state==="PASS_OFFICIAL_TRANSPORT"&&
               now<result.finance.valid_until&&result.finance.source?.cut===a.cut){
        const geo=result.finance.geometry,d=result.finance.data,[type,market,period]=r.id.split("/");
        const temporal=v.financeTemporal(d,a.cut);
        const row=geo.markets[market];
        if(type==="price"||type==="geometry"||type==="tick"||type==="native"||r.id==="btc-levels"||r.id==="costs-fx"||type==="portfolio"){
          let value=type==="price"?row?.periods[period]?.close:type==="geometry"?(row?.periods[period]?.support??row?.periods[period]?.resistance):
            type==="tick"?row?.tick:type==="native"?(row?.setup??row?.mark):r.id==="btc-levels"?geo.markets[primary[0]]?.btc_levels:
            r.id==="costs-fx"?geo.costs&&geo.policy:type==="portfolio"?(d.state[market]??({posicoes:d.positions,ordens_limite:d.orders,
              risco_operacional:d.risk,integridade_operacional:d.receipt})[market]):null;
          state=value==null?"NA":r.id==="costs-fx"||type==="portfolio"&&temporal.reason?"PARCIAL":"DISPONIVEL";
          reason=state==="DISPONIVEL"?null:type==="portfolio"||r.id==="costs-fx"?
            temporal.reason??(r.id==="costs-fx"?"NA_FX_SEM_MINUTO_DA_NOVA_ENTRADA":"NA_ORIGEM_ESPECIFICA"):"NA_ORIGEM_ESPECIFICA";
        }
      }
      if(external&&["news","prior-plan"].includes(r.id)){let e=r.id==="news"?external.news:external.prior_plan;state=e.state;reason=e.reason??null}
      coverage.push({id:r.id,tier:r.tier,state,reason,fields})
    }
    let core=coverage.filter(x=>x.tier==="CORE"),context=coverage.filter(x=>x.tier==="CONTEXT"),action=coverage.filter(x=>x.tier==="ACTION"),
      c=result.sections["report/cobertura"];
    return {state:core.every(x=>x.state==="DISPONIVEL")?"CONTEXTO_TECNICO_CORE_DISPONIVEL":"CONTEXTO_TECNICO_PARCIAL",
      core:{available:core.filter(x=>x.state==="DISPONIVEL").length,total:core.length},
      context:{available:context.filter(x=>["DISPONIVEL","DISPONIVEL_FIXTURE"].includes(x.state)).length,total:context.length},
      declared_coverage:c?.state==="DISPONIVEL"?{atualizados:c.data.atualizados??null,esperados:c.data.esperados??null}:null,
      coverage,action_blockers:action.filter(x=>x.state!=="DISPONIVEL").map(x=>({id:x.id,reason:x.reason})),
      sufficient_for_strategy:false,sufficient_for_action:false,authorization_operational:false}
  }
  function externalFixture(a,input,pin){
    if(input===null||input===undefined)return {news:na("NA_NOTICIAS_FONTE"),prior_plan:na("NA_PLANO_ANTERIOR")};
    try{
      need(a.scope==="SINTETICO_TESTE"&&hex(pin,64)&&v.digest(v.canon(input))===pin&&exact(input,["scope","news","prior_plan"])&&input.scope==="SINTETICO_TESTE","INTEGRAL_EXTERNAL_FIXTURE");
      const causal=x=>epoch(x.published_at)&&epoch(x.known_at)&&x.published_at<=x.known_at&&x.known_at<=a.cut;
      const news=Array.isArray(input.news)&&input.news.length>0&&input.news.length<=32&&input.news.every(x=>exact(x,["source","published_at","known_at","id"])&&typeof x.source==="string"&&x.source.startsWith("fixture:")&&typeof x.id==="string"&&causal(x));
      const p=input.prior_plan,prior=exact(p,["version","source","published_at","known_at","valid_until"])&&p.version===1&&p.source==="fixture:plan"&&causal(p)&&epoch(p.valid_until)&&a.cut<p.valid_until;
      return {news:news?{state:"DISPONIVEL_FIXTURE",count:input.news.length}:na("NA_NOTICIAS_CAUSALIDADE"),prior_plan:prior?{state:"DISPONIVEL_FIXTURE"}:na("NA_PLANO_ANTERIOR_CAUSALIDADE")}
    }catch(e){return {news:na("NA_EXTERNAL_FIXTURE_INVALID"),prior_plan:na("NA_EXTERNAL_FIXTURE_INVALID")}}
  }
  async function run({message,host,pin,fixture=false,exposure=null,financialFixture=null,financialPin=null,external=null,externalPin=null,oraclePin=null,oracleBudget=null,financePin=null,diagnosticFinance=false,priorPlan=null,fixtureGeometry=null,bootstrapBundleBytes=null,compact=false}){
    let calls=0,bytes=0,bootstrapCalls=0,bootstrapBytes=0,start=null,last=null,stage="BOOTSTRAP";
    const metrics=()=>({logical_calls:calls,logical_bytes:bytes,bootstrap_calls:bootstrapCalls,bootstrap_bytes:bootstrapBytes,
      elapsed_s:start===null||last===null?null:last-start,physical_requests:"NA_NOT_OBSERVED",external_code_bootstrap:"NA_PRELOADED_CODE_NOT_MEASURED"});
    function fail(e){let s=String(e).replace(/^Error: /,"");return na(/^[A-Z0-9_:]+$/.test(s)?s:"NA_INTEGRAL_UNAVAILABLE",{stage,metrics:metrics(),cursor_write_performed:false})}
    try{
      need(message==="coleta nova"&&typeof fixture==="boolean"&&host&&["fetch","fetchFile","fetchJobLogs","clock"].every(k=>typeof host[k]==="function"),"INTEGRAL_HOST");
      need(exact(pin,["ref","oid","sha256"])&&hex(pin.ref,40)&&hex(pin.oid,40)&&hex(pin.sha256,64),"INTEGRAL_AUTHORITY_PIN");
      need(fixture||exposure===null&&financialFixture===null&&financialPin===null&&external===null&&externalPin===null,"INTEGRAL_REAL_FIXTURE_FORBIDDEN");
      if(!fixture&&(oraclePin!==null||oracleBudget!==null||financePin!==null))return na("NA_DIREITOS_E_EVIDENCIA_FINANCEIRA",{metrics:metrics(),cursor_write_performed:false});
      need((oraclePin===null||financialFixture===null&&financialPin===null)&&(financePin===null||oraclePin===null),"ORACLE_MULTIPLE_FINANCIAL_INPUTS");
      need(oracleBudget===null||oraclePin!==null&&exact(oracleBudget,["calls","bytes"])&&int(oracleBudget.calls)&&oracleBudget.calls>=0&&oracleBudget.calls<=6&&int(oracleBudget.bytes)&&oracleBudget.bytes>=0&&oracleBudget.bytes<=4*M,"ORACLE_BUDGET_SCHEMA");
      need(fixture||fixtureGeometry===null,"SHADOW_FIXTURE_ONLY");
      need(typeof diagnosticFinance==="boolean"&&(!diagnosticFinance||!fixture),"FINANCE_SCOPE");
      need(typeof compact==="boolean"&&(bootstrapBundleBytes===null||int(bootstrapBundleBytes)&&bootstrapBundleBytes>0&&bootstrapBundleBytes<=M)
        &&(!compact||bootstrapBundleBytes!==null),"INTEGRAL_BUNDLE_BUDGET");
      const priorBytes=priorPlan===null?0:v.utf8(v.canon(priorPlan)).length;
      need(priorBytes<=8192,"SHADOW_PLAN_LIMIT");
      calls=bootstrapCalls=bootstrapBundleBytes===null?0:1;
      bytes=bootstrapBytes=(bootstrapBundleBytes??0)+v.utf8(v.canon(pin)).length+priorBytes;
      const pinCopy={...pin},selection=plan({fixture,exposure});start=await host.clock();need(epoch(start),"INTEGRAL_CLOCK");last=start;
      async function clock(){let n=await host.clock();need(epoch(n)&&n>=last&&n<start+600,"NA_HOST_DEADLINE");last=n;return n}
      function wrap(name){return async args=>{await clock();need(calls<60,"HOST_CALL_BUDGET");calls++;if(stage==="BOOTSTRAP")bootstrapCalls=calls;let r=await host[name](args),raw=r?.result?.content;
        need(typeof raw==="string"&&raw.length<=2*M,"INTEGRAL_RESPONSE");let size=v.utf8(raw).length;bytes+=size;if(stage==="BOOTSTRAP")bootstrapBytes=bytes;
        need(size<=2*M&&bytes<=16*M,"HOST_BYTE_BUDGET");await clock();return r}}
      const fetch=wrap("fetch"),fetchFile=wrap("fetchFile"),fetchJobLogs=wrap("fetchJobLogs");
      async function boot(path,ref,expected=null){
        let b=(await fetchFile({repository_full_name:KN,path,ref,encoding:"utf-8"})).result;
        need(b.encoding==="utf-8"&&!b.git_lfs_pointer&&hex(b.sha,40)&&v.oid(b.content)===b.sha&&v.utf8(b.content).length<=128*1024,"INTEGRAL_BOOTSTRAP_BLOB");
        if(expected)need(b.sha===expected.oid&&v.digest(b.content)===expected.sha256,"INTEGRAL_AUTHORITY_HASH");return JSON.parse(b.content)
      }
      const auth=await boot(AUTH,pinCopy.ref,pinCopy);
      need(auth.version===2&&auth.authorization_operational===false&&auth.release?.codeAuthority?.version===2&&auth.candidate?.commit===auth.release.engine&&auth.candidate?.tree===auth.release.engineTree&&auth.provenance?.analyticalProfile===3&&epoch(auth.provenance.derivedGrantFromS)&&auth.provenance.cursor===CURSOR,"INTEGRAL_AUTHORITY_SCHEMA");
      if(diagnosticFinance)need(auth.provenance.finance?.authorization_operational===false&&
        auth.provenance.finance?.diagnostic==="A_PRIME"&&hex(auth.provenance.finance?.policy_sha256,64),"FINANCE_RELEASE");
      const cursor=await boot(CURSOR,"main");need(cursor.version===1&&cursor.namespace==="DEC276-CONSUMO-REAL-DIAG"&&cursor.authorization_operational===false&&Array.isArray(cursor.seenRuns)&&cursor.seenRuns.every(n=>int(n)&&n>0),"INTEGRAL_CURSOR");
      let oracle=null,oracleLoaded=null,oracleFailure=null,oracleAuthority=null;
      if(oraclePin!==null){
        // Only a trusted fixture setup supplies this external immutable pin.
        // Read before the consumer so every callback and byte enters its budget.
        oracle=createFinancialOracleEvidence(v);
        try{
          oracleAuthority=JSON.parse(JSON.stringify(oraclePin));oracle.validatePin(oracleAuthority);
          const requiredCalls=6,requiredBytes=oracleAuthority.envelope.measurement.bytes+Object.values(oracleAuthority.files).reduce((n,m)=>n+m.bytes,0);
          const budget=oracleBudget||{calls:6,bytes:4*M};
          if(requiredCalls>budget.calls||requiredBytes>budget.bytes||bootstrapCalls+requiredCalls>14||bootstrapBytes+requiredBytes>8*M)oracleFailure="NA_HOST_BUDGET";
          else oracleLoaded=await oracle.load(oracleAuthority,fetchFile);
        }catch(e){let code=String(e).replace(/^Error: /,"");oracleFailure=/^[A-Z0-9_:]+$/.test(code)?code:"NA_ORACLE_SOURCE"}
      }
      need(bootstrapCalls<=14&&bootstrapBytes<=8*M,"INTEGRAL_BOOTSTRAP");stage="AUTHENTICATED_CONSUMER";
      const result=await createConnectorConsumer(createVerifier).runAutonomous({fetch,fetchFile,fetchJobLogs,release:auth.release,seenRuns:cursor.seenRuns,now:start,clock,labels:selection.labels,f5Labels:selection.f5Labels,fixture,
        integral:{bootstrapCalls,bootstrapBytes,coreCount:selection.coreCount,minCut:auth.provenance.derivedGrantFromS,...(oracleLoaded?{oracleReserve:true}:financePin!==null?{financePin}:diagnosticFinance?{financePolicy:auth.provenance.finance.policy_sha256}:{})}});
      let a=result.integral_identity;need(a&&a.cut>=auth.provenance.derivedGrantFromS&&result.transport.callCount===calls&&result.transport.byteCount===bytes,"INTEGRAL_BINDING_OR_METRICS");stage="DIAGNOSTIC";
      let now=await clock();need(now<result.valid_until&&Object.values(result.sections).every(r=>r.state!=="DISPONIVEL"||now<r.valid_until),"NA_EXPIRED_DURING_READ");
      const ext=externalFixture(a,external,externalPin);
      let finance=oraclePin!==null?(oracleFailure?na(oracleFailure,{financial_equivalence:false,execution_proof:false,zip_production_equivalence:false}):oracle.diagnose({fixture,target:result.oracle_context,now,validUntil:result.valid_until,seenRuns:cursor.seenRuns,pin:oracleAuthority,loaded:oracleLoaded})):createIntegralFinancialDiagnostic(createVerifier).diagnose({a,view:result.commit,head:result.financial_head,now,fixture,record:financialFixture,pin:financialPin});
      now=await clock();
      if(oraclePin!==null&&finance.valid_until!==undefined&&now>=finance.valid_until)finance=na("ORACLE_TTL",{financial_equivalence:false,execution_proof:false,zip_production_equivalence:false});
      const
        analysis=summarize(selection,result,now,ext),identity={run_id:a.run_id,attempt:a.attempt,commit:result.commit,cut:a.cut,portfolio_head:a.portfolio_head};
      const draft={version:1,namespace:"TRADER-INTEGRAL-NOZIP-DRAFT",identity,mode:a.mode,scope:a.scope,authorization_operational:false,analysis_state:analysis.state,
        core:analysis.core,context:analysis.context,action_blockers:analysis.action_blockers,finance_state:finance.state,finance_reason:finance.reason,...(oraclePin!==null?{oracle_reference:finance.semantic_reference||null,oracle_envelope_sha256:finance.oracle_transport==="PASS_SYNTHETIC_PINNED"?oracleAuthority.envelope.measurement.sha256:null}:{}),
        context_sha256:v.digest(JSON.stringify({sections:result.sections,fase5:result.fase5})),decision:"NA_NENHUMA_INSTRUCAO_GERADA",memory_state:"DRAFT_NOT_PERSISTED"};
      now=await clock();need(now<result.valid_until&&Object.values(result.sections).every(r=>r.state!=="DISPONIVEL"||now<r.valid_until)&&Object.values(result.fase5.sections||{}).every(r=>r.state!=="DISPONIVEL"||now<r.valid_until)&&(finance.valid_until===undefined||now<finance.valid_until),"NA_EXPIRED_DURING_READ");
      const shadow=buildTraderShadow(v,{identity,selection,result,analysis,now,fixture,fixtureGeometry,priorPlan,
          priorAuthority:auth.provenance?.shadow_prior_plan??null});
      if(compact)return {state:"DIAGNOSTICO_PARCIAL",authorization_operational:false,identity,shadow,analysis,finance,
        ...(diagnosticFinance?{selective_finance:result.finance,financial_reconciled_at:result.reconciled_at}:{}),
        fase5:result.fase5,transport:result.transport,metrics:metrics(),cursor_write_performed:false};
      return {state:"DIAGNOSTICO_PARCIAL",authorization_operational:false,identity,selection,analysis,finance,shadow,...(financePin===null&&!diagnosticFinance?{}:{selective_finance:result.finance??na("NA_FINANCE_ANCHOR"),financial_reconciled_at:result.reconciled_at}),external:ext,verified_context:{sections:result.sections,section_limits:result.section_limits,fase5:result.fase5,valid_until:result.valid_until},
        report_draft:draft,memory_draft:{...draft,report_sha256:v.digest(JSON.stringify(draft))},transport:result.transport,metrics:metrics(),cursor_write_performed:false,zip:"NA_BYTES_ZIP_NAO_LIDOS",routine_cursor:"NA_DURABLE_CAS_HOST_NOT_PROVEN"}
    }catch(e){return fail(e)}
  }
  return {plan,summarize,externalFixture,run}
}

/* Deterministic report from the already reconciled view. No fetching or decisions. */
function buildTraderShadow(v,{identity,selection,result,analysis,now,fixture=false,fixtureGeometry=null,priorPlan=null,priorAuthority=null}){
  const obj=x=>x!==null&&typeof x==="object"&&!Array.isArray(x);
  const exact=(x,fields)=>obj(x)&&Object.keys(x).length===fields.length&&fields.every(k=>Object.hasOwn(x,k));
  const hex=(x,n)=>typeof x==="string"&&x.length===n&&/^[a-f0-9]+$/.test(x);
  const epoch=n=>Number.isSafeInteger(n)&&n>=0&&n<=253402300799;
  const na=reason=>({state:"NA",reason});
  const need=(ok,s)=>{if(!ok)throw Error(s)};
  const authority=result.integral_identity;
  const cut=identity.cut,expires=result.valid_until;
  need(result.authorization_operational===false&&authority&&authority.mode==="FULL"&&
       authority.scope===(fixture?"SINTETICO_TESTE":"PRIVADO")&&
       identity.run_id===result.run_id&&identity.run_id===authority.run_id&&identity.attempt===1&&
       identity.attempt===authority.attempt&&identity.cut===authority.cut&&
       identity.portfolio_head===authority.portfolio_head&&
       hex(identity.commit,40)&&identity.commit===result.commit&&epoch(cut)&&epoch(now)&&epoch(expires)&&
       cut<=now&&now<expires,"SHADOW_IDENTITY_OR_TTL");
  function section(label){
    const row=result.sections[label];
    if(row?.state!=="DISPONIVEL")return na(row?.reason||"NA_SECAO_AUSENTE");
    if(row.origin_cut!==cut||row.reused!==false||!epoch(row.valid_until)||now>=row.valid_until)return na("NA_IDENTIDADE_OU_EXPIRACAO");
    return {state:result.section_limits?.[label]?"PARCIAL":"DISPONIVEL",data:row.data,
            valid_until:Math.min(row.valid_until,expires),source:"TRADER_VIEW",label};
  }
  const geometry=(market,quote)=>{
    if(!fixture||!obj(fixtureGeometry)||!Object.hasOwn(fixtureGeometry,market))return {
      quotation:na("NA_PROJECAO_GEOMETRIA"),
      structure:na("NA_PROJECAO_GEOMETRIA"),
      setup_levels:na("NA_GEOMETRIA_DE_MERCADO"),
      worst_admissible_price:na("NA_MOTOR_ORACULO")};
    const g=fixtureGeometry[market],fields=["market","quote","cut","reference","reference_s","support","resistance","stop","target"];
    const ok=exact(g,fields)&&g.market===market&&g.quote===quote&&g.cut===cut&&epoch(g.reference_s)&&
      g.reference_s<=cut&&cut-g.reference_s<=1800&&["reference","support","resistance","stop","target"].every(k=>Number.isFinite(g[k])&&g[k]>0)&&
      g.stop<=g.support&&g.support<=g.reference&&g.reference<=g.resistance&&g.resistance<=g.target;
    if(!ok)return {quotation:na("NA_FIXTURE_PROVENIENCIA"),structure:na("NA_FIXTURE_PROVENIENCIA"),
      setup_levels:na("NA_FIXTURE_PROVENIENCIA"),worst_admissible_price:na("NA_MOTOR_ORACULO")};
    return {quotation:{state:"DISPONIVEL_FIXTURE",value:g.reference,at:g.reference_s,quote},
      structure:{state:"DISPONIVEL_FIXTURE",support:g.support,resistance:g.resistance,quote},
      setup_levels:{state:"DISPONIVEL_FIXTURE",stop:g.stop,target:g.target,quote},
      worst_admissible_price:na("NA_MOTOR_ORACULO")};
  };
  const f=result.finance;
  const financeOk=(f?.state==="PASS_OFFICIAL_TRANSPORT"||fixture&&f?.state==="PASS_FIXTURE_TRANSPORT")&&
    f.authorization_operational===false&&obj(f.data)&&epoch(f.valid_until)&&now<f.valid_until&&
    (fixture||f.subject?.view===identity.commit&&f.subject?.post===identity.portfolio_head&&
      f.source?.run_id===identity.run_id&&f.source?.cut===cut);
  const temporal=financeOk&&f.projection_version===3?v.financeTemporal(f.data,cut):null;
  const historical=temporal?.reason!=null;
  const finance=financeOk?{state:historical?"HISTORICO":"DISPONIVEL",source:"FINANCIAL_PROJECTION",transport:f.state,
    ...(temporal?{as_of:temporal.as_of,reason:temporal.reason}:{}),
    validity:Math.min(f.valid_until,expires),measurement:f.measurement,
    data:f.data,proof:"RECIBO_DECLARADO_SEM_EQUIVALENCIA_CAUSAL"}:na(f?.reason||"NA_PROJECAO_FINANCEIRA");
  const real=financeOk&&f.projection_version===3?f.geometry:null;
  let previous=na("NA_PLANO_ANTERIOR_PINADO");
  if(priorPlan!==null&&priorAuthority!==null){
    const p=priorPlan,a=priorAuthority;
    if(exact(a,["sha256","origin"])&&a.origin==="OWN_TRADER_PLAN"&&hex(a.sha256,64)&&
      exact(p,["version","origin","published_at","known_at","valid_until","market_states",...(p?.version===2?["levels"]:[])])&&
      [1,2].includes(p.version)&&p.origin===a.origin&&
      [p.published_at,p.known_at,p.valid_until].every(epoch)&&p.published_at<=p.known_at&&p.known_at<cut&&now<p.valid_until&&
      obj(p.market_states)&&Object.keys(p.market_states).length<=4&&Object.entries(p.market_states).every(([m,s])=>
        selection.markets.some(x=>x.market===m)&&["ESPERA","OBSERVAR","GERENCIAR"].includes(s))&&
      (p.version===1||obj(p.levels)&&Object.entries(p.levels).every(([market,row])=>
        Object.hasOwn(p.market_states,market)&&exact(row,["quote","reference","stop","target"])&&
        selection.markets.some(x=>x.market===market&&x.quote===row.quote)&&
        [row.reference,row.stop,row.target].every(x=>typeof x==="string"&&x.length<=32&&/^[0-9]+(?:\.[0-9]+)?$/.test(x)&&Number(x)>0)&&
        Number(row.stop)<Number(row.reference)&&Number(row.reference)<Number(row.target)))&&
      v.digest(v.canon(p))===a.sha256)previous={state:"DISPONIVEL",as_of:p.known_at,market_states:p.market_states,
        ...(p.version===2?{levels:p.levels}:{}),
        expires:p.valid_until,source:"OWN_TRADER_PLAN",sha256:a.sha256};
  }
  const assets=selection.markets.map(({market,venue,quote,product})=>{
    const label="market/"+market+"/";
    const periods=Object.fromEntries(["4h","1h","15m","30m"].map(p=>[p,{
      technical:section(label+p),structure_signals:section("derived/"+market+"/"+p)}]));
    const asset=market=== "BITSTAMP:BTCUSD"?"BTC":market.split(":")[1].slice(0,-4);
    const extra={coinalyze:section("coinalyze/"+asset),kraken:section("kraken/"+asset),
      spot_flow:section("market/"+(asset==="BTC"?"BINANCE:BTCUSDT":market)+"/fluxo_cvd"),
      relative_strength:asset==="BTC"?na("NA_ATIVO_REFERENCIA"):section(label+"forca_relativa")};
    const current=real?.markets[market], own=real?.positions[market];
    const exactGeometry=current?{
      quotation:current.mark?{state:"PRELIMINAR",...current.mark,quote}:na("NA_COTACAO_INTRABAR"),
      closed:Object.fromEntries(Object.entries(current.periods).map(([p,x])=>[p,x?
        {state:"CONFIRMADO",value:x.close,at:x.end,quote}:na("NA_FECHAMENTO_ATUAL")])),
      structure:Object.fromEntries(Object.entries(current.periods).map(([p,x])=>[p,x?
        {quote,support:x.support??na("NA_PIVO_CONFIRMADO"),resistance:x.resistance??na("NA_PIVO_CONFIRMADO")}:na("NA_ESTRUTURA_ATUAL")])),
      tick:current.tick??na("NA_TICK_NATIVO"),btc_levels:current.btc_levels,
      setup_levels:current.setup??na("NA_GEOMETRIA_DE_MERCADO"),
      hypothetical:historical?na(temporal.reason):current.economics?{...current.economics,state:current.economics.gate===null&&current.economics.budget_usd>0?
        "CENARIO_HIPOTETICO":"ESPERAR_GATE",authorization_operational:false,
        quantity:quote==="USD"?current.economics.budget_usd/current.economics.reference:na("NA_FX_DA_NOVA_ENTRADA")}:
        na(own||f.data.orders.some(o=>o.market===market&&o.estado==="PENDENTE")?
          "NA_EXPOSICAO_OU_ORDEM_VIGENTE":"NA_ALVO_TECNICO_OU_POLITICA"),
      source:"RADAR_FULL_MANIFESTADO",market,quote,venue:current.venue,
    }:real?na("NA_IDENTIDADE_DA_FONTE"):geometry(market,quote);
    return {market,venue,quote,product,periods,geometry:exactGeometry,extra,
      position:financeOk?(finance.data.positions[market]??null):na("NA_PROJECAO_FINANCEIRA"),
      order_state:financeOk&&f.projection_version>=2?finance.data.orders.flatMap((o,i)=>o.market===market&&o.estado==="PENDENTE"?
        [{...o,...(real?.pending[String(i)]??{}),...(temporal?{as_of:temporal.as_of,historical}: {})}]:[]):
        na(financeOk?"NA_ORDEM_SEM_MERCADO_V1":"NA_PROJECAO_FINANCEIRA"),
      position_management:own?{...own,as_of:temporal.as_of,historical,
        ...(own.mark_usd===null?{mark_reason:temporal.verified?"NA_MINUTO_MARCA_SEM_EVIDENCIA":temporal.reason}:{}),
        ...(quote==="USDT"&&own.fx===null?{fx_reason:temporal.verified?"NA_MINUTO_FX_SEM_EVIDENCIA":temporal.reason}:{})}:
        na(real?"NA_SEM_POSICAO_VIGENTE":"NA_PROJECAO_PARAMETROS_PROPRIOS"),
      current_cost_model:real?.costs??na("NA_CONFIGURACAO_CUSTO_NOVA_ENTRADA"),
      plan:previous.state==="DISPONIVEL"?(previous.market_states[market]??na("NA_PLANO_ATIVO")):previous,
      decision_draft:{state:"PENDENTE_ANALISE_TRADER",authorization_operational:false}};
  });
  return {version:1,identity,valid_until:expires,source:{engine:authority.engine,dispatcher:authority.dispatcher,
      manifest_sha256:authority.manifest_sha256,policy_sha256:authority.policy_sha256},
    coverage:analysis.core,quality:section("report/cobertura"),assets,finance,previous_plan:previous,
    benchmark:real?.benchmark??na(temporal?.reason??"NA_BENCHMARK_OFICIAL_NO_CORTE"),decision_draft:{state:"PENDENTE_ANALISE_TRADER",
      authorization_operational:false},authorization_operational:false};
}
