import time
import requests
from eth_abi import encode, decode
from Crypto.Hash import keccak

INTERVAL_SEC = 900
ENABLED = True
NAME = 'cx_base_morpho_profit_audit'
URL = 'http://127.0.0.1:8545/research/base'
MORPHO = '0xbbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb'
PEERS = ['0xd3461e7e5a4daf31ec3766624751c6f1ca91455e', '0xede45ed5091c6a41b3623083149bf7eb00038990']
WETH = '0x4200000000000000000000000000000000000006'
USDC = '0x833589fcd6edb6e08f4c7c32d4f71b54bda02913'
ZERO = '0x' + '0' * 40


def digest(s):
    h = keccak.new(digest_bits=256)
    h.update(s.encode())
    return '0x' + h.hexdigest()


LIQ = digest('Liquidate(bytes32,address,address,uint256,uint256,uint256,uint256,uint256)')
TRANSFER = digest('Transfer(address,address,uint256)')
SWAPS = {digest('Swap(address,address,int256,int256,uint160,uint128,int24)'): 'v3', digest('Swap(address,uint256,uint256,uint256,uint256,address)'): 'v2'}
FLASH = digest('FlashLoan(address,address,uint256)')
BORROW = digest('Borrow(bytes32,address,address,address,uint256,uint256)')


def addr(s):
    return '0x' + s[-40:].lower()


def topic(a):
    return '0x' + a[2:].rjust(64, '0')


def raw(s):
    return bytes.fromhex(s[2:])


def number(s):
    return int(s, 16)


def calldata(sig, types, values):
    return digest(sig)[:10] + encode(types, values).hex()


class Relay:
    def __init__(self):
        self.end = time.monotonic() + 48
        self.calls = 0
        self.session = requests.Session()
        self.session.headers.update({'X-QD-Caller': NAME})

    def rpc(self, method, params):
        remaining = self.end - time.monotonic()
        if remaining < 1 or self.calls >= 23:
            raise TimeoutError('budget')
        self.calls += 1
        response = self.session.post(URL, json={'jsonrpc': '2.0', 'id': self.calls, 'method': method, 'params': params}, timeout=min(4, remaining / 2))
        response.raise_for_status()
        j = response.json()
        if 'error' in j:
            e = j['error']
            raise ValueError(str(e.get('code', 'rpc')) + ' ' + str(e.get('message', ''))[:100])
        if j.get('result') is None:
            raise ValueError('missing_result')
        return j['result']

    def call(self, to, data, block):
        return raw(self.rpc('eth_call', [{'to': to, 'data': data}, block]))


def market(r, mid, block):
    data = calldata('idToMarketParams(bytes32)', ['bytes32'], [raw(mid)])
    types = ['address', 'address', 'address', 'address', 'uint256']
    values = decode(types, r.call(MORPHO, data, block))
    h = keccak.new(digest_bits=256)
    h.update(encode(types, values))
    if '0x' + h.hexdigest() != mid:
        raise ValueError('market_id_mismatch')
    loan, collateral, oracle, irm, lltv = values
    if ZERO in (loan, collateral, oracle) or not 0 < lltv <= 10**18:
        raise ValueError('invalid_market')
    return {'loan': loan, 'collateral': collateral, 'oracle': oracle, 'irm': irm, 'lltv': str(lltv)}


def health(r, mid, borrower, params, block):
    position = calldata('position(bytes32,address)', ['bytes32', 'address'], [raw(mid), borrower])
    _, shares, collateral = decode(['uint256', 'uint128', 'uint128'], r.call(MORPHO, position, block))
    totals = decode(['uint128'] * 6, r.call(MORPHO, calldata('market(bytes32)', ['bytes32'], [raw(mid)]), block))
    price = decode(['uint256'], r.call(params['oracle'], digest('price()')[:10], block))[0]
    if price == 0:
        raise ValueError('zero_price')
    debt = (shares * (totals[2] + 1) + totals[3] + 10**6 - 1) // (totals[3] + 10**6)
    capacity = (collateral * price // 10**36) * int(params['lltv']) // 10**18
    return {'borrower': borrower, 'debt_raw': str(debt), 'collateral_raw': str(collateral), 'borrow_shares': str(shares), 'hf': round(capacity / debt, 9) if debt else None, 'below_one': bool(debt and capacity < debt), 'block': number(block), 'accrual': 'stored_totals'}


def analyse(r, event, cache):
    txhash = event['transactionHash'].lower()
    receipt = r.rpc('eth_getTransactionReceipt', [txhash])
    tx = r.rpc('eth_getTransactionByHash', [txhash])
    if number(receipt['status']) != 1 or receipt['blockHash'].lower() != event['blockHash'].lower() or tx['blockHash'].lower() != event['blockHash'].lower():
        raise ValueError('receipt_mismatch')
    logs = sorted(receipt['logs'], key=lambda x: number(x['logIndex']))
    if not any(x['logIndex'] == event['logIndex'] and x['address'].lower() == MORPHO and x['topics'] == event['topics'] and x['data'] == event['data'] for x in logs):
        raise ValueError('event_mismatch')
    mid = event['topics'][1].lower()
    peer = addr(event['topics'][2])
    borrower = addr(event['topics'][3])
    if peer not in PEERS:
        raise ValueError('unexpected_caller')
    repaid, shares, seized, bad_assets, bad_shares = decode(['uint256'] * 5, raw(event['data']))
    block = receipt['blockNumber']
    if mid not in cache:
        cache[mid] = market(r, mid, block)
    params = cache[mid]
    deltas = {}
    route = []
    transfers = []
    flash = []
    count = 0
    for log in logs:
        ts = log.get('topics', [])
        if not ts:
            continue
        sig = ts[0].lower()
        token = log['address'].lower()
        ix = number(log['logIndex'])
        if sig == LIQ and token == MORPHO:
            count += 1
        if sig == FLASH and token == MORPHO:
            flash.append({'index': ix, 'topics': ts[1:], 'data': log['data'][:194]})
        if sig in SWAPS:
            item = {'index': ix, 'pool': token, 'kind': SWAPS[sig]}
            if item['kind'] == 'v3' and len(raw(log['data'])) >= 160:
                a, b = decode(['int256', 'int256'], raw(log['data'])[:64])
                item.update({'delta0': str(a), 'delta1': str(b)})
            elif item['kind'] == 'v2' and len(raw(log['data'])) >= 128:
                item['amounts'] = [str(v) for v in decode(['uint256'] * 4, raw(log['data'])[:128])]
            route.append(item)
        if sig != TRANSFER or len(ts) != 3 or len(log['data']) != 66:
            continue
        src, dst, amount = addr(ts[1]), addr(ts[2]), number(log['data'])
        if peer in (src, dst):
            deltas[token] = deltas.get(token, 0) + amount * (int(dst == peer) - int(src == peer))
            transfers.append({'index': ix, 'token': token, 'from': src, 'to': dst, 'amount': str(amount)})
    gas = number(receipt['gasUsed']) * number(receipt['effectiveGasPrice'])
    l1 = number(receipt['l1Fee']) if receipt.get('l1Fee') is not None else None
    result = {'tx': txhash, 'block': number(block), 'tx_index': number(receipt['transactionIndex']), 'log_index': number(event['logIndex']), 'peer': peer, 'sender': tx['from'].lower(), 'target': (tx.get('to') or '').lower(), 'selector': tx['input'][:10], 'market_id': mid, 'market': params, 'borrower': borrower, 'repaid_raw': str(repaid), 'repaid_shares': str(shares), 'seized_raw': str(seized), 'bad_debt_raw': str(bad_assets), 'bad_debt_shares': str(bad_shares), 'gas_wei': str(gas), 'l1_fee_wei': str(l1) if l1 is not None else None, 'liquidations_in_tx': count, 'peer_delta_raw': {k: str(v) for k, v in deltas.items() if v}, 'swaps': route[:16], 'flash': flash[:8], 'transfers': transfers[:24], 'truncated': len(route) > 16 or len(transfers) > 24 or len(flash) > 8, 'race': 'unknown', 'sim_ok': False, 'sim_net_usd': None, 'calldata': {'entry': 'liquidate', 'market_id': mid, 'borrower': borrower, 'observed_repaid_shares': str(shares)}, 'status': 'observed_only'}
    result['cash_inflow_raw'] = {k: str(v) for k, v in deltas.items() if k in (USDC, WETH) and v > 0}
    result['noncash_inflow'] = [k for k, v in deltas.items() if k not in (USDC, WETH) and v > 0]
    result['classification'] = 'multi_liquidation' if count != 1 else 'noncash_retained' if result['noncash_inflow'] else 'cash_flow_observed' if result['cash_inflow_raw'] else 'recipient_unresolved'
    return result


def step(state: dict) -> dict:
    r = Relay()
    latest = {'mode': 'bot-tx-forensics', 'sim_ok': False, 'sim_net_usd': None, 'calldata': None, 'observations': [], 'errors_detail': [], 'race': 'unknown'}
    out = {'opportunities': 0, 'est_net_usd': 0.0, 'positive': 0, 'errors': 0, 'latest': latest}
    def failure(stage, exc):
        out['errors'] += 1
        latest['errors_detail'].append({'stage': stage, 'reason': str(exc)[:140]})
    try:
        head = number(r.rpc('eth_blockNumber', [])) - 8
        latest['head'] = head
        span = min(2000, max(32, int(state.get('span', 1000))))
        queue = state.setdefault('queue', [])
        seen = state.setdefault('seen', [])
        cache = state.setdefault('markets', {})
        # 12-27 直前の健全度が読めなかった清算は、健全度だけ後の回で読み直す（1 周 1 件・3 回まで）
        retries = state.setdefault('health_retry', [])
        if retries:
            item = retries.pop(0)
            try:
                value = health(r, item['market_id'], item['borrower'], item['market'], hex(item['block'] - 1))
                latest['health_retried'] = {'tx': item['tx'], 'borrower': item['borrower'], 'previous_block_health': value}
            except Exception as exc:
                failure('health_retry', exc)
                item['attempts'] = item.get('attempts', 0) + 1
                if item['attempts'] < 3:
                    retries.append(item)
        if len(queue) < 8:
            cursor = int(state.get('cursor', max(0, head - 1999)))
            if cursor > head + 8:
                cursor = max(0, head - 1999)
            if cursor <= head:
                stop = min(head, cursor + span - 1)
                query = {'address': MORPHO, 'fromBlock': hex(cursor), 'toBlock': hex(stop), 'topics': [LIQ, None, [topic(p) for p in PEERS]]}
                try:
                    logs = r.rpc('eth_getLogs', [query])
                    if not isinstance(logs, list):
                        raise ValueError('invalid_logs')
                    pending = {x['transactionHash'].lower() + ':' + x['logIndex'] for x in queue}
                    for x in logs:
                        if x.get('removed') or len(x.get('topics', [])) != 4 or x['address'].lower() != MORPHO or x['topics'][0].lower() != LIQ or addr(x['topics'][2]) not in PEERS:
                            continue
                        identity = x['transactionHash'].lower() + ':' + x['logIndex']
                        if identity not in seen and identity not in pending:
                            queue.append(x)
                            pending.add(identity)
                    state['cursor'] = stop + 1
                    state['span'] = min(2000, span * 2)
                    latest['scanned'] = [cursor, stop]
                except Exception as exc:
                    state['span'] = max(32, span // 2)
                    failure('logs', exc)
        for _ in range(min(2, len(queue))):
            if time.monotonic() > r.end - 8 or r.calls > 14:
                break
            event = queue[0]
            identity = event['transactionHash'].lower() + ':' + event['logIndex']
            try:
                row = analyse(r, event, cache)
            except Exception as exc:
                failure('receipt', exc)
                event['_attempts'] = event.get('_attempts', 0) + 1
                queue.append(queue.pop(0))
                if event['_attempts'] >= 3:
                    state.setdefault('unresolved', []).append(identity)
                    state['unresolved'] = state['unresolved'][-32:]
                    queue.pop()
                break
            queue.pop(0)
            seen.append(identity)
            state['seen'] = seen[-256:]
            latest['observations'].append(row)
            latest['calldata'] = row['calldata']
            try:
                row['previous_block_health'] = health(r, row['market_id'], row['borrower'], row['market'], hex(row['block'] - 1))
            except Exception as exc:
                row['previous_block_health'] = None
                failure('historical_health', exc)
                state['health_retry'] = (state['health_retry'] + [{k: row[k] for k in ('tx', 'borrower', 'market_id', 'market', 'block')}])[-8:]
            if r.calls <= 17 and time.monotonic() < r.end - 8:
                try:
                    row['current_health'] = health(r, row['market_id'], row['borrower'], row['market'], hex(head))
                except Exception as exc:
                    failure('current_health', exc)
            summary = {k: row[k] for k in ('tx', 'peer', 'block', 'market_id', 'borrower', 'classification', 'cash_inflow_raw', 'noncash_inflow')}
            # 12-27 受取は取引×peer の値。同じ取引の 2 件目には載せない（足すと倍になる）
            if any(x['tx'] == summary['tx'] and x['peer'] == summary['peer'] for x in state.get('history', [])):
                summary.update({'cash_inflow_raw': {}, 'noncash_inflow': [], 'flows_in_earlier_row': True})
            state.setdefault('history', []).append(summary)
            state['history'] = state['history'][-64:]
        if len(cache) > 64:
            state['markets'] = dict(list(cache.items())[-64:])
        latest['queue'] = len(queue)
        latest['cursor'] = state.get('cursor')
        latest['unresolved'] = len(state.get('unresolved', []))
        latest['observed_events'] = len(latest['observations'])
        latest['distinct_txs_recent'] = len({x['tx'] for x in state.get('history', [])})
        latest['cash_flow_events_recent'] = sum(x['classification'] == 'cash_flow_observed' for x in state.get('history', []))
        latest['status'] = 'observed_only' if latest['observations'] else 'waiting_for_evidence'
    except Exception as exc:
        failure('step', exc)
    finally:
        latest['rpc_calls'] = r.calls
        r.session.close()
    return out
