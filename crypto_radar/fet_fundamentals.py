"""Pure candidate for native Fetchhub fundamentals, no HTTP or live integration."""
from datetime import datetime
from decimal import Decimal, localcontext, ROUND_HALF_EVEN
import re

CHAIN = 'fetchhub-4'
DENOM = 'afet'
SCALE = 10**18
HEIGHT_HEADERS = {'x-cosmos-block-height', 'grpc-metadata-x-cosmos-block-height'}


def uint(s):
    if type(s) is not str or not re.fullmatch(r'0|[1-9][0-9]{0,77}', s):
        raise ValueError('invalid unsigned integer')
    return int(s)


def instant(s):
    if type(s) is not str or not re.fullmatch(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,9})?Z', s):
        raise ValueError('invalid UTC timestamp')
    whole, _, fraction = s[:-1].partition('.')
    return datetime.fromisoformat(whole + '+00:00'), int(fraction.ljust(9, '0') or '0')


def exact_fet(n):
    q, r = divmod(n, SCALE)
    return str(q) + ('.' + f'{r:018d}'.rstrip('0') if r else '')


def check_height(headers, expected):
    # Ordered pairs preserve duplicate/conflicting response headers.
    values = [uint(v) for k, v in headers if k.lower() in HEIGHT_HEADERS]
    if not values or any(v != expected for v in values):
        raise ValueError('unproven response height')


def calculate(block, params, supply, pool, *, observed_at, cut):
    """Input block RPC header and three (JSON, header pairs, receipt UTC) tuples.

    Caller must establish transport/source identity, successful status and budget.
    Output is an observational snapshot, not verified historical PIT or circulation.
    Invalid input raises; caller must expose NA, never reuse stale/mixed-height data.
    """
    header = block['result']['block']['header']
    height = uint(header['height'])
    event = instant(header['time'])
    observed = instant(observed_at)
    limit = instant(cut)
    if header['chain_id'] != CHAIN or not height or not event <= observed <= limit:
        raise ValueError('block identity or time')
    previous = observed
    for _, headers, receipt in (params, supply, pool):
        check_height(headers, height)
        t = instant(receipt)
        if not previous <= t <= limit:
            raise ValueError('receipt order or cut')
        previous = t
    if params[0]['params']['bond_denom'] != DENOM or supply[0]['amount']['denom'] != DENOM:
        raise ValueError('denomination')
    total = uint(supply[0]['amount']['amount'])
    bonded = uint(pool[0]['pool']['bonded_tokens'])
    not_bonded = uint(pool[0]['pool']['not_bonded_tokens'])
    if total == 0 or bonded + not_bonded > total:
        raise ValueError('inconsistent pool and supply')
    with localcontext() as ctx:
        ctx.prec = 24
        ctx.rounding = ROUND_HALF_EVEN
        pct = format(Decimal(bonded * 100) / Decimal(total), 'f')
    return dict(chain_id=CHAIN, height=str(height), denom=DENOM, decimals=18,
                block_time=header['time'], known_at=pool[2], pit_real=False,
                native_supply_afet=str(total), bonded_afet=str(bonded),
                not_bonded_pool_afet=str(not_bonded), native_supply_fet=exact_fet(total),
                bonded_fet=exact_fet(bonded), not_bonded_pool_fet=exact_fet(not_bonded),
                bonded_share_pct=pct, bonded_share_ratio={'numerator':str(bonded),'denominator':str(total)},
                population='NATIVE_FETCHHUB_ONLY')
