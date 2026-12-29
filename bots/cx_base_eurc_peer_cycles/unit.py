import time
import requests
from Crypto.Hash import keccak

INTERVAL_SEC = 900
ENABLED = True
NAME = 'cx_base_eurc_peer_cycles'
URL = 'http://127.0.0.1:8545/research/base'
POOL = '0xb57bdfdb5fe848f999b45a868131a50b2ebe1755'
EURC = '0x60a3e35cc302bfa44cb288bc5a4f316fdb1adb42'
WETH = '0x4200000000000000000000000000000000000006'
ZERO = '0x' + '0' * 40


def topic(s):
    h = keccak.new(digest_bits=256)
    h.update(s.encode())
    return '0x' + h.hexdigest()


SWAP3 = topic('Swap(address,address,int256,int256,uint160,uint128,int24)')
SWAP2 = topic('Swap(address,uint256,uint256,uint256,uint256,address)')
TRANSFER = topic('Transfer(address,address,uint256)')
LIQ = topic('LiquidateBorrow(address,address,uint256,address,uint256)')
AAVE = topic('LiquidationCall(address,address,address,uint256,uint256,address,bool)')
MORPHO = topic('Liquidate(bytes32,address,address,uint256,uint256,uint256,uint256,uint256)')


def addr(s):
    return '0x' + s[-40:].lower()


def words(s):
    raw = s[2:]
    if len(raw) % 64:
        raise ValueError('bad_data')
    return [int(raw[i:i+64], 16) for i in range(0, len(raw), 64)]


def signed(n):
    return n - (1 << 256) if n >= (1 << 255) else n


def step(state: dict) -> dict:
    end = time.monotonic() + 48
    out = {'opportunities': 0, 'est_net_usd': 0.0, 'positive': 0, 'errors': 0}
    latest = {'mode': 'scout', 'sim_ok': False, 'sim_net_usd': None, 'calldata': None, 'cycles': [], 'receipts': 0, 'excluded_liquidations': 0, 'rpc_calls': 0}
    out['latest'] = latest
    session = requests.Session()
    session.trust_env = False
    session.headers.update({'X-QD-Caller': NAME})

    def rpc(method, params):
        remaining = end - time.monotonic()
        if remaining < 1 or latest['rpc_calls'] >= 28:
            raise TimeoutError('budget')
        latest['rpc_calls'] += 1
        r = session.post(URL, json={'jsonrpc': '2.0', 'id': latest['rpc_calls'], 'method': method, 'params': params}, timeout=min(3.5, remaining / 2), allow_redirects=False)
        r.raise_for_status()
        body = r.json()
        if 'error' in body:
            raise RuntimeError('rpc_' + str(body['error'].get('code', 'unknown')))
        if body.get('result') is None:
            raise ValueError('missing_result')
        return body['result']

    def read(target, sig, block):
        result = rpc('eth_call', [{'to': target, 'data': topic(sig)[:10]}, block])
        if len(result) != 66:
            raise ValueError('invalid_return')
        return result

    pairs = state.setdefault('pairs', {})

    def pair(pool, block):
        if pool in pairs:
            return tuple(pairs[pool])
        a = addr(read(pool, 'token0()', block))
        b = addr(read(pool, 'token1()', block))
        if len(pairs) >= 64:
            pairs.pop(next(iter(pairs)))
        pairs[pool] = [a, b]
        return a, b

    def swap(log, block):
        p = log['address'].lower()
        t = log['topics'][0].lower()
        w = words(log['data'])
        if t == SWAP3 and len(w) >= 5:
            x, y = signed(w[0]), signed(w[1])
        elif t == SWAP2 and len(w) == 4:
            x, y = w[0] - w[2], w[1] - w[3]
        else:
            return None
        if x * y >= 0:
            return None
        a, b = pair(p, block)
        if {a, b} != {EURC, WETH}:
            return None
        e, v = (x, y) if a == EURC else (y, x)
        return {'pool': p, 'eurc': e, 'weth': v, 'index': int(log['logIndex'], 16)}

    try:
        head = int(rpc('eth_blockNumber', []), 16) - 6
        if head < 1:
            raise ValueError('head')
        block = hex(head)
        if set(pair(POOL, block)) != {EURC, WETH}:
            raise ValueError('pool_mismatch')
        if not state.get('decimals_ok'):
            if int(read(EURC, 'decimals()', block), 16) != 6 or int(read(WETH, 'decimals()', block), 16) != 18:
                raise ValueError('decimals_mismatch')
            state['decimals_ok'] = True
        pending = state.setdefault('pending', [])
        seen = state.setdefault('seen', [])
        if not pending:
            want = max(1, int(state.get('cursor', head - 119)))
            start = max(want, head - 899)
            if start > want:   # 12-27 切り上げて飛ばした範囲を残す（後で補える形）
                state['skipped'] = (state.get('skipped', []) + [[want, start - 1]])[-16:]
                latest['skipped'] = state['skipped'][-1]
            if start > head:
                latest['status'] = 'caught_up'
                return out
            stop = min(head, start + 599)   # 12-27 1 周（900 秒＝約 450 ブロック）より広く読む
            logs = rpc('eth_getLogs', [{'address': POOL, 'fromBlock': hex(start), 'toBlock': hex(stop), 'topics': [SWAP3]}])
            latest['range'] = [start, stop]
            for log in logs:
                tx = log['transactionHash'].lower()
                if not log.get('removed') and tx not in seen and tx not in pending:
                    pending.append(tx)
            state['cursor'] = stop + 1
        for _ in range(min(6, len(pending))):
            if time.monotonic() > end - 5 or latest['rpc_calls'] > 21:
                break
            tx = pending[0]
            # 12-27 読めない先頭で止まらない：後ろへ回し、3 回で unresolved へ分ける
            try:
                receipt = rpc('eth_getTransactionReceipt', [tx])
                latest['receipts'] += 1
                logs = receipt['logs']
                topics = {l['topics'][0].lower() for l in logs if l.get('topics')}
                if topics.intersection({LIQ, AAVE, MORPHO}):
                    latest['excluded_liquidations'] += 1
                elif int(receipt.get('status', '0x0'), 16) == 1:
                    candidates = [l for l in logs if l.get('topics') and l['topics'][0].lower() in (SWAP2, SWAP3)]
                    if 2 <= len(candidates) <= 6 and len({l['address'].lower() for l in candidates}) >= 2:
                        swaps = [swap(l, receipt['blockNumber']) for l in candidates]
                        if all(swaps) and any(s['pool'] == POOL for s in swaps) and len({s['pool'] for s in swaps}) >= 2 and any(s['eurc'] > 0 for s in swaps) and any(s['eurc'] < 0 for s in swaps):
                            sender = receipt['from'].lower()
                            target = (receipt.get('to') or ZERO).lower()
                            accounts = {sender, target} - {ZERO}
                            delta = {a: {} for a in accounts}
                            for l in logs:
                                ts = l.get('topics', [])
                                if len(ts) != 3 or ts[0].lower() != TRANSFER or len(l['data']) != 66:
                                    continue
                                src, dst = addr(ts[1]), addr(ts[2])
                                token = l['address'].lower()
                                amount = int(l['data'], 16)
                                for a in accounts:
                                    d = amount * (int(dst == a) - int(src == a))
                                    if d:
                                        delta[a][token] = delta[a].get(token, 0) + d
                            gas = int(receipt['gasUsed'], 16) * int(receipt['effectiveGasPrice'], 16)
                            l1 = receipt.get('l1Fee')
                            fee = gas + int(l1, 16) if l1 is not None else None
                            txdata = rpc('eth_getTransactionByHash', [tx])
                            if int(txdata.get('value', '0x0'), 16) == 0:
                                for a, changes in delta.items():
                                    gain = changes.get(WETH, 0)
                                    if gain <= 0 or any(v != 0 for k, v in changes.items() if k != WETH):
                                        continue
                                    record = {'tx': tx, 'block': int(receipt['blockNumber'], 16), 'tx_index': int(receipt['transactionIndex'], 16), 'recipient': a, 'from': sender, 'to': target, 'selector': txdata.get('input', '0x')[:10], 'route': sorted(swaps, key=lambda s: s['index']), 'weth_gain_wei': str(gain), 'gas_wei': str(fee) if fee is not None else None, 'net_wei_before_unobserved_flows': str(gain - fee) if fee is not None else None, 'verified': False, 'race': 'unknown'}
                                    latest['cycles'].append(record)
                                    if fee is not None and gain > fee:
                                        found = state.setdefault('candidates', [])
                                        found.append(record)
                                        state['candidates'] = found[-24:]
            except TimeoutError:
                raise
            except requests.RequestException:
                pending.append(pending.pop(0))   # 通信の失敗は回数に数えない
                raise
            except Exception as exc:
                out['errors'] += 1
                latest['last_error'] = str(exc)[:100]
                pending.append(pending.pop(0))
                retry = state.setdefault('retry', {})
                retry[tx] = retry.get(tx, 0) + 1
                if retry[tx] >= 3:
                    pending.remove(tx)
                    retry.pop(tx)
                    seen.append(tx)
                    del seen[:-96]
                    state['unresolved'] = (state.get('unresolved', []) + [tx])[-32:]
                continue
            state.get('retry', {}).pop(tx, None)
            pending.pop(0)
            seen.append(tx)
            del seen[:-96]
        latest['pending'] = len(pending)
        latest['status'] = 'candidate_review' if latest['cycles'] else 'no_cycle'
        latest['candidate_count'] = len(state.get('candidates', []))
    except TimeoutError:
        latest['status'] = 'budget'
    except Exception as exc:
        out['errors'] += 1
        latest['status'] = str(exc)[:100] if isinstance(exc, (ValueError, RuntimeError)) else type(exc).__name__
    finally:
        session.close()
    return out
