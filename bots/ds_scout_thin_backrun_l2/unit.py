'''ds_scout_thin_backrun_l2（scout、thin-pool-backrun 型・試験中）

過疎 L2 の Uniswap V3 系 Swap ログから「1 本の取引でプール価格が 2% 以上歪み、数ブロック以内に
別の EOA が逆方向のスワップで戻している」取引（バックラン）を探し、実行アドレスを記録する。
notes/sources/nomipoyo.md の型（大口で歪んだ薄いプールのバックラン）に沿う。署名・送金はしない。
'''
import time

import requests

INTERVAL_SEC = 900
ENABLED = True
CALLER = 'ds_scout_thin_backrun_l2'
RELAY = 'http://127.0.0.1:8545'

TOPIC_V3_SWAP = '0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67'
CHAINS = ['unichain', 'ink', 'soneium', 'bob', 'mode', 'worldchain']
CHAIN_PER_STEP = 2
WINDOW = 60
MAX_LOGS = 4000
DISTORT_MIN = 0.02
REVERT_MIN = 0.5
MAX_BLOCK_GAP = 4
MAX_CANDS_PER_CHAIN = 4
MAX_EARNERS = 10
TIMEOUT = 20

GECKO_NET = {
    'unichain': 'unichain',
    'ink': 'ink',
    'soneium': 'soneium',
    'bob': 'bob',
    'mode': 'mode',
    'worldchain': 'world-chain',
    'base': 'base',
    'optimism': 'optimism',
    'arbitrum': 'arbitrum',
}
NATIVE_COIN = {
    'unichain': 'coingecko:ethereum',
    'ink': 'coingecko:ethereum',
    'soneium': 'coingecko:ethereum',
    'bob': 'coingecko:ethereum',
    'mode': 'coingecko:ethereum',
    'worldchain': 'coingecko:ethereum',
}


def _rpc(chain, method, params, lane='research'):
    r = requests.post(
        f'{RELAY}/{lane}/{chain}',
        json={'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params},
        headers={'X-QD-Caller': CALLER},
        timeout=TIMEOUT,
    )
    j = r.json()
    if isinstance(j, dict) and j.get('error'):
        raise RuntimeError(str(j['error'])[:160])
    return j.get('result')


def _known_chains():
    try:
        j = requests.get(RELAY + '/', timeout=10).json()
        c = j.get('chains')
        if isinstance(c, list) and c:
            return set(c)
    except Exception:
        pass
    return None


def _native_usd(chain, state):
    cache = state.setdefault('native_usd', {})
    rec = cache.get(chain)
    if rec and time.time() - rec[1] < 1800:
        return rec[0]
    cid = NATIVE_COIN.get(chain)
    if not cid:
        return None
    try:
        j = requests.get(f'https://coins.llama.fi/prices/current/{cid}', timeout=TIMEOUT).json()
        price = float(j['coins'][cid]['price'])
    except Exception:
        return None
    cache[chain] = [price, time.time()]
    return price


def _pool_tokens(chain, pool, state):
    cache = state.setdefault('pool_tokens', {})
    k = f'{chain}:{pool}'
    if k in cache:
        return cache[k]
    t0, t1 = None, None
    try:
        r0 = _rpc(chain, 'eth_call', [{'to': pool, 'data': '0x0dfe1681'}, 'latest'])
        if isinstance(r0, str) and len(r0) >= 42:
            t0 = '0x' + r0[-40:].lower()
        r1 = _rpc(chain, 'eth_call', [{'to': pool, 'data': '0xd21220a7'}, 'latest'])
        if isinstance(r1, str) and len(r1) >= 42:
            t1 = '0x' + r1[-40:].lower()
    except Exception:
        pass
    cache[k] = [t0, t1]
    return t0, t1


def _decimals(chain, token, state):
    cache = state.setdefault('decimals', {})
    k = f'{chain}:{token}'
    if k in cache:
        return cache[k]
    d = 18
    try:
        r = _rpc(chain, 'eth_call', [{'to': token, 'data': '0x313ce567'}, 'latest'])
        if isinstance(r, str) and r not in ('0x', ''):
            v = int(r, 16)
            if 0 <= v <= 36:
                d = v
    except Exception:
        pass
    cache[k] = d
    return d


def _pool_prices(chain, pool, state):
    cache = state.setdefault('pool_price', {})
    k = f'{chain}:{pool}'
    rec = cache.get(k)
    if rec and time.time() - rec[0] < 600:
        return rec[1]
    net = GECKO_NET.get(chain)
    if not net:
        return None
    out = None
    try:
        r = requests.get(
            f'https://api.geckoterminal.com/api/v2/networks/{net}/pools/{pool}',
            headers={'accept': 'application/json'},
            timeout=TIMEOUT,
        )
        d = r.json()['data']
        attrs = d.get('attributes', {})
        base_addr = None
        try:
            base_addr = d['relationships']['base_token']['data']['id'].split('_', 1)[1].lower()
        except Exception:
            pass
        bp = attrs.get('base_token_price_usd')
        qp = attrs.get('quote_token_price_usd')
        out = {
            'base_price': float(bp) if bp not in (None, '') else None,
            'quote_price': float(qp) if qp not in (None, '') else None,
            'base_addr': base_addr,
        }
    except Exception:
        out = None
    cache[k] = [time.time(), out]
    return out


def _scan_chain(chain):
    res = {'chain': chain, 'swaps': 0, 'pools': 0, 'backruns': [], 'err': 0}
    try:
        head = int(_rpc(chain, 'eth_blockNumber', []), 16)
    except Exception:
        res['err'] = 1
        return res
    frm = max(0, head - WINDOW)
    try:
        logs = _rpc(chain, 'eth_getLogs', [{'fromBlock': hex(frm), 'toBlock': hex(head), 'topics': [TOPIC_V3_SWAP]}])
    except Exception:
        res['err'] = 1
        return res
    if not isinstance(logs, list):
        res['err'] = 1
        return res
    if len(logs) > MAX_LOGS:
        logs = logs[-MAX_LOGS:]
    res['swaps'] = len(logs)
    pools = {}
    for lg in logs:
        try:
            pool = lg['address'].lower()
            d = lg['data']
            if d.startswith('0x'):
                d = d[2:]
            if len(d) < 320:
                continue
            a0 = int(d[0:64], 16)
            if a0 >= 2 ** 255:
                a0 -= 2 ** 256
            a1 = int(d[64:128], 16)
            if a1 >= 2 ** 255:
                a1 -= 2 ** 256
            sq = int(d[128:192], 16)
            if sq <= 0:
                continue
            price = (sq / 2 ** 96) ** 2
            if price <= 0 or price != price:
                continue
            item = {
                'pool': pool,
                'tx': lg['transactionHash'].lower(),
                'block': int(lg['blockNumber'], 16),
                'logIndex': int(lg['logIndex'], 16),
                'a0': a0,
                'a1': a1,
                'price': price,
            }
            pools.setdefault(pool, []).append(item)
        except Exception:
            continue
    res['pools'] = len(pools)
    cands = []
    for pool, arr in pools.items():
        if len(arr) < 3:
            continue
        arr.sort(key=lambda x: (x['block'], x['logIndex']))
        seen_tx = set()
        for i in range(1, len(arr)):
            tx = arr[i]['tx']
            if tx in seen_tx:
                continue
            if arr[i - 1]['tx'] == tx:
                continue
            seen_tx.add(tx)
            i_end = i
            while i_end + 1 < len(arr) and arr[i_end + 1]['tx'] == tx:
                i_end += 1
            p_prev = arr[i - 1]['price']
            p_cur = arr[i_end]['price']
            if p_prev <= 0 or p_cur <= 0:
                continue
            chg = p_cur / p_prev - 1.0
            if abs(chg) < DISTORT_MIN:
                continue
            j = i_end + 1
            if j >= len(arr):
                continue
            back = arr[j]
            if back['tx'] == tx:
                continue
            j_end = j
            while j_end + 1 < len(arr) and arr[j_end + 1]['tx'] == back['tx']:
                j_end += 1
            p_back = arr[j_end]['price']
            denom = p_cur - p_prev
            if abs(denom) < 1e-18:
                continue
            revert_ratio = -(p_back - p_cur) / denom
            if revert_ratio < REVERT_MIN:
                continue
            block_gap = back['block'] - arr[i_end]['block']
            if block_gap < 0 or block_gap > MAX_BLOCK_GAP:
                continue
            cands.append({
                'pool': pool,
                'back_tx': back['tx'],
                'distort_pct': chg,
                'revert_ratio': revert_ratio,
                'block_gap': block_gap,
                'a0': back['a0'],
                'a1': back['a1'],
            })
            if len(cands) >= MAX_CANDS_PER_CHAIN * 3:
                break
        if len(cands) >= MAX_CANDS_PER_CHAIN * 3:
            break
    cands.sort(key=lambda x: -abs(x['distort_pct']))
    picked = []
    seen_back = set()
    for c in cands:
        if c['back_tx'] in seen_back:
            continue
        seen_back.add(c['back_tx'])
        picked.append(c)
        if len(picked) >= MAX_CANDS_PER_CHAIN:
            break
    res['backruns'] = picked
    return res


def _enrich(chain, cand, state):
    try:
        tx = _rpc(chain, 'eth_getTransactionByHash', [cand['back_tx']])
    except Exception:
        return None
    if not isinstance(tx, dict):
        return None
    sender = (tx.get('from') or '').lower()
    if not sender:
        return None
    try:
        rc = _rpc(chain, 'eth_getTransactionReceipt', [cand['back_tx']])
    except Exception:
        rc = None
    gas_used = 0
    gas_price = 0
    if isinstance(rc, dict):
        try:
            gas_used = int(rc.get('gasUsed', '0x0'), 16)
        except Exception:
            gas_used = 0
        egp = rc.get('effectiveGasPrice')
        if isinstance(egp, str) and egp not in ('', '0x'):
            try:
                gas_price = int(egp, 16)
            except Exception:
                gas_price = 0
    if gas_price == 0:
        gp = tx.get('gasPrice')
        if isinstance(gp, str) and gp not in ('', '0x'):
            try:
                gas_price = int(gp, 16)
            except Exception:
                gas_price = 0
    native_usd = _native_usd(chain, state) or 0.0
    gas_usd = (gas_used * gas_price / 1e18 * native_usd) if (gas_used and gas_price) else 0.0

    t0, t1 = _pool_tokens(chain, cand['pool'], state)
    pp = _pool_prices(chain, cand['pool'], state)
    price0 = None
    price1 = None
    if pp and t0:
        if pp.get('base_addr') and pp['base_addr'] == t0:
            price0 = pp.get('base_price')
            price1 = pp.get('quote_price')
        else:
            price0 = pp.get('quote_price')
            price1 = pp.get('base_price')
    paid = 0.0
    a0 = cand['a0']
    a1 = cand['a1']
    if price0 is not None and t0:
        d0 = _decimals(chain, t0, state)
        amt0 = a0 / (10 ** d0)
        if amt0 > 0:
            paid += amt0 * price0
    if price1 is not None and t1:
        d1 = _decimals(chain, t1, state)
        amt1 = a1 / (10 ** d1)
        if amt1 > 0:
            paid += amt1 * price1
    if paid <= 0:
        return None
    gross = paid * abs(cand['distort_pct']) * 0.5
    fee = paid * 0.001
    profit = gross - fee - gas_usd
    return {
        'chain': chain,
        'address': sender,
        'pool': cand['pool'],
        'profit': profit,
        'gas_usd': gas_usd,
        'distort_pct': cand['distort_pct'],
        'revert_ratio': cand['revert_ratio'],
        'block_gap': cand['block_gap'],
        'tx': cand['back_tx'],
    }


def step(state):
    t0 = time.time()
    deadline = t0 + 45
    errors = 0
    known = _known_chains()
    chains_all = [c for c in CHAINS if (known is None or c in known)]
    if not chains_all:
        chains_all = list(CHAINS)
    cur = int(state.get('cursor', 0)) % len(chains_all)
    pick = [chains_all[(cur + i) % len(chains_all)] for i in range(min(CHAIN_PER_STEP, len(chains_all)))]
    state['cursor'] = (cur + len(pick)) % len(chains_all)

    total_swaps = 0
    total_pools = 0
    n_backruns = 0
    n_pos = 0
    profit_sum = 0.0
    summ = {}

    for chain in pick:
        if time.time() > deadline:
            break
        try:
            scan = _scan_chain(chain)
        except Exception:
            errors += 1
            continue
        errors += scan.get('err', 0)
        total_swaps += scan.get('swaps', 0)
        total_pools += scan.get('pools', 0)
        for cand in scan.get('backruns', []):
            if time.time() > deadline:
                break
            n_backruns += 1
            try:
                ev = _enrich(chain, cand, state)
            except Exception:
                errors += 1
                continue
            if not ev:
                continue
            key = (chain, ev['address'])
            rec = summ.setdefault(key, {
                'chain': chain,
                'address': ev['address'],
                'contract': ev['pool'],
                'count': 0,
                'profit': 0.0,
                'gas': [],
                'txs': [],
            })
            rec['count'] += 1
            rec['profit'] += ev['profit']
            rec['gas'].append(ev['gas_usd'])
            if ev['tx'] not in rec['txs'] and len(rec['txs']) < 5:
                rec['txs'].append(ev['tx'])
            if ev['profit'] > 0:
                n_pos += 1
            profit_sum += ev['profit']

    earners = []
    for (chain, addr), rec in summ.items():
        gas_avg = sum(rec['gas']) / len(rec['gas']) if rec['gas'] else 0.0
        earners.append({
            'chain': chain,
            'address': addr,
            'contract': rec['contract'],
            'method': 'backrun_swap_v3(thinswap)',
            'count_24h': rec['count'],
            'est_profit_usd_24h': round(rec['profit'], 4),
            'gas_usd_avg': round(gas_avg, 6),
            'speed_race': 'unknown',
            'evidence_tx': rec['txs'][:3],
        })
    earners.sort(key=lambda x: -x['est_profit_usd_24h'])
    earners = earners[:MAX_EARNERS]

    totals = state.setdefault('totals', {'backruns': 0, 'positive': 0, 'profit': 0.0})
    totals['backruns'] += n_backruns
    totals['positive'] += n_pos
    totals['profit'] = round(totals['profit'] + profit_sum, 4)

    return {
        'errors': errors,
        'opportunities': n_backruns,
        'est_net_usd': round(profit_sum, 4),
        'positive': n_pos,
        'chains_scanned': pick,
        'swaps_scanned': total_swaps,
        'pools_seen': total_pools,
        'backruns': n_backruns,
        'earners': earners,
        'earners_count': len(earners),
        'totals': totals,
        'sec': round(time.time() - t0, 2),
    }
