'''ds_scout_liq_hyper_world（runner の単位）

優先チェーン（HyperEVM・Worldchain・Flare・Robinhood）の清算イベント
（Aave v3 系 LiquidationCall / Compound v2 系 LiquidateBorrow）を research レーンで読み、
同じ送信者（=liquidator）が繰り返し清算しているものを earners として返す。
利益は receipt の ERC20 Transfer 純増（送信者宛/送信者から）×実価格（llama→dexscreener）で評価。
値の取れないトークンが絡む tx は利益を数えない（下限）。ガスは native 建て。読み取り専用・自己完結。
'''
import time

import requests

INTERVAL_SEC = 1800
ENABLED = True
RELAY = 'http://127.0.0.1:8545'
CALLER = 'ds_scout_liq_hyper_world'
LOOKBACK = 400
MAX_RECEIPTS = 40

TARGETS = {
    'hyperevm': ['hyperevm', 'hyperliquid', 'hyper'],
    'worldchain': ['worldchain', 'world', 'world_chain'],
    'flare': ['flare', 'flare-mainnet', 'flare_mainnet'],
    'robinhood': ['robinhood', 'robinhood-chain', 'robinhood_chain'],
}

TOPIC_LIQ_AAVE = '0xe413a321e8681d831f4dbccbca790d2952b56f977908e45be37335533e005286'
TOPIC_LIQ_COMPOUND = '0x298637f684da70674f26509b10f07ec2fbc77a335ab1e7d6215a4b2484d8bb52'
TOPIC_TRANSFER = '0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef'

_PRICE_CACHE = {}
_DEC_CACHE = {}


def _rpc(chain, method, params, timeout=25):
    body = {'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params}
    r = requests.post(f'{RELAY}/research/{chain}', json=body,
                      headers={'X-QD-Caller': CALLER}, timeout=timeout)
    j = r.json()
    if j.get('error'):
        raise RuntimeError(str(j['error'])[:140])
    return j.get('result')


def _relay_chains():
    try:
        j = requests.get(f'{RELAY}/', headers={'X-QD-Caller': CALLER}, timeout=10).json()
        ch = j.get('chains')
        return set(ch) if ch else None
    except Exception:
        return None


def _pick(available):
    out = {}
    for logical, aliases in TARGETS.items():
        if available is None:
            out[logical] = aliases[0]
        else:
            for a in aliases:
                if a in available:
                    out[logical] = a
                    break
    return out


def _decimals(chain, token):
    key = (chain, token.lower())
    if key in _DEC_CACHE:
        return _DEC_CACHE[key]
    d = 18
    try:
        r = _rpc(chain, 'eth_call', [{'to': token, 'data': '0x313ce567'}, 'latest'])
        if r and r != '0x':
            d = int(r, 16)
    except Exception:
        d = 18
    _DEC_CACHE[key] = d
    return d


def _price(chain, token):
    key = (chain, token.lower())
    if key in _PRICE_CACHE:
        return _PRICE_CACHE[key]
    price = None
    try:
        j = requests.get(f'https://coins.llama.fi/prices/current/{chain}:{token}', timeout=10).json()
        for _k, v in (j.get('coins') or {}).items():
            if v.get('price'):
                price = float(v['price'])
                break
    except Exception:
        pass
    if price is None:
        try:
            j = requests.get(f'https://api.dexscreener.com/latest/dex/tokens/{token}', timeout=10).json()
            best = None
            best_liq = -1.0
            for p in (j.get('pairs') or []):
                pu = p.get('priceUsd')
                if not pu:
                    continue
                try:
                    pu = float(pu)
                except Exception:
                    continue
                liq = float((p.get('liquidity') or {}).get('usd') or 0)
                if liq > best_liq:
                    best_liq = liq
                    best = pu
            price = best
        except Exception:
            pass
    _PRICE_CACHE[key] = price
    return price


def _logs_range(chain, frm, to):
    params = {'fromBlock': hex(frm), 'toBlock': hex(to),
              'topics': [[TOPIC_LIQ_AAVE, TOPIC_LIQ_COMPOUND]]}
    try:
        return _rpc(chain, 'eth_getLogs', [params]) or []
    except Exception:
        return []


def _scan(chain, head):
    frm = max(0, head - LOOKBACK)
    logs = []
    mid = (frm + head) // 2
    logs.extend(_logs_range(chain, frm, mid))
    logs.extend(_logs_range(chain, mid + 1, head))
    return frm, logs


def step(state):
    t0 = time.time()
    errors = 0
    error_detail = []
    total_liq = 0
    positive = 0
    est_total = 0.0
    scanned = {}
    agg = {}

    available = _relay_chains()
    picked = _pick(available)
    processed = 0

    for logical, chain in picked.items():
        if time.time() - t0 > 50:
            break
        try:
            head = int(_rpc(chain, 'eth_blockNumber', []), 16)
        except Exception as e:
            errors += 1
            error_detail.append(f'{chain}:head:{str(e)[:80]}')
            continue
        frm, logs = _scan(chain, head)
        scanned[chain] = {'from': frm, 'to': head, 'logs': len(logs)}
        seen = set()
        for lg in logs:
            txh = lg.get('transactionHash')
            if not txh or txh in seen:
                continue
            seen.add(txh)
            total_liq += 1
            if processed >= MAX_RECEIPTS or time.time() - t0 > 52:
                continue
            processed += 1
            try:
                rec = _rpc(chain, 'eth_getTransactionReceipt', [txh])
            except Exception:
                errors += 1
                error_detail.append(f'{chain}:receipt:{txh[:10]}')
                continue
            if not rec:
                continue
            sender = (rec.get('from') or '').lower()
            if not sender:
                continue
            try:
                gas_native = int(rec.get('gasUsed', '0x0'), 16) * int(rec.get('effectiveGasPrice', '0x0'), 16) / 1e18
            except Exception:
                gas_native = 0.0
            inflow = {}
            outflow = {}
            for tl in (rec.get('logs') or []):
                tp = tl.get('topics') or []
                if len(tp) < 3 or (tp[0] or '').lower() != TOPIC_TRANSFER:
                    continue
                token = tl.get('address')
                try:
                    amt = int(tl.get('data') or '0x0', 16)
                except Exception:
                    continue
                fa = '0x' + tp[1][-40:].lower() if len(tp[1]) >= 42 else ''
                ta = '0x' + tp[2][-40:].lower() if len(tp[2]) >= 42 else ''
                if ta == sender:
                    inflow[token] = inflow.get(token, 0) + amt
                if fa == sender:
                    outflow[token] = outflow.get(token, 0) + amt
            pnl = 0.0
            priced = True
            any_tok = False
            for token in set(list(inflow.keys()) + list(outflow.keys())):
                net = inflow.get(token, 0) - outflow.get(token, 0)
                if net == 0:
                    continue
                any_tok = True
                p = _price(chain, token)
                if p is None:
                    priced = False
                    break
                dec = _decimals(chain, token)
                pnl += net / (10 ** dec) * p
            a = agg.setdefault((chain, sender), {
                'chain': chain, 'address': sender,
                'contract': (rec.get('to') or '').lower() or (lg.get('address') or ''),
                'count': 0, 'profit': 0.0, 'priced_count': 0,
                'gas_sum': 0.0, 'txs': [],
            })
            a['count'] += 1
            a['gas_sum'] += gas_native
            if priced and any_tok:
                a['profit'] += pnl
                a['priced_count'] += 1
                if pnl > 0:
                    positive += 1
            if len(a['txs']) < 2:
                a['txs'].append(txh)

    earners = []
    for (chain, sender), a in agg.items():
        est_total += a['profit']
        earners.append({
            'chain': chain,
            'address': sender,
            'contract': a['contract'],
            'method': '清算(LiquidationCall/LiquidateBorrow) を繰り返す liquidator。利益＝receipt の ERC20 Transfer 純増×実価格（値の取れないトークンが絡む tx は数えない＝下限、ガスは native 建て別記）',
            'count_24h': a['count'],
            'est_profit_usd_24h': round(a['profit'], 4),
            'gas_usd_avg': round(a['gas_sum'] / max(1, a['count']), 6),
            'speed_race': 'unknown',
            'evidence_tx': a['txs'],
            'priced': a['priced_count'] > 0,
        })
    earners.sort(key=lambda e: (e['priced'], e['est_profit_usd_24h'], e['count_24h']), reverse=True)

    return {
        'errors': errors,
        'error_detail': error_detail,
        'opportunities': total_liq,
        'est_net_usd': round(est_total, 4),
        'positive': positive,
        'earners': earners[:10],
        'scanned': scanned,
        'chains_tried': list(picked.values()),
        'note': '優先チェーン(HyperEVM/Worldchain/Flare/Robinhood)の清算を research レーンで読み、送信者=liquidator の ERC20 実 Transfer 純増×実価格で earners を出す。利益は値の取れないトークンが絡む tx を除く下限。ガスは native 建てで gas_usd_avg に記録(USD 換算なし)。24h 換算はしない(今回 window の観測値)。送信・署名はしない。',
    }
