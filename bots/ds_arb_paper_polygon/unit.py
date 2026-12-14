'''ds_arb_paper_polygon — Polygon の Uniswap v3 型 循環裁定を paper で測る（読み取りのみ）。

まねる相手: notes/earners/polygon-0x36025e75.md（送信者 0x36025e75…、1 回で +200.14 ドル、
証拠 tx 0xcc430007…。u_earner_verify が receipt で plausible と確認）
手口 = Uniswap v3 の手数料違いプール間の循環裁定（買った資産を別プールで売る）。
測り方: factory からプールを引き、slot0 の実価格が手数料を超えて食い違う組だけ、
QuoterV2 の eth_call で 0.5 ドル分の往復を試算する。ガス代は QuoterV2 の gasEstimate ×
実測 gasPrice × WPOL 実価格（api.llama.fi）。送信・署名・鍵は一切しない。
'''

import time

import eth_abi
import requests
from Crypto.Hash import keccak

INTERVAL_SEC = 300
ENABLED = True

CALLER = 'ds_arb_paper_polygon'
RELAY = 'http://127.0.0.1:8545'
LANE = 'paper'
CHAIN = 'polygon'
RPC = f'{RELAY}/{LANE}/{CHAIN}'

V3_FACTORY = '0x1F98431c8aD98523631AE4a59f267346ea31F984'
QUOTER_V2 = '0x61fFE014bB0F98E479CE3692bA5Cf6fA0C50F2f2'

WETH = '0x7ceB23fD6bC0adD59E62ac25578270cFf1b9f619'
WPOL = '0x0d500B1d8E8eF31E21C99d1Db9A6444d3ADf1270'
WBTC = '0x1BFD67037B42Cf73acF2047067bd4F2C47D9BfD6'
USDC = '0x2791Bca1f2de4661ED88A30C99A7a9449Aa84174'
USDT = '0xc2132D05D31c914a87C6611C10748AEb04B58e8F'

PAIRS = [(WETH, USDC), (WETH, USDT), (WPOL, USDC), (WPOL, USDT), (WBTC, WETH), (USDC, USDT)]
FEES = [100, 500, 3000]

SIZE_USD = 0.5
BIG_SIZES = [5.0, 25.0]


def _k256(text):
    k = keccak.new(digest_bits=256)
    k.update(text.encode())
    return k.hexdigest()


def _sel(sig):
    return '0x' + _k256(sig)[:8]


SEL_GET_POOL = _sel('getPool(address,address,uint24)')
SEL_SLOT0 = _sel('slot0()')
SEL_DECIMALS = _sel('decimals()')
SEL_QUOTE_IN = _sel('quoteExactInputSingle((address,address,uint256,uint24,uint160))')
TOPIC_SWAP = '0x' + _k256('Swap(address,address,int256,int256,uint160,uint128,int24)')

SESSION = requests.Session()


def rpc(method, params, timeout=25):
    r = SESSION.post(RPC, json={'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params},
                     headers={'X-QD-Caller': CALLER}, timeout=timeout)
    j = r.json()
    if 'error' in j:
        raise RuntimeError(f'{method}: {str(j[chr(39) + chr(39)])[:0]}')
    return j.get('result')


def call(to, data):
    out = rpc('eth_call', [{'to': to, 'data': data}, 'latest'])
    if not out or out == '0x':
        raise RuntimeError('empty eth_call')
    return out


def quote(token_in, token_out, amount_in, fee):
    data = SEL_QUOTE_IN + eth_abi.encode(
        ['address', 'address', 'uint256', 'uint24', 'uint160'],
        [token_in, token_out, int(amount_in), int(fee), 0]).hex()
    out = call(QUOTER_V2, data)
    if len(out) < 2 + 64 * 4:
        raise RuntimeError('short quoter result')
    amount_out = int(out[2:66], 16)
    gas_units = int(out[2 + 64 * 3:2 + 64 * 4], 16)
    if amount_out <= 0:
        raise RuntimeError('zero quote')
    return amount_out, gas_units


def step(state):
    t0 = time.time()
    errors = 0
    try:
        latest = int(rpc('eth_blockNumber', []), 16)
        gas_wei = int(rpc('eth_gasPrice', []), 16)
    except Exception:
        return {'opportunities': 0, 'est_net_usd': 0.0, 'positive': 0, 'errors': 1,
                'race': 'unknown', 'detect_block': None, 'winner_block': None,
                'winner_tx_index': None, 'note': 'relay unreachable'}

    prices = {}
    try:
        ids = ','.join(f'polygon:{a.lower()}' for a in sorted({WPOL, USDC, USDT, WETH, WBTC}))
        j = SESSION.get(f'https://coins.llama.fi/prices/current/{ids}', timeout=20).json()
        for k, v in (j.get('coins') or {}).items():
            prices[k.split(':')[-1].lower()] = v.get('price')
    except Exception:
        errors += 1
    for stable in (USDC, USDT):
        prices.setdefault(stable.lower(), 1.0)
    native_usd = prices.get(WPOL.lower()) or 0.5
    gas_usd_per_unit = gas_wei * 1e-18 * native_usd

    dec_cache = state.setdefault('decimals', {})

    def dec(addr):
        key = addr.lower()
        if key not in dec_cache:
            try:
                dec_cache[key] = int(call(addr, SEL_DECIMALS), 16)
            except Exception:
                dec_cache[key] = 6 if key in (USDC.lower(), USDT.lower()) else 18
        return int(dec_cache[key])

    detail = []
    opps = 0
    total_net = 0.0
    positive = 0
    pools_seen = 0

    for base, quote_t in PAIRS:
        pools = []
        for fee in FEES:
            try:
                out = call(V3_FACTORY, SEL_GET_POOL + eth_abi.encode(
                    ['address', 'address', 'uint24'], [base, quote_t, fee]).hex())
                pool = '0x' + out[-40:]
                if int(pool, 16) == 0:
                    continue
                s0 = call(pool, SEL_SLOT0)
                sqrt_p = int(s0[2:66], 16)
            except Exception:
                errors += 1
                continue
            if sqrt_p <= 0:
                continue
            pools.append({'pool': pool, 'fee': fee, 'sqrt': sqrt_p})
        pools_seen += len(pools)
        if len(pools) < 2:
            continue
        d_base, d_quote = dec(base), dec(quote_t)
        for p in pools:
            p['price'] = (p['sqrt'] / 2 ** 96) ** 2 * 10 ** (d_base - d_quote)
        pools.sort(key=lambda p: p['price'])
        lo, hi = pools[0], pools[-1]
        if lo['price'] <= 0:
            continue
        edge = hi['price'] / lo['price'] - 1.0
        fee_cost = (lo['fee'] + hi['fee']) / 1e6
        if edge <= fee_cost + 0.0002:
            continue
        price_b = prices.get(quote_t.lower()) or 1.0
        amount_in = int(SIZE_USD / max(price_b, 1e-9) * 10 ** d_quote)
        if amount_in <= 0:
            continue
        opps += 1
        try:
            mid_a, g1 = quote(quote_t, base, amount_in, lo['fee'])
            out_b, g2 = quote(base, quote_t, mid_a, hi['fee'])
            gas_units = g1 + g2
            route = 'quoter'
        except Exception:
            errors += 1
            mid_a = amount_in / lo['price'] * (1 - lo['fee'] / 1e6)
            out_b = int(mid_a * hi['price'] * (1 - hi['fee'] / 1e6))
            gas_units = 260000
            route = 'slot0'
        gas_usd = gas_units * gas_usd_per_unit
        net_usd = (out_b - amount_in) / 10 ** d_quote * price_b - gas_usd
        total_net += net_usd
        if net_usd > 0:
            positive += 1
        detail.append({
            'pair': f'{base[:8]}/{quote_t[:8]}',
            'base': base, 'quote_token': quote_t,
            'buy_fee': lo['fee'], 'sell_fee': hi['fee'],
            'buy_pool': lo['pool'], 'sell_pool': hi['pool'],
            'edge_bps': round(edge * 1e4, 2),
            'size_usd': SIZE_USD,
            'gas_units': gas_units,
            'gas_usd': round(gas_usd, 6),
            'net_usd': round(net_usd, 6),
            'route': route,
            'dec_quote': d_quote,
            'price_quote': price_b,
        })

    detail.sort(key=lambda d: d['net_usd'], reverse=True)
    best = detail[0] if detail else None
    big = {}
    if best:
        for sz in BIG_SIZES:
            try:
                amt = int(sz / max(best['price_quote'], 1e-9) * 10 ** best['dec_quote'])
                mid_a, g1 = quote(best['quote_token'], best['base'], amt, best['buy_fee'])
                out_b, g2 = quote(best['base'], best['quote_token'], mid_a, best['sell_fee'])
                gas_usd = (g1 + g2) * gas_usd_per_unit
                big[f'{sz:g}'] = round((out_b - amt) / 10 ** best['dec_quote'] * best['price_quote'] - gas_usd, 6)
            except Exception:
                errors += 1

    race, winner_block, winner_tx_index = 'unknown', None, None
    if best:
        try:
            logs = rpc('eth_getLogs', [{'fromBlock': hex(latest), 'toBlock': hex(latest),
                                        'address': best['buy_pool'], 'topics': [TOPIC_SWAP]}])
            if logs:
                top_log = logs[-1]
                winner_block = int(top_log['blockNumber'], 16)
                try:
                    tx = rpc('eth_getTransactionByHash', [top_log['transactionHash']])
                    if tx and tx.get('transactionIndex'):
                        winner_tx_index = int(tx['transactionIndex'], 16)
                except Exception:
                    errors += 1
                race = 'lost'
        except Exception:
            errors += 1

    hist = state.setdefault('hist', [])
    hist.append({'ts': int(time.time()), 'block': latest, 'opps': opps,
                 'net': round(total_net, 6), 'top': (best or {}).get('net_usd')})
    state['hist'] = hist[-96:]

    return {
        'opportunities': opps,
        'est_net_usd': round(total_net, 6),
        'positive': positive,
        'errors': errors,
        'race': race,
        'detect_block': latest,
        'winner_block': winner_block,
        'winner_tx_index': winner_tx_index,
        'pools': pools_seen,
        'gas_gwei': round(gas_wei / 1e9, 2),
        'native_usd': native_usd,
        'top': detail[:3],
        'net_usd_by_size': big,
        'sec': round(time.time() - t0, 2),
    }
