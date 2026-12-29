'''ds_bridged_lag_measure: ブリッジ済みトークンの価格の割れ（cross-venue-split 型）を実データで測る。

修正 2026-12-15（judge 指示 1）:
- 以前はプールの token0/token1 と decimals を確かめずに価格を作り、300 USD の試算で +3509 USD などの
  異常値（8 件）を出していた。
- 今回はプールから token0()・token1()・decimals()・fee()・slot0()・liquidity()（無ければ getReserves()）を読み、
  プール価格を正しく計算して DefiLlama の実価格と比べる。|割れ| > 20% は suspect として隔離（利益に数えない）。
  300 USD を実際にスワップした受取を流動性から計算し、出口手数料と実測ガスを引く。
  価格が取れない・流動性が読めない場合は model_only（利益に数えない）。
'''
import time

import requests

INTERVAL_SEC = 600
ENABLED = True
RELAY = 'http://127.0.0.1:8545/paper'
CALLER = 'ds_bridged_lag_measure'
LLAMA = 'https://coins.llama.fi/prices/current/'

NOTIONAL_USD = 300.0
MAX_GAP_BPS = 2000.0
GAS_EST = 250000
SWAP_TOPIC0 = '0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67'

POOLS = [
    {'chain': 'sonic', 'pool': '0x6fb30f3fcb864d49cdff15061ed5c6adfee40b40', 'label': 'USDC.e / WETH'},
    {'chain': 'sonic', 'pool': '0x324963c267c354c7660ce8ca3f5f167e05649970', 'label': 'USDC.e / wS'},
]
NATIVE_PROXY = {'sonic': '0x039e2fb66102314ce7b64ce5ce3e5183bc94ad38'}

SEL = {
    'token0': '0x0dfe1681',
    'token1': '0xd21220a7',
    'fee': '0xddca3f43',
    'liquidity': '0x1a686502',
    'slot0': '0x3850c7bd',
    'decimals': '0x313ce567',
    'getReserves': '0x0902f1ac',
}


def rpc(chain, method, params, timeout=25):
    r = requests.post('%s/%s' % (RELAY, chain),
                      json={'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params},
                      headers={'X-QD-Caller': CALLER}, timeout=timeout)
    j = r.json()
    if j.get('error') or 'result' not in j:
        raise RuntimeError(str(j.get('error'))[:200])
    return j['result']


def eth_call(chain, to, data, timeout=25):
    return rpc(chain, 'eth_call', [{'to': to, 'data': data}, 'latest'], timeout)


def words(hexstr):
    h = hexstr[2:] if hexstr.startswith('0x') else hexstr
    return [h[i:i + 64] for i in range(0, len(h) - 63, 64)]


def w_addr(hexstr, i=0):
    return '0x' + words(hexstr)[i][24:]


def w_uint(hexstr, i=0):
    return int(words(hexstr)[i], 16)


def llama_prices(coins):
    if not coins:
        return {}
    try:
        r = requests.get(LLAMA + ','.join(coins), timeout=20)
        j = r.json()
    except Exception:
        return {}
    out = {}
    for k, v in (j.get('coins') or {}).items():
        p = v.get('price')
        if isinstance(p, (int, float)) and p > 0:
            out[k.lower()] = float(p)
    return out


def step(state):
    t_start = time.time()
    errors = 0
    dec_cache = state.setdefault('decimals', {})
    hist = state.setdefault('gap_hist', {})

    # 1) プールの token0/token1 と decimals（キャッシュ）
    infos = []
    for cfg in POOLS:
        c, pool = cfg['chain'], cfg['pool']
        try:
            t0 = w_addr(eth_call(c, pool, SEL['token0']))
            t1 = w_addr(eth_call(c, pool, SEL['token1']))
        except Exception:
            errors += 1
            continue
        dec = {}
        for tok in (t0, t1):
            k = (c + ':' + tok).lower()
            if dec_cache.get(k) is None:
                try:
                    dec_cache[k] = w_uint(eth_call(c, tok, SEL['decimals']))
                except Exception:
                    errors += 1
            dec[tok] = dec_cache.get(k)
        infos.append({'cfg': cfg, 'token0': t0, 'token1': t1,
                      'dec0': dec.get(t0), 'dec1': dec.get(t1)})

    # 2) DefiLlama の実価格（1 回にまとめる）
    coins = []
    for it in infos:
        c = it['cfg']['chain']
        coins.append(c + ':' + it['token0'])
        coins.append(c + ':' + it['token1'])
    for c, proxy in NATIVE_PROXY.items():
        coins.append(c + ':' + proxy)
    coins = list(dict.fromkeys(coins))
    prices = llama_prices(coins)

    results = []
    gas_cache = {}
    for it in infos:
        c = it['cfg']['chain']
        pool = it['cfg']['pool']
        res = {'chain': c, 'pool': pool, 'label': it['cfg']['label'], 'token0': it['token0'],
               'token1': it['token1'], 'dec0': it['dec0'], 'dec1': it['dec1'],
               'status': 'model_only', 'reason': None}

        # ガス（実測ガス価格 × ネイティブ価格。ネイティブは wS の価格で代用）
        if c not in gas_cache:
            try:
                gp = int(rpc(c, 'eth_gasPrice', []), 16)
            except Exception:
                errors += 1
                gp = None
            np_ = prices.get((c + ':' + NATIVE_PROXY.get(c, '')).lower())
            gas_cache[c] = (gp, np_)
        gp, np_ = gas_cache[c]
        gas_usd = (GAS_EST * gp / 1e18 * np_) if (gp and np_) else None

        # 価格
        p0 = prices.get((c + ':' + it['token0']).lower())
        p1 = prices.get((c + ':' + it['token1']).lower())
        if not p0 or not p1:
            res['reason'] = 'no_price'
            results.append(res)
            continue
        if it['dec0'] is None or it['dec1'] is None:
            res['reason'] = 'no_decimals'
            results.append(res)
            continue

        # プールの形（v3 → だめなら v2）
        version = None
        slot0 = None
        L = None
        fee_ppm = None
        reserves = None
        try:
            slot0 = w_uint(eth_call(c, pool, SEL['slot0']))
            L = w_uint(eth_call(c, pool, SEL['liquidity']))
            version = 'v3'
            try:
                fee_ppm = w_uint(eth_call(c, pool, SEL['fee']))
            except Exception:
                fee_ppm = None
        except Exception:
            version = None
        if version is None:
            try:
                rr = words(eth_call(c, pool, SEL['getReserves']))
                reserves = [int(rr[0], 16), int(rr[1], 16)]
                version = 'v2'
                fee_ppm = 3000
            except Exception:
                res['reason'] = 'pool_read_failed'
                results.append(res)
                errors += 1
                continue
        res['version'] = version
        res['fee_ppm'] = fee_ppm
        if version == 'v3' and (slot0 is None or not L):
            res['reason'] = 'no_liquidity'
            results.append(res)
            continue

        # プール価格（token1 per token0、人間単位）
        if version == 'v3':
            sqrtp = float(slot0) / float(2 ** 96)
            pool_price = (sqrtp * sqrtp) * (10.0 ** (it['dec0'] - it['dec1']))
        else:
            if not reserves[0] or not reserves[1]:
                res['reason'] = 'empty_reserves'
                results.append(res)
                continue
            pool_price = (reserves[1] / 10.0 ** it['dec1']) / (reserves[0] / 10.0 ** it['dec0'])
        if not pool_price or pool_price <= 0:
            res['reason'] = 'bad_price'
            results.append(res)
            continue

        oracle_price = p0 / p1
        gap_bps = (pool_price / oracle_price - 1.0) * 10000.0
        res.update({'pool_price': round(pool_price, 10), 'oracle_price': round(oracle_price, 10),
                    'gap_bps': round(gap_bps, 2)})

        h = hist.setdefault(pool, [])
        h.append([int(time.time()), round(gap_bps, 2)])
        if len(h) > 96:
            del h[:-96]

        if abs(gap_bps) > MAX_GAP_BPS:
            res['status'] = 'suspect'
            res['reason'] = 'gap_over_%dbps' % int(MAX_GAP_BPS)
            results.append(res)
            continue

        # 12-27 ガスが分からない回は費用 0 の黒字にしない（開いた・閉じたも決めず、次の回に判定する）
        if gas_usd is None:
            res['reason'] = 'no_gas_price'
            results.append(res)
            continue

        # 300 USD の実行試算（割れの有利な側から入る）
        fee = (fee_ppm or 3000) / 1e6
        if gap_bps > 0:
            amt_in_human = NOTIONAL_USD / p0
            zero_for_one = True
            dec_in, dec_out = it['dec0'], it['dec1']
            out_price = p1
        else:
            amt_in_human = NOTIONAL_USD / p1
            zero_for_one = False
            dec_in, dec_out = it['dec1'], it['dec0']
            out_price = p0
        amt_raw = amt_in_human * (10.0 ** dec_in)
        eff = amt_raw * (1.0 - fee)
        if version == 'v3':
            Ld = float(L)
            if zero_for_one:
                new_sqrtp = sqrtp / (1.0 + eff * sqrtp / Ld)
                out_raw = Ld * (sqrtp - new_sqrtp)
            else:
                new_sqrtp = sqrtp + eff / Ld
                out_raw = Ld * (1.0 / sqrtp - 1.0 / new_sqrtp)
        else:
            r_in, r_out = (reserves[0], reserves[1]) if zero_for_one else (reserves[1], reserves[0])
            out_raw = (r_out * eff / (r_in + eff)) if (r_in + eff) > 0 else 0.0
        out_human = out_raw / (10.0 ** dec_out)
        if out_human <= 0:
            res['reason'] = 'no_output'
            results.append(res)
            continue
        out_value = out_human * out_price
        gross = out_value - NOTIONAL_USD
        exit_fee = out_value * fee
        g = gas_usd
        net = gross - exit_fee - 2.0 * g
        res.update({'amount_in_usd': NOTIONAL_USD, 'out_usd': round(out_value, 6),
                    'gross_usd': round(gross, 6), 'exit_fee_usd': round(exit_fee, 6),
                    'gas_usd': round(g, 6), 'gas_priced': True,
                    'net_usd': round(net, 6), 'status': 'ok'})

        # net>0 のときだけ、同じプールの直近の Swap 送信者を記録（相手の証拠）
        if net > 0:
            try:
                bn = int(rpc(c, 'eth_blockNumber', []), 16)
                logs = rpc(c, 'eth_getLogs', [{'address': pool, 'topics': [SWAP_TOPIC0],
                                               'fromBlock': hex(max(0, bn - 500)),
                                               'toBlock': hex(bn)}])
                seen = {}
                for lg in logs[-60:]:
                    tp = lg.get('topics') or []
                    if len(tp) > 1:
                        a = ('0x' + tp[1][-40:]).lower()
                        seen[a] = seen.get(a, 0) + 1
                top = sorted(seen.items(), key=lambda kv: -kv[1])[:3]
                res['recent_swappers'] = [{'addr': a, 'n': n} for a, n in top]
                res['recent_swaps'] = len(logs)
            except Exception:
                res['recent_swappers'] = None

        results.append(res)

    ok = [r for r in results if r.get('status') == 'ok']
    gaps = [r for r in ok if (r.get('net_usd') or 0.0) > 0.0]
    # 12-22 paper-judge：開いたままの同じ割れを 10 分ごとに毎回足していた（1,091 回で 923 件・7,721 ドル）。
    # 1 つの割れは、閉じる（純益が 0 以下と読めた）まで 1 回だけ数える。読めなかった回は閉じたとみなさない。
    open_gaps = state.setdefault('open_gaps', {})
    opps = [r for r in gaps if r['pool'] not in open_gaps]
    for r in ok:
        if (r.get('net_usd') or 0.0) > 0.0:
            open_gaps.setdefault(r['pool'], int(t_start))
        else:
            open_gaps.pop(r['pool'], None)
    est = sum(r['net_usd'] for r in opps)
    unpriced = sum(1 for r in results if r.get('reason') in ('no_price', 'no_gas_price'))
    return {
        'fail_kind': {'price_unreliable': unpriced} if unpriced else {},
        'errors': errors,
        'opportunities': len(opps),
        'est_net_usd': round(est, 4),
        'positive': len(opps),
        'verified_checks': len(ok),
        'gaps_now': len(gaps),
        'gaps_now_net_usd': round(sum(r['net_usd'] for r in gaps), 4),
        'open_gaps': dict(open_gaps),
        'suspect': sum(1 for r in results if r.get('status') == 'suspect'),
        'model_only': sum(1 for r in results if r.get('status') == 'model_only'),
        'pools': len(POOLS),
        'notional_usd': NOTIONAL_USD,
        'max_gap_bps': MAX_GAP_BPS,
        'results': results,
        'elapsed_sec': round(time.time() - t_start, 2),
    }
