'''ds_scout_liq_morpho_newchains: まだ見ていないチェーンで Morpho Blue の清算者を探す scout。

中継 research レーンで Morpho Blue（全チェーン同一アドレス）の Liquidate を topic0（keccak で自前計算）だけで絞り、
清算を呼び出した caller の receipt 内 ERC20 受取−支払（実 Transfer）×llama 実価格 − 実測ガス
（gasUsed×effectiveGasPrice×ETH 実価格）で 1 件の純益を出す。中継の / が返す chains に実在するチェーンだけを
1 回 4 つずつ回す（名前違いのエラーを出さない）。値の取れないトークンが絡む tx は数えない（利益は下限寄り）。
同じ tx は 2 度数えない。割り込み・脆弱性の悪用はしない。自己完結。
'''
from collections import defaultdict

import requests
from Crypto.Hash import keccak

INTERVAL_SEC = 900
ENABLED = True

RELAY = 'http://127.0.0.1:8545'
CALLER = 'ds_scout_liq_morpho_newchains'
HEAD = {'X-QD-Caller': CALLER, 'Content-Type': 'application/json'}
MORPHO = '0xbbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb'

CANDIDATES = ['unichain', 'katana', 'worldchain', 'soneium', 'ink', 'linea', 'scroll',
              'blast', 'zksync', 'arbitrum', 'optimism', 'base']
WINDOW = {'arbitrum': 800, 'base': 800, 'optimism': 800, 'unichain': 600, 'blast': 500,
          'worldchain': 500, 'soneium': 400, 'ink': 400, 'katana': 400, 'linea': 300,
          'scroll': 300, 'zksync': 250}
PER_RUN = 4
MAX_TX_PER_CHAIN = 4


def topic(sig):
    return '0x' + keccak.new(digest_bits=256, data=sig.encode()).hexdigest()


T_LIQ = [topic('Liquidate(bytes32,address,address,uint256,uint256,uint256,uint256,uint256,uint256)'),
         topic('Liquidate(bytes32,address,address,uint256,uint256,uint256,uint256)')]
T_TRANSFER = topic('Transfer(address,address,uint256)')


def rpc(chain, method, params, timeout=25):
    r = requests.post(RELAY + '/research/' + chain, headers=HEAD,
                      json={'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params}, timeout=timeout)
    j = r.json()
    if isinstance(j, dict) and j.get('error'):
        raise RuntimeError(str(j['error'])[:180])
    return j.get('result') if isinstance(j, dict) else None


def relay_chains():
    j = requests.get(RELAY + '/', headers=HEAD, timeout=15).json()
    c = j.get('chains') if isinstance(j, dict) else None
    out = set()
    if isinstance(c, dict):
        out = set(c.keys())
    elif isinstance(c, list):
        for x in c:
            if isinstance(x, str):
                out.add(x)
            elif isinstance(x, dict):
                out.add(str(x.get('net') or x.get('name') or ''))
    return {x for x in out if x}


def llama_prices(keys):
    out = {}
    ks = sorted({k.lower() for k in keys})
    for i in range(0, len(ks), 20):
        part = ks[i:i + 20]
        try:
            j = requests.get('https://coins.llama.fi/prices/current/' + ','.join(part), timeout=20).json()
            for k, v in (j.get('coins') or {}).items():
                p = float(v.get('price') or 0)
                if p > 0:
                    out[k.lower()] = p
        except Exception:
            continue
    return out


def parse_caller(lg):
    tp = lg.get('topics') or []
    data = (lg.get('data') or '0x')[2:]
    if len(tp) >= 4 and len(str(tp[2])) >= 42:
        return ('0x' + str(tp[2])[-40:]).lower()
    if len(tp) == 3 and len(data) >= 64:
        return ('0x' + data[24:64]).lower()
    return ''


def token_flows(rc, who):
    who = who.lower()
    got, paid = [], []
    for lg in (rc.get('logs') or []):
        tp = lg.get('topics') or []
        if len(tp) != 3 or str(tp[0]).lower() != T_TRANSFER:
            continue
        frm = ('0x' + str(tp[1])[-40:]).lower()
        to = ('0x' + str(tp[2])[-40:]).lower()
        try:
            amt = int(lg.get('data') or '0x0', 16)
        except Exception:
            continue
        tok = str(lg.get('address') or '').lower()
        if to == who:
            got.append((tok, amt))
        if frm == who:
            paid.append((tok, amt))
    return got, paid


def step(state):
    state = state if isinstance(state, dict) else {}
    dec = state.get('dec') or {}
    seen = set(state.get('seen_tx') or [])
    errors, details, scans = 0, [], {}
    opps, nets = 0, []
    pending = []
    token_keys = set()

    try:
        present = relay_chains()
    except Exception as e:
        return {'errors': 1, 'opportunities': 0, 'est_net_usd': 0.0, 'positive': 0, 'earners': [],
                'error_detail': ['relay:' + str(e)[:140]]}

    pool = [c for c in CANDIDATES if c in present] or list(CANDIDATES)
    cur = int(state.get('cursor') or 0) % max(1, len(pool))
    use = [pool[(cur + i) % len(pool)] for i in range(min(PER_RUN, len(pool)))]
    state['cursor'] = (cur + len(use)) % max(1, len(pool))

    per_market = defaultdict(set)
    for chain in use:
        try:
            latest = int(rpc(chain, 'eth_blockNumber', []), 16)
        except Exception as e:
            errors += 1
            details.append(chain + ':blockNumber:' + str(e)[:110])
            continue
        w = WINDOW.get(chain, 300)
        frm = max(0, latest - w)
        logs = None
        for attempt in range(3):
            targ = [[T_LIQ[0], T_LIQ[1]]] if attempt == 0 else [T_LIQ[0]]
            try:
                logs = rpc(chain, 'eth_getLogs', [{'address': MORPHO, 'fromBlock': hex(frm),
                                                   'toBlock': hex(latest), 'topics': targ}])
                break
            except Exception as e:
                m = str(e).lower()
                if 'range' in m or 'limit' in m or 'exceed' in m or 'too many' in m:
                    frm = max(0, latest - max(10, (latest - frm) // 4))
                    continue
                if 'topic' in m:
                    continue
                errors += 1
                details.append(chain + ':getLogs:' + str(e)[:110])
                break
        if not isinstance(logs, list):
            continue
        scans[chain] = {'from': frm, 'to': latest, 'logs': len(logs)}
        n = 0
        for lg in logs:
            if n >= MAX_TX_PER_CHAIN:
                break
            tx = str(lg.get('transactionHash') or '').lower()
            if not tx or tx in seen:
                continue
            caller = parse_caller(lg)
            if not caller:
                continue
            try:
                blk = int(lg.get('blockNumber') or '0x0', 16)
            except Exception:
                blk = 0
            tp = lg.get('topics') or []
            mid = str(tp[1]).lower() if len(tp) > 1 else ''
            per_market[(chain, mid, blk)].add(caller)
            seen.add(tx)
            opps += 1
            n += 1
            try:
                rc = rpc(chain, 'eth_getTransactionReceipt', [tx])
            except Exception as e:
                errors += 1
                details.append(chain + ':receipt:' + str(e)[:90])
                continue
            if not isinstance(rc, dict):
                continue
            got, paid = token_flows(rc, caller)
            try:
                gp = int(rc.get('effectiveGasPrice') or rc.get('gasPrice') or '0x0', 16)
                g = int(rc.get('gasUsed') or '0x0', 16) * gp / 1e18
            except Exception:
                g = 0.0
            for t, _a in got + paid:
                token_keys.add(chain + ':' + t)
            pending.append({'chain': chain, 'caller': caller, 'tx': tx, 'id': mid,
                            'got': got, 'paid': paid, 'gas_eth': g})

    need = [k for k in sorted(token_keys) if dec.get(k) is None][:16]
    for k in need:
        chain, tok = k.split(':', 1)
        try:
            r = rpc(chain, 'eth_call', [{'to': tok, 'data': '0x313ce567'}, 'latest'])
            dec[k] = int(r, 16) if r and r != '0x' else None
        except Exception:
            dec[k] = None

    px = llama_prices(list(token_keys) + (['coingecko:ethereum'] if pending else []))
    ethp = px.get('coingecko:ethereum') or 0.0
    groups = {}
    for p in pending:
        ok = True
        vin = vout = 0.0
        for t, a in p['got']:
            k = p['chain'] + ':' + t
            pr, d = px.get(k), dec.get(k)
            if pr is None or d is None:
                ok = False
                break
            vin += a / (10 ** d) * pr
        if ok:
            for t, a in p['paid']:
                k = p['chain'] + ':' + t
                pr, d = px.get(k), dec.get(k)
                if pr is None or d is None:
                    ok = False
                    break
                vout += a / (10 ** d) * pr
        if not ok or (p['gas_eth'] > 0 and ethp <= 0):
            continue
        gas_usd = p['gas_eth'] * ethp
        net = vin - vout - gas_usd
        nets.append(net)
        key = (p['chain'], p['caller'])
        g = groups.setdefault(key, {'count': 0, 'profit': 0.0, 'gas': [], 'tx': []})
        g['count'] += 1
        g['profit'] += net
        g['gas'].append(gas_usd)
        if len(g['tx']) < 2:
            g['tx'].append(p['tx'])

    earners = []
    for (chain, addr), g in sorted(groups.items(), key=lambda kv: -kv[1]['profit'])[:10]:
        race = 'unknown'
        for (c2, _mid, _blk), callers in per_market.items():
            if c2 == chain and addr in callers and len(callers) > 1:
                race = 'yes'
        gas_avg = round(sum(g['gas']) / len(g['gas']), 6) if g['gas'] else 0.0
        earners.append({'chain': chain, 'address': addr, 'contract': MORPHO,
                        'method': 'Morpho Blue の Liquidate を呼ぶ清算者。利益＝receipt の caller 宛 ERC20 受取−支払（実 Transfer）×llama 実価格−実測ガス',
                        'count_24h': g['count'], 'est_profit_usd_24h': round(g['profit'], 6),
                        'gas_usd_avg': gas_avg, 'speed_race': race, 'evidence_tx': g['tx']})

    state['dec'] = dec
    state['seen_tx'] = list(seen)[-3000:]
    return {'errors': errors, 'opportunities': opps, 'est_net_usd': round(sum(nets), 6),
            'positive': len([x for x in nets if x > 0]), 'earners': earners,
            'chains': use, 'scanned': scans, 'error_detail': details[:6],
            'note': 'Morpho Blue の Liquidate を topic0 だけで絞り、caller の実 Transfer 純増×llama 実価格−実測ガスで earners を出す。中継の chains に実在するチェーンだけを 4 つずつ回す（名前違いのエラーを出さない）。同じ tx は 2 度数えない。値の取れないトークンが絡む tx は数えないので利益は下限寄り。割り込みはしない。'}
