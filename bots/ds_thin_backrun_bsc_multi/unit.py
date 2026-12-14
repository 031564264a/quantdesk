"""ds_thin_backrun_bsc_multi（runner の単位）：薄い PancakeSwap V2 プールの
backrun（歪み直後の逆張り）機会を、実レートの準備金・実価格・実測ガスで試算する。

まねる相手（notes/earners/、本物と確認済み）:
  - bsc-0x29969301.md / bsc-0x19454da6.md -> プール 0x1de460f363af910f51726def188f9004276bf4bc
  - bsc-0x98dbea0f.md -> プール 0x9689992f5b5c09447f15906d8d11214944488341
  - bsc-0xdd59be0b.md -> プール 0xcb8d338eb19912aab6e998dfde2c97d278159b26
手口：同じブロックで薄い V2 プールに大きな Swap が入り価格が歪んだ直後に反対方向の Swap で戻す。
ここでは署名・送信をしない。歪み（DefiLlama の実価格との差）から最適な反対方向 Swap の純益を試算し、
同じブロックの後続の反対方向 Swap の有無で race（lost/unknown）と detect_block/winner_block を残す。
自己完結。中継 paper/bsc のみ。
"""
import math
import time

import requests

INTERVAL_SEC = 600
ENABLED = True

RELAY = "http://127.0.0.1:8545"
CALLER = "ds_thin_backrun_bsc_multi"
CHAIN = "bsc"

# まねる相手のプール（notes/earners/bsc-0x29969301.md ほか）
POOLS = [
    "0x1de460f363af910f51726def188f9004276bf4bc",
    "0x9689992f5b5c09447f15906d8d11214944488341",
    "0xcb8d338eb19912aab6e998dfde2c97d278159b26",
]
SWAP_TOPIC = "0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822"
WBNB = "0xbb4cdb9cbd36b01bd1cbaebf2de08d9173bc095c"

MIN_DEV = 0.01           # DefiLlama 実価格との差が 1% 以上
MIN_SWAP_USD = 10.0      # 歪みを作った Swap の USD 額
MAX_TRADE_FRAC = 0.25    # 反対方向の試算 Swap は準備金の 25% まで
GAS_UNITS = 150000       # V2 swap の実測目安
FEE_K = 0.9975           # PancakeSwap V2 の手数料 0.25%

SCAN_BLOCKS = 200        # 初回にさかのぼるブロック数（BSC 3s で約 10 分）
MAX_SCAN = 600


def rpc(method, params, timeout=15):
    r = requests.post(f"{RELAY}/paper/{CHAIN}",
                      json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                      headers={"X-QD-Caller": CALLER}, timeout=timeout)
    r.raise_for_status()
    j = r.json()
    if "error" in j:
        raise RuntimeError(str(j["error"])[:200])
    return j["result"]


def eth_call(to, data, block="latest"):
    return rpc("eth_call", [{"to": to, "data": data}, block])


def llama_prices(coins):
    out = {}
    try:
        r = requests.get("https://coins.llama.fi/prices/current/" + ",".join(coins), timeout=12)
        r.raise_for_status()
        for k, v in (r.json().get("coins") or {}).items():
            try:
                px, dec = float(v["price"]), int(v["decimals"])
            except Exception:
                continue
            if px > 0:
                out[k.lower()] = {"price": px, "decimals": dec}
    except Exception:
        pass
    return out


def parse_swap(log):
    try:
        topics = log.get("topics") or []
        if len(topics) < 3 or topics[0].lower() != SWAP_TOPIC:
            return None
        d = log["data"]
        if d.startswith("0x"):
            d = d[2:]
        if len(d) < 256:
            return None
        w = [int(d[i:i + 64], 16) for i in range(0, 256, 64)]
        return {
            "block": int(log["blockNumber"], 16),
            "log_index": int(log["logIndex"], 16),
            "in0": w[0], "in1": w[1], "out0": w[2], "out1": w[3],
        }
    except Exception:
        return None


def token_of(pool, selector):
    res = eth_call(pool, selector)
    if not res or len(res) < 42:
        raise RuntimeError("bad token call")
    return "0x" + res[-40:].lower()


def reserves_of(pool, block):
    data = eth_call(pool, "0x0902f1ac", block)
    h = data[2:] if data.startswith("0x") else data
    if len(h) < 128:
        raise RuntimeError("bad getReserves")
    return int(h[0:64], 16), int(h[64:128], 16)


def step(state):
    t0 = time.time()
    errors = 0
    opps = 0
    est = 0.0
    positive = 0
    skipped_unpriced = 0
    race_counts = {"won": 0, "lost": 0, "unknown": 0}
    races = []

    try:
        latest = int(rpc("eth_blockNumber", []), 16)
    except Exception:
        return {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 1,
                "reason": "eth_blockNumber failed"}

    last = state.get("last_block")
    if last is None:
        from_block = max(0, latest - SCAN_BLOCKS)
    else:
        from_block = max(int(last) + 1, latest - MAX_SCAN)
        if from_block > latest:
            return {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0,
                    "latest_block": latest, "reason": "no_new_blocks"}
    to_block = latest

    # プールのメタ（token0 / token1）。一度取れたら状態にキャッシュ
    meta = state.setdefault("meta", {})
    for p in POOLS:
        if p in meta:
            continue
        try:
            a = token_of(p, "0x0dfe1681")
            b = token_of(p, "0xd21220a7")
            meta[p] = {"token0": a, "token1": b}
        except Exception:
            meta[p] = None
            errors += 1

    coins = [f"bsc:{WBNB}"]
    for p in POOLS:
        m = meta.get(p)
        if m:
            coins.append(f"bsc:{m['token0']}")
            coins.append(f"bsc:{m['token1']}")
    prices = llama_prices(list(dict.fromkeys(coins)))
    wbnb_px = (prices.get(f"bsc:{WBNB}") or {}).get("price")
    if wbnb_px:
        state["wbnb_px"] = wbnb_px
    else:
        wbnb_px = state.get("wbnb_px")

    try:
        gas_price = int(rpc("eth_gasPrice", []), 16)
    except Exception:
        gas_price = 0
        errors += 1
    gas_usd = (GAS_UNITS * gas_price / 1e18 * float(wbnb_px)) if (gas_price and wbnb_px) else 0.0

    reserves = {}
    for p in POOLS:
        if not meta.get(p):
            continue
        try:
            try:
                reserves[p] = reserves_of(p, hex(latest))
            except Exception:
                reserves[p] = reserves_of(p, "latest")
        except Exception:
            errors += 1

    events = []
    for p in POOLS:
        if p not in reserves:
            continue
        try:
            logs = rpc("eth_getLogs", [{"address": p, "fromBlock": hex(from_block),
                                        "toBlock": hex(to_block), "topics": [SWAP_TOPIC]}], timeout=20)
        except Exception:
            errors += 1
            continue
        for lg in logs or []:
            e = parse_swap(lg)
            if e:
                e["pool"] = p
                events.append(e)

    by_pool = {}
    for e in events:
        by_pool.setdefault(e["pool"], []).append(e)

    for p, evs in by_pool.items():
        evs.sort(key=lambda z: (z["block"], z["log_index"]))
        # 最新ブロックの準備金から、窓内の Swap 差分を逆算して各 Swap の直前・直後を出す
        x, y = reserves[p]
        for e in reversed(evs):
            e["post"] = (x, y)
            pre_x = x - (e["in0"] - e["out0"])
            pre_y = y - (e["in1"] - e["out1"])
            if pre_x <= 0 or pre_y <= 0:
                e["pre"] = None
                x, y = max(pre_x, 1), max(pre_y, 1)
            else:
                e["pre"] = (pre_x, pre_y)
                x, y = pre_x, pre_y

        m = meta[p]
        p0 = prices.get(f"bsc:{m['token0']}")
        p1 = prices.get(f"bsc:{m['token1']}")
        if not p0 or not p1:
            # P31：どちらかの価格が無いトークンは数えない（保守的）
            skipped_unpriced += len(evs)
            continue
        dec0, dec1 = p0["decimals"], p1["decimals"]
        usd0, usd1 = p0["price"], p1["price"]
        if usd0 <= 0 or usd1 <= 0:
            continue
        fair = usd0 / usd1  # token1 per token0 の実価格

        counted_blocks = set()
        for i, e in enumerate(evs):
            if e["pre"] is None or e["block"] in counted_blocks:
                continue
            (prex, prey), (postx, posty) = e["pre"], e["post"]
            if prex <= 0 or prey <= 0 or postx <= 0 or posty <= 0:
                continue
            xh = postx / 10 ** dec0
            yh = posty / 10 ** dec1
            if xh <= 0 or yh <= 0:
                continue
            dev = (yh / xh) / fair - 1.0
            if abs(dev) < MIN_DEV:
                continue
            counted_blocks.add(e["block"])
            swap_usd = (e["in0"] / 10 ** dec0) * usd0 + (e["in1"] / 10 ** dec1) * usd1
            if swap_usd < MIN_SWAP_USD:
                continue

            if dev < 0:
                # プールで token0 が安い -> token1 を入れて token0 を買う
                a = FEE_K
                b = yh * (1.0 + FEE_K)
                c = yh * yh - fair * xh * yh
                disc = b * b - 4.0 * a * c
                if disc <= 0:
                    continue
                dy = (-b + math.sqrt(disc)) / (2.0 * a)
                dy = min(dy, MAX_TRADE_FRAC * yh)
                if dy <= 0:
                    continue
                dx = xh * FEE_K * dy / (yh + FEE_K * dy)
                gross = dx * usd0 - dy * usd1
                trade_usd = dy * usd1
            else:
                # プールで token0 が高い -> token0 を売って token1 を得る
                a = FEE_K
                b = xh * (1.0 + FEE_K)
                c = xh * xh - yh * xh / fair
                disc = b * b - 4.0 * a * c
                if disc <= 0:
                    continue
                dx = (-b + math.sqrt(disc)) / (2.0 * a)
                dx = min(dx, MAX_TRADE_FRAC * xh)
                if dx <= 0:
                    continue
                dy = yh * FEE_K * dx / (xh + FEE_K * dx)
                gross = dy * usd1 - dx * usd0
                trade_usd = dx * usd0

            net = gross - gas_usd
            opps += 1
            est += net
            if net > 0:
                positive += 1

            sold0 = e["in0"] > 0
            winner_block = None
            for e2 in evs[i + 1:]:
                if e2["block"] != e["block"]:
                    break
                if (e2["in0"] > 0) != sold0:
                    winner_block = e["block"]
                    break
            race = "lost" if winner_block is not None else "unknown"
            race_counts[race] += 1
            races.append({
                "pool": p,
                "detect_block": e["block"],
                "winner_block": winner_block,
                "race": race,
                "dev_bps": round(dev * 10000, 1),
                "swap_usd": round(swap_usd, 2),
                "trade_usd": round(trade_usd, 2),
                "gross_usd": round(gross, 4),
                "gas_usd": round(gas_usd, 6),
                "est_net_usd": round(net, 4),
            })

    state["last_block"] = latest
    hist = state.get("hist", [])
    hist = (hist + [{"ts": int(time.time()), "block": latest, "opportunities": opps,
                     "est_net_usd": round(est, 4), "positive": positive}])[-200:]
    state["hist"] = hist

    return {
        "opportunities": opps,
        "est_net_usd": round(est, 4),
        "positive": positive,
        "errors": errors,
        "latest_block": latest,
        "scanned_from": from_block,
        "swaps": len(events),
        "pools": len(by_pool),
        "skipped_unpriced": skipped_unpriced,
        "gas_usd": round(gas_usd, 6),
        "race_counts": race_counts,
        "races": races[-10:],
        "elapsed_sec": round(time.time() - t0, 2),
    }
