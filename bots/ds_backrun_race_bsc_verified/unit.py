"""ds_backrun_race_bsc_verified：BSC の thin-pool backrun（本物と確認済みの稼ぎ手）を測る単位。

根拠：notes/earners/bsc-0x29969301.md ほか 6 人（scout: ds_scout_thin_backrun_bsc）。
証拠 TX の receipt から実際の pair（Swap ログの address）と送信者を割り出し、
同じブロック・同じ pair で反対方向の Swap（歪み直後の逆張り）を検出する。
推定純益＝受取×llama 実価格 − 支払×同実価格 − 実測ガス（receipt の gasUsed×effectiveGasPrice×WBNB 実価格）。
速さ勝負は機会ごとに race（lost/unknown）・detect_block・winner_block を返す（ブロック検出なので基本 lost）。
自己完結。RPC は中継の paper レーン、外部 API は coins.llama.fi のみ。送金・署名・秘密鍵は扱わない。
"""
import time

import requests

INTERVAL_SEC = 300
ENABLED = True
RELAY = "http://127.0.0.1:8545/paper/bsc"
CALLER = "ds_backrun_race_bsc_verified"

SWAP_TOPIC = "0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822"

# 確認済み稼ぎ手の証拠 TX（notes/earners の bsc-0x29969301 / 0x19454da6 / 0x98dbea0f / 0x306cd1b6 / 0x50fa7197 / 0x4ea3c007）
EVIDENCE_TX = [
    "0x020e8a1d6760f0267490443d8f2900d9e5333b5826f6e841183cf7d8c2071303",
    "0x25dbdcd5465c46df69ec16e5f278b9dcb1bdb5cfc29a6d0cf0e3ca156f5322e0",
    "0x796499386180705705c15c498c8400880f9ca09e3f5ad2841213a70d6fbdb6db",
    "0x900362032ef0003cbdcce9a27ee10d3fed7ffa848f52181940554d166f43bd38",
    "0x2f575a555b9ea655a183281d7a8950a425ac2c9f5fd0c67130873defa8ffd405",
    "0xa38c255c19fd8c98668a98cceca9f7076d9ad17d8800726c3dda746c8ed4a655",
]
# receipt から pair を特定できなかった場合の保険（scout 記録の「呼び出し先」）
FALLBACK_POOLS = [
    "0x1de460f363af910f51726def188f9004276bf4bc",
    "0x9689992f5b5c09447f15906d8d11214944488341",
    "0xafce9b3e024bbcfa878fd0d2381bf9f50d98dfdc",
    "0x4803a111e599d81b752b6730017db3620d1c12da",
    "0x57b70edd8c70a655855c0bf92ff9b195394e1860",
]
WBNB = "0xbb4cdb9cbd36b01bd1cbaebf2de08d9173bc095c"
LLAMA = "https://coins.llama.fi/prices/current/"
FIRST_WINDOW = 200
CHUNK = 500
MAX_SCAN = 600
MAX_CHECK = 20
PRICE_TTL = 600
MAX_POOLS = 20

S = requests.Session()
S.headers.update({"X-QD-Caller": CALLER})


def rpc(method, params, timeout=25):
    r = S.post(RELAY, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, timeout=timeout)
    j = r.json()
    if "error" in j:
        raise RuntimeError(str(j["error"]))
    return j.get("result")


def _addr(word):
    w = (word or "").lower().replace("0x", "")
    return "0x" + w[-40:] if len(w) >= 40 else None


def init_pools(state):
    pools = {}
    for tx in EVIDENCE_TX:
        try:
            rc = rpc("eth_getTransactionReceipt", [tx])
        except Exception:  # noqa: BLE001
            rc = None
        if not rc:
            continue
        frm = (rc.get("from") or "").lower()
        for lg in rc.get("logs") or []:
            topics = lg.get("topics") or []
            if topics and str(topics[0]).lower() == SWAP_TOPIC:
                p = (lg.get("address") or "").lower()
                if p:
                    d = pools.setdefault(p, {"earners": set()})
                    if frm:
                        d["earners"].add(frm)
    if not pools:
        for p in FALLBACK_POOLS:
            pools[p] = {"earners": set()}
    for p in list(pools.keys())[:MAX_POOLS]:
        d = pools[p]
        d["earners"] = sorted(d["earners"])
        t0 = t1 = None
        try:
            t0 = _addr(rpc("eth_call", [{"to": p, "data": "0x0dfe1681"}, "latest"]))
            t1 = _addr(rpc("eth_call", [{"to": p, "data": "0xd21220a7"}, "latest"]))
        except Exception:  # noqa: BLE001
            pass
        d["token0"], d["token1"] = t0, t1
        dec = {}
        for t in (t0, t1):
            if not t:
                continue
            try:
                r = rpc("eth_call", [{"to": t, "data": "0x313ce567"}, "latest"])
                dec[t] = int(r, 16) if r and r != "0x" else 18
            except Exception:  # noqa: BLE001
                dec[t] = 18
        d["decimals"] = dec
    for p in list(pools.keys())[MAX_POOLS:]:
        pools.pop(p, None)
    state["pools"] = pools
    return pools


def get_prices(state, tokens):
    cache = state.setdefault("prices", {"ts": 0.0, "p": {}})
    p = cache["p"]
    now = time.time()
    missing = [t for t in tokens if t and t.lower() not in p]
    if missing or now - float(cache.get("ts", 0)) > PRICE_TTL:
        uniq = list(dict.fromkeys([t.lower() for t in tokens if t] + [WBNB]))
        try:
            j = requests.get(LLAMA + ",".join("bsc:" + t for t in uniq), timeout=20).json()
            got = j.get("coins") or {}
            for t in uniq:
                v = (got.get("bsc:" + t) or {}).get("price")
                if v:
                    p[t] = float(v)
            cache["ts"] = now
        except Exception:  # noqa: BLE001
            pass
    return p


def parse_swap(data):
    """V2 Swap ログの data から (direction, amount_in, amount_out) を出す。"""
    if not data or len(data) < 2 + 64 * 4:
        return None
    h = data[2:2 + 256]
    try:
        v = [int(h[i * 64:(i + 1) * 64], 16) for i in range(4)]
    except Exception:  # noqa: BLE001
        return None
    a0in, a1in, a0out, a1out = v
    if a0in > 0 and a1out > 0:
        return 0, a0in, a1out
    if a1in > 0 and a0out > 0:
        return 1, a1in, a0out
    return None


def step(state):
    res = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0,
           "races": [], "winner_earner_hits": 0}
    errors = 0
    try:
        latest = int(rpc("eth_blockNumber", []), 16)
    except Exception:  # noqa: BLE001
        res["errors"] = 1
        return res

    pools = state.get("pools") or init_pools(state)
    sres = state.setdefault("race_summary", {"won": 0, "lost": 0, "unknown": 0})
    last = state.get("last_block")
    start = max(0, latest - FIRST_WINDOW) if last is None else max(0, int(last) + 1)
    end = min(latest, start + MAX_SCAN - 1)
    res["latest_block"] = latest
    res["from_block"] = start
    res["to_block"] = end
    res["pools"] = len(pools)

    logs = []
    addrs = sorted(pools.keys())
    scanned_to = start - 1
    b = start
    while b <= end:
        e = min(end, b + CHUNK - 1)
        try:
            got = rpc("eth_getLogs", [{"fromBlock": hex(b), "toBlock": hex(e),
                                       "address": addrs, "topics": [SWAP_TOPIC]}])
            logs.extend(got or [])
            scanned_to = e
        except Exception:  # noqa: BLE001
            errors += 1
            break
        b = e + 1
    if scanned_to >= start:
        state["last_block"] = scanned_to
    elif last is not None:
        state["last_block"] = int(last)
    res["scanned_blocks"] = max(0, scanned_to - start + 1)

    by = {}
    for lg in logs:
        try:
            blk = int(lg["blockNumber"], 16)
        except Exception:  # noqa: BLE001
            continue
        by.setdefault((blk, (lg.get("address") or "").lower()), []).append(lg)

    checked = 0
    for blk, pool in sorted(by.keys()):
        if checked >= MAX_CHECK:
            break
        lgs = sorted(by[(blk, pool)], key=lambda x: int(x.get("logIndex") or "0x0", 16))
        if len(lgs) < 2:
            continue
        first = parse_swap(lgs[0].get("data"))
        win = parse_swap(lgs[-1].get("data"))
        if not first or not win or first[0] == win[0]:
            continue
        checked += 1
        info = pools.get(pool) or {}
        tokens = [info.get("token0"), info.get("token1")]
        if not tokens[0] or not tokens[1]:
            continue
        px = get_prices(state, tokens)
        d = win[0]
        tin = tokens[d] if d == 0 else tokens[1]
        tout = tokens[1] if d == 0 else tokens[0]
        pin = px.get((tin or "").lower())
        pout = px.get((tout or "").lower())
        if not pin or not pout:
            res["unpriced"] = res.get("unpriced", 0) + 1
            continue
        dec = info.get("decimals") or {}
        a_in = win[1] / (10 ** int(dec.get(tin, 18)))
        a_out = win[2] / (10 ** int(dec.get(tout, 18)))
        gross = a_out * pout - a_in * pin
        wtx = lgs[-1].get("transactionHash")
        gas_usd = 0.0
        frm = None
        try:
            rc = rpc("eth_getTransactionReceipt", [wtx])
            if rc:
                frm = (rc.get("from") or "").lower()
                gu = int(rc.get("gasUsed") or "0x0", 16)
                gp = int(rc.get("effectiveGasPrice") or rc.get("gasPrice") or "0x0", 16)
                if gp <= 0:
                    gp = int(rpc("eth_gasPrice", []), 16)
                gas_usd = gu * gp / 1e18 * float(px.get(WBNB) or 0.0)
        except Exception:  # noqa: BLE001
            errors += 1
        net = gross - gas_usd
        race = "lost" if latest > blk else "unknown"
        sres[race] = sres.get(race, 0) + 1
        known = bool(frm and frm in (info.get("earners") or []))
        if known:
            res["winner_earner_hits"] += 1
        res["races"].append({
            "pool": pool, "race": race, "detect_block": latest, "winner_block": blk,
            "winner_tx": wtx, "winner": frm, "earner_known": known,
            "net_usd": round(net, 4), "gross_usd": round(gross, 4), "gas_usd": round(gas_usd, 4),
        })
        res["opportunities"] += 1
        res["est_net_usd"] += net
        if net > 0:
            res["positive"] += 1

    res["est_net_usd"] = round(res["est_net_usd"], 4)
    res["races"] = res["races"][-10:]
    res["race_summary"] = sres
    res["errors"] += errors
    state["last_ran"] = time.time()
    return res
