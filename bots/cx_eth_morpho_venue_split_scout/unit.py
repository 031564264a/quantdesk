import time
import requests
from eth_abi import encode, decode
from Crypto.Hash import keccak

INTERVAL_SEC = 900
ENABLED = True
NAME = 'cx_eth_morpho_venue_split_scout'
URL = 'http://127.0.0.1:8545/research/ethereum'
MORPHO = '0xbbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb'
PEER = '0xd73690f46181a145973e262c2e28703df900bbe1'
WETH = '0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2'
CASH = {WETH, '0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48', '0xdac17f958d2ee523a2206206994597c13d831ec7', '0x6b175474e89094c44da98b954eedeac495271d0f'}


def digest(s):
    return '0x' + keccak.new(digest_bits=256, data=s.encode()).hexdigest()


LIQ = digest('Liquidate(bytes32,address,address,uint256,uint256,uint256,uint256,uint256)')
SWAP2 = digest('Swap(address,uint256,uint256,uint256,uint256,address)')
SWAP3 = digest('Swap(address,address,int256,int256,uint160,uint128,int24)')
TRANSFER = digest('Transfer(address,address,uint256)')


def addr(v):
    return '0x' + v[-40:].lower()


def raw(v):
    return bytes.fromhex(v[2:])


def step(state: dict) -> dict:
    deadline = time.monotonic() + 48
    session = requests.Session()
    session.headers.update({'X-QD-Caller': NAME})
    calls = 0
    errors = 0
    latest = {'sim_ok': False, 'sim_net_usd': None, 'calldata': None, 'mode': 'scout', 'race': 'unknown', 'verified': 0}
    result = {'opportunities': 0, 'est_net_usd': 0.0, 'positive': 0, 'errors': 0, 'latest': latest}

    def rpc(method, params):
        nonlocal calls
        remaining = deadline - time.monotonic()
        if remaining < 1.5 or calls >= 32:
            raise TimeoutError('budget')
        calls += 1
        response = session.post(URL, json={'jsonrpc': '2.0', 'id': calls, 'method': method, 'params': params}, timeout=min(4.0, remaining / 2))
        response.raise_for_status()
        body = response.json()
        if 'error' in body:
            raise ValueError(str(body['error'].get('code', 'rpc_error')))
        if body.get('result') is None:
            raise ValueError('missing_result')
        return body['result']

    def read(target, sig, types, values, outputs, block):
        data = digest(sig)[:10] + encode(types, values).hex()
        return decode(outputs, raw(rpc('eth_call', [{'to': target, 'data': data}, hex(block)])))

    def pool_tokens(pool, block):
        cache = state.setdefault('pools', {})
        if pool not in cache:
            a = read(pool, 'token0()', [], [], ['address'], block)[0].lower()
            b = read(pool, 'token1()', [], [], ['address'], block)[0].lower()
            if a == b:
                raise ValueError('invalid_pair')
            cache[pool] = [a, b]
            if len(cache) > 96:
                cache.pop(next(iter(cache)))
        return cache[pool]

    def inspect(event):
        txid = event['transactionHash']
        block = int(event['blockNumber'], 16)
        receipt = rpc('eth_getTransactionReceipt', [txid])
        tx = rpc('eth_getTransactionByHash', [txid])
        if int(receipt['status'], 16) != 1 or receipt['blockHash'] != event['blockHash'] or tx['blockHash'] != event['blockHash']:
            raise ValueError('receipt_mismatch')
        topics = event['topics']
        if len(topics) != 4 or addr(topics[2]) != PEER:
            raise ValueError('caller_mismatch')
        market_id = topics[1]
        borrower = addr(topics[3])
        repaid, shares, seized, bad_assets, bad_shares = decode(['uint256'] * 5, raw(event['data']))
        params = read(MORPHO, 'idToMarketParams(bytes32)', ['bytes32'], [raw(market_id)], ['address', 'address', 'address', 'address', 'uint256'], block)
        debt, coll, oracle, irm, lltv = params
        debt, coll = debt.lower(), coll.lower()
        item = {'tx': txid, 'block': block, 'index': int(receipt['transactionIndex'], 16), 'market_id': market_id, 'borrower': borrower, 'collateral': coll, 'debt': debt, 'repaid_raw': str(repaid), 'repaid_shares': str(shares), 'seized_raw': str(seized), 'bad_debt_raw': str(bad_assets), 'lltv_raw': str(lltv), 'to': tx.get('to'), 'selector': tx.get('input', '')[:10], 'sender': tx['from'].lower(), 'gas_wei': str(int(receipt['gasUsed'], 16) * int(receipt['effectiveGasPrice'], 16)), 'swaps': [], 'peer_delta_raw': {}, 'health_before': None, 'race': 'unknown'}
        try:
            position = read(MORPHO, 'position(bytes32,address)', ['bytes32', 'address'], [raw(market_id), borrower], ['uint256', 'uint128', 'uint128'], block - 1)
            market = read(MORPHO, 'market(bytes32)', ['bytes32'], [raw(market_id)], ['uint128'] * 6, block - 1)
            price = read(oracle, 'price()', [], [], ['uint256'], block - 1)[0]
            borrow = (position[1] * (market[2] + 1) + market[3] + 999999) // (market[3] + 1000000)
            if borrow and price:
                item['health_before'] = round(((position[2] * price // 10**36) * lltv // 10**18) / borrow, 8)
                item['borrow_before_raw'] = str(borrow)
                item['collateral_before_raw'] = str(position[2])
                item['health_source'] = 'previous_block_stored_totals'
        except (ValueError, requests.RequestException, TimeoutError):
            item['health_missing'] = True
        deltas = {}
        swap_logs = []
        for log in receipt['logs']:
            t = log.get('topics', [])
            if not t:
                continue
            token = log['address'].lower()
            if t[0].lower() == TRANSFER and len(t) == 3 and len(log['data']) == 66:
                amount = int(log['data'], 16)
                difference = (int(addr(t[2]) == PEER) - int(addr(t[1]) == PEER)) * amount
                if difference:
                    deltas[token] = deltas.get(token, 0) + difference
            if t[0].lower() in (SWAP2, SWAP3):
                swap_logs.append(log)
        item['peer_delta_raw'] = {k: str(v) for k, v in deltas.items() if v}
        item['swap_count'] = len(swap_logs)
        item['route_complete'] = len(swap_logs) <= 5
        for log in swap_logs[:5]:
            pool = log['address'].lower()
            a, b = pool_tokens(pool, block)
            if log['topics'][0].lower() == SWAP3:
                x, y, sqrt_price, liquidity, tick = decode(['int256', 'int256', 'uint160', 'uint128', 'int24'], raw(log['data']))
                kind = 'v3'
            else:
                ai, bi, ao, bo = decode(['uint256'] * 4, raw(log['data']))
                x, y = ai - ao, bi - bo
                kind = 'v2'
            if x * y >= 0:
                item['route_complete'] = False
                continue
            tin, tout, amount_in, amount_out = (a, b, x, -y) if x > 0 else (b, a, y, -x)
            item['swaps'].append({'pool': pool, 'kind': kind, 'in': tin, 'out': tout, 'in_raw': str(amount_in), 'out_raw': str(amount_out), 'index': int(log['logIndex'], 16)})
        return item

    try:
        head = int(rpc('eth_blockNumber', []), 16) - 12
        latest['head'] = head
        queue = state.setdefault('pending', [])
        seen = state.setdefault('seen', [])
        history = state.setdefault('history', [])
        if len(queue) < 4:
            start = max(0, int(state.get('cursor', head - 719)))
            if start <= head:
                end = min(head, start + int(state.get('span', 720)) - 1)
                try:
                    logs = rpc('eth_getLogs', [{'address': MORPHO, 'fromBlock': hex(start), 'toBlock': hex(end), 'topics': [LIQ, None, '0x' + PEER[2:].rjust(64, '0')]}])
                except ValueError:
                    state['span'] = max(32, int(state.get('span', 720)) // 2)
                    raise
                existing = {x['transactionHash'] + ':' + x['logIndex'] for x in queue}
                for event in logs:
                    uid = event['transactionHash'] + ':' + event['logIndex']
                    if not event.get('removed') and uid not in existing and uid not in seen:
                        queue.append(event)
                        existing.add(uid)
                state['cursor'] = end + 1
                state['span'] = min(720, int(state.get('span', 720)) + 32)
                latest['scan'] = [start, end]
        findings = []
        paired = set()
        for _ in range(min(2, len(queue))):
            if calls > 19 or time.monotonic() > deadline - 12:
                break
            event = queue[0]
            uid = event['transactionHash'] + ':' + event['logIndex']
            try:
                item = inspect(event)
            except TimeoutError:
                break
            except Exception as exc:
                errors += 1
                latest['inspect_error'] = str(exc)[:100]
                event['attempts'] = event.get('attempts', 0) + 1
                queue.pop(0)
                if event['attempts'] < 3:
                    queue.append(event)
                else:
                    state['unread'] = (state.get('unread', []) + [uid])[-24:]
                continue
            queue.pop(0)
            seen.append(uid)
            latest['evidence'] = item
            latest['calldata'] = {'observed_to': item['to'], 'observed_selector': item['selector'], 'own_entry': None}
            # 12-27 今回の分は売り側にも買い側にもする（過去の売り×今回の買いも組む。順番で結果が変わらない）
            for sold, bought in [(item, other) for other in history + [item]] + [(other, item) for other in history]:
                if abs(sold['block'] - bought['block']) > 720 or not bought['route_complete'] or not sold['route_complete']:
                    continue
                for sell in sold['swaps']:
                    if sell['in'] != sold['collateral'] or sell['out'] not in CASH:
                        continue
                    for buy in bought['swaps']:
                        if buy['pool'] == sell['pool'] or buy['in'] != sell['out'] or buy['out'] != sell['in']:
                            continue
                        key = (sold['tx'], sell['index'], bought['tx'], buy['index'])
                        n = int(sell['out_raw']) * int(buy['out_raw'])
                        d = int(sell['in_raw']) * int(buy['in_raw'])
                        if key not in paired and d and n > d:
                            paired.add(key)
                            findings.append({'token': sell['in'], 'cash': sell['out'], 'buy_pool': buy['pool'], 'sell_pool': sell['pool'], 'buy_tx': bought['tx'], 'sell_tx': sold['tx'], 'gap_bps_observed': (n - d) * 10000 // d, 'block_distance': abs(sold['block'] - bought['block']), 'same_tx': sold['tx'] == bought['tx'], 'status': 'observed_only'})
            history.append(item)
        state['history'] = history[-32:]
        state['seen'] = seen[-128:]
        latest['pending'] = len(queue)
        latest['observed_liquidations'] = len(state['history'])
        latest['venue_candidates'] = findings[:6]
        latest['candidate_count'] = len(findings)
        latest['reason'] = 'needs_independent_replay' if findings else 'no_confirmed_split'
    except Exception as exc:
        errors += 1
        latest['reason'] = 'rpc_or_decode_error'
        latest['error'] = str(exc)[:120]
    finally:
        session.close()
    latest['rpc_calls'] = calls
    result['errors'] = errors
    return result
