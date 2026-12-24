"""偵察役：BentoBox／DegenBox 型の貸し借り（Abracadabra の Cauldron・Sushi の Kashi）を読む（12-24 scout-pc）。

読むだけ。tools/rpc_quick.py（公開ノード）を使う。ログの幅が広くても答えるノードがあるチェーン向け（arbitrum は 1,000 万ブロックずつで通った）。
  boxes <チェーン> <箱の番地> <始め> <終わり> <幅>       LogDeploy から組を並べ、借金・担保・「箱の中の実物」を出す
  users <チェーン> <組の番地> <始め> <終わり> <幅>       LogBorrow から借り手を全部集め、割れる値段の近い順に出す（見えた借金と総借金を並べる）
落とし穴：担保は持ち分の数。totals(担保) の実物 ÷ 持ち分と、担保.balanceOf(箱) の両方を見る（箱が空だと清算しても引き出せない）。
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from eth_abi import decode, encode  # noqa: E402
from eth_utils import keccak  # noqa: E402
from scout_batch_sigscan import quick  # noqa: E402

MC = "0xcA11bde05977b3631167028862bE2a173976CA11"


def topic(s):
    return "0x" + bytes(keccak(text=s)).hex()


def sel(s):
    return bytes(keccak(text=s))[:4]


def one(f, a):
    return sel(f) + encode(["address"], [a])


def words(b):
    return [int.from_bytes(b[i:i + 32], "big") for i in range(0, len(b) // 32 * 32, 32)]


def agg(chain, items, blk="latest", n=400):
    out, parts = [], [items[i:i + n] for i in range(0, len(items), n)]
    for j in range(0, len(parts), 50):
        some = parts[j:j + 50]
        res = quick(chain, [("eth_call", [{"to": MC, "data": "0x" + (sel("tryAggregate(bool,(address,bytes)[])")
                    + encode(["bool", "(address,bytes)[]"], [False, x])).hex()}, blk]) for x in some])
        for x, r in zip(some, res):
            out += [(False, b"")] * len(x) if r is None else list(decode(["(bool,bytes)[]"], bytes.fromhex(r[2:]))[0])
    return out


def scan(chain, addr, top, a, b, step):
    rng, got = [(x, min(x + step - 1, b)) for x in range(a, b, step)], []
    for _ in range(2):
        bad = []
        for i in range(0, len(rng), 8):
            part = rng[i:i + 8]
            for z, r in zip(part, quick(chain, [("eth_getLogs", [{"address": addr, "fromBlock": hex(p), "toBlock": hex(q), "topics": [top]}]) for p, q in part])):
                if r is None:
                    bad.append(z)
                else:
                    got += r
        rng = bad
        if not bad:
            break
    print("読めない区間", len(rng))
    return got


def boxes(chain, box, a, b, step):
    cl = sorted({"0x" + x["topics"][2][-40:] for x in scan(chain, box, topic("LogDeploy(address,bytes,address)"), a, b, step)})
    F = ["magicInternetMoney()", "asset()", "collateral()", "totalBorrow()", "totalCollateralShare()", "updateExchangeRate()", "bentoBox()"]
    r = agg(chain, [(q, sel(f)) for q in cl for f in F])
    print("組", len(cl))
    for i, q in enumerate(cl):
        d = dict(zip(F, [words(v[1]) if v[0] else None for v in r[i * 7:i * 7 + 7]]))
        if not d["totalBorrow()"] or not d["collateral()"] or not d["totalBorrow()"][0]:
            continue
        k, bb = "0x%040x" % d["collateral()"][0], "0x%040x" % (d["bentoBox()"] or [0])[0]
        z = agg(chain, [(k, sel("symbol()")), (k, sel("decimals()")), (bb, one("totals(address)", k)), (k, one("balanceOf(address)", bb))])
        t, dec = words(z[2][1]) or [0, 0], (words(z[1][1]) or [18])[0]
        print(q, "借(1e18)", round(d["totalBorrow()"][0] / 1e18, 2), "担保", k, z[0][1][64:96].strip(b"\0"),
              "持ち分", round((d["totalCollateralShare()"] or [0])[0] / 10 ** dec, 4), "箱の帳簿", [round(x / 10 ** dec, 4) for x in t[:2]],
              "箱の実物", round((words(z[3][1]) or [0])[0] / 10 ** dec, 4), "値段の係", "動く" if d["updateExchangeRate()"] else "失敗")


def users(chain, q, a, b, step):
    us = sorted({"0x" + x["topics"][1][-40:] for x in scan(chain, q, topic("LogBorrow(address,address,uint256,uint256)"), a, b, step)})
    g = [words(v[1]) for v in agg(chain, [(q, sel(f)) for f in ("totalBorrow()", "updateExchangeRate()", "COLLATERIZATION_RATE()")])]
    r = agg(chain, [(q, one(f, u)) for u in us for f in ("userBorrowPart(address)", "userCollateralShare(address)")])
    rows, line, price = [], g[2][0] / 1e5, 1e18 / g[1][1]
    for i, u in enumerate(us):
        p, s = words(r[2 * i][1]), words(r[2 * i + 1][1])
        if p and s and p[0]:
            rows.append((p[0] * g[0][0] / g[0][1] / 1e18, s[0] / 1e18, u))
    print("借り手", len(us), "借金のある人", len(rows), "見えた借金", round(sum(x[0] for x in rows), 1), "総借金", round(g[0][0] / 1e18, 1), "担保の値段", round(price, 2))
    for d, s, u in sorted((x for x in rows if x[1] > 1e-4), key=lambda x: -x[0] / x[1])[:60]:
        print(u, "借", round(d, 2), "担保の持ち分", round(s, 5), "割れる値段", round(d / (s * line), 2))


if __name__ == "__main__":
    globals()[{"boxes": "boxes", "users": "users"}[sys.argv[1]]](sys.argv[2], sys.argv[3], *map(int, sys.argv[4:7]))
