"""P32 BSC paper replay. Read-only RPC, no transaction submission."""
import time
import math
import hashlib
import requests

INTERVAL_SEC = 600
ENABLED = True
NAME = 'cx_bsc_follow_replay'
RPC = 'http://127.0.0.1:8545/paper/bsc'
OWNER = '0x721c2c3c94f6a5ad72673aefd150a405ce79a1d3'
SOURCE = '0x0a7832d7'
TARGET = '0x2fba633d'
SELECTOR = '0x4b3499cb'
WBNB = '0xbb4cdb9cbd36b01bd1cbaebf2de08d9173bc095c'
TRANSFER = '0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef'
SWAPS = ('0xd78ad95f', '0xc42079f9')
MAX_GAS = 1500000
MAX_INPUT_USD = 300.0


class Budget(Exception):
    pass


class RpcError(Exception):
    pass


def number(v):
    return int(v, 16) if isinstance(v, str) else int(v)


def address(v):
    v = (v or '').lower()
    if len(v) != 42 or not v.startswith('0x'):
        raise ValueError('invalid_address')
    int(v[2:], 16)
    return v


def flows(logs, account):
    amounts, outgoing, peers, pools = {}, {}, [], []
    for log in logs:
        topics = [t.lower() for t in log.get('topics', [])]
        if not topics:
            continue
        token = address(log['address'])
        if topics[0].startswith(SWAPS):
            pools.append(token)
        if topics[0] != TRANSFER or len(topics) != 3:
            continue
        if len(log.get('data', '')) != 66:
            raise ValueError('invalid_transfer_amount')
        src = address('0x' + topics[1][-40:])
        dst = address('0x' + topics[2][-40:])
        if account not in (src, dst) or src == dst:
            continue
        amount = number(log['data'])
        if not amount:
            continue
        if src == account:
            outgoing[token] = outgoing.get(token, 0) + amount
            amounts[token] = amounts.get(token, 0) - amount
            peers.append(dst)
        else:
            amounts[token] = amounts.get(token, 0) + amount
            peers.append(src)
    return amounts, outgoing, list(dict.fromkeys(peers)), pools


def step(state: dict) -> dict:
    start = time.monotonic()
    deadline = start + 45.0
    session = requests.Session()
    session.trust_env = False
    latest = {'chain': 'bsc', 'sim_ok': False, 'sim_net_usd': None,
              'calldata': {'selector': SELECTOR}, 'race': 'unknown',
              'won_race': 0, 'lost_race': 0, 'unknown': 0,
              'blocks_scanned': 0, 'rpc_calls': 0, 'status': 'searching'}
    result = {'opportunities': 0, 'est_net_usd': 0.0, 'positive': 0,
              'errors': 0, 'latest': latest}

    def timeout():
        left = deadline - time.monotonic()
        if left < 1.5:
            raise Budget()
        return (min(1.5, left / 3), min(3.5, left / 2))

    def rpc(method, params):
        latest['rpc_calls'] += 1
        response = session.post(RPC, headers={'X-QD-Caller': NAME},
            json={'jsonrpc': '2.0', 'id': latest['rpc_calls'],
                  'method': method, 'params': params},
            timeout=timeout(), allow_redirects=False)
        response.raise_for_status()
        body = response.json()
        if body.get('error'):
            err = body['error']
            raise RpcError(str(err.get('code')) + ' ' + str(err.get('message', ''))[:120])
        if body.get('result') is None:
            raise RpcError('missing_result_' + method)
        return body['result']

    def prices(tokens):
        if len(tokens) > 10:
            raise ValueError('too_many_tokens')
        ids = ','.join('bsc:' + t for t in sorted(tokens))
        response = session.get('https://coins.llama.fi/prices/current/' + ids,
                               timeout=timeout(), allow_redirects=False)
        response.raise_for_status()
        coins = {k.lower(): v for k, v in response.json()['coins'].items()}
        output = {}
        for token in tokens:
            row = coins.get('bsc:' + token)
            if not row:
                return None
            price = float(row['price'])
            decimals = int(row['decimals'])
            stamp = int(row['timestamp'])
            if not math.isfinite(price) or price <= 0 or not 0 <= decimals <= 36:
                return None
            if abs(time.time() - stamp) > 1800 or float(row.get('confidence', 1)) < 0.9:
                return None
            output[token] = price / (10 ** decimals)
        return output

    try:
        head = number(rpc('eth_blockNumber', []))
        latest['head'] = head
        if head < 4:
            raise ValueError('invalid_head')
        upper = head - 3
        cached = state.get('evidence')
        tx = None
        block = None
        if cached and head - int(cached['block']) <= 1200:
            tx = rpc('eth_getTransactionByHash', [cached['hash']])
            block = number(tx['blockNumber'])
            latest['evidence_cached'] = True
        else:
            state.pop('evidence', None)
            cursor = int(state.get('cursor', upper))
            if cursor > upper or upper - cursor > 1200:
                cursor = upper
            heights = list(dict.fromkeys([upper, upper - 1] + list(range(cursor, max(0, cursor - 12), -1))))
            for height in heights:
                if time.monotonic() - start > 25:
                    break
                b = rpc('eth_getBlockByNumber', [hex(height), True])
                if number(b['number']) != height:
                    raise ValueError('block_mismatch')
                latest['blocks_scanned'] += 1
                if height <= cursor:
                    state['cursor'] = height - 1
                for candidate in b.get('transactions', []):
                    if not isinstance(candidate, dict):
                        continue
                    if ((candidate.get('from') or '').lower().startswith(SOURCE)
                            and (candidate.get('to') or '').lower().startswith(TARGET)
                            and (candidate.get('input') or '').lower().startswith(SELECTOR)):
                        tx, block = candidate, height
                        break
                if tx:
                    break
        if not tx:
            latest['status'] = 'no_matching_confirmed_transaction'
            return result
        sender = address(tx['from'])
        target = address(tx['to'])
        data = tx['input'].lower()
        if not (sender.startswith(SOURCE) and target.startswith(TARGET) and data.startswith(SELECTOR)):
            raise ValueError('evidence_mismatch')
        if block > upper or number(tx['blockNumber']) != block:
            raise ValueError('unconfirmed_evidence')
        if len(data) > 32770 or len(data) % 2:
            raise ValueError('invalid_calldata_length')
        raw = bytes.fromhex(data[2:])
        latest.update({'from_observed': sender, 'to': target, 'evidence_tx': tx['hash'],
                       'evidence_block': block, 'evidence_index': number(tx['transactionIndex']),
                       'detected_at': int(time.time()), 'detected_block': head,
                       'race': 'lost_race', 'lost_race': 1,
                       'calldata': {'selector': SELECTOR, 'bytes': len(raw),
                                    'sha256': hashlib.sha256(raw).hexdigest()}})
        receipt = rpc('eth_getTransactionReceipt', [tx['hash']])
        if (number(receipt['status']) != 1 or receipt['blockHash'].lower() != tx['blockHash'].lower()
                or receipt['transactionHash'].lower() != tx['hash'].lower()):
            state.pop('evidence', None)
            latest['status'] = 'failed_or_reorged_evidence'
            return result
        observed, paid, peers, pools = flows(receipt['logs'], sender)
        latest.update({'observed_token_delta_raw': {k: str(v) for k, v in observed.items()},
                       'observed_peers': peers[:12], 'observed_swap_pools': pools[:12]})
        if not pools or not paid or not any(v > 0 for v in observed.values()):
            latest['status'] = 'insufficient_two_sided_swap_evidence'
            state.pop('evidence', None)
            return result
        if number(tx.get('value', '0x0')) != 0:
            latest['status'] = 'native_value_excluded'
            state.pop('evidence', None)
            return result
        gas_limit = number(tx['gas'])
        if not 21000 <= gas_limit <= MAX_GAS:
            latest['status'] = 'gas_limit_excluded'
            return result
        state['evidence'] = {'hash': tx['hash'], 'block': block}
        quote = prices(set(observed) | {WBNB})
        if quote is None:
            latest['status'] = 'missing_or_stale_price'
            return result
        gross_input = sum(v * quote[k] for k, v in paid.items())
        latest['observed_input_usd'] = round(gross_input, 6)
        if not 0 < gross_input <= MAX_INPUT_USD:
            latest['status'] = 'outside_small_size'
            return result
        if OWNER[2:] in data[10:] or sender[2:] in data[10:]:
            latest['status'] = 'embedded_account_requires_decode'
            return result
        gas_price = number(rpc('eth_gasPrice', []))
        if gas_price <= 0:
            raise ValueError('invalid_gas_price')
        call = {'from': OWNER, 'to': target, 'data': data, 'value': '0x0',
                'gas': hex(gas_limit), 'gasPrice': hex(gas_price)}
        tag = hex(head)
        latest.update({'simulation_block': head, 'simulation_from': OWNER,
                       'gas_limit': gas_limit, 'gas_price_wei': str(gas_price)})
        try:
            returned = rpc('eth_call', [call, tag])
        except RpcError as exc:
            latest['status'] = 'eth_call_failed'
            latest['detail'] = str(exc)
            if 'revert' not in str(exc).lower():
                result['errors'] += 1
            return result
        latest['sim_ok'] = True
        latest['return_bytes'] = max(0, (len(returned) - 2) // 2)
        state['sim_ok_count'] = int(state.get('sim_ok_count', 0)) + 1
        latest['sim_ok_count'] = state['sim_ok_count']
        try:
            simulation = rpc('eth_simulateV1', [{'blockStateCalls': [{'calls': [call]}],
                'traceTransfers': True, 'validation': False, 'returnFullTransactions': False}, tag])
        except RpcError as exc:
            latest['status'] = 'balance_simulation_unavailable'
            latest['detail'] = str(exc)
            return result
        simulated = simulation[0]['calls'][0]
        if number(simulated.get('status', '0x0')) != 1:
            latest['status'] = 'simulation_reverted'
            return result
        if simulated.get('returnData', '').lower() != returned.lower():
            latest['status'] = 'simulation_return_mismatch'
            return result
        delta, spent, sim_peers, sim_pools = flows(simulated.get('logs', []), OWNER)
        latest.update({'sim_token_delta_raw': {k: str(v) for k, v in delta.items()},
                       'sim_peers': sim_peers[:12], 'sim_swap_pools': sim_pools[:12]})
        if sim_pools != pools or not spent or not any(v > 0 for v in delta.values()):
            latest['status'] = 'route_or_flow_mismatch'
            return result
        if set(delta) != set(observed) or set(spent) != set(paid):
            latest['status'] = 'asset_mismatch'
            return result
        if any(k not in quote for k in delta):
            latest['status'] = 'unpriced_simulation'
            return result
        sim_input = sum(v * quote[k] for k, v in spent.items())
        if not 0 < sim_input <= MAX_INPUT_USD:
            latest['status'] = 'simulation_size_excluded'
            return result
        gas_used = number(simulated['gasUsed'])
        if not 21000 <= gas_used <= gas_limit:
            raise ValueError('invalid_simulated_gas')
        gas_usd = gas_used * gas_price * quote[WBNB]
        net = sum(v * quote[k] for k, v in delta.items()) - gas_usd
        if not math.isfinite(net):
            raise ValueError('nonfinite_net')
        latest.update({'sim_net_usd': round(net, 8), 'sim_gas_usd': round(gas_usd, 8),
                       'sim_input_usd': round(sim_input, 6), 'status': 'simulated',
                       'atomic_verified': False})
        key = tx['hash'].lower()
        seen = state.setdefault('priced_evidence', [])
        if key in seen:
            latest['status'] = 'repeat_evidence_excluded'
            return result
        state['priced_evidence'] = (seen + [key])[-100:]
        result.update({'opportunities': 1, 'est_net_usd': round(net, 8),
                       'positive': int(net > 0)})
        state.pop('evidence', None)
        return result
    except Budget:
        latest['status'] = 'time_budget'
        return result
    except Exception as exc:
        result['errors'] += 1
        latest['status'] = 'error'
        latest['detail'] = type(exc).__name__ + ' ' + str(exc)[:140]
        return result
    finally:
        latest['elapsed_sec'] = round(time.monotonic() - start, 3)
        session.close()
