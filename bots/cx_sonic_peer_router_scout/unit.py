import time
import requests
from Crypto.Hash import keccak

INTERVAL_SEC = 900
ENABLED = True
NAME = 'cx_sonic_peer_router_scout'
RPC = 'http://127.0.0.1:8545/paper/sonic'
HEADERS = {'X-QD-Caller': NAME}
PEER = '0x324963c267c354c7660ce8ca3f5f167e05649970'
USDC = '0x29219dd400f2bf60e5a23d13be72b486d4038894'
WS = '0x039e2fb66102314ce7b64ce5ce3e5183bc94ad38'
KNOWN = {'0x5543c6176feb9b4b179078205d7c29eea2e2d695', '0xe4ba08712c404042b8eefc3fdf3b603c977500df'}
ZERO = '0x' + '0' * 40


def topic(signature):
    h = keccak.new(digest_bits=256)
    h.update(signature.encode())
    return '0x' + h.hexdigest()


TRANSFER = topic('Transfer(address,address,uint256)')
SWAPS = {topic('Swap(address,uint256,uint256,uint256,uint256,address)'), topic('Swap(address,address,int256,int256,uint160,uint128,int24)')}
EXCLUDE = {topic('Mint(address,uint256,uint256)'), topic('Burn(address,uint256,uint256,address)'), topic('Mint(address,address,int24,int24,uint128,uint256,uint256)'), topic('Burn(address,int24,int24,uint128,uint256,uint256)'), topic('Deposit(address,uint256)'), topic('Withdrawal(address,uint256)')}


def address(word):
    return '0x' + word[-40:].lower()


def word(addr):
    return '0x' + addr[2:].rjust(64, '0')


def step(state: dict) -> dict:
    deadline = time.monotonic() + 43
    latest = {'mode': 'scout_only', 'sim_ok': False, 'sim_net_usd': None, 'calldata': None, 'race': 'unknown', 'candidates': [], 'rpc_calls': 0, 'blocks_scanned': 0, 'receipts_checked': 0, 'excluded_known': 0, 'excluded_ambiguous': 0, 'priced_observations': 0}
    result = {'opportunities': 0, 'est_net_usd': 0.0, 'positive': 0, 'errors': 0, 'latest': latest}
    def timeout():
        left = deadline - time.monotonic()
        if left < 1.5:
            raise TimeoutError('step_budget')
        return min(3.0, left / 2)
    def rpc(method, params):
        latest['rpc_calls'] += 1
        r = requests.post(RPC, headers=HEADERS, json={'jsonrpc': '2.0', 'id': latest['rpc_calls'], 'method': method, 'params': params}, timeout=timeout(), allow_redirects=False)
        r.raise_for_status()
        j = r.json()
        if j.get('error') or j.get('result') is None:
            raise ValueError(method)
        return j['result']
    def err(exc):
        result['errors'] += 1
        latest['last_error'] = type(exc).__name__ + ':' + str(exc)[:100]
    try:
        head = int(rpc('eth_blockNumber', []), 16) - 3
        latest['head'] = head
        latest['observed_at'] = int(time.time())
        start = max(0, head - 299, int(state.get('cursor', head - 300)) + 1)
        queue = state.setdefault('queue', [])
        if start <= head:
            logs = rpc('eth_getLogs', [{'address': USDC, 'fromBlock': hex(start), 'toBlock': hex(head), 'topics': [TRANSFER, None, word(PEER)]}])
            latest['blocks_scanned'] = head - start + 1
            latest['peer_transfers'] = len(logs)
            existing = set(queue) | set(state.get('seen', []))
            for log in sorted(logs, key=lambda x: (int(x['blockNumber'], 16), int(x['logIndex'], 16)), reverse=True):
                txh = log['transactionHash'].lower()
                amount = int(log['data'], 16)
                if not log.get('removed') and 1000000 <= amount <= 300000000 and txh not in existing:
                    queue.append(txh)
                    existing.add(txh)
            latest['queue_dropped'] = max(0, len(queue) - 40)
            del queue[40:]
            state['cursor'] = head
        records = state.setdefault('records', [])
        now = int(time.time())
        records[:] = [x for x in records if now - x['at'] < 86400][-200:]
        prices = None
        if queue:
            url = 'https://coins.llama.fi/prices/current/sonic:' + USDC + ',sonic:' + WS
            try:
                response = requests.get(url, timeout=timeout(), allow_redirects=False)
                response.raise_for_status()
                coins = {k.lower(): v for k, v in response.json()['coins'].items()}
                p = [coins['sonic:' + a] for a in (USDC, WS)]
                if all(float(x['price']) > 0 and abs(now - int(x['timestamp'])) <= 600 and float(x.get('confidence', 0)) >= 0.8 for x in p):
                    prices = [float(x['price']) for x in p]
            except Exception as exc:
                err(exc)
        latest['price_ok'] = prices is not None
        for _ in range(min(4, len(queue))):
            if time.monotonic() > deadline - 8:
                break
            txh = queue[0]
            try:
                tx = rpc('eth_getTransactionByHash', [txh])
                target = (tx.get('to') or '').lower()
                sender = tx['from'].lower()
                data = tx.get('input', '0x').lower()
                if target in KNOWN:
                    latest['excluded_known'] += 1
                elif target and target not in (USDC, WS, PEER) and len(data) >= 10 and int(tx['value'], 16) == 0:
                    receipt = rpc('eth_getTransactionReceipt', [txh])
                    latest['receipts_checked'] += 1
                    block = int(receipt['blockNumber'], 16)
                    valid = int(receipt['status'], 16) == 1 and receipt['blockHash'] == tx['blockHash'] and block <= head
                    delta = {USDC: 0, WS: 0}
                    swaps = []
                    flow = []
                    for log in sorted(receipt['logs'], key=lambda x: int(x['logIndex'], 16)):
                        topics = [t.lower() for t in log.get('topics', [])]
                        if not topics:
                            continue
                        token = log['address'].lower()
                        if topics[0] in EXCLUDE:
                            valid = False
                        if topics[0] in SWAPS:
                            swaps.append(token)
                            flow.append('swap:' + token)
                        if topics[0] != TRANSFER or len(topics) < 3:
                            continue
                        src, dst = address(topics[1]), address(topics[2])
                        if sender not in (src, dst):
                            continue
                        if token not in delta or len(topics) != 3 or ZERO in (src, dst):
                            valid = False
                            continue
                        amount = int(log['data'], 16)
                        delta[token] += amount * (int(dst == sender) - int(src == sender))
                        flow.append(('in:' if dst == sender else 'out:') + token + ':' + str(amount))
                    if not valid or PEER not in swaps or not (1000000 <= -delta[USDC] <= 300000000 and delta[WS] > 0):
                        latest['excluded_ambiguous'] += 1
                    else:
                        gas = int(receipt['gasUsed'], 16) * int(receipt['effectiveGasPrice'], 16)
                        row = {'at': now, 'block': block, 'index': int(receipt['transactionIndex'], 16), 'tx': txh, 'sender': sender, 'to': target, 'selector': data[:10], 'calldata_bytes': (len(data) - 2) // 2, 'usdc_spent': -delta[USDC] / 1e6, 'ws_received': delta[WS] / 1e18, 'flow': flow[:10], 'observed_net_usd': None, 'native_checked': False}
                        if prices is not None:
                            before = int(rpc('eth_getBalance', [sender, hex(block - 1)]), 16)
                            after = int(rpc('eth_getBalance', [sender, hex(block)]), 16)
                            if before - after == gas:
                                row['native_checked'] = True
                                row['observed_net_usd'] = round(delta[USDC] / 1e6 * prices[0] + (delta[WS] - gas) / 1e18 * prices[1], 8)
                                latest['priced_observations'] += 1
                        records.append(row)
                        latest['candidates'].append(row)
                state['seen'] = (state.get('seen', []) + [txh])[-256:]
                queue.pop(0)
            except Exception as exc:
                err(exc)
                queue.append(queue.pop(0))
                if isinstance(exc, TimeoutError):
                    break
        groups = {}
        for row in records:
            key = (row['sender'], row['to'], row['selector'])
            group = groups.setdefault(key, {'sender': key[0], 'to': key[1], 'selector': key[2], 'txs': 0, 'priced_txs': 0, 'positive_txs': 0, 'sample_tx': row['tx']})
            group['txs'] += 1
            if row['observed_net_usd'] is not None:
                group['priced_txs'] += 1
                group['positive_txs'] += int(row['observed_net_usd'] > 0)
        for group in groups.values():
            n = group['priced_txs']
            group['positive_share'] = round(group['positive_txs'] / n, 4) if n else None
            group['needs_verification'] = n >= 10 and group['positive_txs'] * 10 >= 7 * n
        latest['groups_24h'] = sorted(groups.values(), key=lambda g: (g['needs_verification'], g['priced_txs'], g['txs']), reverse=True)[:8]
        latest['distinct_senders_24h'] = len({r['sender'] for r in records})
        latest['queue_remaining'] = len(queue)
        latest['sim_reason'] = 'discovery_only_no_own_transaction'
    except Exception as exc:
        err(exc)
    return result
