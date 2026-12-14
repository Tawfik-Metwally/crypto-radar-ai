"""Optional observational FULL projection; no acquisition or trading decisions."""
import json
import math
import re
from datetime import datetime, timezone
from decimal import Decimal, localcontext, ROUND_HALF_EVEN
from .fet_fundamentals import instant, uint, exact_fet

SCOPE = 'L5E_FET_FULL_OBSERVATIONAL_ONLY'
SOURCE = 'fetch-rest.publicnode.com'
PATHS = ('/cosmos/base/tendermint/v1beta1/blocks/latest', '/cosmos/staking/v1beta1/params',
         '/cosmos/bank/v1beta1/supply/by_denom?denom=afet', '/cosmos/staking/v1beta1/pool')
MAX_AGE_S = 120


def require(ok):
    if not ok:
        raise ValueError('NA_L5E_RESULTADO')


def ns(s):
    t, f = instant(s)
    epoch = datetime(1970, 1, 1, tzinfo=timezone.utc)
    d = t - epoch
    return (d.days * 86400 + d.seconds) * 10**9 + f


def na(cut, reason='NA_L5E_RESULTADO'):
    return dict(scope=SCOPE, authorization_operational=False, pit_historical=False,
                report_cut_s=cut, state=reason, indicators={}, receipts=[])


def project(result, cut, observed_until):
    """Validate worker output again; observations after report cut are not PIT."""
    require(type(cut) is int and type(observed_until) is int and cut <= observed_until <= cut + 360)
    require(type(result) is dict and result.get('status') == 'CALCULADO_OBSERVACIONAL' and result.get('source') == SOURCE)
    require(type(result['requests']) is int and result['requests'] == 4)
    require(type(result['body_bytes']) is int and 0 < result['body_bytes'] <= 1024*1024)
    require(type(result['elapsed_s']) in (int, float) and math.isfinite(result['elapsed_s']) and 0 <= result['elapsed_s'] <= 15)
    rows = result['receipts']
    require(type(rows) is list and len(rows) == 4)
    previous = cut * 10**9
    for row, path in zip(rows, PATHS):
        require(set(row) == {'path','bytes','sha256','received_at'} and row['path'] == path)
        require(type(row['bytes']) is int and row['bytes'] > 0 and re.fullmatch('[0-9a-f]{64}', row['sha256']))
        stamp = ns(row['received_at'])
        require(previous <= stamp < (observed_until + 1)*10**9)
        previous = stamp
    require(sum(r['bytes'] for r in rows) == result['body_bytes'])
    i = result['indicators']
    require(set(i) == {'chain_id','height','denom','decimals','block_time','known_at','pit_real','population',
                       'native_supply_afet','bonded_afet','not_bonded_pool_afet','native_supply_fet',
                       'bonded_fet','not_bonded_pool_fet','bonded_share_pct','bonded_share_ratio'})
    require(i['chain_id'] == 'fetchhub-4' and i['denom'] == 'afet' and type(i['decimals']) is int and i['decimals'] == 18)
    require(i['population'] == 'NATIVE_FETCHHUB_ONLY' and i['pit_real'] is False and uint(i['height']) > 0)
    age = previous - ns(i['block_time'])
    require(i['known_at'] == rows[-1]['received_at'] and ns(i['block_time']) <= ns(rows[0]['received_at']))
    require(0 <= age <= MAX_AGE_S * 10**9)
    total, bonded, unbonded = (uint(i[k]) for k in ('native_supply_afet','bonded_afet','not_bonded_pool_afet'))
    require(total > 0 and bonded + unbonded <= total)
    require([exact_fet(x) for x in (total,bonded,unbonded)] == [i[k] for k in ('native_supply_fet','bonded_fet','not_bonded_pool_fet')])
    require(i['bonded_share_ratio'] == dict(numerator=str(bonded),denominator=str(total)))
    with localcontext() as ctx:
        ctx.prec = 24
        ctx.rounding = ROUND_HALF_EVEN
        require(i['bonded_share_pct'] == format(Decimal(bonded*100)/Decimal(total),'f'))
    out = dict(scope=SCOPE, authorization_operational=False, pit_historical=False,
               report_cut_s=cut, state='CALCULADO_OBSERVACIONAL', source=SOURCE,
               indicators=i, receipts=rows, requests=4, bytes_received=result['body_bytes'],
               elapsed_s=result['elapsed_s'], block_age_ns=age, max_block_age_s=MAX_AGE_S)
    require(len(json.dumps(out,allow_nan=False).encode()) <= 16384)
    return out


def lines(block):
    result = ['', '## Fundamentos FET — observação da rede nativa', '',
              'PublicNode / Fetchhub-4. Não é oferta global circulante ou histórico PIT.',
              'Estado: ' + block['state'] + '.']
    if block['state'] != 'CALCULADO_OBSERVACIONAL':
        return result + ['- Dados indisponíveis; nenhum valor anterior reutilizado.']
    i = block['indicators']
    for key, label in (('height','Altura do bloco'),('block_time','Horário do bloco UTC'),('known_at','Observado até UTC'),
                       ('native_supply_fet','Oferta nativa FET'),('bonded_fet','Quantidade em staking FET'),
                       ('not_bonded_pool_fet','Pool não vinculado FET'),('bonded_share_pct','Proporção em staking %')):
        result.append(f'- {label}: {i[key]}.')
    return result + ['- Pool não vinculado não representa todo o saldo fora do staking. Observação suplementar, sem efeito operacional.']
