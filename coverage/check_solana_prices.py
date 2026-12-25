"""Solana の 2 回目の計算（onchain_formula_r2）を、DEX 自身の API の今の値段と比べる。

計算の両方向の値から出した中値 ÷ DEX の値段。桁の誤り・a と b の取り違えがあれば大きく外れる（計算した時刻との差の値動きは残る）。
使い方：python coverage/check_solana_prices.py [場所ごとの数]
"""
import math
import random
import sys
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor

import requests

from common import load, now, save

URL = {"dlmm": "https://dlmm.datapi.meteora.ag/pools/{}", "damm2": "https://damm-v2.datapi.meteora.ag/pools/{}",
       "damm1": "https://damm-api.meteora.ag/pools?address={}", "orca": "https://api.orca.so/v2/solana/pools/{}",
       "ray_clmm": "https://api-v3.raydium.io/pools/info/ids?ids={}"}


def api_price(venue, pool):
    """(a の mint, b の mint, 1 raw a あたりの raw b)"""
    j = requests.get(URL[venue].format(pool), timeout=15).json()
    if venue in ("dlmm", "damm2"):
        x, y = j["token_x"], j["token_y"]
        p = j.get("current_price") or j.get("price") or j.get("pool_price")
        return x["address"], y["address"], float(p) * 10 ** (y["decimals"] - x["decimals"])
    if venue == "damm1":
        j = j[0] if isinstance(j, list) else j
        return (*j["pool_token_mints"][:2], None if not j else tuple(float(v) for v in j["pool_token_amounts"][:2]))
    if venue == "orca":
        d = j["data"]
        a, b = d["tokenA"], d["tokenB"]
        return a["address"], b["address"], float(d["price"]) * 10 ** (b["decimals"] - a["decimals"])
    d = j["data"][0]
    a, b = d["mintA"], d["mintB"]
    return a["address"], b["address"], float(d["price"]) * 10 ** (b["decimals"] - a["decimals"])


def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 40
    s = load("sim_solana_more.json", {})
    by = defaultdict(list)
    for p in s["pairs"]:
        for q in p["pools"]:
            if q.get("ok") and q.get("method") == "onchain_formula_r2" and q["venue"] in URL and q["q"].get("mint_a") and min(q["q"][k] for k in ("a_in", "b_out", "b_in", "a_out")) >= 1000:
                by[q["venue"]].append(q)
    random.seed(1)
    jobs = [q for v in by.values() for q in random.sample(v, min(n, len(v)))]
    dec = {}

    def one(q):
        try:
            a, b, px = api_price(q["venue"], q["pool"])
            c = q["q"]
            mid = math.sqrt(c["b_out"] / c["a_in"] * c["b_in"] / c["a_out"])
            if isinstance(px, tuple):        # damm1 は残高の比。小数の桁は mint から読む
                for m in (a, b):
                    if m not in dec:
                        r = requests.post("https://api.mainnet-beta.solana.com", json={"jsonrpc": "2.0", "id": 1, "method": "getTokenSupply", "params": [m]}, timeout=15).json()
                        dec[m] = r["result"]["value"]["decimals"]
                px = px[1] / px[0] * 10 ** (dec[b] - dec[a])
            if a != c["mint_a"]:
                px = 1 / px
            return q["venue"], q["pool"], mid / px, None
        except Exception as e:  # noqa: BLE001
            return q["venue"], q["pool"], None, f"{type(e).__name__}: {e}"[:70]
    with ThreadPoolExecutor(6) as ex:
        res = list(ex.map(one, jobs))
    out = {}
    for v in by:
        r = [x for x in res if x[0] == v]
        g = [x[2] for x in r if x[2]]
        out[v] = {"通った池": len(by[v]), "比べた": len(g), "2%以内": sum(abs(x - 1) <= .02 for x in g), "20%以内": sum(abs(x - 1) <= .2 for x in g),
                  "5倍以上のずれ": sum(x > 5 or x < .2 for x in g), "読めない": len(r) - len(g), "例": next((x[3] for x in r if x[3]), None)}
        print(v, out[v], flush=True)
    save("sim_solana_check.json", {"at": now(), "venues": out, "rows": res})


if __name__ == "__main__":
    main()
