"""Optimism の検証済みプールで別の小口実行契約を探す paper scout。"""
import time
import math
import requests
from Crypto.Hash import keccak

INTERVAL_SEC = 600
ENABLED = True
NAME = 'cx_optimism_pool_competitors'
URL = 'http://127.0.0.1:8545/paper/optimism'
POOL = '0xc1738d90e2e26c35784a0d3e3d8a9f795074bca4'
SEED = '0x838113a7b9109e04f1c0116f689eabc95b7b9ca9'
OWN = '0x721c2c3c94f6a5ad72673aefd150a405ce79a1d3'
ZERO = '0x' + '0' * 40
WETH = '0x4200000000000000000000000000000000000006'
TOKENS = {WETH: 18, '0x0b2c639c533813f4aa9d7837caf62653d097ff85': 6, '0x7f5c764cbc14f9669b88837ca1490cca17c31607': 6, '0x94b008aa00579c1307b0ef2c499ad98a8ce58e58': 6, '0xda10009cbd5d07dd0cecc66161fc93d7c9000da1': 18}


def topic(s):
    return '0x' + keccak.new(digest_bits=256, data=s.encode()).hexdigest()


TRANSFER = topic('Transfer(address,address,uint256)')
SWAPS = [topic('Swap(address,uint256,uint256,uint256,uint256,address)'), topic('Swap(address,address,int256,int256,uint160,uint128,int24)'), topic('Swap(address,address,int256,int256,uint160,uint128,int24,uint128,uint128)')]
WRAPS = {topic('Deposit(address,uint256)'), topic('Withdrawal(address,uint256)')}
OTHER = {topic('Mint(address,uint256,uint256)'), topic('Burn(address,uint256,uint256,address)'), topic('Mint(address,address,int24,int24,uint128,uint256,uint256)'), topic('Burn(address,int24,int24,uint128,uint256,uint256)'), topic('Collect(address,address,int24,int24,uint128,uint128)')}


def num(x):
    return int(x, 16) if isinstance(x, str) else int(x)


def addr(x):
    return '0x' + x.lower()[-40:]


def step(state: dict) -> dict:
    until = time.monotonic() + 48
    out = {'opportunities': 0, 'est_net_usd': 0.0, 'positive': 0, 'errors': 0, 'sim_ok': False, 'sim_net_usd': None, 'calldata': None, 'mode': 'scout_only', 'rpc_calls': 0, 'sampled': 0, 'priced': 0, 'excluded': {}, 'candidates': [], 'race': 'unknown'}
    def reject(reason):
        d = out['excluded']
        d[reason] = d.get(reason, 0) + 1
    def remaining():
        left = until - time.monotonic()
        if left < 2:
            raise TimeoutError('budget')
        return min(3.5, left / 2)
    def rpc(method, params):
        out['rpc_calls'] += 1
        r = requests.post(URL, headers={'X-QD-Caller': NAME}, json={'jsonrpc': '2.0', 'id': out['rpc_calls'], 'method': method, 'params': params}, timeout=remaining(), allow_redirects=False)
        r.raise_for_status()
        j = r.json()
        if j.get('error') or j.get('result') is None:
            raise ValueError('rpc_' + method)
        return j['result']
    try:
        head = num(rpc('eth_blockNumber', [])) - 3
        start = max(0, head - 299, int(state.get('cursor', -1)) + 1)
        if start > head:
            return out
        logs = rpc('eth_getLogs', [{'address': POOL, 'fromBlock': hex(start), 'toBlock': hex(head), 'topics': [SWAPS]}])
        logs = sorted((x for x in logs if not x.get('removed')), key=lambda x: (num(x['blockNumber']), num(x['transactionIndex']), num(x['logIndex'])))
        out.update({'from_block': start, 'to_block': head, 'pool_swaps': len(logs), 'detected_at': int(time.time())})
        if not logs:
            state['cursor'] = head
            return out
        ids = ['optimism:' + a for a in TOKENS]
        r = requests.get('https://coins.llama.fi/prices/current/' + ','.join(ids), timeout=remaining(), allow_redirects=False)
        r.raise_for_status()
        prices = {}
        now = int(time.time())
        for key, item in r.json().get('coins', {}).items():
            token = key.split(':')[-1].lower()
            p = float(item.get('price', 0))
            if token in TOKENS and math.isfinite(p) and p > 0 and abs(now - int(item.get('timestamp', 0))) <= 1800 and float(item.get('confidence', 0)) >= 0.9:
                prices[token] = p
        if WETH not in prices:
            raise ValueError('native_price_unavailable')
        history = state.setdefault('history', {})
        for key in list(history):
            rows = [x for x in history[key] if x['at'] >= now - 86400]
            if rows:
                history[key] = rows[-40:]
            else:
                del history[key]
        seen = set(state.get('seen', []))
        ordered = list(state.get('seen', []))
        unique = {}
        previous = {}
        for log in logs:
            h = log['transactionHash'].lower()
            b = num(log['blockNumber'])
            if h not in unique:
                unique[h] = (log, previous.get(b))
            previous[b] = h
        for h, pair in reversed(list(unique.items())):
            if out['sampled'] >= 8 or time.monotonic() > until - 8:
                break
            if h in seen:
                continue
            log, prior = pair
            out['sampled'] += 1
            try:
                tx = rpc('eth_getTransactionByHash', [h])
                dest = (tx.get('to') or '').lower()
                sender = tx['from'].lower()
                data = tx.get('input', '0x').lower()
                if dest in ('', SEED, POOL, ZERO, OWN) or sender in (SEED, OWN) or len(data) < 10 or len(data) > 8194:
                    reject('seed_or_unsupported')
                    continue
                if num(tx.get('value', '0x0')) != 0:
                    reject('native_value')
                    continue
                receipt = rpc('eth_getTransactionReceipt', [h])
                if num(receipt['status']) != 1 or receipt['blockHash'].lower() != log['blockHash'].lower():
                    reject('failed_or_reorg')
                    continue
                if 'l1Fee' not in receipt:
                    reject('missing_l1_fee')
                    continue
                gas = (num(receipt['gasUsed']) * num(receipt['effectiveGasPrice']) + num(receipt['l1Fee']) + num(receipt.get('operatorFee', '0x0'))) / 1e18 * prices[WETH]
                if receipt.get('operatorFeeScalar') and 'operatorFee' not in receipt:
                    gas += (num(receipt.get('operatorFeeConstant', '0x0')) + num(receipt['gasUsed']) * num(receipt['operatorFeeScalar']) / 1e6) / 1e18 * prices[WETH]
                flow = {}
                paid = 0.0
                received = 0.0
                swaps = []
                sequence = []
                bad = None
                for ev in sorted(receipt['logs'], key=lambda e: num(e['logIndex'])):
                    ts = [t.lower() for t in ev.get('topics', [])]
                    if not ts:
                        continue
                    token = ev['address'].lower()
                    if ts[0] in SWAPS:
                        swaps.append(token)
                        sequence.append('swap:' + token)
                    if ts[0] in OTHER or (token == WETH and ts[0] in WRAPS):
                        bad = 'mint_burn_collect_or_wrap'
                        break
                    if ts[0] != TRANSFER or len(ts) < 3:
                        continue
                    a, b = addr(ts[1]), addr(ts[2])
                    if sender in (a, b):
                        bad = 'sender_inventory'
                        break
                    if dest not in (a, b) or a == b:
                        continue
                    if ZERO in (a, b) or len(ts) != 3 or len(ev['data']) != 66:
                        bad = 'issuance_or_nonstandard'
                        break
                    if token not in prices:
                        bad = 'unknown_or_unpriced_token'
                        break
                    amount = num(ev['data'])
                    usd = amount / (10 ** TOKENS[token]) * prices[token]
                    sign = 1 if b == dest else -1
                    flow[token] = flow.get(token, 0) + sign * amount
                    if sign < 0:
                        paid += usd
                    else:
                        received += usd
                    sequence.append(('in:' if sign > 0 else 'out:') + token)
                if bad:
                    reject(bad)
                    continue
                if POOL not in swaps or len(swaps) < 2 or not (0 < paid <= 300) or received <= 0:
                    reject('not_small_multiswap')
                    continue
                if len(flow) < 2:
                    reject('incomplete_flow')
                    continue
                net = received - paid - gas
                if not math.isfinite(net) or abs(net) > 30:
                    reject('outlier')
                    continue
                key = dest + '/' + data[:10]
                row = {'at': now, 'hash': h, 'block': num(log['blockNumber']), 'index': num(log['transactionIndex']), 'net': round(net, 8), 'gas': round(gas, 8), 'paid': round(paid, 5), 'prior_pool_tx': prior, 'sequence': sequence[:16], 'bytes': (len(data) - 2) // 2}
                history[key] = (history.get(key, []) + [row])[-40:]
                out['priced'] += 1
            except TimeoutError:
                out['budget_exhausted'] = True
                break
            except Exception as exc:
                out['errors'] += 1
                out['last_error'] = type(exc).__name__
                continue
            finally:
                seen.add(h)
                ordered.append(h)
        state['seen'] = ordered[-500:]
        state['cursor'] = head
        out['unsampled'] = sum(1 for h in unique if h not in seen)
        ranked = []
        for key, rows in history.items():
            n = len(rows)
            share = sum(x['net'] > 0 for x in rows) / n
            total = sum(x['net'] for x in rows)
            if n < 10 or share < 0.7 or total <= 0:
                continue
            dest, selector = key.split('/')
            best = max(rows, key=lambda x: x['net'])
            ranked.append({'target': dest, 'selector': selector, 'priced_txs': n, 'positive_share': round(share, 4), 'observed_net_usd': round(total, 6), 'best_tx': best, 'same_block_prior_count': sum(bool(x['prior_pool_tx']) for x in rows), 'sim_ok': False, 'sim_net_usd': None, 'calldata': {'selector': selector, 'bytes': best['bytes']}, 'status': 'needs_native_trace_and_abi'})
        out['candidates'] = sorted(ranked, key=lambda x: x['observed_net_usd'], reverse=True)[:5]
        out['competitor_groups'] = len(history)
        out['qualified_groups'] = len(ranked)
        out['simulation_reason'] = 'No executable own-address transaction established; historical proceeds excluded.'
        if len(history) > 150:
            keep = sorted(history, key=lambda k: (len(history[k]), history[k][-1]['at']), reverse=True)[:150]
            state['history'] = {k: history[k] for k in keep}
    except Exception as exc:
        out['errors'] += 1
        out['last_error'] = type(exc).__name__
    return out
