import time
import math
import requests
from Crypto.Hash import keccak

INTERVAL_SEC = 900
ENABLED = True
NAME = 'cx_sonic_split_earners_scout'
RELAY = 'http://127.0.0.1:8545/paper/sonic'
WS = '0x039e2fb66102314ce7b64ce5ce3e5183bc94ad38'
USDC = '0x29219dd400f2bf60e5a23d13be72b486d4038894'
ZERO = '0x' + '0' * 40


def topic(signature):
    h = keccak.new(digest_bits=256)
    h.update(signature.encode())
    return '0x' + h.hexdigest()


TRANSFER = topic('Transfer(address,address,uint256)')
SWAPS = [topic('Swap(address,uint256,uint256,uint256,uint256,address)'), topic('Swap(address,address,int256,int256,uint160,uint128,int24)')]


def address(value):
    return '0x' + value.lower()[-40:]


def number(value):
    return int(value, 16)


def step(state: dict) -> dict:
    deadline = time.monotonic() + 48
    latest = {'exploration_only': True, 'sim_ok': False, 'sim_net_usd': None, 'calldata': None, 'race': 'unknown', 'observed_earners': [], 'observed_net_usd': 0.0, 'observed_positive': 0, 'rpc_calls': 0, 'rejected': {}, 'route': 'Sonic USDC -> wS -> USDC', 'transfer_status': 'unknown', 'route_seconds': None}
    result = {'opportunities': 0, 'est_net_usd': 0.0, 'positive': 0, 'errors': 0, 'latest': latest}

    def reject(reason):
        d = latest['rejected']
        d[reason] = d.get(reason, 0) + 1

    def timeout():
        left = deadline - time.monotonic()
        if left < 1:
            raise TimeoutError('step_budget')
        return min(3.0, left / 2)

    def rpc(method, params):
        latest['rpc_calls'] += 1
        response = requests.post(RELAY, headers={'X-QD-Caller': NAME}, json={'jsonrpc': '2.0', 'id': latest['rpc_calls'], 'method': method, 'params': params}, timeout=timeout(), allow_redirects=False)
        response.raise_for_status()
        body = response.json()
        if body.get('error') or body.get('result') is None:
            raise ValueError(method + '_unavailable')
        return body['result']

    try:
        response = requests.get('https://api.dexscreener.com/token-pairs/v1/sonic/' + WS, timeout=timeout(), allow_redirects=False)
        response.raise_for_status()
        pairs = response.json()
        venues = {}
        for pair in pairs:
            try:
                if pair.get('chainId') != 'sonic':
                    continue
                base = pair['baseToken']['address'].lower()
                quote = pair['quoteToken']['address'].lower()
                if {base, quote} != {WS, USDC}:
                    continue
                pool = pair['pairAddress'].lower()
                if len(pool) != 42 or not pool.startswith('0x'):
                    continue
                int(pool[2:], 16)
                dex = pair['dexId']
                liquidity = float((pair.get('liquidity') or {}).get('usd', 0))
                price = float(pair['priceNative'])
                if not math.isfinite(price) or price <= 0 or not math.isfinite(liquidity) or liquidity < 10000:
                    continue
                if base == USDC:
                    price = 1 / price
                if dex not in venues or liquidity > venues[dex]['liquidity_usd']:
                    venues[dex] = {'dex': dex, 'pool': pool, 'price_usdc': price, 'liquidity_usd': liquidity}
            except (KeyError, TypeError, ValueError, ZeroDivisionError):
                continue
        selected = sorted(venues.values(), key=lambda p: -p['liquidity_usd'])[:5]
        latest['venues'] = selected
        if len(selected) < 2:
            latest['status'] = 'insufficient_distinct_dexes'
            return result
        cheap = min(selected, key=lambda p: p['price_usdc'])
        expensive = max(selected, key=lambda p: p['price_usdc'])
        spread = expensive['price_usdc'] / cheap['price_usdc'] - 1
        now = int(time.time())
        key = cheap['pool'] + ':' + expensive['pool']
        previous = state.get('spread', {})
        since = now
        if spread >= 0.02 and previous.get('key') == key and 0 <= now - previous.get('at', 0) <= INTERVAL_SEC * 2:
            since = previous.get('since', now)
        state['spread'] = {'key': key, 'since': since, 'at': now} if spread >= 0.02 else {}
        latest.update({'cheap': cheap, 'expensive': expensive, 'spread_pct': round(spread * 100, 5), 'spread_sampled_seconds': now - since if spread >= 0.02 else 0, 'price_source': 'dexscreener_snapshot', 'detected_at': now})
        head = number(rpc('eth_blockNumber', []))
        end = head - 3
        start = max(0, end - 39, int(state.get('last_block', -1)) + 1)
        latest.update({'detected_block': head, 'from_block': start, 'to_block': end})
        if start > end:
            latest['status'] = 'no_new_blocks'
            return result
        pool_dex = {p['pool']: p['dex'] for p in selected}
        logs = rpc('eth_getLogs', [{'fromBlock': hex(start), 'toBlock': hex(end), 'address': list(pool_dex), 'topics': [SWAPS]}])
        groups = {}
        for log in logs:
            if log.get('removed') or log['address'].lower() not in pool_dex:
                continue
            groups.setdefault(log['transactionHash'], set()).add(log['address'].lower())
        candidates = [(h, pools) for h, pools in groups.items() if len({pool_dex[p] for p in pools}) >= 2]
        latest['multi_dex_txs'] = len(candidates)
        latest['sampled_txs'] = 0
        seen = list(state.get('seen', []))[-100:]
        ws_price = sorted(p['price_usdc'] for p in selected)[len(selected) // 2]
        for tx_hash, pools in candidates[:5]:
            if time.monotonic() > deadline - 7:
                latest['budget_limited'] = True
                break
            if tx_hash in seen:
                continue
            try:
                tx = rpc('eth_getTransactionByHash', [tx_hash])
                receipt = rpc('eth_getTransactionReceipt', [tx_hash])
                latest['sampled_txs'] += 1
                if receipt.get('blockHash') != tx.get('blockHash') or number(receipt['status']) != 1 or number(tx['value']) != 0:
                    reject('failed_or_native_value')
                    continue
                sender = tx['from'].lower()
                target = (tx.get('to') or '').lower()
                if not target or len(tx.get('input', '')) < 10:
                    reject('missing_target_or_selector')
                    continue
                balances = {WS: 0, USDC: 0}
                pool_flows = {p: {WS: 0, USDC: 0} for p in pools}
                other = False
                paid = 0
                received = 0
                for item in receipt['logs']:
                    topics = item.get('topics', [])
                    if not topics or topics[0].lower() != TRANSFER:
                        continue
                    if len(topics) < 3:
                        other = True
                        break
                    src, dst = address(topics[1]), address(topics[2])
                    token = item['address'].lower()
                    if len(topics) != 3 or len(item.get('data', '')) != 66:
                        if sender in (src, dst):
                            other = True
                        continue
                    amount = number(item['data'])
                    if sender in (src, dst):
                        if token not in balances or ZERO in (src, dst):
                            other = True
                            break
                        balances[token] += amount * (int(dst == sender) - int(src == sender))
                        if token == USDC:
                            paid += amount if src == sender else 0
                            received += amount if dst == sender else 0
                    if token in balances:
                        if src in pool_flows:
                            pool_flows[src][token] -= amount
                        if dst in pool_flows:
                            pool_flows[dst][token] += amount
                if other or balances[WS] != 0 or not (0 < paid <= 300 * 10**6) or received <= 0:
                    reject('incomplete_or_non_roundtrip')
                    continue
                buy = [p for p, f in pool_flows.items() if f[WS] < 0 and f[USDC] > 0]
                sell = [p for p, f in pool_flows.items() if f[WS] > 0 and f[USDC] < 0]
                routes = [(a, b) for a in buy for b in sell if pool_dex[a] != pool_dex[b]]
                if len(routes) != 1 or len(pools) != 2:
                    reject('ambiguous_pool_flow')
                    continue
                a, b = routes[0]
                if -pool_flows[a][WS] != pool_flows[b][WS] or pool_flows[a][USDC] != paid or -pool_flows[b][USDC] != received:
                    reject('unmatched_amounts')
                    continue
                gas = number(receipt['gasUsed']) * number(receipt['effectiveGasPrice']) / 10**18 * ws_price
                net = balances[USDC] / 10**6 - gas
                if not math.isfinite(net) or net <= 0 or net > paid / 10**6 * 0.2:
                    reject('nonpositive_or_outlier')
                    continue
                entry = {'tx': tx_hash, 'sender': sender, 'to': target, 'selector': tx['input'][:10].lower(), 'block': number(receipt['blockNumber']), 'transaction_index': number(receipt['transactionIndex']), 'buy_pool': a, 'sell_pool': b, 'buy_dex': pool_dex[a], 'sell_dex': pool_dex[b], 'paid_usdc': paid / 10**6, 'received_usdc': received / 10**6, 'gas_usd_est': round(gas, 8), 'observed_net_usd': round(net, 8), 'race': 'unknown', 'route_blocks': 0}
                latest['observed_earners'].append(entry)
                latest['observed_net_usd'] += net
                latest['observed_positive'] += 1
                latest['transfer_status'] = 'historical_same_tx_route_observed'
                latest['route_seconds'] = 0
                seen.append(tx_hash)
                state['seen'] = seen[-100:]
            except Exception as exc:
                result['errors'] += 1
                latest['last_error'] = type(exc).__name__
        state['last_block'] = end
        latest['observed_net_usd'] = round(latest['observed_net_usd'], 8)
        latest['status'] = 'historical_scout_only'
        latest['simulation_status'] = 'no_own_transaction_constructed'
    except Exception as exc:
        result['errors'] += 1
        latest['status'] = 'read_error'
        latest['last_error'] = type(exc).__name__
    return result
