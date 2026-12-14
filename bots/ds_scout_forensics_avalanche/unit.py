'''ds_scout_forensics_avalanche（scout）：Avalanche C-Chain の DEX Swap を流し見し、
同じ送信者が繰り返しトークンを増やしている稼ぎ手を notes/earners 用に見つける。

型は ds_scout_forensics_optimism / ds_scout_forensics_sonic と同じ機械的チェック：
Swap ログ（Uniswap V2/V3 系）→ tx と receipt を取り、送信者の ERC20 正味増減
（receipt の Transfer × DefiLlama 実価格）− 送付ネイティブ − 実測ガス
（gasUsed×effectiveGasPrice×WAVAX 実価格）。価格や decimals の取れないトークンが
混ざる tx は丸ごと捨てる（過大評価の再発防止）。research レーンの読み取りだけ。
署名・送信・割り込みはしない。自己完結。
'''
import time

import requests

INTERVAL_SEC = 900
ENABLED = True
CALLER = 'ds_scout_forensics_avalanche'
CHAIN = 'avalanche'
BASE = 'http://127.0.0.1:8545/research/' + CHAIN

SWAP_V2 = '0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822'
SWAP_V3 = '0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67'
TRANSFER = '0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef'
WAVAX = '0xb31f66aa3c1e785363f0875a1b74e27b85fd66c7'
LLAMA_CHAIN = 'avax'

WINDOW_BLOCKS = 150
CHUNK_BLOCKS = 50
MAX_TXS = 60
TIME_BUDGET = 35.0
MAX_NEW_DECIMALS = 40


def rpc(method, params, timeout=15):
    r = requests.post(BASE, headers={'X-QD-Caller': CALLER}, timeout=timeout,
                      json={'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params})
    j = r.json()
    if 'error' in j:
        raise RuntimeError(str(j['error'])[:120])
    return j.get('result')


def to_int(x, default=0):
    try:
        return int(x, 16)
    except Exception:
        return default


def get_logs(lo, hi):
    return rpc('eth_getLogs', [{'fromBlock': hex(lo), 'toBlock': hex(hi),
                                'topics': [[SWAP_V2, SWAP_V3]]}], timeout=25) or []


def scan(start, end):
    logs, fails, lo = [], 0, start
    while lo <= end:
        span = min(CHUNK_BLOCKS, end - lo + 1)
        got = None
        while span >= 4:
            try:
                got = get_logs(lo, lo + span - 1)
                break
            except Exception:
                span //= 2
        if got is None:
            fails += 1
            lo += CHUNK_BLOCKS
            continue
        logs.extend(got)
        lo += span
    return logs, fails


def fetch_prices(tokens):
    out = {}
    keys = [LLAMA_CHAIN + ':' + a for a in sorted(tokens)]
    if LLAMA_CHAIN + ':' + WAVAX not in keys:
        keys.append(LLAMA_CHAIN + ':' + WAVAX)
    for i in range(0, len(keys), 40):
        batch = keys[i:i + 40]
        try:
            jj = requests.get('https://coins.llama.fi/prices/current/' + ','.join(batch),
                              timeout=10).json()
        except Exception:
            continue
        for ck, v in (jj.get('coins') or {}).items():
            p = v.get('price') if isinstance(v, dict) else None
            if p:
                out[ck.split(':', 1)[1].lower()] = float(p)
    return out


def step(state):
    t0 = time.time()
    out = {'opportunities': 0, 'est_net_usd': 0.0, 'positive': 0, 'errors': 0,
           'chain': CHAIN, 'txs_priced': 0, 'blocks': [], 'earners': []}
    errors = 0
    try:
        latest = to_int(rpc('eth_blockNumber', []))
    except Exception:
        out['errors'] = 1
        return out
    start = max(0, latest - WINDOW_BLOCKS + 1)
    out['blocks'] = [start, latest]

    logs, fails = scan(start, latest)
    errors += fails

    seen = list(state.get('seen') or [])
    seen_set = set(seen)
    picks, took = [], set()
    for lg in logs:
        h = (lg.get('transactionHash') or '').lower()
        if not h or h in seen_set or h in took:
            continue
        took.add(h)
        picks.append(h)
        if len(picks) >= MAX_TXS:
            break

    rows, attempted = [], []
    for h in picks:
        if time.time() - t0 > TIME_BUDGET:
            break
        attempted.append(h)
        try:
            tx = rpc('eth_getTransactionByHash', [h], timeout=12)
            rc = rpc('eth_getTransactionReceipt', [h], timeout=12)
        except Exception:
            errors += 1
            continue
        if not tx or not rc:
            continue
        sender = (tx.get('from') or '').lower()
        if not sender:
            continue
        deltas = {}
        for lg in (rc.get('logs') or []):
            tps = lg.get('topics') or []
            if len(tps) != 3 or (tps[0] or '').lower() != TRANSFER:
                continue
            frm = '0x' + (tps[1] or '')[-40:].lower()
            to_a = '0x' + (tps[2] or '')[-40:].lower()
            amt = to_int(lg.get('data'), 0)
            if amt == 0:
                continue
            tok = (lg.get('address') or '').lower()
            if not tok:
                continue
            if to_a == sender:
                deltas[tok] = deltas.get(tok, 0) + amt
            if frm == sender:
                deltas[tok] = deltas.get(tok, 0) - amt
        deltas = {k: v for k, v in deltas.items() if v != 0}
        rows.append({'tx': h, 'sender': sender, 'to': (tx.get('to') or '').lower(),
                     'sel': (tx.get('input') or '0x')[:10].lower(), 'deltas': deltas,
                     'value_wei': to_int(tx.get('value')),
                     'gas_wei': to_int(rc.get('gasUsed')) * to_int(rc.get('effectiveGasPrice'))})

    state['seen'] = (seen + attempted)[-4000:]

    tokens = set()
    for row in rows:
        tokens.update(row['deltas'].keys())
    prices = fetch_prices(tokens) if tokens else {}
    native = prices.get(WAVAX, 0.0)
    if tokens and native <= 0:
        out['errors'] = errors + 1
        return out

    dec_cache = state.get('decimals') or {}
    new_dec = [0]

    def dec_of(tok):
        if tok in dec_cache:
            return dec_cache[tok]
        if new_dec[0] >= MAX_NEW_DECIMALS or time.time() - t0 > 48:
            return None
        new_dec[0] += 1
        try:
            r = rpc('eth_call', [{'to': tok, 'data': '0x313ce567'}, 'latest'], timeout=8)
            if not r or r == '0x':
                return None
            d = to_int(r, -1)
        except Exception:
            return None
        if d < 0 or d > 36:
            return None
        dec_cache[tok] = d
        return d

    agg, total_net, n_pos, n_priced = {}, 0.0, 0, 0
    for row in rows:
        gross, ok = 0.0, True
        for tok, amt in row['deltas'].items():
            p = prices.get(tok)
            d = dec_of(tok)
            if p is None or d is None:
                ok = False
                break
            gross += amt / (10 ** d) * p
        if not ok:
            continue
        gas_usd = row['gas_wei'] / 1e18 * native
        net = gross - row['value_wei'] / 1e18 * native - gas_usd
        n_priced += 1
        total_net += net
        if net > 0:
            n_pos += 1
        key = (row['sender'], row['to'], row['sel'])
        a = agg.setdefault(key, {'n': 0, 'net': 0.0, 'gas': 0.0, 'txs': []})
        a['n'] += 1
        a['net'] += net
        a['gas'] += gas_usd
        if len(a['txs']) < 5:
            a['txs'].append(row['tx'])

    earners = []
    for (sender, to, sel), a in agg.items():
        if a['n'] < 2 or a['net'] <= 0:
            continue
        earners.append({
            'chain': CHAIN, 'address': sender, 'contract': to,
            'method': ('Swap tx の送信者トークン正味増減（receipt の Transfer × DefiLlama 実価格）'
                       '−送付ネイティブ−実測ガス。selector %s → 呼び出し先 %s' % (sel, to)),
            'count_24h': a['n'],
            'est_profit_usd_24h': round(a['net'], 4),
            'gas_usd_avg': round(a['gas'] / a['n'], 6),
            'speed_race': 'unknown',
            'evidence_tx': a['txs'],
        })
    earners.sort(key=lambda e: -e['est_profit_usd_24h'])

    state['decimals'] = dict(list(dec_cache.items())[-400:])
    out.update({'opportunities': len(rows), 'est_net_usd': round(total_net, 4),
                'positive': n_pos, 'errors': errors, 'txs_priced': n_priced,
                'earners': earners[:10]})
    return out
