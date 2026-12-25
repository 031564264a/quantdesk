"""偵察役：1 つのチェーンの V2 型の取引所を工場から全部読み、取引所どうしに残った差（輪）を状態だけで数える（12-26 scout-pc）。

なぜ：KCC で、数日前まで取引 0 本だった 0xf0a9bfa8… が、忘れられた 19 の取引所のあいだに残った差を 27 本の輪で取っていた（earners/kcs-0xf0a9bfa8）。
流し見は人の多いチェーンに偏るので、だれも回っていないチェーンの差は状態を読まないと見えない。
起点の通貨（ラップした native・USDT など）から 2〜4 本の池を通って戻る輪の、いちばん良い額での残りを出す。
**手数料は全部 --fee（既定 0.3%）と仮定**。ガス・送ると減るトークン・売れないトークンは入っていないので、出た輪は必ず eth_call か受領書で確かめる。
読むだけ。RPC は tools/rpc_quick.py（公開ノード）だけ。読めなかった池は数えて出す（0 件とは書かない）。

使い方（clone の根で）:
  PYTHONUTF8=1 python tools/scout_batch_v2gaps.py kcs --factories 0x…,0x… --base WKCS=0x…:1,USDT=0x…:0.368 [--min 0.02] [--out x.json]
  … --sim 3000 を付けると、計算で残りのある輪を契約の上書きつき eth_call で動かし、本当に増える分だけを出す（V2Loop.sol）
  （--base の「:」の後は native 何枚分か。小数 18 桁でない通貨は :価値:桁 と書く）
"""
import argparse
import collections
import concurrent.futures as cf
import json
import math
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
MC = "0xca11bde05977b3631167028862be2a173976ca11"


SEL_MANY = "0x8c485b2c"  # many(address,uint256[],address[][])（tools/scout_probe/V2Loop.sol）


def rpc(chain, params, tries=4):
    """eth_call を 1 つ。読めなければ None。"""
    for _ in range(tries):
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            json.dump({"id": "v2gaps", "chain": chain, "txs": [], "calls": [{"method": "eth_call", "params": params}]}, f)
        try:
            p = subprocess.run([sys.executable, os.path.join(HERE, "rpc_quick.py"), chain, "--file", f.name], capture_output=True, timeout=90)
            r = json.loads(p.stdout.decode("utf-8", "replace"))["calls"][0].get("result")
            if isinstance(r, str) and len(r) > 2:
                return r
        except (ValueError, KeyError, IndexError, subprocess.TimeoutExpired):
            pass
        finally:
            os.unlink(f.name)
    return None


def multi(chain, calls, size=400, workers=6):
    """calls: [(番地, データ)] → bytes か None の並び。Multicall3 の aggregate3 でまとめる。"""
    from eth_abi import decode, encode

    def one(part):
        data = "0x82ad56cb" + encode(["(address,bool,bytes)[]"], [[(t, True, bytes.fromhex(d[2:])) for t, d in part]]).hex()
        r = rpc(chain, [{"to": MC, "data": data}, "latest"])
        if r is None:
            return [None] * len(part)
        return [b if ok and b else None for ok, b in decode(["(bool,bytes)[]"], bytes.fromhex(r[2:]))[0]]
    parts = [calls[i:i + size] for i in range(0, len(calls), size)]
    with cf.ThreadPoolExecutor(workers) as ex:
        return [x for p in ex.map(one, parts) for x in p]


def step(rin, rout, fee):
    """1 つの池：出る額 = a*x / (b + c*x) の (a, b, c)。"""
    f = 1 - fee
    return f * rout, rin, f


def chain_of(p, q):
    """2 つの (a, b, c) をつなぐ。"""
    return p[0] * q[0], p[1] * q[1], q[1] * p[2] + q[2] * p[0]


def best(p):
    """いちばん良い入れる額と残り。差が無ければ (0, 0)。"""
    a, b, c = p
    if a <= b:
        return 0.0, 0.0
    return (math.sqrt(a * b) - b) / c, (math.sqrt(a) - math.sqrt(b)) ** 2 / c


def cycles(pools, base, fee, depth=4):
    """pools: [(番地, t0, t1, r0, r1)]。base から 2〜depth 本で base に戻る輪を [(残り, 入れる額, 道)] で返す。"""
    adj = collections.defaultdict(list)
    for ad, t0, t1, r0, r1 in pools:
        adj[t0].append((t1, ad, step(r0, r1, fee)))
        adj[t1].append((t0, ad, step(r1, r0, fee)))
    back = {t for t, _, _ in adj[base]}
    out = []

    def go(tok, cur, path, used):
        for nxt, ad, s in adj[tok]:
            if ad in used:
                continue
            c = chain_of(cur, s) if cur else s
            if nxt == base:
                if len(path) >= 1:
                    x, gain = best(c)
                    if gain > 0:
                        out.append((gain, x, path + [(ad, nxt)]))
                continue
            if any(nxt == t for _, t in path) or len(path) + 1 >= depth:
                continue
            if len(path) + 2 == depth and nxt not in back:
                continue
            go(nxt, c, path + [(ad, nxt)], used | {ad})
    go(base, None, [], frozenset())
    return sorted(out, key=lambda z: -z[0])


def greedy(cyc):
    """同じ池を 2 度使わない輪だけを、残りの大きい順に取る（足し算の二重数えを防ぐ）。"""
    used, out = set(), []
    for g, x, path in cyc:
        ps = {a for a, _ in path}
        if ps & used:
            continue
        used |= ps
        out.append((g, x, path))
    return out


def simulate(chain, wrapped, cyc, size=16, workers=8):
    """輪を 1 つずつ、契約を置かずに（状態の上書き）動かした時の増えた枚数。読めなければ None、増えなければ 0。"""
    from eth_abi import decode, encode
    code = "0x" + open(os.path.join(HERE, "scout_probe", "V2Loop.hex")).read().strip()
    me = "0x00000000000000000000000000000000005c0a71"

    def one(part):
        data = SEL_MANY + encode(["address", "uint256[]", "address[][]"],
                                 [wrapped, [int(x) for _, x, _ in part], [[y for h in p for y in h] for _, _, p in part]]).hex()
        r = rpc(chain, [{"from": "0x00000000000000000000000000000000000000aa", "to": me, "data": data}, "latest",
                        {me: {"code": code, "balance": hex(10 ** 27)}}])
        return [None] * len(part) if r is None else list(decode(["uint256[]"], bytes.fromhex(r[2:]))[0])
    parts = [cyc[i:i + size] for i in range(0, len(cyc), size)]
    with cf.ThreadPoolExecutor(workers) as ex:
        return [y for z in ex.map(one, parts) for y in z]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("chain")
    ap.add_argument("--factories", required=True)
    ap.add_argument("--base", required=True)
    ap.add_argument("--fee", type=float, default=0.003)
    ap.add_argument("--min", type=float, default=0.02)
    ap.add_argument("--depth", type=int, default=4)
    ap.add_argument("--out", default="")
    ap.add_argument("--sim", type=int, default=0, help="base の 1 つ目（ラップした native）の輪を、この数まで契約の上書きつき eth_call で動かす")
    a = ap.parse_args()
    ad = lambda b: "0x" + b[-20:].hex() if b and len(b) >= 32 else None  # noqa: E731
    num = lambda b: int.from_bytes(b[:32], "big") if b and len(b) >= 32 else None  # noqa: E731
    facs = a.factories.lower().split(",")
    ns = [num(x) for x in multi(a.chain, [(f, "0x574f2ba3") for f in facs])]
    q = [(f, "0x1e3dd18b" + i.to_bytes(32, "big").hex()) for f, m in zip(facs, ns) if m for i in range(m)]
    got = multi(a.chain, q)
    fac = {ad(b): f for (f, _), b in zip(q, got) if ad(b)}
    pairs = list(fac)
    r = multi(a.chain, [(p, s) for p in pairs for s in ("0x0dfe1681", "0xd21220a7", "0x0902f1ac")])
    pools, bad = [], 0
    for i, p in enumerate(pairs):
        t0, t1, rs = r[3 * i:3 * i + 3]
        if not (t0 and t1 and rs and len(rs) >= 64):
            bad += 1
            continue
        r0, r1 = int.from_bytes(rs[:32], "big"), int.from_bytes(rs[32:64], "big")
        if r0 > 1000 and r1 > 1000:
            pools.append((p, ad(t0), ad(t1), r0, r1))
    print("工場ごとの池の数", dict(zip(facs, ns)), "番地の読めなかった池", len(q) - len(pairs), "中身の読めなかった池", bad, "中身のある池", len(pools), flush=True)
    if a.out:
        json.dump({"pools": pools, "factory": fac}, open(a.out, "w"))
    if a.sim:
        w = a.base.split(",")[0].split("=")[1].split(":")[0].lower()
        cy = [c for c in cycles(pools, w, a.fee, a.depth) if c[0] >= a.min * 1e18]
        n = len(cy)
        cy = cy[:a.sim]
        r = simulate(a.chain, w, cy)
        ok = sorted([(g, x, p) for g, (_, x, p) in zip(r, cy) if g], key=lambda z: -z[0])
        keep = greedy(ok)
        print("計算で下限以上の輪", n, "試した", len(cy), "読めない", sum(x is None for x in r), "プラス", len(ok),
              "池の重ならない輪", len(keep), "残りの合計（native 枚）", round(sum(g for g, _, _ in keep) / 1e18, 5))
        for g, x, p in keep[:15]:
            print("%.5f 入れる %.4g %s" % (g / 1e18, x / 1e18, " → ".join("%s[%s]" % (t, y) for y, t in p)))
        return
    allc = []
    for part in a.base.split(","):
        name, v = part.split("=")
        w = v.split(":")
        val, dec = float(w[1]), int(w[2]) if len(w) > 2 else 18
        cy = [(g / 10 ** dec * val, x / 10 ** dec, [(name, w[0].lower())] + pa) for g, x, pa in cycles(pools, w[0].lower(), a.fee, a.depth)]
        allc += [c for c in cy if c[0] >= a.min]
        print(name, "輪", len(cy), "うち下限以上", sum(c[0] >= a.min for c in cy), flush=True)
    allc.sort(key=lambda z: -z[0])
    keep = greedy([(g, x, p[1:]) for g, x, p in allc])
    start = {tuple(x for x, _ in p[1:]): p[0][0] for _, _, p in allc}
    print("池の重ならない輪", len(keep), "残りの合計（native 枚）", round(sum(g for g, _, _ in keep), 4))
    for g, x, p in keep[:40]:
        print("%.4f 入れる %.5g %s" % (g, x, start[tuple(y for y, _ in p)]), " → ".join("%s[%s]" % (t[:10], y[:10]) for y, t in p))


if __name__ == "__main__":
    main()
