import time
import requests
from Crypto.Hash import keccak

INTERVAL_SEC = 600
ENABLED = True
NAME = 'cx_sonic_bridge_mint_flow'
RPC = 'http://127.0.0.1:8545/paper/sonic'
OWNER = '0x721c2c3c94f6a5ad72673aefd150a405ce79a1d3'
EARNER = '0x63b7028a28b04f5aedd1406718880177e695b220'
PEER = '0x324963c267c354c7660ce8ca3f5f167e05649970'
ROUTER = '0x5543c6176feb9b4b179078205d7c29eea2e2d695'
SELECTOR = '0xa026383e'
ASSET = '0x29219dd400f2bf60e5a23d13be72b486d4038894'
WRAPPED = '0x039e2fb66102314ce7b64ce5ce3e5183bc94ad38'
ZERO = '0x' + '0' * 64
TRANSFER = '0x' + keccak.new(digest_bits=256, data=b'Transfer(address,address,uint256)').hexdigest()


def topic(address):
    return '0x' + address[2:].rjust(64, '0')


def addr(value):
    return '0x' + value[-40:].lower()


def num(value):
    return int(value, 16)


def step(state: dict) -> dict:
    deadline = time.monotonic() + 48
    latest = {'chain': 'sonic', 'asset': ASSET, 'peer': PEER, 'sim_ok': False, 'sim_net_usd': None, 'calldata': None, 'bridge': None, 'home_price_usd': None, 'pool_price_usd': None, 'roundtrip_cost_usd': None, 'roundtrip_sec': None, 'pool_depth_usd': None, 'race': 'unknown', 'samples': [], 'rpc_calls': 0}
    result = {'opportunities': 0, 'est_net_usd': 0.0, 'positive': 0, 'errors': 0, 'latest': latest}
    def rpc(method, params):
        left = deadline - time.monotonic()
        if left < 2 or latest['rpc_calls'] >= 18:
            raise TimeoutError('budget')
        latest['rpc_calls'] += 1
        r = requests.post(RPC, headers={'X-QD-Caller': NAME}, json={'jsonrpc': '2.0', 'id': latest['rpc_calls'], 'method': method, 'params': params}, timeout=min(3.0, left / 2), allow_redirects=False)
        r.raise_for_status()
        body = r.json()
        if 'error' in body:
            raise ValueError(str(body['error'].get('message', 'rpc'))[:120])
        if body.get('result') is None:
            raise ValueError('missing_result')
        return body['result']
    def logs(start, end, topics):
        return rpc('eth_getLogs', [{'address': ASSET, 'fromBlock': hex(start), 'toBlock': hex(end), 'topics': topics}])
    try:
        head = num(rpc('eth_blockNumber', [])) - 3
        start = max(0, head - 399, int(state.get('cursor', head - 400)) + 1)
        latest.update({'observed_at': int(time.time()), 'block': head, 'from_block': start})
        if start > head:
            return result
        latest['skipped_blocks'] = max(0, start - int(state.get('cursor', start - 1)) - 1)
        minted = logs(start, head, [TRANSFER, ZERO])
        sold = logs(start, head, [TRANSFER, None, topic(PEER)])
        history = [m for m in state.get('mints', []) if head - m['block'] <= 2400]
        for log in minted:
            if log.get('removed') or len(log['topics']) != 3:
                continue
            who = addr(log['topics'][2])
            amount = num(log['data'])
            if amount > 0 and who not in (PEER, ROUTER, addr(ZERO)):
                history.append({'who': who, 'amount': amount, 'block': num(log['blockNumber']), 'index': num(log['logIndex']), 'hash': log['transactionHash']})
        history = history[-256:]
        latest['mint_events'] = len(minted)
        latest['peer_inflows'] = len(sold)
        latest['retained_mints'] = len(history)
        seen = set(state.get('seen', []))
        candidates = []
        for log in sold:
            if log.get('removed') or len(log['topics']) != 3:
                continue
            who = addr(log['topics'][1])
            block = num(log['blockNumber'])
            index = num(log['logIndex'])
            txid = log['transactionHash']
            amount = num(log['data'])
            if txid in seen or not amount:
                continue
            matches = [m for m in history if m['who'] == who and m['hash'] != txid and (m['block'], m['index']) < (block, index) and 0 <= block - m['block'] <= 2400 and amount <= m['amount']]
            if matches:
                candidates.append((log, max(matches, key=lambda m: (m['block'], m['index']))))
        latest['matched_inflows'] = len(candidates)
        latest['unexamined_inflows'] = max(0, len(candidates) - 2)
        for log, mint in candidates[-2:]:
            txid = log['transactionHash']
            if txid in seen:
                continue
            tx = rpc('eth_getTransactionByHash', [txid])
            receipt = rpc('eth_getTransactionReceipt', [txid])
            who = mint['who']
            if num(receipt['status']) != 1 or tx['from'].lower() != who or num(tx['value']) != 0:
                continue
            if (tx.get('to') or '').lower() != ROUTER or not tx['input'].lower().startswith(SELECTOR):
                continue
            flow = {}
            for event in receipt['logs']:
                topics = event.get('topics', [])
                if len(topics) != 3 or topics[0].lower() != TRANSFER:
                    continue
                direction = int(addr(topics[2]) == who) - int(addr(topics[1]) == who)
                if direction:
                    token = event['address'].lower()
                    flow[token] = flow.get(token, 0) + direction * num(event['data'])
            flow = {k: v for k, v in flow.items() if v}
            if set(flow) != {ASSET, WRAPPED} or flow[ASSET] >= 0 or flow[WRAPPED] <= 0 or -flow[ASSET] > mint['amount']:
                continue
            mb = rpc('eth_getBlockByNumber', [hex(mint['block']), False])
            sb = rpc('eth_getBlockByNumber', [tx['blockNumber'], False])
            delay = num(sb['timestamp']) - num(mb['timestamp'])
            if delay < 0 or delay > 1800:
                continue
            data = tx['input'].lower()
            summary = {'to': ROUTER, 'selector': SELECTOR, 'bytes': (len(data) - 2) // 2, 'value_wei': 0, 'from': OWNER}
            sample = {'tx': txid, 'seller': who, 'known_earner': who == EARNER, 'mint_tx': mint['hash'], 'mint_block': mint['block'], 'sale_block': num(tx['blockNumber']), 'sale_index': num(tx['transactionIndex']), 'mint_to_sale_sec': delay, 'mint_raw': str(mint['amount']), 'asset_paid_raw': str(-flow[ASSET]), 'wrapped_received_raw': str(flow[WRAPPED]), 'gas_wei': str(num(receipt['gasUsed']) * num(receipt['effectiveGasPrice'])), 'sim_ok': False, 'sim_net_usd': None, 'calldata': summary, 'race': 'unknown'}
            if who[2:] in data[10:]:
                sample['sim_reason'] = 'original_recipient_embedded'
            else:
                try:
                    returned = rpc('eth_call', [{'from': OWNER, 'to': ROUTER, 'data': data, 'value': '0x0', 'gas': hex(min(num(tx['gas']), 500000))}, hex(head)])
                    sample['call_succeeded'] = True
                    sample['return_bytes'] = (len(returned) - 2) // 2
                    sample['sim_reason'] = 'owner_token_deltas_unverified'
                except ValueError as exc:
                    sample['call_succeeded'] = False
                    sample['sim_reason'] = str(exc)[:120]
                    if 'revert' not in str(exc).lower():
                        result['errors'] += 1
            latest['samples'].append(sample)
            latest['calldata'] = summary
            latest['sim_reason'] = sample['sim_reason']
            seen.add(txid)
        state['mints'] = history
        state['cursor'] = head
        state['seen'] = list(dict.fromkeys(state.get('seen', []) + [s['tx'] for s in latest['samples']]))[-128:]
        latest['verified_sale_patterns'] = len(latest['samples'])
        latest['status'] = 'scout_only_bridge_and_owner_profit_unverified'
    except Exception as exc:
        result['errors'] += 1
        latest['error'] = type(exc).__name__ + ' ' + str(exc)[:140]
    return result
