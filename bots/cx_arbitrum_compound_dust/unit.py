import time
import requests
import eth_abi
from Crypto.Hash import keccak

INTERVAL_SEC = 600
ENABLED = True
NAME = 'cx_arbitrum_compound_dust'
CHAIN = 'arbitrum'
URL = 'http://127.0.0.1:8545/paper/arbitrum'
PEER = '0x505b8655f8440a6fb8cc2021d6688bbb2eb8e31b'
PREFIX = '0xd9e6c3'
MORPHO = '0x6c247b1f6182318877311737bac0844baa518f5e'
WETH = '0x82af49447d8a07e3bd95bd0d56f35241523fbab1'
USDC = '0xaf88d065e77c8cc2239327c5edb3a432268e5831'
USDT = '0xfd086bc7cd5c481dcc9c85ebe478a1c0b69fcbb9'
DAI = '0xda10009cbd5d07dd0cecc66161fc93d7c9000da1'
CASH = {WETH, USDC, USDT, DAI}
TEMP = '0x00000000000000000000000000000000c0de7311'
OWNER = '0x00000000000000000000000000000000c0de7312'


def digest(s):
    return keccak.new(digest_bits=256, data=s.encode()).hexdigest()


LIQ = '0x' + digest('LiquidateBorrow(address,address,uint256,address,uint256)')
BORROW = '0x' + digest('Borrow(address,uint256,uint256,uint256)')
SWAP = '0x' + digest('Swap(address,address,int256,int256,uint160,uint128,int24)')
FLASH = '0x' + digest('FlashLoan(address,address,uint256)')
ENTRY = 'run(address,address,address,address,uint256,uint256)'


def pack(sig, types=(), values=()):
    return '0x' + digest(sig)[:8] + eth_abi.encode(list(types), list(values)).hex()


def unpack(types, data):
    return eth_abi.decode(types, bytes.fromhex(data[2:]))


def step(state: dict) -> dict:
    deadline = time.monotonic() + 52
    out = {'opportunities': 0, 'est_net_usd': 0.0, 'positive': 0, 'errors': 0}
    latest = {'market': 'comp2_arbitrum_0xd9e6c3', 'sim_ok': False, 'sim_net_usd': None, 'calldata': None, 'race': 'unknown', 'observed_at': int(time.time())}
    out['latest'] = latest
    session = requests.Session()
    session.trust_env = False
    session.headers.update({'X-QD-Caller': NAME})
    def rpc(method, params):
        left = deadline - time.monotonic()
        if left < 1:
            raise TimeoutError('step_budget')
        r = session.post(URL, json={'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params}, timeout=min(3.5, left / 2))
        r.raise_for_status()
        j = r.json()
        if 'error' in j:
            raise ValueError(str(j['error'])[:180])
        return j['result']
    def call(a, sig, types=(), values=(), returns=('uint256',), block=None):
        raw = rpc('eth_call', [{'to': a, 'data': pack(sig, types, values)}, block or tag])
        return unpack(list(returns), raw)
    def addr(a, sig):
        return call(a, sig, returns=('address',))[0].lower()
    def logs(a, topic, start, end):
        f = {'fromBlock': hex(start), 'toBlock': hex(end), 'topics': [topic]}
        if a:
            f['address'] = a
        return rpc('eth_getLogs', [f])
    def parse_liq(e):
        t = e['topics']
        if len(t) == 1:
            return unpack(['address', 'address', 'uint256', 'address', 'uint256'], e['data'])
        if len(t) == 3:
            n, c, seize = unpack(['uint256', 'address', 'uint256'], e['data'])
            return ('0x' + t[1][-40:], '0x' + t[2][-40:], n, c, seize)
        raise ValueError('unsupported_liquidation_layout')
    try:
        head = int(rpc('eth_blockNumber', []), 16)
        tag = hex(head)
        latest['block'] = head
        evidence = state.get('evidence')
        if not evidence:
            end = min(head, int(state.get('search_end', head)))
            width = int(state.get('width', 2000))
            for _ in range(6):
                start = max(0, end - width + 1)
                try:
                    events = logs(None, LIQ, start, end)
                except ValueError as exc:
                    if width > 100 and any(s in str(exc).lower() for s in ('range', 'limit', 'blocks', 'too many')):
                        width = max(100, width // 2)
                        state['width'] = width
                        continue
                    raise
                for e in reversed(events):
                    market = e['address'].lower()
                    if not market.startswith(PREFIX):
                        continue
                    peer, user, amount, coll, seized = parse_liq(e)
                    if peer.lower() != PEER or not amount or not seized:
                        continue
                    evidence = {'market': market, 'user': user.lower(), 'amount': amount, 'coll': coll.lower(), 'tx': e['transactionHash'], 'block': int(e['blockNumber'], 16), 'index': int(e['transactionIndex'], 16)}
                    state['evidence'] = evidence
                    break
                if evidence:
                    break
                end = start - 1
                state['search_end'] = head if end < head - 360000 else end
                if end < head - 360000:
                    break
            if not evidence:
                latest.update(status='peer_log_pending', search_end=state.get('search_end'), width=width)
                return out
        latest['evidence'] = evidence
        market, coll = evidence['market'], evidence['coll']
        debt, asset = addr(market, 'underlying()'), addr(coll, 'underlying()')
        controller = addr(market, 'comptroller()')
        if addr(coll, 'comptroller()') != controller:
            raise ValueError('controller_mismatch')
        latest.update(debt=debt, collateral=asset, controller=controller)
        if debt not in CASH or asset == debt:
            latest['status'] = 'unsupported_cash_pair'
            return out
        decimals = call(debt, 'decimals()')[0]
        if decimals != (6 if debt in (USDC, USDT) else 18):
            raise ValueError('unexpected_decimals')
        route = state.get('route')
        if not route:
            receipt = rpc('eth_getTransactionReceipt', [evidence['tx']])
            if not receipt or int(receipt['status'], 16) != 1:
                raise ValueError('receipt_unavailable')
            swaps = [e for e in receipt['logs'] if e['topics'] and e['topics'][0].lower() == SWAP]
            flashes = [e for e in receipt['logs'] if e['address'].lower() == MORPHO and e['topics'] and e['topics'][0].lower() == FLASH]
            latest['swap_count'] = len(swaps)
            latest['flash_count'] = len(flashes)
            if len(swaps) != 1 or not flashes:
                latest['status'] = 'peer_route_unsupported'
                return out
            pool = swaps[0]['address'].lower()
            a, b = addr(pool, 'token0()'), addr(pool, 'token1()')
            x, y, _, _, _ = unpack(['int256', 'int256', 'uint160', 'uint128', 'int24'], swaps[0]['data'])
            if not ((a == asset and b == debt and x > 0 and y < 0) or (b == asset and a == debt and y > 0 and x < 0)):
                latest['status'] = 'peer_swap_mismatch'
                return out
            if not any(len(f['topics']) >= 3 and '0x' + f['topics'][1][-40:].lower() == PEER and '0x' + f['topics'][2][-40:].lower() == debt for f in flashes):
                latest['status'] = 'peer_flash_mismatch'
                return out
            route = {'pool': pool, 'in': asset, 'out': debt, 'amount0': x, 'amount1': y}
            state['route'] = route
        latest['route'] = route
        close = call(controller, 'closeFactorMantissa()')[0]
        if not 0 < close <= 10**18:
            raise ValueError('close_factor')
        if 'peer_condition' not in state:
            try:
                prev = hex(evidence['block'] - 1)
                err, liq, short = call(controller, 'getAccountLiquidity(address)', ['address'], [evidence['user']], ['uint256'] * 3, prev)
                old_debt = call(market, 'borrowBalanceStored(address)', ['address'], [evidence['user']], block=prev)[0]
                if err or not old_debt:
                    raise ValueError('peer_condition_unavailable')
                state['peer_condition'] = {'shortfall': short, 'liquidity': liq, 'debt': old_debt, 'repay': evidence['amount']}
            except Exception as exc:
                latest['historical_error'] = str(exc)[:120]
                latest['status'] = 'historical_condition_pending'
                out['errors'] += 1
                return out
        condition = state['peer_condition']
        latest['peer_condition'] = condition
        users = state.setdefault('users', [])
        cursor = min(head, int(state.get('borrow_cursor', head)))
        width = int(state.get('width', 2000))
        start = max(0, cursor - width + 1)
        events = logs(market, BORROW, start, cursor)
        for e in events:
            if len(e['topics']) == 2:
                u = '0x' + e['topics'][1][-40:].lower()
            else:
                u = unpack(['address', 'uint256', 'uint256', 'uint256'], e['data'])[0].lower()
            if u not in users:
                users.append(u)
        if evidence['user'] not in users:
            users.append(evidence['user'])
        state['users'] = users = users[-400:]
        state['borrow_cursor'] = head if start < head - 350000 else start - 1
        latest['watch'] = len(users)
        pos = int(state.get('pos', 0)) % len(users)
        candidates = (users[pos:] + users[:pos])[:5]
        state['pos'] = (pos + len(candidates)) % len(users)
        latest['checked'] = 0
        for u in candidates:
            if time.monotonic() > deadline - 12:
                break
            err, liquidity, short = call(controller, 'getAccountLiquidity(address)', ['address'], [u], ['uint256'] * 3)
            latest['checked'] += 1
            if err or liquidity or not short:
                continue
            balance = call(market, 'borrowBalanceStored(address)', ['address'], [u])[0]
            held = call(coll, 'balanceOf(address)', ['address'], [u])[0]
            if not balance or not held:
                continue
            repay = min(balance * close // 10**18, balance * condition['repay'] // condition['debt'], evidence['amount'])
            if not repay:
                continue
            code, seize = call(controller, 'liquidateCalculateSeizeTokens(address,address,uint256)', ['address', 'address', 'uint256'], [market, coll, repay], ['uint256', 'uint256'])
            if code or not seize or seize > held:
                continue
            out['opportunities'] += 1
            latest.update(user=u, shortfall=short, borrow=balance, repay=repay, seized=seize, detected_block=head, detected_at=int(time.time()))
            runtime = state.get('runtime_code')
            if not isinstance(runtime, str) or not runtime.startswith('0x') or len(runtime) < 100:
                latest['status'] = 'compiled_runtime_unavailable'
                break
            override = {TEMP: {'code': runtime, 'stateDiff': {'0x' + '00' * 32: '0x' + OWNER[2:].rjust(64, '0'), '0x' + '00' * 31 + '01': '0x' + MORPHO[2:].rjust(64, '0')}}}
            gasprice = int(rpc('eth_gasPrice', []), 16)
            price = session.get('https://coins.llama.fi/prices/current/coingecko:ethereum', timeout=2.5).json()['coins']['coingecko:ethereum']
            ethusd = float(price['price'])
            if not 0 < ethusd < 1000000 or abs(time.time() - int(price['timestamp'])) > 1800 or gasprice <= 0:
                raise ValueError('price_unreliable')
            usd = ethusd if debt == WETH else 1.0
            minimum = max(1, int(0.01 * 10**decimals / usd) + 1)
            def transaction(floor):
                data = pack(ENTRY, ['address'] * 4 + ['uint256'] * 2, [market, coll, u, route['pool'], repay, floor])
                return {'from': OWNER, 'to': TEMP, 'data': data, 'gas': hex(2400000)}
            tx = transaction(minimum)
            latest['calldata'] = {'selector': tx['data'][:10], 'bytes': (len(tx['data']) - 2) // 2, 'minProfit': minimum}
            try:
                rpc('eth_call', [tx, tag, override])
                gas = int(rpc('eth_estimateGas', [tx, tag, override]), 16)
                if gas <= 0 or gas > 2400000:
                    raise ValueError('gas_out_of_bounds')
                gasusd = gas * gasprice * ethusd / 10**18 * 1.15
                minimum = int((gasusd + 0.01) * 10**decimals / usd) + 1
                tx = transaction(minimum)
                latest['calldata']['minProfit'] = minimum
                profit = unpack(['uint256'], rpc('eth_call', [tx, tag, override]))[0]
                gas2 = int(rpc('eth_estimateGas', [tx, tag, override]), 16)
                if not 0 < gas2 <= 2400000:
                    raise ValueError('gas_out_of_bounds')
                gasusd = max(gas, gas2) * gasprice * ethusd / 10**18 * 1.15
                net = profit * usd / 10**decimals - gasusd
                latest.update(sim_ok=True, sim_net_usd=net, gas_usd=gasusd, gas=gas2, status='sim_negative')
                if net > 0.01 and profit >= minimum and minimum * usd / 10**decimals >= gasusd + 0.01:
                    out.update(positive=1, est_net_usd=net, sim_positive_step=1, intents=[{'chain': CHAIN, 'data': tx['data'], 'why': '同じ清算条件と換金経路でガス後の利益を確認'}])
                    latest['status'] = 'sim_positive'
                    break
            except ValueError as exc:
                latest.update(status='sim_failed', reason=str(exc)[:160])
                if 'revert' not in str(exc).lower():
                    out['errors'] += 1
            break
        latest.setdefault('status', 'no_opportunity')
    except Exception as exc:
        out['errors'] += 1
        latest.update(status='read_failed', reason=str(exc)[:180])
    finally:
        session.close()
    return out
