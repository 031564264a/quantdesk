"""ds_scout_dex_swap_arbitrum（scout・直し版）：Arbitrum の DEX swap から「アトミック裁定で繰り返し稼ぐ主体」を探す。

判定役 Opus（notes/judge 2026-12-14 08:20）の指摘で数え方を直した：
  1. receipt の全 ERC20 Transfer について、tx.from と tx.to（呼び出し先）を合わせた主体の増減をトークンごとに出す。
  2. 裁定と数えるのは「WETH/USDC 以外の増減が全てゼロ」かつ「WETH+USDC の増加 − 実測ガス > 0」の取引だけ。
     他のトークンが動いていたら skipped_other_token に数えて除外する（普通の大口スワップを利益と誤認しない）。
  3. race は同じブロックで同じプールを触り、かつ 1・2 を満たす他の取引とだけ比べる。
  4. 1 回 1,000 ドル超は suspect として別に出し earners に入れない。
自己完結。署名・送信・ファイル操作はしない。
"""
import json
import time

import requests

INTERVAL_SEC = 900
ENABLED = True
CHAIN = "arbitrum"
CALLER = "ds_scout_dex_swap_arbitrum"
RELAY = "http://127.0.0.1:8545/research/" + CHAIN

SWAP_V3 = "0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67"
SWAP_V2 = "0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822"
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"

# Arbitrum の WETH と native USDC。この2つだけを「裁定の損益を測る通貨」にする。
WETH = "0x82af49447d8a07e3bd95bd0d56f35241523fbab1"
USDC = "0xaf88d065e77c8cc2239327c5edb3a432268e5831"
QUOTE = {WETH: 18, USDC: 6}

SUSPECT_USD = 1000.0
MAX_TX = 25
SPAN = 40
HIST_MAX = 4000
METHOD = ("同一 tx 内で WETH/USDC 以外のトークン増減が全てゼロ・WETH+USDC の純増が実測ガスを上回る"
          "（アトミック裁定の型。tx.from と tx.to を合わせた主体で集計）")


def rpc(method, params):
    r = requests.post(RELAY, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                      headers={"X-QD-Caller": CALLER}, timeout=25)
    j = r.json()
    if "error" in j:
        raise RuntimeError(str(j["error"])[:180])
    return j["result"]


def llama_prices(addrs):
    out = {}
    a = [x.lower() for x in addrs]
    for i in range(0, len(a), 20):
        keys = ",".join("%s:%s" % (CHAIN, x) for x in a[i:i + 20])
        try:
            j = requests.get("https://coins.llama.fi/prices/current/" + keys, timeout=20).json()
            for k, v in (j.get("coins") or {}).items():
                p = float(v.get("price") or 0.0)
                if p > 0:
                    out[k.split(":")[-1].lower()] = p
        except Exception:  # noqa: BLE001
            pass
    return out


def step(state):
    errors = 0
    out = {"errors": 0, "opportunities": 0, "est_net_usd": 0.0, "positive": 0,
           "earners": [], "suspect": [], "scanned": {}}

    try:
        head = int(rpc("eth_blockNumber", []), 16)
    except Exception:  # noqa: BLE001
        out["errors"] = 1
        out["note"] = "head を取れなかった"
        return out

    last = int(state.get("last_block") or 0)
    start = max(last + 1, head - SPAN + 1) if last else head - SPAN + 1
    end = head
    state["last_block"] = end
    if end < start:
        out["scanned"] = {"from": start, "to": end, "note": "新しいブロックなし"}
        return out

    px = llama_prices([WETH, USDC])
    eth_usd = px.get(WETH, 0.0)
    usdc_usd = px.get(USDC, 1.0) or 1.0
    if eth_usd <= 0:
        out["errors"] = 1
        out["scanned"] = {"from": start, "to": end}
        out["note"] = "ETH 価格が取れないので推定しない（ガス代を引けないため）"
        return out

    try:
        logs = rpc("eth_getLogs", [{"fromBlock": hex(start), "toBlock": hex(end),
                                    "topics": [[SWAP_V3, SWAP_V2]]}]) or []
    except Exception:  # noqa: BLE001
        logs = []
        errors += 1

    txinfo = {}
    for lg in logs:
        h = (lg.get("transactionHash") or "").lower()
        if not h:
            continue
        e = txinfo.setdefault(h, {"block": 0, "idx": 0, "pools": set(), "n": 0})
        e["n"] += 1
        e["pools"].add((lg.get("address") or "").lower())
        try:
            e["block"] = int(lg.get("blockNumber"), 16)
            e["idx"] = int(lg.get("transactionIndex"), 16)
        except Exception:  # noqa: BLE001
            pass

    cands = sorted(txinfo.items(), key=lambda kv: (-kv[1]["n"], -kv[1]["block"]))[:MAX_TX]

    qual = []
    seen = state.setdefault("seen", [])
    seen_set = set(seen[-2000:])

    for h, meta in cands:
        if h in seen_set:
            continue
        try:
            rc = rpc("eth_getTransactionReceipt", [h])
        except Exception:  # noqa: BLE001
            errors += 1
            continue
        if not rc:
            continue
        seen_set.add(h)

        subjects = set()
        for a in (rc.get("from"), rc.get("to")):
            if a:
                subjects.add(a.lower())
        delta, pools = {}, set()
        swapn = 0
        for lg in rc.get("logs") or []:
            topics = lg.get("topics") or []
            if not topics:
                continue
            t0 = (topics[0] or "").lower()
            addr = (lg.get("address") or "").lower()
            if t0 in (SWAP_V3, SWAP_V2):
                swapn += 1
                pools.add(addr)
            elif t0 == TRANSFER and len(topics) == 3:
                d = lg.get("data") or ""
                if d in ("", "0x"):
                    continue
                try:
                    val = int(d, 16)
                except Exception:  # noqa: BLE001
                    continue
                frm = "0x" + topics[1][-40:].lower()
                to = "0x" + topics[2][-40:].lower()
                if frm in subjects:
                    delta[addr] = delta.get(addr, 0) - val
                if to in subjects:
                    delta[addr] = delta.get(addr, 0) + val

        if swapn < 1 or not delta:
            continue

        # 1. WETH/USDC 以外が 1 wei でも動いていたら「入れていないものを持ち出した」＝裁定ではない
        if any(v != 0 for k, v in delta.items() if k not in QUOTE):
            out.setdefault("skipped_other_token", 0)
            out["skipped_other_token"] += 1
            continue

        try:
            gas_usd = int(rc["gasUsed"], 16) * int(rc["effectiveGasPrice"], 16) / 1e18 * eth_usd
        except Exception:  # noqa: BLE001
            gas_usd = 0.0

        pnl = 0.0
        for tok, dec in QUOTE.items():
            v = delta.get(tok, 0)
            if not v:
                continue
            p = usdc_usd if tok == USDC else px.get(tok, eth_usd)
            pnl += v / (10 ** dec) * p
        profit = pnl - gas_usd
        if profit <= 0:
            continue

        idx = meta["idx"]
        try:
            idx = int(rc.get("transactionIndex"), 16)
        except Exception:  # noqa: BLE001
            pass

        rec = {"tx": h, "block": int(rc.get("blockNumber", "0x0"), 16) if rc.get("blockNumber") else meta["block"],
               "idx": idx, "pools": pools, "gas_usd": gas_usd, "profit": profit,
               "address": (rc.get("from") or "").lower(), "contract": (rc.get("to") or "").lower(),
               "race": "unknown", "winner_block": None, "winner_tx_index": None}
        # 4. 1,000 ドル超は会計ノイズ・価格誤りとして別扱い
        if profit > SUSPECT_USD:
            out["suspect"].append({"tx": h, "block": rec["block"], "profit_usd": round(profit, 2),
                                   "gas_usd": round(gas_usd, 4), "address": rec["address"],
                                   "contract": rec["contract"]})
            continue
        qual.append(rec)

    # 3. race：同じブロック・同じプールを触った「条件を満たす」取引どうしでのみ順番を比べる
    bypool = {}
    for q in qual:
        for p in q["pools"]:
            bypool.setdefault((q["block"], p), []).append(q)
    verdict = {}
    for key, group in bypool.items():
        if len(group) < 2:
            continue
        group.sort(key=lambda x: x["idx"])
        w = group[0]
        for i, q in enumerate(group):
            v = verdict.setdefault(q["tx"], {"won": False, "lost": False, "wblock": w["block"],
                                              "widx": w["idx"]})
            if i == 0:
                v["won"] = True
            else:
                v["lost"] = True
    for q in qual:
        v = verdict.get(q["tx"])
        if not v:
            continue
        q["race"] = "lost" if v["lost"] else ("won" if v["won"] else "unknown")
        q["winner_block"] = v["wblock"]
        q["winner_tx_index"] = v["widx"]

    # 24h の実測を state.hist に積む（初回は 24h 未満＝下限）
    now = time.time()
    hist = state.setdefault("hist", [])
    for q in qual:
        hist.append({"t": now, "a": q["address"], "c": q["contract"], "p": q["profit"],
                     "g": q["gas_usd"], "tx": q["tx"], "r": q["race"], "b": q["block"],
                     "wi": q["winner_tx_index"]})
    hist[:] = [x for x in hist if now - x["t"] <= 86400][-HIST_MAX:]
    seen[:] = list(seen_set)[-2000:]

    agg = {}
    for x in hist:
        e = agg.setdefault(x["a"], {"chain": CHAIN, "address": x["a"], "contract": x["c"] or x["a"],
                                     "method": METHOD, "count_24h": 0, "profit": 0.0, "gas": [],
                                     "races": set(), "txs": []})
        e["count_24h"] += 1
        e["profit"] += x["p"]
        e["gas"].append(x["g"])
        e["races"].add(x["r"])
        e["txs"].append(x["tx"])

    earners = []
    for a, e in agg.items():
        races = e["races"]
        sp = "yes" if "won" in races else ("no" if "lost" in races else "unknown")
        earners.append({"chain": CHAIN, "address": a, "contract": e["contract"], "method": e["method"],
                        "count_24h": e["count_24h"], "est_profit_usd_24h": round(e["profit"], 6),
                        "gas_usd_avg": round(sum(e["gas"]) / max(1, len(e["gas"])), 8),
                        "speed_race": sp, "evidence_tx": e["txs"][-3:]})
    earners.sort(key=lambda x: -x["est_profit_usd_24h"])

    out["earners"] = earners[:10]
    out["opportunities"] = len(qual)
    out["est_net_usd"] = round(sum(q["profit"] for q in qual), 6)
    out["positive"] = sum(1 for q in qual if q["profit"] > 0)
    out["errors"] = errors
    out["eth_usd"] = eth_usd
    out["scanned"] = {"from": start, "to": end, "swap_logs": len(logs), "candidate_txs": len(txinfo),
                      "analyzed": len(cands), "skipped_other_token": out.get("skipped_other_token", 0),
                      "hist_len_24h": len(hist)}
    out["note"] = ("est＝receipt の全 ERC20 Transfer を tx.from と tx.to の合算で見た増減（WETH/USDC のみ価格評価、"
                   "coins.llama.fi）−実測ガス（gasUsed×effectiveGasPrice×ETH 価格）。WETH/USDC 以外が動いた tx は"
                   "skipped_other_token として除外（普通のスワップを利益と数えない）。1,000 ドル超は suspect に分離。"
                   "race は同じブロック・同じプールで条件を満たす相手とだけ比較。割り込み（サンドイッチ・フロントラン）はしない。")
    return out
