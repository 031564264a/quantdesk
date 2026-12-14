"""ds_thin_backrun_avalanche（runner の単位）：Avalanche の thin-pool backrun を測る。

まねる相手：notes/earners/avalanche-0x77700000.md（0x7770000004323b56d6231592f753bd48d7e523e5、
呼び出し先 0x804226ca4edb38e7ef56d16d16e92dc3223347a0）。同一ブロック内で同じ V2 系プールに
反対方向の Swap（2 本目）を出して歪みを戻す手口。24 時間 300 回・推定 207.39 ドル・速さ勝負 yes
（本物と確認済み）。相手の利益は写さず、当方の入力上限（300 ドル）・プールの実レザーブ・
2 本目の receipt の実測ガスから、当方の取引として試算し直す。
読み取りは中継 /paper/avalanche のみ。署名・送信・割り込みはしない。
"""
import math
import time

import requests

INTERVAL_SEC = 300
ENABLED = True

NAME = "ds_thin_backrun_avalanche"
CHAIN = "avalanche"
RELAY = "http://127.0.0.1:8545"
SWAP_TOPIC = "0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822"
WAVAX = "0xb31f66aa3c1e785363f0875a1b74e27b85fd66c7"
EARNABLE = {
    "0x7770000004323b56d6231592f753bd48d7e523e5",
    "0x804226ca4edb38e7ef56d16d16e92dc3223347a0",
}
FEE = 0.0030  # V2 系の標準（プールごとの実手数料は未取得。note に明記）
MAX_INPUT_USD = 300.0
SCAN_BLOCKS = 80
MAX_LOGS = 4000
MAX_CANDIDATES = 12
MAX_UNCLAIMED = 6
HEADERS = {"X-QD-Caller": NAME, "Content-Type": "application/json"}

_S = requests.Session()
_RID = [0]
_TOK = {}


def rpc(method, params, timeout=25):
    _RID[0] += 1
    r = _S.post(f"{RELAY}/paper/{CHAIN}", headers=HEADERS,
                json={"jsonrpc": "2.0", "id": _RID[0], "method": method, "params": params}, timeout=timeout)
    j = r.json()
    if j.get("error"):
        raise RuntimeError(str(j["error"])[:160])
    return j.get("result")


def eth_call(to, data, tag="latest"):
    return rpc("eth_call", [{"to": to, "data": data}, tag], timeout=20)


def get_logs(start, end):
    """新しいブロックから後ろ向きに Swap ログを取る（上限に当たっても直近を優先）。"""
    logs = []
    b = end
    step = 20
    while b >= start and len(logs) < MAX_LOGS:
        s0 = max(start, b - step + 1)
        try:
            part = rpc("eth_getLogs",
                       [{"fromBlock": hex(s0), "toBlock": hex(b), "topics": [SWAP_TOPIC]}], timeout=30)
        except Exception:
            if step <= 5:
                raise
            step = max(5, step // 2)
            continue
        logs.extend(part or [])
        b = s0 - 1
    return logs


def parse_swap(log):
    try:
        d = log.get("data", "")
        if not d.startswith("0x") or len(d) != 258:
            return None
        h = d[2:]
        return {
            "block": int(log["blockNumber"], 16),
            "pool": log["address"].lower(),
            "tx": log["transactionHash"].lower(),
            "li": int(log["logIndex"], 16),
            "a0in": int(h[0:64], 16),
            "a1in": int(h[64:128], 16),
            "a0out": int(h[128:192], 16),
            "a1out": int(h[192:256], 16),
        }
    except Exception:
        return None


def swapped_token0(s):
    return s["a0in"] > 0 and s["a1out"] > 0


def swapped_token1(s):
    return s["a1in"] > 0 and s["a0out"] > 0


def token_info(pool):
    if pool in _TOK:
        return _TOK[pool]
    r0 = eth_call(pool, "0x0dfe1681")
    r1 = eth_call(pool, "0xd21220a7")
    if not r0 or not r1 or len(r0) < 42 or len(r1) < 42:
        raise ValueError("token0/1")
    t0 = "0x" + r0[-40:].lower()
    t1 = "0x" + r1[-40:].lower()
    d0 = int(eth_call(t0, "0x313ce567"), 16)
    d1 = int(eth_call(t1, "0x313ce567"), 16)
    if not (0 <= d0 <= 36 and 0 <= d1 <= 36):
        raise ValueError("decimals")
    info = (t0, t1, d0, d1)
    if len(_TOK) < 400:
        _TOK[pool] = info
    return info


def reserves_before(pool, block):
    if block <= 1:
        raise ValueError("block")
    res = eth_call(pool, "0x0902f1ac", hex(block - 1))
    if not res or len(res) < 130:
        raise ValueError("reserves")
    h = res[2:]
    return int(h[0:64], 16), int(h[64:128], 16)


def llama_prices(addrs):
    addrs = sorted(set(a.lower() for a in addrs if a))
    out = {}
    if not addrs:
        return out
    addrs = addrs[:30]
    coins = ",".join("avax:" + a for a in addrs)
    try:
        j = _S.get(f"https://coins.llama.fi/prices/current/{coins}", timeout=20).json()
        norm = {}
        for k, v in (j.get("coins") or {}).items():
            if isinstance(v, dict) and v.get("price") is not None:
                norm[str(k).lower()] = float(v["price"])
        for a in addrs:
            v = norm.get("avax:" + a)
            if v is not None:
                out[a] = v
    except Exception:
        pass
    return out


def eval_backrun(pool, block, first, p0, p1, d0, d1, avax_usd, observed_gas, gas_price_wei, state):
    """1 本目の Swap 後のプール状態で、反対方向の戻し取引を当方の上限で試算する。"""
    r0, r1 = reserves_before(pool, block)
    if swapped_token0(first):
        rs = r1 - first["a1out"]
        rb = r0 + first["a0in"]
        dec_s, dec_b, ps, pb = d1, d0, p1, p0
    elif swapped_token1(first):
        rs = r0 - first["a0out"]
        rb = r1 + first["a1in"]
        dec_s, dec_b, ps, pb = d0, d1, p0, p1
    else:
        return None
    if rs <= 0 or rb <= 0 or ps <= 0 or pb <= 0:
        return None
    e = 1.0 - FEE
    p_raw = (pb / (10 ** dec_b)) / (ps / (10 ** dec_s))
    k = rb * rs * e * p_raw
    if k <= 0:
        return None
    opt = math.sqrt(k) - rs
    if opt <= 0:
        return None
    x_opt = opt / e
    x_max = MAX_INPUT_USD / (ps / (10 ** dec_s))
    x = min(x_opt, x_max, rs * 0.5)
    if x <= 0:
        return None
    out_b = rb * (e * x) / (rs + e * x)
    gross = out_b * pb / (10 ** dec_b) - x * ps / (10 ** dec_s)
    if gross <= 0:
        return None
    if observed_gas is not None:
        gu, gp = observed_gas
        gas_usd = gu * gp / 1e18 * avax_usd
        gas_src = "observed_tx"
    else:
        hist = state.get("gas_units_hist") or []
        if hist:
            gu = sorted(hist)[len(hist) // 2]
            gas_src = "median_observed"
        else:
            gu = 200000
            gas_src = "estimate_200k"
        gas_usd = gu * (gas_price_wei or 0) / 1e18 * avax_usd
    return {"gross_usd": gross, "gas_usd": gas_usd, "net_usd": gross - gas_usd,
            "input_usd": x * ps / (10 ** dec_s), "gas_source": gas_src}


def step(state):
    t_start = time.time()
    errors = 0
    unpriced = 0
    race = {"won": 0, "lost": 0, "unknown": 0}
    earner_hits = 0
    opps = []
    try:
        latest = int(rpc("eth_blockNumber", []), 16)
    except Exception:
        return {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 1,
                "race_summary": race, "unpriced": 0}
    start = max(1, latest - SCAN_BLOCKS + 1)
    try:
        raw = get_logs(start, latest)
    except Exception:
        raw = []
        errors += 1
    swaps = [s for s in (parse_swap(l) for l in raw) if s]
    by = {}
    for s in swaps:
        by.setdefault((s["block"], s["pool"]), []).append(s)
    tracked = set(state.get("pools") or [])
    cands = []
    unclaimed = []
    for (blk, pool), lst in by.items():
        lst.sort(key=lambda z: z["li"])
        if len(lst) >= 2:
            first = lst[0]
            winner = None
            for s in lst[1:]:
                if s["tx"] == first["tx"]:
                    continue
                if (swapped_token0(first) and swapped_token1(s)) or \
                   (swapped_token1(first) and swapped_token0(s)):
                    winner = s
                    break
            if winner is not None:
                cands.append({"block": blk, "pool": pool, "first": first, "winner": winner})
        elif pool in tracked:
            unclaimed.append({"block": blk, "pool": pool, "first": lst[0], "winner": None})
    cands.sort(key=lambda c: c["block"], reverse=True)
    unclaimed.sort(key=lambda c: c["block"], reverse=True)
    todo = cands[:MAX_CANDIDATES] + unclaimed[:MAX_UNCLAIMED]
    evals = []
    for c in todo:
        if time.time() - t_start > 40:
            break
        try:
            c["tok"] = token_info(c["pool"])
            evals.append(c)
        except Exception:
            errors += 1
    addrs = [WAVAX]
    for c in evals:
        addrs.append(c["tok"][0])
        addrs.append(c["tok"][1])
    prices = llama_prices(addrs)
    avax_usd = prices.get(WAVAX.lower())
    if not avax_usd:
        return {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": errors + 1,
                "unpriced": len(evals), "pools_seen": len(by), "blocks_scanned": latest - start + 1,
                "swaps": len(swaps), "race_summary": race,
                "latest_block": latest, "elapsed_sec": round(time.time() - t_start, 2)}
    gas_price_wei = None
    try:
        gas_price_wei = int(rpc("eth_gasPrice", []), 16)
    except Exception:
        errors += 1
    gas_hist = list(state.get("gas_units_hist") or [])
    known_pools = set(state.get("pools") or [])
    for c in evals:
        if time.time() - t_start > 55:
            break
        t0, t1, d0, d1 = c["tok"]
        p0 = prices.get(t0.lower())
        p1 = prices.get(t1.lower())
        if not p0 or not p1:
            unpriced += 1
            continue
        wfrom = ""
        try:
            if c["winner"] is not None:
                wtx = c["winner"]["tx"]
                rc = rpc("eth_getTransactionReceipt", [wtx])
                gu = int(rc["gasUsed"], 16)
                gp = int(rc.get("effectiveGasPrice") or rc.get("gasPrice") or "0x0", 16)
                if gu <= 0 or gp <= 0:
                    errors += 1
                    continue
                tx = rpc("eth_getTransactionByHash", [wtx]) or {}
                wfrom = str(tx.get("from") or "").lower()
                gas_hist.append(gu)
                res = eval_backrun(c["pool"], c["block"], c["first"], p0, p1, d0, d1,
                                   avax_usd, (gu, gp), None, state)
            else:
                if not gas_price_wei:
                    errors += 1
                    continue
                res = eval_backrun(c["pool"], c["block"], c["first"], p0, p1, d0, d1,
                                   avax_usd, None, gas_price_wei, state)
        except Exception:
            errors += 1
            continue
        if res is None:
            continue
        if c["winner"] is not None:
            race["lost"] += 1
            known_pools.add(c["pool"])
            if wfrom in EARNABLE:
                earner_hits += 1
        else:
            race["unknown"] += 1
        opps.append({
            "chain": CHAIN,
            "pool": c["pool"],
            "block": c["block"],
            "detect_block": latest,
            "winner_block": c["block"] if c["winner"] is not None else None,
            "first_tx": c["first"]["tx"],
            "winner_tx": c["winner"]["tx"] if c["winner"] is not None else None,
            "winner_from": wfrom or None,
            "race": "lost" if c["winner"] is not None else "unknown",
            "input_usd": round(res["input_usd"], 4),
            "gross_usd": round(res["gross_usd"], 4),
            "gas_usd": round(res["gas_usd"], 6),
            "gas_source": res["gas_source"],
            "net_usd": round(res["net_usd"], 4),
        })
    opps.sort(key=lambda o: o["net_usd"], reverse=True)
    state["pools"] = sorted(known_pools)[:80]
    state["gas_units_hist"] = gas_hist[-50:]
    return {
        "opportunities": len(opps),
        "est_net_usd": round(sum(o["net_usd"] for o in opps), 4),
        "positive": sum(1 for o in opps if o["net_usd"] > 0),
        "errors": errors,
        "unpriced": unpriced,
        "pools_seen": len(by),
        "swaps": len(swaps),
        "blocks_scanned": latest - start + 1,
        "scan_from": start,
        "scan_to": latest,
        "latest_block": latest,
        "race_summary": race,
        "earner_hit_opportunities": earner_hits,
        "opportunities_detail": opps[:10],
        "elapsed_sec": round(time.time() - t_start, 2),
    }
