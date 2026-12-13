'''ds_scout_liq_aave_alt（scout）：Aave v3/v2 系の清算イベントを 5 チェーンで読み、繰り返し稼ぐ清算者を探す。

- 読むのは research レーンの中継だけ（送信・署名・鍵・ファイル操作なし）。自己完結。
- イベント：LiquidationCall(address,address,address,uint256,uint256,address,bool)。topic0 は実行時に keccak で導出する
  （Aave v2 と v3 は同じシグネチャ。期待値 0xe413a321e8681d831f4dbccbca790d2952b56f977908e45be37335533e005286）。
- 利益：受取担保 × 価格 − 返済額 × 価格 − ガス代（gasUsed × effectiveGasPrice × ネイティブ価格）。
  価格は api.dexscreener.com だけ。価格・decimals が取れない清算は利益に数えず unpriced に入れる。
- 速さ勝負の材料：同じブロックで清算した別の清算者の数（competitors）と transactionIndex を残す。
'''
import time
import statistics
from collections import defaultdict

import requests
from Crypto.Hash import keccak

INTERVAL_SEC = 900
ENABLED = True

RELAY = 'http://127.0.0.1:8545'
CALLER = 'ds_scout_liq_aave_alt'

TOPIC0 = '0x' + keccak.new(
    digest_bits=256,
    data=b'LiquidationCall(address,address,address,uint256,uint256,address,bool)',
).hexdigest()

CHAINS = {
    'ethereum':  {'dex': 'ethereum',  'native': '0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2', 'range': 80},
    'polygon':   {'dex': 'polygon',   'native': '0x0d500b1d8e8ef31e21c99d1db9a6444d3adf1270', 'range': 450},
    'bsc':       {'dex': 'bsc',       'native': '0xbb4cdb9cbd36b01bd1cbaebf2de08d9173bc095c', 'range': 500},
    'avalanche': {'dex': 'avalanche', 'native': '0xb31f66aa3c1e785363f0875a1b74e27b85fd66c7', 'range': 450},
    'gnosis':    {'dex': 'gnosis',    'native': '0xe91d153e0b41518a2ce8dd3d7944fa863463a97d', 'range': 350},
}


def rpc(chain, method, params, timeout=25):
    body = {'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params}
    r = requests.post('%s/research/%s' % (RELAY, chain), json=body,
                      headers={'X-QD-Caller': CALLER, 'content-type': 'application/json'},
                      timeout=timeout)
    j = r.json()
    if isinstance(j, dict) and j.get('error'):
        err = j['error']
        raise RuntimeError(str(err.get('message', err))[:150] if isinstance(err, dict) else str(err)[:150])
    return j.get('result') if isinstance(j, dict) else None


def w64(data):
    h = data[2:] if isinstance(data, str) and data.startswith('0x') else str(data or '')
    return [h[i:i + 64] for i in range(0, len(h), 64)]


def token_prices(dex_chain, tokens):
    out = {}
    toks = [t for t in dict.fromkeys(tokens) if isinstance(t, str) and t.startswith('0x')]
    for i in range(0, len(toks), 25):
        batch = toks[i:i + 25]
        url = 'https://api.dexscreener.com/tokens/v1/%s/%s' % (dex_chain, ','.join(batch))
        try:
            r = requests.get(url, timeout=20)
            if r.status_code != 200:
                continue
            data = r.json()
        except Exception:
            continue
        if not isinstance(data, list):
            continue
        for pair in data:
            if not isinstance(pair, dict):
                continue
            try:
                base = str((pair.get('baseToken') or {}).get('address', '')).lower()
                px = float(pair.get('priceUsd') or 0.0)
                liq = float((pair.get('liquidity') or {}).get('usd') or 0.0)
            except (TypeError, ValueError):
                continue
            if not base or px <= 0:
                continue
            cur = out.get(base)
            if cur is None or liq > cur[1]:
                out[base] = (px, liq)
    return {a: v[0] for a, v in out.items()}


def decimals_for(chain, tokens, cache):
    dec = {}
    for t in tokens:
        key = chain + ':' + t
        if key in cache:
            dec[t] = cache[key]
            continue
        d = None
        try:
            res = rpc(chain, 'eth_call', [{'to': t, 'data': '0x313ce567'}, 'latest'], timeout=12)
            if isinstance(res, str) and res not in ('0x', '0x0', ''):
                d = int(res, 16)
                if d < 0 or d > 36:
                    d = None
        except Exception:
            d = None
        cache[key] = d
        dec[t] = d
    return dec


def scan_chain(chain, cfg, state):
    st = state.setdefault('chain_state', {}).setdefault(chain, {})
    info = {'events': 0, 'liquidators': 0, 'unpriced': 0, 'blocks': 0, 'window_sec': 0,
            'profit_obs': 0.0, 'positive': 0, 'race_share': None, 'gas_missing': 0,
            'gas_price_ok': True, 'errors': []}
    earners = []
    try:
        head = int(rpc(chain, 'eth_blockNumber', []), 16)
    except Exception as exc:
        info['errors'].append('blockNumber: ' + str(exc)[:120])
        return info, earners
    rng = int(cfg['range'])
    last = int(st.get('last_block') or 0)
    from_b = last + 1 if 0 < last < head else head - rng + 1
    if from_b < 0:
        from_b = 0
    if head - from_b + 1 > rng:
        from_b = head - rng + 1
    to_b = head
    info['blocks'] = to_b - from_b + 1
    try:
        logs = rpc(chain, 'eth_getLogs', [{'fromBlock': hex(from_b), 'toBlock': hex(to_b),
                                           'topics': [TOPIC0]}], timeout=30)
    except Exception as exc:
        info['errors'].append('getLogs %d-%d: %s' % (from_b, to_b, str(exc)[:120]))
        st['last_block'] = to_b
        return info, earners
    st['last_block'] = to_b
    logs = logs if isinstance(logs, list) else []
    if len(logs) > 400:
        logs = logs[:400]
    win = 0
    try:
        b0 = rpc(chain, 'eth_getBlockByNumber', [hex(from_b), False], timeout=20)
        b1 = rpc(chain, 'eth_getBlockByNumber', [hex(to_b), False], timeout=20)
        win = int(b1['timestamp'], 16) - int(b0['timestamp'], 16)
    except Exception:
        win = 0
    if win <= 0:
        win = max(1, info['blocks'] * 2)
    info['window_sec'] = win
    evs = []
    for lg in logs:
        try:
            tp = lg.get('topics') or []
            ws = w64(lg.get('data'))
            if len(tp) < 4 or len(ws) < 4:
                continue
            liq = '0x' + ws[2][-40:].lower()
            if liq == '0x' + '0' * 40:
                continue
            evs.append({'liq': liq,
                        'col': '0x' + tp[1][-40:].lower(),
                        'debt': '0x' + tp[2][-40:].lower(),
                        'debt_amt': int(ws[0], 16),
                        'col_amt': int(ws[1], 16),
                        'block': int(lg.get('blockNumber') or '0x0', 16),
                        'tx': (lg.get('transactionHash') or '').lower(),
                        'pool': (lg.get('address') or '').lower()})
        except Exception:
            continue
    info['events'] = len(evs)
    if not evs:
        return info, earners
    by_block = defaultdict(set)
    for e in evs:
        by_block[e['block']].add(e['liq'])
    for e in evs:
        e['competitors'] = len(by_block[e['block']]) - 1
    raced = sum(1 for e in evs if e['competitors'] > 0)
    info['race_share'] = round(raced / float(len(evs)), 3)
    txs = list(dict.fromkeys([e['tx'] for e in evs if e['tx']]))[:12]
    gas_native = {}
    for tx in txs:
        try:
            rc = rpc(chain, 'eth_getTransactionReceipt', [tx], timeout=20) or {}
            gas_native[tx] = (int(rc.get('gasUsed') or '0x0', 16)
                              * int(rc.get('effectiveGasPrice') or '0x0', 16) / 1e18)
        except Exception as exc:
            info['errors'].append('receipt %s: %s' % (tx[:12], str(exc)[:100]))
    info['gas_missing'] = len([e for e in evs if e['tx'] and e['tx'] not in gas_native])
    toks = list(dict.fromkeys([e['col'] for e in evs] + [e['debt'] for e in evs]))[:12]
    dec = decimals_for(chain, toks, state.setdefault('dec_cache', {}))
    px = token_prices(cfg['dex'], toks + [cfg['native']])
    native_px = px.get(cfg['native'], 0.0)
    info['gas_price_ok'] = bool(native_px)
    rec = {}
    for e in evs:
        r = rec.setdefault(e['liq'], {'count': 0, 'priced': 0, 'profit': 0.0, 'gas_native': [],
                                      'gas_usd': [], 'race': False, 'txs': [], 'pool': e['pool'],
                                      'col': e['col'], 'debt': e['debt']})
        r['count'] += 1
        if e['tx']:
            r['txs'].append(e['tx'])
        if e['competitors'] > 0:
            r['race'] = True
        g_native = gas_native.get(e['tx'])
        if g_native is not None:
            r['gas_native'].append(g_native)
        pc = px.get(e['col'])
        pd = px.get(e['debt'])
        dc = dec.get(e['col'])
        dd = dec.get(e['debt'])
        if not pc or not pd or dc is None or dd is None:
            continue
        g_usd = (g_native or 0.0) * native_px if native_px else 0.0
        net = e['col_amt'] / float(10 ** dc) * pc - e['debt_amt'] / float(10 ** dd) * pd - g_usd
        r['priced'] += 1
        r['profit'] += net
        r['gas_usd'].append(g_usd)
        info['profit_obs'] += net
        if net > 0:
            info['positive'] += 1
    info['liquidators'] = len(rec)
    info['unpriced'] = sum(r['count'] - r['priced'] for r in rec.values())
    scale = 86400.0 / float(win)
    out = []
    for liq, r in rec.items():
        if r['gas_usd']:
            gas_usd_avg = round(sum(r['gas_usd']) / len(r['gas_usd']), 4)
        elif r['gas_native'] and native_px:
            gas_usd_avg = round(statistics.mean(r['gas_native']) * native_px, 4)
        else:
            gas_usd_avg = None
        est = r['profit'] * scale if r['priced'] > 0 else None
        out.append({'chain': chain,
                    'address': liq,
                    'contract': r['pool'],
                    'method': 'Pool.liquidationCall（LiquidationCall イベントで確認）',
                    'count_window': r['count'],
                    'count_24h': int(round(r['count'] * scale)),
                    'est_profit_usd_window': round(r['profit'], 4),
                    'est_profit_usd_24h': (round(est, 2) if est is not None else None),
                    'gas_usd_avg': gas_usd_avg,
                    'speed_race': 'yes' if r['race'] else ('no' if r['count'] >= 2 else 'unknown'),
                    'priced_share': round(r['priced'] / float(r['count']), 3),
                    'collateral': r['col'],
                    'debt_asset': r['debt'],
                    'evidence_tx': r['txs'][:3]})
    out.sort(key=lambda x: (x['est_profit_usd_24h'] is None,
                            -(x['est_profit_usd_24h'] or 0.0), -x['count_window']))
    return info, out[:10]


def step(state: dict) -> dict:
    started = time.time()
    errors = 0
    events = 0
    profit_obs = 0.0
    positive = 0
    all_earners = []
    per_chain = {}
    for chain, cfg in CHAINS.items():
        if time.time() - started > 45:
            per_chain[chain] = {'skipped': 'time_budget'}
            continue
        try:
            info, earners = scan_chain(chain, cfg, state)
        except Exception as exc:
            errors += 1
            per_chain[chain] = {'errors': [str(exc)[:150]]}
            continue
        events += info['events']
        profit_obs += info['profit_obs']
        positive += info['positive']
        errors += len(info['errors'])
        row = {'events': info['events'], 'liquidators': info['liquidators'],
               'unpriced': info['unpriced'], 'blocks': info['blocks'],
               'window_sec': info['window_sec'], 'race_share': info['race_share'],
               'gas_missing': info['gas_missing'], 'gas_price_ok': info['gas_price_ok']}
        if info['errors']:
            row['errors'] = info['errors'][:3]
        per_chain[chain] = row
        all_earners.extend(earners)
    all_earners.sort(key=lambda x: (x['est_profit_usd_24h'] is None,
                                    -(x['est_profit_usd_24h'] or 0.0), -x['count_window']))
    cache = state.get('dec_cache') or {}
    if len(cache) > 900:
        state['dec_cache'] = dict(list(cache.items())[-900:])
    return {'opportunities': events,
            'est_net_usd': round(profit_obs, 4),
            'positive': positive,
            'errors': errors,
            'topic0': TOPIC0,
            'earners': all_earners[:10],
            'chains': per_chain,
            'elapsed_sec': round(time.time() - started, 1),
            'note': 'est は 受取担保×価格 − 返済額×価格 − ガス代。価格=dexscreener、ガス=receipt の gasUsed×effectiveGasPrice×ネイティブ価格。est_profit_usd_24h は窓の秒数で 24 時間に引き伸ばした推定。'}
