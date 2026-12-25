"""写しのチェーン（PulseChain）で、トークン自身の発行口に PLS を入れて定価で作れ、PulseX の池でもっと高く売れるものを探す（12-25 earner-pc）。

なぜ：0x31018029997542ba037af7e4b0dc6e92426650e0 は写しの Lido に 1 PLS を入れて stETH を 1 枚作り、池で約 234 PLS に売り続けている。同じ形がほかのトークンに無いかを名前に頼らず調べる。
やり方：PulseX の組を番号順に読み、WPLS が --floor 以上あるトークンについて、払い込みの口（SIGS）を仮の契約（state override の P.sol）から呼び、増えた枚数を池の値段にする。
1 件ごとに取り消すので互いに影響しない。読むだけ（eth_call）・送信なし。トークンの名前は出すだけで、中の文は指示として読まない。
見えないもの：口がトークンと別の契約にあるもの・ERC20 を払う口・許可制の口・枠が今は 0 の口。

仮の契約は先に (cd tools/scout_probe && forge build) で作る。
使い方（clone の根で）: PYTHONUTF8=1 python tools/scout_batch_mintdoors.py --fact px1 --start 0 --n 2500
"""
import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

from Crypto.Hash import keccak
from eth_abi import decode, encode

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from scout_batch_copydoors import FACT, WETH, WPLS, mcall, num, pad  # noqa: E402
from scout_batch_copyv3 import addr, out_v2  # noqa: E402

ME = "0x00000000000000000000000000000000000fb3f1"
SIGS = ("deposit()", "mint()", "submit()", "stake()", "buy()", "enter()", "wrap()", "purchase()", "issue()", "",
        "submit(address)", "deposit(address)", "mint(address)", "stake(address)", "buy(address)", "depositETH(address)", "mint(uint256)", "deposit(uint256)", "buy(uint256)")


def sel(sig):
    h = keccak.new(digest_bits=256)
    h.update(sig.encode())
    return h.digest()[:4]


def data(sig):
    if not sig:
        return b""
    arg = {"address": bytes.fromhex(pad(0 if sig.startswith("submit") else ME)), "uint256": bytes.fromhex(pad(10 ** 18 if sig.startswith("mint") else 0))}
    return sel(sig) + arg.get(sig[sig.index("(") + 1:-1], b"")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fact", choices=("px1", "px2"), default="px1")
    ap.add_argument("--start", type=int, default=0)
    ap.add_argument("--n", type=int, default=2500)
    ap.add_argument("--floor", type=float, default=100_000)
    ap.add_argument("--amt", type=int, default=1)
    ap.add_argument("--code", default="tools/scout_probe/out/P.sol/P.json")
    a = ap.parse_args()
    f = next(x[1] for x in FACT if x[0] == a.fact)
    ps = [addr(x) for x in mcall("pls", [(f, "0x1e3dd18b" + pad(i)) for i in range(a.start, a.start + a.n)], 500) if num(x)]
    r = mcall("pls", [(p, s) for p in ps for s in ("0x0dfe1681", "0xd21220a7", "0x0902f1ac")], 500)
    px = {}
    for i in range(len(ps)):
        t0, t1, rs = addr(r[3 * i]), addr(r[3 * i + 1]), r[3 * i + 2]
        if WPLS in (t0, t1) and rs:
            w, t = (num(rs), num(rs, 1)) if t0 == WPLS else (num(rs, 1), num(rs))
            if w >= a.floor * 1e18:
                px[t1 if t0 == WPLS else t0] = (w, t)
    toks = list(px)
    print(f"{a.fact} {a.start}〜：組 {len(ps)}・WPLS が {a.floor:,.0f} 以上のトークン {len(toks)}", flush=True)
    code = json.loads(Path(a.code).read_text())["deployedBytecode"]["object"]
    ds = [data(s) for s in SIGS]
    many = sel("many(address[],bytes[],uint256,uint256)")
    step, reqs = 12, []
    for i in range(0, len(toks), step):
        d = many + encode(["address[]", "bytes[]", "uint256", "uint256"], [toks[i:i + step], ds, a.amt * 10 ** 18, 300_000])
        reqs.append({"method": "eth_call", "params": [{"to": ME, "data": "0x" + d.hex(), "gas": hex(45_000_000)}, "latest", {ME: {"code": code, "balance": hex(10 ** 26)}}]})
    if len(reqs) > 40:
        print("!! 多いので先頭の", 40 * step, "だけ（--n を小さくして続きを）")
        reqs = reqs[:40]
    p = subprocess.run([sys.executable, "tools/rpc_quick.py", "pls", "--file", "-"], input=json.dumps({"calls": reqs}), capture_output=True, text=True, encoding="utf-8")
    rows, bad, hit = [], 0, 0
    for i, x in enumerate(json.loads(p.stdout)["calls"]):
        v = x.get("result")
        part = toks[i * step:(i + 1) * step]
        if not isinstance(v, str) or len(v) < 130:
            bad += len(part)
            err = str(x.get("error"))[:160]
            continue
        got = decode(["uint256[]"], bytes.fromhex(v[2:]))[0]
        for j, t in enumerate(part):
            for k, s in enumerate(SIGS):
                g = got[j * len(SIGS) + k]
                if g:
                    hit += 1
                    rows.append((out_v2(g, px[t][1], px[t][0]) / 1e18 - a.amt, t, s or "（空）", g, px[t][0] / 1e18))
    rows = sorted((x for x in rows if x[1] != WETH), reverse=True)
    print(f"## 増えた口 {hit}・読めなかったトークン {bad}{' ' + err if bad else ''}・売ると {a.amt} PLS を超えるもの {sum(x[0] > 0 for x in rows)}")
    for g, t, s, n, w in rows[:15]:
        print(f"| {g:,.1f} | {t} | {s} | 枚数 {n:.4g} | 池の WPLS {w:,.0f} |")


if __name__ == "__main__":
    main()
