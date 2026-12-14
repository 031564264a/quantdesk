'''ds_scout_liq_newchains（修正版 2026-12-14）

前版の問題（判定役の指摘）：Mantle の証拠取引2件で shape_ok 0/8・shape_mismatch 8/8。
topics 数と data 長を確かめずに indexed 引数を読んでいたため、担保額と債務額を取り違えていた。
この版：
 1) 固定対照の2取引について、ログごとに (発行元, topic0, topics 数, data 長) を残し、
    期待する ABI との差を ok / variant / mismatch で分類する。mismatch は復号しない・利益に数えない。
 2) 自然発生の窓（直近ブロック）の機会と、対照取引の機会を別々に数える。
 3) 価格が取れない機会は純益を「データなし」とし、est_net_usd に入れない（内訳を残す）。
自己完結・読み取りのみ。送信も署名もしない。
'''

import time

import requests

INTERVAL_SEC = 900
ENABLED = True

RELAY = 'http://127.0.0.1:8545'
CALLER = 'ds_scout_liq_newchains'

CHAINS = ['mantle', 'base', 'arbitrum', 'optimism', 'polygon']
WINDOW_BLOCKS = 30
MAX_LOGS = 24
MAX_RECEIPTS = 12

CONTROL_TXS = [
    ('mantle', '0x85c72ab7a05ffaa1aeb92ebb5a4dc815e3848d06744668a26a9921d4652ddb2b'),
    ('mantle', '0xdac04908ef761899e39918a78c8f9e2ca373b507684655c481364ce8706b519a'),
]

SLUG = {
    'ethereum': 'ethereum', 'arbitrum': 'arbitrum', 'base': 'base', 'optimism': 'optimism',
    'polygon': 'polygon', 'mantle': 'mantle', 'bsc': 'bsc', 'avalanche': 'avax',
    'gnosis': 'xdai', 'scroll': 'scroll', 'linea': 'linea', 'sonic': 'sonic', 'celo': 'celo',
    'unichain': 'unichain', 'blast': 'blast', 'mode': 'mode', 'zksync': 'era', 'metis': 'metis',
    'ink': 'ink', 'soneium': 'soneium', 'zora': 'zora', 'taiko': 'taiko',
}

BLOCK_SEC = {'mantle': 2.0, 'base': 2.0, 'arbitrum': 0.25, 'optimism': 2.0, 'polygon': 2.0,
             'ethereum': 12.0}

NATIVE_CG = {'mantle': 'coingecko:mantle', 'base': 'coingecko:ethereum',
             'arbitrum': 'coingecko:ethereum', 'optimism': 'coingecko:ethereum',
             'polygon': 'coingecko:matic-network', 'ethereum': 'coingecko:ethereum'}

try:
    from Crypto.Hash import keccak as _keccak

    def _topic0(sig):
        k = _keccak.new(digest_bits=256)
        k.update(sig.encode())
        return '0x' + k.hexdigest()
except Exception:
    def _topic0(sig):
        return None

_CALL_SIG = 'LiquidationCall(address,address,address,uint256,uint256,address,bool)'
_BORROW_SIG = 'LiquidateBorrow(address,address,uint256,address,uint256)'

LIQ_CALL = _topic0(_CALL_SIG)
if not LIQ_CALL:
    LIQ_CALL = '0xe413a321e8681d831f4dbccbca790d2952b56f977908e45be37335533e005286'
LIQ_BORROW = _topic0(_BORROW_SIG)
if not LIQ_BORROW:
    LIQ_BORROW = '0x298637f684da70674f26509b10f07ec2fbc77a335ab1e7d6215a4b2484d8bb52'
TOPICS = [LIQ_CALL, LIQ_BORROW]


def bump(err, kind):
    err['count'] = err.get('count', 0) + 1
    kinds = err.setdefault('kinds', {})
    kinds[kind] = kinds.get(kind, 0) + 1


def rpc(chain, method, params, timeout=20):
    r = requests.post(RELAY + '/research/' + chain,
                      json={'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params},
                      headers={'X-QD-Caller': CALLER, 'Content-Type': 'application/json'},
                      timeout=timeout)
    j = r.json()
    if isinstance(j, dict) and j.get('error'):
        raise RuntimeError(str(j['error'])[:120])
    return j.get('result')


def _words(data):
    h = data or '0x'
    if h.startswith('0x'):
        h = h[2:]
    return [h[i:i + 64] for i in range(0, len(h) - 1, 64)]


def _addr(word):
    if not word or len(word) < 40:
        return None
    return '0x' + word[-40:].lower()


def _int(word):
    try:
        return int(word, 16)
    except Exception:
        return 0


def _dbytes(data):
    h = data or '0x'
    if h.startswith('0x'):
        h = h[2:]
    return len(h) // 2


def decode_log(log):
    '''1ログを、期待する ABI の形と照合してから復号する。形が合わなければ復号しない。'''
    tp = [str(t).lower() for t in (log.get('topics') or [])]
    w = _words(log.get('data'))
    t0 = tp[0] if tp else ''
    meta = {'pool': (log.get('address') or '').lower(), 'topic0': t0,
            'topics': len(tp), 'data_bytes': _dbytes(log.get('data'))}
    if t0 and t0 == LIQ_CALL:
        if len(tp) == 4 and len(w) == 4:
            return dict(meta, tag='ok', event='LiquidationCall', layout='aave_v3_topics4_data4',
                        liquidator=_addr(w[2]), user=_addr(tp[3]),
                        collateral=_addr(tp[1]), debt=_addr(tp[2]),
                        debt_amount=_int(w[0]), coll_amount=_int(w[1]),
                        method='Aave 互換プールの liquidationCall（LiquidationCall を topics=4/data=4 と確認して復号）')
        if len(tp) == 4 and len(w) >= 3:
            return dict(meta, tag='variant', event='LiquidationCall', layout='aave_v3_no_bool',
                        liquidator=_addr(w[2]), user=_addr(tp[3]),
                        collateral=_addr(tp[1]), debt=_addr(tp[2]),
                        debt_amount=_int(w[0]), coll_amount=_int(w[1]),
                        method='Aave 互換プールの liquidationCall（LiquidationCall・末尾の bool 無し）')
        return dict(meta, tag='mismatch', event='LiquidationCall')
    if t0 and t0 == LIQ_BORROW:
        if len(tp) == 1 and len(w) == 5:
            return dict(meta, tag='ok', event='LiquidateBorrow', layout='compound_data5',
                        liquidator=_addr(w[0]), user=_addr(w[1]),
                        debt_amount=_int(w[2]), collateral=_addr(w[3]), coll_amount=_int(w[4]),
                        method='Compound 互換の liquidateBorrow（LiquidateBorrow を topics=1/data=5 と確認して復号）')
        if len(tp) == 4 and len(w) == 2:
            return dict(meta, tag='variant', event='LiquidateBorrow', layout='compound_indexed3_data2',
                        liquidator=_addr(tp[1]), user=_addr(tp[2]),
                        debt_amount=_int(tp[3]), collateral=_addr(w[0]), coll_amount=_int(w[1]),
                        method='Compound 互換の liquidateBorrow（indexed 3 つの変種）')
        return dict(meta, tag='mismatch', event='LiquidateBorrow')
    return dict(meta, tag='other', event=None)


def fetch_prices(ids):
    '''llama の実価格。取れなかったものは入らない（= データなし扱い）。'''
    out = {}
    ids = sorted(set(i.lower() for i in ids if i))
    for i in range(0, len(ids), 40):
        chunk = ids[i:i + 40]
        try:
            j = requests.get('https://coins.llama.fi/prices/current/' + ','.join(chunk),
                             timeout=20).json()
        except Exception:
            continue
        for k, v in (j.get('coins') or {}).items():
            if isinstance(v, dict):
                out[k.lower()] = v
    return out


def tprice(prices, chain, addr):
    if not addr:
        return None
    slug = SLUG.get(chain)
    if not slug:
        return None
    e = prices.get((slug + ':' + addr.lower()).lower())
    if not e:
        return None
    pr = e.get('price')
    dec = e.get('decimals')
    conf = e.get('confidence')
    if not pr or pr <= 0 or dec is None:
        return None
    if conf is not None and conf < 0.5:
        return None
    return {'price': pr, 'decimals': int(dec), 'confidence': conf}


def step(state):
    t_start = time.time()
    err = {'count': 0, 'kinds': {}}
    cum = state.setdefault('cum', {})
    for k in ('runs', 'control_logs', 'shape_ok', 'shape_variant', 'shape_mismatch',
              'opportunities', 'priced', 'positive', 'errors'):
        cum.setdefault(k, 0)
    cum.setdefault('est_net_usd', 0.0)
    cum['runs'] += 1

    # 1) 固定対照（前版と同じ証拠取引・同じ条件で採点する）
    control = {'txs': [], 'logs': 0, 'ok': 0, 'variant': 0, 'mismatch': 0, 'other': 0, 'items': []}
    for chain, tx in CONTROL_TXS:
        try:
            r = rpc(chain, 'eth_getTransactionReceipt', [tx], timeout=20)
        except Exception as e:
            bump(err, 'control_receipt')
            control['txs'].append({'chain': chain, 'tx': tx, 'error': str(e)[:100]})
            continue
        if not r:
            control['txs'].append({'chain': chain, 'tx': tx, 'error': 'null receipt'})
            continue
        logs = r.get('logs') or []
        control['txs'].append({'chain': chain, 'tx': tx, 'logs': len(logs),
                               'block': int(r.get('blockNumber') or '0x0', 16)})
        for lg in logs:
            d = decode_log(lg)
            control['logs'] += 1
            tag = d['tag']
            control[tag] = control.get(tag, 0) + 1
            if len(control['items']) < 12:
                control['items'].append({'tx': tx, 'event': d.get('event'), 'tag': tag,
                                         'pool': d.get('pool'),
                                         'topic0': (d.get('topic0') or '')[:12],
                                         'topics': d.get('topics'),
                                         'data_bytes': d.get('data_bytes'),
                                         'layout': d.get('layout')})
    cum['control_logs'] += control['logs']
    cum['shape_ok'] += control['ok']
    cum['shape_variant'] += control['variant']
    cum['shape_mismatch'] += control['mismatch']

    # 2) 自然発生の窓（直近ブロック）
    opps = []
    window = {'chains': {}, 'logs': 0, 'skipped_mismatch': 0}
    for chain in CHAINS:
        w = {'head': None, 'blocks': 0, 'logs': 0, 'ok': 0, 'variant': 0, 'mismatch': 0, 'error': None}
        try:
            head = int(rpc(chain, 'eth_blockNumber', [], timeout=15), 16)
            w['head'] = head
            fb = max(0, head - WINDOW_BLOCKS + 1)
            logs = rpc(chain, 'eth_getLogs',
                       [{'fromBlock': hex(fb), 'toBlock': hex(head), 'topics': [TOPICS]}],
                       timeout=25) or []
            w['blocks'] = head - fb + 1
            w['logs'] = len(logs)
            window['logs'] += len(logs)
            for lg in logs:
                if len(opps) >= MAX_LOGS:
                    break
                d = decode_log(lg)
                if d['tag'] == 'mismatch':
                    w['mismatch'] += 1
                    window['skipped_mismatch'] += 1
                    continue
                if d['tag'] == 'other':
                    continue
                w[d['tag']] = w.get(d['tag'], 0) + 1
                if not d.get('liquidator'):
                    continue
                blk = int(lg.get('blockNumber') or '0x0', 16)
                o = dict(d)
                o['chain'] = chain
                o['block'] = blk
                o['detect_block'] = blk
                o['tx'] = (lg.get('transactionHash') or '').lower()
                opps.append(o)
        except Exception as e:
            bump(err, 'window_' + chain)
            w['error'] = str(e)[:100]
        window['chains'][chain] = w

    # 3) 実価格（llama）と実測ガス（receipt）で純益を出す。取れないものはデータなし。
    ids = []
    for o in opps:
        slug = SLUG.get(o['chain'])
        if not slug:
            continue
        for key in ('collateral', 'debt'):
            a = o.get(key)
            if a:
                ids.append(slug + ':' + a.lower())
        cg = NATIVE_CG.get(o['chain'])
        if cg:
            ids.append(cg)
    prices = fetch_prices(ids) if ids else {}

    gas_cache = {}
    receipts_done = 0
    for o in opps:
        tx = o['tx']
        if tx in gas_cache:
            g = gas_cache[tx]
        elif receipts_done >= MAX_RECEIPTS:
            g = {'gas_native': None, 'gas_usd': None, 'gas_note': 'receipt_budget'}
        else:
            receipts_done += 1
            try:
                r = rpc(o['chain'], 'eth_getTransactionReceipt', [tx], timeout=20)
                if not r or (r.get('status') not in (None, '0x1')):
                    g = {'gas_native': None, 'gas_usd': None, 'gas_note': 'reverted_or_null'}
                else:
                    gu = int(r.get('gasUsed') or '0x0', 16)
                    gp = int(r.get('effectiveGasPrice') or r.get('gasPrice') or '0x0', 16)
                    g = {'gas_native': gu * gp / 1e18, 'gas_used': gu, 'gas_price_wei': gp}
            except Exception:
                bump(err, 'receipt')
                g = {'gas_native': None, 'gas_usd': None, 'gas_note': 'receipt_error'}
            gas_cache[tx] = g
        o['gas_native'] = g.get('gas_native')
        o['gas_usd'] = g.get('gas_usd')
        if g.get('gas_note'):
            o['gas_note'] = g['gas_note']

    native_price = {}
    for chain in set(o['chain'] for o in opps):
        cg = NATIVE_CG.get(chain)
        e = prices.get(cg.lower()) if cg else None
        native_price[chain] = (e or {}).get('price')

    net_sum = 0.0
    priced = 0
    positive = 0
    unpriced = 0
    for o in opps:
        pc = tprice(prices, o['chain'], o.get('collateral'))
        pd = tprice(prices, o['chain'], o.get('debt'))
        np_ = native_price.get(o['chain'])
        gn = o.get('gas_native')
        if pc and pd and np_ and gn is not None:
            cv = o.get('coll_amount', 0) / (10 ** pc['decimals']) * pc['price']
            dv = o.get('debt_amount', 0) / (10 ** pd['decimals']) * pd['price']
            gusd = gn * np_
            o['coll_usd'] = round(cv, 4)
            o['debt_usd'] = round(dv, 4)
            o['gas_usd'] = round(gusd, 6)
            o['net_usd'] = round(cv - dv - gusd, 4)
            priced += 1
            net_sum += o['net_usd']
            if o['net_usd'] > 0:
                positive += 1
        else:
            o['net_usd'] = None
            unpriced += 1

    # 4) 稼ぎ手ごとにまとめる（外挿値と実測 observed を分けて出す）
    agg = {}
    for o in opps:
        k = (o['chain'], o.get('liquidator'))
        r = agg.get(k)
        if r is None:
            r = {'chain': o['chain'], 'address': o.get('liquidator'),
                 'contract': o.get('pool'), 'method': o.get('method', ''),
                 'count': 0, 'net': 0.0, 'priced_n': 0, 'gas_sum': 0.0, 'gas_n': 0,
                 'txs': [], 'blocks': []}
            agg[k] = r
        r['count'] += 1
        if o.get('net_usd') is not None:
            r['net'] += o['net_usd']
            r['priced_n'] += 1
        if o.get('gas_usd') is not None:
            r['gas_sum'] += o['gas_usd']
            r['gas_n'] += 1
        if o['tx'] and o['tx'] not in r['txs'] and len(r['txs']) < 5:
            r['txs'].append(o['tx'])
        if len(r['blocks']) < 20:
            r['blocks'].append(o['block'])

    earners = []
    for r in agg.values():
        bs = BLOCK_SEC.get(r['chain'], 2.0)
        factor = min(60.0, 86400.0 / max(1.0, WINDOW_BLOCKS * bs))
        earners.append({
            'chain': r['chain'],
            'address': r['address'],
            'contract': r['contract'],
            'method': r['method'],
            'count_24h': int(round(r['count'] * factor)),
            'est_profit_usd_24h': round(r['net'] * factor, 4) if r['priced_n'] else None,
            'gas_usd_avg': round(r['gas_sum'] / r['gas_n'], 6) if r['gas_n'] else None,
            'speed_race': 'unknown',
            'evidence_tx': r['txs'][:3],
            'observed': {'count': r['count'], 'priced': r['priced_n'],
                         'net_usd': round(r['net'], 4),
                         'blocks': sorted(set(r['blocks']))[:5]},
            'extrapolated': True,
            'factor_24h': round(factor, 2),
        })

    def _key(e):
        v = e['est_profit_usd_24h']
        return v if v is not None else -1e9

    earners.sort(key=_key, reverse=True)
    earners = earners[:10]

    cum['opportunities'] += len(opps)
    cum['priced'] += priced
    cum['positive'] += positive
    cum['errors'] += err['count']
    cum['est_net_usd'] = round(cum['est_net_usd'] + net_sum, 6)

    return {'opportunities': len(opps),
            'est_net_usd': round(net_sum, 6),
            'positive': positive,
            'errors': err['count'],
            'error_kinds': err['kinds'],
            'earners': earners,
            'control': control,
            'window': window,
            'priced_opportunities': priced,
            'unpriced_opportunities': unpriced,
            'cum': cum,
            'secs': round(time.time() - t_start, 1)}
