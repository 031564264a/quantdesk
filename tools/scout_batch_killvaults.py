"""偵察役：Alpaca 型・Goblin 型のレバレッジ農場の金庫（nextPositionID・positions・positionInfo・kill）を番号で全部読む（2026-12-25 scout-pc）。

位置は契約が番号で持つので、ログが無くても割れた位置が全部見える。kill(番号) は誰でも（または名簿の人だけが）呼べ、畳んだ額の一部が呼んだ人に出る。
読むだけ。RPC は tools/rpc_quick.py（公開ノード）の Multicall3 だけ。割れた位置は、無関係の番地（EOA のふり）から kill を eth_call して、通るか・何で断られるかを出す。
使い方（clone の根で）: PYTHONUTF8=1 python tools/scout_batch_killvaults.py bsc:0xf1be8ecc…,berachain:0x768670be…
"""
import importlib.util
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
_s = importlib.util.spec_from_file_location("qv", os.path.join(HERE, "scout_batch_qidaovaults.py"))
qv = importlib.util.module_from_spec(_s)
_s.loader.exec_module(qv)
so, sel, u = qv.so, qv.sel, qv.u
NOBODY = "0x1111111111111111111111111111111111111111"


def reason(e):
    """断りの答え → 読める文字（Error(string)）か先頭 4 バイト"""
    d = str((e or {}).get("data") or "")
    if d.startswith("0x08c379a0"):
        b = bytes.fromhex(d[10:])
        return b[64:64 + int.from_bytes(b[32:64], "big")].decode("utf-8", "ignore")
    return d[:10] or str((e or {}).get("message"))[:80]


def scan(chain, v):
    g = so.multicall(chain, [(v, sel(x)) for x in ("nextPositionID()", "token()", "config()", "vaultDebtVal()", "vaultDebtShare()", "totalToken()", "paused()", "glbDebtVal()", "glbDebtShare()")])
    n, tok, cfg = u(g[0]) or 0, so.as_addr(g[1]), so.as_addr(g[2])
    t = so.multicall(chain, [(tok, sel("symbol()")), (tok, sel("balanceOf(address)") + v[2:].rjust(64, "0"))]) if tok else [None, None]
    pos = qv.many(chain, [(v, sel("positions(uint256)") + "%064x" % i) for i in range(1, n)])
    live = []
    for i, x in enumerate(pos, 1):
        if x and x[0] and len(x[1]) >= 96 and int.from_bytes(x[1][64:96], "big"):
            live.append((i, "0x" + x[1][12:32].hex()))
    info = qv.many(chain, [(v, sel("positionInfo(uint256)") + "%064x" % i) for i, _ in live])
    kf = so.multicall(chain, [(cfg, sel("killFactor(address,uint256)") + w[2:].rjust(64, "0") + "%064x" % 0) for w in sorted({w for _, w in live})]) if cfg and live else []
    kfs = {w: u(x) for w, x in zip(sorted({w for _, w in live}), kf)}
    rows = []
    for (i, w), x in zip(live, info):
        if x and x[0] and len(x[1]) >= 64:
            h, d = int.from_bytes(x[1][:32], "big"), int.from_bytes(x[1][32:64], "big")
            rows.append((i, w, h, d, kfs.get(w)))
    out = {"chain": chain, "vault": v, "n": n, "sym": qv.text(t[0]), "cash": u(t[1]), "debt": u(g[3]) or u(g[7]), "debtShare": u(g[4]) or u(g[8]), "config": cfg, "unread": sum(x is None for x in pos), "live": len(live), "info": len(rows), "debt_sum": sum(r[3] for r in rows)}
    out["bad"] = [r for r in rows if r[4] and r[2] * r[4] < r[3] * 10000]
    return out


def try_kill(chain, v, ids):
    calls = [{"method": "eth_call", "params": [{"from": NOBODY, "to": v, "data": "0x" + sel("kill(uint256)") + "%064x" % i}, "latest"]} for i in ids]
    p = subprocess.run([sys.executable, os.path.join(HERE, "rpc_quick.py"), chain, "--file", "-"], input=json.dumps({"id": "x", "chain": chain, "calls": calls}), capture_output=True, text=True, encoding="utf-8")
    return ["通る" if c.get("result") is not None else reason(c.get("error") if isinstance(c.get("error"), dict) else {"message": c.get("error")}) for c in json.loads(p.stdout)["calls"]]


def main(args):
    for a in args.split(","):
        chain, v = a.split(":")
        o = scan(chain, v)
        bad = sorted(o.pop("bad"), key=lambda r: -r[2])
        print(o)
        print("  割れた", len(bad), "畳める額の合計", sum(r[2] for r in bad), "借金の合計", sum(r[3] for r in bad))
        for r, w in zip(bad[:6], try_kill(chain, v, [r[0] for r in bad[:6]]) if bad else []):
            print("   番号", r[0], "worker", r[1], "畳む額", r[2], "借金", r[3], "kill の線", r[4], "→", w)


if __name__ == "__main__":
    main(sys.argv[1])
