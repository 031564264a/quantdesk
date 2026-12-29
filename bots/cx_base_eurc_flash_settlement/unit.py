import time
import requests
from Crypto.Hash import keccak
from eth_abi import decode

INTERVAL_SEC = 1800
ENABLED = True
NAME = 'cx_base_eurc_flash_settlement'
URL = 'http://127.0.0.1:8545/paper/base'
MARKET = '0x628ff693426583d9a7fb391e54366292f509d457'
COLL = '0xb682c840b5f4fc58b20769e691a6fa1305a501a2'
PEER = '0x82732709c04c243fb3d744be009748157cad7a45'
EXECUTOR = '0xb03db89c78a724f131b4e412bf32b21a1826d4e9'
SENDER = '0xfdcda644b074f656be68567ebf4100c6b3aac0de'
BORROWER = '0xbf65b64721cada18d23dfc68050dcdfe91fea897'
WETH = '0x4200000000000000000000000000000000000006'
EURC = '0x60a3e35cc302bfa44cb288bc5a4f316fdb1adb42'
MORPHO = '0xbbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb'
POOL = '0xb57bdfdb5fe848f999b45a868131a50b2ebe1755'
EXAMPLES = ['0x816dfeeffd66b3779a8e3a6d91bd4cb1f003402799c43146b4ad1253dafef896', '0xd7de60b4db2b1d96207b5290a0063588b8125fee0cd702a2fa3fca49c096d4d1']


def topic(s):
    h = keccak.new(digest_bits=256)
    h.update(s.encode())
    return '0x' + h.hexdigest()


LIQ = topic('LiquidateBorrow(address,address,uint256,address,uint256)')
TRANSFER = topic('Transfer(address,address,uint256)')
SWAP = topic('Swap(address,address,int256,int256,uint160,uint128,int24)')
FLASH = topic('FlashLoan(address,address,uint256)')
DEPOSIT = topic('Deposit(address,uint256)')
WITHDRAW = topic('Withdrawal(address,uint256)')


def addr(x):
    return '0x' + x[-40:].lower()


def unpack(log, types):
    return decode(types, bytes.fromhex(log['data'][2:]))


def liquid(log):
    if log['address'].lower() != MARKET or not log.get('topics') or log['topics'][0].lower() != LIQ:
        return None
    t = log['topics']
    if len(t) == 1:
        a, b, n, c, z = unpack(log, ['address', 'address', 'uint256', 'address', 'uint256'])
    elif len(t) == 3:
        a, b = addr(t[1]), addr(t[2])
        n, c, z = unpack(log, ['uint256', 'address', 'uint256'])
    else:
        return None
    return a.lower(), b.lower(), n, c.lower(), z


def inspect(tx, receipt, token0):
    if int(receipt['status'], 16) != 1 or tx['to'].lower() != EXECUTOR or tx['from'].lower() != SENDER or tx['input'][:10].lower() != '0x51d1ebd6':
        return None
    group = {PEER, EXECUTOR, SENDER}
    balances = {}
    transfers = []
    liqs = []
    swaps = []
    flashes = []
    wraps = []
    for log in sorted(receipt['logs'], key=lambda x: int(x['logIndex'], 16)):
        t = log.get('topics', [])
        if not t:
            continue
        k = t[0].lower()
        asset = log['address'].lower()
        idx = int(log['logIndex'], 16)
        if asset == MARKET and k == LIQ:
            row = liquid(log)
            if row and row[0] == PEER and row[3] == COLL:
                liqs.append((idx, row))
        elif k == TRANSFER and len(t) == 3 and len(log['data']) == 66:
            a, b = addr(t[1]), addr(t[2])
            n = int(log['data'], 16)
            if a in group or b in group:
                balances[asset] = balances.get(asset, 0) + n * (int(b in group) - int(a in group))
                transfers.append((idx, asset, a, b, n))
        elif asset == POOL and k == SWAP:
            x, y, _, _, _ = unpack(log, ['int256', 'int256', 'uint160', 'uint128', 'int24'])
            eur, weth = (x, y) if token0 == EURC else (y, x)
            if eur > 0 and weth < 0:
                swaps.append((idx, eur, -weth))
        elif asset == MORPHO and k == FLASH and len(t) == 3:
            flashes.append((idx, addr(t[1]), addr(t[2]), int(log['data'], 16)))
        elif asset == WETH and k in (DEPOSIT, WITHDRAW) and len(t) > 1 and addr(t[1]) in group:
            wraps.append(idx)
    if not liqs:
        return None
    loans = [r for r in transfers if r[1] == WETH and r[2] == MORPHO and r[3] in group]
    repayments = [r for r in transfers if r[1] == WETH and r[2] in group and r[3] == MORPHO]
    sold = [r for r in transfers if r[1] == EURC and r[2] in group and r[3] == POOL]
    received = [r for r in transfers if r[1] == WETH and r[2] == POOL and r[3] in group]
    paid = [r for r in transfers if r[1] == WETH and r[2] in group and r[3] == MARKET]
    external = [r for r in transfers if r[1] == WETH and r[2] in group and r[3] not in group | {MORPHO, MARKET, POOL}]
    # 12-27 返済先・借入元・プール以外から来た WETH は清算の利益にしない（保留して別に記録する）
    external_in = [r for r in transfers if r[1] == WETH and r[3] in group and r[2] not in group | {MORPHO, MARKET, POOL}]
    reasons = []
    if len(liqs) != 1 or len(swaps) != 1:
        reasons.append('multiple_or_missing_legs')
    if len(loans) != 1 or len(repayments) != 1:
        reasons.append('flash_transfer_unresolved')
    elif loans[0][4] != repayments[0][4] or not swaps or not loans[0][0] < liqs[0][0] < swaps[0][0] < repayments[0][0]:
        reasons.append('flash_order_or_amount')
    if not any(f[1] in group and f[2] == WETH and loans and f[3] == loans[0][4] for f in flashes):
        reasons.append('flash_event_unresolved')
    if not swaps or sum(r[4] for r in sold) != sum(r[1] for r in swaps) or sum(r[4] for r in received) != sum(r[2] for r in swaps):
        reasons.append('swap_transfer_mismatch')
    if sum(r[4] for r in paid) != sum(r[1][2] for r in liqs):
        reasons.append('debt_transfer_mismatch')
    if wraps or int(tx.get('value', '0x0'), 16):
        reasons.append('native_flow_unresolved')
    if external:
        reasons.append('recipient_outside_group')
    if external_in:
        reasons.append('sender_outside_group')
    residual = {a: str(v) for a, v in balances.items() if a != WETH and v != 0}
    if residual:
        reasons.append('other_asset_delta')
    if receipt.get('l1Fee') is None or receipt.get('effectiveGasPrice') is None:
        reasons.append('gas_incomplete')
    gas = None
    if 'gas_incomplete' not in reasons:
        gas = int(receipt['gasUsed'], 16) * int(receipt['effectiveGasPrice'], 16) + int(receipt['l1Fee'], 16)
    gross = balances.get(WETH, 0) - sum(r[4] for r in external_in)
    delta = gross - gas if gas is not None else None
    return {'tx': tx['hash'], 'block': int(receipt['blockNumber'], 16), 'index': int(receipt['transactionIndex'], 16), 'borrowers': [r[1][1] for r in liqs], 'reference_borrower': any(r[1][1] == BORROWER for r in liqs), 'debt_wei': str(sum(r[1][2] for r in liqs)), 'seized_ctoken_raw': str(sum(r[1][4] for r in liqs)), 'flash_wei': str(sum(r[4] for r in loans)), 'repaid_wei': str(sum(r[4] for r in repayments)), 'eurc_sold_raw': str(sum(r[1] for r in swaps)), 'weth_received_wei': str(sum(r[2] for r in swaps)), 'weth_delta_wei': str(gross), 'gas_wei': str(gas) if gas is not None else None, 'observed_net_wei': str(delta) if delta is not None else None, 'residual': residual, 'external_weth': [{'to': r[3], 'wei': str(r[4])} for r in external[:6]], 'external_weth_in': [{'from': r[2], 'wei': str(r[4])} for r in external_in[:6]], 'unresolved': reasons, 'receipt_reconciled': not reasons, 'native_trace_checked': False, 'race': 'unknown', 'sim_ok': False, 'sim_net_usd': None, 'calldata': {'selector': tx['input'][:10], 'bytes': (len(tx['input']) - 2) // 2}}


def step(state: dict) -> dict:
    deadline = time.monotonic() + 48
    errors = 0
    calls = 0
    rows = []
    failures = []
    session = requests.Session()
    session.trust_env = False
    def rpc(method, params):
        nonlocal calls
        left = deadline - time.monotonic()
        if left < 2 or calls >= 12:
            raise TimeoutError('budget')
        calls += 1
        response = session.post(URL, headers={'X-QD-Caller': NAME}, json={'jsonrpc': '2.0', 'id': calls, 'method': method, 'params': params}, timeout=(1, min(4, left - 1)), allow_redirects=False)
        response.raise_for_status()
        j = response.json()
        if j.get('error') or j.get('result') is None:
            raise ValueError(str(j.get('error', {}).get('code', 'missing_result')))
        return j['result']
    try:
        if not state.get('venue_checked'):
            t0 = addr(rpc('eth_call', [{'to': POOL, 'data': '0x0dfe1681'}, 'latest']))
            t1 = addr(rpc('eth_call', [{'to': POOL, 'data': '0xd21220a7'}, 'latest']))
            debt = addr(rpc('eth_call', [{'to': MARKET, 'data': '0x6f307dc3'}, 'latest']))
            collateral = addr(rpc('eth_call', [{'to': COLL, 'data': '0x6f307dc3'}, 'latest']))
            if {t0, t1} != {WETH, EURC} or debt != WETH or collateral != EURC:
                raise ValueError('venue_mismatch')
            state['token0'] = t0
            state['venue_checked'] = True
        seen = state.setdefault('seen', [])
        pending = state.setdefault('pending', list(EXAMPLES))
        # 12-27 保留がある回も読む（空の回だけだと 1 周ぶんずつ遅れが積もる）。遅れている回は 2 区切りまで
        if len(pending) < 16:
            head = int(rpc('eth_blockNumber', []), 16) - 8
            for _ in range(2):
                start = state.get('cursor', max(0, head - 899))
                end = min(head, start + 899)
                if start > end:
                    break
                logs = rpc('eth_getLogs', [{'address': MARKET, 'fromBlock': hex(start), 'toBlock': hex(end), 'topics': [LIQ]}])
                for log in logs:
                    row = liquid(log)
                    h = log['transactionHash'].lower()
                    if row and row[0] == PEER and row[3] == COLL and h not in seen and h not in pending:
                        pending.append(h)
                state['cursor'] = end + 1
                state['head_gap'] = head - end
                if end >= head or len(pending) >= 16:
                    break
        attempts = state.setdefault('attempts', {})
        for h in list(pending)[:2]:
            if calls > 10 or time.monotonic() + 10 >= deadline:
                break
            try:
                tx = rpc('eth_getTransactionByHash', [h])
                receipt = rpc('eth_getTransactionReceipt', [h])
                if tx['hash'].lower() != h or receipt['transactionHash'].lower() != h or tx['blockHash'] != receipt['blockHash']:
                    raise ValueError('receipt_mismatch')
                row = inspect(tx, receipt, state['token0'])
                if row:
                    rows.append(row)
                else:
                    failures.append('different_execution_path')
                pending.remove(h)
                seen.append(h)
                attempts.pop(h, None)
            except Exception as exc:
                errors += 1
                failures.append(type(exc).__name__ + ':' + str(exc)[:80])
                attempts[h] = attempts.get(h, 0) + 1
                if attempts[h] >= 3:
                    pending.remove(h)
                    state['unread_count'] = state.get('unread_count', 0) + 1
                    state['unread'] = (state.get('unread', []) + [h])[-32:]
                    attempts.pop(h, None)
        state['seen'] = seen[-128:]
        state['inspected'] = state.get('inspected', 0) + len(rows)
        state['reconciled'] = state.get('reconciled', 0) + sum(int(r['receipt_reconciled']) for r in rows)
        if rows:
            state['recent'] = (state.get('recent', []) + rows)[-4:]
    except Exception as exc:
        errors += 1
        failures.append(type(exc).__name__ + ':' + str(exc)[:80])
    finally:
        session.close()
    return {'opportunities': 0, 'est_net_usd': 0.0, 'positive': 0, 'errors': errors, 'latest': {'mode': 'receipt_forensics', 'market': MARKET, 'peer': PEER, 'observed_step': len(rows), 'inspected': state.get('inspected', 0), 'reconciled': state.get('reconciled', 0), 'unread_count': state.get('unread_count', 0), 'pending': len(state.get('pending', [])), 'head_gap': state.get('head_gap'), 'rpc_calls': calls, 'failures': failures, 'recent': state.get('recent', []), 'sim_ok': False, 'sim_net_usd': None, 'calldata': None, 'race': 'unknown'}}
