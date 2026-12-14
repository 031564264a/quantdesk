import time
import requests
from collections import defaultdict
from Crypto.Hash import keccak

INTERVAL_SEC = 900
ENABLED = True
NAME = 'cx_sonic_swap_pool_map'
RPC = 'http://127.0.0.1:8545/paper/sonic'
EARNER = '0x0c56d61464c626d57f5360c865c7bd1edcd09aa3'
TARGET = '0xe4ba08712c404042b8eefc3fdf3b603c977500df'
SELECTOR = '0xc67fe489'
SEEDS = (
    '0xb52b5ebca57721891388525db663a33b313fe5c78229e183a8f70491c6a145c4',
    '0xd059aa018f76ac21ea7c82bb807ccdc2d552baac882437ea5aaaf0ce36c27bd6',
    '0x0e2ceb76aa7a872486f4e35eefdc7eccb329281c38d2c9fb321aa3dac895666f',
)


def topic(signature):
    return '0x' + keccak.new(digest_bits=256, data=signature.encode()).hexdigest()


TRANSFER = topic('Transfer(address,address,uint256)')
SWAPS = {
    topic('Swap(address,uint256,uint256,uint256,uint256,address)'): 'v2',
    topic('Swap(address,address,int256,int256,uint160,uint128,int24)'): 'v3',
}


def step(state: dict) -> dict:
    deadline = time.monotonic() + 45
    calls = 0
    errors = 0
    failures = []
    records = state.setdefault('records', {})
    pool_cache = state.setdefault('pools', {})
    seen = state.setdefault('seen', [])
    queue = state.setdefault('queue', list(SEEDS))
    scanned = 0
    added = 0

    def rpc(method, params):
        nonlocal calls
        remaining = deadline - time.monotonic()
        if remaining < 2 or calls >= 20:
            raise TimeoutError('rpc_budget')
        calls += 1
        timeout = min(3.0, remaining / 3)
        response = requests.post(RPC, headers={'X-QD-Caller': NAME}, json={'jsonrpc': '2.0', 'id': calls, 'method': method, 'params': params}, timeout=(timeout, timeout), allow_redirects=False)
        response.raise_for_status()
        body = response.json()
        if 'error' in body or body.get('result') is None:
            raise ValueError('rpc_result_missing')
        return body['result']

    def token_of(pool, selector, block):
        raw = rpc('eth_call', [{'to': pool, 'data': selector}, block])
        if len(raw) != 66 or int(raw[2:26], 16) != 0 or int(raw, 16) == 0:
            raise ValueError('invalid_token_address')
        return '0x' + raw[-40:].lower()

    def matches(tx):
        return (tx.get('from') or '').lower() == EARNER and (tx.get('to') or '').lower() == TARGET and (tx.get('input') or '').lower().startswith(SELECTOR)

    def inspect(tx, receipt):
        block = receipt['blockNumber']
        flows = defaultdict(int)
        swap_logs = []
        unknown_logs = 0
        for log in receipt.get('logs', []):
            topics = [x.lower() for x in log.get('topics', [])]
            if not topics or log.get('removed'):
                continue
            address = log['address'].lower()
            data = log.get('data', '0x')
            if topics[0] == TRANSFER:
                if len(topics) != 3 or len(data) != 66:
                    unknown_logs += 1
                    continue
                sender = '0x' + topics[1][-40:]
                recipient = '0x' + topics[2][-40:]
                amount = int(data, 16)
                if sender == EARNER:
                    flows[address] -= amount
                if recipient == EARNER:
                    flows[address] += amount
            elif topics[0] in SWAPS:
                family = SWAPS[topics[0]]
                expected = 258 if family == 'v2' else 322
                if len(topics) != 3 or len(data) != expected:
                    unknown_logs += 1
                    continue
                swap_logs.append((address, family, int(log['logIndex'], 16)))
        route = []
        for pool, family, index in swap_logs[:8]:
            if pool not in pool_cache and len(pool_cache) < 32 and calls <= 17:
                try:
                    a = token_of(pool, '0x0dfe1681', block)
                    b = token_of(pool, '0xd21220a7', block)
                    if a != b:
                        pool_cache[pool] = [a, b]
                except (ValueError, requests.RequestException, TimeoutError) as exc:
                    failures.append('pool_' + type(exc).__name__)
            route.append({'pool': pool, 'family': family, 'log_index': index, 'tokens': pool_cache.get(pool, [])})
        route.sort(key=lambda x: x['log_index'])
        calldata = tx['input'].lower()
        gas_price = receipt.get('effectiveGasPrice') or tx.get('gasPrice')
        gas_wei = int(receipt['gasUsed'], 16) * int(gas_price, 16) if gas_price else None
        return {'tx': tx['hash'].lower(), 'block': int(block, 16), 'tx_index': int(receipt['transactionIndex'], 16), 'paid_raw': {k: str(-v) for k, v in flows.items() if v < 0}, 'received_raw': {k: str(v) for k, v in flows.items() if v > 0}, 'native_value_wei': str(int(tx.get('value', '0x0'), 16)), 'gas_wei': str(gas_wei) if gas_wei is not None else None, 'route': route, 'swap_count': len(swap_logs), 'route_truncated': len(swap_logs) > 8, 'unparsed_logs': unknown_logs, 'calldata': {'to': TARGET, 'selector': SELECTOR, 'bytes': (len(calldata) - 2) // 2, 'keccak256': '0x' + keccak.new(digest_bits=256, data=bytes.fromhex(calldata[2:])).hexdigest()}, 'race': 'unknown'}

    try:
        head = int(rpc('eth_blockNumber', []), 16)
        safe = head - 12
        if safe < 0:
            raise ValueError('invalid_head')
        last = state.get('last_sample', -1)
        if safe > last and len(queue) < 12:
            for height in range(max(last + 1, safe - 2), safe + 1):
                if calls >= 5 or time.monotonic() > deadline - 8:
                    break
                block = rpc('eth_getBlockByNumber', [hex(height), True])
                if int(block['number'], 16) != height:
                    raise ValueError('block_mismatch')
                for tx in block['transactions']:
                    if matches(tx):
                        h = tx['hash'].lower()
                        if h not in seen and h not in queue and len(queue) < 16:
                            queue.append(h)
                scanned += 1
                state['last_sample'] = height
        for h in list(queue)[:4]:
            if calls > 17 or time.monotonic() > deadline - 8:
                break
            try:
                tx = rpc('eth_getTransactionByHash', [h])
                if tx['hash'].lower() != h or not matches(tx):
                    queue.remove(h)
                    seen.append(h)
                    failures.append('evidence_mismatch')
                    continue
                if not tx.get('blockNumber') or int(tx['blockNumber'], 16) > safe:
                    continue
                receipt = rpc('eth_getTransactionReceipt', [h])
                if receipt['transactionHash'].lower() != h or receipt['blockHash'].lower() != tx['blockHash'].lower() or receipt['blockNumber'] != tx['blockNumber']:
                    raise ValueError('receipt_mismatch')
                if int(receipt['status'], 16) == 1:
                    records[h] = inspect(tx, receipt)
                    added += 1
                queue.remove(h)
                seen.append(h)
            except TimeoutError:
                break
            except (requests.RequestException, ValueError, KeyError, TypeError, IndexError) as exc:
                failures.append(type(exc).__name__)
                queue.remove(h)
                queue.append(h)
    except TimeoutError:
        failures.append('rpc_budget')
    except (requests.RequestException, ValueError, KeyError, TypeError, IndexError) as exc:
        failures.append(type(exc).__name__)
    state['seen'] = seen[-128:]
    while len(records) > 32:
        del records[next(iter(records))]
    rows = list(records.values())
    both = sum(bool(r['paid_raw'] and r['received_raw']) for r in rows)
    multi = sum(len({p['pool'] for p in r['route'] if p['tokens']}) >= 2 for r in rows)
    errors = len(failures)
    latest = {'mode': 'confirmed_receipt_inventory_only', 'edge': 'unproven', 'sampled_blocks': scanned, 'new_receipts': added, 'retained_receipts': len(rows), 'two_sided_receipts': both, 'multi_pool_receipts': multi, 'verified_pool_count': len(pool_cache), 'pool_tokens': dict(pool_cache), 'recent': rows[-3:], 'queued': len(queue), 'rpc_calls': calls, 'failures': failures[:5], 'sim_ok': None, 'sim_net_usd': None, 'calldata': rows[-1]['calldata'] if rows else None, 'simulation_status': 'inventory_only_no_trade_candidate', 'race': 'unknown'}
    return {'opportunities': 0, 'est_net_usd': 0.0, 'positive': 0, 'errors': errors, 'latest': latest}
