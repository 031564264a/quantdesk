'''ds_arb_paper_polygon: Polygon の DEX 間価格差を paper で測る。
手口は notes/earners の DEX 間アービトラージ（同一 tx で複数スワップ、例 linea-0xffffc97b）の移植。
QuickSwap と SushiSwap の pair.getReserves を中継 paper レーンで読み、同じ (base, quote) の価格を比べ、
0.5 ドルの往復での gross・手数料・ガス・純益を出す。送信・署名・鍵は一切しない。'''
import requests

INTERVAL_SEC = 600
ENABLED = True
RELAY = 'http://127.0.0.1:8545/paper/polygon'
CALLER = 'ds_arb_paper_polygon'
HEAD = {'X-QD-Caller': CALLER}

USDC = '0x2791bca1f2de4661ed88a30c99a7a9449aa84174'
USDT = '0xc2132d05d31c914a87c6611c10748aeb04b58e8f'
WMATIC = '0x0d500b1d8e8ef31e21c99d1db9a6444d3adf1270'
WETH = '0x7ceb23fd6bc0add59e62ac25578270cff1b9f619'

DEC = {USDC: 6, USDT: 6, WMATIC: 18, WETH: 18}

FACTORIES = {
    'quickswap': '0x5757371414417b8c6caad45baef941abc7d3ab32',
    'sushiswap': '0xc35dadb65012ec5796536bd9864ed8773abc74c4',
}

MARKETS = [(USDC, WMATIC), (USDC, WETH), (USDT, WMATIC)]

TRADE_USD = 0.5
DEX_FEE = 0.003
GAS_UNITS = 160000
GAP_MIN_PCT = 0.10


def rpc(method, params):
    r = requests.post(RELAY, json={'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params},
                      headers=HEAD, timeout=20)
    j = r.json()
    if 'error' in j:
        raise RuntimeError(str(j['error']))
    return j['result']


def _hex32(addr):
    return '0' * 24 + addr[2:].lower()


def get_pair(factory, a, b):
    data = '0xe6a43905' + _hex32(a) + _hex32(b)
    res = rpc('eth_call', [{'to': factory, 'data': data}, 'latest'])
    if not res or res == '0x':
        return None
    addr = '0x' + res[-40:]
    if int(addr, 16) == 0:
        return None
    return addr


def token0(pair, st):
    cache = st.setdefault('t0', {})
    if pair not in cache:
        res = rpc('eth_call', [{'to': pair, 'data': '0x0dfe1681'}, 'latest'])
        cache[pair] = ('0x' + res[-40:]).lower()
    return cache[pair]


def reserves(pair):
    res = rpc('eth_call', [{'to': pair, 'data': '0x0902f1ac'}, 'latest'])
    h = res[2:]
    return int(h[0:64], 16), int(h[64:128], 16)


def price_quote_in_base(base, quote, pair, st):
    t0 = token0(pair, st)
    r0, r1 = reserves(pair)
    if r0 == 0 or r1 == 0:
        return None
    if t0 == base:
        rb, rq = r0, r1
    elif t0 == quote:
        rb, rq = r1, r0
    else:
        return None
    base_amt = rb / (10 ** DEC[base])
    quote_amt = rq / (10 ** DEC[quote])
    if quote_amt == 0:
        return None
    return base_amt / quote_amt


def matic_usd():
    r = requests.get('https://api.dexscreener.com/latest/dex/tokens/' + WMATIC, timeout=15)
    pairs = (r.json() or {}).get('pairs') or []
    best = None
    for p in pairs:
        try:
            v = float(p.get('priceUsd') or 0)
            liq = float((p.get('liquidity') or {}).get('usd') or 0)
        except (TypeError, ValueError):
            continue
        if v > 0 and (best is None or liq > best[1]):
            best = (v, liq)
    return best[0] if best else None


def step(state):
    errors = 0
    opps = []
    pools_seen = 0
    npx = matic_usd()
    gwei = None
    g_usd = None
    if npx is None:
        errors += 1
    else:
        try:
            g = int(rpc('eth_gasPrice', []), 16)
            gwei = g / 1e9
            g_usd = GAS_UNITS * g * 1e-18 * npx
        except Exception:
            errors += 1
            g_usd = None
    for base, quote in MARKETS:
        prices = {}
        for dex, fac in FACTORIES.items():
            try:
                pair = get_pair(fac, base, quote)
                if not pair:
                    continue
                p = price_quote_in_base(base, quote, pair, state)
                if p is not None:
                    prices[dex] = p
                    pools_seen += 1
            except Exception:
                errors += 1
        if len(prices) < 2:
            continue
        lo = min(prices, key=lambda k: prices[k])
        hi = max(prices, key=lambda k: prices[k])
        buy, sell = prices[lo], prices[hi]
        if buy <= 0:
            continue
        gap_pct = (sell - buy) / buy * 100.0
        if gap_pct < GAP_MIN_PCT:
            continue
        gross = TRADE_USD * gap_pct / 100.0
        fees = TRADE_USD * DEX_FEE * 2.0
        if g_usd is None:
            errors += 1
            continue
        net = gross - fees - g_usd
        opps.append({
            'pair': base[:6] + '..' + quote[:6],
            'buy_dex': lo,
            'sell_dex': hi,
            'buy_price': round(buy, 6),
            'sell_price': round(sell, 6),
            'gap_pct': round(gap_pct, 4),
            'gross_usd': round(gross, 6),
            'fees_usd': round(fees, 6),
            'gas_usd': round(g_usd, 6),
            'net_usd': round(net, 6),
        })
    net_sum = round(sum(o['net_usd'] for o in opps), 6)
    pos = sum(1 for o in opps if o['net_usd'] > 0)
    return {
        'opportunities': len(opps),
        'est_net_usd': net_sum,
        'positive': pos,
        'errors': errors,
        'pools_seen': pools_seen,
        'matic_usd': None if npx is None else round(npx, 6),
        'gas_gwei': None if gwei is None else round(gwei, 6),
        'trade_usd': TRADE_USD,
        'gap_min_pct': GAP_MIN_PCT,
        'opps': opps[:5],
    }
