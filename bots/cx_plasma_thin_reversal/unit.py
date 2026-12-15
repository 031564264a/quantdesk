"""Plasma V2型プールの確定済み逆方向Swapを調べるpaper scout。"""
import time
import requests
from Crypto.Hash import keccak

INTERVAL_SEC = 900
ENABLED = True
NAME = 'cx_plasma_thin_reversal'
CHAIN = 'plasma'
URL = 'http://127.0.0.1:8545/paper/plasma'
OWN = '0x721c2c3c94f6a5ad72673aefd150a405ce79a1d3'
ROUTER_SWAP = '0x38ed1739'


def topic(signature):
    h = keccak.new(digest_bits=256)
    h.update(signature.encode())
    return '0x' + h.hexdigest()


SWAP = topic('Swap(address,uint256,uint256,uint256,uint256,address)')
SYNC = topic('Sync(uint112,uint112)')
TRANSFER = topic('Transfer(address,address,uint256)')


def words(data):
    s = data[2:]
    if len(s) % 64:
        raise ValueError('unaligned')
    return [int(s[i:i + 64], 16) for i in range(0, len(s), 64)]


def addr(n):
    if not 0 < n < 2 ** 160:
        raise ValueError('address')
    return '0x' + format(n, '040x')


def position(log):
    return tuple(int(log[k], 16) for k in ('blockNumber', 'transactionIndex', 'logIndex'))


def decode_swap(log):
    a, b, c, d = words(log['data'])
    if a and d and not b and not c:
        return 1, a, d
    if b and c and not a and not d:
        return -1, b, c
    return None


def flow(receipt, owner):
    changes = {}
    for log in receipt['logs']:
        t = log.get('topics', [])
        if len(t) != 3 or t[0].lower() != TRANSFER:
            continue
        sender, recipient = ['0x' + x[-40:].lower() for x in t[1:]]
        if owner not in (sender, recipient):
            continue
        token = log['address'].lower()
        amount = int(log['data'], 16)
        changes[token] = changes.get(token, 0) + amount * (int(recipient == owner) - int(sender == owner))
    return {k: v for k, v in changes.items() if v}


def step(state: dict) -> dict:
    start = time.monotonic()
    deadline = start + 45
    session = requests.Session()
    session.trust_env = False
    out = {'opportunities': 0, 'est_net_usd': 0.0, 'positive': 0, 'errors': 0, 'sim_ok': 0, 'sim_net_usd': None, 'calldata': None, 'chain': CHAIN, 'mode': 'historical_scout', 'rpc_calls': 0, 'blocks_scanned': 0, 'pools': 0, 'shocks': 0, 'reversals': 0, 'closed_cycles': 0, 'competitors': 0, 'samples': [], 'simulations': [], 'race': 'unknown'}

    def remaining():
        left = deadline - time.monotonic()
        if left < 1.0:
            raise TimeoutError('budget')
        return min(3.0, left / 2)

    def rpc(method, params):
        if out['rpc_calls'] >= 24:
            raise TimeoutError('rpc_budget')
        timeout = remaining()
        out['rpc_calls'] += 1
        r = session.post(URL, headers={'X-QD-Caller': NAME}, json={'jsonrpc': '2.0', 'id': out['rpc_calls'], 'method': method, 'params': params}, timeout=(timeout, timeout), allow_redirects=False)
        r.raise_for_status()
        j = r.json()
        if j.get('error') or j.get('result') is None:
            raise ValueError('rpc_' + method)
        return j['result']

    def call(to, data, block):
        return rpc('eth_call', [{'to': to, 'data': data}, hex(block)])

    try:
        head = int(rpc('eth_blockNumber', []), 16) - 3
        previous = int(state.get('last', head - 180))
        if previous >= head:
            return out
        first = max(1, previous + 1, head - 179)
        out['skipped_blocks'] = max(0, first - previous - 1)
        begin = max(1, first - 4)
        logs = rpc('eth_getLogs', [{'fromBlock': hex(begin), 'toBlock': hex(head), 'topics': [[SYNC, SWAP]]}])
        if len(logs) > 5000:
            raise ValueError('log_limit')
        logs = sorted((x for x in logs if not x.get('removed')), key=position)
        out['blocks_scanned'] = head - first + 1
        out['head'] = head
        syncs = {}
        events = {}
        for log in logs:
            pool = log['address'].lower()
            pos = position(log)
            txh = log['transactionHash'].lower()
            if log['topics'][0].lower() == SYNC:
                reserves = words(log['data'])
                if len(reserves) == 2 and min(reserves) > 0:
                    syncs[pool] = (txh, pos, reserves)
                continue
            pair = syncs.pop(pool, None)
            swap = decode_swap(log)
            if not pair or pair[0] != txh or pair[1] >= pos or not swap:
                continue
            direction, amount_in, amount_out = swap
            r0, r1 = pair[2]
            if direction == 1:
                x, y = r0 - amount_in, r1 + amount_out
            else:
                x, y = r0 + amount_out, r1 - amount_in
            if min(x, y) <= 0:
                continue
            before = y / x
            after = r1 / r0
            move = after / before - 1
            events.setdefault(pool, []).append((pos, txh, direction, before, after, move))
        out['pools'] = len(events)
        candidates = []
        for pool, rows in events.items():
            for i, shock in enumerate(rows):
                pos, txh, direction, before, after, move = shock
                if abs(move) < 0.03 or abs(move) > 0.75:
                    continue
                if pos[0] >= first:
                    out['shocks'] += 1
                for nxt in rows[i + 1:]:
                    gap = nxt[0][0] - pos[0]
                    if gap > 3:
                        break
                    if nxt[1] == txh or nxt[2] == direction:
                        continue
                    recovery = 1 - abs(nxt[4] / before - 1) / abs(move)
                    if recovery <= 0:
                        continue
                    if nxt[0][0] >= first:
                        candidates.append((abs(move), pool, shock, nxt, recovery))
                    break
        out['reversals'] = len(candidates)
        state['last'] = head
        seen = set()
        owners = set()
        for magnitude, pool, shock, rev, recovery in sorted(candidates, reverse=True):
            if len(seen) >= 4 or time.monotonic() > deadline - 5:
                break
            txh = rev[1]
            if txh in seen:
                continue
            seen.add(txh)
            sample = {'pool': pool, 'shock_tx': shock[1], 'tx': txh, 'shock_block': shock[0][0], 'block': rev[0][0], 'tx_index': rev[0][1], 'move_pct': round(shock[5] * 100, 4), 'recovery_pct': round(recovery * 100, 4), 'reverse_after_blocks': rev[0][0] - shock[0][0], 'recovered_after_blocks': rev[0][0] - shock[0][0] if recovery >= 0.9 else None, 'race': 'unknown'}
            out['samples'].append(sample)
            try:
                tx = rpc('eth_getTransactionByHash', [txh])
                receipt = rpc('eth_getTransactionReceipt', [txh])
                if int(receipt['status'], 16) != 1 or int(receipt['blockNumber'], 16) != rev[0][0] or receipt['blockHash'] != tx['blockHash']:
                    continue
                owner = tx['from'].lower()
                target = (tx.get('to') or '').lower()
                data = tx.get('input', '0x').lower()
                sample.update({'sender': owner, 'to': target, 'selector': data[:10]})
                owners.add(owner)
                balances = flow(receipt, owner)
                gas = int(receipt['gasUsed'], 16) * int(receipt['effectiveGasPrice'], 16)
                sample['gas_wei'] = str(gas)
                sample['token_deltas_raw'] = {k: str(v) for k, v in list(balances.items())[:8]}
                if int(tx['value'], 16) or len(balances) != 1 or min(balances.values()) <= 0:
                    continue
                other_pools = {l['address'].lower() for l in receipt['logs'] if l.get('topics') and l['topics'][0].lower() == SWAP and l['address'].lower() != pool}
                if not other_pools:
                    continue
                sample['other_pools'] = sorted(other_pools)[:4]
                sample['classification'] = 'positive_token_flow_unpriced'
                out['closed_cycles'] += 1
                if data[:10] != ROUTER_SWAP or len(data) > 1034:
                    continue
                args = words('0x' + data[10:])
                if len(args) < 9 or args[2] != 160 or args[5] not in (3, 4, 5) or len(args) != 6 + args[5]:
                    continue
                path = [addr(n) for n in args[6:]]
                token = path[0]
                if path[-1] != token or token not in balances or addr(args[3]) != owner or args[0] <= 0 or args[1] <= args[0]:
                    continue
                if len(set(path[:-1])) != len(path) - 1:
                    continue
                decimals = int(call(token, '0x313ce567', head), 16)
                if not 0 <= decimals <= 24:
                    continue
                wrapped = addr(int(call(target, '0xad5c4648', head), 16))
                keys = list(dict.fromkeys([CHAIN + ':' + token, CHAIN + ':' + wrapped]))
                timeout = remaining()
                price_response = session.get('https://coins.llama.fi/prices/current/' + ','.join(keys), timeout=(timeout, timeout), allow_redirects=False)
                price_response.raise_for_status()
                prices = price_response.json()['coins']
                now = int(time.time())
                if any(k not in prices or abs(now - int(prices[k].get('timestamp', 0))) > 900 or float(prices[k].get('confidence', 0)) < 0.9 for k in keys):
                    continue
                price = float(prices[CHAIN + ':' + token]['price'])
                native = float(prices[CHAIN + ':' + wrapped]['price'])
                if not (0 < price < 1e8 and 0 < native < 1e8):
                    continue
                scale = 10 ** decimals
                amount_usd = args[0] * price / scale
                if not 0.1 <= amount_usd <= 100:
                    continue
                sample['historical_net_usd'] = round(balances[token] * price / scale - gas * native / 1e18, 8)
                sample['price_basis'] = 'current_approximation'
                if sample['historical_net_usd'] <= 0:
                    continue
                gas_price = int(rpc('eth_gasPrice', []), 16)
                gas_limit = 450000
                gas_cost = gas_limit * gas_price * native / 1e18
                if gas_price <= 0 or gas_cost > 0.25:
                    continue
                args[1] = max(args[1], args[0] + int(gas_cost * scale / price) + 1)
                args[3] = int(OWN, 16)
                args[4] = now + 90
                calldata = ROUTER_SWAP + ''.join(format(n, '064x') for n in args)
                request = {'from': OWN, 'to': target, 'data': calldata, 'value': '0x0', 'gas': hex(gas_limit), 'gasPrice': hex(gas_price)}
                summary = {'to': target, 'from': OWN, 'selector': ROUTER_SWAP, 'amount_in': str(args[0]), 'min_out': str(args[1]), 'path': path, 'deadline': args[4], 'gas': gas_limit, 'gas_price': str(gas_price), 'bytes': (len(calldata) - 2) // 2}
                sim = {'block': head, 'observed_at': now, 'calldata': summary, 'sim_ok': False, 'sim_net_usd': None, 'race': 'unknown'}
                out['simulations'].append(sim)
                out['calldata'] = summary
                out['opportunities'] += 1
                try:
                    result = words(rpc('eth_call', [request, hex(head)]))
                    if len(result) != 2 + len(path) or result[0] != 32 or result[1] != len(path) or result[2] != args[0] or result[-1] < args[1]:
                        sim['reason'] = 'invalid_return'
                        continue
                    sim['sim_ok'] = True
                    out['sim_ok'] += 1
                    sim['quoted_net_usd'] = round((result[-1] - args[0]) * price / scale - gas_cost, 8)
                    sim['reason'] = 'router_and_recipient_delta_unverified'
                except ValueError:
                    sim['reason'] = 'revert_or_rpc_error'
                    out['errors'] += 1
            except TimeoutError:
                out['budget_exhausted'] = True
                break
            except Exception as exc:
                out['errors'] += 1
                sample['error'] = type(exc).__name__
        out['competitors'] = len(owners)
        out['sampled_txs'] = len(seen)
    except Exception as exc:
        out['errors'] += 1
        out['error'] = type(exc).__name__
    finally:
        session.close()
        out['elapsed_sec'] = round(time.monotonic() - start, 3)
    return out
