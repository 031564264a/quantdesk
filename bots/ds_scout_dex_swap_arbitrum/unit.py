"""ds_scout_dex_swap_arbitrum（scout・fix 2026-12-14 09:05 JST）：Arbitrum の Swap ログから、同じ主体が繰り返し利益を出している相手を探す。

Opus 判定 2026-12-14 08:20 の指示 1〜4 をそのまま実装（新しい手口ではない）。
 1. receipt の全ての ERC20 Transfer を、tx.from と tx.to を合わせた主体の増減としてトークンごとに集計
 2. 「WETH/USDC/USDC.e/USDT 以外の増減がゼロ」かつ「それらの増加 − 実測ガス > 0」の取引だけを裁定と数える
 3. 同じプールを同じブロックで触った他の利益取引と transactionIndex を比べて race（won/lost/unknown）を出す
 4. 1 回 1,000 ドル超は suspect として earners に入れない
自己完結。送信・署名・鍵・ファイル操作はしない。読むのは中継 research レーンと coins.llama.fi だけ。
"""
import time

import requests

INTERVAL_SEC = 1800
ENABLED = True

RELAY = "http://127.0.0.1:8545"
CALLER = "ds_scout_dex_swap_arbitrum"
CHAIN = "arbitrum"

SWAP_V3 = "0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67"
SWAP_V2 = "0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822"
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"

WETH = "0x82af49447d8a07e3bd95bd0d56f35241523fbab1"
BASE = {
    WETH: "WETH",
    "0xaf88d065e77c8cc2239327c5edb3a432268e5831": "USDC",
    "0xff970a61a04b1ca14834a43f5de4533ebddb5cc8": "USDC.e",
    "0xfd086bc7cd5c481dcc9c85ebe478a1c0b69fcbb9": "USDT",
}
DUST_USD = 0.01
SUSPECT_USD = 1000.0
WINDOW_BLOCKS = 300
MAX_TX = 8
HIST_SEC = 86400


def rpc(method, params, timeout=25):
    r = requests.post(
        "%s/research/%s" % (RELAY, CHAIN),
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        headers={"X-QD-Caller": CALLER},
        timeout=timeout,
    )
    try:
        j = r.json()
    except Exception:
        raise RuntimeError("bad json from relay")
    if not isinstance(j, dict) or "error" in j:
        msg = "rpc error"
        if isinstance(j, dict) and isinstance(j.get("error"), dict):
            msg = j["error"].get("message", msg)
        raise RuntimeError(msg)
    return j.get("result")


def fetch_prices(addrs, state):
    """coins.llama.fi の現在価格（10 分キャッシュ）。"""
    px = state.setdefault("px", {})
    missing = [a.lower() for a in addrs if a.lower() not in px]
    if missing and time.time() - float(state.get("px_ts", 0)) > 600:
        try:
            keys = ",".join("%s:%s" % (CHAIN, a) for a in missing[:40])
            j = requests.get("https://coins.llama.fi/prices/current/" + keys, timeout=20).json()
            for k, v in (j.get("coins") or {}).items():
                try:
                    px[k.split(":")[-1].lower()] = float(v.get("price") or 0.0)
                except Exception:  # noqa: BLE001
                    pass
            state["px_ts"] = time.time()
        except Exception:  # noqa: BLE001
            pass
    return px


def dec_of(token, state, err):
    d = state.setdefault("dec", {})
    if token in d:
        return d[token]
    v = 18
    try:
        r = rpc("eth_call", [{"to": token, "data": "0x313ce567"}, "latest"], timeout=15)
        v = int(r, 16)
        if v > 36:
            v = 18
    except Exception:  # noqa: BLE001
        err[0] += 1
    d[token] = v
    return v


def step(state):
    now = int(time.time())
    t0 = time.time()
    err = [0]
    scanned = {"from": 0, "to": 0, "swap_logs": 0, "candidates": 0, "analyzed": 0,
               "skipped_other_token": 0, "suspect": 0, "unvalued": 0, "no_receipt": 0}

    try:
        head = int(rpc("eth_blockNumber", []), 16)
    except Exception:  # noqa: BLE001
        return {"errors": 1, "opportunities": 0, "est_net_usd": 0.0, "positive": 0,
                "earners": [], "scanned": scanned,
                "note": "blockNumber が取れない（research レーンの -32005 容量切れの可能性）"}

    frm = head - WINDOW_BLOCKS + 1
    scanned["from"], scanned["to"] = frm, head
    try:
        logs = rpc("eth_getLogs", [{"fromBlock": hex(frm), "toBlock": hex(head),
                                     "topics": [[SWAP_V3, SWAP_V2]]}], timeout=45)
    except Exception:  # noqa: BLE001
        logs = []
        err[0] += 1
    logs = logs or []
    scanned["swap_logs"] = len(logs)

    order = []
    hb = {}
    for lg in logs:
        h = (lg.get("transactionHash") or "").lower()
        if not h:
            continue
        if h not in hb:
            order.append(h)
            hb[h] = int(lg.get("blockNumber", "0x0"), 16)
    cand = order[-MAX_TX:]
    scanned["candidates"] = len(cand)
    if not cand:
        return {"errors": err[0], "opportunities": 0, "est_net_usd": 0.0, "positive": 0,
                "earners": [], "scanned": scanned,
                "note": "Swap ログ 0 件（窓 %d ブロック）。次回もゼロなら topics と窓を疑う" % WINDOW_BLOCKS}

    txinfo = {}
    for bn in sorted(set(hb[h] for h in cand))[:6]:
        try:
            blk = rpc("eth_getBlockByNumber", [hex(bn), True], timeout=35)
        except Exception:  # noqa: BLE001
            err[0] += 1
            continue
        for t in (blk or {}).get("transactions") or []:
            ti = t.get("transactionIndex")
            try:
                idx = int(ti, 16) if isinstance(ti, str) else int(ti or 0)
            except Exception:  # noqa: BLE001
                idx = 0
            txinfo[(t.get("hash") or "").lower()] = {
                "from": (t.get("from") or "").lower(),
                "to": (t.get("to") or "").lower(),
                "index": idx,
                "block": bn,
            }

    records = []
    for h in cand:
        if time.time() - t0 > 45:
            break
        info = txinfo.get(h)
        if not info or not info["from"]:
            continue
        try:
            rc = rpc("eth_getTransactionReceipt", [h], timeout=25)
        except Exception:  # noqa: BLE001
            err[0] += 1
            continue
        if not rc or rc.get("status") != "0x1":
            scanned["no_receipt"] += 1
            continue

        subj = {a for a in (info["from"], info["to"]) if a}
        deltas = {}
        pools = set()
        for lg in rc.get("logs") or []:
            topics = lg.get("topics") or []
            t0p = topics[0] if topics else None
            if t0p == TRANSFER and len(topics) >= 3:
                token = (lg.get("address") or "").lower()
                a = ("0x" + topics[1][-40:]).lower()
                b = ("0x" + topics[2][-40:]).lower()
                try:
                    v = int(lg.get("data") or "0x0", 16)
                except Exception:  # noqa: BLE001
                    continue
                d = 0
                if a in subj:
                    d -= v
                if b in subj:
                    d += v
                if d:
                    deltas[token] = deltas.get(token, 0) + d
            elif t0p in (SWAP_V3, SWAP_V2):
                pools.add((lg.get("address") or "").lower())

        gp = rc.get("effectiveGasPrice") or rc.get("gasPrice") or "0x0"
        try:
            gas_wei = int(rc.get("gasUsed", "0x0"), 16) * int(gp, 16)
        except Exception:  # noqa: BLE001
            gas_wei = 0

        nat_wei = 0
        try:
            b1 = int(rpc("eth_getBalance", [info["from"], hex(info["block"] - 1)], timeout=20), 16)
            b2 = int(rpc("eth_getBalance", [info["from"], hex(info["block"])], timeout=20), 16)
            nat_wei = b2 - b1 + gas_wei
        except Exception:  # noqa: BLE001
            err[0] += 1

        records.append({"h": h, "info": info, "deltas": deltas, "pools": pools,
                        "gas_wei": gas_wei, "nat_wei": nat_wei})

    toks = set()
    for r in records:
        toks.update(r["deltas"].keys())
    toks.add(WETH)
    px = fetch_prices(sorted(toks), state)
    eth_usd = float(px.get(WETH, 0.0))

    qual, suspects = [], []
    for r in records:
        scanned["analyzed"] += 1
        base_usd = 0.0
        other = False
        unvalued = False
        for t, d in r["deltas"].items():
            p = float(px.get(t, 0.0))
            if p <= 0:
                unvalued = True
                if t not in BASE:
                    other = True
                continue
            usd = d / float(10 ** dec_of(t, state, err)) * p
            if t in BASE:
                base_usd += usd
            elif abs(usd) >= DUST_USD:
                other = True
        if unvalued:
            scanned["unvalued"] += 1
            continue
        if other:
            scanned["skipped_other_token"] += 1
            continue

        if eth_usd > 0:
            base_usd += r["nat_wei"] / 1e18 * eth_usd
            gas_usd = r["gas_wei"] / 1e18 * eth_usd
        else:
            gas_usd = 0.0
        net = base_usd - gas_usd
        if net <= 0:
            continue
        rec = {"ts": now, "tx": r["h"], "from": r["info"]["from"], "to": r["info"]["to"],
               "block": r["info"]["block"], "index": r["info"]["index"],
               "net": round(net, 6), "gas": round(gas_usd, 6),
               "pools": sorted(r["pools"])[:4], "tokens": sorted(r["deltas"].keys())[:6]}
        if net > SUSPECT_USD:
            scanned["suspect"] += 1
            suspects.append(rec)
            continue
        qual.append(rec)

    by_block = {}
    for q in qual:
        by_block.setdefault(q["block"], []).append(q)
    for qs in by_block.values():
        for q in qs:
            qp = set(q["pools"])
            rivals = [o for o in qs if o is not q and qp & set(o["pools"])]
            if rivals:
                q["speed_race"] = "yes"
                q["race"] = "won" if q["index"] < min(o["index"] for o in rivals) else "lost"
                q["rivals"] = len(rivals)
            else:
                q["speed_race"] = "no"
                q["race"] = "unknown"
                q["rivals"] = 0

    hist = [h for h in state.get("hist2", []) if isinstance(h, dict) and now - int(h.get("ts", 0)) <= HIST_SEC]
    hist.extend(qual)
    state["hist2"] = hist[-400:]
    state["suspects"] = (state.get("suspects", []) + suspects)[-20:]

    agg = {}
    for h in state["hist2"]:
        k = h.get("from") or ""
        if not k:
            continue
        a = agg.setdefault(k, {"address": k, "contract": h.get("to") or None,
                               "count": 0, "profit": 0.0, "gas": [], "tx": [], "race": []})
        a["count"] += 1
        a["profit"] += float(h.get("net", 0.0))
        a["gas"].append(float(h.get("gas", 0.0)))
        if h.get("tx") and len(a["tx"]) < 3:
            a["tx"].append(h["tx"])
        a["race"].append(h.get("race", "unknown"))
        if h.get("to"):
            a["contract"] = h["to"]

    earners = []
    for a in sorted(agg.values(), key=lambda x: -x["profit"])[:10]:
        if a["profit"] <= 0 or a["count"] <= 0:
            continue
        races = a["race"]
        sp = "unknown"
        if races:
            sp = "yes" if any(x in ("won", "lost") for x in races) else "no"
        earners.append({
            "chain": CHAIN,
            "address": a["address"],
            "contract": a["contract"],
            "method": ("アトミック裁定/MEV の疑い：同一 tx 内で WETH/USDC/USDT だけを回し、"
                       "それ以外のトークンの増減がゼロ、かつ実測ガスを引いてプラス"),
            "count_24h": a["count"],
            "est_profit_usd_24h": round(a["profit"], 6),
            "gas_usd_avg": round(sum(a["gas"]) / max(1, len(a["gas"])), 8),
            "speed_race": sp,
            "race_log": races[-5:],
            "evidence_tx": a["tx"],
        })

    est = round(sum(q["net"] for q in qual), 6)
    return {
        "errors": err[0],
        "opportunities": len(qual),
        "est_net_usd": est,
        "positive": sum(1 for q in qual if q["net"] > 0),
        "earners": earners,
        "scanned": scanned,
        "suspect_top": [{"tx": s["tx"], "from": s["from"], "net": s["net"]} for s in suspects[:5]],
        "eth_usd": eth_usd,
        "window_blocks": WINDOW_BLOCKS,
        "note": ("est = tx.from と tx.to を合わせた主体の、receipt 全 ERC20 Transfer の純増（decimals×coins.llama.fi 価格）"
                 "＋ネイティブ残高増分 − 実測ガス（gasUsed×effectiveGasPrice×ETH 価格）。WETH/USDC/USDC.e/USDT 以外が"
                 "1 セント以上動いた tx は裁定と数えない（skipped_other_token）。1 回 1000 ドル超は suspect として earners に"
                 "入れない。race は同じブロックで同じプールを触った他の利益 tx との transactionIndex 比較。"
                 "ネイティブは tx.from のみ見る（tx.to を主体にした分は未計上＝利益は下限）。"
                 "窓 %d ブロック（約 1 分強）なので 24h の網羅ではなく観測の積み上げ。" % WINDOW_BLOCKS),
    }
