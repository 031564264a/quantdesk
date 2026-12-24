"""偵察役：SuperBoring の TOREX（流れてくるトークンを、時間で大きくなる値引きで売る窓口）の「移し替え」を読む（12-24 scout-pc）。

読むだけ。tools/rpc_quick.py（公開ノード）を使う。
  logs  <チェーン> <始めのブロック> <終わりのブロック> <幅> <出力.json>   LiquidityMoved のログを集める（読めない区間は failed）
  now   <チェーン> <TOREX,TOREX,…>   いま溜まっている量・最低の払う額・前回からの秒数（getLiquidityEstimations・getPairedTokens）
使い方（clone の根で）: PYTHONUTF8=1 python tools/scout_batch_torex.py logs base 74000000 74400000 3600 out.json
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from eth_utils import keccak  # noqa: E402
from scout_batch_sigscan import quick  # noqa: E402

MOVED = "0xc8333a73e4a1a16672a2dcb538b636e96b98466bfa9b61307c9860c9a94c608a"  # LiquidityMoved(address,uint256×6)


def sel(s):
    return "0x" + bytes(keccak(text=s))[:4].hex()


def words(h):
    return [int(h[2 + 64 * i:66 + 64 * i], 16) for i in range((len(h) - 2) // 64)]


def logs(chain, a, b, step, out):
    rng = [(x, min(x + step - 1, b)) for x in range(a, b, step)]
    got, failed = [], []
    for lvl in range(2):
        bad = []
        for i in range(0, len(rng), 12):
            part = rng[i:i + 12]
            res = quick(chain, [("eth_getLogs", [{"fromBlock": hex(x), "toBlock": hex(y), "topics": [[MOVED]]}]) for x, y in part])
            for p, r in zip(part, res):
                if isinstance(r, list):
                    got += r
                else:
                    bad.append(p)
        rng = failed = bad
        if not bad:
            break
    rows = [{"torex": x["address"].lower(), "mover": "0x" + x["topics"][1][-40:], "block": int(x["blockNumber"], 16),
             "tx": x["transactionHash"], "v": words(x["data"])} for x in got]
    json.dump({"rows": rows, "failed": failed}, open(out, "w", encoding="utf8"))
    print(chain, a, b, "件数", len(rows), "読めない区間", len(failed))


def now(chain, torexes):
    for i in range(0, len(torexes), 20):
        part = torexes[i:i + 20]
        calls = [("eth_call", [{"to": t, "data": sel(s)}, "latest"]) for t in part for s in ("getLiquidityEstimations()", "getPairedTokens()")]
        r = quick(chain, calls)
        for j, t in enumerate(part):
            e, p = r[2 * j], r[2 * j + 1]
            print(t, words(e) if e else None, [hex(w) for w in words(p)] if p else None)


if __name__ == "__main__":
    if sys.argv[1] == "logs":
        logs(sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), int(sys.argv[5]), sys.argv[6])
    else:
        now(sys.argv[2], sys.argv[3].split(","))
