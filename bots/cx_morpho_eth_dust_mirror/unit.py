import time
import requests
from eth_abi import encode, decode
from Crypto.Hash import keccak

INTERVAL_SEC = 600
ENABLED = True
NAME = 'cx_morpho_eth_dust_mirror'
URL = 'http://127.0.0.1:8545/paper/ethereum'
M = '0xbbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb'
PEER = '0x0869aedc6d553d13af3d217b574e30901b075034'
FAKE = '0x00000000000000000000000000000000c0de7123'
OWNER = '0x00000000000000000000000000000000c0de7124'
ZERO = '0x' + '00' * 20
PARAM = '(address,address,address,address,uint256)'
ENTRY = 'run(' + PARAM + ',address,uint256,uint256,address,uint256)'


def digest(s):
    return keccak.new(digest_bits=256, data=s.encode()).digest()


def topic(s):
    return '0x' + digest(s).hex()


LIQ = topic('Liquidate(bytes32,address,address,uint256,uint256,uint256,uint256,uint256)')
BORROW = topic('Borrow(bytes32,address,address,address,uint256,uint256)')
SWAP = topic('Swap(address,address,int256,int256,uint160,uint128,int24)')


def pack(sig, types=(), values=()):
    return '0x' + (digest(sig)[:4] + encode(list(types), list(values))).hex()


def raw(s):
    return bytes.fromhex(s[2:])


def addr(t):
    return '0x' + t[-40:].lower()


def ceildiv(a, b):
    return (a + b - 1) // b


def step(state: dict) -> dict:
    end = time.monotonic() + 48
    latest = {'chain': 'ethereum', 'market': 'morpho_ethereum', 'sim_ok': False, 'sim_net_usd': None, 'calldata': None, 'race': 'unknown', 'rpc': 0, 'stage': 'head'}
    out = {'opportunities': 0, 'est_net_usd': 0.0, 'positive': 0, 'errors': 0, 'latest': latest}
    session = requests.Session()
    session.headers.update({'X-QD-Caller': NAME})

    def rpc(method, params):
        remaining = end - time.monotonic()
        if remaining < 1 or latest['rpc'] >= 42:
            raise TimeoutError('step_budget')
        latest['rpc'] += 1
        response = session.post(URL, json={'jsonrpc': '2.0', 'id': latest['rpc'], 'method': method, 'params': params}, timeout=min(3.5, remaining / 2), allow_redirects=False)
        response.raise_for_status()
        j = response.json()
        if not isinstance(j, dict) or 'result' not in j or j['result'] is None:
            raise ValueError(str(j.get('error', 'empty_result') if isinstance(j, dict) else 'bad_response')[:160])
        return j['result']

    def call(to, sig, types, values, returns, block):
        v = rpc('eth_call', [{'to': to, 'data': pack(sig, types, values)}, block])
        return decode(returns, raw(v))

    def logs(lo, hi, topics):
        if hi < lo or hi - lo >= 25:
            raise ValueError('log_range')
        rows = rpc('eth_getLogs', [{'address': M, 'fromBlock': hex(lo), 'toBlock': hex(hi), 'topics': topics}])
        if not isinstance(rows, list):
            raise ValueError('bad_logs')
        return [x for x in rows if isinstance(x, dict) and not x.get('removed') and x.get('address', '').lower() == M]

    def position(mid, user, block):
        return call(M, 'position(bytes32,address)', ['bytes32', 'address'], [raw(mid), user], ['uint256', 'uint128', 'uint128'], block)

    def totals(mid, block):
        return call(M, 'market(bytes32)', ['bytes32'], [raw(mid)], ['uint128'] * 6, block)

    def health(params, pos, market, block):
        price = call(params[2], 'price()', [], [], ['uint256'], block)[0]
        if not price or not pos[1]:
            return None
        debt = ceildiv(pos[1] * (market[2] + 1), market[3] + 1000000)
        limit = (pos[2] * price // 10**36) * params[4] // 10**18
        return debt, limit, limit * 10**18 // debt

    try:
        head = int(rpc('eth_blockNumber', []), 16)
        block = hex(head)
        latest['block'] = head
        latest['observed_at'] = int(time.time())
        if int(rpc('eth_chainId', []), 16) != 1:
            raise ValueError('chain_mismatch')
        if 'model' not in state:
            latest['stage'] = 'find_peer_liquidation'
            hi = min(head, int(state.get('peer_cursor', head)))
            if hi < head - 7200:
                hi = head
            for _ in range(12):
                lo = max(0, hi - 24)
                rows = logs(lo, hi, [LIQ, None, '0x' + PEER[2:].rjust(64, '0')])
                state['peer_cursor'] = lo - 1
                latest['searched_to'] = lo
                hi = lo - 1
                for row in reversed(rows):
                    ts = row['topics']
                    if len(ts) != 4 or addr(ts[2]) != PEER:
                        continue
                    mid = ts[1].lower()
                    user = addr(ts[3])
                    amount, shares, seized, bad_assets, bad_shares = decode(['uint256'] * 5, raw(row['data']))
                    if not amount or not shares or not seized or bad_assets or bad_shares:
                        continue
                    tx = row['transactionHash']
                    receipt = rpc('eth_getTransactionReceipt', [tx])
                    if int(receipt['status'], 16) != 1 or receipt['blockHash'].lower() != row['blockHash'].lower():
                        continue
                    prev = hex(int(row['blockNumber'], 16) - 1)
                    params = call(M, 'idToMarketParams(bytes32)', ['bytes32'], [raw(mid)], ['address'] * 4 + ['uint256'], block)
                    if keccak.new(digest_bits=256, data=encode([PARAM], [params])).digest() != raw(mid):
                        continue
                    swaps = [x for x in receipt['logs'] if x.get('topics') and x['topics'][0].lower() == SWAP]
                    liquidations = [x for x in receipt['logs'] if x.get('topics') and x['topics'][0].lower() == LIQ and x['address'].lower() == M]
                    if len(swaps) != 1 or len(liquidations) != 1:
                        latest['route_rejected'] = 'requires_single_v3_swap'
                        continue
                    swap = swaps[0]
                    pool = swap['address'].lower()
                    a = call(pool, 'token0()', [], [], ['address'], block)[0]
                    b = call(pool, 'token1()', [], [], ['address'], block)[0]
                    if {a, b} != {params[0], params[1]}:
                        continue
                    d0, d1, _, _, _ = decode(['int256', 'int256', 'uint160', 'uint128', 'int24'], raw(swap['data']))
                    paid, received = (d0, -d1) if a == params[1] else (d1, -d0)
                    if paid != seized or received <= amount:
                        continue
                    old = position(mid, user, prev)
                    check = health(params, old, totals(mid, prev), prev)
                    if not check or check[2] >= 10**18 or old[1] < shares:
                        latest['route_rejected'] = 'previous_block_not_liquidatable'
                        continue
                    decimals = call(params[0], 'decimals()', [], [], ['uint8'], block)[0]
                    coll_decimals = call(params[1], 'decimals()', [], [], ['uint8'], block)[0]
                    state['model'] = {'id': mid, 'params': list(params), 'pool': pool, 'tx': tx, 'borrower': user, 'block': int(row['blockNumber'], 16), 'repay': amount, 'shares': shares, 'old_shares': old[1], 'hf': check[2], 'decimals': decimals, 'coll_decimals': coll_decimals, 'swap_in': paid, 'swap_out': received}
                    state['watch'] = [user]
                    state['borrow_cursor'] = head
                    break
                if 'model' in state:
                    break
            if 'model' not in state:
                latest['stage'] = 'evidence_pending'
                return out
        model = state['model']
        mid = model['id']
        params = tuple(model['params'])
        latest.update({'market_id': mid, 'evidence_tx': model['tx'], 'peer_hf': model['hf'], 'pool': model['pool'], 'loan': params[0], 'collateral': params[1], 'peer_repay': model['repay']})
        latest['stage'] = 'borrowers'
        watch = state.setdefault('watch', [])
        scan_hi = min(head, state.get('borrow_cursor', head))
        if scan_hi < head - 50000:
            scan_hi = head
        for _ in range(4):
            lo = max(0, scan_hi - 24)
            for x in logs(lo, scan_hi, [BORROW, mid]):
                if len(x['topics']) == 4:
                    u = addr(x['topics'][2])
                    if u not in watch:
                        watch.append(u)
            state['borrow_cursor'] = lo - 1
            scan_hi = lo - 1
        recent = max(0, min(head, state.get('recent_cursor', head - 24)))
        for _ in range(3):
            if recent > head:
                break
            hi = min(head, recent + 24)
            for x in logs(recent, hi, [[BORROW, LIQ], mid]):
                if len(x['topics']) != 4:
                    continue
                if x['topics'][0].lower() == BORROW:
                    u = addr(x['topics'][2])
                    if u not in watch:
                        watch.append(u)
                else:
                    u = addr(x['topics'][3])
                    seen = state.get('detected', {}).pop(u, None)
                    taken = int(x['blockNumber'], 16)
                    latest['race'] = 'won_race' if seen and seen['block'] + 1 < taken else ('lost_race' if seen else 'unknown')
                    latest['taken'] = {'block': taken, 'index': int(x['transactionIndex'], 16), 'user': u, 'detected': seen, 'tx': x['transactionHash']}
            recent = hi + 1
            state['recent_cursor'] = recent
        state['watch'] = watch[-500:]
        watch = state['watch']
        latest['watching'] = len(watch)
        if not watch:
            return out
        market = totals(mid, block)
        latest['stage'] = 'health'
        for _ in range(min(6, len(watch))):
            if latest['rpc'] >= 33 or time.monotonic() > end - 10:
                break
            idx = state.get('index', 0) % len(watch)
            state['index'] = idx + 1
            u = watch[idx]
            pos = position(mid, u, block)
            if not pos[1] or not pos[2]:
                continue
            check = health(params, pos, market, block)
            if not check or check[2] >= 10**18:
                continue
            debt, limit, hf = check
            if abs(hf - model['hf']) > 5 * 10**16:
                continue
            shares = min(pos[1], max(1, pos[1] * model['shares'] // model['old_shares']))
            estimate = ceildiv(shares * (market[2] + 1), market[3] + 1000000)
            if estimate > model['repay'] * 2:
                continue
            out['opportunities'] += 1
            state.setdefault('detected', {}).setdefault(u, {'block': head, 'time': int(time.time())})
            latest.update({'user': u, 'hf': hf, 'debt': debt, 'limit': limit, 'repay_shares': shares, 'estimated_repay': estimate, 'stage': 'simulation'})
            runtime = state.get('runtime_bytecode')
            if not isinstance(runtime, str) or not runtime.startswith('0x') or len(runtime) < 100:
                latest['stage'] = 'compiled_runtime_required'
                latest['reason'] = 'Contract.sol deployedBytecode must be supplied by the trusted compiler integration'
                return out
            if not state.get('runtime_verified', False):
                latest['stage'] = 'runtime_unverified'
                return out
            if time.monotonic() > end - 8:
                latest['stage'] = 'deferred'
                return out
            ids = ['coingecko:ethereum', 'ethereum:' + params[0]]
            price_response = requests.get('https://coins.llama.fi/prices/current/' + ','.join(ids), timeout=2.5, allow_redirects=False)
            price_response.raise_for_status()
            coins = price_response.json()['coins']
            eth_price = float(coins[ids[0]]['price'])
            loan_price = float(coins[ids[1]]['price'])
            if not (0 < eth_price < 1000000 and 0 < loan_price < 10000000):
                raise ValueError('bad_price')
            if any(abs(time.time() - float(coins[k]['timestamp'])) > 3600 for k in ids):
                raise ValueError('stale_price')
            gas_price = int(rpc('eth_gasPrice', []), 16)
            if gas_price <= 0:
                raise ValueError('bad_gas_price')
            override = {FAKE: {'code': runtime, 'state': {'0x' + '00' * 32: '0x' + OWNER[2:].rjust(64, '0'), '0x' + format(1, '064x'): '0x' + M[2:].rjust(64, '0')}}, OWNER: {'balance': hex(10**19)}}
            scale = 10**model['decimals']
            flash = ceildiv(estimate * 1005, 1000) + 2
            def make_tx(minimum):
                data = pack(ENTRY, [PARAM, 'address', 'uint256', 'uint256', 'address', 'uint256'], [params, u, shares, flash, model['pool'], minimum])
                return {'from': OWNER, 'to': FAKE, 'data': data, 'gas': hex(1500000), 'value': '0x0'}
            preliminary = make_tx(1)
            gas = int(rpc('eth_estimateGas', [preliminary, block, override]), 16)
            if not 21000 <= gas <= 1500000:
                raise ValueError('gas_out_of_range')
            minimum = int((gas * gas_price * eth_price / 10**18 + 0.01) * scale / loan_price) + 1
            tx = make_tx(minimum)
            latest['calldata'] = {'entry': 'run', 'selector': tx['data'][:10], 'bytes': len(raw(tx['data'])), 'borrower': u, 'shares': shares, 'flash': flash, 'minProfit': minimum, 'pool': model['pool']}
            result = rpc('eth_call', [tx, block, override])
            profit = decode(['uint256'], raw(result))[0]
            final_gas = int(rpc('eth_estimateGas', [tx, block, override]), 16)
            if not 21000 <= final_gas <= 1500000 or profit < minimum:
                raise ValueError('invalid_simulation')
            net = profit * loan_price / scale - final_gas * gas_price * eth_price / 10**18
            latest.update({'sim_ok': True, 'sim_net_usd': net, 'gas': final_gas, 'gas_price': gas_price, 'profit_raw': profit, 'stage': 'simulated'})
            out['est_net_usd'] = net
            if net >= 0.01 and minimum * loan_price / scale >= final_gas * gas_price * eth_price / 10**18:
                out['positive'] = 1
                out['sim_positive_step'] = 1
                out['intents'] = [{'chain': 'ethereum', 'data': tx['data'], 'why': 'Morpho実績経路の清算を同一calldataで試算しガス控除後プラス'}]
            return out
        latest['stage'] = 'no_matching_borrower'
    except TimeoutError:
        latest['stage'] = 'budget_deferred'
    except Exception as exc:
        out['errors'] += 1
        latest['last_error'] = str(exc)[:180]
    finally:
        session.close()
    return out
