'''ds_scout_bundler_profit（scout）：ERC-4337 バンドラーの純益を測る。

bot-tx-forensics 型の手順（1 本ずつ分解）で、EntryPoint の UserOperationEvent
（actualGasCost）と tx の実測ガス代（gasUsed × effectiveGasPrice）を突き合わせ、
バンドラー（beneficiary）が本当に利益を出しているアドレスを探す。
自己完結。RPC は中継の research レーンだけ、外部は api.llama.fi（ETH 価格）だけ。
'''
import time

import requests
from Crypto.Hash import keccak
try:
    from eth_abi import decode as abi_decode
except Exception:  # noqa: BLE001
    from eth_abi import decode_abi as abi_decode

INTERVAL_SEC = 1800
ENABLED = True

UNIT = 'ds_scout_bundler_profit'
RELAY = 'http://127.0.0.1:8545'
HEADERS = {'X-QD-Caller': UNIT, 'Content-Type': 'application/json'}

ENTRYPOINTS = (
    '0x5ff137d4b0fdcd49dca30c7cf57e578a026d2789',  # v0.6
    '0x0000000071727de22e5e9d8baf0edac6f37da032',  # v0.7
    '0x4337084d9e255ff0702461cf8895ce9e3b5ff108',  # v0.8
)
ENTRYPOINT_SET = set(ENTRYPOINTS)

# (chain, 最大ブロック数, 最初のチャンク)
CHAINS = (
    ('ethereum', 60, 20),
    ('base', 300, 100),
    ('optimism', 300, 100),
    ('arbitrum', 1200, 400),
)
BLOCK_SECS = {'ethereum': 12.0, 'base': 2.0, 'optimism': 2.0, 'arbitrum': 0.26}

TX_CAP_PER_CHAIN = 20
TARGET_TXS = 40
TIME_BUDGET_SEC = 45


def _keccak_hex(text):
    k = keccak.new(digest_bits=256)
    k.update(text.encode())
    return k.hexdigest()


TOPIC = '0x' + _keccak_hex('UserOperationEvent(bytes32,address,address,uint256,bool,uint256,uint256)')
HANDLE_SELECTORS = {
    '0x' + _keccak_hex('handleOps((address,uint256,bytes,bytes,uint256,uint256,uint256,uint256,uint256,bytes,bytes)[],address)')[:8],
    '0x' + _keccak_hex('handleOps((address,uint256,bytes,bytes,bytes32,uint256,bytes32,bytes,bytes)[],address)')[:8],
}


def _rpc(chain, method, params):
    payload = {'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params}
    r = requests.post(f'{RELAY}/research/{chain}', json=payload, headers=HEADERS, timeout=20)
    j = r.json()
    if 'error' in j:
        raise RuntimeError(str(j.get('error'))[:160])
    return j.get('result')


def _get_logs(chain, addrs, frm, to):
    payload = {
        'jsonrpc': '2.0', 'id': 1, 'method': 'eth_getLogs',
        'params': [{'address': list(addrs), 'topics': [TOPIC],
                    'fromBlock': hex(frm), 'toBlock': hex(to)}],
    }
    r = requests.post(f'{RELAY}/research/{chain}', json=payload, headers=HEADERS, timeout=20)
    j = r.json()
    if 'error' in j:
        raise RuntimeError(str(j.get('error'))[:160])
    return j.get('result') or []


def _fetch_eth_price():
    try:
        r = requests.get('https://coins.llama.fi/prices/current/coingecko:ethereum', timeout=15)
        for v in (r.json().get('coins') or {}).values():
            if v.get('price'):
                return float(v['price'])
    except Exception:  # noqa: BLE001
        pass
    return None


def _collect(chain, latest, max_blocks, chunk0, started):
    events = []
    seen = set()
    scanned = 0
    to_block = latest
    oldest = latest
    chunk = chunk0
    iters = 0
    while scanned < max_blocks and len(seen) < TARGET_TXS and iters < 15:
        if time.time() - started > 30:
            break
        if to_block < 1:
            break
        iters += 1
        c = min(chunk, to_block)
        frm = to_block - c + 1
        try:
            logs = _get_logs(chain, ENTRYPOINTS, frm, to_block)
        except Exception:  # noqa: BLE001
            if chunk > 1:
                chunk = max(1, chunk // 2)
                continue
            logs = []
            for a in ENTRYPOINTS:
                try:
                    logs += _get_logs(chain, (a,), frm, to_block)
                except Exception:  # noqa: BLE001
                    pass
        for lg in logs:
            events.append(lg)
            th = lg.get('transactionHash')
            if th:
                seen.add(th)
        scanned += c
        oldest = frm
        to_block = frm - 1
    return events, scanned, oldest


def _block_ts(chain, num):
    b = _rpc(chain, 'eth_getBlockByNumber', [hex(num), False])
    if b and b.get('timestamp'):
        return int(b['timestamp'], 16)
    return None


def _window_seconds(chain, oldest, latest, span):
    try:
        t1 = _block_ts(chain, latest)
        t0 = _block_ts(chain, oldest)
        if t1 and t0 and t1 > t0:
            return float(t1 - t0)
    except Exception:  # noqa: BLE001
        pass
    return max(span * BLOCK_SECS.get(chain, 2.0), 1.0)


def _sample(items, cap):
    n = len(items)
    if n <= cap:
        return list(items)
    return [items[(i * n) // cap] for i in range(cap)]


def _beneficiary(tx):
    inp = (tx.get('input') or '').lower()
    if inp[:10] in HANDLE_SELECTORS and len(inp) >= 138:
        word = inp[74:138]
        addr = '0x' + word[-40:]
        try:
            if int(addr, 16) != 0:
                return addr
        except Exception:  # noqa: BLE001
            pass
    return (tx.get('from') or '').lower()


def _event_cost_wei(receipt):
    total = 0
    ep = None
    for lg in receipt.get('logs') or []:
        addr = (lg.get('address') or '').lower()
        if addr not in ENTRYPOINT_SET:
            continue
        topics = lg.get('topics') or []
        if not topics or (topics[0] or '').lower() != TOPIC:
            continue
        try:
            vals = abi_decode(['uint256', 'bool', 'uint256', 'uint256'],
                              bytes.fromhex((lg.get('data') or '0x')[2:]))
            total += int(vals[2])
            ep = addr
        except Exception:  # noqa: BLE001
            continue
    return total, ep


def step(state):
    started = time.time()
    errors = 0
    opportunities = 0
    positive = 0
    net_usd_sum = 0.0

    price = _fetch_eth_price()
    if price is None:
        errors += 1

    earners = []
    info = {'eth_price_usd': price, 'chains': {}}

    for chain, max_blocks, chunk0 in CHAINS:
        if time.time() - started > TIME_BUDGET_SEC:
            break
        try:
            latest = int(_rpc(chain, 'eth_blockNumber', []), 16)
        except Exception:  # noqa: BLE001
            errors += 1
            info['chains'][chain] = {'error': 'eth_blockNumber'}
            continue

        events, span, oldest = _collect(chain, latest, max_blocks, chunk0, started)
        if not events:
            info['chains'][chain] = {'latest_block': latest, 'span_blocks': span, 'events': 0}
            continue

        window_sec = _window_seconds(chain, oldest, latest, max(span, 1))
        tx_hashes = list(dict.fromkeys(lg.get('transactionHash') for lg in events if lg.get('transactionHash')))
        total_txs = len(tx_hashes)
        sample = _sample(tx_hashes, TX_CAP_PER_CHAIN)

        local = {}
        processed = 0
        chain_pos = 0
        chain_net = 0.0
        for txh in sample:
            if time.time() - started > TIME_BUDGET_SEC + 8:
                break
            try:
                rec = _rpc(chain, 'eth_getTransactionReceipt', [txh])
                tx = _rpc(chain, 'eth_getTransactionByHash', [txh])
            except Exception:  # noqa: BLE001
                errors += 1
                continue
            if not rec or not tx:
                continue
            try:
                if int(rec.get('status', '0x1'), 16) == 0:
                    continue
            except Exception:  # noqa: BLE001
                pass
            revenue, ep = _event_cost_wei(rec)
            if revenue <= 0:
                continue
            try:
                gas_used = int(rec.get('gasUsed', '0x0'), 16)
                gas_price = int(rec.get('effectiveGasPrice') or tx.get('gasPrice') or '0x0', 16)
            except Exception:  # noqa: BLE001
                errors += 1
                continue
            cost_wei = gas_used * gas_price
            net_wei = revenue - cost_wei
            net_usd = net_wei / 1e18 * (price or 0.0)
            gas_usd = cost_wei / 1e18 * (price or 0.0)

            processed += 1
            opportunities += 1
            chain_net += net_usd
            if net_wei > 0:
                positive += 1
                chain_pos += 1
                net_usd_sum += net_usd

            bundler = _beneficiary(tx)
            e = local.setdefault(bundler, {'count': 0, 'net_wei': 0, 'gas_usd_sum': 0.0,
                                           'txs': [], 'ep': ep})
            e['count'] += 1
            e['net_wei'] += net_wei
            e['gas_usd_sum'] += gas_usd
            e['txs'].append((net_wei, txh))
            if ep:
                e['ep'] = ep

        scale = 0.0
        if processed > 0 and window_sec > 0:
            scale = (total_txs / float(processed)) * (86400.0 / window_sec)

        for addr, e in local.items():
            if not addr:
                continue
            est_profit = e['net_wei'] / 1e18 * (price or 0.0) * scale
            if est_profit <= 0:
                continue
            txs = [h for _, h in sorted(e['txs'], key=lambda x: x[0], reverse=True)[:3]]
            earners.append({
                'chain': chain,
                'address': addr,
                'contract': e.get('ep') or '',
                'method': 'ERC-4337 handleOps（バンドラー報酬 actualGasCost − tx 実測ガス代）',
                'count_24h': round(e['count'] * scale, 1),
                'est_profit_usd_24h': round(est_profit, 4),
                'gas_usd_avg': round(e['gas_usd_sum'] / max(e['count'], 1), 6),
                'speed_race': 'unknown',
                'evidence_tx': txs,
            })

        info['chains'][chain] = {
            'latest_block': latest,
            'span_blocks': span,
            'window_sec': round(window_sec, 1),
            'txs_in_window': total_txs,
            'sampled': len(sample),
            'processed': processed,
            'positive': chain_pos,
            'net_usd_observed': round(chain_net, 4),
            'scale_to_24h': round(scale, 3),
        }

    earners.sort(key=lambda x: x['est_profit_usd_24h'], reverse=True)
    earners = earners[:10]
    info['earners_positive'] = len(earners)
    if not earners:
        info['status'] = 'no_positive_bundler_in_window'
    return {
        'opportunities': opportunities,
        'est_net_usd': round(net_usd_sum, 6),
        'positive': positive,
        'errors': errors,
        'earners': earners,
        'latest': info,
    }
