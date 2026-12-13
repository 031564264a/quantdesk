'''ds_scout_dex_swap_arbitrum（scout）：Arbitrum の DEX swap から繰り返し利益を出す主体を探す。

08:20 の判定（notes/judge/latest.md）の指摘で数え方を直した：
 1. receipt の全ての ERC20 Transfer を、主体（tx.from と tx.to の契約）ごとにトークン別の純増にする。
 2. アトミック裁定として数えるのは「WETH/USDC 以外の増減が全て 0」「ネイティブの持ち込み 0」
    「WETH+USDC の純増 − 実測ガス > 0」の tx だけ。他のトークンが減っていたら除外（skipped_other_token）。
 3. race は同じブロックで同じプールを触った、同じ条件を満たす別主体の tx と比べる。
 4. 1 回 1,000 ドル超は suspect として別に出し、earners に入れない。
自己完結（json/time/requests だけ）。送信・署名はしない。
'''
import time

import requests

INTERVAL_SEC = 900
ENABLED = True
RELAY = 'http://127.0.0.1:8545/research/arbitrum'
CALLER = 'ds_scout_dex_swap_arbitrum'
CHAIN = 'arbitrum'
WINDOW = 8
MAX_ANALYZE = 14
MAX_PER_SENDER = 3
BIG_USD = 1000.0

TRANSFER = '0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef'
SWAP_TOPICS = [
    '0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67',
    '0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822',
]
QUOTE = {
    '0x82af49447d8a07e3bd95bd0d56f35241523fbab1': 18,
    '0xff970a61a04b1ca14834a43f5de4533ebddb5cc8': 6,
    '0xaf88d065e77c8cc2239327c5edb3a432268e5831': 6,
}
WETH = '0x82af49447d8a07e3bd95bd0d56f35241523fbab1'


def rpc(method, params, _n=[0]):
    _n[0] += 1
    r = requests.post(RELAY, json={'jsonrpc': '2.0', 'id': _n[0], 'method': method, 'params': params},
                      headers={'X-QD-Caller': CALLER}, timeout=25)
    j = r.json()
    if 'error' in j:
        raise RuntimeError(str(j['error'])[:120])
    return j.get('result')


def llama_prices(ids):
    out = {}
    ids = list(ids)
    for i in range(0, len(ids), 20):
        try:
            j = requests.get('https://coins.llama.fi/prices/current/' + ','.join(ids[i:i + 20]), timeout=20).json()
            for k, v in (j.get('coins') or {}).items():
                out[k.split(':', 1)[1].lower()] = float(v['price'])
        except Exception:
            pass
    return out


def step(state):
    out = {'opportunities': 0, 'est_net_usd': 0.0, 'positive': 0, 'errors': 0,
           'earners': [], 'races': [], 'suspect': [], 'scanned': {}}
    try:
        latest = int(rpc('eth_blockNumber', []), 16)
    except Exception:
        out['errors'] = 1
        return out
    last = int(state.get('last_block') or 0)
    if last <= 0 or latest - last > 300 or latest <= last:
        last = latest - WINDOW
    to_blk = min(latest, last + WINDOW)
    blocks = list(range(last + 1, to_blk + 1))
    if not blocks:
        out['errors'] = 1
        return out
    out['scanned'] = {'from': blocks[0], 'to': blocks[-1]}

    pc = state.get('prices') or {}
    prices = dict(pc.get('map') or {})
    if time.time() - float(pc.get('ts') or 0) > 600:
        got = llama_prices(['arbitrum:' + t for t in QUOTE])
        if got:
            prices.update(got)
            state['prices'] = {'ts': time.time(), 'map': prices}
    eth_usd = prices.get(WETH)
    if not eth_usd:
        out['errors'] = 1
        out['note'] = 'WETH の価格が取れないので今回のブロックは数えない'
        state['last_block'] = to_blk
        return out

    txs = {}
    for b in blocks:
        try:
            blk = rpc('eth_getBlockByNumber', [hex(b), True])
        except Exception:
            out['errors'] += 1
            continue
        for tx in (blk or {}).get('transactions') or []:
            txs[tx['hash'].lower()] = {
                'from': tx['from'].lower(), 'to': (tx.get('to') or '').lower(),
                'index': int(tx['transactionIndex'], 16), 'value': int(tx.get('value') or '0x0', 16),
                'gas_price': tx.get('gasPrice') or '0x0', 'block': b}

    swap_count, pools = {}, {}
    try:
        logs = rpc('eth_getLogs', [{'fromBlock': hex(blocks[0]), 'toBlock': hex(blocks[-1]),
                                    'topics': [SWAP_TOPICS]}]) or []
        for lg in logs:
            h = (lg.get('transactionHash') or '').lower()
            if not h:
                continue
            swap_count[h] = swap_count.get(h, 0) + 1
            pools.setdefault(h, set()).add((lg.get('address') or '').lower())
    except Exception:
        out['errors'] += 1
        out['note'] = 'swap ログが取れない（research レーンの容量切れの可能性）'
        state['last_block'] = to_blk
        return out

    out['scanned'].update({'swap_logs': sum(swap_count.values()), 'candidate_txs': len(swap_count)})

    cand, per_sender = [], {}
    for h in sorted(swap_count, key=lambda x: (-swap_count[x], txs.get(x, {}).get('block', 0))):
        if h not in txs:
            continue
        s = txs[h]['from']
        if per_sender.get(s, 0) >= MAX_PER_SENDER:
            continue
        per_sender[s] = per_sender.get(s, 0) + 1
        cand.append(h)
        if len(cand) >= MAX_ANALYZE:
            break

    valid, analyzed, skip_other, skip_native, suspect = [], 0, 0, 0, 0
    for h in cand:
        t = txs[h]
        try:
            rc = rpc('eth_getTransactionReceipt', [h])
        except Exception:
            out['errors'] += 1
            continue
        if not rc:
            continue
        analyzed += 1
        if t['value'] > 0:
            skip_native += 1
            continue
        principal = {t['from']}
        if t['to']:
            principal.add(t['to'])
        delta = {}
        for lg in rc.get('logs') or []:
            tp = lg.get('topics') or []
            if len(tp) < 3 or tp[0].lower() != TRANSFER:
                continue
            try:
                v = int(lg.get('data') or '0x0', 16)
            except Exception:
                continue
            frm = '0x' + tp[1][-40:].lower()
            to = '0x' + tp[2][-40:].lower()
            tok = (lg.get('address') or '').lower()
            if frm in principal:
                delta[tok] = delta.get(tok, 0) - v
            if to in principal:
                delta[tok] = delta.get(tok, 0) + v
        delta = {k: v for k, v in delta.items() if v}
        if any(k not in QUOTE for k in delta):
            skip_other += 1
            continue
        if not delta:
            continue
        missing = False
        usd = 0.0
        for k, v in delta.items():
            p = prices.get(k)
            if not p:
                missing = True
                continue
            usd += v / (10 ** QUOTE[k]) * p
        if missing:
            continue
        try:
            gas = int(rc.get('gasUsed') or '0x0', 16) * int(rc.get('effectiveGasPrice') or t['gas_price'], 16)
        except Exception:
            out['errors'] += 1
            continue
        gas_usd = gas / 1e18 * eth_usd
        net = usd - gas_usd
        if net <= 0:
            continue
        if net > BIG_USD:
            suspect += 1
            out['suspect'].append({'tx': h, 'address': t['from'], 'contract': t['to'], 'net_usd': round(net, 2),
                                   'reason': '1 回 1,000 ドル超は数え方の誤りの疑い（earners に入れない）'})
            continue
        valid.append({'h': h, 'addr': t['from'], 'contract': t['to'], 'net': net, 'gas': gas_usd,
                      'block': t['block'], 'index': t['index'], 'pools': pools.get(h, set())})

    for r in valid:
        earlier = [o for o in valid if o is not r and o['block'] == r['block'] and (o['pools'] & r['pools'])
                   and o['index'] < r['index']]
        later = [o for o in valid if o is not r and o['block'] == r['block'] and (o['pools'] & r['pools'])
                 and o['index'] > r['index']]
        if earlier:
            r['race'] = 'lost'
            r['winner_block'] = r['block']
            r['winner_tx_index'] = min(o['index'] for o in earlier)
        elif later:
            r['race'] = 'won'
            r['winner_block'] = None
            r['winner_tx_index'] = None
        else:
            r['race'] = 'unknown'
            r['winner_block'] = None
            r['winner_tx_index'] = None

    now = time.time()
    if not isinstance(state.get('hist'), dict):
        state['hist'] = {}
    hist = state['hist']
    for r in valid:
        hist.setdefault(r['addr'], []).append({'ts': now, 'net': round(r['net'], 6), 'gas': round(r['gas'], 6),
                                               'tx': r['h'], 'contract': r['contract'], 'race': r['race']})
    cutoff = now - 86400
    for a in list(hist):
        if not isinstance(hist[a], list):
            hist.pop(a)
            continue
        hist[a] = [e for e in hist[a] if isinstance(e, dict) and float(e.get('ts') or 0) >= cutoff][-200:]
        if not hist[a]:
            hist.pop(a)
    if len(hist) > 400:
        keep = sorted(hist, key=lambda a: -max(float(e.get('ts') or 0) for e in hist[a]))[:400]
        state['hist'] = {a: hist[a] for a in keep}
        hist = state['hist']

    out['opportunities'] = len(valid)
    out['est_net_usd'] = round(sum(r['net'] for r in valid), 4)
    out['positive'] = len(valid)
    out['races'] = [{'tx': r['h'], 'block': r['block'], 'detect_block': r['block'], 'race': r['race'],
                     'winner_block': r['winner_block'], 'winner_tx_index': r['winner_tx_index']}
                    for r in valid[:10]]

    earners = []
    for a, evs in hist.items():
        prof = sum(float(e.get('net') or 0) for e in evs)
        if prof <= 0:
            continue
        ctr = {}
        for e in evs:
            c = e.get('contract') or ''
            ctr[c] = ctr.get(c, 0) + 1
        races = [e.get('race') or 'unknown' for e in evs]
        earners.append({
            'chain': CHAIN, 'address': a, 'contract': max(ctr, key=ctr.get) if ctr else '',
            'method': '同一 tx 内の複数スワップで WETH/USDC だけを回す（アトミック裁定/MEV）。'
                      '他の ERC20 の純増が 0、WETH+USDC の純増 − 実測ガス > 0 の tx だけを数える',
            'count_24h': len(evs),
            'est_profit_usd_24h': round(prof, 4),
            'gas_usd_avg': round(sum(float(e.get('gas') or 0) for e in evs) / max(1, len(evs)), 6),
            'speed_race': 'yes' if (races.count('won') + races.count('lost')) else 'unknown',
            'evidence_tx': [e.get('tx') or '' for e in evs[-3:]]})
    earners.sort(key=lambda e: -e['est_profit_usd_24h'])
    out['earners'] = earners[:10]

    out['scanned'].update({'analyzed': analyzed, 'skipped_other_token': skip_other,
                           'skipped_native_in': skip_native, 'suspect': suspect,
                           'hist_addrs': len(hist), 'valid_arb': len(valid)})
    out['note'] = ('est＝主体（tx.from と tx.to の契約）の全 ERC20 Transfer の純増のうち WETH/USDC だけを '
                   'llama 価格で評価し、実測ガス（gasUsed×effectiveGasPrice×WETH 価格）を引いた額。'
                   'WETH/USDC 以外が動いた tx・ネイティブを持ち込んだ tx は除外（skipped_other_token / '
                   'skipped_native_in）。1 回 1,000 ドル超は suspect（earners に入れない）。race は同じブロックで '
                   '同じプールを触った、同じ条件を満たす別主体の tx との transactionIndex 比較。'
                   'scout は事後に読むので detect_block は検出ブロック。割り込み（サンドイッチ・フロントラン）はしない。')
    state['last_block'] = to_blk
    return out
