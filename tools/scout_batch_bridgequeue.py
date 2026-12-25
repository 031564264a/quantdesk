"""偵察役：Compound v3 の L2 の「橋の受け取り口」（BaseBridgeReceiver）に積まれた変更を並べる（2026-12-25 scout-pc）。

なぜ：受け取り口の executeProposal(uint256) は、待ち時間（1 日）が過ぎればだれでも呼べる。scroll・mantle の市場の畳み（清算の基準 0.85 → 0.005）は、
実行 ＋ 清算 ＋ 割引の買い取り ＋ 売却を 1 取引に入れた人が取った（earners/2026-12-25-comet-winddown-execute-and-absorb）。
Comet.governor() → timelock.admin() ＝ 受け取り口 → proposalCount()・proposals(id)・state(id)。読むだけ・tools/rpc_quick.py を通す。
使い方（clone の根で）：PYTHONUTF8=1 python tools/scout_batch_bridgequeue.py [--last 6] [chain …]
state：0＝待ち（時刻が来れば実行できる）、1＝期限切れ、2＝実行済み。
"""
import argparse
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from scout_batch_ltdrops import call  # noqa: E402
from scout_batch_timelocks import quick  # noqa: E402

COMETS = {"scroll": "0xb2f97c1bd3bf02f5e74d13f02e3e26f93d77ce44", "mantle": "0x606174f62cd968d8e684c645080fa694c1d7786e", "arbitrum": "0x9c4ec768c28520b50860ea7a15bd7213a9ff58bf",
          "base": "0xb125e6687d4313864e53df431d5425969c15eb2f", "optimism": "0x2e44e174f7d53f0212823acc11c01a11d58c5bcb", "polygon": "0xf25212e676d1f7f89cd72ffee66158f541246445",
          "linea": "0x8d38a3d6b3c3b7d96d6536da7eef94a9d7dbc991", "unichain": "0x2c7118c4c88b9841fcf839074c26ae8f035f2921", "ronin": "0x4006ed4097ee51c09a04c3b0951d28ccf19e6dfe"}


def word(res, i=0):
    return int(res[2 + 64 * i:66 + 64 * i], 16)


def proposal(res):
    """proposals(id) の答え → (開く時刻, 実行済みか)。語は id, （空）, eta, executed か id, eta, executed。"""
    w = [word(res, i) for i in range((len(res) - 2) // 64)]
    return w[-2], bool(w[-1])


def arg(i):
    return hex(i)[2:].rjust(64, "0")


def look(chain, last):
    def ask(calls):
        out = quick(chain, calls, "bq")
        if any(c.get("result") in (None, "0x") for c in out):
            raise ValueError(str([c.get("error") for c in out if c.get("result") in (None, "0x")][0])[:100])
        return [c["result"] for c in out]
    tl = "0x" + ask([call(COMETS[chain], "0x0c340a24")])[0][-40:]
    a = ask([call(tl, "0xf851a440"), call(tl, "0x6a42b8f8")])
    br = "0x" + a[0][-40:]
    n = word(ask([call(br, "0xda35c664")])[0])
    ids = list(range(max(1, n - last + 1), n + 1))
    r = ask([call(br, "0x013cf08b" + arg(i)) for i in ids] + [call(br, "0x3e4f49e6" + arg(i)) for i in ids]) if ids else []
    return {"chain": chain, "timelock": tl, "receiver": br, "delay": word(a[1]), "count": n,
            "proposals": [(i, *proposal(r[k]), word(r[len(ids) + k])) for k, i in enumerate(ids)]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("chains", nargs="*")
    ap.add_argument("--last", type=int, default=6)
    a = ap.parse_args()

    def one(ch):
        for _ in range(3):
            try:
                return look(ch, a.last)
            except Exception as e:      # 公開ノードの空の答え・断り
                err = f"{type(e).__name__}: {str(e)[:120]}"
        return {"chain": ch, "error": err}

    with ThreadPoolExecutor(4) as ex:
        for r in ex.map(one, a.chains or list(COMETS)):
            if r.get("error"):
                print(r["chain"], "読めない", r["error"])
                continue
            print(r["chain"], "受け取り口", r["receiver"], "待ち", r["delay"], "秒、全部で", r["count"], "件")
            for i, eta, done, st in r["proposals"]:
                print("   ", i, time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime(eta)), "実行済み" if done else "まだ", "state", st)


if __name__ == "__main__":
    main()
