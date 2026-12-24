"""偵察役：止まっている貸し借り（Aave 型の paused・Compound 型の seizeGuardianPaused など）を全チェーンで並べ、止まった市場に残る借金を出す（2026-12-25 scout-pc）。

なぜ：停止中は割れた借り手がたまり、再開した瞬間に一度に開く（rsk の Sovryn、XDC の Silo V3 は開いて 5 時間 48 分後に 1 者が +216 USDC）。
「止まっている＝取れない」と閉じると、再開を誰も見ない。停止を回り道する方法は探さない。再開後に普通の清算を呼べる所だけを並べる。
読むだけ。RPC は tools/rpc_quick.py（公開ノード）の Multicall3 だけ。額は市場自身の値段の係での額（DEX の売値ではない）。
使い方（clone の根で）: git archive -o x.zip origin/wiki status/llama_survey && PYTHONUTF8=1 python tools/scout_batch_pausedlend.py x.zip [--chains a,b] [--out x.json]
"""
import argparse
import collections
import concurrent.futures as cf
import importlib.util
import json
import os
import sys

from eth_utils import keccak

HERE = os.path.dirname(os.path.abspath(__file__))
_s = importlib.util.spec_from_file_location("so", os.path.join(HERE, "scout_batch_staleoracle_survey.py"))
so = importlib.util.module_from_spec(_s)
_s.loader.exec_module(so)


def sel(sig):
    return keccak(text=sig)[:4].hex()


def word(x, i=0):
    """(成功, bytes) の i 番目の 32 バイト → 整数"""
    return int.from_bytes(x[1][32 * i:32 * i + 32], "big") if x and x[0] and len(x[1]) >= 32 * (i + 1) else None


def pad(a):
    return a[2:].rjust(64, "0")


def aave_flags(cfg):
    """設定の値 → (動いているか, 凍結, 停止)。56・57・60 ビット目（V2 は 60 が無いので 0）"""
    return bool(cfg >> 56 & 1), bool(cfg >> 57 & 1), bool(cfg >> 60 & 1)


def debt_token(x):
    """getReserveData の答え → 変動の借金のトークン。V3 は 15 語で 10 番目、V2 は 12 語で 9 番目"""
    if not x or not x[0]:
        return None
    n = len(x[1]) // 32
    i = 10 if n >= 15 else 9 if n == 12 else None
    return None if i is None else "0x" + x[1][32 * i + 12:32 * i + 32].hex()


def aave(chain, addrs):
    r = so.scan_chain(chain, addrs)
    if not r:
        return [], r is None
    pools = [(p, orc, [a for a, _ in st]) for p, (orc, st) in r.items()]
    flat = [(p, orc, a) for p, orc, rs in pools for a in rs]
    d = so.multicall(chain, [(p, sel("getReserveData(address)") + pad(a)) for p, _, a in flat])
    pp = so.multicall(chain, [(p, sel("paused()")) for p, _, _ in pools])
    pool_paused = {p: word(x) == 1 for (p, _, _), x in zip(pools, pp)}
    dt = [debt_token(x) for x in d]
    q = []
    for (p, orc, a), t in zip(flat, dt):
        q += [(t or a, sel("totalSupply()") if t else sel("symbol()")), (orc, so.SEL_PRICE + pad(a)), (a, sel("decimals()"))]
    v = so.multicall(chain, q)
    out = collections.defaultdict(lambda: {"kind": "aave", "paused": 0, "debt_paused": 0.0, "debt_all": 0.0, "n": 0})
    for i, (p, orc, a) in enumerate(flat):
        row = out[p]
        row["pool_paused"], row["n"] = pool_paused[p], row["n"] + 1
        cfg = word(d[i])
        debt, px, dec = (word(x) for x in v[3 * i:3 * i + 3])
        val = debt * px / 10 ** dec if dt[i] and debt and px and dec is not None and dec < 37 else 0
        row["debt_all"] += val
        if cfg is not None and aave_flags(cfg)[2] or pool_paused[p]:
            row["paused"] += 1
            row["debt_paused"] += val
    return [dict(chain=chain, addr=p, **row) for p, row in out.items()], False


def comp(chain, addrs):
    r = so.scan_chain_comp(chain, addrs)
    if not r:
        return []
    ks = list(r)
    q = [(k, sel(g)) for k in ks for g in ("seizeGuardianPaused()", "protocolPaused()", "paused()")]
    g = so.multicall(chain, q)
    ms = [(k, m) for k in ks for m, *_ in r[k][1]]
    # Venus 型：actionPaused(市場, 動作)。4＝SEIZE（担保の側）、5＝LIQUIDATE（借金の側）
    ap = so.multicall(chain, [(k, sel("actionPaused(address,uint8)") + pad(m) + "%064x" % n) for k, m in ms for n in (4, 5)])
    px = so.multicall(chain, [(r[k][0], so.SEL_UPRICE + pad(m)) for k, m in ms])
    act = {km: (word(ap[2 * i]) == 1, word(ap[2 * i + 1]) == 1, word(px[i])) for i, km in enumerate(ms)}
    out = []
    for i, k in enumerate(ks):
        whole = any(word(x) == 1 for x in g[3 * i:3 * i + 3])
        row = {"chain": chain, "addr": k, "kind": "comp", "pool_paused": whole, "n": len(r[k][1]), "paused": 0, "debt_paused": 0.0, "debt_all": 0.0}
        for m, _st, b, _c in r[k][1]:
            s, l, p = act[(k, m)]
            val = (b or 0) * (p or 0) / 1e36
            row["debt_all"] += val
            if whole or s or l:
                row["paused"] += 1
                row["debt_paused"] += val
        out.append(row)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("zip")
    ap.add_argument("--chains", default="")
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    by = collections.defaultdict(dict)
    for chain, slug, tvl, addr in so.rows_from_zip(a.zip):
        by[chain].setdefault(addr, (slug, tvl))
    want = [c for c in a.chains.split(",") if c] or sorted(by)

    def one(c):
        ad = sorted(by[c])
        x, un = aave(c, ad)
        return x + (comp(c, ad) if not un else []), un

    rows, unread = [], []
    with cf.ThreadPoolExecutor(6) as ex:
        for c, (x, un) in zip(want, ex.map(one, want)):
            rows += x
            if un:
                unread.append(c)
    for r in rows:
        r["name"] = by[r["chain"]].get(r["addr"], ("（番地の係から）", 0))[0]
    if a.out:
        json.dump({"rows": rows, "unread": unread}, open(a.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    for r in sorted(rows, key=lambda r: -r["debt_paused"]):
        if r["paused"]:
            print(r["kind"], r["chain"], r["name"], r["addr"], "全体停止" if r["pool_paused"] else "", f"停止 {r['paused']}/{r['n']} 停止の借金 {r['debt_paused']:.6g} 全部の借金 {r['debt_all']:.6g}")
    print("型", collections.Counter(r["kind"] for r in rows), "停止あり", sum(1 for r in rows if r["paused"]), "読めないチェーン", len(unread), unread)


if __name__ == "__main__":
    sys.exit(main())
