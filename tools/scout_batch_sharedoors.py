"""写しのチェーン（PulseChain）で、預かり証（金庫・ステーキングの持分・cToken）の池の値段と、払い戻し・預け入れの差を実際に回して試す（12-25 earner-pc）。

なぜ：0xb8dffa030c13b4479dcd2adb35b448f098b45511 が、池で安い xSHIB を買って SHIB に払い戻し、36.7 万 PLS を取った（360 ブロック前でも同じ額）。
やり方：PulseX の組（WPLS が --floor 以上）のトークンに、中身の通貨を返す口（GETTERS）があり、その通貨も池にあるものを対にする。
仮の契約（state override の R.sol）に WPLS を持たせ、買う → 払い戻す（逆は 買う → 預ける）→ 売る を 1 回の eth_call で回し、戻った WPLS を読む。手数料つきトークンの目減りも実際の値で出る。ガスは引いていない。
仮の契約は先に (cd tools/scout_probe && forge build) で作る。読むだけ・送信なし。
使い方（clone の根で）: PYTHONUTF8=1 python tools/scout_batch_sharedoors.py --fact px1 --start 0 --n 2500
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
from scout_batch_copydoors import FACT, WPLS, mcall, num, pad  # noqa: E402
from scout_batch_copyv3 import addr  # noqa: E402

ME = "0x00000000000000000000000000000000000fb3f2"
GETTERS = ("asset()", "token()", "underlying()", "want()", "sushi()", "shib()", "stakedToken()", "stakingToken()", "baseToken()", "OHM()", "STAKED_TOKEN()", "UNDERLYING_ASSET_ADDRESS()", "dog()", "leash()", "bone()", "yam()", "crv()", "alpha()", "underlyingToken()")
OUT = (("redeem(uint256)", 0), ("withdraw(uint256)", 0), ("leave(uint256)", 0), ("burn(uint256)", 0), ("unstake(uint256)", 0), ("redeem(uint256,address,address)", 3), ("withdraw()", 1))
IN = (("mint(uint256)", 0), ("deposit(uint256)", 0), ("enter(uint256)", 0), ("stake(uint256)", 0), ("deposit(uint256,address)", 2), ("wrap(uint256)", 0))
AMTS = (3_000, 50_000)


def sel(sig):
    h = keccak.new(digest_bits=256)
    h.update(sig.encode())
    return h.digest()[:4]


def quick(reqs):
    p = subprocess.run([sys.executable, "tools/rpc_quick.py", "pls", "--file", "-"], input=json.dumps({"calls": reqs}), capture_output=True, text=True, encoding="utf-8")
    return json.loads(p.stdout)["calls"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fact", choices=("px1", "px2"), default="px1")
    ap.add_argument("--start", type=int, default=0)
    ap.add_argument("--n", type=int, default=2500)
    ap.add_argument("--floor", type=float, default=20_000)
    ap.add_argument("--code", default="tools/scout_probe/out/R.sol/R.json")
    a = ap.parse_args()
    f = next(x[1] for x in FACT if x[0] == a.fact)
    ps = [addr(x) for x in mcall("pls", [(f, "0x1e3dd18b" + pad(i)) for i in range(a.start, a.start + a.n)], 600) if num(x)]
    r = mcall("pls", [(p, s) for p in ps for s in ("0x0dfe1681", "0xd21220a7", "0x0902f1ac")], 600)
    toks = {}
    for i, p in enumerate(ps):
        t0, t1, rs = addr(r[3 * i]), addr(r[3 * i + 1]), r[3 * i + 2]
        if WPLS in (t0, t1) and rs and (num(rs) if t0 == WPLS else num(rs, 1)) >= a.floor * 1e18:
            toks[t1 if t0 == WPLS else t0] = p
    names = list(toks)
    code = json.loads(Path(a.code).read_text())["deployedBytecode"]["object"]
    reqs = [{"method": "eth_call", "params": [{"to": ME, "gas": hex(45_000_000), "data": "0x" + (sel("und(address[],bytes4[])") + encode(["address[]", "bytes4[]"], [names[i:i + 60], [sel(x) for x in GETTERS]])).hex()},
                                              "latest", {ME: {"code": code}}]} for i in range(0, len(names), 60)]
    pair, lost = set(), 0
    for i, x in enumerate(quick(reqs[:58])):
        part, v = names[60 * i:60 * i + 60], x.get("result")
        if not isinstance(v, str) or len(v) < 130:
            lost += len(part)
            continue
        got = decode(["address[]"], bytes.fromhex(v[2:]))[0]
        pair |= {(t, u.lower()) for k, t in enumerate(part) for u in got[k * len(GETTERS):(k + 1) * len(GETTERS)] if int(u, 16) >> 60}
    if lost:
        print("!! 中身の口を読めなかったトークン", lost)
    und = sorted({u for _, u in pair if u != WPLS})
    fs = [x for x in FACT if x[0].startswith("px")]
    r = mcall("pls", [(x[1], "0xe6a43905" + pad(u) + pad(WPLS)) for u in und for x in fs], 400)
    cand = [(u, addr(x)) for (u, _), x in zip([(u, x) for u in und for x in fs], r) if num(x)]
    best = {}
    for (u, p), x in zip(cand, mcall("pls", [(WPLS, "0x70a08231" + pad(p)) for _, p in cand], 400)):
        if (num(x) or 0) > max(a.floor * 1e18, best.get(u, (0,))[0]):
            best[u] = (num(x), p)
    todo = sorted((s, u) for s, u in pair if u in best and s != u)
    print(f"{a.fact} {a.start}〜：トークン {len(names)}・中身の通貨を返すもの {len(pair)}・両方が池にある対 {len(todo)}", flush=True)
    slot = keccak.new(digest_bits=256, data=bytes.fromhex(pad(ME) + pad(3))).hexdigest()      # WPLS（WETH9 の写し）の balanceOf は 3 番
    ov = {ME: {"code": code}, WPLS: {"stateDiff": {"0x" + slot: "0x" + pad(10 ** 26)}}}
    jobs = [("払い戻す", s, u, (s, toks[s], u, best[u][1], s), OUT) for s, u in todo] + [("預ける", s, u, (u, best[u][1], s, toks[s], s), IN) for s, u in todo]
    reqs, idx = [], []
    for way in (OUT, IN):
        js = [j for j in jobs if j[4] is way]
        for i in range(0, len(js), 4):
            part = js[i:i + 4]
            d = sel("many((address,address,address,address,address)[],uint256[],bytes4[],uint8[])") + encode(
                ["(address,address,address,address,address)[]", "uint256[]", "bytes4[]", "uint8[]"], [[j[3] for j in part], [x * 10 ** 18 for x in AMTS], [sel(s) for s, _ in way], [k for _, k in way]])
            reqs.append({"method": "eth_call", "params": [{"to": ME, "data": "0x" + d.hex(), "gas": hex(49_000_000)}, "latest", ov]})
            idx.append(part)
    if len(reqs) > 55:
        print("!! 呼び出しが多いので始めの 55 だけ（残り", len(reqs) - 55, "）")
    rows, bad, went = [], 0, 0
    for part, x in zip(idx, quick(reqs[:55])):
        v = x.get("result")
        if not isinstance(v, str) or len(v) < 130:
            bad += len(part)
            print("!! 読めない", str(x.get("error"))[:120])
            continue
        got = decode(["uint256[]"], bytes.fromhex(v[2:]))[0]
        m = len(got) // len(part)
        for i, j in enumerate(part):
            for k in range(m):
                w = got[i * m + k]
                if w:
                    went += 1
                    amt = AMTS[k // len(j[4])]
                    rows.append((w / 1e18 - amt, amt, j[0], j[4][k % len(j[4])][0], j[1], j[2]))
    rows.sort(reverse=True)
    print(f"## 最後まで回った {went}・読めなかった対 {bad}・プラス {sum(x[0] > 0 for x in rows)}")
    for x in rows[:12]:
        print(f"| {x[0]:,.0f} | 入れる {x[1]:,} | {x[2]} {x[3]} | {x[4]} | {x[5]} |")


if __name__ == "__main__":
    main()
