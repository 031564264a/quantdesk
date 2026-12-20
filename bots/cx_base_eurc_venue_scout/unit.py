import time
import requests
from eth_abi import decode
from Crypto.Hash import keccak

INTERVAL_SEC = 900
ENABLED = True
NAME = 'cx_base_eurc_venue_scout'
URL = 'http://127.0.0.1:8545/paper/base'
EUR = '0x60a3e35cc302bfa44cb288bc5a4f316fdb1adb42'
WETH = '0x4200000000000000000000000000000000000006'
POOL = '0xb57bdfdb5fe848f999b45a868131a50b2ebe1755'
PEER = '0x82732709c04c243fb3d744be009748157cad7a45'
PROOF = '0xd7de60b4db2b1d96207b5290a0063588b8125fee0cd702a2fa3fca49c096d4d1'


def digest(s):
    return '0x' + keccak.new(digest_bits=256, data=s.encode()).hexdigest()


V3 = digest('Swap(address,address,int256,int256,uint160,uint128,int24)')
V2 = digest('Swap(address,uint256,uint256,uint256,uint256,address)')
TRANSFER = digest('Transfer(address,address,uint256)')
LIQ = digest('LiquidateBorrow(address,address,uint256,address,uint256)')


def addr(x):
    return '0x' + x[-40:].lower()


def step(state: dict) -> dict:
    start = time.monotonic()
    deadline = start + 48
    latest = {'sim_ok': False, 'sim_net_usd': None, 'calldata': None, 'mode': 'scout', 'race': 'unknown', 'findings': []}
    result = {'opportunities': 0, 'est_net_usd': 0.0, 'positive': 0, 'errors': 0, 'latest': latest}
    session = requests.Session()
    session.trust_env = False
    session.headers.update({'X-QD-Caller': NAME})
    calls = 0

    def rpc(method, params):
        nonlocal calls
        left = deadline - time.monotonic()
        if left < 3 or calls >= 28:
            raise TimeoutError('budget')
        calls += 1
        response = session.post(URL, json={'jsonrpc': '2.0', 'id': calls, 'method': method, 'params': params}, timeout=(1, min(3, left - 1)))
        response.raise_for_status()
        obj = response.json()
        if obj.get('error') or obj.get('result') is None:
            raise ValueError(str(obj.get('error', 'empty'))[:140])
        return obj['result']

    def read(target, sig, block):
        raw = rpc('eth_call', [{'to': target, 'data': digest(sig)[:10]}, block])
        if len(raw) != 66:
            raise ValueError('abi_length')
        return raw

    cache = state.setdefault('pairs', {})

    def pair(pool, block):
        if pool not in cache:
            a = addr(read(pool, 'token0()', block))
            b = addr(read(pool, 'token1()', block))
            if len(cache) >= 48:
                cache.pop(next(iter(cache)))
            cache[pool] = [a, b]
        return cache[pool]

    def swap(log, block):
        topics = log.get('topics', [])
        if not topics or topics[0].lower() not in (V3, V2):
            return None
        pool = log['address'].lower()
        assets = pair(pool, block)
        if set(assets) != {EUR, WETH}:
            return None
        raw = bytes.fromhex(log['data'][2:])
        if topics[0].lower() == V3:
            a, b, _, _, _ = decode(['int256', 'int256', 'uint160', 'uint128', 'int24'], raw)
        else:
            ai, bi, ao, bo = decode(['uint256'] * 4, raw)
            a, b = ai - ao, bi - bo
        if a * b >= 0:
            return None
        amounts = dict(zip(assets, [a, b]))
        return {'pool': pool, 'eur': amounts[EUR], 'weth': amounts[WETH], 'index': int(log['logIndex'], 16)}

    try:
        head = int(rpc('eth_blockNumber', []), 16) - 6
        block = hex(head)
        latest['block'] = head
        if not state.get('checked'):
            if set(pair(POOL, block)) != {EUR, WETH}:
                raise ValueError('reference_pair_mismatch')
            decimals = [int(read(t, 'decimals()', block), 16) for t in (EUR, WETH)]
            if decimals != [6, 18]:
                raise ValueError('decimals_mismatch')
            proof = rpc('eth_getTransactionReceipt', [PROOF])
            if int(proof['status'], 16) != 1:
                raise ValueError('reference_failed')
            found_liq = False
            found_swap = False
            for log in proof['logs']:
                ts = log.get('topics', [])
                if not ts:
                    continue
                if ts[0].lower() == LIQ and log['address'].lower() == '0x628ff693426583d9a7fb391e54366292f509d457':
                    if len(ts) > 1:
                        who = addr(ts[1])
                    else:
                        who = addr(log['data'][2:66])
                    found_liq = found_liq or who == PEER
                if log['address'].lower() == POOL and ts[0].lower() == V3:
                    leg = swap(log, proof['blockNumber'])
                    found_swap = found_swap or bool(leg and leg['eur'] == 335843 and leg['weth'] == -231036598399817)
            if not (found_liq and found_swap):
                raise ValueError('reference_event_mismatch')
            state['checked'] = True
        latest['reference_verified'] = True
        span = max(16, min(500, int(state.get('span', 180))))
        first = max(0, int(state.get('cursor', head - span + 1)))
        if first > head:
            latest['reason'] = 'no_new_block'
            return result
        last = min(head, first + span - 1)
        try:
            logs = rpc('eth_getLogs', [{'address': POOL, 'fromBlock': hex(first), 'toBlock': hex(last), 'topics': [V3]}])
        except Exception:
            state['span'] = max(16, span // 2)
            raise
        state['span'] = min(500, span + 20)
        latest['range'] = [first, last]
        latest['reference_swaps'] = len(logs)
        pending = state.setdefault('pending', [])
        seen = state.setdefault('seen', [])
        fresh = []
        for log in logs:
            txid = log['transactionHash'].lower()
            if not log.get('removed') and txid not in seen and txid not in pending and txid not in fresh:
                fresh.append(txid)
        pending.extend(fresh)
        latest['dropped'] = max(0, len(pending) - 36)
        pending[:] = pending[-36:]
        state['cursor'] = last + 1
        checked = 0
        for txid in list(pending[:6]):
            if time.monotonic() > deadline - 6 or calls >= 23:
                break
            try:
                receipt = rpc('eth_getTransactionReceipt', [txid])
                if int(receipt['status'], 16) != 1:
                    pending.remove(txid)
                    continue
                events = receipt['logs']
                pools = {x['address'].lower() for x in events if x.get('topics') and x['topics'][0].lower() in (V2, V3)}
                if 2 <= len(pools) <= 5 and POOL in pools:
                    legs = []
                    for event in events:
                        leg = swap(event, receipt['blockNumber'])
                        if leg:
                            legs.append(leg)
                    legs.sort(key=lambda x: x['index'])
                    if len(legs) == 2 and len({x['pool'] for x in legs}) == 2 and POOL in {x['pool'] for x in legs} and legs[0]['eur'] * legs[1]['eur'] < 0:
                        tx = rpc('eth_getTransactionByHash', [txid])
                        if not tx.get('to'):
                            pending.remove(txid)
                            continue
                        sender = tx['from'].lower()
                        target = tx['to'].lower()
                        scope = {sender, target}
                        flows = {}
                        for event in events:
                            ts = event.get('topics', [])
                            if len(ts) != 3 or ts[0].lower() != TRANSFER or len(event['data']) != 66:
                                continue
                            src, dst = addr(ts[1]), addr(ts[2])
                            delta = int(dst in scope) - int(src in scope)
                            if delta:
                                token = event['address'].lower()
                                flows[token] = flows.get(token, 0) + delta * int(event['data'], 16)
                        gas = int(receipt['gasUsed'], 16) * int(receipt['effectiveGasPrice'], 16)
                        l1 = receipt.get('l1Fee')
                        net = None
                        if l1 is not None and int(tx.get('value', '0x0'), 16) == 0:
                            net = flows.get(WETH, 0) - gas - int(l1, 16)
                        clean = all(v == 0 for t, v in flows.items() if t != WETH)
                        finding = {'tx': txid, 'block': int(receipt['blockNumber'], 16), 'sender': sender, 'target': target, 'selector': tx['input'][:10], 'legs': legs, 'flows': {k: str(v) for k, v in flows.items() if v}, 'gas_wei': str(gas), 'l1_fee_wei': str(int(l1, 16)) if l1 is not None else None, 'observed_net_wei': str(net) if net is not None else None, 'candidate': bool(clean and net is not None and net > 0 and len(pools) == 2), 'verified': False}
                        latest['findings'].append(finding)
                        history = state.setdefault('findings', [])
                        history.append(finding)
                        history[:] = history[-12:]
                pending.remove(txid)
                seen.append(txid)
                seen[:] = seen[-96:]
                checked += 1
            except TimeoutError:
                latest['reason'] = 'budget'
                break
            except Exception as exc:
                result['errors'] += 1
                latest['last_error'] = str(exc)[:140]
                retries = state.setdefault('retries', {})
                retries[txid] = retries.get(txid, 0) + 1
                if retries[txid] >= 2:
                    pending.remove(txid)
                    retries.pop(txid, None)
                break
        latest['receipts_checked'] = checked
        latest['pending'] = len(pending)
        latest['candidate_count'] = sum(int(x['candidate']) for x in latest['findings'])
        latest['history_count'] = len(state.get('findings', []))
        latest.setdefault('reason', 'research_only')
    except Exception as exc:
        result['errors'] += 1
        latest['last_error'] = str(exc)[:160]
    finally:
        session.close()
        latest['rpc_calls'] = calls
        latest['elapsed_sec'] = round(time.monotonic() - start, 3)
    return result
