"""Optional PENDLE FULL projection; public-chain observation, not trading input."""
import hashlib
import json
import math
import re
from . import pendle_chain as chain

SCOPE = 'L5D_PENDLE_FULL_OBSERVATIONAL_ONLY'
FIELDS = ('pendle_supply','spendle_supply',*chain.EXCLUDED,'documented_excluded',
          'residual_after_documented_exclusions','spendle_backing_minus_token_supply')
METHODS = ('eth_chainId','eth_getBlockByNumber',*(['eth_call']*9),'eth_getBlockByNumber')


def require(ok):
    if not ok:
        raise ValueError('NA_L5D_RESULTADO')


def uint(s):
    require(type(s) is str and re.fullmatch(r'0|[1-9][0-9]{0,77}',s) is not None)
    n = int(s)
    require(n < 2**256)
    return n


def finite(x):
    return type(x) in (int,float) and math.isfinite(x)


def na(cut, reason='NA_L5D_RESULTADO'):
    return dict(scope=SCOPE,authorization_operational=False,pit_historical=False,
                report_cut_s=cut,state=reason,indicators={},receipts=[])


def request_hashes(height, block_hash):
    anchor = dict(blockHash=block_hash,requireCanonical=True)
    reads = [(chain.PENDLE,'0x313ce567'),(chain.SPENDLE,'0x313ce567'),
             (chain.PENDLE,'0x18160ddd'),(chain.SPENDLE,'0x18160ddd')]
    reads.extend((chain.PENDLE,'0x70a08231'+a[2:].zfill(64)) for a in chain.EXCLUDED.values())
    params = [[],['latest',False]]
    params.extend([dict(to=a,data=d),anchor] for a,d in reads)
    params.append([hex(height),False])
    return [hashlib.sha256(json.dumps(dict(jsonrpc='2.0',id=j,method=m,params=p),
                   separators=(',',':')).encode()).hexdigest()
            for j,(m,p) in enumerate(zip(METHODS,params),1)]


def project(result, cut, observed_until):
    require(type(cut) is int and type(observed_until) is int and cut<=observed_until<=cut+360)
    require(type(result) is dict and result.get('status')=='CALCULADO_OBSERVACIONAL'
            and result.get('source')==chain.SOURCE and result.get('authorization_operational') is False)
    require(type(result['requests']) is int and result['requests']==12)
    require(type(result['body_bytes']) is int and 0<result['body_bytes']<=chain.BYTE_CAP)
    require(finite(result['elapsed_s']) and 0<=result['elapsed_s']<=chain.DEADLINE)
    i=result['indicators']
    require(set(i)=={'population','pit_historical','raw_uint256','decimal_18',
                     'documented_excluded_share_pct','documented_excluded_ratio','chain_id',
                     'block_hash','height','block_timestamp_s','known_at_s','block_age_s'})
    require(i['population']=='ETHEREUM_CONTRACTS_ONLY' and i['pit_historical'] is False
            and type(i['chain_id']) is int and i['chain_id']==1)
    height=uint(i['height'])
    require(height>0 and re.fullmatch(r'0x[0-9a-f]{64}',i['block_hash']) is not None)
    require(type(i['block_timestamp_s']) is int and i['block_timestamp_s']>0)
    rows=result['receipts']
    require(type(rows) is list and len(rows)==12)
    prev=cut
    for seq,(row,method,digest) in enumerate(zip(rows,METHODS,request_hashes(height,i['block_hash'])),1):
        require(set(row)=={'id','method','request_sha256','sha256','bytes','received_s'}
                and type(row['id']) is int and row['id']==seq and row['method']==method
                and row['request_sha256']==digest and re.fullmatch(r'[0-9a-f]{64}',row['sha256']) is not None)
        require(type(row['bytes']) is int and row['bytes']>0 and finite(row['received_s'])
                and prev<=row['received_s']<observed_until+1)
        prev=row['received_s']
    require(sum(row['bytes'] for row in rows)==result['body_bytes'])
    require(i['block_timestamp_s']<=rows[1]['received_s'] and i['known_at_s']==prev)
    age=prev-i['block_timestamp_s']
    require(finite(i['block_age_s']) and i['block_age_s']==age and 0<=age<=120)
    require(set(i['raw_uint256'])==set(i['decimal_18'])==set(FIELDS))
    raw={k:uint(v) for k,v in i['raw_uint256'].items()}
    computed=chain.calculate(raw['pendle_supply'],raw['spendle_supply'],{k:raw[k] for k in chain.EXCLUDED})
    require(all(i[k]==v for k,v in computed.items()))
    out=dict(scope=SCOPE,authorization_operational=False,pit_historical=False,
             report_cut_s=cut,state='CALCULADO_OBSERVACIONAL',source=chain.SOURCE,
             indicators=i,receipts=rows,requests=12,bytes_received=result['body_bytes'],
             elapsed_s=result['elapsed_s'],block_age_s=age,max_block_age_s=120)
    require(len(json.dumps(out,allow_nan=False).encode())<=16384)
    return out


def lines(block):
    out=['','## Fundamentos PENDLE — contratos na Ethereum','',
         'PublicNode / Ethereum. Observação suplementar, sem histórico PIT ou efeito operacional.',
         'Estado: '+block['state']+'.']
    if block['state']!='CALCULADO_OBSERVACIONAL':
        return out+['- Dados indisponíveis; nenhum valor anterior reutilizado.']
    i=block['indicators']
    out += [f"- Altura do bloco: {i['height']}.",f"- Horário do bloco (epoch UTC): {i['block_timestamp_s']}.",
            f"- Observado até (epoch UTC): {i['known_at_s']}."]
    labels={'pendle_supply':'Oferta do contrato PENDLE','spendle_supply':'Oferta sPENDLE',
            'spendle_contract':'PENDLE no contrato sPENDLE','vependle_contract':'PENDLE no contrato vePENDLE',
            'ecosystem_fund':'Fundo do ecossistema','governance_multisig':'Governança','team_multisig':'Equipe',
            'documented_excluded':'Soma das exclusões documentadas',
            'residual_after_documented_exclusions':'Residual após exclusões',
            'spendle_backing_minus_token_supply':'Diferença lastro menos oferta sPENDLE'}
    out.extend(f"- {labels[k]}: {i['decimal_18'][k]}." for k in FIELDS)
    out.append(f"- Proporção excluída: {i['documented_excluded_share_pct']}%.")
    return out+['- Residual não equivale a oferta circulante global validada; exclusões não são staking total.',
                '- Diferença de lastro não comprova saldo em cooldown. Sem TVL, volume, receitas ou APY.']
