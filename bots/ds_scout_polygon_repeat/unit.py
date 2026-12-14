'''ds_scout_polygon_repeat（修正版）: polygon の特定の稼ぎ手（0xafd2... が 0x25a4... の selector 0xd9f0f7f5 を呼ぶ）を調べる。
判定役の指示に従い、既知の証拠取引を固定対照にして、本人・呼び出し先・selector の一致、Transfer の取得、receipt 評価の段階別に成功数と失敗理由を出す。
固定対照は自然発生の機会に含めない。ガスは gasUsed×effectiveGasPrice の wei と gwei を出し、POL の実価格で USD に換算する。自己完結。'''
import json
import math
import statistics
import time
from collections import defaultdict

import requests

INTERVAL_SEC = 300
ENABLED = True

RELAY = 'http://127.0.0.1:8545'
CHAIN = 'polygon'
CALLER = 'ds_scout_polygon_repeat'

TARGET = '0xafd2e429262bc62dbecd7f497a003944533383fc'
CONTRACT = '0x25a4b842cb200e9148ff5a11babf80488c8d8b07'
SELECTOR = '0xd9f0f7f5'
EVIDENCE_TXS = [
    '0x4f95755d02548ae03cd5cb26e2116a3f6a848a3759ffe90beb79daf071ae1719',
    '0x970750fa382e7c4a8090053f495b03880f9e9b2530b0dff7ed976b28b2c6e606',
    '0xa845ccca50e11e545dd4a224ab46029061e1dca247751324bdd5ae39f331f1ba',
]
TRANSFER_TOPIC = '0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef'
POL_ADDR = '0x0000000000000000000000000000000000001010'
SPAN = 30

def _rpc(method, params, timeout=20):
    r = requests.post(
        f'{RELAY}/research/{CHAIN}',
        json={'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params},
        headers={'X-QD-Caller': CALLER},
        timeout=timeout,
    )
    j = r.json()
    if 'error' in j:
        err = j.get('error')
        raise RuntimeError(f'{method}: {err}')
    return j['result']

def _hex_int(x):
    if x is None:
        return 0
    if isinstance(x, int):
        return x
    if isinstance(x, str):
        if x == '0x' or x == '':
            return 0
        return int(x, 16)
    return int(x)

def _addr_from_topic(t):
    return '0x' + t[-40:].lower()

def _get_price(token_addr, cache):
    key = token_addr.lower()
    if key in cache:
        return cache[key]
    try:
        r = requests.get(f'https://coins.llama.fi/prices/current/polygon:{token_addr}', timeout=10)
        j = r.json()
        coins = j.get('coins', {})
        for k, v in coins.items():
            if k.lower().endswith(token_addr.lower()):
                price = float(v.get('price', 0))
                dec = int(v.get('decimals', 18))
                conf = float(v.get('confidence', 0))
                cache[key] = (price, dec, conf)
                return cache[key]
    except Exception:
        pass
    cache[key] = (None, None, 0)
    return cache[key]

def _get_decimals(token_addr, cache):
    key = token_addr.lower()
    if key in cache:
        return cache[key]
    try:
        res = _rpc('eth_call', [{'to': token_addr, 'data': '0x313ce567'}, 'latest'])
        dec = _hex_int(res)
        cache[key] = dec
        return dec
    except Exception:
        cache[key] = None
        return None

def _analyze_tx(tx_hash, state):
    '''1取引を段階別に調べる。'''
    out = {'tx': tx_hash, 'stage': {}, 'net_usd': None, 'gas_usd': None}
    try:
        tx = _rpc('eth_getTransactionByHash', [tx_hash])
    except Exception as e:
        out['stage']['tx'] = f'fail:{e}'
        return out
    if not tx:
        out['stage']['tx'] = 'fail:not_found'
        return out
    out['stage']['tx'] = 'ok'
    frm = (tx.get('from') or '').lower()
    to = (tx.get('to') or '').lower()
    inp = (tx.get('input') or '0x').lower()
    out['from'] = frm
    out['to'] = to
    out['selector'] = inp[:10]
    out['stage']['from_match'] = (frm == TARGET.lower())
    out['stage']['to_match'] = (to == CONTRACT.lower())
    out['stage']['selector_match'] = (inp[:10] == SELECTOR.lower())

    try:
        rec = _rpc('eth_getTransactionReceipt', [tx_hash])
    except Exception as e:
        out['stage']['receipt'] = f'fail:{e}'
        return out
    if not rec:
        out['stage']['receipt'] = 'fail:not_found'
        return out
    out['stage']['receipt'] = 'ok'

    gas_used = _hex_int(rec.get('gasUsed', '0x0'))
    eff_gas = rec.get('effectiveGasPrice') or tx.get('gasPrice') or '0x0'
    eff_gas = _hex_int(eff_gas)
    out['gas_used'] = gas_used
    out['gas_price_wei'] = eff_gas
    out['gas_price_gwei'] = eff_gas / 1e9
    gas_pol = gas_used * eff_gas / 1e18
    out['gas_pol'] = gas_pol

    pol_price, pol_dec, _ = _get_price(POL_ADDR, state.setdefault('price_cache', {}))
    if pol_price is None:
        out['stage']['pol_price'] = 'fail'
        out['gas_usd'] = None
    else:
        out['stage']['pol_price'] = 'ok'
        out['gas_usd'] = gas_pol * pol_price

    logs = rec.get('logs', [])
    raw = defaultdict(int)
    token_set = set()
    for log in logs:
        topics = log.get('topics') or []
        if len(topics) >= 3 and topics[0].lower() == TRANSFER_TOPIC:
            token = (log.get('address') or '').lower()
            from_addr = _addr_from_topic(topics[1])
            to_addr = _addr_from_topic(topics[2])
            if len(topics) >= 4:
                value = _hex_int(topics[3])
            else:
                value = _hex_int(log.get('data', '0x0'))
            if to_addr == TARGET.lower():
                raw[token] += value
                token_set.add(token)
            if from_addr == TARGET.lower():
                raw[token] -= value
                token_set.add(token)

    if not token_set:
        out['stage']['transfers'] = 'ok:no_transfer_to_target'
    else:
        out['stage']['transfers'] = f'ok:{len(logs)} logs, {len(token_set)} tokens'

    net_usd = 0.0
    missing = 0
    for token, amt in raw.items():
        if amt == 0:
            continue
        price, dec, conf = _get_price(token, state.setdefault('price_cache', {}))
        if price is None:
            missing += 1
            continue
        if dec is None:
            dec = _get_decimals(token, state.setdefault('dec_cache', {})) or 18
        net_usd += (amt / (10 ** dec)) * price
    if missing:
        out['stage']['price_missing'] = missing
    out['net_usd'] = net_usd
    return out

def step(state: dict) -> dict:
    state['runs'] = state.get('runs', 0) + 1
    errors = 0

    control = []
    for h in EVIDENCE_TXS:
        try:
            control.append(_analyze_tx(h, state))
        except Exception:
            errors += 1
            control.append({'tx': h, 'stage': {'error': 'exception'}})

    try:
        head = _hex_int(_rpc('eth_blockNumber', []))
    except Exception:
        return {
            'errors': errors + 1,
            'opportunities': 0,
            'est_net_usd': 0.0,
            'positive': 0,
            'latest': {'error': 'head_fetch_failed', 'control': control},
        }

    from_block = max(0, head - SPAN)
    blocks_ok = 0
    blocks_fail = 0
    txs_seen = 0
    target_calls = []
    seen = set()
    for b in range(from_block, head + 1):
        try:
            blk = _rpc('eth_getBlockByNumber', [hex(b), True])
            blocks_ok += 1
            if not blk:
                continue
            for tx in blk.get('transactions') or []:
                txs_seen += 1
                h = tx.get('hash')
                if not h or h in seen:
                    continue
                seen.add(h)
                frm = (tx.get('from') or '').lower()
                to = (tx.get('to') or '').lower()
                inp = (tx.get('input') or '0x').lower()
                if frm == TARGET.lower() and to == CONTRACT.lower() and inp[:10] == SELECTOR.lower():
                    target_calls.append(h)
        except Exception:
            blocks_fail += 1
            errors += 1

    net_sum = 0.0
    positive = 0
    details = []
    for h in target_calls:
        try:
            res = _analyze_tx(h, state)
            details.append(res)
            if res.get('net_usd') is not None and res.get('gas_usd') is not None:
                net = res['net_usd'] - res['gas_usd']
                net_sum += net
                if net > 0:
                    positive += 1
        except Exception:
            errors += 1
            details.append({'tx': h, 'error': 'exception'})

    ctrl_ok = 0
    ctrl_mismatch = 0
    ctrl_fail = 0
    for c in control:
        st = c.get('stage', {})
        if st.get('tx') == 'ok':
            if st.get('from_match') and st.get('to_match') and st.get('selector_match') and st.get('receipt') == 'ok':
                ctrl_ok += 1
            else:
                ctrl_mismatch += 1
        else:
            ctrl_fail += 1

    earners = []
    if net_sum > 0 and details:
        gas_vals = [d.get('gas_usd') for d in details if d.get('gas_usd') is not None]
        earners.append({
            'chain': CHAIN,
            'address': TARGET,
            'contract': CONTRACT,
            'method': f'selector {SELECTOR}',
            'count_24h': len(details),
            'est_profit_usd_24h': net_sum,
            'gas_usd_avg': statistics.mean(gas_vals) if gas_vals else 0.0,
            'speed_race': 'unknown',
            'evidence_tx': target_calls[:3],
        })

    def _brief(d):
        return {
            'tx': d.get('tx'),
            'from': d.get('from'),
            'to': d.get('to'),
            'selector': d.get('selector'),
            'net_usd': d.get('net_usd'),
            'gas_usd': d.get('gas_usd'),
            'gas_price_wei': d.get('gas_price_wei'),
            'gas_price_gwei': d.get('gas_price_gwei'),
            'stage': d.get('stage'),
        }

    return {
        'errors': errors,
        'opportunities': len(target_calls),
        'est_net_usd': net_sum,
        'positive': positive,
        'latest': {
            'head': head,
            'from_block': from_block,
            'span': SPAN,
            'blocks_ok': blocks_ok,
            'blocks_fail': blocks_fail,
            'txs_seen': txs_seen,
            'target_calls': len(target_calls),
            'control': {
                'ok': ctrl_ok,
                'mismatch': ctrl_mismatch,
                'fail': ctrl_fail,
                'details': [_brief(c) for c in control],
            },
            'details': [_brief(d) for d in details],
            'earners': earners,
            'note': '固定対照は自然発生の機会に含めない。target_calls は from=TARGET, to=CONTRACT, selector 一致のみ。',
        },
    }
