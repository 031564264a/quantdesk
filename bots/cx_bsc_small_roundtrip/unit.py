import time
import math
import requests
from Crypto.Hash import keccak

INTERVAL_SEC = 600
ENABLED = True
NAME = 'cx_bsc_small_roundtrip'
RPC = 'http://127.0.0.1:8545/paper/bsc'
SOURCE = '0x9f842adbf9c98c6bff81c8f3b8f79836df32f7e7'
TARGET = '0x2fba633d7b9bfe947cfa7d2d86aef05014b41024'
SELF = '0x721c2c3c94f6a5ad72673aefd150a405ce79a1d3'
SELECTOR = '0x50e003be'
WBNB = '0xbb4cdb9cbd36b01bd1cbaebf2de08d9173bc095c'
NATIVE = '0xeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee'
TRANSFER = '0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef'
EVIDENCE = (
    '0x2bcb58036015cbdbcfea043f611bff64c46f4d484eb5a53485a064d081c7eb54',
    '0xc224a9c448d0301b4e232a129d9d12feb691a8b3f23e9323727636d643f05f65',
)  # 20:20 Opus：0x006b2e0b… は from・to・selector が合わず毎回 evidence_mismatch（12 回中 errors 8）→ 外した
CAP_USD = 300.0
GAS_CAP = 1200000


def number(x):
    return int(x, 16) if isinstance(x, str) else int(x)


def digest(data):
    h = keccak.new(digest_bits=256)
    h.update(bytes.fromhex(data[2:]))
    return '0x' + h.hexdigest()


def flows(logs, owner):
    incoming = {}
    outgoing = {}
    for log in logs:
        topics = log.get('topics', [])
        if not topics or topics[0].lower() != TRANSFER:
            continue
        if len(topics) < 3:
            raise ValueError('malformed_transfer')
        sender = '0x' + topics[1][-40:].lower()
        receiver = '0x' + topics[2][-40:].lower()
        if owner not in (sender, receiver):
            continue
        if len(topics) != 3 or len(log.get('data', '')) != 66:
            raise ValueError('unsupported_asset_transfer')
        token = log['address'].lower()
        amount = number(log['data'])
        if sender == receiver or amount == 0:
            continue
        if sender == owner:
            outgoing[token] = outgoing.get(token, 0) + amount
        if receiver == owner:
            incoming[token] = incoming.get(token, 0) + amount
    return incoming, outgoing


def step(state: dict) -> dict:
    deadline = time.monotonic() + 48
    result = {'opportunities': 0, 'est_net_usd': 0.0, 'positive': 0, 'errors': 0}
    latest = {'chain': 'bsc', 'sim_ok': False, 'sim_net_usd': None, 'calldata': None, 'race': 'unknown', 'rpc_calls': 0, 'detected_at': int(time.time())}
    result['latest'] = latest
    session = requests.Session()
    session.trust_env = False
    session.headers.update({'X-QD-Caller': NAME})

    def timeout():
        remaining = deadline - time.monotonic()
        if remaining < 1:
            raise TimeoutError('step_budget')
        return min(3.5, remaining / 2)

    def rpc(method, params):
        latest['rpc_calls'] += 1
        r = session.post(RPC, json={'jsonrpc': '2.0', 'id': latest['rpc_calls'], 'method': method, 'params': params}, timeout=timeout(), allow_redirects=False)
        r.raise_for_status()
        j = r.json()
        if j.get('error'):
            e = j['error']
            raise RuntimeError(str(e.get('code')) + ' ' + str(e.get('message', 'rpc_error'))[:140])
        if j.get('result') is None:
            raise ValueError(method + '_missing')
        return j['result']

    def prices(tokens):
        assets = sorted({WBNB if t == NATIVE else t for t in tokens} | {WBNB})
        if len(assets) > 8:
            raise ValueError('too_many_assets')
        url = 'https://coins.llama.fi/prices/current/' + ','.join('bsc:' + t for t in assets)
        r = session.get(url, timeout=timeout(), allow_redirects=False)
        r.raise_for_status()
        coins = {k.lower(): v for k, v in r.json()['coins'].items()}
        out = {}
        for token in assets:
            c = coins.get('bsc:' + token)
            if not c:
                raise ValueError('missing_price_' + token)
            p = float(c['price'])
            d = int(c['decimals'])
            if not math.isfinite(p) or p <= 0 or not 0 <= d <= 36:
                raise ValueError('invalid_price')
            if abs(time.time() - int(c['timestamp'])) > 3600 or float(c.get('confidence', 0)) < 0.9:
                raise ValueError('stale_or_uncertain_price')
            out[token] = (p, d)
        if out[WBNB][1] != 18:
            raise ValueError('native_decimals')
        out[NATIVE] = out[WBNB]
        return out

    try:
        index = int(state.get('index', 0)) % len(EVIDENCE)
        state['index'] = (index + 1) % len(EVIDENCE)
        txid = EVIDENCE[index]
        latest['evidence_tx'] = txid
        tx = rpc('eth_getTransactionByHash', [txid])
        data = tx.get('input', '').lower()
        if tx.get('hash', '').lower() != txid or (tx.get('from') or '').lower() != SOURCE or (tx.get('to') or '').lower() != TARGET or not data.startswith(SELECTOR):
            # 21:20 Opus：2 件とも合わない理由が見えないので、実際の from・to・selector を残す（直すのは次の回、数字を見てから）
            raise ValueError('evidence_mismatch from=%s to=%s sel=%s' % ((tx.get('from') or '')[:10], (tx.get('to') or '')[:10], data[:10]))
        if tx.get('blockNumber') is None or len(data) > 32770:
            raise ValueError('invalid_evidence')
        value = number(tx['value'])
        latest['calldata'] = {'to': TARGET, 'from': SELF, 'selector': SELECTOR, 'bytes': (len(data) - 2) // 2, 'keccak256': digest(data), 'value_wei': str(value), 'gas_limit': GAS_CAP}
        receipt = rpc('eth_getTransactionReceipt', [txid])
        if number(receipt['status']) != 1 or receipt['transactionHash'].lower() != txid:
            raise ValueError('evidence_receipt_invalid')
        latest['evidence_block'] = number(receipt['blockNumber'])
        latest['evidence_position'] = number(receipt['transactionIndex'])
        old_in, old_out = flows(receipt['logs'], SOURCE)
        if value:
            old_out[NATIVE] = old_out.get(NATIVE, 0) + value
        if not old_in or not old_out:
            latest['reason'] = 'evidence_not_two_sided'
            return result
        block = rpc('eth_blockNumber', [])
        latest['detected_block'] = number(block)
        call = {'from': SELF, 'to': TARGET, 'data': data, 'value': hex(value), 'gas': hex(GAS_CAP)}
        result['opportunities'] = 1
        try:
            returned = rpc('eth_call', [call, block])
        except RuntimeError as exc:
            msg = str(exc).lower()
            if 'revert' in msg or 'insufficient funds' in msg or 'out of gas' in msg:
                latest['reason'] = 'eth_call_failed'
                latest['detail'] = str(exc)[:160]
                return result
            raise
        latest['sim_ok'] = True
        latest['return_bytes'] = (len(returned) - 2) // 2
        gas_price = number(rpc('eth_gasPrice', []))
        if gas_price <= 0:
            raise ValueError('invalid_gas_price')
        latest['gas_price_wei'] = str(gas_price)
        simulation = {'blockStateCalls': [{'calls': [call]}], 'traceTransfers': True, 'validation': False}
        try:
            simulated = rpc('eth_simulateV1', [simulation, block])
        except RuntimeError as exc:
            latest['reason'] = 'simulation_unavailable'
            latest['detail'] = str(exc)[:160]
            result['errors'] = 1
            return result
        item = simulated[0]['calls'][0]
        if number(item.get('status', '0x0')) != 1:
            latest['reason'] = 'simulation_failed'
            return result
        if item.get('returnData', '').lower() != returned.lower():
            latest['reason'] = 'simulation_return_mismatch'
            return result
        gas_used = number(item['gasUsed'])
        if not 21000 <= gas_used <= GAS_CAP:
            raise ValueError('invalid_gas_used')
        latest['gas_used'] = gas_used
        inc, out = flows(item['logs'], SELF)
        if value and out.get(NATIVE, 0) < value:
            latest['reason'] = 'native_trace_incomplete'
            return result
        if not inc or not out:
            latest['reason'] = 'no_two_sided_self_flow'
            return result
        tokens = set(inc) | set(out)
        if not tokens.issubset(set(old_in) | set(old_out) | {NATIVE}):
            latest['reason'] = 'unexpected_asset'
            return result
        if not set(inc).intersection(out):
            latest['reason'] = 'no_roundtrip_asset'
            return result
        quote = prices(tokens)
        def usd(token, amount):
            p, d = quote[token]
            return amount * p / (10 ** d)
        spent = sum(usd(t, a) for t, a in out.items())
        received = sum(usd(t, a) for t, a in inc.items())
        gas_usd = usd(NATIVE, gas_used * gas_price)
        net = sum(usd(t, inc.get(t, 0) - out.get(t, 0)) for t in tokens) - gas_usd
        if not all(math.isfinite(x) for x in (spent, received, gas_usd, net)):
            raise ValueError('nonfinite_valuation')
        latest.update({'spent_usd': round(spent, 8), 'received_usd': round(received, 8), 'gas_usd': round(gas_usd, 8), 'sim_net_usd': round(net, 8), 'assets': sorted(tokens), 'valuation': 'simulated_transfer_logs'})
        if spent > CAP_USD or spent <= 0:
            latest['reason'] = 'outside_small_cap'
            return result
        if any(inc.get(t, 0) < out.get(t, 0) for t in tokens):
            latest['reason'] = 'unclosed_asset_position'
            return result
        last = state.setdefault('last_counted', {})
        key = latest['calldata']['keccak256']
        if last.get(key) == block:
            latest['reason'] = 'duplicate_block'
            return result
        last[key] = block
        result['est_net_usd'] = round(net, 8)
        result['positive'] = int(net > 0)
        latest['reason'] = 'positive' if net > 0 else 'gas_exceeds_return'
        return result
    except Exception as exc:
        result['errors'] += 1
        latest['reason'] = 'measurement_error'
        latest['detail'] = (type(exc).__name__ + ': ' + str(exc))[:200]
        return result
    finally:
        session.close()
