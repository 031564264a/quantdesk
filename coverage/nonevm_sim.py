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
            "undetermined": sum(1 for r in res if r["status"] == "undetermined"),
            "unexamined": len(both) - len(res),
            "note": "Raydium・Orca とも残高の多い順に 1 万件ずつ読んだ中での組。試算は SOL・USDC・USDT が片方の組だけ",
            "evidence": [ev("conn_test", "Raydium・Orca の池の一覧 API"), ev("simulation", "Jupiter の見積もり（dexes で DEX を 1 つに絞り、直接の経路だけ、両方向）")],
            "pairs": res}


def near():
    """NEAR の Ref Finance：契約の view（get_pools・get_return）だけで、池の列挙と池ごとの見積もりができる。"""
    from nonevm_scan import near_view
    REF = "v2.ref-finance.near"
    n = near_view(REF, "get_number_of_pools")

    def page(i):
        for _ in range(3):
            try:
                return i, near_view(REF, "get_pools", {"from_index": i, "limit": 100})
            except Exception:  # noqa: BLE001
                time.sleep(2)
        return i, []
    with ThreadPoolExecutor(6) as ex:
        pages = dict(ex.map(page, range(0, n, 100)))
    pools = []
    for i in sorted(pages):
        for j, p in enumerate(pages[i]):
            t, a = p.get("token_account_ids") or [], p.get("amounts") or []
            if len(t) == 2 and len(a) == 2 and int(a[0]) > 10000 and int(a[1]) > 10000:
                pools.append((i + j, t[0], t[1], int(a[0]), int(a[1]), p.get("pool_kind")))
    g = {}
    for p in pools:
        g.setdefault(tuple(sorted((p[1], p[2]))), []).append(p)
    cands = [(k, v) for k, v in g.items() if len(v) >= 2]

    def est(pid, tin, amt, tout):
        try:
            return int(near_view(REF, "get_return", {"pool_id": pid, "token_in": tin, "amount_in": str(amt), "token_out": tout})), None
        except Exception as e:  # noqa: BLE001
            return 0, str(e)[:60]

    def one(kv):
        (ta, tb), ps = kv
        okp, errs = [], []
        for p in sorted(ps, key=lambda x: -x[3] * x[4])[:5]:
            ra, rb = (p[3], p[4]) if p[1] == ta else (p[4], p[3])
            o1, e1 = est(p[0], ta, max(1, ra // 10000), tb)
            o2, e2 = est(p[0], tb, max(1, rb // 10000), ta)
            if o1 > 0 and o2 > 0:
                okp.append(p[0])
            else:
                errs.append(e1 or e2 or "0 が返った")
            if len(okp) >= 2:
                break
        return {"pair": [ta, tb], "pools": [p[0] for p in ps], "ok_pools": okp, "status": "can" if len(okp) >= 2 else "cannot", "error": errs[:1]}
    with ThreadPoolExecutor(6) as ex:
        res = list(ex.map(one, cands))
    return {"at": now(), "pools_total": n, "pools_read": sum(len(v) for v in pages.values()), "pools_with_liquidity": len(pools),
            "candidates": len(cands), "examined": len(res), "can": sum(1 for r in res if r["status"] == "can"),
            "cannot": sum(1 for r in res if r["status"] == "cannot"),
            "evidence": [ev("onchain_state", "NEAR RPC call_function v2.ref-finance.near get_pools"),
                         ev("simulation", "同じ契約の get_return（池を指定した見積もり）を両方向")],
            "pairs": res}


def ton_raw(friendly):
    """TON の番地（EQ… の形）→ 0:hex の形。"""
    import base64
    b = base64.urlsafe_b64decode(friendly + "=" * (-len(friendly) % 4))
    wc = b[1] if b[1] < 128 else b[1] - 256
    return f"{wc}:{b[2:34].hex()}"


def ton_status(a, b, c, d, errs):
    """接続の失敗・読めない応答（例外の名前だけが残る）は「できない」ではなく「判定がつかない」。"""
    if min(a, b, c, d) > 0:
        return "can"
    return "undetermined" if any(e and e.endswith(("Error", "Timeout", "Exception")) for e in errs) else "cannot"


def ton(limit):
    """TON：STON.fi と DeDust の両方に TON との池がある jetton について、両方の DEX の見積もり API で往復を試算する。"""
    TON_ST = "EQAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAM9c"
    st = requests.get("https://api.ston.fi/v1/pools", timeout=120, headers=H).json()["pool_list"]
    dd = requests.get("https://api.dedust.io/v2/pools", timeout=180, headers=H).json()
    S, D = {}, {}
    for p in st:
        a, b = p.get("token0_address"), p.get("token1_address")
        if TON_ST in (a, b) and int(p.get("reserve0") or 0) > 0 and int(p.get("reserve1") or 0) > 0:
            j = b if a == TON_ST else a
            r = int(p["reserve0"] if a == TON_ST else p["reserve1"])
            try:
                k = ton_raw(j)
            except Exception:  # noqa: BLE001
                continue
            if r > S.get(k, (0, None))[0]:
                S[k] = (r, j)
    for p in dd:
        a = p.get("assets") or []
        rs = p.get("reserves") or []
        if len(a) == 2 and len(rs) == 2 and {x.get("type") for x in a} == {"native", "jetton"}:
            i = 0 if a[0]["type"] == "native" else 1
            try:
                k = ton_raw(a[1 - i]["address"])
            except Exception:  # noqa: BLE001
                continue
            if int(rs[i]) > D.get(k, 0) and int(rs[1 - i]) > 0:
                D[k] = int(rs[i])
    both = sorted(((min(S[k][0], D[k]), k) for k in S if k in D), reverse=True)

    def ston(offer, ask, units):
        try:
            j = requests.post("https://api.ston.fi/v1/swap/simulate", params={"offer_address": offer, "ask_address": ask, "units": units,
                              "slippage_tolerance": "0.01"}, timeout=20, headers=H).json()
            if not isinstance(j, dict):
                return 0, str(j)[:60]
            return int(j.get("ask_units") or 0), (None if j.get("ask_units") else str(j)[:60])
        except Exception as e:  # noqa: BLE001
            return 0, type(e).__name__

    def dedust(frm, to, amt):
        try:
            j = requests.post("https://api.dedust.io/v2/routing/plan", json={"from": frm, "to": to, "amount": str(amt)}, timeout=20, headers=H).json()
            direct = [r for r in j if isinstance(r, list) and len(r) == 1]      # 池 1 つだけの経路
            return (int(direct[0][0]["amountOut"]) if direct else 0), (None if direct else "直接の池の経路が返らない")
        except Exception as e:  # noqa: BLE001
            return 0, type(e).__name__
    res = []
    for liq, k in both[:limit]:
        AMT = max(1_000_000, liq // 1000)      # 入れる量＝少ない方の池の TON の残高の 0.1%（最低 0.001 TON）
        js = S[k][1]
        a, e1 = ston(TON_ST, js, AMT)
        b, e2 = ston(js, TON_ST, a) if a else (0, e1)
        c, e3 = dedust("native", "jetton:" + k, AMT)
        d, e4 = dedust("jetton:" + k, "native", c) if c else (0, e3)
        res.append({"jetton": k, "ton_liq_min": liq, "stonfi": {"ok": a > 0 and b > 0, "error": e1 or e2},
                    "dedust": {"ok": c > 0 and d > 0, "error": e3 or e4},
                    "status": ton_status(a, b, c, d, [e1, e2, e3, e4])})
        time.sleep(0.4)
    return {"at": now(), "stonfi_ton_pools": len(S), "dedust_ton_pools": len(D), "candidates_both_dex": len(both), "examined": len(res),
            "can": sum(1 for r in res if r["status"] == "can"), "cannot": sum(1 for r in res if r["status"] == "cannot"),
            "undetermined": sum(1 for r in res if r["status"] == "undetermined"),
            "unexamined": len(both) - len(res), "note": "入れる量は少ない方の池の TON の残高の 0.1%",
            "evidence": [ev("conn_test", "STON.fi・DeDust の池の一覧 API"),
                         ev("simulation", "STON.fi の /v1/swap/simulate と DeDust の /v2/routing/plan（池 1 つの経路）を両方向")],
            "pairs": res}


def main():
    what = sys.argv[1] if len(sys.argv) > 1 else "all"
    out = load("nonevm_sim.json", {})
    if what in ("osmosis", "all"):
        out["osmosis"] = osmosis()
        save("nonevm_sim.json", out)
        print("osmosis", {k: v for k, v in out["osmosis"].items() if k not in ("pairs", "evidence")}, flush=True)
    if what in ("near", "all"):
        out["near"] = near()
        save("nonevm_sim.json", out)
        print("near", {k: v for k, v in out["near"].items() if k not in ("pairs", "evidence")}, flush=True)
    if what in ("ton", "all"):
        out["ton"] = ton(int(sys.argv[2]) if len(sys.argv) > 2 else 100000)
        save("nonevm_sim.json", out)
        print("ton", {k: v for k, v in out["ton"].items() if k not in ("pairs", "evidence")}, flush=True)
    if what in ("solana",):
        out["solana"] = solana(int(sys.argv[2]) if len(sys.argv) > 2 else 150)
        save("nonevm_sim.json", out)
        print("solana", {k: v for k, v in out["solana"].items() if k not in ("pairs", "evidence")}, flush=True)


if __name__ == "__main__":
    main()
