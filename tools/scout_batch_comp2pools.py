"""偵察役：Compound v2 型の市場の番地から、貸し借りの全体（Comptroller）と、市場ごとの借金・残っている現金を読む（12-26 scout-pc）。

なぜ：利息の印（scout_batch_newmarkets.py --sigs accrue）で拾った番地だけでは、放置された貸し借りに金が残っているか分からない。
借金があって現金も残る市場は、割れた借り手の担保を元手なしで引き出せる（例：Polygon の EasyFi）。
使い方（clone の根で）:
  PYTHONUTF8=1 python tools/scout_batch_comp2pools.py polygon 0x…,0x…        （市場の番地を , 区切り）
読むだけ。tools/rpc_quick.py（1 回 60 呼び出しまで）を通し、Multicall3 でまとめて読む（1 チェーン 数回の呼び出し）。
額は貸し借りの値段の係の値（ドル建てとは限らない）。読めない市場は「読めない」と出し、0 と数えない。
"""
import json
import os
import subprocess
import sys

from eth_abi import decode, encode

HERE = os.path.dirname(os.path.abspath(__file__))
MC = "0xca11bde05977b3631167028862be2a173976ca11"
SEL = {"comptroller": "0x5fe3b567", "all": "0xb0772d0b", "oracle": "0x7dc0d1d0", "symbol": "0x95d89b41", "borrows": "0x47bd3718",
       "cash": "0x3b1d21a2", "price": "0xfc57d4df", "name": "0x06fdde03", "rate": "0xf8f9da28"}


def pad(a):
    return a.lower().replace("0x", "").rjust(64, "0")


def num(b):
    """答えの 1 語目を数に。空なら None（余分な 0 が後ろに付く代理の契約があるので、全体を数にしない）。"""
    return int.from_bytes(b[:32], "big") if len(b) >= 32 else None


def text(b):
    if len(b) == 32:
        return b.rstrip(b"\0").decode("utf8", "replace")
    if len(b) < 96:
        return ""
    if int.from_bytes(b[:32], "big") != 32:   # 代理の契約が長さを二重に包むことがある
        return ""
    n = int.from_bytes(b[32:64], "big")
    return b[64:64 + n].decode("utf8", "replace") if n < 200 else ""


def markets(b):
    """getAllMarkets() の答え → 番地の一覧。"""
    try:
        return [a.lower() for a in decode(["address[]"], b)[0]]
    except Exception:  # noqa: BLE001
        return []


def usd(raw, price):
    return None if raw is None or not price else raw * price / 1e36


def multi(chain, batches):
    calls = [{"method": "eth_call", "params": [{"to": MC, "data": "0x82ad56cb" + encode(["(address,bool,bytes)[]"], [[(t, True, bytes.fromhex(d[2:])) for t, d in b]]).hex()}, "latest"]} for b in batches]
    p = subprocess.run([sys.executable, os.path.join(HERE, "rpc_quick.py"), chain, "--file", "-"], input=json.dumps({"calls": calls}).encode(),
                       capture_output=True, env=dict(os.environ, PYTHONUTF8="1"))
    out = []
    for x in json.loads(p.stdout.decode("utf8"))["calls"]:
        r = x.get("result")
        out.append([b if ok else b"" for ok, b in decode(["(bool,bytes)[]"], bytes.fromhex(r[2:]))[0]] if isinstance(r, str) and len(r) > 2 else None)
    return out


def split(xs, n):
    return [xs[i:i + n] for i in range(0, len(xs), n)]


def pools(chain, addrs):
    got = []
    for part, r in zip(split(addrs, 100), multi(chain, [[(a, SEL["comptroller"]) for a in part] for part in split(addrs, 100)])):
        got += [(a, "0x" + b[12:32].hex() if len(b) >= 32 else None) for a, b in zip(part, r or [b""] * len(part))]
    comps = sorted({c for _, c in got if c and int(c, 16)})
    rs = multi(chain, [[(c, SEL["all"]), (c, SEL["oracle"])] for c in comps]) if comps else []
    out = []
    for c, r in zip(comps, rs):
        ms = markets(r[0]) if r else []
        ms = ms or sorted(a for a, z in got if z == c)
        orc = "0x" + r[1][12:32].hex() if r and len(r[1]) >= 32 else MC
        rows = []
        for part, v in zip(split(ms, 40), multi(chain, [[z for m in part for z in ((m, SEL["symbol"]), (m, SEL["borrows"]), (m, SEL["cash"]), (orc, SEL["price"] + pad(m)))] for part in split(ms, 40)])):
            for i, m in enumerate(part):
                if not v:
                    rows.append((m, "読めない", None, None))
                    continue
                s, b, ca, pr = v[i * 4:i * 4 + 4]
                rows.append((m, text(s), usd(num(b), num(pr)), usd(num(ca), num(pr))))
        out.append((c, rows))
    return got, out


if __name__ == "__main__":
    chain_, list_ = sys.argv[1], [x.strip().lower() for x in sys.argv[2].split(",") if x.strip()]
    got_, res = pools(chain_, list_)
    for a_, c_ in got_:
        if not c_:
            print("Comptroller が読めない", a_)
    for c_, rows_ in sorted(res, key=lambda z: -sum(x[2] or 0 for x in z[1])):
        print(f"## {chain_} {c_} 市場 {len(rows_)} 借金 {sum(x[2] or 0 for x in rows_):,.0f} 現金 {sum(x[3] or 0 for x in rows_):,.0f} 値段なし {sum(1 for x in rows_ if x[2] is None)}")
        for m_, s_, b_, k_ in sorted(rows_, key=lambda z: -((z[2] or 0) + (z[3] or 0)))[:8]:
            print(f"   {m_} {s_} 借金 {b_ if b_ is None else round(b_, 2)} 現金 {k_ if k_ is None else round(k_, 2)}")
