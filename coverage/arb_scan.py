"""裁定の調査と影の取引（要件 5・7）：一覧に頼らず、チェーンの上のスワップのイベントから池（プール）を見つける。読むだけ・送らない。

やること（接続テストを通った EVM のチェーンごと）:
 1. 発見：アドレスを指定しない eth_getLogs で、直近のスワップのイベント（Uniswap v2 型・v3 型・Pancake v3・Solidly 型・Sync）を読む。
    イベントを出した契約＝今動いている池。DefiLlama・GeckoTerminal に無い DEX の池もここで見つかる。factory() で DEX ごとにまとめる。
 2. 池の中身（onchain_state、同じブロックで読む）：token0/token1、v2 型は getReserves、v3 型は slot0・liquidity・fee（Algebra は globalState）。
 3. 手数料：v3 型は契約から読む。v2 型は契約に書いていないフォークが多いので、実際のスワップ 1 件（Swap と直前の Sync）から逆算して測る。
    測れない池（送るたびに目減りするトークンなど）は「手数料が未確定」として裁定の判定から外す。
 4. 流動性・スリッページ：池の残高のドル換算と、1,000 ドルを入れたときの値段の動き（bps）。
 5. 経路：同じ 2 つのトークンの池が 2 つ以上ある組について、池 A で買って池 B で売る往復を計算する。
    v3 型の足は「本物の池の swap を eth_call で呼び、コールバックで金額を返して取り消す」やり方（Uniswap の Quoter と同じ）で試算する（simulation）。
    v2 型の足は、その時点の残高と測った手数料からの定数積の式（池の中の計算と同じ）。
 6. 影の取引：往復の結果（入れた額・戻る額・ガス代・純益）を shadow_arb.jsonl に 1 行ずつ足す。実資金は使わない。回数を重ねて、プラスだった割合を出す。
判定：verified＝同じ組の池が 2 つ以上あり、両方の手数料と残高を読み、往復の試算が通った（経路が実行できる形だと確かめた）。
      もうかるかは別の数字（影の取引の純益）。対応していない池の型（Uniswap v4・Curve・Balancer・Solidly の stable）は unsupported として数える。
"""
import math
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

from common import (Evm, Prices, RpcError, addr_word, append, ev, load, now, pad_addr, pad_int, rank_urls_for_logs, save, sel,
                    topic, try_call, verdict, word, VERIFIED, UNEXPLORED, UNSUPPORTED)

T_V2 = topic("Swap(address,uint256,uint256,uint256,uint256,address)")
T_V3 = topic("Swap(address,address,int256,int256,uint160,uint128,int24)")
T_PCS3 = topic("Swap(address,address,int256,int256,uint160,uint128,int24,uint128,uint128)")
T_SOLID = topic("Swap(address,address,uint256,uint256,uint256,uint256)")
T_SYNC = topic("Sync(uint112,uint112)")
T_SYNC2 = topic("Sync(uint256,uint256)")
T_V4 = topic("Swap(bytes32,address,int128,int128,uint160,uint128,int24,uint24)")
T_CURVE = topic("TokenExchange(address,int128,uint256,int128,uint256)")
T_BAL = topic("Swap(bytes32,address,address,uint256,uint256)")
SWAPS = {T_V2: "v2", T_V3: "v3", T_PCS3: "v3", T_SOLID: "solidly", T_V4: "v4", T_CURVE: "curve", T_BAL: "balancer_v2"}
ALL = list(SWAPS) + [T_SYNC, T_SYNC2]
QUOTER = "0x00000000000000000000000000000000c0ffee02"       # 試算のときだけ、この番地に「受け取った金額を返して取り消す」コードを置く
QUOTER_CODE = "0x6040600460003760406000fd"                  # CALLDATACOPY(0,4,64); REVERT(0,64)
MIN_SQRT, MAX_SQRT = 4295128739 + 1, 1461446703485210103287273052203988822378723970342 - 1
MAX_POOLS = 60
MAX_Q = 8
GAS_UNITS = 300000    # 往復 2 本の概算（置いた数。ガス価格は実測。L2 の L1 データ代は入れていない）


def s256(x):
    return x - (1 << 256) if x >> 255 else x


def discover(evm_logs, latest, best_span):
    """直近のスワップを集める。忙しいチェーンは短い幅で十分、静かなチェーンは幅を広げる。"""
    logs, hi, span, q = [], latest, min(best_span, 40), 0
    while q < MAX_Q and hi > 0:
        lo = max(0, hi - span + 1)
        try:
            r = evm_logs.call("eth_getLogs", [{"fromBlock": hex(lo), "toBlock": hex(hi), "topics": [ALL]}], tries=2)
            logs += r
            hi = lo - 1
            if sum(1 for x in logs if x["topics"][0] in SWAPS) >= 2500:
                break
            if len(r) < 800:
                span = min(best_span, span * 4)
        except RpcError:
            if span <= 5:
                break
            span = max(5, span // 4)
        q += 1
    return logs, latest - hi


def measure_v2_fee(logs_by_tx, addr):
    """v2 型の手数料を実際のスワップから逆算：Sync（スワップ後の残高）と Swap（出入り）から、定数積が保たれるための手数料。"""
    best = None
    for lst in logs_by_tx:
        for i, lg in enumerate(lst):
            if lg["address"].lower() != addr or lg["topics"][0] not in (T_V2, T_SOLID) or i == 0:
                continue
            sy = lst[i - 1]
            if sy["address"].lower() != addr or sy["topics"][0] not in (T_SYNC, T_SYNC2):
                continue
            r0, r1 = word(sy["data"], 0), word(sy["data"], 1)
            i0, i1, o0, o1 = (word(lg["data"], k) for k in range(4))
            if None in (r0, r1, i0, i1, o0, o1):
                continue
            b0, b1 = r0 - i0 + o0, r1 - i1 + o1
            if i0 > 0 and o1 > 0 and i1 == 0 and o0 == 0 and b1 > o1 and b0 > 0:
                f = 1 - (b0 * b1 / (b1 - o1) - b0) / i0
            elif i1 > 0 and o0 > 0 and i0 == 0 and o1 == 0 and b0 > o0 and b1 > 0:
                f = 1 - (b1 * b0 / (b0 - o0) - b1) / i1
            else:
                continue
            if -0.0002 <= f <= 0.03:
                best = f if best is None else min(best, f)
    return None if best is None else max(0.0, round(best, 5))


def read_pool(evm, addr, kind, block):
    p = {"pool": addr, "kind": kind}
    ok, a = try_call(evm, addr, sel("token0()"), block)
    ok2, b = try_call(evm, addr, sel("token1()"), block)
    if ok is not True or ok2 is not True or not word(a, 0) or not word(b, 0):
        return None
    p["t0"], p["t1"] = addr_word(a, 0), addr_word(b, 0)
    ok, f = try_call(evm, addr, sel("factory()"), block)
    p["factory"] = addr_word(f, 0) if ok is True and word(f, 0) else None
    if kind == "v3":
        ok, s = try_call(evm, addr, sel("slot0()"), block)
        ok2, l = try_call(evm, addr, sel("liquidity()"), block)
        ok3, fe = try_call(evm, addr, sel("fee()"), block)
        if ok is not True:
            ok, s = try_call(evm, addr, sel("globalState()"), block)   # Algebra
            if ok is True and word(s, 2) is not None:
                p["fee"], p["fee_basis"], p["dex_type"] = word(s, 2) / 1e6, "globalState()（Algebra。動く手数料の今の値）", "algebra"
        elif ok3 is True and word(fe, 0) is not None:
            p["fee"], p["fee_basis"], p["dex_type"] = word(fe, 0) / 1e6, "fee()", "univ3"
        if ok is not True or ok2 is not True or not word(s, 0):
            return None
        p["sqrtP"], p["L"] = word(s, 0), word(l, 0)
        if not p["L"]:
            return None
        sp = p["sqrtP"] / 2 ** 96
        p["r0"], p["r1"] = p["L"] / sp, p["L"] * sp        # 今の価格帯の中の仮の残高
    else:
        if kind == "solidly":
            ok, st = try_call(evm, addr, sel("stable()"), block)
            if ok is True and word(st, 0):
                p["unsupported"] = "Solidly の stable の池（曲線が違う）"
                return p
        ok, r = try_call(evm, addr, sel("getReserves()"), block)
        if ok is not True or word(r, 1) is None:
            return None
        p["r0"], p["r1"] = word(r, 0), word(r, 1)
        p["dex_type"] = "univ2" if kind == "v2" else "solidly_volatile"
        if not p["r0"] or not p["r1"]:
            return None
    return p


def out_cp(amount_in, r_in, r_out, fee):
    x = amount_in * (1 - fee)
    return x * r_out / (r_in + x)


def quote_v3(evm, pool, zero_for_one, amount_in, block):
    """本物の池の swap を試算する。置いたコードがコールバックで (amount0, amount1) を返して取り消す＝ Quoter と同じ。返り値＝出てくる量。"""
    data = sel("swap(address,bool,int256,uint160,bytes)") + pad_addr(QUOTER) + pad_int(1 if zero_for_one else 0) + pad_int(int(amount_in)) + \
        pad_int(MIN_SQRT if zero_for_one else MAX_SQRT) + pad_int(160) + pad_int(0)
    try:
        evm.call("eth_call", [{"from": QUOTER, "to": pool, "data": data}, block, {QUOTER: {"code": QUOTER_CODE}}])
        return None, "取り消されなかった"
    except RpcError as e:
        m = str(e)
        import re
        hx = re.search(r"0x([0-9a-fA-F]{128})(?![0-9a-fA-F])", m)     # data の欄に返す接続先と、文の中に返す接続先がある
        if not hx:
            if "argument" in m or "param" in m:
                return None, "接続先が eth_call の上書き（state override）に対応していない"
            return None, m[:100]
        h = hx.group(1)
        a0, a1 = s256(int(h[:64], 16)), s256(int(h[64:], 16))
        out = -a1 if zero_for_one else -a0
        used = a0 if zero_for_one else a1
        if out <= 0 or used != int(amount_in):
            return None, f"部分的にしか通らない（入れた {amount_in} のうち {used}）"
        return out, None


def leg(evm, p, tok_in, amt, block, exact):
    """1 本の足。exact=True のとき v3 型は本物の池で試算する。返り値 (出る量, 方法, エラー)。"""
    z = tok_in.lower() == p["t0"].lower()
    if p["kind"] == "v3" and exact:
        o, err = quote_v3(evm, p["pool"], z, amt, block)
        return o, "v3_pool_sim", err
    r_in, r_out = (p["r0"], p["r1"]) if z else (p["r1"], p["r0"])
    return out_cp(amt, r_in, r_out, p["fee"]), ("v3_in_range_formula" if p["kind"] == "v3" else "v2_formula"), None


def mid(p, tok_in):
    """tok_in 1 単位あたりの相手の量（手数料の前）。"""
    return p["r1"] / p["r0"] if tok_in.lower() == p["t0"].lower() else p["r0"] / p["r1"]


def scan_chain(c, conn, prices, known=None):
    key = c["key"]
    res = {"key": key, "checked_at": now(), "pairs": [], "pools": 0}
    urls = [h["url"] for h in conn.get("http_ok", [])]
    cap = conn.get("cap", {})
    ranked = rank_urls_for_logs(urls, ALL)
    if not ranked:
        res["state"], res["reason"] = "cannot_scan", "アドレスなしの eth_getLogs が通る公開の接続先が無い"
        return res
    best = ranked[0][1]
    evm_logs = Evm([x[0] for x in ranked if x[1] == best])
    evm = Evm([x[0] for x in ranked])
    try:
        latest = evm_logs.block_number()
        logs, blocks = discover(evm_logs, latest, best)
    except Exception as e:  # noqa: BLE001
        res["state"], res["reason"] = "scan_error", str(e)[:160]
        return res
    res.update(state="scanned", latest=latest, window_blocks=blocks, swap_events=sum(1 for x in logs if x["topics"][0] in SWAPS))
    cnt, kind_of, by_tx = {}, {}, {}
    for lg in logs:
        t0 = lg["topics"][0]
        by_tx.setdefault(lg.get("transactionHash"), []).append(lg)
        if t0 in SWAPS:
            a = lg["address"].lower()
            cnt[a] = cnt.get(a, 0) + 1
            kind_of[a] = SWAPS[t0]
    for lst in by_tx.values():
        lst.sort(key=lambda x: int(x.get("logIndex", "0x0"), 16))
    res["emitters_by_type"] = {k: sum(1 for a in kind_of if kind_of[a] == k) for k in set(kind_of.values())}
    res["unsupported_types"] = {k: v for k, v in res["emitters_by_type"].items() if k in ("v4", "curve", "balancer_v2")}
    if not cnt:
        res["note"] = f"直近 {blocks} ブロックにスワップのイベントが無い"
        return res
    block = hex(latest - 1)
    try:
        evm.call("eth_getBlockByNumber", [block, False])
    except Exception:  # noqa: BLE001
        block = "latest"
    pools = []
    top = [a for a, _ in sorted(cnt.items(), key=lambda kv: -kv[1]) if kind_of[a] in ("v2", "v3", "solidly")][:MAX_POOLS]
    for a in top:
        try:
            p = read_pool(evm, a, kind_of[a], block)
        except Exception:  # noqa: BLE001
            p = None
        if not p:
            continue
        p["swaps"] = cnt[a]
        if p["kind"] != "v3" and not p.get("unsupported"):
            f = measure_v2_fee(by_tx.values(), a)
            p["fee"], p["fee_basis"] = f, ("実際のスワップから逆算（Sync と Swap）" if f is not None else None)
        pools.append(p)
    res["pools"] = len(pools)
    res["pools_fee_unknown"] = sum(1 for p in pools if p.get("fee") is None and not p.get("unsupported"))
    res["factories"] = sorted({p["factory"] for p in pools if p.get("factory")})
    ALIAS = {"op-mainnet": "optimism", "binance": "bsc", "hyperliquid-l1": "hyperliquid", "avalanche": "avax", "gnosis": "xdai", "zksync-era": "era"}
    lc = (c.get("llama_name") or "").lower().replace(" ", "-") or None
    lc = ALIAS.get(lc, lc)
    toks = sorted({t.lower() for p in pools for t in (p["t0"], p["t1"])})
    pm = prices.get([f"{lc}:{t}" for t in toks]) if lc else {}
    px = {t: pm.get(f"{lc}:{t}") for t in toks} if lc else {}
    native_usd = None
    if c.get("native_gecko_id"):
        np_ = prices.get([f"coingecko:{c['native_gecko_id']}"]).get(f"coingecko:{c['native_gecko_id']}")
        native_usd = np_ and np_.get("price")
    gas_usd = (cap.get("gas_price_wei") or 0) * GAS_UNITS / 1e18 * native_usd if native_usd else None
    res["gas_usd_roundtrip"] = round(gas_usd, 5) if gas_usd is not None else None
    for p in pools:   # 流動性とスリッページ
        a, b = px.get(p["t0"].lower()), px.get(p["t1"].lower())
        if p.get("unsupported") or "r0" not in p:
            continue
        if a:
            p["liq_usd"] = round(2 * p["r0"] / 10 ** a["decimals"] * a["price"])
            x = 1000 / a["price"] * 10 ** a["decimals"]
            if p.get("fee") is not None:
                p["impact_bps_1k"] = round((1 - out_cp(x, p["r0"], p["r1"], 0) / (x * p["r1"] / p["r0"])) * 10000, 1)
        elif b:
            p["liq_usd"] = round(2 * p["r1"] / 10 ** b["decimals"] * b["price"])
    groups = {}
    for p in pools:
        if p.get("unsupported") or p.get("fee") is None:
            continue
        groups.setdefault(tuple(sorted((p["t0"].lower(), p["t1"].lower()))), []).append(p)
    res["pairs_single_pool"] = sum(1 for g in groups.values() if len(g) == 1)
    for (ta, tb), g in groups.items():
        if len(g) < 2:
            continue
        start = ta if px.get(ta) else (tb if px.get(tb) else None)
        best_obs = None
        sim_ok = False
        s = start or ta
        other = tb if s == ta else ta
        combos = sorted(((mid(pa, s) * mid(pb, other) - 1 - pa["fee"] - pb["fee"], i, j) for i, pa in enumerate(g)
                         for j, pb in enumerate(g) if i != j), reverse=True)[:2]   # 差 − 手数料の大きい順に 2 通りだけ本物の池で試す
        for _, i, j in combos:
            pa, pb = g[i], g[j]
            if True:
                if True:
                    gap = mid(pa, s) * mid(pb, other) - 1
                    fees = pa["fee"] + pb["fee"]
                    r_in = pa["r0"] if s == pa["t0"].lower() else pa["r1"]
                    grid = [r_in * 10 ** (-4 + 0.3 * k) for k in range(12)]   # 池の残高の 0.01%〜20%
                    cand = None
                    for x in grid:
                        mo, _, _ = leg(evm, pa, s, x, block, False)
                        bk, _, _ = leg(evm, pb, other, mo, block, False)
                        if cand is None or bk - x > cand[1]:
                            cand = (x, bk - x)
                    x = cand[0] if cand[1] > 0 else grid[2]
                    # 本物の池での試算（v3 型の足）。プラスの見込みがある大きさ、無ければ小さい大きさで経路が通るかだけ確かめる
                    mo, m1, e1 = leg(evm, pa, s, int(x), block, True)
                    bk, m2, e2 = (None, None, e1) if mo is None else leg(evm, pb, other, int(mo), block, True)
                    obs = {"at": now(), "chain": key, "block": block, "pair": [ta, tb], "buy_pool": pa["pool"], "sell_pool": pb["pool"],
                           "start": s, "gap_bps": round(gap * 10000, 2), "fees_bps": round(fees * 10000, 2), "in": int(x),
                           "methods": [m1, m2], "error": e1 or e2}
                    if bk is not None:
                        sim_ok = True
                        obs["out"] = int(bk)
                        pr = px.get(s)
                        if pr:
                            obs["in_usd"] = round(x / 10 ** pr["decimals"] * pr["price"], 2)
                            obs["profit_usd"] = round((bk - x) / 10 ** pr["decimals"] * pr["price"], 4)
                            obs["gas_usd"] = round(gas_usd, 5) if gas_usd is not None else None
                            obs["net_usd"] = round(obs["profit_usd"] - gas_usd, 4) if gas_usd is not None else None
                        obs["profit_frac"] = round((bk - x) / x, 6)
                    if best_obs is None or (obs.get("profit_frac", -9) > best_obs.get("profit_frac", -9)):
                        best_obs = obs
        if best_obs:
            append("shadow_arb.jsonl", best_obs)
        evd = [ev("onchain_state", f"eth_getLogs {key} 直近 {blocks} ブロックのスワップ → 池 {len(g)} 個、ブロック {block} で残高・手数料を読んだ",
                  {"pools": [p["pool"] for p in g], "fees": [p["fee"] for p in g], "fee_basis": sorted({p['fee_basis'] for p in g})})]
        if sim_ok:
            evd.append(ev("simulation", "往復の試算（v3 型は池の swap を eth_call、v2 型は残高からの式）", {k: best_obs.get(k) for k in ("in", "out", "methods", "profit_frac", "net_usd")}))
        pair = {"id": f"{key}:{ta}-{tb}", "chain": key, "chain_name": c["name"], "tokens": [ta, tb],
                "symbols": [(px.get(ta) or {}).get("symbol"), (px.get(tb) or {}).get("symbol")],
                "pools": [{k: p.get(k) for k in ("pool", "kind", "dex_type", "factory", "fee", "fee_basis", "liq_usd", "impact_bps_1k", "swaps")} for p in g],
                "liq_usd_min": min((p.get("liq_usd") or 0) for p in g), "best": best_obs,
                "verdict": verdict(VERIFIED, "同じ組の池が 2 つ以上あり、手数料と残高を読み、往復の試算が通った", evd) if sim_ok else
                verdict(UNEXPLORED, "池は 2 つ以上あるが、往復の試算が通らなかった：" + str((best_obs or {}).get("error"))[:80], evd)}
        res["pairs"].append(pair)
    res["rpc_calls"] = evm.calls + evm_logs.calls
    return res


def main():
    chains = load("chains.json", {})
    conn = load("conn.json", {})
    prev = load("arb_scan.json", {})
    only = sys.argv[1] if len(sys.argv) > 1 else "all"
    budget = int(sys.argv[2]) if len(sys.argv) > 2 else 1800
    todo = [chains[k] for k, v in conn.items() if v.get("kind") == "evm" and v.get("state") == "rpc_ok" and k in chains]
    if only == "pairs":      # 影の取引の続き：前に池が 2 つ以上の組が見つかったチェーンだけをもう 1 回
        todo = [c for c in todo if (prev.get(c["key"]) or {}).get("pairs")]
    elif only != "all":
        todo = [c for c in todo if c["key"] == only or only in c["aliases"]]
    todo.sort(key=lambda c: ((prev.get(c["key"]) or {}).get("checked_at", ""), -(c.get("tvl_usd") or 0)))
    prices = Prices()
    t0 = time.time()
    n = 0
    with ThreadPoolExecutor(24) as ex:
        futs = {ex.submit(scan_chain, c, conn[c["key"]], prices): c for c in todo}
        for f in as_completed(futs):
            try:
                r = f.result()
            except Exception as e:  # noqa: BLE001
                r = {"key": futs[f]["key"], "state": "scan_error", "reason": str(e)[:160], "checked_at": now(), "pairs": [], "pools": 0}
            old = prev.get(r["key"]) or {}
            r["rounds"] = (old.get("rounds") or 0) + 1
            if only == "pairs" and r.get("state") != "scanned":
                continue      # 続きの回の失敗で、前の結果を消さない
            prev[r["key"]] = r
            n += 1
            if r.get("pairs"):
                b = [p["best"].get("net_usd") for p in r["pairs"] if p.get("best")]
                print(f"  {r['key']} {chains[r['key']]['name']}: pools {r['pools']} pairs {len(r['pairs'])} "
                      f"verified {sum(1 for p in r['pairs'] if p['verdict']['status'] == VERIFIED)} best_net {max([x for x in b if x is not None], default=None)}", flush=True)
            if n % 50 == 0:
                save("arb_scan.json", prev)
            if time.time() - t0 > budget:
                print("budget reached; 残りは次の回", flush=True)
                break
    save("arb_scan.json", prev)
    ps = [p for r in prev.values() for p in r.get("pairs", [])]
    print("chains scanned", sum(1 for r in prev.values() if r.get("state") == "scanned"), "with pools",
          sum(1 for r in prev.values() if r.get("pools")), "pairs", len(ps), "verified", sum(1 for p in ps if p["verdict"]["status"] == VERIFIED))


if __name__ == "__main__":
    main()
