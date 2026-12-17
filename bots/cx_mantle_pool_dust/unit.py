import time
import requests
from eth_abi import encode, decode
from Crypto.Hash import keccak

INTERVAL_SEC = 600
ENABLED = True
NAME = 'cx_mantle_pool_dust'
URL = 'http://127.0.0.1:8545/paper/mantle'
POOL = '0xcfa5ae7c2ce8fadc6426c1ff872ca45378fb7cf3'
PEER = '0x9208b0dba0d1658c1aaa0ca88df8e7183ed5473d'
PROOFS = ['0x5f0798ab22ddaeb50c26b37d581d00df02d3eb4e5c6ae24fcca9dd033baa5c8f','0x6be4e3e756a42d93bbab5702f454c45006fc0a04f612672df9c36460b1c81bdf','0xbb83b996557bf18841d568c5307092e1d6a2b75a598a80e80f63036d67c5c921','0x8578bac4e7c440601a17909ee743a1cd2609ad407f72ec05e9359f0f8de1de15','0x6a1aa5faf129f030e25ed9fba5be0a9ca0ff94689aa40f04a69d8d64edce030f']
VIRTUAL = '0x0000000000000000000000000000000000ca771e'
ACTOR = '0x0000000000000000000000000000000000ca771f'


def digest(s):
    return keccak.new(digest_bits=256, data=s.encode()).digest()


def topic(s):
    return '0x' + digest(s).hex()


def data(sig, types=(), values=()):
    return '0x' + (digest(sig)[:4] + encode(list(types), list(values))).hex()


def raw(s):
    return bytes.fromhex(s[2:])


def addr(s):
    return '0x' + s[-40:].lower()


LIQ = topic('LiquidationCall(address,address,address,uint256,uint256,address,bool)')
BORROW = topic('Borrow(address,address,address,uint256,uint8,uint256,uint16)')
SWAP = topic('Swap(address,address,int256,int256,uint160,uint128,int24)')
FLASH = topic('FlashLoan(address,address,address,uint256,uint8,uint256,uint16)')


def step(state: dict) -> dict:
    end = time.monotonic() + 48
    result = {'opportunities': 0, 'est_net_usd': 0.0, 'positive': 0, 'errors': 0}
    latest = {'sim_ok': False, 'sim_net_usd': None, 'calldata': None, 'race': 'unknown', 'rpc': 0, 'checked': 0, 'unsupported': 0, 'observed_at': int(time.time())}
    result['latest'] = latest
    session = requests.Session()
    session.headers.update({'X-QD-Caller': NAME})

    def rpc(method, params):
        left = end - time.monotonic()
        if left < 1 or latest['rpc'] >= 44:
            raise TimeoutError('budget')
        latest['rpc'] += 1
        response = session.post(URL, json={'jsonrpc': '2.0', 'id': latest['rpc'], 'method': method, 'params': params}, timeout=min(3.5, left / 2), allow_redirects=False)
        response.raise_for_status()
        j = response.json()
        if not isinstance(j, dict) or j.get('error') or j.get('result') is None:
            raise ValueError(method + ' ' + str(j.get('error') if isinstance(j, dict) else 'invalid')[:140])
        return j['result']

    def call(to, sig, types=(), values=(), outputs=('uint256',), block=None):
        b = block or tag
        v = rpc('eth_call', [{'to': to, 'data': data(sig, types, values)}, b])
        return decode(list(outputs), raw(v))

    def account(user, block=None):
        return call(POOL, 'getUserAccountData(address)', ['address'], [user], ['uint256'] * 6, block)

    def observe(tx):
        r = rpc('eth_getTransactionReceipt', [tx])
        if int(r['status'], 16) != 1:
            return None
        logs = r['logs']
        found = []
        for e in logs:
            t = e.get('topics', [])
            if len(t) != 4 or t[0].lower() != LIQ or e['address'].lower() != POOL:
                continue
            amount, seized, who, atoken = decode(['uint256','uint256','address','bool'], raw(e['data']))
            if who.lower() == PEER and not atoken and amount and seized:
                found.append((addr(t[1]), addr(t[2]), addr(t[3]), amount, seized, int(e['logIndex'], 16)))
        if len(found) != 1:
            return None
        c, d, user, amount, seized, index = found[0]
        lender = False
        swaps = []
        for e in logs:
            t = e.get('topics', [])
            if not t:
                continue
            if t[0].lower() == FLASH and e['address'].lower() == POOL and len(t) == 4 and addr(t[1]) == PEER and addr(t[2]) == d:
                initiator, principal, mode, fee = decode(['address','uint256','uint8','uint256'], raw(e['data']))
                lender = initiator.lower() == PEER and principal == amount and mode == 0
            if t[0].lower() == SWAP and int(e['logIndex'], 16) > index:
                swaps.append(e)
        if not lender:
            return None
        venue = '0x' + '00' * 20
        if c != d:
            if len(swaps) != 1:
                return None
            e = swaps[0]
            venue = e['address'].lower()
            a = call(venue, 'token0()', outputs=['address'])[0].lower()
            b = call(venue, 'token1()', outputs=['address'])[0].lower()
            x, y, _, _, _ = decode(['int256','int256','uint160','uint128','int24'], raw(e['data']))
            if {a, b} != {c, d} or (x if a == c else y) <= 0 or (y if a == c else x) >= 0:
                return None
        elif swaps:
            return None
        prior = hex(int(r['blockNumber'], 16) - 1)
        h = account(user, prior)
        if not h[1] or not 0 < h[5] < 10**18:
            return None
        dc = call(d, 'decimals()')[0]
        cc = call(c, 'decimals()')[0]
        if max(dc, cc) > 36:
            return None
        return {'tx': tx, 'coll': c, 'debt': d, 'venue': venue, 'amount': amount, 'seized': seized, 'hf': h[5], 'base_debt': h[1], 'debt_decimals': dc, 'coll_decimals': cc, 'block': int(r['blockNumber'], 16)}

    try:
        head = int(rpc('eth_blockNumber', []), 16)
        tag = hex(head)
        latest['block'] = head
        profiles = state.setdefault('profiles', [])
        users = state.setdefault('users', [])
        cursor = state.get('cursor', max(0, head - 499))
        if cursor > head:
            cursor = max(0, head - 499)
        width = min(500, state.get('width', 250))
        pending = state.setdefault('pending', list(PROOFS))
        for _ in range(2):
            if cursor > head:
                break
            stop = min(head, cursor + width - 1)
            try:
                events = rpc('eth_getLogs', [{'address': POOL, 'fromBlock': hex(cursor), 'toBlock': hex(stop), 'topics': [[BORROW, LIQ]]}])
                if not isinstance(events, list):
                    raise ValueError('logs_shape')
            except ValueError:
                state['width'] = max(1, width // 2)
                raise
            for e in events:
                t = e.get('topics', [])
                if len(t) < 3 or e.get('removed'):
                    continue
                if t[0].lower() == BORROW:
                    u = addr(t[2])
                    pair = [u, addr(t[1])]
                    if pair not in users:
                        users.append(pair)
                elif t[0].lower() == LIQ and len(t) == 4:
                    _, _, who, _ = decode(['uint256','uint256','address','bool'], raw(e['data']))
                    if who.lower() == PEER and e['transactionHash'] not in pending:
                        pending.append(e['transactionHash'])
                    u = addr(t[3])
                    seen = state.setdefault('seen', {}).pop(u, None)
                    if seen:
                        actual = int(e['blockNumber'], 16)
                        latest['race'] = 'won_race' if seen['block'] + 1 < actual else ('lost_race' if seen['block'] >= actual else 'unknown')
                        latest['race_detail'] = {'detected': seen, 'taken_block': actual, 'taken_index': int(e['transactionIndex'], 16), 'tx': e['transactionHash']}
            cursor = stop + 1
            state['cursor'] = cursor
        del users[:-500]
        del pending[:-32]
        latest['scanned_to'] = cursor - 1
        latest['watching'] = len(users)
        for _ in range(min(2, len(pending))):
            tx = pending[0]
            try:
                p = observe(tx)
            except (ValueError, requests.RequestException) as exc:
                pending.append(pending.pop(0))
                result['errors'] += 1
                latest['profile_error'] = str(exc)[:160]
                break
            pending.pop(0)
            if p:
                profiles[:] = [old for old in profiles if old['tx'] != tx]
                profiles.append(p)
                del profiles[:-12]
            else:
                latest['unsupported'] += 1
        latest['profiles'] = len(profiles)
        if not profiles:
            latest['reason'] = 'no_verified_flash_and_route'
            return result
        runtime = state.get('runtime_code')
        deployed = state.get('deployed_address')
        if deployed and not runtime:
            runtime = rpc('eth_getCode', [deployed, tag])
        if not isinstance(runtime, str) or not runtime.startswith('0x') or len(runtime) < 100:
            latest['reason'] = 'compiled_runtime_unavailable'
            return result
        override = {VIRTUAL: {'code': runtime, 'state': {'0x' + '00' * 32: '0x' + ACTOR[2:].rjust(64, '0'), '0x' + '00' * 31 + '01': '0x' + POOL[2:].rjust(64, '0')}}}
        for _ in range(min(6, len(users))):
            if time.monotonic() > end - 8 or latest['rpc'] > 33:
                break
            u, debt = users.pop(0)
            users.append([u, debt])
            matches = [p for p in profiles if p['debt'] == debt]
            if not matches:
                continue
            latest['checked'] += 1
            h = account(u)
            if not h[1] or not 0 < h[5] < 10**18:
                continue
            p = min(matches, key=lambda x: abs(x['hf'] - h[5]))
            if abs(p['hf'] - h[5]) > 5 * 10**16 or h[1] > p['base_debt'] * 2 or h[1] * 2 < p['base_debt']:
                continue
            amount = min(p['amount'], p['amount'] * h[1] // p['base_debt'])
            if not amount:
                continue
            result['opportunities'] += 1
            latest['profile_tx'] = p['tx']
            latest['health_factor'] = h[5]
            latest['borrower'] = u
            latest['collateral'] = p['coll']
            latest['debt'] = debt
            latest['repay'] = amount
            latest['venue'] = p['venue']
            provider = call(POOL, 'ADDRESSES_PROVIDER()', outputs=['address'])[0]
            oracle = call(provider, 'getPriceOracle()', outputs=['address'])[0]
            unit = call(oracle, 'BASE_CURRENCY_UNIT()')[0]
            base = call(oracle, 'BASE_CURRENCY()', outputs=['address'])[0]
            if int(base, 16) != 0 or not unit:
                latest['reason'] = 'non_usd_oracle'
                continue
            price = call(oracle, 'getAssetPrice(address)', ['address'], [debt])[0]
            if not price:
                continue
            quote = requests.get('https://coins.llama.fi/prices/current/coingecko:mantle', timeout=3, allow_redirects=False).json()['coins']['coingecko:mantle']
            if abs(time.time() - quote['timestamp']) > 1800 or not 0 < float(quote['price']) < 10000:
                raise ValueError('native_price')
            native = float(quote['price'])
            gp = int(rpc('eth_gasPrice', []), 16)
            if gp <= 0:
                raise ValueError('gas_price')
            scale = 10 ** p['debt_decimals']
            sig = 'run(address,address,address,address,uint256,uint256,uint256)'
            types = ['address'] * 4 + ['uint256'] * 3
            deadline = int(time.time()) + 90
            args = [u, p['coll'], debt, p['venue'], amount, 1, deadline]
            tx = {'from': ACTOR, 'to': VIRTUAL, 'data': data(sig, types, args), 'gas': hex(1800000)}
            latest['calldata'] = {'selector': tx['data'][:10], 'bytes': (len(tx['data']) - 2) // 2, 'deadline': deadline}
            gas = int(rpc('eth_estimateGas', [tx, tag, override]), 16)
            if not 21000 <= gas <= 1800000:
                raise ValueError('gas_limit')
            cost = gas * gp * native / 10**18
            args[5] = int((cost + 0.01) * scale * unit / price) + 1
            tx['data'] = data(sig, types, args)
            latest['calldata'].update({'hash': '0x' + keccak.new(digest_bits=256, data=raw(tx['data'])).hexdigest(), 'min_profit': args[5]})
            out = rpc('eth_call', [tx, tag, override])
            profit = decode(['uint256'], raw(out))[0]
            gas = int(rpc('eth_estimateGas', [tx, tag, override]), 16)
            if not 21000 <= gas <= 1800000:
                raise ValueError('gas_limit')
            cost = gas * gp * native / 10**18
            net = profit * price / (scale * unit) - cost
            latest.update({'sim_ok': True, 'sim_net_usd': net, 'gas': gas, 'gas_price': gp, 'gas_usd': cost, 'gross_raw': profit})
            if net >= 0.01 and profit >= args[5] and args[5] * price / (scale * unit) >= cost and time.time() < deadline - 15:
                result.update({'est_net_usd': net, 'positive': 1, 'sim_positive_step': 1, 'intents': [{'chain': 'mantle', 'data': tx['data'], 'why': '同一市場・同一換金経路で清算と返済後の純益を確認'}]})
                state.setdefault('seen', {})[u] = {'block': head, 'time': int(time.time())}
                break
    except Exception as exc:
        result['errors'] += 1
        latest['last_error'] = str(exc)[:180]
    finally:
        session.close()
    return result
