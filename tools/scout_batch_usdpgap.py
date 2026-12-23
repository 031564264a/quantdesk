"""偵察役：HyperEVM の USDp（Parallel V3。USDe と 1:1・手数料 0 で作る・戻す）と DEX の値段の差を、ブロックごとに読む（12-24 scout-pc。読むだけ・公開ノード）。

A＝USDT0 で USDe を買い、USDp を作って売る。B＝USDp を買い、USDe に戻して売る。値は今の刻みの流動性だけで計算した取り分（USDT0、ガスの前）。
刻みをまたぐ分は入らない。最後は必ず本物の試算で確かめる。
使い方：PYTHONUTF8=1 python tools/scout_batch_usdpgap.py <出力.json> <ブロック,ブロック,…|始め:終わり:間隔>
"""
import json
import os
import subprocess
import sys

from eth_abi import decode, encode

HERE = os.path.dirname(os.path.abspath(__file__))
MC = "0xca11bde05977b3631167028862be2a173976ca11"
PP = "0x13b6af5fd69f81d33d5b80d745074fb7bc3aa507"  # ProjectX USDT0/USDp 0.01%（token0 が USDT0）
PE = "0xb0588a09096f1029b25d14f788a480044d8c546b"  # HyperSwap USDe/USDT0 0.01%（token0 が USDe）
FEE = 0.0001


def quick(chain, calls):
    out = []
    for i in range(0, len(calls), 50):
        part = calls[i:i + 50]
        p = subprocess.run([sys.executable, os.path.join(HERE, "rpc_quick.py"), chain, "--file", "-"],
                           input=json.dumps({"calls": [{"method": m, "params": a} for m, a in part]}).encode(),
                           capture_output=True, env=dict(os.environ, PYTHONUTF8="1"))
        try:
            r = [c.get("result") for c in json.loads(p.stdout)["calls"]]
        except Exception:  # noqa: BLE001
            r = []
        out += r + [None] * (len(part) - len(r))
    return out


def best(s_sell, l_sell, s_buy, l_buy):
    """売る側・買う側の sqrt(USDT0 の生の値 / トークンの生の値) と流動性から、いちばん大きい取り分（USDT0）と量。"""
    g = 1 - FEE
    if s_sell * s_sell * g * g <= s_buy * s_buy or not l_sell or not l_buy:
        return 0.0, 0.0
    lo, hi = s_buy, s_sell / 1.0
    for _ in range(80):
        x = (lo + hi) / 2                      # 買った後の s
        q = l_buy * (1 / s_buy - 1 / x)
        y = 1 / (1 / s_sell + q * g / g / l_sell)   # 売った後の s（手数料は受け取りの側で見る）
        if y * y * g * g > x * x:
            lo = x
        else:
            hi = x
    q = l_buy * (1 / s_buy - 1 / lo)
    y = 1 / (1 / s_sell + q / l_sell)
    return (l_sell * (s_sell - y) * g - l_buy * (lo - s_buy) / g) / 1e6, q / 1e18


def main():
    spec = sys.argv[2]
    if ":" in spec:
        a, b, c = map(int, spec.split(":"))
        blocks = list(range(a, b, c))
    else:
        blocks = [int(x) for x in spec.split(",")]
    sel = [(PP, "3850c7bd"), (PP, "1a686502"), (PE, "3850c7bd"), (PE, "1a686502")]
    data = "0x82ad56cb" + encode(["(address,bool,bytes)[]"], [[(a, True, bytes.fromhex(d)) for a, d in sel]]).hex()
    res = quick("hyperevm", [("eth_call", [{"to": MC, "data": data}, hex(b)]) for b in blocks])
    rows = []
    for b, r in zip(blocks, res):
        try:
            x = [int.from_bytes(y[1][:32], "big") for y in decode(["(bool,bytes)[]"], bytes.fromhex(r[2:]))[0]]
            sp = 2 ** 96 / x[0]
            se = x[2] / 2 ** 96
            rows.append([b, best(sp, x[1], se, x[3]), best(se, x[3], sp, x[1]), sp * sp * 1e12, se * se * 1e12])
        except Exception:  # noqa: BLE001
            rows.append([b, None, None, None, None])
    json.dump(rows, open(sys.argv[1], "w", encoding="utf8"))
    ok = [r for r in rows if r[1]]
    print("読めた", len(ok), "/", len(rows))
    for r in ok if len(ok) <= 80 else [r for r in ok if max(r[1][0], r[2][0]) > 0.05]:
        print(r[0], "A %.3f(%.0f) B %.3f(%.0f) USDp %.6f USDe %.6f" % (*r[1], *r[2], r[3], r[4]))


if __name__ == "__main__":
    main()
