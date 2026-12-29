import time
import requests
from eth_abi import decode, encode
from Crypto.Hash import keccak

INTERVAL_SEC = 900
ENABLED = True
NAME = 'cx_base_eurc_pool_liquidators'
URL = 'http://127.0.0.1:8545/paper/base'
POOL = '0xb57bdfdb5fe848f999b45a868131a50b2ebe1755'
EURC = '0x60a3e35cc302bfa44cb288bc5a4f316fdb1adb42'
WETH = '0x4200000000000000000000000000000000000006'
KNOWN = '0x628ff693426583d9a7fb391e54366292f509d457'
PEER = '0x82732709c04c243fb3d744be009748157cad7a45'
LENDER = '0xbbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb'
EXAMPLES = ['0xd7de60b4db2b1d96207b5290a0063588b8125fee0cd702a2fa3fca49c096d4d1','0xf1e8adc0505542a9054d8a9bd8a1217147bc8b3b63d9f165818092a049b8f349']


def topic(s):
    return '0x' + keccak.new(digest_bits=256, data=s.encode()).hexdigest()


SWAP = topic('Swap(address,address,int256,int256,uint160,uint128,int24)')
LIQ = topic('LiquidateBorrow(address,address,uint256,address,uint256)')
AAVE = topic('LiquidationCall(address,address,address,uint256,uint256,address,bool)')
FLASH = topic('FlashLoan(address,address,uint256)')
TRANSFER = topic('Transfer(address,address,uint256)')


def raw(x):
    return bytes.fromhex(x[2:])


def addr(x):
    return '0x' + x[-40:].lower()


def step(state: dict) -> dict:
    end = time.monotonic() + 48
    out = {'opportunities': 0, 'est_net_usd': 0.0, 'positive': 0, 'errors': 0}
    latest = {'mode': 'scout', 'pool': POOL, 'sim_ok': False, 'sim_net_usd': None, 'calldata': None, 'race': 'unknown', 'discoveries': [], 'observations': [], 'rpc_calls': 0}
    out['latest'] = latest
    session = requests.Session()
    session.headers.update({'X-QD-Caller': NAME})

    def rpc(method, params):
        left = end - time.monotonic()
        if left < 2 or latest['rpc_calls'] >= 24:
            raise TimeoutError('rpc_budget')
        latest['rpc_calls'] += 1
        response = session.post(URL, json={'jsonrpc': '2.0', 'id': latest['rpc_calls'], 'method': method, 'params': params}, timeout=min(4, left / 2))
        response.raise_for_status()
        body = response.json()
        if 'error' in body:
            raise RuntimeError(str(body['error'].get('code', 'rpc_error')))
        if body.get('result') is None:
            raise RuntimeError('missing_result')
        return body['result']

    def read(target, signature, returns, block, types=(), args=()):
        data = topic(signature)[:10] + encode(list(types), list(args)).hex()
        return decode(list(returns), raw(rpc('eth_call', [{'to': target, 'data': data}, block])))

    def inspect(txhash, tokens, head):
        receipt = rpc('eth_getTransactionReceipt', [txhash])
        if int(receipt['status'], 16) != 1:
            return []
        logs = receipt['logs']
        swaps, events, transfers = [], [], []
        flash = False
        for log in logs:
            ts = log.get('topics', [])
            if not ts:
                continue
            sig = ts[0].lower()
            emitter = log['address'].lower()
            data = raw(log['data'])
            if emitter == POOL and sig == SWAP:
                a, b, _, _, _ = decode(['int256','int256','uint160','uint128','int24'], data)
                amounts = dict(zip(tokens, (a, b)))
                if amounts[EURC] > 0 and amounts[WETH] < 0:
                    swaps.append((int(log['logIndex'],16), amounts[EURC], -amounts[WETH]))
            elif sig == LIQ and len(ts) == 1 and len(data) == 160:
                who, user, repay, collateral, seized = decode(['address','address','uint256','address','uint256'], data)
                events.append(('comp2', emitter, who.lower(), user.lower(), repay, collateral.lower(), seized, int(log['logIndex'],16)))
            elif sig == AAVE and len(ts) == 4 and len(data) == 128:
                repay, seized, who, atoken = decode(['uint256','uint256','address','bool'], data)
                if addr(ts[1]) == EURC and addr(ts[2]) == WETH and not atoken:
                    events.append(('aave', emitter, who.lower(), addr(ts[3]), repay, EURC, seized, int(log['logIndex'],16)))
            elif emitter == LENDER and sig == FLASH:
                flash = True
            elif sig == TRANSFER and len(ts) == 3 and len(data) == 32:
                transfers.append((emitter, addr(ts[1]), addr(ts[2]), int.from_bytes(data, 'big')))
        if len(swaps) != 1 or len(events) != 1:
            return []
        kind, market, who, user, repay, collateral, seized, index = events[0]
        swap_index, eurc_in, weth_out = swaps[0]
        if swap_index <= index or repay <= 0:
            return []
        block = int(receipt['blockNumber'], 16)
        if kind == 'comp2':
            pair = state.setdefault('pairs', {})
            key = market + '/' + collateral
            if key not in pair:
                debt = read(market, 'underlying()', ['address'], hex(block))[0].lower()
                underlying = read(collateral, 'underlying()', ['address'], hex(block))[0].lower()
                if len(pair) >= 40:
                    pair.pop(next(iter(pair)))
                pair[key] = [debt, underlying]
            if pair[key] != [WETH, EURC]:
                return []
        tx = rpc('eth_getTransactionByHash', [txhash])
        executor = (tx.get('to') or '').lower()
        actors = {who, executor, tx['from'].lower()}
        flow = {}
        for token, src, dst, value in transfers:
            delta = value * (int(dst in actors) - int(src in actors))
            if delta:
                flow[token] = flow.get(token, 0) + delta
        flow = {k: v for k, v in flow.items() if v}
        gas = int(receipt['gasUsed'],16) * int(receipt['effectiveGasPrice'],16)
        l1 = receipt.get('l1Fee')
        if l1 is not None:
            gas += int(l1, 16)
        clean = all(token == WETH for token in flow) and int(tx.get('value','0x0'),16) == 0
        net = flow.get(WETH, 0) - gas if clean and l1 is not None else None
        row = {'market': market, 'kind': kind, 'liquidator': who, 'borrower': user, 'tx': txhash, 'block': block, 'tx_index': int(receipt['transactionIndex'],16), 'executor': executor, 'selector': tx['input'][:10], 'repay_wei': str(repay), 'collateral': collateral, 'seized_raw': str(seized), 'eurc_in_raw': str(eurc_in), 'weth_out_wei': str(weth_out), 'flash_event': flash, 'gas_wei': str(gas), 'l1_fee_known': l1 is not None, 'actor_flows': {k: str(v) for k,v in flow.items()}, 'observed_net_wei': str(net) if net is not None else None, 'known_market': market == KNOWN, 'peer_match': who == PEER, 'race': 'unknown', 'observed_at_block': head, 'observed_at': int(time.time())}
        if market != KNOWN and net is not None and net > 0:
            try:
                if kind == 'comp2':
                    controller = read(market, 'comptroller()', ['address'], hex(block))[0]
                    err, liquidity, shortfall = read(controller, 'getAccountLiquidity(address)', ['uint256']*3, hex(block-1), ['address'], [user])
                    row['pre_health'] = {'error': err, 'liquidity': str(liquidity), 'shortfall': str(shortfall)}
                else:
                    hf = read(market, 'getUserAccountData(address)', ['uint256']*6, hex(block-1), ['address'], [user])[-1]
                    row['pre_health'] = {'hf_raw': str(hf)}
            except Exception as exc:
                row['pre_health_error'] = str(exc)[:80]
                out['errors'] += 1
        return [row]

    try:
        head = int(rpc('eth_blockNumber', []), 16)
        latest['head'] = head
        if 'tokens' not in state:
            tokens = [read(POOL, 'token0()', ['address'], hex(head))[0].lower(), read(POOL, 'token1()', ['address'], hex(head))[0].lower()]
            if set(tokens) != {EURC, WETH}:
                raise ValueError('pool_pair_mismatch')
            decimals = [read(t, 'decimals()', ['uint8'], hex(head))[0] for t in (EURC,WETH)]
            if decimals != [6,18]:
                raise ValueError('decimals_mismatch')
            state['tokens'] = tokens
        tokens = state['tokens']
        pending = state.setdefault('pending', list(EXAMPLES))
        seen = state.setdefault('seen', [])
        if len(pending) < 12:
            start = state.get('cursor', max(0, head-449))
            stop = min(head-3, start+449)
            if start <= stop:
                logs = rpc('eth_getLogs', [{'address': POOL, 'fromBlock': hex(start), 'toBlock': hex(stop), 'topics': [SWAP]}])
                selected = []
                for log in logs:
                    if log.get('removed'):
                        continue
                    a,b = decode(['int256','int256'], raw(log['data'])[:64])
                    amounts = dict(zip(tokens,(a,b)))
                    if amounts[EURC] > 0 and amounts[WETH] < 0:
                        selected.append((amounts[EURC], log['transactionHash'].lower()))
                # 12-27 小さい順だけだと高額が毎回落ちる：小さい方と大きい方を交互に取り、残りは次の回へ持ち越す
                waiting = {h: n for n, h in state.get('backlog', [])}
                for n, h in selected:
                    if h not in seen and h not in pending:
                        waiting[h] = max(n, waiting.get(h, 0))
                ranked = sorted((h for h in waiting if h not in seen and h not in pending), key=waiting.get)
                fresh = list(dict.fromkeys(h for pair in zip(ranked, reversed(ranked)) for h in pair))
                room = max(0, 48-len(pending))
                pending.extend(fresh[:room])
                state['backlog'] = [[waiting[h], h] for h in fresh[room:room+96]]
                latest['unsampled'] = max(0,len(fresh)-room-96)
                latest['backlog'] = len(state['backlog'])
                latest['range'] = [start,stop]
                latest['swap_count'] = len(logs)
                state['cursor'] = stop+1
        retry = state.setdefault('retry', {})
        for txhash in list(pending)[:8]:
            if time.monotonic() > end-8 or latest['rpc_calls'] >= 18:
                break
            try:
                rows = inspect(txhash, tokens, head)
                for row in rows:
                    latest['observations'].append(row)
                    if not row['known_market'] and row['observed_net_wei'] is not None and int(row['observed_net_wei']) > 0:
                        latest['discoveries'].append(row)
                pending.remove(txhash)
                seen.append(txhash)
                retry.pop(txhash,None)
            except TimeoutError:
                break
            except Exception as exc:
                out['errors'] += 1
                latest['last_error'] = str(exc)[:100]
                retry[txhash] = retry.get(txhash,0)+1
                pending.remove(txhash)
                if retry[txhash] < 3:
                    pending.append(txhash)
                else:
                    retry.pop(txhash,None)
                    latest.setdefault('unresolved',[]).append(txhash)
        state['seen'] = seen[-256:]
        latest['pending'] = len(pending)
        latest['cursor_gap'] = max(0,head-state.get('cursor',head))
        latest['new_market_receipts'] = len(latest['discoveries'])
        latest['known_market_receipts'] = sum(int(x['known_market']) for x in latest['observations'])
        latest['simulation_status'] = 'scout_only_no_execution'
    except Exception as exc:
        out['errors'] += 1
        latest['last_error'] = str(exc)[:120]
    finally:
        session.close()
    return out
