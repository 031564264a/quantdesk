'''ds_scout_forensics_arbitrum：型 bot-tx-forensics で Arbitrum の反復稼ぎ手を探す scout（自己完結）。

notes/sources/nomipoyo.md の型の手順 1〜5 を scout に写した。一定間隔でブロックを標本し、
同じ送信者が繰り返し送っている取引だけを拾い、receipt の ERC20 Transfer ログから送信者の
両側のフロー（受け取りと支払いの両方）を実測し、実測ガス（gasUsed×effectiveGasPrice＋l1Fee）を
引いた純益を出す。価格は coins.llama.fi。署名・送金・割り込みはしない。
'''
import time

import requests

INTERVAL_SEC = 1800
ENABLED = True
CALLER = 'ds_scout_forensics_arbitrum'
CHAIN = 'arbitrum'
RELAY = 'http://127.0.0.1:8545/research/' + CHAIN

SAMPLES = 48
STRIDE = 400
MIN_NET_USD = 0.05
MIN_TX = 2
MAX_GROUPS = 25
MAX_RECEIPTS = 48
MAX_TXS_PER_GROUP = 4
DEADLINE_SEC = 52

TRANSFER = '0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef'
WETH = '0x82af49447d8a07e3bd95bd0d56f35241523fbab1'

KNOWN_DECIMALS = {
    '0xaf88d065e77c8cc2239327c5edb3a432268e5831': 6,
    '0xff970a61a04b1ca14834a43f5de4533ebddb5cc8': 6,
    '0xfd086bc7cd5c481dcc9c85ebe478a1c0b69fcbb9': 6,
    '0x82af49447d8a07e3bd95bd0d56f35241523fbab1': 18,
    '0x912ce59144191c1204e64559fe8253a0e49e6548': 18,
    '0x2f2a2543b76a4166549f7aab2e75bef0bb00e5bf': 8,
    '0xda10009cbd5d07dd0cecc66161fc93d7c9000da1': 18,
    '0x5979d7b546e38e414f7e9822514be443a4800529': 18,
}


def _rpc(err, method, params, timeout=20):
    body = {'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params}
    try:
        r = requests.post(RELAY, json=body, headers={'X-QD-Caller': CALLER}, timeout=timeout)
        j = r.json()
        if 'error' in j or 'result' not in j:
            err[0] += 1
            return None
        return j['result']
    except Exception:
        err[0] += 1
        return None


def _prices(toks, err):
    out = {}
    for i in range(0, len(toks), 50):
        chunk = toks[i:i + 50]
        url = 'https://coins.llama.fi/prices/current/' + ','.join('arbitrum:' + t for t in chunk)
        try:
            r = requests.get(url, timeout=20)
            coins = r.json().get('coins', {})
        except Exception:
            err[0] += 1
            continue
        for k, v in coins.items():
            addr = k.split(':')[-1].lower()
            if not isinstance(v, dict) or v.get('price') is None:
                continue
            dec = v.get('decimals')
            if dec is None:
                dec = KNOWN_DECIMALS.get(addr)
            if dec is None:
                continue
            out[addr] = (float(v['price']), int(dec))
    return out


def step(state):
    started = time.time()
    err = [0]
    out = {
        'errors': 0,
        'opportunities': 0,
        'est_net_usd': 0.0,
        'positive': 0,
        'earners': [],
        'earners_count': 0,
        'blocks_sampled': 0,
        'txs_seen': 0,
        'repeat_senders': 0,
        'receipts': 0,
        'unpriced_txs': 0,
        'window_sec': 0,
    }

    latest_hex = _rpc(err, 'eth_blockNumber', [])
    if not latest_hex:
        out['errors'] = err[0]
        return out
    try:
        latest = int(latest_hex, 16)
    except Exception:
        out['errors'] = err[0] + 1
        return out

    txs = []
    ts_min = None
    ts_max = None
    for i in range(SAMPLES):
        if time.time() - started > DEADLINE_SEC * 0.45:
            break
        bn = latest - 5 - i * STRIDE
        if bn <= 0:
            break
        blk = _rpc(err, 'eth_getBlockByNumber', [hex(bn), True], timeout=20)
        if not blk:
            continue
        out['blocks_sampled'] += 1
        try:
            ts = int(blk.get('timestamp', '0x0'), 16)
        except Exception:
            ts = 0
        if ts:
            ts_min = ts if ts_min is None else min(ts_min, ts)
            ts_max = ts if ts_max is None else max(ts_max, ts)
        for tx in blk.get('transactions', []) or []:
            if not isinstance(tx, dict):
                continue
            frm = (tx.get('from') or '').lower()
            to = (tx.get('to') or '').lower()
            h = (tx.get('hash') or '').lower()
            if not frm or not to or not h:
                continue
            gp = 0
            try:
                if tx.get('gasPrice'):
                    gp = int(tx['gasPrice'], 16)
            except Exception:
                gp = 0
            txs.append({
                'hash': h, 'from': frm, 'to': to,
                'sel': (tx.get('input') or '0x')[:10].lower(),
                'gas_price': gp,
            })
    out['txs_seen'] = len(txs)

    groups = {}
    for t in txs:
        g = groups.setdefault(t['from'], {'txs': [], 'to': {}, 'sel': {}})
        g['txs'].append(t)
        g['to'][t['to']] = g['to'].get(t['to'], 0) + 1
        if t['sel']:
            g['sel'][t['sel']] = g['sel'].get(t['sel'], 0) + 1
    cand = [(k, v) for k, v in groups.items() if len(v['txs']) >= MIN_TX]
    cand.sort(key=lambda kv: (-len(kv[1]['txs']), kv[0]))
    cand = cand[:MAX_GROUPS]
    out['repeat_senders'] = len(cand)

    chosen = {}
    budget = MAX_RECEIPTS
    for ri in range(MAX_TXS_PER_GROUP):
        for k, v in cand:
            if budget <= 0:
                break
            if ri < len(v['txs']):
                chosen.setdefault(k, []).append(v['txs'][ri])
                budget -= 1
        if budget <= 0:
            break

    tx_flows = []
    tokens = {WETH}
    for k, tl in chosen.items():
        for t in tl:
            if time.time() - started > DEADLINE_SEC * 0.75:
                break
            rc = _rpc(err, 'eth_getTransactionReceipt', [t['hash']], timeout=20)
            if not rc:
                continue
            try:
                if int(rc.get('status', '0x0'), 16) != 1:
                    continue
            except Exception:
                continue
            inflow = {}
            outflow = {}
            for lg in rc.get('logs', []) or []:
                tps = lg.get('topics') or []
                if len(tps) != 3 or tps[0].lower() != TRANSFER:
                    continue
                try:
                    frm = '0x' + tps[1][-40:].lower()
                    to = '0x' + tps[2][-40:].lower()
                    val = int(lg.get('data', '0x0'), 16)
                except Exception:
                    continue
                tok = (lg.get('address') or '').lower()
                if not tok or val <= 0:
                    continue
                if to == t['from']:
                    inflow[tok] = inflow.get(tok, 0) + val
                    tokens.add(tok)
                if frm == t['from']:
                    outflow[tok] = outflow.get(tok, 0) + val
                    tokens.add(tok)
            try:
                gas_used = int(rc.get('gasUsed', '0x0'), 16)
                eff = rc.get('effectiveGasPrice') or rc.get('gasPrice')
                eff_p = int(eff, 16) if eff else t['gas_price']
                l1 = int(rc['l1Fee'], 16) if rc.get('l1Fee') else 0
                gas_eth = (gas_used * eff_p + l1) / 1e18
            except Exception:
                gas_eth = 0.0
            tx_flows.append({
                'sender': t['from'], 'hash': t['hash'], 'sel': t['sel'],
                'inflow': inflow, 'outflow': outflow, 'gas_eth': gas_eth,
            })
    out['receipts'] = len(tx_flows)

    toks = [WETH]
    for tok in sorted(tokens):
        if tok != WETH:
            toks.append(tok)
    prices = _prices(toks[:80], err)
    eth_price = prices.get(WETH, (0.0, 18))[0]

    measured = []
    unpriced_txs = 0
    for f in tx_flows:
        tin = 0.0
        tout = 0.0
        unpriced = False
        for tok, val in f['inflow'].items():
            pr = prices.get(tok)
            if not pr:
                unpriced = True
                continue
            tin += val / (10 ** pr[1]) * pr[0]
        for tok, val in f['outflow'].items():
            pr = prices.get(tok)
            if not pr:
                unpriced = True
                continue
            tout += val / (10 ** pr[1]) * pr[0]
        gas_usd = f['gas_eth'] * eth_price
        net = tin - tout - gas_usd
        if unpriced:
            unpriced_txs += 1
        measured.append({
            'sender': f['sender'], 'hash': f['hash'], 'sel': f['sel'],
            'in_usd': tin, 'out_usd': tout, 'gas_usd': gas_usd, 'net': net,
            'bidirectional': tin > 0 and tout > 0,
            'unpriced': unpriced,
        })
    out['unpriced_txs'] = unpriced_txs
    if ts_min is not None and ts_max is not None and ts_max > ts_min:
        out['window_sec'] = ts_max - ts_min

    usable = [m for m in measured if m['bidirectional'] and not m['unpriced']]
    out['opportunities'] = len(usable)
    out['est_net_usd'] = round(sum(m['net'] for m in usable), 6)
    out['positive'] = sum(1 for m in usable if m['net'] > 0)

    agg = {}
    for m in usable:
        a = agg.setdefault(m['sender'], {'n': 0, 'net': 0.0, 'gas': [], 'tx': []})
        if m['net'] >= MIN_NET_USD:
            a['n'] += 1
            a['net'] += m['net']
            a['gas'].append(m['gas_usd'])
            a['tx'].append(m)
    grp_by_sender = dict(cand)
    earners = []
    for sender, a in agg.items():
        if a['n'] < MIN_TX:
            continue
        g = grp_by_sender.get(sender)
        if not g:
            continue
        contract = max(g['to'].items(), key=lambda kv: kv[1])[0] if g['to'] else ''
        sel = max(g['sel'].items(), key=lambda kv: kv[1])[0] if g['sel'] else '0x'
        gas_avg = sum(a['gas']) / len(a['gas']) if a['gas'] else 0.0
        top = sorted(a['tx'], key=lambda m: -m['net'])[:3]
        earners.append({
            'chain': CHAIN,
            'address': sender,
            'contract': contract,
            'method': 'bot-tx-forensics: 同一送信者→契約の反復取引（両側 ERC20 フロー、実測ガス控除、selector %s）' % sel,
            'count_24h': a['n'],
            'est_profit_usd_24h': round(a['net'], 4),
            'gas_usd_avg': round(gas_avg, 6),
            'speed_race': 'unknown',
            'evidence_tx': [m['hash'] for m in top],
            'window_sec': out['window_sec'],
        })
    earners.sort(key=lambda e: -e['est_profit_usd_24h'])
    out['earners'] = earners[:10]
    out['earners_count'] = len(out['earners'])
    out['errors'] = err[0]
    return out
