'''ds_repeat_call_bsc_0a0f: bsc の本物の稼ぎ手 0x0a0f9f7b… の往復取引を paper でまねる計測単位（自己完結）。

まねる相手: notes/earners/bsc-0x0a0f9f7b.md
  bsc 0x0a0f9f7b288f4e0680a5277bec5c4e9a8d119126 -> 0x278d858f05b94576c1e6f73285886876ff6ef8d2 (selector 0x0dac3134)
  u_earner_follow で plausible（12/12 件が価格付き・プラス 91.7%・合計 +1.46 ドル）、
  判定 2026-12-14 18:20 が「両側の取引でガス後 +1.5〜+2.8 ドル/件」と確認。

測り方:
  1) 稼ぎ手宛/稼ぎ手発の ERC20 Transfer を getLogs の topic 指定で拾う
     （BSC の公開 RPC は getLogs を直近 250 ブロックまでしか返さないので 200 ブロックずつ・カーソルで前進）。
  2) 取引の receipt で稼ぎ手の ERC20 の入りと出の両方を合計し、DefiLlama の実価格（confidence>=0.9）で USD 化し、
     実測ガス（gasUsed x effectiveGasPrice x BNB 実価格）と送った BNB を引く。
  3) 片側だけ・価格欠損・総額 0.5 ドル未満（ほこり）は数えず excluded に出す。
  4) 検知ブロックと実際のブロックを比べて race（won/lost/unknown）を残す。取引は送らない。
'''
import json
import time

import requests

INTERVAL_SEC = 300
ENABLED = True
CALLER = 'ds_repeat_call_bsc_0a0f'
RELAY = 'http://127.0.0.1:8545/paper/bsc'

EARNER = '0x0a0f9f7b288f4e0680a5277bec5c4e9a8d119126'
TARGET = '0x278d858f05b94576c1e6f73285886876ff6ef8d2'

TRANSFER = '0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef'
CHUNK = 200
MAX_CHUNKS = 3
MAX_TX = 4
MIN_GROSS_USD = 0.5
PRICE_TTL = 900
LLAMA = 'https://coins.llama.fi/prices/current/{}'
NATIVE_KEYS = ['bsc:0x0000000000000000000000000000000000000000', 'coingecko:binancecoin']


def rpc(method, params):
    last = None
    for _ in range(2):
        try:
            r = requests.post(RELAY, json={'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params},
                              headers={'X-QD-Caller': CALLER}, timeout=25)
            j = r.json()
            if 'error' in j:
                raise RuntimeError(str(j['error'])[:160])
            return j.get('result')
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(0.4)
    raise RuntimeError(str(last)[:160])


def fetch_prices(keys, state):
    cache = state.setdefault('prices', {})
    now = time.time()
    need = [k for k in keys if k not in cache or now - cache[k][1] > PRICE_TTL]
    if need:
        try:
            j = requests.get(LLAMA.format(','.join(need)), timeout=20).json()
            coins = j.get('coins') or {}
            for k in need:
                v = coins.get(k) or {}
                p = v.get('price')
                c = v.get('confidence', 1) or 0
                if p and float(c) >= 0.9:
                    cache[k] = [float(p), now]
        except Exception:  # noqa: BLE001
            pass
    return {k: (cache[k][0] if k in cache else None) for k in keys}


def native_price(state):
    pr = fetch_prices(NATIVE_KEYS, state)
    for k in NATIVE_KEYS:
        if pr.get(k):
            return pr[k]
    return None


def decimals(tok, state):
    dec = state.setdefault('decimals', {})
    if tok in dec:
        return dec[tok]
    try:
        res = rpc('eth_call', [{'to': tok, 'data': '0x313ce567'}, 'latest'])
        d = int(res, 16) if res and res != '0x' else None
    except Exception:  # noqa: BLE001
        d = None
    if d is not None and 0 <= d <= 36:
        dec[tok] = d
        return d
    return None


def flows(rc):
    inflow, outflow = {}, {}
    for lg in rc.get('logs') or []:
        t = lg.get('topics') or []
        if len(t) != 3 or (t[0] or '').lower() != TRANSFER:
            continue
        if len(t[1]) < 42 or len(t[2]) < 42:
            continue
        try:
            amt = int(lg.get('data') or '0x0', 16)
        except Exception:  # noqa: BLE001
            continue
        if amt <= 0:
            continue
        f = '0x' + t[1][-40:].lower()
        to = '0x' + t[2][-40:].lower()
        tok = (lg.get('address') or '').lower()
        if to == EARNER:
            inflow[tok] = inflow.get(tok, 0) + amt
        if f == EARNER:
            outflow[tok] = outflow.get(tok, 0) + amt
    return inflow, outflow


def step(state):
    cum = state.setdefault('cum', {'opportunities': 0, 'est_net_usd': 0.0, 'positive': 0, 'errors': 0})
    seen = state.setdefault('seen', {})
    excluded = {}
    res = {'chain': 'bsc', 'earner': EARNER, 'target': TARGET, 'races': [], 'excluded': excluded}

    try:
        head = int(rpc('eth_blockNumber', []), 16)
    except Exception as e:  # noqa: BLE001
        cum['errors'] += 1
        res.update({'stage': 'head_failed', 'detail': str(e)[:160],
                    'opportunities': cum['opportunities'], 'est_net_usd': round(cum['est_net_usd'], 6),
                    'positive': cum['positive'], 'errors': cum['errors'], 'cum': dict(cum)})
        return res

    cursor = state.get('cursor')
    if not isinstance(cursor, int) or cursor <= 0 or cursor > head:
        cursor = max(1, head - CHUNK * MAX_CHUNKS + 1)
    skipped = 0
    if head - cursor > CHUNK * MAX_CHUNKS * 3:
        skipped = head - cursor - CHUNK * MAX_CHUNKS
        cursor = max(1, head - CHUNK * MAX_CHUNKS + 1)

    pad = '0x' + '0' * 24 + EARNER[2:]
    hashes = {}
    logs_n = 0
    b = cursor
    scanned_to = cursor - 1
    for _ in range(MAX_CHUNKS):
        if b > head:
            break
        to_b = min(head, b + CHUNK - 1)
        for topics in ([TRANSFER, None, pad], [TRANSFER, pad, None]):
            try:
                logs = rpc('eth_getLogs', [{'fromBlock': hex(b), 'toBlock': hex(to_b), 'topics': topics}]) or []
            except Exception:  # noqa: BLE001
                cum['errors'] += 1
                logs = []
            logs_n += len(logs)
            for lg in logs:
                h = (lg.get('transactionHash') or '').lower()
                if h.startswith('0x') and h not in seen:
                    hashes[h] = lg
        scanned_to = to_b
        b = to_b + 1
    state['cursor'] = min(head + 1, scanned_to + 1)

    items = sorted(hashes.items(), key=lambda kv: int(kv[1].get('blockNumber') or '0x0', 16), reverse=True)[:MAX_TX]
    txs_checked = 0
    priced = 0
    tokens_seen = 0
    alive_done = False
    nat = native_price(state)

    for h, _lg in items:
        try:
            rc = rpc('eth_getTransactionReceipt', [h])
            tx = rpc('eth_getTransactionByHash', [h])
        except Exception:  # noqa: BLE001
            cum['errors'] += 1
            continue
        txs_checked += 1
        seen[h] = int(time.time())
        if not rc or not tx or rc.get('status') != '0x1':
            excluded['reverted_or_missing'] = excluded.get('reverted_or_missing', 0) + 1
            continue
        if (tx.get('from') or '').lower() != EARNER:
            excluded['sender_not_earner'] = excluded.get('sender_not_earner', 0) + 1
            continue
        inflow, outflow = flows(rc)
        tokens = sorted(set(inflow) | set(outflow))
        if not tokens:
            excluded['no_token_flow'] = excluded.get('no_token_flow', 0) + 1
            continue
        tokens_seen += len(tokens)
        pr = fetch_prices(['bsc:' + t for t in tokens], state)
        if nat is None:
            excluded['no_native_price'] = excluded.get('no_native_price', 0) + 1
            continue
        ok = True
        for t in tokens:
            if pr.get('bsc:' + t) is None or decimals(t, state) is None:
                ok = False
                break
        if not ok:
            excluded['unpriced'] = excluded.get('unpriced', 0) + 1
            continue

        gross = 0.0
        net = 0.0
        for t, a in inflow.items():
            v = a / (10 ** decimals(t, state)) * pr['bsc:' + t]
            net += v
            gross += v
        for t, a in outflow.items():
            v = a / (10 ** decimals(t, state)) * pr['bsc:' + t]
            net -= v
            gross += v

        gas_usd = int(rc.get('gasUsed') or '0x0', 16) * int(rc.get('effectiveGasPrice') or '0x0', 16) / 1e18 * nat
        value_usd = int(tx.get('value') or '0x0', 16) / 1e18 * nat
        net -= gas_usd + value_usd

        if gross < MIN_GROSS_USD:
            excluded['too_small'] = excluded.get('too_small', 0) + 1
            continue

        priced += 1
        cum['opportunities'] += 1
        cum['est_net_usd'] += net
        if net > 0:
            cum['positive'] += 1

        wb = int(rc.get('blockNumber') or '0x0', 16)
        res['races'].append({'tx': h, 'race': ('unknown' if wb >= head else 'lost'),
                             'detect_block': head, 'winner_block': wb,
                             'winner_tx_index': int(rc.get('transactionIndex') or '0x0', 16),
                             'net_usd': round(net, 6), 'gas_usd': round(gas_usd, 6)})

        if (not alive_done) and (head - wb) <= 2 and int(tx.get('value') or '0x0', 16) == 0 and tx.get('to'):
            alive_done = True
            try:
                rpc('eth_call', [{'from': EARNER, 'to': tx['to'], 'data': tx.get('input') or '0x'}, 'latest'])
                res['copy_alive'] = True
            except Exception:  # noqa: BLE001
                res['copy_alive'] = False

    if len(seen) > 3000:
        keep = sorted(seen.items(), key=lambda kv: kv[1])[-2000:]
        state['seen'] = dict(keep)

    res['races'] = res['races'][-10:]
    res['head'] = head
    res['range'] = [cursor, scanned_to]
    res['skipped_blocks'] = skipped
    res['logs'] = logs_n
    res['txs_checked'] = txs_checked
    res['priced'] = priced
    res['tokens_seen'] = tokens_seen
    res['native_price_usd'] = nat
    res['opportunities'] = cum['opportunities']
    res['est_net_usd'] = round(cum['est_net_usd'], 6)
    res['positive'] = cum['positive']
    res['errors'] = cum['errors']
    res['cum'] = dict(cum)
    return res
