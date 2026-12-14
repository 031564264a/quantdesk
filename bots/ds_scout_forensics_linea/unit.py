'''ds_scout_forensics_linea（scout）：Linea の直近ブロックの tx と receipt を流し見し、
送信者・呼び出し先のトークン正味増減（receipt の Transfer × DefiLlama 実価格）−送付ネイティブ−ガスで
「同じアドレスが繰り返しプラスを出している」候補を探す。自己完結・中継の research レーンだけを使う。'''
import time

import requests

INTERVAL_SEC = 1800
ENABLED = True

CHAIN = 'linea'
LANE = 'research'
RELAY = 'http://127.0.0.1:8545'
CALLER = 'ds_scout_forensics_linea'
DEFI_CHAIN = 'linea'
WETH = '0xe5d7c2a44ffddf6b295a15c148167daaaf5cf34f'
TRANSFER_TOPIC = '0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef'
SEGMENT = 60
MAX_TXS = 70
BLOCK_DEADLINE = 15.0
RECEIPT_DEADLINE = 30.0
HARD_DEADLINE = 45.0


def _rpc(method, params, timeout=10.0):
    r = requests.post(
        f'{RELAY}/{LANE}/{CHAIN}',
        json={'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params},
        headers={'X-QD-Caller': CALLER},
        timeout=timeout,
    )
    j = r.json()
    if not isinstance(j, dict):
        raise RuntimeError('bad json')
    if j.get('error') is not None:
        raise RuntimeError(str(j['error'])[:120])
    return j.get('result')


def _prices(keys, stats, t0):
    out = {}
    keys = sorted({k.lower() for k in keys if k})
    for i in range(0, len(keys), 40):
        rem = HARD_DEADLINE - (time.time() - t0)
        if rem <= 2:
            break
        chunk = keys[i:i + 40]
        url = 'https://coins.llama.fi/prices/current/' + ','.join(chunk) + '?searchWidth=4h'
        try:
            j = requests.get(url, timeout=min(8.0, rem)).json()
            for k, v in (j.get('coins') or {}).items():
                try:
                    out[k.lower()] = float((v or {}).get('price') or 0.0)
                except (TypeError, ValueError):
                    out[k.lower()] = 0.0
        except Exception:  # noqa: BLE001
            stats['errors'] += 1
    return out


def _decimals(tok, cache, stats, t0):
    if tok in cache:
        return cache[tok]
    rem = HARD_DEADLINE - (time.time() - t0)
    if rem <= 2:
        return None
    try:
        res = _rpc('eth_call', [{'to': tok, 'data': '0x313ce567'}, 'latest'], timeout=min(6.0, rem))
        d = int(res, 16) if res and res != '0x' else 18
        if d < 0 or d > 36:
            d = 18
    except Exception:  # noqa: BLE001
        stats['errors'] += 1
        return None
    if len(cache) < 2000:
        cache[tok] = d
    return d


def _net_usd(addr, tok_map, decs, prices):
    total = 0.0
    missing = 0
    for (a, tok), raw in tok_map.items():
        if a != addr:
            continue
        d = decs.get(tok)
        p = prices.get(f'{DEFI_CHAIN}:{tok}') or 0.0
        if d is None or p <= 0:
            missing += 1
            continue
        total += raw / float(10 ** d) * p
    return total, missing


def step(state):
    t0 = time.time()
    stats = {'errors': 0}
    out = {'errors': 0, 'opportunities': 0, 'est_net_usd': 0.0, 'positive': 0, 'earners': [], 'latest': {}}

    try:
        latest = int(_rpc('eth_blockNumber', [], timeout=8.0), 16)
    except Exception:  # noqa: BLE001
        out['errors'] = 1
        out['latest'] = {'error': 'eth_blockNumber', 'sec': round(time.time() - t0, 2)}
        return out

    end = latest - 2
    oldest = max(0, end - SEGMENT + 1)
    blocks = []
    bn = end
    while bn >= oldest and (time.time() - t0) < BLOCK_DEADLINE:
        try:
            b = _rpc('eth_getBlockByNumber', [hex(bn), True], timeout=8.0)
        except Exception:  # noqa: BLE001
            stats['errors'] += 1
            b = None
        if b:
            blocks.append(b)
        bn -= 1

    if not blocks:
        out['errors'] = stats['errors'] or 1
        out['latest'] = {'scanned_blocks': 0, 'latest_block': latest, 'sec': round(time.time() - t0, 2)}
        return out

    nblocks = len(blocks)
    try:
        ts_new = int(blocks[0].get('timestamp') or '0x0', 16)
        ts_old = int(blocks[-1].get('timestamp') or '0x0', 16)
    except (TypeError, ValueError):
        ts_new, ts_old = 0, 0
    if nblocks > 1 and ts_new > ts_old:
        avg_sec = (ts_new - ts_old) / float(nblocks - 1)
    else:
        avg_sec = 2.0
    avg_sec = max(0.05, avg_sec)
    scale = (86400.0 / avg_sec) / float(nblocks)

    txs = []
    for b in blocks:
        for tx in (b.get('transactions') or []):
            if len(txs) >= MAX_TXS:
                break
            if not isinstance(tx, dict):
                continue
            if not tx.get('to') or (tx.get('input') or '0x') == '0x':
                continue
            txs.append(tx)
        if len(txs) >= MAX_TXS:
            break

    dec_cache = {}
    if isinstance(state, dict):
        dc = state.get('decimals')
        if isinstance(dc, dict):
            dec_cache = dc
        else:
            state['decimals'] = dec_cache

    parsed = []
    tokens = set()
    for tx in txs:
        if (time.time() - t0) > RECEIPT_DEADLINE:
            break
        try:
            rc = _rpc('eth_getTransactionReceipt', [tx['hash']], timeout=8.0)
        except Exception:  # noqa: BLE001
            stats['errors'] += 1
            continue
        if not rc:
            continue
        if rc.get('status') not in ('0x1', 1, True):
            continue
        frm = (tx.get('from') or '').lower()
        to = (tx.get('to') or '').lower()
        if not frm or not to:
            continue
        try:
            value_wei = int(tx.get('value') or '0x0', 16)
        except (TypeError, ValueError):
            value_wei = 0
        selector = (tx.get('input') or '0x')[:10].lower()

        token_net = {}
        seen = set()
        paid_out = 0
        got_in = 0
        to_out = 0
        to_in = 0
        for lg in (rc.get('logs') or []):
            topics = lg.get('topics') or []
            if len(topics) != 3:
                continue
            if (topics[0] or '').lower() != TRANSFER_TOPIC:
                continue
            data = lg.get('data') or '0x'
            if not data.startswith('0x') or len(data) < 66:
                continue
            try:
                val = int(data[2:66], 16)
            except ValueError:
                continue
            if val <= 0:
                continue
            tok = (lg.get('address') or '').lower()
            f = '0x' + (topics[1] or '')[-40:].lower()
            t = '0x' + (topics[2] or '')[-40:].lower()
            if len(f) != 42 or len(t) != 42:
                continue
            seen.add(tok)
            if f == frm:
                token_net[(frm, tok)] = token_net.get((frm, tok), 0) - val
                paid_out += 1
            if t == frm:
                token_net[(frm, tok)] = token_net.get((frm, tok), 0) + val
                got_in += 1
            if f == to:
                token_net[(to, tok)] = token_net.get((to, tok), 0) - val
                to_out += 1
            if t == to:
                token_net[(to, tok)] = token_net.get((to, tok), 0) + val
                to_in += 1
        if not seen:
            continue
        tokens |= seen
        try:
            gas_used = int(rc.get('gasUsed') or '0x0', 16)
            gas_price = int(rc.get('effectiveGasPrice') or tx.get('gasPrice') or '0x0', 16)
        except (TypeError, ValueError):
            gas_used, gas_price = 0, 0
        parsed.append({
            'hash': tx['hash'], 'from': frm, 'to': to, 'selector': selector,
            'value_wei': value_wei, 'token_net': token_net,
            'paid_out': paid_out, 'got_in': got_in, 'to_out': to_out, 'to_in': to_in,
            'gas_used': gas_used, 'gas_price': gas_price,
        })

    price_keys = [f'{DEFI_CHAIN}:{t}' for t in tokens]
    price_keys.append(f'{DEFI_CHAIN}:{WETH}')
    price_keys.append('coingecko:ethereum')
    prices = _prices(price_keys, stats, t0)
    native_price = prices.get(f'{DEFI_CHAIN}:{WETH}') or prices.get('coingecko:ethereum') or 0.0

    if native_price <= 0:
        out['errors'] = stats['errors'] + 1
        out['latest'] = {
            'chain': CHAIN, 'latest_block': latest, 'scanned_blocks': nblocks,
            'scanned_txs': len(txs), 'parsed_txs': len(parsed),
            'native_price_missing': True, 'sec': round(time.time() - t0, 2),
        }
        return out

    decs = {}
    for tok in sorted(tokens):
        decs[tok] = _decimals(tok, dec_cache, stats, t0)

    agg = {}

    def _add(role, addr, contract, selector, profit, gas_usd, txh):
        key = (role, addr, contract, selector)
        d = agg.get(key)
        if d is None:
            d = {'role': role, 'address': addr, 'contract': contract, 'selector': selector,
                 'count': 0, 'positive': 0, 'sum': 0.0, 'gas_sum': 0.0, 'txs': []}
            agg[key] = d
        d['count'] += 1
        d['sum'] += profit
        if profit > 0:
            d['positive'] += 1
        d['gas_sum'] += gas_usd
        if len(d['txs']) < 5:
            d['txs'].append(txh)

    unpriced_skips = 0
    for tx in parsed:
        gas_usd = tx['gas_used'] * tx['gas_price'] / 1e18 * native_price
        value_usd = tx['value_wei'] / 1e18 * native_price
        if tx['got_in'] >= 1 and (tx['paid_out'] >= 1 or tx['value_wei'] > 0):
            net, missing = _net_usd(tx['from'], tx['token_net'], decs, prices)
            if missing:
                unpriced_skips += 1
            else:
                _add('sender', tx['from'], tx['to'], tx['selector'], net - value_usd - gas_usd, gas_usd, tx['hash'])
        if tx['to'] != tx['from'] and tx['to_in'] >= 1 and tx['to_out'] >= 1:
            net, missing = _net_usd(tx['to'], tx['token_net'], decs, prices)
            if missing:
                unpriced_skips += 1
            else:
                _add('to', tx['to'], tx['to'], tx['selector'], net, gas_usd, tx['hash'])

    cands = [d for d in agg.values() if d['count'] >= 2 and d['sum'] > 0]
    cands.sort(key=lambda x: -x['sum'])

    earners = []
    used = set()
    for d in cands:
        if len(earners) >= 10:
            break
        k = (d['address'], d['contract'])
        if k in used:
            continue
        used.add(k)
        role_jp = '送信者' if d['role'] == 'sender' else '呼び出し先'
        sel = d['selector']
        ctr = d['contract']
        cnt = d['count']
        method = (
            f'swap/arb 系 tx の{role_jp}トークン正味増減（receipt の Transfer × DefiLlama 実価格）'
            f'−送付ネイティブ−ガス。selector {sel} → 呼び出し先 {ctr}。'
            f'実測 {cnt} 件・窓 {nblocks} ブロック（約 {nblocks * avg_sec / 60.0:.1f} 分）の標本'
        )
        earners.append({
            'chain': CHAIN,
            'address': d['address'],
            'contract': d['contract'],
            'method': method,
            'count_24h': max(1, int(round(d['count'] * scale))),
            'est_profit_usd_24h': round(d['sum'] * scale, 4),
            'gas_usd_avg': round(d['gas_sum'] / max(1, d['count']), 6),
            'speed_race': 'unknown',
            'evidence_tx': d['txs'],
            'role': d['role'],
            'count_window': d['count'],
            'positive_window': d['positive'],
            'profit_window_usd': round(d['sum'], 4),
            'window_blocks': nblocks,
        })

    out['earners'] = earners
    out['opportunities'] = len(earners)
    out['est_net_usd'] = round(sum(e['est_profit_usd_24h'] for e in earners), 4)
    out['positive'] = sum(1 for e in earners if e['est_profit_usd_24h'] > 0)
    out['errors'] = stats['errors']
    out['latest'] = {
        'chain': CHAIN,
        'latest_block': latest,
        'scanned_blocks': nblocks,
        'blocks_span_sec': round(max(0, ts_new - ts_old), 1),
        'avg_block_sec': round(avg_sec, 3),
        'scanned_txs': len(txs),
        'parsed_txs': len(parsed),
        'tokens_seen': len(tokens),
        'tokens_priced': sum(1 for t in tokens if (prices.get(f'{DEFI_CHAIN}:{t}') or 0) > 0 and decs.get(t) is not None),
        'unpriced_skips': unpriced_skips,
        'native_price_usd': round(native_price, 2),
        'scale_to_24h': round(scale, 2),
        'earners': len(earners),
        'window_blocks': nblocks,
        'sec': round(time.time() - t0, 2),
    }
    return out
