'''ds_scout_dex_swap_arbitrum（scout）：Arbitrum の DEX swap から、全部のトークンを引いても儲かっている主体を探す。

2026-12-14 08:20 の Opus 判定 1〜4 への対応：
1. receipt の全ての ERC20 Transfer を tx.from と tx.to の両方について差し引き、決済トークン以外が動く取引は裁定と数えない。
2. 決済トークン（WETH/USDC/USDT/DAI 等）だけが増え、実測ガス（effectiveGasPrice×gasUsed）を引いてプラスの取引だけを機会にする。
3. 競争は同じブロック・同じプールで基準を満たした別の主体との transactionIndex 比較だけを race にする。
4. 1回 1,000 ドル超は suspect として earners に入れない。
自己完結（他の bot・quantdesk を import しない）。
'''
import json
import time

import requests

INTERVAL_SEC = 900
ENABLED = True

CHAIN = 'arbitrum'
CALLER = 'ds_scout_dex_swap_arbitrum'
RELAY = 'http://127.0.0.1:8545'
URL = RELAY + '/research/' + CHAIN

WINDOW = 150
MAXLAG = 3000
MAX_TX = 24
SUSPECT_USD = 1000.0
MIN_PROFIT = 1e-6

TOPIC_TRANSFER = '0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef'
TOPIC_V3_SWAP = '0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67'
TOPIC_V2_SWAP = '0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822'
SWAP_TOPICS = [TOPIC_V3_SWAP, TOPIC_V2_SWAP]

WETH = '0x82af49447d8a07e3bd95bd0d56f35241523fbab1'
QUOTE_TOKENS = {
    WETH,
    '0xaf88d065e77c8cc2239327c5edb6ace6e0eb0f65',
    '0xff970a61a04b1ca14834a43f5de4533ebddb5cc8',
    '0xfd086bc7cd5c481dcc9c85ebe478a1c0b69fcbb9',
    '0xda10009cbd5d07dd0cecc66161fc93d7c9000da1',
}
QUOTE_SYMBOLS = {'USDC', 'USDC.E', 'USDT', 'DAI', 'WETH', 'FRAX', 'LUSD'}


def _i(x):
    try:
        if isinstance(x, str):
            return int(x, 16) if x[:2].lower() == '0x' else int(x)
        return int(x or 0)
    except Exception:
        return 0


def _post(payload, timeout=30):
    return requests.post(URL, json=payload, headers={'X-QD-Caller': CALLER}, timeout=timeout).json()


def rpc(method, params, timeout=30):
    j = _post({'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params}, timeout)
    if isinstance(j, dict) and j.get('error'):
        raise RuntimeError(json.dumps(j['error'])[:160])
    return j.get('result') if isinstance(j, dict) else None


def batch(calls, timeout=40, chunk=40):
    out = []
    for i in range(0, len(calls), chunk):
        part = calls[i:i + chunk]
        payload = [{'jsonrpc': '2.0', 'id': k, 'method': m, 'params': p} for k, (m, p) in enumerate(part)]
        try:
            js = _post(payload, timeout)
        except Exception:
            out.extend([None] * len(part))
            continue
        got = [None] * len(part)
        if isinstance(js, list):
            for item in js:
                k = item.get('id')
                if isinstance(k, int) and 0 <= k < len(part) and not item.get('error'):
                    got[k] = item.get('result')
        out.extend(got)
    return out


def get_prices(addrs, state):
    cache = state.setdefault('px', {})
    now = int(time.time())
    need = [a for a in addrs if a and (a not in cache or now - _i(cache[a].get('ts')) > 3600)]
    for i in range(0, len(need), 15):
        keys = ','.join(CHAIN + ':' + a for a in need[i:i + 15])
        try:
            j = requests.get('https://coins.llama.fi/prices/current/' + keys, timeout=20).json()
            coins = j.get('coins', {}) if isinstance(j, dict) else {}
        except Exception:
            coins = {}
        for a in need[i:i + 15]:
            c = coins.get(CHAIN + ':' + a)
            if c:
                cache[a] = {'price': float(c.get('price') or 0), 'decimals': int(c.get('decimals') or 18),
                            'symbol': (c.get('symbol') or '').upper(), 'ts': now}
            else:
                cache.setdefault(a, {'price': 0.0, 'decimals': 18, 'symbol': '', 'ts': now})
    if len(cache) > 200:
        for k in sorted(cache, key=lambda x: _i(cache[x].get('ts')))[:100]:
            cache.pop(k, None)
    return cache


def eth_price(px):
    p = float((px.get(WETH) or {}).get('price') or 0.0)
    if p > 0:
        return p
    try:
        j = requests.get('https://coins.llama.fi/prices/current/coingecko:ethereum', timeout=15).json()
        return float(j['coins']['coingecko:ethereum']['price'])
    except Exception:
        return 0.0


def is_quote(tok, cache):
    if tok in QUOTE_TOKENS:
        return True
    return (cache.get(tok, {}).get('symbol') or '') in QUOTE_SYMBOLS


def step(state):
    t0 = time.time()
    err = 0
    out = {'earners': [], 'opportunities': 0, 'est_net_usd': 0.0, 'positive': 0, 'errors': 0,
           'skipped_other_token': 0, 'suspect': 0, 'unvalued_tokens': []}
    try:
        head = _i(rpc('eth_blockNumber', []))
    except Exception:
        out['errors'] = 1
        return out
    if head <= 0:
        out['errors'] = 1
        return out

    cursor = _i(state.get('cursor'))
    start = cursor + 1 if (cursor and 0 < head - cursor <= MAXLAG) else head - WINDOW + 1
    if start < 1:
        start = 1
    end = min(head, start + WINDOW - 1)
    cov = max(0, end - start + 1)
    scanned = {'head': head, 'from': start, 'to': end, 'coverage_blocks': cov,
               'coverage_sec': round(cov / 4.0, 1), 'swap_logs': 0, 'candidate_txs': 0, 'analyzed': 0}

    try:
        logs = rpc('eth_getLogs', [{'fromBlock': hex(start), 'toBlock': hex(end),
                                    'topics': [SWAP_TOPICS]}], timeout=35) or []
    except Exception:
        out['errors'] = 1
        out['scanned'] = scanned
        return out
    scanned['swap_logs'] = len(logs)

    seen = {}
    for lg in logs:
        h = (lg.get('transactionHash') or '').lower()
        if not h:
            continue
        rec = seen.get(h)
        if rec is None:
            rec = {'tx': h, 'block': _i(lg.get('blockNumber')), 'index': _i(lg.get('transactionIndex')),
                   'pools': set()}
            seen[h] = rec
        rec['pools'].add((lg.get('address') or '').lower())
    cand = sorted(seen.values(), key=lambda x: (x['block'], x['index']))[-MAX_TX:]
    scanned['candidate_txs'] = len(seen)

    calls = []
    for c in cand:
        calls.append(('eth_getTransactionByHash', [c['tx']]))
        calls.append(('eth_getTransactionReceipt', [c['tx']]))
    got = batch(calls, timeout=40)

    work = []
    tokens = set()
    for i, c in enumerate(cand):
        tx = got[2 * i]
        rc = got[2 * i + 1]
        if not isinstance(tx, dict) or not isinstance(rc, dict):
            err += 1
            continue
        if rc.get('status') not in (None, '0x1', 1):
            continue
        frm = (tx.get('from') or '').lower()
        to = (tx.get('to') or '').lower()
        subjects = [a for a in dict.fromkeys([frm, to]) if a]
        if not subjects:
            continue
        lgs = rc.get('logs') or []
        if len(lgs) > 400:
            continue
        deltas = {s: {} for s in subjects}
        for l in lgs:
            tp = l.get('topics') or []
            if len(tp) != 3 or (tp[0] or '').lower() != TOPIC_TRANSFER:
                continue
            data = l.get('data') or ''
            if len(data) < 66:
                continue
            try:
                v = int(data, 16)
            except Exception:
                continue
            if v == 0:
                continue
            tok = (l.get('address') or '').lower()
            a = '0x' + tp[1][-40:].lower()
            b = '0x' + tp[2][-40:].lower()
            for s in subjects:
                d = deltas[s]
                if a == s:
                    d[tok] = d.get(tok, 0) - v
                if b == s:
                    d[tok] = d.get(tok, 0) + v
        for d in deltas.values():
            for t, v in d.items():
                if v:
                    tokens.add(t)
        try:
            gas_eth = _i(rc.get('gasUsed')) * _i(rc.get('effectiveGasPrice') or tx.get('gasPrice')) / 1e18
        except Exception:
            gas_eth = 0.0
        work.append({'tx': c['tx'], 'block': c['block'], 'index': c['index'], 'from': frm, 'to': to,
                     'subjects': subjects, 'deltas': deltas, 'gas_eth': gas_eth, 'pools': c['pools']})
    scanned['analyzed'] = len(work)

    if not work:
        state['cursor'] = end
        out['errors'] = err
        out['scanned'] = scanned
        return out

    px = get_prices(sorted(tokens)[:40], state)
    eth_usd = eth_price(px)

    bal_calls = []
    order = []
    for w in work:
        for s in w['subjects']:
            bal_calls.append(('eth_getBalance', [s, hex(max(0, w['block'] - 1))]))
            bal_calls.append(('eth_getBalance', [s, hex(w['block'])]))
            order.append((w['tx'], s))
    bals = batch(bal_calls, timeout=40)

    native = {}
    for k, (h, s) in enumerate(order):
        native[(h, s)] = (_i(bals[2 * k + 1]) - _i(bals[2 * k])) / 1e18

    records = []
    unvalued = set()
    for w in work:
        for s in w['subjects']:
            d = w['deltas'].get(s, {})
            if [t for t, v in d.items() if v and not is_quote(t, px)]:
                out['skipped_other_token'] += 1
                continue
            usd = 0.0
            ok = True
            for t, v in d.items():
                if not v:
                    continue
                p = px.get(t) or {}
                price = float(p.get('price') or 0.0)
                if price <= 0:
                    unvalued.add(t)
                    ok = False
                    continue
                usd += v / (10 ** int(p.get('decimals') or 18)) * price
            if not ok:
                continue
            usd += native.get((w['tx'], s), 0.0) * eth_usd
            gas_usd = w['gas_eth'] * eth_usd if s == w['from'] else 0.0
            profit = usd - gas_usd
            if profit <= MIN_PROFIT:
                continue
            if profit > SUSPECT_USD:
                out['suspect'] += 1
                continue
            records.append({'addr': s, 'tx': w['tx'], 'block': w['block'], 'index': w['index'],
                            'contract': w['to'], 'profit': profit, 'gas': gas_usd, 'pools': w['pools']})

    race = {}
    groups = {}
    for r in records:
        for p in r['pools']:
            groups.setdefault((r['block'], p), []).append(r)
    for _, rs in groups.items():
        rs = sorted(rs, key=lambda x: x['index'])
        if len({x['addr'] for x in rs}) < 2:
            for x in rs:
                race.setdefault(x['tx'], 'unknown')
            continue
        for j, x in enumerate(rs):
            if j == 0:
                if race.get(x['tx']) != 'lost':
                    race[x['tx']] = 'won'
            else:
                race[x['tx']] = 'lost'

    now = int(time.time())
    hist = state.setdefault('hist', {})
    for r in records:
        h = hist.setdefault(r['addr'], [])
        h.append([now, round(r['profit'], 6), round(r['gas'], 6), r['tx'], r['block'],
                  race.get(r['tx'], 'unknown'), r['contract']])
        hist[r['addr']] = [x for x in h if now - _i(x[0]) <= 86400][-200:]
    if len(hist) > 60:
        for k in sorted(hist, key=lambda a: (hist[a][-1][0] if hist[a] else 0))[:-60]:
            hist.pop(k, None)

    earners = []
    for addr, h in hist.items():
        if not h:
            continue
        n = len(h)
        rs = {x[5] for x in h}
        speed = 'yes' if ('won' in rs and 'lost' not in rs) else ('no' if ('lost' in rs and 'won' not in rs) else 'unknown')
        txs = []
        for x in reversed(h):
            if x[3] not in txs:
                txs.append(x[3])
            if len(txs) >= 3:
                break
        earners.append({'chain': CHAIN, 'address': addr, 'contract': h[-1][6],
                        'method': 'DEX swap の循環裁定（全 ERC20 とネイティブの実測差引＋実測ガス。決済トークン以外が動いた取引は除外）',
                        'count_24h': n, 'est_profit_usd_24h': round(sum(x[1] for x in h), 6),
                        'gas_usd_avg': round(sum(x[2] for x in h) / n, 6), 'speed_race': speed, 'evidence_tx': txs})
    earners.sort(key=lambda e: -e['est_profit_usd_24h'])

    state['cursor'] = end
    state['eth_usd'] = eth_usd
    out['earners'] = earners[:10]
    out['opportunities'] = len(records)
    out['est_net_usd'] = round(sum(r['profit'] for r in records), 6)
    out['positive'] = len(records)
    out['errors'] = err
    out['unvalued_tokens'] = sorted(unvalued)[:10]
    out['scanned'] = scanned
    out['sec'] = round(time.time() - t0, 2)
    return out
