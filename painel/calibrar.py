"""Tabelas do painel do BTC, só com 2024 em diante. Uso calibrar.py PASTA_4H SAIDA.json

Sombra, quantis do retorno dividido pela oscilação, de 4 em 4 horas até 7 dias.
Chance, qual vem primeiro em 60 dias, subir u ou cair d, em oscilações diárias, sem a tendência do período (média do caso com o seu espelho).
Conferência, tabelas feitas com 01/2024 a 06/2025 e medidas em 07/2025 a 12/2026. A chance é aceita como aproximada se cada faixa de 10 pontos com 500 casos ou mais errar até 10 pontos, a sombra se cobrir de 75% a 85%.
"""
import json
import sys
import zipfile
from pathlib import Path

import numba as nb
import numpy as np

H4 = 14_400_000; T0 = 1_546_300_800_000  # 01/01/2019


def le(pasta):
    """Velas de 4 horas do BTCUSDT, arquivos ZIP mensais ou diários da Binance Vision."""
    B = {}
    for f in sorted(Path(pasta).glob('BTCUSDT-4h-*.zip')):
        with zipfile.ZipFile(f) as z:
            for linha in z.read(z.namelist()[0]).decode().splitlines():
                x = linha.split(',')
                if x[0].isdigit(): v = int(x[0]); v = v//1000 if v > 10**14 else v; B[(v-T0)//H4] = [float(q) for q in x[1:5]]
    A = np.full((4, max(B)+1), np.nan)
    for i, v in B.items():
        if i >= 0: A[:, i] = v
    for i in range(1, A.shape[1]):
        if np.isnan(A[3, i]): A[:, i] = A[3, i-1]
    return A


_, h, l, c = np.log(le(sys.argv[1])); N = len(c); t = T0+H4*np.arange(N); r = np.diff(c, prepend=np.nan)**2


def media(x, k): s = np.cumsum(np.nan_to_num(x)); m = np.full(len(x), np.nan); m[k:] = (s[k:]-s[:-k])/k; return m


sg = np.sqrt((media(r, 60)+media(r, 540))/2*6); GR = np.r_[.25, np.arange(.5, 6.1, .5), np.arange(7, 13)]; ix = lambda d: int(np.searchsorted(t, int(np.datetime64(d, 'ms').astype(np.int64)))); a, m = ix('2024-01-01'), ix('2025-07-01'); K = 360


@nb.njit
def toque(h, l, c, sg, I, G, K):
    """0 cai antes, 1 sobe antes, 2 nenhum."""
    n = len(G); R = np.full((len(I), n, n), 2, np.int8)
    for q in range(len(I)):
        i = I[q]; tu = np.full(n, 10**9); td = np.full(n, 10**9)
        for j in range(i+1, i+K+1):
            u, d = (h[j]-c[i])/sg[i], (c[i]-l[j])/sg[i]
            for g in range(n):
                if u >= G[g] and tu[g] > j: tu[g] = j
                if d >= G[g] and td[g] > j: td[g] = j
        for x in range(n):
            for y in range(n):
                if tu[x] < 10**9 or td[y] < 10**9: R[q, x, y] = 1 if tu[x] < td[y] else 0
    return R


def chance(I): R = toque(h, l, c, sg, I, GR, K); s, d = (R == 1).mean(0), (R == 0).mean(0); return (s+d.T)/2, (d+s.T)/2


def quantis(I): return [np.quantile((c[I+k]-c[I])/sg[I], (.1, .25, .5, .75, .9)).round(4).tolist() for k in range(1, 43)]


I1, I2, T = np.arange(a, m-K), np.arange(m, N-K), np.arange(a, N-K); U, D = chance(I1); R = toque(h, l, c, sg, I2, GR, K); p = np.broadcast_to(U, R.shape); s = []; ok = True; fora = {}
for j in range(10):
    w = (p >= j/10) & (p < (j+1)/10)
    if w.sum() >= 500*len(GR)**2/36: e = (R[w] == 1).mean()-p[w].mean(); ok &= abs(e) <= .1; s.append(f'disse {100*p[w].mean():.0f} foi {100*(R[w] == 1).mean():.0f}')
print('chance de subir antes, fora da amostra |', ', '.join(s), '|', 'ACEITA' if ok else 'NÃO ACEITA'); Q = quantis(np.arange(a, m-42)); J = np.arange(m, N-42); cob = {}
for d in (1, 3, 7): k = 6*d; z = (c[J+k]-c[J])/sg[J]; cob[d] = float(np.mean((z >= Q[k-1][0]) & (z <= Q[k-1][4]))); fora[str(d)] = [round(float(np.mean(z < Q[k-1][0])), 3), round(float(np.mean(z > Q[k-1][4])), 3)]
print('sombra de 80%, fora da amostra', {d: f'{100*x:.0f}%' for d, x in cob.items()}, 'ACEITA' if all(.75 <= x <= .85 for x in cob.values()) else 'NÃO ACEITA'); U, D = chance(T)
json.dump(dict(grade=GR.tolist(), sobe=U.round(4).tolist(), cai=D.round(4).tolist(), quantis=quantis(np.arange(a, N-42)), cobertura={str(k): round(v, 3) for k, v in cob.items()}, fora=fora, de='2024-01-01', ate=str(np.datetime64(int(t[-1]), 'ms'))[:10]), open(sys.argv[2], 'w')); print('tabelas de', len(T), 'datas')
