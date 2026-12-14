"""ds_thin_backrun_gnosis: Gnosis の薄い V2 プールで大口 Swap が作った歪みを実測する。

まねる相手：notes/earners/gnosis-0xa37d3df3.md（0xa37d3df388dc4907f18f088b3d1786782ebf4a7d、
呼び出し先 0x0f9d54d9ee044220a3925f9b97509811924fd269、同一ブロック内の同プール反対方向 Swap）と
notes/earners/bsc-0x29969301.md（PancakeSwap V2 系の thin-pool backrun）。
型：thin-pool-backrun（notes/sources/nomipoyo.md）。割り込みはしない（バックランの測定のみ）。

直近の V2 Swap ログを中継 paper/gnosis で取り、同じブロック・同じプールの Swap を並べる。
各 Swap 直後の残高（getReserves を 1 ブロック前から取り、ログの in/out を当てる）と DefiLlama の
実価格から歪み（bps）を出し、50bps 以上なら定数積プールの最適な逆方向取引の純益（手数料 30bps・
フラッシュローン 5bps・実測ガス）を見積もる。同ブロックに逆方向 Swap がいれば先に取られているので
race=lost、いなければ unknown。署名・送金はしない。自己完結。
"""
import json
import time

import requests

INTERVAL_SEC = 600
ENABLED = True

RELAY = "http://127.0.0.1:8545/paper/gnosis"
CALLER = "ds_thin_backrun_gnosis"
LLAMA = "https://coins.llama.fi/prices/current/"
SWAP_TOPIC = "0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822"
WXDAI = "0xe91d153e0b41518a2ce8dd3d7944fa863463a97d"
FEE = 0.003
FLASH_FEE = 0.0005
GAS_UNITS = 180000
MIN_DISLOC_BPS = 50.0
MAX_BLOCKS = 120
FIRST_BLOCKS = 60
CHUNK = 40
MAX_EVAL = 80
MAX_RACES = 20
FRACS = (0.001, 0.002, 0.005, 0.01, 0.02, 0.05, 0.1, 0.2, 0.35, 0.5)


def rpc(method, params, nid=[0]):
    nid[0] += 1
    r = requests.post(
        RELAY,
        json={"jsonrpc": "2.0", "id": nid[0], "method": method, "params": params},
        headers={"X-QD-Caller": CALLER},
        timeout=25,
    )
    j = r.json()
    if "error" in j:
        raise RuntimeError(str(j["error"].get("message", "rpc error")))
    return j.get("result")


def hx(v):
    return int(v, 16) if isinstance(v, str) else int(v)


def call_addr(to, data, block="latest"):
    res = rpc("eth_call", [{"to": to, "data": data}, block])
    if not res or len(res) < 42:
        raise RuntimeError("empty call")
    return "0x" + res[-40:].lower()


def get_reserves(pool, block):
    res = rpc("eth_call", [{"to": pool, "data": "0x0902f1ac"}, hex(block)])
    if not res or len(res) < 130:
        raise RuntimeError("empty reserves")
    h = res[2:]
    return int(h[0:64], 16), int(h[64:128], 16)


def token_dec(state, addr):
    t = state.setdefault("tk", {})
    if addr in t:
        return t[addr]
    dec = 18
    try:
        res = rpc("eth_call", [{"to": addr, "data": "0x313ce567"}, "latest"])
        if res and res != "0x":
            dec = int(res, 16)
    except Exception:
        dec = 18
    t[addr] = dec
    return dec


def llama_prices(addrs):
    out = {}
    addrs = sorted(set(a.lower() for a in addrs if a))
    if not addrs:
        return out
    for prefix in ("xdai", "gnosis"):
        need = [a for a in addrs if a not in out]
        for i in range(0, len(need), 15):
            part = need[i:i + 15]
            keys = ",".join(prefix + ":" + a for a in part)
            try:
                j = requests.get(LLAMA + keys, timeout=12).json()
            except Exception:
                continue
            for k, v in (j.get("coins") or {}).items():
                a = k.split(":")[-1].lower()
                pr = v.get("price")
                if pr and a not in out:
                    out[a] = float(pr)
        if len(out) == len(addrs):
            break
    return out


def parse_swap(lg):
    d = lg.get("data") or ""
    if d.startswith("0x"):
        d = d[2:]
    if len(d) < 256:
        return None
    v = [int(d[i * 64:(i + 1) * 64], 16) for i in range(4)]
    return {
        "block": hx(lg["blockNumber"]),
        "li": hx(lg["logIndex"]),
        "tx": lg["transactionHash"],
        "pool": lg["address"].lower(),
        "a0in": v[0], "a1in": v[1], "a0out": v[2], "a1out": v[3],
    }


def get_swaps(start, end):
    out, errs = [], 0
    b = start
    while b <= end:
        e = min(end, b + CHUNK - 1)
        try:
            logs = rpc("eth_getLogs", [{"fromBlock": hex(b), "toBlock": hex(e), "topics": [SWAP_TOPIC]}])
            out.extend(logs or [])
        except Exception:
            errs += 1
        b = e + 1
    return out, errs


def step(state):
    t0 = time.time()
    errors = 0
    try:
        latest = hx(rpc("eth_blockNumber", []))
    except Exception:
        return {"errors": 1, "opportunities": 0, "est_net_usd": 0.0, "positive": 0,
                "races": [], "race_counts": {"won": 0, "lost": 0, "unknown": 0},
                "error": "blockNumber"}
    last = int(state.get("scanned_to", 0) or 0)
    if last <= 0 or last >= latest:
        start = max(0, latest - FIRST_BLOCKS)
    else:
        start = last + 1
    if latest - start + 1 > MAX_BLOCKS:
        start = latest - MAX_BLOCKS + 1

    logs, e1 = get_swaps(start, latest)
    errors += e1
    swaps = []
    for lg in logs:
        s = parse_swap(lg)
        if s and (s["a0in"] or s["a1in"] or s["a0out"] or s["a1out"]):
            swaps.append(s)
    groups = {}
    for s in swaps:
        groups.setdefault((s["block"], s["pool"]), []).append(s)
    for k in groups:
        groups[k].sort(key=lambda z: z["li"])
    keys = sorted(groups.keys())
    if len(keys) > MAX_EVAL:
        keys = keys[-MAX_EVAL:]

    try:
        gas_price_wei = hx(rpc("eth_gasPrice", []))
    except Exception:
        gas_price_wei = 0
        errors += 1

    pt = state.setdefault("pools", {})
    pool_tokens = {}
    pools_needed = sorted(set(p for _, p in keys))
    skipped_nonpool = 0
    for p in pools_needed:
        if p not in pt:
            try:
                c0 = call_addr(p, "0x0dfe1681")
                c1 = call_addr(p, "0xd21220a7")
                pt[p] = [c0, c1]
            except Exception:
                pt[p] = None
                skipped_nonpool += 1
        pool_tokens[p] = pt[p]

    toks = set([WXDAI])
    for p, v in pool_tokens.items():
        if v:
            toks.add(v[0])
            toks.add(v[1])
    prices = llama_prices(toks)
    xdai_usd = prices.get(WXDAI, 1.0)
    gas_usd = GAS_UNITS * (gas_price_wei / 1e18) * xdai_usd

    opportunities = 0
    total_net = 0.0
    positive = 0
    skipped_unpriced = 0
    races = []
    race_counts = {"won": 0, "lost": 0, "unknown": 0}
    stop_block = None

    for (block, pool) in keys:
        if time.time() - t0 > 50:
            stop_block = block
            break
        info = pool_tokens.get(pool)
        if not info or block <= 0:
            continue
        try:
            r0, r1 = get_reserves(pool, block - 1)
        except Exception:
            skipped_nonpool += 1
            continue
        d0 = token_dec(state, info[0])
        d1 = token_dec(state, info[1])
        p0 = prices.get(info[0])
        p1 = prices.get(info[1])
        sl = groups[(block, pool)]
        if not p0 or not p1:
            skipped_unpriced += len(sl)
            continue
        if r0 <= 0 or r1 <= 0:
            continue

        for i, s in enumerate(sl):
            if time.time() - t0 > 50:
                stop_block = block
                break
            r0 = r0 + s["a0in"] - s["a0out"]
            r1 = r1 + s["a1in"] - s["a1out"]
            if r0 <= 0 or r1 <= 0:
                break
            h0 = r0 / (10 ** d0)
            h1 = r1 / (10 ** d1)
            pool_price = h1 / h0
            fair = p0 / p1
            disloc_bps = (pool_price / fair - 1.0) * 1e4
            if abs(disloc_bps) < MIN_DISLOC_BPS:
                continue
            if disloc_bps < 0:
                res_in, res_out = r1, r0
                dec_in, dec_out = d1, d0
                p_in, p_out = p1, p0
            else:
                res_in, res_out = r0, r1
                dec_in, dec_out = d0, d1
                p_in, p_out = p0, p1
            best_gross = None
            best_in_usd = 0.0
            for frac in FRACS:
                x = res_in * frac
                if x <= 0:
                    continue
                out = (x * (1.0 - FEE) * res_out) / (res_in + x * (1.0 - FEE))
                in_usd = (x / (10 ** dec_in)) * p_in
                out_usd = (out / (10 ** dec_out)) * p_out
                g = out_usd - in_usd
                if best_gross is None or g > best_gross:
                    best_gross = g
                    best_in_usd = in_usd
            if best_gross is None:
                continue
            net = best_gross - best_in_usd * FLASH_FEE - gas_usd
            opportunities += 1
            total_net += net
            if net > 0:
                positive += 1
            dir_i = "0" if s["a0in"] > 0 else "1"
            competitor = None
            for j in range(i + 1, len(sl)):
                sj = sl[j]
                dir_j = "0" if sj["a0in"] > 0 else "1"
                if dir_j != dir_i:
                    competitor = sj
                    break
            if competitor:
                race = "lost"
                winner_block = block
            else:
                race = "unknown"
                winner_block = 0
            race_counts[race] += 1
            if len(races) < MAX_RACES:
                races.append({
                    "tx": s["tx"], "pool": pool, "block": block,
                    "detect_block": latest, "winner_block": winner_block,
                    "race": race, "disloc_bps": round(disloc_bps, 2),
                    "best_input_usd": round(best_in_usd, 4),
                    "gross_usd": round(best_gross, 6),
                    "gas_usd": round(gas_usd, 6),
                    "net_usd": round(net, 6),
                })
        if stop_block is not None:
            break

    if stop_block is not None:
        state["scanned_to"] = max(start - 1, stop_block - 1)
    else:
        state["scanned_to"] = latest
    if len(state.get("pools", {})) > 600:
        state["pools"] = dict(list(state["pools"].items())[-600:])
    if len(state.get("tk", {})) > 600:
        state["tk"] = dict(list(state["tk"].items())[-600:])
    return {
        "errors": errors,
        "opportunities": opportunities,
        "est_net_usd": round(total_net, 6),
        "positive": positive,
        "races": races,
        "race_counts": race_counts,
        "swaps": len(swaps),
        "pools_seen": len(pools_needed),
        "skipped_unpriced": skipped_unpriced,
        "skipped_nonpool": skipped_nonpool,
        "gas_gwei": round(gas_price_wei / 1e9, 4),
        "gas_usd_per_backrun": round(gas_usd, 6),
        "xdai_usd": round(xdai_usd, 4),
        "scanned_from": start,
        "latest_block": latest,
        "elapsed_sec": round(time.time() - t0, 2),
    }
