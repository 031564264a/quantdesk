"""ds_scout_polygon_earners（scout の単位）：Polygon の直近ブロックを research レーンで読み、
同じ (送信者, 呼び出し先, selector) を繰り返す主体を、receipt の ERC20 出入りと実ガス代で採点する。

判定 2026-12-14 14:05 の指示 4・5 への対応：
- 素の transfer / approve 系は利益候補から分離し、件数だけ別に数える（送金の繰り返しを利益と誤認しない）。
- 価格・ガスが取れなかった tx は 0 ドルでなく未評価(null)にし、実測 0 と区別する。
- 40 ブロックの実測値（est_profit_usd_observed）と 24h 外挿（est_profit_usd_24h、上限 50 倍）を別欄にする。
- 過去の証拠取引を持ち越し、同じ (送信者, 呼び出し先, 関数) の反復を次の回にも receipt で確かめる。
送信・署名はしない。中継の research レーンだけを読み、外部は geckoterminal の価格だけ。
"""
import time

import requests

INTERVAL_SEC = 900
ENABLED = True
RELAY = "http://127.0.0.1:8545"
CALLER = "ds_scout_polygon_earners"
CHAIN = "polygon"
LANE = "research"

WINDOW_BLOCKS = 40
MAX_TXS = 3000
MAX_SUBJECTS_EVAL = 8
RECEIPTS_PER_SUBJECT = 3
MAX_CARRY_CHECK = 6
CARRY_KEEP = 24
FACTOR_CAP = 50.0
MIN_REPEAT = 2

TRANSFER_TOPIC = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
WPOL = "0x0d500b1d8e8ef31e21c99d1db9a6444d3adf1270"
PLAIN_SELECTORS = {
    "0xa9059cbb": "transfer",
    "0x23b872dd": "transferFrom",
    "0x095ea7b3": "approve",
    "0x39509351": "increaseAllowance",
    "0xa22cb465": "setApprovalForAll",
    "0x42842e0e": "safeTransferFrom",
    "0xb88d4fde": "safeTransferFrom(bytes)",
    "0xf242432a": "safeBatchTransferFrom",
    "0x2eb2c2d6": "safeBatchTransferFrom(bytes)",
}

_PRICE = {}
_DEC = {}


def _rpc(method, params, timeout=25):
    r = requests.post(
        "%s/%s/%s" % (RELAY, LANE, CHAIN),
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        headers={"X-QD-Caller": CALLER},
        timeout=timeout,
    )
    j = r.json()
    if isinstance(j, dict) and j.get("error"):
        raise RuntimeError(str(j["error"])[:160])
    return j.get("result")


def _int(h, default=0):
    try:
        return int(h, 16)
    except Exception:
        return default


def _price(token):
    t = (token or "").lower()
    if not t:
        return None
    if t in _PRICE:
        return _PRICE[t]
    p = None
    try:
        j = requests.get(
            "https://api.geckoterminal.com/api/v2/simple/networks/polygon_pos/token_price/" + t,
            timeout=15,
        ).json()
        v = ((j.get("data") or {}).get("attributes") or {}).get("token_prices", {}).get(t)
        if v not in (None, ""):
            p = float(v)
    except Exception:
        p = None
    _PRICE[t] = p
    return p


def _decimals(token):
    t = (token or "").lower()
    if not t:
        return None
    if t in _DEC:
        return _DEC[t]
    d = None
    try:
        r = _rpc("eth_call", [{"to": t, "data": "0x313ce567"}, "latest"], timeout=15)
        if r and r != "0x":
            v = int(r, 16)
            if 0 <= v <= 36:
                d = v
    except Exception:
        d = None
    _DEC[t] = d
    return d


def _eval_tx(tx_hash, sender, gas_wei, value_wei):
    """1つの取引の実測（送信者の ERC20 出入り × 価格 − 実ガス代）。取れなければ ok=False。"""
    out = {"tx": tx_hash, "ok": False, "reason": "unknown"}
    try:
        r = _rpc("eth_getTransactionReceipt", [tx_hash])
    except Exception:
        out["reason"] = "rpc_fail"
        return out
    if not r:
        out["reason"] = "receipt_missing"
        return out

    sender = (sender or "").lower()
    paid, recv = {}, {}
    for lg in r.get("logs") or []:
        topics = lg.get("topics") or []
        if len(topics) < 3 or (topics[0] or "").lower() != TRANSFER_TOPIC:
            continue
        try:
            val = int(lg.get("data") or "0x0", 16)
        except Exception:
            continue
        if val <= 0:
            continue
        tok = (lg.get("address") or "").lower()
        frm = "0x" + topics[1][-40:].lower()
        to = "0x" + topics[2][-40:].lower()
        if frm == sender:
            paid[tok] = paid.get(tok, 0) + val
        elif to == sender:
            recv[tok] = recv.get(tok, 0) + val

    gas_used = _int(r.get("gasUsed"))
    gp = _int(r.get("effectiveGasPrice")) or gas_wei
    pol = _price(WPOL)
    gas_usd = None
    if gas_used and gp and pol:
        gas_usd = gas_used * gp / 1e18 * pol

    unknown = []
    recv_usd = 0.0
    for tok, raw in recv.items():
        d = _decimals(tok)
        p = _price(tok)
        if d is None or p is None:
            unknown.append(tok)
            continue
        recv_usd += raw / (10 ** d) * p
    paid_usd = 0.0
    for tok, raw in paid.items():
        d = _decimals(tok)
        p = _price(tok)
        if d is None or p is None:
            unknown.append(tok)
            continue
        paid_usd += raw / (10 ** d) * p
    if value_wei:
        if pol:
            paid_usd += value_wei / 1e18 * pol
        else:
            unknown.append("native")

    if unknown or gas_usd is None:
        out["reason"] = "unpriced"
        out["unpriced_tokens"] = sorted(set(unknown))[:5]
        out["gas_usd"] = None if gas_usd is None else round(gas_usd, 6)
        return out

    gross = recv_usd - paid_usd
    out.update({
        "ok": True,
        "gross_usd": round(gross, 6),
        "gas_usd": round(gas_usd, 6),
        "net_usd": round(gross - gas_usd, 6),
        "recv_tokens": len(recv),
        "paid_tokens": len(paid),
    })
    return out


def step(state):
    t0 = time.time()
    errors = 0

    try:
        gas_wei = _int(_rpc("eth_gasPrice", []))
    except Exception:
        gas_wei = 0
        errors += 1

    head = None
    for _ in range(2):
        try:
            head = _int(_rpc("eth_blockNumber", []))
            if head:
                break
        except Exception:
            errors += 1
        head = None
    if not head:
        return {"errors": errors, "opportunities": 0, "est_net_usd": 0.0, "positive": 0,
                "measured": False, "earners": [],
                "note": "head が取れず走査できなかった（未評価であって 0 ドルではない）"}

    start = max(0, head - WINDOW_BLOCKS + 1)
    blocks_ok, blocks_fail, txs_seen = 0, 0, 0
    ts_first, ts_last = None, None
    groups, callers, plain_subjects, plain_by_sel = {}, {}, set(), {}

    for bn in range(start, head + 1):
        if txs_seen >= MAX_TXS or time.time() - t0 > 30:
            break
        try:
            b = _rpc("eth_getBlockByNumber", [hex(bn), True])
        except Exception:
            blocks_fail += 1
            errors += 1
            continue
        if not b:
            blocks_fail += 1
            continue
        blocks_ok += 1
        ts = _int(b.get("timestamp"))
        if ts:
            if ts_first is None:
                ts_first = ts
            ts_last = ts
        for tx in b.get("transactions") or []:
            if not isinstance(tx, dict):
                continue
            txs_seen += 1
            frm = (tx.get("from") or "").lower()
            to = (tx.get("to") or "").lower()
            inp = tx.get("input") or "0x"
            sel = inp[:10].lower() if len(inp) >= 10 else "0x"
            if not frm or not to:
                continue
            if sel in PLAIN_SELECTORS or inp in ("0x", "0x0", ""):
                plain_subjects.add((frm, to, sel))
                plain_by_sel[sel] = plain_by_sel.get(sel, 0) + 1
                continue
            key = (frm, to, sel)
            g = groups.get(key)
            if g is None:
                g = groups[key] = {"count": 0, "items": []}
            g["count"] += 1
            if len(g["items"]) < 6:
                g["items"].append((tx.get("hash"), _int(tx.get("value"))))
            callers.setdefault((to, sel), set()).add(frm)

    repeated = [(k, g) for k, g in groups.items() if g["count"] >= MIN_REPEAT]
    repeated.sort(key=lambda kv: (-kv[1]["count"], kv[0][0]))

    earners = []
    nets = []
    receipts_ok = receipts_tried = unpriced_txs = 0
    gas_usd_all = []

    for (frm, to, sel), g in repeated[:MAX_SUBJECTS_EVAL]:
        if time.time() - t0 > 45:
            break
        items = [it for it in g["items"] if it[0]][-RECEIPTS_PER_SUBJECT:]
        ok_nets, ok_gas, unpriced, tried = [], [], 0, 0
        evidences = []
        for h, v in items:
            tried += 1
            res = _eval_tx(h, frm, gas_wei, v)
            evidences.append(h)
            if res.get("ok"):
                ok_nets.append(res["net_usd"])
                ok_gas.append(res["gas_usd"])
            elif res.get("reason") == "unpriced":
                unpriced += 1
        receipts_tried += tried
        receipts_ok += len(ok_nets)
        unpriced_txs += unpriced
        measured = round(sum(ok_nets), 6) if ok_nets else None
        if measured is not None:
            nets.extend(ok_nets)
        if ok_gas:
            gas_usd_all.extend(ok_gas)
        contenders = len(callers.get((to, sel), ()))
        earners.append({
            "chain": CHAIN,
            "address": frm,
            "contract": to,
            "method": "selector " + sel,
            "count_observed": g["count"],
            "window_blocks": blocks_ok,
            "evaluated": measured is not None,
            "receipts_ok": len(ok_nets),
            "receipts_tried": tried,
            "unpriced_txs": unpriced,
            "est_profit_usd_observed": measured,
            "est_profit_usd_observed_tx": round(measured / len(ok_nets), 6) if ok_nets else None,
            "gas_usd_avg": round(sum(ok_gas) / len(ok_gas), 6) if ok_gas else None,
            "contenders": contenders,
            "speed_race": "yes" if contenders >= 2 else "unknown",
            "race": {"contested": max(0, contenders - 1), "won": 0, "lost": 0, "unknown": max(0, contenders - 1)},
            "evidence_tx": evidences,
            "detect_block": head,
            "winner_block": None,
            "winner_tx_index": None,
        })

    block_sec = 0.0
    if blocks_ok > 1 and ts_first and ts_last and ts_last > ts_first:
        block_sec = (ts_last - ts_first) / (blocks_ok - 1)
    obs_sec = block_sec * blocks_ok if block_sec else 0.0
    factor = min(86400.0 / obs_sec, FACTOR_CAP) if obs_sec > 0 else None

    for e in earners:
        if factor and e["count_observed"]:
            e["count_24h"] = int(round(e["count_observed"] * factor))
        else:
            e["count_24h"] = None
        e["extrapolated"] = e["count_24h"] is not None
        if e["est_profit_usd_observed"] is None or factor is None:
            e["est_profit_usd_24h"] = None
        else:
            e["est_profit_usd_24h"] = round(e["est_profit_usd_observed"] * factor, 4)

    def _key(e):
        v = e.get("est_profit_usd_observed")
        return (0 if v is not None else 1, -(v or 0.0), -e["count_observed"])

    earners.sort(key=_key)
    top = earners[:10]

    carry = state.get("carry") or []
    seen = {c.get("tx") for c in carry}
    for e in top:
        for h in e["evidence_tx"]:
            if h and h not in seen:
                carry.append({"address": e["address"], "contract": e["contract"],
                              "method": e["method"], "tx": h})
                seen.add(h)
    carry = carry[-CARRY_KEEP:]
    state["carry"] = carry

    rev = {"checked": 0, "ok": 0, "net_usd": None, "items": []}
    if carry:
        pos = state.get("carry_pos", 0) % len(carry)
        batch = (carry + carry)[pos:pos + MAX_CARRY_CHECK]
        state["carry_pos"] = pos + MAX_CARRY_CHECK
        for item in batch:
            if time.time() - t0 > 50:
                break
            res = _eval_tx(item["tx"], item["address"], gas_wei, 0)
            rev["checked"] += 1
            if res.get("ok"):
                rev["ok"] += 1
                rev["items"].append({"address": item["address"], "contract": item["contract"],
                                     "method": item["method"], "tx": item["tx"],
                                     "net_usd": res["net_usd"]})
        if rev["items"]:
            rev["net_usd"] = round(sum(i["net_usd"] for i in rev["items"]), 6)

    cum = state.setdefault("cum", {"checks": 0, "ok": 0})
    cum["checks"] += rev["checked"]
    cum["ok"] += rev["ok"]

    plain_top = sorted(plain_by_sel.items(), key=lambda kv: -kv[1])[:5]

    return {
        "errors": errors,
        "opportunities": len(earners),
        "est_net_usd": round(sum(nets), 6) if nets else 0.0,
        "positive": sum(1 for v in nets if v > 0),
        "measured": bool(nets),
        "earners": top,
        "reverified": rev,
        "reverified_cumulative": cum,
        "scanned": {
            "chain": CHAIN,
            "head": head,
            "from_block": start,
            "blocks_ok": blocks_ok,
            "blocks_fail": blocks_fail,
            "block_sec": round(block_sec, 3) if block_sec else None,
            "obs_sec": round(obs_sec, 1) if obs_sec else None,
            "factor_24h": round(factor, 2) if factor else None,
            "factor_cap": FACTOR_CAP,
            "txs_seen": txs_seen,
            "subjects_total": len(groups),
            "subjects_repeated": len(repeated),
            "subjects_evaluated": len(earners),
            "subjects_unevaluated": max(0, len(repeated) - len(earners)),
            "receipts_ok": receipts_ok,
            "receipts_tried": receipts_tried,
            "unpriced_txs": unpriced_txs,
            "gas_usd_avg": round(sum(gas_usd_all) / len(gas_usd_all), 6) if gas_usd_all else None,
            "gas_priced": bool(gas_usd_all),
            "plain_txs_excluded": sum(plain_by_sel.values()),
            "plain_subjects_excluded": len(plain_subjects),
            "plain_selectors_top": plain_top,
            "earners_positive": sum(1 for e in earners if (e["est_profit_usd_observed"] or 0) > 0),
        },
        "sec": round(time.time() - t0, 2),
        "note": "Polygon の反復 (送信者, 呼び出し先, selector) を research レーンで観測。素の transfer/approve は"
                "利益候補から外して件数だけ別に数える。純益は receipt の ERC20 出入り×geckoterminal 価格−実ガス代で、"
                "価格・ガスが取れない tx は 0 ドルでなく未評価（receipts_ok/tried・unpriced_txs で分離）。"
                "ネイティブ送金の内部送金・unwrap は見えないので過小評価側。実測は est_profit_usd_observed、"
                "24h は観測窓からの外挿（factor 上限 50 倍、extrapolated=true）。送信・署名はしない。",
    }
