"""atomic_arb_arb1: Arbitrum の循環裁定を paper で検出・記録する自己完結 bot。
署名鍵を持たず、取引は一切送信しない。プール状態は Multicall3 で1回の eth_call にまとめて読む。
V3 は現在ティック内の仮想リザーブで近似し、投入額をリザーブの CAP 以下に制限する。
モデルでプラスの経路は QuoterV2 / Camelot getAmountOut で実値を検証し、両方を記録する。Camelot のステーブル型は除外。
環境変数: RPC_URL, POLL_SEC(既定10), OUT_DIR"""
import json
import math
import os
import time

import requests
from Crypto.Hash import keccak
from eth_abi import decode, encode

RPC_URL = os.environ.get("RPC_URL", "http://127.0.0.1:8545/paper/arbitrum")
POLL_SEC = float(os.environ.get("POLL_SEC", "10"))
OUT_DIR = os.environ.get("OUT_DIR", os.path.dirname(os.path.abspath(__file__)))
CAP = 0.003                      # 1ホップの投入額は相手プール仮想リザーブの0.3%まで
GAS_BASE, GAS_HOP = 120_000, 90_000
L1_FEE_WEI = 2 * 10**12          # Arbitrum の L1 データ手数料の目安（0.000002 ETH）

MULTICALL3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
TOKENS = {
    "WETH": "0x82aF49447D8a07e3bd95BD0d56f35241523fBab1",
    "USDC": "0xaf88d065e77c8cC2239327C5EDb3A432268e5831",
    "USDCe": "0xFF970A61A04b1cA14834A43f5dE4533eBDDB5CC8",
    "USDT": "0xFd086bC7CD5C481DCC9C85ebE478A1C0b69FCbb9",
    "WBTC": "0x2f2a2543B76A4166549F7aaB2e75Bef0aefC5B0f",
    "ARB": "0x912CE59144191C1204E64559FE8253a0e49E6548",
}
V3_FACTORY = "0x1F98431c8aD98523631AE4a59f267346ea31F984"
V3_FEES = [100, 500, 3000, 10000]
V2_FACTORIES = {
    "sushi": "0xc35DADB65012eC5796536bD9864eD8773aBc74C4",
    "camelot": "0x6EcCab422D763aC031210895C81787E87B43A652",
    "univ2": "0xf1D7CC64Fb4452F05c498126312eBE29f30Fbcf9",
}
ZERO = "0x0000000000000000000000000000000000000000"
ARBSYS = "0x0000000000000000000000000000000000000064"
QUOTER_V2 = "0x61fFE014bA17989E743c5F6cB21bF9697530B21e"
VERIFY_EVERY_SEC = 60            # 同じ経路の検証は60秒に1回まで（RPC枠の節約）


def sel(sig):
    k = keccak.new(digest_bits=256)
    k.update(sig.encode())
    return k.digest()[:4]


S = {n: sel(n) for n in ["tryAggregate(bool,(address,bytes)[])", "getPool(address,address,uint24)",
                         "getPair(address,address)", "slot0()", "liquidity()", "getReserves()",
                         "token0()", "stableSwap()", "arbBlockNumber()", "getAmountOut(uint256,address)",
                         "quoteExactInputSingle((address,address,uint256,uint24,uint160))"]}
assert S["tryAggregate(bool,(address,bytes)[])"].hex() == "bce38bd7", "selector self-check failed"


def rpc(method, params):
    r = requests.post(RPC_URL, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, timeout=15)
    j = r.json()
    if "error" in j:
        raise RuntimeError(j["error"])
    return j["result"]


def multicall(calls):
    """calls: [(address, calldata bytes)] → [(ok, returndata)]"""
    data = S["tryAggregate(bool,(address,bytes)[])"] + encode(["bool", "(address,bytes)[]"], [False, calls])
    out = rpc("eth_call", [{"to": MULTICALL3, "data": "0x" + data.hex()}, "latest"])
    return decode(["(bool,bytes)[]"], bytes.fromhex(out[2:]))[0]


def discover():
    names = list(TOKENS)
    pairs = [(a, b) for i, a in enumerate(names) for b in names[i + 1:]]
    calls, meta = [], []
    for a, b in pairs:
        for f in V3_FEES:
            calls.append((V3_FACTORY, S["getPool(address,address,uint24)"] + encode(["address", "address", "uint24"], [TOKENS[a], TOKENS[b], f])))
            meta.append(("v3", f"univ3_{f}", a, b, f / 1e6))
        for dex, fac in V2_FACTORIES.items():
            calls.append((fac, S["getPair(address,address)"] + encode(["address", "address"], [TOKENS[a], TOKENS[b]])))
            meta.append(("v2", dex, a, b, 0.003))
    res = multicall(calls)
    pools = []
    for (ok, ret), (kind, dex, a, b, fee) in zip(res, meta):
        if not ok or len(ret) < 32:
            continue
        addr = decode(["address"], ret)[0]
        if addr.lower() == ZERO:
            continue
        pools.append({"addr": addr, "kind": kind, "dex": dex, "a": a, "b": b, "fee": fee})
    # token0 を確認（a,b の並びを確定）
    res = multicall([(p["addr"], S["token0()"]) for p in pools])
    out = []
    for (ok, ret), p in zip(res, pools):
        if ok and len(ret) >= 32:
            t0 = decode(["address"], ret)[0].lower()
            p["t0"], p["t1"] = (p["a"], p["b"]) if t0 == TOKENS[p["a"]].lower() else (p["b"], p["a"])
            out.append(p)
    cam = [p for p in out if p["dex"] == "camelot"]
    if cam:
        res = multicall([(p["addr"], S["stableSwap()"]) for p in cam])
        drop = {id(p) for (ok, ret), p in zip(res, cam) if not ok or len(ret) < 32 or decode(["bool"], ret)[0]}
        out = [p for p in out if id(p) not in drop]
    return out


def read_state(pools):
    calls = [(ARBSYS, S["arbBlockNumber()"]), (ARBSYS, S["arbBlockNumber()"])]
    for p in pools:
        if p["kind"] == "v3":
            calls += [(p["addr"], S["slot0()"]), (p["addr"], S["liquidity()"])]
        else:
            calls += [(p["addr"], S["getReserves()"]), (p["addr"], S["getReserves()"])]
    res = multicall(calls)
    block = decode(["uint256"], res[0][1])[0]
    live = []
    for i, p in enumerate(pools):
        (ok1, r1), (ok2, r2) = res[2 + 2 * i], res[3 + 2 * i]
        if not (ok1 and ok2):
            continue
        if p["kind"] == "v3":
            sqrtp = decode(["uint160"], r1[:32])[0] / 2**96
            liq = decode(["uint128"], r2)[0]
            if liq == 0 or sqrtp == 0:
                continue
            r0, rr1 = liq / sqrtp, liq * sqrtp
        else:
            if p["dex"] == "camelot":
                r0, rr1, f0, f1 = decode(["uint112", "uint112", "uint16", "uint16"], r1[:128])
                p = {**p, "fee0": f0 / 100000, "fee1": f1 / 100000}
            else:
                r0, rr1, _ = decode(["uint112", "uint112", "uint32"], r1[:96])
        if r0 <= 0 or rr1 <= 0:
            continue
        live.append({**p, "r0": float(r0), "r1": float(rr1)})
    return block, live


def out_amt(p, tin, x):
    rin, rout = (p["r0"], p["r1"]) if tin == p["t0"] else (p["r1"], p["r0"])
    if x > rin * CAP:
        return None
    fee = p["fee0" if tin == p["t0"] else "fee1"] if "fee0" in p else p["fee"]
    xf = x * (1 - fee)
    return xf * rout / (rin + xf)


def route_out(route, toks, x):
    for p, t in zip(route, toks[:-1]):
        x = out_amt(p, t, x)
        if x is None:
            return None
    return x


def best_in(route, toks):
    rin = route[0]["r0"] if toks[0] == route[0]["t0"] else route[0]["r1"]
    lo, hi = 0.0, rin * CAP

    def f(x):
        y = route_out(route, toks, x)
        return -math.inf if y is None else y - x
    for _ in range(60):
        m1, m2 = lo + (hi - lo) / 3, hi - (hi - lo) / 3
        if f(m1) < f(m2):
            lo = m1
        else:
            hi = m2
    x = (lo + hi) / 2
    return x, f(x)


def cycles(pools, base="WETH"):
    by = {}
    for p in pools:
        by.setdefault(p["t0"], []).append(p)
        by.setdefault(p["t1"], []).append(p)
    oth = lambda p, t: p["t1"] if t == p["t0"] else p["t0"]  # noqa: E731
    for p1 in by.get(base, []):
        x = oth(p1, base)
        for p2 in by.get(x, []):
            if p2 is p1:
                continue
            y = oth(p2, x)
            if y == base:
                yield (p1, p2), (base, x, base)
                continue
            for p3 in by.get(y, []):
                if p3 in (p1, p2) or oth(p3, y) != base:
                    continue
                yield (p1, p2, p3), (base, x, y, base)


def verify(route, toks, x):
    """実際のコントラクトで経路を順に見積もる。V3=QuoterV2、Camelot=pair.getAmountOut、V2=同じ式（リザーブは実値）。"""
    amt = int(x)
    for p, t in zip(route, toks[:-1]):
        tout = p["t1"] if t == p["t0"] else p["t0"]
        if p["kind"] == "v3":
            data = S["quoteExactInputSingle((address,address,uint256,uint24,uint160))"] + encode(
                ["(address,address,uint256,uint24,uint160)"], [(TOKENS[t], TOKENS[tout], amt, int(round(p["fee"] * 1e6)), 0)])
            ret = rpc("eth_call", [{"to": QUOTER_V2, "data": "0x" + data.hex()}, "latest"])
            amt = decode(["uint256"], bytes.fromhex(ret[2:])[:32])[0]
        elif p["dex"] == "camelot":
            data = S["getAmountOut(uint256,address)"] + encode(["uint256", "address"], [amt, TOKENS[t]])
            ret = rpc("eth_call", [{"to": p["addr"], "data": "0x" + data.hex()}, "latest"])
            amt = decode(["uint256"], bytes.fromhex(ret[2:])[:32])[0]
        else:
            rin, rout = (p["r0"], p["r1"]) if t == p["t0"] else (p["r1"], p["r0"])
            amt = int(amt * 997 * rout // (rin * 1000 + amt * 997))
        if amt <= 0:
            return 0
    return amt


def weth_usd(pools):
    for p in pools:
        if p["kind"] == "v3" and {p["t0"], p["t1"]} == {"WETH", "USDC"} and p["fee"] == 0.0005:
            px = p["r1"] / p["r0"] if p["t0"] == "WETH" else p["r0"] / p["r1"]   # USDC raw per WETH raw
            return px * 1e18 / 1e6
    return 3000.0


def new_ctx():
    """状態の初期化（runner の単位からも使う）。"""
    os.makedirs(OUT_DIR, exist_ok=True)
    log_path, stat_path = os.path.join(OUT_DIR, "paper.jsonl"), os.path.join(OUT_DIR, "stats.json")
    pools = discover()
    print(json.dumps({"event": "start", "mode": "paper", "pools": len(pools),
                      "dexes": sorted({p["dex"] for p in pools})}), flush=True)
    st = {"started": time.time(), "polls": 0, "errors": 0, "polls_with_opp": 0, "opps": 0,
          "sum_best_usd": 0.0, "max_best_usd": 0.0, "last_block": None, "pools": len(pools)}
    st.update({"verified_polls": 0, "verified_sum_usd": 0.0, "verified_max_usd": 0.0, "model_only_polls": 0})
    return {"st": st, "pools": pools, "log_path": log_path, "stat_path": stat_path, "last_block": None, "n": 0,
            "gas_price": None, "vcache": {}, "streak": {}}


def tick(c):
    """1周分（runner の単位からも呼ぶ）。"""
    c["backoff"] = False
    st, pools, log_path, stat_path = c["st"], c["pools"], c["log_path"], c["stat_path"]
    vcache, streak = c["vcache"], c["streak"]
    last_block, n, gas_price = c["last_block"], c["n"], c["gas_price"]
    c.update(_tick(c, st, pools, log_path, stat_path, vcache, streak, last_block, n, gas_price))
    return st


def _tick(c, st, pools, log_path, stat_path, vcache, streak, last_block, n, gas_price):
    try:
        block, live = read_state(pools)
        if gas_price is None or n % 30 == 0:
            gas_price = int(rpc("eth_gasPrice", []), 16)
        basefee = gas_price
        if block == last_block:
            return {"gas_price": gas_price}
        last_block = block
        usd = weth_usd(live)
        best, pos = None, 0
        for route, toks in cycles(live):
            x, gross = best_in(route, toks)
            gas = (GAS_BASE + GAS_HOP * len(route)) * basefee * 1.1 + L1_FEE_WEI
            net = gross - gas
            if net > 0:
                pos += 1
            if best is None or net > best[0]:
                best = (net, gross, gas, x, [f"{p['dex']}:{p['t0']}/{p['t1']}" for p in route], route, toks)
        st["polls"] += 1
        st["last_block"] = block
        if pos:
            st["polls_with_opp"] += 1
            st["opps"] += pos
            bu = best[0] / 1e18 * usd
            st["sum_best_usd"] += bu
            st["max_best_usd"] = max(st["max_best_usd"], bu)
        n += 1
        vnet = None
        if pos:
            key = "|".join(best[4])
            streak[key] = streak.get(key, 0) + 1
            c = vcache.get(key)
            if c is None or time.time() - c[0] > VERIFY_EVERY_SEC:
                route, toks = best[5], best[6]
                try:
                    q = verify(route, toks, best[3])
                    vnet = q - best[3] - best[2]
                except Exception as e:  # noqa: BLE001
                    vnet = None
                    print(json.dumps({"event": "verify_error", "path": key, "msg": str(e)[:200]}), flush=True)
                vcache[key] = (time.time(), vnet)
            else:
                vnet = c[1]
            if vnet is not None and vnet > 0:
                v = vnet / 1e18 * usd
                st["verified_polls"] += 1
                st["verified_sum_usd"] += v
                st["verified_max_usd"] = max(st["verified_max_usd"], v)
            else:
                st["model_only_polls"] += 1
        if pos or n % 60 == 0:
            rec = {"ts": time.time(), "block": block, "gas_price_gwei": round(basefee / 1e9, 4), "weth_usd": round(usd, 2),
                   "pools": len(live), "positive_cycles": pos,
                   "best_net_usd": round(best[0] / 1e18 * usd, 4) if best else None,
                   "best_gross_usd": round(best[1] / 1e18 * usd, 4) if best else None,
                   "best_gas_usd": round(best[2] / 1e18 * usd, 4) if best else None,
                   "best_in_weth": round(best[3] / 1e18, 6) if best else None,
                   "best_path": best[4] if best else None,
                   "verified_net_usd": round(vnet / 1e18 * usd, 4) if vnet is not None else None,
                   "same_path_streak": streak.get("|".join(best[4]), 0) if best else 0}
            with open(log_path, "a") as f:
                f.write(json.dumps(rec) + "\n")
        with open(stat_path, "w") as f:
            json.dump(st, f, indent=1)
    except Exception as e:  # noqa: BLE001
        st["errors"] += 1
        print(json.dumps({"event": "error", "msg": str(e)[:300]}), flush=True)
        c["backoff"] = True
    return {"last_block": last_block, "n": n, "gas_price": gas_price}


def main():
    c = new_ctx()
    while True:
        tick(c)
        time.sleep(POLL_SEC * (2 if c.get("backoff") else 1))


if __name__ == "__main__":
    main()
