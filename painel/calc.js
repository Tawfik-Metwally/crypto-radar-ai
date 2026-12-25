// Cálculos do painel. As mesmas regras da pesquisa (fases 20, 21, 30 e 32), só com o passado de cada dia.
const mean = (x, a, b) => { let s = 0; for (let i = a; i < b; i++) s += x[i]; return s / (b - a); };
const maxOf = (x, a, b) => { let m = -Infinity; for (let i = a; i < b; i++) if (x[i] > m) m = x[i]; return m; };
const minOf = (x, a, b) => { let m = Infinity; for (let i = a; i < b; i++) if (x[i] < m) m = x[i]; return m; };

// Sequência de Wyckoff em log do preço. Estados 0 sem faixa, 1 clímax, 2 reação, 3 faixa pronta.
function leitor(H, L, C, V) {
  const n = C.length, ev = [], M = [], atr = new Array(n).fill(0);
  let e = 0, t0 = 0, sc = 0, hi = 0, st = 0, a = 0, lo = 0, bl = -1, bh = -1, nl = 0, nh = 0, ul = -99, uh = -99, ist = 0, iar = 0, r1 = 0, r2 = 0, r3 = 0;
  for (let i = 1; i < n; i++) {
    let s = 0; const p = Math.max(1, i - 19);
    for (let j = p; j <= i; j++) s += Math.max(H[j], C[j - 1]) - Math.min(L[j], C[j - 1]);
    atr[i] = s / (i - p + 1);
    if (i < 45) { M[i] = { e: 0 }; continue; }
    if (e === 0) {
      if (L[i] <= minOf(L, i - 39, i + 1) && maxOf(H, i - 39, i + 1) - L[i] >= 6 * atr[i] && maxOf(V, i - 2, i + 1) >= 1.5 * mean(V, i - 32, i - 2)) { e = 1; t0 = i; r1 = i; sc = L[i]; a = atr[i]; hi = -1e9; }
    } else if (e === 1) {
      if (L[i] < sc) { sc = L[i]; t0 = i; r1 = i; a = atr[i]; hi = -1e9; }
      else {
        if (H[i] > hi) { hi = H[i]; iar = i; }
        if (hi - sc >= 3 * a && C[i] <= hi - 1.5 * a) { e = 2; st = L[i]; ist = i; r2 = i; } else if (i - t0 > 20) e = 0;
      }
    } else if (e === 2) {
      if (C[i] < sc - .5 * a || i - t0 > 50) e = 0;
      else if (H[i] > hi) { hi = H[i]; iar = i; e = 1; }
      else {
        if (L[i] < st) { st = L[i]; ist = i; }
        if (st <= (sc + hi) / 2 && C[i] >= st + a) { e = 3; r3 = i; lo = Math.min(sc, st); bl = bh = -1; nl = nh = 0; ul = uh = -99; }
      }
    } else {
      let x = -1;
      if (i - t0 > 120) e = 0;
      else {
        nl = C[i] < lo ? nl + 1 : 0; nh = C[i] > hi ? nh + 1 : 0;
        if (L[i] < lo && bl < 0) bl = i;
        if (H[i] > hi && bh < 0) bh = i;
        if (C[i] < lo - a || nl >= 4) { x = 3; e = 0; }
        else if (C[i] > hi + a || nh >= 4) { x = 2; e = 0; }
        else if (bl >= 0 && C[i] > lo) { if (i - bl <= 3 && i - ul > 5) { x = 0; ul = i; } bl = -1; }
        else if (bh >= 0 && C[i] < hi) { if (i - bh <= 3 && i - uh > 5) { x = 1; uh = i; } bh = -1; }
        if (x >= 0) ev.push({ i, x, t0 });
      }
    }
    M[i] = { e, t0, iar, ist, lo: e === 3 ? lo : sc, hi, a, r1, r2, r3 };
  }
  return { ev, M };
}

const FASES = ['Alta', 'Reacumulação', 'Distribuição', 'Queda', 'Acumulação', 'Redistribuição'];
function fase(O, H, L, C, V, k) {
  const n = C.length, F = new Array(n).fill(5); let tr = 0, top = NaN, fun = NaN, ult = 0, ev = 0;
  for (let i = 30; i < n; i++) {
    const j = i - k;
    if (H[j] === maxOf(H, Math.max(0, j - k), i + 1)) top = H[j];
    if (L[j] === minOf(L, Math.max(0, j - k), i + 1)) fun = L[j];
    const nt = C[i] > top ? 1 : C[i] < fun ? -1 : tr;
    if (nt !== tr) { tr = nt; ult = i; ev = 0; }
    if ((tr === 1 && C[i] >= maxOf(C, i - 20, i)) || (tr === -1 && C[i] <= minOf(C, i - 20, i))) { ult = i; ev = 0; }
    const fx = i - ult >= 15; let up = 0, dn = 0;
    for (let q = Math.max(i - 29, ult); q <= i; q++) if (C[q] > O[q]) up += V[q]; else dn += V[q];
    const hi = maxOf(H, i - 30, i), lo = minOf(L, i - 30, i);
    if (H[i] > hi && C[i] < hi) ev = -1;
    if (L[i] < lo && C[i] > lo) ev = 1;
    if (tr === 1) F[i] = !fx ? 0 : dn > up || ev === -1 ? 2 : 1; else if (tr === -1) F[i] = !fx ? 3 : up > dn || ev === 1 ? 4 : 5;
  }
  return { F, tr, top, fun };
}

const ONDAS = ['Onda 1', 'Onda 2', 'Onda 3', 'Onda 4', 'Onda 5', 'Onda A', 'Onda B', 'Onda C', 'Correção, sem onda clara'];
function ondas(H, L, C, m) {
  const n = C.length, W = new Array(n).fill(8), atr = new Array(n).fill(0), p = [0, 0, 0, 0, 0, 0]; let d = 0, ex = C[0], w = 8;
  for (let i = 1; i < n; i++) {
    const tr = Math.max(H[i], C[i - 1]) - Math.min(L[i], C[i - 1]); atr[i] = atr[i - 1] + (tr - atr[i - 1]) / Math.min(i, 20); const th = m * atr[i];
    if (i < 21) { ex = C[i]; continue; }
    if (d === 0) { d = C[i] >= ex ? 1 : -1; ex = C[i]; }
    if (d === 1) {
      if (C[i] > ex) ex = C[i];
      else if (C[i] < ex - th) {
        const t = ex; d = -1; ex = C[i];
        if (w === 0) { p[1] = t; w = 1; } else if (w === 2) { if (t > p[1]) { p[3] = t; w = 3; } else w = 8; }
        else if (w === 4) { const a = p[1] - p[0], b = p[3] - p[2], e = t - p[4]; w = !(b < a && b < e) ? 5 : 8; } else if (w === 6) w = 7; else w = 8;
      }
    } else if (C[i] < ex) ex = C[i];
    else if (C[i] > ex + th) {
      const f = ex; d = 1; ex = C[i];
      if (w === 1) { p[2] = f; w = 2; } else if (w === 3) { p[4] = f; w = 4; } else if (w === 5) w = 6; else { p[0] = f; w = 0; }
    }
    if ((w === 1 && C[i] < p[0]) || (w === 3 && C[i] < p[1]) || (w === 0 && C[i] < p[0]) || (w === 2 && C[i] < p[2]) || (w === 4 && C[i] < p[4])) w = 8;
    W[i] = w;
  }
  return W;
}

// Oscilação diária, média de 10 e de 90 dias, até a vela de 4 horas i.
function oscilacao(C4, i) { let a = 0, b = 0; for (let j = i - 539; j <= i; j++) { const r = Math.log(C4[j] / C4[j - 1]) ** 2; b += r; if (j > i - 60) a += r; } return Math.sqrt((a / 60 + b / 540) / 2 * 6); }

// Filtro de tendência do BTC. Liga acima da média de 100 dias, desliga 3% abaixo dela.
function filtroBTC(C) { let on = false; for (let i = 99; i < C.length; i++) on = C[i] > mean(C, i - 99, i + 1) * (on ? .97 : 1); return { on, media: mean(C, C.length - 100, C.length) }; }

// Qual vem primeiro em 60 dias. up e dn em preço, s a oscilação diária. Sem número quando o nível já foi alcançado ou sai da tabela.
// longe, acima de 4 oscilações, onde a conferência fora da amostra errou até 16 pontos.
function chance(T, P, up, dn, s) {
  const g = T.grade, a = Math.log(up / P) / s, b = Math.log(P / dn) / s, G = g[g.length - 1];
  if (!(a > 0) || !(b > 0)) return { motivo: !(a > 0) ? 'cima' : 'baixo' };
  if (a > G || b > G) return { motivo: 'longe' }; if (a < g[0] || b < g[0]) return { motivo: 'perto' };
  const loc = z => { let k = 0; while (k < g.length - 2 && z > g[k + 1]) k++; return [k, (z - g[k]) / (g[k + 1] - g[k])]; }, [i, p] = loc(a), [j, q] = loc(b), f = M => (1 - p) * ((1 - q) * M[i][j] + q * M[i][j + 1]) + p * ((1 - q) * M[i + 1][j] + q * M[i + 1][j + 1]);
  const u = f(T.sobe), d = f(T.cai); return { sobe: u, cai: d, nenhum: Math.max(0, 1 - u - d), longe: a > 4 || b > 4 };
}
const sombra = (T, P, s, k) => T.quantis[k - 1].map(z => P * Math.exp(z * s));

// Regras em observação, sem dinheiro. Decisão só com vela fechada, troca na abertura seguinte de 4 horas, custo de 0,15% por lado, a primeira compra também paga.
// ETFs: comprada quando a soma de 5 pregões é positiva. O pregão D vale a partir das 12h UTC de D+1, como na fase 36, ou de quando a coleta viu o número, se foi depois.
// etf [[data, dólares, visto ou nada]], Q velas de 4h, D velas diárias, desde em ms. agora é o último sinal, vale a posição que a conta tem.
function observa(etf, Q, D, desde, custo = .0015) {
  const E = [...etf].sort((a, b) => a[0] < b[0] ? -1 : 1).map(([d, v, visto]) => ({ t: Math.max(Date.parse(d) + 1.5 * 864e5, Date.parse(visto) || 0), d, v })); let tm = 0; E.forEach((x, i) => { tm = x.t = Math.max(tm, x.t); x.s = i >= 4 ? E.slice(i - 4, i + 1).reduce((a, z) => a + z.v, 0) : null; });
  const R = { etf: { e: 1, on: false, trocas: 0 }, filtro: { e: 1, on: false, trocas: 0 }, segurar: { e: 1, on: false, trocas: 0 } }; let k = -1, j = 0, f = false, n = 0, ant = 0;
  for (const q of Q) {
    if (q.t < desde) continue; n++;
    while (k + 1 < E.length && E[k + 1].t <= q.t) k++;
    const j0 = j; while (j < D.length && D[j].f < q.t) j++; if (j !== j0) f = filtroBTC(D.slice(Math.max(0, j - 400), j).map(x => x.c)).on;
    for (const [r, on] of [[R.etf, k >= 0 && E[k].s > 0], [R.filtro, f], [R.segurar, true]]) { if (r.on && ant) r.e *= q.o / ant; if (on !== r.on) { r.e *= 1 - custo; r.on = on; r.trocas++; } if (on) r.e *= q.c / q.o; }
    ant = q.c;
  }
  const u = E.at(-1); return { n, ...R, agora: u && u.s !== null ? { dia: u.d, soma: u.s, on: u.s > 0, vale: Math.ceil(u.t / 144e5) * 144e5 } : null };
}

// Arrancada do BTC, a regra da fase 17 como na fase 37. Liga com o BTC subindo mais de 5% em 3 dias e acima da média exponencial de 50 dias, desliga com 3 dias negativos ou abaixo da média.
// Compra as 3 moedas mais fortes de 72 horas, refeitas a cada dia às 0h UTC, tamanho menor quando o mercado oscila mais. B velas de 4h do BTC, M { moeda: velas }, com 15 dias antes de desde.
function arrancada(B, M, desde, custo = .0015) {
  const n = B.length, nomes = Object.keys(M), b = B.map(x => x.c), ix = new Map(B.map((x, i) => [x.t, i])), A = 2 / 301, on = new Array(n).fill(false); let em = b[0], x = false;
  for (let i = 1; i < n; i++) { em += A * (b[i] - em); const m = i >= 18 ? b[i] / b[i - 18] - 1 : 0; x = x ? !(m < 0) : m > .05; on[i] = x && b[i] > em; }
  const O = nomes.map(k => { const v = new Array(n).fill(NaN); M[k].forEach(q => { const i = ix.get(q.t); if (i !== undefined) v[i] = q.o; }); return v; }), C = nomes.map(k => { const v = new Array(n).fill(NaN); M[k].forEach(q => { const i = ix.get(q.t); if (i !== undefined) v[i] = q.c; }); return v; });
  const cesta = i => { let s = 0, q = 0; for (const o of O) { const r = o[i + 1] / o[i] - 1; if (Number.isFinite(r)) { s += r; q++; } } return q ? s / q : 0; };
  const vol = i => { const r = []; for (let k = i - 60; k < i; k++) r.push(cesta(k)); const m = r.reduce((a, z) => a + z, 0) / 60; return Math.sqrt(r.reduce((a, z) => a + (z - m) ** 2, 0) / 60); };
  let w = nomes.map(() => 0), e = 1, h = 1, trocas = 0, passos = 0; const i0 = B.findIndex(q => q.t >= desde), base = nomes.map((_, j) => i0 < 0 ? NaN : O[j][i0]);
  if (i0 >= 0) for (let i = i0; i < n; i++) {
    let z = w.slice(); const tem = w.some(v => v > 0), dia = B[i].t % 864e5 === 0; passos++;
    if (!on[i - 1]) z = z.map(() => 0);
    else if (!tem || dia) { const f = nomes.map((_, j) => { const r = C[j][i - 1] / C[j][i - 19] - 1; return O[j][i] > 0 && Number.isFinite(r) ? r : -9; }), T = f.map((v, j) => [v, j]).filter(v => v[0] > -9).sort((p, q) => q[0] - p[0]).slice(0, 3), t = Math.min(1, .006 * Math.SQRT2 / Math.max(vol(i - (B[i].t % 864e5) / 144e5), 1e-4)); z = z.map(() => 0); if (T.length === 3) T.forEach(v => { z[v[1]] = t / 3; }); }
    if (tem !== z.some(v => v > 0)) trocas++;
    e *= 1 - custo * z.reduce((a, v, j) => a + Math.abs(v - w[j]), 0);
    const g = nomes.map((_, j) => { const r = (i + 1 < n && O[j][i + 1] > 0 ? O[j][i + 1] : C[j][i]) / O[j][i] - 1; return z[j] > 0 && Number.isFinite(r) ? r : 0; }), r = z.reduce((a, v, j) => a + v * g[j], 0); e *= 1 + r; w = z.map((v, j) => v * (1 + g[j]) / (1 + r));
  }
  const fim = nomes.map((_, j) => { for (let i = n - 1; i >= Math.max(i0, 0); i--) if (C[j][i] > 0) return C[j][i] / base[j]; return NaN; }).filter(Number.isFinite); if (passos && fim.length) h = (1 - custo) * fim.reduce((a, v) => a + v, 0) / fim.length;
  let u = n - 1; while (u > 0 && B[u].f >= Date.now()) u--; return { n: passos, e, trocas, segurar: h, moedas: nomes.map((k, j) => [k, w[j]]).filter(v => v[1] > 0), sinal: on[u], tres: b[u] / b[u - 18] - 1, media: b.slice(0, u + 1).reduce((a, v) => a + A * (v - a), b[0]), preco: b[u] };
}
if (typeof module !== 'undefined') module.exports = { observa, arrancada, leitor, fase, ondas, oscilacao, filtroBTC, chance, sombra };
