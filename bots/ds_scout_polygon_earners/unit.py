'''ds_scout_polygon_earners（scout・修正版）: Polygon の全取引を research レーンで流し見し、
繰り返し利益を出している (送信者, 呼び出し先, selector) を探す。送信・署名はしない。

判定役（notes/judge/latest.md の 4・5）の指示への対応:
- 単純 transfer / transferFrom / approve（0xa9059cbb, 0x23b872dd, 0x095ea7b3）と素の value 送金は
  利益候補から分離し、transfer_like として件数だけ報告する（earners には入れない）。
- receipt・価格・ガスが取れない場合は 0 ドルではなく未評価（evaluated=false）として返す。実測 0 と区別する。
- 観測窓の実数（count_observed）と 24h 外挿（count_24h, extrapolated=true）を別フィールドに分ける。
- 送信者の ERC20 純増は receipt の Transfer ログだけから出し、価格の取れたトークンだけを confirmed に使う。
  価格の取れないトークンは unpriced_tokens に数え、confirmed から除く（内部送金・別アドレス受け取りは未確認）。
- speed_race はこの scout では unknown（競争の判定はしない）。
'''
import time

import requests

INTERVAL_SEC = 900
ENABLED = True

RELAY = 'http://127.0.0.1:8545'
CHAIN = 'polygon'
CALLER = 'ds_scout_polygon_earners'
HEADERS = {'X-QD-Caller': CALLER}

WINDOW_BLOCKS = 40
MAX_SUBJECTS = 12
MAX_EARNERS = 10
MAX_FACTOR = 50.0
DEADLINE_SEC = 52.0
MAX_DECIMALS_CALLS = 6
MAX_PRICE_TOKENS = 30

TRANSFER_TOPIC = '0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef'
TRANSFER_SELECTORS = {'0xa9059cbb': 'transfer', '0x23b872dd': 'transferFrom',
                      '0x095ea7b3': 'approve', '0x': 'plain_value_transfer'}
NATIVE_ADDR = '0x0000000000000000000000000000000000001010'
DEC_CACHE = {}


def rpc(method, params, timeout=20):
    r = requests.post(RELAY + '/research/' + CHAIN,
                      json={'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params},
                      headers=HEADERS, timeout=timeout)
    j = r.json()
    if j.get('error'):
        raise RuntimeError(str(j['error'])[:200])
    if 'result' not in j:
        raise RuntimeError('no result')
    return j['result']


def llama_prices(tokens):
    ids = [('polygon:' + t) for t in tokens][:MAX_PRICE_TOKENS]
    out = {}
    if not ids:
        return out
    try:
        j = requests.get('https://coins.llama.fi/prices/current/' + ','.join(ids),
                         headers=HEADERS, timeout=15).json()
    except Exception:  # noqa: BLE001
        return out
    for k, v in (j.get('coins') or {}).items():
        addr = k.split(':', 1)[1].lower() if ':' in k else k.lower()
        try:
            out[addr] = {'usd': float(v['price']), 'decimals': v.get('decimals')}
        except Exception:  # noqa: BLE001
            continue
    return out


def erc20_decimals(addr, budget):
    if addr in DEC_CACHE:
        return DEC_CACHE[addr]
    if budget['n'] <= 0:
        return None
    budget['n'] -= 1
    try:
        r = rpc('eth_call', [{'to': addr, 'data': '0x313ce567'}, 'latest'], timeout=10)
        v = int(r, 16) if r and r != '0x' else None
    except Exception:  # noqa: BLE001
        v = None
    if v is not None and 0 <= v <= 36:
        DEC_CACHE[addr] = v
        return v
    return None


def erc20_delta(receipt, sender):
    inflow, outflow = {}, {}
    for lg in receipt.get('logs') or []:
        topics = lg.get('topics') or []
        if len(topics) < 3 or str(topics[0]).lower() != TRANSFER_TOPIC:
            continue
        tok = str(lg.get('address') or '').lower()
        if not tok:
            continue
        frm = '0x' + str(topics[1])[-40:].lower()
        to = '0x' + str(topics[2])[-40:].lower()
        if len(topics) >= 4:
            try:
                val = int(topics[3], 16)
            except Exception:  # noqa: BLE001
                continue
        else:
            data = lg.get('data') or ''
            if not data or data == '0x':
                continue
            try:
                val = int(data, 16)
            except Exception:  # noqa: BLE001
                continue
        if frm == sender:
            outflow[tok] = outflow.get(tok, 0) + val
        if to == sender:
            inflow[tok] = inflow.get(tok, 0) + val
    net = {}
    for tok in set(inflow) | set(outflow):
        d = inflow.get(tok, 0) - outflow.get(tok, 0)
        if d:
            net[tok] = d
    return net


def step(state):
    t0 = time.time()
    deadline = t0 + DEADLINE_SEC
    errors = 0
    head = None
    for _ in range(3):
        try:
            head = int(rpc('eth_blockNumber', [], timeout=10), 16)
            break
        except Exception:  # noqa: BLE001
            errors += 1
            time.sleep(0.4)
    if head is None:
        return {'errors': errors, 'opportunities': 0, 'est_net_usd': 0.0, 'positive': 0,
                'earners': [], 'evaluated': 0, 'unevaluated': 0,
                'note': 'head 取得失敗（未評価。0 件と混同しない）'}

    from_blk = max(0, head - WINDOW_BLOCKS + 1)
    groups = {}
    blocks_ok, blocks_fail = 0, 0
    ts_first, ts_last = None, None
    for bn in range(from_blk, head + 1):
        if time.time() > deadline - 15:
            break
        try:
            b = rpc('eth_getBlockByNumber', [hex(bn), True], timeout=25)
        except Exception:  # noqa: BLE001
            blocks_fail += 1
            errors += 1
            continue
        if not b:
            blocks_fail += 1
            continue
        blocks_ok += 1
        try:
            ts = int(b['timestamp'], 16)
            if ts_first is None:
                ts_first = ts
            ts_last = ts
        except Exception:  # noqa: BLE001
            pass
        for tx in b.get('transactions') or []:
            if not isinstance(tx, dict):
                continue
            frm = str(tx.get('from') or '').lower()
            to = str(tx.get('to') or '').lower()
            if len(frm) != 42 or len(to) != 42:
                continue
            data = str(tx.get('input') or '')
            sel = data[:10].lower() if len(data) >= 10 else '0x'
            key = (frm, to, sel)
            g = groups.get(key)
            if g is None:
                g = groups[key] = {'count': 0, 'txs': [], 'first_block': bn}
            g['count'] += 1
            if len(g['txs']) < 3:
                h = tx.get('hash')
                if h:
                    g['txs'].append(h)

    block_sec = None
    if ts_first and ts_last and blocks_ok > 1 and ts_last > ts_first:
        block_sec = (ts_last - ts_first) / float(blocks_ok - 1)
    if not block_sec or block_sec <= 0:
        block_sec = 2.0
    factor = min(MAX_FACTOR, 86400.0 / max(1.0, blocks_ok * block_sec))

    transfer_like = {k: v for k, v in groups.items() if k[2] in TRANSFER_SELECTORS}
    cand = [(k, v) for k, v in groups.items()
            if k[2] not in TRANSFER_SELECTORS and v['count'] >= 2]
    cand.sort(key=lambda kv: -kv[1]['count'])
    subjects = cand[:MAX_SUBJECTS]

    receipts_ok, receipts_fail = 0, 0
    analyzed = []
    for (frm, to, sel), g in subjects:
        if time.time() > deadline - 8:
            break
        txh = g['txs'][0] if g['txs'] else None
        if not txh:
            receipts_fail += 1
            analyzed.append({'key': (frm, to, sel), 'group': g, 'net': None,
                             'gas_usd': None, 'unpriced': None, 'net_usd': None,
                             'evaluated': False, 'reason': 'no_tx_hash'})
            continue
        try:
            rc = rpc('eth_getTransactionReceipt', [txh], timeout=25)
            if not rc:
                raise RuntimeError('null receipt')
            receipts_ok += 1
        except Exception:  # noqa: BLE001
            receipts_fail += 1
            errors += 1
            analyzed.append({'key': (frm, to, sel), 'group': g, 'net': None,
                             'gas_usd': None, 'unpriced': None, 'net_usd': None,
                             'evaluated': False, 'reason': 'receipt_failed'})
            continue
        net = erc20_delta(rc, frm)
        try:
            gas_units = int(rc.get('gasUsed') or '0x0', 16)
        except Exception:  # noqa: BLE001
            gas_units = None
        try:
            gp = rc.get('effectiveGasPrice')
            gas_price = int(gp, 16) if gp else None
        except Exception:  # noqa: BLE001
            gas_price = None
        analyzed.append({'key': (frm, to, sel), 'group': g, 'net': net,
                         'gas_units': gas_units, 'gas_price': gas_price,
                         'gas_usd': None, 'unpriced': None, 'net_usd': None,
                         'evaluated': False, 'reason': None})

    tokens = set()
    for a in analyzed:
        if a.get('net'):
            tokens |= set(a['net'].keys())
    prices = llama_prices(sorted(tokens | {NATIVE_ADDR}))
    dec_budget = {'n': MAX_DECIMALS_CALLS}
    decimals_fail = 0

    unpriced_total = 0
    for a in analyzed:
        net = a.get('net')
        if net is None:
            continue
        usd = 0.0
        unpriced = 0
        for tok, d in net.items():
            p = prices.get(tok)
            dec = p.get('decimals') if p else None
            if dec is None:
                dec = erc20_decimals(tok, dec_budget)
                if dec is None:
                    decimals_fail += 1
            if not p or not p.get('usd') or dec is None:
                unpriced += 1
                continue
            usd += (d / float(10 ** int(dec))) * p['usd']
        gas_usd = None
        nat = prices.get(NATIVE_ADDR)
        if a.get('gas_units') is not None and a.get('gas_price') is not None and nat and nat.get('usd'):
            gas_usd = (a['gas_units'] * a['gas_price'] / 1e18) * nat['usd']
        a['gas_usd'] = gas_usd
        a['unpriced'] = unpriced
        unpriced_total += unpriced
        if unpriced == 0 and gas_usd is not None:
            a['net_usd'] = usd - gas_usd
            a['evaluated'] = True
        else:
            a['net_usd'] = None
            a['evaluated'] = False
            if not a.get('reason'):
                a['reason'] = 'unpriced_tokens' if unpriced else 'gas_price_missing'

    evaluated = [a for a in analyzed if a['evaluated']]
    unevaluated = [a for a in analyzed if not a['evaluated']]
    evaluated.sort(key=lambda x: -(x['net_usd'] if x['net_usd'] is not None else -1e18))
    unevaluated.sort(key=lambda x: -x['group']['count'])

    earners = []
    for a in evaluated + unevaluated:
        if len(earners) >= MAX_EARNERS:
            break
        frm, to, sel = a['key']
        g = a['group']
        ent = {
            'chain': CHAIN,
            'address': frm,
            'contract': to,
            'method': 'selector ' + sel,
            'count_observed': g['count'],
            'window_blocks': blocks_ok,
            'count_24h': int(round(g['count'] * factor)),
            'extrapolated': True,
            'est_profit_usd_observed_tx': round(a['net_usd'], 6) if a['net_usd'] is not None else None,
            'est_profit_usd_24h': (round(a['net_usd'] * g['count'] * factor, 4)
                                   if a['net_usd'] is not None else None),
            'evaluated': bool(a['evaluated']),
            'unpriced_tokens': a['unpriced'],
            'gas_usd_avg': round(a['gas_usd'], 6) if a['gas_usd'] is not None else None,
            'speed_race': 'unknown',
            'detect_block': g['first_block'],
            'evidence_tx': [t for t in g['txs'] if t][:3],
        }
        if not a['evaluated']:
            ent['reason'] = a.get('reason') or 'unevaluated'
        earners.append(ent)

    est_net = 0.0
    for a in evaluated:
        if a['net_usd'] is not None:
            est_net += a['net_usd']
    positive = len([a for a in evaluated if (a['net_usd'] or 0) > 0])

    hist = state.setdefault('hist', [])
    hist.append({'t': int(t0), 'positive': positive, 'evaluated': len(evaluated),
                 'unpriced': unpriced_total, 'transfer_like': len(transfer_like)})
    del hist[:-24]

    return {
        'errors': errors,
        'opportunities': len(cand),
        'est_net_usd': round(est_net, 6),
        'positive': positive,
        'earners': earners,
        'evaluated': len(evaluated),
        'unevaluated': len(unevaluated),
        'unpriced_tokens_total': unpriced_total,
        'decimals_fail': decimals_fail,
        'subjects_total': len(groups),
        'subjects_candidate': len(cand),
        'transfer_like_subjects': len(transfer_like),
        'transfer_like_txs': sum(v['count'] for v in transfer_like.values()),
        'receipts_ok': receipts_ok,
        'receipts_fail': receipts_fail,
        'window': {'chain': CHAIN, 'from': from_blk, 'to': head, 'blocks_ok': blocks_ok,
                   'blocks_fail': blocks_fail, 'block_sec': round(block_sec, 3),
                   'factor': round(factor, 2)},
        'sec': round(time.time() - t0, 2),
        'note': 'Polygon の反復 (送信者, 呼び出し先, selector) を research レーンで観測。transfer 系は earners から除外し件数だけ報告。未評価（receipt/価格/ガス欠け）と実測 0 を区別。観測窓の実数と 24h 外挿（extrapolated=true, 上限 50 倍）を別フィールドに分離。est_net_usd は確認できた代表 tx の純益の合計（外挿を混ぜない）。送信・署名はしない。',
    }
