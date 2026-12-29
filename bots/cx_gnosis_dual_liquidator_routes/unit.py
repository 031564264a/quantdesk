import time
import requests
from Crypto.Hash import keccak
from eth_abi import encode, decode

INTERVAL_SEC = 900
ENABLED = True
NAME = 'cx_gnosis_dual_liquidator_routes'
URL = 'http://127.0.0.1:8545/paper/gnosis'
PREFIX = '0xfb9b49'
PEERS = ('0x10497611ee6524d75fc45e3739f472f83e282ad5', '0xfc0a99c2db3b91ef37e1298f446c841cc8c228de')
CASH = {'0xe91d153e0b41518a2ce8dd3d7944fa863463a97d': 'WXDAI', '0x6a023ccd1ff6f2045c3309768ead9e68f978f6e1': 'WETH', '0xddafbb505ad214d7b80b1f830fccc89b60fb7a83': 'USDC', '0x4ecaba5870353805a9f068101a40e0f32ed605c6': 'USDT'}


def digest(s):
    return '0x' + keccak.new(digest_bits=256, data=s.encode()).hexdigest()


LIQ = digest('LiquidationCall(address,address,address,uint256,uint256,address,bool)')
TRANSFER = digest('Transfer(address,address,uint256)')
V2 = digest('Swap(address,uint256,uint256,uint256,uint256,address)')
V3 = digest('Swap(address,address,int256,int256,uint160,uint128,int24)')
BAL = digest('Swap(bytes32,address,address,uint256,uint256)')
FLASH = {digest('FlashLoan(address,address,uint256,uint256)'), digest('FlashLoan(address,address,address,uint256,uint8,uint256,uint16)'), digest('FlashLoan(address,address,address,uint256,uint256,uint16)')}
BORROW = [digest('Borrow(address,address,address,uint256,uint8,uint256,uint16)'), digest('Borrow(address,address,address,uint256,uint256,uint256,uint16)')]


def addr(s):
    return '0x' + s[-40:].lower()


def raw(s):
    return bytes.fromhex(s[2:])


def calldata(sig, types=(), values=()):
    return digest(sig)[:10] + encode(list(types), list(values)).hex()


def parse_liq(log):
    t = log['topics']
    if len(t) != 4 or t[0].lower() != LIQ:
        return None
    amount, seized, peer, receipt_token = decode(['uint256', 'uint256', 'address', 'bool'], raw(log['data']))
    return {'pool': log['address'].lower(), 'coll': addr(t[1]), 'debt': addr(t[2]), 'user': addr(t[3]), 'repaid': str(amount), 'seized': str(seized), 'peer': peer.lower(), 'receipt_token': receipt_token, 'block': int(log['blockNumber'], 16), 'index': int(log['transactionIndex'], 16), 'tx': log['transactionHash'].lower(), 'log_index': int(log['logIndex'], 16)}


def step(state: dict) -> dict:
    start = time.monotonic()
    deadline = start + 49
    out = {'opportunities': 0, 'est_net_usd': 0.0, 'positive': 0, 'errors': 0}
    latest = {'mode': 'research', 'market': 'aave_auto_gnosis_0xfb9b49', 'sim_ok': False, 'sim_net_usd': None, 'calldata': None, 'race': 'unknown', 'samples': [], 'candidates': []}
    out['latest'] = latest
    session = requests.Session()
    session.headers.update({'X-QD-Caller': NAME})
    calls = 0

    def rpc(method, params):
        nonlocal calls
        left = deadline - time.monotonic()
        if left < 1 or calls >= 42:
            raise TimeoutError('budget')
        calls += 1
        response = session.post(URL, json={'jsonrpc': '2.0', 'id': calls, 'method': method, 'params': params}, timeout=(min(1.5, left / 3), min(3.5, left / 2)))
        response.raise_for_status()
        obj = response.json()
        if obj.get('error') or obj.get('result') is None:
            raise ValueError(str(obj.get('error', 'empty_result'))[:150])
        return obj['result']

    def call(target, data, block):
        return rpc('eth_call', [{'to': target, 'data': data}, hex(block)])

    def health(pool, user, block):
        data = calldata('getUserAccountData(address)', ['address'], [user])
        values = decode(['uint256'] * 6, raw(call(pool, data, block)))
        return {'coll_base': str(values[0]), 'debt_base': str(values[1]), 'hf_raw': str(values[5])}

    def decimals(token, head):
        cache = state.setdefault('decimals', {})
        if token not in cache:
            d = int(call(token, '0x313ce567', head), 16)
            if not 0 <= d <= 36:
                raise ValueError('decimals')
            cache[token] = d
        return cache[token]

    def pool_tokens(pool, head):
        cache = state.setdefault('pool_tokens', {})
        if pool not in cache:
            a = addr(call(pool, '0x0dfe1681', head))
            b = addr(call(pool, '0xd21220a7', head))
            if a == b or int(a, 16) == 0 or int(b, 16) == 0:
                raise ValueError('pool_tokens')
            cache[pool] = [a, b]
        return cache[pool]

    def inspect(item, head):
        receipt = rpc('eth_getTransactionReceipt', [item['tx']])
        if int(receipt['status'], 16) != 1 or int(receipt['blockNumber'], 16) != item['block']:
            raise ValueError('receipt_mismatch')
        logs = sorted(receipt['logs'], key=lambda x: int(x['logIndex'], 16))
        if not any(x['address'].lower() == item['pool'] and int(x['logIndex'], 16) == item['log_index'] and parse_liq(x) == item for x in logs):
            raise ValueError('evidence_mismatch')
        item['coll_decimals'] = decimals(item['coll'], head)
        item['debt_decimals'] = decimals(item['debt'], head)
        try:
            item['before'] = health(item['pool'], item['user'], item['block'] - 1)
        except (ValueError, requests.RequestException):
            item['before'] = None
        swaps = []
        flash = []
        delta = {}
        participants = {item['peer'], receipt['from'].lower()}
        liquidations = 0
        for log in logs:
            t = log.get('topics', [])
            if not t:
                continue
            sig = t[0].lower()
            pool = log['address'].lower()
            if sig == LIQ:
                liquidations += 1
            if sig in FLASH:
                flash.append(pool)
            if sig == TRANSFER and len(t) == 3 and len(log['data']) == 66:
                a, b = addr(t[1]), addr(t[2])
                n = int(log['data'], 16)
                change = n * (int(b in participants) - int(a in participants))
                if change:
                    delta[pool] = delta.get(pool, 0) + change
            if sig not in (V2, V3, BAL):
                continue
            if len(swaps) >= 8:
                raise ValueError('complex_route')
            if sig == BAL and len(t) == 4:
                a, b = addr(t[2]), addr(t[3])
                x, y = decode(['uint256', 'uint256'], raw(log['data']))
                kind = 'balancer'
            elif sig in (V2, V3):
                a, b = pool_tokens(pool, head)
                if sig == V2:
                    i0, i1, o0, o1 = decode(['uint256'] * 4, raw(log['data']))
                    d0, d1 = i0 - o0, i1 - o1
                    kind = 'v2'
                else:
                    d0, d1 = decode(['int256', 'int256'], raw(log['data'])[:64])
                    kind = 'v3'
                if d0 * d1 >= 0:
                    continue
                if d0 < 0:
                    a, b = b, a
                    d0, d1 = d1, d0
                x, y = d0, -d1
            else:
                continue
            leg = {'pool': pool, 'kind': kind, 'in': a, 'out': b, 'amount_in': str(x), 'amount_out': str(y), 'log_index': int(log['logIndex'], 16)}
            if kind == 'balancer':
                leg['pool_id'] = t[1]
            swaps.append(leg)
        item['swaps'] = swaps
        item['flash_lenders'] = list(dict.fromkeys(flash))
        item['cash_delta_raw'] = {k: str(v) for k, v in delta.items() if k in CASH and v}
        item['other_positive'] = [k for k, v in delta.items() if v > 0 and k not in CASH]
        item['gas_wei'] = str(int(receipt['gasUsed'], 16) * int(receipt['effectiveGasPrice'], 16))
        item['single_liquidation'] = liquidations == 1
        token = item['coll']
        linked = bool(swaps)
        for leg in swaps:
            if leg['in'] != token:
                linked = False
                break
            token = leg['out']
        item['route_observed'] = bool(linked and token == item['debt'] and item['debt'] in CASH and liquidations == 1 and not item['receipt_token'] and not item['other_positive'] and delta.get(item['debt'], 0) > 0 and not any(v < 0 for v in delta.values()))
        return item

    try:
        head = int(rpc('eth_blockNumber', []), 16)
        latest['head'] = head
        latest['observed_at'] = int(time.time())
        pool = state.get('pool')
        width = min(1000, max(32, int(state.get('width', 500))))
        cursor = state.get('cursor', head)
        if cursor > head or cursor < head - 20000:
            cursor = head
        pending = state.setdefault('pending', [])
        seen = state.setdefault('seen', [])
        routes = state.setdefault('routes', {})
        users = state.setdefault('users', {})
        for _ in range(3):
            if len(pending) >= 3 or time.monotonic() > deadline - 24:
                break
            lo = max(0, cursor - width + 1)
            filt = {'fromBlock': hex(lo), 'toBlock': hex(cursor), 'topics': [LIQ]}
            if pool:
                filt['address'] = pool
            try:
                logs = rpc('eth_getLogs', [filt])
            except ValueError:
                state['width'] = max(32, width // 2)
                raise
            for log in logs:
                if log.get('removed') or not log['address'].lower().startswith(PREFIX):
                    continue
                item = parse_liq(log)
                if not item:
                    continue
                if item['peer'] in PEERS:
                    if pool and pool != item['pool']:
                        raise ValueError('ambiguous_market')
                    pool = item['pool']
                    state['pool'] = pool
                    if item['tx'] not in seen and not any(p['tx'] == item['tx'] for p in pending):
                        pending.append(item)
                prior = state.get('watched', {}).get(item['user'])
                if prior and prior['block'] <= item['block']:
                    latest['race'] = 'lost_race' if prior['block'] < item['block'] else 'unknown'
                    latest['taken'] = {'tx': item['tx'], 'block': item['block'], 'index': item['index'], 'observed_block': prior['block'], 'observed_at': prior['time']}
            cursor = lo - 1
            state['cursor'] = cursor if cursor >= head - 17500 else head
            state['width'] = min(1000, width + 50)
            if cursor < head - 17500:
                break
        latest['pool'] = pool
        if pool and head > state.get('recent_head', 0) and time.monotonic() < deadline - 19:
            lo = max(head - 399, state.get('recent_head', head - 400) + 1)
            recent = rpc('eth_getLogs', [{'address': pool, 'fromBlock': hex(lo), 'toBlock': hex(head), 'topics': [[LIQ] + BORROW]}])
            for log in recent:
                if log.get('removed'):
                    continue
                t = log['topics']
                if t[0].lower() == LIQ:
                    item = parse_liq(log)
                    if item and item['peer'] in PEERS and item['tx'] not in seen and not any(p['tx'] == item['tx'] for p in pending):
                        pending.append(item)
                elif len(t) >= 3:
                    user = addr(t[2])
                    users[user] = {'debt': addr(t[1]), 'block': int(log['blockNumber'], 16)}
            state['recent_head'] = head
        for _ in range(min(2, len(pending))):
            if time.monotonic() > deadline - 16 or calls >= 27:
                break
            item = pending[0]
            try:
                # 12-27 attempts は証拠の項目ではない（残すと受領書の照合が必ず不一致になる）
                sample = inspect({k: v for k, v in item.items() if k != 'attempts'}, head)
            except (ValueError, requests.RequestException) as exc:
                item['attempts'] = item.get('attempts', 0) + 1
                latest['sample_error'] = str(exc)[:140]
                out['errors'] += 1
                pending.append(pending.pop(0))
                if item['attempts'] >= 3:
                    pending.pop()
                    seen.append(item['tx'])
                continue
            pending.pop(0)
            seen.append(item['tx'])
            latest['samples'].append(sample)
            if sample['route_observed']:
                key = sample['coll'] + '/' + sample['debt'] + '/' + '/'.join(x.get('pool_id', x['pool']) for x in sample['swaps'])
                record = routes.setdefault(key, {'peers': [], 'txs': [], 'sample': sample})
                if sample['peer'] not in record['peers']:
                    record['peers'].append(sample['peer'])
                record['txs'] = (record['txs'] + [sample['tx']])[-12:]
                record['sample'] = sample
        state['seen'] = seen[-160:]
        state['pending'] = pending[:16]
        state['users'] = dict(sorted(users.items(), key=lambda p: p[1]['block'], reverse=True)[:180])
        if len(routes) > 24:
            state['routes'] = dict(sorted(routes.items(), key=lambda p: p[1]['sample']['block'], reverse=True)[:24])
        latest['route_count'] = len(state['routes'])
        latest['shared_routes'] = sum(len(r['peers']) == 2 for r in state['routes'].values())
        latest['pending'] = len(state['pending'])
        latest['users'] = len(state['users'])
        watched = state.setdefault('watched', {})
        if pool and routes:
            matches = [(u, r['sample']) for u, info in state['users'].items() for r in routes.values() if info['debt'] == r['sample']['debt'] and r['sample'].get('before')]
            offset = state.get('offset', 0) % max(1, len(matches))
            for user, sample in (matches[offset:] + matches[:offset])[:4]:
                if calls >= 38 or time.monotonic() > deadline - 6:
                    break
                state['offset'] = state.get('offset', 0) + 1
                account = health(pool, user, head)
                hf = int(account['hf_raw'])
                if hf >= 10**18 or not int(account['debt_base']):
                    continue
                reference = int(sample['before']['hf_raw'])
                if reference >= 10**18 or abs(reference - hf) > 5 * 10**16:
                    continue
                data = calldata('liquidationCall(address,address,address,uint256,bool)', ['address', 'address', 'address', 'uint256', 'bool'], [sample['coll'], sample['debt'], user, int(sample['repaid']), False])
                latest['candidates'].append({'user': user, 'hf_raw': str(hf), 'reference_tx': sample['tx'], 'calldata': {'selector': data[:10], 'coll': sample['coll'], 'debt': sample['debt'], 'repay': sample['repaid']}, 'sim_ok': False, 'sim_net_usd': None, 'reason': 'atomic_execution_unverified'})
                watched[user] = {'block': head, 'time': int(time.time())}
        state['watched'] = {u: v for u, v in watched.items() if head - v['block'] < 18000}
        latest['status'] = 'route_observed' if routes else ('await_receipt' if pool else 'discover_market')
    except TimeoutError:
        latest['status'] = 'budget_exhausted'
    except Exception as exc:
        out['errors'] += 1
        latest['status'] = 'read_failed'
        latest['error'] = str(exc)[:160]
    finally:
        session.close()
    latest['rpc_calls'] = calls
    latest['elapsed_sec'] = round(time.monotonic() - start, 3)
    return out
