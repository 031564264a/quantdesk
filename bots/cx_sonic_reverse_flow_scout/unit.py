"""Sonicの確定済み逆方向フローから未知の実行主体を探すpaper専用scout。"""
import time
import requests
from Crypto.Hash import keccak

INTERVAL_SEC = 600
ENABLED = True
NAME = 'cx_sonic_reverse_flow_scout'
URL = 'http://127.0.0.1:8545/paper/sonic'
POOL = '0x324963c267c354c7660ce8ca3f5f167e05649970'
WS = '0x039e2fb66102314ce7b64ce5ce3e5183bc94ad38'
USDC = '0x29219dd400f2bf60e5a23d13be72b486d4038894'
EARNER = '0x63b7028a28b04f5aedd1406718880177e695b220'
KNOWN = {'0x5543c6176feb9b4b179078205d7c29eea2e2d695', '0xe4ba08712c404042b8eefc3fdf3b603c977500df'}
KNOWN_SELECTORS = {'0xa026383e', '0xc67fe489', '0xf59a7099'}
ZERO = '0x' + '0' * 40
SEED = '0x3da0e0728beb56f3c34ce70a68d8c31413944fbc94d61657668c1d25ac3d9803'


def topic(signature):
    h = keccak.new(digest_bits=256)
    h.update(signature.encode())
    return '0x' + h.hexdigest()


TRANSFER = topic('Transfer(address,address,uint256)')
SWAPS = {topic('Swap(address,uint256,uint256,uint256,uint256,address)'), topic('Swap(address,address,int256,int256,uint160,uint128,int24)')}
LP = {topic('Mint(address,uint256,uint256)'), topic('Burn(address,uint256,uint256,address)'), topic('Mint(address,address,int24,int24,uint128,uint256,uint256)'), topic('Burn(address,int24,int24,uint128,uint256,uint256)')}


def address(word):
    if len(word) != 66 or not word.startswith('0x') or int(word[2:26], 16):
        raise ValueError('bad_address_topic')
    return '0x' + word[-40:].lower()


def transfers(logs):
    for log in logs:
        topics = log.get('topics', [])
        if not topics or topics[0].lower() != TRANSFER:
            continue
        if len(topics) != 3 or len(log.get('data', '')) != 66:
            raise ValueError('nonstandard_transfer')
        yield (log['address'].lower(), address(topics[1]), address(topics[2]), int(log['data'], 16))


def pool_flow(logs):
    amounts = {WS: 0, USDC: 0}
    for token, src, dst, value in transfers(logs):
        if token in amounts:
            amounts[token] += value * (int(dst == POOL) - int(src == POOL))
    a, b = amounts[WS], amounts[USDC]
    if a * b >= 0:
        return None
    return (1 if a > 0 else -1, abs(a), abs(b))


def step(state: dict) -> dict:
    started = time.monotonic()
    deadline = started + 44
    out = {'opportunities': 0, 'est_net_usd': 0.0, 'positive': 0, 'errors': 0, 'mode': 'scout_only', 'sim_ok': False, 'sim_net_usd': None, 'calldata': None, 'rpc_calls': 0, 'blocks_scanned': 0, 'reverse_pairs': 0, 'excluded_known': 0, 'unpriced': 0, 'candidates': [], 'race': 'unknown'}
    session = requests.Session()
    session.trust_env = False
    session.headers.update({'X-QD-Caller': NAME})

    def rpc(method, args):
        left = deadline - time.monotonic()
        if left < 2 or out['rpc_calls'] >= 18:
            raise TimeoutError('budget')
        out['rpc_calls'] += 1
        body = {'jsonrpc': '2.0', 'id': out['rpc_calls'], 'method': method, 'params': args}
        response = session.post(URL, json=body, timeout=(min(1.5, left / 3), min(4.0, left / 2)), allow_redirects=False)
        response.raise_for_status()
        data = response.json()
        if data.get('error') or data.get('result') is None:
            err = data.get('error') or {}
            raise ValueError('rpc_' + str(err.get('code', 'missing')))
        return data['result']

    try:
        if not state.get('seed_verified'):
            seed = rpc('eth_getTransactionByHash', [SEED])
            receipt = rpc('eth_getTransactionReceipt', [SEED])
            if seed['from'].lower() != EARNER or (seed.get('to') or '').lower() != '0x5543c6176feb9b4b179078205d7c29eea2e2d695' or seed['input'][:10].lower() != '0xa026383e' or int(receipt['status'], 16) != 1:
                raise ValueError('seed_mismatch')
            if not pool_flow(receipt['logs']) or not any(x['address'].lower() == POOL and x.get('topics') and x['topics'][0].lower() in SWAPS for x in receipt['logs']):
                out['blocked'] = 'seed_pool_or_swap_unconfirmed'
                return out
            state['seed_verified'] = True
        out['seed_verified'] = True
        head = rpc('eth_getBlockByNumber', ['finalized', False])
        end = int(head['number'], 16)
        previous = state.get('last_block')
        begin = max(0, end - 119, int(previous) + 1 if previous is not None else 0)
        if begin > end:
            return out
        out['from_block'] = begin
        out['to_block'] = end
        out['gap_blocks'] = max(0, begin - int(previous) - 1) if previous is not None else 0
        base = {'fromBlock': hex(begin), 'toBlock': hex(end)}
        pool_word = '0x' + POOL[2:].rjust(64, '0')
        logs = []
        for filters in ([TRANSFER, pool_word], [TRANSFER, None, pool_word]):
            logs.extend(rpc('eth_getLogs', [{**base, 'address': [WS, USDC], 'topics': filters}]))
        swaps = rpc('eth_getLogs', [{**base, 'address': POOL, 'topics': [sorted(SWAPS)]}])
        swap_hashes = {x['transactionHash'].lower() for x in swaps if not x.get('removed')}
        grouped = {}
        seen = set()
        for log in logs:
            h = log['transactionHash'].lower()
            key = (h, log['logIndex'])
            if log.get('removed') or key in seen or h not in swap_hashes:
                continue
            seen.add(key)
            grouped.setdefault((int(log['blockNumber'], 16), int(log['transactionIndex'], 16), h), []).append(log)
        pairs = []
        previous_flow = None
        for (block, index, h), entries in sorted(grouped.items()):
            flow = pool_flow(entries)
            if flow is None:
                previous_flow = None
                continue
            if previous_flow and previous_flow[0] == block and previous_flow[3][0] == -flow[0] and previous_flow[1] < index:
                pairs.append((block, index, h, flow, previous_flow[1], previous_flow[2]))
            previous_flow = (block, index, h, flow)
        out['blocks_scanned'] = end - begin + 1
        out['reverse_pairs'] = len(pairs)
        out['pairs_over_budget'] = max(0, len(pairs) - 4)
        counts = state.setdefault('counts', {})
        processed = state.get('processed', [])[-96:]
        for block, index, h, flow, prior_index, prior_hash in reversed(pairs[-4:]):
            if h in processed or time.monotonic() > deadline - 7:
                continue
            tx = rpc('eth_getTransactionByHash', [h])
            target = (tx.get('to') or '').lower()
            sender = tx['from'].lower()
            selector = tx.get('input', '')[:10].lower()
            if not target or len(selector) != 10 or target in KNOWN or selector in KNOWN_SELECTORS or sender == EARNER:
                out['excluded_known'] += 1
                continue
            if int(tx.get('value', '0x0'), 16) != 0:
                out['unpriced'] += 1
                continue
            rec = rpc('eth_getTransactionReceipt', [h])
            if int(rec['status'], 16) != 1 or rec['blockHash'] != tx['blockHash'] or int(rec['transactionIndex'], 16) != index or int(rec['blockNumber'], 16) != block:
                continue
            if any(x.get('topics') and x['topics'][0].lower() in LP for x in rec['logs']):
                continue
            if pool_flow(rec['logs']) != flow:
                continue
            delta = {WS: 0, USDC: 0}
            unknown = False
            for token, src, dst, value in transfers(rec['logs']):
                if sender not in (src, dst):
                    continue
                if token not in delta or ZERO in (src, dst):
                    unknown = True
                    break
                delta[token] += value * (int(dst == sender) - int(src == sender))
            if unknown or delta[WS] * delta[USDC] >= 0:
                out['unpriced'] += 1
                continue
            if delta[WS] * flow[0] >= 0 or not 1_000_000 <= abs(delta[USDC]) <= 300_000_000:
                continue
            gas_wei = int(rec['gasUsed'], 16) * int(rec['effectiveGasPrice'], 16)
            k = sender + '/' + target + '/' + selector
            counts[k] = counts.get(k, 0) + 1
            processed.append(h)
            state['processed'] = processed[-96:]
            row = {'chain': 'sonic', 'from': sender, 'to': target, 'selector': selector, 'tx': h, 'block': block, 'index': index, 'prior_tx': prior_hash, 'prior_index': prior_index, 'pool': POOL, 'ws_delta_raw': str(delta[WS]), 'usdc_delta_raw': str(delta[USDC]), 'gas_wei': str(gas_wei), 'observations': counts[k], 'detected_at': int(time.time()), 'detected_finalized_block': end, 'race': 'unknown', 'net_usd': None, 'status': 'needs_native_and_price_verification', 'sim_ok': False, 'sim_net_usd': None, 'calldata': {'selector': selector, 'bytes': (len(tx['input']) - 2) // 2, 'source': 'observed_only'}}
            out['candidates'].append(row)
        state['last_block'] = end
        state['counts'] = dict(sorted(counts.items(), key=lambda item: item[1], reverse=True)[:64])
        out['distinct_senders'] = len({x['from'] for x in out['candidates']})
        out['repeat_candidates'] = sum(x['observations'] >= 2 for x in out['candidates'])
        out['sim_reason'] = 'scout_only_no_own_executable_route'
    except Exception as exc:
        out['errors'] += 1
        out['error_type'] = type(exc).__name__
        if isinstance(exc, (ValueError, TimeoutError)):
            out['error_reason'] = str(exc)[:80]
    finally:
        session.close()
        out['elapsed_sec'] = round(time.monotonic() - started, 3)
    return out
