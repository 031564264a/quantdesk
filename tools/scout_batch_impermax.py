"""Impermax v2・Tarot（LP を担保にする貸し借り）の工場から、全部の貸し出しの池を状態だけで読む（読むだけ。earner-pc、2026-12-24）。

工場の allLendingPools(i) → getLendingPool(pair) の (collateral, borrowable0, borrowable1) → 各 borrowable の totalBorrows・totalBalance・underlying。
RPC は tools/rpc_quick.py を通す（公開ノード・1 回 60 呼び出しまで）。まとめ読みは Multicall3（tryAggregate）。
使い方：PYTHONUTF8=1 python tools/scout_batch_impermax.py base 0x工場[,0x工場…] [出力.json]
"""
import json
import subprocess
import sys
import time
from pathlib import Path

from Crypto.Hash import keccak
from eth_abi import decode, encode

MC3 = "0xca11bde05977b3631167028862be2a173976ca11"
Z = "0x" + "0" * 40


def sel(s):
    k = keccak.new(digest_bits=256)
    k.update(s.encode())
    return k.digest()[:4]


def rpc(chain, calls):
    """calls＝[(method, params)]。rpc_quick に 1 回 50 件ずつ渡し、result（無ければ None）を順に返す。"""
    out = []
    for i in range(0, len(calls), 50):
        req = {"calls": [{"method": m, "params": p} for m, p in calls[i:i + 50]]}
        for k in range(3):          # 同時に何本も動かすと、たまに空で終わる。間を空けて 2 回まで聞き直す
            p = subprocess.run([sys.executable, str(Path(__file__).with_name("rpc_quick.py")), chain, "--file", "-"],
                               input=json.dumps(req).encode(), capture_output=True, timeout=90)
            try:
                ans = json.loads(p.stdout.decode("utf-8"))["calls"]
                break
            except (ValueError, KeyError):
                if k == 2:
                    raise SystemExit(f"rpc_quick が答えない（終了 {p.returncode}）：{p.stdout[-400:]!r} {p.stderr[-400:]!r}")
                time.sleep(2 + 3 * k)
        out += [a.get("result") for a in ans]
    return out


def multi(chain, items, size=150):
    """items＝[(宛先, data bytes)]。返り値は bytes か None（取り消し）。束ごと読めなかったものは False。"""
    calls = []
    for i in range(0, len(items), size):
        d = sel("tryAggregate(bool,(address,bytes)[])") + encode(["bool", "(address,bytes)[]"], [False, items[i:i + size]])
        calls.append(("eth_call", [{"to": MC3, "data": "0x" + d.hex()}, "latest"]))
    out = []
    for i, r in enumerate(rpc(chain, calls)):
        n = len(items[i * size:(i + 1) * size])
        if not isinstance(r, str) or len(r) < 10:
            out += [False] * n
            continue
        out += [b if ok and len(b) else None for ok, b in decode(["(bool,bytes)[]"], bytes.fromhex(r[2:]))[0]]
    return out


def u(b):
    return int.from_bytes(b[:32], "big") if b else 0


def addr(b, k=0):
    return "0x" + b[32 * k + 12:32 * k + 32].hex() if b and len(b) >= 32 * k + 32 else Z


def scan(chain, factories):
    rows = []
    n = multi(chain, [(f, sel("allLendingPoolsLength()")) for f in factories])
    for f, b in zip(factories, n):
        if b is False:
            print(chain, f, "読めなかった")
            continue
        cnt = u(b)
        print(chain, f, "池の数", cnt if b else "工場ではない")
        if not b or cnt > 3000:
            continue
        pairs = [addr(x) for x in multi(chain, [(f, sel("allLendingPools(uint256)") + encode(["uint256"], [i])) for i in range(cnt)])]
        lp = multi(chain, [(f, sel("getLendingPool(address)") + encode(["address"], [p])) for p in pairs])
        for p, b2 in zip(pairs, lp):
            if b2:
                rows.append({"factory": f, "pair": p, "collateral": addr(b2, 2), "b": [addr(b2, 3), addr(b2, 4)]})
    bs = [(i, k, r["b"][k]) for i, r in enumerate(rows) for k in (0, 1) if r["b"][k] != Z]
    fns = ("totalBorrows()", "totalBalance()", "underlying()", "borrowIndex()", "borrowRate()", "accrualTimestamp()")
    got = multi(chain, [(b, sel(fn)) for _, _, b in bs for fn in fns])
    miss = sum(1 for x in got if x is False)
    unds = {}
    for j, (i, k, b) in enumerate(bs):
        g = got[j * len(fns):(j + 1) * len(fns)]
        rows[i].setdefault("m", {})[str(k)] = {"addr": b, "borrows": u(g[0]), "cash": u(g[1]), "underlying": addr(g[2]), "index": u(g[3]), "rate": u(g[4]), "accrued": u(g[5])}
        unds[addr(g[2])] = None
    ul = sorted(x for x in unds if x != Z)
    m = multi(chain, [(x, sel(fn)) for x in ul for fn in ("symbol()", "decimals()")])
    for j, x in enumerate(ul):
        s, d = m[2 * j], m[2 * j + 1]
        try:
            name = decode(["string"], s)[0] if s else "?"
        except Exception:  # noqa: BLE001 - bytes32 の symbol など
            name = "?"
        unds[x] = (name, u(d) if d else 18)
    for r in rows:
        for v in r.get("m", {}).values():
            v["sym"], v["dec"] = unds.get(v["underlying"]) or ("?", 18)
    return {"chain": chain, "rows": rows, "unread": miss}


if __name__ == "__main__":
    chain, facs = sys.argv[1], sys.argv[2].split(",")
    out = scan(chain, facs)
    if len(sys.argv) > 3:
        Path(sys.argv[3]).write_text(json.dumps(out), encoding="utf-8")
    print("池", len(out["rows"]), "読めなかった読み", out["unread"])
    for r in sorted(out["rows"], key=lambda r: -max([v["borrows"] / 10 ** v["dec"] for v in r.get("m", {}).values()] or [0])):
        t = " / ".join(f"{v['sym']} 借金 {v['borrows'] / 10 ** v['dec']:.6g} 現金 {v['cash'] / 10 ** v['dec']:.6g}" for v in r.get("m", {}).values())
        if any(v["borrows"] for v in r.get("m", {}).values()):
            print(r["pair"], r["collateral"], t)
