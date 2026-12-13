"""ds_scout_dex_swap_arbitrum（scout）: Arbitrum の DEX Swap を全トークン会計で調べる。

2026-12-14 08:20 の判定（notes/judge/2026-12-14-0820.md）の fix。
前の版は tx.from の WETH/USDC の増減だけを足していたので、他のトークンを USDC に替えた
普通の大口スワップが「8121 ドルの裁定」に見えた。この版は receipt の全 ERC20 Transfer を
tx.from と tx.to ごとに集計し、quote（WETH/USDC）以外の増減がゼロのときだけ、
ERC20 純増×価格＋ネイティブ残高増分（block-1→block、送信者のガス込み）を利益とする。
1,000 ドルを超える利益は suspects に分離して earners に入れない。自己完結。
"""
import time

import requests

RELAY = 'http://127.0.0.1:8545'
LANE = 'research'
CHAIN = 'arbitrum'
CALLER = 'ds_scout_dex_swap_arbitrum'

INTERVAL_SEC = 1200
ENABLED = True

SWAP_V2 = '0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822'
SWAP_V3 = '0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67'
TRANSFER = '0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef'

WETH = '0x82af49447d8a07e3bd95bd0d56f35241523fbab1'
USDC = '0xaf88d065e77c8cc2239327c5edb3a432268e5831'
USDC_E = '0xff970a61a04b1ca14834a43f5de4533ebddb5cc8'
QUOTE = [WETH, USDC, USDC_E]

LAG = 4
MAX_SPAN = 200
MAX_CANDIDATES = 25
SUSPECT_USD = 1000.0
TIME_BUDGET = 40.0


def rpc(method, params, timeout=20):
    r = requests.post(
        RELAY + '/' + LANE + '/' + CHAIN,
        json={'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params},
        headers={'X-QD-Caller': CALLER},
        timeout=timeout,
    )
    j = r.json()
    if isinstance(j, dict) and j.get('error'):
        raise RuntimeError(str(j['error'])[:160])
    return j.get('result')


def token_nets(receipt, subject):
    """receipt の全 ERC20 Transfer を subject についてトークン別に足す（増=正、減=負）。"""
    nets = {}
    for lg in receipt.get('logs') or []:
        topics = lg.get('topics') or []
        if len(topics) < 3:
            continue
        if str(topics[0]).lower() != TRANSFER:
            continue
        frm = '0x' + str(topics[1])[-40:].lower()
        to = '0x' + str(topics[2])[-40:].lower()
        if subject != frm and subject != to:
            continue
        data = lg.get('data') or '0x'
        try:
            amt = int(data, 16) if len(data) > 2 else 0
        except ValueError:
            amt = 0
        if amt <= 0:
            continue
        tok = str(lg.get('address') or '').lower()
        if subject == frm:
            nets[tok] = nets.get(tok, 0) - amt
        if subject == to:
            nets[tok] = nets.get(tok, 0) + amt
    return nets


def token_decimals(tok, cache, errs):
    if tok in cache:
        return cache[tok]
    dec = None
    try:
        res = rpc('eth_call', [{'to': tok, 'data': '0x313ce567'}, 'latest'])
        dec = int(res, 16)
        if not 0 < dec <= 36:
            dec = None
    except Exception:  # noqa: BLE001
        errs[0] += 1
    if dec is None:
        dec = 6 if tok in (USDC, USDC_E) else 18
    cache[tok] = dec
    return dec


def value_usd(nets, prices, dec_cache, errs):
    """quote だけ値付けする。quote 以外の ERC20 が動いていたら other に数える（＝利益にしない）。"""
    total, other = 0.0, 0
    for tok, amt in nets.items():
        if amt == 0:
            continue
        price = prices.get(tok)
        if price is None:
            other += 1
            continue
        total += amt / (10 ** token_decimals(tok, dec_cache, errs)) * price
    return total, other


def native_delta(addr, blk, errs):
    """block-1 と block の残高差（送信者ならガス込み）。取れなければ None。"""
    try:
        before = rpc('eth_getBalance', [addr, hex(max(blk - 1, 0))])
        after = rpc('eth_getBalance', [addr, hex(blk)])
        return int(after, 16) - int(before, 16)
    except Exception:  # noqa: BLE001
        errs[0] += 1
        return None


def step(state):
    t0 = time.time()
    errs = [0]
    meta = state.setdefault('meta', {})
    dec_cache = meta.setdefault('decimals', {})
    hist = state.setdefault('hist', [])
    out = {'chain': CHAIN, 'opportunities': 0, 'est_net_usd': 0.0, 'positive': 0,
           'errors': 0, 'earners': [], 'suspects': [], 'skipped': {},
           'races': {'won': 0, 'lost': 0, 'unknown': 0}}

    try:
        head = int(rpc('eth_blockNumber', []), 16)
    except Exception:  # noqa: BLE001
        out['errors'] = 1
        out['note'] = 'head の取得に失敗'
        return out

    prices = {}
    try:
        keys = ','.join('arbitrum:' + t for t in QUOTE)
        j = requests.get('https://coins.llama.fi/prices/current/' + keys, timeout=15).json()
        for k, v in (j.get('coins') or {}).items():
            prices[str(k).split(':')[-1].lower()] = float(v['price'])
    except Exception:  # noqa: BLE001
        errs[0] += 1
    eth_usd = prices.get(WETH)

    start = int(state.get('last_block') or 0) + 1
    if start <= 1 or start > head:
        start = head - MAX_SPAN
    start = max(start, head - MAX_SPAN)
    end = head - LAG
    if end <= start:
        out['errors'] = errs[0]
        out['note'] = '窓がまだ（head 待ち）'
        return out

    try:
        logs = rpc('eth_getLogs', [{'fromBlock': hex(start), 'toBlock': hex(end),
                                    'topics': [[SWAP_V2, SWAP_V3]]}])
    except Exception:  # noqa: BLE001
        state['last_block'] = end
        out['errors'] = errs[0] + 1
        out['note'] = 'eth_getLogs 失敗（この窓は飛ばす）'
        return out
    state['last_block'] = end

    cand = {}
    for lg in logs or []:
        txh = str(lg.get('transactionHash') or '').lower()
        if not txh:
            continue
        try:
            blk = int(lg.get('blockNumber'), 16)
        except Exception:  # noqa: BLE001
            continue
        c = cand.setdefault(txh, {'block': blk, 'pools': set()})
        c['pools'].add(str(lg.get('address') or '').lower())
    txs = sorted(cand.items(), key=lambda kv: kv[1]['block'])

    skipped = {}
    found, suspects = [], []

    def bump(key):
        skipped[key] = skipped.get(key, 0) + 1

    for txh, info in txs[:MAX_CANDIDATES]:
        if time.time() - t0 > TIME_BUDGET:
            break
        try:
            tx = rpc('eth_getTransactionByHash', [txh])
            rc = rpc('eth_getTransactionReceipt', [txh])
        except Exception:  # noqa: BLE001
            errs[0] += 1
            continue
        if not tx or not rc or rc.get('status') != '0x1':
            continue
        try:
            blk = int(rc.get('blockNumber') or hex(info['block']), 16)
            tx_index = int(rc.get('transactionIndex') or '0x0', 16)
            gas_used = int(rc.get('gasUsed') or '0x0', 16)
            gas_price = int(rc.get('effectiveGasPrice') or tx.get('gasPrice') or '0x0', 16)
        except Exception:  # noqa: BLE001
            errs[0] += 1
            continue
        gas_usd = gas_used * gas_price / 1e18 * (eth_usd or 0.0)
        frm = str(tx.get('from') or '').lower()
        to = str(tx.get('to') or '').lower()
        subjects = [s for s in dict.fromkeys([frm, to]) if s]
        for subj in subjects:
            nets = token_nets(rc, subj)
            total, other = value_usd(nets, prices, dec_cache, errs)
            if other:
                bump('skipped_other_token')
                continue
            nat = native_delta(subj, blk, errs)
            if nat is None or eth_usd is None:
                bump('skipped_no_native')
                continue
            total += nat / 1e18 * eth_usd
            if total <= 0:
                bump('skipped_no_profit')
                continue
            rec = {'tx': txh, 'block': blk, 'tx_index': tx_index, 'address': subj,
                   'contract': to or None, 'profit': round(total, 6),
                   'gas_usd': round(gas_usd, 6), 'pools': sorted(info['pools'])}
            if total > SUSPECT_USD:
                suspects.append(rec)
                bump('suspect')
            else:
                found.append(rec)

    by_block = {}
    for rec in found:
        by_block.setdefault(rec['block'], []).append(rec)
    for recs in by_block.values():
        for rec in recs:
            rivals = [o for o in recs
                      if o['tx'] != rec['tx'] and set(o['pools']) & set(rec['pools'])]
            rec['detect_block'] = rec['block']
            if not rivals:
                rec['race'] = 'unknown'
                rec['winner_block'] = None
                rec['winner_tx_index'] = None
            else:
                best = min([rec] + rivals, key=lambda r: r['tx_index'])
                rec['winner_block'] = best['block']
                rec['winner_tx_index'] = best['tx_index']
                rec['race'] = 'won' if best['tx'] == rec['tx'] else 'lost'

    now = int(time.time())
    for rec in found:
        hist.append({'ts': now, 'chain': CHAIN, 'address': rec['address'],
                     'contract': rec['contract'], 'profit': rec['profit'],
                     'gas_usd': rec['gas_usd'], 'block': rec['block'],
                     'tx': rec['tx'], 'race': rec['race']})
    cut = now - 86400
    state['hist'] = [h for h in hist if h.get('ts', 0) >= cut][-500:]

    agg = {}
    for h in state['hist']:
        a = h['address']
        e = agg.setdefault(a, {'contract': h.get('contract'), 'count': 0, 'profit': 0.0,
                               'gas': [], 'evidence': [], 'races': {}})
        if not e['contract'] and h.get('contract'):
            e['contract'] = h.get('contract')
        e['count'] += 1
        e['profit'] += h.get('profit') or 0.0
        e['gas'].append(h.get('gas_usd') or 0.0)
        if len(e['evidence']) < 3 and h.get('tx'):
            e['evidence'].append(h['tx'])
        r = h.get('race') or 'unknown'
        e['races'][r] = e['races'].get(r, 0) + 1

    earners = []
    for a, e in agg.items():
        races = e['races']
        if races.get('won', 0) > races.get('lost', 0):
            speed = 'yes'
        elif races.get('lost', 0) > 0:
            speed = 'no'
        else:
            speed = 'unknown'
        earners.append({
            'chain': CHAIN,
            'address': a,
            'contract': e['contract'],
            'method': ('DEX swap 裁定（全トークン会計）。利益＝tx.from/tx.to の ERC20 純増×価格'
                       '（quote 以外の増減がゼロのときだけ）＋ネイティブ残高増分 block-1→block'
                       '（送信者のガス込み）'),
            'count_24h': e['count'],
            'est_profit_usd_24h': round(e['profit'], 6),
            'gas_usd_avg': round(sum(e['gas']) / max(len(e['gas']), 1), 6),
            'speed_race': speed,
            'evidence_tx': e['evidence'],
        })
    earners.sort(key=lambda r: r['est_profit_usd_24h'], reverse=True)

    out.update({
        'opportunities': len(found),
        'positive': len([r for r in found if r['profit'] > 0]),
        'est_net_usd': round(sum(r['profit'] for r in found), 6),
        'errors': errs[0],
        'earners': earners[:10],
        'suspects': suspects[:10],
        'skipped': skipped,
        'races': {k: len([r for r in found if r['race'] == k])
                  for k in ('won', 'lost', 'unknown')},
        'scanned': {'from': start, 'to': end, 'swap_logs': len(logs or []),
                    'candidate_txs': len(txs),
                    'analyzed': min(len(txs), MAX_CANDIDATES)},
        'eth_usd': eth_usd,
        'note': ('est は receipt の全 ERC20 Transfer を tx.from と tx.to ごとに集計し、'
                 'quote(WETH/USDC) 以外の増減がゼロのときだけ、ERC20 純増×価格＋ネイティブ'
                 '残高増分（block-1→block、送信者のガス込み）を利益とする。ネイティブを入れる'
                 'のは、ETH を出して USDC を受け取る swap が ERC20 だけだと利益に見えるため。'
                 '1,000 ドル超は suspects に分離。race は同じ block で同じプールを触った'
                 '利益プラスの tx との transactionIndex 比較（相手も条件を満たすときだけ）。'
                 '割り込みはしない。'),
    })
    return out
