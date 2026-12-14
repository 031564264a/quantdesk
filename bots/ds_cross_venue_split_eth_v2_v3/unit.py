# ds_cross_venue_split_eth_v2_v3
# 根拠: notes/earners/ethereum-0x4313c378.md（0x4313c378... が Uniswap V2/V3 の WETH/USDC で反復スワップ）
import json
import time
from decimal import Decimal, getcontext

import requests

INTERVAL_SEC = 300
ENABLED = True
RELAY = 'http://127.0.0.1:8545/paper/ethereum'
CALLER = 'ds_cross_venue_split_eth_v2_v3'
HEADERS = {'Content-Type': 'application/json', 'X-QD-Caller': CALLER}
TRADE_USD = Decimal('100')
SLIPPAGE = Decimal('0.001')
GAS_UNITS = 300000
Q96 = Decimal(2) ** 96

VENUES = [
    {'name': 'uniswap_v2_usdc_weth', 'kind': 'v2', 'addr': '0xb4e16d0168e52d35cacd2c6185b44281ec28c9dc', 'fee': Decimal('0.003')},
    {'name': 'uniswap_v3_005_usdc_weth', 'kind': 'v3', 'addr': '0x88e6a0c2ddd26feeb64f039a2c41296fcb3f5640', 'fee': Decimal('0.0005')},
    {'name': 'uniswap_v3_030_usdc_weth', 'kind': 'v3', 'addr': '0x8ad599c3a0ff1de082011efddc58f1908eb6e6d8', 'fee': Decimal('0.003')},
]

getcontext().prec = 50


def _rpc(method, params):
    r = requests.post(RELAY, headers=HEADERS, json={'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params}, timeout=8)
    r.raise_for_status()
    j = r.json()
    if 'error' in j:
        raise RuntimeError(str(j['error']))
    return j['result']


def _eth_call(to, data):
    return _rpc('eth_call', [{'to': to, 'data': data}, 'latest'])


def _v3_price(addr):
    res = _eth_call(addr, '0x3850c7bd')
    sqrt_price_x96 = int(res[2:66], 16)
    if sqrt_price_x96 <= 0:
        raise ValueError('zero sqrtPriceX96')
    sqrtp = Decimal(sqrt_price_x96)
    raw = (sqrtp / Q96) ** 2
    if raw <= 0:
        raise ValueError('zero raw price')
    price = (Decimal(10) ** 12) / raw
    if price < Decimal('10') or price > Decimal('1000000'):
        raise ValueError('implausible v3 price')
    return price


def _v2_price(addr):
    res = _eth_call(addr, '0x0902f1ac')
    r0 = int(res[2:66], 16)
    r1 = int(res[66:130], 16)
    if r0 <= 0 or r1 <= 0:
        raise ValueError('zero reserve')
    price = Decimal(r0) * (Decimal(10) ** 12) / Decimal(r1)
    if price < Decimal('10') or price > Decimal('1000000'):
        raise ValueError('implausible v2 price')
    return price


def step(state):
    errors = 0
    prices = {}
    for v in VENUES:
        try:
            if v['kind'] == 'v3':
                prices[v['name']] = _v3_price(v['addr'])
            else:
                prices[v['name']] = _v2_price(v['addr'])
        except Exception:
            errors += 1

    gas_ok = True
    try:
        gas_wei = int(_rpc('eth_gasPrice', []), 16)
    except Exception:
        gas_wei = 0
        gas_ok = False
        errors += 1

    if len(prices) < 2 or not gas_ok or gas_wei <= 0:
        return {
            'opportunities': 0,
            'est_net_usd': 0.0,
            'positive': 0,
            'errors': errors,
            'prices_usdc_per_weth': {k: round(float(v), 4) for k, v in prices.items()},
            'reason': 'not_enough_data',
        }

    eth_usd = prices.get('uniswap_v3_005_usdc_weth')
    if eth_usd is None:
        vals = sorted(prices.values())
        eth_usd = vals[len(vals) // 2]
    gas_usd = Decimal(GAS_UNITS) * Decimal(gas_wei) / (Decimal(10) ** 18) * eth_usd

    names = list(prices.keys())
    fee_by_name = {v['name']: v['fee'] for v in VENUES}
    pairs = []
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            n1, n2 = names[i], names[j]
            p1, p2 = prices[n1], prices[n2]
            low = min(p1, p2)
            high = max(p1, p2)
            spread = (high - low) / low
            spread_bps = spread * Decimal(10000)
            fee = fee_by_name[n1] + fee_by_name[n2]
            gross = TRADE_USD * spread
            fee_usd = TRADE_USD * fee
            slip_usd = TRADE_USD * SLIPPAGE
            net = gross - fee_usd - slip_usd - gas_usd
            rec = {
                'pair': [n1, n2],
                'low': n1 if p1 <= p2 else n2,
                'high': n2 if p1 <= p2 else n1,
                'spread_bps': round(float(spread_bps), 3),
                'fees_pct': round(float(fee * Decimal(100)), 4),
                'gross_usd': round(float(gross), 6),
                'fee_usd': round(float(fee_usd), 6),
                'slippage_usd': round(float(slip_usd), 6),
                'gas_usd': round(float(gas_usd), 6),
                'net_usd': round(float(net), 6),
                'candidate': bool(spread > fee + SLIPPAGE),
            }
            pairs.append(rec)

    best = max(pairs, key=lambda x: x['net_usd'])
    opportunity = 1 if any(p['candidate'] for p in pairs) else 0
    est_net = best['net_usd'] if opportunity else 0.0
    positive = 1 if opportunity and best['net_usd'] > 0 else 0

    hist = state.setdefault('spread_bps_hist', [])
    hist.append(best['spread_bps'])
    state['spread_bps_hist'] = hist[-288:]

    return {
        'opportunities': opportunity,
        'est_net_usd': est_net,
        'positive': positive,
        'errors': errors,
        'trade_usd': float(TRADE_USD),
        'eth_usd': round(float(eth_usd), 4),
        'gas_gwei': round(gas_wei / 1e9, 4),
        'gas_usd': round(float(gas_usd), 6),
        'prices_usdc_per_weth': {k: round(float(v), 4) for k, v in prices.items()},
        'best_pair': best,
        'pairs': pairs,
        'spread_bps': best['spread_bps'],
        'ts': int(time.time()),
    }
