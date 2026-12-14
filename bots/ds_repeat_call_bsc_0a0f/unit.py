"""ds_repeat_call_bsc_0a0f（runner の単位）：BSC の稼ぎ手を 200 ブロックずつ走査し、まねたときの純益を測る。

判定 2026-12-14 18:20 の指示（BSC の eth_getLogs は直近 250 ブロックまでしか返さないので、走査を 1 回
200 ブロック以内に分ける）を、同じ制限で logs 0・txs_checked 0 のままだったこの単位に適用した。
稼ぎ手 0x0a0f9f7b…（notes/earners/bsc-0x0a0f9f7b.md、u_earner_follow で plausible・12/12 件・中央値 +0.035 ドル）
が 0x278d858f… に出す取引を拾い、receipt の ERC20 純増 × 実価格 − 実測ガス で純益を推定する。自己完結。
"""
import time

import requests

INTERVAL_SEC = 900
ENABLED = True

CALLER = "ds_repeat_call_bsc_0a0f"
RELAY = "http://127.0.0.1:8545/paper/bsc"
EARNER = "0x0a0f9f7b288f4e0680a5277bec5c4e9a8d119126"
TARGETS = ("0x278d858f05b94576c1e6f73285886876ff6ef8d2",)
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
WBNB = "0xbb4cdb9cbd36b01bd1cbaebf2de08d9173bc095c"  # ガス代の実価格（BNB）の代理

CHUNK = 200        # BSC の getLogs 上限 250 より小さく割る
MAX_CHUNKS = 10    # 1 回で最大 2,000 ブロック（約 1.7 時間）
BLOCK_SCAN = 5     # 直近ブロックは全取引で走査（イベントを出さない呼び出しの保険）
MAX_TXS = 24
MAX_DONE = 400

_id = 0


def rpc(method, params):
    global _id
    _id += 1
    r = requests.post(RELAY,
                      json={"jsonrpc": "2.0", "id": _id, "method": method, "params": params},
                      headers={"X-QD-Caller": CALLER}, timeout=25)
    j = r.json()
    if "error" in j:
        raise RuntimeError(str(j["error"])[:160])
    return j["result"]


def llama_prices(tokens):
    """実価格と小数桁（api.llama.fi）。取れないトークンは no_price として除外する。"""
    out = {}
    addrs = list(dict.fromkeys([WBNB] + list(tokens)))
    for i in range(0, len(addrs), 40):
        part = addrs[i:i + 40]
        url = "https://coins.llama.fi/prices/current/" + ",".join("bsc:" + a for a in part)
        try:
            j = requests.get(url, timeout=20).json()
        except Exception:  # noqa: BLE001
            continue
        for k, v in (j.get("coins") or {}).items():
            a = k.split(":")[-1].lower()
            try:
                out[a] = (float(v["price"]), int(v.get("decimals", 18)))
            except Exception:  # noqa: BLE001
                continue
    return out


def flows_of(receipt):
    """receipt の ERC20 Transfer から、稼ぎ手の受け取り／支払いをトークンごとに集計する。"""
    recv, sent = {}, {}
    for lg in (receipt.get("logs") or []):
        tp = lg.get("topics") or []
        if len(tp) < 3 or (tp[0] or "").lower() != TRANSFER:
            continue
        tok = (lg.get("address") or "").lower()
        frm = "0x" + tp[1][-40:].lower()
        to = "0x" + tp[2][-40:].lower()
        try:
            val = int(tp[3], 16) if len(tp) > 3 else int(lg.get("data") or "0x0", 16)
        except Exception:  # noqa: BLE001
            continue
        if to == EARNER:
            recv[tok] = recv.get(tok, 0) + val
        if frm == EARNER:
            sent[tok] = sent.get(tok, 0) + val
    return recv, sent


def step(state):
    t0 = time.time()
    errors = 0
    excluded = {}
    head = int(rpc("eth_blockNumber", []), 16)

    # 走査範囲：cursor から前進。大きく遅れたら取りこぼしを記録して飛ばす。
    cur = state.get("cursor")
    if not isinstance(cur, int) or cur < 0 or cur > head:
        cur = max(head - CHUNK * 6, 0)
    if head - cur > CHUNK * 40:
        state["skipped_blocks"] = state.get("skipped_blocks", 0) + (head - CHUNK * 6 - cur)
        cur = head - CHUNK * 6
    end = min(cur + CHUNK * MAX_CHUNKS - 1, head)

    hashes, seen = [], set()
    logs_n = 0
    chunks_ok = 0
    ch = cur
    while ch <= end:
        hi = min(ch + CHUNK - 1, end)
        got = False
        for tgt in TARGETS:
            try:
                res = rpc("eth_getLogs", [{"address": tgt, "fromBlock": hex(ch), "toBlock": hex(hi)}])
            except Exception:  # noqa: BLE001
                continue
            got = True
            for lg in (res or []):
                logs_n += 1
                h = (lg.get("transactionHash") or "").lower()
                if h and h not in seen:
                    seen.add(h)
                    hashes.append(h)
        if got:
            chunks_ok += 1
        else:
            errors += 1
        ch = hi + 1

    # 直近ブロックの全取引走査（対象コントラクトがイベントを出さない場合の保険）
    lo = max(head - BLOCK_SCAN + 1, 0)
    for b in range(head, lo - 1, -1):
        try:
            blk = rpc("eth_getBlockByNumber", [hex(b), True]) or {}
        except Exception:  # noqa: BLE001
            errors += 1
            continue
        for tx in (blk.get("transactions") or []):
            if (tx.get("from") or "").lower() == EARNER:
                h = (tx.get("hash") or "").lower()
                if h and h not in seen:
                    seen.add(h)
                    hashes.append(h)

    # 前の回に数えた取引は二重計上しない
    done = state.setdefault("done", [])
    done_set = set(done)
    fresh = [h for h in hashes if h not in done_set]
    if len(fresh) > MAX_TXS:
        excluded["over_cap"] = len(fresh) - MAX_TXS
        fresh = fresh[:MAX_TXS]

    rows = []
    for h in fresh:
        try:
            tx = rpc("eth_getTransactionByHash", [h])
            if not tx:
                continue
            if (tx.get("from") or "").lower() != EARNER:
                excluded["sender_not_earner"] = excluded.get("sender_not_earner", 0) + 1
                continue
            rc = rpc("eth_getTransactionReceipt", [h])
            if not rc:
                excluded["no_receipt"] = excluded.get("no_receipt", 0) + 1
                continue
        except Exception:  # noqa: BLE001
            errors += 1
            continue
        recv, sent = flows_of(rc)
        gas_used = int(rc.get("gasUsed") or "0x0", 16)
        gp = rc.get("effectiveGasPrice") or tx.get("gasPrice") or "0x0"
        rows.append({
            "tx": h,
            "block": int(rc.get("blockNumber") or tx.get("blockNumber") or "0x0", 16),
            "selector": (tx.get("input") or "0x")[:10],
            "recv": recv, "sent": sent,
            "gas_wei": gas_used * int(gp, 16),
            "value_wei": int(tx.get("value") or "0x0", 16),
        })
        done.append(h)

    state["done"] = done[-MAX_DONE:]
    state["cursor"] = end + 1

    need = set()
    for r in rows:
        need |= set(r["recv"]) | set(r["sent"])
    px = llama_prices(sorted(need))
    native = px.get(WBNB, (None, 18))[0]
    state["native_price_usd"] = native

    opportunities = 0
    positive = 0
    total = 0.0
    won = lost = unknown = 0
    races = []
    for r in rows:
        if native is None:
            excluded["no_native_price"] = excluded.get("no_native_price", 0) + 1
            continue
        vin = vout = 0.0
        ok = True
        for tok, amt in r["recv"].items():
            p = px.get(tok)
            if not p:
                ok = False
                break
            vin += amt / 10 ** p[1] * p[0]
        if ok:
            for tok, amt in r["sent"].items():
                p = px.get(tok)
                if not p:
                    ok = False
                    break
                vout += amt / 10 ** p[1] * p[0]
        if not ok:
            excluded["no_price"] = excluded.get("no_price", 0) + 1
            continue
        gas_usd = r["gas_wei"] / 1e18 * native
        native_out = r["value_wei"] / 1e18 * native
        net = vin - vout - native_out - gas_usd
        opportunities += 1
        total += net
        if net > 0:
            positive += 1
        lag = head - r["block"]
        race = "won" if lag <= 0 else ("unknown" if lag == 1 else "lost")
        if race == "won":
            won += 1
        elif race == "lost":
            lost += 1
        else:
            unknown += 1
        races.append({"tx": r["tx"], "detect_block": head, "winner_block": r["block"],
                      "lag_blocks": lag, "race": race, "selector": r["selector"],
                      "in_usd": round(vin, 6), "out_usd": round(vout, 6),
                      "gas_usd": round(gas_usd, 9), "net_usd": round(net, 6),
                      "stage": "net_positive" if net > 0 else "net_not_positive"})

    return {
        "chain": "bsc",
        "earner": EARNER,
        "targets": list(TARGETS),
        "head": head,
        "range": [cur, end],
        "chunk_size": CHUNK,
        "chunks_ok": chunks_ok,
        "logs": logs_n,
        "txs_seen": len(hashes),
        "txs_checked": len(rows),
        "priced": opportunities,
        "excluded": excluded,
        "native_price_usd": native,
        "races": races[-10:],
        "won": won,
        "lost": lost,
        "unknown": unknown,
        "opportunities": opportunities,
        "est_net_usd": round(total, 6),
        "positive": positive,
        "errors": errors,
        "sec": round(time.time() - t0, 2),
    }
