import time
import requests
from Crypto.Hash import keccak

INTERVAL_SEC = 600
ENABLED = True
NAME = 'cx_unichain_own_call'
RPC = 'http://127.0.0.1:8545/paper/unichain'
OWN = '0x721c2c3c94f6a5ad72673aefd150a405ce79a1d3'
PREFIX = '0x2ab62fc2'
PEERS = ('0x1f98400000000000000000000000000000000004', '0x5d3e7f5da38fbf476e8b36e3b90d02fc4c1a08c3')
TOKENS = ('0x078d782b760474a361dda0af3839290b0ef57ad6', '0x15d0e0c55a3e7ee67152ad7e89acf164253ff68d')
SELECTORS = ('0x44852024', '0x3df04d71')
TRANSFER = '0x' + keccak.new(digest_bits=256, data=b'Transfer(address,address,uint256)').hexdigest()
ZERO = '0x' + '0' * 40


def topic(addr):
    return '0x' + addr[2:].rjust(64, '0')


def address(word):
    return '0x' + word[-40:].lower()


def flows(logs, owner):
    delta = {t: 0 for t in TOKENS}
    peers = set()
    unknown = False
    for log in logs:
        ts = log.get('topics', [])
        if len(ts) < 3 or ts[0].lower() != TRANSFER:
            continue
        a, b = address(ts[1]), address(ts[2])
        if owner not in (a, b):
            continue
        token = log['address'].lower()
        if token not in delta or len(ts) != 3:
            unknown = True
            continue
        n = int(log['data'], 16)
        if a == owner:
            delta[token] -= n
            peers.add(b)
        if b == owner:
            delta[token] += n
            peers.add(a)
    return delta, peers, unknown


def step(state: dict) -> dict:
    start = time.monotonic()
    deadline = start + 48
    latest = {'sim_ok': False, 'sim_net_usd': None, 'calldata': None, 'race': 'unknown', 'status': 'scanning', 'blocks_scanned': 0, 'rpc_calls': 0, 'source_matches': 0, 'bridge_confirmed': False}
    result = {'opportunities': 0, 'est_net_usd': 0.0, 'positive': 0, 'errors': 0, 'latest': latest}
    seen = state.setdefault('seen', [])

    def budget():
        left = deadline - time.monotonic()
        if left < 2:
            raise TimeoutError('step_budget')
        return min(4.0, left / 2)

    def rpc(method, params):
        timeout = budget()
        latest['rpc_calls'] += 1
        response = requests.post(RPC, headers={'X-QD-Caller': NAME}, json={'jsonrpc': '2.0', 'id': latest['rpc_calls'], 'method': method, 'params': params}, timeout=(min(1.0, timeout), timeout), allow_redirects=False)
        response.raise_for_status()
        obj = response.json()
        if 'error' in obj:
            err = obj['error']
            raise ValueError(str(err.get('code')) + ':' + str(err.get('message', ''))[:100])
        if obj.get('result') is None:
            raise ValueError('missing_result')
        return obj['result']

    def prices():
        keys = ['unichain:' + t for t in TOKENS] + ['coingecko:ethereum']
        response = requests.get('https://coins.llama.fi/prices/current/' + ','.join(keys), timeout=(1, budget()), allow_redirects=False)
        response.raise_for_status()
        coins = response.json()['coins']
        values = []
        for key in keys:
            coin = coins[key]
            p = float(coin['price'])
            if not 0 < p < 100000000 or abs(time.time() - float(coin['timestamp'])) > 900 or float(coin.get('confidence', 1)) < 0.9:
                raise ValueError('unusable_price')
            values.append(p)
        return values

    try:
        head = int(rpc('eth_blockNumber', []), 16)
        end = head - 2
        previous = int(state.get('cursor', end - 64))
        if previous >= end:
            latest['status'] = 'no_new_blocks'
            return result
        first = max(previous + 1, end - 95)
        latest['skipped_blocks'] = max(0, first - previous - 1)
        latest['observed_at'] = int(time.time())
        latest['observed_block'] = head
        candidates = {}
        peer_topics = [topic(p) for p in PEERS]
        for ts in ([TRANSFER, peer_topics], [TRANSFER, None, peer_topics]):
            logs = rpc('eth_getLogs', [{'fromBlock': hex(first), 'toBlock': hex(end), 'address': list(TOKENS), 'topics': ts}])
            for log in logs:
                if log.get('removed') or len(log.get('topics', [])) != 3:
                    continue
                a, b = address(log['topics'][1]), address(log['topics'][2])
                matches = [x for x in (a, b) if x.startswith(PREFIX)]
                if not matches:
                    continue
                h = log['transactionHash'].lower()
                if h not in seen:
                    candidates[h] = (int(log['blockNumber'], 16), matches[0])
        latest['blocks_scanned'] = end - first + 1
        latest['candidate_txs'] = len(candidates)
        latest['status'] = 'no_matching_transfer'
        pending = state.get('pending', [])
        queue = [(h, v[0], v[1]) for h, v in sorted(candidates.items(), key=lambda kv: kv[1][0], reverse=True)]
        queue += [tuple(x) for x in pending if x[0] not in candidates and x[0] not in seen and end - int(x[1]) <= 600]
        state['pending'] = queue[:24]
        state['cursor'] = end
        for h, block, earner in queue[:3]:
            if deadline - time.monotonic() < 12:
                latest['status'] = 'budget_deferred'
                break
            tx = rpc('eth_getTransactionByHash', [h])
            target = (tx.get('to') or '').lower()
            data = tx.get('input', '').lower()
            sender = tx['from'].lower()
            if sender != earner or not sender.startswith(PREFIX) or data[:10] not in SELECTORS or target in (ZERO, OWN, sender) or len(target) != 42 or int(tx.get('value', '0x0'), 16) != 0 or len(data) > 8194:
                seen.append(h)
                latest['status'] = 'source_identity_or_call_mismatch'
                continue
            if state.get('earner') and state['earner'] != sender:
                seen.append(h)
                latest['status'] = 'prefix_collision'
                continue
            receipt = rpc('eth_getTransactionReceipt', [h])
            if int(receipt['status'], 16) != 1 or int(receipt['blockNumber'], 16) != block or receipt['blockHash'].lower() != tx['blockHash'].lower():
                seen.append(h)
                latest['status'] = 'source_receipt_mismatch'
                continue
            source, peers, unknown = flows(receipt['logs'], sender)
            if unknown or not peers.intersection(PEERS) or source[TOKENS[0]] * source[TOKENS[1]] >= 0:
                seen.append(h)
                latest['status'] = 'source_flows_unverified'
                continue
            state['earner'] = sender
            latest['source_matches'] += 1
            latest['source_tx'] = h
            latest['source_block'] = block
            latest['source_index'] = int(receipt['transactionIndex'], 16)
            latest['earner'] = sender
            latest['calldata'] = {'to': target, 'selector': data[:10], 'bytes': (len(data) - 2) // 2, 'keccak': '0x' + keccak.new(digest_bits=256, data=bytes.fromhex(data[2:])).hexdigest(), 'value': 0, 'from': OWN}
            if sender[2:] in data[10:]:
                latest['status'] = 'source_recipient_embedded'
                seen.append(h)
                continue
            decimals = []
            for token in TOKENS:
                d = int(rpc('eth_call', [{'to': token, 'data': '0x313ce567'}, hex(head)]), 16)
                if not 0 <= d <= 24:
                    raise ValueError('invalid_decimals')
                decimals.append(d)
            px = prices()
            source_in = sum(max(0, -source[t]) * px[i] / 10 ** decimals[i] for i, t in enumerate(TOKENS))
            latest['source_input_usd'] = round(source_in, 6)
            if not 0 < source_in <= 100:
                seen.append(h)
                latest['status'] = 'outside_small_size'
                continue
            gasprice = int(rpc('eth_gasPrice', []), 16)
            if gasprice <= 0:
                raise ValueError('invalid_gas_price')
            call = {'from': OWN, 'to': target, 'data': data, 'value': '0x0', 'gas': hex(450000), 'gasPrice': hex(gasprice)}
            result['opportunities'] += 1
            latest['calldata']['gas_limit'] = 450000
            latest['calldata']['gas_price_wei'] = gasprice
            latest['simulation_block'] = head
            try:
                rpc('eth_call', [call, hex(head)])
            except ValueError as exc:
                if 'revert' in str(exc).lower() or 'insufficient funds' in str(exc).lower():
                    latest['status'] = 'own_call_reverted'
                    latest['reason'] = str(exc)[:120]
                    seen.append(h)
                    break
                raise
            latest['sim_ok'] = True
            latest['status'] = 'call_ok_flows_pending'
            seen.append(h)
            try:
                simulated = rpc('eth_simulateV1', [{'blockStateCalls': [{'calls': [call]}], 'validation': False, 'traceTransfers': True}, hex(head)])
            except ValueError as exc:
                latest['status'] = 'simulation_logs_unavailable'
                latest['reason'] = str(exc)[:120]
                result['errors'] += 1
                break
            entry = simulated[0]['calls'][0]
            if int(entry.get('status', '0x0'), 16) != 1:
                latest['status'] = 'simulation_disagrees'
                break
            delta, own_peers, extra = flows(entry.get('logs', []), OWN)
            if extra or not own_peers.intersection(PEERS) or delta[TOKENS[0]] * delta[TOKENS[1]] >= 0:
                latest['status'] = 'own_flows_unverified'
                break
            usd = [delta[t] * px[i] / 10 ** decimals[i] for i, t in enumerate(TOKENS)]
            spent = -sum(min(0, x) for x in usd)
            latest['own_input_usd'] = round(spent, 6)
            latest['own_token_delta_raw'] = {k: str(v) for k, v in delta.items()}
            if not 0 < spent <= 100 or any(delta[t] * source[t] <= 0 for t in TOKENS):
                latest['status'] = 'own_size_or_direction_mismatch'
                break
            gas = int(entry['gasUsed'], 16)
            if not 21000 <= gas <= 450000:
                raise ValueError('invalid_simulated_gas')
            execution_fee = gas * gasprice * px[2] / 10 ** 18
            latest['execution_gas_usd'] = round(execution_fee, 8)
            latest['gross_mark_usd'] = round(sum(usd), 8)
            latest['status'] = 'l1_fee_pending'
            fee_oracle = '0x420000000000000000000000000000000000000f'
            selector = keccak.new(digest_bits=256, data=b'getL1FeeUpperBound(uint256)').hexdigest()[:8]
            size = (len(data) - 2) // 2 + 256
            upper = int(rpc('eth_call', [{'to': fee_oracle, 'data': '0x' + selector + format(size, '064x')}, hex(head)]), 16)
            if upper <= 0:
                raise ValueError('missing_l1_fee')
            l1 = upper * px[2] / 10 ** 18
            net = sum(usd) - execution_fee - l1
            latest['l1_fee_upper_usd'] = round(l1, 8)
            latest['sim_net_usd'] = round(net, 8)
            latest['status'] = 'own_swap_marked'
            latest['valuation'] = 'token_mark_after_execution_and_l1_fee'
            latest['bridge_net_usd'] = None
            latest['bridge_time_sec'] = None
            latest['bridge_roundtrip_fee_usd'] = None
            latest['pool_depth_usd'] = None
            result['est_net_usd'] = round(net, 8)
            result['positive'] = int(net > 0)
            break
    except Exception as exc:
        result['errors'] += 1
        latest['reason'] = str(exc)[:140]
        if latest['status'] == 'scanning':
            latest['status'] = 'read_error'
    finally:
        state['seen'] = seen[-160:]
        state['pending'] = [x for x in state.get('pending', []) if x[0] not in state['seen']][:24]
        latest['elapsed_sec'] = round(time.monotonic() - start, 3)
    return result
