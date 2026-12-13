'''ds_scout_dex_swap_ethereum（scout）: Ethereum 本体の DEX Swap から繰り返し稼ぐ主体を調べる。

research レーンの中継だけを読み、Swap ログのある tx の前後で tx.from（必要なら呼び出し先の契約）の
ネイティブ残高の増分と receipt の ERC20 Transfer 純増を実測し、実測ガスを引いた利益がプラスの主体を
earners として返す。署名・送信・割り込みはしない。自己完結。
'''
import time

import requests
from Crypto.Hash import keccak

INTERVAL_SEC = 900
ENABLED = True

RELAY = 'http://127.0.0.1:8545'
LANE = 'research'
CHAIN = 'ethereum'
CALLER = 'ds_scout_dex_swap_ethereum'

TOPIC_TRANSFER = '0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef'
WETH = '0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2'
USDC = '0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48'
USDT = '0xdac17f958d2ee523a2206206994597c13d831ec7'

KNOWN_DEC = {WETH: 18, USDC: 6, USDT: 6}


def _topic(sig):
    k = keccak.new(digest_bits=256)
    k.update(sig.encode())
    return '0x' + k.hexdigest()


SWAP_V2 = _topic('Swap(address,uint256,uint256,uint256,uint256,address)')
SWAP_V3 = _topic('Swap(address,address,int256,int256,uint160,uint128,int24)')


def rpc(method, params, timeout=35):
    r = requests.post(
        '%s/%s/%s' % (RELAY, LANE, CHAIN),
        json={'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params},
        headers={'X-QD-Caller': CALLER},
        timeout=timeout,
    )
    j = r.json()
    if j.get('error') is not None:
        raise RuntimeError(str(j['error'])[:180])
    return j.get('result')


def llama_prices(tokens):
    tokens = [t for t in dict.fromkeys(tokens) if t]
    if not tokens:
        return {}
    ids = ','.join('%s:%s' % (CHAIN, t) for t in tokens)
    try:
        j = requests.get('https://coins.llama.fi/prices/current/' + ids, timeout=25).json()
    except Exception:  # noqa: BLE001
        return {}
    return j.get('coins') or {}


def eth_usd_price(coins):
    try:
        j = requests.get('https://coins.llama.fi/prices/current/coingecko:ethereum', timeout=20).json()
        return float(j['coins']['coingecko:ethereum']['price'])
    except Exception:  # noqa: BLE001
        c = coins.get('%s:%s' % (CHAIN, WETH))
        try:
            return float(c['price'])
        except Exception:  # noqa: BLE001
            return 0.0


def transfers_net(receipt, addr):
    '''receipt の ERC20 Transfer を実集計し、addr のトークン別純増（最小単位）を返す。'''
    net = {}
    for log in receipt.get('logs') or []:
        t = log.get('topics') or []
        if len(t) < 3 or (t[0] or '').lower() != TOPIC_TRANSFER:
            continue
        try:
            val = int(log.get('data') or '0x0', 16)
        except (TypeError, ValueError):
            continue
        src = '0x' + t[1][-40:].lower()
        dst = '0x' + t[2][-40:].lower()
        tok = (log.get('address') or '').lower()
        if dst == addr:
            net[tok] = net.get(tok, 0) + val
        if src == addr:
            net[tok] = net.get(tok, 0) - val
    return {k: v for k, v in net.items() if v}


def usd_of(net_min, token, coins):
    c = coins.get('%s:%s' % (CHAIN, token))
    if not c or c.get('price') is None:
        return None
    dec = c.get('decimals')
    if dec is None:
        dec = KNOWN_DEC.get(token, 18)
    return net_min / float(10 ** int(dec)) * float(c['price'])


def estimate(receipt, addr, coins, eth_usd):
    blk = int(receipt['blockNumber'], 16)
    if blk <= 0:
        raise RuntimeError('bad block')
    nb = int(rpc('eth_getBalance', [addr, hex(blk - 1)]), 16)
    na = int(rpc('eth_getBalance', [addr, hex(blk)]), 16)
    parts = [(na - nb) / 1e18 * eth_usd]
    unvalued = []
    for tok, v in transfers_net(receipt, addr).items():
        u = usd_of(v, tok, coins)
        if u is None:
            unvalued.append(tok)
        else:
            parts.append(u)
    gas_units = int(receipt.get('gasUsed') or '0x0', 16)
    gas_price = int(receipt.get('effectiveGasPrice') or receipt.get('gasPrice') or '0x0', 16)
    gas_usd = gas_units * gas_price / 1e18 * eth_usd
    return sum(parts) - gas_usd, gas_usd, unvalued


def step(state):
    now = time.time()
    errors = 0
    unvalued = set()
    logs_errors = {}
    analyzed = 0
    positive = 0
    sum_pos = 0.0

    hist = state.setdefault('hist', {})
    chain_hist = hist.setdefault(CHAIN, [])
    chain_hist[:] = [h for h in chain_hist if now - float(h.get('ts') or 0) < 86400]

    try:
        head = int(rpc('eth_blockNumber', []), 16)
    except Exception as e:  # noqa: BLE001
        return {'errors': 1, 'opportunities': 0, 'positive': 0, 'est_net_usd': 0.0,
                'earners': [], 'last_error': ('head: ' + str(e))[:140]}

    logs, span, last_err = [], 1, None
    for s in (5, 3, 2, 1):
        try:
            logs = rpc('eth_getLogs', [{'fromBlock': hex(head - s + 1), 'toBlock': hex(head),
                                        'topics': [[SWAP_V2, SWAP_V3]]}], timeout=45) or []
            span, last_err = s, None
            break
        except Exception as e:  # noqa: BLE001
            logs, last_err = [], str(e)
            errors += 1
    if last_err:
        low = last_err.lower()
        logs_errors[CHAIN] = 'archive' if 'archive' in low else last_err[:140]

    by_tx = {}
    for lg in logs:
        h = lg.get('transactionHash')
        if h:
            by_tx.setdefault(h, []).append(lg)

    receipts, tokens = [], set()
    for txh, lgs in sorted(by_tx.items(), key=lambda kv: -len(kv[1]))[:4]:
        try:
            rc = rpc('eth_getTransactionReceipt', [txh], timeout=30)
        except Exception:  # noqa: BLE001
            errors += 1
            continue
        if not rc:
            continue
        receipts.append((txh, lgs, rc))
        for log in rc.get('logs') or []:
            t = log.get('topics') or []
            if len(t) >= 3 and (t[0] or '').lower() == TOPIC_TRANSFER:
                tokens.add((log.get('address') or '').lower())

    coins = llama_prices(sorted(tokens) + [WETH, USDC, USDT])
    eth_usd = eth_usd_price(coins)

    for txh, lgs, rc in receipts:
        analyzed += 1
        frm = (rc.get('from') or '').lower()
        to = ((rc.get('to') or '').lower()) or None
        try:
            est, gas_usd, unv = estimate(rc, frm, coins, eth_usd)
            unvalued.update(unv)
            best = (frm, est, gas_usd, 'tx.from')
        except Exception:  # noqa: BLE001
            errors += 1
            continue
        if best[1] <= 0 and to and to != frm:
            try:
                if rpc('eth_getCode', [to, 'latest'], timeout=20) not in (None, '0x', '0x0'):
                    e2, g2, unv2 = estimate(rc, to, coins, eth_usd)
                    unvalued.update(unv2)
                    if e2 > best[1]:
                        best = (to, e2, g2, '呼び出し先の契約')
            except Exception:  # noqa: BLE001
                errors += 1
        addr, est, gas_usd, role = best
        if abs(est) > 20000:
            continue
        if est > 0:
            positive += 1
            sum_pos += est
        chain_hist.append({'ts': now, 'addr': addr, 'contract': to, 'est': round(est, 6),
                           'gas': round(gas_usd, 6), 'tx': txh, 'swaps': len(lgs),
                           'blk': int(rc['blockNumber'], 16), 'role': role})

    groups = {}
    for h in chain_hist:
        if now - float(h.get('ts') or 0) > 86400:
            continue
        a = h.get('addr') or ''
        if not a:
            continue
        g = groups.setdefault(a, {'count': 0, 'est': 0.0, 'gas': [], 'tx': [],
                                  'contracts': {}, 'roles': set(), 'swaps': []})
        g['count'] += 1
        g['est'] += float(h.get('est') or 0)
        g['gas'].append(float(h.get('gas') or 0))
        g['tx'].append(h.get('tx'))
        c = h.get('contract') or ''
        g['contracts'][c] = g['contracts'].get(c, 0) + 1
        g['roles'].add(h.get('role') or '')
        g['swaps'].append(int(h.get('swaps') or 0))

    earners = []
    for a, g in groups.items():
        if g['est'] <= 0:
            continue
        contract = max(g['contracts'].items(), key=lambda kv: kv[1])[0] or None
        avg_swaps = round(sum(g['swaps']) / max(1, len(g['swaps'])), 1)
        earners.append({
            'chain': CHAIN,
            'address': a,
            'contract': contract,
            'method': 'multi-hop DEX swap（Swap ログ 平均 %s 件の tx）。利益＝%s のネイティブ残高増分＋ERC20 Transfer 純増×価格−実測ガス' % (avg_swaps, '/'.join(sorted(g['roles']))),
            'count_24h': g['count'],
            'est_profit_usd_24h': round(g['est'], 6),
            'gas_usd_avg': round(sum(g['gas']) / max(1, len(g['gas'])), 6),
            'speed_race': 'unknown',
            'evidence_tx': [t for t in g['tx'][-3:] if t],
        })
    earners.sort(key=lambda e: -e['est_profit_usd_24h'])
    earners = earners[:10]

    return {
        'errors': errors,
        'opportunities': analyzed,
        'positive': positive,
        'est_net_usd': round(sum_pos, 6),
        'earners': earners,
        'scanned': {'from': head - span + 1, 'to': head, 'swap_logs': len(logs),
                    'candidate_txs': len(by_tx), 'analyzed': analyzed,
                    'hist_len_24h': len(chain_hist)},
        'logs_errors': logs_errors,
        'eth_usd': round(eth_usd, 2),
        'unvalued_tokens': sorted(unvalued)[:12],
        'note': 'est = tx.from（だめなら呼び出し先の契約）のネイティブ残高(tx 前後)の増分＋receipt の ERC20 Transfer 純増（coins.llama.fi の価格）−実測ガス（gasUsed×effectiveGasPrice×ETH 価格）。価格の取れないトークンは数えず unvalued_tokens に残す＝利益は下限。count_24h/est_profit_usd_24h は state.hist の 24h 実測（初回は 24h 未満＝下限）。1 tx で 20,000 ドル超の増分は会計ノイズとして数えない。割り込み（サンドイッチ・フロントラン）はしない。',
    }
