"""ds_scout_forensics_ethereum（scout・fix）: ethereum の直近ブロックを流し見し、同じ送信者が
繰り返し利益を出しているかを取引ごとに照合して測る。

修正（notes/judge/latest.md の DeepSeek 指示 3）:
- 他人の観測利益を当方成績 est_net_usd に混ぜていた（92184.0515 ドル）。今後 est_net_usd は常に 0。
- 支払側（Transfer from=本人）/ 受取側（Transfer to=本人）/ ネイティブ残高差分 /
  decimals / 未価格資産 / ガス（gasUsed×effectiveGasPrice）を照合し、1 つでも未照合なら候補にしない。
- 日換算しない（window の実測のみ）。候補は earners と observed_* に分ける。
自己完結・読み取り専用。中継は research レーン。
"""
import time

import requests

INTERVAL_SEC = 300
ENABLED = True

CALLER = "ds_scout_forensics_ethereum"
RELAY = "http://127.0.0.1:8545/research/ethereum"
LLAMA = "https://coins.llama.fi/prices/current/"
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
NATIVE_KEYS = [
    "coingecko:ethereum",
    "ethereum:0xeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee",
    "ethereum:0x0000000000000000000000000000000000000000",
]
HEADERS = {"X-QD-Caller": CALLER}

BLOCKS = 8
MAX_SENDERS = 8
MAX_RECEIPTS = 30
MAX_BAL_PAIRS = 16
MIN_PROFIT_USD = 0.01
TIME_BUDGET_SEC = 42.0


class RPC:
    def __init__(self):
        self.i = 0
        self.calls = 0

    def call(self, method, params):
        self.i += 1
        self.calls += 1
        r = requests.post(
            RELAY,
            json={"jsonrpc": "2.0", "id": self.i, "method": method, "params": params},
            headers=HEADERS,
            timeout=20,
        )
        j = r.json()
        if isinstance(j, dict) and j.get("error"):
            raise RuntimeError(str(j["error"])[:200])
        return j.get("result")


def _prices(tokens):
    keys = NATIVE_KEYS + ["ethereum:" + t for t in sorted(tokens)]
    r = requests.get(LLAMA + ",".join(keys), timeout=20)
    coins = (r.json() or {}).get("coins", {})
    eth = None
    for k in NATIVE_KEYS:
        p = (coins.get(k) or {}).get("price")
        if p:
            eth = float(p)
            break
    px = {}
    for t in tokens:
        p = (coins.get("ethereum:" + t) or {}).get("price")
        if p:
            px[t] = float(p)
    return eth, px


def step(state):
    t0 = time.time()
    errors = 0
    rpc = RPC()
    dec_cache = state.setdefault("decimals", {})
    seen = state.setdefault("seen_tx", [])
    seen_set = set(seen[-4000:])

    try:
        head = int(rpc.call("eth_blockNumber", []), 16)
    except Exception:
        return {
            "errors": 1, "opportunities": 0, "est_net_usd": 0.0, "positive": 0,
            "earners": [], "note": "eth_blockNumber failed",
        }

    first = max(1, head - BLOCKS + 1)
    blocks = {}
    senders = {}
    scanned = 0
    senders_seen = set()

    for n in range(first, head + 1):
        if time.time() - t0 > TIME_BUDGET_SEC * 0.5:
            break
        try:
            b = rpc.call("eth_getBlockByNumber", [hex(n), True])
        except Exception:
            errors += 1
            continue
        if not b:
            continue
        blocks[n] = int(b["timestamp"], 16)
        for tx in b.get("transactions") or []:
            scanned += 1
            frm = (tx.get("from") or "").lower()
            if not frm:
                continue
            senders_seen.add(frm)
            h = (tx.get("hash") or "").lower()
            if not h or h in seen_set:
                continue
            senders.setdefault(frm, []).append(tx)

    window_sec = (max(blocks.values()) - min(blocks.values())) if len(blocks) >= 2 else 0

    repeat = sorted(
        ((a, t) for a, t in senders.items() if len(t) >= 2),
        key=lambda x: (-len(x[1]), x[0]),
    )[:MAX_SENDERS]

    receipts_read = 0
    measured = 0
    sender_data = {}
    tokens_all = set()

    for addr, txs in repeat:
        if receipts_read >= MAX_RECEIPTS or time.time() - t0 > TIME_BUDGET_SEC:
            break
        txs = sorted(
            txs,
            key=lambda t: (int(t.get("blockNumber") or "0x0", 16),
                           int(t.get("transactionIndex") or "0x0", 16)),
        )
        sd = {
            "in": {}, "out": {}, "gas_wei": 0, "value_wei": 0, "n": 0, "failed": 0,
            "blocks": set(), "hashes": [], "to": {}, "sel": {},
        }
        for tx in txs:
            if receipts_read >= MAX_RECEIPTS or time.time() - t0 > TIME_BUDGET_SEC:
                break
            h = tx.get("hash") or ""
            try:
                rc = rpc.call("eth_getTransactionReceipt", [h])
            except Exception:
                errors += 1
                continue
            receipts_read += 1
            measured += 1
            sd["n"] += 1
            sd["hashes"].append(h)
            to = (tx.get("to") or "").lower()
            sd["to"][to] = sd["to"].get(to, 0) + 1
            sel = (tx.get("input") or "0x")[:10].lower()
            sd["sel"][sel] = sd["sel"].get(sel, 0) + 1
            gas_used = int(rc.get("gasUsed") or "0x0", 16)
            gas_price = int(rc.get("effectiveGasPrice") or tx.get("gasPrice") or "0x0", 16)
            sd["gas_wei"] += gas_used * gas_price
            try:
                sd["value_wei"] += int(tx.get("value") or "0x0", 16)
            except Exception:
                pass
            try:
                sd["blocks"].add(int(tx.get("blockNumber") or "0x0", 16))
            except Exception:
                pass
            if rc.get("status") != "0x1":
                sd["failed"] += 1
                continue
            for lg in rc.get("logs") or []:
                tp = lg.get("topics") or []
                if len(tp) != 3 or (tp[0] or "").lower() != TRANSFER:
                    continue
                token = (lg.get("address") or "").lower()
                if not token:
                    continue
                f = "0x" + (tp[1] or "")[-40:].lower()
                t = "0x" + (tp[2] or "")[-40:].lower()
                data = lg.get("data") or "0x0"
                if data in ("0x", ""):
                    continue
                try:
                    val = int(data, 16)
                except Exception:
                    continue
                if val <= 0:
                    continue
                if f == addr:
                    sd["out"][token] = sd["out"].get(token, 0) + val
                    tokens_all.add(token)
                if t == addr:
                    sd["in"][token] = sd["in"].get(token, 0) + val
                    tokens_all.add(token)
        sender_data[addr] = sd

    for token in sorted(tokens_all):
        if token in dec_cache:
            continue
        try:
            res = rpc.call("eth_call", [{"to": token, "data": "0x313ce567"}, "latest"])
            v = int(res, 16) if res and res != "0x" else -1
            if v < 0 or v > 36:
                v = -1
        except Exception:
            v = -1
            errors += 1
        dec_cache[token] = v

    eth_price, prices = None, {}
    try:
        eth_price, prices = _prices(tokens_all)
    except Exception:
        errors += 1

    bal_pairs = 0
    native_measured = 0
    for addr, sd in sender_data.items():
        sd["native_delta_wei"] = None
        if not sd["blocks"] or time.time() - t0 > TIME_BUDGET_SEC:
            continue
        delta = 0
        ok = True
        for bn in sorted(sd["blocks"]):
            if bal_pairs >= MAX_BAL_PAIRS:
                ok = False
                break
            try:
                b1 = int(rpc.call("eth_getBalance", [addr, hex(bn - 1)]), 16)
                b2 = int(rpc.call("eth_getBalance", [addr, hex(bn)]), 16)
                bal_pairs += 1
                delta += b2 - b1
            except Exception:
                errors += 1
                ok = False
                break
        if ok:
            sd["native_delta_wei"] = delta
            native_measured += 1

    verified_txs = 0
    verified_senders = 0
    pos_senders = 0
    unpriced_txs = 0
    mismatch_txs = 0
    native_unmeasured_txs = 0
    failed_txs = sum(sd["failed"] for sd in sender_data.values())
    earners = []
    observed_total = 0.0

    for addr, sd in sender_data.items():
        if sd["n"] == 0 or sd["failed"] == sd["n"]:
            continue
        if sd.get("native_delta_wei") is None:
            native_unmeasured_txs += sd["n"]
            continue
        if eth_price is None:
            unpriced_txs += sd["n"]
            continue
        ok = True
        in_usd = 0.0
        out_usd = 0.0
        for token, raw in sd["in"].items():
            d = dec_cache.get(token, -1)
            p = prices.get(token)
            if d is None or d < 0 or p is None:
                ok = False
                break
            in_usd += raw / (10.0 ** d) * p
        if ok:
            for token, raw in sd["out"].items():
                d = dec_cache.get(token, -1)
                p = prices.get(token)
                if d is None or d < 0 or p is None:
                    ok = False
                    break
                out_usd += raw / (10.0 ** d) * p
        if not ok:
            unpriced_txs += sd["n"]
            continue
        expected = -(sd["value_wei"] + sd["gas_wei"])
        if sd["native_delta_wei"] != expected:
            mismatch_txs += sd["n"]
            continue
        verified_txs += sd["n"]
        verified_senders += 1
        gas_usd = sd["gas_wei"] / 1e18 * eth_price
        native_usd = sd["native_delta_wei"] / 1e18 * eth_price
        net = in_usd - out_usd + native_usd
        if net <= MIN_PROFIT_USD:
            continue
        pos_senders += 1
        observed_total += net
        main_to = max(sd["to"].items(), key=lambda kv: kv[1])[0] if sd["to"] else ""
        main_sel = max(sd["sel"].items(), key=lambda kv: kv[1])[0] if sd["sel"] else ""
        earners.append({
            "chain": "ethereum",
            "address": addr,
            "contract": main_to,
            "selector": main_sel,
            "method": ("repeat sender %d txs: 支払側/受取側 Transfer × DefiLlama 実価格 + "
                       "ネイティブ残高差分 − ガス（照合済み・日換算なし）; to %s selector %s"
                       % (sd["n"], main_to, main_sel)),
            "count_24h": sd["n"],
            "est_profit_usd_24h": round(net, 4),
            "gas_usd_avg": round(gas_usd / sd["n"], 6) if sd["n"] else 0.0,
            "speed_race": "unknown",
            "evidence_tx": sd["hashes"][:3],
            "window_sec": int(window_sec),
        })

    earners.sort(key=lambda e: -e["est_profit_usd_24h"])
    earners = earners[:10]

    for sd in sender_data.values():
        for h in sd["hashes"]:
            hl = h.lower()
            if hl and hl not in seen_set:
                seen.append(hl)
                seen_set.add(hl)
    state["seen_tx"] = seen[-4000:]
    state["decimals"] = dec_cache

    day = time.strftime("%Y-%m-%d", time.gmtime(time.time() + 9 * 3600))
    dkeys = state.setdefault("day_keys", [])
    dset = set(dkeys[-5000:])
    by_day = state.setdefault("by_day_jst", {})
    for e in earners:
        key = "%s|%s|%s|%s" % (day, e["address"], e["contract"], e["selector"])
        if key not in dset:
            dset.add(key)
            dkeys.append(key)
            by_day[day] = by_day.get(day, 0) + 1
    state["day_keys"] = dkeys[-5000:]
    state["by_day_jst"] = dict(list(by_day.items())[-14:])

    return {
        "errors": errors,
        "opportunities": pos_senders,
        "est_net_usd": 0.0,
        "positive": 0,
        "chain": "ethereum",
        "head": head,
        "block_from": first,
        "blocks_scanned": len(blocks),
        "window_sec": int(window_sec),
        "scanned_txs": scanned,
        "senders_seen": len(senders_seen),
        "repeat_senders": len(repeat),
        "receipts_read": receipts_read,
        "measured_txs": measured,
        "verified_txs": verified_txs,
        "verified_senders": verified_senders,
        "pos_senders": pos_senders,
        "unpriced_txs": unpriced_txs,
        "native_mismatch_txs": mismatch_txs,
        "native_unmeasured_txs": native_unmeasured_txs,
        "failed_txs": failed_txs,
        "native_delta_measured": native_measured,
        "observed_net_usd_window": round(observed_total, 4),
        "earners_count": len(earners),
        "earners": earners,
        "opportunities_by_day_jst": state["by_day_jst"],
        "decimals_cached": len(dec_cache),
        "rpc_calls": rpc.calls,
        "note": "earner profits are observed (not our score); est_net_usd stays 0; no 24h scaling",
        "elapsed_sec": round(time.time() - t0, 2),
    }
