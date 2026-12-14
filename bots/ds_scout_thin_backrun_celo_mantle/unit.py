import json
import time

import requests

INTERVAL_SEC = 1800
ENABLED = True
RELAY = 'http://127.0.0.1:8545'
CALLER = 'ds_scout_thin_backrun_celo_mantle'
CHAINS = ['celo', 'mantle']
SWAP_V2 = '0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822'
SWAP_V3 = '0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67'
TRANSFER = '0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef'
NATIVE_KEY = {'celo': 'coingecko:celo', 'mantle': 'coingecko:mantle'}
BLOCK_SEC = {'celo': 5.0, 'mantle': 2.0}


def rpc(chain, method, params):
    url = f'{RELAY}/research/{chain}'
    payload = {'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params}
    r = requests.post(url, json=payload, headers={'X-QD-Caller': CALLER}, timeout=8)
    j = r.json()
    if 'error' in j:
        raise Exception(str(j['error']))
    return j['result']


def to_signed(h):
    v = int(h, 16)
    if v >= 2 ** 255:
        v -= 2 ** 256
    return v


def scan_logs(chain, start, end):
    logs = []
    errs = 0
    cur = start
    chunk = 30
    while cur <= end:
        to = min(end, cur + chunk - 1)
        try:
            res = rpc(chain, 'eth_getLogs', [{'fromBlock': hex(cur), 'toBlock': hex(to), 'topics': [[SWAP_V2, SWAP_V3]]}])
            logs.extend(res)
            cur = to + 1
        except Exception:
            errs += 1
            if chunk > 5:
                chunk = max(5, chunk // 2)
            else:
                cur = to + 1
    return logs, errs


def parse_swap(log):
    topics = log.get('topics') or []
    if not topics:
        return None
    t0 = topics[0].lower()
    data = log.get('data', '0x')[2:]
    if t0 == SWAP_V2:
        if len(data) < 256:
            return None
        a0in = int(data[0:64], 16)
        a1in = int(data[64:128], 16)
        if a0in > 0:
            d = 1
        elif a1in > 0:
            d = -1
        else:
            return None
    elif t0 == SWAP_V3:
        if len(data) < 320:
            return None
        a0 = to_signed(data[0:64])
        a1 = to_signed(data[64:128])
        if a0 > 0 and a1 < 0:
            d = 1
        elif a0 < 0 and a1 > 0:
            d = -1
        else:
            return None
    else:
        return None
    return {
        'block': int(log.get('blockNumber', '0x0'), 16),
        'idx': int(log.get('logIndex', '0x0'), 16),
        'tx': (log.get('transactionHash') or '').lower(),
        'pool': (log.get('address') or '').lower(),
        'dir': d,
    }


def transfer_net(logs, addr):
    addr = addr.lower()
    net = {}
    for lg in logs:
        topics = lg.get('topics') or []
        if len(topics) < 3 or topics[0].lower() != TRANSFER:
            continue
        fr = '0x' + topics[1][-40:].lower()
        to = '0x' + topics[2][-40:].lower()
        if fr != addr and to != addr:
            continue
        token = (lg.get('address') or '').lower()
        amt = int(lg.get('data', '0x0'), 16)
        if to == addr:
            net[token] = net.get(token, 0) + amt
        if fr == addr:
            net[token] = net.get(token, 0) - amt
    return {k: v for k, v in net.items() if v != 0}


def fetch_prices(keys):
    out = {}
    keys = list(keys)
    for i in range(0, len(keys), 30):
        batch = keys[i:i + 30]
        url = 'https://coins.llama.fi/prices/current/' + ','.join(batch)
        try:
            j = requests.get(url, timeout=10).json()
            out.update(j.get('coins', {}))
        except Exception:
            pass
    return out


def block_ts(chain, num):
    b = rpc(chain, 'eth_getBlockByNumber', [hex(num), False])
    return int(b['timestamp'], 16)


def step(state):
    errors = 0
    opportunities = 0
    positive = 0
    est_net = 0.0
    cand_objs = []
    windows = {}
    dec_cache = state.setdefault('decimals', {})
    for chain in CHAINS:
        try:
            latest = int(rpc(chain, 'eth_blockNumber', []), 16)
        except Exception:
            errors += 1
            continue
        start = max(0, latest - 60)
        windows[chain] = (start, latest)
        logs, errs = scan_logs(chain, start, latest)
        errors += errs
        records = []
        for lg in logs:
            p = parse_swap(lg)
            if p:
                records.append(p)
        by_pool = {}
        for r in records:
            by_pool.setdefault(r['pool'], []).append(r)
        cands = []
        seen_tx = set()
        for pool, arr in by_pool.items():
            arr.sort(key=lambda x: (x['block'], x['idx']))
            for i in range(len(arr)):
                for j in range(i + 1, min(len(arr), i + 6)):
                    if arr[j]['block'] - arr[i]['block'] > 2:
                        break
                    if arr[j]['dir'] == -arr[i]['dir'] and arr[j]['tx'] != arr[i]['tx']:
                        txh = arr[j]['tx']
                        if txh and txh not in seen_tx:
                            seen_tx.add(txh)
                            cands.append({'tx': txh, 'block': arr[j]['block'], 'pool': pool, 'init_block': arr[i]['block']})
        cands.sort(key=lambda x: x['block'], reverse=True)
        cands = cands[:4]
        for c in cands:
            try:
                tx = rpc(chain, 'eth_getTransactionByHash', [c['tx']])
                receipt = rpc(chain, 'eth_getTransactionReceipt', [c['tx']])
            except Exception:
                errors += 1
                continue
            if not tx or not receipt or receipt.get('status') != '0x1':
                continue
            addr = (tx.get('from') or '').lower()
            if not addr:
                continue
            to = (tx.get('to') or '').lower()
            inp = tx.get('input') or '0x'
            selector = inp[:10] if len(inp) >= 10 else '0x'
            net = transfer_net(receipt.get('logs') or [], addr)
            gas_used = int(receipt.get('gasUsed', '0x0'), 16)
            gp = receipt.get('effectiveGasPrice') or tx.get('gasPrice') or '0x0'
            gas_price = int(gp, 16)
            gas_native = (gas_used * gas_price) / 1e18
            cand_objs.append({
                'chain': chain,
                'address': addr,
                'to': to,
                'selector': selector,
                'tx': c['tx'],
                'block': c['block'],
                'init_block': c['init_block'],
                'pool': c['pool'],
                'net': net,
                'gas_native': gas_native,
            })
    opportunities = len(cand_objs)
    keys = set()
    for o in cand_objs:
        keys.add(NATIVE_KEY[o['chain']])
        for token in o['net'].keys():
            keys.add(f"{o['chain']}:{token}")
    prices = fetch_prices(keys)
    for o in cand_objs:
        chain = o['chain']
        native_price = (prices.get(NATIVE_KEY[chain]) or {}).get('price') or 0.0
        gas_usd = o['gas_native'] * native_price
        profit = -gas_usd
        priced_any = False
        for token, amt in o['net'].items():
            k = f'{chain}:{token}'
            p = (prices.get(k) or {}).get('price')
            if p is None:
                continue
            if k not in dec_cache:
                try:
                    res = rpc(chain, 'eth_call', [{'to': token, 'data': '0x313ce567'}, 'latest'])
                    dec = int(res, 16)
                    if dec < 0 or dec > 36:
                        dec = 18
                except Exception:
                    dec = 18
                    errors += 1
                dec_cache[k] = dec
            dec = dec_cache.get(k, 18)
            profit += (amt / (10 ** dec)) * p
            priced_any = True
        if not priced_any:
            continue
        o['profit'] = profit
        o['gas_usd'] = gas_usd
    agg = {}
    for o in cand_objs:
        if 'profit' not in o:
            continue
        key = (o['chain'], o['address'])
        a = agg.get(key)
        if not a:
            a = {
                'chain': o['chain'],
                'address': o['address'],
                'contract': o['to'],
                'count': 0,
                'profit': 0.0,
                'gas': [],
                'txs': [],
                'same': False,
                'pool': o['pool'],
                'selector': o['selector'],
            }
            agg[key] = a
        a['count'] += 1
        a['profit'] += o['profit']
        a['gas'].append(o['gas_usd'])
        if len(a['txs']) < 5:
            a['txs'].append(o['tx'])
        if o['block'] == o['init_block']:
            a['same'] = True
        if not a.get('selector'):
            a['selector'] = o['selector']
        if not a.get('contract'):
            a['contract'] = o['to']
    est_net = sum(o.get('profit', 0.0) for o in cand_objs)
    positive = sum(1 for o in cand_objs if o.get('profit', 0.0) > 0)
    win_by_chain = {}
    for chain, (s, e) in windows.items():
        try:
            t0 = block_ts(chain, s)
            t1 = block_ts(chain, e)
            win_by_chain[chain] = max(1.0, float(t1 - t0))
        except Exception:
            win_by_chain[chain] = max(1.0, (e - s + 1) * BLOCK_SEC.get(chain, 2.0))
    earners = []
    for a in agg.values():
        win = win_by_chain.get(a['chain'], 600.0)
        scale = min(86400.0 / win, 288.0)
        profit_24h = a['profit'] * scale
        if profit_24h <= 0:
            continue
        gas_avg = sum(a['gas']) / len(a['gas']) if a['gas'] else 0.0
        method = f"thin-pool-backrun: pool {a['pool']} で逆方向 Swap の後続 tx（selector {a['selector']} → {a['contract']}）"
        earners.append({
            'chain': a['chain'],
            'address': a['address'],
            'contract': a['contract'],
            'method': method,
            'count_24h': max(1, int(round(a['count'] * scale))),
            'est_profit_usd_24h': round(profit_24h, 4),
            'gas_usd_avg': round(gas_avg, 6),
            'speed_race': 'yes' if a['same'] else 'unknown',
            'evidence_tx': a['txs'][:5],
        })
    earners.sort(key=lambda x: x['est_profit_usd_24h'], reverse=True)
    return {
        'opportunities': opportunities,
        'est_net_usd': round(est_net, 4),
        'positive': positive,
        'errors': errors,
        'chains_scanned': CHAINS,
        'earners': earners[:10],
    }
