'''ds_scout_dex_swap_arbitrum: Arbitrum の原子裁定/MEV を strict に測る scout。

Opus 判定 2026-12-14 08:20 の指摘に従い、WETH/USDC だけを見る数え方をやめ、
tx.from と tx.to の全 ERC20 Transfer 純増をトークンごとに出す。
WETH・stable 以外の純増が 1 つでもあれば通常スワップとして除外する。
利益は実測ガス（gasUsed×effectiveGasPrice＋l1Fee）を引いた下限。
'''
import json
import time

import requests

INTERVAL_SEC = 1800
ENABLED = True
RELAY = 'http://127.0.0.1:8545/research/arbitrum'
CALLER = 'ds_scout_dex_swap_arbitrum'
HEADERS = {'Content-Type': 'application/json', 'X-QD-Caller': CALLER}
WETH = '0x82af49447d8a07e3bd95bd0d56f35241523fbab1'
STABLES = {
    '0xaf88d065e77c8c2239327c5edb3a432268e5831': 6,
    '0xff970a61a04b1ca14834a43f5de4533ebddb5cc8': 6,
    '0xfd086bc7cd5c481dcc9c85ebe478a1c0b69fcbb9': 6,
}
SWAP_TOPICS = [
    '0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67',
    '0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822',
]
TRANSFER = '0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef'
WETH_DEPOSIT = '0xe1fffcc4923d04b559f4d29a8bfc6cda04eb5b0d3c460751c2402c5c5cc9109c'
WETH_WITHDRAW = '0x7fcf532c15f0a6db0bd6d0e038bea71d30d808c7d98cb3bf7268a95bf5081b65'
MAX_ANALYZE = 10
MIN_PROFIT_USD = 0.01
SUSPECT_USD = 1000.0
RPC_ID = 0


def rpc(method, params):
    global RPC_ID
    RPC_ID += 1
    body = {'jsonrpc': '2.0', 'id': RPC_ID, 'method': method, 'params': params}
    r = requests.post(RELAY, json=body, headers=HEADERS, timeout=25)
    r.raise_for_status()
    j = r.json()
    if 'error' in j:
        raise RuntimeError(str(j['error'])[:160])
    return j.get('result')


def hexint(x, default=0):
    try:
        return int(x, 16)
    except Exception:
        return default


def topic_addr(t):
    if not t or len(t) < 42:
        return ''
    return ('0x' + t[-40:]).lower()


def eth_price():
    url = 'https://coins.llama.fi/prices/current/arbitrum:' + WETH
    j = requests.get(url, timeout=25).json()
    for v in (j.get('coins') or {}).values():
        p = float(v.get('price') or 0)
        if p > 0:
            return p
    return 0.0


def analyse(tx, rc, info, ep):
    actor = {tx['from'].lower()}
    if tx.get('to'):
        actor.add(tx['to'].lower())
    net = {}
    wrapped = False
    for lg in (rc.get('logs') or []):
        topics = lg.get('topics') or []
        t0 = (topics[0] if topics else '').lower()
        ad = (lg.get('address') or '').lower()
        if ad == WETH and t0 in (WETH_DEPOSIT, WETH_WITHDRAW):
            if len(topics) >= 2 and topic_addr(topics[1]) in actor:
                wrapped = True
        if t0 != TRANSFER or len(topics) < 3:
            continue
        frm = topic_addr(topics[1])
        to = topic_addr(topics[2])
        data = lg.get('data') or '0x'
        if len(data) < 66:
            continue
        val = int(data[2:66], 16)
        if frm in actor:
            net[ad] = net.get(ad, 0) - val
        if to in actor:
            net[ad] = net.get(ad, 0) + val
    valued = 0.0
    other = 0
    for tok, amt in net.items():
        if amt == 0:
            continue
        if tok in STABLES:
            valued += amt / float(10 ** STABLES[tok])
        elif tok == WETH:
            valued += amt / 1e18 * ep
        else:
            other += 1
    gu = hexint(rc.get('gasUsed'))
    gp = hexint(rc.get('effectiveGasPrice') or tx.get('gasPrice') or '0x0')
    l1 = hexint(rc.get('l1Fee'))
    gas_usd = (gu * gp + l1) / 1e18 * ep
    return {
        'profit': valued - gas_usd,
        'gas_usd': gas_usd,
        'other': other,
        'wrapped': wrapped,
        'swap_n': info.get('n', 0),
    }


def step(state):
    t0 = time.time()
    errors = 0
    prices_ok = True
    try:
        ep = eth_price()
    except Exception:
        ep = 0.0
    if ep <= 0:
        prices_ok = False
    latest = 0
    try:
        latest = hexint(rpc('eth_blockNumber', []))
    except Exception:
        errors += 1
    logs = []
    start = max(0, latest - 24)
    if latest > 0 and prices_ok:
        for tp in SWAP_TOPICS:
            try:
                res = rpc('eth_getLogs', [{
                    'fromBlock': hex(start), 'toBlock': hex(latest), 'topics': [tp]}])
                logs.extend(res or [])
            except Exception:
                errors += 1
        if not logs:
            start = max(0, latest - 4)
            for tp in SWAP_TOPICS:
                try:
                    res = rpc('eth_getLogs', [{
                        'fromBlock': hex(start), 'toBlock': hex(latest), 'topics': [tp]}])
                    logs.extend(res or [])
                except Exception:
                    errors += 1
    by_tx = {}
    for lg in logs:
        h = lg.get('transactionHash')
        if not h:
            continue
        d = by_tx.setdefault(h, {'n': 0, 'pools': set(), 'block': hexint(lg.get('blockNumber'))})
        d['n'] += 1
        d['pools'].add((lg.get('address') or '').lower())
    cands = sorted([h for h, d in by_tx.items() if d['n'] >= 2])
    if len(cands) > MAX_ANALYZE:
        stride = max(1, len(cands) // MAX_ANALYZE)
        cands = cands[::stride][:MAX_ANALYZE]
    quals = []
    suspects = []
    skipped_other = 0
    skipped_wrap = 0
    analyzed = 0
    if prices_ok:
        for h in cands:
            if time.time() - t0 > 45:
                break
            try:
                tx = rpc('eth_getTransactionByHash', [h])
                if not tx:
                    continue
                rc = rpc('eth_getTransactionReceipt', [h])
                if not rc or str(rc.get('status', '')) not in ('0x1', '1'):
                    continue
                a = analyse(tx, rc, by_tx[h], ep)
                analyzed += 1
                if a['wrapped']:
                    skipped_wrap += 1
                    continue
                if a['other'] > 0:
                    skipped_other += 1
                    continue
                if a['swap_n'] < 2:
                    continue
                if a['profit'] > SUSPECT_USD:
                    suspects.append({'tx': h, 'profit': round(a['profit'], 6),
                                     'block': hexint(tx.get('blockNumber')),
                                     'from': tx['from'].lower()})
                    continue
                if a['profit'] <= MIN_PROFIT_USD:
                    continue
                quals.append({
                    'tx': h,
                    'address': tx['from'].lower(),
                    'contract': (tx.get('to') or '').lower(),
                    'block': hexint(tx.get('blockNumber')),
                    'index': hexint(tx.get('transactionIndex')),
                    'pools': by_tx[h]['pools'],
                    'profit': a['profit'],
                    'gas': a['gas_usd'],
                })
            except Exception:
                errors += 1
    for q in quals:
        comp = [o for o in quals if o['block'] == q['block'] and (o['pools'] & q['pools'])]
        if len(comp) <= 1:
            q['race'] = 'unknown'
        else:
            win = min(comp, key=lambda x: x['index'])
            q['race'] = 'won' if win['tx'] == q['tx'] else 'lost'
    now = int(time.time())
    hist = state.setdefault('hist', {})
    for a in list(hist.keys()):
        hist[a] = [e for e in hist[a] if e.get('ts', 0) >= now - 86400]
    for q in quals:
        hist.setdefault(q['address'], []).append({
            'ts': now, 'profit': q['profit'], 'gas': q['gas'], 'race': q['race'],
            'tx': q['tx'], 'block': q['block'], 'contract': q['contract']})
    for a in hist:
        hist[a] = hist[a][-200:]
    earners = []
    for a, es in hist.items():
        if not es:
            continue
        prof = sum(e.get('profit', 0) for e in es)
        gas = sum(e.get('gas', 0) for e in es) / len(es)
        races = [e.get('race') for e in es]
        speed = 'yes' if 'won' in races else ('no' if 'lost' in races else 'unknown')
        evidence = [e.get('tx') for e in es if e.get('tx')][-3:]
        earners.append({
            'chain': 'arbitrum', 'address': a,
            'contract': es[-1].get('contract', ''),
            'method': '原子裁定/MEV（同一tx内2回以上Swap、WETH/USDC以外のERC20純増ゼロ、純益>実測ガス）',
            'count_24h': len(es),
            'est_profit_usd_24h': round(prof, 6),
            'gas_usd_avg': round(gas, 6),
            'speed_race': speed,
            'evidence_tx': evidence,
        })
    earners.sort(key=lambda x: x['est_profit_usd_24h'], reverse=True)
    earners = earners[:10]
    step_profit = sum(q['profit'] for q in quals)
    return {
        'earners': earners,
        'scanned': {'from': start, 'to': latest, 'swap_logs': len(logs),
                    'candidate_txs': len(by_tx), 'analyzed': analyzed,
                    'hist_addresses': len(hist), 'elapsed_sec': round(time.time() - t0, 2)},
        'skipped_other_token': skipped_other,
        'skipped_wrap': skipped_wrap,
        'suspects': suspects[:5],
        'opportunities': len(quals),
        'est_net_usd': round(step_profit, 6),
        'positive': sum(1 for q in quals if q['profit'] > 0),
        'errors': errors,
        'eth_usd': round(ep, 2),
        'note': 'earnersはhistの24h実測。WETH/USDC/USDC.e/USDT以外のERC20純増があれば除外（通常スワップ誤認の防止）。WETHのDeposit/Withdrawを含むtxは除外。利益は実測ガス（gasUsed×effectiveGasPrice＋l1Fee）差引の下限。1000ドル超はsuspectに分離しearnersに入れない。raceは同じブロックで同じプールを触った採用条件を満たすtxどうしの比較のみ（他が非該当ならunknown）。割り込みはしない。',
    }
