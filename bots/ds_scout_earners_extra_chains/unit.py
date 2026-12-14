"""ds_scout_earners_extra_chains（scout）：soneium・ink・mode・blast・worldchain の
ERC20 Transfer ログを流し見して「同じ送信者が繰り返し利益を出している」相手を探す。

2026-12-14 18:25 の修正（判定役 notes/judge/latest.md の指示 2）：
- 計測した件数（measured / per_chain）と自分の paper 機会（opportunities）を分ける。
  scout は取引しないので opportunities / est_net_usd / positive は常に 0。
- 送信者ごとの反復回数と合計純益（per_sender）を出し、earners が 0 件の理由を
  reason_no_earners に残す。
- ネイティブ（ETH）の支払いと実測ガス（gasUsed×effectiveGasPrice）を純益から引く。
- research レーンの容量切れ（no capacity / denied）と、取引 0 件を別の欄で数える。

自己完結。中継の research レーンだけを読む。取引は送らない。
"""
import time

import requests

INTERVAL_SEC = 900
ENABLED = True

CALLER = "ds_scout_earners_extra_chains"
RELAY = "http://127.0.0.1:8545"
LLAMA = "https://coins.llama.fi/prices/current/"

TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
SWAP_LABELS = {
    "0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822": "swap_v2",
    "0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67": "swap_v3",
    "0xe413a321e8681d831f4dbccbca790d2952b56f977908e45be37335533e005286": "liquidation_aave",
    "0x298637f684da70674f26509b10f07ec2fbc77a335ab1e7d6215a4b2484d8bb52": "liquidation_compound",
}
CHAINS = {"soneium": 2, "ink": 1, "mode": 2, "blast": 2, "worldchain": 2}
WINDOW = 150
MAX_TXS = 10
NATIVE_KEYS = ["coingecko:ethereum", "ethereum:0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2"]


def rpc(chain, method, params, timeout=15):
    r = requests.post(f"{RELAY}/research/{chain}",
                      json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                      headers={"X-QD-Caller": CALLER}, timeout=timeout)
    j = r.json()
    if "error" in j:
        raise RuntimeError(str(j["error"].get("message", j["error"]))[:150])
    return j.get("result")


def topic_addr(t):
    return ("0x" + t[-40:]).lower()


def get_prices(keys):
    out = {}
    keys = [k for k in dict.fromkeys(keys) if k]
    for i in range(0, len(keys), 20):
        chunk = keys[i:i + 20]
        try:
            j = requests.get(LLAMA + ",".join(chunk), timeout=20).json()
        except Exception:  # noqa: BLE001
            continue
        for k, v in (j.get("coins") or {}).items():
            out[k.lower()] = v
    return out


def step(state):
    t0 = time.time()
    deadline = t0 + 55
    errors = 0
    per_chain = {}
    rows_by_chain = {}
    token_keys = set()

    for chain in CHAINS:
        info = {"logs": 0, "txs": 0, "priced_txs": 0, "positive_txs": 0, "net_sum_usd": 0.0,
                "excluded": {}, "errors": 0, "capacity": 0, "range": [0, 0]}
        per_chain[chain] = info
        rows_by_chain[chain] = []
        if time.time() > deadline:
            info["skipped"] = "deadline"
            continue
        try:
            head = int(rpc(chain, "eth_blockNumber", []), 16)
            frm = max(0, head - WINDOW)
            info["range"] = [frm, head]
            logs = rpc(chain, "eth_getLogs",
                       [{"fromBlock": hex(frm), "toBlock": hex(head), "topics": [TRANSFER]}],
                       timeout=25) or []
            info["logs"] = len(logs)
        except Exception as e:  # noqa: BLE001
            errors += 1
            info["errors"] += 1
            msg = str(e).lower()
            if "capacity" in msg or "denied" in msg:
                info["capacity"] += 1
            info["logs_error"] = str(e)[:150]
            continue

        by_tx = {}
        for l in logs:
            h = (l.get("transactionHash") or "").lower()
            if h:
                by_tx.setdefault(h, []).append(l)
        hashes = list(by_tx.keys())
        step_n = max(1, len(hashes) // MAX_TXS) if hashes else 1
        sample = hashes[::step_n][:MAX_TXS]
        info["txs"] = len(sample)

        for h in sample:
            if time.time() > deadline:
                info["excluded"]["deadline"] = info["excluded"].get("deadline", 0) + 1
                break
            try:
                rc = rpc(chain, "eth_getTransactionReceipt", [h])
            except Exception:  # noqa: BLE001
                errors += 1
                info["errors"] += 1
                info["excluded"]["receipt_error"] = info["excluded"].get("receipt_error", 0) + 1
                continue
            if not rc or rc.get("status") != "0x1":
                info["excluded"]["reverted"] = info["excluded"].get("reverted", 0) + 1
                continue
            sender = (rc.get("from") or "").lower()
            contract = (rc.get("to") or "").lower()
            if not sender:
                info["excluded"]["no_sender"] = info["excluded"].get("no_sender", 0) + 1
                continue
            try:
                tx = rpc(chain, "eth_getTransactionByHash", [h]) or {}
            except Exception:  # noqa: BLE001
                tx = {}
            try:
                value_wei = int(tx.get("value") or "0x0", 16)
            except (TypeError, ValueError):
                value_wei = 0
            try:
                gas_used = int(rc.get("gasUsed") or "0x0", 16)
            except (TypeError, ValueError):
                gas_used = 0
            gp_hex = rc.get("effectiveGasPrice") or tx.get("gasPrice") or "0x0"
            try:
                gas_wei = gas_used * int(gp_hex, 16)
            except (TypeError, ValueError):
                gas_wei = 0

            legs, topics0 = {}, set()
            for l in by_tx.get(h, []):
                tp = [str(t).lower() for t in (l.get("topics") or [])]
                if not tp:
                    continue
                topics0.add(tp[0])
                if tp[0] != TRANSFER or len(tp) < 3:
                    continue
                a, b = topic_addr(tp[1]), topic_addr(tp[2])
                if a == b or sender not in (a, b):
                    continue
                raw = l.get("data") or "0x0"
                try:
                    amt = int(raw, 16) if len(raw) > 2 else 0
                except ValueError:
                    amt = 0
                if amt <= 0:
                    continue
                tok = (l.get("address") or "").lower()
                legs[tok] = legs.get(tok, 0) + (amt if b == sender else -amt)

            label = "erc20_transfer"
            for t in topics0:
                if t in SWAP_LABELS:
                    label = SWAP_LABELS[t]
                    break
            rows_by_chain[chain].append({"hash": h, "sender": sender, "contract": contract,
                                         "value_wei": value_wei, "gas_wei": gas_wei,
                                         "legs": legs, "method": label})
            token_keys.update(f"{chain}:{k}" for k in legs)

    px = get_prices(list(token_keys) + NATIVE_KEYS)
    native = None
    for k in NATIVE_KEYS:
        c = px.get(k.lower()) or {}
        try:
            p = float(c.get("price") or 0)
        except (TypeError, ValueError):
            p = 0.0
        if p > 0:
            native = p
            break

    senders = {}
    measured = {"txs": 0, "priced": 0, "positive": 0, "net_sum_usd": 0.0}
    for chain, rows in rows_by_chain.items():
        info = per_chain[chain]
        measured["txs"] += info["txs"]
        for r in rows:
            inc = 0.0
            out = 0.0
            priced = True
            has_in = has_out = False
            for tok, raw in r["legs"].items():
                c = px.get(f"{chain}:{tok}") or {}
                if not c.get("price") or c.get("decimals") is None or (c.get("confidence") or 0) < 0.9:
                    priced = False
                    break
                v = raw / (10 ** int(c["decimals"])) * float(c["price"])
                if raw > 0:
                    inc += v
                    has_in = True
                else:
                    out += -v
                    has_out = True
            if not priced:
                info["excluded"]["no_price"] = info["excluded"].get("no_price", 0) + 1
                continue
            if native is None:
                info["excluded"]["no_gas_price"] = info["excluded"].get("no_gas_price", 0) + 1
                continue
            if not has_in and not has_out:
                info["excluded"]["not_direct"] = info["excluded"].get("not_direct", 0) + 1
                continue
            value_usd = r["value_wei"] / 1e18 * native
            gas_usd = r["gas_wei"] / 1e18 * native
            if not has_out and value_usd <= 0.0:
                info["excluded"]["one_sided"] = info["excluded"].get("one_sided", 0) + 1
                continue
            net = inc - out - value_usd - gas_usd
            info["priced_txs"] += 1
            info["net_sum_usd"] = round(info["net_sum_usd"] + net, 6)
            measured["priced"] += 1
            measured["net_sum_usd"] = round(measured["net_sum_usd"] + net, 6)
            if net > 0:
                info["positive_txs"] += 1
                measured["positive"] += 1
            key = (chain, r["sender"])
            s = senders.setdefault(key, {"chain": chain, "address": r["sender"], "contract": r["contract"],
                                         "count": 0, "positive": 0, "net_sum_usd": 0.0,
                                         "gas_sum_usd": 0.0, "methods": {}, "txs": []})
            s["count"] += 1
            s["net_sum_usd"] = round(s["net_sum_usd"] + net, 6)
            s["gas_sum_usd"] = round(s["gas_sum_usd"] + gas_usd, 6)
            if net > 0:
                s["positive"] += 1
            s["methods"][r["method"]] = s["methods"].get(r["method"], 0) + 1
            if len(s["txs"]) < 3:
                s["txs"].append(r["hash"])

    per_sender = {}
    for (chain, _a), s in senders.items():
        per_sender.setdefault(chain, []).append({"address": s["address"], "contract": s["contract"],
                                                 "count": s["count"], "positive": s["positive"],
                                                 "net_sum_usd": s["net_sum_usd"]})
    for chain in per_sender:
        per_sender[chain].sort(key=lambda x: -x["net_sum_usd"])
        per_sender[chain] = per_sender[chain][:10]

    earners = []
    for (chain, _a), s in senders.items():
        if s["count"] < 2 or s["net_sum_usd"] <= 0:
            continue
        factor = min(60.0, (86400.0 / max(1, CHAINS.get(chain, 2))) / WINDOW)
        methods = sorted(s["methods"].items(), key=lambda kv: -kv[1])
        earners.append({"chain": chain, "address": s["address"], "contract": s["contract"],
                        "method": ",".join(m for m, _n in methods),
                        "count_24h": int(round(s["count"] * factor)),
                        "est_profit_usd_24h": round(s["net_sum_usd"] * factor, 6),
                        "gas_usd_avg": round(s["gas_sum_usd"] / s["count"], 6),
                        "speed_race": "unknown", "evidence_tx": s["txs"][:3]})
    earners.sort(key=lambda e: -e["est_profit_usd_24h"])
    earners = earners[:10]

    if not earners:
        if measured["priced"] == 0:
            cap = sum(i["capacity"] for i in per_chain.values())
            exc = {}
            for i in per_chain.values():
                for k, v in i["excluded"].items():
                    exc[k] = exc.get(k, 0) + v
            if cap >= max(1, len(CHAINS) // 2):
                reason = "capacity_or_rpc"
            elif exc.get("no_price", 0) >= exc.get("one_sided", 0):
                reason = "no_price"
            else:
                reason = "one_sided_or_not_direct"
        else:
            reason = "no_repeat_positive_sender"
    else:
        reason = ""

    state["runs"] = int(state.get("runs", 0)) + 1
    return {"chains_scanned": len(CHAINS), "earners": earners, "per_chain": per_chain,
            "per_sender": per_sender, "measured": measured, "reason_no_earners": reason,
            "opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": errors,
            "sec": round(time.time() - t0, 2),
            "rule": "earners＝取引の送信者（tx.from）。利益＝送信者宛 ERC20 純増−送信者からの減少（llama 実価格・小数桁・confidence>=0.9）−ネイティブ支払い（tx.value 実価格）−実測ガス（gasUsed×effectiveGasPrice×ネイティブ実価格）。片側だけの入金（無料受け取り）・not_direct・価格欠損は除外し、欄ごとに数える。scout は取引しないので opportunities / est_net_usd / positive は常に 0、計測は measured / per_sender に出す。count_24h と est_profit_usd_24h は観測窓（150ブロック）の実測×factor（上限60倍）の下限見積もり。"}
