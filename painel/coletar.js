// Coletor leve do painel. Só dados públicos, sem chave, sem ordem. Uso: node coletar.js
// Cada execução acrescenta uma linha em dados/AAAA-MM.jsonl e sai. O que tem histórico curto na origem é pedido com folga para cobrir o PC desligado.
const fs = require('fs'), path = require('path');
const MOEDAS = ['BTC', 'ETH', 'AVAX', 'UNI', 'AR', 'RENDER', 'POL', 'PENDLE', 'FET'], DIR = path.join(__dirname, 'dados'), EST = path.join(DIR, 'estado.json');
const N = Number, falhas = {}, inicio = Date.now();
async function pega(u, texto) { const r = await fetch(u, { signal: AbortSignal.timeout(15000), headers: { 'User-Agent': 'painel-btc' } }); if (!r.ok) throw Error('HTTP ' + r.status); return texto ? r.text() : r.json(); }
async function tenta(nome, f) { try { return await f(); } catch (e) { falhas[nome] = String(e.message || e).slice(0, 80); return null; } }
const limpa = s => s.replace(/<!\[CDATA\[|\]\]>/g, '').replace(/<[^>]+>/g, '').replace(/&amp;/g, '&').replace(/&#0?39;|&apos;|&#8217;/g, "'").replace(/&quot;/g, '"').trim();

async function moeda(m, est) {
  const s = m + 'USDT', F = 'https://fapi.binance.com', desde = est.razoes?.[m] || 0, horas = Math.min(500, Math.max(3, Math.ceil((inicio - desde) / 36e5) + 1));
  const [livro, oi, gl, tp, tk, pr] = await Promise.all([
    tenta(m + ' livro', () => pega(`https://data-api.binance.vision/api/v3/depth?symbol=${s}&limit=${m === 'BTC' ? 5000 : 1000}`)),
    ...['openInterestHist', 'globalLongShortAccountRatio', 'topLongShortPositionRatio', 'takerlongshortRatio'].map(k => tenta(m + ' ' + k, () => pega(`${F}/futures/data/${k}?symbol=${s}&period=1h&limit=${horas}`))),
    tenta(m + ' funding', () => pega(`${F}/fapi/v1/premiumIndex?symbol=${s}`))]);
  const o = {};
  if (livro?.bids?.length && livro.asks?.length) {
    const b0 = N(livro.bids[0][0]), a0 = N(livro.asks[0][0]), mid = (b0 + a0) / 2, soma = (L, f) => Math.round(L.reduce((t, [p, q]) => Math.abs(N(p) / mid - 1) <= f ? t + p * q : t, 0));
    o.preco = mid; o.livro = { compra: [.001, .0025, .005, .01].map(f => soma(livro.bids, f)), venda: [.001, .0025, .005, .01].map(f => soma(livro.asks, f)), alcance: [1 - N(livro.bids.at(-1)[0]) / mid, N(livro.asks.at(-1)[0]) / mid - 1].map(x => +x.toFixed(4)) };
  }
  const H = {}; const poe = (L, k, f) => (L || []).forEach(x => { if (N(x.timestamp) > desde) (H[x.timestamp] ||= {})[k] = f(x); });
  poe(oi, 'oi', x => Math.round(N(x.sumOpenInterestValue))); poe(oi, 'oiq', x => N(x.sumOpenInterest)); poe(gl, 'massa', x => N(x.longShortRatio)); poe(tp, 'grandes', x => N(x.longShortRatio)); poe(tk, 'agressao', x => N(x.buySellRatio));
  o.horas = H; if (pr) o.funding = N(pr.lastFundingRate), o.premio = +(N(pr.markPrice) / N(pr.indexPrice) - 1).toFixed(6);
  const c = Object.entries(H).filter(([, v]) => ['oi', 'massa', 'grandes', 'agressao'].every(k => k in v)).map(([t]) => N(t)); if (c.length) (est.razoes ||= {})[m] = Math.max(...c);
  return o;
}

async function liquidacoes(m, est) {
  // OKX, contratos perpétuos. Volta no tempo até o último registro salvo.
  const u = `https://www.okx.com/api/v5/public/liquidation-orders?instType=SWAP&uly=${m}-USDT&state=filled&limit=100`, desde = est.liq?.[m] || inicio - 864e5, R = []; let after = '';
  for (let p = 0; p < 60; p++) {
    const j = await pega(u + (after && `&after=${after}`)); if (j.code !== '0') throw Error(j.msg || j.code);
    const d = (j.data || []).flatMap(x => x.details || []).map(x => [N(x.ts), x.posSide || (x.side === 'sell' ? 'long' : 'short'), N(x.bkPx), N(x.sz)]); if (!d.length) break;
    R.push(...d.filter(x => x[0] > desde)); const mi = Math.min(...d.map(x => x[0])); if (mi <= desde || String(mi) === after) break; after = String(mi); if (p === 59) falhas[m + ' liquidações'] = 'histórico cortado em 60 páginas'; await new Promise(r => setTimeout(r, 120));
  }
  if (R.length) (est.liq ||= {})[m] = Math.max(...R.map(x => x[0])); return R.sort((a, b) => a[0] - b[0]);
}

async function noticias(est) {
  const visto = new Set(est.noticias || []), R = [];
  for (const [fonte, u] of [['CoinDesk', 'https://www.coindesk.com/arc/outboundfeeds/rss/'], ['Cointelegraph', 'https://cointelegraph.com/rss']]) {
    const x = await tenta('notícias ' + fonte, () => pega(u, true)); if (!x) continue;
    for (const [, i] of x.matchAll(/<item[\s>]([\s\S]*?)<\/item>/g)) { const g = t => limpa((i.match(new RegExp(`<${t}[^>]*>([\\s\\S]*?)</${t}>`)) || [])[1] || ''), titulo = g('title').slice(0, 240), link = g('link').split('?')[0]; if (titulo && !visto.has(link)) { visto.add(link); R.push({ fonte, titulo, data: g('pubDate'), link }); } }
  }
  est.noticias = [...visto].slice(-600); return R;
}

// ETF de BTC, juros e dólar, um valor por dia. Guarda em dados/macro.json quando cada valor foi visto pela primeira vez ("historico" na primeira busca) e as revisões, para estudo futuro sem olhar adiante.
// etf_regra usa o primeiro valor visto, sem as revisões posteriores, e a hora em que foi visto
const resumoMacro = () => { try { const M = JSON.parse(fs.readFileSync(path.join(DIR, 'macro.json'), 'utf8')); return { ...Object.fromEntries(Object.entries(M).map(([k, S]) => [k, Object.keys(S).sort().slice(k === 'cesta' ? -1500 : k === 'onchain' ? -125 : -10).map(d => [d, ...S[d].v])])), etf_regra: Object.keys(M.etf || {}).filter(d => d >= '2026-12-10').sort().map(d => [d, (M.etf[d].v0 || M.etf[d].v)[0], ...(M.etf[d].visto === 'historico' ? [] : [M.etf[d].visto])]) }; } catch { return null; } };
async function macro() {
  const arq = path.join(DIR, 'macro.json'), M = fs.existsSync(arq) ? JSON.parse(fs.readFileSync(arq, 'utf8')) : {}, novo = {}, ano = new Date(inicio).getUTCFullYear(), iso = t => new Date(t).toISOString().slice(0, 10), num = x => x == null || x === '' || !Number.isFinite(N(x)) ? null : N(x);
  const poe = (k, L) => { const v1 = !M[k], S = M[k] ||= {}; for (const [d, v] of L) { if (!/^\d{4}-\d\d-\d\d$/.test(d) || v.some(x => x === null)) continue; const a = S[d]; if (a && a.v.join() === v.join()) continue; S[d] = a ? { ...a, v0: a.v0 || a.v, v, revisado: L0 } : { v, visto: v1 ? 'historico' : L0 }; if (!v1) (novo[k] ||= {})[d] = v; } if (!Object.keys(S).length) delete M[k]; }, L0 = new Date(inicio).toISOString();
  const ult = k => Object.keys(M[k] || {}).sort().at(-1);
  await tenta('ETF', async () => { const T = 'https://www.tftc.io/bitcoin-etf-flows/', lista = j => { if (j.units !== 'USD') throw Error('unidade inesperada'); const L = j.recentSessions || j.days; if (!L?.length) throw Error('sem pregões'); return L.map(x => [x.date, [num(x.netFlowUsd)]]); }; let L = lista(await pega(T + 'latest.json')); if (!ult('etf') || L.every(x => x[0] > ult('etf'))) L = lista(await pega(T + 'data.json')); poe('etf', L); });
  await tenta('juros', async () => { const anos = !ult('juros') ? Array.from({ length: ano - 2023 }, (_, i) => 2024 + i) : new Date(inicio).getUTCMonth() ? [ano] : [ano - 1, ano]; let n = 0; for (const a of anos) { const [cab, ...R] = (await pega(`https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/${a}/all?type=daily_treasury_yield_curve&field_tdr_date_value=${a}&_format=csv`, true)).trim().split(/\r?\n/).map(x => x.replace(/"/g, '').split(',')), i2 = cab.indexOf('2 Yr'), i10 = cab.indexOf('10 Yr'); if (i2 < 0 || i10 < 0) { if (a === ano && anos.length > 1) continue; throw Error('colunas ausentes'); } n += R.length; poe('juros', R.map(x => { const [m, d, y] = x[0].split('/'); return [`${y}-${m}-${d}`, [num(x[i2]), num(x[i10])]]; })); } if (!n) throw Error('sem linhas'); });
  // Mesma fórmula e pesos do índice DXY, com o câmbio diário do Banco Central Europeu.
  await tenta('dólar', async () => { const u = ult('dolar'), de = u ? iso(Date.parse(u) - 7 * 864e5) : '2024-01-01', j = await pega(`https://api.frankfurter.dev/v1/${de}..?base=USD&symbols=EUR,JPY,GBP,CAD,SEK,CHF`), L = Object.entries(j.rates || {}); if (!L.length) throw Error('sem câmbio'); poe('dolar', L.map(([d, r]) => { const v = 50.14348112 * r.EUR ** .576 * r.JPY ** .136 * r.GBP ** .119 * r.CAD ** .091 * r.SEK ** .042 * r.CHF ** .036; return [d, [Number.isFinite(v) ? +v.toFixed(3) : null]]; })); });
  // On-chain do BTC, Coin Metrics, um valor por dia: MVRV, BTC nas corretoras, entrou menos saiu, endereços ativos e hashrate. Pede 14 dias a mais por causa das revisões.
  const CM = 'https://community-api.coinmetrics.io/v4/timeseries/asset-metrics?page_size=10000&start_time=', de = k => ult(k) ? iso(Date.parse(ult(k)) - 14 * 864e5) : '2024-01-01';
  await tenta('on-chain', async () => { const j = await pega(CM + de('onchain') + '&assets=btc&metrics=CapMVRVCur,SplyExNtv,FlowInExNtv,FlowOutExNtv,AdrActCnt,HashRate'), a = (x, c) => { const v = num(x); return v === null ? null : +v.toFixed(c); }; if (!j.data?.length) throw Error('sem dias'); poe('onchain', j.data.map(x => [x.time.slice(0, 10), [a(x.CapMVRVCur, 4), a(x.SplyExNtv, 0), num(x.FlowInExNtv) === null || num(x.FlowOutExNtv) === null ? null : Math.round(x.FlowInExNtv - x.FlowOutExNtv), a(x.AdrActCnt, 0), a(x.HashRate, 0)]])); });
  // Dominância. "dominancia" é o mercado inteiro, pelo CoinGecko, sem passado de graça: BTC, ETH e USDT em % e o total em dólar. "cesta" é a parte do BTC e do USDT só entre 10 moedas grandes, com passado, para ver a variação.
  await tenta('dominância', async () => { const g = (await pega('https://api.coingecko.com/api/v3/global')).data, p = g.market_cap_percentage; poe('dominancia', [[iso(inicio), [num(p.btc), num(p.eth), num(p.usdt), num(g.total_market_cap.usd)].map((v, i) => v === null ? null : i < 3 ? +v.toFixed(2) : Math.round(v))]]); });
  await tenta('cesta', async () => { const A = ['btc', 'eth', 'usdt', 'usdc', 'xrp', 'bnb', 'sol', 'doge', 'ada', 'trx'], X = {}; let v = CM + de('cesta') + '&metrics=CapMrktEstUSD&assets=' + A.join(); for (let p = 0; v && p < 5; p++) { const j = await pega(v); (j.data || []).forEach(x => { const c = num(x.CapMrktEstUSD); if (c > 0) (X[x.time.slice(0, 10)] ||= {})[x.asset] = c; }); v = j.next_page_url; } const L = Object.entries(X).filter(([, m]) => Object.keys(m).length === A.length); if (!L.length) throw Error('sem dias completos'); poe('cesta', L.map(([d, m]) => { const t = Object.values(m).reduce((a, b) => a + b, 0); return [d, [+(m.btc / t * 100).toFixed(3), +(m.usdt / t * 100).toFixed(3)]]; })); });
  fs.writeFileSync(arq + '.tmp', JSON.stringify(M)); fs.renameSync(arq + '.tmp', arq); return novo;
}

(async () => {
  fs.mkdirSync(DIR, { recursive: true }); let est = {}; try { est = JSON.parse(fs.readFileSync(EST, 'utf8')); } catch { }
  const L = { hora: new Date(inicio).toISOString(), moedas: {}, liquidacoes: {} };
  for (const m of MOEDAS) { L.moedas[m] = await moeda(m, est); const q = await tenta(m + ' liquidações', () => liquidacoes(m, est)); if (q) L.liquidacoes[m] = q; }
  L.noticias = await noticias(est); const fg = await tenta('medo e ganância', () => pega('https://api.alternative.me/fng/?limit=1')); if (fg) L.medo = N(fg.data[0].value);
  if (est.macroV !== 2 || inicio - (est.macro || 0) > 108e5) { const antes = Object.keys(falhas).length, n = await tenta('macro', macro); if (n) { if (Object.keys(n).length) L.macro = n; if (Object.keys(falhas).length === antes) { est.macro = inicio; est.macroV = 2; } } } // a cada 3 horas
  L.falhas = falhas;
  fs.appendFileSync(path.join(DIR, L.hora.slice(0, 7) + '.jsonl'), JSON.stringify(L) + '\n'); fs.writeFileSync(EST + '.tmp', JSON.stringify(est)); fs.renameSync(EST + '.tmp', EST);
  fs.writeFileSync(path.join(DIR, 'ultima.js'), 'window.COLETA=' + JSON.stringify({ hora: L.hora, medo: L.medo, macro: resumoMacro(), falhas: Object.keys(falhas), noticias: L.noticias.slice(0, 5).map(x => x.titulo) }).replace(/</g, '\\u003c') + ';\n');
  const m = process.memoryUsage().rss / 1048576, log = path.join(DIR, 'coleta.log'), txt = (`${L.hora} | ${((Date.now() - inicio) / 1000).toFixed(1)}s, ${Math.round(m)} MB, cpu ${(process.cpuUsage().user / 1e6 + process.cpuUsage().system / 1e6).toFixed(1)}s | horas BTC ${Object.keys(L.moedas.BTC.horas).length}, liquidações ${Object.values(L.liquidacoes).flat().length}, notícias ${L.noticias.length} | falhas ${JSON.stringify(falhas)}`);
  const ant = fs.existsSync(log) ? fs.readFileSync(log, 'utf8').trim().split('\n').slice(-999) : []; fs.writeFileSync(log, [...ant, txt].join('\n') + '\n'); console.log(txt);
})().catch(e => { try { fs.appendFileSync(path.join(DIR, 'coleta.log'), new Date().toISOString() + ' | FALHOU ' + e.message + '\n'); } catch { } console.error('FALHOU', e.message); process.exitCode = 1; });
