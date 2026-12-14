"""確定済みの BSC 取引から追加 selector の資産移動を調べる paper scout。"""
import time
import requests
from Crypto.Hash import keccak

INTERVAL_SEC = 600
ENABLED = True
NAME = 'cx_bsc_peer_flow'
URL = 'http://127.0.0.1:8545/research/bsc'
PAPER = 'http://127.0.0.1:8545/paper/bsc'
EOA = '0x9f842adbf9c98c6bff81c8f3b8f79836df32f7e7'
OWNER = '0x721c2c3c94f6a5ad72673aefd150a405ce79a1d3'
PEER = '0x172fcd41e0913e95784454622d1c3724f546f849'
SELECTOR = '0x4b3499cb'
USDT = '0x55d398326f99059ff775485246999027b3197955'
WBNB = '0xbb4cdb9cbd36b01bd1cbaebf2de08d9173bc095c'
ZERO = '0x' + '0' * 40


def topic(signature):
    return '0x' + keccak.new(digest_bits=256, data=signature.encode()).hexdigest()


TRANSFER = topic('Transfer(address,address,uint256)')
EVENTS = {
    TRANSFER: 'Transfer',
    topic('Swap(address,uint256,uint256,uint256,uint256,address)'): 'SwapV2',
    topic('Swap(address,address,int256,int256,uint160,uint128,int24)'): 'SwapV3',
    topic('Mint(address,uint256,uint256)'): 'MintV2',
    topic('Burn(address,uint256,uint256,address)'): 'BurnV2',
    topic('Mint(address,address,int24,int24,uint128,uint256,uint256)'): 'MintV3',
    topic('Burn(address,int24,int24,uint128,uint256,uint256)'): 'BurnV3',
    topic('Deposit(address,uint256)'): 'Deposit',
    topic('Withdrawal(address,uint256)'): 'Withdrawal',
    topic('Claim(address,uint256)'): 'Claim',
    topic('LiquidationCall(address,address,address,uint256,uint256,address,bool)'): 'Liquidation',
    topic('LiquidateBorrow(address,address,uint256,address,uint256)'): 'Liquidation',
}


def addr(word):
    return '0x' + word[-40:].lower()


def number(value):
    return int(value, 16)


def inspect_receipt(tx, receipt):
    moves = []
    events = []
    amounts = {USDT: 0, WBNB: 0}
    reasons = set()
    incoming = outgoing = peer_moves = swaps = 0
    gross_out = 0
    if number(receipt['status']) != 1:
        reasons.add('reverted')
    if number(tx.get('value', '0x0')):
        reasons.add('native_value')
    for log in sorted(receipt.get('logs', []), key=lambda x: number(x['logIndex'])):
        ts = [x.lower() for x in log.get('topics', [])]
        if not ts:
            reasons.add('anonymous_event')
            continue
        token = log['address'].lower()
        kind = EVENTS.get(ts[0], 'other')
        index = number(log['logIndex'])
        if kind != 'Transfer':
            if kind.startswith('Swap'):
                swaps += 1
            elif kind != 'other':
                reasons.add(kind)
            if len(events) < 24:
                events.append([index, kind, token])
            continue
        if len(ts) != 3 or len(log.get('data', '')) != 66:
            reasons.add('nonstandard_transfer')
            continue
        src, dst = addr(ts[1]), addr(ts[2])
        raw = number(log['data'])
        if len(events) < 24:
            events.append([index, 'Transfer', token, src, dst, str(raw)])
        if EOA not in (src, dst) or src == dst or raw == 0:
            continue
        if ZERO in (src, dst):
            reasons.add('mint_or_burn')
        if token not in amounts:
            reasons.add('unpriced_asset')
            continue
        direction = 1 if dst == EOA else -1
        amounts[token] += direction * raw
        if direction > 0:
            incoming += 1
        else:
            outgoing += 1
            if token == USDT:
                gross_out += raw
        if PEER in (src, dst):
            peer_moves += 1
        if len(moves) < 12:
            moves.append([index, token, str(direction * raw)])
    if not incoming or not outgoing:
        reasons.add('one_sided')
    if not swaps:
        reasons.add('no_swap')
    if amounts[WBNB] != 0:
        reasons.add('open_wbnb_position')
    if gross_out == 0 or gross_out > 300 * 10**18:
        reasons.add('outside_small_usdt')
    price = receipt.get('effectiveGasPrice') or tx.get('gasPrice')
    gas = number(receipt['gasUsed']) * number(price) if price else None
    if gas is None:
        reasons.add('gas_missing')
    return {'hash': tx['hash'], 'block': number(receipt['blockNumber']),
            'index': number(receipt['transactionIndex']), 'to': tx['to'].lower(),
            'selector': SELECTOR, 'events': events, 'moves': moves,
            'logs_total': len(receipt.get('logs', [])), 'swaps': swaps,
            'peer_moves': peer_moves, 'usdt_delta_raw': str(amounts[USDT]),
            'wbnb_delta_raw': str(amounts[WBNB]), 'usdt_out_raw': str(gross_out),
            'gas_wei': str(gas) if gas is not None else None,
            'excluded': sorted(reasons), 'native_verified': False,
            'historical_net_usd': None, 'sim_ok': None, 'sim_net_usd': None,
            'calldata': {'selector': SELECTOR, 'bytes': (len(tx['input']) - 2) // 2},
            'race': 'unknown'}


def step(state: dict) -> dict:
    start = time.monotonic()
    deadline = start + 46
    session = requests.Session()
    session.trust_env = False
    session.headers.update({'X-QD-Caller': NAME})
    counts = {'rpc': 0, 'logs': 0, 'hashes': 0, 'matched': 0,
              'other_selector': 0, 'other_sender': 0, 'two_sided': 0,
              'trace_ok': 0, 'trace_unavailable': 0, 'sim_attempted': 0,
              'sim_success': 0, 'screened': 0, 'errors': 0}
    details = []
    rows = []
    window = {}
    queue = state.setdefault('queue', [])
    seen = state.setdefault('seen', [])
    totals = state.setdefault('totals', {})

    def remaining():
        return deadline - time.monotonic()

    def rpc(method, params, paper=False):
        if remaining() < 1.5:
            raise TimeoutError('budget')
        counts['rpc'] += 1
        response = session.post(PAPER if paper else URL,
            json={'jsonrpc': '2.0', 'id': counts['rpc'], 'method': method, 'params': params},
            timeout=(min(1.5, remaining() / 3), min(3.5, remaining() / 2)),
            allow_redirects=False)
        response.raise_for_status()
        body = response.json()
        if body.get('error'):
            err = body['error']
            raise ValueError(str(err.get('code')) + ' ' + str(err.get('message', ''))[:100])
        if body.get('result') is None:
            raise ValueError('missing_result')
        return body['result']

    def failure(stage, exc):
        counts['errors'] += 1
        if len(details) < 6:
            details.append([stage, type(exc).__name__, str(exc)[:120]])

    def collect():
        head = number(rpc('eth_blockNumber', [])) - 8
        if head < 1:
            raise ValueError('invalid_head')
        cursor = state.get('cursor', head - 159)
        lower = max(1, head - 215)
        first = max(lower, cursor)
        missed = max(0, lower - cursor)
        window.update({'confirmed_head': head, 'from': first, 'missed_blocks': missed})
        if first > head:
            window['status'] = 'caught_up'
            return
        last = min(head, first + 159)
        window['to'] = last
        who = '0x' + EOA[2:].rjust(64, '0')
        found = {}
        for topics in ([TRANSFER, who], [TRANSFER, None, who]):
            result = rpc('eth_getLogs', [{'address': [USDT, WBNB],
                'fromBlock': hex(first), 'toBlock': hex(last), 'topics': topics}])
            if not isinstance(result, list):
                raise ValueError('invalid_logs')
            counts['logs'] += len(result)
            for log in result:
                if log.get('removed'):
                    continue
                h = log['transactionHash'].lower()
                found[h] = (number(log['blockNumber']), number(log['transactionIndex']))
        known = set(seen) | {x['hash'] for x in queue}
        fresh = [h for h in sorted(found, key=found.get) if h not in known]
        if len(queue) + len(fresh) > 160:
            window['status'] = 'queue_full'
            return
        queue.extend({'hash': h, 'attempts': 0} for h in fresh)
        counts['hashes'] = len(fresh)
        state['cursor'] = last + 1
        state['missed_blocks'] = state.get('missed_blocks', 0) + missed
        window['status'] = 'ok' if found else 'empty'

    def trace_native(h, row):
        if state.get('trace_retry_after', 0) > time.time():
            counts['trace_unavailable'] += 1
            return
        try:
            trace = rpc('debug_traceTransaction', [h, {'tracer': 'prestateTracer',
                'tracerConfig': {'diffMode': True}, 'timeout': '2s'}])
            pre = {k.lower(): v for k, v in trace['pre'].items()}
            post = {k.lower(): v for k, v in trace['post'].items()}
            before = pre.get(EOA, {}).get('balance')
            after = post.get(EOA, {}).get('balance')
            if before is None or after is None:
                counts['trace_unavailable'] += 1
                return
            delta = number(after) - number(before)
            row['native_delta_wei'] = str(delta)
            row['native_verified'] = True
            counts['trace_ok'] += 1
            if row['gas_wei'] is not None and delta != -int(row['gas_wei']):
                row['excluded'].append('additional_native_flow')
        except Exception as exc:
            counts['trace_unavailable'] += 1
            state['trace_retry_after'] = time.time() + 3600
            row['trace_status'] = str(exc)[:100]

    def prices():
        if remaining() < 5:
            return None
        url = 'https://coins.llama.fi/prices/current/bsc:' + USDT + ',bsc:' + WBNB
        response = session.get(url, timeout=(1.5, 3), allow_redirects=False)
        response.raise_for_status()
        coins = response.json()['coins']
        result = []
        for token in (USDT, WBNB):
            item = coins['bsc:' + token]
            p = float(item['price'])
            if not 0 < p < 10000000 or abs(time.time() - int(item['timestamp'])) > 900:
                return None
            if int(item['decimals']) != 18 or float(item.get('confidence', 0)) < 0.9:
                return None
            result.append(p)
        return result

    def diagnostic(tx, row):
        data = tx['input'].lower()
        if len(data) > 8194 or EOA[2:] in data or OWNER[2:] in data:
            row['sim_status'] = 'opaque_or_bound_calldata'
            return
        call = {'from': OWNER, 'to': row['to'], 'data': data, 'value': '0x0',
                'gas': hex(min(600000, number(tx['gas'])))}
        row['calldata']['digest'] = '0x' + keccak.new(digest_bits=256,
            data=bytes.fromhex(data[2:])).hexdigest()[:16]
        counts['sim_attempted'] += 1
        try:
            returned = rpc('eth_call', [call, 'latest'], paper=True)
            if not isinstance(returned, str) or not returned.startswith('0x'):
                raise ValueError('invalid_call_result')
            row['sim_ok'] = True
            row['sim_status'] = 'return_only_no_balance_proof'
            row['return_bytes'] = (len(returned) - 2) // 2
            counts['sim_success'] += 1
        except Exception as exc:
            row['sim_ok'] = False
            row['sim_status'] = str(exc)[:120]
            if 'revert' not in str(exc).lower():
                failure('eth_call', exc)

    try:
        if len(queue) < 24:
            try:
                collect()
            except Exception as exc:
                window['status'] = 'failed'
                failure('collect', exc)
        else:
            window['status'] = 'draining_queue'
        quote = None
        quote_attempted = False
        batch = min(10, len(queue))
        for _ in range(batch):
            if remaining() < 9:
                break
            item = queue.pop(0)
            h = item['hash']
            try:
                tx = rpc('eth_getTransactionByHash', [h])
                if tx['hash'].lower() != h or tx.get('blockNumber') is None:
                    raise ValueError('unconfirmed_or_mismatch')
                if tx['from'].lower() != EOA:
                    counts['other_sender'] += 1
                elif not tx.get('to') or tx.get('input', '')[:10].lower() != SELECTOR:
                    counts['other_selector'] += 1
                else:
                    rec = rpc('eth_getTransactionReceipt', [h])
                    if rec['transactionHash'].lower() != h or rec['blockHash'] != tx['blockHash']:
                        raise ValueError('receipt_mismatch')
                    row = inspect_receipt(tx, rec)
                    counts['matched'] += 1
                    if 'one_sided' not in row['excluded']:
                        counts['two_sided'] += 1
                    if not row['excluded'] and remaining() > 7:
                        trace_native(h, row)
                    if not row['excluded'] and row['native_verified']:
                        counts['screened'] += 1
                        if not quote_attempted:
                            quote_attempted = True
                            try:
                                quote = prices()
                            except Exception as exc:
                                failure('prices', exc)
                        if quote:
                            net = (int(row['usdt_delta_raw']) * quote[0] - int(row['gas_wei']) * quote[1]) / 1e18
                            row['historical_net_usd'] = round(net, 8)
                            row['valuation'] = 'current_mark_historical_flow'
                            if net > 0 and remaining() > 5 and counts['sim_attempted'] < 2:
                                diagnostic(tx, row)
                    rows.append(row)
                seen.append(h)
            except Exception as exc:
                item['attempts'] += 1
                failure('transaction', exc)
                if item['attempts'] < 4:
                    queue.append(item)
                else:
                    state['unresolved'] = (state.get('unresolved', []) + [h])[-40:]
        state['seen'] = seen[-400:]
    except Exception as exc:
        failure('step', exc)
    finally:
        session.close()
    for key, value in counts.items():
        totals[key] = totals.get(key, 0) + value
    rows.sort(key=lambda r: r['historical_net_usd'] if r['historical_net_usd'] is not None else -1e30, reverse=True)
    history = state.setdefault('by_target', {})
    for row in rows:
        target = row['to']
        if target not in history and len(history) >= 32:
            continue
        entry = history.setdefault(target, {'matched': 0, 'priced': 0, 'positive': 0, 'net_usd': 0.0})
        entry['matched'] += 1
        value = row['historical_net_usd']
        if value is not None:
            entry['priced'] += 1
            entry['positive'] += int(value > 0)
            entry['net_usd'] = round(entry['net_usd'] + value, 8)
    return {'opportunities': 0, 'est_net_usd': 0.0, 'positive': 0,
            'errors': counts['errors'], 'latest': {'mode': 'forensics_only',
            'observed_at': int(time.time()), 'window': window, 'counts': counts,
            'totals': dict(totals), 'queue': len(queue),
            'unresolved': len(state.get('unresolved', [])),
            'missed_blocks': state.get('missed_blocks', 0),
            'targets': dict(history), 'examples': rows[:3],
            'sim_ok': next((r['sim_ok'] for r in rows if r['sim_ok'] is not None), None),
            'sim_net_usd': None, 'calldata': [r['calldata'] for r in rows[:3]],
            'errors_detail': details, 'elapsed_sec': round(time.monotonic() - start, 3)}}
