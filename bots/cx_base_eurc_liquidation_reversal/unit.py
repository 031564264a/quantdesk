import time
import requests
from Crypto.Hash import keccak
from eth_abi import encode, decode

INTERVAL_SEC = 900
ENABLED = True
NAME = 'cx_base_eurc_liquidation_reversal'
URL = 'http://127.0.0.1:8545/paper/base'
POOL = '0xb57bdfdb5fe848f999b45a868131a50b2ebe1755'
EURC = '0x60a3e35cc302bfa44cb288bc5a4f316fdb1adb42'
WETH = '0x4200000000000000000000000000000000000006'
MARKET = '0x628ff693426583d9a7fb391e54366292f509d457'
PEER = '0x82732709c04c243fb3d744be009748157cad7a45'
PROOF = '0xd7de60b4db2b1d96207b5290a0063588b8125fee0cd702a2fa3fca49c096d4d1'


def digest(s):
    h = keccak.new(digest_bits=256)
    h.update(s.encode())
    return '0x' + h.hexdigest()


SWAP = digest('Swap(address,address,int256,int256,uint160,uint128,int24)')
LIQ = digest('LiquidateBorrow(address,address,uint256,address,uint256)')
TRANSFER = digest('Transfer(address,address,uint256)')


def raw(x):
    return bytes.fromhex(x[2:])


def addr(x):
    return '0x' + x[-40:].lower()


def step(state: dict) -> dict:
    end = time.monotonic() + 48
    out = {'opportunities': 0, 'est_net_usd': 0.0, 'positive': 0, 'errors': 0, 'sim_ok': False, 'sim_net_usd': None, 'calldata': None, 'mode': 'scout', 'pool': POOL, 'chain': 'base', 'race': 'unknown', 'observations': []}
    calls = 0
    session = requests.Session()
    session.trust_env = False

    def rpc(method, params):
        nonlocal calls
        left = end - time.monotonic()
        if left < 1 or calls >= 18:
            raise TimeoutError('budget')
        calls += 1
        r = session.post(URL, headers={'X-QD-Caller': NAME}, json={'jsonrpc': '2.0', 'id': calls, 'method': method, 'params': params}, timeout=min(3.5, left), allow_redirects=False)
        r.raise_for_status()
        j = r.json()
        if 'error' in j:
            raise RuntimeError(str(j['error'].get('code', 'rpc')))
        if j.get('result') is None:
            raise ValueError('missing_result')
        return j['result']

    def read(target, sig, typ, block):
        data = digest(sig)[:10]
        return decode([typ], raw(rpc('eth_call', [{'to': target, 'data': data}, block])))[0]

    def swap(log, zero):
        a, b, p, liquidity, tick = decode(['int256', 'int256', 'uint160', 'uint128', 'int24'], raw(log['data'])[:160])
        if p <= 0 or a * b >= 0:
            raise ValueError('swap_shape')
        e, w = (a, b) if zero == EURC else (b, a)
        return {'block': int(log['blockNumber'], 16), 'index': int(log['transactionIndex'], 16), 'log': int(log['logIndex'], 16), 'tx': log['transactionHash'].lower(), 'eurc': e, 'weth': w, 'sqrt': p, 'tick': tick, 'liquidity': liquidity, 'recipient': addr(log['topics'][2])}

    def receipt(tx):
        r = rpc('eth_getTransactionReceipt', [tx])
        if int(r['status'], 16) != 1 or r['transactionHash'].lower() != tx:
            raise ValueError('receipt')
        return r

    def liquidation(r):
        for l in r['logs']:
            if l['address'].lower() != MARKET or not l['topics'] or l['topics'][0].lower() != LIQ:
                continue
            words = b''.join(raw(t) for t in l['topics'][1:]) + raw(l['data'])
            if len(words) != 160:
                continue
            who, user, amount, coll, seized = decode(['address', 'address', 'uint256', 'address', 'uint256'], words)
            if who.lower() == PEER and coll.lower() == '0xb682c840b5f4fc58b20769e691a6fa1305a501a2':
                return {'borrower': user.lower(), 'repay': amount, 'seized': seized}
        return None

    def inspect(s):
        r = receipt(s['tx'])
        actor = (r.get('to') or '').lower()
        accounts = {actor, r['from'].lower()}
        delta = {}
        venues = set()
        for l in r['logs']:
            ts = l.get('topics', [])
            token = l['address'].lower()
            if ts and ts[0].lower() == SWAP:
                venues.add(token)
            if len(ts) != 3 or ts[0].lower() != TRANSFER or len(l['data']) != 66:
                continue
            direction = int(addr(ts[2]) in accounts) - int(addr(ts[1]) in accounts)
            if direction:
                delta[token] = delta.get(token, 0) + direction * int(l['data'], 16)
        delta = {k: v for k, v in delta.items() if v}
        gas = int(r['gasUsed'], 16) * int(r['effectiveGasPrice'], 16)
        l1 = r.get('l1Fee')
        if l1 is not None:
            gas += int(l1, 16)
        tx = rpc('eth_getTransactionByHash', [s['tx']])
        simple = bool(actor) and int(tx.get('value', '0x0'), 16) == 0 and l1 is not None and set(delta) == {WETH} and delta[WETH] > gas and len(venues) >= 2
        return {'actor': actor, 'sender': r['from'].lower(), 'selector': tx.get('input', '')[:10], 'venues': sorted(venues)[:8], 'token_delta': dict(list(delta.items())[:12]), 'gas_wei': gas, 'l1_known': l1 is not None, 'candidate_weth_after_gas_wei': delta.get(WETH, 0) - gas if simple else None, 'verification': 'receipt_only'}

    try:
        head = int(rpc('eth_blockNumber', []), 16) - 8
        if head < 1:
            raise ValueError('head')
        tag = hex(head)
        if not state.get('checked'):
            zero = read(POOL, 'token0()', 'address', tag).lower()
            one = read(POOL, 'token1()', 'address', tag).lower()
            if {zero, one} != {EURC, WETH}:
                raise ValueError('pair_mismatch')
            if read(EURC, 'decimals()', 'uint8', tag) != 6 or read(WETH, 'decimals()', 'uint8', tag) != 18:
                raise ValueError('decimals_mismatch')
            r = receipt(PROOF)
            proof_liq = liquidation(r)
            events = [swap(l, zero) for l in r['logs'] if l['address'].lower() == POOL and l['topics'] and l['topics'][0].lower() == SWAP]
            if not proof_liq or proof_liq['repay'] != 216724185875519 or not any(x['eurc'] == 335843 and x['weth'] == -231036598399817 for x in events):
                raise ValueError('evidence_mismatch')
            state.update({'checked': True, 'zero': zero, 'proof_liq': proof_liq})
        zero = state['zero']
        out['proof_liq'] = state['proof_liq']
        start = int(state.get('cursor', head - 449))
        if start > head:
            out['status'] = 'caught_up'
            return out
        span = max(16, min(900, int(state.get('span', 450))))
        stop = min(head, start + span - 1)
        try:
            logs = rpc('eth_getLogs', [{'address': POOL, 'fromBlock': hex(start), 'toBlock': hex(stop), 'topics': [SWAP]}])
        except Exception:
            state['span'] = max(16, span // 2)
            raise
        events = sorted([swap(l, zero) for l in logs if not l.get('removed')], key=lambda x: (x['block'], x['index'], x['log']))
        previous = state.get('previous')
        pending = list(state.get('pending', []))
        counters = {'distortions': 0, 'reversals': 0, 'peer_liquidations': 0, 'receipt_candidates': 0, 'uninspected': 0}
        actors = set()
        for s in events:
            pending = [p for p in pending if s['block'] - p['block'] <= 5]
            if s['eurc'] < 0:
                matches = [p for p in pending if p['tx'] != s['tx']]
                if matches:
                    p = matches[-1]
                    pending = [x for x in pending if x['tx'] == s['tx']]
                    counters['reversals'] += 1
                    row = {'trigger': p['tx'], 'reverse': s['tx'], 'trigger_block': p['block'], 'reverse_block': s['block'], 'trigger_index': p['index'], 'reverse_index': s['index'], 'blocks_to_reverse': s['block'] - p['block'], 'move_bps': p['move_bps'], 'recovery_fraction': round((s['sqrt'] ** 2 - p['sqrt'] ** 2) / (p['before'] ** 2 - p['sqrt'] ** 2), 5), 'race': 'unknown'}
                    if calls <= 15 and time.monotonic() < end - 11 and len(out['observations']) < 3:
                        try:
                            row['liquidation'] = liquidation(receipt(p['tx']))
                            if row['liquidation']:
                                counters['peer_liquidations'] += 1
                                row.update(inspect(s))
                                actors.add(row['actor'])
                                if row['candidate_weth_after_gas_wei'] is not None:
                                    counters['receipt_candidates'] += 1
                        except Exception as exc:
                            out['errors'] += 1
                            row['failure'] = str(exc)[:100]
                        out['observations'].append(row)
                    else:
                        counters['uninspected'] += 1
            if previous and s['eurc'] > 0 and previous['sqrt'] != s['sqrt']:
                before = previous['sqrt']
                ratio = (s['sqrt'] / before) ** 2
                price_ratio = ratio if zero == EURC else 1 / ratio
                move = (1 - price_ratio) * 10000
                if move >= 100:
                    counters['distortions'] += 1
                    pending.append({'tx': s['tx'], 'block': s['block'], 'index': s['index'], 'sqrt': s['sqrt'], 'before': before, 'move_bps': round(move, 4)})
            previous = s
        state.update({'cursor': stop + 1, 'span': min(900, span + 50), 'previous': previous, 'pending': [p for p in pending if stop - p['block'] <= 5][-32:]})
        out.update(counters)
        out.update({'from_block': start, 'to_block': stop, 'head_gap': head - stop, 'swaps': len(events), 'competitors': len(actors), 'detected_at': int(time.time()), 'status': 'observed'})
    except Exception as exc:
        out['errors'] += 1
        out['status'] = 'incomplete'
        out['failure'] = str(exc)[:150]
    finally:
        session.close()
        out['rpc_calls'] = calls
    return out
