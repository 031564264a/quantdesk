import time
import requests
from eth_abi import encode, decode
from Crypto.Hash import keccak

INTERVAL_SEC = 300
ENABLED = True
NAME = 'cx_scroll_liquidator_mirror'
URL = 'http://127.0.0.1:8545/paper/scroll'
EARNER = '0xb5038d255f58de29d10d2579a6d76bc3c434011e'
PAPER = '0x' + '00' * 16 + 'c0de0051'
ZERO = '0x' + '00' * 20


def digest(s):
    return '0x' + keccak.new(digest_bits=256, data=s.encode()).hexdigest()


LIQ = digest('LiquidationCall(address,address,address,uint256,uint256,address,bool)')
BORROW = digest('Borrow(address,address,address,uint256,uint8,uint256,uint16)')
SWAPS = {digest('Swap(address,uint256,uint256,uint256,uint256,address)'), digest('Swap(address,address,int256,int256,uint160,uint128,int24)')}
TRANSFER = digest('Transfer(address,address,uint256)')
POOL = '0x11fcfe756c05ad438e312a7fd934381537d3cffe'  # Aave v3 Scroll Pool


def addr(topic):
    return '0x' + topic[-40:].lower()


def data(sig, types=(), values=()):
    return digest(sig)[:10] + encode(list(types), list(values)).hex()


def unpack(types, raw):
    return decode(types, bytes.fromhex(raw[2:]))


def step(state: dict) -> dict:
    deadline = time.monotonic() + 48
    out = {'opportunities': 0, 'est_net_usd': 0.0, 'positive': 0, 'errors': 0, 'sim_ok': False, 'sim_net_usd': None, 'calldata': None, 'rpc_calls': 0, 'logs_calls': 0, 'logs_nonempty': 0, 'blocks_scanned': 0, 'race': 'unknown', 'attempts': []}
    models = state.setdefault('models', [])
    borrowers = state.setdefault('borrowers', {})
    pending = state.setdefault('pending', [])
    races = state.setdefault('races', {})
    seen = state.setdefault('seen', [])
    session = requests.Session()
    session.trust_env = False
    session.headers.update({'X-QD-Caller': NAME})

    def rpc(method, params):
        left = deadline - time.monotonic()
        if left < 1 or out['rpc_calls'] >= 48:
            raise TimeoutError('step_budget')
        out['rpc_calls'] += 1
        r = session.post(URL, json={'jsonrpc': '2.0', 'id': out['rpc_calls'], 'method': method, 'params': params}, timeout=(min(1.5, left / 3), min(3, left / 2)), allow_redirects=False)
        r.raise_for_status()
        j = r.json()
        if j.get('error'):
            raise ValueError(str(j['error'].get('message', 'rpc_error'))[:160])
        if j.get('result') is None:
            raise ValueError('missing_result')
        return j['result']

    def call(to, sig, types=(), values=(), block='latest'):
        return rpc('eth_call', [{'to': to, 'data': data(sig, types, values)}, block])

    def health(pool, user, block):
        a = unpack(['uint256'] * 6, call(pool, 'getUserAccountData(address)', ['address'], [user], block))
        return a[5], a[1]

    def error(e):
        out['errors'] += 1
        out['last_error'] = str(e)[:160]

    try:
        head = int(rpc('eth_blockNumber', []), 16)
        safe = head - 5
        out['head'] = head
        cursor = state.get('cursor', max(0, safe - 199))
        width = state.get('width', 25)
        for _ in range(10):
            if cursor > safe or time.monotonic() > deadline - 24:
                break
            end = min(safe, cursor + width - 1)
            # 12-16 04:20 Opus：Scroll の提供元は address の無い filter を断る（13/28 回「missing required field 'address'」）。
            # 清算者 0xb5038d25 の呼び出し先＝Aave v3 Scroll Pool（u_liq_missed と同じ）に絞る。
            query = {'address': POOL, 'fromBlock': hex(cursor), 'toBlock': hex(end), 'topics': [[LIQ, BORROW]]}
            try:
                out['logs_calls'] += 1
                logs = rpc('eth_getLogs', [query])
            except ValueError as e:
                error(e)
                if width > 1 and any(x in str(e).lower() for x in ('range', 'limit', 'blocks', 'exceed')):
                    width = max(1, width // 2)
                    state['width'] = width
                    continue
                break
            out['logs_nonempty'] += int(bool(logs))
            for log in logs:
                t = log.get('topics', [])
                if log.get('removed') or len(t) < 4:
                    continue
                pool = log['address'].lower()
                b = int(log['blockNumber'], 16)
                if t[0].lower() == BORROW:
                    user = addr(t[2])
                    key = pool + ':' + addr(t[1])
                    rows = borrowers.setdefault(key, {})
                    rows[user] = b
                    if len(rows) > 150:
                        del rows[min(rows, key=rows.get)]
                    continue
                if t[0].lower() != LIQ:
                    continue
                amount, seized, who, atoken = unpack(['uint256', 'uint256', 'address', 'bool'], log['data'])
                user = addr(t[3])
                key = pool + ':' + addr(t[2])
                borrowers.setdefault(key, {})[user] = b
                racekey = key + ':' + user
                if racekey in races:
                    found = races[racekey]
                    if b >= found['block']:
                        out['race'] = 'won_race' if b > found['block'] + 1 and found['ok'] else ('lost_race' if b <= found['block'] + 1 else 'unknown')
                        out['race_detail'] = {'detected_block': found['block'], 'detected_at': found['time'], 'taken_block': b, 'transaction_index': int(log['transactionIndex'], 16), 'tx': log['transactionHash']}
                        del races[racekey]
                if who.lower() != EARNER or not amount or not seized:
                    continue
                uid = log['transactionHash'] + ':' + log['logIndex']
                if uid not in seen:
                    pending.append({'id': uid, 'tx': log['transactionHash'], 'pool': pool, 'collateral': addr(t[1]), 'debt': addr(t[2]), 'user': user, 'repay': amount, 'seized': seized, 'atoken': atoken, 'block': b})
                    seen.append(uid)
            out['blocks_scanned'] += end - cursor + 1
            cursor = end + 1
            state['cursor'] = cursor
        out['backlog_blocks'] = max(0, safe - cursor + 1)
        del seen[:-256]
        del pending[:-32]
        for _ in range(min(2, len(pending))):
            if time.monotonic() > deadline - 16:
                break
            m = pending[0]
            try:
                receipt = rpc('eth_getTransactionReceipt', [m['tx']])
                if int(receipt['status'], 16) != 1:
                    pending.pop(0)
                    continue
                events = [x for x in receipt['logs'] if x.get('topics') and x['topics'][0].lower() == LIQ]
                if len(events) != 1:
                    out['ambiguous_receipt'] = out.get('ambiguous_receipt', 0) + 1
                    pending.pop(0)
                    continue
                hf, debt_base = health(m['pool'], m['user'], hex(m['block'] - 1))
                route = []
                for x in sorted(receipt['logs'], key=lambda x: int(x['logIndex'], 16)):
                    topics = x.get('topics', [])
                    if not topics or topics[0].lower() not in SWAPS:
                        continue
                    p = x['address'].lower()
                    a = addr(call(p, 'token0()'))
                    b = addr(call(p, 'token1()'))
                    if topics[0].lower() == digest('Swap(address,uint256,uint256,uint256,uint256,address)'):
                        i, j, k, l = unpack(['uint256'] * 4, x['data'])
                        direction = i - k
                        other = j - l
                    else:
                        direction, other = unpack(['int256', 'int256'], x['data'][:130])
                    if direction * other >= 0:
                        raise ValueError('ambiguous_swap')
                    route.append({'pool': p, 'input': a if direction > 0 else b, 'output': b if direction > 0 else a})
                m.update({'hf_before': hf, 'debt_base_before': debt_base, 'route': route})
                models.append(dict(m))
                del models[:-12]
                pending.pop(0)
                out['evidence_tx'] = m['tx']
            except Exception as e:
                error(e)
                pending.append(pending.pop(0))
                break
        out['models'] = len(models)
        out['pending_evidence'] = len(pending)
        if not models:
            out['status'] = 'awaiting_verified_liquidation'
            return out
        m = models[state.get('model_index', 0) % len(models)]
        state['model_index'] = state.get('model_index', 0) + 1
        out['evidence'] = m
        out['evidence_tx'] = m['tx']
        if m['atoken'] or m['route']:
            out['status'] = 'unsupported_atoken_or_atomic_swap_route'
            return out
        if not 0 < m['hf_before'] < 10 ** 18 or not m['debt_base_before']:
            out['status'] = 'preblock_health_unconfirmed'
            return out
        pool, col, debt = m['pool'], m['collateral'], m['debt']
        key = pool + ':' + debt
        users = [u for u in borrowers.get(key, {}) if u != m['user']]
        out['tracked_borrowers'] = len(users)
        if not users:
            out['status'] = 'awaiting_matching_borrowers'
            return out
        start = state.get('user_index', 0) % len(users)
        state['user_index'] = start + min(4, len(users))
        for user in (users[start:] + users[:start])[:4]:
            if time.monotonic() > deadline - 10 or out['rpc_calls'] > 35:
                break
            hf, debt_base = health(pool, user, hex(head))
            if not 0 < hf < 10 ** 18 or not debt_base:
                continue
            if abs(hf - m['hf_before']) > 10 ** 16 or not m['debt_base_before'] <= debt_base * 2 <= m['debt_base_before'] * 4:
                continue
            cfg = unpack(['uint256'], call(pool, 'getUserConfiguration(address)', ['address'], [user], hex(head)))[0]
            reserves = unpack(['address[]'], call(pool, 'getReservesList()', block=hex(head)))[0]
            if col not in reserves or debt not in reserves:
                continue
            def reserve_id(asset):
                raw = call(pool, 'getReserveData(address)', ['address'], [asset], hex(head))
                return int(raw[2 + 64 * 7:2 + 64 * 8], 16)
            ci, di = reserve_id(col), reserve_id(debt)
            if not (cfg & (2 << (2 * ci)) and cfg & (1 << (2 * di))):
                continue
            cd = data('liquidationCall(address,address,address,uint256,bool)', ['address', 'address', 'address', 'uint256', 'bool'], [col, debt, user, m['repay'], False])
            tx = {'from': PAPER, 'to': pool, 'data': cd, 'value': '0x0'}
            row = {'borrower': user, 'hf': hf / 10 ** 18, 'detected_block': head, 'detected_at': int(time.time()), 'sim_ok': False, 'sim_net_usd': None, 'calldata': {'to': pool, 'selector': cd[:10], 'collateral': col, 'debt': debt, 'repay_raw': m['repay'], 'receive_a_token': False, 'route': []}}
            out['attempts'].append(row)
            out['calldata'] = row['calldata']
            racekey = key + ':' + user
            races.setdefault(racekey, {'block': head, 'time': row['detected_at'], 'ok': False})
            try:
                result = rpc('eth_call', [tx, hex(head)])
                if result != '0x':
                    raise ValueError('unexpected_liquidation_return')
                row['call_ok'] = True
                gas = int(rpc('eth_estimateGas', [tx, hex(head)]), 16)
                gas_price = int(rpc('eth_gasPrice', []), 16)
                sim = rpc('eth_simulateV1', [{'blockStateCalls': [{'calls': [tx]}], 'validation': False, 'traceTransfers': True}, hex(head)])
                execution = sim[0]['calls'][0]
                if int(execution['status'], 16) != 1:
                    raise ValueError('simulation_reverted')
                delta = {}
                for x in execution.get('logs', []):
                    t = x.get('topics', [])
                    if len(t) != 3 or t[0].lower() != TRANSFER:
                        continue
                    sign = int(addr(t[2]) == PAPER) - int(addr(t[1]) == PAPER)
                    if sign:
                        token = x['address'].lower()
                        delta[token] = delta.get(token, 0) + sign * int(x['data'], 16)
                if not delta or set(delta) - {col, debt}:
                    raise ValueError('unpriced_balance_change')
                if col != debt and (delta.get(col, 0) <= 0 or delta.get(debt, 0) >= 0):
                    raise ValueError('missing_repayment_or_collateral')
                ids = ['scroll:' + x for x in delta] + ['coingecko:ethereum']
                if time.monotonic() > deadline - 5:
                    raise TimeoutError('price_budget')
                price_response = requests.get('https://coins.llama.fi/prices/current/' + ','.join(ids), timeout=(1.5, 2.5), allow_redirects=False)
                price_response.raise_for_status()
                prices = price_response.json()['coins']
                for coin in ids:
                    p = prices[coin]
                    if not 0 < float(p['price']) < 10 ** 10 or abs(time.time() - int(p['timestamp'])) > 1800:
                        raise ValueError('invalid_or_stale_price')
                gross = sum(v * float(prices['scroll:' + a]['price']) / 10 ** int(prices['scroll:' + a]['decimals']) for a, v in delta.items())
                l1 = execution.get('l1Fee')
                if l1 is None:
                    raise ValueError('l1_fee_unavailable')
                fee = (gas * gas_price + int(l1, 16)) * float(prices['coingecko:ethereum']['price']) / 10 ** 18
                net = round(gross - fee, 8)
                row.update({'sim_ok': True, 'sim_net_usd': net, 'gas_usd': fee, 'balance_delta': delta, 'valuation': 'inventory_mark_to_market'})
                out.update({'sim_ok': True, 'sim_net_usd': net, 'calldata': row['calldata']})
                races[racekey]['ok'] = net > 0.01
                if racekey not in state.setdefault('counted', {}):
                    out['opportunities'] += 1
                    out['est_net_usd'] += net
                    out['positive'] += int(net > 0.01)
                    state['counted'][racekey] = head
            except Exception as e:
                row['reason'] = str(e)[:160]
                if 'revert' not in str(e).lower():
                    error(e)
            break
        out['status'] = 'simulated' if out['sim_ok'] else ('simulation_incomplete' if out['attempts'] else 'no_matching_position')
        return out
    except Exception as e:
        error(e)
        return out
    finally:
        session.close()
        for k in list(borrowers):
            rows = borrowers[k]
            if len(rows) > 150:
                borrowers[k] = dict(sorted(rows.items(), key=lambda x: x[1])[-150:])
        if len(borrowers) > 80:
            state['borrowers'] = dict(sorted(borrowers.items(), key=lambda x: max(x[1].values(), default=0))[-80:])
        for k in ('races', 'counted'):
            if len(state.get(k, {})) > 256:
                state[k] = dict(list(state[k].items())[-256:])
