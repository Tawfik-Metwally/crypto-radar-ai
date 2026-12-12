function createVerifier(){
  "use strict";
  // Portable synchronous core; injected authenticated reads only.
  const REPO="Tawfik-Metwally/crypto-radar-data", WF=".github/workflows/kraken-privado.yml",
    REF="trader-view", DAY=86400, K=1024, M=K*K, MAX=4*M;
  const need=(p,c="INVALID")=>{if(!p)throw Error(c)};
  const obj=x=>x!==null&&typeof x==="object"&&!Array.isArray(x)&&!(x instanceof Float);
  const keys=x=>Object.keys(x), own=(x,k)=>Object.prototype.hasOwnProperty.call(x,k);
  const exact=(x,ks)=>obj(x)&&keys(x).length===ks.length&&ks.every(k=>own(x,k));
  const hex=(x,n=64)=>typeof x==="string"&&x.length===n&&/^[0-9a-f]+$/.test(x);
  const integer=x=>Number.isSafeInteger(x), clock=x=>integer(x)&&x>=0&&x<=253402300799;
  const positive=x=>integer(x)&&x>0;
  const utf8=s=>{need(typeof s==="string","BYTES");const a=[];for(const ch of s){let n=ch.codePointAt(0);need(n<0xd800||n>0xdfff,"UTF8");if(n<128)a.push(n);else if(n<2048)a.push(192|n>>6,128|n&63);else if(n<65536)a.push(224|n>>12,128|n>>6&63,128|n&63);else a.push(240|n>>18,128|n>>12&63,128|n>>6&63,128|n&63)}return a};
  const rot=(x,n)=>(x>>>n)|(x<<(32-n)), left=(x,n)=>(x<<n)|(x>>>(32-n));
  const H256=[0x6a09e667,0xbb67ae85,0x3c6ef372,0xa54ff53a,0x510e527f,0x9b05688c,0x1f83d9ab,0x5be0cd19];
  const C=[0x428a2f98,0x71374491,0xb5c0fbcf,0xe9b5dba5,0x3956c25b,0x59f111f1,0x923f82a4,0xab1c5ed5,0xd807aa98,0x12835b01,0x243185be,0x550c7dc3,0x72be5d74,0x80deb1fe,0x9bdc06a7,0xc19bf174,0xe49b69c1,0xefbe4786,0x0fc19dc6,0x240ca1cc,0x2de92c6f,0x4a7484aa,0x5cb0a9dc,0x76f988da,0x983e5152,0xa831c66d,0xb00327c8,0xbf597fc7,0xc6e00bf3,0xd5a79147,0x06ca6351,0x14292967,0x27b70a85,0x2e1b2138,0x4d2c6dfc,0x53380d13,0x650a7354,0x766a0abb,0x81c2c92e,0x92722c85,0xa2bfe8a1,0xa81a664b,0xc24b8b70,0xc76c51a3,0xd192e819,0xd6990624,0xf40e3585,0x106aa070,0x19a4c116,0x1e376c08,0x2748774c,0x34b0bcb5,0x391c0cb3,0x4ed8aa4a,0x5b9cca4f,0x682e6ff3,0x748f82ee,0x78a5636f,0x84c87814,0x8cc70208,0x90befffa,0xa4506ceb,0xbef9a3f7,0xc67178f2];
  function hash(raw,sha1=false){const a=raw.slice(),len=a.length*8;need(len<2**32,"HASH_CAP");a.push(128);while(a.length%64!==56)a.push(0);a.push(0,0,0,0,len>>>24,len>>>16&255,len>>>8&255,len&255);let h=sha1?[0x67452301,0xefcdab89,0x98badcfe,0x10325476,0xc3d2e1f0]:H256.slice();for(let i=0;i<a.length;i+=64){let w=[];for(let j=0;j<16;j++){let k=i+j*4;w.push((a[k]<<24)|(a[k+1]<<16)|(a[k+2]<<8)|a[k+3])}for(let j=16;j<(sha1?80:64);j++){if(sha1)w[j]=left(w[j-3]^w[j-8]^w[j-14]^w[j-16],1);else{let x=w[j-15],y=w[j-2];w[j]=(w[j-16]+(rot(x,7)^rot(x,18)^(x>>>3))+w[j-7]+(rot(y,17)^rot(y,19)^(y>>>10)))|0}}let v=h.slice();for(let j=0;j<w.length;j++){if(sha1){let [a,b,c,d,e]=v;let f=j<20?(b&c)|(~b&d):j<40?b^c^d:j<60?(b&c)|(b&d)|(c&d):b^c^d;let k=j<20?0x5a827999:j<40?0x6ed9eba1:j<60?0x8f1bbcdc:0xca62c1d6;v=[(left(a,5)+f+e+k+w[j])|0,a,left(b,30),c,d]}else{let [a,b,c,d,e,f,g,h]=v,t1=(h+(rot(e,6)^rot(e,11)^rot(e,25))+((e&f)^(~e&g))+C[j]+w[j])|0,t2=((rot(a,2)^rot(a,13)^rot(a,22))+((a&b)^(a&c)^(b&c)))|0;v=[(t1+t2)|0,a,b,c,(d+t1)|0,e,f,g]}}h=h.map((x,j)=>(x+v[j])|0)}return h.map(x=>(x>>>0).toString(16).padStart(8,"0")).join("")}
  const digest=s=>hash(utf8(s)), measure=s=>({sha256:digest(s),bytes:utf8(s).length});
  const oid=s=>{let a=utf8(s);return hash(utf8("blob "+a.length+"\0").concat(a),true)};
  // Preserve Python's distinction between integral floats and integers.
  class Float{constructor(n,raw){this.n=n;this.raw=raw}}
  const numeric=x=>x instanceof Float?x.n:typeof x==="number"?x:NaN;
  function floatRepr(n){need(Number.isFinite(n),"NUMBER");if(Object.is(n,-0))return "-0.0";let a=Math.abs(n),sign=n<0?"-":"";if(a===0)return "0.0";let s=a.toString();if(a<1e-4||a>=1e16){let [m,e]=a.toExponential().split("e");let en=Number(e);return sign+m+"e"+(en<0?"-":"+")+String(Math.abs(en)).padStart(2,"0")}return sign+s+(s.includes(".")?"":".0")}
  const cmp=(a,b)=>{let x=Array.from(a),y=Array.from(b);for(let i=0;i<Math.min(x.length,y.length);i++){let d=x[i].codePointAt(0)-y[i].codePointAt(0);if(d)return d}return x.length-y.length};
  function canon(x){if(x instanceof Float)return x.raw;if(x===null||typeof x==="boolean"||typeof x==="string")return JSON.stringify(x);if(typeof x==="number"){need(integer(x)&&!Object.is(x,-0),"NUMBER_UNTYPED");return String(x)}if(Array.isArray(x))return "["+x.map(canon).join(",")+"]";need(obj(x),"JSON_TYPE");return "{"+keys(x).sort(cmp).map(k=>JSON.stringify(k)+":"+canon(x[k])).join(",")+"}"}
  function parse(s,cap){need(typeof s==="string"&&s.length>0&&s.length<=cap&&utf8(s).length<=cap,"SIZE");let i=0;function str(){let start=i++;while(i<s.length){let c=s[i++];if(c==="\\"){i++;continue}if(c==='"'){let v=JSON.parse(s.slice(start,i));utf8(v);return v}}throw Error("STRING")}function val(depth){need(depth<=80,"DEPTH");let c=s[i];if(c==='"')return str();if(c==="{"){i++;let o=Object.create(null);if(s[i]==="}") {i++;return o}while(true){need(s[i]==='"',"KEY");let k=str();need(!own(o,k)&&s[i++]===":","DUPLICATE");o[k]=val(depth+1);let sep=s[i++];if(sep==="}")return o;need(sep===",","OBJECT")}}if(c==="["){i++;let a=[];if(s[i]==="]"){i++;return a}while(true){a.push(val(depth+1));let sep=s[i++];if(sep==="]")return a;need(sep===",","ARRAY")}}for(let [word,v] of [["true",true],["false",false],["null",null]])if(s.startsWith(word,i)){i+=word.length;return v}const m=/^-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:e[+-]?[0-9]+)?/.exec(s.slice(i,i+350));need(m,"NUMBER");let t=m[0];i+=t.length;let n=Number(t);if(/[.e]/.test(t)){need(floatRepr(n)===t,"FLOAT_CANONICAL_UNSUPPORTED");return new Float(n,t)}need(integer(n)&&String(n)===t,"INT_RANGE");return n}let v=val(0);need(i===s.length&&canon(v)===s&&obj(v),"CANONICAL");return v}
  const eq=(a,b)=>canon(a)===canon(b);
  const ts=s=>{need(typeof s==="string"&&/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$/.test(s),"TIME");let n=Date.parse(s)/1000;need(clock(n)&&new Date(n*1000).toISOString().replace(".000Z","Z")===s,"TIME");return n};
  const utc=n=>new Date(n*1000).toISOString().replace(".000Z","Z");
  const markets=["BITSTAMP:BTCUSD","BINANCE:BTCUSDT","BINANCE:ETHUSDT","BINANCE:PENDLEUSDT","BINANCE:FETUSDT"];
  const periods=["5m","15m","30m","1h","2h","4h","1d","1w","1M"];
  const steps={"5m":300,"15m":900,"30m":1800,"1h":3600,"2h":7200,"4h":14400,"1d":DAY,"1w":7*DAY};
  function boundary(n,p,k=0){if(p==="1M"){let d=new Date(n*1000);return Date.UTC(d.getUTCFullYear(),d.getUTCMonth()+k,1)/1000}let a=p==="1w"?-3*DAY:0;return Math.floor((n-a)/steps[p])*steps[p]+a+k*steps[p]}
  const full="versao versao_algoritmo versoes_metodologia configuracao radar_btc checklist ranking_altcoins derivativos swing_trade rotacao_mercado cenarios_btc contexto_institucional derivativos_agregados analitica_p04_entrega sincronizacao_fontes cobertura cobertura_modulos qualidade series_historicas paridade_spot comparacao entrega_operacional sintese".split(" ");
  const pulse="versao tipo estado motivo contexto_estrategico_ref derivativos derivativos_agregados dominancia mercado_global_coinmarketcap contexto_institucional sincronizacao_fontes comparacao historico_referencia solicitar_full motivos_full limitacao analitica_p04_entrega analitica_p04_referencia analitica_p04_carteira".split(" ");
  const mf="exchange par produto fonte_ohlcv capacidades tick_preco fonte_tick_preco operacional evidencia_informacional fluxo_cvd forca_relativa niveis_referencia macro_observacao".split(" ");
  const pf="versao referencia_utc estado_dados mercados_com_lacuna candle_faltante_utc caixa_usd caixa_reservado_usd caixa_disponivel_usd capital_inicial_usd patrimonio_usd exposicao_usd resultado_nao_realizado_usd realizado_usd retorno_pct buy_and_hold_usd buy_and_hold_pct excesso_vs_buy_and_hold_usd drawdown_max_pct taxas_usd pico_patrimonio_usd marcacoes_usd ultimo_fechamento_usd candles_verificados risco_operacional posicoes ordens_limite integridade_operacional".split(" ");
  function catalog(mode,version=1){let out={},f=mode==="FULL"?"radar.json":"pulso_privado.json",p=mode==="FULL"?[]:["tecnico"];const add=(l,s,path)=>out[l]=[s,...path];for(let k of mode==="FULL"?full:pulse)add("report/"+k,f,[k]);if(p.length)for(let k of ["cobertura","estado","modulos_nao_avaliados","configuracao_sha256","escopo"])add("technical/"+k,f,[...p,k]);for(let m of markets){let root=[...p,"mercados",m];for(let k of mf)add("market/"+m+"/"+k,f,[...root,k]);for(let k of periods)add("market/"+m+"/"+k,f,[...root,"periodos",k])}if(version===2||version===3){need(mode==="FULL","ANALYTIC_MODE");for(let asset of analytics.assets){add("coinalyze/"+asset,"coinalyze.json",["ativos",asset]);add("kraken/"+asset,"kraken.json",["mercados",analytics.symbols[asset]])}}else for(let s of ["kraken","coinalyze"])add(s,s+".json",[]);for(let k of pf)add("portfolio/"+k,"carteira.json",[k]);add("context","contexto_estrategico.json",[]);for(let k of ["technical","swing"])add("history/"+k,"historico.sqlite3",[k]);if(version===3)for(let m of markets)for(let period of periods)add("derived/"+m+"/"+period,f,["mercados",m,"periodos",period,"sinais_derivados"]);return out}
  const leaves=["situacao","qualidade_dados","fechados_consecutivos","inicio_fechado_esperado_utc","rsi14","rsi14_anterior","volume_relativo","atr14","macd/linha","macd/sinal","macd/histograma","estrutura/estrutura_pivos/tendencia"].map(x=>x.split("/"));
  const rights=["git_storage","ai_analysis","derived_export","reuse"];
  const allowedRights=r=>exact(r,rights)&&rights.every(k=>typeof r[k]==="boolean")&&r.reuse===false;
  const grantKey=p=>JSON.stringify(p);
  function allowedLeaf(p){return p[0]==="radar.json"&&((p.length===3&&p[1]==="cobertura"&&["atualizados","esperados"].includes(p[2]))||(p[1]==="mercados"&&markets.includes(p[2])&&p[3]==="periodos"&&periods.includes(p[4])&&leaves.some(l=>eq(l,p.slice(5)))))}
  function leaf(p,v,cut){need(allowedLeaf(p),"LEAF");let k=p[p.length-1],n=numeric(v);if(p[1]==="cobertura"){need(integer(v)&&(k==="esperados"?v===45:v>=0&&v<=45),"COVERAGE");return}let enums={situacao:["atualizado","atrasado","indisponível"],qualidade_dados:["CONFIRMADO","FONTE INDISPONÍVEL","DADOS INSUFICIENTES","DADOS ATRASADOS"],tendencia:["indeterminada","altista","baixista","lateralizada"]};if(own(enums,k))need(enums[k].includes(v),"ENUM");else if(k==="inicio_fechado_esperado_utc")need(v===utc(boundary(cut,p[4],-1)),"BOUNDARY");else if(k==="fechados_consecutivos")need(integer(v)&&v>=0,"COUNT");else need(Number.isFinite(n)&&(!k.startsWith("rsi14")||n>=0&&n<=100)&&(!["volume_relativo","atr14"].includes(k)||n>=0),"LEAF_VALUE")}
  function createAnalytics(){
    const R=(type,attrs={},check=null)=>({type,...attrs,check});
    const primitive=type=>R(type), E=(...values)=>R("enum",{values}), N=value=>R("nullable",{value}), B=(lo,hi)=>R("bounded_number",{inclusive:[lo,hi]}), A=(items,max_items,check=null)=>R("array",{items,max_items},check), O=(keys,check=null)=>R("record",{keys},check), U=(...variants)=>R("record_union",{variants});
    const num=primitive("number"),pos=primitive("positive"),non=primitive("nonnegative"),count=primitive("count"),date=primitive("utc"),id=primitive("identifier"),nil=primitive("null"),nd=N(date),conf=E("CONFIRMADO");
    const symbols={BTC:"PF_XBTUSD",ETH:"PF_ETHUSD",PENDLE:"PF_PENDLEUSD",FET:"PF_FETUSD"},assets=Object.keys(symbols),bit=markets[0],bench=markets[1],eth="BINANCE:ETHUSDT",spot="https://data-api.binance.vision/api/v3/klines";
    const windows={"15m":["5m",3],"1h":["5m",12],"4h":["5m",48],"12h":["5m",144],"24h":["15m",96],"7d":["1h",168]},horizons={"1h":["1h",1],"4h":["1h",4],"12h":["1h",12],"24h":["1h",24],"48h":["1h",48],"7d":["1h",168],"30d":["1d",30]};
    const scopes=["binance_analytics","kraken_premium","portfolio_diagnostic"],trend=["indeterminada","altista","baixista","lateralizada"],states=["CONFIRMADO","EM FORMAÇÃO","INVALIDADO"],follow={"EM FORMAÇÃO":null,"INVALIDADO":"FALSA RUPTURA","CONFIRMADO":"RETESTE","SEM CONFIRMAÇÃO NA JANELA":null};
    const unique=(rows,key)=>new Set(rows.map(key)).size===rows.length;
    const ordered=(rows,key,reverse=false)=>rows.every((x,i)=>!i||(reverse?key(rows[i-1])>=key(x):key(rows[i-1])<=key(x)));
    const n=numeric, epoch=ts, close=(cut,p)=>boundary(cut,p), lag=(r,c,p,a,b,k=1)=>epoch(r[b])===close(c,p)&&epoch(r[a])===boundary(epoch(r[b]),p,-k);
    const isclose=(a,b,rel,abs=0)=>a===b||Number.isFinite(a)&&Number.isFinite(b)&&Math.abs(a-b)<=Math.max(abs,rel*Math.abs(a),rel*Math.abs(b));
    const differenceEqual=(a,b,c)=>integer(a)&&integer(b)&&Number.isInteger(n(c))?((BigInt(a)-BigInt(b))<0n?BigInt(b)-BigInt(a):BigInt(a)-BigInt(b))===BigInt(n(c)):Math.abs(n(a)-n(b))===n(c);
    function pivot(p,expected=null,confirmed=false,indicator=null,derived=false){
      return O({inicio_utc:date,tipo:E("topo","fundo"),confirmado_em_utc:nd,...(derived?{}:{preco:pos,...(indicator?{indicador:indicator==="rsi14"?B(0,100):num}:{})})},(r,c)=>{
        let start=epoch(r.inicio_utc),last=close(c,p),at=boundary(start,p,3);
        return start===boundary(start,p)&&start<last&&(!expected||r.tipo===expected)&&(r.confirmado_em_utc===null?!confirmed&&at>last:epoch(r.confirmado_em_utc)===at&&at<=last)
      });
    }
    function divergence(m,p,i,derived=false){
      let categories=["altista_classica","altista_oculta","baixista_classica","baixista_oculta"];
      let event=O({id,periodo:E(p),indicador:E(i),tipo:E(...categories),estado:E(...states),pivos:A(pivot(p,null,false,i,derived),2),distancia_barras:count,distancia_segundos:count,...(derived?{}:{nivel_invalidacao:pos}),invalidado_em_utc:nd},r=>{
        if(r.pivos.length!==2)return false;let [a,b]=r.pivos,x=epoch(a.inicio_utc),y=epoch(b.inicio_utc),[direction,category]=r.tipo.split("_"),kind=direction==="altista"?"fundo":"topo",confirmed=b.confirmado_em_utc,invalid=r.invalidado_em_utc;
        let geometry=true;if(!derived){let price=n(b.preco)-n(a.preco),change=n(b.indicador)-n(a.indicador);geometry=price*change<0&&(category==="classica")===(kind==="fundo"?price<0:price>0)&&n(r.nivel_invalidacao)===n(b.preco)}
        return a.tipo===kind&&b.tipo===kind&&a.confirmado_em_utc!==null&&epoch(a.confirmado_em_utc)<=y&&x<y&&r.distancia_segundos===y-x&&r.distancia_barras>2&&boundary(x,p,r.distancia_barras)===y&&r.id===m+"/"+p+"/"+i+"/"+r.tipo+"/"+x+"/"+y&&geometry&&r.estado===(confirmed===null?"EM FORMAÇÃO":invalid?"INVALIDADO":"CONFIRMADO")&&(invalid===null||confirmed!==null&&epoch(confirmed)<epoch(invalid)&&epoch(invalid)===boundary(epoch(invalid),p));
      });
      return O({estado:E(...states,"NÃO ATINGIDO","DADOS INSUFICIENTES"),pares_avaliados:count,eventos:A(event,12,rows=>unique(rows,r=>r.tipo+"/"+r.estado))},r=>r.pares_avaliados>=r.eventos.length&&r.estado===(states.find(s=>r.eventos.some(e=>e.estado===s))||(r.pares_avaliados?"NÃO ATINGIDO":"DADOS INSUFICIENTES")));
    }
    function breakouts(m,p,derived=false){
      let base={estado:E(...Object.keys(follow)),janela_candles:count,...(derived?{}:{margem:non}),toque_em_utc:nd,resolvido_em_utc:nd};
      let followup=r=>r.janela_candles===12&&(r.tipo??null)===follow[r.estado]&&(r.resolvido_em_utc===null)===(r.estado==="EM FORMAÇÃO")&&(r.toque_em_utc===null||r.resolvido_em_utc===null||epoch(r.toque_em_utc)<epoch(r.resolvido_em_utc))&&(r.estado!=="CONFIRMADO"||r.toque_em_utc!==null);
      let variants=[...new Set(Object.values(follow))].map(k=>O({...base,...(k?{tipo:E(k)}:{})},followup));
      let event=O({id,tipo:E("BOS","CHoCH","ROMPIMENTO"),direcao:E("altista","baixista"),tendencia_anterior:E(...trend),ocorrido_em_utc:date,confirmado_em_utc:date,pivo:pivot(p,null,true,null,derived),...(derived?{}:{limiar:num,atr_anterior:non}),acompanhamento:U(...variants)},r=>{
        let t=r.pivo,f=r.acompanhamento,start=epoch(r.ocorrido_em_utc),end=epoch(r.confirmado_em_utc),top=r.direcao==="altista";
        return t.tipo===(top?"topo":"fundo")&&epoch(t.confirmado_em_utc)<=start&&start===boundary(start,p)&&end===boundary(start,p,1)&&r.id===m+"/"+p+"/estrutura/"+t.tipo+"/"+epoch(t.inicio_utc)+"/"+start&&r.tipo===(r.tendencia_anterior===r.direcao?"BOS":trend.slice(1,3).includes(r.tendencia_anterior)?"CHoCH":"ROMPIMENTO")&&(derived||(top?n(r.limiar)>=n(t.preco):n(r.limiar)<=n(t.preco))&&differenceEqual(r.limiar,t.preco,f.margem))&&[f.toque_em_utc,f.resolvido_em_utc].every(v=>v===null||end<epoch(v)&&epoch(v)<=boundary(end,p,12)&&epoch(v)===boundary(epoch(v),p))
      });
      return A(event,5,rows=>unique(rows,r=>r.id)&&ordered(rows,r=>r.ocorrido_em_utc));
    }
    function priceVolume(p,aggression,derived=false){
      const event=O({tipo:E("SPRING","UPTHRUST","SELLING CLIMAX","BUYING CLIMAX","POSSÍVEL ABSORÇÃO"),direcao:E("altista","baixista"),estado:E("HIPÓTESE"),ocorrido_em_utc:date,observado_em_utc:date,pivo_referencia:pivot(p,null,true,null,derived)},(r,c)=>{
        const up=r.direcao==="altista",end=close(c,p),names=up?["SPRING","SELLING CLIMAX"]:["UPTHRUST","BUYING CLIMAX"];
        return (names.includes(r.tipo)||aggression&&r.tipo==="POSSÍVEL ABSORÇÃO")&&r.pivo_referencia.tipo===(up?"fundo":"topo")&&epoch(r.observado_em_utc)===end&&epoch(r.ocorrido_em_utc)===boundary(end,p,-1)&&epoch(r.pivo_referencia.confirmado_em_utc)<=epoch(r.ocorrido_em_utc)
      });
      return U(O({estado:E("DADOS INSUFICIENTES"),eventos:A(event,0)}),O({estado:E("HIPÓTESE","SEM PADRÃO"),eventos:A(event,6,rows=>unique(rows,r=>r.tipo+"/"+r.direcao)),...(derived?{}:{observacoes:O({volume_relativo:non,amplitude_atr_anterior:non,posicao_fechamento:N(B(0,1)),delta_normalizado_base:aggression?N(B(-1,1)):nil})}),cobertura_agressao:E("CONFIRMADO","DADOS INSUFICIENTES")},r=>(r.eventos.length>0)===(r.estado==="HIPÓTESE")&&(derived||r.cobertura_agressao==="CONFIRMADO"||r.observacoes.delta_normalizado_base===null)&&(aggression||r.cobertura_agressao==="DADOS INSUFICIENTES")));
    }
    function levels(p){return O({resistencia_usd:pos,suporte_inferior_usd:pos,suporte_superior_usd:pos,invalidacao_usd:pos,atr_anterior:pos,topo:pivot(p,"topo",true),fundo:pivot(p,"fundo",true),disponiveis_em_utc:date},(r,c)=>{
      let avail=epoch(r.disponiveis_em_utc),a=n(r.invalidacao_usd),b=n(r.suporte_inferior_usd),d=n(r.suporte_superior_usd),e=n(r.resistencia_usd),atr=n(r.atr_anterior);
      return avail===boundary(c,p,-1)&&Math.max(epoch(r.topo.confirmado_em_utc),epoch(r.fundo.confirmado_em_utc))<=avail&&0<a&&a<b&&b===n(r.fundo.preco)&&b<d&&d<e&&e===n(r.topo.preco)&&isclose(d,b+.25*atr,1e-12)&&isclose(a,b-atr,1e-12)
    })}
    function flow(p,k,futures=false){return O({estado:conf,ancora_utc:date,fim_utc:date,cvd_base:num,delta_normalizado:N(B(-1,1)),...(futures?{esperados:count,observados:count,cvd_cotacao:nil}:{periodo_fonte:E(p),cvd_cotacao:num,cvd_base_por_hora:num})},(r,c)=>lag(r,c,p,"ancora_utc","fim_utc",k)&&(!futures||r.esperados===k&&r.observados===k))}
    function strength(p,k){return O({estado:conf,periodo_fonte:E(p),razao:pos,variacao_pct:num,janela:count,inicio_referencia_utc:date,inicio_candle_utc:date,fim_candle_utc:date,retorno_ativo_pct:num,retorno_referencia_pct:num},(r,c)=>r.janela===k&&lag(r,c,p,"inicio_candle_utc","fim_candle_utc")&&epoch(r.inicio_referencia_utc)===boundary(epoch(r.inicio_candle_utc),p,-k))}
    function avwap(m,p,k){return O({estado:E("CALCULADO"),mercado:E(m),fonte:E(spot),produto:E("spot"),periodo:E(p),unidade_base:E(m.split(":")[1].slice(0,-4)),unidade_cotacao:E("USDT"),tipo:E(k),id_ancora:id,anchor_start_utc:date,known_at_utc:date,fim_exclusivo_utc:date,candles_esperados:count,candles_validos:count,valor:pos,distancia_pct:num,inclinacao_pct_1bar:N(num),cruzamento:N(E("ACIMA","ABAIXO","NENHUM"))},(r,c)=>{
      let a=epoch(r.anchor_start_utc),b=epoch(r.known_at_utc),e=epoch(r.fim_exclusivo_utc);return a===boundary(a,p)&&a<b&&b<=e&&e===close(c,p)&&b===boundary(a,p,p==="4h"?3:1)&&r.id_ancora===m+"/"+p+"/"+k+"/"+a+"/"+b&&r.candles_esperados===r.candles_validos&&r.candles_validos===Math.floor((e-a)/steps[p])&&r.candles_validos>0
    })}
    const venues=A(E("binance","bybit","okx","hyperliquid"),4,rows=>unique(rows,x=>x)&&ordered(rows,x=>x));
    const funding=O({fim_exclusivo_utc:date,valor_pct_8h_estimado:num,exchanges:venues,oi_elegivel_usd:pos,participacao_no_oi_observado_pct:B(0,100),escopo:E("AMOSTRA DE PERPÉTUOS"),representatividade:E("MINORIA DO OI OBSERVADO","MAIORIA DO OI OBSERVADO")},r=>epoch(r.fim_exclusivo_utc)%DAY===0&&r.exchanges.length>0&&(n(r.participacao_no_oi_observado_pct)<=50)===(r.representatividade==="MINORIA DO OI OBSERVADO"));
    function samples(fields){return A(O({fim_exclusivo_utc:date,exchanges:venues,...fields}),768,(rows,c)=>{
      let end=close(c,"15m"),stamps=rows.map(r=>epoch(r.fim_exclusivo_utc));return rows.length>0&&unique(stamps,x=>x)&&ordered(stamps,x=>x)&&stamps[stamps.length-1]===end&&stamps.every(t=>t%900===0&&end-8*DAY<t)&&rows.every(r=>r.exchanges.length>0)
    })}
    const rules=new Map();
    function add(path,r){let key=grantKey(path);need(!rules.has(key),"ANALYTIC_DUP");rules.set(key,r)}
    for(let m of markets){
      let root=["radar.json","mercados",m];
      for(let p of periods){let path=[...root,"periodos",p],swing=[...path,"estrutura","estrutura_pivos"];
        for(let i of ["rsi14","macd"])add([...path,"divergencias",i],divergence(m,p,i));
        add([...swing,"eventos"],breakouts(m,p));add([...swing,"resistencia"],pivot(p,"topo",true));add([...swing,"suporte"],pivot(p,"fundo",true));
        add([...path,"estrutura","triangulo"],O({linha_superior:num,linha_inferior:num,fechamento:E("acima","abaixo","dentro")},r=>n(r.linha_inferior)<n(r.linha_superior)));
        add([...path,"preco_volume"],priceVolume(p,m!==bit));
        if(m!==bit){let slots=p==="1h"?{ruptura_altista_1h:"ruptura_altista"}:p==="4h"?{fundo_4h:"fundo",topo_4h:"topo"}:{};for(let [slot,k] of Object.entries(slots))add([...path,"avwap","slots",slot],avwap(m,p,k))}
        if(m===bit&&p==="1h")add([...path,"estrutura","niveis_dinamicos"],levels(p));
      }
      if(m!==bit){for(let [k,[p,c]] of Object.entries(windows))add([...root,"fluxo_cvd","janelas",k],flow(p,c));
        if(m!==bench)for(let ref of [bench,eth])if(ref!==m)for(let [k,[p,c]] of Object.entries(horizons))add([...root,"forca_relativa","janelas",ref,k],strength(p,c))}
    }
    add(["radar.json","ranking_altcoins","ativos"],A(O({mercado:E("BINANCE:ETHUSDT","BINANCE:PENDLEUSDT","BINANCE:FETUSDT"),variacao_relativa_pct:num,retorno_absoluto_pct:num,fim_utc:date},(r,c)=>epoch(r.fim_utc)===close(c,"1h")),3,rows=>unique(rows,r=>r.mercado)&&ordered(rows,r=>n(r.variacao_relativa_pct),true)));
    for(let s of scopes)add(["radar.json","analitica_p04_entrega","estado_por_escopo",s],E("HABILITADO","NAO_HABILITADO"));
    for(let [k,c] of [["tecnico_principal",25],["tecnico_intradiario",15],["tecnico_mensal",5]])for(let f of ["atualizados","esperados"])add(["radar.json","cobertura_modulos",k,f],R("count",{},v=>f==="esperados"?v===c:v<=c));
    for(let asset of assets){let root=["coinalyze.json","ativos",asset];
      add([...root,"funding_historico_ponderado_diario"],A(funding,90,rows=>rows.length>0&&unique(rows,r=>r.fim_exclusivo_utc)&&ordered(rows,r=>r.fim_exclusivo_utc)));
      for(let h of [1,4,24,168])add([...root,"variacoes_oi",h+"h"],O({exchanges:venues,fim_exclusivo_utc:date,variacao_pct:num},(r,c)=>r.exchanges.length>0&&epoch(r.fim_exclusivo_utc)===close(c,"15m")));
      for(let h of [1,4])add([...root,"cvd_futures_"+h+"h"],O({delta_base:num,ancora_utc:date,fim_exclusivo_utc:date,exchanges:venues},(r,c)=>r.exchanges.length>0&&lag(r,c,"15m","ancora_utc","fim_exclusivo_utc",h*4)));
      add([...root,"liquidacoes_15m"],samples({longs_usd:non,shorts_usd:non}));add([...root,"oi_historico_15m"],samples({oi_usd:non}));
      root=["kraken.json","mercados",symbols[asset]];
      for(let [k,[p,c]] of Object.entries(windows))add([...root,"fluxo_cvd","janelas",k],flow(k==="24h"?"5m":p,k==="24h"?288:c,true));
      for(let [k,c] of [["15m",1],["1h",4],["4h",16],["24h",96],["7d",672]])add([...root,"open_interest","variacoes",k],O({estado:conf,inicio_utc:date,fim_utc:date,base_pct:num,cotacao_pct:nil},(r,t)=>lag(r,t,"15m","inicio_utc","fim_utc",c)));
      for(let [k,c] of [["15m",3],["1h",12],["4h",48],["24h",288]])add([...root,"liquidacoes","janelas",k],O({estado:conf,ancora_utc:date,fim_utc:date,esperados:count,observados:count,volume_base:non,longs_base:non,shorts_base:non,estado_lado:conf},(r,t)=>lag(r,t,"5m","ancora_utc","fim_utc",c)&&r.esperados===c&&r.observados===c&&isclose(n(r.longs_base)+n(r.shorts_base),n(r.volume_base),1e-6,1e-12)));
    }
    // V3 virtual projections are disjoint from the original compound grants.
    // Their values are validated only in the corresponding derived section.
    const signals="sinais_derivados",virtual=new Map(),withheld=new Set();
    function addDerived(root,name,origin,rule){
      let path=[...root,signals,name],key=grantKey(path),original=grantKey(origin);
      need(!virtual.has(key)&&rules.has(original)&&!withheld.has(original),"DERIVED_SCHEMA");
      virtual.set(key,rule);withheld.add(original);
    }
    for(let m of markets)for(let p of periods){
      let root=["radar.json","mercados",m,"periodos",p],swing=[...root,"estrutura","estrutura_pivos"];
      for(let i of ["rsi14","macd"])addDerived(root,"divergencias_"+i,[...root,"divergencias",i],divergence(m,p,i,true));
      addDerived(root,"rompimentos",[...swing,"eventos"],breakouts(m,p,true));
      addDerived(root,"preco_volume",[...root,"preco_volume"],priceVolume(p,m!==bit,true));
      for(let [name,kind] of [["suporte","fundo"],["resistencia","topo"]])addDerived(root,name,[...swing,name],pivot(p,kind,true,null,true));
      if(m===bit&&p==="1h")addDerived(root,"niveis_dinamicos",[...root,"estrutura","niveis_dinamicos"],
        O({topo:pivot(p,"topo",true,null,true),fundo:pivot(p,"fundo",true,null,true),disponiveis_em_utc:date},(r,c)=>{
          let stamp=epoch(r.disponiveis_em_utc);return stamp===boundary(c,"1h",-1)&&[r.topo,r.fundo].every(x=>epoch(x.confirmado_em_utc)<=stamp)
        }));
    }
    for(let asset of assets)for(let name of ["liquidacoes_15m","oi_historico_15m"])withheld.add(grantKey(["coinalyze.json","ativos",asset,name]));
    const prior=[...rules.keys()].filter(k=>!withheld.has(k));
    need(virtual.size===271&&withheld.size===279&&prior.length===214&&[...withheld].every(k=>rules.has(k)),"DERIVED_COUNTS");
    const basePaths=[["radar.json","cobertura","atualizados"],["radar.json","cobertura","esperados"],...markets.flatMap(m=>periods.flatMap(p=>leaves.map(l=>["radar.json","mercados",m,"periodos",p,...l])))];
    need(rules.size===493&&basePaths.length===542,"ANALYTIC_SCHEMA");
    function validate(r,x,c){
      let z=n(x),ok=false;
      switch(r.type){
        case "record":need(exact(x,keys(r.keys)),"ANALYTIC_RECORD");for(let k of keys(r.keys))validate(r.keys[k],x[k],c);ok=true;break;
        case "array":need(Array.isArray(x)&&x.length<=r.max_items,"ANALYTIC_ARRAY");for(let a of x)validate(r.items,a,c);ok=true;break;
        case "record_union":ok=r.variants.some(q=>{try{validate(q,x,c);return true}catch(e){return false}});break;
        case "nullable":if(x!==null)validate(r.value,x,c);ok=true;break;
        case "enum":ok=typeof x==="string"&&r.values.includes(x);break;
        case "utc":ok=epoch(x)<=c;break;
        case "identifier":ok=typeof x==="string"&&Array.from(x).length>0&&Array.from(x).length<=160;break;
        case "null":ok=x===null;break;
        case "count":ok=integer(x)&&x>=0&&x<=2147483647;break;
        case "number":case "positive":case "nonnegative":case "bounded_number":ok=Number.isFinite(z)&&(x instanceof Float||integer(x))&&(r.type==="number"||r.type==="positive"&&z>0||r.type==="nonnegative"&&z>=0||r.type==="bounded_number"&&z>=r.inclusive[0]&&z<=r.inclusive[1]);break;
      }
      need(ok,"ANALYTIC_TYPE");need(!r.check||r.check(x,c),"ANALYTIC_SEMANTICS");
    }
    function check(path,x,c){let r=rules.get(grantKey(path))||virtual.get(grantKey(path));if(r)validate(r,x,c);else leaf(path,x,c)}
    const pathCmp=(a,b)=>{for(let i=0;i<Math.min(a.length,b.length);i++){let d=cmp(a[i],b[i]);if(d)return d}return a.length-b.length};
    const MISSING=Symbol("MISSING");
    function lookup(v,p){for(let k of p){if(!obj(v)||!own(v,k))return MISSING;v=v[k]}return v}
    function project(value,key,g,cut,now){
      let tree=Object.create(null),deadlines=[],paths=[];
      for(let r of g.values()){let path=[r.source,...r.path];if(!key.every((s,i)=>path[i]===s)||!active(r,cut,now)||virtual.has(grantKey(path))&&!key.includes(signals))continue;
        let rel=path.slice(key.length),x=lookup(value,rel);if(x===MISSING)continue;
        try{check(path,x,cut)}catch(e){continue}
        if(!rel.length)return {value:x,until:r.until_s,paths:[[]]};
        let cursor=tree;for(let s of rel.slice(0,-1)){if(!own(cursor,s))cursor[s]=Object.create(null);cursor=cursor[s]}cursor[rel[rel.length-1]]=x;deadlines.push(r.until_s);paths.push(rel);
      }
      return deadlines.length?{value:tree,until:Math.min(...deadlines),paths:paths.sort(pathCmp)}:null;
    }
    function describe(r){const out={};for(let [k,v] of Object.entries(r)){if(k==="check")continue;if(k==="keys")out[k]=Object.fromEntries(Object.entries(v).map(([n,x])=>[n,describe(x)]));else if(k==="items"||k==="value")out[k]=describe(v);else if(k==="variants")out[k]=v.map(describe);else out[k]=Array.isArray(v)?v.slice():v}return out}
    return {assets,symbols,baseline:()=>basePaths.map(p=>p.slice()),paths:()=>[...rules.keys()].map(JSON.parse),has:p=>rules.has(grantKey(p)),hasDerived:p=>virtual.has(grantKey(p)),withheld:p=>withheld.has(grantKey(p)),derivedPaths:()=>[...virtual.keys()].map(JSON.parse),priorPaths:()=>prior.map(JSON.parse),check,project,pathCmp,describe:p=>describe(rules.get(grantKey(p))||virtual.get(grantKey(p)))};
  }
  const analytics=createAnalytics();
  function policy(raw,a){need(digest(raw)===a.policy_sha256,"POLICY_HASH");let p=parse(raw,2*M);need(exact(p,["version","scope","purpose","grants"])&&[1,2,3].includes(p.version)&&p.scope===a.scope&&p.purpose==="TRADER_PESSOAL_NAO_COMERCIAL"&&Array.isArray(p.grants)&&p.grants.length<=(p.version===1?542:1035)&&(p.version===1||a.mode==="FULL"),"POLICY");let g=new Map();for(let r of p.grants){need(exact(r,["source","path","from_s","until_s","rights","evidence"])&&Array.isArray(r.path)&&r.path.every(x=>typeof x==="string")&&allowedRights(r.rights)&&hex(r.evidence)&&clock(r.from_s)&&clock(r.until_s)&&r.from_s<r.until_s,"GRANT");let path=[r.source,...r.path],k=grantKey(path);need((allowedLeaf(path)||p.version!==1&&analytics.has(path)||p.version===3&&analytics.hasDerived(path))&&!g.has(k)&&(p.version!==3||!analytics.withheld(path)),"GRANT_SCOPE");g.set(k,r)}if(p.version!==1)need(analytics.baseline().every(p=>g.has(grantKey(p))),"ANALYTIC_BASELINE");if(p.version===3)need(analytics.priorPaths().every(p=>g.has(grantKey(p))),"DERIVED_PRIOR");g.version=p.version;return g}
  const active=(r,cut,now)=>r&&r.from_s<=cut&&cut<=now&&now<r.until_s&&rights.slice(0,3).every(k=>r.rights[k]);
  const na=(reason)=>({state:"NA",reason});
  function restored(parts){need(parts.length>0,"PARTS");if(parts.length===1&&parts[0][0].length===0)return parts[0][1];let groups=new Map();for(let [p,v] of parts){need(Array.isArray(p)&&p.length>0&&(typeof p[0]==="string"||integer(p[0])&&p[0]>=0),"PART_PATH");if(!groups.has(p[0]))groups.set(p[0],[]);groups.get(p[0]).push([p.slice(1),v])}let ks=[...groups.keys()];if(ks.every(integer)){need(ks.every(x=>x<ks.length),"ARRAY_GAP");return Array.from({length:ks.length},(_,i)=>restored(groups.get(i)))}need(ks.every(k=>typeof k==="string"),"MIXED_PATH");let out=Object.create(null);for(let k of ks)out[k]=restored(groups.get(k));return out}
  const cap=p=>p==="recibo_transporte.json"?8192:p==="index.json"?2*M:p==="f5/quality.json"?64*K:p.startsWith("f5/series/")?32*K:128*K;
  const validMeasure=(m,c)=>exact(m,["sha256","bytes"])&&hex(m.sha256)&&positive(m.bytes)&&m.bytes<=c;
  const identKeys="repo workflow branch run_id attempt engine dispatcher cut expires_at mode requested scope manifest_sha256 policy_sha256 portfolio_head sqlite_sha256".split(" ");
  function identity(a,fixture){need(exact(a,identKeys)&&a.repo===REPO&&a.workflow===WF&&a.branch==="main"&&positive(a.run_id)&&a.attempt===1&&["FULL","PULSE"].includes(a.mode)&&[a.mode,"AUTO"].includes(a.requested)&&a.scope===(fixture?"SINTETICO_TESTE":"PRIVADO")&&clock(a.cut)&&clock(a.expires_at)&&a.cut<a.expires_at&&["engine","dispatcher","portfolio_head"].every(k=>hex(a[k],40))&&["manifest_sha256","policy_sha256"].every(k=>hex(a[k]))&&(a.sqlite_sha256===null||a.mode==="FULL"&&hex(a.sqlite_sha256)),"IDENTITY")}
  function artifacts(a,meta,now,f5Only=false){let {workflow,run,list,details}=meta;need(workflow.path===WF&&positive(workflow.id)&&run.id===a.run_id&&run.workflow_id===workflow.id&&[WF,WF+"@main"].includes(run.path)&&run.head_branch==="main"&&run.event==="workflow_dispatch"&&run.status==="completed"&&run.conclusion==="success"&&run.run_attempt===1&&run.head_sha===a.dispatcher,"RUN");let repo=run.repository,head=run.head_repository;need([repo,head].every(r=>r.full_name===REPO&&r.private===true&&positive(r.id))&&repo.id===head.id&&repo.id===meta.repo.id,"REPO");let started=ts(run.run_started_at),updated=ts(run.updated_at);need(ts(run.created_at)<=started&&started<=a.cut&&a.cut<=updated&&updated<=now,"RUN_TIME");need(integer(list.total_count)&&list.total_count>=1&&list.total_count<=10&&Array.isArray(list.artifacts)&&list.artifacts.length===list.total_count,"ARTIFACT_LIST");let out=Object.create(null),ids=new Set();for(let x of list.artifacts){if(!(f5Only?["fase5-privado"]:["radar-privado","historico-radar-privado"]).includes(x.name))continue;let d=details[x.id];need(obj(d)&&d.id===x.id&&!own(out,x.name)&&!ids.has(x.id),"ARTIFACT_DUP");function norm(v){let l=v.workflow_run,c=ts(v.created_at),e=ts(v.expires_at);need(positive(v.id)&&v.id!==a.run_id&&positive(v.size_in_bytes)&&v.size_in_bytes<=128*M&&v.name===x.name&&v.expired===false&&typeof v.digest==="string"&&v.digest.startsWith("sha256:")&&hex(v.digest.slice(7))&&l.id===a.run_id&&l.repository_id===repo.id&&l.head_repository_id===repo.id&&l.head_branch==="main"&&l.head_sha===a.dispatcher&&a.cut<=c&&c<=updated&&now<e,"ARTIFACT");return {id:v.id,created:c,expires:e,bytes:v.size_in_bytes,sha:v.digest.slice(7)}}let m=norm(x);need(eq(m,norm(d)),"ARTIFACT_DETAIL");out[x.name]=m;ids.add(x.id)}need(f5Only?own(out,"fase5-privado"):own(out,"radar-privado")&&(a.sqlite_sha256===null||own(out,"historico-radar-privado"))&&(a.mode==="FULL"||!own(out,"historico-radar-privado")),"ARTIFACT_REQUIRED");return out}
  function inventory(entries,expected,dirs){let seen=new Set(),bytes=0;for(let e of entries){need(typeof e.path==="string"&&!seen.has(e.path)&&hex(e.sha,40),"TREE_ENTRY");seen.add(e.path);if(dirs.has(e.path))need(e.type==="tree"&&e.mode==="040000"&&!own(e,"size"),"TREE_DIR");else{need(own(expected,e.path)&&e.type==="blob"&&e.mode==="100644"&&positive(e.size)&&e.size===expected[e.path]&&e.size<=cap(e.path),"TREE_BLOB");bytes+=e.size}}need(seen.size===keys(expected).length+dirs.size&&keys(expected).every(k=>seen.has(k))&&[...dirs].every(k=>seen.has(k))&&bytes<=MAX&&keys(expected).length<=512,"TREE_SET");return bytes}
  function f5Identity(m,p){let bit=m.startsWith("BITSTAMP"),base=bit?"BTC":m.split(":")[1].slice(0,-4);return {market:m,period:p,source:bit?"BITSTAMP_SPOT_OHLC":"BINANCE_SPOT_KLINES",product:bit?"BTC/USD":base+"USDT",base,quote:bit?"USD":"USDT"}}
  const series=markets.slice().sort().flatMap(m=>["4h","1d","1w","1M"].map(p=>f5Identity(m,p)));
  const fLabels=series.map(x=>x.market+"/"+x.period), seriesPath=i=>"f5/series/"+String(i).padStart(5,"0")+".json";
  const reasons=new Set("NA_DIREITO_PENDENTE NA_NAO_COLETADO NA_FONTE NA_CONFLITO NA_LIMITE NA_INVALIDO NA_COBERTURA NA_LACUNA NA_CAUSALIDADE NA_PRECISAO_L6 NA_MODULO_L1 NA_MODULO_L6 NA_MODULO_Q1 NA_NAO_APLICAVEL NA_AQUECIMENTO NA_NUMERICO NA_TR_ZERO NA_SIGMA_ZERO NA_ATRASO NA_AUSENTE NA_DOMINIO".split(" "));
  const fNA=x=>exact(x,["estado","motivo"])&&x.estado==="NA"&&reasons.has(x.motivo);
  const rowNA=x=>exact(x,["state","reason"])&&x.state==="NA"&&reasons.has(x.reason);
  const units={di_mais:"percentual",di_menos:"percentual",dx:"pontos",adx:"pontos",adx_delta3:"pontos",bb_media:"preco",bb_sigma:"preco",bb_superior:"preco",bb_inferior:"preco",bb_largura_pct:"percentual",bb_percent_b:"razao",bb_percentil_largura:"percentil",atr:"preco",natr:"percentual"};
  function fPolicy(raw,hashValue,scope,git){need(hex(hashValue)&&digest(raw)===hashValue,"F5_POLICY_HASH");let p=parse(raw,64*K),rs=git?rights:["calculation","derived","private_export","ai","textual","quality","reuse"];need(exact(p,["version","scope","purpose","grants"])&&p.version===1&&p.scope===scope&&p.purpose===(git?"TRADER_F5_PESSOAL_NAO_COMERCIAL":"ANALISE_PESSOAL_NAO_COMERCIAL")&&Array.isArray(p.grants)&&p.grants.length<=10,"F5_POLICY");let map=new Map();for(let r of p.grants){let e=git?"evidence":"decision_sha256",id=r.identity,i=series.findIndex(x=>eq(x,id));need(exact(r,["identity","from_s","until_s",e,"rights"])&&i>=0&&["4h","1d"].includes(id.period)&&!map.has(i)&&clock(r.from_s)&&clock(r.until_s)&&r.from_s<r.until_s&&hex(r[e])&&exact(r.rights,rs)&&rs.every(k=>typeof r.rights[k]==="boolean")&&!r.rights.reuse&&(git||!r.rights.textual),"F5_GRANT");map.set(i,r)}return map}
  async function extension({a,anchor,receipt,official,now,read,entries,baseBytes,baseCount,labels,admit=null}){let f=anchor.f5,auth=f.authority;need(exact(auth,"repo workflow engine tree dispatcher workflow_sha256 launcher_sha256 run_id cut mode scope policy_sha256".split(" "))&&["repo","workflow","engine","dispatcher","run_id","cut","mode","scope"].every(k=>auth[k]===a[k])&&hex(auth.tree,40)&&hex(auth.workflow_sha256)&&hex(auth.launcher_sha256)&&auth.tree===anchor.engineTree&&auth.workflow_sha256===anchor.workflowHash&&auth.launcher_sha256===anchor.launcherHash,"F5_AUTH");let dig={f5_policy_sha256:auth.policy_sha256,git_policy_sha256:f.gitPolicyHash},fp=fPolicy(f.policyRaw,auth.policy_sha256,a.scope,false),gp=fPolicy(f.gitPolicyRaw,f.gitPolicyHash,a.scope,true),ext=receipt.fase5,art=official["fase5-privado"];
    need(art&&exact(ext,["index","artifact","valid_until",...keys(dig)])&&keys(dig).every(k=>ext[k]===dig[k])&&eq(ext.artifact,art)&&art.id!==official["radar-privado"].id&&art.id!==official["historico-radar-privado"]?.id,"F5_RECEIPT");
    if(admit&&!admit(["f5/index.json"]))return na("NA_HOST_BUDGET");let raw=await read("f5/index.json",ext.index),d=parse(raw,128*K),legacy=f.legacy;need(exact(legacy,["manifesto_incremental.json",a.mode==="FULL"?"radar.json":"pulso_privado.json"])&&eq(legacy["manifesto_incremental.json"],anchor.manifest)&&validMeasure(legacy[a.mode==="FULL"?"radar.json":"pulso_privado.json"],a.mode==="FULL"?16*M:M),"F5_LEGACY");
    need(exact(d,["version","status","authorization_operational","identity","legacy","local_original","decision_s","sidecar_until","valid_until","sections","quality",...keys(dig)])&&d.version===1&&d.status==="PROVISORIO"&&d.authorization_operational===false&&eq(d.identity,auth)&&eq(d.legacy,legacy)&&keys(dig).every(k=>d[k]===dig[k])&&exact(d.local_original,["payload","manifest"])&&validMeasure(d.local_original.payload,512*K)&&validMeasure(d.local_original.manifest,8192)&&d.local_original.payload.bytes+d.local_original.manifest.bytes<=512*K,"F5_INDEX");
    let dec=d.decision_s,side=d.sidecar_until,v=d.valid_until,lim=Math.min(side,receipt.valid_until,art.expires);need([dec,side,v,ext.valid_until].every(clock)&&a.cut<=dec&&dec<=Math.min(a.cut+360,art.created)&&Math.min(a.cut+360,art.created)<=now&&now<v&&v===ext.valid_until&&side===dec+DAY&&exact(d.sections,fLabels),"F5_TIME");
    let available=[],sizes={"f5/index.json":utf8(raw).length},ends=[],technical=series.map((x,i)=>({x,i})).filter(({x})=>x.period==="4h"||a.mode==="FULL"&&x.period==="1d").map(({i})=>i);
    for(let i=0;i<series.length;i++){let row=d.sections[fLabels[i]];if(rowNA(row))continue;let g=fp.get(i),j=gp.get(i),p=seriesPath(i);need(exact(row,["state","path","measurement","known_at_s","valid_until"])&&row.state==="DISPONIVEL"&&row.path===p&&validMeasure(row.measurement,cap(p))&&g&&j&&g.from_s<=a.cut&&a.cut<=dec&&dec<=now&&now<g.until_s&&["calculation","derived","private_export","ai"].every(k=>g.rights[k])&&active(j,a.cut,now)&&technical.includes(i)&&clock(row.known_at_s)&&g.from_s<=row.known_at_s&&row.known_at_s<=dec&&clock(row.valid_until)&&row.valid_until===Math.min(lim,g.until_s,j.until_s),"F5_ROW");available.push(i);sizes[p]=row.measurement.bytes;ends.push(row.valid_until)}
    let q=d.quality;if(!rowNA(q)){need(exact(q,["state","path","measurement","valid_until"])&&q.state==="DISPONIVEL"&&q.path==="f5/quality.json"&&validMeasure(q.measurement,cap(q.path))&&technical.every(i=>available.includes(i)&&fp.get(i).rights.quality)&&clock(q.valid_until)&&q.valid_until===Math.min(lim,...technical.flatMap(i=>[fp.get(i).until_s,gp.get(i).until_s])),"F5_QUALITY_ROW");sizes[q.path]=q.measurement.bytes;ends.push(q.valid_until)}
    need(ends.length&&v===Math.min(...ends)&&baseCount+keys(sizes).length<=512,"F5_EXPIRY");let dirs=new Set(["f5"]);if(available.length)dirs.add("f5/series");need(baseBytes+inventory(entries,sizes,dirs)<=MAX,"F5_CAP");
    need(Array.isArray(labels)&&new Set(labels).size===labels.length&&labels.every(l=>l==="quality"||fLabels.includes(l)),"F5_LABEL");let out=Object.create(null);
    for(let label of labels){let row=label==="quality"?q:d.sections[label];if(rowNA(row)){out[label]=row;continue}if(admit&&!admit([row.path])){out[label]=na("NA_HOST_BUDGET");continue}let value=parse(await read(row.path,row.measurement),cap(row.path));if(label==="quality"){need(eq(value,{escopo:"COBERTURA_TECNICA_F5",tecnico:{estado:"COMPLETO",atualizados:technical.length,esperados:technical.length},known_at_s:Math.max(...technical.map(i=>d.sections[fLabels[i]].known_at_s)),valid_until_s:Math.min(side,...technical.map(i=>fp.get(i).until_s))}),"F5_QUALITY")}else{let i=fLabels.indexOf(label),id=series[i],g=fp.get(i);need(exact(value,"estado identity known_at_s valid_until_s first_s last_s count input_sha256 decision_sha256 l1 l6".split(" "))&&value.estado==="AVALIADO"&&eq(value.identity,id)&&["known_at_s","valid_until_s","first_s","last_s"].every(k=>clock(value[k]))&&value.first_s<value.last_s&&value.last_s===boundary(a.cut,id.period)&&positive(value.count)&&value.count<=250&&boundary(value.first_s,id.period,value.count)===value.last_s&&Math.max(g.from_s,value.last_s)<=value.known_at_s&&value.known_at_s===row.known_at_s&&value.known_at_s<=dec&&value.valid_until_s===Math.min(side,g.until_s)&&now<value.valid_until_s&&hex(value.input_sha256)&&value.decision_sha256===g.decision_sha256&&fNA(value.l6),"F5_SERIES");if(!fNA(value.l1)){need(exact(value.l1,["metodologia","campos"])&&value.l1.metodologia==="v1"&&exact(value.l1.campos,keys(units)),"F5_L1");for(let k of keys(units)){let z=value.l1.campos[k];need(exact(z,["estado","unidade","valor","known_at_s"])&&z.unidade===units[k]&&(z.estado==="CALCULADO"?clock(z.known_at_s)&&z.known_at_s<=value.known_at_s&&Number.isFinite(numeric(z.valor)):reasons.has(z.estado)&&z.valor===null&&z.known_at_s===null),"F5_METRIC")}}}out[label]={state:"DISPONIVEL",data:value,valid_until:row.valid_until}}
    return {state:"DISPONIVEL",sections:out,valid_until:v}}
  function financeTemporal(data,cut){
    const as_of=ts(data.state.referencia_utc), receipt=data.receipt;
    const verified=receipt.estado==="CONFIRMADO"&&receipt.provas_estado==="OK"&&receipt.temporal.state==="VERIFICADO";
    const current=data.state.estado_dados==="ATUALIZADO"&&as_of===cut-cut%60;
    return {as_of,verified,reason:!verified?"NA_CARTEIRA_DEGRADADA":!current?"NA_CARTEIRA_DESATUALIZADA":null};
  }
  function financeGeometry(g,d,a){
    const fail="NA_FINANCE_GEOMETRY", mkt=["BITSTAMP:BTCUSD","BINANCE:ETHUSDT","BINANCE:PENDLEUSDT","BINANCE:FETUSDT"];
    const periods=["4h","1h","15m","30m"], {as_of:minute,verified,reason}=financeTemporal(d,a.cut);
    need(minute%60===0,fail);
    const n=x=>Number.isFinite(numeric(x)), pos=x=>n(x)&&numeric(x)>0;
    const at=(x,end=a.cut)=>clock(x)&&x<=end;
    const costs=o=>n(o.fee_pct)&&numeric(o.fee_pct)>=0&&numeric(o.fee_pct)<100&&
      n(o.slippage_bps)&&numeric(o.slippage_bps)>=0&&numeric(o.slippage_bps)<1000;
    const quote=m=>m===mkt[0]?"USD":"USDT";
    const pivot=(p,k,end,withPeriod=false)=>p===null||exact(p,["value","start","confirmed",...(withPeriod?["period"]:[])])&&
      pos(p.value)&&at(p.confirmed,end)&&at(p.start,p.confirmed-steps[k])&&boundary(p.start,k)===p.start&&boundary(p.confirmed,k)===p.confirmed;
    const ref=(p,allowed,end)=>p===null||obj(p)&&allowed.includes(p.period)&&pivot(p,p.period,end,true);
    const orders=d.orders.flatMap((row,i)=>row.estado==="PENDENTE"?[String(i)]:[]);
    need(exact(g,["evidence","from_s","markets","positions","pending","benchmark","costs","policy"])&&
      hex(g.evidence,40)&&at(g.from_s)&&exact(g.markets,mkt)&&exact(g.positions,keys(d.positions))&&exact(g.pending,orders),fail);
    need(g.costs===null||exact(g.costs,["source","fee_pct","slippage_bps"])&&g.costs.source==="RADAR_SWING_SCENARIO"&&costs(g.costs),fail);
    if(g.policy!==null){
      const p=g.policy,i=numeric(p.individual_max_pct),r=numeric(p.aggregate_max_pct);
      need(exact(p,["version","individual_max_pct","aggregate_max_pct","max_validity_minutes"])&&p.version==="LIVE_LIMIT_V1"&&
        0<i&&i<=r&&r<100&&i===numeric(d.risk.limite_individual_pct)&&r===numeric(d.risk.limite_agregado_pct)&&
        positive(p.max_validity_minutes)&&p.max_validity_minutes<=1440,fail);
    }
    for(const [market,row] of Object.entries(g.markets)){
      if(row===null)continue;
      need(exact(row,["quote","venue","tick","mark","periods","setup","btc_levels","economics"])&&row.quote===quote(market)&&
        row.venue===(market===mkt[0]?"Bitstamp":"Binance Spot")&&exact(row.periods,periods)&&
        (row.tick===null||typeof row.tick==="string"&&row.tick.length<=40&&/^[0-9]+(?:\.[0-9]+)?(?:[eE]-?[0-9]{1,2})?$/.test(row.tick)&&
          Number(row.tick)>0&&Number(row.tick)<=1e12),fail);
      const mark=row.mark;
      need(mark===null||exact(mark,["period","at","value"])&&["5m","15m","1h"].includes(mark.period)&&
        pos(mark.value)&&at(mark.at)&&mark.at>=boundary(a.cut,mark.period)&&a.cut-mark.at<=300,fail);
      for(const [p,bar] of Object.entries(row.periods)){
        need(bar===null||exact(bar,["end","close","support","resistance"])&&pos(bar.close)&&
          bar.end===boundary(a.cut,p)&&pivot(bar.support,p,bar.end)&&pivot(bar.resistance,p,bar.end),fail);
      }
      const {setup,btc_levels:btc,economics:e}=row,h=row.periods["1h"];
      if(setup!==null){
        need(h&&exact(setup,["stop","stop_pivot","invalidation","obstacle"])&&pos(setup.stop)&&
          setup.stop_pivot!==null&&pivot(setup.stop_pivot,"1h",h.end)&&
          numeric(setup.stop)<numeric(setup.stop_pivot.value)&&numeric(setup.stop_pivot.value)<numeric(h.close)&&
          ref(setup.invalidation,["4h","1d"],h.end)&&ref(setup.obstacle,["4h","1d","1w"],h.end)&&
          (setup.invalidation===null||numeric(setup.invalidation.value)<=numeric(setup.stop))&&
          (setup.obstacle===null||numeric(setup.obstacle.value)>numeric(h.close)),fail);
      }
      if(btc!==null){
        const k=["invalidacao_usd","suporte_inferior_usd","suporte_superior_usd","resistencia_usd"];
        need(market===mkt[0]&&h&&exact(btc,[...k,"mode","available","top","bottom"])&&k.every(f=>pos(btc[f]))&&
          k.slice(1).every((f,i)=>numeric(btc[k[i]])<numeric(btc[f]))&&(btc.mode==="fixo"?
            btc.available===null&&btc.top===null&&btc.bottom===null:btc.mode==="dinamico"&&btc.available===h.end-3600&&
            btc.top!==null&&btc.bottom!==null&&pivot(btc.top,"1h",btc.available)&&pivot(btc.bottom,"1h",btc.available)&&
            numeric(btc.top.value)===numeric(btc[k[3]])&&numeric(btc.bottom.value)===numeric(btc[k[1]])),fail);
      }
      if(e!==null){
        const fs=["reference","stop","target","net_pct","ceiling","budget_usd"];
        need(reason===null&&h&&setup?.obstacle&&g.costs&&g.policy&&exact(e,[...fs,"gate"])&&fs.every(k=>n(e[k]))&&
          numeric(e.reference)===numeric(h.close)&&numeric(e.stop)===numeric(setup.stop)&&
          numeric(e.target)===numeric(setup.obstacle.value)&&pos(e.ceiling)&&numeric(e.budget_usd)>=0&&
          numeric(e.budget_usd)<=Math.max(0,numeric(d.state.caixa_disponivel_usd))&&
          [null,"LIMIT_NET","LIMIT_GLOBAL_INDIVIDUAL","LIMIT_GLOBAL_AGGREGATE"].includes(e.gate),fail);
      }
    }
    for(const [m,p] of Object.entries(g.positions)){
      need(exact(p,["quote","quantity","entry","entry_at","entry_source","stop","target","extended","fee_pct","slippage_bps","mark_usd","mark_at","fx"])&&
        p.quote===quote(m)&&["quantity","stop","target","extended"].every(k=>pos(p[k]))&&
        numeric(p.stop)<numeric(p.target)&&numeric(p.target)<=numeric(p.extended)&&costs({...p,slippage_bps:p.slippage_bps??0})&&
        (p.entry===null?p.entry_at===null&&p.entry_source===null:pos(p.entry)&&at(p.entry_at,minute)&&
          (p.entry_source==="PAPER_V3_FILL"||m===mkt[0]&&p.entry_source==="PAPER_HISTORICAL_DECLARED"))&&
        (p.mark_usd===null?p.mark_at===null:verified&&pos(p.mark_usd)&&p.mark_at===minute&&p.entry_at!==null&&
          (p.entry_at<minute||p.entry_source==="PAPER_V3_FILL"&&p.entry_at===minute))&&
        (p.fx===null||p.quote==="USDT"&&p.mark_at===minute&&exact(p.fx,["market","value","at"])&&
          p.fx.market==="BITSTAMP:USDTUSD"&&pos(p.fx.value)&&p.fx.at===minute),fail);
    }
    for(const [i,p] of Object.entries(g.pending)){
      const fs=["stop","invalidation","limit","reference","target","extended","amount_usd","risk_max_pct"];
      need(exact(p,[...fs,"quote","entry_at"])&&p.quote===quote(d.orders[i].market)&&at(p.entry_at,minute)&&
        fs.every(k=>pos(p[k]))&&numeric(p.risk_max_pct)<100&&numeric(p.stop)<=numeric(p.invalidation)&&
        numeric(p.invalidation)<numeric(p.limit)&&numeric(p.limit)<=numeric(p.reference)&&
        numeric(p.reference)<numeric(p.target)&&numeric(p.target)<=numeric(p.extended),fail);
    }
    const b=g.benchmark, bs=["buy_and_hold_usd","buy_and_hold_pct","excesso_vs_buy_and_hold_usd"];
    need(b===null||verified&&exact(b,[...bs,"market","currency","at","initial_at","initial_price","fee_pct","close"])&&
      b.market===mkt[0]&&b.currency==="USD"&&b.at===minute&&at(b.initial_at,minute-1)&&bs.every(k=>n(b[k]))&&
      pos(b.buy_and_hold_usd)&&pos(b.initial_price)&&pos(b.close)&&n(b.fee_pct)&&numeric(b.fee_pct)>=0&&numeric(b.fee_pct)<100,fail);
  }
  function financeProjection(raw,pin,a,receipt,anchor,now){
    const fail="NA_FINANCE_SCHEMA", doc=parse(raw,16*K), ttl=doc.valid_until;
    need(exact(doc,["version","authorization_operational","identity","policy_sha256","provenance",
      "member","manifest","data","artifact","index","valid_until",...(doc.version===3?["geometry"]:[])])&&[1,2,3].includes(doc.version)&&
      doc.authorization_operational===false&&a.mode==="FULL"&&eq(doc.identity,a)&&
      hex(doc.policy_sha256)&&doc.policy_sha256===pin.policy_sha256&&
      eq(doc.provenance,{state:"PAPER_V3_USD",prices:"BITSTAMP_BINANCE_SPOT_1M",
        fx:"BITSTAMP_USDTUSD_1M_IF_USED",costs:"PAPER_POLICY_PINNED"})&&
      validMeasure(doc.member,16*M)&&eq(doc.member,pin.member)&&
      eq(doc.manifest,pin.manifest)&&eq(doc.manifest,anchor.manifest)&&
      eq(doc.artifact,receipt.artifacts["radar-privado"])&&eq(doc.index,receipt.index)&&
      clock(ttl)&&ttl===receipt.valid_until&&now<Math.min(ttl,pin.until),"NA_FINANCE_BINDING");
    const d=doc.data;
    need(exact(d,["state","positions","orders","risk","receipt"]),fail);
    const {state:s,positions:p,orders:o,risk:r,receipt:c}=d;
    const nums="capital_inicial_usd caixa_usd caixa_reservado_usd caixa_disponivel_usd patrimonio_usd exposicao_usd resultado_nao_realizado_usd realizado_usd retorno_pct drawdown_max_pct taxas_usd pico_patrimonio_usd".split(" ");
    const num=x=>Number.isFinite(numeric(x));
    need(exact(s,["versao","referencia_utc","estado_dados",...nums])&&s.versao===3&&
      ["ATUALIZADO","COBERTURA INCOMPLETA"].includes(s.estado_dados)&&ts(s.referencia_utc)<=a.cut&&
      (s.estado_dados!=="ATUALIZADO"||ts(s.referencia_utc)===a.cut-a.cut%60)&&nums.every(k=>num(s[k])),fail);
    const markets=["BITSTAMP:BTCUSD","BINANCE:ETHUSDT","BINANCE:PENDLEUSDT","BINANCE:FETUSDT"];
    const position="exposicao_usd resultado_nao_realizado_usd risco_ate_stop_usd".split(" ");
    need(obj(p)&&keys(p).every(k=>markets.includes(k)&&exact(p[k],position)&&
      position.every(f=>num(p[k][f]))),fail);
    const orderFields=["estado","reserva_usd",...(doc.version>=2?["market","expires_utc","fee_pct","slippage_bps"]:[])];
    need(Array.isArray(o)&&o.length<=128&&o.every(x=>exact(x,orderFields)&&
      ["PENDENTE","EXECUTADA","RECUSADA","EXPIRADA","INVALIDADA","CANCELADA"].includes(x.estado)&&
      num(x.reserva_usd)&&numeric(x.reserva_usd)>=0&&(x.estado==="PENDENTE"||numeric(x.reserva_usd)===0)),fail);
    if(doc.version>=2)need(o.every(x=>markets.includes(x.market)&&
      (x.estado==="PENDENTE"?ts(x.expires_utc)%60===0&&ts(x.expires_utc)>ts(s.referencia_utc)&&
        num(x.fee_pct)&&numeric(x.fee_pct)>=0&&numeric(x.fee_pct)<100&&
        num(x.slippage_bps)&&numeric(x.slippage_bps)>=0&&numeric(x.slippage_bps)<1000:
        x.expires_utc===null&&x.fee_pct===null&&x.slippage_bps===null)),fail);
    const risk="risco_aberto_usd risco_reservado_usd risco_agregado_usd risco_agregado_pct limite_individual_pct limite_agregado_pct".split(" ");
    need(exact(r,risk)&&risk.every(k=>r[k]===null?k==="risco_agregado_pct"&&numeric(s.patrimonio_usd)<=0:
      num(r[k])&&numeric(r[k])>=0),fail);
    need(exact(c,"estado commit snapshot provas_estado comentarios_count alerta_capacidade temporal".split(" "))&&
      c.estado==="CONFIRMADO"&&c.commit===a.portfolio_head&&c.snapshot===pin.pre&&
      ["OK","DEGRADED","BLOCKED"].includes(c.provas_estado)&&integer(c.comentarios_count)&&
      c.comentarios_count>=0&&c.comentarios_count<=300&&c.alerta_capacidade===(c.comentarios_count>=250)&&
      exact(c.temporal,["state"])&&["VERIFICADO","DEGRADADO","BLOQUEADO"].includes(c.temporal.state),fail);
    if(doc.version===3){
      financeGeometry(doc.geometry,d,a);
      const policy={base:"84dae079926ecba2196f6e40ec86a848e3978faae9a9520c9267fe754fb5c859",
        version:3,evidence:doc.geometry.evidence,from_s:doc.geometry.from_s,
        purpose:"TRADER_PESSOAL_NAO_COMERCIAL",retention:"GIT_PRIVADO_HISTORICO",markets,periods:["4h","1h","15m","30m"],reuse:false};
      need(doc.policy_sha256===digest(canon(policy)),"NA_FINANCE_POLICY");
    }
    return {state:"PASS_FIXTURE_TRANSPORT",authorization_operational:false,valid_until:Math.min(ttl,pin.until),
      ...(doc.version===3?{geometry:JSON.parse(canon(doc.geometry))}:{}),
      measurement:pin.measurement,projection_version:doc.version,data:d,A_prime:"NA_INDEPENDENT_STATE_COMPARISON_REQUIRED",
      A1:"NA_ZIP_BYTES",A3:"NA_CONTEMPORANEOUS",B:"NA_MOTOR_INPUTS",C:"NA_ANALYTICAL_EQUIVALENCE",D:"NA_HOST_INDEPENDENTE"};
  }
  // Caller supplies anchors independently of producer and trusted connector metadata.
  async function verify({anchor,meta,now,labels,f5Labels:requestedF5=[],readBlob,fixture=false,seenRuns,readBudget=null,financePin=null,financeOfficial=null}){
    let a=anchor.identity;identity(a,fixture);need(validMeasure(anchor.manifest,128*K)&&anchor.manifest.sha256===a.manifest_sha256,"MANIFEST_ANCHOR");need(clock(now)&&a.cut<=now&&now<Math.min(a.expires_at,a.cut+DAY),"EXPIRED");
    need(hex(anchor.engineTree,40)&&hex(anchor.workflowHash)&&hex(anchor.launcherHash)&&typeof anchor.policyRaw==="string"&&anchor.provenance==="INDEPENDENT_PIN"&&anchor.latestRunId===a.run_id,"ANCHOR");
    // Proof of the run selection/current cursor is supplied by the independently authenticated caller.
    need(Array.isArray(seenRuns)&&seenRuns.every(positive)&&!seenRuns.some(r=>r>=a.run_id),"REPLAY");
    const {repo,ref,commit,tree}=meta;need(repo.full_name===REPO&&repo.private===true&&positive(repo.id)&&ref.ref==="refs/heads/"+REF&&hex(ref.object.sha,40)&&ref.object.type==="commit"&&commit.sha===ref.object.sha&&hex(commit.commit.tree.sha,40)&&tree.sha===commit.commit.tree.sha&&tree.truncated===false&&Array.isArray(tree.tree)&&tree.tree.length<=2048,"GIT");
    const financePath="financeiro_seletivo.json";
    let base=[],ext=[],financial=[],all=new Map();for(let e of tree.tree){need(obj(e)&&typeof e.path==="string","TREE");let isF5=e.path==="f5"||e.path.startsWith("f5/");if(isF5)ext.push(e);else if(e.path===financePath)financial.push(e);else base.push(e);if(all.has(e.path))need(isF5,"TREE_DUP");else all.set(e.path,e)}
    const official=artifacts(a,meta,now),baseArts=Object.fromEntries(keys(official).filter(k=>k!=="fase5-privado").map(k=>[k,official[k]]));
    let g=policy(anchor.policyRaw,a),cache=new Map(),reads=[],total=0;
    if(readBudget!==null)need(exact(readBudget,["calls","bytes","coreLabels"])&&Array.isArray(readBudget.coreLabels)&&readBudget.coreLabels.length<=20&&new Set(readBudget.coreLabels).size===readBudget.coreLabels.length&&readBudget.coreLabels.every(l=>labels.includes(l))&&integer(readBudget.calls)&&readBudget.calls>=3&&readBudget.calls<=26&&integer(readBudget.bytes)&&readBudget.bytes>0&&readBudget.bytes<=MAX&&a.mode==="FULL"&&g.version===3,"INTEGRAL_BUDGET");
    // Whole-section admission against the verified inventory, not producer opinion.
    function admit(paths){if(!readBudget)return true;let pending=[...new Set(paths)].filter(p=>!cache.has(p));return reads.length+pending.length<=readBudget.calls&&total+pending.reduce((n,p)=>{let e=all.get(p);need(e?.type==="blob"&&positive(e.size),"ADMISSION_PATH");return n+e.size},0)<=readBudget.bytes}
    
    async function read(path,m){let e=all.get(path);need(e&&e.type==="blob"&&e.mode==="100644"&&positive(e.size)&&e.size<=cap(path)&&hex(e.sha,40),"BLOB_PATH");if(m)need(validMeasure(m,cap(path))&&m.bytes===e.size,"MEASURE");if(!cache.has(path)){need(admit([path]),"INTEGRAL_READ_BUDGET");let b=await readBlob(commit.sha,path);need(b&&b.commit===commit.sha&&b.path===path&&b.oid===e.sha&&typeof b.raw==="string"&&b.raw.length<=cap(path),"BLOB_RESPONSE");let got=measure(b.raw);need(got.bytes===e.size&&oid(b.raw)===e.sha,"BLOB_HASH");cache.set(path,{raw:b.raw,m:got});reads.push(path);total+=got.bytes;need(total<=MAX,"READ_CAP")}let b=cache.get(path);if(m)need(eq(b.m,m),"SHA256");return b.raw}
    let rr=await read("recibo_transporte.json"),r=parse(rr,8192),v=r.version;need([1,2].includes(v)&&exact(r,["version","status","identity","index","overview","artifacts","valid_until",...(v===2?["fase5"]:[])])&&r.status==="PROVISORIO"&&eq(r.identity,a)&&eq(r.artifacts,baseArts)&&clock(r.valid_until)&&now<r.valid_until,"RECEIPT");
    let ir=await read("index.json",r.index),d=parse(ir,2*M);need(exact(d,["version","identity","scope","authorization_operational","producer_status","valid_until","legacy_manifest","coverage","context","modules","sections","files","limitations","overview"])&&eq(r.overview,d.overview)&&validMeasure(d.overview,128*K)&&d.version===g.version&&d.scope===a.scope&&eq(d.identity,a)&&d.authorization_operational===false&&d.producer_status==="PROVISORIO"&&clock(d.valid_until)&&now<d.valid_until&&d.valid_until<=Math.min(a.expires_at,a.cut+DAY)&&r.valid_until===Math.min(d.valid_until,...Object.values(baseArts).map(x=>x.expires))&&eq(d.legacy_manifest,anchor.manifest)&&obj(d.files),"INDEX");
    let extended=g.version!==1,cat=catalog(a.mode,g.version);need(exact(d.sections,keys(cat)),"CATALOG");if(a.mode==="PULSE")need(d.context.estado==="REFERENCIA_FULL"&&d.valid_until<=Math.min(ts(d.context.expira_em_utc),ts(d.context.artefato_origem.expira_em_utc)),"PULSE_CONTEXT");
    let sizes={"recibo_transporte.json":utf8(rr).length,"index.json":utf8(ir).length,"overview.json":d.overview.bytes};
    for(let p of keys(d.files)){need(/^parts\/[0-9]{5}\.json$/.test(p)&&validMeasure(d.files[p],128*K),"INDEX_PATH");sizes[p]=d.files[p].bytes}
    let baseBytes=inventory(base,sizes,new Set(keys(d.files).length?["parts"]:[]));need(v===2||ext.length===0,"V1_EXTRA");
    if(financial.length){let size=financial[0].size;need(positive(size)&&size<=16*K&&baseBytes+size<=MAX&&keys(sizes).length<512,"FINANCE_INVENTORY");inventory(financial,{[financePath]:size},new Set());baseBytes+=size;}
    let over=parse(await read("overview.json",r.overview),128*K);need(exact(over,["version","identity","producer_status","authorization_operational","valid_until","coverage","context","detailed_index","page_pattern","families","limitations"])&&eq(over.coverage,d.coverage)&&eq(over.context,d.context)&&eq(over.limitations,d.limitations)&&eq(over.identity,a)&&over.version===g.version&&over.authorization_operational===false&&over.producer_status==="PROVISORIO"&&over.valid_until===d.valid_until&&over.detailed_index==="index.json"&&over.page_pattern==="parts/NNNNN.json","OVERVIEW");
    let finance={state:"NA",reason:financeOfficial?"NA_FINANCE_BUDGET_OR_PATH":"NA_FINANCE_NOT_REQUESTED"};
    if(financePin!==null&&fixture){
      try{
        need(financial.length===1&&admit([financePath]),"NA_FINANCE_BUDGET_OR_PATH");
        need(exact(financePin,["view","oid","measurement","policy_sha256","member","manifest","pre","ref","until"])&&
          financePin.view===commit.sha&&financePin.oid===financial[0].sha&&validMeasure(financePin.measurement,16*K)&&
          financePin.ref===a.portfolio_head&&hex(financePin.pre,40)&&clock(financePin.until)&&now<financePin.until,
          "NA_FINANCE_PIN");
        const raw=await read(financePath,financePin.measurement);
        finance=financeProjection(raw,financePin,a,r,anchor,now);
      }catch(e){const msg=String(e).replace(/^Error: /,"");if(/^HOST_|^INTEGRAL_|^NATIVE_/.test(msg))throw e;finance={state:"NA",reason:/^[A-Z0-9_]+$/.test(msg)?msg:"NA_FINANCE_INVALID"};}
    }
    need(Array.isArray(labels)&&new Set(labels).size===labels.length&&labels.every(l=>own(cat,l)),"LABELS");let out=Object.create(null),pages=new Map(),sectionLimits=Object.create(null);
    const reserveFinance=financeOfficial&&financial.length===1?[financePath]:[];
    const reservedF5=readBudget&&v===2&&anchor.f5?["f5/index.json",...requestedF5.map(l=>l==="quality"?"f5/quality.json":seriesPath(fLabels.indexOf(l)))].filter(p=>{let e=all.get(p);return e?.type==="blob"&&e.mode==="100644"&&positive(e.size)&&e.size<=cap(p)&&hex(e.sha,40)}):[];
    for(let label of labels){let row=d.sections[label],p=cat[label];need(row.source===p[0]&&eq(row.path,p.slice(1)),"SECTION_ID");if(row.state==="NA"){need(exact(row,["source","path","state","reason"])&&["NA_NAO_DISPONIVEL","NA_SQLITE_INVALIDO","NA_EXPIRADO","NA_DIREITO_PENDENTE","NA_LIMITE",...(extended?["NA_VALIDACAO"]:[])].includes(row.reason),"NA");out[label]=na(row.reason);continue}need(exact(row,["source","path","state","reason","origin_cut","valid_until","reused","projection","value","parts",...(extended?["grant_paths","limited"]:[])])&&row.reason===null&&row.state==="DISPONIVEL"&&clock(row.valid_until)&&clock(row.origin_cut),"SECTION_STATE");if(!extended&&now>=row.valid_until){out[label]=na("NA_EXPIRADO");continue} // No broader base authorization than DEC271 A2.
      if(!extended&&(a.mode!=="FULL"||!(p[0]==="radar.json"&&(label==="report/cobertura"||p.length===5&&p[1]==="mercados"&&p[3]==="periodos")))){out[label]=na("NA_ESCOPO_DIAGNOSTICO");continue}
      need(row.origin_cut===a.cut&&row.reused===false&&row.valid_until<=d.valid_until&&["INTEGRAL","PARCIAL"].includes(row.projection)&&Array.isArray(row.parts)&&row.parts.length>0&&validMeasure(row.value,32*M),"SECTION_LINEAGE");
      if(extended){
        need(typeof row.limited==="boolean"&&Array.isArray(row.grant_paths)&&row.grant_paths.length>0&&row.grant_paths.length<=g.size&&row.grant_paths.every(p=>Array.isArray(p)&&p.every(k=>typeof k==="string")),"ANALYTIC_CLAIMS");
        if(row.limited)sectionLimits[label]="NA_LIMITE";
        let claimed=row.grant_paths,grants=claimed.map(rel=>{let key=[...p,...rel];return analytics.hasDerived(key)&&!p.includes("sinais_derivados")?undefined:g.get(grantKey(key))});
        if(!claimed.every((rel,i)=>!i||analytics.pathCmp(claimed[i-1],rel)<0)||!grants.every(r=>active(r,a.cut,a.cut))||row.valid_until!==Math.min(d.valid_until,...grants.map(r=>r.until_s))){out[label]=na("NA_VALIDACAO");continue}
        if(!grants.some(r=>active(r,a.cut,now))){out[label]=na("NA_EXPIRADO");continue}
      }
      if(readBudget){
        need(row.parts.every(part=>exact(part,["file","item","path"])&&own(d.files,part.file)&&integer(part.item)&&part.item>=0&&Array.isArray(part.path)),"PART");
        if(!admit([...row.parts.map(p=>p.file),...(readBudget.coreLabels.includes(label)?[]:[...reservedF5,...reserveFinance])])){out[label]=na("NA_HOST_BUDGET");continue}
      }
      let fragments=[],seen=new Set();for(let part of row.parts){need(exact(part,["file","item","path"])&&own(d.files,part.file)&&integer(part.item)&&part.item>=0&&Array.isArray(part.path),"PART");let id=part.file+":"+part.item;need(!seen.has(id),"PART_DUP");seen.add(id);if(!pages.has(part.file)){let q=parse(await read(part.file,d.files[part.file]),128*K);need(exact(q,["items"])&&Array.isArray(q.items),"PAGE");pages.set(part.file,q.items)}let o=pages.get(part.file)[part.item];need(exact(o,["section","path","value"])&&o.section===label&&eq(o.path,part.path),"ITEM");fragments.push([o.path,o.value])}let value=restored(fragments);need(eq(measure(canon(value)),row.value),"RECONSTRUCT");
      if(extended){
        let original=analytics.project(value,p,g,a.cut,a.cut);
        if(!original||!eq(original.paths,row.grant_paths)||!eq(original.value,value)){out[label]=na("NA_VALIDACAO");continue}
        let current=analytics.project(value,p,g,a.cut,now);
        if(!current){out[label]=na("NA_EXPIRADO");continue}
        let changed=!eq(current.value,value),deadline=Math.min(r.valid_until,changed?current.until:row.valid_until);
        if(now>=deadline){out[label]=na("NA_EXPIRADO");continue}
        need(deadline<=current.until,"LEAF_EXPIRY");
        out[label]={state:"DISPONIVEL",data:current.value,origin_cut:row.origin_cut,valid_until:deadline,projection:changed?"PARCIAL":row.projection,reused:false};continue
      }
      let deadlines=[];function walk(x,path){if(obj(x)){need(keys(x).length>0,"EMPTY_SUBTREE");for(let k of keys(x))walk(x[k],[...path,k]);return}need(!Array.isArray(x),"LEAF_COMPOUND");let grant=g.get(grantKey(path));need(active(grant,a.cut,now),"LEAF_GRANT");leaf(path,x,a.cut);deadlines.push(grant.until_s)}walk(value,p);need(deadlines.length&&row.valid_until<=Math.min(...deadlines),"LEAF_EXPIRY");out[label]={state:"DISPONIVEL",data:value,origin_cut:row.origin_cut,valid_until:row.valid_until,projection:row.projection,reused:false}}
    let f5=na("NA_NAO_COLETADO");if(v===2){try{f5=await extension({a,anchor,receipt:r,official:{...official,...artifacts(a,meta,now,true)},now,read,entries:ext,baseBytes,baseCount:keys(sizes).length,labels:requestedF5,admit:readBudget?paths=>admit([...paths,...reserveFinance]):null})}catch(e){if(readBudget&&/HOST_|INTEGRAL_READ_BUDGET/.test(String(e)))throw e;f5=na("NA_VINCULO_INVALIDO")}}
    // Real diagnostic is after analysis, so it cannot displace an admitted analytical page.
    if(!fixture&&financeOfficial&&financial.length===1&&admit([financePath])){
      try{
        const raw=await read(financePath);
        const external={policy_sha256:financeOfficial.policy_sha256,member:financeOfficial.member,
          manifest:financeOfficial.manifest,pre:financeOfficial.pre,until:r.valid_until,measurement:measure(raw)};
        const diagnostic=financeProjection(raw,external,a,r,anchor,now);
        finance={...diagnostic,state:"PASS_OFFICIAL_TRANSPORT",source:a,release:{workflow_sha256:anchor.workflowHash,launcher_sha256:anchor.launcherHash},subject:{view:commit.sha,view_tree:tree.sha,index:r.index,
          oid:financial[0].sha,measurement:measure(raw),pre:financeOfficial.pre,post:a.portfolio_head,
          member:financeOfficial.member,manifest:financeOfficial.manifest,artifact:baseArts["radar-privado"]}};
      }catch(e){
        if(/HOST_|INTEGRAL_|NATIVE_/.test(String(e)))throw e;
        finance={state:"NA",reason:String(e)==="Error: NA_FINANCE_GEOMETRY"?"NA_FINANCE_GEOMETRY":"NA_FINANCE_INVALID"};
      }
    }
    let {valid_until:f5ValidUntil=null,...f5Sections}=f5;
    function output(x){if(x instanceof Float)return x.n;if(Array.isArray(x))return x.map(output);if(obj(x))return Object.fromEntries(keys(x).map(k=>[k,output(x[k])]));return x}return output({state:"DIAGNOSTICO",authorization_operational:false,v3:"NA_VERIFICACAO_INDEPENDENTE",zip:"NA_BYTES_ZIP_NAO_LIDOS",valid_until:r.valid_until,run_id:a.run_id,commit:commit.sha,...(readBudget?{integral_identity:a,analytical_profile:g.version,selection_budget:{calls:readBudget.calls,bytes:readBudget.bytes,used_calls:reads.length,used_bytes:total}}:{}),sections:out,...(extended?{section_limits:sectionLimits}:{}),fase5:f5Sections,f5_valid_until:f5ValidUntil,...(financePin===null&&financeOfficial===null?{}:{finance}),reads,bytes:total})
  }
  // A connector is deliberately injected. No credentials, network or writes here.
  return {verify,financeTemporal,analyticPaths:()=>analytics.paths(),derivedPaths:()=>analytics.derivedPaths(),priorAnalyticPaths:()=>analytics.priorPaths(),baselinePaths:()=>analytics.baseline(),analyticShape:p=>analytics.describe(p),validateAnalytic:(p,raw,cut)=>{need(analytics.has(p)||analytics.hasDerived(p),"ANALYTIC_PATH");analytics.check(p,parse(raw,2*M).value,cut);return true},utf8,hash,digest,oid,measure,parse,canon,catalog,restored,floatRepr,identity,artifacts,inventory,series,fLabels,seriesPath,f5Identity,boundary,constants:{REPO,WF,REF},selfCheck:()=>digest("abc")==="ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"&&hash(utf8("abc"),true)==="a9993e364706816aba3e25717850c26c9cd0d89d"};
}
