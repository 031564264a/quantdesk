'''ds_thin_backrun_bsc_memepools（修正版）：BSC の薄い V2 プールで同一ブロックに反対方向の Swap が続いた事象を拾い、
当方が後追いで入った場合の純益を実測で見積もる。自己完結。
修正（判定役 2026-12-15）：bsc-0x306cd1b6 を有効根拠から外す。固定 130,000 gas は model_only に隔離し、
est_net_usd は競合 tx の receipt の gasUsed（取引相当）× effectiveGasPrice（実ガス価格）で引く。
確定済みの反対方向 Swap の存在だけを勝ちにせず、プール残高×DefiLlama 実価格の価格ずれから純益を出す。
race は won を出さない（同一ブロック後追いは lost、遅い相手は unknown）。'''
import time

import requests

INTERVAL_SEC = 300
ENABLED = True

RELAY = 'http://127.0.0.1:8545'
CALLER = 'ds_thin_backrun_bsc_memepools'
CHAIN = 'bsc'

SWAP_V2_TOPIC = '0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822'
FEE = 0.0025
GAS_MODEL = 130000
SCAN_BLOCKS = 20
CHUNK = 5
MAX_CAND = 8
THIN_USD = 500000.0
POOL_TTL = 90.0
SEEN_MAX = 400

BLOCKED = {
    '0x306cd1b67f53b3ec51dabe461c1b7c219a951a3c':
        'u_earner_follow: priced 30, net_sum -1691.86, positive_share 0.233 -> not eligible',
}
EVIDENCE = {
    '0x19454da65b0ccd577ba27bccdfbeff167cc427ea': 'notes/earners/bsc-0x19454da6.md',
    '0x2996930126840bdd0e89929d76e023dbc33fffa8': 'notes/earners/bsc-0x29969301.md',
    '0x98dbea0f68c789d666b63114853ee1ca708e57da': 'notes/earners/bsc-0x98dbea0f.md',
}


def _rpc(method, params):
    r = requests.post(
        f'{RELAY}/paper/{CHAIN}',
        json={'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params},
        headers={'X-QD-Caller': CALLER},
        timeout=25,
    )
    j = r.json()
    if 'error' in j:
        raise RuntimeError(str(j['error'])[:160])
    return j['result']


def _rpc_safe(method, params, default=None):
    try:
        return _rpc(method, params)
    except Exception:  # noqa: BLE001
        return default


def _hexint(s):
    try:
        return int(s, 16) if isinstance(s, str) and s else 0
    except Exception:  # noqa: BLE001
        return 0


def llama_prices(ids):
    ids = sorted(set(ids))
    if not ids:
        return {}
    try:
        j = requests.get('https://coins.llama.fi/prices/current/' + ','.join(ids), timeout=20).json()
    except Exception:  # noqa: BLE001
        return {}
    out = {}
    for k, v in (j.get('coins') or {}).items():
        try:
            out[k.lower()] = float(v['price'])
        except Exception:  # noqa: BLE001
            pass
    return out


def pool_info(state, pool):
    pools = state.setdefault('pools', {})
    now = time.time()
    p = pools.get(pool)
    if p and not all(k in p for k in ('t0', 't1', 'd0', 'd1')):
        p = None  # 古い版のキャッシュ（t0 なし）は捨てて読み直す（12-18 judge：KeyError 't0'）
    if p and now - p.get('ts', 0) < POOL_TTL:
        return p
    try:
        r = _rpc('eth_call', [{'to': pool, 'data': '0x0902f1ac'}, 'latest'])
    except Exception:  # noqa: BLE001
        if p:
            return p
        raise
    raw = r[2:] if isinstance(r, str) and r.startswith('0x') else (r or '')
    if len(raw) < 192:
        if p:
            return p
        raise RuntimeError('getReserves short')
    r0 = int(raw[0:64], 16)
    r1 = int(raw[64:128], 16)
    if p:
        p['r0'], p['r1'], p['ts'] = r0, r1, now
        return p
    t0 = '0x' + _rpc('eth_call', [{'to': pool, 'data': '0x0dfe1681'}, 'latest'])[-40:].lower()
    t1 = '0x' + _rpc('eth_call', [{'to': pool, 'data': '0xd21220a7'}, 'latest'])[-40:].lower()
    d0 = _hexint(_rpc('eth_call', [{'to': t0, 'data': '0x313ce567'}, 'latest'])) or 18
    d1 = _hexint(_rpc('eth_call', [{'to': t1, 'data': '0x313ce567'}, 'latest'])) or 18
    p = {'t0': t0, 't1': t1, 'd0': d0, 'd1': d1, 'r0': r0, 'r1': r1, 'ts': now}
    pools[pool] = p
    if len(pools) > 200:
        for k, _ in sorted(pools.items(), key=lambda kv: kv[1].get('ts', 0))[:100]:
            pools.pop(k, None)
    return p


def best_arb(r0h, r1h, p0, p1):
    best = (0.0, None, 0.0)
    for x, y, pin, pout, d in ((r0h, r1h, p0, p1, '0->1'), (r1h, r0h, p1, p0, '1->0')):
        if x <= 0 or y <= 0 or pin <= 0 or pout <= 0:
            continue
        P = pin / pout
        f = 1.0 - FEE
        val = y * f * x / P
        if val <= 0:
            continue
        q = val ** 0.5
        dx = (q - x) / f
        if dx <= 0 or dx > x * 50:
            continue
        out = y * f * dx / (x + f * dx)
        prof_usd = (out - P * dx) * pout
        if prof_usd > best[0]:
            best = (prof_usd, d, dx)
    return best


def step(state):
    errors = 0
    seen = state.get('seen')
    if not isinstance(seen, dict):  # 12-18 judge: 古い state.json の list 形で TypeError が続き 06:23 から止まっていた
        seen = state['seen'] = {}
    now = time.time()
    gas_price_now = _hexint(_rpc_safe('eth_gasPrice', []) or '0x0')

    try:
        head = _hexint(_rpc('eth_blockNumber', []))
    except Exception:  # noqa: BLE001
        return {'opportunities': 0, 'est_net_usd': 0.0, 'positive': 0, 'errors': 1}

    lo = max(0, head - SCAN_BLOCKS + 1)
    logs = []
    for start in range(lo, head + 1, CHUNK):
        end = min(start + CHUNK - 1, head)
        try:
            got = _rpc('eth_getLogs', [{'fromBlock': hex(start), 'toBlock': hex(end),
                                        'topics': [SWAP_V2_TOPIC]}])
            logs.extend(got or [])
        except Exception:  # noqa: BLE001
            errors += 1

    by = {}
    for lg in logs:
        try:
            if lg.get('removed'):
                continue
            d = lg.get('data') or ''
            if d.startswith('0x'):
                d = d[2:]
            if len(d) < 256:
                continue
            w = [int(d[i * 64:(i + 1) * 64], 16) for i in range(4)]
            a0in, a1in, a0out, a1out = w
            if a0in > 0 and a1out > 0 and a1in == 0 and a0out == 0:
                dr = '0->1'
            elif a1in > 0 and a0out > 0 and a0in == 0 and a1out == 0:
                dr = '1->0'
            else:
                continue
            blk = int(lg['blockNumber'], 16)
            pool = lg['address'].lower()
            by.setdefault((blk, pool), []).append({
                'li': int(lg['logIndex'], 16),
                'tx': lg['transactionHash'],
                'dir': dr,
                'in': a0in if dr == '0->1' else a1in,
                'out': a1out if dr == '0->1' else a0out,
            })
        except Exception:  # noqa: BLE001
            errors += 1

    cands = []
    for (blk, pool), arr in by.items():
        if len(arr) < 2:
            continue
        arr.sort(key=lambda x: x['li'])
        for i in range(len(arr) - 1):
            a, b = arr[i], arr[i + 1]
            if a['dir'] == b['dir']:
                continue
            k = f'{blk}:{pool}:{b["tx"]}'
            if k in seen:
                continue
            seen[k] = now
            cands.append({'block': blk, 'pool': pool, 'comp': b})
    cands.sort(key=lambda c: c['block'], reverse=True)
    cands = cands[:MAX_CAND]
    if len(seen) > SEEN_MAX:
        for k, _ in sorted(seen.items(), key=lambda kv: kv[1])[:SEEN_MAX]:
            seen.pop(k, None)

    opportunities = 0
    est_net = 0.0
    positive = 0
    model_net_sum = 0.0
    priced = 0
    unpriced = 0
    non_thin = 0
    blocked_n = 0
    gas_used_list, gwei_list, gas_usd_list = [], [], []
    events = []
    comp_stats = {}

    for c in cands:
        tx = _rpc_safe('eth_getTransactionByHash', [c['comp']['tx']])
        rc = _rpc_safe('eth_getTransactionReceipt', [c['comp']['tx']])
        if not tx or not rc:
            errors += 1
            unpriced += 1
            continue
        sender = (tx.get('from') or '').lower()
        inp = tx.get('input') or ''
        selector = inp[:10] if len(inp) >= 10 else inp
        if sender in BLOCKED:
            blocked_n += 1
            continue
        gas_used = _hexint(rc.get('gasUsed'))
        eff_price = _hexint(rc.get('effectiveGasPrice')) or _hexint(tx.get('gasPrice')) or gas_price_now
        try:
            pi = pool_info(state, c['pool'])
        except Exception:  # noqa: BLE001
            errors += 1
            unpriced += 1
            continue
        k0 = f'bsc:{pi["t0"]}'
        k1 = f'bsc:{pi["t1"]}'
        px = llama_prices([k0, k1, 'coingecko:binancecoin'])
        p0 = px.get(k0.lower(), 0.0)
        p1 = px.get(k1.lower(), 0.0)
        bnb = px.get('coingecko:binancecoin', 0.0)
        if p0 <= 0 or p1 <= 0 or bnb <= 0:
            unpriced += 1
            continue
        r0h = pi['r0'] / (10 ** pi['d0'])
        r1h = pi['r1'] / (10 ** pi['d1'])
        if r0h * p0 + r1h * p1 > THIN_USD:
            non_thin += 1
            continue
        prof, direction, _dx = best_arb(r0h, r1h, p0, p1)
        gas_usd_actual = gas_used * eff_price / 1e18 * bnb
        gas_usd_model = GAS_MODEL * gas_price_now / 1e18 * bnb if gas_price_now > 0 else 0.0
        net = prof - gas_usd_actual
        net_model = prof - gas_usd_model
        priced += 1
        opportunities += 1
        est_net += net
        model_net_sum += net_model
        if net > 0:
            positive += 1
        gas_used_list.append(gas_used)
        gwei_list.append(eff_price / 1e9)
        gas_usd_list.append(gas_usd_actual)
        st = comp_stats.setdefault(sender, {'address': sender, 'count': 0, 'selectors': {},
                                            'evidence': EVIDENCE.get(sender, '')})
        st['count'] += 1
        st['selectors'][selector] = st['selectors'].get(selector, 0) + 1
        detect_block = c['block']
        winner_block = _hexint(rc.get('blockNumber')) or c['block']
        race = 'lost' if winner_block <= detect_block else 'unknown'
        events.append({
            'pool': c['pool'], 'detect_block': detect_block, 'winner_block': winner_block,
            'race': race, 'net_usd': round(net, 6), 'profit_usd': round(prof, 6),
            'gas_used': gas_used, 'gas_price_gwei': round(eff_price / 1e9, 6),
            'gas_usd': round(gas_usd_actual, 6), 'dir': direction,
            'competitor': sender, 'selector': selector,
        })

    race_counts = {'won': 0, 'lost': 0, 'unknown': 0}
    for e in events:
        race_counts[e['race']] = race_counts.get(e['race'], 0) + 1

    def _avg(xs):
        return round(sum(xs) / len(xs), 6) if xs else 0.0

    return {
        'opportunities': opportunities,
        'est_net_usd': round(est_net, 6),
        'positive': positive,
        'errors': errors,
        'candidates': len(cands),
        'priced': priced,
        'unpriced': unpriced,
        'non_thin_skipped': non_thin,
        'blocked_competitors': blocked_n,
        'model_only_gas': GAS_MODEL,
        'model_only_net_sum_usd': round(model_net_sum, 6),
        'gas_used_avg': round(_avg(gas_used_list), 1),
        'gas_price_gwei_avg': _avg(gwei_list),
        'gas_usd_actual_avg': _avg(gas_usd_list),
        'race': race_counts,
        'events': events,
        'competitors': sorted(comp_stats.values(), key=lambda s: -s['count'])[:10],
        'head_block': head,
    }
