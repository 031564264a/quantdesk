"""ds_scout_sonic_63b7_flow: Sonic の確認済み稼ぎ手の取引を bot-tx-forensics の手順で分解する scout。

根拠: notes/earners/sonic-0x63b7028a.md（呼び出し先 0x5543c617…・selector 0xa026383e）と
notes/earners/sonic-0x0c56d614.md（呼び出し先 0xe4ba0871…・selector 0xc67fe489）。
u_earner_follow で sonic-0x63b7028a は価格付き 21 件・+4.83 USD・プラス 71.4%（約 1.8 分で 1 件、約 19 件/日）。
手順: (1)(2) 起点は上の 2 アドレスだけ。(3) ERC20 Transfer ログ（earner が from/to）で取引を抜く。
(4) receipt のトークン増減を DefiLlama の実価格で USD にし、tx.value（ネイティブ S）と実測ガスを引く。
(5) 直近 2 ブロックの全 tx から、earner の tx より前に同じ呼び出し先へ送られた tx を数える。
(7) 結果を earners に返す（サーバーが notes/earners に書く）。署名・送金・ファイル操作はしない。
"""
import time

import requests

INTERVAL_SEC = 900
ENABLED = True

RELAY = "http://127.0.0.1:8545/research/sonic"
CALLER = "ds_scout_sonic_63b7_flow"
CHAIN = "sonic"
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
WS = "0x039e2fb66102314ce7b64ce5ce3e5183bc94ad38"

EARNERS = [
    {"address": "0x63b7028a28b04f5aedd1406718880177e695b220",
     "called": "0x5543c6176feb9b4b179078205d7c29eea2e2d695", "selector": "0xa026383e"},
    {"address": "0x0c56d61464c626d57f5360c865c7bd1edcd09aa3",
     "called": "0xe4ba08712c404042b8eefc3fdf3b603c977500df", "selector": "0xc67fe489"},
]

CHUNK = 4000
MAX_CHUNKS = 4
MAX_RECEIPTS = 14
MAX_CTX_BLOCKS = 2


def rpc(method, params, timeout=25):
    r = requests.post(RELAY, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                      headers={"X-QD-Caller": CALLER}, timeout=timeout)
    j = r.json()
    if j.get("error"):
        raise RuntimeError(str(j["error"])[:160])
    return j.get("result")


def pad(addr):
    return "0x" + "0" * 24 + addr.lower().replace("0x", "")


def scan_logs(from_block, to_block, alts, pos):
    """pos=1: from が alts、pos=2: to が alts。失敗したら chunk を半分にして舐め直す。"""
    out, calls, errors = [], 0, 0
    start = from_block
    size = CHUNK
    while start <= to_block:
        end = min(start + size - 1, to_block)
        topics = [TRANSFER, None, None] if pos == 2 else [TRANSFER, None]
        topics[pos] = alts
        try:
            logs = rpc("eth_getLogs", [{"fromBlock": hex(start), "toBlock": hex(end), "topics": topics}]) or []
        except Exception:
            if size > 500:
                size = max(500, size // 2)
                continue
            errors += 1
            start = end + 1
            continue
        calls += 1
        out.extend(logs)
        start = end + 1
        size = min(CHUNK, size * 2)
    return out, calls, errors


def flow_line(rs):
    tot = {}
    for r in rs:
        for k, v in (r.get("parts") or {}).items():
            tot[k] = tot.get(k, 0.0) + v
    pos = sorted([(v, k) for k, v in tot.items() if v > 0], reverse=True)
    neg = sorted([(v, k) for k, v in tot.items() if v < 0])
    segs = []
    if neg:
        segs.append("支払 " + ", ".join("%s %.4f USD" % (k[:10], v) for v, k in neg[:2]))
    if pos:
        segs.append("受取 " + ", ".join("%s %.4f USD" % (k[:10], v) for v, k in pos[:2]))
    return " / ".join(segs) if segs else "増減なし"


def step(state):
    t0 = time.time()
    if not isinstance(state, dict):
        state = {}
    errors = 0
    rpc_calls = 0
    dec_cache = state.setdefault("decimals", {})

    def left():
        return 55.0 - (time.time() - t0)

    try:
        latest = int(rpc("eth_blockNumber", []), 16)
        rpc_calls += 1
    except Exception:
        return {"errors": 1, "opportunities": 0, "est_net_usd": 0.0, "positive": 0,
                "earners": [], "status": "block_number_failed"}

    from_block = max(0, latest - CHUNK * MAX_CHUNKS + 1)
    alts = [pad(e["address"]) for e in EARNERS]

    outs, c1, e1 = scan_logs(from_block, latest, alts, 1)
    ins, c2, e2 = scan_logs(from_block, latest, alts, 2)
    errors += e1 + e2
    rpc_calls += c1 + c2

    tx_meta = {}
    for lg in outs:
        tp = lg.get("topics") or []
        if len(tp) < 3:
            continue
        h = (lg.get("transactionHash") or "").lower()
        if not h:
            continue
        frm = ("0x" + tp[1][-40:]).lower()
        try:
            bn = int(lg.get("blockNumber") or "0x0", 16)
        except Exception:
            bn = 0
        tx_meta.setdefault(h, {"earner": frm, "block": bn})
    for lg in ins:
        tp = lg.get("topics") or []
        if len(tp) < 3:
            continue
        h = (lg.get("transactionHash") or "").lower()
        if not h:
            continue
        to_ = ("0x" + tp[2][-40:]).lower()
        try:
            bn = int(lg.get("blockNumber") or "0x0", 16)
        except Exception:
            bn = 0
        tx_meta.setdefault(h, {"earner": to_, "block": bn})

    items = sorted(tx_meta.items(), key=lambda kv: kv[1]["block"], reverse=True)[:MAX_RECEIPTS]
    cands = []
    for h, meta in items:
        if left() < 15:
            break
        try:
            rc = rpc("eth_getTransactionReceipt", [h])
            rpc_calls += 1
        except Exception:
            errors += 1
            continue
        if not rc:
            continue
        earner = meta["earner"]
        deltas = {}
        for lg in rc.get("logs") or []:
            tp = lg.get("topics") or []
            if len(tp) < 3 or (tp[0] or "").lower() != TRANSFER:
                continue
            data = lg.get("data") or "0x"
            if len(data) < 66:
                continue
            try:
                frm = ("0x" + tp[1][-40:]).lower()
                to_ = ("0x" + tp[2][-40:]).lower()
                val = int(data[2:66], 16)
            except Exception:
                continue
            tok = (lg.get("address") or "").lower()
            if frm == earner:
                deltas[tok] = deltas.get(tok, 0) - val
            if to_ == earner:
                deltas[tok] = deltas.get(tok, 0) + val
        deltas = {k: v for k, v in deltas.items() if v}
        if not deltas:
            continue
        try:
            gas_wei = int(rc.get("gasUsed") or "0x0", 16) * int(
                rc.get("effectiveGasPrice") or rc.get("gasPrice") or "0x0", 16)
        except Exception:
            gas_wei = 0
        cands.append({"tx": h, "earner": earner, "block": meta["block"],
                      "to": (rc.get("to") or "").lower(),
                      "from": (rc.get("from") or "").lower(),
                      "deltas": deltas, "gas_wei": gas_wei, "value_wei": 0})

    tokens = {WS}
    for c in cands:
        tokens.update(c["deltas"].keys())

    for c in cands:
        if left() < 12:
            break
        tx = None
        try:
            tx = rpc("eth_getTransactionByHash", [c["tx"]])
            rpc_calls += 1
        except Exception:
            errors += 1
        try:
            c["value_wei"] = int((tx or {}).get("value") or "0x0", 16)
        except Exception:
            c["value_wei"] = 0
        if tx:
            c["to"] = (tx.get("to") or c["to"] or "").lower()
            c["from"] = (tx.get("from") or c["from"] or "").lower()

    prices = {}
    try:
        coins = ",".join("%s:%s" % (CHAIN, t) for t in sorted(tokens))
        j = requests.get("https://coins.llama.fi/prices/current/" + coins, timeout=20).json()
        for k, v in (j.get("coins") or {}).items():
            a = k.split(":", 1)[1].lower() if ":" in k else k.lower()
            p = float(v.get("price") or 0)
            if p > 0:
                prices[a] = p
    except Exception:
        errors += 1
    s_price = prices.get(WS, 0.0)

    def dec_of(tok):
        if tok in dec_cache:
            try:
                return int(dec_cache[tok])
            except Exception:
                pass
        d = 18
        try:
            res = rpc("eth_call", [{"to": tok, "data": "0x313ce567"}, "latest"])
            if res and res != "0x":
                d = int(res, 16)
        except Exception:
            pass
        if d < 0 or d > 36:
            d = 18
        dec_cache[tok] = d
        return d

    results = []
    skipped_unpriced = 0
    skipped_other = 0
    for c in cands:
        if c["from"] != c["earner"]:
            skipped_other += 1
            continue
        if c["value_wei"] > 0 and s_price <= 0:
            skipped_unpriced += 1
            continue
        total = 0.0
        parts = {}
        unpriced = False
        for tok, raw in c["deltas"].items():
            p = prices.get(tok, 0.0)
            if p <= 0:
                unpriced = True
                break
            usd = raw / float(10 ** dec_of(tok)) * p
            total += usd
            parts[tok] = round(usd, 8)
        if unpriced:
            skipped_unpriced += 1
            continue
        native_usd = c["value_wei"] / 1e18 * s_price
        gas_usd = c["gas_wei"] / 1e18 * s_price
        net = total - native_usd - gas_usd
        results.append({"tx": c["tx"], "earner": c["earner"], "block": c["block"], "to": c["to"],
                        "net_usd": round(net, 6), "gas_usd": round(gas_usd, 6),
                        "native_in_usd": round(native_usd, 6), "parts": parts})

    ctx = {}
    blocks = []
    for r in sorted(results, key=lambda x: -x["block"]):
        if r["block"] not in blocks:
            blocks.append(r["block"])
        if len(blocks) >= MAX_CTX_BLOCKS:
            break
    for bn in blocks:
        if left() < 8:
            break
        try:
            b = rpc("eth_getBlockByNumber", [hex(bn), True])
            rpc_calls += 1
        except Exception:
            errors += 1
            continue
        txs = (b or {}).get("transactions") or []
        idx = {}
        for i, t in enumerate(txs):
            idx[((t.get("hash") or "").lower())] = i
        for r in results:
            if r["block"] != bn or r["tx"] not in idx:
                continue
            i = idx[r["tx"]]
            same = 0
            for t in txs[:i]:
                if r["to"] and (t.get("to") or "").lower() == r["to"]:
                    same += 1
            ctx[r["tx"]] = {"pos": i, "n_tx_block": len(txs), "before_same_to": same}

    observed_sec = float(latest - from_block + 1)
    try:
        b1 = rpc("eth_getBlockByNumber", [hex(latest), False])
        b0 = rpc("eth_getBlockByNumber", [hex(from_block), False])
        rpc_calls += 2
        dt = int(b1["timestamp"], 16) - int(b0["timestamp"], 16)
        if dt > 0:
            observed_sec = float(dt)
    except Exception:
        errors += 1
    scale = min(86400.0 / max(observed_sec, 60.0), 288.0)

    out_earners = []
    for e in EARNERS:
        addr = e["address"]
        rs = [r for r in results if r["earner"] == addr]
        if not rs:
            continue
        n = len(rs)
        sum_net = sum(r["net_usd"] for r in rs)
        gas_avg = sum(r["gas_usd"] for r in rs) / n
        pos = sum(1 for r in rs if r["net_usd"] > 0)
        cs = [ctx[r["tx"]] for r in rs if r["tx"] in ctx]
        before = sum(1 for c in cs if c["before_same_to"] >= 1)
        if cs:
            speed = "yes" if before * 2 >= len(cs) else "no"
            before_share = round(before / float(len(cs)), 3)
        else:
            speed = "unknown"
            before_share = None
        out_earners.append({
            "chain": CHAIN,
            "address": addr,
            "contract": e["called"],
            "method": "swap(selector %s) を %s に送る。%s" % (e["selector"], e["called"], flow_line(rs)),
            "count_24h": int(round(n * scale)),
            "est_profit_usd_24h": round(sum_net * scale, 4),
            "gas_usd_avg": round(gas_avg, 6),
            "speed_race": speed,
            "evidence_tx": [r["tx"] for r in sorted(rs, key=lambda x: -abs(x["net_usd"]))[:5]],
            "observed_n": n,
            "observed_sum_usd": round(sum_net, 6),
            "positive_share": round(pos / float(n), 3),
            "before_same_to_share": before_share,
        })
    out_earners.sort(key=lambda x: -x["est_profit_usd_24h"])

    samples = []
    for r in sorted(results, key=lambda x: -abs(x["net_usd"]))[:6]:
        samples.append({"tx": r["tx"], "earner": r["earner"], "block": r["block"],
                        "net_usd": r["net_usd"], "gas_usd": r["gas_usd"],
                        "native_in_usd": r["native_in_usd"], "parts": r["parts"],
                        "ctx": ctx.get(r["tx"])})

    return {
        "errors": errors,
        "opportunities": len(results),
        "est_net_usd": round(sum(r["net_usd"] for r in results), 6),
        "positive": sum(1 for r in results if r["net_usd"] > 0),
        "chain": CHAIN,
        "from_block": from_block,
        "latest_block": latest,
        "scanned_blocks": latest - from_block + 1,
        "observed_sec": round(observed_sec, 1),
        "scale_24h": round(scale, 3),
        "rpc_calls": rpc_calls,
        "txs_seen": len(tx_meta),
        "evaluated": len(results),
        "skipped_unpriced": skipped_unpriced,
        "skipped_other_sender": skipped_other,
        "s_price_usd": s_price,
        "earners": out_earners[:10],
        "samples": samples,
        "elapsed_sec": round(time.time() - t0, 2),
    }
