"""ds_thin_backrun_polygon：Polygon の V2 プールで「大口の歪み→逆方向の Swap」を確定ブロックから観測し、
検出ブロック・順番と勝者のブロック・順番で race（won/lost/unknown）を分類する計測単位。

2026-12-15 修正（notes/judge/latest.md 指示5）：
- 有効な根拠から bsc-0x306cd1b6（u_earner_follow: net -107.44 USD, priced 19/150, edge unproven）と
  avalanche-0xcf4a86b7（no_edge）を外した。適格な相手がいないので模倣成績は計上しない
  （est_net_usd=0.0, positive=0）。
- 確定済み取引の観測に限定し、detect_block / logIndex（順番）・winner_block / logIndex・race を残す。
自己完結（他の bot や quantdesk を import しない）。署名・送金・割り込みはしない。
"""
import time

import requests

INTERVAL_SEC = 300
ENABLED = True
RELAY = "http://127.0.0.1:8545"
CHAIN = "polygon"
CALLER = "ds_thin_backrun_polygon"

SWAP_V2_TOPIC = "0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822"
SEL_GET_RESERVES = "0x0902f1ac"

W_FUTURE_BLOCKS = 4
MAX_SPAN = 200
MIN_IMPACT = 0.01
MAX_RESERVE_CALLS = 30
MAX_POOLS = 15
MAX_SAMPLES = 5
TIME_BUDGET_SEC = 45


class RpcError(Exception):
    pass


def _rpc(method, params, timeout=25):
    r = requests.post(
        f"{RELAY}/paper/{CHAIN}",
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        headers={"X-QD-Caller": CALLER},
        timeout=timeout,
    )
    r.raise_for_status()
    j = r.json()
    if "error" in j:
        raise RpcError(str(j["error"])[:200])
    return j.get("result")


def _hex(n):
    return hex(int(n))


def _fetch_logs(a, b, err, depth=0):
    try:
        res = _rpc("eth_getLogs", [{"fromBlock": _hex(a), "toBlock": _hex(b), "topics": [SWAP_V2_TOPIC]}])
        return res or []
    except Exception:  # noqa: BLE001
        if depth >= 3 or b - a < 5:
            err[0] += 1
            return []
        mid = (a + b) // 2
        return _fetch_logs(a, mid, err, depth + 1) + _fetch_logs(mid + 1, b, err, depth + 1)


def _decode_amounts(data):
    if not isinstance(data, str):
        return None
    h = data[2:] if data.startswith("0x") else data
    if len(h) < 64 * 4:
        return None
    try:
        return [int(h[i * 64:(i + 1) * 64], 16) for i in range(4)]
    except ValueError:
        return None


def _parse_swaps(logs):
    out = []
    for lg in logs:
        try:
            pool = str(lg["address"]).lower()
            blk = int(lg["blockNumber"], 16)
            li = int(lg["logIndex"], 16)
            tx = str(lg["transactionHash"]).lower()
            amts = _decode_amounts(lg.get("data"))
        except Exception:  # noqa: BLE001
            continue
        if not amts:
            continue
        a0in, a1in, _a0out, _a1out = amts
        if a0in > 0 and a1in == 0:
            direction, amt_in = 0, a0in
        elif a1in > 0 and a0in == 0:
            direction, amt_in = 1, a1in
        else:
            continue
        out.append({"block": blk, "log_index": li, "pool": pool, "tx": tx, "dir": direction, "amt_in": amt_in})
    out.sort(key=lambda s: (s["block"], s["log_index"]))
    return out


def _reversal_pairs(swaps):
    by_pool = {}
    for s in swaps:
        by_pool.setdefault(s["pool"], []).append(s)
    pairs = []
    for seq in by_pool.values():
        for i in range(len(seq)):
            s = seq[i]
            for j in range(i + 1, len(seq)):
                r = seq[j]
                if r["block"] > s["block"] + W_FUTURE_BLOCKS:
                    break
                if r["dir"] != s["dir"]:
                    pairs.append((s, r))
                    break
    return pairs


def _reserves(pool, blk, err, cache):
    key = (pool, blk)
    if key in cache:
        return cache[key]
    try:
        res = _rpc("eth_call", [{"to": pool, "data": SEL_GET_RESERVES}, _hex(blk)])
        h = res[2:] if isinstance(res, str) and res.startswith("0x") else ""
        if len(h) >= 128:
            val = (int(h[0:64], 16), int(h[64:128], 16))
        else:
            val = None
    except Exception:  # noqa: BLE001
        err[0] += 1
        val = None
    cache[key] = val
    return val


def step(state):
    t0 = time.time()
    err = [0]
    base = {"errors": 0, "opportunities": 0, "est_net_usd": 0.0, "positive": 0}
    try:
        head = int(_rpc("eth_blockNumber", []), 16) - 1  # 確定済みのみ
    except Exception:  # noqa: BLE001
        base["errors"] = 1
        base["latest"] = {"note": "eth_blockNumber failed"}
        return base
    if head <= W_FUTURE_BLOCKS + 1:
        base["latest"] = {"block": head, "note": "head too small"}
        return base

    eval_end = head - W_FUTURE_BLOCKS
    prev = state.get("last_block")
    skipped = 0
    if isinstance(prev, int) and prev >= 0:
        start = prev + 1
        if start > eval_end:
            base["latest"] = {"block": head, "eval_end": eval_end, "note": "no new block",
                              "imitation_counted": False}
            return base
        if eval_end - start + 1 > MAX_SPAN:
            skipped = eval_end - start + 1 - MAX_SPAN
            start = eval_end - MAX_SPAN + 1
    else:
        start = max(0, eval_end - MAX_SPAN + 1)

    logs = _fetch_logs(start, head, err)
    swaps = _parse_swaps(logs)
    pairs = _reversal_pairs(swaps)
    cand = [(s, r) for (s, r) in pairs if start <= s["block"] <= eval_end]

    pool_counts = {}
    for s, _r in cand:
        pool_counts[s["pool"]] = pool_counts.get(s["pool"], 0) + 1
    cand.sort(key=lambda p: (-pool_counts[p[0]["pool"]], p[0]["block"], p[0]["log_index"]))

    cache = {}
    reserve_calls = 0
    reserves_missing = 0
    pools_seen = set()
    opp = 0
    won = lost = unknown = 0
    samples = []
    truncated = False

    for s, r in cand:
        if time.time() - t0 > TIME_BUDGET_SEC:
            truncated = True
            break
        pool = s["pool"]
        if pool not in pools_seen and len(pools_seen) >= MAX_POOLS:
            continue
        if reserve_calls >= MAX_RESERVE_CALLS and (pool, s["block"] - 1) not in cache:
            continue
        pools_seen.add(pool)
        if (pool, s["block"] - 1) not in cache:
            reserve_calls += 1
        resv = _reserves(pool, s["block"] - 1, err, cache)
        if resv is None:
            reserves_missing += 1
            continue
        rin = resv[0] if s["dir"] == 0 else resv[1]
        denom = rin + s["amt_in"]
        if denom <= 0:
            continue
        impact = s["amt_in"] / denom
        if impact < MIN_IMPACT:
            continue
        gap = r["block"] - s["block"]
        if gap == 0:
            race = "lost"
            lost += 1
        elif gap == 1:
            race = "unknown"
            unknown += 1
        else:
            race = "won"
            won += 1
        opp += 1
        if len(samples) < MAX_SAMPLES:
            samples.append({
                "pool": pool,
                "detect_block": s["block"],
                "detect_tx": s["tx"],
                "detect_log_index": s["log_index"],
                "direction": "0in" if s["dir"] == 0 else "1in",
                "impact_pct": round(impact * 100.0, 3),
                "winner_block": r["block"],
                "winner_tx": r["tx"],
                "winner_log_index": r["log_index"],
                "gap_blocks": gap,
                "race": race,
            })

    state["last_block"] = eval_end
    base["errors"] = err[0]
    base["opportunities"] = opp
    base["est_net_usd"] = 0.0
    base["positive"] = 0
    base["latest"] = {
        "block": head,
        "eval_end": eval_end,
        "start_block": start,
        "window_blocks": head - start + 1,
        "skipped_blocks": skipped,
        "logs": len(logs),
        "swaps": len(swaps),
        "reversal_pairs": len(pairs),
        "candidates": len(cand),
        "pools_checked": len(pools_seen),
        "reserve_calls": reserve_calls,
        "reserves_missing": reserves_missing,
        "confirmed_backruns": opp,
        "race_won": won,
        "race_lost": lost,
        "race_unknown": unknown,
        "events": samples,
        "imitation_counted": False,
        "not_counted_reason": "適格な根拠なし（bsc-0x306cd1b6 を除外、avalanche-0xcf4a86b7 は no_edge）",
        "truncated": truncated,
        "elapsed_sec": round(time.time() - t0, 2),
    }
    return base
