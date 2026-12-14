"""Polygon の確認済み小口取引を paper で再現する。"""
import time
import math
import hashlib
import requests

INTERVAL_SEC = 900
ENABLED = True
NAME = 'cx_polygon_small_repeat'
URL = 'http://127.0.0.1:8545/paper/polygon'
EARNER = '0xafd2e429262bc62dbecd7f497a003944533383fc'
TARGET = '0x25a4b842cb200e9148ff5a11babf80488c8d8b07'
SENDER = '0x721c2c3c94f6a5ad72673aefd150a405ce79a1d3'
SELECTOR = '0xd9f0f7f5'
DAI = '0x8f3cf7ad23cd3cadbd9735aff958023239c6a063'
TRANSFER = '0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef'
SEEDS = [
    '0x4f95755d02548ae03cd5cb26e2116a3f6a848a3759ffe90beb79daf071ae1719',
    '0x970750fa382e7c4a8090053f495b03880f9e9b2530b0dff7ed976b28b2c6e606',
    '0xa845ccca50e11e545dd4a224ab46029061e1dca247751324bdd5ae39f331f1ba',
]
GAS_CAP = 500000


def step(state: dict) -> dict:
    deadline = time.monotonic() + 44
    out = {'opportunities': 0, 'est_net_usd': 0.0, 'positive': 0, 'errors': 0, 'sim_ok': False, 'sim_net_usd': None, 'calldata': None, 'race': 'unknown', 'rpc_calls': 0, 'status': 'starting'}
    session = requests.Session()
    session.trust_env = False

    def timeout():
        remaining = deadline - time.monotonic()
        if remaining < 2:
            raise TimeoutError('budget')
        return min(3.0, remaining / 2)

    def rpc(method, params):
        out['rpc_calls'] += 1
        response = session.post(URL, headers={'X-QD-Caller': NAME}, json={'jsonrpc': '2.0', 'id': out['rpc_calls'], 'method': method, 'params': params}, timeout=timeout(), allow_redirects=False)
        response.raise_for_status()
        body = response.json()
        if body.get('error'):
            err = body['error']
            raise ValueError(str(err.get('code')) + ':' + str(err.get('message', ''))[:100])
        if body.get('result') is None:
            raise ValueError('missing_result')
        return body['result']

    def prices():
        ids = ['polygon:' + DAI, 'coingecko:matic-network']
        response = session.get('https://coins.llama.fi/prices/current/' + ','.join(ids), timeout=timeout(), allow_redirects=False)
        response.raise_for_status()
        coins = response.json()['coins']
        values = []
        for key in ids:
            coin = coins[key]
            price = float(coin['price'])
            if not math.isfinite(price) or price <= 0 or float(coin.get('confidence', 0)) < 0.9 or abs(time.time() - int(coin['timestamp'])) > 1800:
                raise ValueError('unreliable_price')
            values.append(price)
        if not 0.95 <= values[0] <= 1.05:
            raise ValueError('dai_price_out_of_range')
        return values

    try:
        index = int(state.get('cursor', 0)) % len(SEEDS)
        state['cursor'] = (index + 1) % len(SEEDS)
        seed = SEEDS[index]
        out['source_tx'] = seed
        original = rpc('eth_getTransactionByHash', [seed])
        data = original.get('input', '').lower()
        if original.get('from', '').lower() != EARNER or (original.get('to') or '').lower() != TARGET or not data.startswith(SELECTOR) or original.get('blockNumber') is None:
            out['status'] = 'source_mismatch'
            return out
        if int(original.get('value', '0x0'), 16) != 0:
            out['status'] = 'source_requires_value'
            return out
        raw = bytes.fromhex(data[2:])
        out['calldata'] = {'to': TARGET, 'selector': SELECTOR, 'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest(), 'value': 0}
        if len(raw) > 1028 or (len(raw) - 4) % 32 or EARNER[2:] in data[10:]:
            out['status'] = 'unsupported_or_sender_bound_input'
            return out
        receipt = rpc('eth_getTransactionReceipt', [seed])
        if receipt.get('status') != '0x1' or receipt.get('blockHash') != original.get('blockHash'):
            out['status'] = 'source_receipt_invalid'
            return out
        block = rpc('eth_blockNumber', [])
        out['detected_block'] = int(block, 16)
        out['detected_at'] = int(time.time())
        gas_price = int(rpc('eth_gasPrice', []), 16)
        if gas_price <= 0:
            raise ValueError('invalid_gas_price')
        # 18:20 Opus：gasPrice を付けると送信者の残高確認で「insufficient funds」（6/6 回）。eth_call では値段を付けず、費用は gas_price で別に計算
        tx = {'from': SENDER, 'to': TARGET, 'data': data, 'value': '0x0', 'gas': hex(GAS_CAP)}
        out['opportunities'] = 1
        try:
            # 19:20 Opus（P20）：gasPrice を外しても提供元が既定の値段で残高を確かめ insufficient funds（10 回中 7 回）→ 第3引数の state override で送信者の残高を上書き（試算だけ、実送金ではない）
            result = rpc('eth_call', [tx, 'latest', {SENDER: {'balance': hex(10 ** 20)}}])  # 17:20 Opus：番号指定だと中継の遅れた提供元で「128 ブロックより古い」になる
        except ValueError as exc:
            if 'revert' in str(exc).lower():
                out['status'] = 'call_reverted'
                return out
            raise
        out['sim_ok'] = True
        out['return_bytes'] = len(bytes.fromhex(result[2:]))
        request = {'blockStateCalls': [{'stateOverrides': {SENDER: {'balance': hex(10 ** 20)}}, 'calls': [tx]}], 'traceTransfers': True, 'validation': False}  # 18:20 Opus：残高 0 の送信者でも試算できるように（実送金ではない）
        try:
            simulated = rpc('eth_simulateV1', [request, 'latest'])
        except ValueError as exc:
            out['status'] = 'asset_delta_unavailable'
            out['simulation_error'] = str(exc)[:120]
            out['errors'] += 1
            return out
        call = simulated[0]['calls'][0]
        if int(call.get('status', '0x0'), 16) != 1 or call.get('returnData', '').lower() != result.lower():
            out['status'] = 'simulation_mismatch'
            out['sim_ok'] = False
            return out
        gas_used = int(call['gasUsed'], 16)
        if gas_used <= 0 or gas_used > GAS_CAP:
            raise ValueError('invalid_gas_used')
        out['gas_used'] = gas_used
        gain = 0
        for event in call['logs']:
            topics = [x.lower() for x in event.get('topics', [])]
            if not topics or topics[0] != TRANSFER:
                continue
            if len(topics) < 3:
                out['status'] = 'ambiguous_transfer'
                return out
            src = '0x' + topics[1][-40:]
            dst = '0x' + topics[2][-40:]
            if SENDER not in (src, dst):
                continue
            if len(topics) != 3 or event['address'].lower() != DAI or src == SENDER:
                out['status'] = 'unpriced_or_outgoing_transfer'
                return out
            amount = event.get('data', '')
            if len(amount) != 66:
                out['status'] = 'ambiguous_amount'
                return out
            gain += int(amount, 16)
        if gain <= 0:
            out['status'] = 'no_dai_received'
            return out
        dai_usd, native_usd = prices()
        gross = gain / 10**18 * dai_usd
        fee = GAS_CAP * gas_price / 10**18 * native_usd
        out['gross_usd'] = round(gross, 8)
        out['gas_cap_usd'] = round(fee, 8)
        if gross > 10:
            out['status'] = 'outside_small_edge_range'
            return out
        net = round(gross - fee, 8)
        out['sim_net_usd'] = net
        fingerprint = out['calldata']['sha256']
        seen = state.setdefault('seen', {})
        if fingerprint in seen:
            out['status'] = 'duplicate_simulation'
            return out
        seen[fingerprint] = out['detected_block']
        out['est_net_usd'] = net
        out['positive'] = int(net > 0)
        out['status'] = 'paper_estimate_only'
        return out
    except Exception as exc:
        out['errors'] += 1
        out['status'] = 'error'
        out['error'] = type(exc).__name__ + ':' + str(exc)[:120]
        return out
    finally:
        session.close()
