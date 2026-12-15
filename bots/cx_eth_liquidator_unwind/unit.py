import time
import requests
from eth_abi import encode, decode
from Crypto.Hash import keccak

INTERVAL_SEC = 600
ENABLED = True
NAME = 'cx_eth_liquidator_unwind'
URL = 'http://127.0.0.1:8545/paper/ethereum'
POOL = '0x87870bca3f3fd6335c3f4ce8392d69350b4fa4e2'
PEER = '0x40da000e6bac35b9e9a05030f37a13870a6d9a51'
WETH = '0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2'
ROUTER = '0xe592427a0aece92de3edee1f18e0157c05861564'
FACTORY = '0x1f98431c8ad98523631ae4a59f267346ea31f984'
PAPER = '0x000000000000000000000000000000000000c0de'
GAS = 1100000


def digest(s):
    return keccak.new(digest_bits=256, data=s.encode()).digest()


def topic(s):
    return '0x' + digest(s).hex()


def abi(sig, types=(), values=()):
    return digest(sig)[:4] + encode(list(types), list(values))


def address(t):
    return '0x' + t[-40:].lower()


def indexed(a):
    return '0x' + a[2:].rjust(64, '0')


LIQ = topic('LiquidationCall(address,address,address,uint256,uint256,address,bool)')
BORROW = topic('Borrow(address,address,address,uint256,uint8,uint256,uint16)')
SWAP = topic('Swap(address,address,int256,int256,uint160,uint128,int24)')
TRANSFER = topic('Transfer(address,address,uint256)')


class Deadline(Exception):
    pass


class RpcError(Exception):
    pass


class Relay:
    def __init__(self):
        self.end = time.monotonic() + 48
        self.count = 0
        self.session = requests.Session()
        self.session.trust_env = False

    def rpc(self, method, params):
        left = self.end - time.monotonic()
        if left < 1 or self.count >= 65:
            raise Deadline()
        self.count += 1
        r = self.session.post(URL, headers={'X-QD-Caller': NAME}, json={'jsonrpc': '2.0', 'id': self.count, 'method': method, 'params': params}, timeout=(min(1, left / 3), min(3, left / 2)), allow_redirects=False)
        r.raise_for_status()
        j = r.json()
        if 'error' in j or j.get('result') is None:
            raise RpcError(str(j.get('error', 'empty result'))[:180])
        return j['result']

    def call(self, to, data, block):
        result = self.rpc('eth_call', [{'to': to, 'data': '0x' + data.hex()}, hex(block)])
        return bytes.fromhex(result[2:])

    def logs(self, start, end, topics):
        return self.rpc('eth_getLogs', [{'address': POOL, 'fromBlock': hex(max(0, start)), 'toBlock': hex(end), 'topics': topics}])


def account(r, borrower, block):
    raw = r.call(POOL, abi('getUserAccountData(address)', ['address'], [borrower]), block)
    return decode(['uint256'] * 6, raw)


def reserve(r, asset, block):
    raw = r.call(POOL, abi('getReserveData(address)', ['address'], [asset]), block)
    if len(raw) < 352:
        raise ValueError('short reserve')
    return '0x' + raw[8*32+12:9*32].hex(), '0x' + raw[10*32+12:11*32].hex()


def balance(r, token, owner, block):
    return decode(['uint256'], r.call(token, abi('balanceOf(address)', ['address'], [owner]), block))[0]


def price(r, block):
    provider = decode(['address'], r.call(POOL, abi('ADDRESSES_PROVIDER()'), block))[0]
    oracle = decode(['address'], r.call(provider, abi('getPriceOracle()'), block))[0]
    v = decode(['uint256'], r.call(oracle, abi('getAssetPrice(address)', ['address'], [WETH]), block))[0]
    base = decode(['uint256'], r.call(oracle, abi('BASE_CURRENCY_UNIT()'), block))[0]
    p = v / base
    if not 1 < p < 1000000:
        raise ValueError('invalid ETH price')
    return p


def evidence(r, log):
    debt, seized, who, receipt_token = decode(['uint256', 'uint256', 'address', 'bool'], bytes.fromhex(log['data'][2:]))
    if who.lower() != PEER or receipt_token or debt <= 0 or seized <= 0:
        return None
    coll, loan, user = [address(t) for t in log['topics'][1:4]]
    if loan != WETH or coll == WETH:
        return None
    block = int(log['blockNumber'], 16)
    receipt = r.rpc('eth_getTransactionReceipt', [log['transactionHash']])
    if int(receipt['status'], 16) != 1 or receipt['blockHash'] != log['blockHash']:
        return None
    logs = receipt['logs']
    if sum(1 for x in logs if x['address'].lower() == POOL and x['topics'] and x['topics'][0].lower() == LIQ) != 1:
        return None
    swaps = [x for x in logs if x['topics'] and x['topics'][0].lower() == SWAP]
    if len(swaps) != 1:
        return None
    swap = swaps[0]
    venue = swap['address'].lower()
    a0, a1 = decode(['int256', 'int256'], bytes.fromhex(swap['data'][2:])[:64])
    sold, bought = (a0, -a1) if int(coll, 16) < int(WETH, 16) else (a1, -a0)
    if sold != seized or bought <= debt:
        return None
    transfers = [x for x in logs if len(x['topics']) == 3 and x['topics'][0].lower() == TRANSFER]
    if not any(x['address'].lower() == coll and address(x['topics'][1]) == PEER and address(x['topics'][2]) == venue and int(x['data'], 16) == sold for x in transfers):
        return None
    if not any(x['address'].lower() == WETH and address(x['topics'][1]) == venue and address(x['topics'][2]) == PEER and int(x['data'], 16) == bought for x in transfers):
        return None
    fee = decode(['uint24'], r.call(venue, abi('fee()'), block))[0]
    canonical = decode(['address'], r.call(FACTORY, abi('getPool(address,address,uint24)', ['address', 'address', 'uint24'], [coll, WETH, fee]), block))[0]
    if canonical.lower() != venue:
        return None
    before = account(r, user, block - 1)
    if not 0 < before[5] < 10**18:
        return None
    atoken, _ = reserve(r, coll, block - 1)
    _, dtoken = reserve(r, WETH, block - 1)
    prior_debt = balance(r, dtoken, user, block - 1)
    prior_coll = balance(r, atoken, user, block - 1)
    if not prior_debt or not prior_coll or debt > prior_debt * 101 // 100:
        return None
    gas_paid = int(receipt['gasUsed'], 16) * int(receipt['effectiveGasPrice'], 16)
    if bought - debt <= gas_paid:
        return None
    return {'tx': log['transactionHash'], 'block': block, 'index': int(log['transactionIndex'], 16), 'user': user, 'coll': coll, 'loan': loan, 'repaid': debt, 'seized': seized, 'prior_debt': prior_debt, 'prior_coll': prior_coll, 'hf': before[5], 'fee': fee, 'venue': venue, 'peer_swap_out': bought, 'peer_gas_wei': gas_paid, 'atoken': atoken, 'dtoken': dtoken}


def push(n):
    if n < 0 or n >= 2**256:
        raise ValueError('push range')
    b = n.to_bytes(max(1, (n.bit_length()+7)//8), 'big')
    return bytes([95+len(b)]) + b


def constructor(coll, user, amount, fee, expiry, minimum):
    code = bytearray()
    fixes = []
    def emit(b):
        code.extend(b)
    def check():
        emit(b'\x15\x61')
        fixes.append(len(code))
        emit(b'\x00\x00\x57')
    def store(offset, value):
        emit(push(value) + push(offset) + b'\x52')
    def load_data(data):
        for i in range(0, len(data), 32):
            store(i, int.from_bytes(data[i:i+32].ljust(32, b'\x00'), 'big'))
    def execute(target, data, value=0, dynamic=None, result=False, boolean=False):
        load_data(data)
        if dynamic is not None:
            emit(dynamic[1] + push(dynamic[0]) + b'\x52')
        store(512, 0)
        emit(push(32) + push(512) + push(len(data)) + push(0) + push(value) + push(int(target, 16)) + b'\x5a\xf1')
        check()
        if result or boolean:
            emit(b'\x3d' + push(32) + b'\x14')
            check()
        if boolean:
            emit(push(512) + b'\x51' + push(1) + b'\x14')
            check()
    execute(WETH, abi('deposit()'), value=amount)
    execute(WETH, abi('approve(address,uint256)', ['address', 'uint256'], [POOL, amount]), boolean=True)
    execute(POOL, abi('liquidationCall(address,address,address,uint256,bool)', ['address', 'address', 'address', 'uint256', 'bool'], [coll, WETH, user, amount, False]))
    execute(coll, abi('balanceOf(address)', ['address'], [PAPER]), dynamic=(4, b'\x30'), result=True)
    emit(push(512) + b'\x51' + push(576) + b'\x52')
    execute(coll, abi('approve(address,uint256)', ['address', 'uint256'], [ROUTER, 0]), dynamic=(36, push(576) + b'\x51'), boolean=True)
    swap = abi('exactInputSingle((address,address,uint24,address,uint256,uint256,uint256,uint160))', ['(address,address,uint24,address,uint256,uint256,uint256,uint160)'], [(coll, WETH, fee, PAPER, expiry, 0, minimum, 0)])
    load_data(swap)
    emit(b'\x30' + push(100) + b'\x52')
    emit(push(576) + b'\x51' + push(164) + b'\x52')
    emit(push(32) + push(512) + push(len(swap)) + push(0) + push(0) + push(int(ROUTER, 16)) + b'\x5a\xf1')
    check()
    execute(WETH, abi('balanceOf(address)', ['address'], [PAPER]), dynamic=(4, b'\x30'), result=True)
    emit(push(512) + b'\x51' + push(608) + b'\x52')
    emit(push(minimum) + push(608) + b'\x51\x10\x15')
    check()
    transfer = abi('transfer(address,uint256)', ['address', 'uint256'], [PAPER, 0])
    load_data(transfer)
    emit(b'\x33' + push(4) + b'\x52')
    emit(push(608) + b'\x51' + push(36) + b'\x52')
    store(512, 0)
    emit(push(32) + push(512) + push(len(transfer)) + push(0) + push(0) + push(int(WETH,16)) + b'\x5a\xf1')
    check()
    emit(push(512) + b'\x51' + push(1) + b'\x14')
    check()
    emit(push(32) + push(608) + b'\xf3')
    fail = len(code)
    emit(b'\x5b' + push(0) + push(0) + b'\xfd')
    for offset in fixes:
        code[offset:offset+2] = fail.to_bytes(2, 'big')
    return bytes(code)


def simulate(r, e, user, amount, head, timestamp, gas_price, eth_usd):
    gas_cost = GAS * gas_price
    minimum = amount + gas_cost + int(0.01 * 10**18 / eth_usd) + 1
    data = constructor(e['coll'], user, amount, e['fee'], timestamp + 180, minimum)
    tx = {'from': PAPER, 'value': hex(amount), 'gas': hex(GAS), 'gasPrice': hex(gas_price), 'data': '0x' + data.hex()}
    row = {'borrower': user, 'block': head, 'detected_at': int(time.time()), 'race': 'unknown', 'sim_ok': False, 'sim_net_usd': None, 'calldata': {'kind': 'CREATE', 'bytes': len(data), 'keccak': '0x' + keccak.new(digest_bits=256, data=data).hexdigest(), 'pool': POOL, 'function': 'liquidationCall', 'collateral': e['coll'], 'debt': WETH, 'repay_wei': amount, 'swap': [e['coll'], e['fee'], WETH], 'min_out_wei': minimum, 'gas_limit': GAS, 'gas_price': gas_price, 'deadline': timestamp + 180}}
    try:
        override = {PAPER: {'balance': hex(amount + gas_cost + 1)}}
        raw = r.rpc('eth_call', [tx, hex(head), override])
        if len(raw) != 66:
            raise ValueError('unexpected constructor output')
        received = int(raw, 16)
        if received < minimum:
            raise ValueError('profit floor')
        row['sim_ok'] = True
        row['sim_net_usd'] = round((received - amount - gas_cost) * eth_usd / 10**18, 8)
        row['received_wei'] = received
    except RpcError as exc:
        row['failure'] = str(exc)[:160]
        row['reverted'] = 'revert' in str(exc).lower()
    return row


def step(state: dict) -> dict:
    r = Relay()
    latest = {'market': 'aave_ethereum', 'peer': PEER, 'sim_ok': False, 'sim_net_usd': None, 'calldata': None, 'attempts': [], 'races': [], 'evidence_checked': 0, 'borrowers_checked': 0, 'paper_balance_override': True}
    out = {'opportunities': 0, 'est_net_usd': 0.0, 'positive': 0, 'errors': 0, 'latest': latest}
    try:
        block = r.rpc('eth_getBlockByNumber', ['latest', False])
        head = int(block['number'], 16)
        timestamp = int(block['timestamp'], 16)
        latest['head'] = head
        pending = state.setdefault('pending', {})
        end = head - 2
        start = max(end - 799, int(state.get('last', end - 400)) + 1)
        if start <= end:
            logs = r.logs(start, end, [LIQ])
            state['last'] = end
            for x in logs:
                user = address(x['topics'][3])
                key = user + ':' + address(x['topics'][1]) + ':' + address(x['topics'][2])
                if key in pending:
                    p = pending.pop(key)
                    taken = int(x['blockNumber'], 16)
                    latest['races'].append({'borrower': user, 'detected_at': p['time'], 'detected_block': p['block'], 'taken_block': taken, 'taken_index': int(x['transactionIndex'], 16), 'tx': x['transactionHash'], 'race': 'won_race' if p['ok'] and taken > p['block'] + 1 else ('lost_race' if taken <= p['block'] else 'unknown')})
            state['recent'] = (state.get('recent', []) + logs)[-80:]
        for key in list(pending):
            if head - pending[key]['block'] > 7200:
                del pending[key]
        e = state.get('evidence')
        if e and head - e['block'] > 7200:
            e = None
            state.pop('evidence', None)
        if not e:
            cursor = min(int(state.get('cursor', end)), end)
            if cursor < end - 7199:
                cursor = end
            lower = max(end - 7199, cursor - 799)
            historical = r.logs(lower, cursor, [LIQ, None, indexed(WETH)])
            state['cursor'] = lower - 1
            for x in reversed(historical):
                vals = decode(['uint256', 'uint256', 'address', 'bool'], bytes.fromhex(x['data'][2:]))
                if vals[2].lower() != PEER:
                    continue
                latest['evidence_checked'] += 1
                e = evidence(r, x)
                if e:
                    state['evidence'] = e
                    break
                if latest['evidence_checked'] >= 3:
                    break
        if not e:
            latest['status'] = 'no_verified_direct_unwind_in_window'
            return out
        latest['evidence'] = e
        watch = state.setdefault('watch', {})
        start = max(head - 799, int(state.get('borrow_last', head - 800)) + 1)
        if start <= head:
            borrow = r.logs(start, head, [BORROW, indexed(WETH)])
            for x in borrow:
                who = address(x['topics'][2])
                watch[who] = int(x['blockNumber'], 16)
            state['borrow_last'] = head
        for x in state.get('recent', []):
            if address(x['topics'][1]) == e['coll'] and address(x['topics'][2]) == WETH:
                watch[address(x['topics'][3])] = int(x['blockNumber'], 16)
        watch = dict(sorted(watch.items(), key=lambda x: x[1], reverse=True)[:240])
        state['watch'] = watch
        latest['watching'] = len(watch)
        if not watch:
            latest['status'] = 'no_borrowers'
            return out
        users = list(watch)
        offset = int(state.get('offset', 0)) % len(users)
        users = (users[offset:] + users[:offset])[:18]
        eth_usd = None
        for user in users:
            state['offset'] = (int(state.get('offset', 0)) + 1) % len(watch)
            info = account(r, user, head)
            latest['borrowers_checked'] += 1
            hf = info[5]
            if not 0 < hf < 10**18 or abs(hf - e['hf']) > 5 * 10**16:
                continue
            debt = balance(r, e['dtoken'], user, head)
            coll = balance(r, e['atoken'], user, head)
            if not debt or not coll:
                continue
            if eth_usd is None:
                eth_usd = price(r, head)
                gas_price = max(int(r.rpc('eth_gasPrice', []), 16), int(block.get('baseFeePerGas', '0x0'), 16) * 2 + 100000000)
            amount = min(debt, debt * e['repaid'] // e['prior_debt'])
            if amount <= 0 or amount * eth_usd / 10**18 > 300:
                continue
            if amount * e['seized'] > coll * e['repaid']:
                continue
            key = user + ':' + e['coll'] + ':' + WETH
            if key in pending and pending[key]['ok']:
                continue
            row = simulate(r, e, user, amount, head, timestamp, gas_price, eth_usd)
            row['hf'] = hf
            row['debt_wei'] = debt
            row['collateral_raw'] = coll
            latest['attempts'].append(row)
            out['opportunities'] += 1
            if row['sim_ok']:
                out['positive'] += 1
                out['est_net_usd'] = round(out['est_net_usd'] + row['sim_net_usd'], 8)
            elif not row.get('reverted'):
                out['errors'] += 1
            if key not in pending or row['sim_ok']:
                pending[key] = {'block': head, 'time': row['detected_at'], 'ok': row['sim_ok']}
            if len(latest['attempts']) >= 3:
                break
        latest['status'] = 'simulated' if latest['attempts'] else 'no_matching_position'
    except Deadline:
        latest['budget_exhausted'] = True
    except Exception as exc:
        out['errors'] += 1
        latest['error'] = type(exc).__name__ + ' ' + str(exc)[:180]
    finally:
        latest['rpc_calls'] = r.count
        if latest['attempts']:
            best = max(latest['attempts'], key=lambda x: x['sim_net_usd'] if x['sim_ok'] else -1)
            for key in ('sim_ok', 'sim_net_usd', 'calldata'):
                latest[key] = best[key]
        r.session.close()
    return out
