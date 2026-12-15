"""Gnosis の確定済み取引から、先行する逆方向 Swap を調査する paper scout。"""
import time
import requests
from Crypto.Hash import keccak

INTERVAL_SEC = 1800
ENABLED = True
NAME = 'cx_gnosis_predecessor_scout'
RPC = 'http://127.0.0.1:8545/research/gnosis'
EARNER = '0x5f886cb39071b8e28ce68440a0d309e925df6ab3'
TARGET = '0x6a000f20005980200259b80c5102003040001068'
SELECTOR = '0xe3ead59e'
SEEDS = [
    '0xaa0d390b8b12984bf06ca947cb90e41d1efe6bc2c2862c03b0f0b4c10258febc',
    '0x673a197586112ad3e67dfef21a092c6dda77b4eee792108cb8ed9b35c3a142b8',
    '0x0e69d0b680a0bfe43d1680124da6a693efc8742ca8cf01b2049eeaa000fd4a54',
    '0x42a85a07405d17286df920fc637b8d29fab5848ccf69f54af835c639e65c47d8',
    '0x7db625eaeb619265ecd718e21b304e923b3eb55cbc50cd673027cbcf9d0acd1f',
]


def topic(signature):
    h = keccak.new(digest_bits=256)
    h.update(signature.encode())
    return '0x' + h.hexdigest()


V2 = topic('Swap(address,uint256,uint256,uint256,uint256,address)')
V3 = topic('Swap(address,address,int256,int256,uint160,uint128,int24)')
TRANSFER = topic('Transfer(address,address,uint256)')
MINT = topic('Mint(address,uint256,uint256)')
BURN = topic('Burn(address,uint256,uint256,address)')


def swap(log):
    topics = log.get('topics') or []
    if not topics or topics[0].lower() not in (V2, V3):
        return None
    data = bytes.fromhex(log.get('data', '0x')[2:])
    if topics[0].lower() == V2:
        if len(data) != 128 or len(topics) != 3:
            return None
        a, b, c, d = [int.from_bytes(data[i:i+32], 'big') for i in range(0, 128, 32)]
        x, y = a - c, b - d
        kind = 'v2'
    else:
        if len(data) != 160 or len(topics) != 3:
            return None
        x = int.from_bytes(data[:32], 'big', signed=True)
        y = int.from_bytes(data[32:64], 'big', signed=True)
        kind = 'v3'
    if x * y >= 0:
        return None
    return {'pool': log['address'].lower(), 'kind': kind, 'direction': 1 if x > 0 else -1,
            'amount0_raw': str(x), 'amount1_raw': str(y), 'log_index': int(log['logIndex'], 16),
            'tx_index': int(log['transactionIndex'], 16), 'hash': log['transactionHash'].lower()}


def summarize(receipt):
    events = []
    for log in sorted(receipt.get('logs', []), key=lambda z: int(z['logIndex'], 16)):
        topics = log.get('topics') or []
        if not topics:
            continue
        sig = topics[0].lower()
        label = {V2: 'SwapV2', V3: 'SwapV3', TRANSFER: 'Transfer', MINT: 'MintV2', BURN: 'BurnV2'}.get(sig)
        if label:
            events.append({'event': label, 'contract': log['address'].lower(), 'index': int(log['logIndex'], 16)})
    return {'events': events[:24], 'event_count': len(events), 'truncated': len(events) > 24}


def step(state: dict) -> dict:
    start = time.monotonic()
    deadline = start + 43
    calls = 0
    errors = 0
    rows = []
    reason = 'no_matching_swap'
    seed = None
    block = None
    session = requests.Session()
    session.trust_env = False
    session.headers.update({'X-QD-Caller': NAME})

    def rpc(method, params):
        nonlocal calls
        remaining = deadline - time.monotonic()
        if remaining < 1 or calls >= 12:
            raise TimeoutError('budget')
        calls += 1
        response = session.post(RPC, json={'jsonrpc': '2.0', 'id': calls, 'method': method, 'params': params},
                                timeout=(min(1.5, remaining / 3), min(4, remaining / 2)), allow_redirects=False)
        response.raise_for_status()
        body = response.json()
        if 'error' in body:
            raise ValueError('rpc_' + str(body['error'].get('code', 'unknown')))
        if body.get('result') is None:
            raise ValueError('missing_result')
        return body['result']

    try:
        done = state.setdefault('done', [])
        pending = state.setdefault('pending', [])
        for h in SEEDS:
            if h not in done and h not in pending:
                pending.append(h)
        if not pending:
            head = int(rpc('eth_blockNumber', []), 16) - 3
            cursor = int(state.get('cursor', max(0, head - 15)))
            first = max(cursor, head - 63)
            if first <= head:
                end = min(head, first + 3)
                for number in range(first, end + 1):
                    full = rpc('eth_getBlockByNumber', [hex(number), True])
                    for tx in full.get('transactions', []):
                        if (tx.get('from', '').lower() == EARNER and (tx.get('to') or '').lower() == TARGET
                                and tx.get('input', '').lower().startswith(SELECTOR)):
                            h = tx['hash'].lower()
                            if h not in done and h not in pending:
                                pending.append(h)
                    state['cursor'] = number + 1
                state['blocks_sampled'] = state.get('blocks_sampled', 0) + end - first + 1
            reason = 'no_new_seed'
        if pending:
            seed = pending[0]
            tx = rpc('eth_getTransactionByHash', [seed])
            receipt = rpc('eth_getTransactionReceipt', [seed])
            if (tx.get('from', '').lower() != EARNER or (tx.get('to') or '').lower() != TARGET
                    or not tx.get('input', '').lower().startswith(SELECTOR)
                    or receipt.get('status') != '0x1' or receipt.get('blockHash') != tx.get('blockHash')):
                reason = 'seed_mismatch'
            else:
                block = int(receipt['blockNumber'], 16)
                index = int(receipt['transactionIndex'], 16)
                own = [s for s in (swap(log) for log in receipt.get('logs', [])) if s]
                pools = list(dict.fromkeys(s['pool'] for s in own))[:4]
                reason = 'unsupported_swap' if not pools else 'no_prior_swap'
                if pools:
                    logs = rpc('eth_getLogs', [{'blockHash': receipt['blockHash'], 'address': pools, 'topics': [[V2, V3]]}])
                    prior = [s for s in (swap(log) for log in logs if not log.get('removed')) if s and s['tx_index'] < index]
                    for pool in pools:
                        current = min((s for s in own if s['pool'] == pool), key=lambda s: s['log_index'])
                        candidates = [s for s in prior if s['pool'] == pool and s['kind'] == current['kind']]
                        if not candidates:
                            continue
                        previous = max(candidates, key=lambda s: (s['tx_index'], s['log_index']))
                        reverse = previous['direction'] != current['direction']
                        row = {'pool': pool, 'seed_swap': current, 'prior_swap': previous,
                               'opposite': reverse, 'tx_gap': index - previous['tx_index'],
                               'race': 'unknown', 'cause': 'unconfirmed', 'observed_at': int(time.time())}
                        if reverse and calls <= 10 and deadline - time.monotonic() > 8:
                            before = rpc('eth_getTransactionByHash', [previous['hash']])
                            prev_receipt = rpc('eth_getTransactionReceipt', [previous['hash']])
                            if (before.get('blockHash') != receipt['blockHash'] or prev_receipt.get('blockHash') != receipt['blockHash']
                                    or prev_receipt.get('status') != '0x1'):
                                raise ValueError('prior_mismatch')
                            row['prior_sender'] = before.get('from', '').lower()
                            row['prior_target'] = (before.get('to') or '').lower()
                            row['prior_selector'] = before.get('input', '')[:10].lower()
                            row['prior_events'] = summarize(prev_receipt)
                            row['same_sender'] = row['prior_sender'] == EARNER
                        rows.append(row)
                    if rows:
                        reason = 'opposite_found' if any(r['opposite'] for r in rows) else 'same_direction_only'
                state['seed_events'] = summarize(receipt)
                state['seeds_examined'] = state.get('seeds_examined', 0) + 1
                state['opposite_seeds'] = state.get('opposite_seeds', 0) + int(any(r['opposite'] for r in rows))
                state['history'] = (state.get('history', []) + rows)[-24:]
            done.append(seed)
            state['done'] = done[-128:]
            pending.pop(0)
            state.pop('retry', None)
        state['pending'] = pending[:32]
    except Exception as exc:
        errors = 1
        reason = type(exc).__name__
        if seed:
            retry = state.get('retry', {})
            count = retry.get('count', 0) + 1 if retry.get('hash') == seed else 1
            state['retry'] = {'hash': seed, 'count': count}
            if count >= 3 and state.get('pending'):
                state['pending'].append(state['pending'].pop(0))
                state.pop('retry', None)
    finally:
        session.close()
    return {'opportunities': 0, 'est_net_usd': 0.0, 'positive': 0, 'errors': errors,
            'latest': {'mode': 'scout_only', 'reason': reason, 'seed': seed, 'block': block,
                       'rows': rows, 'seeds_examined': state.get('seeds_examined', 0),
                       'opposite_seeds': state.get('opposite_seeds', 0),
                       'blocks_sampled': state.get('blocks_sampled', 0), 'rpc_calls': calls,
                       'elapsed_sec': round(time.monotonic() - start, 3), 'sim_ok': None,
                       'sim_net_usd': None, 'calldata': None, 'race': 'unknown',
                       'simulation_status': 'no_own_transaction'}}
