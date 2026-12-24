"""稼ぎ手：Compound v2 型の貸し借りで、値段でなく利息だけで割れる借り手の時刻を出す（12-24 earner-pc）。

なぜ：Aave v2・v3・V4 と Morpho には「利息で割れる時刻」の見張りがあるが、Compound v2 型（Moonwell・Benqi など）には無かった。
担保と借金が同じ通貨の人は値段で動かないので、利率の差だけで割れる時刻が前もって分かり、担保を売らなくてよい（滑らない）。

読むだけ。RPC は tools/rpc_quick.py（公開ノード）だけ。借り手の名簿はリポジトリの単位の SEED_HEX・SEED_DEBTS。
使い方（clone の根で）:
  PYTHONUTF8=1 python tools/scout_batch_comp2timed.py                      名簿のある単位を全部（同時に読む）
  PYTHONUTF8=1 python tools/scout_batch_comp2timed.py fb_liq_benqi_avax --days 90 --min-debt 20
出力：1 行目に単位ごとの人数、その下に割れるのが近い順。same = 担保も借金も同じ 1 つの通貨、peg = どれも値段が 3% 以内で同じ（連動とは限らない）。
限界：名簿に居ない人は出ない。担保の値上がり（LST）は数えないので peg の時刻は早めに出る。利率は今のまま。
"""
import argparse
import json
import os
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scout_batch_debtcover as D  # noqa: E402
from eth_abi import decode, encode  # noqa: E402

S_LIQ, S_IN, S_SNAP, S_MKT = D.sel("getAccountLiquidity(address)"), D.sel("getAssetsIn(address)"), D.sel("getAccountSnapshot(address)"), D.sel("markets(address)")
S_SYM, S_CASH = D.sel("symbol()"), D.sel("getCash()")
RATES = ((D.sel("supplyRatePerTimestamp()"), D.sel("borrowRatePerTimestamp()"), True), (D.sel("supplyRatePerBlock()"), D.sel("borrowRatePerBlock()"), False))
BATCH, PEG = 300, 0.03


def seeds(name):
    """単位の名簿（SEED_HEX は 40 桁、SEED_DEBTS は 40 桁＋市場 2 桁＋額 4 桁）。"""
    src = open(os.path.join(D.ROOT, "bots", name, "unit.py"), encoding="utf-8").read()
    out = []
    for m in re.finditer(r'^SEED_(?:HEX|DEBTS)\s*=\s*"""(.*?)"""', src, re.M | re.S):
        out += ["0x" + x[:40].lower() for x in m.group(1).split() if re.fullmatch(r"[0-9a-fA-F]{40,46}", x)]
    return list(dict.fromkeys(out))


def u(b, i=0):
    return int.from_bytes(b[32 * i:32 * i + 32], "big")


def multi(chain, calls):
    """Multicall3 を BATCH 件ずつ同時に。順番は元のまま。"""
    parts = [calls[i:i + BATCH] for i in range(0, len(calls), BATCH)]

    def one(p):
        for k in range(3):
            try:
                return D.multi(chain, p)
            except RuntimeError:
                if k == 2:
                    raise
                time.sleep(1 + k)
    with ThreadPoolExecutor(3) as ex:
        return [r for rs in ex.map(one, parts) for r in rs]


def cross_sec(coll, debt):
    """coll = [(担保 USD × 担保率, 利率/秒)]、debt = [(借金 USD, 利率/秒)] → 割れるまでの秒。割れないなら None、もう割れていれば 0。"""
    c, b = sum(x for x, _ in coll), sum(x for x, _ in debt)
    if b <= 0:
        return None
    if c <= b:
        return 0
    slope = sum(x * r for x, r in debt) - sum(x * r for x, r in coll)
    return (c - b) / slope if slope > 0 else None


def block_sec(chain):
    a = json.loads(D.subprocess.run([sys.executable, "tools/rpc_quick.py", chain, "--call", "eth_getBlockByNumber", '["latest",false]'],
                                    capture_output=True, text=True, encoding="utf-8", cwd=D.ROOT).stdout)["calls"][0]["result"]
    n = int(a["number"], 16)
    b = json.loads(D.subprocess.run([sys.executable, "tools/rpc_quick.py", chain, "--call", "eth_getBlockByNumber", json.dumps([hex(n - 1000), False])],
                                    capture_output=True, text=True, encoding="utf-8", cwd=D.ROOT).stdout)["calls"][0]["result"]
    return (int(a["timestamp"], 16) - int(b["timestamp"], 16)) / 1000


def scan(name, days, min_debt):
    chain, _, _, comp = D.unit_conf(name)
    who = seeds(name)
    first = D.quick(chain, [(comp, D.S_MARKETS), (comp, D.S_CORACLE)])
    ms, oracle = [m.lower() for m in decode(["address[]"], first[0])[0]], D.addr(first[1][:32])
    per_sec = None
    r = multi(chain, [(ms[0], RATES[0][1])])
    if r[0][0] and len(r[0][1]) >= 32:
        ssel, bsel, per_sec = RATES[0][0], RATES[0][1], 1.0
    else:
        ssel, bsel, per_sec = RATES[1][0], RATES[1][1], block_sec(chain)
    calls = []
    for m in ms:
        calls += [(comp, S_MKT + encode(["address"], [m])), (oracle, D.S_UPRICE + encode(["address"], [m])), (m, ssel), (m, bsel), (m, S_SYM), (m, S_CASH)]
    r, info = multi(chain, calls), {}
    for i, m in enumerate(ms):
        x = r[6 * i:6 * i + 6]
        if not all(ok and len(b) >= 32 for ok, b in x[:4]):
            continue
        try:
            sym = decode(["string"], x[4][1])[0]
        except Exception:  # noqa: BLE001
            sym = m[:10]
        info[m] = {"cf": u(x[0][1], 1) / 1e18, "p": u(x[1][1]) / 1e36, "s": u(x[2][1]) / 1e18 / per_sec, "b": u(x[3][1]) / 1e18 / per_sec, "sym": sym,
                   "cash": u(x[5][1]) * u(x[1][1]) / 1e36 if x[5][0] else 0}
    ins = multi(chain, [(comp, S_IN + encode(["address"], [w])) for w in who])
    pairs = [(w, m.lower()) for w, (ok, b) in zip(who, ins) if ok and len(b) >= 64 for m in decode(["address[]"], b)[0] if m.lower() in info]
    acc, unread = {}, sum(1 for ok, b in ins if not ok)
    for (w, m), (ok, b) in zip(pairs, multi(chain, [(m, S_SNAP + encode(["address"], [w])) for w, m in pairs])):
        if not ok or len(b) < 128:
            unread += 1
            continue
        k = info[m]
        c, d = u(b, 1) * u(b, 3) / 1e18 * k["p"], u(b, 2) * k["p"]
        a = acc.setdefault(w, ([], [], [], []))
        if c * k["cf"] > 0:
            a[0].append((c * k["cf"], k["s"]))
            a[2].append((m, c))
        if d > 0:
            a[1].append((d, k["b"]))
            a[3].append((m, d))
    rows = []
    for w, (c, d, cm, dm) in acc.items():
        debt = sum(x for x, _ in d)
        if debt < min_debt or not cm:
            continue
        # 小さい端数の市場（全体の 1% 未満）は形の判定に使わない
        tot = sum(x for _, x in cm)
        big = {m for m, x in cm if x > 0.01 * tot} | {m for m, x in dm if x > 0.01 * debt}
        ps = [info[m]["p"] for m in big]
        kind = "same" if len(big) == 1 else "mix"
        if kind == "mix":
            unit = [p for p in ps]
            # 値段は 36 − 桁 で届くので、桁の違う通貨は 10 の累乗をそろえて比べる
            norm = [p / 10 ** round(D_log10(p)) for p in unit]
            if max(norm) / min(norm) < 1 + PEG and max(norm) < 1.05 and min(norm) > 0.95:
                kind = "peg"
        t = cross_sec(c, d)
        hf = sum(x for x, _ in c) / debt
        rows.append({"unit": name, "chain": chain, "user": w, "kind": kind, "hf": round(hf, 6), "debt_usd": round(debt, 2), "days": None if t is None else round(t / 86400, 2),
                     "coll": [info[m]["sym"] for m, _ in cm], "debt": [info[m]["sym"] for m, _ in dm], "coll_cash_usd": round(min(info[m]["cash"] for m, _ in cm))})
    head = {"unit": name, "chain": chain, "seeds": len(who), "with_debt": len(rows), "same": sum(r["kind"] == "same" for r in rows), "peg": sum(r["kind"] == "peg" for r in rows), "unread": unread}
    return head, [r for r in rows if r["kind"] != "mix" and r["days"] is not None and r["days"] <= days]


def D_log10(x):
    import math
    return math.log10(x) if x > 0 else 0


def main(argv=None):
    a = argparse.ArgumentParser()
    a.add_argument("units", nargs="*")
    a.add_argument("--days", type=float, default=90)
    a.add_argument("--min-debt", type=float, default=20)
    o = a.parse_args(argv)
    names = o.units or [n for n in sorted(os.listdir(os.path.join(D.ROOT, "bots"))) if n.startswith("fb_liq_") and os.path.exists(os.path.join(D.ROOT, "bots", n, "unit.py"))
                        and D.unit_conf(n)[3] and len(seeds(n)) >= 5]

    def one(n):
        try:
            return scan(n, o.days, o.min_debt)
        except Exception as e:  # noqa: BLE001
            return {"unit": n, "error": f"{type(e).__name__}: {str(e)[:160]}"}, []
    with ThreadPoolExecutor(3) as ex:
        res = list(ex.map(one, names))
    for h, _ in res:
        print(json.dumps(h, ensure_ascii=False))
    for r in sorted((r for _, rs in res for r in rs), key=lambda r: r["days"]):
        print(json.dumps(r, ensure_ascii=False))


if __name__ == "__main__":
    main()
