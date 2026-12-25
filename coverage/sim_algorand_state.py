"""Algorand：見積もりの API が答えない組を、公開ノードで読んだ池の残高と定数積の式で判定する（sim_ledgers.json の algorand を更新）。

対象は残高の鍵がノードで読める定数積の池だけ（Tinyman 1.1・2.0、Pact 1.0、Algofi 1.0）。StableSwap・LST・HumbleSwap・止まっている DEX は計算しない。
出る量＝floor(出る側の残高 × 入る量（手数料を引いた分）÷（入る側の残高 ＋ その量））。https://docs.tinyman.org ・ https://docs.pact.fi の定数積。
使い方：python coverage/sim_algorand_state.py
"""
import base64
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor

import requests

from common import ev, load, now, save

NODE = "https://mainnet-api.algonode.cloud"
VG = "https://api.vestigelabs.org"
KEYS = {1: ("s1", "s2"), 2: ("asset_1_reserves", "asset_2_reserves"), 3: ("A", "B"), 5: ("b1", "b2")}
LOCAL = {1, 2}          # 池の口座の local state に残高がある DEX（ほかは app の global state）
S = requests.Session()
S.mount("https://", requests.adapters.HTTPAdapter(pool_maxsize=16))


def get(url, **params):
    for i in range(6):
        try:
            r = S.get(url, params=params, timeout=20)
            if r.status_code == 200:
                return r.json()
            if r.status_code == 404:
                return None
        except requests.RequestException:
            pass
        time.sleep(1 + 3 * i)
    raise RuntimeError("読めない " + url)


def cp_out(rin, rout, amt, fee_ppm):
    a = amt * (1_000_000 - fee_ppm)
    return rout * a // (rin * 1_000_000 + a)


def both_ways(r1, r2, fee_ppm):
    """残高の 0.1%（通らなければ 1%）を入れて、両方向とも 1 単位以上出るか。"""
    for d in (1000, 100):
        o = cp_out(r1, r2, max(1, r1 // d), fee_ppm), cp_out(r2, r1, max(1, r2 // d), fee_ppm)
        if min(o) > 0:
            return True, o
    return False, o


def reserves(p):
    k = KEYS.get(p["protocol_id"])
    if not k:
        return None
    if p["protocol_id"] in LOCAL:
        j = get(f"{NODE}/v2/accounts/{p['address']}/applications/{p['application_id']}")
        st = ((j or {}).get("app-local-state") or {}).get("key-value") or []
    else:
        j = get(f"{NODE}/v2/applications/{p['application_id']}")
        st = ((j or {}).get("params") or {}).get("global-state") or []
    d = {base64.b64decode(s["key"]): s["value"].get("uint") for s in st}
    a, b = d.get(k[0].encode()), d.get(k[1].encode())
    return None if a is None or b is None else (a, b)


def main():
    t0 = time.time()
    out = load("sim_ledgers.json", {})
    al = out["algorand"]
    prev = {tuple(p["pair"]): p for p in al["pairs"]}
    n = get(f"{VG}/pools", network_id=0, limit=1)["count"]
    pools = {}
    with ThreadPoolExecutor(4) as ex:
        for j in ex.map(lambda o: get(f"{VG}/pools", network_id=0, limit=250, offset=o, order_by="id", order_dir="asc"), range(0, n + 250, 250)):
            pools.update({p["id"]: p for p in j["results"]})
    names = {p["id"]: f"{p['name']} {p['version']}" for p in get(f"{VG}/protocols", network_id=0)}
    g = defaultdict(list)
    for p in pools.values():
        if (p.get("asset_1_supply") or 0) > 0 and (p.get("asset_2_supply") or 0) > 0:
            g[tuple(sorted((p["asset_1_id"], p["asset_2_id"])))].append(p)
    cands = {k: v for k, v in g.items() if len(v) >= 2}
    todo = [p for k, v in cands.items() for p in v if p["protocol_id"] in KEYS]      # 前に can の組も読み、式と API の答えを比べる
    print("池", len(pools), "候補", len(cands), "読む池", len(todo), round(time.time() - t0), "秒", flush=True)

    def rd(p):
        try:
            return p["id"], reserves(p), None
        except Exception as e:  # noqa: BLE001
            return p["id"], None, str(e)[:80]
    with ThreadPoolExecutor(12) as ex:
        got = {i: (r, e) for i, r, e in ex.map(rd, todo)}
    pairs, agree = [], Counter()
    for k, v in cands.items():
        rows, unknown = [], 0
        for p in v:
            r, e = got.get(p["id"], (None, "計算の対象でない池の型"))
            if not r:
                unknown += 1
                rows.append({"address": p["address"], "app": p["application_id"], "protocol": names.get(p["protocol_id"]), "ok": None, "error": e or "残高の鍵が無い"})
                continue
            ok, o = both_ways(r[0], r[1], p.get("fee") or 3000) if min(r) > 0 else (False, (0, 0))
            rows.append({"address": p["address"], "app": p["application_id"], "protocol": names.get(p["protocol_id"]), "reserves": r, "ok": ok, "out": o})
        good = sum(1 for r in rows if r["ok"])
        st = "can" if good >= 2 else "undetermined" if good + unknown >= 2 else "cannot"
        old = prev.get(k)
        if old and old["status"] == "can":
            agree[st] += 1
            pairs.append(old)
            continue
        pairs.append({"pair": list(k), "status": st, "method": "onchain_formula", "pools": rows,
                      "reason": {"can": "両方向の計算が通った池が 2 つ以上", "cannot": "計算が通る池が 2 つ無い（片側の残高が小さすぎる）",
                                 "undetermined": "残高を計算できない型の池が混じり、通る池が 2 つそろわない"}[st]})
    c = Counter(p["status"] for p in pairs)
    al.update(at=now(), candidates=len(cands), examined=len(pairs), can=c["can"], cannot=c["cannot"], undetermined=c["undetermined"], unexamined=0,
              unexamined_pairs=[], pairs=pairs, formula_vs_quote={"見積もりで can だった組の、計算での判定": dict(agree)})
    al["evidence"] = al["evidence"] + [ev("onchain_state", NODE + " の池の残高（local state・global state）", {"pools": sum(1 for r, _ in got.values() if r)})]
    save("sim_ledgers.json", out)
    print({k: al[k] for k in ("candidates", "examined", "can", "cannot", "undetermined", "formula_vs_quote")}, "読めない池", sum(1 for r, e in got.values() if e), round(time.time() - t0), "秒")


if __name__ == "__main__":
    main()
