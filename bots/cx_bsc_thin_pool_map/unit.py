import time
import requests
from Crypto.Hash import keccak

INTERVAL_SEC = 1800
ENABLED = True
NAME = 'cx_bsc_thin_pool_map'
URL = 'http://127.0.0.1:8545/paper/bsc'
EARNER = '0x306cd1b67f53b3ec51dabe461c1b7c219a951a3c'
TARGET = '0xafce9b3e024bbcfa878fd0d2381bf9f50d98dfdc'
SEEDS = ['0x900362032ef0003cbdcce9a27ee10d3fed7ffa848f52181940554d166f43bd38', '0x824dc45a9dc4e5c15404dff52fa0200670d294fbe874eee7bd84e9412847ca5c']


def topic(signature):
    h = keccak.new(digest_bits=256)
    h.update(signature.encode())
    return '0x' + h.hexdigest()


SWAP = topic('Swap(address,uint256,uint256,uint256,uint256,address)')
TRANSFER = topic('Transfer(address,address,uint256)')


def addr(word):
    if not isinstance(word, str) or len(word) != 66 or not word.startswith('0x'):
        raise ValueError('address_word')
    if int(word[2:26], 16) != 0:
        raise ValueError('address_padding')
    int(word[26:], 16)
    return '0x' + word[-40:].lower()


def step(state: dict) -> dict:
    deadline = time.monotonic() + 44
    calls = 0
    errors = 0
    issues = []
    records = state.setdefault('records', {})
    pairs = state.setdefault('pairs', {})
    rejected = state.setdefault('rejected', {})

    def rpc(method, params):
        nonlocal calls
        remaining = deadline - time.monotonic()
        if remaining < 1 or calls >= 18:
            raise TimeoutError('budget')
        calls += 1
        response = requests.post(URL, headers={'X-QD-Caller': NAME}, json={'jsonrpc': '2.0', 'id': calls, 'method': method, 'params': params}, timeout=(min(1.5, remaining / 3), min(3, remaining / 2)), allow_redirects=False)
        response.raise_for_status()
        body = response.json()
        if body.get('error') or body.get('result') is None:
            raise ValueError('rpc_' + method)
        return body['result']

    def read_pair(pool, block):
        if pool in pairs:
            return pairs[pool]
        tokens = []
        for selector in ('0x0dfe1681', '0xd21220a7'):
            result = rpc('eth_call', [{'to': pool, 'data': selector}, block])
            tokens.append(addr(result))
        if tokens[0] == tokens[1] or any(int(t, 16) == 0 for t in tokens):
            raise ValueError('invalid_pair')
        pairs[pool] = tokens
        return tokens

    pending = [h for h in SEEDS if h not in records and h not in rejected]
    if pending:
        offset = int(state.get('cursor', 0)) % len(pending)
        pending = pending[offset:] + pending[:offset]
        state['cursor'] = offset + 1
    for tx_hash in pending:
        if time.monotonic() >= deadline - 1 or calls >= 16:
            break
        try:
            tx = rpc('eth_getTransactionByHash', [tx_hash])
            receipt = rpc('eth_getTransactionReceipt', [tx_hash])
            if tx.get('hash', '').lower() != tx_hash or receipt.get('transactionHash', '').lower() != tx_hash:
                raise ValueError('hash_mismatch')
            if not tx.get('blockHash') or tx['blockHash'] != receipt.get('blockHash') or tx.get('blockNumber') != receipt.get('blockNumber'):
                raise ValueError('block_mismatch')
            if tx.get('from', '').lower() != EARNER or (tx.get('to') or '').lower() != TARGET:
                rejected[tx_hash] = 'sender_or_target_mismatch'
                continue
            if int(receipt['status'], 16) != 1:
                rejected[tx_hash] = 'reverted'
                continue
            data = tx.get('input', '0x').lower()
            if len(data) < 10 or len(data) % 2:
                rejected[tx_hash] = 'missing_selector'
                continue
            block = receipt['blockNumber']
            flows = {}
            swaps = []
            logs = receipt.get('logs', [])
            if len(logs) > 1024:
                raise ValueError('log_limit')
            for log in logs:
                topics = log.get('topics', [])
                if not topics or log.get('removed'):
                    continue
                signature = topics[0].lower()
                raw = log.get('data', '0x')
                contract = log['address'].lower()
                if signature == TRANSFER and len(topics) == 3 and len(raw) == 66:
                    sender, recipient = addr(topics[1]), addr(topics[2])
                    amount = int(raw, 16)
                    for owner in (EARNER, TARGET):
                        if sender == owner or recipient == owner:
                            row = flows.setdefault(owner, {}).setdefault(contract, {'in': 0, 'out': 0})
                            if sender == owner:
                                row['out'] += amount
                            if recipient == owner:
                                row['in'] += amount
                if signature != SWAP or len(topics) != 3 or len(raw) != 258:
                    continue
                values = [int(raw[i:i + 64], 16) for i in range(2, 258, 64)]
                a, b, c, d = values
                if not ((a > 0 and d > 0 and b == c == 0) or (b > 0 and c > 0 and a == d == 0)):
                    continue
                tokens = read_pair(contract, block)
                idx = 0 if a else 1
                swaps.append({'pool': contract, 'token_in': tokens[idx], 'token_out': tokens[1 - idx], 'amount_in_raw': str(a or b), 'amount_out_raw': str(c or d), 'log_index': int(log['logIndex'], 16), 'swap_sender': addr(topics[1]), 'recipient': addr(topics[2])})
            if not swaps:
                rejected[tx_hash] = 'no_directional_v2_swap'
                continue
            for owner in flows.values():
                for row in owner.values():
                    row['net_raw'] = str(row['in'] - row['out'])
                    row['in'] = str(row['in'])
                    row['out'] = str(row['out'])
            records[tx_hash] = {'block': int(block, 16), 'tx_index': int(receipt['transactionIndex'], 16), 'selector': data[:10], 'selector_in_follow': data[:10] in ('0x27772d13', '0xa5fdd7f6'), 'calldata_bytes': (len(data) - 2) // 2, 'native_value_raw': str(int(tx.get('value', '0x0'), 16)), 'flows': flows, 'swaps': swaps, 'gas_used': int(receipt['gasUsed'], 16)}
        except Exception as exc:
            errors += 1
            issues.append({'tx': tx_hash, 'reason': type(exc).__name__, 'detail': str(exc)[:100] if isinstance(exc, (ValueError, TimeoutError)) else 'request_failed'})
    pools = {}
    for tx_hash, record in records.items():
        for swap in record['swaps']:
            pool = swap['pool']
            entry = pools.setdefault(pool, {'tokens': pairs.get(pool, []), 'swaps': 0, 'transactions': [], 'directions': []})
            entry['swaps'] += 1
            if tx_hash not in entry['transactions']:
                entry['transactions'].append(tx_hash)
            direction = [swap['token_in'], swap['token_out']]
            if direction not in entry['directions']:
                entry['directions'].append(direction)
    latest = {'mode': 'confirmed_receipt_inventory_only', 'chain': 'bsc', 'verified_txs': len(records), 'verified_pools': len(pools), 'pools': pools, 'records': records, 'rejected': rejected, 'pending': len(SEEDS) - len(records) - len(rejected), 'rpc_calls': calls, 'issues': issues, 'sim_ok': None, 'sim_net_usd': None, 'calldata': [{'tx': h, 'to': TARGET, 'selector': r['selector'], 'bytes': r['calldata_bytes']} for h, r in records.items()], 'simulation_status': 'inventory_only_no_trade_candidate', 'race': 'unknown', 'atomic': False}
    return {'opportunities': 0, 'est_net_usd': 0.0, 'positive': 0, 'errors': errors, 'latest': latest}
