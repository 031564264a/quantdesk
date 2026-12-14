'''ds_scout_bridge_lag_earners（scout）：ブリッジで mint された資産の薄いプールが本拠地価格から
ずれている状態（bridged-asset-lag 型）を新しいチェーンで探し、そのずれを取っているアドレスを拾う。
research レーンの Transfer(from=0x0) と DEX の Swap ログ、dexscreener の価格・流動性だけを読む。自己完結。
'''
import time

import requests

INTERVAL_SEC = 1800
ENABLED = True
CALLER = 'ds_scout_bridge_lag_earners'
RELAY = 'http://127.0.0.1:8545/research'
DEX = 'https://api.dexscreener.com/latest/dex'
CHAINS = ['ink', 'soneium', 'plasma']

TRANSFER_TOPIC = '0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef'
V2_TOPIC = '0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822'
V3_TOPIC = '0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67'
ZERO_ADDR = '0x' + '0' * 40
ZERO_TOPIC = '0x' + '0' * 64

WINDOW_BLOCKS = 1800
MINT_CHUNK = 600
SWAP_WINDOW = 600
SWAP_CHUNK = 300
MAX_TOKENS_PER_CHAIN = 6
MAX_LAG_PAIRS_PER_CHAIN = 2
MIN_LOCAL_LIQ_USD = 20000.0
MIN_HOME_LIQ_USD = 100000.0
LAG_MIN = 0.01
LAG_MAX = 0.30
MIN_TX_PROFIT = 0.05
SWAP_FEE = 0.006
BRIDGE_FEE_PCT = 0.002
BRIDGE_FLAT_USD = 0.30
GAS_UNITS = 160000

_S = requests.Session()
_S.headers.update({'X-QD-Caller': CALLER})
_DEC_CACHE = {}


def rpc(chain, method, params):
    r = _S.post(f'{RELAY}/{chain}', json={'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params}, timeout=20)
    j = r.json()
    if 'result' not in j:
        raise RuntimeError(str(j.get('error'))[:120])
    return j['result']


def eth_call(chain, to, data):
    return rpc(chain, 'eth_call', [{'to': to, 'data': data}, 'latest'])


def get_logs(chain, address, topics, frm, to):
    p = {'fromBlock': hex(frm), 'toBlock': hex(to), 'topics': topics}
    if address:
        p['address'] = address
    return rpc(chain, 'eth_getLogs', [p]) or []


def decimals_of(chain, token):
    k = (chain, token)
    if k in _DEC_CACHE:
        return _DEC_CACHE[k]
    try:
        res = eth_call(chain, token, '0x313ce567')
        d = int(res, 16)
        if 0 <= d <= 36:
            _DEC_CACHE[k] = d
            return d
    except Exception:
        pass
    return None


def dex_get(path, params=None):
    r = _S.get(f'{DEX}{path}', params=params or {}, timeout=20)
    if r.status_code != 200:
        raise RuntimeError('dex ' + str(r.status_code))
    return r.json()


def _signed(w):
    v = int(w or '0', 16)
    if v >= (1 << 255):
        v -= (1 << 256)
    return v


def decode_swap(lg, ours_is_token0):
    tps = lg.get('topics') or []
    if len(tps) < 2:
        return None
    topic0 = str(tps[0] or '').lower()
    sender = '0x' + str(tps[1])[-40:].lower()
    who = sender
    if len(tps) >= 3:
        cand = '0x' + str(tps[2])[-40:].lower()
        if cand and cand != ZERO_ADDR:
            who = cand
    data = str(lg.get('data') or '')[2:]
    words = [data[i:i + 64] for i in range(0, len(data), 64)]
    if topic0 == V2_TOPIC:
        if len(words) < 4:
            return None
        a0in = int(words[0] or '0', 16)
        a1in = int(words[1] or '0', 16)
        a0out = int(words[2] or '0', 16)
        a1out = int(words[3] or '0', 16)
        recv, paid = (a0out, a1in) if ours_is_token0 else (a1out, a0in)
        if recv > 0:
            return ('buy', recv, who)
        if paid > 0:
            return ('sell', paid, who)
        return None
    if topic0 == V3_TOPIC:
        if len(words) < 2:
            return None
        amt = _signed(words[0]) if ours_is_token0 else _signed(words[1])
        if amt < 0:
            return ('buy', -amt, who)
        if amt > 0:
            return ('sell', amt, who)
        return None
    return None


def _f(x):
    try:
        return float(x or 0)
    except Exception:
        return 0.0


def step(state):
    t0 = time.time()
    errors = 0
    lags = []
    earners = []
    swaps_seen = 0
    tokens_scanned = 0
    chains_ok = 0
    total_net_scaled = 0.0
    positive = 0

    for chain in CHAINS:
        if time.time() - t0 > 45:
            break
        try:
            head = int(rpc(chain, 'eth_blockNumber', []), 16)
        except Exception:
            errors += 1
            continue
        chains_ok += 1
        gas_price = 0
        try:
            gas_price = int(rpc(chain, 'eth_gasPrice', []), 16)
        except Exception:
            errors += 1
        dt = WINDOW_BLOCKS * 2
        try:
            b1 = rpc(chain, 'eth_getBlockByNumber', [hex(head), False])
            b0 = rpc(chain, 'eth_getBlockByNumber', [hex(max(0, head - WINDOW_BLOCKS)), False])
            ts1 = int(b1['timestamp'], 16)
            ts0 = int(b0['timestamp'], 16)
            if ts1 > ts0:
                dt = ts1 - ts0
        except Exception:
            pass
        scale = min(86400.0 / max(dt, 900), 96.0)

        native_usd = 0.0
        try:
            sj = dex_get('/search', {'q': 'WETH'})
            best_liq, best_usd = 0.0, 0.0
            for p in sj.get('pairs') or []:
                if str(p.get('chainId') or '').lower() != chain:
                    continue
                bt = p.get('baseToken') or {}
                if str(bt.get('symbol') or '').upper() != 'WETH':
                    continue
                liq = _f((p.get('liquidity') or {}).get('usd'))
                if liq > best_liq:
                    best_liq, best_usd = liq, _f(p.get('priceUsd'))
            native_usd = best_usd
        except Exception:
            errors += 1
        gas_usd = (gas_price / 1e18) * GAS_UNITS * native_usd if native_usd else 0.0

        counts = {}
        cur = max(0, head - WINDOW_BLOCKS)
        scan_ok = True
        while cur <= head:
            to_b = min(cur + MINT_CHUNK - 1, head)
            try:
                logs = get_logs(chain, None, [TRANSFER_TOPIC, ZERO_TOPIC], cur, to_b)
            except Exception:
                errors += 1
                scan_ok = False
                break
            for lg in logs[:5000]:
                tok = str(lg.get('address') or '').lower()
                if tok:
                    counts[tok] = counts.get(tok, 0) + 1
            cur = to_b + 1
        if not scan_ok and not counts:
            continue
        tokens = [t for t, _ in sorted(counts.items(), key=lambda kv: -kv[1])[:MAX_TOKENS_PER_CHAIN]]

        lag_pairs = 0
        for tok in tokens:
            if time.time() - t0 > 45 or lag_pairs >= MAX_LAG_PAIRS_PER_CHAIN:
                break
            tokens_scanned += 1
            try:
                j = dex_get('/tokens/' + tok)
            except Exception:
                errors += 1
                continue
            best_pair = None
            for p in j.get('pairs') or []:
                if str(p.get('chainId') or '').lower() != chain:
                    continue
                liq = _f((p.get('liquidity') or {}).get('usd'))
                if liq < MIN_LOCAL_LIQ_USD or not p.get('priceUsd') or not p.get('pairAddress'):
                    continue
                if best_pair is None or liq > best_pair[0]:
                    best_pair = (liq, p)
            if not best_pair:
                continue
            liq_usd, pair = best_pair
            base = pair.get('baseToken') or {}
            quote = pair.get('quoteToken') or {}
            local_price = _f(pair.get('priceUsd'))
            if local_price <= 0:
                continue
            ours_is_base = str(base.get('address') or '').lower() == tok
            if ours_is_base:
                our_price = local_price
                our_symbol = str(base.get('symbol') or '').upper()
            else:
                pn = _f(pair.get('priceNative'))
                if pn <= 0:
                    continue
                our_price = local_price / pn
                our_symbol = str(quote.get('symbol') or '').upper()
            if our_price <= 0 or not our_symbol:
                continue
            home_price, home_liq = 0.0, 0.0
            try:
                sj2 = dex_get('/search', {'q': our_symbol})
            except Exception:
                errors += 1
                continue
            for hp in sj2.get('pairs') or []:
                if str(hp.get('chainId') or '').lower() == chain:
                    continue
                hb = hp.get('baseToken') or {}
                if str(hb.get('symbol') or '').upper() != our_symbol:
                    continue
                hliq = _f((hp.get('liquidity') or {}).get('usd'))
                if hliq < MIN_HOME_LIQ_USD:
                    continue
                hu = _f(hp.get('priceUsd'))
                if hu > 0 and hliq > home_liq:
                    home_liq, home_price = hliq, hu
            if home_price <= 0:
                continue
            lag = our_price / home_price - 1.0
            if not (LAG_MIN <= abs(lag) <= LAG_MAX):
                continue
            lag_pairs += 1
            pair_addr = str(pair['pairAddress']).lower()
            lags.append({'chain': chain, 'symbol': our_symbol, 'token': tok, 'pair': pair_addr,
                         'dex': pair.get('dexId'), 'local_price': round(our_price, 8),
                         'home_price': round(home_price, 8), 'lag_pct': round(lag * 100.0, 3),
                         'liquidity_usd': round(liq_usd, 1)})
            try:
                t0res = eth_call(chain, pair_addr, '0x0dfe1681')
                t0addr = ('0x' + str(t0res)[-40:]).lower()
            except Exception:
                errors += 1
                continue
            ours_is_token0 = (t0addr == tok)
            our_dec = decimals_of(chain, tok)
            if our_dec is None:
                continue
            profitable_dir = 'buy' if lag < 0 else 'sell'
            agg = {}
            cur2 = max(0, head - SWAP_WINDOW)
            while cur2 <= head:
                to_b = min(cur2 + SWAP_CHUNK - 1, head)
                try:
                    slog = get_logs(chain, pair_addr, [[V2_TOPIC, V3_TOPIC]], cur2, to_b)
                except Exception:
                    errors += 1
                    break
                for lg in slog:
                    swaps_seen += 1
                    dec = decode_swap(lg, ours_is_token0)
                    if not dec:
                        continue
                    direction, amount_raw, who = dec
                    if direction != profitable_dir or who == ZERO_ADDR:
                        continue
                    value_usd = amount_raw / (10 ** our_dec) * home_price
                    if value_usd <= 0:
                        continue
                    if value_usd > liq_usd:
                        value_usd = liq_usd
                    edge = value_usd * abs(lag)
                    cost = value_usd * (SWAP_FEE + BRIDGE_FEE_PCT) + BRIDGE_FLAT_USD + gas_usd
                    net = edge - cost
                    if net < MIN_TX_PROFIT:
                        continue
                    d = agg.setdefault(who, {'count': 0, 'net': 0.0, 'txs': []})
                    d['count'] += 1
                    d['net'] += net
                    txh = lg.get('transactionHash')
                    if txh and txh not in d['txs'] and len(d['txs']) < 3:
                        d['txs'].append(txh)
                cur2 = to_b + 1
            for who, d in agg.items():
                if d['count'] < 2:
                    continue
                prof24 = d['net'] * scale
                if prof24 <= 0:
                    continue
                earners.append({
                    'chain': chain,
                    'address': who,
                    'contract': pair_addr,
                    'method': 'bridge-lag ' + profitable_dir + ' on ' + our_symbol + ' lag ' + str(round(lag * 100.0, 2)) + '%',
                    'count_24h': int(round(d['count'] * scale)),
                    'est_profit_usd_24h': round(prof24, 4),
                    'gas_usd_avg': round(gas_usd, 6),
                    'speed_race': 'unknown',
                    'evidence_tx': d['txs'],
                })
                positive += 1
                total_net_scaled += prof24

    earners.sort(key=lambda e: e['est_profit_usd_24h'], reverse=True)
    earners = earners[:10]
    lags.sort(key=lambda x: abs(x['lag_pct']), reverse=True)
    return {
        'earners': earners,
        'earners_count': len(earners),
        'opportunities': len(lags),
        'est_net_usd': round(total_net_scaled, 4),
        'positive': positive,
        'errors': errors,
        'lags': lags[:20],
        'tokens_scanned': tokens_scanned,
        'swaps_seen': swaps_seen,
        'chains_ok': chains_ok,
    }
