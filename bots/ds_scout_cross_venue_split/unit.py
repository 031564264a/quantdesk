import json
import time

import requests

INTERVAL_SEC = 900
ENABLED = True
RELAY = 'http://127.0.0.1:8545'
CALLER = 'ds_scout_cross_venue_split'
CHAINS = ['ethereum', 'arbitrum', 'base', 'optimism', 'polygon', 'bsc', 'avalanche']
SYMBOLS = ['USDC', 'USDT', 'DAI', 'WETH']
THRESH = {'USDC': 0.004, 'USDT': 0.004, 'DAI': 0.005, 'WETH': 0.015}
SIZE_USD = 100.0
BRIDGE_FEE_USD = 0.05


def _get(url, params=None, timeout=15):
    headers = {'User-Agent': 'quantdesk-ds-scout', 'X-QD-Caller': CALLER}
    r = requests.get(url, params=params, headers=headers, timeout=timeout)
    r.raise_for_status()
    return r.json()


def _gas_price(chain):
    payload = {'jsonrpc': '2.0', 'id': 1, 'method': 'eth_gasPrice', 'params': []}
    r = requests.post(f'{RELAY}/research/{chain}', json=payload,
                      headers={'X-QD-Caller': CALLER}, timeout=10)
    j = r.json()
    if 'result' not in j:
        return None
    return int(j['result'], 16)


def _native_prices():
    queries = ['WETH', 'WBNB', 'WMATIC', 'WAVAX']
    out = {}
    for q in queries:
        try:
            j = _get('https://api.dexscreener.com/latest/dex/search', {'q': q})
        except Exception:
            continue
        for p in j.get('pairs') or []:
            cid = p.get('chainId')
            if cid not in CHAINS:
                continue
            price = float(p.get('priceUsd') or 0)
            liq = float((p.get('liquidity') or {}).get('usd') or 0)
            if price <= 0 or liq < 100000:
                continue
            if cid not in out or liq > out[cid][1]:
                out[cid] = (price, liq)
    return {c: v[0] for c, v in out.items()}


def _pairs_for_symbol(sym):
    j = _get('https://api.dexscreener.com/latest/dex/search', {'q': sym})
    best = {}
    for p in j.get('pairs') or []:
        cid = p.get('chainId')
        if cid not in CHAINS:
            continue
        base = (p.get('baseToken') or {}).get('symbol', '')
        if base.upper() != sym.upper():
            continue
        price = float(p.get('priceUsd') or 0)
        liq = float((p.get('liquidity') or {}).get('usd') or 0)
        if price <= 0 or liq < 50000:
            continue
        if cid not in best or liq > best[cid]['liq']:
            best[cid] = {
                'chain': cid,
                'price': price,
                'liq': liq,
                'dex': p.get('dexId'),
                'pair': p.get('pairAddress'),
            }
    return best


def step(state):
    errors = 0
    splits = []
    pairs_seen = 0
    chains_seen = set()
    native = _native_prices()
    gas_cache = {}

    def gas_usd(chain):
        if chain not in gas_cache:
            gp = _gas_price(chain)
            np = native.get(chain)
            if gp is None or np is None:
                gas_cache[chain] = None
            else:
                gas_cache[chain] = gp * 150000 / 1e18 * np
        return gas_cache[chain]

    for sym in SYMBOLS:
        try:
            best = _pairs_for_symbol(sym)
        except Exception:
            errors += 1
            continue
        pairs_seen += len(best)
        for v in best.values():
            chains_seen.add(v['chain'])
        if len(best) < 2:
            continue
        items = list(best.values())
        lo = min(items, key=lambda x: x['price'])
        hi = max(items, key=lambda x: x['price'])
        spread = hi['price'] / lo['price'] - 1.0
        if spread < THRESH.get(sym, 0.01):
            continue
        g1 = gas_usd(lo['chain'])
        g2 = gas_usd(hi['chain'])
        if g1 is None or g2 is None:
            g1 = 0.50 if lo['chain'] == 'ethereum' else 0.05
            g2 = 0.50 if hi['chain'] == 'ethereum' else 0.05
            errors += 1
        gross = spread * SIZE_USD
        net = gross - g1 - g2 - BRIDGE_FEE_USD
        splits.append({
            'symbol': sym,
            'buy_chain': lo['chain'],
            'sell_chain': hi['chain'],
            'buy_price': lo['price'],
            'sell_price': hi['price'],
            'spread_pct': round(spread * 100, 4),
            'liquidity_usd_min': round(min(lo['liq'], hi['liq']), 0),
            'size_usd': SIZE_USD,
            'gross_usd': round(gross, 4),
            'gas_usd_buy': round(g1, 4),
            'gas_usd_sell': round(g2, 4),
            'net_usd': round(net, 4),
            'route': 'DEX buy -> bridge -> DEX sell (paper measurement only)',
            'dex_buy': lo['dex'],
            'dex_sell': hi['dex'],
        })

    splits.sort(key=lambda x: x['net_usd'], reverse=True)
    top = splits[:10]
    opportunities = len(splits)
    est = round(sum(s['net_usd'] for s in splits), 4)
    positive = sum(1 for s in splits if s['net_usd'] > 0)
    return {
        'opportunities': opportunities,
        'est_net_usd': est,
        'positive': positive,
        'errors': errors,
        'pairs_seen': pairs_seen,
        'chains_seen': len(chains_seen),
        'max_spread_pct': max([s['spread_pct'] for s in splits], default=0.0),
        'splits': top,
        'earners': [],
    }
