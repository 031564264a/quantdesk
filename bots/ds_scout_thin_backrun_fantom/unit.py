'''ds_scout_thin_backrun_fantom: fantom の薄いプールで同一ブロック逆方向 Swap を探す scout。自己完結。'''
import time

import requests
from Crypto.Hash import keccak

INTERVAL_SEC = 900
ENABLED = True
RELAY = 'http://127.0.0.1:8545'
CHAIN = 'fantom'
CALLER = 'ds_scout_thin_backrun_fantom'
URL = f'{RELAY}/research/{CHAIN}'
HEADERS = {'Content-Type': 'application/json', 'X-QD-Caller': CALLER}


def _topic(sig):
    k = keccak.new(digest_bits=256)
    k.update(sig.encode())
    return '0x' + k.hexdigest()


SWAP_V2 = _topic('Swap(address,uint256,uint256,uint256,uint256,address)')
SWAP_V3 = _topic('Swap(address,address,int256,int256,uint160,uint128,int24)')
TRANSFER = _topic('Transfer(address,address,uint256)')
WFTM = '0x21be370d5312f44cb42ce377bc9b8a0cef1a4c83'
_PRICE = {}


def _rpc(method, params, timeout=20):
    r = requests.post(URL, json={'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params}, headers=HEADERS, timeout=timeout)
    r.raise_for_status()
    j = r.json()
    if j.get('error'):
        raise RuntimeError(str(j.get('error'))[:180])
    return j.get('result')


def _get_prices(tokens):
    now = time.time()
    need = []
    for t in tokens:
        t = t.lower()
        e = _PRICE.get(t)
        if (not e) or (now - e[0] > 600):
            need.append(t)
    need = list(dict.fromkeys(need))
    for i in range(0, len(need), 25):
        chunk = need[i:i + 25]
        keys = ','.join(f'{CHAIN}:{t}' for t in chunk)
        try:
            j = requests.get(f'https://coins.llama.fi/prices/current/{keys}', timeout=15).json()
            for k, v in (j.get('coins') or {}).items():
                addr = k.split(':')[-1].lower()
                pr = v.get('price')
                dec = v.get('decimals', 18)
                if pr is not None:
                    try:
                        d = int(dec) if dec is not None else 18
                    except Exception:
                        d = 18
                    _PRICE[addr] = (now, float(pr), d)
        except Exception:
            pass
    return _PRICE


def _block_ts(bn):
    try:
        b = _rpc('eth_getBlockByNumber', [hex(bn), False], timeout=12)
        return int(b['timestamp'], 16)
    except Exception:
        return None


def _get_logs(start, end, err_box):
    out = []
    b = start
    truncated = False
    while b <= end:
        e = min(end, b + 99)
        got = None
        try:
            got = _rpc('eth_getLogs', [{'fromBlock': hex(b), 'toBlock': hex(e), 'topics': [[SWAP_V2, SWAP_V3]]}], timeout=25)
        except Exception:
            got = []
            for tp in (SWAP_V2, SWAP_V3):
                try:
                    r2 = _rpc('eth_getLogs', [{'fromBlock': hex(b), 'toBlock': hex(e), 'topics': [tp]}], timeout=25)
                    if r2:
                        got.extend(r2)
                except Exception:
                    err_box[0] += 1
        if got:
            out.extend(got)
        b = e + 1
        if len(out) > 1500:
            truncated = True
            break
    return out, truncated


def _parse_logs(logs):
    items = []
    for lg in logs:
        try:
            tps = lg.get('topics') or []
            if not tps:
                continue
            t0 = tps[0].lower()
            data = (lg.get('data') or '0x')[2:]
            if t0 == SWAP_V2 and len(data) >= 256:
                w = [int(data[i:i + 64], 16) for i in range(0, 256, 64)]
                a0, a1, o0, o1 = w[0], w[1], w[2], w[3]
                if a0 > 0 or o1 > 0:
                    direction = 0
                elif a1 > 0 or o0 > 0:
                    direction = 1
                else:
                    continue
                size = max(a0, a1, o0, o1)
            elif t0 == SWAP_V3 and len(data) >= 320:
                w = [data[i:i + 64] for i in range(0, 320, 64)]
                def signed(x):
                    v = int(x, 16)
                    return v - (1 << 256) if v >= (1 << 255) else v
                a0 = signed(w[0])
                a1 = signed(w[1])
                if a0 == 0 and a1 == 0:
                    continue
                direction = 0 if a0 > 0 else 1
                size = abs(a0) if abs(a0) >= abs(a1) else abs(a1)
            else:
                continue
            items.append({
                'block': int(lg['blockNumber'], 16),
                'pool': lg['address'].lower(),
                'tx': lg['transactionHash'].lower(),
                'ix': int(lg.get('logIndex', '0x0'), 16),
                'dir': direction,
                'size': size,
            })
        except Exception:
            continue
    return items


def _candidates(items, limit=30):
    groups = {}
    for it in items:
        groups.setdefault((it['block'], it['pool']), []).append(it)
    seen = set()
    cand = []
    for (blk, pool), arr in groups.items():
        if len(arr) < 2:
            continue
        arr.sort(key=lambda x: x['ix'])
        for j in range(1, len(arr)):
            later = arr[j]
            for i in range(j):
                first = arr[i]
                if first['dir'] != later['dir'] and first['tx'] != later['tx']:
                    key = later['tx']
                    if key not in seen:
                        seen.add(key)
                        cand.append({
                            'block': blk,
                            'pool': pool,
                            'tx': later['tx'],
                            'opp_tx': first['tx'],
                            'dir': later['dir'],
                            'size': later['size'],
                        })
                    break
    cand.sort(key=lambda x: x['size'], reverse=True)
    return cand[:limit]


def step(state):
    t0 = time.time()
    err_box = [0]
    result = {'errors': 0, 'opportunities': 0, 'est_net_usd': 0.0, 'positive': 0, 'earners': [], 'explored': {}}
    try:
        head = int(_rpc('eth_blockNumber', [], timeout=15), 16)
    except Exception:
        result['errors'] = 1
        result['explored'] = {'chain': CHAIN, 'error': 'blockNumber', 'elapsed_sec': round(time.time() - t0, 2)}
        return result
    window_blocks = 600
    start = max(0, head - window_blocks + 1)
    logs, truncated = _get_logs(start, head, err_box)
    items = _parse_logs(logs)
    cand = _candidates(items, limit=30)
    pm = _get_prices([WFTM])
    native_price = pm[WFTM][1] if WFTM in pm else None
    processed = 0
    priced = 0
    unpriced = 0
    failed = 0
    agg = {}
    done_tx = set()
    for c in cand:
        if time.time() - t0 > 42:
            break
        txh = c['tx']
        if txh in done_tx:
            continue
        done_tx.add(txh)
        try:
            tx = _rpc('eth_getTransactionByHash', [txh], timeout=15)
            rec = _rpc('eth_getTransactionReceipt', [txh], timeout=15)
        except Exception:
            err_box[0] += 1
            failed += 1
            continue
        if not tx or not rec:
            failed += 1
            continue
        try:
            status = rec.get('status')
            if status is not None and int(status, 16) != 1:
                failed += 1
                continue
        except Exception:
            failed += 1
            continue
        processed += 1
        sender = (tx.get('from') or '').lower()
        to = (tx.get('to') or '').lower()
        if not sender or not to:
            unpriced += 1
            continue
        deltas = {}
        for lg in (rec.get('logs') or []):
            try:
                tps = lg.get('topics') or []
                if len(tps) < 3 or tps[0].lower() != TRANSFER:
                    continue
                frm = '0x' + tps[1][-40:].lower()
                too = '0x' + tps[2][-40:].lower()
                d = lg.get('data')
                val = int(d, 16) if d not in (None, '0x', '') else 0
                tok = lg['address'].lower()
                if frm == sender:
                    deltas[tok] = deltas.get(tok, 0) - val
                if too == sender:
                    deltas[tok] = deltas.get(tok, 0) + val
            except Exception:
                continue
        deltas = {k: v for k, v in deltas.items() if v != 0}
        if not deltas:
            unpriced += 1
            continue
        pm = _get_prices(list(deltas.keys()))
        usd = 0.0
        missing = False
        for tok, dv in deltas.items():
            e = pm.get(tok)
            if not e:
                missing = True
                break
            dec = e[2] if e[2] and e[2] > 0 else 18
            usd += dv * e[1] / (10 ** dec)
        if missing or native_price is None:
            unpriced += 1
            continue
        try:
            gas_used = int(rec.get('gasUsed', '0x0'), 16)
            egp = rec.get('effectiveGasPrice') or tx.get('gasPrice') or '0x0'
            gas_price = int(egp, 16)
            gas_usd = gas_used * gas_price / 1e18 * native_price
            val_wei = int(tx.get('value', '0x0'), 16)
            native_sent = val_wei / 1e18 * native_price
        except Exception:
            unpriced += 1
            continue
        net = usd - native_sent - gas_usd
        priced += 1
        inp = tx.get('input') or '0x'
        sel = inp[:10] if len(inp) >= 10 else '0x'
        a = agg.setdefault(sender, {
            'count': 0, 'profit': 0.0, 'gas_sum': 0.0, 'pos': 0,
            'evidence': [], 'contracts': {}, 'selectors': {}, 'pools': {}
        })
        a['count'] += 1
        a['profit'] += net
        a['gas_sum'] += gas_usd
        if net > 0:
            a['pos'] += 1
        if len(a['evidence']) < 5:
            a['evidence'].append(txh)
        a['contracts'][to] = a['contracts'].get(to, 0) + 1
        a['selectors'][sel] = a['selectors'].get(sel, 0) + 1
        a['pools'][c['pool']] = a['pools'].get(c['pool'], 0) + 1
    ts_head = _block_ts(head)
    ts_start = _block_ts(start)
    if ts_head and ts_start and ts_head > ts_start:
        window_sec = float(ts_head - ts_start)
    else:
        window_sec = float(max(1, window_blocks))
    scale = 86400.0 / window_sec if window_sec > 0 else 1.0
    earners = []
    for addr, a in agg.items():
        if a['profit'] <= 0:
            continue
        top_to = max(a['contracts'].items(), key=lambda kv: kv[1])[0]
        top_sel = max(a['selectors'].items(), key=lambda kv: kv[1])[0]
        top_pool = max(a['pools'].items(), key=lambda kv: kv[1])[0]
        earners.append({
            'chain': CHAIN,
            'address': addr,
            'contract': top_to,
            'method': f'thin-pool backrun: 同一ブロック内で同じプール {top_pool} に反対方向の Swap を含む tx の送信者。送信者の ERC20 正味×DefiLlama 実価格 − 送付ネイティブ − 実測ガス（selector {top_sel}）',
            'count_24h': round(a['count'] * scale, 2),
            'est_profit_usd_24h': round(a['profit'] * scale, 6),
            'gas_usd_avg': round(a['gas_sum'] / a['count'], 8) if a['count'] else 0.0,
            'speed_race': 'yes',
            'evidence_tx': a['evidence'],
            'count_window': a['count'],
            'profit_window_usd': round(a['profit'], 6),
            'positive_share': round(a['pos'] / a['count'], 3) if a['count'] else 0.0,
        })
    earners.sort(key=lambda x: x['est_profit_usd_24h'], reverse=True)
    result['errors'] = err_box[0]
    result['earners'] = earners[:10]
    result['explored'] = {
        'chain': CHAIN,
        'head_block': head,
        'window_blocks': window_blocks,
        'window_sec': round(window_sec, 1),
        'scale_to_24h': round(scale, 2),
        'swap_logs': len(logs),
        'swap_items': len(items),
        'groups': len(set((it['block'], it['pool']) for it in items)),
        'candidates': len(cand),
        'processed_txs': processed,
        'priced_txs': priced,
        'unpriced_txs': unpriced,
        'failed_txs': failed,
        'senders': len(agg),
        'earners_positive': len(earners),
        'native_price_usd': native_price,
        'truncated': truncated,
        'elapsed_sec': round(time.time() - t0, 2),
    }
    state['last_head'] = head
    return result
