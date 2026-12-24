"""偵察役：Alpha Homora v1 の Bank（ethereum・bsc）を番号で全部読む（2026-12-25 scout-fable-pc）。

読むだけ。tools/rpc_quick.py（Multicall3）で nextPositionID() → positionInfo(id)＝(health, debt)・positions(id)＝(goblin, owner, debtShare)。
借金の残る位置について、設定 config().killFactor(goblin, debt) を読み、health * killFactor < debt * 10000 なら Bank.kill(id) が通る形
（kill は onlyEOA。呼んだ人に、畳んで戻った額の killBps が native で出る。元手は要らない）。

使い方（clone の根で）:
  PYTHONUTF8=1 python tools/scout_batch_homora_v1.py ethereum [--out 出力.json]
"""
import argparse
import json
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from scout_batch_llamalend import ad, multicall, sel, u  # noqa: E402

BANK = {  # nextPositionID()・glbDebtVal() が答えることを 2026-12-25 に公開ノードで確かめた
    "ethereum": "0x67B66C99D3Eb37Fa76Aa3Ed1ff33E8e39F0b9c7A",
    "bsc": "0x3bB5f6285c312fc7E1877244103036ebBEda193d",
}


def i(b, k=0):
    return int.from_bytes(b[32 * k:32 * k + 32], "big") if len(b) >= 32 * k + 32 else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("chain")
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    bank = BANK[a.chain]
    r = multicall(a.chain, [(bank, sel("nextPositionID()")), (bank, sel("glbDebtVal()")), (bank, sel("config()"))])
    n, glb, cfg = i(r[0][1]), i(r[1][1]), "0x" + r[2][1][-20:].hex()
    ids = list(range(1, n))
    pos = multicall(a.chain, [(bank, sel("positions(uint256)") + u(k)) for k in ids])
    live = [(k, "0x" + b[12:32].hex(), "0x" + b[44:64].hex(), i(b, 2)) for k, (ok, b) in zip(ids, pos) if ok and len(b) >= 96 and i(b, 2)]
    unread = sum(1 for ok, b in pos if not ok or len(b) < 96)
    info = multicall(a.chain, [(bank, sel("positionInfo(uint256)") + u(k)) for k, _, _, _ in live], per=40)
    rows = []
    for (k, gob, own, sh), (ok, b) in zip(live, info):
        rows.append({"id": k, "goblin": gob, "owner": own, "health": i(b, 0) if ok else None, "debt": i(b, 1) if ok else None, "info_ok": bool(ok and len(b) >= 64)})
    kf = multicall(a.chain, [(cfg, sel("killFactor(address,uint256)") + ad(x["goblin"]) + u(x["debt"] or 0)) for x in rows])
    for x, (ok, b) in zip(rows, kf):
        x["kill_factor"] = i(b) if ok else None
        x["killable"] = bool(x["info_ok"] and x["kill_factor"] and x["health"] * x["kill_factor"] < x["debt"] * 10000)
    rows.sort(key=lambda x: -(x["debt"] or 0))
    out = {"chain": a.chain, "bank": bank, "next_id": n, "glb_debt": glb, "config": cfg, "unread_positions": unread, "with_debt": len(rows),
           "info_failed": sum(1 for x in rows if not x["info_ok"]), "killable": [x for x in rows if x["killable"]], "rows": rows}
    print(json.dumps({k: v for k, v in out.items() if k != "rows"}, indent=1)[:6000])
    for x in rows[:25]:
        print(x["id"], x["goblin"][:10], x["debt"] and round(x["debt"] / 1e18, 4), x["health"] and round(x["health"] / 1e18, 4), x["kill_factor"], x["killable"], x["info_ok"])
    if a.out:
        json.dump(out, open(a.out, "w", encoding="utf8"))


if __name__ == "__main__":
    main()
