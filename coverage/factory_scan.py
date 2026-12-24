"""工場からの池の列挙：ログを最初までさかのぼれないチェーンで、DEX の工場の契約を直接読んで池を列挙し、アビトラの可否を出す。

・工場の候補＝GitHub（DefiLlama-Adapters の DEX の番地）・エクスプローラーの検証済み契約・前の列挙で見つけた池の工場。
・v2 型：allPairsLength / allPairs(i) を Multicall3 でまとめ読み → token0・token1・getReserves。
・v3 型：v2 型で見つけた組に、手数料の段（100・500・2500・3000・10000）ごとの getPool を当てる（ログなしで池の有無が分かる）。
・同じ組に池が 2 つ以上あれば、enum_scan と同じ swap の試算（両方向）で可否を決める。
読むだけ。出力は data/coverage/factory_scan.json。

使い方：python coverage/factory_scan.py [all|<chain key>] [1 チェーンの秒]
"""
import sys
import time
from concurrent.futures import ThreadPoolExecutor

from common import Evm, RpcError, addr_word, ev, load, now, pad_addr, pad_int, save, sel, try_call, word
import enum_scan as E

MC3 = "0xcA11bde05977b3631167028862bE2a173976CA11"
MAX_V2 = 6000        # 1 つの工場で読む池の数（番号の若い順。古い池ほど主要な組が多い）
FEES = (100, 500, 2500, 3000, 10000)
BATCH = 150


def mc(evm, calls):
    """Multicall3.aggregate3。calls=[(to, data)]。返り値 [戻り値の hex か None]。"""
    out = []
    for i in range(0, len(calls), BATCH):
        part = calls[i:i + BATCH]
        heads, tails, off = [], [], 32 * len(part)
        for to, data in part:
            b = data[2:]
            body = pad_addr(to) + pad_int(1) + pad_int(96) + pad_int(len(b) // 2) + b.ljust((len(b) + 63) // 64 * 64, "0")
            heads.append(pad_int(off))
            tails.append(body)
            off += len(body) // 2
        data = "0x82ad56cb" + pad_int(32) + pad_int(len(part)) + "".join(heads) + "".join(tails)
        try:
            r = evm.call("eth_call", [{"to": MC3, "data": data}, "latest"])
        except RpcError:
            out += [None] * len(part)
            continue
        h = r[2:]
        base = 64 * 2      # 配列の要素の先頭（offset と長さの後ろ）
        n = int(h[64:128], 16)
        for j in range(n):
            o = int(h[base + 64 * j: base + 64 * (j + 1)], 16) * 2 + base
            okf = int(h[o:o + 64], 16)
            ln = int(h[o + 128:o + 192], 16)
            out.append("0x" + h[o + 192:o + 192 + ln * 2] if okf and ln else None)
        out += [None] * (len(part) - n)
    return out


def scan_chain(c, conn, cands, sec):
    key, dl = c["key"], time.time() + sec
    res = {"key": key, "name": c["name"], "checked_at": now(), "factory_candidates": len(cands)}
    evm = Evm([h["url"] for h in conn.get("http_ok", [])], timeout=20)
    try:
        code = evm.call("eth_getCode", [MC3, "latest"])
    except Exception as e:  # noqa: BLE001
        res["state"], res["reason"] = "error", str(e)[:120]
        return res
    if not code or len(code) < 10:
        res["state"], res["reason"] = "no_multicall", "Multicall3 が無い（まとめ読みができない）"
        return res
    cands = list(dict.fromkeys(cands))
    ln = mc(evm, [(a, sel("allPairsLength()")) for a in cands])
    v3t = mc(evm, [(a, sel("feeAmountTickSpacing(uint24)") + pad_int(500)) for a in cands])
    v2f = [(a, word(x, 0)) for a, x in zip(cands, ln) if x and len(x) == 66 and word(x, 0)]
    v3f = [a for a, x, y in zip(cands, v3t, ln) if x and len(x) == 66 and word(x, 0) and not (y and word(y, 0))]
    res.update(state="scanned", v2_factories=len(v2f), v3_factories=len(v3f), v2_pairs_total=sum(n for _, n in v2f))
    pools, read = {}, 0
    for f, n in sorted(v2f, key=lambda x: -x[1]):
        if time.time() > dl:
            break
        idx = list(range(min(n, MAX_V2)))
        ps = mc(evm, [(f, sel("allPairs(uint256)") + pad_int(i)) for i in idx])
        addrs = [addr_word(x, 0) for x in ps if x and len(x) == 66 and word(x, 0)]
        t0 = mc(evm, [(a, sel("token0()")) for a in addrs])
        t1 = mc(evm, [(a, sel("token1()")) for a in addrs])
        rs = mc(evm, [(a, sel("getReserves()")) for a in addrs])
        for a, x, y, r in zip(addrs, t0, t1, rs):
            read += 1
            if x and y and r and len(r) >= 130 and word(r, 0) and word(r, 1) and word(r, 0) >= 10000 and word(r, 1) >= 10000:
                pools[a.lower()] = {"pool": a.lower(), "kind": "v2", "factory": f, "t0": addr_word(x, 0).lower(), "t1": addr_word(y, 0).lower()}
    res["v2_pairs_read"] = read
    res["v2_pools_with_liquidity"] = len(pools)
    freq = {}
    for p in pools.values():
        for t in (p["t0"], p["t1"]):
            freq[t] = freq.get(t, 0) + 1
    pairs = sorted({tuple(sorted((p["t0"], p["t1"]))) for p in pools.values()}, key=lambda k: -(freq[k[0]] + freq[k[1]]))[:3000]
    n3 = 0
    for f in v3f:
        if time.time() > dl:
            break
        calls = [(f, sel("getPool(address,address,uint24)") + pad_addr(a) + pad_addr(b) + pad_int(fee)) for a, b in pairs for fee in FEES]
        rr = mc(evm, calls)
        k = 0
        for a, b in pairs:
            for fee in FEES:
                x = rr[k]
                k += 1
                if x and len(x) == 66 and word(x, 0):
                    pa = addr_word(x, 0).lower()
                    pools[pa] = {"pool": pa, "kind": "v3", "factory": f, "t0": a, "t1": b}
                    n3 += 1
    res["v3_pools_found"] = n3
    # ログを作らずに、enum_scan の同じ判定（残高の読み取り＋ swap の試算を両方向）にかける
    fake = [{"pools": [{"pool": p["pool"], "kind": p["kind"], "factory": p["factory"]} for p in g], "tokens": list(k)}
            for k, g in _group(pools).items()]
    E.MAX_PAIRS = 2500
    res["arb"] = E.arb_enum(key, c, evm, [], fake, max(60, dl - time.time() + sec * 0.5))
    res["rpc_calls"] = evm.calls
    return res


def _group(pools):
    g = {}
    for p in pools.values():
        g.setdefault(tuple(sorted((p["t0"], p["t1"]))), []).append(p)
    return g


def main():
    chains, conn, en = load("chains.json", {}), load("conn.json", {}), load("enum_scan.json", {})
    out = load("factory_scan.json", {})
    only = sys.argv[1] if len(sys.argv) > 1 else "all"
    sec = int(sys.argv[2]) if len(sys.argv) > 2 else 600
    roots = {}
    for name, qs in (("github_dex_roots.json", None), ("explorer_roots.json", ("UniswapV2Factory", "UniswapV3Factory", "PancakeFactory", "AlgebraFactory", "PairFactory"))):
        for k, v in load(name, {}).items():
            roots.setdefault(k, [])
            roots[k] += [x["address"] for x in v.get("roots", []) if qs is None or x.get("query") in qs]
    for k, r in en.items():
        for pr in (r.get("arb") or {}).get("pairs", []):
            roots.setdefault(k, [])
            roots[k] += [q["factory"] for q in pr["pools"] if q.get("factory")]
    todo = []
    for k, lst in roots.items():
        r = en.get(k) or {}
        incomplete = r.get("state") != "scanned" or not (r.get("pool_hist") or {}).get("complete")
        if k in chains and k in conn and conn[k].get("state") == "rpc_ok" and lst and (incomplete if only == "all" else k == only):
            todo.append((chains[k], conn[k], lst))
    print("chains", len(todo), flush=True)
    with ThreadPoolExecutor(24) as ex:
        for r in ex.map(lambda j: scan_chain(*j, sec), todo):
            out[r["key"]] = r
            if r.get("state") == "scanned":
                print(f"  {r['key']} {r['name']}: v2 工場 {r['v2_factories']}（池 {r['v2_pairs_total']}、読んだ {r['v2_pairs_read']}）v3 工場 {r['v3_factories']}（池 {r['v3_pools_found']}） "
                      f"アビトラ can {r['arb']['can']}/{r['arb']['candidates']}（試算 {r['arb']['examined']}）", flush=True)
            else:
                print(f"  {r['key']} {r['name']}: {r.get('state')} {r.get('reason')}", flush=True)
            save("factory_scan.json", out)
    sc = [r for r in out.values() if r.get("state") == "scanned"]
    print({"chains": len(sc), "can_chains": sum(1 for r in sc if r["arb"]["can"]), "pairs_can": sum(r["arb"]["can"] for r in sc),
           "candidates": sum(r["arb"]["candidates"] for r in sc), "unexamined": sum(r["arb"]["unexamined"] for r in sc)})


if __name__ == "__main__":
    main()
