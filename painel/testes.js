// node --test painel/testes.js. Só dados inventados, sem rede.
const test = require('node:test'), assert = require('node:assert'), fs = require('fs'), path = require('path'), c = require('./calc.js'), T = JSON.parse(fs.readFileSync(path.join(__dirname, 'tabelas.json'), 'utf8'));
const H4 = 144e5, T0 = Date.UTC(2025, 0, 1), perto = (a, b) => assert.ok(Math.abs(a - b) < 1e-9, `${a} e ${b}`);
const velas = P => P.map((p, i) => ({ t: T0 + i * H4, f: T0 + (i + 1) * H4 - 1, o: i ? P[i - 1] : p, c: p }));

test('index.html e demo.html estão montados com o código atual', () => { for (const [f, s] of Object.entries(require('./montar.js').monta())) assert.strictEqual(fs.readFileSync(path.join(__dirname, f), 'utf8').replace(/\r\n/g, '\n'), s, f); });
test('demonstração monta a análise completa sem rede e sem número quebrado', async () => {
  const r = await require('./analise.js').analise({ arquivo: 'demo.html', espera: 8000, rede: () => Promise.reject(Error('sem rede')) }), t = JSON.stringify(r);
  assert.strictEqual(Object.keys(r).length, 9); assert.ok(!r.erros); assert.ok(!/NaN|undefined|Infinity|null/.test(t)); assert.match(r['Resumo da tela'], /Já fez fundo\?/); assert.match(r['USDT.D do mensal ao diário'], /Semanal/);
});
test('chance soma 1, é espelhada e avisa nível longe', () => {
  const s = .03, a = c.chance(T, 100, 100 * Math.exp(.06), 100 * Math.exp(-.06), s); perto(a.sobe + a.cai + a.nenhum, 1); perto(a.sobe, a.cai); assert.strictEqual(a.longe, false);
  assert.strictEqual(c.chance(T, 100, 100 * Math.exp(.15), 95, s).longe, true);
});
test('chance não dá número para nível já alcançado, perto demais ou fora da tabela', () => {
  assert.deepStrictEqual([[99, 90], [110, 101], [1000, 90], [100.1, 95]].map(([u, d]) => c.chance(T, 100, u, d, .03).motivo), ['cima', 'baixo', 'longe', 'perto']);
});
test('regra dos ETFs só compra depois que a coleta viu o número', () => {
  const Q = velas([...Array(30)].map((_, i) => 100 + i)), dias = ['2024-12-24', '2024-12-26', '2024-12-27', '2024-12-30', '2024-12-31'].map(d => [d, 1]), cedo = c.observa(dias, Q, [], T0);
  dias[4] = ['2024-12-31', 1, new Date(T0 + 10 * H4 + 1).toISOString()]; const tarde = c.observa(dias, Q, [], T0);
  perto(cedo.etf.e, .9985 * 129 / Q[3].o); perto(tarde.etf.e, .9985 * 129 / Q[11].o); perto(tarde.segurar.e, .9985 * 129 / 100);
});
test('salto entre o fechamento e a abertura seguinte entra na conta', () => { const Q = velas([100, 100, 100]); Q[1].o = 110; Q[1].c = 110; Q[2].o = 110; Q[2].c = 110; perto(c.observa([], Q, [], T0).segurar.e, .9985 * 1.1); });
test('arrancada fica em caixa sem sinal, compra 3 moedas com sinal e não olha o futuro', () => {
  const n = 420, P = [...Array(n)].map((_, i) => 100 * Math.exp(i < 360 ? -.0002 * i + .002 * Math.sin(i) : -.072 + .006 * (i - 360) + .002 * Math.sin(i))), M = { BTC: velas(P) }; for (const [k, m] of ['A', 'B', 'C', 'D'].entries()) M[m] = velas(P.map((p, i) => p * Math.exp(.0001 * k * i)));
  const desde = T0 + 300 * H4, parada = c.arrancada(M.BTC.slice(0, 361), Object.fromEntries(Object.entries(M).map(([k, v]) => [k, v.slice(0, 361)])), desde), cheia = c.arrancada(M.BTC, M, desde);
  assert.strictEqual(parada.e, 1); assert.strictEqual(parada.trocas, 0); assert.strictEqual(cheia.moedas.length, 3); assert.ok(cheia.moedas.reduce((a, x) => a + x[1], 0) <= 1 + 1e-9 && cheia.e > 1);
  const corte = v => v.slice(0, 390), igual = c.arrancada(corte(M.BTC), Object.fromEntries(Object.entries(M).map(([k, v]) => [k, corte(v)])), desde), mexe = v => corte(v).map((x, i) => i === 389 ? { ...x, c: x.c * 3 } : x), outra = c.arrancada(mexe(M.BTC), Object.fromEntries(Object.entries(M).map(([k, v]) => [k, mexe(v)])), desde);
  assert.strictEqual(igual.trocas, outra.trocas); assert.deepStrictEqual(igual.moedas.map(x => x[0]), outra.moedas.map(x => x[0]));
});
