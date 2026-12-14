"""ds_sonic_backrun_63b7: sonic-0x63b7028a の swap が通るプールの歪み直後のバックラン機会を測る（paper、署名・送信なし）。

根拠: notes/earners/sonic-0x63b7028a.md（u_earner_follow 判定 plausible: 21 件・+4.83 USD・プラス 71%・平均ガス 0.0002 USD）。
相手: 0x63b7028a28b04f5aedd1406718880177e695b220（swap selector 0xa026383e → 呼び出し先 0x5543c6176feb9b4b179078205d7c29eea2e2d695）。
型: thin-pool-backrun（notes/sources/nomipoyo.md）。プールの Swap ログの in/out と llama 実価格から事後リザーブを逆算し、
逆方向の最適サイズの粗利（プール手数料込み）− 実測ガス − フラッシュローン手数料を出す。本人アドレスでの再生はしない（P35）。
"""
import math
import time

import requests

INTERVAL_SEC = 600
ENABLED = True
CALLER = "ds_sonic_backrun_63b7"
CHAIN = "sonic"
RELAY = "http://127.0.0.1:8545/paper/sonic"
LLAMA = "https://coins.llama.fi/prices/current"

POOLS = [
    "0x324963c267c354c7660ce8ca3f5f167e05649970",
    "0x5543c6176feb9b4b179078205d7c29eea2e2d695",
]
EVIDENCE_TXS = [
    "0x3da0e0728beb56f3c34ce70a68d8c31413944fbc94d61657668c1d25ac3d9803",
    "0xbc4a246ac80b9332348cd12203471071ff0517bc7a5e0682c0fc1f085ed911fd",
]
WSONIC = "0x039e2fb66102314ce7b64ce5ce3e5183bc94ad38"
USDC = "0x29219dd400f2bf60e5a23d13be72b486d4038894"
DEFAULT_DECIMALS = {WSONIC: 18, USDC: 6}

FEE_KEEP = 0.997          # 0.3% プール（不明ならこれ）
GAS_UNITS = 250000        # swap + フラッシュローン の概算
FLASH_FEE = 0.0005        # フラッシュローン手数料 0.05%
MAX_INPUT_USD = 1000.0    # paper の 1 回の上限
MIN_GROSS_USD = 0.01
SWAP_TOPIC = "0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822"
WINDOW_MAX = 1000
CHUNK = 500
MAX_EVENTS = 400
MAX_OPPS = 200
TIMEOUT = 12


def _rpc(payload):
    r = requests.post(RELAY, json=payload, headers={"X-QD-Caller": CALLER}, timeout=TIMEOUT)
    j = r.json()
    if isinstance(j, dict) and j.get("error"):
        raise RuntimeError(str(j["error"])[:160])
    return j.get("result") if isinstance(j, dict) else None


def _word_addr(res):
    h = str(res or "").lower().replace("0x", "")
    return "0x" + h[-40:] if len(h) >= 40 else None


def _eth_call_addr(to, data):
    return _word_addr(_rpc({"jsonrpc": "2.0", "id": 1, "method": "eth_call",
                            "params": [{"to": to, "data": data}, "latest"]}))


def _eth_call_uint(to, data):
    res = _rpc({"jsonrpc": "2.0", "id": 1, "method": "eth_call",
                "params": [{"to": to, "data": data}, "latest"]})
    if not res or res == "0x":
        return 0
    return int(res, 16)


def _prices(tokens):
    q = ",".join("%s:%s" % (CHAIN, t) for t in tokens)
    r = requests.get("%s/%s" % (LLAMA, q), timeout=TIMEOUT)
    j = r.json()
    out = {}
    for k, v in (j.get("coins") or {}).items():
        if not isinstance(v, dict):
            continue
        p = v.get("price")
        if p:
            out[str(k).split(":")[-1].lower()] = float(p)
    return out


def _discover_pools(state, errors):
    cached = state.get("pools")
    if isinstance(cached, list) and cached:
        return cached, errors
    found = list(POOLS)
    ok_any = False
    for txh in EVIDENCE_TXS:
        try:
            rc = _rpc({"jsonrpc": "2.0", "id": 1, "method": "eth_getTransactionReceipt", "params": [txh]})
            ok_any = True
        except Exception:
            errors += 1
            continue
        if not isinstance(rc, dict):
            continue
        for lg in rc.get("logs") or []:
            topics = lg.get("topics") or []
            if topics and str(topics[0]).lower() == SWAP_TOPIC:
                a = str(lg.get("address") or "").lower()
                if a and a not in found:
                    found.append(a)
    found = found[:4]
    if ok_any or len(found) > len(POOLS):
        state["pools"] = found
    return found, errors


def _estimate(ev, m, px):
    t0 = str(m["token0"]).lower()
    t1 = str(m["token1"]).lower()
    p0 = px.get(t0)
    p1 = px.get(t1)
    if not p0 or not p1 or p0 <= 0 or p1 <= 0:
        return None
    d0 = int(m["dec0"])
    d1 = int(m["dec1"])
    u0 = p0 / (10.0 ** d0)
    u1 = p1 / (10.0 ** d1)
    pref = u0 / u1
    f = FEE_KEEP
    a0in, a1in, a0out, a1out = ev["a0in"], ev["a1in"], ev["a0out"], ev["a1out"]
    if a0in > 0 and a1out > 0:
        den = pref * f * a0in - a1out
        if den <= 0:
            return None
        x = a1out * f * a0in / den
        y = pref * x
        xp = x + a0in
        yp = y - a1out
        if xp <= 0 or yp <= 0:
            return None
        if yp >= pref * f * xp:
            return None
        dy = (math.sqrt(pref * xp * f * yp) - yp) / f
        if dy <= 0:
            return None
        if dy > yp * 0.5:
            dy = yp * 0.5
        in_usd = dy * u1
        if in_usd > MAX_INPUT_USD:
            dy = dy * (MAX_INPUT_USD / in_usd)
            in_usd = MAX_INPUT_USD
        dx = xp * f * dy / (yp + f * dy)
        profit_usd = (dx * pref - dy) * u1
    elif a1in > 0 and a0out > 0:
        den = f * a1in - a0out * pref
        if den <= 0:
            return None
        x = a0out * f * a1in / den
        y = pref * x
        xp = x - a0out
        yp = y + a1in
        if xp <= 0 or yp <= 0:
            return None
        if yp <= pref * xp / f:
            return None
        dx = (math.sqrt(yp * f * xp / pref) - xp) / f
        if dx <= 0:
            return None
        if dx > xp * 0.5:
            dx = xp * 0.5
        in_usd = dx * u0
        if in_usd > MAX_INPUT_USD:
            dx = dx * (MAX_INPUT_USD / in_usd)
            in_usd = MAX_INPUT_USD
        dy = yp * f * dx / (xp + f * dx)
        profit_usd = (dy - dx * pref) * u1
    else:
        return None
    return {"profit_usd": profit_usd, "input_usd": in_usd}


def step(state):
    t0 = time.time()
    deadline = t0 + 40.0
    errors = 0
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0}
    try:
        latest = int(_rpc({"jsonrpc": "2.0", "id": 1, "method": "eth_blockNumber", "params": []}), 16)
    except Exception:
        res["errors"] = 1
        return res

    last = state.get("last_block")
    start = (int(last) + 1) if last else latest - WINDOW_MAX + 1
    if latest - start + 1 > WINDOW_MAX:
        start = latest - WINDOW_MAX + 1
    if start > latest:
        res.update({"latest_block": latest, "swaps_seen": 0, "blocks": [latest, latest]})
        return res

    pools, errors = _discover_pools(state, errors)

    gas_wei = 0
    try:
        gas_wei = int(_rpc({"jsonrpc": "2.0", "id": 1, "method": "eth_gasPrice", "params": []}), 16)
    except Exception:
        errors += 1

    meta = state.setdefault("pool_meta", {})
    for pool in pools:
        if pool in meta or time.time() > deadline:
            continue
        try:
            ta = _eth_call_addr(pool, "0x0dfe1681")
            tb = _eth_call_addr(pool, "0xd21220a7")
            if not ta or not tb:
                continue
            da = DEFAULT_DECIMALS.get(ta)
            db = DEFAULT_DECIMALS.get(tb)
            if da is None:
                da = _eth_call_uint(ta, "0x313ce567")
            if db is None:
                db = _eth_call_uint(tb, "0x313ce567")
            meta[pool] = {"token0": ta, "token1": tb, "dec0": int(da), "dec1": int(db)}
        except Exception:
            errors += 1
    active = [p for p in pools if isinstance(meta.get(p), dict)]

    if not active:
        state["last_block"] = latest
        res.update({"errors": errors, "latest_block": latest, "swaps_seen": 0, "blocks": [start, latest]})
        return res

    toks = sorted({meta[p]["token0"] for p in active} | {meta[p]["token1"] for p in active})
    try:
        px = _prices(toks)
    except Exception:
        px = {}
        errors += 1
    native_usd = px.get(WSONIC) or 0.0
    gas_usd = (gas_wei * GAS_UNITS / 1e18) * native_usd if (gas_wei and native_usd) else 0.0

    logs = []
    for pool in active:
        a = start
        while a <= latest and time.time() < deadline:
            b = min(a + CHUNK - 1, latest)
            try:
                r = _rpc({"jsonrpc": "2.0", "id": 1, "method": "eth_getLogs",
                          "params": [{"fromBlock": hex(a), "toBlock": hex(b),
                                      "address": pool, "topics": [SWAP_TOPIC]}]})
                if isinstance(r, list):
                    logs.extend(r)
            except Exception:
                errors += 1
            a = b + 1

    events = []
    for lg in logs:
        try:
            pool = str(lg.get("address") or "").lower()
            if not isinstance(meta.get(pool), dict):
                continue
            data = str(lg.get("data") or "")[2:]
            if len(data) < 128:
                continue
            a0in = int(data[0:64], 16)
            a1in = int(data[64:128], 16)
            a0out = int(data[128:192], 16)
            a1out = int(data[192:256], 16)
            if not ((a0in > 0 and a1out > 0) or (a1in > 0 and a0out > 0)):
                continue
            events.append({
                "pool": pool,
                "block": int(str(lg.get("blockNumber")), 16),
                "log_index": int(str(lg.get("logIndex")), 16),
                "tx": str(lg.get("transactionHash") or "").lower(),
                "a0in": a0in, "a1in": a1in, "a0out": a0out, "a1out": a1out,
            })
        except Exception:
            errors += 1

    events.sort(key=lambda e: (e["block"], e["log_index"]))
    if len(events) > MAX_EVENTS:
        events = events[-MAX_EVENTS:]

    opp = 0
    pos = 0
    lost = 0
    unknown = 0
    gross_total = 0.0
    net_total = 0.0
    samples = []
    for i, ev in enumerate(events):
        if opp >= MAX_OPPS or time.time() > deadline:
            break
        m = meta.get(ev["pool"])
        est = _estimate(ev, m, px)
        if not est:
            continue
        gross = est["profit_usd"]
        if gross < MIN_GROSS_USD:
            continue
        flash = est["input_usd"] * FLASH_FEE
        net = gross - gas_usd - flash
        opp += 1
        gross_total += gross
        net_total += net
        if net > 0:
            pos += 1
        d_ev = 0 if ev["a0in"] > 0 else 1
        winner_block = None
        for j in range(i + 1, len(events)):
            e2 = events[j]
            if e2["block"] > ev["block"] + 1:
                break
            if e2["pool"] != ev["pool"] or e2["tx"] == ev["tx"]:
                continue
            d2 = 0 if e2["a0in"] > 0 else 1
            if d2 != d_ev:
                winner_block = e2["block"]
                break
        if winner_block is not None and winner_block == ev["block"]:
            race = "lost"
            lost += 1
        else:
            race = "unknown"
            unknown += 1
        if len(samples) < 5:
            samples.append({
                "tx": ev["tx"], "pool": ev["pool"],
                "detect_block": ev["block"], "seen_at_block": latest,
                "winner_block": winner_block, "race": race,
                "gross_usd": round(gross, 4),
                "gas_usd": round(gas_usd, 5),
                "flash_fee_usd": round(flash, 5),
                "net_usd": round(net, 4),
                "input_usd": round(est["input_usd"], 2),
            })

    state["last_block"] = latest
    res.update({
        "opportunities": opp,
        "est_net_usd": round(net_total, 4),
        "positive": pos,
        "errors": errors,
        "gross_usd": round(gross_total, 4),
        "swaps_seen": len(events),
        "blocks": [start, latest],
        "pools_active": active,
        "gas_usd_per_trade": round(gas_usd, 6),
        "race": {"won": 0, "lost": lost, "unknown": unknown},
        "opps": samples,
        "elapsed_sec": round(time.time() - t0, 2),
    })
    return res
