import time
from decimal import Decimal, ROUND_CEILING
import requests

INTERVAL_SEC = 600
ENABLED = True
NAME = 'cx_sonic_split_inventory'
RPC = 'http://127.0.0.1:8545/paper/sonic'
OWNER = '0x721c2c3c94f6a5ad72673aefd150a405ce79a1d3'
ROUTER = '0xaa52bb8110fe38d0d2d2af0b85c3a3ee622ca455'
WS = '0x039e2fb66102314ce7b64ce5ce3e5183bc94ad38'
USD = '0x29219dd400f2bf60e5a23d13be72b486d4038894'
D = Decimal
SIZE = 10_000_000
GAS_CAP = 350000
FEES = (100, 500, 3000, 10000)


def word(x):
    n = int(x, 16) if isinstance(x, str) else int(x)
    if not 0 <= n < 2**256:
        raise ValueError('bad_word')
    return format(n, '064x')


def uint(data):
    if not isinstance(data, str) or len(data) != 66 or not data.startswith('0x'):
        raise ValueError('bad_uint')
    return int(data, 16)


def address(data):
    n = uint(data)
    if n >= 2**160:
        raise ValueError('bad_address')
    return '0x' + format(n, '040x')


def swap_data(a, b, fee, amount, minimum):
    return '0x04e45aaf' + ''.join(word(x) for x in (a, b, fee, OWNER, amount, minimum, 0))


def step(state: dict) -> dict:
    started = time.monotonic()
    end = started + 44
    now = int(time.time())
    latest = {'chain': 'sonic', 'observed_at': now, 'sim_ok': False, 'sim_net_usd': None, 'calldata': [], 'race': 'unknown', 'route_seconds': None, 'inventory_status': 'unchecked', 'atomic': False}
    result = {'opportunities': 0, 'est_net_usd': 0.0, 'positive': 0, 'errors': 0, 'latest': latest}
    session = requests.Session()
    session.trust_env = False
    calls = 0

    def timeout():
        left = end - time.monotonic()
        if left < 1.5:
            raise TimeoutError('step_budget')
        return (min(1.5, left / 3), min(3, left / 2))

    def rpc(method, params):
        nonlocal calls
        calls += 1
        r = session.post(RPC, headers={'X-QD-Caller': NAME}, json={'jsonrpc': '2.0', 'id': calls, 'method': method, 'params': params}, timeout=timeout(), allow_redirects=False)
        r.raise_for_status()
        j = r.json()
        if 'error' in j:
            err = j['error']
            if isinstance(err, dict) and ('revert' in str(err.get('message', '')).lower() or err.get('code') == 3):
                raise ValueError('evm_revert')
            raise RuntimeError('rpc_' + method)
        if j.get('result') is None:
            raise RuntimeError('empty_' + method)
        return j['result']

    def read(to, data):
        return rpc('eth_call', [{'to': to, 'data': data}, block])

    def finish(reason):
        latest['reason'] = reason
        return result

    try:
        head = rpc('eth_getBlockByNumber', ['latest', False])
        block = head['number']
        height = int(block, 16)
        stamp = int(head['timestamp'], 16)
        latest.update(block=height, block_timestamp=stamp, block_hash=head['hash'])
        if abs(now - stamp) > 90:
            return finish('stale_block')
        if state.get('last_block') == head['hash']:
            return finish('same_block')
        if uint(read(WS, '0x313ce567')) != 18 or uint(read(USD, '0x313ce567')) != 6:
            return finish('unexpected_decimals')
        factory = address(read(ROUTER, '0xc45a0155'))
        if int(factory, 16) == 0:
            return finish('factory_unavailable')
        latest['factory'] = factory
        pools = []
        for fee in FEES:
            pool = address(read(factory, '0x1698ee82' + word(WS) + word(USD) + word(fee)))
            if not int(pool, 16):
                continue
            raw = read(pool, '0x3850c7bd')
            if len(raw) < 450 or (len(raw) - 2) % 64:
                continue
            sqrt = int(raw[2:66], 16)
            if not 0 < sqrt < 2**160 or int(raw[386:450], 16) != 1:
                continue
            if uint(read(pool, '0x1a686502')) == 0:
                continue
            price = D(sqrt)**2 * D(10)**12 / D(2)**192
            pools.append({'pool': pool, 'fee': fee, 'price': price})
        latest['markets'] = [{'pool': p['pool'], 'fee': p['fee'], 'usdc_per_ws': float(p['price'])} for p in pools]
        if len(pools) < 2:
            state.pop('spread', None)
            return finish('insufficient_verified_pools')
        low = min(pools, key=lambda p: p['price'] / (1 - D(p['fee']) / 1000000))
        high = max(pools, key=lambda p: p['price'] * (1 - D(p['fee']) / 1000000))
        ratio = high['price'] / low['price']
        edge = ratio * (1 - D(low['fee']) / 1000000) * (1 - D(high['fee']) / 1000000) - 1
        latest.update(cheap=low['pool'], expensive=high['pool'], spread_pct=float((ratio - 1) * 100), after_fee_spread_pct=float(edge * 100), route='USDC -> WS / WS -> USDC', venue_scope='same_factory_distinct_fee_pools')
        if low['pool'] == high['pool'] or edge < D('0.005'):
            old = state.pop('spread', None)
            if old:
                latest['previous_observed_duration_sec'] = max(0, old['last'] - old['start'])
            state['last_block'] = head['hash']
            return finish('below_threshold')
        key = low['pool'] + '/' + high['pool']
        old = state.get('spread', {})
        first = old.get('start', stamp) if old.get('key') == key and 0 < stamp - old.get('last', 0) <= 900 else stamp
        state['spread'] = {'key': key, 'start': first, 'last': stamp}
        latest['observed_duration_sec'] = max(0, stamp - first)
        latest['detected_at'] = int(time.time())
        latest['detected_block'] = height
        ids = ['sonic:' + WS, 'sonic:' + USD]
        response = session.get('https://coins.llama.fi/prices/current/' + ','.join(ids), timeout=timeout(), allow_redirects=False)
        response.raise_for_status()
        coins = response.json()['coins']
        prices = []
        for token in ids:
            info = coins[token]
            price = D(str(info['price']))
            if not price.is_finite() or price <= 0 or abs(now - int(info['timestamp'])) > 600 or D(str(info.get('confidence', 0))) < D('0.9'):
                return finish('price_unreliable')
            prices.append(price)
        ws_usd, usd_usd = prices
        if not D('0.97') <= usd_usd <= D('1.03'):
            return finish('stable_depeg')
        if any(abs(p['price'] * usd_usd / ws_usd - 1) > D('0.10') for p in (low, high)):
            return finish('price_outlier')
        gas_price = int(rpc('eth_gasPrice', []), 16)
        if gas_price <= 0:
            return finish('gas_unavailable')
        gas_wei = 2 * GAS_CAP * gas_price
        gas_usd = D(gas_wei) * ws_usd / 10**18
        latest.update(gas_cap_usd=float(gas_usd), gas_price_wei=gas_price, ws_usd=float(ws_usd), usdc_usd=float(usd_usd))
        amount_ws = int(D(SIZE) / 10**6 / low['price'] * (1 - D(low['fee']) / 1000000) * D('0.998') * 10**18)
        min_usd = SIZE + int(((gas_usd + D('0.01')) / usd_usd * 10**6).to_integral_value(rounding=ROUND_CEILING))
        if amount_ws <= 0:
            return finish('invalid_size')
        legs = [(USD, WS, low, SIZE, amount_ws), (WS, USD, high, amount_ws, min_usd)]
        txs = []
        for a, b, market, amount, minimum in legs:
            data = swap_data(a, b, market['fee'], amount, minimum)
            txs.append({'from': OWNER, 'to': ROUTER, 'data': data, 'value': '0x0', 'gas': hex(GAS_CAP), 'gasPrice': hex(gas_price)})
            latest['calldata'].append({'to': ROUTER, 'selector': '0x04e45aaf', 'token_in': a, 'token_out': b, 'fee': market['fee'], 'recipient': OWNER, 'amount_in': str(amount), 'amount_out_minimum': str(minimum), 'sqrt_price_limit_x96': 0, 'bytes': (len(data) - 2) // 2})
        native = int(rpc('eth_getBalance', [OWNER, block]), 16)
        inventory = {}
        for a, b, market, amount, minimum in legs:
            bal = uint(read(a, '0x70a08231' + word(OWNER)))
            allowed = uint(read(a, '0xdd62ed3e' + word(OWNER) + word(ROUTER)))
            inventory[a] = {'balance_ok': bal >= amount, 'allowance_ok': allowed >= amount}
        ready = native >= gas_wei and all(v['balance_ok'] and v['allowance_ok'] for v in inventory.values())
        latest.update(inventory=inventory, native_gas_ok=native >= gas_wei, inventory_status='ready' if ready else 'insufficient')
        outputs = []
        checks = []
        for tx in txs:
            try:
                out = uint(rpc('eth_call', [tx, block]))
                outputs.append(out)
                checks.append({'ok': True, 'amount_out': str(out)})
            except ValueError as exc:
                if str(exc) != 'evm_revert':
                    raise
                outputs.append(None)
                checks.append({'ok': False, 'reason': 'evm_revert'})
        latest['leg_simulations'] = checks
        state['last_block'] = head['hash']
        if not ready:
            return finish('inventory_or_allowance_missing')
        if any(v is None for v in outputs):
            return finish('simulation_reverted')
        if outputs[0] < amount_ws or outputs[1] < min_usd:
            return finish('minimum_not_met')
        confirm = rpc('eth_getBlockByNumber', [block, False])
        if confirm['hash'] != head['hash'] or time.time() - stamp > 90:
            return finish('snapshot_changed_or_stale')
        net = D(outputs[1] - SIZE) / 10**6 * usd_usd - gas_usd
        latest.update(sim_ok=True, sim_net_usd=float(net), excess_ws_raw=str(outputs[0] - amount_ws), simulation_scope='two_independent_calls_same_block', live_eligible=False)
        result.update(opportunities=1, est_net_usd=float(net), positive=int(net > 0))
        return finish('inventory_pair_simulated')
    except Exception as exc:
        result['errors'] = 1
        latest['error_type'] = type(exc).__name__
        if isinstance(exc, (ValueError, RuntimeError, TimeoutError)):
            latest['error_detail'] = str(exc)[:100]
        return finish('measurement_error')
    finally:
        latest['rpc_calls'] = calls
        latest['elapsed_sec'] = round(time.monotonic() - started, 3)
        session.close()
