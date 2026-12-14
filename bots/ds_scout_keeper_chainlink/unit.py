'''ds_scout_keeper_chainlink（scout）：Chainlink Automation の UpkeepPerformed を research レーンで読み、
LINK 報酬を受け取っている実行者（keeper）を実額で洗い出す。自己完結（json/time/requests/Crypto.Hash のみ）。
'''
import time

import requests
from Crypto.Hash import keccak

INTERVAL_SEC = 2400
ENABLED = True
RELAY = 'http://127.0.0.1:8545'
CALLER = 'ds_scout_keeper_chainlink'

CHAINS = ['arbitrum', 'base', 'optimism', 'polygon']
NATIVE_ID = {'arbitrum': 'ethereum', 'base': 'ethereum', 'optimism': 'ethereum',
             'polygon': 'polygon-ecosystem-token'}
WINDOW = 400
CHUNK = 100
MAX_RECEIPTS = 50
MAX_KEYS = 300
TIME_BUDGET = 45.0


def topic0(sig):
    k = keccak.new(digest_bits=256)
    k.update(sig.encode('utf-8'))
    return '0x' + k.hexdigest()


T_UPKEEP = topic0('UpkeepPerformed(uint256,bool,address,uint96,bytes)')


def rpc(chain, method, params, timeout=20):
    r = requests.post(
        RELAY + '/research/' + chain,
        json={'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params},
        headers={'X-QD-Caller': CALLER},
        timeout=timeout,
    )
    j = r.json()
    if 'error' in j:
        raise RuntimeError(str(j['error'])[:160])
    return j.get('result')


def prices():
    ids = 'coingecko:chainlink,coingecko:ethereum,coingecko:polygon-ecosystem-token'
    try:
        j = requests.get('https://coins.llama.fi/prices/current/' + ids, timeout=20).json()
    except Exception:
        return {}
    out = {}
    for k, v in (j.get('coins') or {}).items():
        try:
            out[k.split(':')[-1]] = float(v.get('price') or 0.0)
        except Exception:
            continue
    return out


def parse_log(chain, lg):
    '''UpkeepPerformed(id indexed, success, from indexed, payment, performData) を読む。'''
    try:
        topics = lg.get('topics') or []
        if len(topics) < 3:
            return None
        data = (lg.get('data') or '0x')[2:]
        if len(data) < 192:
            return None
        return {
            'chain': chain,
            'keeper': '0x' + topics[2][-40:].lower(),
            'registry': (lg.get('address') or '').lower(),
            'upkeep_id': int(topics[1], 16),
            'block': int(lg['blockNumber'], 16),
            'tx': lg['transactionHash'],
            'payment_raw': int(data[64:128], 16),
            'success': int(data[0:64], 16) != 0,
        }
    except Exception:
        return None


def gas_usd(chain, tx, native_px):
    r = rpc(chain, 'eth_getTransactionReceipt', [tx])
    if not r:
        return None
    gas_used = int(r.get('gasUsed') or '0x0', 16)
    gas_price = int(r.get('effectiveGasPrice') or r.get('gasPrice') or '0x0', 16)
    return gas_used * gas_price / 1e18 * native_px


def step(state):
    t0 = time.time()
    errors = 0
    px = prices()
    link_px = px.get('chainlink') or 0.0

    entries, scanned = [], {}
    for chain in CHAINS:
        if time.time() - t0 > TIME_BUDGET:
            break
        try:
            latest = int(rpc(chain, 'eth_blockNumber', []), 16)
        except Exception:
            errors += 1
            continue
        lo = max(0, latest - WINDOW)
        got = 0
        for a in range(lo, latest + 1, CHUNK):
            if time.time() - t0 > TIME_BUDGET:
                break
            b = min(a + CHUNK - 1, latest)
            try:
                logs = rpc(chain, 'eth_getLogs',
                           [{'fromBlock': hex(a), 'toBlock': hex(b), 'topics': [T_UPKEEP]}]) or []
            except Exception:
                errors += 1
                continue
            for lg in logs:
                e = parse_log(chain, lg)
                if e:
                    entries.append(e)
                    got += 1
        scanned[chain] = {'from': lo, 'to': latest, 'upkeep_logs': got}

    realized = []
    for e in entries[:MAX_RECEIPTS]:
        if time.time() - t0 > TIME_BUDGET:
            break
        native_px = px.get(NATIVE_ID.get(e['chain'], 'ethereum')) or 0.0
        try:
            g = gas_usd(e['chain'], e['tx'], native_px)
        except Exception:
            g = None
        if g is None:
            errors += 1
            continue
        reward = e['payment_raw'] / 1e18 * link_px
        realized.append({
            'chain': e['chain'], 'keeper': e['keeper'], 'registry': e['registry'],
            'block': e['block'], 'tx': e['tx'],
            'gas_usd': round(g, 6), 'profit_usd': round(reward - g, 6),
        })

    ts = int(time.time())
    hist = state.setdefault('hist', {})
    for e in realized:
        key = e['chain'] + ':' + e['keeper']
        lst = hist.setdefault(key, [])
        lst.append([ts, e['profit_usd'], e['gas_usd'], e['tx'], e['registry']])
        hist[key] = lst[-250:]
    for key in list(hist.keys()):
        hist[key] = [x for x in hist[key] if ts - x[0] <= 86400]
        if not hist[key]:
            del hist[key]
    if len(hist) > MAX_KEYS:
        keep = sorted(hist.items(), key=lambda kv: kv[1][-1][0], reverse=True)[:MAX_KEYS]
        state['hist'] = hist = dict(keep)

    blocks = {}
    for e in realized:
        blocks.setdefault((e['chain'], e['block']), set()).add(e['keeper'])

    earners = []
    for key, lst in hist.items():
        chain, keeper = key.split(':', 1)
        n = len(lst)
        profit = sum(x[1] for x in lst)
        gas_avg = sum(x[2] for x in lst) / n
        contested = any(len(v) > 1 and keeper in v for (c, b), v in blocks.items() if c == chain)
        if contested:
            race = 'yes'
        elif n >= 2:
            race = 'no'
        else:
            race = 'unknown'
        earners.append({
            'chain': chain,
            'address': keeper,
            'contract': lst[-1][4],
            'method': 'Chainlink Automation の performUpkeep を実行して LINK 報酬を受け取る keeper。'
                      '利益＝UpkeepPerformed の payment(uint96,LINK)×価格 − 実測ガス(gasUsed×effectiveGasPrice×ネイティブ価格)',
            'count_24h': n,
            'est_profit_usd_24h': round(profit, 6),
            'gas_usd_avg': round(gas_avg, 6),
            'speed_race': race,
            'evidence_tx': [x[3] for x in lst[-3:]],
        })
    earners.sort(key=lambda x: x['est_profit_usd_24h'], reverse=True)

    return {
        'opportunities': len(realized),
        'est_net_usd': round(sum(e['profit_usd'] for e in realized), 6),
        'positive': sum(1 for e in realized if e['profit_usd'] > 0),
        'errors': errors,
        'earners': earners[:10],
        'scanned': scanned,
        'link_usd': link_px,
        'event_topic': T_UPKEEP,
        'note': 'Chainlink Automation の UpkeepPerformed(topic0 は keccak で算出)を research レーンで読み、'
                'keeper(from, indexed) ごとに LINK 報酬(payment)−実測ガスを積む scout。アドレス絞り込みなし、'
                '100 ブロックずつ×直近 400 ブロック。count_24h/est_profit_usd_24h/gas_usd_avg は state.hist の 24h 実測'
                '(初回は 24h 未満＝下限)。価格の取れないトークンは数えない＝利益は下限。速さ勝負は同じブロックに'
                '別の keeper がいれば yes、2 回以上すべて単独なら no、1 回だけなら unknown。割り込みはしない。',
    }
