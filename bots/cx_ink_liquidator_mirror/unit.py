import time
import requests
import eth_abi
from Crypto.Hash import keccak

INTERVAL_SEC = 300
ENABLED = True
NAME = 'cx_ink_liquidator_mirror'
URL = 'http://127.0.0.1:8545/paper/ink'
HEADERS = {'X-QD-Caller': NAME}
PEERS = {'0x4876a53186fb0745ccdef2fbd167aa68ed518d68', '0xfb97de521c8adcab7dcf03185c9ac418532cad65'}
WETH = '0x4200000000000000000000000000000000000006'
GPO = '0x420000000000000000000000000000000000000f'
ZERO = '0x' + '00' * 20
PAPER = '0x000000000000000000000000000000000000c071'
LIMIT = 300.0


def digest(s):
    h = keccak.new(digest_bits=256)
    h.update(s.encode())
    return h.digest()


def topic(s):
    return '0x' + digest(s).hex()


LIQ = topic('LiquidationCall(address,address,address,uint256,uint256,address,bool)')
BORROW = topic('Borrow(address,address,address,uint256,uint8,uint256,uint16)')
SWAP = topic('Swap(address,address,int256,int256,uint160,uint128,int24)')
TRANSFER = topic('Transfer(address,address,uint256)')


def addr(s):
    return '0x' + s[-40:].lower()


def unpack(types, data):
    return eth_abi.decode(types, bytes.fromhex(data[2:]))


def payload(sig, types=(), values=()):
    return '0x' + (digest(sig)[:4] + eth_abi.encode(types, values)).hex()


def number(v):
    return int(v, 16)


class Budget(Exception):
    pass


class Relay:
    def __init__(self):
        self.until = time.monotonic() + 48
        self.calls = 0
        self.session = requests.Session()
        self.session.trust_env = False

    def check(self):
        left = self.until - time.monotonic()
        if left < 2 or self.calls >= 65:
            raise Budget()
        return min(3.0, left - 0.5)

    def rpc(self, method, params):
        timeout = self.check()
        self.calls += 1
        r = self.session.post(URL, headers=HEADERS, json={'jsonrpc': '2.0', 'id': self.calls, 'method': method, 'params': params}, timeout=(0.5, timeout), allow_redirects=False)
        r.raise_for_status()
        j = r.json()
        if 'error' in j:
            err = j['error']   # 12-18 paper-judge：中継が文字列で返すと .get で落ち、本当の理由が消えていた
            raise ValueError(str(err.get('message', 'rpc error') if isinstance(err, dict) else err)[:140])
        if j.get('result') is None:
            raise ValueError('empty rpc result')
        return j['result']

    def call(self, to, sig, inputs=(), args=(), outputs=('uint256',), block='latest'):
        data = payload(sig, inputs, args)
        return unpack(outputs, self.rpc('eth_call', [{'to': to, 'data': data}, block]))

    def logs(self, start, end, topics, pool=None):
        f = {'fromBlock': hex(start), 'toBlock': hex(end), 'topics': topics}
        if pool:
            f['address'] = pool
        return self.rpc('eth_getLogs', [f])

    def price(self):
        timeout = self.check()
        j = self.session.get('https://coins.llama.fi/prices/current/coingecko:ethereum', timeout=(1.5, timeout), allow_redirects=False).json()
        c = j['coins']['coingecko:ethereum']
        p = float(c['price'])
        if not 1 < p < 1000000 or abs(time.time() - int(c['timestamp'])) > 1800:
            raise ValueError('stale ETH price')
        return p


def health(r, pool, user, block):
    x = r.call(pool, 'getUserAccountData(address)', ['address'], [user], ['uint256'] * 6, block)
    return x[0], x[1], x[5]


def parse_liq(log):
    t = log['topics']
    if len(t) != 4 or t[0].lower() != LIQ or log.get('removed'):
        return None
    amount, seized, who, atoken = unpack(['uint256', 'uint256', 'address', 'bool'], log['data'])
    return {'pool': log['address'].lower(), 'collateral': addr(t[1]), 'debt': addr(t[2]), 'user': addr(t[3]), 'amount': amount, 'seized': seized, 'peer': who.lower(), 'atoken': atoken, 'block': number(log['blockNumber']), 'index': number(log['transactionIndex']), 'tx': log['transactionHash'].lower()}


def route(r, e):
    receipt = r.rpc('eth_getTransactionReceipt', [e['tx']])
    if number(receipt['status']) != 1:
        return None
    swaps = [x for x in receipt['logs'] if x['topics'] and x['topics'][0].lower() == SWAP]
    if len(swaps) != 1 or e['atoken']:
        return None
    x = swaps[0]
    pair = x['address'].lower()
    block = hex(e['block'])
    a = r.call(pair, 'token0()', outputs=['address'], block=block)[0].lower()
    b = r.call(pair, 'token1()', outputs=['address'], block=block)[0].lower()
    d0, d1, _, _, _ = unpack(['int256', 'int256', 'uint160', 'uint128', 'int24'], x['data'])
    if a == e['collateral'] and b == e['debt'] and d0 > 0 > d1:
        amount_in, amount_out, direction = d0, -d1, True
    elif b == e['collateral'] and a == e['debt'] and d1 > 0 > d0:
        amount_in, amount_out, direction = d1, -d0, False
    else:
        return None
    if amount_in != e['seized'] or amount_out <= e['amount']:
        return None
    transfers = [x for x in receipt['logs'] if len(x['topics']) == 3 and x['topics'][0].lower() == TRANSFER]
    paid = any(x['address'].lower() == e['collateral'] and addr(x['topics'][1]) == e['peer'] and addr(x['topics'][2]) == pair and number(x['data']) == amount_in for x in transfers)
    received = any(x['address'].lower() == e['debt'] and addr(x['topics'][1]) == pair and addr(x['topics'][2]) == e['peer'] and number(x['data']) == amount_out for x in transfers)
    if not paid or not received:
        return None
    return {'pair': pair, 'zero_for_one': direction, 'amount_in': amount_in, 'amount_out': amount_out}


# Constructor-only paper transaction. A child contract handles the V3 callback.
# All addresses are embedded from the verified receipt. No state overrides.
class Asm:
    def __init__(self):
        self.b = bytearray()
        self.labels = {}
        self.refs = []

    def op(self, *ops):
        self.b.extend(ops)

    def push(self, n):
        if isinstance(n, str):
            n = int(n, 16)
        raw = n.to_bytes(max(1, (n.bit_length() + 7) // 8), 'big')
        self.op(0x5f + len(raw))
        self.b.extend(raw)

    def ref(self, name):
        self.op(0x61)
        self.refs.append((len(self.b), name))
        self.op(0, 0)

    def label(self, name):
        self.labels[name] = len(self.b)
        self.op(0x5b)

    def require(self):
        self.op(0x15)
        self.ref('fail')
        self.op(0x57)

    def store(self, offset, value):
        self.push(value)
        self.push(offset)
        self.op(0x52)

    def selector(self, sig):
        self.store(0, int.from_bytes(digest(sig)[:4], 'big') << 224)

    def invoke(self, destination, size, out=0, value=False):
        self.push(out)
        self.push(512)
        self.push(size)
        self.push(0)
        if value:
            self.op(0x34)
        else:
            self.push(0)
        self.push(destination)
        self.op(0x5a, 0xf1)
        self.require()
        if out:
            self.push(out)
            self.op(0x3d, 0x10, 0x15)
            self.require()

    def balance(self, token):
        self.selector('balanceOf(address)')
        self.op(0x30)
        self.push(4)
        self.op(0x52)
        self.invoke(token, 36, 32)
        self.push(512)
        self.op(0x51)

    def finish(self):
        self.label('fail')
        self.push(0)
        self.push(0)
        self.op(0xfd)
        for i, name in self.refs:
            self.b[i:i + 2] = self.labels[name].to_bytes(2, 'big')
        return bytes(self.b)


def constructor(e, user, minimum):
    a = Asm()
    pair = e['route']['pair']
    coll = e['collateral']
    amount = e['amount']
    direction = e['route']['zero_for_one']
    # Only the observed pool can request callback payment.
    a.op(0x33)
    a.push(pair)
    a.op(0x14)
    a.ref('callback')
    a.op(0x57)
    a.op(0x34)
    a.push(amount)
    a.op(0x14)
    a.require()
    a.selector('deposit()')
    a.invoke(WETH, 4, value=True)
    a.selector('approve(address,uint256)')
    a.store(4, e['pool'])
    a.store(36, amount)
    a.invoke(WETH, 68, 32)
    a.push(512)
    a.op(0x51)
    a.require()
    a.selector('liquidationCall(address,address,address,uint256,bool)')
    for i, v in enumerate([coll, WETH, user, amount, 0]):
        a.store(4 + 32 * i, v)
    a.invoke(e['pool'], 164)
    a.balance(coll)
    a.op(0x80)
    a.require()
    a.push(0)
    a.op(0x55)
    a.selector('swap(address,bool,int256,uint160,bytes)')
    a.op(0x30)
    a.push(4)
    a.op(0x52)
    a.store(36, int(direction))
    a.push(0)
    a.op(0x54)
    a.push(68)
    a.op(0x52)
    a.store(100, 4295128740 if direction else 1461446703485210103287273052203988822378723970341)
    a.store(132, 160)
    a.store(164, 0)
    a.invoke(pair, 196, 64)
    a.push(0)
    a.op(0x54, 0x15)
    a.require()
    a.balance(coll)
    a.op(0x15)
    a.require()
    a.balance(WETH)
    a.push(576)
    a.op(0x52)
    a.push(amount + minimum)
    a.push(576)
    a.op(0x51, 0x10, 0x15)
    a.require()
    a.selector('transfer(address,uint256)')
    a.op(0x32)
    a.push(4)
    a.op(0x52)
    a.push(576)
    a.op(0x51)
    a.push(36)
    a.op(0x52)
    a.invoke(WETH, 68, 32)
    a.push(512)
    a.op(0x51)
    a.require()
    a.push(32)
    a.push(576)
    a.op(0xf3)
    a.label('callback')
    a.push(0)
    a.op(0x35)
    a.push(224)
    a.op(0x1c)
    a.push(int.from_bytes(digest('uniswapV3SwapCallback(int256,int256,bytes)')[:4], 'big'))
    a.op(0x14)
    a.require()
    a.push(0)
    a.op(0x54, 0x80)
    a.require()
    a.push(4 if direction else 36)
    a.op(0x35, 0x14)
    a.require()
    a.selector('transfer(address,uint256)')
    a.store(4, pair)
    a.push(0)
    a.op(0x54)
    a.push(36)
    a.op(0x52)
    a.push(0)
    a.push(0)
    a.op(0x55)
    a.invoke(coll, 68, 32)
    a.push(512)
    a.op(0x51)
    a.require()
    a.op(0x00)
    runtime = a.finish()
    # Child init code copies and returns its runtime.
    n = len(runtime).to_bytes(2, 'big')
    child = b'\x61' + n + b'\x60\x0e\x60\x00\x39\x61' + n + b'\x60\x00\xf3' + runtime
    # Prefix above occupies 14 bytes only with one padding byte.
    child = child[:13] + b'\x00' + child[13:]
    p = Asm()
    p.push(len(child))
    p.ref('child')
    p.push(0)
    p.op(0x39)
    p.push(len(child))
    p.push(0)
    p.push(0)
    p.op(0xf0, 0x80)
    p.require()
    p.push(4096)
    p.op(0x52)
    p.push(32)
    p.push(0)
    p.push(0)
    p.push(0)
    p.op(0x34)
    p.push(4096)
    p.op(0x51, 0x5a, 0xf1)
    p.require()
    p.op(0x3d)
    p.push(32)
    p.op(0x14)
    p.require()
    p.push(32)
    p.push(0)
    p.op(0xf3)
    p.labels['child'] = len(p.b) + 6
    prefix = p.finish()
    if len(prefix) != p.labels['child']:
        raise ValueError('constructor offset')
    return '0x' + (prefix + child).hex()


def simulate(r, e, user, block, price, gas_price):
    minimum = max(1, int(0.01 * 1e18 / price))
    data = constructor(e, user, minimum)
    tx = {'from': PAPER, 'data': data, 'value': hex(e['amount']), 'gas': hex(2000000), 'gasPrice': hex(gas_price)}
    summary = {'type': 'contract_creation', 'from': PAPER, 'pool': e['pool'], 'function': 'liquidationCall(address,address,address,uint256,bool)', 'selector': '0x' + digest('liquidationCall(address,address,address,uint256,bool)')[:4].hex(), 'borrower': user, 'collateral': e['collateral'], 'debt': WETH, 'repay_raw': e['amount'], 'swap_pool': e['route']['pair'], 'min_gain_wei': minimum, 'bytes': (len(data) - 2) // 2, 'initcode_hash': '0x' + keccak.new(digest_bits=256, data=bytes.fromhex(data[2:])).hexdigest()}
    out = {'sim_ok': False, 'sim_net_usd': None, 'calldata': summary, 'block': number(block), 'detected_at': int(time.time()), 'race': 'unknown', 'source_tx': e['tx']}
    try:
        raw = r.rpc('eth_call', [tx, block])
        if len(raw) != 66:
            raise ValueError('bad simulation return')
        got = number(raw)
        if got < e['amount'] + minimum:
            raise ValueError('insufficient return')
        gas = number(r.rpc('eth_estimateGas', [tx, block]))
        if gas > 2000000:
            raise ValueError('gas limit')
        l1 = r.call(GPO, 'getL1FeeUpperBound(uint256)', ['uint256'], [summary['bytes'] + 128], block=block)[0]
        cost = gas * gas_price + l1
        net = (got - e['amount'] - cost) * price / 1e18
        out.update(sim_ok=True, sim_net_usd=round(net, 8), gas=gas, gas_price_wei=gas_price, l1_fee_upper_wei=l1, received_wei=got)
    except Budget:
        raise
    except Exception as exc:
        out['reason'] = str(exc)[:160]
    return out


def step(state: dict) -> dict:
    r = Relay()
    report = {'opportunities': 0, 'est_net_usd': 0.0, 'positive': 0, 'errors': 0, 'sim_ok': False, 'sim_net_usd': None, 'calldata': None, 'simulations': [], 'won_race': 0, 'lost_race': 0, 'unknown': 0, 'matched': 0, 'peer_logs': 0, 'unsupported_route': 0, 'unsupported_debt': 0, 'budget_stop': False}
    templates = state.setdefault('templates', [])
    watch = state.setdefault('watch', {})
    pending = state.setdefault('pending', {})
    done = state.setdefault('done', {})
    try:
        head = number(r.rpc('eth_blockNumber', []))
        end = head - 3
        report['head'] = head
        # Scan fresh blocks every run and backfill independent historical windows.
        cursor = state.get('cursor', end - 999)
        lo = max(0, cursor + 1)
        hi = min(end, lo + 999)
        windows = []
        if lo <= hi:
            windows.append((lo, hi, 'cursor'))
        back = state.get('back', end - 999)
        if back > end - 86400 and back > 0:
            windows.append((max(0, back - 999), back, 'back'))
        events = []
        for first, last, key in windows:
            logs = r.logs(first, last, [LIQ])
            state[key] = last if key == 'cursor' else first - 1
            for log in logs:
                e = parse_liq(log)
                if not e:
                    continue
                ident = e['pool'] + ':' + e['user'] + ':' + e['collateral'] + ':' + e['debt']
                if ident in pending and e['block'] >= pending[ident]['block']:
                    prev = pending.pop(ident)
                    result = 'won_race' if prev['ok'] and e['block'] > prev['block'] + 1 else 'lost_race'
                    report[result] += 1
                    report.setdefault('races', []).append({'result': result, 'detected_at': prev['time'], 'detected_block': prev['block'], 'actual_block': e['block'], 'actual_index': e['index'], 'tx': e['tx']})
                if e['peer'] in PEERS:
                    report['peer_logs'] += 1
                    events.append(e)
        queue = state.setdefault('queue', [])
        known = {x['tx'] for x in queue} | set(done)
        for e in events:
            if e['tx'] not in known:
                queue.append(e)
                known.add(e['tx'])
        queue[:] = queue[-64:]
        for _ in range(min(3, len(queue))):
            e = queue[0]
            if e['debt'] != WETH or e['collateral'] == WETH:
                report['unsupported_debt'] += 1
            else:
                route_data = route(r, e)
                if not route_data:
                    report['unsupported_route'] += 1
                else:
                    c, d, hf = health(r, e['pool'], e['user'], hex(e['block'] - 1))
                    if c and d and 0 < hf < 10**18:
                        e.update(route=route_data, hf=hf, collateral_base=c, debt_base=d)
                        templates.append(e)
                    else:
                        report['unobserved_pre_health'] = report.get('unobserved_pre_health', 0) + 1
            done[e['tx']] = e['block']
            queue.pop(0)
        templates[:] = [x for x in templates if x['block'] >= end - 172800][-24:]
        state['done'] = {k: v for k, v in done.items() if v >= end - 172800}
        report['templates'] = len(templates)
        report['evidence'] = [{'tx': x['tx'], 'peer': x['peer'], 'pool': x['pool'], 'hf_raw': x['hf'], 'collateral': x['collateral'], 'debt': x['debt'], 'amount': x['amount'], 'route': x['route']} for x in templates[-3:]]
        if templates:
            pos = state.get('rotation', 0) % len(templates)
            state['rotation'] = pos + 1
            e = templates[pos]
            pool = e['pool']
            borrow_cursor = state.setdefault('borrow_cursor', {})
            last = borrow_cursor.get(pool, end)
            if last < end - 86400:
                last = end
            first = max(0, last - 999)
            logs = r.logs(first, last, [BORROW, '0x' + WETH[2:].rjust(64, '0')], pool)
            borrow_cursor[pool] = first - 1
            for log in logs:
                t = log['topics']
                if len(t) >= 3 and not log.get('removed'):
                    u = addr(t[2])
                    if u != ZERO:
                        watch[pool + ':' + u] = number(log['blockNumber'])
            state['watch'] = watch = dict(sorted(watch.items(), key=lambda item: item[1], reverse=True)[:500])
            users = [k.split(':')[1] for k in watch if k.startswith(pool + ':')]
            report['watching'] = len(users)
            start = state.get('scan', 0) % max(1, len(users))
            selected = (users[start:] + users[:start])[:10]
            state['scan'] = start + len(selected)
            price = None
            gas_price = None
            block = hex(head)
            for user in selected:
                if user == e['user']:
                    continue
                c, d, hf = health(r, pool, user, block)
                if not c or not d or not 0 < hf < 10**18:
                    continue
                if abs(hf - e['hf']) > 10**16 or not e['debt_base'] <= 2 * d <= 4 * e['debt_base']:
                    continue
                provider = r.call(pool, 'ADDRESSES_PROVIDER()', outputs=['address'], block=block)[0]
                data_provider = r.call(provider, 'getPoolDataProvider()', outputs=['address'], block=block)[0]
                types = ['uint256'] * 7 + ['uint40', 'bool']
                coll = r.call(data_provider, 'getUserReserveData(address,address)', ['address', 'address'], [e['collateral'], user], types, block)
                debt = r.call(data_provider, 'getUserReserveData(address,address)', ['address', 'address'], [WETH, user], types, block)
                if not coll[8] or coll[0] < e['seized'] or debt[1] + debt[2] < e['amount']:
                    continue
                report['matched'] += 1
                if price is None:
                    price = r.price()
                    gas_price = number(r.rpc('eth_gasPrice', []))
                if e['amount'] * price / 1e18 > LIMIT:
                    report['over_cap'] = report.get('over_cap', 0) + 1
                    continue
                ident = pool + ':' + user + ':' + e['collateral'] + ':' + WETH
                if ident in pending and head - pending[ident]['block'] < 600:
                    continue
                sim = simulate(r, e, user, block, price, gas_price)
                report['simulations'].append(sim)
                report['opportunities'] += 1
                report['unknown'] += 1
                ok = sim['sim_ok'] and sim['sim_net_usd'] > 0.01
                if ident not in pending or (ok and not pending[ident]['ok']):
                    pending[ident] = {'block': head, 'time': sim['detected_at'], 'ok': ok}
                if ok:
                    report['positive'] += 1
                    report['est_net_usd'] += sim['sim_net_usd']
                if not sim['sim_ok']:
                    report['sim_failed'] = report.get('sim_failed', 0) + 1
                if len(report['simulations']) >= 2:
                    break
        state['pending'] = {k: v for k, v in pending.items() if head - v['block'] <= 86400}
    except Budget:
        report['budget_stop'] = True
    except Exception as exc:
        report['errors'] += 1
        report['error'] = str(exc)[:180]
    finally:
        r.session.close()
    if report['simulations']:
        best = max(report['simulations'], key=lambda x: x['sim_net_usd'] if x['sim_net_usd'] is not None else -1e30)
        for key in ['sim_ok', 'sim_net_usd', 'calldata']:
            report[key] = best[key]
    report['rpc_calls'] = r.calls
    report['est_net_usd'] = round(report['est_net_usd'], 8)
    report['pending'] = len(state.get('pending', {}))
    return report
