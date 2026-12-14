"""ds_scout_dex_swap_arbitrum: Arbitrum の Swap ログから、アトミック裁定で本当に利益を出した主体だけを探す scout。

Opus の fix 指示 (notes/judge 2026-12-14 08:20, 1-4) を実装:
1. receipt の全 ERC20 Transfer を、tx.from と tx.to を合わせた主体の増減としてトークンごとに集計
2. WETH/USDC 以外の増減が 1 つでも残る tx は裁定ではない (普通のスワップ) -> skipped_other_token
3. WETH/USDC の増加 + ネイティブ残高増分 (実測ガス込み) > 0 の tx だけを利益として数える
4. 1 回 1,000 ドル超は suspect として earners に入れない
race は同じブロックで同じプールを触り、かつ 1-3 を満たす他の tx とだけ比べる。
自己完結。送信・署名・鍵・ファイル操作はしない。
"""
import time

import requests

INTERVAL_SEC = 900
ENABLED = True
CALLER = 'ds_scout_dex_swap_arbitrum'
RELAY = 'http://127.0.0.1:8545'
LANE = 'research'
CHAIN = 'arbitrum'

SWAP_V3 = '0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67'
SWAP_V2 = '0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822'
TRANSFER = '0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef'

WETH = '0x82af49447d8a07e3bd95bd0d56f35241523fbab1'
USDC = '0xaf88d065e77c8cc2239327c5edb3a432268e5831'
USDC_E = '0xff970a61a04b1ca14834a43f5de4533ebddb5cc8'
QUOTE = {WETH: 18, USDC: 6, USDC_E: 6}
SYMBOL = {WETH: 'WETH', USDC: 'USDC', USDC_E: 'USDC.e'}

BLOCKS = 8
MAX_TX = 14
MAX_RIVALS = 2
SUSPECT_USD = 1000.0
PRICE_TTL = 3600


def rpc(method, params, timeout=25):
    r = requests.post(RELAY + '/' + LANE + '/' + CHAIN,
                      json={'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params},
                      headers={'X-QD-Caller': CALLER}, timeout=timeout)
    j = r.json()
    if isinstance(j, dict) and j.get('error'):
        raise RuntimeError(str(j['error'])[:160])
    return j.get('result')


def usd_prices(state):
    now = time.time()
    c = state.get('_prices') or {}
    if c.get('ts', 0) + PRICE_TTL > now and c.get('usd'):
        return c['usd']
    usd = {'eth': 3000.0}
    ids = ','.join(['arbitrum:' + a for a in QUOTE] + ['coingecko:ethereum'])
    try:
        j = requests.get('https://coins.llama.fi/prices/current/' + ids, timeout=20).json()
        coins = j.get('coins') or {}
        for a in QUOTE:
            p = (coins.get('arbitrum:' + a) or {}).get('price')
            if p:
                usd[a] = float(p)
        eth = (coins.get('coingecko:ethereum') or {}).get('price')
        if eth:
            usd['eth'] = float(eth)
    except Exception:
        pass
    for a in QUOTE:
        usd.setdefault(a, usd['eth'] if a == WETH else 1.0)
    state['_prices'] = {'ts': now, 'usd': usd}
    return usd


def token_deltas(rc, actors):
    d = {}
    for lg in rc.get('logs') or []:
        ts = lg.get('topics') or []
        if len(ts) < 3 or ts[0].lower() != TRANSFER:
            continue
        data = lg.get('data') or ''
        if len(data) < 66:
            continue
        a = ('0x' + ts[1][-40:]).lower()
        b = ('0x' + ts[2][-40:]).lower()
        v = int(data[:66], 16)
        if v >> 255:
            v -= 1 << 256
        t = (lg.get('address') or '').lower()
        if a in actors:
            d[t] = d.get(t, 0) - v
        if b in actors:
            d[t] = d.get(t, 0) + v
    return {k: v for k, v in d.items() if v != 0}


def balance(addr, tag):
    try:
        return int(rpc('eth_getBalance', [addr, tag], timeout=15), 16)
    except Exception:
        return None


def analyze(txhash, cache, usd):
    if txhash in cache:
        return cache[txhash]
    res = None
    try:
        tx = rpc('eth_getTransactionByHash', [txhash])
        rc = rpc('eth_getTransactionReceipt', [txhash])
        if not tx or not rc:
            res = {'tx': txhash, 'kind': 'error'}
        elif int(rc.get('status') or '0x1', 16) != 1:
            res = {'tx': txhash, 'kind': 'reverted'}
        else:
            frm = (tx.get('from') or '').lower()
            to = (tx.get('to') or '').lower()
            actors = set([a for a in (frm, to) if a])
            bn = int(rc['blockNumber'], 16)
            gas = int(rc['gasUsed'], 16) * int(rc.get('effectiveGasPrice') or '0x0', 16)
            d = token_deltas(rc, actors)
            others = dict([(t, v) for t, v in d.items() if t not in QUOTE])
            quote_usd = 0.0
            for t in QUOTE:
                if d.get(t):
                    quote_usd += d[t] / (10.0 ** QUOTE[t]) * usd.get(t, 0.0)
            native = 0
            for a in actors:
                b1 = balance(a, hex(bn))
                b0 = balance(a, hex(bn - 1))
                if b1 is not None and b0 is not None:
                    native += b1 - b0
            native_usd = native / 1e18 * usd['eth']
            est = quote_usd + native_usd
            res = {'tx': txhash, 'from': frm, 'to': to, 'block': bn,
                   'tx_index': int(rc.get('transactionIndex') or '0x0', 16),
                   'gas_usd': round(gas / 1e18 * usd['eth'], 6),
                   'tokens': len(d), 'other_tokens': len(others),
                   'quote_usd': round(quote_usd, 6), 'native_usd': round(native_usd, 6),
                   'est_usd': round(est, 6)}
            if others:
                res['kind'] = 'skipped_other_token'
            elif est > SUSPECT_USD:
                res['kind'] = 'suspect'
            elif est > 0:
                res['kind'] = 'earner'
            else:
                res['kind'] = 'no_profit'
    except Exception as e:  # noqa: BLE001
        res = {'tx': txhash, 'kind': 'error', 'err': str(e)[:120]}
    cache[txhash] = res
    return res


def step(state):
    errors = 0
    usd = usd_prices(state)
    try:
        latest = int(rpc('eth_blockNumber', []), 16)
    except Exception:
        return {'errors': 1, 'opportunities': 0, 'est_net_usd': 0.0, 'positive': 0,
                'earners': [], 'note': 'eth_blockNumber が取れない（中継の容量切れ -32005 の可能性）'}
    start = int(state.get('next_block') or 0)
    if start <= 0 or start > latest:
        start = max(0, latest - BLOCKS + 1)
    end = min(latest, start + BLOCKS - 1)
    logs = []
    try:
        logs = rpc('eth_getLogs', [{'fromBlock': hex(start), 'toBlock': hex(end),
                                   'topics': [[SWAP_V3, SWAP_V2]]}], timeout=30) or []
    except Exception:
        errors += 1
    pools_by_tx, by_block_pool = {}, {}
    for lg in logs:
        th = (lg.get('txHash') or '').lower()
        if not th:
            continue
        b = int(lg['blockNumber'], 16)
        p = (lg.get('address') or '').lower()
        pools_by_tx.setdefault(th, set()).add(p)
        by_block_pool.setdefault((b, p), set()).add(th)
    cands = list(pools_by_tx.keys())[0:MAX_TX]
    cache = {}
    skipped, suspect, found, rev = 0, 0, [], 0
    for th in cands:
        r = analyze(th, cache, usd)
        if r is None:
            continue
        k = r.get('kind')
        if k == 'error':
            errors += 1
            continue
        if k == 'reverted':
            rev += 1
            continue
        if k == 'skipped_other_token':
            skipped += 1
            continue
        if k == 'suspect':
            suspect += 1
            continue
        if k != 'earner':
            continue
        rivals = set()
        for p in pools_by_tx.get(th, set()):
            for o in by_block_pool.get((r['block'], p), set()):
                if o != th:
                    rivals.add(o)
        won = lost = 0
        for o in list(rivals)[0:MAX_RIVALS]:
            ro = analyze(o, cache, usd)
            if ro and ro.get('kind') == 'earner':
                if ro['tx_index'] < r['tx_index']:
                    lost += 1
                else:
                    won += 1
        if lost:
            r['race'] = 'lost'
        elif won:
            r['race'] = 'won'
        else:
            r['race'] = 'unknown'
        r['detect_block'] = r['block']
        r['winner_block'] = r['block']
        found.append(r)
    now = time.time()
    hist = state.setdefault('hist', {})
    for r in found:
        h = hist.setdefault(r['from'], [])
        h.append({'ts': now, 'usd': r['est_usd'], 'gas': r['gas_usd'],
                  'race': r['race'], 'tx': r['tx'], 'to': r['to']})
        hist[r['from']] = [x for x in h if x['ts'] > now - 86400][-200:]
    for a in [a for a, h in list(hist.items()) if not h]:
        hist.pop(a, None)
    earners = []
    for a, h in hist.items():
        profit = sum([x['usd'] for x in h if x['usd'] > 0])
        if profit <= 0:
            continue
        races = [x['race'] for x in h]
        speed = 'yes' if races.count('won') > 0 else ('no' if races.count('lost') > 0 else 'unknown')
        gas = sum([x['gas'] for x in h]) / float(len(h))
        last = h[-1]
        earners.append({'chain': CHAIN, 'address': a, 'contract': last.get('to') or '',
                        'method': '同一ブロック内の DEX スワップ循環（全 ERC20 を主体合算で集計し、WETH/USDC 以外の増減がゼロ、現物増加分が実測ガスを上回る）',
                        'count_24h': len(h), 'est_profit_usd_24h': round(profit, 6),
                        'gas_usd_avg': round(gas, 6), 'speed_race': speed,
                        'evidence_tx': [x['tx'] for x in h[-3:]]})
    earners.sort(key=lambda e: -e['est_profit_usd_24h'])
    state['next_block'] = end + 1
    races = [{'tx': r['tx'], 'race': r['race'], 'detect_block': r['detect_block'],
              'winner_block': r['winner_block'], 'winner_tx_index': r['tx_index'],
              'est_usd': r['est_usd'], 'gas_usd': r['gas_usd']} for r in found]
    est = sum([e['est_usd'] for e in found])
    return {'errors': errors, 'opportunities': len(found), 'est_net_usd': round(est, 6),
            'positive': len([e for e in found if e['est_usd'] > 0]),
            'earners': earners[0:10], 'races': races[0:10],
            'scanned': {'from': start, 'to': end, 'swap_logs': len(logs),
                        'candidate_txs': len(cands), 'receipts': len(cache),
                        'skipped_other_token': skipped, 'suspect': suspect, 'reverted': rev},
            'eth_usd': round(usd['eth'], 2),
            'note': 'est = WETH/USDC の実 Transfer 増減 + tx.from/to のネイティブ残高増分(実測ガス込み)。WETH/USDC 以外のトークンが 1 つでも動いた tx は裁定ではないので数えない(skipped_other_token)。1000 ドル超は suspect として除外。race は同ブロック・同プールで同じ 1-3 を満たした相手とだけ比較(相手がいなければ unknown)。'}
