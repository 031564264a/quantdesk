import time
import requests
from Crypto.Hash import keccak

INTERVAL_SEC = 1800
ENABLED = True
NAME = 'cx_eth_withdraw_forensics'
URL = 'http://127.0.0.1:8545/paper/ethereum'
POOL = '0x87870bca3f3fd6335c3f4ce8392d69350b4fa4e2'
EARNER = '0x9db87d302d3442ef6108510aa08f276a82724633'
OWN = '0x721c2c3c94f6a5ad72673aefd150a405ce79a1d3'
SEL = '0x69328dec'
ZERO = '0x' + '0' * 40
SEEDS = [
    '0xd74fe600c3dec9ea271e5433172b58e188d3cac420b49450b938ba1a8f3dd04d',
    '0x96b42dceb3f8d37118a815f0e2868521ac565985c8abf1bf2582240606e23bb4',
    '0x7a76cf99386c0fd78c3cf4e0da5abd0c72ac2c6a09f36452ece4f0ac73e3c6dc',
    '0x95312e28fa39ce56d3767823407d5b8d3af5dd8e76478fee762462a9beed8b70',
    '0xceeb67522aa43b3e9c089bde41369d819afdc5e539627d8ddd7684c9f9b2e731'
]
ASSETS = {
    '0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48': 6,
    '0xdac17f958d2ee523a2206206994597c13d831ec7': 6,
    '0x6b175474e89094c44da98b954eedeac495271d0f': 18,
    '0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2': 18
}
WETH = '0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2'


def topic(signature):
    return '0x' + keccak.new(digest_bits=256, data=signature.encode()).hexdigest()


TRANSFER = topic('Transfer(address,address,uint256)')
WITHDRAW = topic('Withdraw(address,address,address,uint256)')
UNDERLYING = topic('UNDERLYING_ASSET_ADDRESS()')[:10]


def word(address):
    return address[2:].lower().zfill(64)


def address(value):
    return '0x' + value[-40:].lower()


def step(state: dict) -> dict:
    start = time.monotonic()
    latest = {'sim_ok': False, 'sim_net_usd': None, 'calldata': None, 'race': 'unknown', 'status': 'scouting', 'rpc_calls': 0}
    out = {'opportunities': 0, 'est_net_usd': 0.0, 'positive': 0, 'errors': 0, 'latest': latest}

    def budget():
        left = 45 - (time.monotonic() - start)
        if left < 1 or latest['rpc_calls'] >= 16:
            raise TimeoutError('step_budget')
        return min(3.0, left / 2)

    def rpc(method, params):
        timeout = budget()
        latest['rpc_calls'] += 1
        response = requests.post(URL, headers={'X-QD-Caller': NAME}, json={'jsonrpc': '2.0', 'id': latest['rpc_calls'], 'method': method, 'params': params}, timeout=timeout, allow_redirects=False)
        response.raise_for_status()
        body = response.json()
        if body.get('error'):
            msg = str(body['error'].get('message', 'rpc_error'))
            if 'revert' in msg.lower():
                raise ValueError('execution_reverted')
            raise RuntimeError(method + ':' + msg[:100])
        if body.get('result') is None:
            raise RuntimeError(method + ':missing_result')
        return body['result']

    def read(to, data, block):
        return rpc('eth_call', [{'to': to, 'data': data}, block])

    try:
        head = int(rpc('eth_blockNumber', []), 16)
        block = hex(head)
        latest.update({'detected_block': head, 'detected_at': int(time.time())})
        queue = state.setdefault('queue', list(SEEDS))
        if not queue:
            last = int(state.get('cursor', head - 120))
            first = max(last + 1, head - 299)
            if first <= head:
                logs = rpc('eth_getLogs', [{'address': POOL, 'fromBlock': hex(first), 'toBlock': block, 'topics': [WITHDRAW, None, '0x' + word(EARNER)]}])
                queue.extend(list(dict.fromkeys(x['transactionHash'] for x in logs if not x.get('removed')))[:12])
                state['cursor'] = head
                latest['scanned_blocks'] = head - first + 1
                latest['matched_logs'] = len(logs)
        if not queue:
            latest['status'] = 'no_new_withdraw'
            return out
        txhash = queue[0]
        latest['source_tx'] = txhash
        tx = rpc('eth_getTransactionByHash', [txhash])
        receipt = rpc('eth_getTransactionReceipt', [txhash])
        data = tx.get('input', '').lower()
        if (tx.get('from') or '').lower() != EARNER or (tx.get('to') or '').lower() != POOL or not data.startswith(SEL) or len(data) != 202 or int(tx.get('value', '0x0'), 16) != 0 or int(receipt['status'], 16) != 1:
            queue.pop(0)
            latest['status'] = 'source_mismatch'
            return out
        asset = address(data[10:74])
        recipient = address(data[138:202])
        latest.update({'asset': asset, 'source_recipient': recipient, 'source_block': int(receipt['blockNumber'], 16), 'source_index': int(receipt['transactionIndex'], 16)})
        if asset not in ASSETS or recipient != EARNER:
            queue.pop(0)
            latest['status'] = 'unsupported_asset_or_recipient'
            return out
        transfers = []
        withdrawals = []
        for log in sorted(receipt['logs'], key=lambda x: int(x['logIndex'], 16)):
            topics = log.get('topics', [])
            if not topics:
                continue
            token = log['address'].lower()
            if topics[0].lower() == TRANSFER and len(topics) == 3 and len(log['data']) == 66:
                transfers.append((token, address(topics[1]), address(topics[2]), int(log['data'], 16)))
            if token == POOL and topics[0].lower() == WITHDRAW and len(topics) == 4 and address(topics[1]) == asset and address(topics[2]) == EARNER and address(topics[3]) == EARNER:
                withdrawals.append(int(log['data'], 16))
        if len(withdrawals) != 1 or withdrawals[0] <= 0:
            queue.pop(0)
            latest['status'] = 'ambiguous_withdraw'
            return out
        amount = withdrawals[0]
        sources = {a for t, a, b, n in transfers if t == asset and b == EARNER and n == amount and a != ZERO}
        if len(sources) != 1:
            queue.pop(0)
            latest['status'] = 'ambiguous_funding'
            return out
        atoken = next(iter(sources))
        underlying = read(atoken, UNDERLYING, block)
        if len(underlying) != 66 or address(underlying) != asset:
            queue.pop(0)
            latest['status'] = 'underlying_mismatch'
            return out
        burned = sum(n for t, a, b, n in transfers if t == atoken and a == EARNER and b == ZERO)
        other = [t for t, a, b, n in transfers if EARNER in (a, b) and t not in (asset, atoken) and n]
        scale = 10 ** ASSETS[asset]
        latest.update({'atoken': atoken, 'withdraw_units': amount / scale, 'burn_units': burned / scale, 'other_tokens': list(dict.fromkeys(other))[:8], 'source_principal_excluded': True, 'source_gas_wei': int(receipt['gasUsed'], 16) * int(receipt['effectiveGasPrice'], 16)})
        state['examined'] = int(state.get('examined', 0)) + 1
        if not other:
            state['plain_withdrawals'] = int(state.get('plain_withdrawals', 0)) + 1
        latest['examined'] = state['examined']
        latest['plain_withdrawals'] = state.get('plain_withdrawals', 0)
        queue.pop(0)
        if other:
            latest['status'] = 'additional_flow_needs_attribution'
            return out
        balance = int(read(atoken, '0x70a08231' + word(OWN), block), 16)
        latest['own_atoken_units'] = balance / scale
        if balance <= 0:
            latest['status'] = 'no_own_position'
            return out
        ids = list(dict.fromkeys(['ethereum:' + asset, 'ethereum:' + WETH]))
        response = requests.get('https://coins.llama.fi/prices/current/' + ','.join(ids), timeout=budget(), allow_redirects=False)
        response.raise_for_status()
        coins = response.json()['coins']
        prices = {}
        for key in ids:
            row = coins[key]
            price = float(row['price'])
            if not 0 < price < 10000000 or abs(time.time() - int(row['timestamp'])) > 1800 or float(row.get('confidence', 1)) < 0.9:
                raise ValueError('unreliable_price')
            prices[key] = price
        usd = prices['ethereum:' + asset]
        eth_usd = prices['ethereum:' + WETH]
        qty = min(balance, amount, int(25 * scale / usd))
        if qty <= 0:
            latest['status'] = 'amount_too_small'
            return out
        calldata = SEL + word(asset) + format(qty, '064x') + word(OWN)
        gas_price = int(rpc('eth_gasPrice', []), 16)
        if gas_price <= 0:
            raise ValueError('invalid_gas_price')
        call = {'from': OWN, 'to': POOL, 'data': calldata, 'value': '0x0', 'gas': hex(450000), 'gasPrice': hex(gas_price)}
        latest['calldata'] = {'to': POOL, 'selector': SEL, 'asset': asset, 'amount_raw': str(qty), 'recipient': OWN, 'value': '0x0', 'bytes': 100}
        latest['sim_attempted'] = True
        try:
            result = rpc('eth_call', [call, block])
            if len(result) != 66 or int(result, 16) != qty:
                latest['status'] = 'unexpected_return'
                return out
            gas = int(rpc('eth_estimateGas', [call, block]), 16)
        except ValueError as exc:
            if str(exc) != 'execution_reverted':
                raise
            latest['status'] = 'own_call_reverted'
            return out
        if not 21000 <= gas <= 450000:
            raise ValueError('invalid_gas_estimate')
        cost = gas * gas_price * eth_usd / 1e18
        latest.update({'sim_ok': True, 'sim_net_usd': -cost, 'gas_usd': cost, 'principal_usd': qty * usd / scale, 'incremental_gross_usd': 0.0, 'status': 'principal_only', 'gas_units': gas})
        state['own_sim_ok'] = int(state.get('own_sim_ok', 0)) + 1
        latest['own_sim_ok'] = state['own_sim_ok']
        return out
    except Exception as exc:
        out['errors'] = 1
        latest['status'] = 'measurement_error'
        latest['error'] = type(exc).__name__ + ':' + str(exc)[:120]
        return out
