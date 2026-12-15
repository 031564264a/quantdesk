'''ds_sonic_0c56_copy_swap: sonic-0x0c56d614 の swap を当方アドレスで eth_call 試算する観測専用の単位。

判定役の指示2に従い、本人の receipt の損益と当方アドレスの資産差分を分離する。
当方の資産差分はまだ取れないため est_net_usd には入れず、sim_ok・未計測・ガス・positive を別々に返す。
'''
import time

import requests

INTERVAL_SEC = 300
ENABLED = True
NAME = 'ds_sonic_0c56_copy_swap'
RELAY = 'http://127.0.0.1:8545'
LANE = 'paper'
CHAIN = 'sonic'
OUR_ADDR = '0x721c2c3c94f6a5ad72673aefd150a405ce79a1d3'
EARNER = '0x0c56d61464c626d57f5360c865c7bd1edcd09aa3'
CONTRACT = '0xe4ba08712c404042b8eefc3fdf3b603c977500df'
SELECTOR = '0xc67fe489'
TRANSFER_TOPIC = '0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef'
WS_TOKEN = '0x039e2fb66102314ce7b64ce5ce3e5183bc94ad38'
MAX_BLOCKS = 100
MAX_TXS = 30
PRICE_TTL = 600


def rpc(method, params):
    body = {'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params}
    r = requests.post(f'{RELAY}/{LANE}/{CHAIN}', json=body, headers={'X-QD-Caller': NAME}, timeout=25)
    r.raise_for_status()
    j = r.json()
    if 'error' in j:
        raise RuntimeError(str(j['error']))
    return j.get('result')


def pad_addr(a):
    return '0x' + '0' * 24 + a.lower()[2:]


def hex_to_int(x, default=0):
    try:
        if x is None:
            return default
        if isinstance(x, int):
            return x
        return int(x, 16)
    except Exception:
        return default


def get_decimals(state, token):
    dec = state.setdefault('decimals', {})
    t = token.lower()
    if t in dec:
        return dec[t]
    try:
        res = rpc('eth_call', [{'to': t, 'data': '0x313ce567'}, 'latest'])
        d = hex_to_int(res, 18)
        if d <= 0 or d > 36:
            d = 18
    except Exception:
        d = 18
    dec[t] = d
    return d


def get_prices(state, tokens):
    tokens = [t.lower() for t in tokens if t]
    if not tokens:
        return {}
    cache = state.setdefault('prices', {})
    now = int(time.time())
    ts = cache.get('ts', 0)
    pmap = cache.get('map', {})
    if now - ts < PRICE_TTL and all(t in pmap for t in tokens):
        return {t: pmap[t] for t in tokens}
    try:
        url = 'https://coins.llama.fi/prices/current/' + ','.join([f'sonic:{t}' for t in tokens])
        r = requests.get(url, timeout=15)
        r.raise_for_status()
        coins = r.json().get('coins', {})
        for k, v in coins.items():
            if ':' in k:
                addr = k.split(':', 1)[1].lower()
                p = v.get('price')
                if p is not None:
                    pmap[addr] = float(p)
        cache['ts'] = now
        cache['map'] = pmap
    except Exception:
        pass
    return {t: pmap[t] for t in tokens if t in pmap}


def token_delta(receipt, who):
    delta = {}
    for log in receipt.get('logs', []):
        topics = log.get('topics') or []
        if len(topics) < 3:
            continue
        if topics[0].lower() != TRANSFER_TOPIC:
            continue
        data = log.get('data', '0x')
        if len(data) < 66:
            continue
        try:
            amount = int(data, 16)
        except Exception:
            continue
        token = (log.get('address') or '').lower()
        from_a = '0x' + topics[1][-40:].lower()
        to_a = '0x' + topics[2][-40:].lower()
        if from_a == who:
            delta[token] = delta.get(token, 0) - amount
        if to_a == who:
            delta[token] = delta.get(token, 0) + amount
    return {k: v for k, v in delta.items() if v != 0}


def step(state):
    errors = 0
    opportunities = 0
    observed = 0
    sim_ok = 0
    sim_revert = 0
    own_priced = 0
    unpriced = 0
    model_priced = 0
    model_net_sum = 0.0
    gas_gwei_list = []
    gas_used_list = []

    try:
        latest = hex_to_int(rpc('eth_blockNumber', []), 0)
    except Exception:
        return {'opportunities': 0, 'est_net_usd': 0.0, 'positive': 0, 'errors': 1,
                'latest': {'note': 'eth_blockNumber failed'}}

    start = state.get('last_block')
    if not isinstance(start, int) or start <= 0:
        start = max(0, latest - MAX_BLOCKS)
    else:
        start = start + 1
    if latest - start > MAX_BLOCKS:
        start = latest - MAX_BLOCKS
    end = latest
    if start > end:
        start = end

    txs = set()
    try:
        logs_out = rpc('eth_getLogs', [{'fromBlock': hex(start), 'toBlock': hex(end),
                                        'topics': [TRANSFER_TOPIC, pad_addr(EARNER)]}]) or []
        for lg in logs_out:
            if lg.get('transactionHash'):
                txs.add(lg['transactionHash'].lower())
    except Exception:
        errors += 1
    try:
        logs_in = rpc('eth_getLogs', [{'fromBlock': hex(start), 'toBlock': hex(end),
                                       'topics': [TRANSFER_TOPIC, None, pad_addr(EARNER)]}]) or []
        for lg in logs_in:
            if lg.get('transactionHash'):
                txs.add(lg['transactionHash'].lower())
    except Exception:
        errors += 1

    for h in list(txs)[:MAX_TXS]:
        try:
            tx = rpc('eth_getTransactionByHash', [h])
            if not tx:
                continue
            if (tx.get('from') or '').lower() != EARNER:
                continue
            observed += 1
            to = (tx.get('to') or '').lower()
            inp = (tx.get('input') or '').lower()
            if to != CONTRACT or not inp.startswith(SELECTOR):
                continue
            opportunities += 1
            receipt = rpc('eth_getTransactionReceipt', [h])
            if not receipt:
                errors += 1
                unpriced += 1
                continue
            gas_used = hex_to_int(receipt.get('gasUsed'), 0)
            eff_price = hex_to_int(receipt.get('effectiveGasPrice', receipt.get('gasPrice')), 0)
            if gas_used:
                gas_used_list.append(gas_used)
            if eff_price:
                gas_gwei_list.append(eff_price / 1e9)

            delta = token_delta(receipt, EARNER)
            tokens = list(delta.keys())
            prices = get_prices(state, tokens + [WS_TOKEN])
            native_price = prices.get(WS_TOKEN)
            sum_usd = 0.0
            all_priced = True
            for tok, raw in delta.items():
                p = prices.get(tok)
                if p is None:
                    all_priced = False
                    continue
                d = get_decimals(state, tok)
                sum_usd += raw / (10 ** d) * p
            gas_cost_usd = None
            if native_price is not None and gas_used and eff_price:
                gas_cost_usd = gas_used * eff_price / 1e18 * native_price
            if all_priced and gas_cost_usd is not None:
                model_priced += 1
                model_net_sum += sum_usd - gas_cost_usd
            else:
                unpriced += 1

            # 当方アドレスでの eth_call 試算（送信はしない）
            call_obj = {'from': OUR_ADDR, 'to': tx.get('to'), 'data': tx.get('input') or '0x',
                        'value': tx.get('value', '0x0'), 'gas': hex(1000000)}
            try:
                rpc('eth_call', [call_obj, 'latest'])
                sim_ok += 1
            except Exception:
                sim_revert += 1
            # 当方の全資産差分はまだ取れない（未計測）。own_priced は 0 のまま。
        except Exception:
            errors += 1
            continue

    # 当方の全資産差分が取れないため est_net_usd は 0、positive は 0。
    # 本人 receipt の損益は model_only として別に出す。
    state['last_block'] = end
    cum = state.setdefault('cum', {})
    for k, v in [('opportunities', opportunities), ('observed', observed), ('sim_ok', sim_ok),
                 ('sim_revert', sim_revert), ('unpriced', unpriced), ('model_priced', model_priced),
                 ('errors', errors)]:
        cum[k] = cum.get(k, 0) + v
    cum['model_net_usd'] = round(cum.get('model_net_usd', 0.0) + model_net_sum, 6)

    latest_info = {
        'from_block': start, 'to_block': end,
        'observed': observed, 'opportunities': opportunities,
        'sim_ok': sim_ok, 'sim_revert': sim_revert,
        'own_priced_txs': own_priced, 'unpriced': unpriced,
        'model_only_priced_txs': model_priced,
        'model_only_net_usd': round(model_net_sum, 6),
        'gas_used_avg': int(sum(gas_used_list) / len(gas_used_list)) if gas_used_list else None,
        'gas_gwei_avg': round(sum(gas_gwei_list) / len(gas_gwei_list), 6) if gas_gwei_list else None,
        'cumulative': cum,
        'note': '本人 receipt の損益は model_only。当方アドレスの全資産差分が取れるまで est_net_usd には入れない。',
    }
    return {'opportunities': opportunities, 'est_net_usd': 0.0, 'positive': 0,
            'errors': errors, 'latest': latest_info}
