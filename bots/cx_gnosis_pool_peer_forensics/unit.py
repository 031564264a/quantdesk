"""Gnosis paper scout for distinct callers of verified swap pools."""
import time
import math
import requests
from Crypto.Hash import keccak

INTERVAL_SEC = 900
ENABLED = True
NAME = 'cx_gnosis_pool_peer_forensics'
RPC = 'http://127.0.0.1:8545/paper/gnosis'
EARNER = '0x5f886cb39071b8e28ce68440a0d309e925df6ab3'
TARGET = '0x6a000f20005980200259b80c5102003040001068'
SELECTOR = '0xe3ead59e'
OWN = '0x721c2c3c94f6a5ad72673aefd150a405ce79a1d3'
SEEDS = ['0xaa0d390b8b12984bf06ca947cb90e41d1efe6bc2c2862c03b0f0b4c10258febc', '0x673a197586112ad3e67dfef21a092c6dda77b4eee792108cb8ed9b35c3a142b8', '0x0e69d0b680a0bfe43d1680124da6a693efc8742ca8cf01b2049eeaa000fd4a54', '0x42a85a07405d17286df920fc637b8d29fab5848ccf69f54af835c639e65c47d8', '0x7db625eaeb619265ecd718e21b304e923b3eb55cbc50cd673027cbcf9d0acd1f']
ZERO = '0x' + '0' * 40


def topic(signature):
    h = keccak.new(digest_bits=256)
    h.update(signature.encode())
    return '0x' + h.hexdigest()


TRANSFER = topic('Transfer(address,address,uint256)')
SWAPS = [topic(s) for s in ['Swap(address,uint256,uint256,uint256,uint256,address)', 'Swap(address,address,int256,int256,uint160,uint128,int24)', 'Swap(bytes32,address,address,uint256,uint256)', 'TokenExchange(address,int128,uint256,int128,uint256)']]
LIQUIDITY = [topic(s) for s in ['Mint(address,uint256,uint256)', 'Burn(address,uint256,uint256,address)', 'Mint(address,address,int24,int24,uint128,uint256,uint256)', 'Burn(address,int24,int24,uint128,uint256,uint256)']]


def integer(v):
    return int(v, 16) if isinstance(v, str) else int(v)


def address(v):
    return '0x' + v[-40:].lower()


def flows(receipt, sender):
    delta = {}
    sequence = []
    pools = []
    reject = False
    for log in sorted(receipt.get('logs', []), key=lambda x: integer(x['logIndex'])):
        topics = log.get('topics', [])
        if not topics:
            continue
        sig = topics[0].lower()
        token = log['address'].lower()
        idx = integer(log['logIndex'])
        if sig in SWAPS:
            pools.append(token)
            sequence.append([idx, 'swap', token])
        elif sig in LIQUIDITY:
            reject = True
            sequence.append([idx, 'liquidity', token])
        elif sig == TRANSFER and len(topics) >= 3:
            src, dst = address(topics[1]), address(topics[2])
            if sender not in (src, dst):
                continue
            if len(topics) != 3 or len(log.get('data', '')) != 66 or ZERO in (src, dst):
                reject = True
                continue
            amount = integer(log['data'])
            change = amount * (int(dst == sender) - int(src == sender))
            delta[token] = delta.get(token, 0) + change
            sequence.append([idx, 'transfer', token, str(change)])
    return {k: v for k, v in delta.items() if v}, pools, sequence[:20], reject


def step(state: dict) -> dict:
    deadline = time.monotonic() + 46
    result = {'opportunities': 0, 'est_net_usd': 0.0, 'positive': 0, 'errors': 0}
    latest = {'mode': 'scout_only', 'sim_ok': False, 'sim_net_usd': None, 'calldata': None, 'race': 'unknown', 'rpc_calls': 0, 'samples': [], 'excluded': {}, 'observed_positive': 0}
    result['latest'] = latest
    session = requests.Session()
    session.trust_env = False

    def remaining():
        left = deadline - time.monotonic()
        if left < 1.5:
            raise TimeoutError('step_budget')
        return min(3.0, left / 2)

    def rpc(method, params):
        timeout = remaining()
        latest['rpc_calls'] += 1
        response = session.post(RPC, headers={'X-QD-Caller': NAME}, json={'jsonrpc': '2.0', 'id': latest['rpc_calls'], 'method': method, 'params': params}, timeout=(timeout, timeout), allow_redirects=False)
        response.raise_for_status()
        data = response.json()
        if data.get('error') or data.get('result') is None:
            raise ValueError(method)
        return data['result']

    def exclude(reason):
        counters = latest['excluded']
        counters[reason] = counters.get(reason, 0) + 1

    try:
        pools = state.setdefault('pools', [])
        if not pools:
            for _ in range(2):
                i = state.get('seed_index', 0) % len(SEEDS)
                seed = SEEDS[i]
                receipt = rpc('eth_getTransactionReceipt', [seed])
                tx = rpc('eth_getTransactionByHash', [seed])
                state['seed_index'] = i + 1
                if integer(receipt['status']) != 1 or tx['from'].lower() != EARNER or (tx.get('to') or '').lower() != TARGET or not tx['input'].lower().startswith(SELECTOR):
                    exclude('seed_mismatch')
                    continue
                _, found, sequence, _ = flows(receipt, EARNER)
                pools.extend(list(dict.fromkeys(found))[:3])
                latest['seed_sequence'] = sequence
                if pools:
                    state['seed_hash'] = seed
                    break
        latest['pools'] = list(pools)
        latest['seed_hash'] = state.get('seed_hash')
        if not pools:
            latest['status'] = 'no_recognized_seed_swap'
            return result
        head = integer(rpc('eth_blockNumber', [])) - 3
        start = max(0, head - 79, state.get('last_block', -1) + 1)
        if start > head:
            latest['status'] = 'no_new_blocks'
            return result
        latest['range'] = [start, head]
        logs = rpc('eth_getLogs', [{'fromBlock': hex(start), 'toBlock': hex(head), 'address': pools, 'topics': [SWAPS]}])
        logs = sorted([x for x in logs if not x.get('removed')], key=lambda x: (integer(x['blockNumber']), integer(x['transactionIndex']), integer(x['logIndex'])))
        previous = {}
        context = {}
        hashes = []
        for log in logs:
            key = (log['blockNumber'], log['address'].lower())
            h = log['transactionHash'].lower()
            if h not in context:
                hashes.append(h)
                context[h] = None
            if key in previous and previous[key][0] != h:
                context[h] = previous[key]
            previous[key] = [h, integer(log['transactionIndex'])]
        latest['swap_txs'] = len(hashes)
        chosen = sorted(reversed(hashes), key=lambda h: context[h] is None)[:4]
        latest['unsampled'] = len(hashes) - len(chosen)
        rows = []
        for h in chosen:
            if deadline - time.monotonic() < 13:
                exclude('time_budget')
                break
            tx = rpc('eth_getTransactionByHash', [h])
            sender = tx['from'].lower()
            target = (tx.get('to') or '').lower()
            data = tx.get('input', '0x').lower()
            if sender in (EARNER, OWN) or not target or target == TARGET or len(data) < 10 or data[:10] == SELECTOR:
                exclude('seed_or_missing_selector')
                continue
            if integer(tx['value']) != 0:
                exclude('native_value')
                continue
            receipt = rpc('eth_getTransactionReceipt', [h])
            if integer(receipt['status']) != 1 or receipt['blockHash'] != tx['blockHash']:
                exclude('receipt_mismatch')
                continue
            delta, routes, sequence, reject = flows(receipt, sender)
            if reject or not set(routes).intersection(pools) or len(routes) < 2 or len(delta) > 5 or not any(v < 0 for v in delta.values()) or not any(v > 0 for v in delta.values()):
                exclude('incomplete_or_non_swap_flow')
                continue
            gas = integer(receipt['gasUsed']) * integer(receipt['effectiveGasPrice']) / 1e18
            rows.append({'hash': h, 'sender': sender, 'target': target, 'selector': data[:10], 'bytes': (len(data) - 2) // 2, 'block': integer(receipt['blockNumber']), 'index': integer(receipt['transactionIndex']), 'previous_pool_swap': context[h], 'pools': routes[:8], 'sequence': sequence, 'delta': delta, 'gas_native': gas})
        if rows:
            tokens = sorted({token for row in rows for token in row['delta']})
            keys = ['gnosis:' + token for token in tokens] + ['coingecko:xdai']
            timeout = remaining()
            response = session.get('https://coins.llama.fi/prices/current/' + ','.join(keys), timeout=(timeout, timeout), allow_redirects=False)
            response.raise_for_status()
            prices = {k.lower(): v for k, v in response.json()['coins'].items()}

            def price(key):
                info = prices.get(key, {})
                p = float(info.get('price', 0))
                if not math.isfinite(p) or p <= 0 or float(info.get('confidence', 0)) < 0.9 or abs(time.time() - int(info.get('timestamp', 0))) > 1800:
                    raise ValueError('unpriced')
                return p

            for row in rows:
                try:
                    values = []
                    for token, amount in row['delta'].items():
                        key = 'gnosis:' + token
                        p = price(key)
                        decimals = int(prices[key]['decimals'])
                        if not 0 <= decimals <= 36:
                            raise ValueError('decimals')
                        values.append(amount * p / (10 ** decimals))
                    gas_usd = row['gas_native'] * price('coingecko:xdai')
                    spent = -sum(x for x in values if x < 0)
                    received = sum(x for x in values if x > 0)
                    if not 1 <= spent <= 300 or received > 330:
                        exclude('outside_small_size')
                        continue
                    net = received - spent - gas_usd
                    row['observed_mark_usd'] = round(net, 6)
                    row['spent_usd'] = round(spent, 6)
                    row['gas_usd'] = round(gas_usd, 8)
                    row['delta'] = {k: str(v) for k, v in row['delta'].items()}
                    row['cause'] = 'prior_same_block_swap_unconfirmed' if row['previous_pool_swap'] else 'unknown'
                    row['native_trace_verified'] = False
                    latest['samples'].append(row)
                    latest['observed_positive'] += int(net > 0)
                except (ValueError, KeyError, TypeError, OverflowError):
                    exclude('missing_or_stale_price')
        latest['samples'].sort(key=lambda x: x['observed_mark_usd'], reverse=True)
        latest['distinct_senders'] = len({x['sender'] for x in latest['samples']})
        latest['status'] = 'observed_only'
        latest['detected_at'] = int(time.time())
        state['last_block'] = head
    except TimeoutError:
        latest['status'] = 'time_budget'
        result['errors'] += 1
    except Exception as exc:
        latest['status'] = 'read_error'
        latest['error_type'] = type(exc).__name__
        result['errors'] += 1
    finally:
        session.close()
    return result
