import time
import requests
from eth_abi import encode, decode
from Crypto.Hash import keccak

INTERVAL_SEC = 600
ENABLED = True
NAME = 'cx_base_weth_self_dust'
URL = 'http://127.0.0.1:8545/paper/base'
MARKET = '0x5f5c479fe590cd4442a05ae4a941dd991a633b8e'
WETH = '0x4200000000000000000000000000000000000006'
MORPHO = '0xbbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb'
PEER = '0x6039b010413ee82c3a7d012e93f57604247e7403'
PROOF = '0x54498581c3315245bbe961b23884f51e6618221658e10acd58510c4f8c61befc'
OWNER = '0x000000000000000000000000000000000000c101'
VIRTUAL = '0x000000000000000000000000000000000000c102'
GAS_ORACLE = '0x420000000000000000000000000000000000000f'


def digest(s):
    return keccak.new(digest_bits=256, data=s.encode()).hexdigest()


def data(sig, types=(), values=()):
    return '0x' + digest(sig)[:8] + encode(list(types), list(values)).hex()


def unpack(types, value):
    return decode(list(types), bytes.fromhex(value[2:]))


def word(n):
    return '0x' + format(n, '064x')


def step(state: dict) -> dict:
    end = time.monotonic() + 48
    latest = {'sim_ok': False, 'sim_net_usd': None, 'calldata': None, 'shots': [], 'races': [], 'rpc_calls': 0}
    result = {'opportunities': 0, 'est_net_usd': 0.0, 'positive': 0, 'errors': 0, 'latest': latest}

    def remaining():
        t = end - time.monotonic()
        if t < 0.5:
            raise TimeoutError('step_budget')
        return min(3.0, t / 2)

    def rpc(method, params):
        latest['rpc_calls'] += 1
        r = requests.post(URL, headers={'X-QD-Caller': NAME}, json={'jsonrpc': '2.0', 'id': latest['rpc_calls'], 'method': method, 'params': params}, timeout=remaining(), allow_redirects=False)
        r.raise_for_status()
        j = r.json()
        if not isinstance(j, dict) or j.get('result') is None:
            raise ValueError(str(j.get('error', 'empty_result') if isinstance(j, dict) else 'bad_response')[:160])
        return j['result']

    def read(addr, sig, types=(), values=(), outputs=('uint256',), block=None):
        v = rpc('eth_call', [{'to': addr, 'data': data(sig, types, values)}, block or tag])
        return unpack(outputs, v)

    def logs(a, b, topics):
        rows = rpc('eth_getLogs', [{'address': MARKET, 'fromBlock': hex(a), 'toBlock': hex(b), 'topics': topics}])
        if not isinstance(rows, list):
            raise ValueError('bad_logs')
        return [x for x in rows if isinstance(x, dict) and not x.get('removed') and x.get('address', '').lower() == MARKET]

    def liquidation(log):
        if len(log['topics']) == 1:
            return unpack(('address', 'address', 'uint256', 'address', 'uint256'), log['data'])
        if len(log['topics']) == 3:
            amount, collateral, seized = unpack(('uint256', 'address', 'uint256'), log['data'])
            return ('0x' + log['topics'][1][-40:], '0x' + log['topics'][2][-40:], amount, collateral, seized)
        raise ValueError('liquidation_layout')

    try:
        head = int(rpc('eth_blockNumber', []), 16)
        tag = hex(head)
        latest['block'] = head
        latest['observed_at'] = int(time.time())
        liq_topic = '0x' + digest('LiquidateBorrow(address,address,uint256,address,uint256)')
        borrow_topic = '0x' + digest('Borrow(address,uint256,uint256,uint256)')
        if 'reference' not in state:
            receipt = rpc('eth_getTransactionReceipt', [PROOF])
            if receipt.get('status') != '0x1' or receipt.get('transactionHash', '').lower() != PROOF:
                raise ValueError('proof_receipt')
            block = int(receipt['blockNumber'], 16)
            matched = False
            for event in receipt['logs']:
                if event.get('address', '').lower() != MARKET or event.get('topics', [])[:1] != [liq_topic]:
                    continue
                who, user, amount, collateral, seized = liquidation(event)
                if who.lower() == PEER and collateral.lower() == MARKET and amount == 75792603213084 and seized > 0:
                    matched = True
                    break
            if not matched:
                raise ValueError('proof_liquidation_mismatch')
            underlying = read(MARKET, 'underlying()', outputs=('address',))[0]
            controller = read(MARKET, 'comptroller()', outputs=('address',))[0]
            if underlying.lower() != WETH or read(WETH, 'decimals()', outputs=('uint8',))[0] != 18:
                raise ValueError('asset_mismatch')
            ref = {'borrower': user.lower(), 'repay': amount, 'seized': seized, 'block': block, 'controller': controller, 'route': 'Morpho WETH -> liquidateBorrow -> redeem WETH -> Morpho'}
            try:
                prev = hex(block - 1)
                err, liquid, short = read(controller, 'getAccountLiquidity(address)', ('address',), (user,), ('uint256',) * 3, prev)
                debt = read(MARKET, 'borrowBalanceStored(address)', ('address',), (user,), block=prev)[0]
                ref.update({'pre_error': err, 'pre_liquidity': liquid, 'pre_shortfall': short, 'pre_debt': debt})
            except Exception as exc:
                ref['historical_error'] = str(exc)[:120]
            state['reference'] = ref
        ref = state['reference']
        latest['reference'] = ref
        controller = ref['controller']
        watch = state.setdefault('watch', {})
        pending = state.setdefault('pending', {})
        watch.setdefault(ref['borrower'], 0)
        upper = head - 3
        cursor = state.get('cursor', upper - 99)
        if cursor > upper + 1:
            cursor = upper - 24
        for _ in range(5):
            if cursor > upper or end - time.monotonic() < 24:
                break
            stop = min(cursor + 24, upper)
            for event in logs(cursor, stop, [[borrow_topic, liq_topic]]):
                topic = event['topics'][0]
                bn = int(event['blockNumber'], 16)
                if topic == borrow_topic:
                    if len(event['topics']) > 1:
                        user = '0x' + event['topics'][1][-40:]
                        amount, debt, total = unpack(('uint256',) * 3, event['data'])
                    else:
                        user, amount, debt, total = unpack(('address', 'uint256', 'uint256', 'uint256'), event['data'])
                    if 0 < debt <= ref['repay'] * 20:
                        watch.setdefault(user.lower(), 0)
                else:
                    who, user, amount, collateral, seized = liquidation(event)
                    user = user.lower()
                    if collateral.lower() != MARKET:
                        continue
                    watch.setdefault(user, 0)
                    if who.lower() == PEER:
                        latest['peer_repay'] = amount
                    shot = pending.pop(user, None)
                    if shot:
                        race = 'won_race' if shot['block'] + 1 < bn else ('lost_race' if shot['block'] >= bn else 'unknown')
                        latest['races'].append({'borrower': user, 'detected': shot['block'], 'detected_at': shot['time'], 'actual': bn, 'tx_index': int(event['transactionIndex'], 16), 'race': race})
            cursor = stop + 1
            state['cursor'] = cursor
        latest['lag_blocks'] = max(0, upper - cursor + 1)
        if len(watch) > 300:
            for user in sorted(watch, key=watch.get)[:len(watch) - 300]:
                watch.pop(user, None)
        for user in list(pending):
            if head - pending[user]['block'] > 43200:
                pending.pop(user)
                latest['races'].append({'borrower': user, 'race': 'unknown'})
        latest['watching'] = len(watch)
        factor = read(controller, 'closeFactorMantissa()')[0]
        if not 0 < factor <= 10**18:
            raise ValueError('close_factor')
        latest['checked'] = 0
        for user in sorted(watch, key=watch.get)[:8]:
            if end - time.monotonic() < 12:
                break
            watch[user] = int(time.time())
            latest['checked'] += 1
            err, liquid, short = read(controller, 'getAccountLiquidity(address)', ('address',), (user,), ('uint256',) * 3)
            if err or liquid or not short:
                continue
            debt = read(MARKET, 'borrowBalanceCurrent(address)', ('address',), (user,))[0]
            balance = read(MARKET, 'balanceOf(address)', ('address',), (user,))[0]
            repay = min(debt * factor // 10**18, ref['repay'])
            if not repay or not balance:
                continue
            err, seize = read(controller, 'liquidateCalculateSeizeTokens(address,address,uint256)', ('address', 'address', 'uint256'), (MARKET, MARKET, repay), ('uint256', 'uint256'))
            if err or not seize:
                continue
            if seize > balance:
                repay = repay * balance // seize * 999 // 1000
            if not repay:
                continue
            result['opportunities'] += 1
            shot = {'borrower': user, 'block': head, 'shortfall': short, 'debt': debt, 'collateral_units': balance, 'repay': repay, 'sim_ok': False, 'sim_net_usd': None, 'calldata': None, 'race': 'unknown'}
            latest['shots'].append(shot)
            try:
                runtime = state.get('compiled_runtime_hex', '')
                if not isinstance(runtime, str) or not runtime.startswith('0x') or len(runtime) < 100:
                    raise ValueError('compiled_runtime_unavailable')
                bytes.fromhex(runtime[2:])
                override = {VIRTUAL: {'code': runtime, 'state': {word(0): word(int(OWNER, 16)), word(1): word(int(MARKET, 16)), word(2): word(int(WETH, 16)), word(3): word(int(MORPHO, 16))}}}
                gas_price = int(rpc('eth_gasPrice', []), 16)
                if gas_price <= 0:
                    raise ValueError('gas_price')
                prices = requests.get('https://coins.llama.fi/prices/current/coingecko:ethereum', timeout=remaining(), allow_redirects=False).json()
                quote = prices['coins']['coingecko:ethereum']
                usd = float(quote['price'])
                if not 0 < usd < 1000000 or abs(time.time() - int(quote['timestamp'])) > 1800:
                    raise ValueError('eth_price')
                def simulate(minimum):
                    payload = data('run(address,uint256,uint256)', ('address', 'uint256', 'uint256'), (user, repay, minimum))
                    tx = {'from': OWNER, 'to': VIRTUAL, 'data': payload, 'gas': hex(1400000)}
                    shot['calldata'] = {'selector': payload[:10], 'borrower': user, 'repay': repay, 'minProfit': minimum}
                    latest['calldata'] = shot['calldata']
                    raw = rpc('eth_call', [tx, tag, override])
                    profit, used = unpack(('uint256', 'uint256'), raw)
                    if profit < minimum or not 0 < used < 1400000:
                        raise ValueError('simulation_return')
                    l1 = read(GAS_ORACLE, 'getL1FeeUpperBound(uint256)', ('uint256',), (len(bytes.fromhex(payload[2:])) + 160,))[0]
                    cost = (used + 45000) * gas_price * 115 // 100 + l1
                    return payload, profit, cost, used, l1
                payload, profit, cost, used, l1 = simulate(1)
                minimum = cost + int(10**16 / usd) + 1
                shot.update({'sim_ok': True, 'sim_net_usd': (profit - cost) * usd / 1e18, 'gas': used, 'l1_fee_bound': l1})
                latest.update({'sim_ok': True, 'sim_net_usd': shot['sim_net_usd']})
                if profit < minimum:
                    shot['reason'] = 'below_safety'
                    continue
                shot['sim_ok'] = False
                latest['sim_ok'] = False
                payload, profit, cost, used, l1 = simulate(minimum)
                net = (profit - cost) * usd / 1e18
                shot.update({'sim_ok': True, 'sim_net_usd': net, 'gas': used, 'l1_fee_bound': l1, 'gross_wei': profit})
                latest.update({'sim_ok': True, 'sim_net_usd': net})
                if net > 0.01 and minimum >= cost and user not in pending:
                    pending[user] = {'block': head, 'time': int(time.time())}
                    result.update({'positive': 1, 'est_net_usd': net, 'sim_positive_step': 1, 'intents': [{'chain': 'base', 'data': payload, 'why': 'WETH同一担保の清算を返済・ガス控除後に確認'}]})
                    break
            except Exception as exc:
                shot['error'] = str(exc)[:160]
                result['errors'] += 1
                if shot['error'] == 'compiled_runtime_unavailable':
                    break
    except Exception as exc:
        latest['last_error'] = str(exc)[:180]
        result['errors'] += 1
    return result
