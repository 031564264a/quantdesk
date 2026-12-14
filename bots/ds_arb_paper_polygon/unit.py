'''ds_arb_paper_polygon（fix）：Polygon の V2 DEX（QuickSwap/SushiSwap）間で
同一通貨ペアの価格差を読み、$0.50 取引の gross / fees / gas / net を機会ごとに出す paper 単位。
送信・署名・鍵・ファイル操作はしない。中継 paper レーンの eth_call だけを使う。
根拠：notes/earners/ethereum-0xb03fb581.md（multi-hop DEX swap の稼ぎ手）を Polygon の V2 fork に移植。'''
import requests

INTERVAL_SEC = 300
ENABLED = True

RELAY = 'http://127.0.0.1:8545'
CHAIN = 'polygon'
CALLER = 'ds_arb_paper_polygon'

TRADE_USD = 0.5
FEE_PER_LEG = 0.003
GAS_UNITS = 250000
GAP_MIN = 0.0002

SEL_GETPAIR = '0xe6a43905'
SEL_RESERVES = '0x0902f1ac'

TOKENS = {
    'WMATIC': ('0x0d500b1d8e8ef31e21c99d1db9a6444d3adf1270', 18),
    'WETH': ('0x7ceb23fd6c0ad59e62ac25578270cff1b9f619', 18),
    'USDC': ('0x2791bca1f2de4661ed88a30c99a7a9449aa84174', 6),
    'USDT': ('0xc2132d05d31c914a87c6611c10748aeb04b58e8f', 6),
}
DEXES = {
    'quickswap': '0x5757371414417b8c6caad45baef941abc7d3ab32',
    'sushiswap': '0xc35dadb65012ec5796536bd9864ed8773abc74c4',
}
PAIRS = [('WETH', 'USDC'), ('WETH', 'USDT'), ('WMATIC', 'USDC'), ('WMATIC', 'USDT')]


def _rpc(method, params):
    r = requests.post(
        RELAY + '/paper/' + CHAIN,
        json={'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params},
        headers={'X-QD-Caller': CALLER},
        timeout=20,
    )
    j = r.json()
    if 'result' not in j:
        raise RuntimeError(str(j.get('error'))[:140])
    return j['result']


def _call(to, data):
    return _rpc('eth_call', [{'to': to, 'data': data}, 'latest'])


def _addr_arg(a):
    return a[2:].lower().rjust(64, '0')


def _word(res, i):
    if not res:
        return 0
    b = res[2:]
    seg = b[i * 64:(i + 1) * 64]
    if len(seg) < 64:
        return 0
    return int(seg, 16)


def _get_pair(factory, ta, tb):
    res = _call(factory, SEL_GETPAIR + _addr_arg(ta) + _addr_arg(tb))
    if not res or res == '0x' or len(res) < 66:
        return None
    w = res[2:66]
    if int(w, 16) == 0:
        return None
    return '0x' + w[-40:].lower()


def _price_usd(pair, a_addr, a_dec, b_addr, b_dec):
    res = _call(pair, SEL_RESERVES)
    r0, r1 = _word(res, 0), _word(res, 1)
    if r0 == 0 or r1 == 0:
        return None
    if int(a_addr, 16) < int(b_addr, 16):
        ra, rb = r0, r1
    else:
        ra, rb = r1, r0
    ha = ra / (10 ** a_dec)
    hb = rb / (10 ** b_dec)
    if ha == 0:
        return None
    return hb / ha


def step(state):
    errors = 0
    opps = []
    pools_seen = 0
    pol_usd = None
    try:
        gas_wei = int(_rpc('eth_gasPrice', []), 16)
    except Exception:
        gas_wei = 30 * 10 ** 9
        errors += 1
    try:
        detect_block = int(_rpc('eth_blockNumber', []), 16)
    except Exception:
        detect_block = None
        errors += 1

    prices = {}
    for dex, factory in DEXES.items():
        prices[dex] = {}
        for vol, stab in PAIRS:
            va, vd = TOKENS[vol]
            sa, sd = TOKENS[stab]
            try:
                pair = _get_pair(factory, va, sa)
                if not pair:
                    continue
                pr = _price_usd(pair, va, vd, sa, sd)
                if pr is None or pr <= 0:
                    continue
                prices[dex][(vol, stab)] = pr
                pools_seen += 1
                if vol == 'WMATIC' and pol_usd is None:
                    pol_usd = pr
            except Exception:
                errors += 1

    if pol_usd is None:
        pol_usd = 0.4
    gas_usd = GAS_UNITS * gas_wei * pol_usd / 1e18
    fees = TRADE_USD * FEE_PER_LEG * 2.0

    for vol, stab in PAIRS:
        got = {}
        for dex in DEXES:
            p = prices[dex].get((vol, stab))
            if p:
                got[dex] = p
        if len(got) < 2:
            continue
        low_dex = min(got, key=got.get)
        high_dex = max(got, key=got.get)
        p_low, p_high = got[low_dex], got[high_dex]
        if p_low <= 0:
            continue
        gap = (p_high - p_low) / p_low
        if gap < GAP_MIN:
            continue
        gross = TRADE_USD * gap
        net = gross - fees - gas_usd
        opps.append({
            'pair': vol + '/' + stab,
            'buy_dex': low_dex,
            'sell_dex': high_dex,
            'buy_price': round(p_low, 4),
            'sell_price': round(p_high, 4),
            'gap_pct': round(gap * 100, 4),
            'gross_usd': round(gross, 6),
            'fees_usd': round(fees, 6),
            'gas_usd': round(gas_usd, 6),
            'net_usd': round(net, 6),
            'race': 'unknown',
            'detect_block': detect_block,
            'winner_block': None,
        })

    opps.sort(key=lambda o: o['net_usd'], reverse=True)
    total_net = round(sum(o['net_usd'] for o in opps), 6)
    positive = sum(1 for o in opps if o['net_usd'] > 0)
    return {
        'errors': errors,
        'opportunities': len(opps),
        'est_net_usd': total_net,
        'positive': positive,
        'pools_seen': pools_seen,
        'pol_usd': round(pol_usd, 4),
        'gas_gwei': round(gas_wei / 1e9, 4),
        'gas_usd_per_arb': round(gas_usd, 6),
        'trade_usd': TRADE_USD,
        'opps': opps,
    }
