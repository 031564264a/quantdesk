import time
import requests
from eth_abi import encode, decode
from Crypto.Hash import keccak

INTERVAL_SEC = 600
ENABLED = True
NAME = 'cx_base_moonwell_repeat_window'
URL = 'http://127.0.0.1:8545/paper/base'
MARKET = '0x628ff693426583d9a7fb391e54366292f509d457'
COLL = '0xb682c840b5f4fc58b20769e691a6fa1305a501a2'
ASSET = '0x60a3e35cc302bfa44cb288bc5a4f316fdb1adb42'
WETH = '0x4200000000000000000000000000000000000006'
PEER = '0x82732709c04c243fb3d744be009748157cad7a45'
EXECUTOR = '0xb03db89c78a724f131b4e412bf32b21a1826d4e9'
POOL = '0xb57bdfdb5fe848f999b45a868131a50b2ebe1755'
MORPHO = '0xbbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb'
USER = '0xbf65b64721cada18d23dfc68050dcdfe91fea897'
EXAMPLES = [('0xd7de60b4db2b1d96207b5290a0063588b8125fee0cd702a2fa3fca49c096d4d1', 72817733, 216724185875519, 335843, 231036598399817), ('0xf1e8adc0505542a9054d8a9bd8a1217147bc8b3b63d9f165818092a049b8f349', 73153937, 204257902599743, 307181, 218066966867656)]


def digest(s):
    return keccak.new(digest_bits=256, data=s.encode()).hexdigest()


def calldata(sig, types=(), args=()):
    return '0x' + digest(sig)[:8] + encode(list(types), list(args)).hex()


def raw(s):
    return bytes.fromhex(s[2:])


LIQ = '0x' + digest('LiquidateBorrow(address,address,uint256,address,uint256)')
SWAP = '0x' + digest('Swap(address,address,int256,int256,uint160,uint128,int24)')
FLASH = '0x' + digest('FlashLoan(address,address,uint256)')


def parse_liq(log):
    if log['address'].lower() != MARKET or log['topics'][0].lower() != LIQ:
        return None
    topics = log['topics'][1:]
    if len(topics) == 0:
        who, user, amount, collateral, seized = decode(['address', 'address', 'uint256', 'address', 'uint256'], raw(log['data']))
    elif len(topics) == 2:
        who, user = ['0x' + t[-40:].lower() for t in topics]
        amount, collateral, seized = decode(['uint256', 'address', 'uint256'], raw(log['data']))
    else:
        return None
    return who.lower(), user.lower(), amount, collateral.lower(), seized


def step(state: dict) -> dict:
    stop = time.monotonic() + 48
    result = {'opportunities': 0, 'est_net_usd': 0.0, 'positive': 0, 'errors': 0}
    latest = {'mode': 'scout', 'sim_ok': False, 'sim_net_usd': None, 'calldata': None, 'race': 'unknown', 'events': [], 'windows': []}
    result['latest'] = latest
    calls = 0
    session = requests.Session()
    session.trust_env = False

    def rpc(method, params):
        nonlocal calls
        left = stop - time.monotonic()
        if left < 1 or calls >= 24:
            raise TimeoutError('rpc_budget')
        calls += 1
        response = session.post(URL, headers={'X-QD-Caller': NAME}, json={'jsonrpc': '2.0', 'id': calls, 'method': method, 'params': params}, timeout=min(3.0, left / 2), allow_redirects=False)
        response.raise_for_status()
        body = response.json()
        if 'error' in body:
            raise ValueError('rpc_' + str(body['error'].get('code', 'unknown')))
        if body.get('result') is None:
            raise ValueError('missing_result')
        return body['result']

    def read(address, sig, outputs, block, types=(), args=()):
        data = calldata(sig, types, args)
        return decode(outputs, raw(rpc('eth_call', [{'to': address, 'data': data}, block])))

    def fault(exc):
        result['errors'] += 1
        latest.setdefault('failures', []).append(str(exc)[:100])

    try:
        head = int(rpc('eth_blockNumber', []), 16)
        block = hex(head)
        now = int(time.time())
        latest.update(block=head, observed_at=now)
        if 'controller' not in state:
            controller = read(MARKET, 'comptroller()', ['address'], block)[0].lower()
            debt = read(MARKET, 'underlying()', ['address'], block)[0].lower()
            asset = read(COLL, 'underlying()', ['address'], block)[0].lower()
            other = read(COLL, 'comptroller()', ['address'], block)[0].lower()
            t0 = read(POOL, 'token0()', ['address'], block)[0].lower()
            t1 = read(POOL, 'token1()', ['address'], block)[0].lower()
            if debt != WETH or asset != ASSET or controller != other or {t0, t1} != {ASSET, WETH}:
                raise ValueError('market_or_route_mismatch')
            decimals = read(ASSET, 'decimals()', ['uint8'], block)[0]
            wd = read(WETH, 'decimals()', ['uint8'], block)[0]
            if wd != 18 or decimals > 36:
                raise ValueError('decimals_mismatch')
            state.update(controller=controller, token0=t0, asset_decimals=decimals)
        controller = state['controller']
        latest.update(controller=controller, asset_decimals=state['asset_decimals'])
        checked = state.setdefault('checked', {})
        users = state.setdefault('users', {USER: {'last_liq': 73153937}})
        for txhash, height, expected, sold, received in EXAMPLES:
            if txhash in checked:
                continue
            try:
                receipt = rpc('eth_getTransactionReceipt', [txhash])
                tx = rpc('eth_getTransactionByHash', [txhash])
                if int(receipt['status'], 16) != 1 or int(receipt['blockNumber'], 16) != height or tx['to'].lower() != EXECUTOR or tx['input'][:10].lower() != '0x51d1ebd6':
                    raise ValueError('example_identity_mismatch')
                found = False
                route = False
                flash = False
                for log in receipt['logs']:
                    if not log.get('topics'):
                        continue
                    item = parse_liq(log)
                    if item and item[:4] == (PEER, USER, expected, COLL):
                        found = True
                    if log['address'].lower() == MORPHO and log['topics'][0].lower() == FLASH:
                        flash = True
                    if log['address'].lower() == POOL and log['topics'][0].lower() == SWAP:
                        a, b = decode(['int256', 'int256'], raw(log['data'])[:64])
                        x, y = (a, b) if state['token0'] == ASSET else (b, a)
                        if x == sold and y == -received:
                            route = True
                if not found or not route or not flash:
                    raise ValueError('example_logs_mismatch')
                checked[txhash] = {'block': height, 'repay': str(expected), 'sold': str(sold), 'received': str(received), 'spread_wei': str(received - expected), 'gas_used': int(receipt['gasUsed'], 16), 'gas_price': int(receipt['effectiveGasPrice'], 16), 'l1_fee': receipt.get('l1Fee')}
            except Exception as exc:
                fault(exc)
            break
        latest['verified_examples'] = len(checked)
        if not checked:
            latest['status'] = 'awaiting_receipt_verification'
            return result
        start = state.get('cursor', max(0, head - 600)) + 1
        end = min(head, start + 999)
        if start <= end:
            try:
                logs = rpc('eth_getLogs', [{'address': MARKET, 'topics': [LIQ], 'fromBlock': hex(start), 'toBlock': hex(end)}])
                for log in sorted(logs, key=lambda x: (int(x['blockNumber'], 16), int(x['logIndex'], 16))):
                    if log.get('removed'):
                        continue
                    item = parse_liq(log)
                    if not item:
                        continue
                    who, user, amount, collateral, seized = item
                    if collateral != COLL:
                        continue
                    height = int(log['blockNumber'], 16)
                    if user not in users and (who != PEER or len(users) >= 12):
                        continue
                    previous = users.get(user, {})
                    first = previous.get('first_block')
                    event = {'user': user, 'liquidator': who, 'block': height, 'tx_index': int(log['transactionIndex'], 16), 'tx': log['transactionHash'], 'repay': str(amount), 'seized': str(seized), 'race': 'unknown'}
                    if first is not None and first < height:
                        event.update(race='lost_race', detected_block=first, lead_blocks=height - first)
                        state['lost_race'] = state.get('lost_race', 0) + 1
                        latest['race'] = 'lost_race'
                    if previous.get('last_liq', height) < height:
                        event['repeat_blocks'] = height - previous['last_liq']
                    latest['events'].append(event)
                    users[user] = {'last_liq': height, 'last_repay': str(amount)}
                state['cursor'] = end
            except Exception as exc:
                fault(exc)
        latest['scan_lag_blocks'] = head - state.get('cursor', start - 1)
        keys = list(users)
        offset = state.get('offset', 0) % len(keys)
        for i in range(min(3, len(keys))):
            if calls > 20 or time.monotonic() > stop - 5:
                break
            user = keys[(offset + i) % len(keys)]
            row = users[user]
            try:
                sig = 'getAccountLiquidity(address)'
                error, liquidity, shortfall = read(controller, sig, ['uint256'] * 3, block, ['address'], [user])
                if error:
                    raise ValueError('controller_error_' + str(error))
                record = {'user': user, 'shortfall': str(shortfall), 'liquidity': str(liquidity), 'last_liq': row.get('last_liq')}
                latest['windows'].append(record)
                if not shortfall:
                    row.pop('first_block', None)
                    row.pop('first_time', None)
                    continue
                e, _, debt, _ = read(MARKET, 'getAccountSnapshot(address)', ['uint256'] * 4, block, ['address'], [user])
                ce, quantity, _, rate = read(COLL, 'getAccountSnapshot(address)', ['uint256'] * 4, block, ['address'], [user])
                if e or ce:
                    raise ValueError('snapshot_error')
                record.update(debt_wei=str(debt), collateral_raw=str(quantity * rate // 10**18))
                if not debt or not quantity:
                    row.pop('first_block', None)
                    row.pop('first_time', None)
                    continue
                if 'first_block' not in row:
                    row.update(first_block=head, first_time=now)
                    state['window_count'] = state.get('window_count', 0) + 1
                elapsed = max(0, now - row['first_time'])
                record.update(detected_block=row['first_block'], detected_at=row['first_time'], elapsed_sec=elapsed, observed_again_after_300s=elapsed >= 300, status='model_only')
                latest['calldata'] = {'function': sig, 'selector': calldata(sig, ['address'], [user])[:10], 'borrower': user, 'purpose': 'health_read_only'}
            except Exception as exc:
                fault(exc)
        state['offset'] = (offset + 3) % len(keys)
        latest.update(watching=len(users), window_count=state.get('window_count', 0), lost_race=state.get('lost_race', 0), status='observation_only')
    except Exception as exc:
        fault(exc)
    finally:
        latest['rpc_calls'] = calls
        session.close()
    return result
