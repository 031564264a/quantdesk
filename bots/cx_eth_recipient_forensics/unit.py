"""Paper scout for ethereum-0x4313c378.md. Confirmed transactions only."""
import time
import math
import requests
from Crypto.Hash import keccak

INTERVAL_SEC = 900
ENABLED = True
NAME = 'cx_eth_recipient_forensics'
URL = 'http://127.0.0.1:8545/paper/ethereum'
EARNER = '0x4313c378cc91ea583c91387b9216e2c03096b27f'
POOL = '0x88e6a0c2ddd26feeb64f039a2c41296fcb3f5640'
WETH = '0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2'
USDC = '0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48'
ZERO = '0x' + '0' * 40
SEEDS = ['0xf59e2ec30854c2a9a311eae0b5f665c453caab5df3dabe83612dec44426363bb', '0x223bd5382a2469dfb4a8508e4c4604d9277d698bc518cdc45ed339ff03819369', '0xd43ff394a06a61095794d7f187ca3dc83e836f978b7c9e77a0a494a053adc92f']


def topic(signature):
    return '0x' + keccak.new(digest_bits=256, data=signature.encode()).hexdigest()


TRANSFER = topic('Transfer(address,address,uint256)')
SWAP3 = topic('Swap(address,address,int256,int256,uint160,uint128,int24)')
SWAP2 = topic('Swap(address,uint256,uint256,uint256,uint256,address)')
DEPOSIT = topic('Deposit(address,uint256)')
WITHDRAW = topic('Withdrawal(address,uint256)')
EXCLUDE = {topic(s) for s in ['Mint(address,uint256,uint256)', 'Burn(address,uint256,uint256,address)', 'Mint(address,address,int24,int24,uint128,uint256,uint256)', 'Burn(address,int24,int24,uint128,uint256,uint256)', 'LiquidationCall(address,address,address,uint256,uint256,address,bool)', 'LiquidateBorrow(address,address,uint256,address,uint256)']}


def address(word):
    return '0x' + word[-40:].lower()


def parse(tx, receipt):
    if not tx or not receipt or receipt.get('status') != '0x1':
        return None, 'failed_or_missing'
    if tx['hash'].lower() != receipt['transactionHash'].lower() or tx['blockHash'] != receipt['blockHash']:
        return None, 'inconsistent_receipt'
    sender = tx['from'].lower()
    target = (tx.get('to') or '').lower()
    selector = tx.get('input', '')[:10].lower()
    if not target or len(selector) != 10 or int(tx.get('value', '0x0'), 16):
        return None, 'unsupported_call'
    owners = {EARNER, sender}
    if target == EARNER:
        owners.add(target)
    delta = {WETH: 0, USDC: 0}
    flows = []
    swaps = []
    anchor = False
    excluded = False
    unknown = set()
    for log in sorted(receipt['logs'], key=lambda x: int(x['logIndex'], 16)):
        topics = [x.lower() for x in log.get('topics', [])]
        if not topics:
            continue
        sig = topics[0]
        contract = log['address'].lower()
        if sig in EXCLUDE:
            excluded = True
        if sig in (SWAP2, SWAP3) and len(topics) == 3:
            recipient = address(topics[2])
            swaps.append({'pool': contract, 'kind': 'v3' if sig == SWAP3 else 'v2', 'recipient': recipient, 'index': int(log['logIndex'], 16)})
            if contract == POOL and sig == SWAP3 and recipient == EARNER:
                anchor = True
        if sig in (DEPOSIT, WITHDRAW) and contract == WETH:
            excluded = True
        if sig != TRANSFER or len(topics) < 3:
            continue
        src, dst = address(topics[1]), address(topics[2])
        if src not in owners and dst not in owners:
            continue
        if len(topics) != 3 or len(log['data']) != 66 or contract not in delta:
            unknown.add(contract)
            continue
        amount = int(log['data'], 16)
        if src == ZERO or dst == ZERO:
            excluded = True
        change = amount * (int(dst in owners) - int(src in owners))
        delta[contract] += change
        if change:
            flows.append({'token': 'WETH' if contract == WETH else 'USDC', 'raw': str(change), 'peer': src if change > 0 else dst, 'index': int(log['logIndex'], 16)})
    if not anchor:
        return None, 'recipient_mismatch'
    peers = sorted({s['pool'] for s in swaps if s['pool'] != POOL})
    gas = int(receipt['gasUsed'], 16) * int(receipt['effectiveGasPrice'], 16)
    row = {'hash': tx['hash'], 'block': int(receipt['blockNumber'], 16), 'tx_index': int(receipt['transactionIndex'], 16), 'sender': sender, 'target': target, 'selector': selector, 'peers': peers[:8], 'swaps': swaps[:12], 'flows': flows[:16], 'weth_raw': str(delta[WETH]), 'usdc_raw': str(delta[USDC]), 'gas_wei': str(gas), 'unknown_tokens': sorted(unknown)[:6], 'eligible': False, 'reason': 'unclassified'}
    if excluded or unknown:
        row['reason'] = 'complex_or_unpriced'
    elif target != EARNER and sender != EARNER:
        row['reason'] = 'ownership_unconfirmed'
    elif len(peers) != 1 or len(swaps) != 2:
        row['reason'] = 'not_two_pool_path'
    elif len(flows) > 16 or not any(f['raw'].startswith('-') for f in flows) or not any(not f['raw'].startswith('-') for f in flows):
        row['reason'] = 'incomplete_flow'
    elif any(f['peer'] not in {POOL, peers[0]} for f in flows):
        row['reason'] = 'unattributed_transfer'
    elif {f['peer'] for f in flows} != {POOL, peers[0]}:
        row['reason'] = 'missing_pool_leg'
    elif delta[WETH] < 0 or delta[USDC] < 0 or not (delta[WETH] or delta[USDC]):
        row['reason'] = 'inventory_or_no_surplus'
    else:
        row['eligible'] = True
        row['reason'] = 'needs_native_diff'
    return row, None


def step(state: dict) -> dict:
    start = time.monotonic()
    deadline = start + 46
    out = {'opportunities': 0, 'est_net_usd': 0.0, 'positive': 0, 'errors': 0, 'sim_ok': False, 'sim_net_usd': None, 'calldata': None, 'mode': 'confirmed_receipt_scout', 'race': 'unknown', 'rpc_calls': 0, 'checked': 0, 'verified': 0, 'reasons': {}, 'candidates': [], 'latest_tx': None}
    def reason(key):
        out['reasons'][key] = out['reasons'].get(key, 0) + 1
    def budget():
        left = deadline - time.monotonic()
        if left < 2:
            raise TimeoutError('budget')
        return min(3.5, left / 2)
    def rpc(method, params):
        timeout = budget()
        out['rpc_calls'] += 1
        response = requests.post(URL, headers={'X-QD-Caller': NAME}, json={'jsonrpc': '2.0', 'id': out['rpc_calls'], 'method': method, 'params': params}, timeout=timeout, allow_redirects=False)
        response.raise_for_status()
        data = response.json()
        if 'error' in data or 'result' not in data:
            raise ValueError(method + '_unavailable')
        return data['result']
    seen = list(state.get('seen', []))[-160:]
    history = list(state.get('history', []))[-96:]
    todo = [h for h in SEEDS if h not in seen]
    try:
        head = int(rpc('eth_blockNumber', []), 16) - 3
        out['observed_block'] = head
        out['observed_at'] = int(time.time())
        lo = max(0, head - 79, int(state.get('cursor', head - 80)) + 1)
        if lo <= head:
            logs = rpc('eth_getLogs', [{'address': POOL, 'fromBlock': hex(lo), 'toBlock': hex(head), 'topics': [SWAP3, None, '0x' + EARNER[2:].rjust(64, '0')]}])
            hashes = list(dict.fromkeys(x['transactionHash'].lower() for x in reversed(logs) if not x.get('removed')))
            out['anchor_hits'] = len(hashes)
            todo += [h for h in hashes if h not in seen and h not in todo]
            state['cursor'] = head
            out['sampled_out'] = max(0, len(todo) - 4)
    except Exception as exc:
        out['errors'] += 1
        reason('scan_' + type(exc).__name__)
    for h in todo[:4]:
        if time.monotonic() > deadline - 4:
            reason('budget')
            break
        try:
            tx = rpc('eth_getTransactionByHash', [h])
            receipt = rpc('eth_getTransactionReceipt', [h])
            row, reject = parse(tx, receipt)
            out['checked'] += 1
            if reject:
                reason(reject)
                if reject != 'failed_or_missing':
                    seen.append(h)
                continue
            out['verified'] += 1
            out['calldata'] = {'to': row['target'], 'selector': row['selector'], 'bytes': (len(tx['input']) - 2) // 2, 'source': 'historical_only'}
            if row['eligible']:
                try:
                    trace = rpc('debug_traceTransaction', [h, {'tracer': 'prestateTracer', 'tracerConfig': {'diffMode': True}, 'timeout': '2s'}])
                    pre = {k.lower(): v for k, v in trace['pre'].items()}
                    post = {k.lower(): v for k, v in trace['post'].items()}
                    native = 0
                    for who in {EARNER, row['sender']}:
                        if who not in pre or who not in post or 'balance' not in pre[who] or 'balance' not in post[who]:
                            raise ValueError('native_diff_incomplete')
                        native += int(post[who]['balance'], 16) - int(pre[who]['balance'], 16)
                    row['native_delta_wei'] = str(native)
                    if native != -int(row['gas_wei']):
                        row['reason'] = 'native_flow_unresolved'
                    else:
                        block = rpc('eth_getBlockByNumber', [hex(row['block']), False])
                        if block['hash'] != receipt['blockHash']:
                            raise ValueError('block_mismatch')
                        stamp = int(block['timestamp'], 16)
                        coins = ['ethereum:' + WETH, 'ethereum:' + USDC]
                        url = 'https://coins.llama.fi/prices/historical/' + str(stamp) + '/' + ','.join(coins)
                        response = requests.get(url, timeout=budget(), allow_redirects=False)
                        response.raise_for_status()
                        prices = response.json()['coins']
                        vals = []
                        for coin in coins:
                            item = prices[coin]
                            price = float(item['price'])
                            if not math.isfinite(price) or price <= 0 or abs(int(item['timestamp']) - stamp) > 900 or float(item.get('confidence', 0)) < 0.9:
                                raise ValueError('price_quality')
                            vals.append(price)
                        net = (int(row['weth_raw']) + native) / 1e18 * vals[0] + int(row['usdc_raw']) / 1e6 * vals[1]
                        row['historical_net_usd'] = round(net, 8)
                        row['reason'] = 'small_surplus' if 0 < net <= 5 else 'outside_small_surplus'
                        key = row['target'] + ':' + row['selector'] + ':' + row['peers'][0]
                        history.append({'key': key, 'hash': h, 'net': row['historical_net_usd'], 'block': row['block']})
                except Exception as exc:
                    row['reason'] = 'trace_or_price_unavailable'
                    out['errors'] += 1
                    row['error_type'] = type(exc).__name__
            reason(row['reason'])
            out['latest_tx'] = row
            seen.append(h)
        except Exception as exc:
            out['errors'] += 1
            reason('transaction_' + type(exc).__name__)
    history = history[-96:]
    groups = {}
    for item in history:
        groups.setdefault(item['key'], {})[item['hash']] = item
    for key, items in groups.items():
        small = [x for x in items.values() if 0 < x['net'] <= 5]
        if len(small) >= 2 and len({x['block'] for x in small}) >= 2:
            out['candidates'].append({'route': key, 'small_hits': len(small), 'priced_surplus_samples': len(items), 'small_sum_usd': round(sum(x['net'] for x in small), 6), 'evidence': [x['hash'] for x in small[-3:]]})
    out['candidates'] = sorted(out['candidates'], key=lambda x: -x['small_hits'])[:5]
    state['history'] = history
    state['seen'] = list(dict.fromkeys(seen))[-160:]
    out['elapsed_sec'] = round(time.monotonic() - start, 3)
    return out
