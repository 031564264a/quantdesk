"""Sui と Aptos のアビトラの可否：同じ組（トークン 2 つ）に池が 2 つ以上あるものを候補にして、
池を 1 つ指定した swap の試算を両方向に行う。読むだけ（署名・送信・注文はしない。鍵は使わない）。

試算の道具
・Sui  ：公開の GraphQL（https://graphql.mainnet.sui.io/graphql）の simulateTransaction。署名なしで、池の計算用の関数
          （Cetus・Magma の pool::calculate_swap_result、Bluefin の pool::calculate_swap_results、Momentum・Kriya CLMM の
          trade::compute_swap_result、Turbos の pool_fetcher::compute_swap_result、DeepBook v3 の
          pool::get_quote_quantity_out_input_fee / get_base_quantity_out_input_fee）をチェーンの今の状態で動かす。
          計算用の関数が無い DEX（Aftermath・FlowX v3・Kriya AMM）は、Cetus の集約の見積もり
          （router_v3/find_routes、providers= で DEX を 1 つに絞り、depth=1 で直接の経路だけ）を使う。
・Aptos：鍵の要らないノード（api.mainnet.aptoslabs.com・aptos-rest.publicnode.com・rpc.sentio.xyz/aptos を順に回す）の
          POST /v1/view（署名なしで view 関数を動かす）。Hyperion の pool_v3::get_amount_out、
          ThalaSwap v2 の pool::preview_swap_exact_in_*、ThalaSwap v3 の pool::preview_swap、
          Cellana・Earnium の liquidity_pool::get_amount_out。
          view 関数が無い DEX（ThalaSwap v1・PancakeSwap・LiquidSwap・Sushi）は試算できないので undetermined に入る。

判定：can＝同じ組で、別々の池 2 つ以上が両方向とも正の見積もりを返した。cannot＝試算は動いたが 2 つに届かない。
      undetermined＝試算の道具が無い・接続の失敗などで決められない。unexamined＝時間切れで調べていない。
試す量：その池自身の残高の 0.05%（通らなければ 1% でもう 1 回）。残高の下限は置かない（残高が 0 の池だけ外す）。

使い方：python coverage/sim_sui_aptos.py [sui|aptos|all] [--cache DIR] [--minutes N]
出力：data/coverage/sim_sui_aptos.json
"""
import base64
import hashlib
import json
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from pathlib import Path

import requests

from common import UA, ev, load, now, save

H = {**UA, "Accept": "application/json"}
T0 = time.time()
BP1, BP2 = 5, 100                 # 試す量：残高の 0.05%、通らなければ 1%
MAX_TRY = 10                      # 1 つの組で試す池の数の上限（超えた分は記録する）
MIN_SQ, MAX_SQ = 4295048016 + 1, 79226673515401279992447579055 - 1


def log(*a):
    print(f"[{int(time.time() - T0):4d}s]", *a, flush=True)


_tl = threading.local()


def _session():
    """スレッドごとに接続を使い回す（毎回つなぎ直すと TLS の握手で遅くなり、失敗も増える）。"""
    if not hasattr(_tl, "s"):
        _tl.s = requests.Session()
    return _tl.s


def http(method, url, tries=5, timeout=40, **kw):
    """(status, json or None, エラー文)。429 は待ってやり直す。"""
    last = None
    for i in range(tries):
        try:
            r = _session().request(method, url, timeout=timeout, headers=H, **kw)
            if r.status_code == 429 or r.status_code >= 500:
                last = f"http {r.status_code}"
                time.sleep(3 * (i + 1))
                continue
            try:
                return r.status_code, r.json(), None
            except Exception:  # noqa: BLE001
                return r.status_code, None, f"json ではない（http {r.status_code}）"
        except Exception as e:  # noqa: BLE001
            last = type(e).__name__
            time.sleep(1 + i)
    return 0, None, last or "接続の失敗"


_ADDR = re.compile(r"(?<![0-9a-zA-Z_:])(?:0x)?([0-9a-fA-F]{1,64})(?=::)")


def norm_type(t):
    """型の名前をそろえる：アドレスの先頭の 0 を取り、0x を付け、空白を消す（0x2::sui::SUI と 0x000…02::sui::SUI を同じにする）。"""
    return _ADDR.sub(lambda m: "0x" + (m.group(1).lstrip("0").lower() or "0"), str(t).replace(" ", ""))


def pad_type(t):
    return _ADDR.sub(lambda m: "0x" + m.group(1).lower().rjust(64, "0"), t)


def split_generics(t):
    """'pkg::m::S<A,B<C>,D>' → ['A','B<C>','D']"""
    i = t.find("<")
    if i < 0:
        return []
    body, out, depth, cur = t[i + 1:-1], [], 0, ""
    for ch in body:
        if ch == "<":
            depth += 1
        elif ch == ">":
            depth -= 1
        if ch == "," and depth == 0:
            out.append(cur.strip())
            cur = ""
        else:
            cur += ch
    if cur.strip():
        out.append(cur.strip())
    return out


def to_int(v):
    try:
        return int(v)
    except Exception:  # noqa: BLE001
        return None


def cached(cache, name, fn):
    if cache:
        p = Path(cache) / (name + ".json")
        if p.exists():
            return json.loads(p.read_text(encoding="utf-8"))
    v = fn()
    if cache:
        Path(cache).mkdir(parents=True, exist_ok=True)
        (Path(cache) / (name + ".json")).write_text(json.dumps(v), encoding="utf-8")
    return v


def classify(ok, unknown, fails, untried):
    """組の判定。ok＝両方向が通った池、unknown＝決められなかった池、fails＝試算が通らなかった池。"""
    if len(ok) >= 2:
        return "can", "別々の池 2 つ以上で、両方向の試算が正の量を返した"
    if len(ok) + len(unknown) + untried >= 2:
        why = (unknown[0]["error"] if unknown else f"試す池の上限（{MAX_TRY}）を超えた分が残っている")
        return "undetermined", f"両方向が通った池は {len(ok)} 個。決められない池が {len(unknown) + untried} 個：{why}"
    return "cannot", f"両方向が通った池は {len(ok)} 個だけ：" + (fails[0]["error"] if fails else "")


def orient(r, flipped):
    """結果の向きを組の並び（pair[0]→pair[1] が in_a/out_b）にそろえる。"""
    if flipped and "in_a" in r:
        r["in_a"], r["in_b"], r["out_b"], r["out_a"] = r.get("in_b"), r.get("in_a"), r.get("out_a"), r.get("out_b")
        if isinstance(r.get("size_bp"), list):
            r["size_bp"] = r["size_bp"][::-1]
    return r


def summarize(pairs, n_cand):
    c = {s: sum(1 for p in pairs if p["status"] == s) for s in ("can", "cannot", "undetermined")}
    return {"candidates": n_cand, "examined": len(pairs), **c, "unexamined": n_cand - len(pairs)}


# =====================================================================================================
# Sui
# =====================================================================================================
GQL = "https://graphql.mainnet.sui.io/graphql"
AGG = "https://api-sui.cetus.zone/router_v3/find_routes"
SIMQ = ("query($tx: JSON!){ simulateTransaction(transaction:$tx, checksEnabled:false){ effects{ status executionError{ message } } "
        "outputs{ returnValues{ value{ json } } } } }")
# 池の型（最初に公開されたパッケージ）。型で絞って、チェーン上の池を全部読む。
SUI_TYPES = {
    "turbos": "0x91bfbc386a41afcfd9b2533058d7e915a1d3829089cc268ff4333d54d6339ca1::pool::Pool",
    "bluefin": "0x3492c874c1e3b3e2984e8c41b589e642d4d0a5d6459e5a9cfc2d52fd7c89c267::pool::Pool",
    "momentum": "0x70285592c97965e811e0c6f98dccc3a9c2b4ad854b3594faab9597ada267b860::pool::Pool",
    "magma": "0x4a35d3dfef55ed3631b7158544c6322a23bc434fe4fca1234cb680ce0505f82d::pool::Pool",
    "flowx_v3": "0x25929e7f29e0a30eb4e692952ba1b5b65a3a4d65ab5f2a32e1ba3edcb587f26d::pool::Pool",
    "kriya_clmm": "0xf6c05e2d9301e6e91dc6ab6c3ca918f7d55896e1f1edd64adc0e615cde27ebf1::pool::Pool",
    "kriya_amm": "0xa0eba10b173538c8fecca1dff298e488402cc9ff374f8a12ca7758eebe830b66::spot_dex::Pool",
}
SUI_ORIG = {"cetus": "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb",
            "deepbook": "0x2c8d603bc51326b8c13cef9dd07031a408a48dddb541963357661df5d3204809",
            **{k: v.split("::")[0] for k, v in SUI_TYPES.items()}}
SUI_FIELDS = {"turbos": ("coin_a", "coin_b"), "bluefin": ("coin_a", "coin_b"), "magma": ("coin_a", "coin_b"),
              "momentum": ("reserve_x", "reserve_y"), "flowx_v3": ("reserve_x", "reserve_y"),
              "kriya_clmm": ("reserve_x", "reserve_y"), "kriya_amm": ("token_x", "token_y")}
SUI_AGG = {"aftermath": "AFTERMATH", "flowx_v3": "FLOWXV3", "kriya_amm": "KRIYA"}     # 集約の見積もりで試す DEX
TURBOS_VERSIONED = "0xf1cf0e81048df168ebeb1b8030fad24b3e0b53ae827c25053fff0779c1445b6f"
MAGMA_CONFIG = "0x4c4e1402401f72c7d8533d0ed8d5f8949da363c7a3319ccef261ffe153d32f8a"
SUI_NOT_READ = ["Cetus DLMM", "DipTrade Spot", "SuiDex", "Ferra DLMM/CLMM", "Full Sail", "FlowX V2", "BlueMove DEX", "STEAMM", "Haedal AMM",
                "Interest Protocol", "DeepBook V2"]


def gql(query, variables=None, tries=4):
    st, j, err = http("POST", GQL, tries=tries, json={"query": query, "variables": variables or {}})
    if j is None:
        return None, err
    if j.get("errors") and not j.get("data"):
        return None, str(j["errors"][0].get("message"))[:160]
    return j.get("data"), None


def sui_enum_type(dex, typ, cap_s):
    """型で絞ってチェーン上の池を全部読む（50 件ずつ）。時間の上限を超えたら complete=False。"""
    q = ("query($t:String!,$c:String){ objects(first:50, after:$c, filter:{type:$t}){ pageInfo{hasNextPage endCursor} "
         "nodes{ address asMoveObject{ contents{ type{repr} json } } } } }")
    out, cur, t0, complete, fa, fb = [], None, time.time(), True, *SUI_FIELDS[dex]
    while True:
        if time.time() - t0 > cap_s:
            complete = False
            break
        d, err = gql(q, {"t": typ, "c": cur})
        if d is None:
            log(f"sui {dex}: 列挙の失敗 {err}")
            complete = False
            break
        o = d["objects"]
        for n in o["nodes"]:
            c = ((n.get("asMoveObject") or {}).get("contents")) or {}
            js, g = c.get("json") or {}, split_generics((c.get("type") or {}).get("repr") or "")
            if len(g) < 2:
                continue
            paused = bool(js.get("is_paused") or js.get("is_pause") or js.get("unlocked") is False or js.get("is_swap_enabled") is False)
            out.append({"dex": dex, "id": n["address"], "a": norm_type(g[0]), "b": norm_type(g[1]), "ra": to_int(js.get(fa)), "rb": to_int(js.get(fb)),
                        "x": norm_type(g[2]) if len(g) > 2 else None, "paused": paused})
        if not o["pageInfo"]["hasNextPage"]:
            break
        cur = o["pageInfo"]["endCursor"]
    return {"pools": out, "complete": complete}


def sui_cetus():
    st, j, err = http("GET", "https://api-sui.cetus.zone/v2/sui/stats_pools?limit=1&offset=0&order_by=-tvl&display_all_pools=true")
    total = j["data"]["total"]

    def page(off):
        st, j, err = http("GET", f"https://api-sui.cetus.zone/v2/sui/stats_pools?limit=100&offset={off}&order_by=-tvl&display_all_pools=true", tries=5)
        rows = []
        for p in ((j or {}).get("data") or {}).get("lp_list") or []:
            try:
                ca, cb = p.get("coin_a") or {}, p.get("coin_b") or {}
                ra = int(Decimal(str(ca.get("balance") or 0)) * 10 ** int(ca.get("decimals") or 0))
                rb = int(Decimal(str(cb.get("balance") or 0)) * 10 ** int(cb.get("decimals") or 0))
                rows.append({"dex": "cetus", "id": p["address"], "a": norm_type(p["coin_a_address"]), "b": norm_type(p["coin_b_address"]), "ra": ra, "rb": rb,
                             "tvl": float(p.get("pure_tvl_in_usd") or 0), "paused": bool(p.get("is_closed"))})
            except Exception:  # noqa: BLE001
                continue
        return rows, (j is None)
    offs = list(range(0, total, 100))
    with ThreadPoolExecutor(5) as ex:
        res = list(ex.map(page, offs))
    for i, off in enumerate(offs):              # 読めなかった・足りなかったページは、あとで 1 つずつ読み直す
        if res[i][1] or (len(res[i][0]) < 100 and off + 100 < total):
            again = page(off)
            if len(again[0]) >= len(res[i][0]):
                res[i] = again
    seen, out = set(), []
    for rows, _ in res:
        for r in rows:
            if r["id"] not in seen:
                seen.add(r["id"])
                out.append(r)
    return {"pools": out, "complete": not any(bad for _, bad in res), "total_reported": total}


def sui_api_lists():
    out = {}
    st, j, err = http("POST", "https://aftermath.finance/api/pools", json={}, timeout=90)
    af = []
    for p in j or []:
        coins = [(norm_type(k), to_int(str(v.get("balance", "0")).rstrip("n"))) for k, v in (p.get("coins") or {}).items()]
        for i in range(len(coins)):
            for k in range(i + 1, len(coins)):
                af.append({"dex": "aftermath", "id": p.get("objectId"), "a": coins[i][0], "b": coins[k][0], "ra": coins[i][1], "rb": coins[k][1]})
    out["aftermath"] = {"pools": af, "complete": j is not None, "objects": len(j or [])}
    st, j, err = http("GET", "https://deepbook-indexer.mainnet.mystenlabs.com/get_pools")
    out["deepbook"] = {"pools": [{"dex": "deepbook", "id": p["pool_id"], "a": norm_type(p["base_asset_id"]), "b": norm_type(p["quote_asset_id"]), "ra": None, "rb": None,
                                  "lot": int(p.get("lot_size") or 1), "min": int(p.get("min_size") or 1)} for p in j or []], "complete": j is not None}
    # USD の残高（並べる順にだけ使う）
    tvl = {}
    st, j, err = http("GET", "https://swap.api.sui-prod.bluefin.io/api/v1/pools/info")
    for p in j or []:
        tvl[p.get("address")] = float(p.get("tvl") or 0)
    out["_bluefin_api"] = len(j or [])
    st, j, err = http("GET", "https://api.mmt.finance/pools/v3")
    for p in (j or {}).get("data") or []:
        tvl[p.get("poolId")] = float(p.get("tvl") or 0)
    out["_momentum_api"] = len((j or {}).get("data") or [])
    n, page = 0, 1
    while page <= 20:
        st, j, err = http("GET", f"https://api.turbos.finance/pools?page={page}&pageSize=100")
        rows = (j or {}).get("result") or []
        for p in rows:
            tvl[p.get("pool_id")] = float(p.get("liquidity_usd") or 0)
        n += len(rows)
        if len(rows) < 100:
            break
        page += 1
    out["_turbos_api"] = n
    out["_tvl"] = tvl
    return out


def sui_latest_packages():
    out = {}
    for dex, orig in SUI_ORIG.items():
        d, err = gql("query($a:SuiAddress!){ packageVersions(address:$a,last:1){ nodes{ address version } } }", {"a": orig})
        nodes = ((d or {}).get("packageVersions") or {}).get("nodes") or []
        out[dex] = nodes[0]["address"] if nodes else orig
    return out


def _pure(kind, v):
    if kind == "bool":
        b = b"\x01" if v else b"\x00"
    elif kind == "u64":
        b = int(v).to_bytes(8, "little")
    else:
        b = int(v).to_bytes(16, "little")
    return {"pure": base64.b64encode(b).decode()}


def sui_cmd(pkgs, p, a2b, amt):
    """池の計算用の関数を呼ぶ 1 命令。返り値：(package, module, function, 型引数, 引数)。引数の文字列はオブジェクトの ID。"""
    d, pid = p["dex"], p["id"]
    lim = MIN_SQ if a2b else MAX_SQ
    amt = min(int(amt), 2 ** 64 - 1)
    if d == "cetus":
        return pkgs[d], "pool", "calculate_swap_result", [p["a"], p["b"]], [pid, ("bool", a2b), ("bool", True), ("u64", amt)]
    if d == "magma":
        return pkgs[d], "pool", "calculate_swap_result", [p["a"], p["b"]], [MAGMA_CONFIG, pid, ("bool", a2b), ("bool", True), ("u64", amt)]
    if d == "bluefin":
        return pkgs[d], "pool", "calculate_swap_results", [p["a"], p["b"]], [pid, ("bool", a2b), ("bool", True), ("u64", amt), ("u128", lim)]
    if d in ("momentum", "kriya_clmm"):
        return pkgs[d], "trade", "compute_swap_result", [p["a"], p["b"]], [pid, ("bool", a2b), ("bool", True), ("u128", lim), ("u64", amt)]
    if d == "turbos":
        return pkgs[d], "pool_fetcher", "compute_swap_result", [p["a"], p["b"], p["x"]], [pid, ("bool", a2b), ("u128", amt), ("bool", True), ("u128", lim), "0x6",
                                                                                           TURBOS_VERSIONED]
    if d == "deepbook":
        fn = "get_quote_quantity_out_input_fee" if a2b else "get_base_quantity_out_input_fee"
        return pkgs[d], "pool", fn, [p["a"], p["b"]], [pid, ("u64", amt), "0x6"]
    return None


def sui_sim(cmds):
    """命令の列を 1 つの取引として試算する。返り値：(命令ごとの返り値の列 or None, 種類, エラー文)。種類：ok / abort / unknown。"""
    inputs, commands, seen = [], [], {}
    for pkg, mod, fn, targs, args in cmds:
        idx = []
        for a in args:
            if isinstance(a, str):
                if a not in seen:
                    inputs.append({"objectId": a})
                    seen[a] = len(inputs) - 1
                idx.append(seen[a])
            else:
                inputs.append(_pure(*a))
                idx.append(len(inputs) - 1)
        commands.append({"moveCall": {"package": pkg, "module": mod, "function": fn, "typeArguments": targs,
                                      "arguments": [{"kind": "INPUT", "input": i} for i in idx]}})
    tx = {"sender": "0x" + "0" * 64, "kind": {"programmableTransaction": {"inputs": inputs, "commands": commands}}}
    d, err = gql(SIMQ, {"tx": tx}, tries=3)
    if d is None:
        # 引数の解決の失敗（関数が無い・オブジェクトが無い）も接続の失敗も、ここでは「決められない」
        return None, "unknown", err
    s = d.get("simulateTransaction") or {}
    eff = s.get("effects") or {}
    if eff.get("status") != "SUCCESS":
        return None, "abort", str((eff.get("executionError") or {}).get("message"))[:160]
    return [[(v.get("value") or {}).get("json") for v in (o.get("returnValues") or [])] for o in (s.get("outputs") or [])], "ok", None


def sui_out(p, a2b, rv):
    try:
        if p["dex"] == "deepbook":
            return int(rv[1] if a2b else rv[0])
        j = rv[0]
        for k in ("amount_out", "amount_calculated"):
            if k in j:
                return int(j[k])
    except Exception:  # noqa: BLE001
        pass
    return None


def trial_amounts(p, ref, bp):
    """試す量：池自身の残高の bp/10000。残高が読めない池（DeepBook）は、同じ組のほかの池の残高を目安にする。"""
    out = []
    for own, key in ((p.get("ra"), "a"), (p.get("rb"), "b")):
        base = own if own else ref.get(p[key])
        amt = max(1, base * bp // 10000) if base else 1000
        out.append(amt)
    if p["dex"] == "deepbook":
        lot, mn = p.get("lot", 1), p.get("min", 1)
        out[0] = max(mn, out[0] // lot * lot)
    return out


def sui_try_pool(pkgs, p, ref):
    """1 つの池を両方向に試算する。返り値：{status: ok/fail/unknown, …}
    まず両方向を 1 つの取引にまとめて 0.05% で試し、通らなかった方向だけ 1% でもう 1 回（まとめて取り消されたら 1 方向ずつ）。"""
    res = {"dex": p["dex"], "id": p["id"], "method": "graphql_simulate"}
    outs, amts, bps, errs, unknown = [None, None], [None, None], [None, None], [], False
    dirs = (True, False)
    for bp in (BP1, BP2):
        need = [i for i in (0, 1) if not outs[i]]
        if not need:
            break
        a = trial_amounts(p, ref, bp)
        need = [i for i in need if amts[i] != a[i]]           # 同じ量（残高がごく小さい池）はやり直さない
        if not need:
            break
        rv, kind, err = sui_sim([sui_cmd(pkgs, p, dirs[i], a[i]) for i in need])
        if kind == "ok":
            for n, i in enumerate(need):
                outs[i], amts[i], bps[i] = sui_out(p, dirs[i], rv[n]), a[i], bp
            continue
        if len(need) == 1:
            amts[need[0]], bps[need[0]] = a[need[0]], bp
            unknown = unknown or kind == "unknown"
            errs.append(err)
            continue
        for i in need:                                        # まとめて通らないときは、どちらの方向が通らないのかを分けて見る
            rv1, k1, e1 = sui_sim([sui_cmd(pkgs, p, dirs[i], a[i])])
            amts[i], bps[i] = a[i], bp
            if k1 == "ok":
                outs[i] = sui_out(p, dirs[i], rv1[0])
            else:
                unknown = unknown or k1 == "unknown"
                errs.append(e1)
    res.update({"in_a": amts[0], "out_b": outs[0], "in_b": amts[1], "out_a": outs[1], "size_bp": bps})
    if outs[0] and outs[1]:
        res["status"] = "ok"
    elif unknown:
        res["status"], res["error"] = "unknown", "試算の呼び出しが通らない：" + str(errs[0])
    else:
        res["status"], res["error"] = "fail", ("取り消し：" + str(errs[-1]) if errs else "見積もりが 0")
    return res


def sui_try_agg(dex, pools, ta, tb, ref):
    """集約の見積もり（DEX を 1 つに絞る・直接の経路だけ）を両方向。返ってきた池の ID を記録する。"""
    p0 = pools[0]
    res = {"dex": dex, "id": None, "method": "cetus_aggregator_single_provider"}
    outs, ids, amts, err = [None, None], [None, None], [None, None], None
    for i, (frm, to) in enumerate(((ta, tb), (tb, ta))):
        own = max([(q["ra"] if q["a"] == frm else q["rb"]) or 0 for q in pools] + [0]) or ref.get(frm) or 0
        for bp in (BP1, BP2):
            amt = max(1, own * bp // 10000) if own else 1000
            st, j, e = http("GET", AGG, tries=3, params={"from": pad_type(frm), "target": pad_type(to), "amount": str(amt), "by_amount_in": "true",
                                                         "depth": "1", "providers": SUI_AGG[dex], "v": "1001500"})
            amts[i] = amt
            d = (j or {}).get("data") or {}
            if j and j.get("code") == 200 and int(d.get("amount_out") or 0) > 0:
                outs[i] = int(d["amount_out"])
                ids[i] = [x.get("id") for x in d.get("paths") or []]
                break
            err = e or str((j or {}).get("msg"))[:100]
    res.update({"in_a": amts[0], "out_b": outs[0], "in_b": amts[1], "out_a": outs[1], "pool_ids": ids})
    if outs[0] and outs[1] and ids[0] and ids[1] and set(ids[0]) & set(ids[1]):
        res["status"], res["id"] = "ok", sorted(set(ids[0]) & set(ids[1]))[0]
    else:
        # 集約は小さい池・値がずれた池を扱わないことがある（"vol too small"・"quote deviation error"）ので、できないとは言わない
        res["status"], res["error"] = "unknown", "集約の見積もりが両方向では返らない：" + str(err)
    return res


def run_sui(cache, deadline):
    log("sui: 池を読む")
    box = {}

    def job(name, fn):
        box[name] = cached(cache, "sui_" + name, fn)
    enum_cap = max(60, min(600, (deadline - time.time()) * 0.33))
    ths = [threading.Thread(target=job, args=("cetus", sui_cetus)), threading.Thread(target=job, args=("apis", sui_api_lists))]
    ths += [threading.Thread(target=job, args=(d, lambda d=d, t=t: sui_enum_type(d, t, enum_cap))) for d, t in SUI_TYPES.items()]
    for t in ths:
        t.start()
    for t in ths:
        t.join()
    apis = box.pop("apis")
    tvl = apis.pop("_tvl")
    api_counts = {k[1:]: apis.pop(k) for k in list(apis) if k.startswith("_")}
    box.update(apis)
    pkgs = sui_latest_packages()

    pools, read = [], {}
    for dex, v in box.items():
        n_liq = 0
        for p in v["pools"]:
            if p.get("tvl") is None:
                p["tvl"] = tvl.get(p["id"])
            p["liq"] = (not p.get("paused")) and (dex == "deepbook" or (p.get("ra") or 0) > 0 or (p.get("rb") or 0) > 0)
            if p["liq"] and p["a"] != p["b"]:
                n_liq += 1
                pools.append(p)
        read[dex] = {"read": len(v["pools"]), "with_liquidity": n_liq, "complete": v.get("complete"),
                     "source": ("API" if dex in ("cetus", "aftermath", "deepbook") else "チェーン（GraphQL の objects を型で絞る）")}
        if v.get("total_reported"):
            read[dex]["total_reported"] = v["total_reported"]
        log(f"sui {dex}: 読んだ {len(v['pools'])}・残高あり {n_liq}・全部読めた {v.get('complete')}")
    groups = {}
    for p in pools:
        groups.setdefault(tuple(sorted((p["a"], p["b"]))), []).append(p)
    cands = [(k, v) for k, v in groups.items() if len({(q["dex"], q["id"]) for q in v}) >= 2]
    # 残高の大きい順（USD の残高が分かる池の合計。分からない池は 0 と数える）
    cands.sort(key=lambda kv: -sum(q.get("tvl") or 0 for q in kv[1]))
    log(f"sui: 残高のある池 {len(pools)}・候補の組 {len(cands)}")

    def one(kv):
        if time.time() > deadline:
            return None
        (ta, tb), ps = kv
        ref = {ta: max([(q["ra"] if q["a"] == ta else q["rb"]) or 0 for q in ps]), tb: max([(q["ra"] if q["a"] == tb else q["rb"]) or 0 for q in ps])}
        ps = sorted(ps, key=lambda q: (-(q.get("tvl") or 0), -((q.get("ra") or 0) > 0 and (q.get("rb") or 0) > 0)))
        ok, fails, unknown, tried = [], [], [], 0
        direct = [q for q in ps if q["dex"] not in SUI_AGG]
        for q in direct[:MAX_TRY]:
            r = orient(sui_try_pool(pkgs, q, ref), q["a"] != ta)
            tried += 1
            (ok if r["status"] == "ok" else unknown if r["status"] == "unknown" else fails).append(r)
            if len(ok) >= 2:
                break
        untried = max(0, len(direct) - tried) if len(ok) < 2 else 0
        if len(ok) < 2:
            for dex in SUI_AGG:
                qs = [q for q in ps if q["dex"] == dex]
                if not qs:
                    continue
                r = sui_try_agg(dex, qs, ta, tb, ref)
                if r["status"] == "ok" and r["id"] in {o["id"] for o in ok}:
                    continue
                (ok if r["status"] == "ok" else unknown).append(r)
                if len(ok) >= 2:
                    break
        status, reason = classify(ok, unknown, fails, untried)
        dexes = sorted({q["dex"] for q in ps})
        return {"pair": [ta, tb], "n_pools": len(ps), "dexes": dexes, "pools": [{"dex": q["dex"], "id": q["id"]} for q in ps[:8]],
                "tvl_usd_known": round(sum(q.get("tvl") or 0 for q in ps), 2), "status": status, "reason": reason,
                "ok": ok, "not_ok": (fails + unknown)[:4], "pools_not_tried": untried}
    with ThreadPoolExecutor(12) as ex:
        res = []
        for i, r in enumerate(ex.map(one, cands)):
            if r is not None:
                res.append(r)
            if i % 500 == 499:
                log(f"sui: {i + 1}/{len(cands)} 組・can {sum(1 for x in res if x['status'] == 'can')}")
    s = summarize(res, len(cands))
    by_dex = {}
    for r in res:
        if r["status"] == "can":
            k = "+".join(sorted({o["dex"] for o in r["ok"]}))
            by_dex[k] = by_dex.get(k, 0) + 1
    log("sui:", s)
    return {"at": now(), "pools_read": read, "pools_read_total": sum(v["read"] for v in read.values()), "pools_with_liquidity": len(pools),
            "api_list_sizes": api_counts, **s, "can_by_dex": by_dex, "packages_used": pkgs,
            "trial_size": f"池自身の残高の {BP1 / 100}%（通らなければ {BP2 / 100}%）。1 つの組で試す池は残高の大きい順に {MAX_TRY} 個まで",
            "order": "USD の残高が分かる池（Cetus・Bluefin・Momentum・Turbos の API）の合計の大きい順",
            "not_read": SUI_NOT_READ,
            "evidence": [ev("conn_test", "https://api-sui.cetus.zone/v2/sui/stats_pools（Cetus の池の一覧）"),
                         ev("conn_test", "POST https://aftermath.finance/api/pools・https://deepbook-indexer.mainnet.mystenlabs.com/get_pools"),
                         ev("onchain_state", GQL + " の objects(filter:{type}) で Turbos・Bluefin・Momentum・Magma・FlowX v3・Kriya の池を型から全部読む"),
                         ev("simulation", GQL + " の simulateTransaction（署名なし）で、池の計算用の関数を両方向に動かす",
                            "cetus/magma: pool::calculate_swap_result、bluefin: pool::calculate_swap_results、momentum/kriya_clmm: trade::compute_swap_result、"
                            "turbos: pool_fetcher::compute_swap_result、deepbook: pool::get_quote_quantity_out_input_fee / get_base_quantity_out_input_fee"),
                         ev("simulation", AGG + "?providers=<DEX 1 つ>&depth=1（Aftermath・FlowX v3・Kriya AMM。返らないときは undetermined）")],
            "pairs": res}


# =====================================================================================================
# Aptos
# =====================================================================================================
APT_NODES = ["https://api.mainnet.aptoslabs.com/v1", "https://aptos-rest.publicnode.com/v1", "https://rpc.sentio.xyz/aptos/v1"]   # 鍵の要らない公開のノード
A_HYP = "0x8b4a2c4bb53857c718a04c020b98f8c2e1f99a68b0f57389a8bf5434cd22e05c"
A_CEL = "0x4bf51972879e3b95c4781a5cdcb9e1ee24ef483e7d22f2d903626f126df62bd1"
A_TH2 = "0x007730cd28ee1cdc9e999336cbc430f99e7c44397c0aa77516f6f23a78559bb5"
A_TH3 = "0x075b4890de3e312d9425408c43d9a9752b64ab3562a30e89a55bdc568c645920"
A_TH3_LENS = "0xee8c71b117851371fb180928cd73e4f111b04b0efbebb0054b9b29c8d5fec96c"
A_EARN = "0x12169b6e1bf75ab1a2b2d987d20f8dd4c191e5dbc2066cb7e9af40b1fa7fb659"
A_RES = {"pancakeswap": ("0xc7efb4076dbe143cbcd98cfaaa929ecfc8f299203dfff63b95ccb6bfe19850fa", "::swap::TokenPairReserve<"),
         "sushi": ("0x31a6675cbe84365bf2b0cbce617ece6c47023ef70826533bde5203d32171dc3c", "::swap::TokenPairReserve<"),
         "liquidswap_v0": ("0x05a97986a9d031c4567e15b797be516910cfcb4156312482efc6a19c0a30c948", "::liquidity_pool::LiquidityPool<"),
         "liquidswap_v05": ("0x61d2c22a6cb7831bee0f48363b0eec92369357aece0d1142062f7d5d85c7bef8", "::liquidity_pool::LiquidityPool<")}
A_NOSIM = {"thala_v1", "pancakeswap", "sushi", "liquidswap_v0", "liquidswap_v05"}
APT_NOT_READ = ["Emojicoin.fun", "AUX Exchange", "Econia", "Tapp Exchange", "Kaliber", "BlueMove DEX", "Cetus（Aptos）", "Panora（集約。鍵が要る）"]
EARN_CAP = 300
_apt = {"blocked": {}, "i": 0, "lock": threading.Lock(), "calls": {}, "limited": {}}


def apt_req(method, path, timeout=40, **kw):
    """公開のノードを順に使う。429（回数制限）が出たノードは 40 秒休ませて次へ回す。返り値：requests の応答 or None。"""
    for _ in range(12):
        with _apt["lock"]:
            t, node = time.time(), None
            for k in range(len(APT_NODES)):
                c = APT_NODES[(_apt["i"] + k) % len(APT_NODES)]
                if _apt["blocked"].get(c, 0) <= t:
                    node = c
                    _apt["i"] = (_apt["i"] + k + 1) % len(APT_NODES)
                    break
            wait = 0 if node else max(1, min(_apt["blocked"].values()) - t)
            if node:
                _apt["calls"][node] = _apt["calls"].get(node, 0) + 1
        if not node:
            time.sleep(min(wait, 20))
            continue
        try:
            r = _session().request(method, node + path, timeout=timeout, headers=H, **kw)
        except Exception:  # noqa: BLE001
            with _apt["lock"]:
                _apt["blocked"][node] = time.time() + 5
            continue
        if r.status_code == 429 or r.status_code >= 500 or r.status_code in (401, 403):
            with _apt["lock"]:
                _apt["blocked"][node] = time.time() + (40 if r.status_code == 429 else 10)
                _apt["limited"][node] = _apt["limited"].get(node, 0) + 1
            continue
        return r
    return None


def aview(fn, targs, args):
    """(返り値 or None, 種類, エラー文)。種類：ok / abort（view が取り消された）/ unknown（接続の失敗・回数制限）。"""
    r = apt_req("POST", "/view", json={"function": fn, "type_arguments": targs, "arguments": args})
    if r is None:
        return None, "unknown", "どのノードも答えない（回数制限か接続の失敗）"
    try:
        j = r.json()
    except Exception:  # noqa: BLE001
        return None, "unknown", f"json ではない（http {r.status_code}）"
    if r.status_code == 200 and isinstance(j, list):
        return j, "ok", None
    if r.status_code == 400 and isinstance(j, dict):
        return None, "abort", str(j.get("message"))[:160]
    return None, "unknown", f"http {r.status_code}"


def fa_addr(a):
    return "0x" + str(a).lower().replace("0x", "").lstrip("0").rjust(1, "0")


def apt_canon(s):
    """トークンの名前をそろえる：coin の型は、対になる FA のアドレスに計算で直す
    （0x1::coin::paired_metadata と同じ決まり：sha3_256(0xa の 32 バイト ‖ 型の名前 ‖ 0xFE)。APT だけは 0xa）。"""
    s = str(s)
    if "::" not in s:
        return fa_addr(s)
    t = norm_type(s)
    if t == "0x1::aptos_coin::AptosCoin":
        return "0xa"
    return fa_addr(hashlib.sha3_256(bytes.fromhex("a".rjust(64, "0")) + t.replace(",", ", ").encode() + b"\xfe").hexdigest())


def apt_enumerate():
    out = {}
    # Hyperion：全部の池と残高
    hyp, off, complete = [], 0, True
    while True:
        j, k, err = aview(A_HYP + "::pool_v3::all_pools_with_info", [], [str(off), "100"])
        if k != "ok":
            complete = False
            break
        for p in j[0]:
            hyp.append({"dex": "hyperion", "id": fa_addr(p["pool"]["inner"]), "sa": fa_addr(p["token_a"]["inner"]), "sb": fa_addr(p["token_b"]["inner"]),
                        "ra": to_int(p["token_a_reserve"]), "rb": to_int(p["token_b_reserve"])})
        off += 100
        if off >= int(j[1]["total"]):
            break
    out["hyperion"] = {"pools": hyp, "complete": complete}
    log(f"aptos hyperion: {len(hyp)}")
    # ThalaSwap：API（v1・v2・v3 の一覧。残高は小数なので、ある・なしだけ使う。生の残高は試算の前にチェーンから読む）
    st, tj, err = http("GET", "https://app.thala.fi/api/liquidity-pools", timeout=90)
    tl = (tj or {}).get("data") or []
    v1, v2api = [], {}
    for p in tl:
        m = p["metadata"]
        cs, bal = list(m.get("coinAddresses") or []), list(p.get("balances") or [])
        bal += [0] * (len(cs) - len(bal))
        if m.get("version") == 1:
            for i in range(len(cs)):
                for k in range(i + 1, len(cs)):
                    v1.append({"dex": "thala_v1", "id": norm_type(m["type"])[:300], "sa": norm_type(cs[i]), "sb": norm_type(cs[k]), "ra": None, "rb": None,
                               "liq": (bal[i] or 0) > 0 or (bal[k] or 0) > 0})
        elif m.get("version") == 2:
            v2api[fa_addr(m["lptAddress"])] = (cs, bal, m.get("poolType"))
    out["thala_v1"] = {"pools": v1, "complete": tj is not None, "objects": sum(1 for p in tl if p["metadata"].get("version") == 1)}
    # ThalaSwap v2：チェーンの一覧。API に載っている池は API のトークンを使い、載っていない池はチェーンから読む
    j, k, err = aview(A_TH2 + "::pool::pools", [], [])
    ids = [fa_addr(x["inner"]) for x in (j[0] if k == "ok" else [])] or list(v2api)
    v2, bad = [], 0
    for pid in ids:
        if pid in v2api:
            cs, bal, kind = v2api[pid]
            for i in range(len(cs)):
                for m in range(i + 1, len(cs)):
                    v2.append({"dex": "thala_v2", "id": pid, "sa": fa_addr(cs[i]), "sb": fa_addr(cs[m]), "ra": None, "rb": None, "kind": kind,
                               "liq": (bal[i] or 0) > 0 or (bal[m] or 0) > 0, "lazy": True})
        else:
            a, k1, _ = aview(A_TH2 + "::pool::pool_assets_metadata", [], [pid])
            if k1 != "ok":
                bad += 1
                continue
            toks = [fa_addr(x["inner"]) for x in a[0]]
            for i in range(len(toks)):
                for m in range(i + 1, len(toks)):
                    v2.append({"dex": "thala_v2", "id": pid, "sa": toks[i], "sb": toks[m], "ra": None, "rb": None, "kind": None, "liq": None, "lazy": True})
    out["thala_v2"] = {"pools": v2, "complete": k == "ok" and bad == 0, "objects": len(ids), "in_api": len(v2api)}
    log(f"aptos thala_v2: {len(ids)}")
    # ThalaSwap v3（集中流動性）：チェーンの一覧と lens
    j, k, err = aview(A_TH3_LENS + "::lens::get_pool_count", [], [])
    n3, v3, off = (to_int(j[0]) if k == "ok" else None), [], 0
    while n3 and off < n3:
        jj, kk, _ = aview(A_TH3_LENS + "::lens::get_pools_paginated", [], [str(off), "50"])
        rows = jj[0] if kk == "ok" else []
        for p in rows:
            v3.append({"dex": "thala_v3", "id": fa_addr(p["pool"]["inner"]), "sa": fa_addr(p["metadata_0"]["inner"]), "sb": fa_addr(p["metadata_1"]["inner"]),
                       "ra": to_int(p["balance_0"]), "rb": to_int(p["balance_1"]), "sqrt": to_int(p["sqrt_price"])})
        if not rows:
            break
        off += 50
    out["thala_v3"] = {"pools": v3, "complete": n3 is not None and len(v3) == n3}
    # Cellana：一覧 → 池ごとに元のトークンの名前（包んだトークンと残高は、試算の前に読む）
    j, k, err = aview(A_CEL + "::liquidity_pool::all_pool_addresses", [], [])
    idc = [fa_addr(x["inner"]) for x in (j[0] if k == "ok" else [])]

    def cel(pid):
        s, k2, _ = aview(A_CEL + "::liquidity_pool::supported_token_strings", [], [pid])
        if k2 != "ok" or len(s[0]) != 2:
            return None
        return {"dex": "cellana", "id": pid, "oa": s[0][0], "ob": s[0][1], "sa": None, "sb": None, "ra": None, "rb": None, "liq": None, "lazy": True}
    with ThreadPoolExecutor(3) as ex:
        rc = list(ex.map(cel, idc))
    out["cellana"] = {"pools": [r for r in rc if r], "complete": k == "ok" and all(rc), "objects": len(idc)}
    log(f"aptos cellana: {len(idc)}")
    # Earnium（Cellana と同じ形）
    j, k, err = aview(A_EARN + "::liquidity_pool::pools", [], [])
    ide = [fa_addr(x["inner"]) for x in (j[0] if k == "ok" else [])]
    orig, olock = {}, threading.Lock()

    def earn(pid):
        m, k1, _ = aview(A_EARN + "::liquidity_pool::pool_metadata", [], [pid])
        if k1 != "ok":
            return None
        row = {"dex": "earnium", "id": pid, "sa": fa_addr(m[0]["inner"]), "sb": fa_addr(m[1]["inner"]), "ra": to_int(m[2]), "rb": to_int(m[3])}
        for key, src in (("oa", "sa"), ("ob", "sb")):
            with olock:
                known = row[src] in orig
            if not known:
                o, ko, _ = aview(A_EARN + "::coin_wrapper::get_original", [], [row[src]])
                with olock:
                    orig[row[src]] = o[0] if ko == "ok" else row[src]      # 包んでいないトークンは取り消されるので、そのまま使う
            row[key] = orig[row[src]]
        return row
    with ThreadPoolExecutor(3) as ex:
        re_ = list(ex.map(earn, ide[:EARN_CAP]))
    out["earnium"] = {"pools": [r for r in re_ if r], "complete": k == "ok" and all(re_) and len(ide) <= EARN_CAP, "objects": len(ide)}
    log(f"aptos earnium: {len(ide)}")
    # view 関数が無い DEX：口座のリソースから池と残高を読む（試算はできない）
    for dex, (acct, marker) in A_RES.items():
        rows, cur, complete = [], None, True
        for _ in range(40):
            r = apt_req("GET", f"/accounts/{acct}/resources", timeout=120, params={"limit": 9999, **({"start": cur} if cur else {})})
            try:
                js = r.json()
                if r.status_code != 200 or not isinstance(js, list):
                    raise RuntimeError("http")
            except Exception:  # noqa: BLE001
                log(f"aptos {dex}: リソースの読みの失敗")
                complete = False
                break
            for x in js:
                if marker in x["type"]:
                    g, d = split_generics(x["type"]), x.get("data") or {}
                    if len(g) < 2:
                        continue
                    ra = to_int(d.get("reserve_x")) if "reserve_x" in d else to_int((d.get("coin_x_reserve") or {}).get("value"))
                    rb = to_int(d.get("reserve_y")) if "reserve_y" in d else to_int((d.get("coin_y_reserve") or {}).get("value"))
                    rows.append({"dex": dex, "id": norm_type(x["type"])[:300], "sa": norm_type(g[0]), "sb": norm_type(g[1]), "ra": ra, "rb": rb})
            cur = r.headers.get("x-aptos-cursor")
            if not cur:
                break
        out[dex] = {"pools": rows, "complete": complete}
        log(f"aptos {dex}: {len(rows)}")
    return out


def apt_prepare(p):
    """試算の前に、まだ読んでいない生の残高（と Cellana の包んだトークン）をチェーンから読む。返り値：エラー文 or None。"""
    if not p.get("lazy") or p.get("ready"):
        return None
    if p["dex"] == "thala_v2":
        a, k1, e1 = aview(A_TH2 + "::pool::pool_assets_metadata", [], [p["id"]])
        b, k2, e2 = aview(A_TH2 + "::pool::pool_balances", [], [p["id"]])
        if k1 != "ok" or k2 != "ok":
            return e1 or e2
        bal = {fa_addr(x["inner"]): to_int(v) for x, v in zip(a[0], b[0])}
        p["ra"], p["rb"] = bal.get(p["sa"]), bal.get(p["sb"])
        if not p.get("kind"):
            for name, fn in (("Weighted", "pool_is_weighted"), ("Metastable", "pool_is_metastable"), ("Stable", "pool_is_stable")):
                r, kk, _ = aview(A_TH2 + "::pool::" + fn, [], [p["id"]])
                if kk == "ok" and r and r[0] is True:
                    p["kind"] = name
                    break
    elif p["dex"] == "cellana":
        a, k1, e1 = aview(A_CEL + "::liquidity_pool::supported_inner_assets", [], [p["id"]])
        b, k2, e2 = aview(A_CEL + "::liquidity_pool::pool_reserves", [A_CEL + "::liquidity_pool::LiquidityPool"], [p["id"]])
        if k1 != "ok" or k2 != "ok" or len(a[0]) != 2:
            return e1 or e2 or "トークンが 2 つではない"
        p["sa"], p["sb"], p["ra"], p["rb"] = fa_addr(a[0][0]["inner"]), fa_addr(a[0][1]["inner"]), to_int(b[0]), to_int(b[1])
    p["ready"] = True
    return None


def apt_quote(p, a_in, amt):
    """1 方向の見積もり。返り値：(出る量 or None, 種類, エラー文)"""
    frm, to = (p["sa"], p["sb"]) if a_in else (p["sb"], p["sa"])
    pid, d = p["id"], p["dex"]
    if d == "hyperion":
        j, k, e = aview(A_HYP + "::pool_v3::get_amount_out", [], [pid, frm, str(amt)])
        return (to_int(j[0]) if k == "ok" else None), k, e
    if d in ("cellana", "earnium"):
        j, k, e = aview((A_CEL if d == "cellana" else A_EARN) + "::liquidity_pool::get_amount_out", [], [pid, frm, str(amt)])
        return (to_int(j[0]) if k == "ok" else None), k, e
    if d == "thala_v2":
        if p.get("kind") not in ("Weighted", "Stable", "Metastable"):
            return None, "unknown", "池の種類が分からない"
        j, k, e = aview(A_TH2 + "::pool::preview_swap_exact_in_" + p["kind"].lower(), [], [pid, frm, to, str(amt), {"vec": []}])
        return (to_int(j[0].get("amount_out")) if k == "ok" else None), k, e
    if d == "thala_v3":
        sq = p.get("sqrt") or 0
        lim = max(MIN_SQ + 1, sq // 2) if a_in else min(MAX_SQ - 1, sq * 2)
        j, k, e = aview(A_TH3 + "::pool::preview_swap", [], [pid, frm, str(amt), str(lim), True, {"vec": []}])
        return (to_int(j[1]) if k == "ok" else None), k, e
    return None, "unknown", "view 関数が無い"


def apt_try_pool(p, flip):
    """1 つの池を両方向に試算する。flip＝組の向き（a,b）と池の向きが逆。"""
    res = {"dex": p["dex"], "id": p["id"], "method": "aptos_view"}
    if p["dex"] in A_NOSIM:
        res.update({"status": "unknown", "method": None, "error": "この DEX には見積もりの view 関数が無い（署名なしの試算の道具が無い）"})
        return res
    e0 = apt_prepare(p)
    if e0:
        res.update({"status": "unknown", "error": "残高の読みが通らない：" + str(e0)})
        return res
    if not (p.get("ra") or p.get("rb")):
        res.update({"status": "fail", "error": "残高が 0"})
        return res
    outs, amts, bps, errs, unknown = [None, None], [None, None], [None, None], [], False
    order = ((False, p.get("rb")), (True, p.get("ra"))) if flip else ((True, p.get("ra")), (False, p.get("rb")))
    for i, (a_in, own) in enumerate(order):
        for bp in (BP1, BP2, 0.5):                  # 0.05% → 1% → 0.005%（view の計算量の上限に当たる池のため）
            amt = max(1, int(own * bp) // 10000) if own else 1000
            if amts[i] == amt and bp != BP1:
                continue
            o, k, e = apt_quote(p, a_in, amt)
            amts[i], bps[i] = amt, bp
            if k == "ok" and o:
                outs[i] = o
                break
            if e:
                errs.append(e)
        if not outs[i] and (k == "unknown" or "EXECUTION_LIMIT_REACHED" in str(e)):
            unknown = True                          # view の計算量の上限で答えが出ない池は「できない」とは言わない
    res.update({"in_a": amts[0], "out_b": outs[0], "in_b": amts[1], "out_a": outs[1], "size_bp": bps})
    if outs[0] and outs[1]:
        res["status"] = "ok"
    elif unknown:
        res["status"], res["error"] = "unknown", "view の呼び出しが通らない：" + str(errs[0] if errs else "")
    else:
        res["status"], res["error"] = "fail", ("取り消し：" + str(errs[0]) if errs else "見積もりが 0")
    return res


def run_aptos(cache, deadline):
    log("aptos: 池を読む")
    en = cached(cache, "aptos_enum", apt_enumerate)
    pools, read = [], {}
    for dex, v in en.items():
        n_liq = n_unk = 0
        for p in v["pools"]:
            p["a"], p["b"] = apt_canon(p.get("oa") or p["sa"]), apt_canon(p.get("ob") or p["sb"])
            liq = p["liq"] if "liq" in p else ((p.get("ra") or 0) > 0 or (p.get("rb") or 0) > 0)
            if liq is not False and p["a"] != p["b"]:          # 残高をまだ読んでいない池（None）は候補に入れ、試算の前に読む
                n_liq += 1
                n_unk += liq is None
                pools.append(p)
        read[dex] = {"read": len(v["pools"]), "with_liquidity": n_liq, "liquidity_not_read_yet": n_unk, "complete": v.get("complete"), "sim": dex not in A_NOSIM}
        for k in ("objects", "in_api"):
            if v.get(k) is not None:
                read[dex]["pool_" + k] = v[k]
        log(f"aptos {dex}: 読んだ {len(v['pools'])}・残高あり {n_liq}・全部読めた {v.get('complete')}")
    groups = {}
    for p in pools:
        groups.setdefault(tuple(sorted((p["a"], p["b"]))), []).append(p)
    cands = [(k, v) for k, v in groups.items() if len({(q["dex"], q["id"]) for q in v}) >= 2]
    # 試算できる池が多い組から（時間切れになっても、決められる組を先に調べる）
    cands.sort(key=lambda kv: (-sum(1 for q in kv[1] if q["dex"] not in A_NOSIM), -len(kv[1])))
    log(f"aptos: 残高のある池 {len(pools)}・候補の組 {len(cands)}")

    def one(kv):
        if time.time() > deadline:
            return None
        (ta, tb), ps = kv
        uniq = {}
        for q in ps:
            uniq.setdefault((q["dex"], q["id"]), q)
        ps = sorted(uniq.values(), key=lambda q: (q["dex"] in A_NOSIM, -((q.get("ra") or 0) + (q.get("rb") or 0) > 0)))
        ok, fails, unknown, tried, untried = [], [], [], 0, 0
        for q in ps:
            if q["dex"] not in A_NOSIM:
                if tried >= MAX_TRY:
                    untried += 1
                    continue
                tried += 1
            r = apt_try_pool(q, flip=(q["a"] != ta))
            (ok if r["status"] == "ok" else unknown if r["status"] == "unknown" else fails).append(r)
            if len(ok) >= 2:
                break
        status, reason = classify(ok, unknown, fails, untried if len(ok) < 2 else 0)
        return {"pair": [ta, tb], "n_pools": len(ps), "dexes": sorted({q["dex"] for q in ps}), "pools": [{"dex": q["dex"], "id": q["id"]} for q in ps[:8]],
                "status": status, "reason": reason, "ok": ok, "not_ok": (fails + unknown)[:4], "pools_not_tried": untried}
    with ThreadPoolExecutor(4) as ex:
        res = [r for r in ex.map(one, cands) if r is not None]
    s = summarize(res, len(cands))
    by_dex = {}
    for r in res:
        if r["status"] == "can":
            k = "+".join(sorted({o["dex"] for o in r["ok"]}))
            by_dex[k] = by_dex.get(k, 0) + 1
    # 試算の道具が無い DEX だけが理由で決められない組の数
    nosim_only = sum(1 for r in res if r["status"] == "undetermined" and all(x.get("method") is None for x in r["not_ok"] if x["status"] == "unknown"))
    log("aptos:", s)
    return {"at": now(), "pools_read": read, "pools_read_total": sum(v["read"] for v in read.values()), "pools_with_liquidity": len(pools),
            **s, "can_by_dex": by_dex, "undetermined_because_no_view_function": nosim_only,
            "nodes": {"calls": _apt["calls"], "rate_limited_or_error": _apt["limited"]},
            "token_matching": "coin の型は、対になる FA のアドレスに計算で直してそろえた（sha3_256(0xa ‖ 型の名前 ‖ 0xFE)。0x1::coin::paired_metadata の答えと 1 件で照合）",
            "trial_size": f"池自身の残高の {BP1 / 100}%（通らなければ {BP2 / 100}%）",
            "not_read": APT_NOT_READ,
            "evidence": [ev("conn_test", "https://app.thala.fi/api/liquidity-pools（ThalaSwap v1・v2・v3 の一覧）"),
                         ev("conn_test", "鍵の要らないノード：" + "・".join(APT_NODES) + "（api.mainnet.aptoslabs.com は続けて呼ぶと 429 を返すので、順に回す）"),
                         ev("onchain_state", "POST <ノード>/view：hyperion pool_v3::all_pools_with_info、thala v2 pool::pools・pool_assets_metadata・pool_balances、"
                            "thala v3 pool::pools・lens::get_pools_info、cellana liquidity_pool::all_pool_addresses・supported_token_strings・pool_reserves、"
                            "earnium liquidity_pool::pools・pool_metadata"),
                         ev("onchain_state", "GET <ノード>/accounts/<口座>/resources：PancakeSwap・Sushi の TokenPairReserve、LiquidSwap v0・v0.5 の LiquidityPool"),
                         ev("simulation", "POST <ノード>/view（署名なし）で見積もりの view 関数を池ごとに両方向",
                            "hyperion: pool_v3::get_amount_out、thala v2: pool::preview_swap_exact_in_{weighted,stable,metastable}、thala v3: pool::preview_swap、"
                            "cellana・earnium: liquidity_pool::get_amount_out"),
                         ev("official_spec", "<ノード>/accounts/<アドレス>/modules の ABI：ThalaSwap v1・PancakeSwap・LiquidSwap・Sushi のモジュールに is_view の見積もり関数が無い")],
            "pairs": res}


def main():
    args = sys.argv[1:]
    cache = args[args.index("--cache") + 1] if "--cache" in args else None
    minutes = float(args[args.index("--minutes") + 1]) if "--minutes" in args else 36
    which = next((a for a in args if a in ("sui", "aptos", "all")), "all")
    deadline = T0 + minutes * 60
    out = load("sim_sui_aptos.json", {}) or {}
    box = {}

    def go(name, fn):
        try:
            box[name] = fn(cache, deadline)
        except Exception as e:  # noqa: BLE001
            import traceback
            traceback.print_exc()
            box[name] = {"at": now(), "error": f"{type(e).__name__}: {str(e)[:200]}"}
    ths = [threading.Thread(target=go, args=(n, f)) for n, f in (("sui", run_sui), ("aptos", run_aptos)) if which in (n, "all")]
    for t in ths:
        t.start()
    for t in ths:
        t.join()
    out.update(box)
    out["at"] = now()
    out["note"] = ("読むだけ。can は池を指定した試算が両方向に通った池が 2 つ以上ある組だけ。利益が出るかどうかは見ていない（往復ができるかだけ）。"
                   "pairs の in_a/out_b は pair[0] を入れて pair[1] が出た量、in_b/out_a はその逆（どれも最小単位）。")
    keys = ("pools_read_total", "pools_with_liquidity", "candidates", "examined", "can", "cannot", "undetermined", "unexamined")
    out["summary"] = {c: {k: out[c].get(k) for k in keys} for c in ("sui", "aptos") if c in out}
    save("sim_sui_aptos.json", out)
    log("書いた：data/coverage/sim_sui_aptos.json", json.dumps(out["summary"], ensure_ascii=False))


if __name__ == "__main__":
    main()
