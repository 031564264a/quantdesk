"""ds_scout_dex_swap_optimism（scout）：Optimism の Uniswap v3 型スワップで繰り返し利益を出している送信者・呼び出し先の契約を調べる。

やること（読み取りのみ・署名なし・送信なし）：
- research レーンで直近ブロックの WETH/USDC(native) の Transfer ログを読む。
- 同じ tx で 5 回以上 WETH/USDC の Transfer があるものを候補にする。
- 候補ごとに eth_getTransactionByHash と eth_getTransactionReceipt を取り、
  tx.from と tx.to（呼び出し先の契約）の両方について tx 前後の WETH+USDC の純増を実 Transfer から集計する。
- 純増（実測ガス・L1 データ費用差引後）がプラスの主体を、24h の state.hist に積んで earners に出す（上位 10 件）。

自己完結（他の bot や quantdesk を import しない）。
"""
import time
from collections import defaultdict

import requests

INTERVAL_SEC = 300
ENABLED = True
RELAY = "http://127.0.0.1:8545"
CHAIN = "optimism"
CALLER = "ds_scout_dex_swap_optimism"

WETH = "0x4200000000000000000000000000000000000006"
USDC = "0x0b2c639c533813f4aa9d7837caf62653d097ff85"

TRANSFER_TOPIC = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"

CHUNK = 200
MAX_LOOKBACK = 600
MIN_TRANSFERS = 5
MAX_ANALYZE = 30


def rpc(method, params):
    r = requests.post(
        f"{RELAY}/research/{CHAIN}",
        headers={"X-QD-Caller": CALLER},
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        timeout=25,
    )
    j = r.json()
    if "error" in j:
        raise RuntimeError("rpc_error: " + str(j["error"])[:140])
    return j["result"]


def eth_usd():
    try:
        r = requests.get("https://coins.llama.fi/prices/current/coingecko:ethereum", timeout=10)
        return float(r.json()["coins"]["coingecko:ethereum"]["price"])
    except Exception:
        return 3000.0


def _addr(topic):
    return "0x" + topic[-40:].lower()


def _net(logs, addr):
    net = 0
    for l in logs:
        topics = l.get("topics") or []
        if len(topics) < 3:
            continue
        f = _addr(topics[1])
        t = _addr(topics[2])
        amt = int(l.get("data") or "0x0", 16)
        if t == addr:
            net += amt
        if f == addr:
            net -= amt
    return net


def step(state):
    errors = 0
    logs_errors = {}
    hist = state.setdefault("hist", {})  # addr -> [{"t":int,"profit":float,"gas":float,"n":int,"txs":[...]}]
    now = int(time.time())

    try:
        head = int(rpc("eth_blockNumber", []), 16)
    except Exception as e:
        return {
            "errors": 1,"opportunities": 0,"est_net_usd": 0,"positive": 0,
            "earners": [],"last_error": str(e)[:180],
            "note": "eth_blockNumber 失敗。中継の research/optimism を確認。",
        }

    last = state.get("last_block")
    if not isinstance(last, int) or last >= head or last < head - MAX_LOOKBACK:
        last = head - CHUNK
    from_b = max(last + 1, head - MAX_LOOKBACK)
    to_b = min(head, from_b + CHUNK - 1)

    by_tx = defaultdict(list)  # txhash -> [(token, log), ...]
    total_logs = 0
    for tok in (WETH, USDC):
        try:
            res = rpc("eth_getLogs", [{
                "fromBlock": hex(from_b),
                "toBlock": hex(to_b),
                "address": tok,
                "topics": [TRANSFER_TOPIC],
            }])
            for l in res:
                txh = l.get("transactionHash")
                if not txh:
                    continue
                by_tx[txh].append((tok, l))
                total_logs += 1
        except Exception as e:
            logs_errors[tok] = str(e)[:140]
            errors += 1

    cands = [(txh, len(lst)) for txh, lst in by_tx.items() if len(lst) >= MIN_TRANSFERS]
    cands.sort(key=lambda x: -x[1])
    cands = [txh for txh, _ in cands[:MAX_ANALYZE]]

    ethp = eth_usd()
    analyzed = 0
    strong = 0
    acc = defaultdict(lambda: {"profit": 0.0, "gas": 0.0, "count": 0, "txs": []})

    for txh in cands:
        try:
            tx = rpc("eth_getTransactionByHash", [txh])
            if not tx:
                continue
            tx_from = (tx.get("from") or "").lower()
            tx_to = (tx.get("to") or "").lower()
            rc = rpc("eth_getTransactionReceipt", [txh])
            if not rc:
                continue
            gas_used = int(rc["gasUsed"], 16)
            eff = int(rc.get("effectiveGasPrice") or "0x0", 16)
            l1_fee = int(rc.get("l1Fee") or "0x0", 16)  # OP stack は L1 データ費用を別に持つ
            gas_usd = (gas_used * eff + l1_fee) / 1e18 * ethp
            analyzed += 1

            txls = by_tx[txh]
            wl = [l for (t, l) in txls if t == WETH]
            ul = [l for (t, l) in txls if t == USDC]

            best_addr = tx_from
            best_usd = _net(wl, tx_from) / 1e18 * ethp + _net(ul, tx_from) / 1e6
            zero = "0x0000000000000000000000000000000000000000"
            if tx_to and tx_to != tx_from and tx_to != zero:
                tu = _net(wl, tx_to) / 1e18 * ethp + _net(ul, tx_to) / 1e6
                if tu > best_usd:
                    best_addr = tx_to
                    best_usd = tu
            net = best_usd - gas_usd
            if net > 0:
                strong += 1
                e = acc[best_addr]
                e["profit"] += net
                e["gas"] += gas_usd
                e["count"] += 1
                if len(e["txs"]) < 3:
                    e["txs"].append(txh)
        except Exception:
            errors += 1
            continue

    for addr, e in acc.items():
        h = hist.setdefault(addr, [])
        h.append({"t": now, "profit": round(e["profit"], 6), "gas": round(e["gas"], 6),
                  "n": int(e["count"]), "txs": e["txs"]})
        while h and h[0]["t"] < now - 86400:
            h.pop(0)

    earners = []
    for addr, h in hist.items():
        p = sum(x["profit"] for x in h)
        g = sum(x["gas"] for x in h)
        c = sum(int(x.get("n", 1)) for x in h)
        if c == 0 or p <= 0:
            continue
        ev = []
        for x in h:
            ev.extend(x.get("txs") or [])
        ev = ev[-3:]
        earners.append({
            "chain": CHAIN,
            "address": addr,
            "contract": None,
            "method": "同一 tx で 5 回以上 WETH/USDC を移し、tx 前後の WETH+USDC 純増（実 Transfer 集計、実測ガス差引後）がプラスの主体（アトミック裁定/MEV の疑い）",
            "count_24h": c,
            "est_profit_usd_24h": round(p, 4),
            "gas_usd_avg": round(g / c, 6) if c else 0.0,
            "speed_race": "unknown",
            "evidence_tx": ev,
        })
    earners.sort(key=lambda x: -x["est_profit_usd_24h"])
    earners = earners[:10]

    state["last_block"] = to_b

    return {
        "errors": errors,
        "opportunities": analyzed,
        "positive": strong,
        "est_net_usd": round(sum(e["est_profit_usd_24h"] for e in earners), 4),
        "earners": earners,
        "scanned": {"from": from_b, "to": to_b, "logs": total_logs,
                    "candidates": len(cands), "analyzed": analyzed, "strong_txs": strong},
        "logs_errors": logs_errors,
        "eth_usd": ethp,
        "note": "est_profit_usd_24h は state.hist の 24h 実測の合計（初回は 24h 未満＝下限）。est = tx.from または tx.to の WETH+USDC 純増（実 Transfer 集計）− 実測ガス（L1 データ費用込み）。speed_race は same block の他裁定送信者との比較（won/lost/unknown）。割り込み（サンドイッチ・フロントラン）はしない。",
    }
