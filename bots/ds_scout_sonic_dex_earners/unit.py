'''ds_scout_sonic_dex_earners: Sonic の Swap V2/V3 ログから、送信者の ERC20 正味増減×DefiLlama 実価格 − 送付ネイティブ − 実測ガス で利益を出している送信者を探す scout（判定役の指示 3 の修正版）。

observed / processed / priced を分け、探索結果を当方の opportunities・est_net_usd・positive から分離する。
自己完結。中継 research レーンのみ。署名・送金・ファイル操作なし。
'''
import time
from collections import Counter

import requests

INTERVAL_SEC = 900
ENABLED = True
RELAY = 'http://127.0.0.1:8545'
CHAIN = 'sonic'
CALLER = 'ds_scout_sonic_dex_earners'
RPC = RELAY + '/research/' + CHAIN
HEADERS = {'X-QD-Caller': CALLER, 'Content-Type': 'application/json'}

SWAP_V2 = '0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822'
SWAP_V3 = '0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67'
TRANSFER = '0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef'
NATIVE_WRAP = '0x039e2fb66102314ce7b64ce5ce3e5183bc94ad38'

WINDOW_BLOCKS = 300
MAX_TX = 250
BATCH = 10
T_LOGS = 15.0
T_TS_END = 22.0
T_REC_END = 34.0
T_DEC_END = 38.0
T_HARD_END = 50.0
LLAMA = 'https://coins.llama.fi/prices/current/'


def _post(payload, timeout):
    r = requests.post(RPC, json=payload, headers=HEADERS, timeout=timeout)
    return r.json()


def rpc(method, params, timeout=15):
    j = _post({'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params}, timeout)
    if not isinstance(j, dict) or 'error' in j:
        raise RuntimeError('rpc_error')
    return j.get('result')


def rpc_batch(calls, timeout=20):
    payload = []
    for i, (m, p) in enumerate(calls):
        payload.append({'jsonrpc': '2.0', 'id': i, 'method': m, 'params': p})
    j = _post(payload, timeout)
    if not isinstance(j, list) or len(j) != len(payload):
        raise RuntimeError('batch_unsupported')
    by_id = {}
    for it in j:
        if isinstance(it, dict) and 'id' in it:
            by_id[it['id']] = it
    out = []
    for i in range(len(payload)):
        it = by_id.get(i)
        if isinstance(it, dict) and 'result' in it:
            out.append(it.get('result'))
        else:
            out.append(None)
    return out


def get_logs_range(b, e, timeout=12):
    return rpc('eth_getLogs', [{'fromBlock': hex(b), 'toBlock': hex(e),
                                'topics': [[SWAP_V2, SWAP_V3]]}], timeout=timeout) or []


def fetch_swap_logs(b, e, deadline):
    try:
        return get_logs_range(b, e, 12), 0
    except Exception:
        pass
    logs = []
    errs = 0
    span = max(1, (e - b) // 4)
    cur = b
    while cur <= e and time.time() < deadline:
        end = min(e, cur + span - 1)
        try:
            logs += get_logs_range(cur, end, 8)
        except Exception:
            errs += 1
        cur = end + 1
    if cur <= e:
        errs += 1
    return logs, errs


def block_ts(num, timeout=8):
    b = rpc('eth_getBlockByNumber', [hex(num), False], timeout=timeout)
    return int(b['timestamp'], 16)


def sample_even(lst, n):
    if len(lst) <= n:
        return list(lst)
    step = len(lst) / float(n)
    return [lst[int(i * step)] for i in range(n)]


def fetch_tx_receipts(sampled, deadline):
    out = {}
    idx = 0
    while idx < len(sampled):
        remain = deadline - time.time()
        if remain < 6:
            break
        chunk = sampled[idx:idx + BATCH]
        idx += BATCH
        calls = []
        for h in chunk:
            calls.append(('eth_getTransactionByHash', [h]))
            calls.append(('eth_getTransactionReceipt', [h]))
        got = None
        try:
            got = rpc_batch(calls, timeout=min(20.0, max(5.0, remain)))
        except Exception:
            got = None
        if got is None:
            for h in chunk:
                if deadline - time.time() < 3:
                    break
                try:
                    tx = rpc('eth_getTransactionByHash', [h], timeout=8)
                except Exception:
                    tx = None
                try:
                    rc = rpc('eth_getTransactionReceipt', [h], timeout=8)
                except Exception:
                    rc = None
                out[h] = (tx, rc)
        else:
            for i, h in enumerate(chunk):
                tx = got[2 * i] if 2 * i < len(got) else None
                rc = got[2 * i + 1] if 2 * i + 1 < len(got) else None
                out[h] = (tx, rc)
    return out


def build_rec(tx, rc):
    frm = (tx.get('from') or rc.get('from') or '').lower()
    to = (tx.get('to') or rc.get('to') or '').lower()
    inp = tx.get('input') or '0x'
    selector = inp[:10].lower() if len(inp) >= 10 else '0x'
    try:
        value = int(tx.get('value') or '0x0', 16)
    except Exception:
        value = 0
    try:
        gas_used = int(rc.get('gasUsed') or '0x0', 16)
    except Exception:
        gas_used = 0
    egp = rc.get('effectiveGasPrice') or tx.get('gasPrice') or '0x0'
    try:
        gas_price = int(egp, 16) if isinstance(egp, str) else int(egp)
    except Exception:
        gas_price = 0
    deltas = {}
    for lg in rc.get('logs') or []:
        tps = lg.get('topics') or []
        if len(tps) < 3 or (tps[0] or '').lower() != TRANSFER:
            continue
        token = (lg.get('address') or '').lower()
        f = '0x' + tps[1][-40:].lower()
        t = '0x' + tps[2][-40:].lower()
        try:
            v = int(lg.get('data') or '0x0', 16)
        except Exception:
            continue
        if v <= 0:
            continue
        d = 0
        if t == frm:
            d += v
        if f == frm:
            d -= v
        if d:
            deltas[token] = deltas.get(token, 0) + d
    return {'from': frm, 'to': to, 'selector': selector, 'value': value,
            'gas_used': gas_used, 'gas_price': gas_price, 'deltas': deltas}


def parse_dec(res):
    try:
        if not res or res == '0x':
            return None
        d = int(res, 16)
        if 0 <= d <= 36:
            return d
    except Exception:
        pass
    return None


def fetch_decimals(tokens, cache, deadline):
    todo = [t for t in tokens if t not in cache]
    i = 0
    while i < len(todo):
        remain = deadline - time.time()
        if remain < 2:
            break
        chunk = todo[i:i + BATCH]
        i += BATCH
        got = None
        try:
            got = rpc_batch([('eth_call', [{'to': t, 'data': '0x313ce567'}, 'latest']) for t in chunk],
                            timeout=min(10.0, max(3.0, remain)))
        except Exception:
            got = None
        if got is None:
            for t in chunk:
                if time.time() > deadline:
                    break
                try:
                    res = rpc('eth_call', [{'to': t, 'data': '0x313ce567'}, 'latest'], timeout=6)
                except Exception:
                    res = None
                d = parse_dec(res)
                if d is not None:
                    cache[t] = d
        else:
            for t, res in zip(chunk, got):
                d = parse_dec(res)
                if d is not None:
                    cache[t] = d


def fetch_prices(tokens, deadline):
    out = {}
    ids = []
    for t in sorted(tokens):
        ids.append(CHAIN + ':' + t)
    i = 0
    while i < len(ids):
        remain = deadline - time.time()
        if remain < 2:
            break
        chunk = ids[i:i + 40]
        i += 40
        try:
            r = requests.get(LLAMA + ','.join(chunk), timeout=min(10.0, max(3.0, remain)))
            coins = (r.json() or {}).get('coins', {})
        except Exception:
            coins = {}
        for k, v in coins.items():
            try:
                addr = k.split(':', 1)[1].lower() if ':' in k else k.lower()
                px = float(v.get('price'))
                if px > 0:
                    out[addr] = px
            except Exception:
                continue
    return out


def step(state):
    t0 = time.time()
    dl_logs = t0 + T_LOGS
    dl_ts = t0 + T_TS_END
    dl_rec = t0 + T_REC_END
    dl_dec = t0 + T_DEC_END
    dl_hard = t0 + T_HARD_END
    dec_cache = state.setdefault('decimals', {})
    if len(dec_cache) > 2000:
        dec_cache.clear()
    out = {'opportunities': 0, 'est_net_usd': 0.0, 'positive': 0, 'errors': 0,
           'earners': [], 'chain': CHAIN, 'exploration_only': True}
    errors = 0
    try:
        head = int(rpc('eth_blockNumber', []), 16)
    except Exception:
        out['errors'] = 1
        out['reason'] = 'head_failed'
        out['elapsed_sec'] = round(time.time() - t0, 2)
        return out
    from_block = max(0, head - WINDOW_BLOCKS)

    logs, log_errs = fetch_swap_logs(from_block, head, dl_logs)
    errors += log_errs

    window_sec = None
    if time.time() < dl_ts:
        try:
            ts_head = block_ts(head, min(8.0, max(3.0, dl_ts - time.time())))
            fnum = from_block - 1 if from_block > 0 else 0
            ts_from = block_ts(fnum, min(8.0, max(3.0, dl_ts - time.time())))
            if ts_head > ts_from:
                window_sec = float(ts_head - ts_from)
        except Exception:
            errors += 1
    scale = (86400.0 / window_sec) if window_sec and window_sec > 0 else None

    hashes = []
    seen = set()
    for lg in logs:
        h = (lg.get('transactionHash') or '').lower()
        if h and h not in seen:
            seen.add(h)
            hashes.append(h)
    observed_txs = len(hashes)
    sampled = sample_even(hashes, MAX_TX)

    fetched = fetch_tx_receipts(sampled, dl_rec)

    processed = []
    failed_txs = 0
    reverted = 0
    for h in sampled:
        pair = fetched.get(h)
        if pair is None:
            continue
        tx, rc = pair
        if not isinstance(rc, dict) or not isinstance(tx, dict):
            failed_txs += 1
            continue
        st = rc.get('status')
        if st not in (None, '0x1', 1):
            reverted += 1
            continue
        rec = build_rec(tx, rc)
        if not rec['from']:
            failed_txs += 1
            continue
        rec['hash'] = h
        processed.append(rec)

    tokens = set([NATIVE_WRAP])
    for rec in processed:
        tokens.update(rec['deltas'].keys())

    fetch_decimals(tokens, dec_cache, dl_dec)
    prices = fetch_prices(tokens, dl_hard)
    native_px = prices.get(NATIVE_WRAP)

    senders = {}
    priced_txs = 0
    unpriced_txs = 0
    no_flow_txs = 0
    outflow_only_txs = 0
    measured_profit = 0.0
    for rec in processed:
        deltas = rec['deltas']
        if not deltas:
            no_flow_txs += 1
            continue
        if native_px is None:
            unpriced_txs += 1
            continue
        in_usd = 0.0
        out_usd = 0.0
        ok = True
        for tok, raw in deltas.items():
            px = prices.get(tok)
            dec = dec_cache.get(tok)
            if px is None or dec is None:
                ok = False
                break
            usd = raw / (10.0 ** dec) * px
            if usd > 0:
                in_usd += usd
            else:
                out_usd += usd
        if not ok:
            unpriced_txs += 1
            continue
        if in_usd <= 0.0 and rec['value'] == 0:
            outflow_only_txs += 1
            continue
        gas_usd = rec['gas_used'] * rec['gas_price'] / 1e18 * native_px
        sent_usd = rec['value'] / 1e18 * native_px
        net = in_usd + out_usd - sent_usd - gas_usd
        priced_txs += 1
        measured_profit += net
        s = senders.get(rec['from'])
        if s is None:
            s = {'count': 0, 'net_sum': 0.0, 'pos': 0, 'gas_sum': 0.0,
                 'contracts': Counter(), 'selectors': Counter(),
                 'tokens': Counter(), 'evidence': []}
            senders[rec['from']] = s
        s['count'] += 1
        s['net_sum'] += net
        if net > 0:
            s['pos'] += 1
        s['gas_sum'] += gas_usd
        if rec['to']:
            s['contracts'][rec['to']] += 1
        s['selectors'][rec['selector']] += 1
        for tok in deltas:
            s['tokens'][tok] += 1
        s['evidence'].append((net, rec['hash']))

    earners = []
    for addr, s in sorted(senders.items(), key=lambda kv: -kv[1]['net_sum']):
        if s['net_sum'] <= 0:
            continue
        cnt = s['count']
        main_c = s['contracts'].most_common(1)[0][0] if s['contracts'] else ''
        main_sel = s['selectors'].most_common(1)[0][0] if s['selectors'] else '0x'
        top_toks = ','.join([t for t, _ in s['tokens'].most_common(2)])
        ev = [h for _, h in sorted(s['evidence'], key=lambda x: -x[0])[:3]]
        earners.append({
            'chain': CHAIN,
            'address': addr,
            'contract': main_c,
            'method': ('DEX Swap 送信者（Swap V2/V3 ログの router へ tx。selector ' + main_sel +
                       '。送信者の ERC20 正味増減×DefiLlama 実価格 − 送付ネイティブ − 実測ガス。top_tokens ' + top_toks + '）'),
            'count_24h': round(cnt * scale, 2) if scale else cnt,
            'est_profit_usd_24h': round(s['net_sum'] * scale, 4) if scale else round(s['net_sum'], 4),
            'gas_usd_avg': round(s['gas_sum'] / cnt, 6),
            'speed_race': 'unknown',
            'evidence_tx': ev,
            'count_window': cnt,
            'est_profit_usd_window': round(s['net_sum'], 4),
            'positive_share': round(s['pos'] / cnt, 3),
        })
        if len(earners) >= 10:
            break

    out.update({
        'errors': errors,
        'earners': earners,
        'observed_swap_logs': len(logs),
        'observed_txs': observed_txs,
        'sampled_txs': len(sampled),
        'processed_txs': len(processed),
        'priced_txs': priced_txs,
        'unpriced_txs': unpriced_txs,
        'no_sender_flow_txs': no_flow_txs,
        'outflow_only_txs': outflow_only_txs,
        'failed_txs': failed_txs,
        'reverted_txs': reverted,
        'distinct_senders': len(senders),
        'positive_senders': sum(1 for s in senders.values() if s['net_sum'] > 0),
        'measured_profit_usd': round(measured_profit, 4),
        'window_blocks': WINDOW_BLOCKS,
        'window_sec': window_sec,
        'scale_to_24h': round(scale, 2) if scale else None,
        'native_price_usd': native_px,
        'head_block': head,
        'won_race': 0,
        'lost_race': 0,
        'unknown_race': len(earners),
        'timed_out': len(fetched) < len(sampled),
        'elapsed_sec': round(time.time() - t0, 2),
    })
    return out
