import time
import requests
from Crypto.Hash import keccak

INTERVAL_SEC = 600
ENABLED = True
NAME = 'cx_bsc_thin_pool_backrun'
URL = 'http://127.0.0.1:8545/paper/bsc'
TOKEN = '0x9dc44ae5be187eca9e2a67e33f27a4c91cea1223'
USD = '0x55d398326f99059ff775485246999027b3197955'
WBNB = '0xbb4cdb9cbd36b01bd1cbaebf2de08d9173bc095c'
ME = '0x721c2c3c94f6a5ad72673aefd150a405ce79a1d3'
EXCLUDE = {'0x278d858f05b94576c1e6f73285886876ff6ef8d2', '0x2fba633d7b9bfe947cfa7d2d86aef05014b41024', '0xe2fa480bd15c45574ccd3e7d6c95dd911bc7a238'}


def topic(s):
    h = keccak.new(digest_bits=256)
    h.update(s.encode())
    return '0x' + h.hexdigest()


SWAP = topic('Swap(address,uint256,uint256,uint256,uint256,address)')
SYNC = topic('Sync(uint112,uint112)')
TRANSFER = topic('Transfer(address,address,uint256)')


def words(s):
    s = s[2:]
    if len(s) % 64:
        raise ValueError('abi_length')
    return [int(s[i:i+64], 16) for i in range(0, len(s), 64)]


def addr(s):
    return '0x' + s[-40:].lower()


def order(log):
    return tuple(int(log[k], 16) for k in ('blockNumber', 'transactionIndex', 'logIndex'))


def delta(logs, who):
    balances = {USD: 0, TOKEN: 0}
    for log in logs:
        t = log.get('topics', [])
        if not t or t[0].lower() != TRANSFER:
            continue
        if len(t) < 3:
            return None
        a, b = addr(t[1]), addr(t[2])
        if who not in (a, b):
            continue
        asset = log['address'].lower()
        if len(t) != 3 or asset not in balances:
            return None
        amount = words(log['data'])
        if len(amount) != 1:
            return None
        balances[asset] += amount[0] * (int(b == who) - int(a == who))
    if balances[TOKEN] != 0:
        return None
    return balances[USD] / 1e18


def step(state: dict) -> dict:
    deadline = time.monotonic() + 48
    counts = {'rpc': 0, 'errors': 0}
    problems = []
    rows = []
    result = {'opportunities': 0, 'est_net_usd': 0.0, 'positive': 0, 'errors': 0, 'chain': 'bsc', 'pools': [], 'blocks_scanned': 0, 'shocks': 0, 'reverse_txs': 0, 'competitors': 0, 'observed_net_usd': 0.0, 'sim_ok': 0, 'sim_net_usd': None, 'calldata': [], 'samples': rows, 'race': 'unknown'}
    session = requests.Session()
    session.trust_env = False

    def get(url, body=None):
        left = deadline - time.monotonic()
        if left < 1:
            raise TimeoutError('budget')
        kw = {'timeout': (min(1.5, left / 3), min(3.0, left / 2)), 'allow_redirects': False}
        if body is None:
            r = session.get(url, **kw)
        else:
            r = session.post(url, json=body, headers={'X-QD-Caller': NAME}, **kw)
        r.raise_for_status()
        return r.json()

    def rpc(method, params):
        if counts['rpc'] >= 30:
            raise TimeoutError('rpc_budget')
        counts['rpc'] += 1
        j = get(URL, {'jsonrpc': '2.0', 'id': counts['rpc'], 'method': method, 'params': params})
        if j.get('error'):
            raise ValueError(str(j['error'].get('message', 'rpc_error'))[:100])
        if j.get('result') is None:
            raise ValueError('missing_result')
        return j['result']

    def error(e):
        counts['errors'] += 1
        if len(problems) < 5:
            problems.append(str(e)[:100])

    def call(to, data, block):
        return rpc('eth_call', [{'to': to, 'data': data}, block])

    def discover(block):
        data = get('https://api.dexscreener.com/latest/dex/tokens/' + TOKEN)
        candidates = {}
        for p in data.get('pairs') or []:
            if p.get('chainId') != 'bsc':
                continue
            assets = {p.get(k, {}).get('address', '').lower() for k in ('baseToken', 'quoteToken')}
            if assets != {USD, TOKEN}:
                continue
            a = p.get('pairAddress', '').lower()
            tvl = float((p.get('liquidity') or {}).get('usd') or 0)
            if len(a) == 42 and a.startswith('0x') and 1000 <= tvl <= 10000000:
                int(a[2:], 16)
                candidates[a] = tvl
        ranked = sorted(candidates, key=candidates.get)
        selected = list(dict.fromkeys(ranked[:2] + ranked[-1:]))
        pools = {}
        for a in selected:
            try:
                x = call(a, '0x0dfe1681', block)
                y = call(a, '0xd21220a7', block)
                reserves = words(call(a, '0x0902f1ac', block))
                if len(x) != 66 or len(y) != 66 or len(reserves) != 3:
                    continue
                if {addr(x), addr(y)} != {USD, TOKEN} or min(reserves[:2]) <= 0:
                    continue
                pools[a] = {'usd0': addr(x) == USD, 'tvl': round(candidates[a], 2)}
            except Exception as e:
                error(e)
        return pools

    def simulate(tx, block, bnb, sample):
        data = tx['input'].lower()
        target = tx['to'].lower()
        summary = {'to': target, 'selector': data[:10], 'bytes': (len(data)-2)//2, 'hash': topic_bytes(data), 'from': ME, 'value': 0, 'gas': 650000}
        sample['calldata'] = summary
        result['calldata'].append(summary)
        candidate = {'from': ME, 'to': target, 'data': data, 'value': '0x0', 'gas': hex(650000)}
        sample['sim_ok'] = False
        sample['sim_net_usd'] = None
        try:
            rpc('eth_call', [candidate, block])
            sample['sim_ok'] = True
            result['sim_ok'] += 1
            cfg = {'blockStateCalls': [{'calls': [candidate]}], 'traceTransfers': True, 'validation': False}
            sim = rpc('eth_simulateV1', [cfg, block])[0]['calls'][0]
            if int(sim.get('status', '0x0'), 16) != 1:
                sample['sim_reason'] = 'simulation_reverted'
                return
            gross = delta(sim.get('logs', []), ME)
            if gross is None or bnb is None:
                sample['sim_reason'] = 'unpriced_or_nonflat'
                return
            gas_price = int(rpc('eth_gasPrice', []), 16)
            gas = int(sim['gasUsed'], 16) * gas_price / 1e18 * bnb
            net = gross - gas
            sample['sim_net_usd'] = round(net, 8)
            sample['sim_gas_usd'] = round(gas, 8)
            if result['sim_net_usd'] is None:
                result['sim_net_usd'] = 0.0
            result['sim_net_usd'] += net
            result['est_net_usd'] += net
            result['positive'] += int(net > 0)
        except Exception as e:
            sample['sim_reason'] = str(e)[:100]
            if 'revert' not in str(e).lower():
                error(e)

    def topic_bytes(data):
        h = keccak.new(digest_bits=256)
        h.update(bytes.fromhex(data[2:]))
        return '0x' + h.hexdigest()

    try:
        head = int(rpc('eth_blockNumber', []), 16) - 3
        block = hex(head)
        now = int(time.time())
        if now - state.get('discovered', 0) >= 3600 or 'pools' not in state:
            state['pools'] = discover(block)
            state['discovered'] = now
        pools = state['pools']
        result['pools'] = [{'address': k, **v} for k, v in pools.items()]
        thin = {a for a, v in pools.items() if v['tvl'] <= 150000}
        if len(pools) < 2 or not thin:
            result['reason'] = 'need_two_verified_v2_pools_and_one_thin_pool'
        else:
            previous = state.get('last', head - 180)
            start = max(head - 219, previous + 1 - 4)
            result['gap_blocks'] = max(0, start - previous - 1)
            if head > previous and start <= head:
                logs = rpc('eth_getLogs', [{'fromBlock': hex(start), 'toBlock': block, 'address': list(pools), 'topics': [[SWAP, SYNC]]}])
                logs = sorted((l for l in logs if not l.get('removed')), key=order)
                result['blocks_scanned'] = head - start + 1
                syncs = {}
                swaps = []
                for l in logs:
                    a = l['address'].lower()
                    if a not in pools:
                        continue
                    key = (a, l['transactionHash'])
                    w = words(l['data'])
                    if l['topics'][0].lower() == SYNC and len(w) == 2:
                        syncs[key] = w
                        continue
                    if l['topics'][0].lower() != SWAP or len(w) != 4 or key not in syncs:
                        continue
                    r0, r1 = syncs.pop(key)
                    d0, d1 = w[0]-w[2], w[1]-w[3]
                    if d0*d1 >= 0 or min(r0, r1, r0-d0, r1-d1) <= 0:
                        continue
                    if not pools[a]['usd0']:
                        r0, r1, d0, d1 = r1, r0, d1, d0
                    before = (r0-d0)/(r1-d1)
                    after = r0/r1
                    swaps.append({'pool': a, 'hash': l['transactionHash'], 'order': order(l), 'before': before, 'after': after, 'move': after/before-1, 'usd': abs(d0)/1e18, 'direction': 1 if d0 > 0 else -1})
                seen = set(state.get('seen', []))
                candidates = []
                for i, s in enumerate(swaps):
                    if s['pool'] not in thin or abs(s['move']) < 0.03 or s['usd'] < 0.01*pools[s['pool']]['tvl']:
                        continue
                    if s['order'][0] <= previous - 4:
                        continue
                    result['shocks'] += 1
                    for t in swaps[i+1:]:
                        distance = t['order'][0]-s['order'][0]
                        if distance > 4:
                            break
                        if t['pool'] != s['pool'] or t['hash'] == s['hash'] or t['direction'] == s['direction']:
                            continue
                        if t['hash'] in seen or t['order'][0] <= previous:
                            continue
                        result['reverse_txs'] += 1
                        other = [z for z in swaps if z['hash'] == t['hash'] and z['pool'] != t['pool'] and z['direction'] != t['direction']]
                        if not other or t['usd'] > 300:
                            continue
                        recovery = abs(t['after']/s['before']-1) <= abs(s['move'])*0.5
                        candidates.append((s, t, other[0], distance, recovery))
                        seen.add(t['hash'])
                        break
                result['candidate_count'] = len(candidates)
                bnb = None
                if candidates:
                    try:
                        key = 'bsc:' + WBNB
                        coin = get('https://coins.llama.fi/prices/current/' + key)['coins'][key]
                        price = float(coin['price'])
                        if 0 < price < 100000 and abs(now-int(coin['timestamp'])) < 1800:
                            bnb = price
                    except Exception as e:
                        error(e)
                competitors = set()
                done = list(state.get('seen', []))
                for s, t, other, distance, recovery in candidates[:2]:
                    if time.monotonic() > deadline - 8 or counts['rpc'] > 24:
                        break
                    try:
                        tx = rpc('eth_getTransactionByHash', [t['hash']])
                        receipt = rpc('eth_getTransactionReceipt', [t['hash']])
                        who = tx['from'].lower()
                        target = (tx.get('to') or '').lower()
                        data = tx.get('input', '0x')
                        if int(receipt['status'], 16) != 1 or receipt['blockHash'] != tx['blockHash'] or int(tx['blockNumber'], 16) != t['order'][0]:
                            continue
                        if int(tx['value'], 16) != 0 or target in EXCLUDE or len(target) != 42 or len(data) < 10 or len(data) > 8194:
                            continue
                        done.append(t['hash'])
                        gross = delta(receipt['logs'], who)
                        sample = {'shock_tx': s['hash'], 'tx': t['hash'], 'pool': s['pool'], 'exit_pool': other['pool'], 'shock_pct': round(s['move']*100, 4), 'shock_usd': round(s['usd'], 4), 'reverse_usd': round(t['usd'], 4), 'shock_block': s['order'][0], 'shock_index': s['order'][1], 'taken_block': t['order'][0], 'taken_index': t['order'][1], 'detected_block': head+3, 'detected_at': now, 'blocks_to_reverse': distance, 'blocks_to_half_recovery': distance if recovery else None, 'earner': who, 'observed_net_usd': None, 'race': 'lost_race', 'sim_ok': False, 'sim_net_usd': None}
                        rows.append(sample)
                        if gross is None or gross <= 0 or bnb is None:
                            sample['reason'] = 'unpriced_or_no_closed_usdt_gain'
                            continue
                        gas = int(receipt['gasUsed'], 16)*int(receipt['effectiveGasPrice'], 16)/1e18*bnb
                        net = gross-gas
                        sample['observed_net_usd'] = round(net, 8)
                        sample['observed_gas_usd'] = round(gas, 8)
                        sample['observed_scope'] = 'erc20_only_internal_native_unverified'
                        if net <= 0:
                            continue
                        competitors.add(who)
                        result['observed_net_usd'] += net
                        result['opportunities'] += 1
                        simulate(tx, block, bnb, sample)
                    except Exception as e:
                        error(e)
                result['competitors'] = len(competitors)
                result['unexamined'] = max(0, len(candidates)-len(rows))
                result['race'] = 'lost_race' if rows else 'unknown'
                state['seen'] = done[-128:]
                state['last'] = head
    except Exception as e:
        error(e)
    finally:
        session.close()
    result['rpc_calls'] = counts['rpc']
    result['errors'] = counts['errors']
    result['errors_detail'] = problems
    for k in ('est_net_usd', 'observed_net_usd', 'sim_net_usd'):
        if result[k] is not None:
            result[k] = round(result[k], 8)
    result['elapsed_sec'] = round(48-(deadline-time.monotonic()), 3)
    return result
