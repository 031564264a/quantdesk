'''ds_scout_bridged_lag（scout）：ブリッジ資産の薄いプールの価格ずれと、そこで繰り返し利益を出す相手を探す。

型：bridged-asset-lag（notes/sources/nomipoyo.md、試験中）。
- dexscreener で各チェーンのブリッジ資産（USDC.e 等）の薄いプールを拾い、本拠地 ethereum の価格と比べる。
- ずれ 0.5%〜20% の薄いプールの Swap ログを research レーンで読み、同じ送信者が繰り返しスワップしていれば
  receipt の ERC20 純増×llama 実価格 − 実測ガス を出す。
- 読むだけ。署名・送信・割り込みはしない。
'''
import math
import time
from collections import defaultdict

import requests

INTERVAL_SEC = 1800
ENABLED = True
RELAY = 'http://127.0.0.1:8545'
CALLER = 'ds_scout_bridged_lag'

TRANSFER = '0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef'
SWAP_V2 = '0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822'
SWAP_V3 = '0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67'
DEX_TOKENS = 'https://api.dexscreener.com/latest/dex/tokens/'
LLAMA = 'https://coins.llama.fi/prices/current/'

REF = {
    'USDC': ('ethereum', '0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48'),
    'USDT': ('ethereum', '0xdac17f958d2ee523a2206206994597c13d831ec7'),
    'WETH': ('ethereum', '0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2'),
    'WBTC': ('ethereum', '0x2260fac5e5542a773aa44fbcfedf7c193bc2c599'),
    'DAI': ('ethereum', '0x6b175474e89094c44da98b954eedeac495271d0f'),
}

CHAINS = {
    'arbitrum': {
        'dex_chain': 'arbitrum', 'block_time': 0.25, 'window': 1200,
        'native': '0x0000000000000000000000000000000000000000',
        'wrapped': '0x82af49447d8a07e3bd95bd0d56f35241523fbab1',
        'tokens': [
            ('USDC.e', '0xff970a61a04b1ca14834a43f5de4533ebddb5cc8', 'USDC', 6),
            ('USDT', '0xfd086bc7cd5c481dcc9c85ebe478a1c0b69fcbb9', 'USDT', 6),
            ('DAI', '0xda10009cbd5d07dd0cecc66161fc93d7c9000da1', 'DAI', 18),
        ],
    },
    'optimism': {
        'dex_chain': 'optimism', 'block_time': 2.0, 'window': 1200,
        'native': '0x0000000000000000000000000000000000000000',
        'wrapped': '0x4200000000000000000000000000000000000006',
        'tokens': [
            ('USDC.e', '0x7f5c764cbc14f9669b88837ca1490cca17c31607', 'USDC', 6),
            ('USDT', '0x94b008aa00579c1307b0ef2c499ad98a8ce58e58', 'USDT', 6),
            ('WBTC', '0x68f180fcce6836688e9084f035309e29bf0a2095', 'WBTC', 8),
        ],
    },
    'polygon': {
        'dex_chain': 'polygon', 'block_time': 2.1, 'window': 600,
        'native': '0x0000000000000000000000000000000000000000',
        'wrapped': '0x0d500b1d8e8ef31e21c99d1db9a6444d3adf1270',
        'tokens': [
            ('USDC.e', '0x2791bca1f2de4661ed88a30c99a7a9449aa84174', 'USDC', 6),
            ('USDT', '0xc2132d05d31c914a87c6611c10748aeb04b58e8f', 'USDT', 6),
            ('WETH', '0x7ceb23fd6bc0add59e62ac25578270cff1b9f619', 'WETH', 18),
            ('WBTC', '0x1bfd67037b42cf73acf2047067bd4f2c47d9bfd6', 'WBTC', 8),
        ],
    },
    'base': {
        'dex_chain': 'base', 'block_time': 2.0, 'window': 1200,
        'native': '0x0000000000000000000000000000000000000000',
        'wrapped': '0x4200000000000000000000000000000000000006',
        'tokens': [
            ('USDbC', '0xd9aaec86b65d86f6a7b5b1b0c42ffa531710b6ca', 'USDC', 6),
            ('WETH', '0x4200000000000000000000000000000000000006', 'WETH', 18),
        ],
    },
}

EXTRA_DECIMALS = {
    'arbitrum': {'0xaf88d065e77c8cc2239327c5edb3a432268e5831': 6,
                 '0x2f2a2543b76a4166549f7aab2e75bef0aefc5b0f': 8},
    'optimism': {'0x0b2c639c533813f4aa9d7837caf62653d097ff85': 6,
                 '0xda10009cbd5d07dd0cecc66161fc93d7c9000da1': 18},
    'polygon': {'0x3c499c542cef5e3811e1192ce70d8cc03d5c3359': 6,
                '0x8f3cf7ad23cd3cad954b3e8d0c6a6c6c1e1a4b6f': 18},
    'base': {'0x833589fcd6edb6e08f4c7c32d4f71b54bda02913': 6},
}


def _hdr():
    return {'X-QD-Caller': CALLER}


def rpc(chain, method, params, timeout=8):
    r = requests.post(f'{RELAY}/research/{chain}',
                      json={'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params},
                      headers=_hdr(), timeout=timeout)
    j = r.json()
    if j.get('error'):
        raise RuntimeError(str(j['error'])[:160])
    return j.get('result')


def dex_pairs(token, timeout=8):
    r = requests.get(DEX_TOKENS + token, headers=_hdr(), timeout=timeout)
    j = r.json() or {}
    out = []
    for p in (j.get('pairs') or []):
        try:
            liq = float((p.get('liquidity') or {}).get('usd') or 0)
            px = float(p.get('priceUsd') or 0)
        except Exception:
            continue
        pa = p.get('pairAddress')
        ci = p.get('chainId')
        if px > 0 and liq > 0 and pa and ci:
            out.append({'chainId': ci, 'pair': pa.lower(), 'liq': liq, 'price': px})
    return out


def ref_price(ref_chain, ref_token, cache):
    k = ref_chain + ':' + ref_token.lower()
    if k in cache:
        return cache[k]
    best_px, best_liq = 0.0, 0.0
    try:
        for p in dex_pairs(ref_token):
            if p['chainId'] == ref_chain and p['liq'] > best_liq:
                best_liq = p['liq']
                best_px = p['price']
    except Exception:
        best_px = 0.0
    cache[k] = best_px
    return best_px


def llama_prices(keys, timeout=8):
    out = {}
    for i in range(0, len(keys), 80):
        part = keys[i:i + 80]
        try:
            r = requests.get(LLAMA + ','.join(part), headers=_hdr(), timeout=timeout)
            j = r.json() or {}
        except Exception:
            continue
        for k, v in (j.get('coins') or {}).items():
            try:
                px = float(v.get('price') or 0)
            except Exception:
                px = 0.0
            if px > 0:
                out[k.lower()] = px
    return out


def get_decimals(chain, token, dec_cache, budget):
    k = chain + ':' + token
    if k in dec_cache:
        try:
            return int(dec_cache[k])
        except Exception:
            pass
    if budget[0] <= 0:
        return None
    budget[0] -= 1
    d = None
    try:
        res = rpc(chain, 'eth_call', [{'to': token, 'data': '0x313ce567'}, 'latest'], timeout=5)
        if res and res != '0x':
            d = int(res, 16)
    except Exception:
        d = None
    if d is None or d < 0 or d > 36:
        return None
    dec_cache[k] = d
    return d


def preload_decimals(chain, cfg, dec_cache):
    for _sym, addr, _refsym, dec in cfg['tokens']:
        dec_cache[chain + ':' + addr.lower()] = dec
    dec_cache[chain + ':' + cfg['wrapped'].lower()] = 18
    for a, d in EXTRA_DECIMALS.get(chain, {}).items():
        key = chain + ':' + a.lower()
        if key not in dec_cache:
            dec_cache[key] = d


def get_swap_logs(chain, pool, latest, window):
    frm = max(0, latest - int(window))
    base = {'fromBlock': hex(frm), 'toBlock': hex(latest), 'address': pool}
    try:
        logs = rpc(chain, 'eth_getLogs', [dict(base, topics=[[SWAP_V2, SWAP_V3]])], timeout=10)
        return (logs or []), True
    except Exception:
        pass
    for t in (SWAP_V3, SWAP_V2):
        try:
            logs = rpc(chain, 'eth_getLogs', [dict(base, topics=[t])], timeout=10)
            return (logs or []), True
        except Exception:
            continue
    return [], False


def eval_receipt(chain, txh, sender, dec_cache, price_cache, native, wrapped, budget):
    rc = rpc(chain, 'eth_getTransactionReceipt', [txh])
    if not rc:
        return None
    deltas = {}
    for lg in (rc.get('logs') or []):
        tps = lg.get('topics') or []
        if len(tps) != 3 or tps[0].lower() != TRANSFER:
            continue
        tok = (lg.get('address') or '').lower()
        if not tok:
            continue
        fr = '0x' + tps[1][-40:].lower()
        to = '0x' + tps[2][-40:].lower()
        try:
            amt = int(lg.get('data') or '0x0', 16)
        except Exception:
            continue
        d = 0
        if to == sender:
            d += amt
        if fr == sender:
            d -= amt
        if d:
            deltas[tok] = deltas.get(tok, 0) + d
    if not deltas:
        return {'net': 0.0, 'priced': False, 'gas': 0.0}
    decs = {}
    for t in deltas:
        dd = get_decimals(chain, t, dec_cache, budget)
        if dd is None:
            return {'net': 0.0, 'priced': False, 'gas': 0.0}
        decs[t] = dd
    keys = [chain + ':' + t for t in deltas]
    keys.append(chain + ':' + native.lower())
    keys.append(chain + ':' + wrapped.lower())
    need = [k for k in keys if k.lower() not in price_cache]
    if need:
        got = llama_prices(need)
        for k in need:
            price_cache[k.lower()] = got.get(k.lower(), 0.0)
    gross = 0.0
    for t, raw in deltas.items():
        px = price_cache.get((chain + ':' + t).lower(), 0.0)
        if px <= 0:
            return {'net': 0.0, 'priced': False, 'gas': 0.0}
        gross += raw / float(10 ** decs[t]) * px
    gas = 0.0
    try:
        gu = int(rc.get('gasUsed') or '0x0', 16)
        gp = int(rc.get('effectiveGasPrice') or rc.get('gasPrice') or '0x0', 16)
        if gu > 0 and gp > 0:
            native_px = price_cache.get((chain + ':' + native.lower()).lower(), 0.0)
            if native_px <= 0:
                native_px = price_cache.get((chain + ':' + wrapped.lower()).lower(), 0.0)
            gas = gu * gp / 1e18 * native_px
    except Exception:
        gas = 0.0
    return {'net': gross - gas, 'priced': True, 'gas': gas}


def step(state):
    t0 = time.time()
    errors = 0
    dec_cache = state.setdefault('decimals', {})
    budget = [12]
    price_cache = {}
    ref_cache = {}
    earners = []
    pools_info = []
    chains_ok = 0
    pools_scanned = 0
    opps = 0
    net_sum = 0.0
    positive = 0

    for chain, cfg in CHAINS.items():
        if time.time() - t0 > 20:
            break
        preload_decimals(chain, cfg, dec_cache)
        try:
            latest = int(rpc(chain, 'eth_blockNumber', []), 16)
            chains_ok += 1
        except Exception:
            errors += 1
            continue

        pcands = []
        for sym, addr, refsym, _dec in cfg['tokens']:
            if time.time() - t0 > 22:
                break
            try:
                pairs = dex_pairs(addr)
            except Exception:
                errors += 1
                continue
            rc, rt = REF[refsym]
            rpx = ref_price(rc, rt, ref_cache)
            if rpx <= 0:
                continue
            for p in pairs:
                if p['chainId'] != cfg['dex_chain']:
                    continue
                if p['liq'] < 5000 or p['liq'] > 3000000:
                    continue
                dev = (p['price'] - rpx) / rpx
                if 0.005 <= abs(dev) <= 0.20:
                    pcands.append({'pair': p['pair'], 'sym': sym, 'dev': dev, 'liq': p['liq']})
        pcands.sort(key=lambda x: abs(x['dev']) * math.log10(1.0 + x['liq']), reverse=True)

        for pc in pcands[:2]:
            if time.time() - t0 > 25 or pools_scanned >= 5:
                break
            pools_scanned += 1
            pools_info.append({'chain': chain, 'pool': pc['pair'], 'sym': pc['sym'],
                               'dev_pct': round(pc['dev'] * 100.0, 3), 'liq_usd': int(pc['liq'])})
            logs, ok = get_swap_logs(chain, pc['pair'], latest, cfg['window'])
            if not ok:
                errors += 1
                continue

            txhs = []
            seen = set()
            for lg in logs[:400]:
                h = (lg.get('transactionHash') or '').lower()
                if h and h not in seen:
                    seen.add(h)
                    txhs.append(h)
                if len(txhs) >= 8:
                    break

            sender_counts = defaultdict(int)
            sender_txs = defaultdict(list)
            sender_contract = {}
            for h in txhs:
                if time.time() - t0 > 27:
                    break
                try:
                    tx = rpc(chain, 'eth_getTransactionByHash', [h])
                except Exception:
                    errors += 1
                    continue
                if not tx:
                    continue
                frm = (tx.get('from') or '').lower()
                if not frm:
                    continue
                sender_counts[frm] += 1
                if len(sender_txs[frm]) < 2:
                    sender_txs[frm].append(h)
                tto = (tx.get('to') or '').lower()
                if tto and frm not in sender_contract:
                    sender_contract[frm] = tto

            cands = sorted([(s, c) for s, c in sender_counts.items() if c >= 2],
                           key=lambda x: -x[1])
            for sender, cnt in cands[:2]:
                if time.time() - t0 > 29:
                    break
                nets = []
                gasses = []
                ev = []
                for h in sender_txs[sender]:
                    if time.time() - t0 > 32:
                        break
                    try:
                        r = eval_receipt(chain, h, sender, dec_cache, price_cache,
                                         cfg['native'], cfg['wrapped'], budget)
                    except Exception:
                        errors += 1
                        continue
                    if not r or not r['priced']:
                        continue
                    nets.append(r['net'])
                    gasses.append(r['gas'])
                    ev.append(h)
                if not nets:
                    continue
                opps += len(nets)
                net_sum += sum(nets)
                positive += sum(1 for n in nets if n > 0)
                avg = sum(nets) / float(len(nets))
                if avg <= 0:
                    continue
                scale = 86400.0 / max(1.0, cfg['window'] * cfg['block_time'])
                est24 = avg * cnt * scale
                method = ('ブリッジ資産 %s の薄いプール（%s）で繰り返しスワップ。'
                          'プール価格は本拠地 ethereum 比 %.2f%% ずれ（liq $%d）。'
                          '利益＝receipt の ERC20 純増×llama 実価格−実測ガス'
                          % (pc['sym'], pc['pair'], pc['dev'] * 100.0, int(pc['liq'])))
                earners.append({
                    'chain': chain,
                    'address': sender,
                    'contract': sender_contract.get(sender, pc['pair']),
                    'method': method,
                    'count_24h': int(round(cnt * scale)),
                    'est_profit_usd_24h': round(est24, 4),
                    'gas_usd_avg': round(sum(gasses) / float(len(gasses)), 6),
                    'speed_race': 'unknown',
                    'evaluated_txs': len(nets),
                    'positive_share': round(sum(1 for n in nets if n > 0) / float(len(nets)), 3),
                    'evidence_tx': ev[:2],
                })

    earners.sort(key=lambda e: -e.get('est_profit_usd_24h', 0.0))
    return {
        'opportunities': opps,
        'est_net_usd': round(net_sum, 4),
        'positive': positive,
        'errors': errors,
        'earners': earners[:10],
        'earners_count': len(earners),
        'pools': pools_info[:8],
        'pools_scanned': pools_scanned,
        'chains_ok': chains_ok,
        'sec': round(time.time() - t0, 2),
    }
