import time
import requests
from Crypto.Hash import keccak

INTERVAL_SEC = 900
ENABLED = True
NAME = 'cx_fantom_thin_recovery'
URL = 'http://127.0.0.1:8545/paper/fantom'
OWN = '0x721c2c3c94f6a5ad72673aefd150a405ce79a1d3'
WFTM = '0x21be370d5312f44cb42ce377bc9b8a0cef1a4c83'
WINDOW = 120
RECOVERY = 5


def topic(signature):
    return '0x' + keccak.new(digest_bits=256, data=signature.encode()).hexdigest()


SWAP = topic('Swap(address,uint256,uint256,uint256,uint256,address)')
SYNC = topic('Sync(uint112,uint112)')
TRANSFER = topic('Transfer(address,address,uint256)')
DEPOSIT = topic('Deposit(address,uint256)')
WITHDRAW = topic('Withdrawal(address,uint256)')


def number(x):
    return int(x, 16)


def words(data, count):
    if not isinstance(data, str) or not data.startswith('0x') or len(data) != 2 + count * 64:
        raise ValueError('abi_length')
    return [int(data[2 + i * 64:66 + i * 64], 16) for i in range(count)]


def address(value):
    return '0x' + value[-40:].lower()


def order(log):
    return (number(log['blockNumber']), number(log['transactionIndex']), number(log['logIndex']))


def swap_row(log, reserve):
    ai, bi, ao, bo = words(log['data'], 4)
    a, b = reserve
    x, y = a - ai + ao, b - bi + bo
    if min(a, b, x, y) <= 0:
        return None
    if ai > 0 and bo > 0 and bi == ao == 0:
        direction = 1
        fraction = ai / x
    elif bi > 0 and ao > 0 and ai == bo == 0:
        direction = -1
        fraction = bi / y
    else:
        return None
    before, after = y / x, b / a
    block, index, pos = order(log)
    return {'pool': log['address'].lower(), 'tx': log['transactionHash'].lower(), 'block': block, 'index': index, 'pos': pos, 'direction': direction, 'before': before, 'after': after, 'impact': abs(after / before - 1), 'fraction': fraction, 'reserve': [x, y], 'amounts': [ai, bi, ao, bo]}


def step(state: dict) -> dict:
    start = time.monotonic()
    deadline = start + 46
    calls = 0
    errors = []
    latest = {'chain': 'fantom', 'mode': 'historical_scout', 'sim_ok': False, 'sim_net_usd': None, 'calldata': None, 'race': 'unknown', 'candidates': [], 'observed_positive': 0, 'distortions': 0, 'recoveries': 0, 'competitors': 0, 'unknown': 0, 'won_race': 0, 'lost_race': 0}
    result = {'opportunities': 0, 'est_net_usd': 0.0, 'positive': 0, 'errors': 0, 'latest': latest}
    session = requests.Session()
    session.trust_env = False
    session.headers.update({'X-QD-Caller': NAME})

    def rpc(method, params):
        nonlocal calls
        remaining = deadline - time.monotonic()
        if remaining < 2 or calls >= 24:
            raise TimeoutError('budget')
        calls += 1
        r = session.post(URL, json={'jsonrpc': '2.0', 'id': calls, 'method': method, 'params': params}, timeout=(1.0, min(3.0, remaining - 1)), allow_redirects=False)
        r.raise_for_status()
        data = r.json()
        if data.get('error'):
            raise ValueError('rpc_' + str(data['error'].get('code', 'unknown')))
        if data.get('result') is None:
            raise ValueError('missing_result')
        return data['result']

    def tokens(pool, block):
        cache = state.setdefault('pools', {})
        if pool in cache:
            return cache[pool]
        pair = []
        for selector in ('0x0dfe1681', '0xd21220a7'):
            raw = rpc('eth_call', [{'from': OWN, 'to': pool, 'data': selector}, hex(block)])
            words(raw, 1)
            pair.append(address(raw))
        if len(cache) >= 64:
            cache.pop(next(iter(cache)))
        cache[pool] = pair
        return pair

    def inspect(row, reversal, price):
        tx = rpc('eth_getTransactionByHash', [reversal['tx']])
        receipt = rpc('eth_getTransactionReceipt', [reversal['tx']])
        if number(receipt['status']) != 1 or not tx.get('to') or number(tx['value']) != 0:
            return None
        if tx['hash'].lower() != reversal['tx'] or receipt['transactionHash'].lower() != reversal['tx'] or number(receipt['blockNumber']) != reversal['block']:
            return None
        sender = tx['from'].lower()
        first = rpc('eth_getTransactionByHash', [row['tx']])
        if first['from'].lower() == sender:
            return None
        pools = set()
        balances = {}
        incoming = outgoing = 0
        for log in receipt['logs']:
            ts = log.get('topics', [])
            if not ts:
                continue
            sig = ts[0].lower()
            token = log['address'].lower()
            if sig == SWAP:
                pools.add(token)
            if sig in (DEPOSIT, WITHDRAW) and token == WFTM:
                return None
            if sig != TRANSFER:
                continue
            if len(ts) != 3:
                if any(address(t) == sender for t in ts[1:]):
                    return None
                continue
            src, dst = address(ts[1]), address(ts[2])
            if sender not in (src, dst):
                continue
            amount = words(log['data'], 1)[0]
            delta = amount * (int(dst == sender) - int(src == sender))
            balances[token] = balances.get(token, 0) + delta
            if token == WFTM:
                incoming += max(delta, 0)
                outgoing += max(-delta, 0)
        if len(pools) != 2 or row['pool'] not in pools or not incoming or not outgoing:
            return None
        if any(v != 0 for k, v in balances.items() if k != WFTM):
            return None
        pair = tokens(row['pool'], reversal['block'])
        other = next(p for p in pools if p != row['pool'])
        if WFTM not in pair or len(set(pair)) != 2 or set(tokens(other, reversal['block'])) != set(pair):
            return None
        gas = number(receipt['gasUsed']) * number(receipt['effectiveGasPrice'])
        gain = balances.get(WFTM, 0) - gas
        if gain <= 0 or price is None or outgoing / 1e18 * price > 300:
            return None
        raw = tx.get('input', '0x')
        if len(raw) < 10:
            return None
        return {'earner': sender, 'to': tx['to'].lower(), 'selector': raw[:10].lower(), 'calldata_bytes': (len(raw) - 2) // 2, 'pool': row['pool'], 'exit_pool': other, 'trigger_tx': row['tx'], 'tx': reversal['tx'], 'trigger_block': row['block'], 'trigger_index': row['index'], 'taken_block': reversal['block'], 'taken_index': reversal['index'], 'delay_blocks': reversal['block'] - row['block'], 'impact_pct': round(row['impact'] * 100, 5), 'input_reserve_pct': round(row['fraction'] * 100, 5), 'observed_input_usd': round(outgoing / 1e18 * price, 6), 'observed_gas_usd': round(gas / 1e18 * price, 8), 'observed_net_wftm': gain / 1e18, 'observed_net_usd': round(gain / 1e18 * price, 8), 'valuation': 'current_price_proxy', 'race': 'unknown', 'sim_ok': False, 'sim_net_usd': None, 'sim_reason': 'historical_peer_only_no_own_route'}

    try:
        head = number(rpc('eth_blockNumber', []))
        end = head - 3
        cutoff = end - RECOVERY
        previous = int(state.get('cursor', cutoff - WINDOW))
        begin = max(0, cutoff - WINDOW + 1, previous + 1)
        latest.update({'detected_at': int(time.time()), 'detected_block': head, 'from_block': begin, 'through_block': end, 'unscanned_blocks': max(0, begin - previous - 1)})
        if begin > cutoff:
            latest['status'] = 'no_new_window'
            return result
        logs = rpc('eth_getLogs', [{'fromBlock': hex(begin), 'toBlock': hex(end), 'topics': [[SYNC, SWAP]]}])
        if len(logs) > 12000:
            raise ValueError('log_window_too_large')
        pending = {}
        rows = {}
        for log in sorted(logs, key=order):
            if log.get('removed'):
                continue
            key = (log['address'].lower(), log['transactionHash'].lower())
            sig = log['topics'][0].lower()
            if sig == SYNC:
                pending[key] = words(log['data'], 2)
            elif sig == SWAP and key in pending:
                row = swap_row(log, pending.pop(key))
                if row:
                    rows.setdefault(row['pool'], []).append(row)
        matches = []
        delays = []
        impacts = []
        for pool, series in rows.items():
            for i, row in enumerate(series):
                if row['block'] > cutoff or row['impact'] < 0.03 or row['fraction'] < 0.01:
                    continue
                latest['distortions'] += 1
                impacts.append(row['impact'] * 100)
                for nxt in series[i + 1:]:
                    if nxt['block'] - row['block'] > RECOVERY:
                        break
                    if nxt['tx'] == row['tx'] or nxt['direction'] == row['direction']:
                        continue
                    residual = abs(nxt['after'] / row['before'] - 1)
                    if residual <= 0.5 * row['impact']:
                        latest['recoveries'] += 1
                        delays.append(nxt['block'] - row['block'])
                        matches.append((row, nxt))
                        break
        latest.update({'pools': len(rows), 'swap_rows': sum(len(v) for v in rows.values()), 'blocks_scanned': cutoff - begin + 1, 'distortions_per_100_blocks': round(latest['distortions'] * 100 / (cutoff - begin + 1), 4), 'max_impact_pct': round(max(impacts), 5) if impacts else None, 'recovery_blocks': delays[:30], 'recovery_median_blocks': sorted(delays)[len(delays) // 2] if delays else None})
        price = None
        if matches and time.monotonic() < deadline - 6:
            try:
                key = 'fantom:' + WFTM
                r = session.get('https://coins.llama.fi/prices/current/' + key, timeout=(1, 3), allow_redirects=False)
                r.raise_for_status()
                quote = r.json()['coins'][key]
                value = float(quote['price'])
                if 0 < value < 10000 and abs(time.time() - int(quote['timestamp'])) <= 1800 and float(quote.get('confidence', 0)) >= 0.8:
                    price = value
            except Exception as exc:
                errors.append('price_' + type(exc).__name__)
        latest['wftm_usd'] = price
        competitors = set()
        checked = set()
        for row, reversal in sorted(matches, key=lambda p: -p[0]['impact']):
            if len(checked) >= 3 or calls > 16 or time.monotonic() > deadline - 7:
                break
            if reversal['tx'] in checked:
                continue
            checked.add(reversal['tx'])
            try:
                candidate = inspect(row, reversal, price)
                if candidate:
                    competitors.add(candidate['earner'])
                    latest['candidates'].append(candidate)
            except Exception as exc:
                errors.append('inspect_' + type(exc).__name__)
        latest.update({'competitors': len(competitors), 'observed_positive': len(latest['candidates']), 'unknown': len(latest['candidates']), 'unique_reversals_checked': len(checked), 'uninspected_reversals': len({p[1]['tx'] for p in matches} - checked), 'status': 'scout_only', 'sim_reason': 'no_verified_own_calldata', 'own_net_measured': False})
        state['cursor'] = cutoff
    except Exception as exc:
        errors.append(str(exc)[:60] if isinstance(exc, (ValueError, TimeoutError)) else type(exc).__name__)
    finally:
        session.close()
        latest['rpc_calls'] = calls
        latest['elapsed_sec'] = round(time.monotonic() - start, 3)
        latest['error_types'] = errors[:6]
        result['errors'] = len(errors)
    return result
