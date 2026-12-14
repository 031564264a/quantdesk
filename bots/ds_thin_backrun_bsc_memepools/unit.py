"""ds_thin_backrun_bsc_memepools：PancakeSwap V2 の薄いプールで起きる同一ブロックの価格の歪み
（thin-pool backrun）を、確認済みの稼ぎ手と同じプール群で測る単位。

根拠：notes/earners/bsc-0x29969301.md / bsc-0x19454da6.md / bsc-0x98dbea0f.md / bsc-0x306cd1b6.md
（PancakeSwap V2 系の薄いプールへ同一ブロックで反対方向の Swap を出して歪みを取る稼ぎ手）

作り：プールごとの reserve を state に持ち、eth_getLogs で取った Swap を順に再生して
「ブロック開始価格からの歪み」を測る。歪みを戻す取引（逆方向・往復手数料 0.25%×2 込み）の
純益を出し、ガス代（eth_gasPrice×130,000 gas×BNB 実価格）を引く。
同一ブロック内で歪みを半分以下に戻す Swap があれば race=lost（winner_block を記録）、
無ければ unknown。won はこちらが送信しないので出ない（paper）。
自己完結（quantdesk や他の bot を import しない）。
"""

import time

import requests

INTERVAL_SEC = 300
ENABLED = True

RELAY = "http://127.0.0.1:8545/paper/bsc"
CALLER = "ds_thin_backrun_bsc_memepools"

FACTORY = "0xca143ce32fe78f1f7019d7d551a6402fc5350c73"  # PancakeSwap V2 factory
WBNB = "0xbb4cdb9cbd36b01bd1cbaebf2de08d9173bc095c"
USDT = "0x55d398326f99059ff775485246999027b3197955"
QUOTES = [WBNB, USDT]
# 確認済みの稼ぎ手（bsc-0x306cd1b6 ほか）の取引に出てきたトークン
TOKENS = [
    "0x0e3522f9ad1b92c9eca26935ccf141dfdef57777",
    "0x12eed71595771a99b6c1ee0229f3a4d5a0797777",
    "0x58796109977d50960e9f359139767e6e1b087777",
    "0x792a8226cfba102a5262fc4c5f31b1aa47fe7777",
    "0xee3a25a6eb5266e5869b1f42ca707dc6d95c7777",
    "0xe5cf23eef2de3a8ade87db0894008a44992e4444",
    "0x431a3bee82e2ca41e49895cbece5bb0f76a89b7a",
]

SWAP_TOPIC = "0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822"
SEL_GETPAIR = "0xe6a43905"       # getPair(address,address)
SEL_GETRESERVES = "0x0902f1ac"   # getReserves()

FEE_NUM = 9975
FEE_DEN = 10000
GAS_UNITS = 130000
GAS_PRICE_FALLBACK = 10 ** 8  # 0.1 gwei
THIN_QUOTE_USD_MIN = 1500.0
THIN_QUOTE_USD_MAX = 200000.0
DIST_MIN = 0.01
MIN_NET_USD = 0.05
MAX_GETLOGS_CHUNK = 800
MAX_CHUNKS_PER_STEP = 4
MAX_RACE_KEEP = 12


def _rpc(payload, timeout=20):
    r = requests.post(RELAY, json=payload, headers={"X-QD-Caller": CALLER}, timeout=timeout)
    r.raise_for_status()
    j = r.json()
    if j.get("error"):
        raise RuntimeError(str(j["error"])[:160])
    return j.get("result")


def _word(addr):
    return addr.lower().replace("0x", "").rjust(64, "0")


def _eth_call(to, data, tag="latest"):
    return _rpc({"jsonrpc": "2.0", "id": 1, "method": "eth_call",
                 "params": [{"to": to, "data": data}, tag]})


def _get_pair(tok, quote):
    res = _eth_call(FACTORY, SEL_GETPAIR + _word(tok) + _word(quote))
    if not res or len(res) < 42:
        return None
    addr = "0x" + res[-40:].lower()
    return None if int(addr, 16) == 0 else addr


def _get_reserves(pair, tag="latest"):
    res = _eth_call(pair, SEL_GETRESERVES, tag)
    h = res[2:]
    return int(h[0:64], 16), int(h[64:128], 16)


def _bnb_price_usd(bnb_pair, tag="latest"):
    r0, r1 = _get_reserves(bnb_pair, tag)
    if WBNB.lower() < USDT.lower():
        rw, ru = r0, r1
    else:
        rw, ru = r1, r0
    return (ru / rw) if rw > 0 else 0.0


def _decode_swap(data):
    if not data or len(data) < 2 + 64 * 4:
        return None
    h = data[2:] if data.startswith("0x") else data
    if len(h) < 64 * 4:
        return None
    try:
        return (int(h[0:64], 16), int(h[64:128], 16),
                int(h[128:192], 16), int(h[192:256], 16))
    except Exception:
        return None


def _backrun_profit(rm, rq, ref):
    """歪みを ref まで戻す取引の利益（quote の raw 単位）。往復手数料込み。"""
    if rm <= 0 or rq <= 0 or ref <= 0:
        return 0.0
    p_after = rq / rm
    if p_after >= ref:
        # メメが割高：メメを売って quote を得る
        lo, hi = 0.0, float(rm) * 50.0
        for _ in range(50):
            mid = (lo + hi) / 2.0
            out = mid * FEE_NUM * rq / (rm * FEE_DEN + mid * FEE_NUM)
            price = (rq - out) / (rm + mid)
            if price > ref:
                lo = mid
            else:
                hi = mid
        a = (lo + hi) / 2.0
        out = a * FEE_NUM * rq / (rm * FEE_DEN + a * FEE_NUM)
        return max(out - a * ref, 0.0)
    # メメが割安：quote でメメを買う
    lo, hi = 0.0, float(rq) * 50.0
    for _ in range(50):
        mid = (lo + hi) / 2.0
        out = mid * FEE_NUM * rm / (rq * FEE_DEN + mid * FEE_NUM)
        price = (rq + mid) / (rm - out)
        if price < ref:
            lo = mid
        else:
            hi = mid
    a = (lo + hi) / 2.0
    out = a * FEE_NUM * rm / (rq * FEE_DEN + a * FEE_NUM)
    return max(out * ref - a, 0.0)


def _mark_lost(races, detect_tx, blk, winner_tx):
    for o in reversed(races):
        if o.get("detect_tx") == detect_tx and o.get("race") == "unknown":
            o["race"] = "lost"
            o["winner_block"] = blk
            o["winner_tx"] = winner_tx
            return True
    return False


def _init(state, h):
    errs = 0
    bnb_pair = None
    try:
        bnb_pair = _get_pair(WBNB, USDT)
    except Exception:
        errs += 1
    tag = hex(max(h - 1, 0))
    bnb_usd = 0.0
    if bnb_pair:
        try:
            bnb_usd = _bnb_price_usd(bnb_pair, tag)
        except Exception:
            errs += 1
    pools = {}
    for tok in TOKENS:
        for q in QUOTES:
            try:
                pair = _get_pair(tok, q)
            except Exception:
                errs += 1
                continue
            if not pair:
                continue
            try:
                r0, r1 = _get_reserves(pair, tag)
            except Exception:
                errs += 1
                continue
            meme_is_token0 = tok.lower() < q.lower()
            rm, rq = (r0, r1) if meme_is_token0 else (r1, r0)
            if rm <= 0 or rq <= 0:
                continue
            qusd = bnb_usd if q == WBNB else 1.0
            if qusd <= 0:
                continue
            q_usd_val = rq / 1e18 * qusd
            if q_usd_val < THIN_QUOTE_USD_MIN or q_usd_val > THIN_QUOTE_USD_MAX:
                continue
            pools[pair] = {"meme": tok, "quote": q, "meme_is_token0": meme_is_token0,
                           "rm": rm, "rq": rq}
    state["pools"] = pools
    state["bnb_pair"] = bnb_pair
    state["last_block"] = h - 1
    state.setdefault("races", [])
    return errs


def step(state: dict) -> dict:
    t0 = time.time()
    errs = 0
    try:
        h = int(_rpc({"jsonrpc": "2.0", "id": 1, "method": "eth_blockNumber", "params": []}), 16)
    except Exception:
        return {"errors": 1, "opportunities": 0, "est_net_usd": 0.0, "positive": 0}

    if not state.get("pools"):
        errs += _init(state, h)
    pools = state.get("pools") or {}
    if not pools:
        return {"errors": max(errs, 1), "opportunities": 0, "est_net_usd": 0.0, "positive": 0,
                "pools": 0, "block": h, "elapsed_sec": round(time.time() - t0, 2)}

    last = int(state.get("last_block", h))
    races = state.setdefault("races", [])
    if h <= last:
        return {"errors": errs, "opportunities": 0, "est_net_usd": 0.0, "positive": 0,
                "pools": len(pools), "block": h, "last_block": last,
                "races": races[-MAX_RACE_KEEP:], "elapsed_sec": round(time.time() - t0, 2)}

    try:
        gas_price_wei = int(_rpc({"jsonrpc": "2.0", "id": 1, "method": "eth_gasPrice",
                                  "params": []}), 16)
    except Exception:
        errs += 1
        gas_price_wei = GAS_PRICE_FALLBACK
    if gas_price_wei <= 0:
        gas_price_wei = GAS_PRICE_FALLBACK

    bnb_usd = 0.0
    if state.get("bnb_pair"):
        try:
            bnb_usd = _bnb_price_usd(state["bnb_pair"], "latest")
        except Exception:
            errs += 1

    addresses = sorted(pools.keys())
    all_logs = []
    cursor = last + 1
    chunks = 0
    while cursor <= h and chunks < MAX_CHUNKS_PER_STEP:
        end = min(cursor + MAX_GETLOGS_CHUNK - 1, h)
        try:
            res = _rpc({"jsonrpc": "2.0", "id": 1, "method": "eth_getLogs", "params": [{
                "fromBlock": hex(cursor), "toBlock": hex(end),
                "address": addresses, "topics": [SWAP_TOPIC]}]}, timeout=25)
        except Exception:
            errs += 1
            break
        if res:
            all_logs.extend(res)
        state["last_block"] = end
        cursor = end + 1
        chunks += 1

    gas_usd = gas_price_wei * GAS_UNITS / 1e18 * bnb_usd
    new_opps = []

    if all_logs:
        all_logs.sort(key=lambda lg: (int(lg["blockNumber"], 16),
                                      int(lg.get("logIndex") or "0x0", 16)))
        for lg in all_logs:
            pair = lg["address"].lower()
            p = pools.get(pair)
            if not p:
                continue
            blk = int(lg["blockNumber"], 16)
            rm, rq = p["rm"], p["rq"]
            if rm <= 0 or rq <= 0:
                continue
            if p.get("blk") != blk:
                p["blk"] = blk
                p["ref"] = rq / rm
                p.pop("pend", None)
            ref = p["ref"]
            vals = _decode_swap(lg.get("data", "0x"))
            if vals is None:
                continue
            a0in, a1in, a0out, a1out = vals
            if p["meme_is_token0"]:
                m_in, m_out, q_in, q_out = a0in, a0out, a1in, a1out
            else:
                m_in, m_out, q_in, q_out = a1in, a1out, a0in, a0out
            nrm = rm + m_in - m_out
            nrq = rq + q_in - q_out
            p["rm"], p["rq"] = max(nrm, 0), max(nrq, 0)
            if nrm <= 0 or nrq <= 0 or ref <= 0:
                continue
            dist = (nrq / nrm) / ref - 1.0
            pend = p.get("pend")
            resolved_now = False
            if pend is not None and abs(dist) <= 0.5 * abs(pend.get("dist", 0.0)):
                _mark_lost(races, pend.get("detect_tx"), blk, lg.get("transactionHash"))
                p.pop("pend", None)
                resolved_now = True
            qusd = bnb_usd if p["quote"] == WBNB else 1.0
            if (not resolved_now) and abs(dist) >= DIST_MIN and p.get("pend") is None and qusd > 0:
                profit_q = _backrun_profit(nrm, nrq, ref)
                net_usd = profit_q / 1e18 * qusd - gas_usd
                if net_usd >= MIN_NET_USD:
                    tx = lg.get("transactionHash")
                    opp = {"pair": pair, "meme": p["meme"], "quote": p["quote"],
                           "detect_block": blk, "winner_block": None, "race": "unknown",
                           "dist_pct": round(dist * 100, 3), "net_usd": round(net_usd, 6),
                           "gas_usd": round(gas_usd, 6), "detect_tx": tx}
                    p["pend"] = {"dist": dist, "detect_tx": tx}
                    races.append(opp)
                    new_opps.append(opp)

    if len(races) > 200:
        del races[:-200]

    race_counts = {"won": 0, "lost": 0, "unknown": 0}
    for o in races[-200:]:
        r = o.get("race", "unknown")
        race_counts[r] = race_counts.get(r, 0) + 1

    return {
        "errors": errs,
        "opportunities": len(new_opps),
        "est_net_usd": round(sum(o["net_usd"] for o in new_opps), 6),
        "positive": sum(1 for o in new_opps if o["net_usd"] > 0),
        "pools": len(pools),
        "block": h,
        "last_block": state.get("last_block"),
        "logs": len(all_logs),
        "gas_usd": round(gas_usd, 6),
        "bnb_usd": round(bnb_usd, 2),
        "races": races[-MAX_RACE_KEEP:],
        "race_counts": race_counts,
        "elapsed_sec": round(time.time() - t0, 2),
    }
