"""ds_scout_earners_bsc_celo_mantle（scout）：bsc・celo・mantle の Swap を流し見し、
取引の送信者（tx.from）自身が両側の資産を動かして純増した取引だけを稼ぎ手候補として記録する。

判定役（notes/judge/latest.md 2026-12-14 17:05）の指示 2 の実装：
 - Swap の sender（ルーター）と取引の送信者を区別し、ルーターを稼ぎ手にしない
 - 取引ハッシュで重複を除く
 - 両側の資産移動・価格欠損・低信頼価格・ガス欠損をチェーン別に数える
 - 反復送信者は収益機会から分離して別に数える
読み取りのみ（署名・送金なし）・自己完結（他の bot を import しない）。
"""
import json
import time

import requests

INTERVAL_SEC = 1800
ENABLED = True
RELAY = "http://127.0.0.1:8545/research"
CALLER = "ds_scout_earners_bsc_celo_mantle"

SWAP_V2 = "0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822"
SWAP_V3 = "0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67"
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"

CHAINS = {
    "bsc": {"blocks": 80, "block_sec": 0.75,
            "native": "0xbb4cdb9cbd36b01bd1cbaebf2de08d9173bc095c"},
    "celo": {"blocks": 120, "block_sec": 1.0,
             "native": "0x471ece3750da237f93b8e339c536989b8978a438"},
    "mantle": {"blocks": 120, "block_sec": 2.0,
               "native": "0x78c1b0c915c4faa5fffa6cabf0219da63d7f4cb8"},
}
MAX_TXS = 10
MIN_CONF = 0.9


def rpc(chain, method, params, timeout=25):
    r = requests.post(f"{RELAY}/{chain}",
                      json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                      headers={"X-QD-Caller": CALLER}, timeout=timeout)
    j = r.json()
    if isinstance(j, dict) and j.get("error"):
        raise RuntimeError(json.dumps(j["error"])[:180])
    return j.get("result")


def bump(d, k):
    d[k] = d.get(k, 0) + 1


def get_prices(chain, tokens, state):
    """llama の実価格（10 分キャッシュ）。取れないトークンは戻り値に入れない。"""
    now = time.time()
    pc = state.setdefault("prices", {})
    if len(pc) > 4000:
        pc.clear()
    out, need = {}, []
    for t in tokens:
        k = f"{chain}:{t}".lower()
        e = pc.get(k)
        if e and now - e.get("ts", 0) < 600:
            out[t] = e
        else:
            need.append(t)
    for i in range(0, len(need), 25):
        keys = [f"{chain}:{t}" for t in need[i:i + 25]]
        try:
            j = requests.get("https://coins.llama.fi/prices/current/" + ",".join(keys), timeout=20).json()
        except Exception:  # noqa: BLE001
            continue
        for k, v in (j.get("coins") or {}).items():
            try:
                e = {"price": float(v["price"]), "conf": float(v.get("confidence") or 0), "ts": now}
            except Exception:  # noqa: BLE001
                continue
            pc[k.lower()] = e
            for t in need[i:i + 25]:
                if f"{chain}:{t}".lower() == k.lower():
                    out[t] = e
    return out


def get_decimals(chain, token, state):
    """小数桁。取れなければ None（評価不能として除外）。"""
    dc = state.setdefault("decimals", {})
    if len(dc) > 4000:
        dc.clear()
    k = f"{chain}:{token}"
    if k in dc:
        return dc[k]
    try:
        res = rpc(chain, "eth_call", [{"to": token, "data": "0x313ce567"}, "latest"])
    except Exception:  # noqa: BLE001
        return None
    if not res or res == "0x":
        d = 18
    else:
        try:
            d = int(res, 16)
        except Exception:  # noqa: BLE001
            return None
    if not (0 < d <= 36):
        d = 18
    dc[k] = d
    return d


def scan_chain(chain, cfg, state):
    ev = {"logs": 0, "txs_unique": 0, "txs_fetched": 0, "two_sided": 0, "priced": 0,
          "opportunities": 0, "positive": 0, "net_pos_usd": 0.0, "net_all_usd": 0.0,
          "repeat_senders": 0, "repeat_txs": 0, "gas_usd_avg": 0.0,
          "head": 0, "from_block": 0, "to_block": 0, "window_sec": 0, "factor": 0.0,
          "excluded": {}, "errors": 0}
    head = int(rpc(chain, "eth_blockNumber", []), 16)
    span = int(cfg["blocks"])
    fb, tb = max(0, head - span), head
    ev.update({"head": head, "from_block": fb, "to_block": tb})
    logs = rpc(chain, "eth_getLogs", [{"fromBlock": hex(fb), "toBlock": hex(tb),
                                       "topics": [[SWAP_V2, SWAP_V3]]}]) or []
    ev["logs"] = len(logs)
    order, seen = [], set()
    for lg in logs:
        h = (lg.get("transactionHash") or "").lower()
        if not h or h in seen:
            continue
        seen.add(h)
        order.append(h)
    ev["txs_unique"] = len(order)
    order = order[-MAX_TXS:]
    rows = []
    for h in order:
        try:
            tx = rpc(chain, "eth_getTransactionByHash", [h])
            rc = rpc(chain, "eth_getTransactionReceipt", [h])
        except Exception:  # noqa: BLE001
            ev["errors"] += 1
            bump(ev["excluded"], "rpc_fail")
            continue
        ev["txs_fetched"] += 1
        if not tx or not rc:
            bump(ev["excluded"], "no_receipt")
            continue
        if rc.get("status") != "0x1":
            bump(ev["excluded"], "reverted")
            continue
        sender = (tx.get("from") or "").lower()
        if not sender:
            bump(ev["excluded"], "no_sender")
            continue
        delta = {}
        for lg in rc.get("logs") or []:
            tps = lg.get("topics") or []
            if len(tps) != 3 or (tps[0] or "").lower() != TRANSFER:
                continue
            try:
                v = int(lg.get("data") or "0x0", 16)
            except Exception:  # noqa: BLE001
                continue
            if v <= 0:
                continue
            tok = (lg.get("address") or "").lower()
            f = "0x" + (tps[1] or "")[-40:].lower()
            t = "0x" + (tps[2] or "")[-40:].lower()
            if f == sender:
                delta[tok] = delta.get(tok, 0) - v
            if t == sender:
                delta[tok] = delta.get(tok, 0) + v
        inflow = {k: v for k, v in delta.items() if v > 0}
        outflow = {k: -v for k, v in delta.items() if v < 0}
        try:
            value = int(tx.get("value") or "0x0", 16)
        except Exception:  # noqa: BLE001
            value = 0
        if not inflow:
            bump(ev["excluded"], "no_inflow")
            continue
        if not outflow and value == 0:
            bump(ev["excluded"], "no_outflow")
            continue
        ev["two_sided"] += 1
        need = set(inflow) | set(outflow)
        prices = get_prices(chain, need | {cfg["native"]}, state)
        if any(t not in prices for t in need):
            bump(ev["excluded"], "no_price")
            continue
        if any(prices[t]["conf"] < MIN_CONF for t in need):
            bump(ev["excluded"], "low_confidence")
            continue
        decs, bad = {}, False
        for t in need:
            d = get_decimals(chain, t, state)
            if d is None:
                bad = True
                break
            decs[t] = d
        if bad:
            bump(ev["excluded"], "no_decimals")
            continue
        pnat = prices.get(cfg["native"])
        if not pnat or pnat["conf"] < MIN_CONF or pnat["price"] <= 0:
            bump(ev["excluded"], "no_native_price")
            continue
        try:
            gas_used = int(rc.get("gasUsed") or "0x0", 16)
            gp = int(rc.get("effectiveGasPrice") or tx.get("gasPrice") or "0x0", 16)
        except Exception:  # noqa: BLE001
            gas_used, gp = 0, 0
        if gas_used <= 0 or gp <= 0:
            bump(ev["excluded"], "no_gas")
            continue
        gross_in = sum(v / (10 ** decs[t]) * prices[t]["price"] for t, v in inflow.items())
        gross_out = sum(v / (10 ** decs[t]) * prices[t]["price"] for t, v in outflow.items())
        gas_usd = gas_used * gp / 1e18 * pnat["price"]
        net = gross_in - gross_out - value / 1e18 * pnat["price"] - gas_usd
        ev["priced"] += 1
        rows.append({"sender": sender, "contract": (tx.get("to") or "").lower(),
                     "selector": (tx.get("input") or "0x")[:10],
                     "net": net, "gas_usd": gas_usd, "tx": h})

    by_sender = {}
    for i, r in enumerate(rows):
        by_sender.setdefault(r["sender"], []).append(i)
    repeat = []
    for s, idxs in by_sender.items():
        snet = sum(rows[i]["net"] for i in idxs)
        if len(idxs) < 2 or snet <= 0.05:
            continue
        ev["repeat_senders"] += 1
        ev["repeat_txs"] += len(idxs)
        contracts = {}
        for i in idxs:
            c = rows[i]["contract"]
            contracts[c] = contracts.get(c, 0) + 1
        top = max(contracts, key=contracts.get)
        repeat.append({"chain": chain, "sender": s, "contract": top,
                       "selector": rows[idxs[-1]]["selector"], "count": len(idxs),
                       "net_sum": snet,
                       "gas_usd_avg": sum(rows[i]["gas_usd"] for i in idxs) / len(idxs),
                       "evidence_tx": [rows[i]["tx"] for i in idxs][-3:]})
        for i in idxs:
            rows[i]["repeat"] = True
    for r in rows:
        if r.get("repeat"):
            continue
        ev["opportunities"] += 1
        ev["net_all_usd"] += r["net"]
        if r["net"] > 0:
            ev["positive"] += 1
            ev["net_pos_usd"] += r["net"]
    if rows:
        ev["gas_usd_avg"] = sum(r["gas_usd"] for r in rows) / len(rows)

    try:
        b0 = rpc(chain, "eth_getBlockByNumber", [hex(fb), False])
        b1 = rpc(chain, "eth_getBlockByNumber", [hex(tb), False])
        win = int(b1["timestamp"], 16) - int(b0["timestamp"], 16)
    except Exception:  # noqa: BLE001
        win = 0
        ev["errors"] += 1
    if win <= 0:
        win = int(span * float(cfg["block_sec"]))
    ev["window_sec"] = win
    ev["factor"] = round(min(60.0, 86400.0 / max(win, 1)), 2)
    for r in repeat:
        r["count_24h"] = int(round(r["count"] * ev["factor"]))
        r["est_profit_usd_24h"] = round(r["net_sum"] * ev["factor"], 6)
        r["gas_usd_avg"] = round(r["gas_usd_avg"], 6)
    return ev, repeat


def step(state):
    t0 = time.time()
    errors = 0
    chains_out = {}
    earners = []
    opp = pos = 0
    net = 0.0
    for chain, cfg in CHAINS.items():
        if time.time() - t0 > 45:
            chains_out[chain] = {"skipped": "time_budget"}
            continue
        try:
            ev, repeat = scan_chain(chain, cfg, state)
        except Exception as e:  # noqa: BLE001
            errors += 1
            chains_out[chain] = {"error": str(e)[:200]}
            continue
        errors += ev["errors"]
        opp += ev["opportunities"]
        pos += ev["positive"]
        net += ev["net_pos_usd"]
        for k in ("net_pos_usd", "net_all_usd", "gas_usd_avg"):
            ev[k] = round(ev[k], 6)
        chains_out[chain] = ev
        for r in repeat:
            earners.append({"chain": r["chain"], "address": r["sender"], "contract": r["contract"],
                            "method": "tx.from 自身が両側の資産を動かした swap（selector %s、Swap の sender=ルーターは稼ぎ手にしない）" % r["selector"],
                            "count_24h": r["count_24h"], "est_profit_usd_24h": r["est_profit_usd_24h"],
                            "gas_usd_avg": r["gas_usd_avg"], "speed_race": "unknown",
                            "evidence_tx": r["evidence_tx"]})
    earners.sort(key=lambda x: -x["est_profit_usd_24h"])
    return {"opportunities": opp, "est_net_usd": round(net, 6), "positive": pos, "errors": errors,
            "chains": chains_out, "earners": earners[:10],
            "rule": "稼ぎ手＝取引の送信者（tx.from）。Swap の sender（ルーター）は使わない。機会＝反復でない取引のうち、tx.from 自身の両側の資産移動があり、実価格（信頼度0.9以上）・小数桁・実測ガス（gasUsed×effectiveGasPrice×ネイティブ実価格）・送った value がそろって評価できたもの。est_net_usd はそのプラス分の合計。反復送信者（同一 sender 2 回以上かつ純益合計>0.05ドル）は収益機会から分離し earners にだけ出す。count_24h は窓の実測×factor（上限60倍）の下限見積もり。",
            "sec": round(time.time() - t0, 2)}
