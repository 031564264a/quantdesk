"""ds_copy_call_polygon_afd2（runner の単位）

まねる相手: notes/earners/polygon-0xafd2e429.md
  0xafd2e429262bc62dbecd7f497a003944533383fc が polygon の
  0x25a4b842cb200e9148ff5a11babf80488c8d8b07（呼び出し先）を
  selector 0xd9f0f7f5 / 0xd286f3cf / 0x5c11d795 で 1 日 120〜450 回呼び、
  ERC20 の純増で 1 回あたり中央値 +0.62 ドル（プラス率 91.7%）を出している。

本単位はその取引を 150 ブロックの窓で拾い（Transfer の from/to が相手のログ）、
receipt の Transfer から相手の ERC20 純増×llama の実価格 − 実測ガス
（gasUsed×effectiveGasPrice×ネイティブ実価格）で 1 取引ごとの純益を出す。
まねたときに狙える額（機会数・中央値・プラス率）を数字で残すのが目的。
取引の送信・署名はしない（paper の読み取りのみ）。自己完結。
"""
import time

import requests

INTERVAL_SEC = 300
ENABLED = True

CALLER = "ds_copy_call_polygon_afd2"
RELAY = "http://127.0.0.1:8545/paper/polygon"
LLAMA = "https://coins.llama.fi/prices/current/"
DEX = "https://api.dexscreener.com/latest/dex/tokens/"

CHAIN = "polygon"
EARNER = "0xafd2e429262bc62dbecd7f497a003944533383fc"
ROUTER = "0x25a4b842cb200e9148ff5a11babf80488c8d8b07"
SELECTORS = ("0xd9f0f7f5", "0xd286f3cf", "0x5c11d795")
NATIVE = "0x0000000000000000000000000000000000001010"
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
KNOWN_DECIMALS = {
    "0x8f3cf7ad23cd3cadbd9735aff958023239c6a063": 18,  # DAI
    "0x2791bca1f2de4661ed88a30c99a7a9449aa84174": 6,   # USDC.e
    "0xc2132d05d31c914a87c6611c10748aeb04b58e8f": 6,   # USDT
    "0x7ceb23fd6bc0add59e62ac25578270cff1b9f619": 18,  # WETH
    "0x0d500b1d8e8ef31e21c99d1db9a6444d3adf1270": 18,  # WMATIC
}
WINDOW = 150      # 遡るブロック数（polygon で約 5 分）
CHUNK = 25        # getLogs の分割
MAX_HASHES = 120
BUDGET = 45.0     # step 内で使う秒


def rpc(method, params, timeout=20):
    r = requests.post(
        RELAY,
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        headers={"X-QD-Caller": CALLER, "Content-Type": "application/json"},
        timeout=timeout,
    )
    j = r.json()
    if isinstance(j, dict) and j.get("error"):
        raise RuntimeError(str(j["error"])[:160])
    return j.get("result")


def _pad(addr):
    return "0x" + "0" * 24 + addr.lower().replace("0x", "")


def llama_prices(tokens):
    """polygon のトークン実価格（USD）。取れないものは入れない。"""
    out = {}
    for i in range(0, len(tokens), 12):
        part = ",".join("polygon:" + t for t in tokens[i:i + 12])
        try:
            j = requests.get(LLAMA + part, timeout=15).json()
        except Exception:  # noqa: BLE001
            continue
        for k, v in (j.get("coins") or {}).items():
            try:
                out[k.split(":")[-1].lower()] = float(v["price"])
            except Exception:  # noqa: BLE001
                continue
    return out


def dex_price(token):
    """llama に無いトークンの保険（polygon の一番深いペアの priceUsd）。"""
    try:
        j = requests.get(DEX + token, timeout=12).json()
    except Exception:  # noqa: BLE001
        return None
    best, liq_best = None, -1.0
    for p in j.get("pairs") or []:
        if (p.get("chainId") or "").lower() != "polygon":
            continue
        try:
            liq = float((p.get("liquidity") or {}).get("usd") or 0)
            px = float(p.get("priceUsd") or 0)
        except Exception:  # noqa: BLE001
            continue
        if px > 0 and liq > liq_best:
            best, liq_best = px, liq
    return best


def decimals_of(token, cache):
    if token in cache:
        return cache[token]
    if token in KNOWN_DECIMALS:
        cache[token] = KNOWN_DECIMALS[token]
        return cache[token]
    try:
        res = rpc("eth_call", [{"to": token, "data": "0x313ce567"}, "latest"], timeout=8)
        if res and res != "0x":
            d = int(res, 16)
            if 0 < d <= 36:
                cache[token] = d
                return d
    except Exception:  # noqa: BLE001
        return None
    return None


def earner_transfer_hashes(frm, to, deadline, err):
    """相手（送信者 or 受取人）が出てくる Transfer ログの tx ハッシュ。"""
    hashes = []
    b = frm
    while b <= to and time.time() < deadline and len(hashes) < MAX_HASHES:
        e = min(b + CHUNK - 1, to)
        for topics in ([TRANSFER, None, _pad(EARNER)], [TRANSFER, _pad(EARNER)]):
            try:
                logs = rpc("eth_getLogs", [{"fromBlock": hex(b), "toBlock": hex(e), "topics": topics}],
                           timeout=20) or []
            except Exception:  # noqa: BLE001
                err[0] += 1
                logs = []
            for lg in logs:
                h = lg.get("transactionHash")
                if h and h not in hashes:
                    hashes.append(h)
        b = e + 1
    return hashes[:MAX_HASHES]


def step(state):
    t0 = time.time()
    cum = state.setdefault("cum", {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0})
    dec = state.setdefault("decimals", {})
    seen = state.setdefault("seen", {})
    err = [0]

    try:
        head = int(rpc("eth_blockNumber", []), 16)
    except Exception:  # noqa: BLE001
        cum["errors"] += 1
        return {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 1,
                "chain": CHAIN, "earner": EARNER, "reason": "no_head", "cum": cum}

    cur = state.get("cursor")
    frm = head - WINDOW if not isinstance(cur, int) else max(cur + 1, head - WINDOW)
    frm = max(0, min(frm, head))
    state["cursor"] = head

    hashes = earner_transfer_hashes(frm, head, t0 + BUDGET * 0.45, err)

    excl = {"seen": 0, "sender_not_earner": 0, "no_receipt": 0, "no_flow": 0, "unpriced": 0}
    rows = []
    for h in hashes:
        if time.time() - t0 > BUDGET:
            break
        if h in seen:
            excl["seen"] += 1
            continue
        try:
            tx = rpc("eth_getTransactionByHash", [h], timeout=12) or {}
        except Exception:  # noqa: BLE001
            err[0] += 1
            continue
        if (tx.get("from") or "").lower() != EARNER:
            excl["sender_not_earner"] += 1
            seen[h] = 1
            continue
        try:
            rc = rpc("eth_getTransactionReceipt", [h], timeout=15) or {}
        except Exception:  # noqa: BLE001
            err[0] += 1
            excl["no_receipt"] += 1
            continue

        flows = {}
        for lg in rc.get("logs") or []:
            tp = lg.get("topics") or []
            if len(tp) < 3 or (tp[0] or "").lower() != TRANSFER:
                continue
            src = "0x" + tp[1][-40:].lower()
            dst = "0x" + tp[2][-40:].lower()
            if src != EARNER and dst != EARNER:
                continue
            try:
                val = int((lg.get("data") or "0x0"), 16)
            except Exception:  # noqa: BLE001
                continue
            tok = (lg.get("address") or "").lower()
            if dst == EARNER:
                flows[tok] = flows.get(tok, 0) + val
            if src == EARNER:
                flows[tok] = flows.get(tok, 0) - val
        flows = {k: v for k, v in flows.items() if v}
        seen[h] = 1
        if not flows:
            excl["no_flow"] += 1
            continue

        try:
            blk = int(rc.get("blockNumber") or "0x0", 16)
        except Exception:  # noqa: BLE001
            blk = 0
        rows.append({"tx": h, "block": blk, "rc": rc, "flows": flows,
                     "selector": (tx.get("input") or "0x")[:10].lower(),
                     "to": (tx.get("to") or "").lower()})

    tokens = sorted({t for r in rows for t in r["flows"]})
    px = llama_prices(tokens) if tokens else {}
    for t in [t for t in tokens if t not in px][:4]:
        p = dex_price(t)
        if p:
            px[t] = p

    npx = llama_prices([NATIVE]).get(NATIVE)
    if npx is None:
        npx = state.get("native_price")
    else:
        state["native_price"] = npx

    opps, net_sum, positive, recent = 0, 0.0, 0, []
    for r in rows:
        usd, ok = 0.0, True
        for tok, raw in r["flows"].items():
            d = decimals_of(tok, dec)
            p = px.get(tok)
            if d is None or p is None:
                ok = False
                break
            usd += raw / (10.0 ** d) * p
        if not ok:
            excl["unpriced"] += 1
            continue

        gas_usd = 0.0
        if npx:
            try:
                gas_usd = (int(r["rc"].get("gasUsed") or "0x0", 16)
                           * int(r["rc"].get("effectiveGasPrice") or r["rc"].get("gasPrice") or "0x0", 16)
                           ) / 1e18 * npx
            except Exception:  # noqa: BLE001
                gas_usd = 0.0

        net = usd - gas_usd
        opps += 1
        net_sum += net
        if net > 0:
            positive += 1
        recent.append({"tx": r["tx"], "block": r["block"], "selector": r["selector"],
                       "router_call": r["to"] == ROUTER and r["selector"] in SELECTORS,
                       "gross_usd": round(usd, 6), "gas_usd": round(gas_usd, 6),
                       "net_usd": round(net, 6), "race": "unknown",
                       "detect_block": head, "winner_block": r["block"]})

    if len(seen) > 800:
        for k in list(seen.keys())[:-400]:
            seen.pop(k, None)

    cum["opportunities"] += opps
    cum["est_net_usd"] = round(cum.get("est_net_usd", 0.0) + net_sum, 6)
    cum["positive"] += positive
    cum["errors"] += err[0]
    state["recent"] = (state.get("recent", []) + recent)[-20:]

    nets = sorted(r["net_usd"] for r in recent) if recent else []
    return {
        "opportunities": opps,
        "est_net_usd": round(net_sum, 6),
        "positive": positive,
        "errors": err[0],
        "chain": CHAIN,
        "earner": EARNER,
        "router": ROUTER,
        "head": head,
        "scanned": [frm, head],
        "tx_hashes": len(hashes),
        "measured": opps,
        "median_net_usd": (nets[len(nets) // 2] if nets else None),
        "native_price_usd": (round(npx, 6) if npx else None),
        "tokens_priced": len(px),
        "excluded": excl,
        "recent": recent[-5:],
        "race": "unknown",
        "cum": cum,
        "sec": round(time.time() - t0, 2),
    }
