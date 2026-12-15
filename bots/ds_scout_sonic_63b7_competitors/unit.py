'''ds_scout_sonic_63b7_competitors: copyable の sonic-0x63b7028a と同じ selector 0xa026383e を 0x5543c617… に送る競合を Swap ログから洗い出す scout。'''
import json
import time

import requests

INTERVAL_SEC = 900
ENABLED = True
CALLER = 'ds_scout_sonic_63b7_competitors'
RELAY = 'http://127.0.0.1:8545/research/sonic'
CHAIN = 'sonic'
TARGET = '0x5543c6176feb9b4b179078205d7c29eea2e2d695'
SELECTOR = '0xa026383e'
KNOWN_EARNER = '0x63b7028a28b04f5aedd1406718880177e695b220'
WS = '0x039e2fb66102314ce7b64ce5ce3e5183bc94ad38'
SWAP_V2 = '0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822'
SWAP_V3 = '0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67'
TRANSFER = '0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef'
HEADERS = {'X-QD-Caller': CALLER, 'Content-Type': 'application/json'}
WINDOW_BLOCKS = 7200
CHUNK = 1000
MAX_HASHES = 160
MAX_TXS = 80


def _to_int(x, default=0):
    try:
        if isinstance(x, str) and x.startswith('0x'):
            return int(x, 16)
        return int(x)
    except Exception:
        return default


def _rpc(method, params, timeout=25):
    r = requests.post(RELAY, json={'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params},
                      headers=HEADERS, timeout=timeout)
    j = r.json()
    if isinstance(j, dict) and j.get('error'):
        raise RuntimeError(str(j['error'])[:200])
    return j.get('result')


def _rpc_batch(calls, timeout=30):
    if not calls:
        return []
    payload = [{'jsonrpc': '2.0', 'id': i, 'method': m, 'params': p} for i, (m, p) in enumerate(calls)]
    try:
        r = requests.post(RELAY, json=payload, headers=HEADERS, timeout=timeout).json()
    except Exception:
        r = None
    if isinstance(r, list):
        out = [None] * len(calls)
        for item in r:
            if isinstance(item, dict) and isinstance(item.get('id'), int):
                i = item['id']
                if 0 <= i < len(out):
                    out[i] = item.get('result')
        return out
    out = []
    for m, p in calls:
        try:
            out.append(_rpc(m, p))
        except Exception:
            out.append(None)
    return out


def _pad(addr):
    a = addr.lower().replace('0x', '')
    return '0x' + '0' * (64 - len(a)) + a


def _addr_from_topic(t):
    return '0x' + t[-40:].lower()


def _llama_prices(tokens, errors):
    prices = {}
    toks = sorted(tokens)
    for i in range(0, len(toks), 40):
        chunk = toks[i:i + 40]
        ids = ','.join(f'{CHAIN}:{t}' for t in chunk)
        try:
            j = requests.get('https://coins.llama.fi/prices/current/' + ids, timeout=20).json()
            for k, v in (j.get('coins') or {}).items():
                addr = k.split(':', 1)[-1].lower()
                p = v.get('price') if isinstance(v, dict) else None
                if p is not None:
                    try:
                        prices[addr] = float(p)
                    except Exception:
                        pass
        except Exception:
            errors += 1
    return prices, errors


def step(state):
    t0 = time.time()
    errors = 0
    out = {'errors': 0, 'opportunities': 0, 'est_net_usd': 0.0, 'positive': 0,
           'earners': [], 'observed_txs': 0, 'candidate_txs': 0, 'priced_txs': 0,
           'window_blocks': 0, 'scale_to_24h': 0.0}
    try:
        latest_hex = _rpc('eth_blockNumber', [])
        latest = _to_int(latest_hex, 0)
    except Exception:
        out['errors'] = 1
        out['elapsed_sec'] = round(time.time() - t0, 2)
        return out
    if latest <= 0:
        out['errors'] = 1
        out['elapsed_sec'] = round(time.time() - t0, 2)
        return out
    start = max(0, latest - WINDOW_BLOCKS + 1)
    out['window_blocks'] = latest - start + 1
    span = float(latest - start + 1)
    try:
        b0 = _rpc('eth_getBlockByNumber', [hex(start), False]) or {}
        b1 = _rpc('eth_getBlockByNumber', [hex(latest), False]) or {}
        ts0 = _to_int(b0.get('timestamp'), 0)
        ts1 = _to_int(b1.get('timestamp'), 0)
        if ts1 > ts0:
            span = float(ts1 - ts0)
    except Exception:
        errors += 1
    span = max(span, 60.0)
    factor = 86400.0 / span
    out['scale_to_24h'] = round(factor, 2)
    router_topic = _pad(TARGET)
    tx_hashes = []
    seen = set()
    logs_seen = 0
    for topic0 in (SWAP_V2, SWAP_V3):
        if len(tx_hashes) >= MAX_HASHES:
            break
        lo = start
        while lo <= latest and len(tx_hashes) < MAX_HASHES:
            hi = min(lo + CHUNK - 1, latest)
            try:
                logs = _rpc('eth_getLogs', [{'fromBlock': hex(lo), 'toBlock': hex(hi),
                                              'topics': [topic0, router_topic]}]) or []
            except Exception:
                errors += 1
                logs = []
            for lg in logs:
                logs_seen += 1
                h = (lg.get('transactionHash') or '').lower()
                if h and h not in seen:
                    seen.add(h)
                    tx_hashes.append(h)
                    if len(tx_hashes) >= MAX_HASHES:
                        break
            lo = hi + 1
    out['observed_txs'] = len(tx_hashes)
    out['swap_logs'] = logs_seen
    if not tx_hashes:
        out['errors'] = errors
        out['elapsed_sec'] = round(time.time() - t0, 2)
        return out
    calls = [('eth_getTransactionByHash', [h]) for h in tx_hashes]
    tx_results = []
    for i in range(0, len(calls), 40):
        tx_results.extend(_rpc_batch(calls[i:i + 40]))
    candidates = []
    for h, tx in zip(tx_hashes, tx_results):
        if not isinstance(tx, dict):
            errors += 1
            continue
        inp = (tx.get('input') or '').lower()
        if inp.startswith(SELECTOR):
            candidates.append((h, tx))
    out['candidate_txs'] = len(candidates)
    if not candidates:
        out['errors'] = errors
        out['elapsed_sec'] = round(time.time() - t0, 2)
        return out
    candidates = candidates[:MAX_TXS]
    rc_calls = [('eth_getTransactionReceipt', [h]) for h, _ in candidates]
    rc_results = []
    for i in range(0, len(rc_calls), 20):
        rc_results.extend(_rpc_batch(rc_calls[i:i + 20]))
    parsed = []
    all_tokens = {WS}
    for (h, tx), rc in zip(candidates, rc_results):
        if not isinstance(rc, dict):
            errors += 1
            continue
        if _to_int(rc.get('status'), 0) != 1:
            continue
        frm = (tx.get('from') or '').lower()
        if not frm:
            continue
        ins, outs = {}, {}
        for lg in (rc.get('logs') or []):
            topics = lg.get('topics') or []
            if len(topics) < 3 or topics[0].lower() != TRANSFER:
                continue
            tok = (lg.get('address') or '').lower()
            a_from = _addr_from_topic(topics[1])
            a_to = _addr_from_topic(topics[2])
            val = _to_int(lg.get('data') or '0x', 0)
            if val <= 0:
                continue
            if a_from == frm:
                outs[tok] = outs.get(tok, 0) + val
            if a_to == frm:
                ins[tok] = ins.get(tok, 0) + val
        toks = set(ins) | set(outs)
        if not toks:
            continue
        all_tokens.update(toks)
        gas_used = _to_int(rc.get('gasUsed'), 0)
        eff = _to_int(rc.get('effectiveGasPrice'), 0)
        if eff <= 0:
            eff = _to_int(tx.get('gasPrice'), 0)
        tx_value = _to_int(tx.get('value'), 0)
        parsed.append({'hash': h, 'from': frm, 'ins': ins, 'outs': outs, 'tokens': toks,
                       'gas_used': gas_used, 'eff': eff, 'value': tx_value})
    if not parsed:
        out['errors'] = errors
        out['elapsed_sec'] = round(time.time() - t0, 2)
        return out
    toks_list = sorted(all_tokens)
    dec_calls = [('eth_call', [{'to': t, 'data': '0x313ce567'}, 'latest']) for t in toks_list]
    dec_results = []
    for i in range(0, len(dec_calls), 50):
        dec_results.extend(_rpc_batch(dec_calls[i:i + 50]))
    decimals = {}
    for t, res in zip(toks_list, dec_results):
        d = _to_int(res, 18) if res and res != '0x' else 18
        if d < 0 or d > 36:
            d = 18
        decimals[t] = d
    prices, errors = _llama_prices(all_tokens, errors)
    ws_price = prices.get(WS, 0.0)
    agg = {}
    priced_txs = 0
    positive = 0
    pos_sum = 0.0
    for p in parsed:
        net = 0.0
        priced_any = False
        for tok in p['tokens']:
            price = prices.get(tok)
            if price is None:
                continue
            d = decimals.get(tok, 18)
            unit = 10.0 ** d
            delta = (p['ins'].get(tok, 0) - p['outs'].get(tok, 0)) / unit
            net += delta * price
            priced_any = True
        if not priced_any:
            continue
        gas_usd = (p['gas_used'] * p['eff'] / 1e18) * ws_price
        native_usd = (p['value'] / 1e18) * ws_price
        net -= (gas_usd + native_usd)
        priced_txs += 1
        if net > 0:
            positive += 1
            pos_sum += net
        a = p['from']
        rec = agg.setdefault(a, {'net': 0.0, 'count': 0, 'gas': 0.0, 'txs': []})
        rec['net'] += net
        rec['count'] += 1
        rec['gas'] += gas_usd
        if len(rec['txs']) < 3:
            rec['txs'].append(p['hash'])
    earners = []
    for a, rec in agg.items():
        if rec['count'] <= 0:
            continue
        est = rec['net'] * factor
        earners.append({
            'chain': CHAIN,
            'address': a,
            'contract': TARGET,
            'method': 'swap(selector 0xa026383e) を 0x5543c617… に送る競合。送信者の ERC20 正味増減×DefiLlama 実価格 − 送付ネイティブ − 実測ガス（Swap ログ topic1=router）',
            'count_24h': int(round(rec['count'] * factor)),
            'est_profit_usd_24h': round(est, 4),
            'gas_usd_avg': round(rec['gas'] / rec['count'], 6),
            'speed_race': 'unknown',
            'evidence_tx': rec['txs'],
        })
    earners.sort(key=lambda x: x['est_profit_usd_24h'], reverse=True)
    earners = [e for e in earners if e['est_profit_usd_24h'] > 0][:10]
    out.update({
        'errors': errors,
        'opportunities': priced_txs,
        'est_net_usd': round(pos_sum, 6),
        'positive': positive,
        'priced_txs': priced_txs,
        'earners': earners,
        'native_price_usd': ws_price,
        'elapsed_sec': round(time.time() - t0, 2),
    })
    return out
