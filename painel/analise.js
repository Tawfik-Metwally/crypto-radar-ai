// Roda o motor da tela (index.html) sem navegador e devolve a análise completa em texto, para a foto da IA. Só lê dados públicos. Uso: node analise.js
const fs = require('fs'), path = require('path'), vm = require('vm');
const PARTES = [['prox', 'Desenho agora'], ['rs', 'Resumo da tela'], ['cic', 'Já fez fundo, desde 2010'], ['usd', 'USDT.D do mensal ao diário'], ['uma', 'Preço, posições e fora do gráfico'], ['td', 'Mensal, semanal, diário e 4 horas'], ['maior', 'Queda maior e zonas abertas'], ['des', 'Cenário e desenho'], ['caminhos', 'Chances dos três caminhos']];
const limpa = h => String(h).replace(/<svg[\s\S]*?<\/svg>/g, '').replace(/<\/(td|th|dt|dd|h3|span|b)>/g, ' ').replace(/<\/?(p|div|tr|table|br|dl)[^>]*>/g, '\n').replace(/<[^>]+>/g, '').replace(/&amp;/g, '&').replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/[ \t]+/g, ' ').replace(/ ([.,])/g, '$1').replace(/\s*\n\s*/g, '\n').trim();
async function analise({ espera = 45000, arquivo = 'index.html', rede = fetch } = {}) {
  const html = fs.readFileSync(path.join(__dirname, arquivo), 'utf8'), ids = new Set([...html.matchAll(/ id="([\w-]+)"/g)].map(x => x[1])), el = {}, erros = [];
  const novo = () => ({ innerHTML: '', textContent: '', value: '', style: {}, dataset: {}, hidden: false, open: false, clientHeight: 0, firstChild: {}, addEventListener() { }, setAttribute() { }, append() { }, remove() { } });
  const document = { getElementById: i => ids.has(i) ? el[i] ||= novo() : null, querySelector: () => novo(), querySelectorAll: () => [], createElement: novo, documentElement: novo(), head: novo(), title: '' };
  const x = vm.createContext({ document, fetch: rede, AbortSignal, setTimeout, URL, console: { log() { }, error: (...a) => erros.push(a.map(v => v?.message || String(v)).join(' ').slice(0, 150)) }, setInterval() { }, localStorage: {} }); x.window = x;
  for (const f of ['dados/ultima.js', 'leituras.js']) try { vm.runInContext(fs.readFileSync(path.join(__dirname, f), 'utf8'), x); } catch { }
  for (const [, c] of html.matchAll(/<script>([\s\S]*?)<\/script>/g)) vm.runInContext(c, x);
  const fim = Date.now() + espera; while (Date.now() < fim && !vm.runInContext('!!(E&&MES&&SEM&&DM&&("lsr" in XT))', x)) await new Promise(r => setTimeout(r, 300));
  if (!vm.runInContext('!!E', x)) throw Error('sem preço'); vm.runInContext('tela()', x); await new Promise(r => setTimeout(r, 50));
  const cam = vm.runInContext("E.e.o&&E.e.m.e===3?legCaminhos():''", x), R = {}; for (const [i, t] of PARTES) { const v = limpa(i === 'caminhos' ? cam : el[i]?.innerHTML || ''); if (v) R[t] = v; }
  if (erros.length) R.erros = [...new Set(erros)].slice(0, 5); return R;
}
module.exports = { analise }; if (require.main === module) analise().then(r => { console.log(JSON.stringify(r, null, 1)); process.exit(0); }, e => { console.error('FALHOU', e.message); process.exit(1); });
