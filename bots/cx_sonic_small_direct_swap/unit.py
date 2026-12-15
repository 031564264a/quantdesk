"""Sonic small native-funded swap, paper only."""
import time
from decimal import Decimal, ROUND_CEILING
import requests
from eth_abi import encode, decode
from Crypto.Hash import keccak

INTERVAL_SEC = 600
ENABLED = True
NAME = 'cx_sonic_small_direct_swap'
RPC = 'http://127.0.0.1:8545/paper/sonic'
HEADERS = {'X-QD-Caller': NAME}
OWNER = '0x721c2c3c94f6a5ad72673aefd150a405ce79a1d3'
ROUTER = '0x9282a6c62932431b127753c1cd2ac4f6cc4cfd49'
WS = '0x039e2fb66102314ce7b64ce5ce3e5183bc94ad38'
USDC = '0x29219dd400f2bf60e5a23d13be72b486d4038894'
SAMPLE = '0xb78d3055180e8e48086d110daa30a7e0a56b89e1dcb6c293beed0b76abcf4a68'
SELECTOR = '0x414bf389'
TYPES = ['address', 'address', 'uint24', 'address', 'uint256', 'uint256', 'uint256', 'uint160']
D = Decimal
CAP = 350000


def selector(signature):
    return '0x' + keccak.new(digest_bits=256, data=signature.encode()).hexdigest()[:8]


class Reverted(Exception):
    pass


def step(state: dict) -> dict:
    started = time.monotonic()
    latest = {'chain': 'sonic', 'router': ROUTER, 'sim_ok': False, 'sim_net_usd': None, 'calldata': None, 'race': 'unknown', 'attempts': [], 'rpc_calls': 0}
    result = {'opportunities': 0, 'est_net_usd': 0.0, 'positive': 0, 'errors': 0, 'latest': latest}

    def budget():
        left = 43 - (time.monotonic() - started)
        if left < 2:
            raise TimeoutError('step_budget')
        return min(3.0, left / 2)

    def rpc(method, params):
        latest['rpc_calls'] += 1
        response = requests.post(RPC, headers=HEADERS, json={'jsonrpc': '2.0', 'id': latest['rpc_calls'], 'method': method, 'params': params}, timeout=budget(), allow_redirects=False)
        response.raise_for_status()
        obj = response.json()
        if 'error' in obj:
            error = obj['error']
            message = str(error.get('message', 'rpc_error'))[:120]
            if error.get('code') == 3 or 'revert' in message.lower():
                raise Reverted(message)
            raise ValueError(message)
        if obj.get('result') is None:
            raise ValueError('missing_' + method)
        return obj['result']

    def read(address, signature, typ, block, arguments=''):
        raw = rpc('eth_call', [{'to': address, 'data': selector(signature) + arguments}, block])
        return decode([typ], bytes.fromhex(raw[2:]))[0]

    try:
        head = rpc('eth_getBlockByNumber', ['latest', False])
        block = head['number']
        height = int(block, 16)
        timestamp = int(head['timestamp'], 16)
        latest.update({'block': height, 'detected_at': int(time.time())})
        if abs(time.time() - timestamp) > 90:
            raise ValueError('stale_block')
        if height <= state.get('last_block', -1):
            latest['status'] = 'already_checked'
            return result
        if 'fee' not in state or height - state.get('verified_at', -1000000) > 50000:
            sample = rpc('eth_getTransactionByHash', [SAMPLE])
            data = sample['input'].lower()
            if sample['to'].lower() != ROUTER or sample['from'].lower() != '0x86de987cc388c402b27ab4a1169f76a7dca79649' or not data.startswith(SELECTOR) or len(data) != 522:
                raise ValueError('sample_shape_mismatch')
            params = decode(TYPES, bytes.fromhex(data[10:]))
            if {params[0].lower(), params[1].lower()} != {WS, USDC}:
                latest['status'] = 'sample_pair_mismatch'
                return result
            fee = int(params[2])
            if not 0 < fee < 1000000:
                raise ValueError('invalid_fee')
            wrapped = read(ROUTER, 'WETH9()', 'address', block)
            if wrapped.lower() != WS:
                raise ValueError('native_wrapper_mismatch')
            if read(USDC, 'decimals()', 'uint8', block) != 6 or read(WS, 'decimals()', 'uint8', block) != 18:
                raise ValueError('decimals_mismatch')
            state.update({'fee': fee, 'verified_at': height})
        fee = state['fee']
        latest['fee'] = fee
        keys = ['sonic:' + WS, 'sonic:' + USDC]
        response = requests.get('https://coins.llama.fi/prices/current/' + ','.join(keys), headers=HEADERS, timeout=budget(), allow_redirects=False)
        response.raise_for_status()
        coins = {k.lower(): v for k, v in response.json()['coins'].items()}
        prices = []
        for key in keys:
            coin = coins[key]
            price = D(str(coin['price']))
            if not price.is_finite() or price <= 0 or abs(time.time() - int(coin['timestamp'])) > 300 or D(str(coin.get('confidence', 0))) < D('0.95'):
                raise ValueError('unreliable_price')
            prices.append(price)
        ps, pu = prices
        gas_price = int(rpc('eth_gasPrice', []), 16)
        if gas_price <= 0:
            raise ValueError('invalid_gas_price')
        balance = int(rpc('eth_getBalance', [OWNER, block]), 16)
        gas_cost = D(CAP * gas_price) * ps / D(10**18)
        latest.update({'s_usd': float(ps), 'usdc_usd': float(pu), 'gas_cap_usd': float(gas_cost), 'gas_price_wei': gas_price})
        best = None
        for size in (5, 15, 30):
            amount = int(D(size) * D(10**18) / ps)
            cost = D(amount) * ps / D(10**18)
            minimum = int(((cost * D('1.002') + gas_cost + D('0.01')) * D(10**6) / pu).to_integral_value(rounding=ROUND_CEILING))
            deadline = timestamp + 90
            values = [WS, USDC, fee, OWNER, deadline, amount, minimum, 0]
            calldata = SELECTOR + encode(TYPES, values).hex()
            summary = {'selector': SELECTOR, 'token_in': WS, 'token_out': USDC, 'fee': fee, 'recipient': OWNER, 'deadline': deadline, 'amount_in_wei': str(amount), 'min_out_raw': str(minimum), 'sqrt_price_limit_x96': 0, 'bytes': (len(calldata) - 2) // 2, 'keccak': '0x' + keccak.new(digest_bits=256, data=bytes.fromhex(calldata[2:])).hexdigest()}
            attempt = {'size_usd': size, 'sim_ok': False, 'sim_net_usd': None, 'calldata': summary, 'block': height, 'race': 'unknown'}
            latest['attempts'].append(attempt)
            latest['calldata'] = summary
            if amount <= 0 or balance < amount + CAP * gas_price:
                attempt['status'] = 'insufficient_native_balance'
                continue
            tx = {'from': OWNER, 'to': ROUTER, 'data': calldata, 'value': hex(amount), 'gas': hex(CAP), 'gasPrice': hex(gas_price)}
            try:
                raw = rpc('eth_call', [tx, block])
            except Reverted as exc:
                attempt.update({'status': 'revert', 'reason': str(exc)[:100]})
                continue
            if len(raw) != 66:
                raise ValueError('unexpected_return_shape')
            output = int(raw, 16)
            if output < minimum:
                raise ValueError('minimum_not_enforced')
            net = D(output) * pu / D(10**6) - cost - gas_cost
            attempt.update({'sim_ok': True, 'sim_net_usd': float(net), 'amount_out_raw': str(output), 'status': 'simulated'})
            if net > cost * D('0.05'):
                attempt['status'] = 'price_outlier_excluded'
                continue
            if best is None or net > best[0]:
                best = (net, attempt)
        state['last_block'] = height
        if best is not None:
            net, chosen = best
            latest.update({'sim_ok': True, 'sim_net_usd': float(net), 'calldata': chosen['calldata'], 'status': 'simulated', 'size_usd': chosen['size_usd']})
            result.update({'opportunities': 1, 'est_net_usd': float(net), 'positive': int(net > 0)})
        else:
            latest['status'] = 'no_eligible_simulation'
    except Exception as exc:
        result['errors'] = 1
        latest.update({'status': 'error', 'reason': type(exc).__name__ + ' ' + str(exc)[:140]})
    finally:
        latest['elapsed_sec'] = round(time.monotonic() - started, 3)
    return result
