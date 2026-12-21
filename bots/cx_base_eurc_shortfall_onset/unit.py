import time
import requests
from eth_abi import encode, decode
from Crypto.Hash import keccak

INTERVAL_SEC = 900
ENABLED = True
NAME = 'cx_base_eurc_shortfall_onset'
URL = 'http://127.0.0.1:8545/research/base'
MARKET = '0x628ff693426583d9a7fb391e54366292f509d457'
COLL = '0xb682c840b5f4fc58b20769e691a6fa1305a501a2'
EURC = '0x60a3e35cc302bfa44cb288bc5a4f316fdb1adb42'
WETH = '0x4200000000000000000000000000000000000006'
PEER = '0x82732709c04c243fb3d744be009748157cad7a45'
EXECUTOR = '0xb03db89c78a724f131b4e412bf32b21a1826d4e9'
POOL = '0xb57bdfdb5fe848f999b45a868131a50b2ebe1755'
MORPHO = '0xbbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb'
BORROWER = '0xbf65b64721cada18d23dfc68050dcdfe91fea897'
CASES = [
    ('0x816dfeeffd66b3779a8e3a6d91bd4cb1f003402799c43146b4ad1253dafef896', 72692183, 213301578280413),
    ('0xd7de60b4db2b1d96207b5290a0063588b8125fee0cd702a2fa3fca49c096d4d1', 72817733, 216724185875519)
]


def digest(signature):
    return keccak.new(digest_bits=256, data=signature.encode()).digest()


def topic(signature):
    return '0x' + digest(signature).hex()


LIQ = topic('LiquidateBorrow(address,address,uint256,address,uint256)')
SWAP = topic('Swap(address,address,int256,int256,uint160,uint128,int24)')
FLASH = topic('FlashLoan(address,address,uint256)')
TRANSFER = topic('Transfer(address,address,uint256)')


def calldata(signature, types=(), values=()):
    return '0x' + (digest(signature)[:4] + encode(list(types), list(values))).hex()


def address_word(value):
    return '0x' + value[-40:].lower()


def read_event(log):
    fields = log.get('topics', [])
    if not fields or fields[0].lower() != LIQ or log['address'].lower() != MARKET:
        return None
    raw = bytes.fromhex(log['data'][2:])
    if len(fields) == 1 and len(raw) == 160:
        who, user, amount, collateral, seized = decode(['address', 'address', 'uint256', 'address', 'uint256'], raw)
    elif len(fields) == 3 and len(raw) == 96:
        who, user = address_word(fields[1]), address_word(fields[2])
        amount, collateral, seized = decode(['uint256', 'address', 'uint256'], raw)
    else:
        return None
    return {'liquidator': who.lower(), 'borrower': user.lower(), 'repay': amount, 'collateral': collateral.lower(), 'seized': seized}


def step(state: dict) -> dict:
    started = time.monotonic()
    deadline = started + 48
    latest = {'mode': 'forensics_only', 'market': MARKET, 'sim_ok': False, 'sim_net_usd': None, 'calldata': None, 'race': 'unknown'}
    result = {'opportunities': 0, 'est_net_usd': 0.0, 'positive': 0, 'errors': 0, 'latest': latest}
    calls = 0

    def rpc(method, params):
        nonlocal calls
        remaining = deadline - time.monotonic()
        if remaining < 1 or calls >= 24:
            raise TimeoutError('research_budget')
        calls += 1
        response = requests.post(URL, headers={'X-QD-Caller': NAME}, json={'jsonrpc': '2.0', 'id': calls, 'method': method, 'params': params}, timeout=min(4.0, remaining / 2))
        response.raise_for_status()
        body = response.json()
        if body.get('error'):
            err = body['error']
            raise RuntimeError(str(err.get('code')) + ' ' + str(err.get('message', 'rpc_error'))[:120])
        if body.get('result') is None:
            raise ValueError('missing_' + method)
        return body['result']

    def call(target, signature, outputs, block, types=(), values=()):
        payload = calldata(signature, types, values)
        answer = rpc('eth_call', [{'to': target, 'data': payload}, hex(block)])
        if answer == '0x':
            raise ValueError('empty_' + signature)
        return decode(list(outputs), bytes.fromhex(answer[2:]))

    try:
        index = int(state.get('case_index', 0)) % len(CASES)
        state['case_index'] = (index + 1) % len(CASES)
        txid, block, expected = CASES[index]
        latest.update({'evidence_tx': txid, 'block': block, 'borrower': BORROWER, 'peer': PEER})
        cache = state.setdefault('verified_cases', {})
        if txid not in cache:
            receipt = rpc('eth_getTransactionReceipt', [txid])
            if int(receipt['status'], 16) != 1 or int(receipt['blockNumber'], 16) != block:
                raise ValueError('receipt_mismatch')
            if receipt.get('to', '').lower() != EXECUTOR:
                raise ValueError('executor_mismatch')
            tx = rpc('eth_getTransactionByHash', [txid])
            if tx.get('input', '')[:10].lower() != '0x51d1ebd6':
                raise ValueError('selector_mismatch')
            event = None
            swaps = []
            flash = False
            flows = {}
            timeline = []
            for log in sorted(receipt['logs'], key=lambda x: int(x['logIndex'], 16)):
                topics = log.get('topics', [])
                if not topics:
                    continue
                sig = topics[0].lower()
                addr = log['address'].lower()
                pos = int(log['logIndex'], 16)
                item = read_event(log)
                if item and item['liquidator'] == PEER and item['borrower'] == BORROWER and item['collateral'] == COLL and item['repay'] == expected:
                    event = item
                    timeline.append([pos, 'liquidation', expected])
                if addr == MORPHO and sig == FLASH:
                    flash = True
                    timeline.append([pos, 'flash'])
                if addr == POOL and sig == SWAP:
                    a, b, _, _, _ = decode(['int256', 'int256', 'uint160', 'uint128', 'int24'], bytes.fromhex(log['data'][2:]))
                    swaps.append([a, b])
                    timeline.append([pos, 'swap', a, b])
                if addr in (WETH, EURC, COLL) and sig == TRANSFER and len(topics) == 3:
                    source, dest = address_word(topics[1]), address_word(topics[2])
                    amount = int(log['data'], 16)
                    for participant in (PEER, EXECUTOR):
                        delta = amount * (int(dest == participant) - int(source == participant))
                        if delta:
                            key = participant + '/' + addr
                            flows[key] = flows.get(key, 0) + delta
                            timeline.append([pos, 'transfer', participant, addr, delta])
            if event is None or not swaps or not flash:
                raise ValueError('route_not_confirmed')
            parent = block - 1
            debt_token = call(MARKET, 'underlying()', ['address'], parent)[0].lower()
            coll_token = call(COLL, 'underlying()', ['address'], parent)[0].lower()
            controller = call(MARKET, 'comptroller()', ['address'], parent)[0].lower()
            other = call(COLL, 'comptroller()', ['address'], parent)[0].lower()
            token0 = call(POOL, 'token0()', ['address'], parent)[0].lower()
            token1 = call(POOL, 'token1()', ['address'], parent)[0].lower()
            if debt_token != WETH or coll_token != EURC or controller != other or {token0, token1} != {EURC, WETH}:
                raise ValueError('asset_or_controller_mismatch')
            decimals = [call(t, 'decimals()', ['uint8'], parent)[0] for t in (EURC, WETH)]
            if decimals != [6, 18]:
                raise ValueError('decimals_mismatch')
            direction = 0 if token0 == EURC else 1
            sold = sum(pair[direction] for pair in swaps)
            bought = -sum(pair[1 - direction] for pair in swaps)
            if sold <= 0 or bought <= 0:
                raise ValueError('unwind_direction')
            gas_paid = int(receipt['gasUsed'], 16) * int(receipt['effectiveGasPrice'], 16)
            l1fee = receipt.get('l1Fee')
            cache[txid] = {'controller': controller, 'event': event, 'swaps': swaps, 'sold_eurc_raw': sold, 'bought_weth_raw': bought, 'gross_weth_raw': bought - expected, 'gas_wei': gas_paid, 'l1_fee_wei': int(l1fee, 16) if l1fee is not None else None, 'flows': flows, 'timeline': timeline[:32], 'tx_index': int(receipt['transactionIndex'], 16)}
        evidence = cache[txid]
        latest['receipt'] = evidence
        controller = evidence['controller']
        latest['controller'] = controller
        latest['calldata'] = {'target': controller, 'function': 'getAccountLiquidity(address)', 'data': calldata('getAccountLiquidity(address)', ['address'], [BORROWER]), 'purpose': 'historical_health_only'}
        histories = state.setdefault('health_samples', {})
        samples = histories.setdefault(txid, {})
        for offset in (1, 151, 301, 601, 1201):
            key = str(offset)
            if key in samples:
                continue
            if calls >= 20 or deadline - time.monotonic() < 5:
                break
            at = block - offset
            code, liquidity, shortfall = call(controller, 'getAccountLiquidity(address)', ['uint256', 'uint256', 'uint256'], at, ['address'], [BORROWER])
            if code != 0:
                raise ValueError('liquidity_code_' + str(code))
            header = rpc('eth_getBlockByNumber', [hex(at), False])
            samples[key] = {'block': at, 'timestamp': int(header['timestamp'], 16), 'liquidity': liquidity, 'shortfall': shortfall}
        latest['health_samples'] = samples
        if '1' in samples:
            parent = block - 1
            detail = state.setdefault('seize_checks', {})
            if txid not in detail and calls <= 20:
                code, seize = call(controller, 'liquidateCalculateSeizeTokens(address,address,uint256)', ['uint256', 'uint256'], parent, ['address', 'address', 'uint256'], [MARKET, COLL, expected])
                if code != 0:
                    raise ValueError('seize_code_' + str(code))
                debt = call(MARKET, 'borrowBalanceStored(address)', ['uint256'], parent, ['address'], [BORROWER])[0]
                balance = call(COLL, 'balanceOf(address)', ['uint256'], parent, ['address'], [BORROWER])[0]
                close = call(controller, 'closeFactorMantissa()', ['uint256'], parent)[0]
                detail[txid] = {'seize_estimate': seize, 'seize_actual': evidence['event']['seized'], 'borrow_stored': debt, 'collateral_balance': balance, 'close_factor': close, 'repay_within_stored_limit': expected <= debt * close // 10**18, 'collateral_sufficient': balance >= seize}
            latest['seize_check'] = detail.get(txid)
            earlier = [v for v in samples.values() if v['shortfall'] > 0 and samples['1']['timestamp'] - v['timestamp'] >= 300]
            latest['shortfall_observed_300s_apart'] = bool(earlier and samples['1']['shortfall'] > 0)
            latest['sampled_span_sec'] = max([samples['1']['timestamp'] - v['timestamp'] for v in earlier] or [0])
        if len(samples) == 5 and txid in state.get('seize_checks', {}):
            head = int(rpc('eth_blockNumber', []), 16)
            code, liquidity, shortfall = call(controller, 'getAccountLiquidity(address)', ['uint256', 'uint256', 'uint256'], head, ['address'], [BORROWER])
            if code != 0:
                raise ValueError('current_liquidity_code_' + str(code))
            latest['current'] = {'block': head, 'liquidity': liquidity, 'shortfall': shortfall, 'observed_at': int(time.time())}
            if shortfall > 0:
                state.setdefault('first_seen', {'block': head, 'time': int(time.time())})
                latest['first_seen'] = state['first_seen']
            else:
                state.pop('first_seen', None)
        latest['verified_receipts'] = len(cache)
        latest['historical_cases_complete'] = sum(1 for k, v in histories.items() if len(v) == 5 and k in state.get('seize_checks', {}))
        latest['status'] = 'historical_observation'
    except Exception as exc:
        result['errors'] = 1
        latest['status'] = 'research_incomplete'
        latest['error'] = str(exc)[:180]
    latest['rpc_calls'] = calls
    latest['elapsed_sec'] = round(time.monotonic() - started, 3)
    return result
