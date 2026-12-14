"""Opt-in one-shot Fetchhub proof candidate. No scheduler or live integration.
Run with an external 20 s watchdog only after material authorization.
"""
import hashlib
import http.client
import json
import ssl
import time
from datetime import datetime, timezone

from .fet_fundamentals import calculate, instant, uint, check_height

HOST = 'fetch-rest.publicnode.com'
CALL_CAP = 4
BYTE_CAP = 1024 * 1024
DEADLINE = 15.0


def utc():
    return datetime.now(timezone.utc).isoformat(timespec='microseconds').replace('+00:00', 'Z')


def strict_json(raw):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError('duplicate JSON key')
            result[key] = value
        return result
    def reject(_):
        raise ValueError('nonfinite JSON')
    return json.loads(raw.decode('utf-8'), object_pairs_hook=unique, parse_constant=reject)


def https_get(path, headers, timeout, cap):
    # One fixed HTTPS origin, no redirects, credentials, cookies, proxy or retries.
    conn = http.client.HTTPSConnection(HOST, 443, timeout=timeout,
                                       context=ssl.create_default_context())
    try:
        conn.request('GET', path, headers={'Accept': 'application/json',
                     'Accept-Encoding': 'identity', **headers})
        response = conn.getresponse()
        if response.status != 200:
            raise ValueError('HTTP_' + str(response.status))
        pairs = response.getheaders()
        encodings = [v.lower() for k, v in pairs if k.lower() == 'content-encoding']
        if any(v != 'identity' for v in encodings):
            raise ValueError('unexpected content encoding')
        body = response.read(cap + 1)
        if len(body) > cap:
            raise ValueError('body cap')
        return body, pairs
    finally:
        conn.close()


def observe(get, *, now=utc, clock=time.monotonic):
    """Minimal chain: latest block + params + supply + pool at identical height.
    REST schema is a candidate; reject absence rather than guess another schema.
    A transport failure produces no calculated values. Caller reports NA.
    """
    start = clock()
    receipts = []
    used = 0

    def read(path, height=None):
        nonlocal used
        remaining = DEADLINE - (clock() - start)
        if remaining <= 0 or len(receipts) >= CALL_CAP or used >= BYTE_CAP:
            raise ValueError('budget exhausted')
        headers = {} if height is None else {'x-cosmos-block-height': height}
        raw, pairs = get(path, headers, min(4.0, remaining), BYTE_CAP - used)
        received = now()
        used += len(raw)
        if not raw or used > BYTE_CAP or clock() - start > DEADLINE:
            raise ValueError('response budget')
        parsed = strict_json(raw)
        if height is not None:
            check_height(pairs, uint(height))
        receipts.append({'path': path, 'received_at': received, 'bytes': len(raw),
                         'sha256': hashlib.sha256(raw).hexdigest()})
        return parsed, pairs, received

    latest, _, received = read('/cosmos/base/tendermint/v1beta1/blocks/latest')
    # SDK versions may return block and/or sdk_block. Compare their headers
    # when both are present; do not silently accept divergent identity.
    headers = [latest[k]['header'] for k in ('block', 'sdk_block') if latest.get(k)]
    if not headers:
        raise ValueError('missing block')
    identity = [(h['chain_id'], uint(h['height']), instant(h['time'])) for h in headers]
    if any(x != identity[0] for x in identity) or identity[0][0] != 'fetchhub-4' or not identity[0][1]:
        raise ValueError('block identity')
    if identity[0][2] > instant(received):
        raise ValueError('future block')
    height = str(identity[0][1])
    block = {'result': {'block': {'header': headers[0]}}}
    params = read('/cosmos/staking/v1beta1/params', height)
    supply = read('/cosmos/bank/v1beta1/supply/by_denom?denom=afet', height)
    pool = read('/cosmos/staking/v1beta1/pool', height)
    result = calculate(block, params, supply, pool, observed_at=received, cut=now())
    return {'status': 'CALCULADO_OBSERVACIONAL', 'source': HOST,
            'indicators': result, 'receipts': receipts, 'requests': len(receipts),
            'body_bytes': used, 'elapsed_s': clock() - start}


if __name__ == '__main__':
    import sys
    if sys.argv[1:] != ['--authorized-one-shot']:
        raise SystemExit('explicit one-shot authorization required')
    try:
        print(json.dumps(observe(https_get), sort_keys=True, allow_nan=False))
    except (ValueError, KeyError, TypeError, OSError, http.client.HTTPException) as exc:
        reason = str(exc) if type(exc) is ValueError and str(exc) in (
            'unproven response height', 'budget exhausted', 'response budget',
            'body cap', 'missing block', 'block identity', 'future block',
            'denomination', 'inconsistent pool and supply', 'duplicate JSON key',
            'nonfinite JSON', 'unexpected content encoding') else type(exc).__name__
        print(json.dumps({'status': 'NA_PROVA_FET', 'reason': reason}))
        raise SystemExit(1)
