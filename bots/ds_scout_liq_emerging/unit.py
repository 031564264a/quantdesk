'''ds_scout_liq_emerging: 新興 L2 の Aave 型 LiquidationCall を research レーンで読み、
繰り返し清算して利益を出している liquidator（清算者）を見つける調査単位。自己完結。

- 調べるイベント：Aave v3 型 LiquidationCall(collateralAsset, debtAsset, user, debtToCover,
  liquidatedCollateralAmount, liquidator, receiveAToken) topic0=0xe413a321e8681d831f4dbccbca790d2952b56f977908e45be37335533e005286
- 利益の推定：清算 tx の receipt で liquidator 宛の ERC20 Transfer 純増（coins.llama.fi の価格）
  − 実測ガス（ETH 建て・ETH 価格換算）。価格の取れないトークンは数えない（下限）。
- 送信・署名・鍵・ファイル・OS 操作はしない。研究(research)レーンだけ。割り込みはしない。
'''
import time

import requests

INTERVAL_SEC = 1800
ENABLED = True
RELAY = 'http://127.0.0.1:8545'
LANE = 'research'
CALLER = 'ds_scout_liq_emerging'

PRIORITY = ['unichain', 'soneium', 'ink', 'blast', 'linea', 'scroll', 'zora', 'mode', 'worldchain']

LIQ_TOPIC = '0xe413a321e8681d831f4dbccbca790d2952b56f977908e45be37335533e005286'
TRANSFER_TOPIC = '0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef'

WINDOW = 400
MAX_CHAINS = 6
MAX_TX = 24
H24 = 86400


def _rpc(chain, method, params, timeout=20):
    r = requests.post(f'{RELAY}/{LANE}/{chain}',
                      json={'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params},
                      headers={'X-QD-Caller': CALLER}, timeout=timeout)
    j = r.json()
    if 'error' in j:
        raise RuntimeError(str(j['error'])[:160])
    return j.get('result')


def _relay_chains():
    try:
        return set(requests.get(f'{RELAY}/', timeout=15).json().get('chains', []))
    except Exception:
        return set()


def _eth_price():
    try:
        j = requests.get('https://coins.llama.fi/prices/current/coingecko:ethereum', timeout=15).json()
        return float(j['coins']['coingecko:ethereum']['price'])
    except Exception:
        return 0.0


def _tok_prices(chain, addrs):
    addrs = [a for a in dict.fromkeys(addrs) if a]
    if not addrs:
        return {}
    keys = ','.join(f'{chain}:{a}' for a in addrs[:40])
    try:
        j = requests.get(f'https://coins.llama.fi/prices/current/{keys}', timeout=15).json()
        out = {}
        for k, v in j.get('coins', {}).items():
            addr = k.split(':', 1)[1].lower()
            try:
                out[addr] = float(v['price'])
            except Exception:
                pass
        return out
    except Exception:
        return {}


def _decimals(chain, token, cache):
    tok = token.lower()
    key = f'{chain}:{tok}'
    if key in cache:
        return cache[key]
    try:
        res = _rpc(chain, 'eth_call', [{'to': tok, 'data': '0x313ce567'}, 'latest'])
        d = int(res, 16) if res and res != '0x' else 18
    except Exception:
        d = 18
    d = d if 0 <= d <= 36 else 18
    cache[key] = d
    return d


def _decode_liquidator(log):
    data = (log.get('data') or '0x')[2:]
    if len(data) < 192:
        return None
    liq = '0x' + data[128:192][24:]
    if liq == '0x' + '0' * 40:
        return None
    return liq.lower()


def step(state):
    now = int(time.time())
    hist = state.setdefault('hist', {})
    dec_cache = state.setdefault('decimals', {})
    known = _relay_chains()
    chains = [c for c in PRIORITY if (not known or c in known)][:MAX_CHAINS]
    eth_usd = _eth_price()

    errors = 0
    logs_scanned = 0
    analyzed = 0
    budget = MAX_TX
    log_errors = {}

    for chain in chains:
        if budget <= 0:
            break
        try:
            head = int(_rpc(chain, 'eth_blockNumber', []), 16)
            frm = max(1, head - WINDOW)
            logs = _rpc(chain, 'eth_getLogs', [{
                'fromBlock': hex(frm), 'toBlock': hex(head), 'topics': [LIQ_TOPIC],
            }], timeout=25) or []
        except Exception as e:
            errors += 1
            log_errors[chain] = str(e)[:160]
            continue
        logs_scanned += len(logs)
        for log in logs:
            if budget <= 0:
                break
            txhash = log.get('transactionHash')
            liquidator = _decode_liquidator(log)
            if not txhash or not liquidator:
                continue
            try:
                rc = _rpc(chain, 'eth_getTransactionReceipt', [txhash], timeout=20)
            except Exception:
                errors += 1
                continue
            if not rc:
                continue
            budget -= 1
            analyzed += 1
            gas_usd = 0.0
            try:
                gu = int(rc.get('gasUsed', '0x0'), 16)
                gp = int(rc.get('effectiveGasPrice', rc.get('gasPrice', '0x0')), 16)
                if eth_usd:
                    gas_usd = gu * gp / 1e18 * eth_usd
            except Exception:
                pass
            toks = {}
            for lg in rc.get('logs', []):
                topics = lg.get('topics') or []
                if len(topics) < 3 or topics[0] != TRANSFER_TOPIC:
                    continue
                src = '0x' + topics[1][-40:]
                dst = '0x' + topics[2][-40:]
                if dst.lower() != liquidator and src.lower() != liquidator:
                    continue
                try:
                    amt = int(lg.get('data', '0x0'), 16)
                except Exception:
                    amt = 0
                tok = (lg.get('address') or '').lower()
                toks[tok] = toks.get(tok, 0) + (amt if dst.lower() == liquidator else -amt)
            prices = _tok_prices(chain, list(toks.keys()))
            gross = 0.0
            for tok, amt in toks.items():
                if amt == 0 or tok not in prices:
                    continue
                d = _decimals(chain, tok, dec_cache)
                gross += amt / (10 ** d) * prices[tok]
            profit = gross - gas_usd
            if profit > 20000:
                errors += 1
                continue
            key = f'{chain}-{liquidator}'
            hist.setdefault(key, {})[txhash] = {
                'ts': now, 'profit': round(profit, 6), 'gas': round(gas_usd, 6),
                'chain': chain, 'contract': (log.get('address') or '').lower(),
                'tx': txhash, 'block': int(log.get('blockNumber', '0x0'), 16),
            }

    earners, pos_events, total_profit = [], 0, 0.0
    for key, d in list(hist.items()):
        items = [e for e in d.values() if now - e['ts'] <= H24]
        hist[key] = {e['tx']: e for e in items}
        if not items:
            continue
        profit = sum(e['profit'] for e in items)
        pos_events += sum(1 for e in items if e['profit'] > 0)
        if profit <= 0:
            continue
        total_profit += profit
        liq = key.split('-', 1)[1]
        earners.append({
            'chain': items[-1]['chain'], 'address': liq,
            'contract': items[-1]['contract'],
            'method': '清算(LiquidationCall)を繰り返す liquidator。利益＝receipt の liquidator 宛 ERC20 Transfer 純増×価格−実測ガス',
            'count_24h': len(items),
            'est_profit_usd_24h': round(profit, 4),
            'gas_usd_avg': round(sum(e['gas'] for e in items) / len(items), 6),
            'speed_race': 'unknown',
            'evidence_tx': [e['tx'] for e in items[-2:]],
        })
    earners.sort(key=lambda x: -x['est_profit_usd_24h'])
    earners = earners[:10]

    return {
        'earners': earners,
        'scanned': {'chains': chains, 'logs': logs_scanned, 'analyzed': analyzed,
                    'window': WINDOW, 'budget_left': budget},
        'log_errors': log_errors,
        'eth_usd': eth_usd,
        'errors': errors,
        'opportunities': pos_events,
        'est_net_usd': round(total_profit, 4),
        'positive': pos_events,
        'note': ('新興 L2 の Aave 型 LiquidationCall を research レーンで読み、繰り返す liquidator を earners に。'
                 '利益＝liquidator 宛 ERC20 Transfer 純増（coins.llama.fi 価格）−実測ガス（ETH 価格換算）。'
                 '価格の取れないトークンは数えない＝下限。20,000ドル超/1tx は会計ノイズで除外。'
                 'count_24h/est_profit_usd_24h は state.hist の24h実測（初回は24h未満＝下限）。'
                 '割り込み（サンドイッチ・フロントラン）はしない。'),
    }
