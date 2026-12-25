// Mercado inventado para demo.html. Preços, volumes, ETFs, juros e leitura são fictícios e saem sempre iguais. Nenhuma chamada de rede.
const AGORA = Date.UTC(2026, 11, 20, 12, 5);
window.Date = class extends Date { constructor(...a) { if (a.length) super(...a); else super(AGORA); } static now() { return AGORA; } };
(() => {
  const H = 144e5, N = 6300, fim = Math.floor(AGORA / H) * H, t0 = fim - (N - 1) * H;
  const sorte = s => () => { s = s + 0x6D2B79F5 | 0; let t = Math.imul(s ^ s >>> 15, 1 | s); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; };
  const normal = f => Math.sqrt(-2 * Math.log(1 - f())) * Math.cos(2 * Math.PI * f());
  // dias antes do fim e preço por onde a curva passa
  const P = [[1060, 13], [760, 23], [560, 18.5], [400, 27], [230, 23], [120, 25], [75, 24.2], [58, 27.8], [46, 26.2], [36, 26.6], [31, 24.8], [22, 17.6], [17, 20.6], [10, 18.2], [5, 19.9], [0, 19.3]];
  const caminho = d => { let k = 0; while (k < P.length - 2 && d < P[k + 1][0]) k++; const [a, p] = P[k], [b, q] = P[k + 1], u = Math.min(1, Math.max(0, (a - d) / (a - b))), s = u * u * (3 - 2 * u); return Math.log(p * 1000) * (1 - s) + Math.log(q * 1000) * s; };
  const serie = (semente, beta, base) => {
    const f = sorte(semente), V = []; let z = 0, w = 0, ant = null;
    for (let i = 0; i < N; i++) {
      const d = (N - 1 - i) / 6; z = z * .9 + normal(f) * .0065; w += beta === 1 ? 0 : normal(f) * .004;
      const c = Math.exp(beta * (caminho(d) - Math.log(2e4)) + z + w) * base, o = ant ?? c, a = Math.abs(normal(f)) * .004 + .001, b = Math.abs(normal(f)) * .004 + .001, clima = Math.exp(-(((d - 22) / 1.6) ** 2)) * 2.6;
      const v = 2e8 * (1 + clima + Math.abs(c / o - 1) * 25) * (.75 + f() * .5); V.push([t0 + i * H, o, Math.max(o, c) * (1 + a), Math.min(o, c) * (1 - b), c, v / c, t0 + (i + 1) * H - 1, v, 1, 0, v * Math.min(.62, Math.max(.38, .5 + (c / o - 1) * 4))]); ant = c;
    }
    return V;
  };
  const cache = {}, velas = (m, i) => cache[m + i] ||= i === '4h' ? serie(m === 'BTC' ? 7 : 100 + [...m].reduce((a, x) => a * 31 + x.charCodeAt(0) | 0, 7), m === 'BTC' ? 1 : 1.3, m === 'BTC' ? 2e4 : 10) : (() => { const D = new Map(); for (const q of velas(m, '4h')) { const t = Math.floor(q[0] / 864e5) * 864e5, a = D.get(t); if (!a) D.set(t, [t, ...q.slice(1, 6), t + 864e5 - 1, ...q.slice(7)]); else { a[2] = Math.max(a[2], q[2]); a[3] = Math.min(a[3], q[3]); a[4] = q[4]; a[5] += q[5]; a[7] += q[7]; a[10] += q[10]; } } return [...D.values()]; })();
  window.fetch = async u => {
    const q = new URL(u), g = k => q.searchParams.get(k); let j;
    if (q.pathname.endsWith('/klines')) { const V = velas(g('symbol').replace('USDT', ''), g('interval')), n = +g('limit'); j = g('startTime') ? V.filter(x => x[0] >= +g('startTime')).slice(0, n) : V.slice(-n); }
    else if (q.pathname.endsWith('premiumIndex')) j = { lastFundingRate: '0.00004' };
    else j = [...Array(25)].map((_, i) => ({ sumOpenInterest: 9e4 - i * 60, longAccount: q.pathname.includes('top') ? .64 : .59, buyVol: 100 + i % 3, sellVol: 101 }));
    return { ok: true, status: 200, json: async () => j };
  };
  const f = sorte(3), dia = d => new Date(AGORA - d * 864e5).toISOString().slice(0, 10), uteis = [...Array(90)].map((_, i) => 90 - i).filter(d => ![0, 6].includes(new Date(AGORA - d * 864e5).getUTCDay())), etf = uteis.map(d => [dia(d), Math.round(normal(f) * 9e7 + (d > 45 ? 6e7 : d > 12 ? -8e7 : 3e7))]);
  window.COLETA = { hora: new Date(AGORA - 6e4).toISOString(), medo: 31, macro: { etf: etf.slice(-10), etf_regra: etf, juros: uteis.slice(-10).map((d, i) => [dia(d), 3 + i / 100, 3.5 + i / 100]), dolar: uteis.slice(-10).map((d, i) => [dia(d), 100 - i / 10]) }, falhas: [], noticias: [] };
  window.LEITURAS = [{ hora: new Date(AGORA - 36e5).toISOString(), preco: 19300, texto: 'Leitura inventada para a demonstração.\n\nO preço está numa faixa formada depois de uma queda forte. A favor de acumulação, o segundo fundo ficou acima do primeiro e com menos volume. A favor de redistribuição, a estrutura maior ainda é de baixa.\n\nFechar fora da faixa define o próximo passo. Sem lado definido por enquanto.', licao: null }];
})();
