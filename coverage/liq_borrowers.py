"""EVM の清算：試算の相手が「借入の無い番地」だと理由なしで取り消す契約を、借入のある実在の口座を相手にもう一度試算する。

対象＝判定がつかず、借入のある compound_v2・aave_v2・aave_v3。借り手は Borrow の記録を新しい方からさかのぼって探し、今も借入があることを契約で確かめる。
送り主は関係ない番地（0x…c0ffee01）、返す額 1、eth_call だけ（署名・送信なし）。健全性の確認まで進めば open。
出力：data/coverage/liq_borrowers.json（report_enum.py が、判定がつかない市場だけに当てる）。使い方：python coverage/liq_borrowers.py
"""
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

from common import Evm, RpcError, addr_word, ev, load, now, pad_addr, pad_int, save, sel, topic, word
from enum_scan import RANDOM
from liq_scan import arr_addrs, classify_sim, u
from report_enum import evm_liq

T_COMP = topic("Borrow(address,uint256,uint256,uint256)")
T_V2 = topic("Borrow(address,address,address,uint256,uint256,uint256,uint16)")
T_V3 = topic("Borrow(address,address,address,uint256,uint8,uint256,uint16)")
SPANS = (10 ** 9, 1_000_000, 100_000, 10_000, 2_000, 500)
SEC = 60            # 1 市場で記録を探す時間の上限（秒）


def logs_back(urls, addr, tp, dl):
    """新しい方からさかのぼって記録を返す（まとまりごとに yield）。通る最大の幅の接続先を使う。"""
    for span in SPANS:
        for url in urls:
            if time.time() > dl:
                return
            e = Evm([url])
            try:
                top = e.block_number()
                q = {"address": addr, "topics": [tp]}
                got = e.call("eth_getLogs", [{**q, "fromBlock": hex(max(0, top - span)), "toBlock": hex(top)}], tries=1)
            except RpcError:
                continue
            yield got[::-1]
            hi = top - span - 1
            while hi > 0 and time.time() < dl:
                try:
                    got = e.call("eth_getLogs", [{**q, "fromBlock": hex(max(0, hi - span)), "toBlock": hex(hi)}], tries=2)
                except RpcError:
                    return
                if got:
                    yield got[::-1]
                hi -= span + 1
            return


def ctokens(evm, comp_addr):
    """市場の一覧。getAllMarkets が無い型（Ola など）は allMarkets(番号) を 1 つずつ聞く。読めなければ None。"""
    ok, am = u(evm, comp_addr, "getAllMarkets()")
    if ok is True and word(am, 1) is not None:
        return arr_addrs(am)[:80]
    out = []
    for i in range(80):
        ok, r = u(evm, comp_addr, "allMarkets(uint256)", pad_int(i))
        if ok is not True or not word(r, 0):
            break
        out.append(addr_word(r, 0))
    return out or None


def judge_comp(evm, m, c, who):
    """借入のある口座 who を相手に、返す額 1 の清算を試算する → (permission, 理由)。"""
    ok, ai = u(evm, m["contract"], "getAssetsIn(address)", pad_addr(who))
    coll = ([a for a in arr_addrs(ai) if a.lower() != c.lower()] if ok is True and word(ai, 1) else []) or [c]
    ok, r = u(evm, m["contract"], "liquidateBorrowAllowed(address,address,address,address,uint256)", pad_addr(c), pad_addr(coll[0]),
              pad_addr(RANDOM), pad_addr(who), pad_int(1), frm=c)
    if ok is True and word(r, 0) in (0, 3):
        return "open", {0: "liquidateBorrowAllowed が許可", 3: "INSUFFICIENT_SHORTFALL（健全性の確認まで進んだ）"}[word(r, 0)]
    if ok is True and word(r, 0) is not None:
        p, s = ("denied", "UNAUTHORIZED") if word(r, 0) == 1 else ("unclear", f"コード {word(r, 0)}")
    else:
        p, s = classify_sim(ok, r, "comp2")
    if p == "unclear":
        ok, r = u(evm, c, "liquidateBorrow(address,uint256,address)", pad_addr(who), pad_int(1), pad_addr(coll[0]), frm=RANDOM)
        if ok is not True:          # 番号を返すだけの古い CToken は、通ったように見えても理由が分からないので数えない
            p2, s2 = classify_sim(ok, r, "comp2")
            p, s = (p2, s2) if p2 != "unclear" else (p, f"{s}／liquidateBorrow：{s2}")
    return p, s


def block_at(evm, ts, top):
    """時刻 ts 以前の最後のブロック（二分探索）。"""
    lo, hi = 0, top
    while lo < hi:
        mid = (lo + hi + 1) // 2
        b = evm.call("eth_getBlockByNumber", [hex(mid), False])
        if b and int(b["timestamp"], 16) <= ts:
            lo = mid
        else:
            hi = mid - 1
    return lo


def last_block(evm, c, top, raw):
    """raw(関数名) → 値。最後に利息を付けたブロック（時刻で数える型は時刻からブロックへ直す）。"""
    v = raw("accrualBlockNumber()")
    if v and v <= top:
        return v
    t = v if v and v > 1_500_000_000 else raw("accrualBlockTimestamp()")
    return block_at(evm, t, top) if t and 1_500_000_000 < t < 1 << 33 else None


def call_any(urls, method, params):
    """古い状態・古いログに答える接続先が 1 つでもあれば、その答え。無ければ RpcError（最後の断りの文）。"""
    err = "接続先なし"
    for url in urls:
        try:
            r = Evm([url]).call(method, params, tries=1)
            if r is not None and r != "0x":
                return r
            err = "空の返事"
        except RpcError as e:
            err = str(e)[:160]
    raise RpcError(err)


WALK = 25


def walk_comp(evm, urls, m, dl):
    """最後に利息を付けたブロック（accrualBlockNumber）から逆にたどり、動かした口座の中から借入のある口座を探す。
    返り値 (結果 or None, たどれなかった所の一覧)。"""
    cts = ctokens(evm, m["contract"])
    last, stuck = None, []
    if not cts:
        return None, [{"why": "getAllMarkets を読めない"}]
    top = evm.block_number()
    for c in cts:
        if time.time() > dl:
            stuck.append({"ctoken": c, "step": "時間切れ"})
            break
        ok, tb = u(evm, c, "totalBorrows()")
        if ok is not True or not word(tb, 0):
            continue
        def raw_now(sig, c=c):
            ok, x = u(evm, c, sig)
            return word(x, 0) if ok is True else None
        blk = last_block(evm, c, top, raw_now)
        if not blk:
            stuck.append({"ctoken": c, "step": "最後に動いたブロックを読めない"})
            continue
        seen = set()
        for i in range(WALK):
            try:
                lg = call_any(urls, "eth_getLogs", [{"address": c, "fromBlock": hex(blk), "toBlock": hex(blk)}])
            except RpcError as e:
                stuck.append({"ctoken": c, "step": "logs", "block": blk, "why": str(e)})
                break
            words = [t[2:] for x in lg for t in x["topics"][1:]] + [x["data"][2:][k:k + 64] for x in lg for k in range(0, len(x["data"]) - 2, 64)]
            for w in words:
                who = "0x" + w[-40:]
                if len(w) != 64 or w[:24] != "0" * 24 or int(w, 16) < 1 << 120 or who in seen:
                    continue
                seen.add(who)
                ok, bb = u(evm, c, "borrowBalanceStored(address)", pad_addr(who))
                if ok is not True or not word(bb, 0):
                    continue
                p, s = judge_comp(evm, m, c, who)
                last = (p, s, who, c, len(seen))
                if p != "unclear":
                    return last, stuck
            if time.time() > dl or blk < 2:
                break
            try:
                def raw_old(sig, c=c, at=blk - 1):
                    try:
                        return word(call_any(urls, "eth_call", [{"to": c, "data": sel(sig)}, hex(at)]), 0)
                    except RpcError as e:
                        if "revert" in str(e).lower():       # この型には無い関数
                            return None
                        raise
                blk2 = last_block(evm, c, blk - 1, raw_old)
            except RpcError as e:
                stuck.append({"ctoken": c, "step": "archive", "block": blk, "why": str(e)})
                break
            if not blk2 or blk2 >= blk:
                break
            blk = blk2
    return last, stuck


def comp(evm, urls, m, dl):
    cts = ctokens(evm, m["contract"])
    if not cts:
        return None
    last, tried = None, 0
    for c in cts:
        ok, tb = u(evm, c, "totalBorrows()")
        if ok is not True or not word(tb, 0):
            continue
        seen = set()
        for lg in logs_back(urls, c, T_COMP, min(dl, time.time() + SEC / 3)):
            for x in lg:
                who = addr_word(x["data"], 0).lower()
                if who in seen or len(seen) > 12:
                    continue
                seen.add(who)
                ok, bb = u(evm, c, "borrowBalanceStored(address)", pad_addr(who))
                if ok is not True or not word(bb, 0):
                    continue
                tried += 1
                p, s = judge_comp(evm, m, c, who)
                if p != "unclear":
                    return p, s, who, c, tried
                last = (p, s, who, c, tried)
                if tried >= 6:
                    return last
            if len(seen) > 12 or time.time() > dl:
                break
        if time.time() > dl:
            break
    return last


def aave(evm, urls, m, dl):
    pool, v3 = m["contract"], m["family"] == "aave_v3"
    ok, rl = u(evm, pool, "getReservesList()")
    if ok is not True:
        return None
    toks = {}
    for a in arr_addrs(rl)[:80]:
        ok, rd = u(evm, pool, "getReserveData(address)", pad_addr(a))
        if ok is True and word(rd, 10) is not None:
            toks[a.lower()] = (addr_word(rd, 8 if v3 else 7), addr_word(rd, 10 if v3 else 9))
    last, seen, tried = None, set(), 0
    for lg in logs_back(urls, pool, T_V3 if v3 else T_V2, dl):
        for x in lg:
            debt, who = "0x" + x["topics"][1][-40:], "0x" + x["topics"][2][-40:]
            if (debt, who) in seen or debt not in toks:
                continue
            seen.add((debt, who))
            ok, b = u(evm, toks[debt][1], "balanceOf(address)", pad_addr(who))
            if ok is not True or not word(b, 0):
                continue
            coll = None
            for a, (at, _) in toks.items():
                ok, b = u(evm, at, "balanceOf(address)", pad_addr(who))
                if ok is True and word(b, 0):
                    coll = a
                    if a != debt:
                        break
            if not coll:
                continue
            tried += 1
            ok, r = u(evm, pool, "liquidationCall(address,address,address,uint256,bool)", pad_addr(coll), pad_addr(debt), pad_addr(who), pad_int(1), pad_int(0), frm=RANDOM)
            p, s = classify_sim(ok, r, "aave")
            if p != "unclear":
                return p, s, who, debt, tried
            last = (p, s, who, debt, tried)
            if tried >= 6:
                return last
        if time.time() > dl:
            break
    return last


def main():
    conn, prev = load("conn.json", {}), {m["id"]: m for m in load("liq_borrowers.json", {}).get("markets", [])}
    ms = [m for m in evm_liq(load("enum_scan.json", {}), load("liq_families.json", {})).values()
          if m["status"] == "unexplored" and (m.get("sub_with_borrow") or 0) > 0 and m["family"] in ("compound_v2", "aave_v2", "aave_v3")]
    print("対象", len(ms), flush=True)

    def one(m):
        urls = [h["url"] for h in (conn.get(m["chain"]) or {}).get("http_ok", [])]
        out = {k: m.get(k) for k in ("id", "chain", "chain_name", "contract", "family", "found_by", "sub_total", "sub_with_borrow")}
        try:
            r = (comp if m["family"] == "compound_v2" else aave)(Evm(urls), urls, m, time.time() + SEC * 2)
        except Exception as e:  # noqa: BLE001
            r = None
            out["reason"] = f"{type(e).__name__}: {e}"[:120]
        if r is None:
            return {**out, "status": "unexplored", "permission": "unverified", "sim": None, "reason": out.get("reason") or "今も借入のある口座を記録から見つけられなかった"}
        p, s, who, c, n = r
        return {**out, "permission": p, "sim": s, "target": who, "debt_market": c, "borrowers_tried": n,
                "status": {"open": "can", "denied": "infeasible"}.get(p, "unexplored"), "reason": s,
                "evidence": [ev("simulation", f"eth_call 清算の関数を {RANDOM} から、借入のある実在の口座 {who} を相手に", {"result": s})]}
    with ThreadPoolExecutor(16) as ex:
        res = list(ex.map(one, ms))
    for r in res:
        if r["status"] != "unexplored" or r["id"] not in prev:
            prev[r["id"]] = r
    save("liq_borrowers.json", {"at": now(), "markets": list(prev.values())})
    print(Counter((r["family"], r["status"]) for r in res))
    print(Counter(str(r["reason"])[:90] for r in res).most_common(25))


def walk():
    """main で決まらなかった compound_v2 を、最後に動いたブロックから逆にたどって調べる。たどれない所は liq_borrowers_stuck.json へ（中継に頼む分）。"""
    conn, d = load("conn.json", {}), load("liq_borrowers.json", {})
    todo = [m for m in d["markets"] if m["status"] == "unexplored" and m["family"] == "compound_v2"]
    if sys.argv[2:] == ["notarget"]:        # 借り手がまだ見つからない市場だけ
        todo = [m for m in todo if not m.get("target")]
    extra = {f"eip155:{x['chain_id']}": [e["url"] for e in x["endpoints"]] for x in load("relay_public_rpcs.json", [])}   # wiki の status/public_rpcs.json（公開の接続先）
    print("対象", len(todo), flush=True)

    def one(m):
        urls = [h["url"] for h in (conn.get(m["chain"]) or {}).get("http_ok", [])]
        urls += [x for x in extra.get(m["chain"], []) if x not in urls]
        try:
            return m, *walk_comp(Evm(urls), urls, m, time.time() + 240)
        except Exception as e:  # noqa: BLE001
            return m, None, [{"why": f"{type(e).__name__}: {e}"[:120]}]
    with ThreadPoolExecutor(12) as ex:
        res = list(ex.map(one, todo))
    stuck = {}
    for m, r, st in res:
        if r:
            p, s, who, c, n = r
            m.update(permission=p, sim=s, target=who, debt_market=c, borrowers_tried=n, reason=s,
                     status={"open": "can", "denied": "infeasible"}.get(p, "unexplored"),
                     evidence=[ev("simulation", f"eth_call 清算の関数を {RANDOM} から、借入のある実在の口座 {who} を相手に（最後に動いたブロックから逆にたどって見つけた）", {"result": s})])
        if m["status"] == "unexplored" and st:
            stuck[m["id"]] = st
    d["at"] = now()
    save("liq_borrowers.json", d)
    save("liq_borrowers_stuck.json", {"at": now(), "markets": stuck})
    print(Counter(m["status"] for m, _, _ in res), "たどれない所が残る市場", len(stuck))
    print(Counter((m["chain_name"], s.get("step"), str(s.get("why"))[:60]) for m, _, _ in res if m["id"] in stuck for s in stuck[m["id"]]).most_common(40))


if __name__ == "__main__":
    walk() if sys.argv[1:2] == ["walk"] else main()
