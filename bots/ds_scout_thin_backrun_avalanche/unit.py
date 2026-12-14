'''ds_scout_thin_backrun_avalanche（scout）：Avalanche で同一ブロック・同一プールの逆方向バックランを打つ稼ぎ手を探す。

型：thin-pool-backrun（notes/sources/nomipoyo.md、試験中）。research レーンで Swap ログ（V2/V3 形式）を読み、
同じブロック・同じプールで方向が反転した 2 本目の Swap の送信者を候補として記録する。自己完結。
'''
import requests

INTERVAL_SEC = 300
ENABLED = True
CALLER = 'ds_scout_thin_backrun_avalanche'
RELAY = 'http://127.0.0.1:8545/research/avalanche'

SWAP_V2 = '0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822'
SWAP_V3 = '0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67'
WAVAX = '0xb31f66aa3c1e785363f0875a1b74e27b85fd66c7'
DEFAULT_WINDOW = 120
MAX_BLOCKS = 300
MAX_TX_FETCH = 50


def _rpc(method, params):
    r = requests.post(RELAY, json={'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params},
                      headers={'X-QD-Caller': CALLER}, timeout=25)
    j = r.json()
    if not isinstance(j, dict):
        raise RuntimeError('bad rpc response')
    if 'error' in j:
        raise RuntimeError(str(j['error'].get('message', 'rpc error'))[:120])
    return j.get('result')


def _decimals(token, cache):
    t = token.lower()
    if t in cache:
        try:
            return int(cache[t])
        except Exception:
            pass
    try:
        res = _rpc('eth_call', [{'to': t, 'data': '0x313ce567'}, 'latest'])
        d = int(res, 16) if res and res != '0x' else 18
        if d < 0 or d > 36:
            d = 18
    except Exception:
        d = 18
    cache[t] = d
    return d


def _pair_tokens(pool, cache):
    p = pool.lower()
    if p in cache:
        v = cache[p]
        if isinstance(v, list) and len(v) >= 2:
            return v[0], v[1]
    try:
        r0 = _rpc('eth_call', [{'to': p, 'data': '0x0dfe1681'}, 'latest']) or ''
        r1 = _rpc('eth_call', [{'to': p, 'data': '0xd21220a7'}, 'latest']) or ''
        t0 = ('0x' + r0[-40:]).lower() if len(r0) >= 42 else ''
        t1 = ('0x' + r1[-40:]).lower() if len(r1) >= 42 else ''
    except Exception:
        t0, t1 = '', ''
    cache[p] = [t0, t1]
    return t0, t1


def _prices(tokens):
    toks = sorted({t.lower() for t in tokens if t})
    if not toks:
        return {}
    coins = ','.join('avax:' + t for t in toks)
    out = {}
    try:
        j = requests.get('https://coins.llama.fi/prices/current/' + coins, timeout=25).json()
        coins_map = j.get('coins', {}) if isinstance(j, dict) else {}
    except Exception:
        return {}
    for t in toks:
        c = coins_map.get('avax:' + t)
        if isinstance(c, dict) and c.get('price'):
            try:
                out[t] = float(c['price'])
            except Exception:
                pass
    return out


def _dir_v2(data):
    try:
        a0in = int(data[2:66], 16)
        a1in = int(data[66:130], 16)
        a0out = int(data[130:194], 16)
        a1out = int(data[194:258], 16)
    except Exception:
        return None
    if a0in > 0 and a1out > 0:
        return 0, a0in, a1out
    if a1in > 0 and a0out > 0:
        return 1, a1in, a0out
    return None


def _dir_v3(data):
    try:
        a0 = int(data[2:66], 16)
        a1 = int(data[66:130], 16)
    except Exception:
        return None
    if a0 >= (1 << 255):
        a0 -= (1 << 256)
    if a1 >= (1 << 255):
        a1 -= (1 << 256)
    if a0 > 0 and a1 <= 0:
        return 0, a0, -a1
    if a1 > 0 and a0 <= 0:
        return 1, a1, -a0
    return None


def step(state):
    errors = 0
    if not isinstance(state, dict):
        state = {}
    pair_cache = state.setdefault('pair_cache', {})
    dec_cache = state.setdefault('dec_cache', {})

    try:
        latest = int(_rpc('eth_blockNumber', []), 16)
    except Exception:
        return {'opportunities': 0, 'est_net_usd': 0.0, 'positive': 0, 'errors': 1, 'earners': []}

    prev = state.get('last_block')
    if prev is None:
        start_block = max(0, latest - DEFAULT_WINDOW)
    else:
        try:
            start_block = max(0, max(int(prev) + 1, latest - MAX_BLOCKS))
        except Exception:
            start_block = max(0, latest - DEFAULT_WINDOW)
    if start_block > latest:
        start_block = latest

    logs = []
    b = start_block
    while b <= latest:
        e = min(latest, b + 49)
        try:
            r = _rpc('eth_getLogs', [{'fromBlock': hex(b), 'toBlock': hex(e),
                                      'topics': [[SWAP_V2, SWAP_V3]]}])
            if isinstance(r, list):
                logs.extend(r)
            else:
                errors += 1
        except Exception:
            errors += 1
        b = e + 1

    groups = {}
    for lg in logs:
        try:
            bb = int(lg['blockNumber'], 16)
            idx = int(lg['logIndex'], 16)
            t0 = lg['topics'][0].lower()
            data = lg.get('data', '0x')
            txh = lg['transactionHash']
            pool = lg['address'].lower()
        except Exception:
            continue
        if t0 == SWAP_V2:
            parsed_dir = _dir_v2(data)
        elif t0 == SWAP_V3:
            parsed_dir = _dir_v3(data)
        else:
            continue
        if not parsed_dir:
            continue
        direction, ain, aout = parsed_dir
        groups.setdefault((bb, pool), []).append((idx, txh, direction, ain, aout))

    candidates = []
    for (bb, pool), items in groups.items():
        items.sort(key=lambda x: x[0])
        for i in range(1, len(items)):
            pv = items[i - 1]
            cu = items[i]
            if pv[2] != cu[2] and pv[1] != cu[1]:
                candidates.append((bb, pool, cu[1], cu[2], cu[3], cu[4]))

    seen = set()
    uniq = []
    for c in candidates:
        key = (c[2], c[1], c[0])
        if key in seen:
            continue
        seen.add(key)
        uniq.append(c)
    uniq.sort(key=lambda x: -x[0])
    uniq = uniq[:MAX_TX_FETCH]

    avax_price = _prices([WAVAX]).get(WAVAX, 0.0)
    if avax_price <= 0:
        errors += 1

    parsed_txs = []
    need_tokens = set()
    for (bb, pool, txh, direction, ain, aout) in uniq:
        try:
            tx = _rpc('eth_getTransactionByHash', [txh])
            if not isinstance(tx, dict):
                continue
            sender = str(tx.get('from', '')).lower()
            if not sender:
                continue
            rec = _rpc('eth_getTransactionReceipt', [txh])
            if not isinstance(rec, dict):
                continue
            gas_used = int(rec.get('gasUsed', '0x0'), 16)
            eff = rec.get('effectiveGasPrice') or rec.get('gasPrice') or '0x0'
            eff_price = int(eff, 16)
        except Exception:
            errors += 1
            continue
        gas_eth = gas_used * eff_price / 1e18
        t0, t1 = _pair_tokens(pool, pair_cache)
        if not t0 or not t1:
            continue
        if direction == 0:
            tin, tout = t0, t1
        else:
            tin, tout = t1, t0
        need_tokens.add(tin)
        need_tokens.add(tout)
        parsed_txs.append((sender, pool, txh, tin, tout, ain, aout, gas_eth))

    prices = _prices(list(need_tokens))
    if not prices and parsed_txs:
        errors += 1

    positives = 0
    window_net = 0.0
    sender_stats = {}
    for (sender, pool, txh, tin, tout, ain, aout, gas_eth) in parsed_txs:
        pin = prices.get(tin, 0.0)
        pout = prices.get(tout, 0.0)
        if pin <= 0 or pout <= 0:
            continue
        din = _decimals(tin, dec_cache)
        dout = _decimals(tout, dec_cache)
        in_usd = ain / (10 ** din) * pin
        out_usd = aout / (10 ** dout) * pout
        profit = out_usd - in_usd
        gas_usd = gas_eth * avax_price
        net = profit - gas_usd
        if net > 0:
            positives += 1
        window_net += net
        st = sender_stats.setdefault(sender, {'count': 0, 'net': 0.0, 'gas': 0.0, 'txs': [], 'pool': pool})
        st['count'] += 1
        st['net'] += net
        st['gas'] += gas_usd
        if txh not in st['txs'] and len(st['txs']) < 5:
            st['txs'].append(txh)

    try:
        blk_end = _rpc('eth_getBlockByNumber', [hex(latest), False])
        blk_start = _rpc('eth_getBlockByNumber', [hex(start_block), False])
        ts_end = int(blk_end.get('timestamp', '0x0'), 16) if isinstance(blk_end, dict) else 0
        ts_start = int(blk_start.get('timestamp', '0x0'), 16) if isinstance(blk_start, dict) else 0
    except Exception:
        ts_end, ts_start = 0, 0
        errors += 1
    span_sec = max(60, ts_end - ts_start) if (ts_end > 0 and ts_start > 0 and ts_end > ts_start) else 300
    scale = 86400.0 / span_sec

    earners = []
    for sender, st in sorted(sender_stats.items(), key=lambda kv: -kv[1]['net'])[:10]:
        earners.append({
            'chain': 'avalanche',
            'address': sender,
            'contract': st['pool'],
            'method': 'thin-pool backrun: 同一ブロック内で同プールに反対方向の Swap（2 本目の送信者）',
            'count_24h': int(round(st['count'] * scale)),
            'est_profit_usd_24h': round(st['net'] * scale, 4),
            'gas_usd_avg': round(st['gas'] / max(1, st['count']), 6),
            'speed_race': 'yes',
            'evidence_tx': st['txs'],
        })

    state['last_block'] = latest
    return {
        'opportunities': len(uniq),
        'est_net_usd': round(window_net, 6),
        'positive': positives,
        'errors': errors,
        'earners': earners,
        'blocks_scanned': max(0, latest - start_block),
        'swap_logs': len(logs),
        'candidates': len(uniq),
        'span_sec': span_sec,
    }
