"""Mantle V2系プールの確定済み逆方向交換を探索するpaper専用単位。"""
import time
import requests
from Crypto.Hash import keccak

INTERVAL_SEC = 900
ENABLED = True
NAME = 'cx_mantle_thin_reversal_scout'
URL = 'http://127.0.0.1:8545/paper/mantle'
WINDOW = 100
MAX_LAG = 4
MIN_MOVE = 0.03


def topic(signature):
    h = keccak.new(digest_bits=256)
    h.update(signature.encode())
    return '0x' + h.hexdigest()


SWAP = topic('Swap(address,uint256,uint256,uint256,uint256,address)')
SYNC = topic('Sync(uint112,uint112)')


def words(data, count):
    if not isinstance(data, str) or len(data) != 2 + count * 64:
        raise ValueError('bad_event_size')
    return [int(data[2 + i * 64:66 + i * 64], 16) for i in range(count)]


def step(state: dict) -> dict:
    started = time.monotonic()
    deadline = started + 44
    errors = 0
    calls = 0
    reasons = {}
    samples = []
    result = {'opportunities': 0, 'est_net_usd': 0.0, 'positive': 0, 'errors': 0, 'exploration_only': True, 'chain': 'mantle', 'sim_ok': False, 'sim_net_usd': None, 'calldata': None, 'race': 'unknown', 'observed_shocks': 0, 'observed_reversals': 0, 'observed_recoveries': 0, 'observed_competitors': 0, 'samples': samples}

    def fail(reason):
        nonlocal errors
        errors += 1
        reasons[reason] = reasons.get(reason, 0) + 1

    def rpc(method, params):
        nonlocal calls
        remaining = deadline - time.monotonic()
        if remaining < 2 or calls >= 12:
            raise TimeoutError('budget')
        calls += 1
        response = requests.post(URL, headers={'X-QD-Caller': NAME}, json={'jsonrpc': '2.0', 'id': calls, 'method': method, 'params': params}, timeout=(1.5, min(4, remaining - 1)), allow_redirects=False)
        response.raise_for_status()
        body = response.json()
        if 'error' in body or body.get('result') is None:
            raise ValueError('rpc_' + str((body.get('error') or {}).get('code', 'empty')))
        return body['result']

    try:
        head = int(rpc('eth_blockNumber', []), 16) - 8
        previous = state.get('cursor')
        start = max(0, head - WINDOW + 1, int(previous) + 1 if previous is not None else 0)
        result.update({'head': head, 'from_block': start, 'to_block': head, 'skipped_blocks': max(0, start - int(previous) - 1) if previous is not None else 0})
        if start <= head:
            logs = rpc('eth_getLogs', [{'fromBlock': hex(max(0, start - MAX_LAG)), 'toBlock': hex(head), 'topics': [[SYNC, SWAP]]}])
            if not isinstance(logs, list) or len(logs) > 20000:
                raise ValueError('log_volume')
            logs.sort(key=lambda x: (int(x['blockNumber'], 16), int(x['logIndex'], 16)))
            syncs = {}
            pending = {}
            candidates = []
            pools = set()
            seen = set()
            for event in logs:
                if time.monotonic() >= deadline:
                    raise TimeoutError('parse_budget')
                if event.get('removed') or not event.get('topics'):
                    continue
                pool = event['address'].lower()
                txid = event['transactionHash'].lower()
                block = int(event['blockNumber'], 16)
                index = int(event['logIndex'], 16)
                key = (txid, index)
                if key in seen:
                    continue
                seen.add(key)
                kind = event['topics'][0].lower()
                try:
                    if kind == SYNC:
                        r0, r1 = words(event['data'], 2)
                        if 0 < r0 < 2**112 and 0 < r1 < 2**112:
                            syncs[pool] = (txid, index, r0, r1)
                        else:
                            syncs.pop(pool, None)
                        continue
                    if kind != SWAP or len(event['topics']) != 3:
                        continue
                    match = syncs.pop(pool, None)
                    if not match or match[0] != txid or match[1] + 1 != index:
                        continue
                    a0, a1, b0, b1 = words(event['data'], 4)
                    if not ((a0 > 0 and b1 > 0 and a1 == b0 == 0) or (a1 > 0 and b0 > 0 and a0 == b1 == 0)):
                        continue
                    r0, r1 = match[2:]
                    old0, old1 = r0 - a0 + b0, r1 - a1 + b1
                    if min(old0, old1) <= 0 or max(old0, old1) >= 2**112:
                        continue
                    before = old1 / old0
                    after = r1 / r0
                    move = after / before - 1
                    direction = 1 if a0 else -1
                    pools.add(pool)
                    prior = pending.get(pool)
                    if prior and block - prior['block'] > MAX_LAG:
                        pending.pop(pool, None)
                        prior = None
                    if prior and prior['direction'] != direction and prior['tx'] != txid:
                        recovery = 1 - abs(after - prior['before']) / abs(prior['after'] - prior['before'])
                        if recovery > 0:
                            if block >= start:
                                result['observed_reversals'] += 1
                                if recovery >= 0.8:
                                    result['observed_recoveries'] += 1
                                candidates.append({'pool': pool, 'shock_tx': prior['tx'], 'shock_block': prior['block'], 'shock_tx_index': prior['tx_index'], 'shock_pct': round(prior['move'] * 100, 5), 'reverse_tx': txid, 'reverse_block': block, 'reverse_tx_index': int(event['transactionIndex'], 16), 'lag_blocks': block - prior['block'], 'recovery_fraction': round(recovery, 6), 'race': 'unknown'})
                            pending.pop(pool, None)
                    if abs(move) >= MIN_MOVE:
                        if block >= start:
                            result['observed_shocks'] += 1
                        pending[pool] = {'block': block, 'tx': txid, 'tx_index': int(event['transactionIndex'], 16), 'direction': direction, 'before': before, 'after': after, 'move': move}
                except (ValueError, KeyError, TypeError, OverflowError):
                    fail('event_decode')
            result['pools_seen'] = len(pools)
            result['logs_seen'] = len(logs)
            state['cursor'] = head
            competitors = set()
            candidates.sort(key=lambda row: (-row['recovery_fraction'], row['lag_blocks']))
            checked = set()
            for row in candidates:
                if len(checked) >= 5 or time.monotonic() > deadline - 5:
                    break
                if row['reverse_tx'] in checked:
                    continue
                checked.add(row['reverse_tx'])
                try:
                    tx = rpc('eth_getTransactionByHash', [row['reverse_tx']])
                    if int(tx['blockNumber'], 16) != row['reverse_block'] or int(tx['transactionIndex'], 16) != row['reverse_tx_index']:
                        fail('inconsistent_tx')
                        continue
                    data = tx.get('input', '0x')
                    sender = tx['from'].lower()
                    row.update({'sender': sender, 'target': (tx.get('to') or '').lower(), 'selector': data[:10], 'calldata_bytes': max(0, (len(data) - 2) // 2), 'profit_verified': False, 'sim_ok': False, 'sim_net_usd': None})
                    competitors.add(sender)
                    samples.append(row)
                except Exception as exc:
                    fail(type(exc).__name__)
            result['observed_competitors'] = len(competitors)
            result['uninspected_reversals'] = max(0, len(candidates) - len(samples))
            if samples:
                result['calldata'] = {'selector': samples[0]['selector'], 'bytes': samples[0]['calldata_bytes'], 'observed_only': True}
    except Exception as exc:
        fail(str(exc)[:60] if isinstance(exc, (TimeoutError, ValueError)) else type(exc).__name__)
    result.update({'errors': errors, 'error_types': reasons, 'rpc_calls': calls, 'elapsed_sec': round(time.monotonic() - started, 3), 'sim_status': 'scout_only_no_own_route'})
    return result
