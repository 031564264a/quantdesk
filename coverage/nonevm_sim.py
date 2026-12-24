"""非 EVM のアビトラの可否：見積もりの API で、同じ組の 2 つの池（または 2 つの DEX）の swap を両方向に試算する。

・Osmosis：チェーンのノードの問い合わせ estimate/single_pool_swap_exact_amount_in（池を 1 つ指定した試算）。
・Solana ：Jupiter の見積もりを、DEX を 1 つに絞り（dexes=）、直接の経路だけ（onlyDirectRoutes）で呼ぶ。Raydium と Orca の両方で両方向。
判定：できる＝同じ組で、両方向の試算が通る池（DEX）が 2 つ以上。試算した数・通らなかった数・試していない数を残す。
読むだけ。出力は data/coverage/nonevm_sim.json。

使い方：python coverage/nonevm_sim.py [osmosis|solana|all] [Solana で試す組の数]
"""
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote

import requests

from common import UA, ev, load, now, save

H = {**UA, "Accept": "application/json"}
LCD = "https://lcd.osmosis.zone"
SOL, USDC, USDT = "So11111111111111111111111111111111111111112", "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v", "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB"
HUB = {SOL: 10_000_000, USDC: 1_000_000, USDT: 1_000_000}       # 試算に入れる量（0.01 SOL・1 USDC・1 USDT）
RAY, ORCA = "Raydium,Raydium CLMM,Raydium CP", "Whirlpool"


def osmo_est(pid, amt, din, dout):
    try:
        r = requests.get(f"{LCD}/osmosis/poolmanager/v1beta1/{pid}/estimate/single_pool_swap_exact_amount_in",
                         params={"token_in": f"{amt}{din}", "token_out_denom": dout}, timeout=20, headers=H)
        j = r.json()
        return int(j.get("token_out_amount") or 0), (None if r.status_code == 200 else str(j.get("message"))[:80])
    except Exception as e:  # noqa: BLE001
        return 0, type(e).__name__


def osmosis():
    pl = requests.get(f"{LCD}/osmosis/poolmanager/v1beta1/all-pools", timeout=180, headers=H).json()["pools"]
    rows = []
    for p in pl:
        if p.get("pool_assets") and len(p["pool_assets"]) == 2:
            a = p["pool_assets"]
            if all(int(x["token"]["amount"]) > 0 for x in a):
                rows.append((p["id"], a[0]["token"]["denom"], a[1]["token"]["denom"], int(a[0]["token"]["amount"]), int(a[1]["token"]["amount"])))
        elif p.get("token0") and int(float(p.get("current_tick_liquidity") or 0)) > 0:
            rows.append((p["id"], p["token0"], p["token1"], None, None))
        elif p.get("pool_liquidity") and len(p["pool_liquidity"]) == 2 and all(int(x["amount"]) > 0 for x in p["pool_liquidity"]):
            a = p["pool_liquidity"]
            rows.append((p["id"], a[0]["denom"], a[1]["denom"], int(a[0]["amount"]), int(a[1]["amount"])))
    g = {}
    for r in rows:
        g.setdefault(tuple(sorted((r[1], r[2]))), []).append(r)
    cands = [(k, v) for k, v in g.items() if len(v) >= 2]

    def one(kv):
        (da, db), pools = kv
        ref = next((p for p in pools if p[3]), None)          # 量の目安は、残高が読める池の 1 万分の 1
        if ref:
            amt = {ref[1]: max(1000, ref[3] // 10000), ref[2]: max(1000, ref[4] // 10000)}
        else:
            amt = {da: 1_000_000, db: 1_000_000}
        okp, errs = [], []
        for p in pools[:6]:
            o1, e1 = osmo_est(p[0], amt[da], da, db)
            o2, e2 = osmo_est(p[0], amt[db], db, da)
            if o1 > 0 and o2 > 0:
                okp.append(p[0])
            else:
                errs.append(e1 or e2 or "0 が返った")
            if len(okp) >= 2:
                break
        return {"pair": [da, db], "pools": [p[0] for p in pools], "ok_pools": okp, "status": "can" if len(okp) >= 2 else "cannot", "error": errs[:1]}
    with ThreadPoolExecutor(6) as ex:
        res = list(ex.map(one, cands))
    return {"at": now(), "pools_with_liquidity": len(rows), "candidates": len(cands), "examined": len(res),
            "can": sum(1 for r in res if r["status"] == "can"), "cannot": sum(1 for r in res if r["status"] == "cannot"),
            "evidence": [ev("onchain_state", f"{LCD}/osmosis/poolmanager/v1beta1/all-pools"),
                         ev("simulation", "ノードの estimate/single_pool_swap_exact_amount_in を池ごとに両方向")],
            "pairs": res}


def jup(inp, out, amt, dexes):
    for _ in range(3):
        try:
            r = requests.get("https://lite-api.jup.ag/swap/v1/quote", params={"inputMint": inp, "outputMint": out, "amount": amt,
                             "onlyDirectRoutes": "true", "dexes": dexes}, timeout=20, headers=H)
            if r.status_code == 429:
                time.sleep(4)
                continue
            j = r.json()
            return int(j.get("outAmount") or 0), (None if j.get("outAmount") else str(j.get("error") or j.get("errorCode") or r.status_code)[:60])
        except Exception as e:  # noqa: BLE001
            err = type(e).__name__
    return 0, "回数制限か接続の失敗"


def solana(limit):
    def ray():
        out = {}
        for page in range(1, 11):
            d = requests.get(f"https://api-v3.raydium.io/pools/info/list?poolType=all&poolSortField=liquidity&sortType=desc&pageSize=1000&page={page}",
                             timeout=40, headers=H).json()["data"]
            for p in d["data"]:
                k = tuple(sorted((p["mintA"]["address"], p["mintB"]["address"])))
                out[k] = max(out.get(k, 0), p.get("tvl") or 0)
            if not d.get("hasNextPage"):
                break
        return out

    def orca():
        out, cur = {}, None
        for _ in range(10):
            j = requests.get("https://api.orca.so/v2/solana/pools?size=1000&sortBy=tvl&sortDirection=desc" + (f"&next={quote(cur)}" if cur else ""),
                             timeout=40, headers=H).json()
            for p in j["data"]:
                k = tuple(sorted((p["tokenMintA"], p["tokenMintB"])))
                out[k] = max(out.get(k, 0), float(p.get("tvlUsdc") or 0))
            cur = ((j.get("meta") or {}).get("cursor") or {}).get("next")
            if not cur:
                break
        return out
    R, O = ray(), orca()
    both = sorted(((min(R[k], O[k]), k) for k in R if k in O and min(R[k], O[k]) > 0), reverse=True)
    hub = [(t, k) for t, k in both if k[0] in HUB or k[1] in HUB]
    res = []
    for tvl, k in hub[:limit]:
        h = k[0] if k[0] in HUB else k[1]
        o = k[1] if h == k[0] else k[0]
        row = {"pair": list(k), "tvl_min_usd": round(tvl), "dex": {}}
        for name, dexes in (("raydium", RAY), ("orca", ORCA)):
            a, e1 = jup(h, o, HUB[h], dexes)
            b, e2 = jup(o, h, a, dexes) if a else (0, e1)
            row["dex"][name] = {"ok": a > 0 and b > 0, "error": e1 or e2}
            time.sleep(1.1)
        row["status"] = "can" if all(d["ok"] for d in row["dex"].values()) else "cannot"
        res.append(row)
    return {"at": now(), "raydium_pairs_read": len(R), "orca_pairs_read": len(O), "candidates_both_dex": len(both), "candidates_with_hub": len(hub),
            "examined": len(res), "can": sum(1 for r in res if r["status"] == "can"), "cannot": sum(1 for r in res if r["status"] == "cannot"),
            "unexamined": len(both) - len(res),
            "note": "Raydium・Orca とも残高の多い順に 1 万件ずつ読んだ中での組。試算は SOL・USDC・USDT が片方の組だけ",
            "evidence": [ev("conn_test", "Raydium・Orca の池の一覧 API"), ev("simulation", "Jupiter の見積もり（dexes で DEX を 1 つに絞り、直接の経路だけ、両方向）")],
            "pairs": res}


def main():
    what = sys.argv[1] if len(sys.argv) > 1 else "all"
    out = load("nonevm_sim.json", {})
    if what in ("osmosis", "all"):
        out["osmosis"] = osmosis()
        save("nonevm_sim.json", out)
        print("osmosis", {k: v for k, v in out["osmosis"].items() if k not in ("pairs", "evidence")}, flush=True)
    if what in ("solana", "all"):
        out["solana"] = solana(int(sys.argv[2]) if len(sys.argv) > 2 else 150)
        save("nonevm_sim.json", out)
        print("solana", {k: v for k, v in out["solana"].items() if k not in ("pairs", "evidence")}, flush=True)


if __name__ == "__main__":
    main()
