'''ds_scout_liq_newchains（scout・fix）：清算イベントの検出精度だけを直す。

判定 notes/judge/latest.md の指示6:
- イベント署名の topic0 を keccak から自分で作り、topics の数と data のワード数で ABI の形を照合する
  （matched / shape_ok / shape_mismatch を別に数える）。
- 検出した log は receipt で実在（status=0x1 かつ同じ log がある）を確かめる。
- head 取得失敗・chunks_fail・イベント0（zero_event_chains）を別々に数える。
- 新しい清算単位は作らない（earners は空で返す）。
送信・署名・鍵は扱わない。中継の research レーンだけを読む。自己完結。
'''
import time

import requests
from Crypto.Hash import keccak

INTERVAL_SEC = 1800
ENABLED = True

RELAY = 'http://127.0.0.1:8545'
CALLER = 'ds_scout_liq_newchains'

CHAINS = ['linea', 'scroll', 'mantle', 'sonic', 'celo', 'gnosis', 'soneium']
WINDOW = 200
CHUNK = 100
FALLBACK_CHUNK = 25
MAX_SEC = 45
RECEIPT_CHECKS = 8
MAX_MATCHED = 300

EVENTS = {
    'aave_liq': ('LiquidationCall(address,address,address,uint256,uint256,address,bool)', 4, 4),
    'comet_absorb': ('AbsorbDebt(address,address,uint256,uint256)', 3, 2),
}


def _topic(sig):
    h = keccak.new(digest_bits=256)
    h.update(sig.encode())
    return '0x' + h.hexdigest()


TOPIC = {name: _topic(sig) for name, (sig, _n, _w) in EVENTS.items()}
SHAPE = {TOPIC[name]: (name, n, w) for name, (sig, n, w) in EVENTS.items()}
TOPICS = list(TOPIC.values())


def rpc(chain, method, params, timeout=20):
    r = requests.post(
        f'{RELAY}/research/{chain}',
        json={'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params},
        headers={'X-QD-Caller': CALLER},
        timeout=timeout,
    )
    j = r.json()
    if not isinstance(j, dict) or j.get('error'):
        raise RuntimeError(str(j)[:160])
    return j.get('result')


def _logs(chain, frm, to, stat):
    try:
        out = rpc(chain, 'eth_getLogs',
                  [{'fromBlock': hex(frm), 'toBlock': hex(to), 'topics': [TOPICS]}])
        stat['chunks_ok'] += 1
        return out or []
    except Exception:
        if to - frm + 1 > FALLBACK_CHUNK:
            stat['range_fallback'] += 1
            res, b = [], frm
            while b <= to:
                t = min(b + FALLBACK_CHUNK - 1, to)
                try:
                    res += rpc(chain, 'eth_getLogs',
                               [{'fromBlock': hex(b), 'toBlock': hex(t), 'topics': [TOPICS]}]) or []
                except Exception:
                    stat['chunks_fail'] += 1
                b = t + 1
            return res
        stat['chunks_fail'] += 1
        return []


def _word(data, i):
    if not isinstance(data, str) or not data.startswith('0x'):
        return 0
    try:
        return int(data[2 + 64 * i:2 + 64 * (i + 1)], 16)
    except ValueError:
        return 0


def _addr(v):
    return '0x%040x' % (v & ((1 << 160) - 1))


def step(state):
    t0 = time.time()
    state['runs'] = int(state.get('runs', 0)) + 1
    cum = state.get('cum') or {}

    stat = {'chunks_ok': 0, 'chunks_fail': 0, 'range_fallback': 0}
    heads, head_fail, skipped = {}, [], []
    per_sig = {k: {'matched': 0, 'shape_ok': 0, 'shape_mismatch': 0} for k in EVENTS}
    per_chain = {}
    liq = {}
    matched = []

    for chain in CHAINS:
        if time.time() - t0 > MAX_SEC:
            skipped.append(chain)
            continue
        try:
            head = int(rpc(chain, 'eth_blockNumber', []), 16)
        except Exception:
            head_fail.append(chain)
            continue
        heads[chain] = head
        n, b = 0, max(0, head - WINDOW + 1)
        while b <= head:
            to = min(b + CHUNK - 1, head)
            for lg in _logs(chain, b, to, stat):
                topics = lg.get('topics') or [None]
                tp = topics[0]
                if not isinstance(tp, str) or tp.lower() not in SHAPE:
                    continue
                name, tn, dw = SHAPE[tp.lower()]
                per_sig[name]['matched'] += 1
                data = lg.get('data') or '0x'
                words = max(0, (len(data) - 2) // 64) if data.startswith('0x') else 0
                if len(topics) != tn or words != dw:
                    per_sig[name]['shape_mismatch'] += 1
                    continue
                per_sig[name]['shape_ok'] += 1
                n += 1
                if len(matched) < MAX_MATCHED:
                    matched.append((chain, name, lg))
                if name == 'aave_liq':
                    who = _addr(_word(data, 2)).lower()
                else:
                    who = ('0x' + topics[1][-40:]).lower() if len(topics) > 1 else ''
                if who:
                    d = liq.setdefault((chain, who), {'count': 0, 'txs': [], 'method': name})
                    d['count'] += 1
                    tx = lg.get('transactionHash')
                    if tx and len(d['txs']) < 3:
                        d['txs'].append(tx)
            b = to + 1
        per_chain[chain] = n

    rc_tried = rc_ok = rc_fail = 0
    for chain, _name, lg in matched[:RECEIPT_CHECKS]:
        rc_tried += 1
        ok = False
        try:
            rec = rpc(chain, 'eth_getTransactionReceipt', [lg.get('transactionHash')]) or {}
            same = any(
                ((l.get('topics') or [None])[0] or '').lower() == ((lg.get('topics') or [None])[0] or '').lower()
                and (l.get('address') or '').lower() == (lg.get('address') or '').lower()
                and (l.get('data') or '') == (lg.get('data') or '')
                for l in (rec.get('logs') or []))
            ok = rec.get('status') == '0x1' and same
        except Exception:
            ok = False
        rc_ok += 1 if ok else 0
        rc_fail += 0 if ok else 1

    detected = sum(per_sig[k]['shape_ok'] for k in EVENTS)
    for k in EVENTS:
        cum[k] = int(cum.get(k, 0)) + per_sig[k]['shape_ok']
    state['cum'] = cum

    top = sorted(liq.items(), key=lambda kv: -kv[1]['count'])[:10]
    liquidators = [{'chain': c, 'address': a, 'count': v['count'],
                    'method': v['method'], 'evidence_tx': v['txs']} for (c, a), v in top]

    errors = len(head_fail) + stat['chunks_fail']
    return {
        'opportunities': detected,
        'est_net_usd': 0.0,
        'positive': 0,
        'errors': errors,
        'earners': [],
        'latest': {
            'head': heads,
            'head_fail': head_fail,
            'skipped_time': skipped,
            'chunks_ok': stat['chunks_ok'],
            'chunks_fail': stat['chunks_fail'],
            'range_fallback': stat['range_fallback'],
            'events_by_signature': per_sig,
            'events_per_chain': per_chain,
            'zero_event_chains': [c for c, v in per_chain.items() if v == 0],
            'detected_this_run': detected,
            'detected_cum': cum,
            'receipt_checks': {'tried': rc_tried, 'ok': rc_ok, 'fail': rc_fail},
            'liquidators_top': liquidators,
            'signature_topic0': TOPIC,
            'window': {'blocks': WINDOW, 'chunk': CHUNK, 'chains': CHAINS},
            'sec': round(time.time() - t0, 2),
            'note': '検出は署名ごとに matched/shape_ok/shape_mismatch を別集計。head 失敗・chunks_fail・イベント0 は別欄。'
                    '検出した log は receipt で実在を確認。清算の利益は価格が要るため推定しない（est_net_usd 0・未評価）。'
                    '新しい清算単位は作らない（earners 空）。',
        },
    }
