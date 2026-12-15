import time
import math
import requests
from Crypto.Hash import keccak

INTERVAL_SEC = 900
ENABLED = True
NAME = 'cx_bsc_c_token_venue_scout'
RPC = 'http://127.0.0.1:8545/paper/bsc'
TOKEN = '0xc1712b695b8db171207735beea4f9896f03a7777'
WBNB = '0xbb4cdb9cbd36b01bd1cbaebf2de08d9173bc095c'
USDT = '0x55d398326f99059ff775485246999027b3197955'
OWN = '0x721c2c3c94f6a5ad72673aefd150a405ce79a1d3'
ZERO = '0x' + '0' * 40


def digest(s):
    h = keccak.new(digest_bits=256)
    h.update(s.encode())
    return '0x' + h.hexdigest()


SWAP = digest('Swap(address,uint256,uint256,uint256,uint256,address)')
TRANSFER = digest('Transfer(address,address,uint256)')


def address(s):
    return isinstance(s, str) and len(s) == 42 and s.startswith('0x') and all(c in '0123456789abcdef' for c in s[2:])


def number(x):
    v = float(x)
    if not math.isfinite(v) or v <= 0:
        raise ValueError('invalid_number')
    return v


def step(state: dict) -> dict:
    end = time.monotonic() + 43
    errors = []
    calls = 0
    latest = {'mode': 'confirmed_receipt_scout', 'token': TOKEN, 'venues': [], 'observed_earners': [], 'sim_ok': False, 'sim_net_usd': None, 'calldata': None, 'race': 'unknown', 'sim_status': 'no_executable_route'}
    result = {'opportunities': 0, 'est_net_usd': 0.0, 'positive': 0, 'errors': 0, 'latest': latest}

    def budget():
        left = end - time.monotonic()
        if left < 3:
            raise TimeoutError('step_budget')
        return min(3.0, left / 2)

    def get(url):
        r = requests.get(url, timeout=budget(), allow_redirects=False)
        r.raise_for_status()
        return r.json()

    def rpc(method, params):
        nonlocal calls
        if calls >= 28:
            raise TimeoutError('rpc_budget')
        calls += 1
        r = requests.post(RPC, headers={'X-QD-Caller': NAME}, json={'jsonrpc': '2.0', 'id': calls, 'method': method, 'params': params}, timeout=budget(), allow_redirects=False)
        r.raise_for_status()
        j = r.json()
        if 'error' in j or j.get('result') is None:
            raise ValueError(method + '_failed')
        return j['result']

    def read(to, data, block):
        return rpc('eth_call', [{'from': OWN, 'to': to, 'data': data}, block])

    def finish():
        latest['rpc_calls'] = calls
        latest['error_samples'] = errors[:4]
        result['errors'] = len(errors)
        return result

    try:
        pairs = get('https://api.dexscreener.com/token-pairs/v1/bsc/' + TOKEN)
        if not isinstance(pairs, list):
            raise ValueError('pair_response')
        choices = []
        for p in pairs:
            try:
                if p.get('chainId') != 'bsc':
                    continue
                a = p['baseToken']['address'].lower()
                b = p['quoteToken']['address'].lower()
                pool = p['pairAddress'].lower()
                dex = str(p.get('dexId') or '')
                labels = [str(x).lower() for x in (p.get('labels') or [])]
                if a != TOKEN or b != WBNB or not address(pool) or not dex:
                    continue
                if any(x in labels for x in ('v3', 'v4', 'stable')):
                    continue
                liquidity = number(p['liquidity']['usd'])
                if liquidity < 1000:
                    continue
                choices.append((liquidity, dex, pool))
            except (KeyError, TypeError, ValueError, AttributeError):
                continue
        selected = []
        seen_dex = set()
        for liq, dex, pool in sorted(choices, reverse=True):
            if dex in seen_dex or any(x[2] == pool for x in selected):
                continue
            selected.append((liq, dex, pool))
            seen_dex.add(dex)
            if len(selected) == 3:
                break
        latest['candidate_venues'] = len(selected)
        if len(selected) < 2:
            latest['status'] = 'insufficient_distinct_dexes'
            state.pop('gap', None)
            return finish()
        head = int(rpc('eth_blockNumber', []), 16)
        height = max(0, head - 5)
        block = hex(height)
        now = int(time.time())
        latest.update({'block': height, 'detected_at': now, 'buffer_blocks': 5})
        decimals = int(read(TOKEN, '0x313ce567', block), 16)
        if not 0 <= decimals <= 36:
            raise ValueError('token_decimals')
        venues = []
        for liq, dex, pool in selected:
            try:
                t0 = '0x' + read(pool, '0x0dfe1681', block)[-40:].lower()
                t1 = '0x' + read(pool, '0xd21220a7', block)[-40:].lower()
                if {t0, t1} != {TOKEN, WBNB}:
                    continue
                raw = read(pool, '0x0902f1ac', block)
                if len(raw) != 194:
                    continue
                x, y = int(raw[2:66], 16), int(raw[66:130], 16)
                if t0 != TOKEN:
                    x, y = y, x
                if min(x, y) <= 0:
                    continue
                price = number((y / 10**18) / (x / 10**decimals))
                venues.append({'dex': dex, 'pool': pool, 'price_wbnb': price, 'liquidity_usd': round(liq, 2), 'token0': t0})
            except TimeoutError:
                raise
            except Exception as exc:
                errors.append('pool_' + dex[:24] + '_' + type(exc).__name__)
        latest['venues'] = venues
        if len(venues) < 2:
            latest['status'] = 'insufficient_v2_reserves'
            state.pop('gap', None)
            return finish()
        venues.sort(key=lambda v: v['price_wbnb'])
        cheap, rich = venues[0], venues[-1]
        spread = rich['price_wbnb'] / cheap['price_wbnb'] - 1
        key = cheap['pool'] + ':' + rich['pool']
        previous = state.get('gap', {})
        continuous = previous.get('key') == key and 0 <= now - previous.get('last', 0) <= INTERVAL_SEC * 2 and height > previous.get('block', -1)
        since = previous.get('since', now) if continuous else now
        latest.update({'cheap': cheap['pool'], 'expensive': rich['pool'], 'spread_pct': round(spread * 100, 5), 'route': 'WBNB -> TOKEN -> WBNB', 'bridge': 'not_required', 'transferability': 'unverified', 'route_seconds': None, 'gap_duration_sec': 0, 'status': 'below_threshold'})
        if spread < 0.02:
            state.pop('gap', None)
            return finish()
        state['gap'] = {'key': key, 'since': since, 'last': now, 'block': height}
        latest['gap_duration_sec'] = now - since
        latest['status'] = 'spread_observed'
        prices = get('https://coins.llama.fi/prices/current/bsc:' + WBNB)
        quote = prices['coins']['bsc:' + WBNB]
        if abs(now - int(quote['timestamp'])) > 1800 or float(quote.get('confidence', 0)) < 0.8:
            raise ValueError('stale_wbnb_price')
        usd = number(quote['price'])
        latest['wbnb_usd'] = usd
        last = int(state.get('last_scanned', height - 64))
        start = max(0, height - 63, last + 1)
        if start > height:
            latest['status'] = 'already_scanned'
            return finish()
        pools = {cheap['pool']: cheap, rich['pool']: rich}
        logs = rpc('eth_getLogs', [{'fromBlock': hex(start), 'toBlock': block, 'address': list(pools), 'topics': [SWAP]}])
        latest['scan_from'] = start
        latest['scan_to'] = height
        latest['swap_logs'] = len(logs)
        grouped = {}
        for log in logs:
            if log.get('removed') or log.get('address', '').lower() not in pools:
                continue
            grouped.setdefault(log['transactionHash'], []).append(log)
        hits = []
        for txh, rows in grouped.items():
            if len(rows) != 2 or len({a['address'].lower() for a in rows}) != 2:
                continue
            rows.sort(key=lambda a: int(a['logIndex'], 16))
            legs = []
            for row in rows:
                pool = row['address'].lower()
                data = row['data'][2:]
                if len(data) != 256:
                    break
                i0, i1, o0, o1 = [int(data[i:i+64], 16) for i in range(0, 256, 64)]
                if pools[pool]['token0'] == TOKEN:
                    ti, wi, to, wo = i0, i1, o0, o1
                else:
                    ti, wi, to, wo = i1, i0, o1, o0
                legs.append((ti, wi, to, wo, pool))
            if len(legs) != 2:
                continue
            a, b = legs
            if not (a[1] > 0 and a[2] > 0 and a[0] == a[3] == 0 and b[0] > 0 and b[3] > 0 and b[1] == b[2] == 0):
                continue
            if a[2] != b[0] or not 1 <= a[1] / 1e18 * usd <= 300:
                continue
            hits.append((txh, a, b, rows[0]))
        latest['historical_cycles'] = len(hits)
        latest['unchecked_cycles'] = max(0, len(hits) - 4)
        for txh, a, b, row in hits[-4:]:
            if calls + 2 > 28 or end - time.monotonic() < 7:
                latest['status'] = 'partial_scan'
                break
            try:
                tx = rpc('eth_getTransactionByHash', [txh])
                receipt = rpc('eth_getTransactionReceipt', [txh])
                sender = tx['from'].lower()
                target = (tx.get('to') or '').lower()
                if not address(sender) or not address(target) or sender in (ZERO, OWN):
                    continue
                if int(receipt['status'], 16) != 1 or int(tx.get('value', '0x0'), 16) != 0:
                    continue
                if receipt['blockHash'] != row['blockHash'] or tx['blockHash'] != row['blockHash']:
                    continue
                if len(tx.get('input', '')) < 10:
                    continue
                delta = {}
                outgoing = 0
                incoming = 0
                invalid = False
                for log in receipt['logs']:
                    topics = log.get('topics', [])
                    if not topics or topics[0].lower() != TRANSFER:
                        continue
                    if len(topics) < 3:
                        invalid = True
                        break
                    src = '0x' + topics[1][-40:].lower()
                    dst = '0x' + topics[2][-40:].lower()
                    if sender not in (src, dst):
                        continue
                    if len(topics) != 3 or len(log['data']) != 66:
                        invalid = True
                        break
                    asset = log['address'].lower()
                    amount = int(log['data'], 16)
                    if asset not in (WBNB, TOKEN) or src == ZERO or dst == ZERO:
                        invalid = True
                        break
                    delta[asset] = delta.get(asset, 0) + amount * (int(dst == sender) - int(src == sender))
                    if asset == WBNB:
                        outgoing += amount * int(src == sender)
                        incoming += amount * int(dst == sender)
                if invalid or delta.get(TOKEN, 0) != 0 or outgoing != a[1] or incoming != b[3]:
                    continue
                gas = int(receipt['gasUsed'], 16) * int(receipt['effectiveGasPrice'], 16)
                net = (delta.get(WBNB, 0) - gas) / 1e18 * usd
                if net <= 0:
                    continue
                sample = {'tx': txh, 'sender': sender, 'to': target, 'selector': tx['input'][:10], 'block': int(receipt['blockNumber'], 16), 'index': int(receipt['transactionIndex'], 16), 'buy_pool': a[4], 'sell_pool': b[4], 'size_usd': round(outgoing / 1e18 * usd, 6), 'gas_usd': round(gas / 1e18 * usd, 8), 'observed_net_usd': round(net, 8), 'race': 'unknown', 'verification': 'erc20_receipt_only'}
                latest['observed_earners'].append(sample)
            except TimeoutError:
                raise
            except Exception as exc:
                errors.append('receipt_' + type(exc).__name__)
        if latest['status'] != 'partial_scan' and not errors:
            state['last_scanned'] = height
        latest['observed_positive'] = len(latest['observed_earners'])
        latest['sim_status'] = 'scout_only_no_verified_own_route'
    except Exception as exc:
        errors.append(type(exc).__name__ + '_' + str(exc)[:100])
        latest['status'] = 'incomplete'
    return finish()
