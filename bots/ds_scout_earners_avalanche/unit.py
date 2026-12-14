'''ds_scout_earners_avalanche（scout）：Avalanche の research レーンで直近ブロックを観測し、
繰り返し利益を出している主体を測って earners として返す。自己完結（他 bot を import しない）。
判定役の指示（notes/judge/latest.md の DeepSeek への指示 #3/#4）に対応する。
'''
import requests

INTERVAL_SEC = 600
ENABLED = True
RELAY = 'http://127.0.0.1:8545/research/avalanche'
CALLER = 'ds_scout_earners_avalanche'
CHAIN = 'avalanche'
SCAN_BLOCKS = 20
MAX_RECEIPTS = 40
TRANSFER_TOPIC = '0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef'
DEXSCREENER = 'https://api.dexscreener.com/latest/dex/tokens/{}'

STABLES = {
    '0xb97ef9ef8734c71904d8002f8b6bc66dd9c48a6e': 6,
    '0x9702230a8ea53601f5cd2dc00fdbc13d4df4a8c7': 6,
    '0xd586e7f844cea2f87f50152665bcbc2c279d8d70': 18,
}
WAVAX = '0xb31f66aa3c1e785363f0875a1b74e27b85fd66c7'


def rpc(method, params, timeout=15):
    r = requests.post(RELAY, json={'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params},
                      headers={'X-QD-Caller': CALLER}, timeout=timeout)
    j = r.json()
    if j.get('error'):
        raise RuntimeError(str(j['error'])[:120])
    return j.get('result')


_dec_cache = {}


def decimals(token):
    token = token.lower()
    if token in STABLES:
        return STABLES[token]
    if token in _dec_cache:
        return _dec_cache[token]
    try:
        r = rpc('eth_call', [{'to': token, 'data': '0x313ce567'}, 'latest'])
        d = int(r, 16)
        if 0 < d <= 36:
            _dec_cache[token] = d
            return d
    except Exception:
        pass
    _dec_cache[token] = None
    return None


_price_cache = {}


def price_usd(token):
    token = token.lower()
    if token in STABLES:
        return 1.0
    if token in _price_cache:
        return _price_cache[token]
    p = None
    try:
        r = requests.get(DEXSCREENER.format(token), timeout=10).json()
        best_liq = 0.0
        for pr in (r.get('pairs') or []):
            try:
                liq = float((pr.get('liquidity') or {}).get('usd') or 0)
                px = float(pr.get('priceUsd') or 0)
            except (TypeError, ValueError):
                continue
            if px > 0 and liq > best_liq:
                best_liq, p = liq, px
    except Exception:
        p = None
    _price_cache[token] = p
    return p


def analyze(receipt, tx, sender, avax_px, unpriced, tflags):
    if not receipt or not receipt.get('logs'):
        return None
    in_usd = 0.0
    out_usd = 0.0
    revenue_tokens = []
    for log in receipt.get('logs', []):
        topics = log.get('topics') or []
        if len(topics) < 3 or topics[0].lower() != TRANSFER_TOPIC:
            continue
        t_from = '0x' + topics[1][-40:]
        t_to = '0x' + topics[2][-40:]
        data = log.get('data') or '0x0'
        try:
            val = int(data, 16)
        except ValueError:
            continue
        if val <= 0:
            continue
        token = (log.get('address') or '').lower()
        d = decimals(token)
        px = price_usd(token)
        if d is None or px is None:
            unpriced.add(token)
            tflags.add('unpriced_token')
            continue
        usd = (val / (10 ** d)) * px
        if t_to.lower() == sender:
            in_usd += usd
            revenue_tokens.append(token)
        if t_from.lower() == sender:
            out_usd += usd
    try:
        value_out = int(tx.get('value', '0x0') or '0x0', 16) / 1e18
    except ValueError:
        value_out = 0.0
    if value_out > 0:
        tflags.add('native_out')
        if avax_px:
            out_usd += value_out * avax_px
        else:
            tflags.add('gas_price_unknown')
    try:
        gu = int(receipt.get('gasUsed', '0x0') or '0x0', 16)
    except ValueError:
        gu = 0
    gp = receipt.get('effectiveGasPrice') or receipt.get('gasPrice') or '0x0'
    try:
        gp = int(gp, 16)
    except (TypeError, ValueError):
        gp = 0
    gas_usd = (gu * gp / 1e18) * avax_px if avax_px else 0.0
    if not avax_px:
        tflags.add('gas_price_unknown')
    net = in_usd - out_usd - gas_usd
    return {'net_usd': round(net, 4), 'gas_usd': round(gas_usd, 6),
            'in_usd': round(in_usd, 4), 'out_usd': round(out_usd, 4),
            'revenue_tokens': list(dict.fromkeys(revenue_tokens))}


def step(state):
    errors = 0
    try:
        head = int(rpc('eth_blockNumber', []), 16)
    except Exception:
        return {'errors': 1, 'opportunities': 0, 'est_net_usd': 0.0, 'positive': 0,
                'note': 'head fetch failed'}

    cursor = state.get('cursor')
    start = head - SCAN_BLOCKS + 1
    if isinstance(cursor, int) and start <= cursor + 1 <= head:
        start = cursor + 1
    start = max(0, start)
    if head - start + 1 > SCAN_BLOCKS:
        start = head - SCAN_BLOCKS + 1

    blocks_ok = blocks_fail = blocks_timeout = blocks_unprocessed = 0
    txs_seen = 0
    plain_excluded = 0
    subjects = {}
    for bn in range(start, head + 1):
        try:
            blk = rpc('eth_getBlockByNumber', [hex(bn), True])
        except requests.Timeout:
            blocks_timeout += 1
            continue
        except Exception:
            blocks_fail += 1
            continue
        if not blk or 'transactions' not in blk:
            blocks_unprocessed += 1
            continue
        blocks_ok += 1
        for tx in blk['transactions']:
            txs_seen += 1
            to = tx.get('to')
            inp = tx.get('input') or '0x'
            if not to or len(inp) < 10:
                plain_excluded += 1
                continue
            key = ((tx.get('from') or '').lower(), to.lower(), inp[:10])
            s = subjects.setdefault(key, {'count': 0, 'txs': [], 'block': bn})
            s['count'] += 1
            if bn > s['block']:
                s['block'] = bn
            if len(s['txs']) < 5:
                s['txs'].append(tx['hash'])

    repeated = {k: v for k, v in subjects.items() if v['count'] >= 2}
    ordered = sorted(repeated.items(), key=lambda kv: -kv[1]['count'])

    avax_px = price_usd(WAVAX)
    unpriced = set()
    positives = []
    subj_rows = []
    receipts_tried = receipts_ok = receipts_fail = 0
    priced_txs = 0
    budget = MAX_RECEIPTS

    for (frm, contract, selector), info in ordered:
        row = {'from': frm, 'contract': contract, 'selector': selector,
               'count_observed': info['count'], 'receipts_tried': 0, 'receipts_ok': 0,
               'net_usd': 0.0, 'reason': 'not_evaluated'}
        for txh in info['txs']:
            if budget <= 0:
                row['reason'] = 'no_budget'
                break
            budget -= 1
            receipts_tried += 1
            row['receipts_tried'] += 1
            try:
                receipt = rpc('eth_getTransactionReceipt', [txh])
                tx = rpc('eth_getTransactionByHash', [txh])
            except Exception:
                receipts_fail += 1
                continue
            if not receipt or not tx:
                receipts_fail += 1
                continue
            receipts_ok += 1
            row['receipts_ok'] += 1
            tflags = set()
            res = analyze(receipt, tx, frm, avax_px, unpriced, tflags)
            if res is None:
                if row['reason'] in ('not_evaluated', 'evaluated'):
                    row['reason'] = 'no_logs'
                continue
            priced_txs += 1
            row['net_usd'] = round(row['net_usd'] + res['net_usd'], 4)
            try:
                bnum = int(receipt.get('blockNumber') or '0x0', 16)
            except (TypeError, ValueError):
                bnum = info['block']
            if res['net_usd'] > 0:
                positives.append({'tx': txh, 'block': bnum, 'from': frm,
                                  'contract': contract, 'selector': selector,
                                  'net_usd': res['net_usd'], 'gas_usd': res['gas_usd'],
                                  'in_usd': res['in_usd'], 'out_usd': res['out_usd'],
                                  'revenue_tokens': res['revenue_tokens'],
                                  'flags': sorted(tflags)})
            if 'unpriced_token' in tflags:
                row['reason'] = 'unpriced_token'
            elif res['in_usd'] == 0 and res['out_usd'] == 0:
                if row['reason'] != 'unpriced_token':
                    row['reason'] = 'no_visible_delta'
            else:
                row['reason'] = 'evaluated'
        if row['receipts_ok'] == 0 and row['reason'] == 'not_evaluated':
            row['reason'] = 'receipt_fail'
        subj_rows.append(row)

    est_net = round(sum(p['net_usd'] for p in positives), 4)
    positive_subjects = len({p['from'] for p in positives if p['net_usd'] > 0})

    agg = {}
    for p in positives:
        if p['net_usd'] <= 0:
            continue
        a = agg.setdefault(p['from'], {'net': 0.0, 'count': 0, 'gas': 0.0, 'txs': [],
                                       'contract': p['contract'], 'selector': p['selector']})
        a['net'] += p['net_usd']
        a['count'] += 1
        a['gas'] += p['gas_usd']
        if len(a['txs']) < 5:
            a['txs'].append(p['tx'])
    earners = []
    for addr, a in sorted(agg.items(), key=lambda kv: -kv[1]['net'])[:10]:
        earners.append({'chain': CHAIN, 'address': addr, 'contract': a['contract'],
                        'method': 'selector ' + a['selector'] + '（research レーンの流し見）',
                        'count_24h': a['count'],
                        'est_profit_usd_24h': round(a['net'], 4),
                        'gas_usd_avg': round(a['gas'] / max(1, a['count']), 6),
                        'speed_race': 'unknown', 'evidence_tx': a['txs'],
                        'extrapolated': False})

    cum = state.setdefault('cum', {'runs': 0, 'priced_txs': 0, 'positive_txs': 0,
                                   'est_net_usd': 0.0, 'earners_listed': 0,
                                   'subjects_repeated': 0})
    prev = dict(cum)
    cum['runs'] += 1
    cum['priced_txs'] += priced_txs
    cum['positive_txs'] += len(positives)
    cum['est_net_usd'] = round(cum['est_net_usd'] + est_net, 4)
    cum['earners_listed'] += len(earners)
    cum['subjects_repeated'] += len(repeated)
    state['cursor'] = head

    top_subjects = sorted(subj_rows, key=lambda r: -r['count_observed'])[:8]
    unpriced_list = [{'address': t, 'decimals': decimals(t),
                      'price_fail': price_usd(t) is None} for t in list(unpriced)[:12]]

    return {
        'errors': errors,
        'opportunities': receipts_ok,
        'positive': len(positives),
        'est_net_usd': est_net,
        'head': head,
        'scan': {'start': start, 'end': head,
                 'blocks_ok': blocks_ok, 'blocks_fail': blocks_fail,
                 'blocks_timeout': blocks_timeout, 'blocks_unprocessed': blocks_unprocessed,
                 'blocks_planned': head - start + 1,
                 'txs_seen': txs_seen, 'plain_excluded': plain_excluded,
                 'subjects_total': len(subjects), 'subjects_repeated': len(repeated),
                 'receipts_tried': receipts_tried, 'receipts_ok': receipts_ok,
                 'receipts_fail': receipts_fail, 'avax_usd': avax_px},
        'priced_txs': priced_txs,
        'positive_txs': len(positives),
        'positive_subjects': positive_subjects,
        'unpriced_tokens': unpriced_list,
        'positives': positives[:20],
        'subjects': top_subjects,
        'earners': earners,
        'cum_diff': {'prev': prev, 'now': cum},
        'note': 'Avalanche の直近ブロックを research レーンで観測。純益=receipt の ERC20 入−出（送信者基準）×dexscreener 価格−実ガス−送った原生資産。原生の内部入金と unwrap は見えないため過小評価側。価格不明は unpriced として除外し、24h 外挿はしない（観測値のみ）。送信・署名はしない。',
    }
