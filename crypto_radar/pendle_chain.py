"""Observational Ethereum-only PENDLE fundamentals. No network by default."""
import hashlib
import json
import re
from decimal import Decimal, localcontext, ROUND_HALF_EVEN
from time import monotonic, time

PENDLE = '0x808507121b80c02388fad14726482e061b8da827'
SPENDLE = '0x999999999991e178d52cd95afd4b00d066664144'
EXCLUDED = {
    'spendle_contract': SPENDLE,
    'vependle_contract': '0x4f30a9d41b80ecc5b94306ab4364951ae3170210',
    'ecosystem_fund': '0x399be606db281a054e359eb709df9f21e922ec9a',
    'governance_multisig': '0x8119ec16f0573b7dac7c0cb94eb504fb32456ee1',
    'team_multisig': '0x918cf6b16d1426b5aa0edf0492ced1aa89f9659a',
}
SOURCE = 'ethereum-rpc.publicnode.com'
CALL_CAP = 12
BYTE_CAP = 1024*1024
DEADLINE = 15


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def pairs(items):
    result = {}
    for key, val in items:
        require(key not in result, 'duplicate JSON key')
        result[key] = val
    return result


def quantity(s):
    require(type(s) is str and re.fullmatch(r'0x(?:0|[1-9a-f][0-9a-f]{0,63})', s), 'quantity')
    return int(s, 16)


def word(s):
    require(type(s) is str and re.fullmatch(r'0x[0-9a-fA-F]{64}', s), 'ABI uint256')
    return int(s, 16)


def exact(n):
    a, b = divmod(n, 10**18)
    return str(a) + ('.' + str(b).zfill(18).rstrip('0') if b else '')


def calculate(supply, spendle_supply, balances):
    require(type(balances) is dict and set(balances) == set(EXCLUDED), 'population')
    require(all(type(n) is int and 0 <= n < 2**256 for n in [supply, spendle_supply, *balances.values()]), 'uint256')
    excluded = sum(balances.values())
    require(supply > 0 and excluded <= supply and spendle_supply <= balances['spendle_contract'], 'balance consistency')
    values = dict(pendle_supply=supply, spendle_supply=spendle_supply, **balances,
                  documented_excluded=excluded, residual_after_documented_exclusions=supply-excluded,
                  spendle_backing_minus_token_supply=balances['spendle_contract']-spendle_supply)
    with localcontext() as ctx:
        ctx.prec = 24
        ctx.rounding = ROUND_HALF_EVEN
        ratio = format(Decimal(excluded*100)/Decimal(supply), 'f')
    return dict(population='ETHEREUM_CONTRACTS_ONLY', pit_historical=False,
                raw_uint256={k: str(v) for k,v in values.items()},
                decimal_18={k: exact(v) for k,v in values.items()},
                documented_excluded_share_pct=ratio,
                documented_excluded_ratio=dict(numerator=str(excluded),denominator=str(supply)))


def observe(transport=None, *, clock=time, tick=monotonic):
    """Injected transport must make exactly one bounded POST; no retry/fallback.

    All contract reads request the same canonical hash (EIP-1898). This does
    not independently verify Ethereum consensus or global circulating supply.
    """
    require(callable(transport), 'transport not authorized')
    started = tick()
    receipts = []
    used = 0

    def call(method, params):
        nonlocal used
        seq = len(receipts)+1
        left = DEADLINE-(tick()-started)
        require(seq <= CALL_CAP and left > 0 and used < BYTE_CAP, 'budget')
        body = json.dumps(dict(jsonrpc='2.0',id=seq,method=method,params=params), separators=(',',':')).encode()
        raw = transport(body, min(4.,left), BYTE_CAP-used)
        stamp = clock()
        require(type(raw) is bytes and 0 < len(raw) <= BYTE_CAP-used and tick()-started <= DEADLINE, 'response budget')
        require(type(stamp) in (int,float) and stamp >= 0 and (not receipts or stamp >= receipts[-1]['received_s']), 'receipt time')
        used += len(raw)
        result = json.loads(raw,object_pairs_hook=pairs)
        require(type(result) is dict and set(result)=={'jsonrpc','id','result'} and result['jsonrpc']=='2.0' and type(result['id']) is int and result['id']==seq, 'RPC envelope')
        receipts.append(dict(id=seq,method=method,request_sha256=hashlib.sha256(body).hexdigest(),
                             sha256=hashlib.sha256(raw).hexdigest(),bytes=len(raw),received_s=stamp))
        return result['result']

    require(quantity(call('eth_chainId',[])) == 1, 'wrong chain')
    block = call('eth_getBlockByNumber',['latest',False])
    require(type(block) is dict and re.fullmatch(r'0x[0-9a-f]{64}',block.get('hash','')) is not None,'block hash')
    height, block_s = quantity(block['number']), quantity(block['timestamp'])
    require(height > 0 and 0 < block_s <= receipts[-1]['received_s'], 'block time')
    anchor = dict(blockHash=block['hash'],requireCanonical=True)

    def view(address, data):
        return word(call('eth_call',[dict(to=address,data=data),anchor]))

    require(view(PENDLE,'0x313ce567') == 18 and view(SPENDLE,'0x313ce567') == 18, 'decimals')
    supply = view(PENDLE,'0x18160ddd')
    spendle = view(SPENDLE,'0x18160ddd')
    balances = {k: view(PENDLE,'0x70a08231'+address[2:].zfill(64)) for k,address in EXCLUDED.items()}
    final = call('eth_getBlockByNumber',[block['number'],False])
    require(type(final) is dict and all(final.get(k)==block[k] for k in ('hash','number','timestamp')), 'canonical block changed')
    age = receipts[-1]['received_s']-block_s
    require(0 <= age <= 120, 'stale block')
    data = calculate(supply,spendle,balances)
    data.update(chain_id=1,block_hash=block['hash'],height=str(height),block_timestamp_s=block_s,
                known_at_s=receipts[-1]['received_s'],block_age_s=age)
    return dict(status='CALCULADO_OBSERVACIONAL',source=SOURCE,authorization_operational=False,
                requests=len(receipts),body_bytes=used,elapsed_s=tick()-started,indicators=data,receipts=receipts)


def https_post(body, timeout, cap):
    """Private proof transport: fixed host, read-only methods, bounded response."""
    import http.client
    import ssl
    req = json.loads(body,object_pairs_hook=pairs)
    require(req.get('method') in ('eth_chainId','eth_getBlockByNumber','eth_call'), 'read-only RPC')
    require(0 < timeout <= 4 and 0 < cap <= BYTE_CAP and len(body)<=1024, 'transport budget')
    conn = http.client.HTTPSConnection(SOURCE, timeout=timeout, context=ssl.create_default_context())
    try:
        conn.request('POST','/',body=body,headers={'Content-Type':'application/json','Accept-Encoding':'identity'})
        resp = conn.getresponse()
        require(resp.status == 200, 'HTTP_'+str(resp.status))
        require(resp.getheader('Content-Encoding','identity').lower()=='identity','content encoding')
        raw = resp.read(cap+1)
        require(0 < len(raw) <= cap,'body cap')
        return raw
    finally:
        conn.close()


if __name__ == '__main__':
    import sys
    if sys.argv[1:] != ['--authorized-one-shot']:
        raise SystemExit('Explicit one-shot authorization required; no default network.')
    try:
        print(json.dumps(observe(https_post),sort_keys=True,allow_nan=False))
    except Exception as exc:
        print(json.dumps(dict(status='NA_PROVA_PENDLE',source=SOURCE,reason=type(exc).__name__,authorization_operational=False)))
        raise SystemExit(1)
