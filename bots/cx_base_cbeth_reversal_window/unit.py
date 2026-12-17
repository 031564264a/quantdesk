import time
import requests
from decimal import Decimal
from Crypto.Hash import keccak
from eth_abi import decode

INTERVAL_SEC = 600
ENABLED = True
NAME = 'cx_base_cbeth_reversal_window'
URL = 'http://127.0.0.1:8545/paper/base'
POOL = '0xa9dafa443a02fbc907cb0093276b3e6f4ef02a46'
CB = '0x2ae3f1ec7f1f5012cfeab0185bfc7aa3cf0dec22'
WE = '0x4200000000000000000000000000000000000006'
D = Decimal


def topic(s):
    return '0x' + keccak.new(digest_bits=256, data=s.encode()).hexdigest()


SWAP = topic('Swap(address,address,int256,int256,uint160,uint128,int24)')
TRANSFER = topic('Transfer(address,address,uint256)')
LIQ = topic('LiquidateBorrow(address,address,uint256,address,uint256)')
AAVE = topic('LiquidationCall(address,address,address,uint256,uint256,address,bool)')
MORPHO = topic('Liquidate(bytes32,address,address,uint256,uint256,uint256,uint256,uint256)')


def addr(x):
    return '0x' + x[-40:].lower()


def num(x):
    return int(x, 16)


def step(state: dict) -> dict:
    deadline = time.monotonic() + 48
    latest = {'chain': 'base', 'pool': POOL, 'sim_ok': False, 'sim_net_usd': None, 'calldata': None, 'mode': 'historical_scout', 'rpc_calls': 0, 'swaps': 0, 'shocks': 0, 'reversals': 0, 'closed_cycles': 0, 'observations': [], 'errors_by_reason': {}}
    result = {'opportunities': 0, 'est_net_usd': 0.0, 'positive': 0, 'errors': 0, 'latest': latest}

    def error(reason):
        result['errors'] += 1
        counts = latest['errors_by_reason']
        counts[reason] = counts.get(reason, 0) + 1

    def rpc(method, params):
        left = deadline - time.monotonic()
        if left < 1 or latest['rpc_calls'] >= 32:
            raise TimeoutError('budget')
        latest['rpc_calls'] += 1
        r = requests.post(URL, headers={'X-QD-Caller': NAME}, json={'jsonrpc': '2.0', 'id': latest['rpc_calls'], 'method': method, 'params': params}, timeout=min(4, left / 2))
        r.raise_for_status()
        j = r.json()
        if not isinstance(j, dict) or j.get('error') or j.get('result') is None:
            raise ValueError(method + ':' + str(j.get('error') if isinstance(j, dict) else 'shape')[:120])
        return j['result']

    def call(target, data, block):
        return rpc('eth_call', [{'to': target, 'data': data}, hex(block)])

    def inspect(txhash, block):
        receipt = rpc('eth_getTransactionReceipt', [txhash])
        if num(receipt['status']) != 1 or num(receipt['blockNumber']) != block:
            return {'reason': 'receipt_mismatch'}
        sender = receipt['from'].lower()
        target = (receipt.get('to') or '').lower()
        if not target:
            return {'reason': 'missing_target'}
        actors = {sender, target}
        delta = {CB: 0, WE: 0}
        pools = set()
        extra = set()
        for log in receipt['logs']:
            topics = log.get('topics', [])
            if not topics:
                continue
            sig = topics[0].lower()
            token = log['address'].lower()
            if sig in (LIQ, AAVE, MORPHO):
                return {'reason': 'liquidation'}
            if sig == SWAP:
                pools.add(token)
            if sig != TRANSFER or len(topics) != 3 or len(log['data']) != 66:
                continue
            source, dest = addr(topics[1]), addr(topics[2])
            direction = int(dest in actors) - int(source in actors)
            if not direction:
                continue
            if token not in delta:
                extra.add(token)
                continue
            delta[token] += direction * num(log['data'])
        if POOL not in pools or len(pools) < 2:
            return {'reason': 'no_second_pool'}
        if extra or delta[CB] != 0 or delta[WE] <= 0:
            return {'reason': 'open_inventory'}
        tx = rpc('eth_getTransactionByHash', [txhash])
        if num(tx['value']) != 0:
            return {'reason': 'native_value'}
        if 'l1Fee' not in receipt or 'effectiveGasPrice' not in receipt:
            return {'reason': 'missing_fee'}
        gas = num(receipt['gasUsed']) * num(receipt['effectiveGasPrice']) + num(receipt['l1Fee'])
        if 'operatorFee' in receipt:
            gas += num(receipt['operatorFee'])
        return {'reason': 'closed_cycle', 'sender': sender, 'contract': target, 'selector': tx.get('input', '')[:10], 'pools': sorted(pools), 'weth_delta_wei': str(delta[WE]), 'gas_wei': str(gas), 'observed_net_wei': str(delta[WE] - gas)}

    try:
        head = num(rpc('eth_blockNumber', [])) - 8
        latest['head'] = head
        if not state.get('verified'):
            t0 = addr(call(POOL, '0x0dfe1681', head))
            t1 = addr(call(POOL, '0xd21220a7', head))
            if (t0, t1) != (CB, WE):
                raise ValueError('pool_pair_mismatch')
            for token in (CB, WE):
                if num(call(token, '0x313ce567', head)) != 18:
                    raise ValueError('token_decimals')
            state['verified'] = True
        cursor = int(state.get('cursor', head - 299))
        if cursor > head:
            latest['reason'] = 'waiting_for_blocks'
            return result
        if head - cursor > 1800:
            latest['unscanned_blocks'] = head - cursor - 1800
            cursor = head - 1800
            state.pop('sqrt', None)
            state['pending'] = []
        pending = list(state.get('pending', []))
        previous = int(state.get('sqrt', 0))
        queue = list(state.get('queue', []))
        rivals = dict(state.get('rivals', {}))
        latest['from_block'] = cursor
        for _ in range(13):
            if cursor > head or time.monotonic() > deadline - 13:
                break
            end = min(cursor + 24, head)
            logs = rpc('eth_getLogs', [{'address': POOL, 'fromBlock': hex(cursor), 'toBlock': hex(end), 'topics': [SWAP]}])
            if not isinstance(logs, list):
                raise ValueError('logs_shape')
            events = []
            for log in logs:
                if log.get('removed') or log['address'].lower() != POOL:
                    continue
                a0, a1, sqrt, liquidity, tick = decode(['int256', 'int256', 'uint160', 'uint128', 'int24'], bytes.fromhex(log['data'][2:]))
                if not sqrt or a0 * a1 >= 0:
                    continue
                events.append((num(log['blockNumber']), num(log['transactionIndex']), num(log['logIndex']), log['transactionHash'].lower(), int(a0), int(a1), int(sqrt), int(liquidity)))
            for block, index, li, txhash, a0, a1, sqrt, liquidity in sorted(events):
                latest['swaps'] += 1
                direction = 1 if a0 > 0 else -1
                remaining = []
                for p in pending:
                    age = block - p['block']
                    if age > 5:
                        latest['expired'] = latest.get('expired', 0) + 1
                        continue
                    if txhash == p['tx'] or direction == p['direction']:
                        remaining.append(p)
                        continue
                    before = D(p['before']) ** 2
                    after = D(p['after']) ** 2
                    recovery = (D(sqrt) ** 2 - after) / (before - after)
                    if recovery < D('0.5'):
                        remaining.append(p)
                        continue
                    latest['reversals'] += 1
                    if not any(q['tx'] == txhash for q in queue):
                        queue.append({'tx': txhash, 'block': block, 'index': index, 'shock_tx': p['tx'], 'shock_block': p['block'], 'shock_index': p['index'], 'shock_bps': p['bps'], 'blocks_to_half_recovery': age, 'recovery': round(float(recovery), 5), 'race': 'unknown'})
                pending = remaining
                if previous:
                    bps = (D(sqrt) ** 2 / D(previous) ** 2 - 1) * 10000
                    if abs(bps) >= 200:
                        latest['shocks'] += 1
                        pending.append({'block': block, 'index': index, 'tx': txhash, 'before': str(previous), 'after': str(sqrt), 'direction': direction, 'bps': round(float(bps), 4), 'weth_wei': str(abs(a1)), 'liquidity': str(liquidity)})
                previous = sqrt
            pending = [p for p in pending if end - p['block'] <= 5][-32:]
            cursor = end + 1
            state.update({'cursor': cursor, 'sqrt': str(previous), 'pending': pending, 'queue': queue[-64:]})
            latest['to_block'] = end
        latest['blocks_scanned'] = cursor - latest['from_block']
        latest['lag_blocks'] = max(0, head - cursor + 1)
        queue = queue[-64:]
        for _ in range(min(4, len(queue))):
            if time.monotonic() > deadline - 9 or latest['rpc_calls'] > 29:
                break
            item = queue[0]
            try:
                observed = inspect(item['tx'], item['block'])
            except Exception as exc:
                error(type(exc).__name__)
                latest['last_error'] = str(exc)[:150]
                item['attempts'] = item.get('attempts', 0) + 1
                queue.pop(0)
                if item['attempts'] < 3:
                    queue.append(item)
                state['queue'] = queue
                continue
            queue.pop(0)
            item.update(observed)
            if item['reason'] == 'closed_cycle':
                latest['closed_cycles'] += 1
                if int(item['observed_net_wei']) > 0:
                    rivals[item['contract']] = item['block']
            latest['observations'].append(item)
            state['queue'] = queue
        rivals = {k: v for k, v in rivals.items() if head - v <= 43200}
        state['rivals'] = rivals
        latest['profitable_competitors_43200_blocks'] = len(rivals)
        latest['pending_shocks'] = len(pending)
        latest['pending_receipts'] = len(queue)
        latest['shock_rate_per_1000_blocks'] = round(1000 * latest['shocks'] / max(1, latest['blocks_scanned']), 4)
        latest['shock_threshold_bps'] = 200
        latest['reason'] = 'historical_measurement_only'
    except Exception as exc:
        error(type(exc).__name__)
        latest['last_error'] = str(exc)[:160]
    return result
