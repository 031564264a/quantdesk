# ds_scout_polygon_earners: Polygon の直近ブロックを research レーンで読み、同じ (送信者, 呼び出し先, selector) が
# 繰り返し呼んでいるものを拾い、receipt の ERC20 増減×実価格 − 実測ガス で純益を見積もる。自己完結。
# fix（判定役 ChatGPT の指示 4）:
#  - 0x80556d63 / 0xef5a2992 は観測窓で見つけたら from / to の完全なアドレスと証拠 tx を ref_targets に残す。
#    見つからない回は unresolved_targets に selector を明示する（addr=null は記録しない）。
#  - 送信者(from)と呼び出し先(to)を別項目で返す。
#  - 価格評価が 1 件も無い主体は純益を出さず status=unpriced（データなし）で subjects に残す。
#  - no_visible_delta / unpriced / receipt_fail / not_processed / reverted / gas_price_unknown を全対象分カウント。
#  - 優先主体 8 件の priced_txs / txs を累計で残す（前 0 → 次回値）。
#  - est_net_usd / positive は実測（外挿しない）で数える。24h 値は factor を付けた別項目。
#  - 累計は .get(k, 0) で初期化（別 scout で出た KeyError を繰り返さない）。
# 取引の送信・署名はしない。RPC は中継の research レーンだけ。

import time

import requests

INTERVAL_SEC = 600
ENABLED = True

RELAY = 'http://127.0.0.1:8545'
CALLER = 'ds_scout_polygon_earners'
CHAIN = 'polygon'
LANE = 'research'

TRANSFER = '0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef'
WMATIC = '0x0d500b1d8e8ef31e21c99d1db9a6444d3adf1270'
REF_SELECTORS = ['0x80556d63', '0xef5a2992']
PRIORITY = [
    '0xafd2e429262bc62dbecd7f497a003944533383fc',
    '0xb747a8d880cd93ead455e054e1400347bb6de77c',
    '0xc545fecc79754d7a80a0da340a398b0dacc93e72',
    '0x4c74c361c4216676478ad1b3be25b23a4b552176',
    '0x8b96b29e21f3175c5b9fd5ffe590f8b2d4e62983',
    '0xa1ab1c841898fe94900d00d9312ba954e4f81501',
    '0x657eecaf94a46f00c68551c787876cebd569f0d9',
    '0x924c7387c0dabe05dfd644be2c0586d961701b2d',
]
BLOCKS = 12
BLOCK_SEC = 2.0
MAX_SUBJECTS = 6
MAX_TX_PER_SUBJECT = 3
TIME_BUDGET = 38.0


def _rpc(method, params, timeout=15):
    r = requests.post(
        RELAY + '/' + LANE + '/' + CHAIN,
        json={'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params},
        headers={'X-QD-Caller': CALLER},
        timeout=timeout,
    )
    j = r.json()
    if isinstance(j, dict) and j.get('error'):
        raise RuntimeError(str(j['error'])[:120])
    return j.get('result')


def _price(state, token):
    cache = state.setdefault('prices', {})
    now = time.time()
    hit = cache.get(token)
    if isinstance(hit, list) and len(hit) == 2 and now - hit[1] < 1800:
        return hit[0]
    usd = None
    try:
        r = requests.get('https://api.dexscreener.com/latest/dex/tokens/' + token, timeout=6)
        pairs = (r.json() or {}).get('pairs') or []
        best = None
        for p in pairs:
            if str(p.get('chainId')) != 'polygon':
                continue
            try:
                v = float(p.get('priceUsd'))
                liq = float((p.get('liquidity') or {}).get('usd') or 0)
            except (TypeError, ValueError):
                continue
            if liq < 3000.0:
                continue
            if best is None or liq > best[1]:
                best = (v, liq)
        if best is not None:
            usd = best[0]
    except Exception:
        usd = None
    if usd is None:
        try:
            r = requests.get(
                'https://api.geckoterminal.com/api/v2/simple/networks/polygon_pos/token_price/' + token,
                timeout=6)
            d = ((r.json() or {}).get('data') or {}).get('attributes') or {}
            v = (d.get('token_prices') or {}).get(token)
            if v is not None:
                usd = float(v)
        except Exception:
            usd = None
    cache[token] = [usd, now]
    return usd


def _decimals(state, token):
    cache = state.setdefault('token_decimals', {})
    if token in cache:
        return cache[token]
    d = None
    try:
        res = _rpc('eth_call', [{'to': token, 'data': '0x313ce567'}, 'latest'], timeout=10)
        if res and res != '0x':
            v = int(res, 16)
            if 0 <= v <= 36:
                d = v
    except Exception:
        d = None
    cache[token] = d
    return d


def _eval_tx(state, txh, subject, native_usd, deadline):
    if time.time() > deadline:
        return None, 'not_processed', None
    try:
        rc = _rpc('eth_getTransactionReceipt', [txh], timeout=15)
    except Exception:
        return None, 'receipt_fail', None
    if not rc:
        return None, 'receipt_fail', None
    try:
        status = int(rc.get('status') or '0x1', 16)
    except (TypeError, ValueError):
        return None, 'receipt_fail', None
    if status != 1:
        return None, 'reverted', None
    try:
        gas_used = int(rc.get('gasUsed'), 16)
        gas_price = int(rc.get('effectiveGasPrice') or '0x0', 16)
    except (TypeError, ValueError):
        return None, 'receipt_fail', None
    if gas_price <= 0 or native_usd is None:
        return None, 'gas_price_unknown', None
    gas_usd = gas_used * gas_price / 1e18 * native_usd

    recv = {}
    sent = {}
    for lg in rc.get('logs') or []:
        topics = lg.get('topics') or []
        if len(topics) < 3:
            continue
        if str(topics[0]).lower() != TRANSFER:
            continue
        data = lg.get('data') or '0x'
        if not isinstance(data, str) or len(data) < 66:
            continue
        try:
            amt = int(data, 16)
        except (TypeError, ValueError):
            continue
        token = str(lg.get('address') or '').lower()
        frm = '0x' + str(topics[1])[-40:].lower()
        to = '0x' + str(topics[2])[-40:].lower()
        if to == subject and len(recv) < 8:
            recv[token] = recv.get(token, 0) + amt
        elif frm == subject and len(sent) < 8:
            sent[token] = sent.get(token, 0) + amt
    if not recv and not sent:
        return None, 'no_visible_delta', gas_usd
    if time.time() > deadline:
        return None, 'not_processed', gas_usd
    total = 0.0
    for token, amt in recv.items():
        p = _price(state, token)
        d = _decimals(state, token)
        if p is None or d is None:
            return None, 'unpriced', gas_usd
        total += amt / (10 ** d) * p
    for token, amt in sent.items():
        p = _price(state, token)
        d = _decimals(state, token)
        if p is None or d is None:
            return None, 'unpriced', gas_usd
        total -= amt / (10 ** d) * p
    return total - gas_usd, 'ok', gas_usd


def step(state):
    t0 = time.time()
    deadline = t0 + TIME_BUDGET
    errors = 0

    native_usd = _price(state, WMATIC)

    head = None
    try:
        head = int(_rpc('eth_blockNumber', []), 16)
    except Exception:
        head = None
    if head is None:
        cum = state.setdefault('cum', {})
        cum['runs'] = int(cum.get('runs', 0)) + 1
        cum['errors'] = int(cum.get('errors', 0)) + 1
        rt = state.get('ref_targets') or {}
        return {'opportunities': 0, 'est_net_usd': 0.0, 'positive': 0, 'errors': 1,
                'chain': CHAIN, 'note': 'head 取得失敗（中継の research/polygon）',
                'blocks_ok': 0, 'txs_seen': 0, 'native_usd': native_usd,
                'unresolved_targets': [s for s in REF_SELECTORS
                                       if not (rt.get(s) or {}).get('to')],
                'cum': cum}

    blocks_ok = 0
    txs_seen = 0
    subjects = {}
    ref_targets = state.setdefault('ref_targets', {})

    for bn in range(max(0, head - BLOCKS + 1), head + 1):
        if time.time() > deadline - 22.0:
            break
        try:
            blk = _rpc('eth_getBlockByNumber', [hex(bn), True], timeout=20)
        except Exception:
            errors += 1
            continue
        if not blk:
            errors += 1
            continue
        blocks_ok += 1
        for tx in blk.get('transactions') or []:
            if not isinstance(tx, dict):
                continue
            data = tx.get('input') or '0x'
            if not isinstance(data, str) or len(data) < 10:
                continue
            frm = str(tx.get('from') or '').lower()
            to = str(tx.get('to') or '').lower()
            if len(frm) != 42 or len(to) != 42:
                continue
            sel = data[:10].lower()
            txs_seen += 1
            k = frm + '|' + to + '|' + sel
            s = subjects.get(k)
            if s is None:
                if len(subjects) >= 800:
                    continue
                s = {'from': frm, 'to': to, 'sel': sel, 'count': 0, 'txs': []}
                subjects[k] = s
            s['count'] += 1
            if len(s['txs']) < MAX_TX_PER_SUBJECT and tx.get('hash'):
                s['txs'].append(tx['hash'])
            cur = ref_targets.get(sel)
            if sel in REF_SELECTORS and not (cur or {}).get('to'):
                ref_targets[sel] = {'from': frm, 'to': to, 'selector': sel,
                                    'evidence_tx': tx.get('hash'), 'block': bn,
                                    'found_at': int(time.time())}

    cand = []
    for s in subjects.values():
        if s['count'] >= 2 or s['from'] in PRIORITY or s['to'] in PRIORITY:
            cand.append(s)
    cand.sort(key=lambda s: (-s['count'], s['from'], s['sel']))
    cand = cand[:MAX_SUBJECTS]

    reasons = {'ok': 0, 'no_visible_delta': 0, 'unpriced': 0, 'receipt_fail': 0,
               'not_processed': 0, 'reverted': 0, 'gas_price_unknown': 0}
    receipts_tried = 0
    receipts_ok = 0
    detail = []
    earners = []
    positive = 0
    observed_sec = max(1.0, blocks_ok * BLOCK_SEC)
    factor = min(60.0, 86400.0 / observed_sec)

    for s in cand:
        nets = []
        gases = []
        priced = 0
        subj = s['from']
        for txh in s['txs']:
            receipts_tried += 1
            net, reason, gas_usd = _eval_tx(state, txh, subj, native_usd, deadline)
            reasons[reason] = reasons.get(reason, 0) + 1
            if reason == 'ok':
                receipts_ok += 1
                priced += 1
                nets.append(net)
                if gas_usd is not None:
                    gases.append(gas_usd)
        net_obs = sum(nets) if nets else None
        entry = {'chain': CHAIN, 'from': subj, 'to': s['to'], 'selector': s['sel'],
                 'count_observed': s['count'], 'txs_evaluated': len(s['txs']),
                 'priced_txs': priced}
        if net_obs is None:
            entry['status'] = 'unpriced' if priced == 0 else 'no_data'
            entry['est_profit_observed_usd'] = None
            entry['est_profit_usd_24h'] = None
            entry['data'] = 'なし（価格評価 0 件）' if priced == 0 else 'なし'
        else:
            entry['status'] = 'evaluated'
            entry['est_profit_observed_usd'] = round(net_obs, 6)
            entry['gas_usd_avg'] = round(sum(gases) / len(gases), 6) if gases else None
            entry['count_24h'] = int(round(s['count'] * factor))
            entry['est_profit_usd_24h'] = round(net_obs * factor, 6)
            if net_obs > 0:
                positive += 1
            earners.append({
                'chain': CHAIN,
                'address': subj,
                'contract': s['to'],
                'method': 'selector ' + s['sel'] + '（from と to を区別。receipt の ERC20 純増×実価格 − 実測ガス）',
                'count_24h': int(round(s['count'] * factor)),
                'est_profit_usd_24h': round(net_obs * factor, 6),
                'est_profit_usd_observed': round(net_obs, 6),
                'gas_usd_avg': round(sum(gases) / len(gases), 6) if gases else None,
                'speed_race': 'unknown',
                'evidence_tx': s['txs'][:3],
                'extrapolated': factor > 1.5,
            })
        detail.append(entry)

    earners.sort(key=lambda e: -e['est_profit_usd_observed'])
    earners = earners[:10]

    prio = state.setdefault('priority', {})
    for addr in PRIORITY:
        p = prio.get(addr)
        if not isinstance(p, dict):
            p = {'runs': 0, 'txs': 0, 'priced_txs': 0, 'net_usd_observed': 0.0}
            prio[addr] = p
        p['runs'] = int(p.get('runs', 0)) + 1
    for e in detail:
        for addr in (e['from'], e['to']):
            p = prio.get(addr)
            if not isinstance(p, dict):
                continue
            p['txs'] = int(p.get('txs', 0)) + int(e['txs_evaluated'])
            p['priced_txs'] = int(p.get('priced_txs', 0)) + int(e['priced_txs'])
            if e.get('est_profit_observed_usd') is not None:
                p['net_usd_observed'] = round(float(p.get('net_usd_observed', 0.0)) + e['est_profit_observed_usd'], 6)

    cum = state.setdefault('cum', {})
    prev = {}
    for k in ('runs', 'blocks_ok', 'txs_seen', 'priced_txs', 'positive_subjects', 'earners_listed', 'errors'):
        prev[k] = int(cum.get(k, 0))
    cum['runs'] = prev['runs'] + 1
    cum['blocks_ok'] = prev['blocks_ok'] + blocks_ok
    cum['txs_seen'] = prev['txs_seen'] + txs_seen
    cum['priced_txs'] = prev['priced_txs'] + reasons.get('ok', 0)
    cum['positive_subjects'] = prev['positive_subjects'] + positive
    cum['earners_listed'] = prev['earners_listed'] + len(earners)
    cum['errors'] = prev['errors'] + errors

    est_sum = 0.0
    for e in detail:
        v = e.get('est_profit_observed_usd')
        if v:
            est_sum += v

    return {
        'opportunities': len(detail),
        'est_net_usd': round(est_sum, 6),
        'positive': positive,
        'errors': int(errors),
        'chain': CHAIN,
        'head': head,
        'blocks_planned': BLOCKS,
        'blocks_ok': blocks_ok,
        'txs_seen': txs_seen,
        'subjects_total': len(subjects),
        'subjects_repeated': sum(1 for s in subjects.values() if s['count'] >= 2),
        'subjects_evaluated': len(detail),
        'receipts_tried': receipts_tried,
        'receipts_ok': receipts_ok,
        'priced_txs': reasons.get('ok', 0),
        'unpriced_subjects': sum(1 for e in detail if e['status'] == 'unpriced'),
        'reasons': reasons,
        'ref_targets': ref_targets,
        'unresolved_targets': [s for s in REF_SELECTORS if not (ref_targets.get(s) or {}).get('to')],
        'priority_progress': prio,
        'earners': earners,
        'subjects': detail,
        'factor_24h': round(factor, 2),
        'extrapolated': factor > 1.5,
        'native_usd': native_usd,
        'elapsed_sec': round(time.time() - t0, 1),
        'cum': cum,
        'cum_diff': {'prev': prev, 'now': dict(cum)},
    }
