'''ds_scout_l2_liq_aave: Aave v3 の清算（L2: Arbitrum / Base / Optimism）を research レーンで読み、
利益を受け取っている liquidator を洗い出す調査単位（scout）。自己完結。

返す earners は notes/earners/ の根拠になる（作り手のプログラムが自動で書く）。
粗利は 担保評価額 - 返済額（llama.fi の価格）、ガスは実 receipt。
価格が取れない清算は粗利計算から外す（でっち上げない）。
'''
import time

import requests

INTERVAL_SEC = 1200
ENABLED = True

RELAY = 'http://127.0.0.1:8545'
LANE = 'research'
CALLER = 'ds_scout_l2_liq_aave'
HEADERS = {'X-QD-Caller': CALLER}

# Aave V3 LiquidationCall(address,address,address,uint256,uint256,address,bool)
LIQ_TOPIC = '0xe413a321e8681d831f4dbccbca790d2952b56f977908e45be37335533e005286'

MARKETS = {
    'arbitrum': {'pools': ['0x794a61358d6845594f94dc1db02a252b5b4814ad'], 'block_time': 0.26},
    'base': {'pools': ['0xa238dd80c259a72e81d7e4664a9801593f98d1c5'], 'block_time': 2.0},
    'optimism': {'pools': ['0x794a61358d6845594f94dc1db02a252b5b4814ad'], 'block_time': 2.0},
}

SCAN_BLOCKS = 18000
CHUNK = 3000
MAX_COINS = 120
MAX_RECEIPTS = 60
MAX_LOGS_PER_CHAIN = 400
LLAMA = 'https://coins.llama.fi'


def rpc(chain, method, params):
    r = requests.post(f'{RELAY}/{LANE}/{chain}',
                      json={'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params},
                      headers=HEADERS, timeout=25)
    j = r.json()
    if 'error' in j:
        raise RuntimeError(str(j['error'])[:200])
    return j['result']


def to_int(x):
    try:
        return int(x, 16) if isinstance(x, str) else int(x)
    except Exception:
        return 0


def word_uint(hexdata, i):
    s = hexdata[i * 64:(i + 1) * 64]
    return int(s, 16) if s else 0


def word_addr(hexdata, i):
    s = hexdata[i * 64:(i + 1) * 64]
    return '0x' + s[-40:].lower()


def fetch_prices(coins):
    if not coins:
        return {}
    try:
        r = requests.get(LLAMA + '/prices/current/' + ','.join(coins[:MAX_COINS]), timeout=20)
        return r.json().get('coins', {}) or {}
    except Exception:
        return {}


def eth_usd():
    p = fetch_prices(['coingecko:ethereum'])
    return float(p.get('coingecko:ethereum', {}).get('price', 0.0) or 0.0)


def scan_chain(chain, conf):
    pools = conf['pools']
    block_time = conf['block_time']
    head = to_int(rpc(chain, 'eth_blockNumber', []))
    start = max(0, head - SCAN_BLOCKS)
    logs = []
    for pool in pools:
        fb = start
        while fb <= head and len(logs) < MAX_LOGS_PER_CHAIN:
            tb = min(fb + CHUNK - 1, head)
            try:
                part = rpc(chain, 'eth_getLogs', [{
                    'fromBlock': hex(fb), 'toBlock': hex(tb),
                    'address': pool, 'topics': [LIQ_TOPIC]}])
                if part:
                    logs.extend(part)
            except Exception:
                pass
            fb = tb + 1
    window_s = max(1.0, SCAN_BLOCKS * block_time)
    scale = 86400.0 / window_s

    decoded = []
    coin_keys = set()
    for lg in logs:
        try:
            raw = lg['data']
            data = raw[2:] if raw.startswith('0x') else raw
            topics = lg['topics']
            d = {
                'coll': ('0x' + topics[1][-40:]).lower(),
                'debt': ('0x' + topics[2][-40:]).lower(),
                'user': ('0x' + topics[3][-40:]).lower(),
                'debt_amt': word_uint(data, 0),
                'coll_amt': word_uint(data, 1),
                'liquidator': word_addr(data, 2),
                'tx': lg.get('transactionHash'),
            }
            decoded.append(d)
            coin_keys.add(chain + ':' + d['coll'])
            coin_keys.add(chain + ':' + d['debt'])
        except Exception:
            continue

    price = fetch_prices(sorted(coin_keys))
    agg = {}
    for d in decoded:
        a = agg.setdefault(d['liquidator'], {'count': 0, 'gross': 0.0, 'priced': 0, 'txs': []})
        a['count'] += 1
        cp = price.get(chain + ':' + d['coll'])
        dp = price.get(chain + ':' + d['debt'])
        if cp and dp and cp.get('price') and dp.get('price'):
            cdec = int(cp.get('decimals', 18))
            ddec = int(dp.get('decimals', 18))
            coll_usd = d['coll_amt'] / (10 ** cdec) * float(cp['price'])
            debt_usd = d['debt_amt'] / (10 ** ddec) * float(dp['price'])
            a['gross'] += coll_usd - debt_usd
            a['priced'] += 1
        if d['tx'] and len(a['txs']) < 3:
            a['txs'].append(d['tx'])

    user_l = {}
    for d in decoded:
        user_l.setdefault(d['user'], set()).add(d['liquidator'])
    race_users = sum(1 for v in user_l.values() if len(v) >= 2)

    out = []
    for liquidator, a in agg.items():
        out.append({
            'chain': chain,
            'pool': pools[0],
            'address': liquidator,
            'count': a['count'],
            'gross': a['gross'],
            'priced': a['priced'],
            'txs': a['txs'],
            'scale': scale,
            'race_users': race_users,
        })
    return out, len(decoded)


def step(state):
    t0 = time.time()
    errors = 0
    eth_p = eth_usd()
    chain_earners = []
    decoded_total = 0
    scanned = {}
    for chain, conf in MARKETS.items():
        try:
            part, ndec = scan_chain(chain, conf)
            chain_earners.extend(part)
            decoded_total += ndec
            scanned[chain] = ndec
        except Exception:
            errors += 1

    budget = MAX_RECEIPTS
    for e in chain_earners:
        gas_total = 0.0
        gas_n = 0
        for tx in e['txs']:
            if budget <= 0:
                break
            budget -= 1
            try:
                rc = rpc(e['chain'], 'eth_getTransactionReceipt', [tx])
                if rc:
                    gas_used = to_int(rc.get('gasUsed', '0x0'))
                    eff = rc.get('effectiveGasPrice')
                    eff = to_int(eff) if eff is not None else to_int(rc.get('gasPrice', '0x0'))
                    gas_total += (gas_used * eff / 1e18) * eth_p
                    gas_n += 1
            except Exception:
                pass
        e['gas_usd_avg'] = (gas_total / gas_n) if gas_n else 0.0
        e['gas_n'] = gas_n

    earners = []
    for e in chain_earners:
        priced = e['priced']
        net_raw = e['gross'] - (e['gas_usd_avg'] * priced if e['gas_n'] else 0.0)
        est_24 = net_raw * e['scale']
        earners.append({
            'chain': e['chain'],
            'address': e['address'],
            'contract': e['pool'],
            'method': 'liquidationCall',
            'count_24h': int(round(e['count'] * e['scale'])),
            'est_profit_usd_24h': round(est_24, 2),
            'gas_usd_avg': round(e['gas_usd_avg'], 4),
            'speed_race': 'yes' if e['race_users'] >= 1 else 'unknown',
            'evidence_tx': e['txs'][:3],
        })
    earners.sort(key=lambda x: x['est_profit_usd_24h'], reverse=True)
    top = earners[:10]

    positive = sum(1 for e in top if e['est_profit_usd_24h'] > 0)
    est_net = round(sum(e['est_profit_usd_24h'] for e in top), 2)
    priced_total = sum(e['priced'] for e in chain_earners)
    coverage = round(priced_total / decoded_total, 3) if decoded_total else 0.0

    return {
        'opportunities': decoded_total,
        'est_net_usd': est_net,
        'positive': positive,
        'errors': errors,
        'eth_usd': round(eth_p, 2),
        'scanned': scanned,
        'price_coverage': coverage,
        'elapsed_sec': round(time.time() - t0, 1),
        'earners': top,
    }
