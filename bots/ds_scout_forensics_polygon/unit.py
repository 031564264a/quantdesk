"""ds_scout_forensics_polygon（scout）：polygon の直近ブロックを標本し、tx ごとに
「送信者のトークン正味増減（receipt の Transfer × DefiLlama 実価格）− 送付ネイティブ − ガス代」
を出して、繰り返しプラスになっている送信者（稼いでいる主体の候補）を返す。

型は ds_scout_forensics_optimism / _base / _bsc / _arbitrum / _sonic と同じ（別チェーンへ広げる）。
自己完結・読み取りのみ。中継は research レーンだけ、X-QD-Caller で名乗る。
"""
import time

import requests

INTERVAL_SEC = 900
ENABLED = True

RELAY = "http://127.0.0.1:8545"
CHAIN = "polygon"
CALLER = "ds_scout_forensics_polygon"

TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
WPOL = "0x0d500b1d8e8ef31e21c99d1db9a6444d3adf1270"  # ネイティブ（POL）価格の代わり
SIMPLE_SELECTORS = ("0xa9059cbb", "0x23b872dd", "0x095ea7b3")  # 単純 transfer / approve は除く

SAMPLE_BLOCKS = 8
STEP_BLOCKS = 80      # 640 ブロック（約 21 分）を 8 点で標本
PER_BLOCK_TXS = 6     # ブロック先頭の tx（優先手数料順＝MEV/arb が多い）
MAX_TXS = 28
MAX_TOKENS = 40
MAX_AGG = 250
DEADLINE = 50.0


def _rpc(method, params, rid=1):
    r = requests.post(
        f"{RELAY}/research/{CHAIN}",
        headers={"Content-Type": "application/json", "X-QD-Caller": CALLER},
        json={"jsonrpc": "2.0", "id": rid, "method": method, "params": params},
        timeout=20,
    )
    j = r.json()
    if isinstance(j, dict) and j.get("error"):
        raise RuntimeError(str(j["error"])[:160])
    if not isinstance(j, dict) or "result" not in j:
        raise RuntimeError("bad response")
    return j["result"]


def _prices(tokens):
    keys = [f"{CHAIN}:{WPOL}"] + [f"{CHAIN}:{t}" for t in tokens if t and t != WPOL]
    out = {}
    for i in range(0, len(keys), 30):
        chunk = keys[i:i + 30]
        url = "https://coins.llama.fi/prices/current/" + ",".join(chunk)
        try:
            j = requests.get(url, timeout=20).json()
        except Exception:  # noqa: BLE001
            continue
        for k, v in (j.get("coins") or {}).items():
            try:
                addr = k.split(":", 1)[1].lower()
                out[addr] = float(v.get("price") or 0.0)
            except Exception:  # noqa: BLE001
                continue
    return out


def _decimals(tok):
    try:
        res = _rpc("eth_call", [{"to": tok, "data": "0x313ce567"}, "latest"])
        v = int(res, 16) if res and res != "0x" else 18
        if v < 0 or v > 36:
            v = 18
        return v
    except Exception:  # noqa: BLE001
        return 18


def step(state):
    t0 = time.time()
    errors = 0
    agg = state.setdefault("agg", {})
    dec = state.setdefault("decimals", {})
    runs = int(state.get("runs", 0)) + 1
    state["runs"] = runs
    window = SAMPLE_BLOCKS * STEP_BLOCKS

    try:
        head = int(_rpc("eth_blockNumber", []), 16)
    except Exception:  # noqa: BLE001
        return {"errors": 1, "opportunities": 0, "est_net_usd": 0.0, "positive": 0,
                "earners": [], "scanned_txs": 0, "window_blocks": window, "runs": runs}

    anchor = head - 6
    blocks = [anchor - i * STEP_BLOCKS for i in range(SAMPLE_BLOCKS)]
    blocks = [b for b in blocks if b > 0]

    picked = []
    for b in blocks:
        if len(picked) >= MAX_TXS or time.time() - t0 > DEADLINE * 0.4:
            break
        try:
            blk = _rpc("eth_getBlockByNumber", [hex(b), True])
        except Exception:  # noqa: BLE001
            errors += 1
            continue
        if not blk:
            continue
        taken = 0
        for tx in (blk.get("transactions") or []):
            if taken >= PER_BLOCK_TXS or len(picked) >= MAX_TXS:
                break
            to = (tx.get("to") or "").lower()
            inp = tx.get("input") or "0x"
            if not to or len(inp) < 10:
                continue
            if inp[:10].lower() in SIMPLE_SELECTORS:
                continue
            picked.append((b, tx))
            taken += 1

    events = []
    tokens = set()
    for b, tx in picked:
        if time.time() - t0 > DEADLINE * 0.75:
            break
        try:
            rc = _rpc("eth_getTransactionReceipt", [tx.get("hash")])
        except Exception:  # noqa: BLE001
            errors += 1
            continue
        if not rc:
            continue
        try:
            if int(rc.get("status") or "0x1", 16) == 0:
                continue
        except Exception:  # noqa: BLE001
            pass
        sender = (tx.get("from") or "").lower()
        if not sender or sender == "0x0000000000000000000000000000000000000000":
            continue
        flows = {}
        for lg in (rc.get("logs") or []):
            topics = lg.get("topics") or []
            if len(topics) != 3:
                continue
            if (topics[0] or "").lower() != TRANSFER:
                continue
            try:
                frm = "0x" + topics[1][-40:].lower()
                to_a = "0x" + topics[2][-40:].lower()
                amt = int(lg.get("data") or "0x0", 16)
            except Exception:  # noqa: BLE001
                continue
            if amt <= 0:
                continue
            tok = (lg.get("address") or "").lower()
            hit = False
            if frm == sender:
                flows[tok] = flows.get(tok, 0) - amt
                hit = True
            if to_a == sender:
                flows[tok] = flows.get(tok, 0) + amt
                hit = True
            if hit:
                tokens.add(tok)
        if flows:
            events.append((b, tx, rc, sender, flows))

    tok_list = list(tokens)[:MAX_TOKENS]
    prices = _prices(tok_list)
    native_px = prices.get(WPOL, 0.0)
    for tk in tok_list:
        if tk not in dec:
            dec[tk] = _decimals(tk)
        if time.time() - t0 > DEADLINE:
            break

    opps = 0
    positive = 0
    run_net = 0.0

    for b, tx, rc, sender, flows in events:
        usd = 0.0
        ok = True
        for tok, amt in flows.items():
            px = prices.get(tok)
            if not px:
                ok = False
                break
            d = int(dec.get(tok, 18))
            usd += amt / float(10 ** d) * px
        if not ok:
            continue
        try:
            value_wei = int(tx.get("value") or "0x0", 16)
        except Exception:  # noqa: BLE001
            value_wei = 0
        gp = rc.get("effectiveGasPrice") or tx.get("gasPrice") or "0x0"
        try:
            gas_wei = int(rc.get("gasUsed") or "0x0", 16) * int(gp, 16)
        except Exception:  # noqa: BLE001
            gas_wei = 0
        gas_usd = gas_wei / 1e18 * native_px
        cost = value_wei / 1e18 * native_px + gas_usd
        net = usd - cost

        opps += 1
        if net > 0:
            positive += 1
            run_net += net

        sel = (tx.get("input") or "0x")[:10].lower()
        to = (tx.get("to") or "").lower()
        rec = agg.get(sender)
        if rec is None:
            rec = {"count": 0, "usd_sum": 0.0, "gas_sum": 0.0, "pos": 0,
                   "contracts": {}, "selectors": {}, "txs": []}
            agg[sender] = rec
        rec["count"] = int(rec.get("count", 0)) + 1
        rec["usd_sum"] = round(float(rec.get("usd_sum", 0.0)) + net, 6)
        rec["gas_sum"] = round(float(rec.get("gas_sum", 0.0)) + gas_usd, 8)
        if net > 0:
            rec["pos"] = int(rec.get("pos", 0)) + 1
        cs = rec.setdefault("contracts", {})
        cs[to] = int(cs.get(to, 0)) + 1
        ss = rec.setdefault("selectors", {})
        ss[sel] = int(ss.get(sel, 0)) + 1
        txs = rec.setdefault("txs", [])
        if tx.get("hash") and tx["hash"] not in txs:
            rec["txs"] = ([tx["hash"]] + list(txs))[:5]

    if len(agg) > MAX_AGG:
        ranked_all = sorted(
            agg.items(),
            key=lambda kv: float(kv[1].get("usd_sum", 0.0)) + 0.01 * int(kv[1].get("count", 0)),
            reverse=True,
        )
        state["agg"] = dict(ranked_all[:MAX_AGG])
        agg = state["agg"]

    earners = []
    ranked = sorted(agg.items(), key=lambda kv: float(kv[1].get("usd_sum", 0.0)), reverse=True)
    for addr, rec in ranked:
        cnt = int(rec.get("count", 0))
        usd_sum = float(rec.get("usd_sum", 0.0))
        if cnt < 1 or usd_sum <= 0:
            continue
        contracts = rec.get("contracts") or {}
        selectors = rec.get("selectors") or {}
        top_contract = max(contracts, key=lambda k: contracts[k]) if contracts else ""
        top_sels = ",".join(sorted(selectors, key=lambda k: -selectors[k])[:3])
        gas_avg = float(rec.get("gas_sum", 0.0)) / cnt if cnt else 0.0
        earners.append({
            "chain": CHAIN,
            "address": addr,
            "contract": top_contract,
            "method": ("swap/arb 系 tx の送信者トークン正味増減（receipt の Transfer × DefiLlama 実価格）"
                       "−送付ネイティブ−ガス。selector %s → 呼び出し先 %s。窓 %d ブロックの標本（24時間換算なし）"
                       % (top_sels or "0x", top_contract or "0x", window)),
            "count_24h": cnt,
            "est_profit_usd_24h": round(usd_sum, 4),
            "gas_usd_avg": round(gas_avg, 6),
            "speed_race": "unknown",
            "evidence_tx": list(rec.get("txs") or [])[:5],
        })
        if len(earners) >= 10:
            break

    return {
        "errors": errors,
        "opportunities": opps,
        "est_net_usd": round(run_net, 4),
        "positive": positive,
        "scanned_txs": len(picked),
        "events": len(events),
        "window_blocks": window,
        "runs": runs,
        "tokens_priced": len(prices),
        "earners": earners,
        "sec": round(time.time() - t0, 1),
    }
