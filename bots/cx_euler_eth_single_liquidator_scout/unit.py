import time
import requests
import eth_abi
from Crypto.Hash import keccak

INTERVAL_SEC = 1800
ENABLED = True
NAME = 'cx_euler_eth_single_liquidator_scout'
URL = 'http://127.0.0.1:8545/research/ethereum'
PEER = '0x6ed6878f81d3b10594ce7c7001e98056000b1998'
PREFIX = '0xc72706'
ZERO = '0x' + '0' * 40
CASH = {
    '0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48': 'USDC',
    '0xdac17f958d2ee523a2206206994597c13d831ec7': 'USDT',
    '0x6b175474e89094c44da98b954eedeac495271d0f': 'DAI',
    '0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2': 'WETH'
}


def digest(s):
    h = keccak.new(digest_bits=256)
    h.update(s.encode())
    return '0x' + h.hexdigest()


LIQ = digest('Liquidate(address,address,address,uint256,uint256)')
TRANSFER = digest('Transfer(address,address,uint256)')
SWAPS = {
    digest('Swap(address,address,int256,int256,uint160,uint128,int24)'): 'v3',
    digest('Swap(address,uint256,uint256,uint256,uint256,address)'): 'v2',
    digest('Swap(bytes32,address,address,uint256,uint256)'): 'balancer'
}
OTHER = {
    digest('Withdraw(address,address,address,uint256,uint256)'): 'withdraw',
    digest('Deposit(address,address,uint256,uint256)'): 'deposit',
    digest('Mint(address,uint256,uint256)'): 'mint',
    digest('Burn(address,uint256,uint256,address)'): 'burn',
    digest('FlashLoan(address,address,uint256,uint256)'): 'flash',
    digest('FlashLoan(address,address,uint256)'): 'flash',
    digest('Withdrawal(address,uint256)'): 'unwrap',
    digest('Deposit(address,uint256)'): 'wrap'
}


def addr(t):
    return '0x' + t[-40:].lower()


def number(x):
    return int(x, 16) if isinstance(x, str) else int(x)


def step(state: dict) -> dict:
    start = time.monotonic()
    deadline = start + 48
    calls = 0
    latest = {'mode': 'bot-tx-forensics', 'market': 'euler_ethereum_0xc72706', 'peer': PEER, 'sim_ok': False, 'sim_net_usd': None, 'calldata': None, 'race': 'unknown', 'records': []}
    out = {'opportunities': 0, 'est_net_usd': 0.0, 'positive': 0, 'errors': 0, 'latest': latest}
    session = requests.Session()
    session.headers.update({'X-QD-Caller': NAME})

    def rpc(method, params):
        nonlocal calls
        remaining = deadline - time.monotonic()
        if calls >= 22 or remaining < 2:
            raise TimeoutError('budget')
        calls += 1
        response = session.post(URL, json={'jsonrpc': '2.0', 'id': calls, 'method': method, 'params': params}, timeout=min(4, remaining / 2))
        response.raise_for_status()
        body = response.json()
        if body.get('error'):
            e = body['error']
            raise RuntimeError(str(e.get('code')) + ' ' + str(e.get('message', ''))[:100])
        if body.get('result') is None:
            raise RuntimeError('empty_result')
        return body['result']

    def read(target, signature, types, values, result_types, block):
        data = digest(signature)[:10] + eth_abi.encode(types, values).hex()
        raw = rpc('eth_call', [{'to': target, 'data': data}, block])
        return eth_abi.decode(result_types, bytes.fromhex(raw[2:]))

    def asset(vault, block):
        cache = state.setdefault('assets', {})
        if vault not in cache:
            token = read(vault, 'asset()', [], [], ['address'], block)[0].lower()
            decimals = read(token, 'decimals()', [], [], ['uint8'], block)[0]
            if token == ZERO or decimals > 36:
                raise ValueError('asset_metadata')
            cache[vault] = {'address': token, 'decimals': decimals, 'cash': CASH.get(token)}
        return cache[vault]

    try:
        head = number(rpc('eth_blockNumber', [])) - 12
        latest['head'] = head
        pending = state.setdefault('pending', [])
        seen = state.setdefault('seen', [])
        span = max(32, min(1500, int(state.get('span', 1000))))
        if not pending:
            if 'backfill' not in state:
                state['backfill'] = head
                state['floor'] = max(0, head - 7200)
                state['forward'] = head + 1
            if state['backfill'] >= state['floor']:
                hi = state['backfill']
                lo = max(state['floor'], hi - span + 1)
                backwards = True
            else:
                lo = state['forward']
                hi = min(head, lo + span - 1)
                backwards = False
            if lo <= hi:
                query = {'fromBlock': hex(lo), 'toBlock': hex(hi), 'topics': [LIQ, '0x' + PEER[2:].rjust(64, '0')]}
                if state.get('vault'):
                    query['address'] = state['vault']
                latest['range'] = [lo, hi]
                try:
                    logs = rpc('eth_getLogs', [query])
                except Exception as exc:
                    if any(x in str(exc).lower() for x in ('range', 'limit', 'too many', '-32005')):
                        state['span'] = max(32, span // 2)
                    raise
                for log in reversed(logs):
                    vault = log['address'].lower()
                    txid = log['transactionHash'].lower()
                    if log.get('removed') or not vault.startswith(PREFIX) or len(log['topics']) != 4:
                        continue
                    if state.get('vault') and vault != state['vault']:
                        continue
                    if txid not in seen and txid not in pending:
                        pending.append(txid)
                if backwards:
                    state['backfill'] = lo - 1
                else:
                    state['forward'] = hi + 1
                state['span'] = min(1500, span + 100)
        latest['pending'] = len(pending)
        if not pending:
            latest['status'] = 'no_matching_log_in_range'
            return out
        txid = pending[0]
        latest['evidence_tx'] = txid
        receipt = rpc('eth_getTransactionReceipt', [txid])
        tx = rpc('eth_getTransactionByHash', [txid])
        if number(receipt['status']) != 1 or receipt['blockHash'] != tx['blockHash']:
            raise ValueError('receipt_mismatch')
        block = receipt['blockNumber']
        before = hex(number(block) - 1)
        events = sorted(receipt['logs'], key=lambda x: number(x['logIndex']))
        matches = [e for e in events if e['address'].lower().startswith(PREFIX) and len(e['topics']) == 4 and e['topics'][0].lower() == LIQ and addr(e['topics'][1]) == PEER]
        if not matches:
            raise ValueError('missing_liquidation')
        event = matches[0]
        vault = event['address'].lower()
        if state.get('vault', vault) != vault:
            raise ValueError('market_mismatch')
        borrower = addr(event['topics'][2])
        collateral = addr(event['topics'][3])
        repay, seized = eth_abi.decode(['uint256', 'uint256'], bytes.fromhex(event['data'][2:]))
        debt = asset(vault, block)
        coll = asset(collateral, block)
        state['vault'] = vault
        sender = tx['from'].lower()
        target = (tx.get('to') or ZERO).lower()
        group = {PEER, sender}
        timeline = []
        flows = {}
        exits = []
        routes = []
        for e in events:
            topics = e.get('topics', [])
            if not topics:
                continue
            sig = topics[0].lower()
            token = e['address'].lower()
            pos = number(e['logIndex'])
            raw = bytes.fromhex(e['data'][2:])
            if sig == TRANSFER and len(topics) == 3 and len(raw) == 32:
                a, b = addr(topics[1]), addr(topics[2])
                amount = int.from_bytes(raw, 'big')
                if a in group or b in group:
                    flows[token] = flows.get(token, 0) + amount * (int(b in group) - int(a in group))
                    if a in group and b not in group and b != ZERO:
                        exits.append({'to': b, 'token': token, 'amount': str(amount)})
                    timeline.append([pos, 'transfer', token, a, b, str(amount)])
            elif sig in SWAPS:
                item = {'index': pos, 'pool': token, 'kind': SWAPS[sig]}
                if SWAPS[sig] == 'v3' and len(raw) >= 64:
                    item['deltas'] = [str(v) for v in eth_abi.decode(['int256', 'int256'], raw[:64])]
                elif SWAPS[sig] == 'v2' and len(raw) >= 128:
                    item['amounts'] = [str(v) for v in eth_abi.decode(['uint256'] * 4, raw[:128])]
                elif SWAPS[sig] == 'balancer' and len(topics) == 4:
                    item['pool_id'] = topics[1]
                    item['tokens'] = [addr(topics[2]), addr(topics[3])]
                routes.append(item)
                timeline.append([pos, 'swap', token])
            elif sig in OTHER:
                timeline.append([pos, OTHER[sig], token, e['data'][:258]])
            elif sig == LIQ:
                timeline.append([pos, 'liquidate', token])
        for route in routes[:3]:
            if route['kind'] in ('v2', 'v3') and calls <= 15:
                try:
                    route['tokens'] = [read(route['pool'], fn, [], [], ['address'], block)[0].lower() for fn in ('token0()', 'token1()')]
                except Exception as exc:
                    route['metadata_error'] = str(exc)[:100]
                    out['errors'] += 1
        gas = number(receipt['gasUsed']) * number(receipt['effectiveGasPrice'])
        record = {'tx': txid, 'block': number(block), 'index': number(receipt['transactionIndex']), 'vault': vault, 'sender': sender, 'target': target, 'selector': tx['input'][:10], 'borrower': borrower, 'collateral_vault': collateral, 'debt': debt, 'collateral': coll, 'repay_raw': str(repay), 'seized_shares_raw': str(seized), 'liquidations_in_tx': len(matches), 'gas_wei': str(gas), 'routes': routes[:8], 'flows_raw': {k: str(v) for k, v in flows.items() if v}, 'external_transfers': exits[:8], 'timeline': timeline[:40], 'native_value_wei': str(number(tx.get('value', '0x0'))), 'profit_verified': False}
        latest['calldata'] = {'observed_target': target, 'observed_selector': tx['input'][:10], 'observed_bytes': (len(tx['input']) - 2) // 2, 'own_entry': None}
        # 12-27 同じ取引の 2 件目以降も残す（gas_wei・flows_raw は取引全体の値）
        others = []
        for e in matches[1:5]:
            r2, s2 = eth_abi.decode(['uint256', 'uint256'], bytes.fromhex(e['data'][2:]))
            others.append({'vault': e['address'].lower(), 'borrower': addr(e['topics'][2]), 'collateral_vault': addr(e['topics'][3]), 'repay_raw': str(r2), 'seized_shares_raw': str(s2)})
        record['other_liquidations'] = others
        if calls < 19:
            try:
                maximum, yield_shares = read(vault, 'checkLiquidation(address,address,address)', ['address', 'address', 'address'], [PEER, borrower, collateral], ['uint256', 'uint256'], before)
                record['previous_block_check'] = {'max_repay': str(maximum), 'max_yield': str(yield_shares), 'repay_possible': maximum >= repay and repay > 0}
            except Exception as exc:
                record['previous_block_check_error'] = str(exc)[:120]
                out['errors'] += 1
        for other in others:
            if calls >= 18 or time.monotonic() > deadline - 10:
                break
            try:
                maximum, yield_shares = read(other['vault'], 'checkLiquidation(address,address,address)', ['address', 'address', 'address'], [PEER, other['borrower'], other['collateral_vault']], ['uint256', 'uint256'], before)
                other['previous_block_check'] = {'max_repay': str(maximum), 'max_yield': str(yield_shares), 'repay_possible': maximum >= int(other['repay_raw']) > 0}
            except Exception as exc:
                other['previous_block_check_error'] = str(exc)[:120]
                out['errors'] += 1
        if calls < 20 and time.monotonic() < deadline - 6:
            try:
                trace = rpc('debug_traceTransaction', [txid, {'tracer': 'prestateTracer', 'tracerConfig': {'diffMode': True}, 'timeout': '3s'}])
                pre = {k.lower(): v for k, v in trace.get('pre', {}).items()}
                post = {k.lower(): v for k, v in trace.get('post', {}).items()}
                native = {}
                for who in group:
                    if who in pre and who in post and 'balance' in pre[who] and 'balance' in post[who]:
                        native[who] = str(number(post[who]['balance']) - number(pre[who]['balance']))
                record['native_deltas_wei'] = native
                record['native_complete'] = len(native) == len(group)
            except Exception as exc:
                record['trace_error'] = str(exc)[:120]
                record['native_complete'] = False
                out['errors'] += 1
        latest['records'] = [record]
        latest['status'] = 'receipt_reconstructed'
        latest['missing'] = ['independent_execution', 'atomic_cash_exit', 'own_gas_estimate', 'verified_net_usd']
        seen.append(txid)
        state['seen'] = seen[-96:]
        pending.pop(0)
        state.pop('retry', None)
        history = state.setdefault('history', [])
        history.append({'tx': txid, 'block': number(block), 'repay': str(repay), 'debt': debt['address'], 'collateral': coll['address'], 'pools': [r['pool'] for r in routes[:8]], 'gas_wei': str(gas)})
        state['history'] = history[-24:]
        latest['unique_receipts'] = len(state['seen'])
        latest['pending'] = len(pending)
    except Exception as exc:
        out['errors'] += 1
        latest['status'] = 'rpc_or_decode_error'
        latest['error'] = str(exc)[:180]
        if state.get('pending') and 'evidence_tx' in latest:
            retry = state.setdefault('retry', {})
            current = state['pending'][0]
            retry[current] = retry.get(current, 0) + 1
            if retry[current] >= 3:
                state['pending'].pop(0)
                state['failed'] = (state.get('failed', []) + [current])[-24:]
                retry.pop(current, None)
    finally:
        session.close()
        latest['rpc_calls'] = calls
        latest['elapsed_sec'] = round(time.monotonic() - start, 3)
    return out
