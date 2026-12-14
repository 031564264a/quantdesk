'''ds_scout_bridged_lag_l2: ブリッジで 0x0 から mint された資産（bridged asset）の薄いプールを research レーンで調べ、
別チェーンの最大流動性ペアと比べた価格ずれと、そのプールで取引して稼いでいる送信者を実測で拾う scout。自己完結。'''
import time
from collections import defaultdict

import requests

INTERVAL_SEC = 1200
ENABLED = True

RELAY = 'http://127.0.0.1:8545'
CALLER = 'ds_scout_bridged_lag_l2'

CHAINS = ['base', 'optimism', 'arbitrum', 'linea', 'scroll']

TRANSFER = '0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef'
SWAP_V2 = '0xd78ad95fa46c994b6551d0ca85fc275fe613ce37657fb8d5e3d130840159d822'
SWAP_V3 = '0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67'
ZERO = '0x' + '0' * 64
WETH_ETH = '0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2'

WINDOW_BLOCKS = 300
MAX_TOKENS_PER_CHAIN = 2
MAX_SWAPS_PER_PAIR = 3
MIN_LIQ_USD = 1000.0
RPC_TIMEOUT = 12
DEX_TIMEOUT = 12


def _rpc(session, chain, method, params, errors):
    try:
        r = session.post(
            f'{RELAY}/research/{chain}',
            json={'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params},
            headers={'X-QD-Caller': CALLER},
            timeout=RPC_TIMEOUT,
        )
        j = r.json()
        if isinstance(j, dict) and j.get('result') is not None:
            return j['result']
        err = j.get('error') if isinstance(j, dict) else None
        errors.append(f'{chain}:{method}:{str(err)[:80]}')
    except Exception as e:  # noqa: BLE001
        errors.append(f'{chain}:{method}:{type(e).__name__}')
    return None


def _dex_tokens(session, address, errors, cache):
    a = address.lower()
    if a in cache:
        return cache[a]
    pairs = []
    try:
        r = session.get(f'https://api.dexscreener.com/latest/dex/tokens/{a}', timeout=DEX_TIMEOUT)
        pairs = r.json().get('pairs') or []
    except Exception as e:  # noqa: BLE001
        errors.append(f'dex_tokens:{type(e).__name__}')
    cache[a] = pairs
    return pairs


def _dex_search(session, symbol, errors, cache):
    sym = (symbol or '').strip().lower()
    if not sym:
        return []
    if sym in cache:
        return cache[sym]
    pairs = []
    try:
        r = session.get('https://api.dexscreener.com/latest/dex/search', params={'q': symbol}, timeout=DEX_TIMEOUT)
        pairs = r.json().get('pairs') or []
    except Exception as e:  # noqa: BLE001
        errors.append(f'dex_search:{type(e).__name__}')
    cache[sym] = pairs
    return pairs


def _f(x):
    try:
        v = float(x)
        if v != v or v in (float('inf'), float('-inf')):
            return 0.0
        return v
    except Exception:  # noqa: BLE001
        return 0.0


def _eth_usd(session, state, errors, tokcache):
    cached = state.get('eth_usd')
    if cached:
        return _f(cached)
    pairs = _dex_tokens(session, WETH_ETH, errors, tokcache)
    best_liq, best_pu = -1.0, 0.0
    for p in pairs:
        if p.get('chainId') != 'ethereum':
            continue
        pu = _f(p.get('priceUsd'))
        if pu <= 0:
            continue
        liq = _f((p.get('liquidity') or {}).get('usd'))
        if liq > best_liq:
            best_liq, best_pu = liq, pu
    if best_pu > 0:
        state['eth_usd'] = round(best_pu, 2)
    return best_pu


def _reference_price(session, symbol, errors, searchcache):
    sym = (symbol or '').strip().lower()
    pairs = _dex_search(session, symbol, errors, searchcache)
    best_liq, best_pu = -1.0, 0.0
    for p in pairs:
        bt = ((p.get('baseToken') or {}).get('symbol') or '').lower()
        if bt != sym:
            continue
        pu = _f(p.get('priceUsd'))
        if pu <= 0:
            continue
        liq = _f((p.get('liquidity') or {}).get('usd'))
        if liq > best_liq:
            best_liq, best_pu = liq, pu
    return best_pu


def _blknum(lg):
    try:
        return int(lg.get('blockNumber') or '0x0', 16)
    except Exception:  # noqa: BLE001
        return 0


def _net_usd_for(addr, logs, tok, quote_addr, price_tok, price_quote, dec_of):
    net = defaultdict(int)
    for lg in logs:
        topics = lg.get('topics') or []
        if len(topics) < 3:
            continue
        if (topics[0] or '').lower() != TRANSFER:
            continue
        ta = (lg.get('address') or '').lower()
        if ta != tok and ta != quote_addr:
            continue
        frm = '0x' + (topics[1] or '').lower()[-40:]
        to = '0x' + (topics[2] or '').lower()[-40:]
        if frm != addr and to != addr:
            continue
        data = lg.get('data') or '0x'
        try:
            val = int(data, 16) if len(data) > 2 else 0
        except Exception:  # noqa: BLE001
            continue
        if val == 0:
            continue
        if frm == addr:
            net[ta] -= val
        if to == addr:
            net[ta] += val
    usd = 0.0
    for ta, delta in net.items():
        if delta == 0:
            continue
        pr = price_tok if ta == tok else price_quote
        if pr <= 0:
            continue
        usd += (delta / (10.0 ** dec_of(ta))) * pr
    return usd


def step(state):
    t0 = time.time()
    session = requests.Session()
    errors = []
    tokcache = {}
    searchcache = {}
    eth_usd = _eth_usd(session, state, errors, tokcache)

    earners = {}
    opportunities = 0
    est_sum = 0.0
    positive = 0
    gas_unpriced = 0
    chains_ok = 0
    chains_err = 0
    mint_tokens = 0
    pairs_seen = 0
    swaps_seen = 0
    priced_swaps = 0

    dec_cache = state.setdefault('decimals', {})

    for chain in CHAINS:
        blk = _rpc(session, chain, 'eth_blockNumber', [], errors)
        if not blk:
            chains_err += 1
            continue
        try:
            bn = int(blk, 16)
        except Exception:  # noqa: BLE001
            chains_err += 1
            continue
        frm_b = max(0, bn - WINDOW_BLOCKS)
        logs = _rpc(session, chain, 'eth_getLogs',
                    [{'fromBlock': hex(frm_b), 'toBlock': hex(bn), 'topics': [TRANSFER, ZERO]}], errors)
        if logs is None:
            chains_err += 1
            continue
        chains_ok += 1

        mint_count = defaultdict(int)
        for lg in logs:
            ta = (lg.get('address') or '').lower()
            if ta:
                mint_count[ta] += 1
        mint_tokens += len(mint_count)
        top_tokens = [t for t, _ in sorted(mint_count.items(), key=lambda kv: (-kv[1], kv[0]))[:MAX_TOKENS_PER_CHAIN]]

        def dec_of(ta, _chain=chain, _cache=dec_cache):
            key = _chain + ':' + ta
            if key in _cache:
                return _cache[key]
            res = _rpc(session, _chain, 'eth_call', [{'to': ta, 'data': '0x313ce567'}, 'latest'], errors)
            d = 18
            try:
                if res and res != '0x':
                    d = int(res, 16)
                    if d < 0 or d > 36:
                        d = 18
            except Exception:  # noqa: BLE001
                d = 18
            if len(_cache) > 4000:
                _cache.clear()
            _cache[key] = d
            return d

        gas_price_wei = None
        for tok in top_tokens:
            pairs = _dex_tokens(session, tok, errors, tokcache)
            cand = []
            for p in pairs:
                if p.get('chainId') != chain:
                    continue
                base = ((p.get('baseToken') or {}).get('address') or '').lower()
                if base != tok:
                    continue
                if _f((p.get('liquidity') or {}).get('usd')) < MIN_LIQ_USD:
                    continue
                cand.append(p)
            if not cand:
                continue
            cand.sort(key=lambda p: (-_f((p.get('volume') or {}).get('h24')),
                                     -_f((p.get('liquidity') or {}).get('usd'))))
            p = cand[0]
            pair_addr = (p.get('pairAddress') or '').lower()
            price_usd = _f(p.get('priceUsd'))
            price_native = _f(p.get('priceNative'))
            quote_addr = ((p.get('quoteToken') or {}).get('address') or '').lower()
            base_sym = (p.get('baseToken') or {}).get('symbol') or ''
            if not pair_addr or price_usd <= 0:
                continue
            quote_usd = (price_usd / price_native) if price_native > 0 else 0.0
            ref = _reference_price(session, base_sym, errors, searchcache)
            dev = (price_usd / ref - 1.0) if ref > 0 else 0.0
            pairs_seen += 1

            sw = _rpc(session, chain, 'eth_getLogs',
                      [{'fromBlock': hex(frm_b), 'toBlock': hex(bn), 'address': pair_addr,
                        'topics': [[SWAP_V2, SWAP_V3]]}], errors)
            if not sw:
                continue
            sw = sorted(sw, key=_blknum, reverse=True)[:MAX_SWAPS_PER_PAIR]
            swaps_seen += len(sw)

            for lg in sw:
                txh = lg.get('transactionHash')
                if not txh:
                    continue
                rec = _rpc(session, chain, 'eth_getTransactionReceipt', [txh], errors)
                if not rec:
                    continue
                tx = _rpc(session, chain, 'eth_getTransactionByHash', [txh], errors)
                if not tx:
                    continue
                frm_a = (tx.get('from') or '').lower()
                to_a = (tx.get('to') or '').lower()
                addrs = []
                if frm_a and frm_a != pair_addr:
                    addrs.append(frm_a)
                if to_a and to_a != pair_addr and to_a != frm_a:
                    addrs.append(to_a)
                if not addrs:
                    continue
                rec_logs = rec.get('logs') or []
                best_addr, best_usd = None, None
                for a in addrs:
                    v = _net_usd_for(a, rec_logs, tok, quote_addr, price_usd, quote_usd, dec_of)
                    if best_usd is None or v > best_usd:
                        best_usd, best_addr = v, a
                if best_addr is None or best_usd is None:
                    continue

                try:
                    gas_used = int(rec.get('gasUsed') or '0x0', 16)
                except Exception:  # noqa: BLE001
                    gas_used = 0
                egp = rec.get('effectiveGasPrice')
                gp = 0
                try:
                    gp = int(egp, 16) if egp else 0
                except Exception:  # noqa: BLE001
                    gp = 0
                if gp <= 0:
                    if gas_price_wei is None:
                        r = _rpc(session, chain, 'eth_gasPrice', [], errors)
                        try:
                            gas_price_wei = int(r, 16) if r else 0
                        except Exception:  # noqa: BLE001
                            gas_price_wei = 0
                    gp = gas_price_wei or 0
                if eth_usd > 0:
                    gas_usd = gas_used * gp / 1e18 * eth_usd
                else:
                    gas_usd = 0.0
                    gas_unpriced += 1
                profit = best_usd - gas_usd

                opportunities += 1
                priced_swaps += 1
                est_sum += profit
                if profit > 0:
                    positive += 1

                key = chain + ':' + best_addr
                e = earners.get(key)
                if e is None:
                    e = {'chain': chain, 'address': best_addr, 'contract': to_a or best_addr,
                         'count_24h': 0, 'est_profit_usd_24h': 0.0, 'gas_sum': 0.0, 'gas_n': 0,
                         'dev': dev, 'symbol': base_sym, 'evidence_tx': []}
                    earners[key] = e
                e['count_24h'] += 1
                e['est_profit_usd_24h'] += profit
                e['gas_sum'] += gas_usd
                e['gas_n'] += 1
                if len(e['evidence_tx']) < 3:
                    e['evidence_tx'].append(txh)

    out = []
    for e in sorted(earners.values(), key=lambda x: -x['est_profit_usd_24h'])[:10]:
        out.append({
            'chain': e['chain'],
            'address': e['address'],
            'contract': e['contract'],
            'method': ('bridged asset thin-pool swap: 0x0 から mint された %s を1つのプールで売買'
                       '（観測時の本拠地比 %+.1f%%）。純益＝送信者のトークン純増×dexscreener 実価格−実測ガス'
                       % (e['symbol'] or '?', _f(e['dev']) * 100.0)),
            'count_24h': e['count_24h'],
            'est_profit_usd_24h': round(e['est_profit_usd_24h'], 4),
            'gas_usd_avg': round(e['gas_sum'] / max(1, e['gas_n']), 6),
            'speed_race': 'unknown',
            'evidence_tx': e['evidence_tx'],
        })

    return {
        'opportunities': opportunities,
        'est_net_usd': round(est_sum, 4),
        'positive': positive,
        'errors': len(errors),
        'errors_detail': errors[-5:],
        'earners': out,
        'earners_count': len(out),
        'chains_ok': chains_ok,
        'chains_err': chains_err,
        'mint_tokens': mint_tokens,
        'pairs': pairs_seen,
        'swaps_seen': swaps_seen,
        'priced_swaps': priced_swaps,
        'gas_unpriced': gas_unpriced,
        'eth_usd': eth_usd,
        'sec': round(time.time() - t0, 2),
    }
