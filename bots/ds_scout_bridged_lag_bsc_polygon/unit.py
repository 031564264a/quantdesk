"""ds_scout_bridged_lag_bsc_polygon（scout）: BSC と Polygon のブリッジ資産の薄いプールが Ethereum 本拠地の価格からずれた状態を、research レーンの公開ログ（mint の Transfer from 0x0、V2/V3 Swap）と receipt で調べる。ずれたプールを Swap して receipt 上で純益プラスを繰り返す送信者を earners に返す。自己完結。
"""
import time

import requests

INTERVAL_SEC = 900
ENABLED = True

RELAY = 'http://127.0.0.1:8545'
LANE = 'research'
CALLER = 'ds_scout_bridged_lag_bsc_polygon'
LLAMA = 'https://coins.llama.fi/prices/current/'
DEXSCREENER = 'https://api.dexscreener.com/latest/dex/tokens/'

T_TRANSFER = '0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef'
T_ZERO = '0x' + '0' * 64
T_SWAP_V2 = '0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822'
T_SWAP_V3 = '0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67'

GAP_MIN = 0.01
LIQ_MIN = 5000.0
LIQ_MAX = 300000.0
MAX_POOLS_PER_CHAIN = 12
MAX_TXS_PER_CHAIN = 8
MAX_ABS_TX_USD = 500000.0
TIME_BUDGET_SEC = 45.0

CHAINS = {
    'bsc': {'block_sec': 0.75, 'window_sec': 300, 'native': '0xbb4cdb9cbd36b01bd1cbaebf2de08d9173bc095c', 'llama': 'bsc'},
    'polygon': {'block_sec': 2.1, 'window_sec': 300, 'native': '0x0d500b1d8e8ef31e21c99d1db9a6444d3adf1270', 'llama': 'polygon'},
}

ASSETS = {
    'bsc': [
        {'symbol': 'USDT', 'token': '0x55d398326f99059ff775485246999027b3197955', 'decimals': 18,
         'ref': 'ethereum:0xdac17f958d2ee523a2206206994597c13d831ec7'},
        {'symbol': 'USDC', 'token': '0x8ac76a51cc950d9822d68b83fe1ad97b32cd580d', 'decimals': 18,
         'ref': 'ethereum:0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48'},
        {'symbol': 'ETH', 'token': '0x2170ed0880ac9a755fd29b2688956bd959f933f8', 'decimals': 18,
         'ref': 'ethereum:0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2'},
        {'symbol': 'BTCB', 'token': '0x7130d2a12b9bcbfae4f2634d864a1ee1ce3ead9c', 'decimals': 18,
         'ref': 'ethereum:0x2260fac5e5542a773aa44fbcfedf7c193bc2c599'},
    ],
    'polygon': [
        {'symbol': 'USDC.e', 'token': '0x2791bca1f2de4661ed88a30c99a7a9449aa84174', 'decimals': 6,
         'ref': 'ethereum:0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48'},
        {'symbol': 'USDT', 'token': '0xc2132d05d31c914a87c6611c10748aeb04b58e8f', 'decimals': 6,
         'ref': 'ethereum:0xdac17f958d2ee523a2206206994597c13d831ec7'},
        {'symbol': 'WETH', 'token': '0x7ceb23fd6bc0add59e62ac25578270cff1b9f619', 'decimals': 18,
         'ref': 'ethereum:0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2'},
        {'symbol': 'WBTC', 'token': '0x1bfd67037b42cf73acf2047067bd4f2c47d9bfd6', 'decimals': 8,
         'ref': 'ethereum:0x2260fac5e5542a773aa44fbcfedf7c193bc2c599'},
    ],
}


def _rpc(chain, method, params):
    r = requests.post(RELAY + '/' + LANE + '/' + chain,
                      json={'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params},
                      headers={'X-QD-Caller': CALLER}, timeout=25)
    r.raise_for_status()
    j = r.json()
    if j.get('error'):
        raise RuntimeError(str(j.get('error'))[:200])
    return j.get('result')


def llama_prices(keys):
    out = {}
    if not keys:
        return out
    try:
        r = requests.get(LLAMA + ','.join(keys), timeout=20)
        j = r.json()
        for k, v in (j.get('coins') or {}).items():
            try:
                if v and v.get('price') is not None:
                    out[k] = float(v['price'])
            except Exception:
                continue
    except Exception:
        return out
    return out


def ds_pairs(token):
    try:
        r = requests.get(DEXSCREENER + token, timeout=20)
        j = r.json()
        pr = j.get('pairs')
        return pr if isinstance(pr, list) else []
    except Exception:
        return []


def native_price_fallback(chain, native_tok):
    best = None
    for p in ds_pairs(native_tok):
        try:
            if str(p.get('chainId', '')).lower() != chain:
                continue
            base = ((p.get('baseToken') or {}).get('address') or '').lower()
            if base != native_tok.lower():
                continue
            pu = p.get('priceUsd')
            if pu is None:
                continue
            liq = float((p.get('liquidity') or {}).get('usd') or 0)
            if best is None or liq > best[0]:
                best = (liq, float(pu))
        except Exception:
            continue
    return best[1] if best else None


def step(state):
    t0 = time.time()
    errors = 0
    opportunities = 0
    processed = 0
    priced = 0
    unpriced = 0
    failed = 0
    outliers = 0
    chains_out = {}
    earners_acc = {}

    ref_keys = sorted({a['ref'] for lst in ASSETS.values() for a in lst})
    ref_prices = llama_prices(ref_keys)
    if not ref_prices:
        errors += 1

    hist = state.setdefault('max_gap_hist', {})

    for chain, cfg in CHAINS.items():
        if time.time() - t0 > TIME_BUDGET_SEC:
            break
        info = {'chain': chain, 'window_sec': cfg['window_sec'], 'gap_min': GAP_MIN,
                'liq_min': LIQ_MIN, 'liq_max': LIQ_MAX}
        try:
            head = int(_rpc(chain, 'eth_blockNumber', []), 16)
        except Exception:
            errors += 1
            info['chain_error'] = True
            chains_out[chain] = info
            continue
        window_blocks = max(20, int(cfg['window_sec'] / cfg['block_sec']))
        scale = 86400.0 / float(cfg['window_sec'])
        info['head_block'] = head
        info['window_blocks'] = window_blocks
        info['scale_to_24h'] = round(scale, 2)

        bridged = {a['token'].lower(): a for a in ASSETS[chain]}
        bridged_dec = {a['token'].lower(): a['decimals'] for a in ASSETS[chain]}

        lag_pools = {}
        best = None
        pairs_seen = 0
        for a in ASSETS[chain]:
            if time.time() - t0 > TIME_BUDGET_SEC:
                break
            ref_price = ref_prices.get(a['ref'])
            if not ref_price:
                continue
            tok = a['token'].lower()
            for p in ds_pairs(a['token']):
                try:
                    if str(p.get('chainId', '')).lower() != chain:
                        continue
                    base = ((p.get('baseToken') or {}).get('address') or '').lower()
                    quote = ((p.get('quoteToken') or {}).get('address') or '').lower()
                    if tok != base and tok != quote:
                        continue
                    liq = float((p.get('liquidity') or {}).get('usd') or 0)
                    if liq < LIQ_MIN or liq > LIQ_MAX:
                        continue
                    pu = p.get('priceUsd')
                    if pu is None:
                        continue
                    pu = float(pu)
                    if tok == base:
                        p_token = pu
                    else:
                        pn = p.get('priceNative')
                        if pn in (None, 0):
                            continue
                        p_token = pu / float(pn)
                    if p_token <= 0:
                        continue
                    pairs_seen += 1
                    gap = p_token / ref_price - 1.0
                    pair = (p.get('pairAddress') or '').lower()
                    entry = {'symbol': a['symbol'], 'token': tok, 'pair': pair,
                             'dex': p.get('dexId'), 'liquidity_usd': round(liq, 1),
                             'pool_price_usd': p_token, 'home_price_usd': ref_price,
                             'gap': round(gap, 5)}
                    if best is None or abs(gap) > abs(best['gap']):
                        best = entry
                    if abs(gap) >= GAP_MIN and pair:
                        old = lag_pools.get(pair)
                        if old is None or abs(gap) > abs(old['gap']):
                            lag_pools[pair] = entry
                except Exception:
                    continue

        pools_sorted = sorted(lag_pools.values(),
                              key=lambda x: (-abs(x['gap']), -x['liquidity_usd']))[:MAX_POOLS_PER_CHAIN]
        info['pairs_seen'] = pairs_seen
        info['lag_pool_count'] = len(pools_sorted)
        info['top_gap'] = best
        info['lag_pools'] = pools_sorted
        opportunities += len(pools_sorted)
        if best is not None:
            arr = hist.setdefault(chain, [])
            arr.append(round(abs(float(best['gap'])), 5))
            hist[chain] = arr[-96:]

        pool_by_addr = {x['pair']: x for x in pools_sorted}
        if not pools_sorted:
            chains_out[chain] = info
            continue

        from_blk = hex(max(0, head - window_blocks + 1))
        token_addrs = [a['token'].lower() for a in ASSETS[chain]]
        mint_logs = 0
        try:
            logs = _rpc(chain, 'eth_getLogs', [{'fromBlock': from_blk, 'toBlock': hex(head),
                                               'address': token_addrs, 'topics': [T_TRANSFER, T_ZERO]}])
            mint_logs = len(logs or [])
        except Exception:
            errors += 1
        info['mint_logs'] = mint_logs

        swap_logs = []
        try:
            swap_logs = _rpc(chain, 'eth_getLogs', [{'fromBlock': from_blk, 'toBlock': hex(head),
                                                    'address': list(pool_by_addr.keys()),
                                                    'topics': [[T_SWAP_V2, T_SWAP_V3]]}]) or []
        except Exception:
            errors += 1
            info['swap_log_error'] = True
        info['swap_logs'] = len(swap_logs)

        tx_hashes = []
        seen = set()
        tx_pool = {}
        for lg in swap_logs:
            h = (lg.get('transactionHash') or '').lower()
            pa = (lg.get('address') or '').lower()
            if not h:
                continue
            if h not in seen:
                seen.add(h)
                tx_hashes.append(h)
            if pa in pool_by_addr and h not in tx_pool:
                tx_pool[h] = pa
        tx_hashes = tx_hashes[-MAX_TXS_PER_CHAIN:]
        info['candidate_txs'] = len(seen)
        info['processing_txs'] = len(tx_hashes)

        records = []
        for h in tx_hashes:
            if time.time() - t0 > TIME_BUDGET_SEC:
                break
            try:
                rc = _rpc(chain, 'eth_getTransactionReceipt', [h])
                tx = _rpc(chain, 'eth_getTransactionByHash', [h])
            except Exception:
                errors += 1
                continue
            if not rc or not tx:
                failed += 1
                continue
            if rc.get('status') not in (None, '0x1', 1):
                failed += 1
                continue
            snd = (tx.get('from') or '').lower()
            if not snd:
                failed += 1
                continue
            flows = {}
            for lg in (rc.get('logs') or []):
                tp = lg.get('topics') or []
                if len(tp) < 3 or (tp[0] or '').lower() != T_TRANSFER:
                    continue
                frm = ('0x' + (tp[1] or '')[-40:]).lower()
                to = ('0x' + (tp[2] or '')[-40:]).lower()
                if frm != snd and to != snd:
                    continue
                data = lg.get('data') or '0x0'
                if data in ('0x', ''):
                    continue
                try:
                    val = int(data, 16)
                except Exception:
                    continue
                if val == 0:
                    continue
                tl = (lg.get('address') or '').lower()
                flows[tl] = flows.get(tl, 0) + (val if to == snd else 0) - (val if frm == snd else 0)
            if not flows:
                unpriced += 1
                continue
            records.append({'hash': h, 'sender': snd, 'to': (tx.get('to') or '').lower(),
                            'value': tx.get('value') or '0x0', 'gas_price': tx.get('gasPrice'),
                            'flows': flows, 'rc': rc, 'pool': tx_pool.get(h)})

        dec_map = dict(bridged_dec)
        unknown = sorted({t for r in records for t in r['flows'] if t not in dec_map})
        for tok in unknown[:24]:
            if time.time() - t0 > TIME_BUDGET_SEC:
                break
            try:
                res = _rpc(chain, 'eth_call', [{'to': tok, 'data': '0x313ce567'}, 'latest'])
                if res and res not in ('0x', '0x0'):
                    d = int(res, 16)
                    if 0 <= d <= 36:
                        dec_map[tok] = d
            except Exception:
                errors += 1

        native_key = cfg['llama'] + ':' + cfg['native']
        pkeys = {native_key} | {cfg['llama'] + ':' + t for t in dec_map if t not in bridged}
        prices = llama_prices(sorted(pkeys))
        native_px = prices.get(native_key)
        if native_px is None:
            native_px = native_price_fallback(chain, cfg['native'])
        if native_px is None:
            errors += 1

        chain_earners = {}
        for r in records:
            processed += 1
            snd = r['sender']
            if native_px is None:
                unpriced += 1
                continue
            net = 0.0
            ok = True
            for tok, raw in r['flows'].items():
                if raw == 0:
                    continue
                dec = dec_map.get(tok)
                if dec is None:
                    ok = False
                    break
                meta = bridged.get(tok)
                if meta is not None:
                    px = ref_prices.get(meta['ref'])
                else:
                    px = prices.get(cfg['llama'] + ':' + tok)
                if not px:
                    ok = False
                    break
                net += (raw / float(10 ** dec)) * px
            if not ok:
                unpriced += 1
                continue
            try:
                val_wei = int(r['value'], 16)
            except Exception:
                val_wei = 0
            native_sent = val_wei / 1e18 * native_px
            rc = r['rc']
            try:
                gas_used = int(rc.get('gasUsed') or '0x0', 16)
            except Exception:
                gas_used = 0
            eff = rc.get('effectiveGasPrice')
            if eff is not None:
                try:
                    eff = int(eff, 16)
                except Exception:
                    eff = 0
            else:
                try:
                    eff = int(r['gas_price'] or '0x0', 16)
                except Exception:
                    eff = 0
            gas_usd = gas_used * eff / 1e18 * native_px
            tx_net = net - native_sent - gas_usd
            if abs(tx_net) > MAX_ABS_TX_USD:
                outliers += 1
                continue
            priced += 1
            if tx_net <= 0.0:
                continue
            agg = chain_earners.get(snd)
            if agg is None:
                agg = {'count': 0, 'profit': 0.0, 'gas_sum': 0.0, 'txs': [],
                       'pool': r['pool'], 'to': r['to']}
                chain_earners[snd] = agg
            agg['count'] += 1
            agg['profit'] += tx_net
            agg['gas_sum'] += gas_usd
            if len(agg['txs']) < 5:
                agg['txs'].append(r['hash'])

        for snd, agg in chain_earners.items():
            if agg['profit'] <= 0.001:
                continue
            pool = pool_by_addr.get(agg['pool']) or {}
            gap_pct = round(100.0 * float(pool.get('gap', 0.0) or 0.0), 2)
            method = ('bridged-asset lag: 本拠地(Ethereum)価格とずれた薄いブリッジ資産プール（'
                      + str(pool.get('symbol', '?')) + '/' + str(pool.get('dex', '?'))
                      + '、流動性 ' + str(pool.get('liquidity_usd', '?'))
                      + ' ドル、乖離 ' + str(gap_pct) + '%）を Swap。'
                      + 'receipt の送信者トークン正味 × DefiLlama 実価格 − 送付ネイティブ − 実測ガス')
            earners_acc[(chain, snd)] = {
                'chain': chain,
                'address': snd,
                'contract': agg['to'] or agg['pool'] or '',
                'method': method,
                'count_24h': round(agg['count'] * scale, 2),
                'est_profit_usd_24h': round(agg['profit'] * scale, 4),
                'gas_usd_avg': round(agg['gas_sum'] / max(1, agg['count']), 6),
                'speed_race': 'unknown',
                'evidence_tx': agg['txs'],
                'count_window': agg['count'],
                'est_profit_window_usd': round(agg['profit'], 6),
                'window_sec': cfg['window_sec'],
                'pool': agg['pool'],
                'pool_gap': pool.get('gap'),
                'pool_dex': pool.get('dex'),
            }

        info['processed_txs'] = len(records)
        info['earners'] = len(chain_earners)
        chains_out[chain] = info

    earners_top = sorted(earners_acc.values(), key=lambda x: -float(x['est_profit_usd_24h']))[:10]
    elapsed = round(time.time() - t0, 2)
    out = {
        'errors': errors,
        'opportunities': opportunities,
        'est_net_usd': 0.0,
        'positive': 0,
        'est_net_usd_scope': '0（earners の推定利益は earners[] のみ。当方の収益として計上しない）',
        'earners': earners_top,
        'chains': chains_out,
        'processed_txs': processed,
        'priced_txs': priced,
        'unpriced_txs': unpriced,
        'failed_txs': failed,
        'outliers': outliers,
        'max_gap_abs': {c: (v[-1] if v else None) for c, v in hist.items()},
        'elapsed_sec': elapsed,
    }
    if earners_top:
        out['earner_profit_window_usd'] = round(
            sum(float(e['est_profit_window_usd']) for e in earners_top), 6)
    return out
