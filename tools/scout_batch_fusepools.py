"""偵察役：Rari Fuse 型の組（PoolDirectory）を全部並べ、清算できる借り手をログなしで数える（2026-12-25 scout-pc）。

なぜ：止まった貸し借りは清算の印が無いので台帳にも市場の表にも出ない。Fuse 型だけは Comptroller が借り手の全員の一覧
（getAllBorrowers()）を持つので、公開ノードの eth_call だけで「割れたまま残っている借り手」を全部出せる。
読むだけ。RPC は tools/rpc_quick.py（公開ノード）の Multicall3 だけ。
1 回の eth_call の中で全市場の accrueInterest を先に呼んでから getAccountLiquidity を読む（利息の付け忘れで健全に見えるのを防ぐ）。

使い方（clone の根で）:
  PYTHONUTF8=1 python tools/scout_batch_fusepools.py --chain ethereum [--min 0.001] [--out x.json]
  PYTHONUTF8=1 python tools/scout_batch_fusepools.py --chain ethereum --detail x.json   割れた借り手ごとに「1 回の清算で受け取れる担保」を出す
  （係の値段での額。担保の市場に残る現金で頭打ちにする。DEX で売れるかは別に確かめる）
"""
import argparse
import importlib.util
import json
import os

from eth_abi import decode, encode
from eth_utils import keccak

HERE = os.path.dirname(os.path.abspath(__file__))
_s = importlib.util.spec_from_file_location("so", os.path.join(HERE, "scout_batch_staleoracle_survey.py"))
so = importlib.util.module_from_spec(_s)
_s.loader.exec_module(so)

DIRS = {
    "ethereum": ["0x835482FE0532f169024d5E9410199369aAD5C77E"],
    "polygon": ["0xA2a1cb88D86A939A37770FE5E9530E8700DEe56b", "0x9A161e68EC0d5364f4d09A6080920DAFF6FFf250"],
    "bsc": ["0x295d7347606F4bd810C8296bb8d75D657001fcf7"],
    "mode": ["0x39C353Cf9041CcF467A04d0e78B63d961E81458a"],
    "base": ["0xE1A3006be645a80F206311d9f18C866c204bA02f"],
    "arbitrum": ["0xC7D021BD813F3b4BB801A4361Fbcf3703ed61716"],
    "pls": ["0x835482FE0532f169024d5E9410199369aAD5C77E"],
}


def sel(x):
    return keccak(text=x)[:4].hex()


def addr_arg(a):
    return "0" * 24 + a.lower()[2:]


def call_many(chain, groups):
    """groups: [[(番地, data)…]…]。1 つの組を 1 回の eth_call に入れる → 組ごとの [(成功, bytes)…] か None"""
    out = []
    for i in range(0, len(groups), 40):
        part = groups[i:i + 40]
        reqs = [{"method": "eth_call", "params": [{"to": so.MC3, "data": "0x82ad56cb" + encode(["(address,bool,bytes)[]"], [[(a, True, bytes.fromhex(d)) for a, d in g]]).hex()}, "latest"]} for g in part]
        for r in so.quick(chain, reqs):
            try:
                out.append(decode(["(bool,bytes)[]"], bytes.fromhex(r[2:]))[0])
            except Exception:  # noqa: BLE001  読めない組は None
                out.append(None)
    return out


def flat(chain, subs, size=120):
    res = []
    parts = [subs[i:i + size] for i in range(0, len(subs), size)]
    for p, r in zip(parts, call_many(chain, parts)):
        res += list(r) if r else [None] * len(p)
    return res


def addrs(r):
    if not r or not r[0] or len(r[1]) < 64:
        return None
    try:
        return [a.lower() for a in decode(["address[]"], r[1])[0]]
    except Exception:  # noqa: BLE001
        return None


def liquidity(r):
    """getAccountLiquidity の戻り値 → (余り, 足りない額)。err が 0 でない・読めないときは None"""
    if not r or not r[0] or len(r[1]) < 96:
        return None
    err, liq, short = (int.from_bytes(r[1][k:k + 32], "big") for k in (0, 32, 64))
    return None if err else (liq, short)


def pools_of(chain, directory):
    r = so.quick(chain, [{"method": "eth_call", "params": [{"to": directory, "data": "0x" + sel("getAllPools()")}, "latest"]}])[0]
    try:
        return [(p[0], p[2].lower()) for p in decode(["(string,address,address,uint256,uint256)[]"], bytes.fromhex(r[2:]))[0]]
    except Exception:  # noqa: BLE001
        return []


def best_pair(snap, info, close, bonus):
    """snap: 市場ごとの (cToken の枚数, 借金, 交換比)、info: 市場ごとの (値段, 現金)。→ (受け取る担保の額, 返す額, 担保の番号, 借金の番号)
    額は係の値段の単位（1e18 で割った native）。担保の市場の現金で頭打ち。"""
    best = (0.0, 0.0, None, None)
    for i, (_, b, _) in enumerate(snap):
        pay = b * info[i][0] / 1e36 * close
        if pay <= 0:
            continue
        for j, (t, _, x) in enumerate(snap):
            have = min(t * x / 1e18, info[j][1]) * info[j][0] / 1e36
            got = min(pay * bonus, have)
            if got > best[0]:
                best = (got, got / bonus, j, i)
    return best


def words(r):
    return [int.from_bytes(r[1][k:k + 32], "big") for k in range(0, len(r[1]) - 31, 32)] if r and r[0] else None


def text(r):
    if not r or not r[0]:
        return "?"
    try:
        return decode(["string"], r[1])[0]
    except Exception:  # noqa: BLE001
        return r[1].replace(b"\0", b"").decode("utf8", "ignore")


def detail(c, path, least):
    rows = [r for r in json.load(open(path, encoding="utf-8")) if r["short"]]
    out = []
    for r in rows:
        ms = r["markets"]
        w = lambda x: (words(x) or [0])[0]
        head = [words(x) for x in flat(c, [(r["comptroller"], sel(s)) for s in ("oracle()", "closeFactorMantissa()", "liquidationIncentiveMantissa()", "seizeGuardianPaused()")])]
        if not head[0]:
            print("読めない", r["pool"])
            continue
        orc = "0x%040x" % head[0][0]
        close, bonus = (head[1] or [0])[0] / 1e18, (head[2] or [0])[0] / 1e18
        meta = flat(c, [x for m in ms for x in ((orc, sel("getUnderlyingPrice(address)") + addr_arg(m)), (m, sel("getCash()")), (m, sel("symbol()")), (m, sel("underlying()")))])
        info = [(w(meta[4 * i]), w(meta[4 * i + 1])) for i in range(len(ms))]
        who = [b for s, b in r["short"]][:120]
        sn = flat(c, [(m, sel("getAccountSnapshot(address)") + addr_arg(b)) for b in who for m in ms])
        for k, b in enumerate(who):
            snap = []
            for i in range(len(ms)):
                x = words(sn[k * len(ms) + i]) or [1, 0, 0, 0]
                snap.append((x[1], x[2], x[3]) if len(x) > 3 and not x[0] else (0, 0, 0))
            got, pay, j, i = best_pair(snap, info, close, bonus)
            if got >= least:
                out.append({"pool": r["pool"], "comptroller": r["comptroller"], "who": b, "got": got, "pay": pay, "coll": ms[j], "coll_sym": text(meta[4 * j + 2]), "debt": ms[i], "debt_sym": text(meta[4 * i + 2]), "bonus": bonus, "close": close, "paused": bool(head[3] and head[3][0])})
    out.sort(key=lambda x: -x["got"])
    for x in out[:60]:
        print("%.4g" % x["got"], "払い %.4g" % x["pay"], x["pool"][:20], x["comptroller"][:10], x["who"], x["coll_sym"], x["coll"][:10], "←", x["debt_sym"], x["debt"][:10], "上乗せ", round(x["bonus"], 3), "停止" if x["paused"] else "")
    print("受け取れる額が", least, "以上の借り手", len(out), "合計 %.4g" % sum(x["got"] for x in out))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--detail", default="")
    ap.add_argument("--chain", required=True)
    ap.add_argument("--min", type=float, default=0.001, help="表に出す足りない額（係の値段の単位。ふつうは native）")
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    c = a.chain
    if a.detail:
        out = detail(c, a.detail, a.min)
        if a.out:
            json.dump(out, open(a.out, "w", encoding="utf-8"), ensure_ascii=False)
        return
    pools = [p for d in DIRS[c] for p in pools_of(c, d)]
    mk = [addrs(r) for r in flat(c, [(p, sel("getAllMarkets()")) for _, p in pools], 20)]
    bo = [addrs(r) for r in flat(c, [(p, sel("getAllBorrowers()")) for _, p in pools], 5)]
    print("組", len(pools), "市場の読めた組", sum(m is not None for m in mk), "借り手の一覧の読めた組", sum(b is not None for b in bo), "延べの借り手", sum(len(b or []) for b in bo), flush=True)
    groups, key = [], []
    for i, (_, p) in enumerate(pools):
        acc = [(m, sel("accrueInterest()")) for m in mk[i] or []]
        for k in range(0, len(bo[i] or []), 60):
            part = bo[i][k:k + 60]
            groups.append(acc + [(p, sel("getAccountLiquidity(address)") + addr_arg(b)) for b in part])
            key.append((i, len(acc), part))
    tot = {}
    for (i, na, part), r in zip(key, call_many(c, groups)):
        t = tot.setdefault(i, {"read": 0, "bad": 0, "short": []})
        for b, x in zip(part, (list(r)[na:] if r else [None] * len(part))):
            q = liquidity(x)
            if q is None:
                t["bad"] += 1
            else:
                t["read"] += 1
                if q[1]:
                    t["short"].append((q[1] / 1e18, b))
    rows = []
    for i, t in tot.items():
        t["short"].sort(reverse=True)
        rows.append({"pool": pools[i][0], "comptroller": pools[i][1], "markets": mk[i], "read": t["read"], "unread": t["bad"], "short": t["short"]})
    rows.sort(key=lambda r: -sum(s for s, _ in r["short"]))
    for r in rows:
        s = sum(x for x, _ in r["short"])
        if s >= a.min or r["unread"]:
            print(r["comptroller"], r["pool"][:28], "市場", len(r["markets"] or []), "読めた", r["read"], "読めない", r["unread"], "割れている", len(r["short"]), "足りない額の合計 %.4g" % s, "最大 %.4g" % (r["short"][0][0] if r["short"] else 0))
    print("読めた借り手", sum(r["read"] for r in rows), "読めない", sum(r["unread"] for r in rows), "割れている", sum(len(r["short"]) for r in rows))
    if a.out:
        json.dump(rows, open(a.out, "w", encoding="utf-8"), ensure_ascii=False)


if __name__ == "__main__":
    main()
