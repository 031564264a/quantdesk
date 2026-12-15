import time
import requests
from Crypto.Hash import keccak

INTERVAL_SEC = 900
ENABLED = True
NAME = 'cx_soneium_thin_cycle_scout'
RPC = 'http://127.0.0.1:8545/paper/soneium'
ZERO = '0x' + '0' * 40


def topic(signature):
    return '0x' + keccak.new(digest_bits=256, data=signature.encode()).hexdigest()


SWAP = topic('Swap(address,uint256,uint256,uint256,uint256,address)')
SYNC = topic('Sync(uint112,uint112)')
TRANSFER = topic('Transfer(address,address,uint256)')


def number(v):
    return int(v, 16)


def address(v):
    return '0x' + v[-40:].lower()


def words(data, count):
    if len(data) != 2 + 64 * count:
        raise ValueError('invalid_event_data')
    return [int(data[2 + i * 64:66 + i * 64], 16) for i in range(count)]


def step(state: dict) -> dict:
    start = time.monotonic()
    deadline = start + 43
    session = requests.Session()
    session.trust_env = False
    session.headers.update({'X-QD-Caller': NAME})
    stats = {'rpc_calls': 0, 'errors': 0, 'swaps': 0, 'distortions': 0, 'reversals': 0, 'closed_routes': 0, 'unpriced': 0, 'ambiguous': 0, 'verified_sender_gains': 0}
    latest = {'chain': 'soneium', 'mode': 'historical_scout', 'sim_ok': False, 'sim_net_usd': None, 'calldata': None, 'race': 'unknown', 'samples': [], 'pools': []}
    result = {'opportunities': 0, 'est_net_usd': 0.0, 'positive': 0, 'errors': 0, 'latest': latest}

    def remaining():
        left = deadline - time.monotonic()
        if left < 1.0:
            raise TimeoutError('step_budget')
        return min(3.0, left / 2)

    def rpc(method, params):
        if stats['rpc_calls'] >= 24:
            raise TimeoutError('rpc_budget')
        stats['rpc_calls'] += 1
        response = session.post(RPC, json={'jsonrpc': '2.0', 'id': stats['rpc_calls'], 'method': method, 'params': params}, timeout=remaining(), allow_redirects=False)
        response.raise_for_status()
        body = response.json()
        if 'error' in body or body.get('result') is None:
            raise ValueError('rpc_' + method)
        return body['result']

    def pool_tokens(pool, block):
        cache = state.setdefault('tokens', {})
        if pool not in cache:
            pair = [address(rpc('eth_call', [{'to': pool, 'data': selector}, hex(block)])) for selector in ('0x0dfe1681', '0xd21220a7')]
            if ZERO in pair or pair[0] == pair[1]:
                raise ValueError('invalid_pair')
            if len(cache) >= 128:
                cache.pop(next(iter(cache)))
            cache[pool] = pair
        return cache[pool]

    def historical_prices(token, timestamp):
        key = 'soneium:' + token
        url = 'https://coins.llama.fi/prices/historical/' + str(timestamp) + '/' + key + ',coingecko:ethereum'
        response = session.get(url, timeout=remaining(), allow_redirects=False)
        response.raise_for_status()
        coins = response.json().get('coins', {})
        asset = coins.get(key, {})
        native = coins.get('coingecko:ethereum', {})
        for coin in (asset, native):
            if not 0 < float(coin.get('price', 0)) < 1e10 or abs(int(coin.get('timestamp', 0)) - timestamp) > 900 or float(coin.get('confidence', 0)) < 0.8:
                return None
        decimals = int(asset.get('decimals', -1))
        if not 0 <= decimals <= 36:
            return None
        return float(asset['price']), decimals, float(native['price'])

    try:
        head = number(rpc('eth_blockNumber', []))
        end = head - 6
        previous = int(state.get('cursor', end - 120))
        first = max(previous + 1, end - 179)
        latest.update({'head': head, 'from_block': first, 'to_block': end, 'skipped_blocks': max(0, first - previous - 1)})
        if first > end:
            latest['status'] = 'no_new_blocks'
            return result
        scan_from = max(0, first - 4)
        logs = rpc('eth_getLogs', [{'fromBlock': hex(scan_from), 'toBlock': hex(end), 'topics': [[SWAP, SYNC]]}])
        if len(logs) >= 8000:
            latest['status'] = 'log_limit_suspected'
            stats['errors'] += 1
            return result
        logs.sort(key=lambda x: (number(x['blockNumber']), number(x['transactionIndex']), number(x['logIndex'])))
        synced = {}
        events = {}
        for entry in logs:
            if entry.get('removed') or not entry.get('topics'):
                continue
            pool = entry['address'].lower()
            txid = entry['transactionHash'].lower()
            block = number(entry['blockNumber'])
            idx = number(entry['logIndex'])
            try:
                if entry['topics'][0].lower() == SYNC:
                    x, y = words(entry['data'], 2)
                    synced[pool] = (txid, idx, x, y)
                    continue
                if entry['topics'][0].lower() != SWAP or len(entry['topics']) != 3:
                    continue
                stats['swaps'] += 1
                sync = synced.pop(pool, None)
                if not sync or sync[0] != txid or sync[1] >= idx:
                    continue
                a, b, c, d = words(entry['data'], 4)
                if not ((a > 0 and d > 0 and b == c == 0) or (b > 0 and c > 0 and a == d == 0)):
                    continue
                x, y = sync[2], sync[3]
                px, py = x - a + c, y - b + d
                if min(x, y, px, py) <= 0:
                    continue
                before, after = py / px, y / x
                events.setdefault(pool, []).append({'block': block, 'tx': txid, 'index': number(entry['transactionIndex']), 'log': idx, 'direction': 1 if a else -1, 'before': before, 'after': after, 'move': abs(after / before - 1), 'input_reserve_share': a / px if a else b / py})
            except (ValueError, KeyError, TypeError):
                stats['ambiguous'] += 1
        candidates = []
        pool_stats = []
        for pool, series in events.items():
            moves = []
            recoveries = []
            for i, event in enumerate(series):
                if not first - 4 <= event['block'] <= end - 4 or event['move'] < 0.03 or event['input_reserve_share'] < 0.01:
                    continue
                if event['block'] < first - 4 or event['block'] <= previous - 4:
                    continue
                stats['distortions'] += 1
                moves.append(event['move'])
                recovery = None
                reverse = None
                for later in series[i + 1:]:
                    if later['block'] - event['block'] > 4:
                        break
                    if later['tx'] == event['tx']:
                        continue
                    if reverse is None and later['direction'] == -event['direction']:
                        reverse = later
                    if abs(later['after'] / event['before'] - 1) <= event['move'] * 0.25:
                        recovery = later['block'] - event['block']
                        break
                if recovery is not None:
                    recoveries.append(recovery)
                if reverse is not None:
                    stats['reversals'] += 1
                    candidates.append((event['move'], pool, event, reverse, recovery))
            if moves:
                pool_stats.append({'pool': pool, 'distortions': len(moves), 'max_move_pct': round(max(moves) * 100, 4), 'recovered_within_four': len(recoveries), 'recovery_blocks': recoveries[:8]})
        latest['pools'] = sorted(pool_stats, key=lambda item: item['max_move_pct'], reverse=True)[:10]
        latest['observed_blocks'] = end - first + 1
        latest['candidate_count'] = len(candidates)
        competitors = set()
        inspected = set()
        for move, pool, event, reverse, recovery in sorted(candidates, key=lambda row: row[0], reverse=True):
            txid = reverse['tx']
            if txid in inspected:
                continue
            if len(inspected) >= 3 or stats['rpc_calls'] > 16 or deadline - time.monotonic() < 8:
                break
            inspected.add(txid)
            try:
                receipt = rpc('eth_getTransactionReceipt', [txid])
                if number(receipt['status']) != 1 or number(receipt['blockNumber']) != reverse['block']:
                    continue
                swaps = [e for e in receipt['logs'] if e.get('topics') and e['topics'][0].lower() == SWAP and len(e['topics']) == 3]
                if len(swaps) != 2:
                    continue
                swaps.sort(key=lambda row: number(row['logIndex']))
                if swaps[0]['address'].lower() != pool or number(swaps[0]['logIndex']) != reverse['log']:
                    continue
                other = swaps[1]['address'].lower()
                if other == pool:
                    continue
                left = pool_tokens(pool, reverse['block'])
                right = pool_tokens(other, reverse['block'])
                if set(left) != set(right):
                    continue
                paths = []
                for swap, pair in zip(swaps, (left, right)):
                    a, b, c, d = words(swap['data'], 4)
                    if a > 0 and d > 0 and b == c == 0:
                        paths.append((pair[0], pair[1], a, d))
                    elif b > 0 and c > 0 and a == d == 0:
                        paths.append((pair[1], pair[0], b, c))
                if len(paths) != 2 or paths[0][0] != paths[1][1] or paths[0][1] != paths[1][0] or paths[0][3] != paths[1][2]:
                    continue
                stats['closed_routes'] += 1
                tx = rpc('eth_getTransactionByHash', [txid])
                sender = tx['from'].lower()
                if not tx.get('to') or number(tx['value']) != 0 or len(tx.get('input', '')) < 10:
                    stats['ambiguous'] += 1
                    continue
                competitors.add(sender)
                balances = {}
                uncertain = False
                for log in receipt['logs']:
                    topics = log.get('topics', [])
                    if not topics or topics[0].lower() != TRANSFER:
                        continue
                    if len(topics) != 3 or len(log.get('data', '')) != 66:
                        uncertain = True
                        break
                    src, dst = address(topics[1]), address(topics[2])
                    token = log['address'].lower()
                    if sender not in (src, dst):
                        continue
                    if ZERO in (src, dst):
                        uncertain = True
                        break
                    amount = number(log['data'])
                    balances[token] = balances.get(token, 0) + amount * (int(dst == sender) - int(src == sender))
                balances = {k: v for k, v in balances.items() if v}
                base = paths[0][0]
                gain = paths[1][3] - paths[0][2]
                if uncertain or gain <= 0 or balances != {base: gain}:
                    stats['ambiguous'] += 1
                    continue
                block_data = rpc('eth_getBlockByNumber', [hex(reverse['block']), False])
                ts = number(block_data['timestamp'])
                prices = historical_prices(base, ts)
                if prices is None or 'effectiveGasPrice' not in receipt or 'l1Fee' not in receipt:
                    stats['unpriced'] += 1
                    continue
                price, decimals, eth_price = prices
                cost = (number(receipt['gasUsed']) * number(receipt['effectiveGasPrice']) + number(receipt['l1Fee'])) / 1e18 * eth_price
                gross = gain / (10 ** decimals) * price
                size = paths[0][2] / (10 ** decimals) * price
                net = gross - cost
                if not 0 < size <= 300 or not 0 < net <= size * 0.5:
                    continue
                stats['verified_sender_gains'] += 1
                latest['samples'].append({'sender': sender, 'to': tx['to'].lower(), 'selector': tx['input'][:10].lower(), 'tx': txid, 'trigger_tx': event['tx'], 'trigger_block': event['block'], 'trigger_index': event['index'], 'taken_block': reverse['block'], 'taken_index': reverse['index'], 'pool': pool, 'return_pool': other, 'token': base, 'move_pct': round(move * 100, 4), 'recovery_blocks': recovery, 'size_usd': round(size, 6), 'historical_sender_net_usd': round(net, 8), 'gas_usd': round(cost, 8), 'race': 'unknown', 'sim_ok': False, 'sim_net_usd': None, 'calldata': {'selector': tx['input'][:10].lower(), 'bytes': (len(tx['input']) - 2) // 2, 'historical_only': True}})
            except TimeoutError:
                raise
            except Exception:
                stats['errors'] += 1
        latest['competitor_eoas_observed'] = len(competitors)
        latest['inspected_transactions'] = len(inspected)
        latest['uninspected_candidates'] = max(0, len(set(row[3]['tx'] for row in candidates)) - len(inspected))
        latest['status'] = 'scanned'
        state['cursor'] = end
    except TimeoutError as exc:
        latest['status'] = str(exc)[:60]
        stats['errors'] += 1
    except Exception as exc:
        latest['status'] = 'read_error'
        latest['error_type'] = type(exc).__name__
        stats['errors'] += 1
    finally:
        session.close()
        latest.update(stats)
        latest['elapsed_sec'] = round(time.monotonic() - start, 3)
        result['errors'] = stats['errors']
    return result
