"""ds_scout_thin_backrun_gnosis：Gnosis の薄いプールで大口スワップ直後の逆方向取引（バックラン）を探す scout。

型：notes/sources/nomipoyo.md の thin-pool-backrun。
research レーンの Gnosis で直近 400 ブロックの Swap ログ（V2/V3）を取り、同じプールの前ログから価格が 2% 以上動いたイベントを歪みとして、
その直後 3 ブロック以内に別送信者が逆方向のスワップで戻しているものをバックラン候補にする。
戻し tx の receipt から実測ガスを引き、既知トークンの取引額×歪み率×0.5 で粗利益を概算する。
P25：1件 0.05 ドル以上・同じ送信者で別取引 2 回以上だけを earners に載せる。自己完結。
"""
import time
from collections import defaultdict

import requests

INTERVAL_SEC = 900
ENABLED = True
RELAY = "http://127.0.0.1:8545/research/gnosis"
CALLER = "ds_scout_thin_backrun_gnosis"
HEADERS = {"X-QD-Caller": CALLER, "Content-Type": "application/json"}

V2_SWAP = "0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822"
V3_SWAP = "0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67"

WINDOW_BLOCKS = 400
CHUNK = 50
LOOKFRONT = 3
MIN_DISTORT = 0.02
MIN_RECOVER = 0.005
BLOCKS_PER_DAY = 17280.0  # Gnosis 約5秒ブロック

KNOWN = {
    "0xddafbb505ad214d7b80b1f830fccc89b60fb7a83": (6, 1.0),      # USDC
    "0x4ecaba5870353805a9f068101a40e0f32ed605c6": (6, 1.0),      # USDT
    "0x6a023ccd1ff6f2045c3309768ead9e68f978f6e1": (18, 3000.0),  # WETH（概算）
    "0xaf204776c7245bf4147c2612bf6e5972ee483701": (18, 1.0),     # sDAI
    "0x9c58bacc331c9aa871afd802db6379a98e80cedb": (18, 200.0),   # GNO（概算）
}


def rpc(method, params, timeout=20):
    j = requests.post(RELAY, headers=HEADERS,
                      json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                      timeout=timeout).json()
    if "result" not in j:
        raise RuntimeError(str(j.get("error"))[:160])
    return j["result"]


def _v3_amounts(data):
    h = data[2:] if data.startswith("0x") else data
    if len(h) < 64 * 5:
        return None
    try:
        a0 = int(h[0:64], 16)
        a1 = int(h[64:128], 16)
        sqrtp = int(h[128:192], 16)
    except Exception:
        return None
    if a0 >= 2 ** 255:
        a0 -= 2 ** 256
    if a1 >= 2 ** 255:
        a1 -= 2 ** 256
    return a0, a1, sqrtp


def _tokens(pool, cache):
    if pool in cache:
        return cache[pool]
    res = (None, None)
    try:
        j = requests.post(RELAY, headers=HEADERS,
                          json={"jsonrpc": "2.0", "id": 1, "method": "eth_call",
                                "params": [{"to": pool, "data": "0x0dfe1681"}, "latest"]},
                          timeout=15).json()
        r = j.get("result") or ""
        t0 = "0x" + r[-40:].lower() if len(r) >= 66 else None
        j2 = requests.post(RELAY, headers=HEADERS,
                           json={"jsonrpc": "2.0", "id": 1, "method": "eth_call",
                                 "params": [{"to": pool, "data": "0xd21220a7"}, "latest"]},
                           timeout=15).json()
        r2 = j2.get("result") or ""
        t1 = "0x" + r2[-40:].lower() if len(r2) >= 66 else None
        res = (t0, t1)
    except Exception:
        pass
    cache[pool] = res
    return res


def _gross_usd(ev, t0, t1):
    vals = []
    for tok, net in ((t0, ev["net0"]), (t1, ev["net1"])):
        if not tok:
            continue
        info = KNOWN.get(tok)
        if not info:
            continue
        dec, usd = info
        qty = abs(net) / float(10 ** dec)
        vals.append(qty * usd)
    return max(vals) if vals else 0.0


def step(state):
    errors = 0
    logs = []
    try:
        head = int(rpc("eth_blockNumber", []), 16)
    except Exception:
        return {"errors": 1, "earners": [], "earners_count": 0, "opportunities": 0,
                "est_net_usd": 0.0, "positive": 0, "chain": "gnosis"}

    start = max(0, head - WINDOW_BLOCKS + 1)
    frm = start
    while frm <= head:
        to = min(frm + CHUNK - 1, head)
        try:
            chunk = rpc("eth_getLogs", [{"fromBlock": hex(frm), "toBlock": hex(to),
                                          "topics": [[V2_SWAP, V3_SWAP]]}], timeout=25)
            logs.extend(chunk or [])
        except Exception:
            errors += 1
        frm = to + 1

    pools = defaultdict(list)
    for lg in logs:
        try:
            topics = lg.get("topics") or []
            if not topics:
                continue
            topic0 = topics[0].lower()
            t1 = topics[1].lower() if len(topics) > 1 else None
            bn = int(lg["blockNumber"], 16)
            li = int(lg.get("logIndex", "0x0"), 16)
            pool = lg["address"].lower()
            txh = (lg.get("transactionHash") or "").lower()
            if topic0 == V2_SWAP:
                h = lg["data"][2:]
                if len(h) < 256:
                    continue
                in0 = int(h[0:64], 16)
                in1 = int(h[64:128], 16)
                out0 = int(h[128:192], 16)
                out1 = int(h[192:256], 16)
                net0 = out0 - in0
                net1 = out1 - in1
                a, b = abs(net0), abs(net1)
                price = (b / float(a)) if (a > 0 and b > 0) else None
                pools[pool].append({"block": bn, "log": li, "tx": txh, "sender": t1,
                                    "price": price, "net0": net0, "net1": net1, "kind": "v2"})
            elif topic0 == V3_SWAP:
                parsed = _v3_amounts(lg["data"])
                if not parsed:
                    continue
                a0, a1, sqrtp = parsed
                price = ((sqrtp / float(2 ** 96)) ** 2) if sqrtp > 0 else None
                pools[pool].append({"block": bn, "log": li, "tx": txh, "sender": t1,
                                    "price": price, "net0": a0, "net1": a1, "kind": "v3"})
        except Exception:
            errors += 1

    cache = {}
    cand = defaultdict(list)
    distortions = 0
    backruns = 0
    for pool, evs in pools.items():
        evs.sort(key=lambda e: (e["block"], e["log"]))
        for i in range(1, len(evs)):
            prev = evs[i - 1]
            cur = evs[i]
            if not prev["price"] or not cur["price"]:
                continue
            change = cur["price"] / prev["price"] - 1.0
            if abs(change) < MIN_DISTORT:
                continue
            distortions += 1
            t0, t1 = _tokens(pool, cache)
            for j in range(i + 1, len(evs)):
                nxt = evs[j]
                if nxt["block"] > cur["block"] + LOOKFRONT:
                    break
                if not nxt["price"] or nxt["tx"] == cur["tx"]:
                    continue
                if not nxt["sender"] or nxt["sender"] == cur["sender"]:
                    continue
                ch2 = nxt["price"] / cur["price"] - 1.0
                if (change > 0 and ch2 >= 0) or (change < 0 and ch2 <= 0):
                    continue
                if abs(ch2) < MIN_RECOVER:
                    continue
                gas_usd = 0.0
                sender = nxt["sender"]
                try:
                    rc = rpc("eth_getTransactionReceipt", [nxt["tx"]], timeout=20)
                    if rc:
                        gu = int(rc.get("gasUsed", "0x0"), 16)
                        egp = int(rc.get("effectiveGasPrice", "0x0"), 16)
                        gas_usd = gu * egp / float(10 ** 18)
                        real_sender = (rc.get("from") or "").lower()
                        if real_sender:
                            sender = real_sender
                except Exception:
                    errors += 1
                gross = _gross_usd(nxt, t0, t1)
                if gross <= 0:
                    continue
                est = gross * abs(change) * 0.5 - gas_usd
                backruns += 1
                cand[sender].append({"tx": nxt["tx"], "profit": est, "block": nxt["block"],
                                     "pool": pool, "gas_usd": gas_usd})
                break

    scale = BLOCKS_PER_DAY / float(max(1, WINDOW_BLOCKS))
    earners = []
    excl_single = 0
    excl_small = 0
    for sender, lst in cand.items():
        uniq = {}
        for c in lst:
            uniq[c["tx"]] = c
        lst2 = list(uniq.values())
        good = [c for c in lst2 if c["profit"] >= 0.05]
        excl_small += len(lst2) - len(good)
        if len(good) < 2:
            excl_single += 1
            continue
        prof = sum(c["profit"] for c in good)
        gas_avg = sum(c["gas_usd"] for c in good) / float(len(good))
        earners.append({
            "chain": "gnosis",
            "address": sender,
            "contract": good[0]["pool"],
            "method": "thin-pool backrun (large swap -> reverse swap within %d blocks)" % LOOKFRONT,
            "count_24h": int(round(len(good) * scale)),
            "est_profit_usd_24h": round(prof * scale, 4),
            "gas_usd_avg": round(gas_avg, 6),
            "speed_race": "yes",
            "evidence_tx": [c["tx"] for c in good][-3:],
        })
    earners.sort(key=lambda e: e["est_profit_usd_24h"], reverse=True)
    earners = earners[:10]

    all_c = [c for lst in cand.values() for c in lst]
    return {
        "errors": errors,
        "chain": "gnosis",
        "blocks_scanned": head - start + 1,
        "logs_seen": len(logs),
        "pools_seen": len(pools),
        "distortions": distortions,
        "backruns": backruns,
        "opportunities": len(all_c),
        "est_net_usd": round(sum(c["profit"] for c in all_c), 4),
        "positive": sum(1 for c in all_c if c["profit"] > 0),
        "earners_count": len(earners),
        "excluded_single": excl_single,
        "excluded_small": excl_small,
        "earners": earners,
    }
