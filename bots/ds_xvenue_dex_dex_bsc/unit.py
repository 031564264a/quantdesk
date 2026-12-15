"""ds_xvenue_dex_dex_bsc（fix_unit）: BSC の同一ブロックで、V2 フォーク 3 会場の
「買い → 売り」往復を実測の reserve と実測ガスで見積もる。

判定役（notes/judge/latest.md 2026-12-15 13:00）の指示 7:
  適格な相手と実際の往復取引を確認するまで探索扱いを維持する。
  同一ブロック・同一投入量で両方向の照会を行い、手数料・価格影響・当方のガス費用を反映する。
  旧実装は固定ガス等の model_only だったため、model_only を出さず、
  実測（getReserves・eth_gasPrice・DefiLlama 実価格）だけで機会を数える。
送信・署名・鍵・ファイル操作はしない。自己完結（allowed import のみ）。
"""
import time

import eth_abi
import requests
from Crypto.Hash import keccak

INTERVAL_SEC = 600
ENABLED = True

RELAY = "http://127.0.0.1:8545"
CHAIN = "bsc"
CALLER = "ds_xvenue_dex_dex_bsc"

LLAMA = "https://coins.llama.fi/prices/current/"

GAS_UNITS_ROUNDTRIP = 300000   # V2 swap 2 回 + 前置き。ガス価格と分けて記録する（見積もり）
SIZES_USD = (50.0, 200.0)
MIN_QUOTE_USD = 500.0          # 会場の tokenB 側の深さの下限


def _selector(sig: str) -> str:
    k = keccak.new(digest_bits=256)
    k.update(sig.encode())
    return "0x" + k.hexdigest()[:8]


SEL_GET_PAIR = _selector("getPair(address,address)")
SEL_GET_RESERVES = _selector("getReserves()")

# (名前, factory, 手数料 bps)
VENUES = [
    ("pancake_v2", "0xca143ce32fe78f1f7019d7d551a6402fc5350c73", 25),
    ("biswap", "0x858e3312ed3a876947ea49d572a7c42de08af7ee", 10),
    ("apeswap", "0x0841bd0b734e4f5853f0dd8d7ea041c241fb0da6", 20),
]

WBNB = "0xbb4cdb9cbd36b01bd1cbaebf2de08d9173bc095c"
USDT = "0x55d398326f99059ff775485246999027b3197955"
USDC = "0x8ac76a51cc950d9822d68b83fe1ad97b32cd580d"
ETH = "0x2170ed0880ac9a755fd29b2688956bd959f933f8"
BTCB = "0x7130d2a12b9bcbfae4f2634d864a1ee1ce3ead9c"
CAKE = "0x0e09fabb73bd3ade0a17ecc321fd13a19e81ce82"

# (表示名, tokenA, decA, tokenB, decB)。tokenB は USDT/USDC か WBNB。
PAIRS = [
    ("WBNB/USDT", WBNB, 18, USDT, 18),
    ("ETH/WBNB", ETH, 18, WBNB, 18),
    ("BTCB/WBNB", BTCB, 18, WBNB, 18),
    ("CAKE/WBNB", CAKE, 18, WBNB, 18),
    ("USDC/USDT", USDC, 18, USDT, 18),
]


def _headers():
    return {"X-QD-Caller": CALLER}


def call(method, params):
    payload = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    r = requests.post(f"{RELAY}/paper/{CHAIN}", json=payload, headers=_headers(), timeout=25)
    j = r.json()
    if "result" not in j:
        raise RuntimeError(str(j.get("error"))[:160])
    return j["result"]


def batch(calls):
    """JSON-RPC のバッチ。バッチが通らなければ 1 件ずつに落とす。"""
    payload = [{"jsonrpc": "2.0", "id": i, "method": m, "params": p} for i, (m, p) in enumerate(calls)]
    try:
        r = requests.post(f"{RELAY}/paper/{CHAIN}", json=payload, headers=_headers(), timeout=40)
        j = r.json()
        if isinstance(j, list):
            by_id = {}
            for it in j:
                if isinstance(it, dict):
                    by_id[it.get("id")] = it
            return [by_id.get(i, {}).get("result") for i in range(len(calls))]
    except Exception:  # noqa: BLE001
        pass
    out = []
    for m, p in calls:
        try:
            out.append(call(m, p))
        except Exception:  # noqa: BLE001
            out.append(None)
    return out


def _llama_price(keys):
    for key in keys:
        try:
            r = requests.get(LLAMA + key, headers=_headers(), timeout=15)
            j = r.json()
            p = ((j or {}).get("coins") or {}).get(key, {})
            price = p.get("price") if isinstance(p, dict) else None
            if price is not None and float(price) > 0:
                return float(price)
        except Exception:  # noqa: BLE001
            continue
    return None


def _amount_out(dx, r_in, r_out, fee_bps):
    """V2 の x*y=k。dx を入れて出てくる量（整数、同じ小数桁）。"""
    if dx <= 0 or r_in <= 0 or r_out <= 0:
        return 0
    dxf = dx * (10000 - fee_bps)
    den = r_in * 10000 + dxf
    if den <= 0:
        return 0
    return dxf * r_out // den


def step(state):
    t0 = time.time()
    errors = 0
    ver = 0                 # 実値確認件数（実測 reserve で往復を計算した件数）
    opp = 0
    pos = 0
    net_sum = 0.0
    best_net = None
    max_spread_bps = 0.0
    price_missing = 0
    gas_unmeasured = 0
    per_pair = {}

    blk = None
    try:
        blk = int(call("eth_blockNumber", []), 16)
    except Exception:  # noqa: BLE001
        errors += 1
    tag = hex(blk) if blk is not None else "latest"

    gwei = None
    try:
        gwei = int(call("eth_gasPrice", []), 16) / 1e9
    except Exception:  # noqa: BLE001
        errors += 1

    bnb_usd = _llama_price(["coingecko:binancecoin", "bsc:" + WBNB])
    if bnb_usd is None:
        errors += 1

    # 1) 同一ブロックで factory.getPair(tokenA, tokenB)
    calls = []
    ip = {}
    for pi, (_sym, ta, _da, tb, _db) in enumerate(PAIRS):
        data = SEL_GET_PAIR + eth_abi.encode(["address", "address"], [ta, tb]).hex()
        for vi, (_vname, factory, _fee) in enumerate(VENUES):
            ip[(pi, vi)] = len(calls)
            calls.append(("eth_call", [{"to": factory, "data": data}, tag]))
    res1 = batch(calls)

    pair_addr = {}
    for k, i in ip.items():
        r = res1[i] if i < len(res1) else None
        if not r or len(r) < 42:
            errors += 1
            continue
        a = "0x" + r[-40:]
        if int(a, 16) == 0:
            continue
        pair_addr[k] = a

    # 2) 同じブロックで pair.getReserves()
    calls2 = []
    jp = {}
    for k, a in pair_addr.items():
        jp[k] = len(calls2)
        calls2.append(("eth_call", [{"to": a, "data": SEL_GET_RESERVES}, tag]))
    res2 = batch(calls2) if calls2 else []

    reserves = {}
    for k, i in jp.items():
        r = res2[i] if i < len(res2) else None
        if not r or len(r) < 194:
            errors += 1
            continue
        try:
            r0, r1, _ts = eth_abi.decode(["uint112", "uint112", "uint32"], bytes.fromhex(r[2:]))
        except Exception:  # noqa: BLE001
            errors += 1
            continue
        reserves[k] = (int(r0), int(r1))

    gas_usd = None
    if gwei is not None and bnb_usd is not None:
        gas_usd = gwei * 1e-9 * GAS_UNITS_ROUNDTRIP * bnb_usd

    # 3) 同一投入量の往復（買い → 売り）
    for pi, (sym, ta, da, tb, db) in enumerate(PAIRS):
        raw = []
        for vi, (vname, _factory, fee_bps) in enumerate(VENUES):
            k = (pi, vi)
            if k not in reserves:
                continue
            r0, r1 = reserves[k]
            if ta < tb:
                rA, rB = r0, r1
            else:
                rA, rB = r1, r0
            if rA <= 0 or rB <= 0:
                continue
            raw.append({"venue": vname, "fee_bps": fee_bps, "rA": rA, "rB": rB})
        if len(raw) < 2:
            continue

        if tb == USDT or tb == USDC:
            b_usd = 1.0
        elif tb == WBNB:
            b_usd = bnb_usd
        else:
            b_usd = None
        if not b_usd:
            price_missing += 1
            per_pair[sym] = {"venues": len(raw), "price_missing": True}
            continue

        venues = [v for v in raw if (v["rB"] / (10 ** db)) * b_usd >= MIN_QUOTE_USD]
        if len(venues) < 2:
            per_pair[sym] = {"venues": len(raw), "deep_enough": len(venues)}
            continue

        prices = [((v["rB"] / (10 ** db)) / (v["rA"] / (10 ** da))) for v in venues]
        hi, lo = max(prices), min(prices)
        mid = (hi + lo) / 2.0
        spread_bps = ((hi - lo) / mid * 10000.0) if mid > 0 else 0.0
        if spread_bps > max_spread_bps:
            max_spread_bps = spread_bps

        pbest = None
        for size in SIZES_USD:
            q = int(size / b_usd * (10 ** db))
            if q <= 0:
                continue
            for v1 in venues:  # tokenB を払って tokenA を買う会場
                a_out = _amount_out(q, v1["rB"], v1["rA"], v1["fee_bps"])
                if a_out <= 0:
                    continue
                for v2 in venues:  # tokenA を売って tokenB に戻す会場
                    if v2 is v1:
                        continue
                    b_out = _amount_out(a_out, v2["rA"], v2["rB"], v2["fee_bps"])
                    ver += 1
                    if gas_usd is None:
                        gas_unmeasured += 1
                        continue
                    net_usd = (b_out - q) / (10 ** db) * b_usd - gas_usd
                    if pbest is None or net_usd > pbest:
                        pbest = net_usd
                    if best_net is None or net_usd > best_net:
                        best_net = net_usd
                    if net_usd > 0:
                        opp += 1
                        pos += 1
                        net_sum += net_usd
        per_pair[sym] = {
            "venues": len(venues),
            "spread_bps": round(spread_bps, 2),
            "best_net_usd": (round(pbest, 6) if pbest is not None else None),
        }

    tot = state.setdefault("totals", {})
    tot["runs"] = tot.get("runs", 0) + 1
    tot["verified_quotes"] = tot.get("verified_quotes", 0) + ver
    tot["opportunities"] = tot.get("opportunities", 0) + opp
    tot["net_usd"] = round(tot.get("net_usd", 0.0) + net_sum, 6)

    return {
        "opportunities": opp,
        "est_net_usd": round(net_sum, 6),
        "positive": pos,
        "errors": errors,
        "exploration_only": True,
        "block": blk,
        "native_usd": (round(bnb_usd, 6) if bnb_usd is not None else None),
        "gas_price_gwei": (round(gwei, 6) if gwei is not None else None),
        "gas_units_est": GAS_UNITS_ROUNDTRIP,
        "gas_usd_per_roundtrip": (round(gas_usd, 6) if gas_usd is not None else None),
        "verified_quotes": ver,
        "candidates_price_missing": price_missing,
        "gas_unmeasured": gas_unmeasured,
        "model_only": 0,
        "max_spread_bps": round(max_spread_bps, 2),
        "best_net_usd": (round(best_net, 6) if best_net is not None else None),
        "pairs": per_pair,
        "totals": dict(tot),
        "elapsed_sec": round(time.time() - t0, 2),
    }
