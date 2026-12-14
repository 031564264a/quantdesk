"""ds_scout_liq_ethereum（scout）: Ethereum 本体の清算から「繰り返し稼いでいる主体」を探す。自己完結。

見るイベント（research レーンの公開ログのみ）:
  - Aave v2/v3 型 LiquidationCall(address,address,address,uint256,uint256,address,bool)
    → liquidator は data の 3 番目の word
  - Morpho Blue Liquidate(bytes32,address,address,uint256,uint256,uint256)
    → caller（清算者）は topics[2]
利益の推定 = その tx の全 ERC20 Transfer の純増（送信者ぶん）× 価格
             ＋ 送信者のネイティブ残高の増分（block-1 → block。ガス代はここに含まれる）
価格は coins.llama.fi。割り込み（サンドイッチ・フロントラン）・署名・送信はしない。
"""

import time

import requests

INTERVAL_SEC = 3600
ENABLED = True
RELAY = "http://127.0.0.1:8545"
CALLER = "ds_scout_liq_ethereum"
CHAIN = "ethereum"
WINDOW = 400        # 1回で見る最大ブロック数（12秒×400 ≒ 80分。毎時動くので取りこぼさない）
CHUNK = 200         # 中継・無料 RPC の枠を守るため getLogs を分割する
MAX_TX = 10         # 1回で receipt を読む清算 tx の上限
SUSPECT_USD = 20000.0
DEADLINE_SEC = 45
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
# Aave v3 LiquidationCall の topic0（Crypto.Hash が無い環境でも Aave は読めるように固定値を持つ）
AAVE_TOPIC = "0xe413a321e8681d831f4dbccbca790d2952b56f977908e45be37335533e005286"
MORPHO_SIG = "Liquidate(bytes32,address,address,uint256,uint256,uint256)"


def keccak_topic(sig, fallback=None):
    try:
        from Crypto.Hash import keccak
        k = keccak.new(digest_bits=256)
        k.update(sig.encode())
        return "0x" + k.hexdigest()
    except Exception:  # noqa: BLE001
        return fallback


def topics_map():
    m = {"aave": AAVE_TOPIC, "morpho": keccak_topic(MORPHO_SIG)}
    return {k: v.lower() for k, v in m.items() if v}


def rpc(method, params, timeout=25):
    r = requests.post(
        "%s/research/%s" % (RELAY, CHAIN),
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        headers={"X-QD-Caller": CALLER},
        timeout=timeout,
    )
    j = r.json()
    if j.get("error"):
        raise RuntimeError(str(j["error"])[:160])
    return j.get("result")


def as_int(x, default=0):
    try:
        return int(x, 16)
    except Exception:  # noqa: BLE001
        return default


def addr_topic(t):
    if not t:
        return ""
    return ("0x" + t[-40:]).lower()


def liquidator_of(kind, log):
    """ログから清算した主体（Aave は data の word2、Morpho は topics[2]）。"""
    tp = log.get("topics") or []
    if kind == "aave":
        d = log.get("data") or ""
        if d.startswith("0x"):
            d = d[2:]
        chunk = d[64 * 2:64 * 3]
        return ("0x" + chunk[-40:]).lower() if len(chunk) == 64 else ""
    if kind == "morpho" and len(tp) > 2:
        return addr_topic(tp[2])
    return ""


def eth_price(state, errs):
    px = state.setdefault("px", {})
    if px.get("eth", 0.0) > 0:
        return px["eth"]
    try:
        j = requests.get("https://coins.llama.fi/prices/current/coingecko:ethereum", timeout=20).json()
        c = (j.get("coins") or {}).get("coingecko:ethereum") or {}
        px["eth"] = float(c.get("price") or 0.0)
    except Exception:  # noqa: BLE001
        errs[0] += 1
        px.setdefault("eth", 0.0)
    return px["eth"]


def price_tokens(tokens, state, errs):
    px = state.setdefault("px", {})
    need = [t for t in tokens if t and t not in px]
    for i in range(0, len(need), 25):
        part = need[i:i + 25]
        url = "https://coins.llama.fi/prices/current/" + ",".join("ethereum:" + t for t in part)
        try:
            j = requests.get(url, timeout=20).json()
            coins = j.get("coins") or {}
            for t in part:
                c = coins.get("ethereum:" + t) or {}
                px[t] = float(c.get("price") or 0.0)
        except Exception:  # noqa: BLE001
            errs[0] += 1
            for t in part:
                px.setdefault(t, 0.0)


def decimals_of(tok, state, errs):
    dec = state.setdefault("dec", {})
    if tok in dec:
        return dec[tok]
    d = 18
    try:
        r = rpc("eth_call", [{"to": tok, "data": "0x313ce567"}, "latest"])
        v = as_int(r, -1)
        if 0 <= v <= 36:
            d = v
    except Exception:  # noqa: BLE001
        errs[0] += 1
    dec[tok] = d
    return d


def analyze_tx(txh, state, errs):
    tx = rpc("eth_getTransactionByHash", [txh])
    rc = rpc("eth_getTransactionReceipt", [txh])
    if not tx or not rc:
        return None
    frm = (tx.get("from") or "").lower()
    if not frm:
        return None
    blk = as_int(rc.get("blockNumber"))
    deltas = {}
    for lg in rc.get("logs") or []:
        tp = lg.get("topics") or []
        if len(tp) < 3 or (tp[0] or "").lower() != TRANSFER:
            continue
        try:
            val = int(lg.get("data") or "0x0", 16)
        except Exception:  # noqa: BLE001
            continue
        src, dst = addr_topic(tp[1]), addr_topic(tp[2])
        tok = (lg.get("address") or "").lower()
        if not tok:
            continue
        if dst == frm:
            deltas[tok] = deltas.get(tok, 0) + val
        if src == frm:
            deltas[tok] = deltas.get(tok, 0) - val
    ethp = eth_price(state, errs)
    net = 0.0
    unvalued = 0
    if deltas:
        price_tokens(list(deltas.keys()), state, errs)
        px = state.get("px") or {}
        for tok, v in deltas.items():
            if v == 0:
                continue
            p = px.get(tok, 0.0)
            if p <= 0:
                unvalued += 1
                continue
            net += (v / float(10 ** decimals_of(tok, state, errs))) * p
    if ethp > 0 and blk > 0:
        try:
            b0 = as_int(rpc("eth_getBalance", [frm, hex(blk - 1)]))
            b1 = as_int(rpc("eth_getBalance", [frm, hex(blk)]))
            net += (b1 - b0) / 1e18 * ethp  # ガス代はここで引かれている
        except Exception:  # noqa: BLE001
            errs[0] += 1
    gu = as_int(rc.get("gasUsed"))
    gp = as_int(rc.get("effectiveGasPrice")) or as_int(tx.get("gasPrice"))
    gas_usd = (gu * gp) / 1e18 * ethp if ethp > 0 else 0.0
    return {
        "subject": frm,
        "contract": (tx.get("to") or "").lower(),
        "tx": txh,
        "block": blk,
        "net": round(net, 6),
        "gas_usd": round(gas_usd, 6),
        "unvalued": unvalued,
    }


def step(state):
    errs = [0]
    t0 = time.time()
    tmap = topics_map()
    if not tmap:
        return {"errors": 1, "opportunities": 0, "est_net_usd": 0.0, "positive": 0, "earners": [],
                "note": "topic0 を作れない（Crypto.Hash 無し・固定値も無し）"}
    try:
        latest = as_int(rpc("eth_blockNumber", []))
    except Exception:  # noqa: BLE001
        return {"errors": 1, "opportunities": 0, "est_net_usd": 0.0, "positive": 0, "earners": [],
                "note": "eth_blockNumber が取れない（research レーンの容量切れ、または中継の停止）"}
    if latest <= 0:
        return {"errors": 1, "opportunities": 0, "est_net_usd": 0.0, "positive": 0, "earners": [],
                "note": "blockNumber が 0"}

    last = as_int(state.get("last_block", 0))
    start = latest - WINDOW + 1
    if last and last + 1 > start:
        start = last + 1
    if start < 0:
        start = 0
    if start > latest:
        start = latest
    gap = max(0, (latest - WINDOW) - last) if last else 0

    logs = []
    s = start
    while s <= latest and len(logs) < 4000 and (time.time() - t0) < DEADLINE_SEC:
        e = min(s + CHUNK - 1, latest)
        try:
            part = rpc("eth_getLogs", [{"fromBlock": hex(s), "toBlock": hex(e),
                                         "topics": [list(tmap.values())]}])
            if part:
                logs.extend(part)
        except Exception:  # noqa: BLE001
            errs[0] += 1
        s = e + 1
    state["last_block"] = latest
    state["runs"] = int(state.get("runs", 0)) + 1

    by_topic = dict((v, k) for k, v in tmap.items())
    events = []
    for lg in logs:
        tp = lg.get("topics") or []
        if not tp:
            continue
        kind = by_topic.get((tp[0] or "").lower())
        if not kind:
            continue
        events.append({
            "kind": kind,
            "tx": lg.get("transactionHash"),
            "contract": (lg.get("address") or "").lower(),
            "liquidator": liquidator_of(kind, lg),
            "block": as_int(lg.get("blockNumber")),
        })

    seen = set()
    analyzed = []
    for ev in events:
        if len(analyzed) >= MAX_TX or (time.time() - t0) >= DEADLINE_SEC:
            break
        txh = ev["tx"]
        if not txh or txh in seen:
            continue
        seen.add(txh)
        try:
            info = analyze_tx(txh, state, errs)
        except Exception:  # noqa: BLE001
            errs[0] += 1
            continue
        if not info:
            continue
        info["kind"] = ev["kind"]
        info["liquidator"] = ev["liquidator"]
        info["event_contract"] = ev["contract"]
        analyzed.append(info)

    block_subjects = {}
    for a in analyzed:
        block_subjects.setdefault(a["block"], set()).add(a["subject"])

    now = int(time.time())
    hist = state.setdefault("hist", {})
    for a in analyzed:
        if a["net"] <= 0 or a["net"] > SUSPECT_USD:
            continue  # プラスだけ残す。20,000ドル超は会計ノイズとして入れない
        rows = hist.setdefault(a["subject"], [])
        if any(r.get("tx") == a["tx"] for r in rows):
            continue
        rows.append({"ts": now, "tx": a["tx"], "net": a["net"], "gas": a["gas_usd"],
                     "block": a["block"], "contract": a["contract"], "kind": a["kind"]})
    for k in list(hist.keys()):
        hist[k] = [r for r in hist[k] if now - r["ts"] <= 86400][-40:]
        if not hist[k]:
            del hist[k]

    ranked = sorted(hist.items(), key=lambda kv: -sum(r["net"] for r in kv[1]))[:10]
    earners = []
    for addr, rows in ranked:
        tot = sum(r["net"] for r in rows)
        gas_avg = sum(r["gas"] for r in rows) / float(max(1, len(rows)))
        raced = any(len(block_subjects.get(r["block"], set())) > 1 for r in rows)
        kinds = sorted(set((r.get("kind") or "?") for r in rows))
        contracts = [r.get("contract") or "" for r in rows if r.get("contract")]
        earners.append({
            "chain": CHAIN,
            "address": addr,
            "contract": contracts[-1] if contracts else "",
            "method": ("清算 " + "/".join(kinds) + "（LiquidationCall=Aave v2/v3 型、Liquidate=Morpho Blue）。"
                       "利益＝その tx の全 ERC20 Transfer 純増×価格＋送信者のネイティブ残高増分（ガス込み）"),
            "count_24h": len(rows),
            "est_profit_usd_24h": round(tot, 6),
            "gas_usd_avg": round(gas_avg, 6),
            "speed_race": "yes" if raced else "unknown",
            "evidence_tx": [r["tx"] for r in rows][-3:],
        })

    for key in ("px", "dec"):
        d = state.get(key) or {}
        if len(d) > 300:
            state[key] = dict(list(d.items())[-300:])

    pos = [a for a in analyzed if 0 < a["net"] <= SUSPECT_USD]
    px = state.get("px") or {}
    return {
        "errors": errs[0],
        "opportunities": len(events),
        "est_net_usd": round(sum(a["net"] for a in pos), 6),
        "positive": len(pos),
        "earners": earners,
        "scanned": {"from": start, "to": latest, "logs": len(logs), "events": len(events),
                    "analyzed": len(analyzed), "chunks_missed_blocks": gap,
                    "truncated": len(events) > MAX_TX, "sec": round(time.time() - t0, 2)},
        "eth_usd": px.get("eth", 0.0),
        "note": ("est は tx の全 ERC20 Transfer（送信者ぶん）の純増×coins.llama.fi の価格＋"
                 "ネイティブ残高の増分（block-1→block、ガス込み＝ガス代は既に引かれている）。"
                 "価格の取れないトークンは数えない（利益は下限）。20,000ドル超/1tx は suspect として earners に入れない。"
                 "count_24h/est_profit_usd_24h は state.hist の 24h 実測（初回は 24h 未満＝下限）。"
                 "速さ勝負は同じブロックに別の清算者がいたら yes、いなければ unknown。"
                 "割り込み（サンドイッチ・フロントラン）はしない。"),
    }
