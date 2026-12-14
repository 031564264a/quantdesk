"""ds_scout_polygon_earners：Polygon で「同じ (送信者, 呼び出し先, selector)」を繰り返す主体を探し、
receipt から実際の収支（送信者の ERC20 増減 − ガス代）を測って earners として返す scout。

判定役（notes/judge/latest.md 14:30）の指示 4・5 を反映：
- 素の送金・approve は候補から分離して件数だけ報告する
- receipt 取得数 / 価格取得成功 / ガス取得成功 / 実測純益 / 価格不明数を別々に出す
- 取得失敗を 0 ドルと表示しない（未評価 = null / evaluated=false と実測 0 を区別）
- 観測窓の実数と 24h 外挿（上限 50 倍）を別フィールドに分ける
- est_net_usd には実測だけを入れる（外挿を混ぜない）
自己完結。送信・署名・ファイル操作はしない。
"""
import time
from collections import defaultdict

import requests

INTERVAL_SEC = 900
ENABLED = True
RELAY = "http://127.0.0.1:8545/research/polygon"
CALLER = "ds_scout_polygon_earners"

BLOCKS = 6
MAX_SUBJECTS = 10
TX_PER_SUBJECT = 2
MAX_EXTRAP = 50.0
NATIVE = "0x0d500b1d8e8ef31e21c99d1db9a6444d3adf1270"  # WPOL（Polygon のネイティブ価格の代理）
TRANSFER_TOPIC = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
TRANSFER_LIKE = ("0x", "0xa9059cbb", "0x23b872dd", "0x095ea7b3", "0xa22cb465")


def _int(h):
    try:
        if h is None:
            return 0
        if isinstance(h, int):
            return h
        if h in ("", "0x"):
            return 0
        return int(h, 16)
    except Exception:  # noqa: BLE001
        return 0


def rpc(s, method, params, timeout=15):
    r = s.post(RELAY, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
               headers={"X-QD-Caller": CALLER}, timeout=timeout)
    j = r.json()
    if j.get("error"):
        raise RuntimeError(str(j["error"])[:160])
    return j.get("result")


def dex_price(s, token):
    j = s.get("https://api.dexscreener.com/latest/dex/tokens/" + token, timeout=12).json()
    pairs = [p for p in (j.get("pairs") or []) if p.get("priceUsd")]
    if not pairs:
        return None

    def liq(p):
        try:
            return float((p.get("liquidity") or {}).get("usd") or 0)
        except Exception:  # noqa: BLE001
            return 0.0

    pairs.sort(key=liq, reverse=True)
    try:
        return float(pairs[0]["priceUsd"])
    except Exception:  # noqa: BLE001
        return None


def step(state):
    t0 = time.time()
    s = requests.Session()
    cnt = {"errs": 0, "price_fail": 0, "dec_fail": 0}
    cache = state.setdefault("prices", {})

    def price_of(token):
        tok = (token or "").lower()
        now = time.time()
        c = cache.get(tok)
        if c and now - c.get("ts", 0) < 1800:
            return c.get("price"), c.get("dec")
        p, dec = None, None
        try:
            p = dex_price(s, tok)
        except Exception:  # noqa: BLE001
            cnt["errs"] += 1
            p = None
        if p is None:
            cnt["price_fail"] += 1
        try:
            r = rpc(s, "eth_call", [{"to": tok, "data": "0x313ce567"}, "latest"])
            if r and r != "0x":
                dec = _int(r)
        except Exception:  # noqa: BLE001
            dec = None
        if dec is None:
            if tok == NATIVE:
                dec = 18
            else:
                cnt["dec_fail"] += 1
        cache[tok] = {"ts": now, "price": p, "dec": dec}
        return p, dec

    native_price, _ = price_of(NATIVE)
    gas_ok = native_price is not None

    head, blks, blocks_fail = None, [], 0
    try:
        head = _int(rpc(s, "eth_blockNumber", []))
    except Exception:  # noqa: BLE001
        cnt["errs"] += 1
    if head:
        for i in range(BLOCKS):
            if time.time() - t0 > 40:
                break
            try:
                b = rpc(s, "eth_getBlockByNumber", [hex(head - i), True])
            except Exception:  # noqa: BLE001
                cnt["errs"] += 1
                blocks_fail += 1
                continue
            if b and b.get("transactions"):
                blks.append((head - i, b))
            else:
                blocks_fail += 1

    if not blks:
        return {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": cnt["errs"],
                "earners": [],
                "scanned": {"chain": "polygon", "head": head, "blocks_ok": 0, "blocks_fail": blocks_fail},
                "sec": round(time.time() - t0, 2),
                "note": "ブロックを取得できず未評価（0 ドルではない）"}

    tss = [_int(b.get("timestamp")) for _, b in blks]
    span = max(tss) - min(tss)
    block_sec = round(span / (len(blks) - 1), 3) if len(blks) >= 2 and span > 0 else 2.0
    factor = min(MAX_EXTRAP, 86400.0 / max(1.0, block_sec * len(blks)))

    subj = defaultdict(lambda: {"count": 0, "txs": []})
    total_txs, transfer_txs = 0, 0
    for bn, blk in blks:
        for tx in blk.get("transactions") or []:
            total_txs += 1
            frm = (tx.get("from") or "").lower()
            to = (tx.get("to") or "").lower()
            if not frm or not to:
                continue
            inp = (tx.get("input") or "0x").lower()
            sel = inp[:10] if inp else "0x"
            if sel in TRANSFER_LIKE:
                transfer_txs += 1
                continue
            e = subj[(frm, to, sel)]
            e["count"] += 1
            if len(e["txs"]) < TX_PER_SUBJECT:
                e["txs"].append(tx)

    repeated = sorted([kv for kv in subj.items() if kv[1]["count"] >= 2],
                      key=lambda kv: kv[1]["count"], reverse=True)
    ranked = repeated[:MAX_SUBJECTS]

    earners, meas_total, positive, evaluated_n = [], 0.0, 0, 0
    for (frm, to, sel), v in ranked:
        if time.time() - t0 > 50:
            break
        obs_net, gas_sum, ok, unpriced = 0.0, 0.0, 0, 0
        ev = []
        for tx in v["txs"]:
            if time.time() - t0 > 52:
                break
            try:
                rc = rpc(s, "eth_getTransactionReceipt", [tx["hash"]])
            except Exception:  # noqa: BLE001
                cnt["errs"] += 1
                continue
            if not rc:
                continue
            ok += 1
            ev.append(tx["hash"])
            gas_usd = 0.0
            if gas_ok:
                gas_wei = _int(rc.get("gasUsed")) * _int(rc.get("effectiveGasPrice") or tx.get("gasPrice"))
                gas_usd = (gas_wei / 1e18) * native_price
            gas_sum += gas_usd
            delta = defaultdict(int)
            for lg in rc.get("logs") or []:
                tp = lg.get("topics") or []
                if len(tp) < 3 or (tp[0] or "").lower() != TRANSFER_TOPIC:
                    continue
                a = ("0x" + tp[1][-40:]).lower()
                b = ("0x" + tp[2][-40:]).lower()
                if a != frm and b != frm:
                    continue
                tok = (lg.get("address") or "").lower()
                val = _int(lg.get("data"))
                if val == 0:
                    continue
                if a == frm:
                    delta[tok] -= val
                if b == frm:
                    delta[tok] += val
            usd, unp = 0.0, 0
            for tok, val in delta.items():
                if val == 0:
                    continue
                p, dec = price_of(tok)
                if p is None or not dec:
                    unp += 1
                    continue
                usd += (val / (10 ** dec)) * p
            unpriced += unp
            obs_net += usd - gas_usd

        evaluated = bool(ok > 0 and unpriced == 0 and gas_ok)
        per_tx = (obs_net / ok) if (ok and gas_ok) else None
        count_24h = int(round(v["count"] * factor))
        if evaluated:
            evaluated_n += 1
            meas_total += per_tx
            if per_tx > 0:
                positive += 1
        earners.append({
            "chain": "polygon",
            "address": frm,
            "contract": to,
            "method": "selector " + sel,
            "count_observed": v["count"],
            "window_blocks": len(blks),
            "count_24h": count_24h,
            "extrapolated": True,
            "est_profit_usd_observed_tx": round(per_tx, 6) if per_tx is not None else None,
            "est_profit_usd_24h": round(per_tx * count_24h, 4) if (evaluated and per_tx is not None) else None,
            "evaluated": evaluated,
            "receipts_ok": ok,
            "receipts_tried": len(v["txs"]),
            "unpriced_tokens": unpriced,
            "gas_usd_avg": round(gas_sum / ok, 6) if ok else None,
            "gas_priced": gas_ok,
            "speed_race": "unknown",
            "detect_block": head,
            "evidence_tx": ev,
        })

    return {
        "opportunities": len(ranked),
        "est_net_usd": round(meas_total, 6),
        "positive": positive,
        "errors": cnt["errs"],
        "earners": earners,
        "scanned": {
            "chain": "polygon", "head": head, "blocks_ok": len(blks), "blocks_fail": blocks_fail,
            "block_sec": block_sec, "factor": round(factor, 2), "total_txs": total_txs,
            "transfer_like_txs": transfer_txs, "subjects_total": len(subj),
            "subjects_repeated_total": len(repeated), "subjects_evaluated": evaluated_n,
            "unpriced_tokens_total": sum(e["unpriced_tokens"] for e in earners),
            "price_fail": cnt["price_fail"], "decimals_fail": cnt["dec_fail"], "gas_priced": gas_ok,
        },
        "sec": round(time.time() - t0, 2),
        "note": "Polygon の反復 (送信者, 呼び出し先, selector) を research レーンで観測。素の送金・approve は除外し件数のみ。"
                "receipts_ok/tried と unpriced_tokens を分離し、価格・ガスが取れないものは 0 ドルでなく未評価 (null)。"
                "est_net_usd は実測の合計のみ（外挿は est_profit_usd_24h 側、上限50倍）。送信・署名はしない。",
    }
