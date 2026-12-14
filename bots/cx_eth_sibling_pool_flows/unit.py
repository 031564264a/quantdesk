import time
import requests
from Crypto.Hash import keccak

INTERVAL_SEC = 900
ENABLED = True
NAME = 'cx_eth_sibling_pool_flows'
URL = 'http://127.0.0.1:8545/paper/ethereum'
SOURCE = '0x88e6a0c2ddd26feeb64f039a2c41296fcb3f5640'
ZERO = '0x' + '0' * 40


def digest(s):
    return '0x' + keccak.new(digest_bits=256, data=s.encode()).hexdigest()


SWAP = digest('Swap(address,address,int256,int256,uint160,uint128,int24)')
TRANSFER = digest('Transfer(address,address,uint256)')
EXCLUDE = {digest(s) for s in ('Deposit(address,uint256)', 'Withdrawal(address,uint256)', 'Mint(address,address,int24,int24,uint128,uint256,uint256)', 'Burn(address,int24,int24,uint128,uint256,uint256)', 'LiquidationCall(address,address,address,uint256,uint256,address,bool)')}


def address(word):
    if len(word) != 66 or int(word[2:26], 16):
        raise ValueError('bad_address')
    return '0x' + word[-40:].lower()


def word(a):
    return a[2:].rjust(64, '0')


def step(state: dict) -> dict:
    start = time.monotonic()
    out = {'opportunities': 0, 'est_net_usd': 0.0, 'positive': 0, 'errors': 0, 'sim_ok': False, 'sim_net_usd': None, 'calldata': None, 'mode': 'scout', 'race': 'unknown', 'rpc_calls': 0, 'receipts': 0, 'closed_flows': 0, 'rejected': 0, 'samples': []}
    session = requests.Session()
    session.trust_env = False
    session.headers.update({'X-QD-Caller': NAME})

    def rpc(method, params):
        left = 44 - (time.monotonic() - start)
        if left < 3 or out['rpc_calls'] >= 30:
            raise TimeoutError('budget')
        out['rpc_calls'] += 1
        response = session.post(URL, json={'jsonrpc': '2.0', 'id': out['rpc_calls'], 'method': method, 'params': params}, timeout=(1.0, min(3.0, left - 1)), allow_redirects=False)
        response.raise_for_status()
        body = response.json()
        if body.get('result') is None:
            raise ValueError('rpc_' + method)
        return body['result']

    def read(to, signature, args=''):
        return rpc('eth_call', [{'to': to, 'data': digest(signature)[:10] + args}, tag])

    try:
        head = int(rpc('eth_blockNumber', []), 16) - 12
        tag = hex(head)
        out['block'] = head
        if not state.get('pool'):
            factory = address(read(SOURCE, 'factory()'))
            a = address(read(SOURCE, 'token0()'))
            b = address(read(SOURCE, 'token1()'))
            if ZERO in (factory, a, b) or a == b:
                raise ValueError('invalid_source')
            pool = address(read(factory, 'getPool(address,address,uint24)', word(a) + word(b) + format(3000, '064x')))
            if pool in (SOURCE, ZERO):
                out['reason'] = 'no_distinct_fee_3000_pool'
                return out
            if address(read(pool, 'factory()')) != factory or address(read(pool, 'token0()')) != a or address(read(pool, 'token1()')) != b or int(read(pool, 'fee()'), 16) != 3000:
                raise ValueError('pool_mismatch')
            decimals = [int(read(t, 'decimals()'), 16) for t in (a, b)]
            if any(d > 36 for d in decimals):
                raise ValueError('decimals')
            state.update(pool=pool, tokens=[a, b], decimals=decimals)
        pool = state['pool']
        a, b = state['tokens']
        out['pool'] = pool
        out['fee'] = 3000
        out['tokens'] = [a, b]
        low = max(head - 95, state.get('cursor', head - 96) + 1)
        if low > head:
            out['reason'] = 'no_new_blocks'
            return out
        logs = rpc('eth_getLogs', [{'fromBlock': hex(low), 'toBlock': tag, 'address': pool, 'topics': [SWAP]}])
        out['blocks_scanned'] = head - low + 1
        out['swaps'] = len(logs)
        seen = state.setdefault('seen', [])
        counts = state.setdefault('recipients', {})
        candidates = []
        for log in logs:
            if log.get('removed') or len(log['topics']) != 3:
                continue
            recipient = address(log['topics'][2])
            txid = log['transactionHash']
            if recipient in (ZERO, pool, SOURCE) or txid in seen:
                continue
            counts[recipient] = counts.get(recipient, 0) + 1
            candidates.append((recipient, txid, log['blockNumber'], log['transactionIndex']))
        candidates.sort(key=lambda x: (-counts[x[0]], -int(x[2], 16)))
        out['repeat_recipients'] = sum(v >= 2 for v in counts.values())
        out['distinct_recipients'] = len(counts)
        checked = set()
        for recipient, txid, block, index in candidates:
            if len(checked) >= 6 or time.monotonic() - start > 35 or out['rpc_calls'] >= 28:
                break
            if txid in checked or counts[recipient] < 2:
                continue
            checked.add(txid)
            receipt = rpc('eth_getTransactionReceipt', [txid])
            out['receipts'] += 1
            seen.append(txid)
            if receipt.get('status') != '0x1' or receipt.get('blockNumber') != block or receipt.get('transactionIndex') != index or receipt.get('transactionHash') != txid:
                out['rejected'] += 1
                continue
            actor = receipt['from'].lower()
            if actor != recipient:
                out['rejected'] += 1
                continue
            delta = {a: 0, b: 0}
            incoming = set()
            outgoing = set()
            venues = set()
            events = []
            reject = False
            for event in receipt['logs']:
                topics = event.get('topics', [])
                if not topics:
                    continue
                token = event['address'].lower()
                if topics[0] in EXCLUDE:
                    reject = True
                    break
                if topics[0] == SWAP:
                    venues.add(token)
                    events.append(['swap', token])
                if topics[0] != TRANSFER:
                    continue
                if len(topics) != 3 or len(event['data']) != 66:
                    reject = True
                    break
                sender = address(topics[1])
                receiver = address(topics[2])
                if actor not in (sender, receiver):
                    continue
                if token not in delta or ZERO in (sender, receiver):
                    reject = True
                    break
                quantity = int(event['data'], 16)
                if quantity == 0 or sender == receiver:
                    continue
                if sender == actor:
                    delta[token] -= quantity
                    outgoing.add(token)
                    events.append(['out', token, str(quantity)])
                else:
                    delta[token] += quantity
                    incoming.add(token)
                    events.append(['in', token, str(quantity)])
            if reject or pool not in venues or len(venues) < 2 or not incoming.intersection(outgoing) or min(delta.values()) < 0 or max(delta.values()) <= 0:
                out['rejected'] += 1
                continue
            tx = rpc('eth_getTransactionByHash', [txid])
            if tx['from'].lower() != actor or not tx.get('to') or int(tx['value'], 16) != 0 or len(tx['input']) < 10:
                out['rejected'] += 1
                continue
            gas = int(receipt['gasUsed'], 16) * int(receipt['effectiveGasPrice'], 16)
            sample = {'tx': txid, 'actor': actor, 'target': tx['to'].lower(), 'selector': tx['input'][:10], 'calldata_bytes': (len(tx['input']) - 2) // 2, 'block': int(block, 16), 'tx_index': int(index, 16), 'erc20_delta_raw': {k: str(v) for k, v in delta.items()}, 'gas_wei': str(gas), 'venues': sorted(venues), 'events': events[:16], 'native_delta_verified': False, 'sim_ok': False, 'sim_net_usd': None, 'race': 'unknown'}
            out['samples'].append(sample)
            out['closed_flows'] += 1
        state['cursor'] = head
        state['seen'] = seen[-128:]
        state['recipients'] = dict(sorted(counts.items(), key=lambda item: -item[1])[:128])
        out['sampled_txs'] = len(checked)
        out['reason'] = 'historical_flow_only_no_executable_opportunity'
    except Exception as exc:
        out['errors'] += 1
        out['reason'] = str(exc)[:120] if isinstance(exc, (ValueError, TimeoutError)) else type(exc).__name__
    finally:
        session.close()
        out['elapsed_sec'] = round(time.monotonic() - start, 3)
    return out
