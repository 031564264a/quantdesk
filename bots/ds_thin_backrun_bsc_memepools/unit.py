"""ds_thin_backrun_bsc_memepools（runner の単位、fix 版）：BSC の PancakeSwap V2 系で同一ブロック・同一プールに反対方向の Swap が続く thin-pool backrun の機会を測る。

根拠（notes/earners）: bsc-0x19454da6 / bsc-0x29969301 / bsc-0x98dbea0f（本物と確認済み）。
判定役の指示11の修正点:
- 根拠から bsc-0x306cd1b6 を外した（u_earner_follow で priced 31・net −1640.38・positive 0.258）。
- 固定 130,000 gas の試算は model_only として別フィールドにし、各 tx の receipt の実測 gasUsed×effectiveGasPrice と分ける。
- 反対方向 Swap の存在だけで勝ちにしない。paper は確定ブロックの再生なので detect_block（観測 head）と winner_block（相手 tx のブロック）を比べ、won は detect_block < winner_block のときだけ。実際は lost/unknown になる。
自己完結（json, time, requests のみ）。チェーンは中継だけ。署名・送金はしない。
"""
import json
import time

import requests

INTERVAL_SEC = 300
ENABLED = True
RELAY = "http://127.0.0.1:8545"
CALLER = "ds_thin_backrun_bsc_memepools"
CHAIN = "bsc"
LANE = "paper"

SWAP_TOPIC = "0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822"
TRANSFER_TOPIC = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
DEPOSIT_TOPIC = "0xe1fffcc4923d04b559f4d29a8bfc6cda04eb5b0d3c460751c2402c5c5cc9109c"
WITHDRAW_TOPIC = "0x7fcf532c15f0a6db0bd6d0e038bea71d30d808c7d98cb3bf7268a95bf5081b65"
WBNB = "0xbb4cdb9cbd36b01bd1cbaebf2de08d9173bc095c"
BNB_PRICE_KEY = "coingecko:binancecoin"
MODEL_GAS = 130000
MAX_CAND = 8


def _post(method, params):
    r = requests.post(
        f"{RELAY}/{LANE}/{CHAIN}",
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        headers={"Content-Type": "application/json", "X-QD-Caller": CALLER},
        timeout=25,
    )
    j = r.json()
    if "error" in j:
        raise RuntimeError(str(j["error"].get("message", j["error"]))[:140])
    return j.get("result")


def _hexn(x):
    if isinstance(x, str):
        return int(x, 16) if x else 0
    return int(x or 0)


def _addr(topic):
    t = topic[-40:]
    return ("0x" + t).lower()


def _decimals(state, tok):
    cache = state.setdefault("decimals", {})
    if tok in cache:
        return cache[tok]
    val = 18
    try:
        res = _post("eth_call", [{"to": tok, "data": "0x313ce567"}, "latest"])
        d = int(res, 16)
        if 0 <= d <= 30:
            val = d
    except Exception:  # noqa: BLE001
        pass
    cache[tok] = val
    return val


def _prices(keys):
    out = {}
    keys = sorted(set(keys))
    for i in range(0, len(keys), 40):
        chunk = keys[i:i + 40]
        try:
            j = requests.get("https://coins.llama.fi/prices/current/" + ",".join(chunk), timeout=20).json()
            for k, v in (j.get("coins") or {}).items():
                p = (v or {}).get("price")
                if p:
                    out[k.lower()] = float(p)
        except Exception:  # noqa: BLE001
            pass
    return out


def _sender_net(receipt, sender):
    """receipt のログから送信者の ERC20（+WBNB の wrap/unwrap）正味増減を出す。ネイティブ BNB は trace 無しでは取れないので数えない。"""
    net = {}
    for lg in receipt.get("logs") or []:
        topics = lg.get("topics") or []
        if not topics:
            continue
        t0 = topics[0].lower()
        data = lg.get("data") or "0x"
        caddr = (lg.get("address") or "").lower()
        if t0 == TRANSFER_TOPIC and len(topics) >= 3 and len(data) >= 66:
            frm = _addr(topics[1])
            to = _addr(topics[2])
            val = int(data[2:66], 16)
            if frm == sender:
                net[caddr] = net.get(caddr, 0) - val
            if to == sender:
                net[caddr] = net.get(caddr, 0) + val
        elif t0 == DEPOSIT_TOPIC and len(topics) >= 2 and len(data) >= 66 and caddr == WBNB:
            if _addr(topics[1]) == sender:
                net[WBNB] = net.get(WBNB, 0) + int(data[2:66], 16)
        elif t0 == WITHDRAW_TOPIC and len(topics) >= 2 and len(data) >= 66 and caddr == WBNB:
            if _addr(topics[1]) == sender:
                net[WBNB] = net.get(WBNB, 0) - int(data[2:66], 16)
    return {k: v for k, v in net.items() if v != 0}


def _candidates(logs):
    groups = {}
    for lg in logs:
        try:
            bn = _hexn(lg.get("blockNumber"))
            li = _hexn(lg.get("logIndex"))
        except Exception:  # noqa: BLE001
            continue
        pool = (lg.get("address") or "").lower()
        groups.setdefault((bn, pool), []).append((li, lg))
    cands = []
    for (bn, pool), arr in groups.items():
        arr.sort(key=lambda x: x[0])
        prev_dir = None
        prev_tx = None
        for _li, lg in arr:
            tx = (lg.get("transactionHash") or "").lower()
            if not tx:
                continue
            if tx == prev_tx:
                continue
            data = lg.get("data") or "0x"
            if len(data) < 2 + 64 * 4:
                continue
            try:
                a0in = int(data[2:66], 16)
                a1in = int(data[66:130], 16)
                a0out = int(data[130:194], 16)
                a1out = int(data[194:258], 16)
            except Exception:  # noqa: BLE001
                continue
            if a0in > 0 and a1out > 0:
                d = "0to1"
            elif a1in > 0 and a0out > 0:
                d = "1to0"
            else:
                continue
            if prev_dir is not None and d != prev_dir:
                cands.append({"block": bn, "pool": pool, "tx": tx, "prev_tx": prev_tx,
                              "dir": d, "prev_dir": prev_dir})
            prev_dir = d
            prev_tx = tx
    return cands


def step(state):
    t0 = time.time()
    errors = 0
    try:
        head = _hexn(_post("eth_blockNumber", []))
    except Exception:  # noqa: BLE001
        return {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 1,
                "note": "eth_blockNumber failed"}
    gas_price = 0
    try:
        gas_price = _hexn(_post("eth_gasPrice", []))
    except Exception:  # noqa: BLE001
        errors += 1

    window = 4
    frm = max(0, head - window + 1)
    logs = []
    try:
        logs = _post("eth_getLogs", [{"fromBlock": hex(frm), "toBlock": hex(head),
                                       "topics": [SWAP_TOPIC]}]) or []
    except Exception:  # noqa: BLE001
        errors += 1
    logs = logs[-600:]

    seen = state.setdefault("seen", [])
    seen_set = set(seen)
    cands = [c for c in _candidates(logs) if c["tx"] not in seen_set]
    cands = cands[:MAX_CAND]

    receipts = {}
    nets = {}
    failed = 0
    need = {WBNB, BNB_PRICE_KEY}
    need_tokens = set()
    for c in cands:
        try:
            rc = _post("eth_getTransactionReceipt", [c["tx"]])
        except Exception:  # noqa: BLE001
            errors += 1
            continue
        if not rc:
            continue
        if rc.get("status") == "0x0":
            failed += 1
            continue
        sender = (rc.get("from") or "").lower()
        if not sender:
            continue
        net = _sender_net(rc, sender)
        receipts[c["tx"]] = (rc, sender)
        nets[c["tx"]] = net
        need_tokens.update(net.keys())
    for tok in need_tokens:
        need.add(f"bsc:{tok}".lower())
    prices = _prices(need)
    bnb_usd = prices.get(BNB_PRICE_KEY, 0.0)
    gas_model_usd = (MODEL_GAS * gas_price / 1e18) * bnb_usd if bnb_usd else 0.0

    opportunities = 0
    priced = 0
    unpriced = 0
    positive = 0
    est_total = 0.0
    gas_actual_sum = 0.0
    races = []
    race_counts = {"won": 0, "lost": 0, "unknown": 0}

    for c in cands:
        if c["tx"] not in receipts:
            continue
        rc, sender = receipts[c["tx"]]
        net = nets.get(c["tx"]) or {}
        try:
            gused = _hexn(rc.get("gasUsed"))
            gp = _hexn(rc.get("effectiveGasPrice")) if rc.get("effectiveGasPrice") else gas_price
        except Exception:  # noqa: BLE001
            gused, gp = 0, gas_price
        g_usd = (gused * gp / 1e18) * bnb_usd if bnb_usd else 0.0
        gas_actual_sum += g_usd

        usd = 0.0
        missing = (not net) or (bnb_usd == 0.0)
        for tok, raw in net.items():
            p = prices.get(f"bsc:{tok}".lower())
            if p is None:
                missing = True
                continue
            dec = _decimals(state, tok)
            usd += (raw / (10 ** dec)) * p
        net_usd = round(usd - g_usd, 6) if not missing else 0.0
        opportunities += 1
        if missing:
            unpriced += 1
        else:
            priced += 1
            est_total += net_usd
            if net_usd > 0:
                positive += 1

        detect_block = head
        winner_block = c["block"]
        if detect_block < winner_block:
            race = "won"
        elif detect_block == winner_block:
            race = "unknown"
        else:
            race = "lost"
        race_counts[race] += 1
        races.append({
            "race": race,
            "detect_block": detect_block,
            "winner_block": winner_block,
            "pool": c["pool"],
            "tx": c["tx"],
            "sender": sender,
            "dir": c["dir"],
            "priced": not missing,
            "est_net_usd": net_usd,
            "gas_actual_usd": round(g_usd, 6),
            "gas_used": gused,
            "gas_model_only_usd_130k": round((MODEL_GAS * gas_price / 1e18) * bnb_usd, 6) if bnb_usd else 0.0,
            "model_only": missing,
        })
        seen.append(c["tx"])

    state["seen"] = seen[-400:]
    state["last"] = {"head_block": head, "window_blocks": window}

    return {
        "opportunities": opportunities,
        "est_net_usd": round(est_total, 6),
        "positive": positive,
        "errors": errors,
        "head_block": head,
        "window_blocks": window,
        "swap_logs": len(logs),
        "backrun_candidates": len(cands),
        "failed_txs": failed,
        "priced_txs": priced,
        "unpriced_txs": unpriced,
        "races": races[:20],
        "race_counts": race_counts,
        "race_note": "paper は確定ブロックの再生なので detect_block>=winner_block になり won にはならない（lost/unknown のみ）",
        "gas_actual_usd_avg": round(gas_actual_sum / opportunities, 6) if opportunities else 0.0,
        "gas_model_only_usd_130k": round(gas_model_usd, 6),
        "gas_model_note": "model_only: 130000 gas x eth_gasPrice。実測は各 tx の receipt の gasUsed x effectiveGasPrice（gas_actual_usd）",
        "bnb_usd": bnb_usd,
        "elapsed_sec": round(time.time() - t0, 2),
    }
