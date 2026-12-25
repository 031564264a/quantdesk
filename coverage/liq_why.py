"""借入のある口座が相手でも理由なしで取り消す compound_v2 型について、取り消しの元がどこかを直接呼んで確かめる（eth_call だけ）。

見るもの：comptroller の getAccountLiquidity(口座)、oracle の getUnderlyingPrice(借りた市場・担保の市場)、同じ市場で返済（repayBorrowAllowed）が通るか。
契約の全部の市場で値段の関数が取り消すか 0 を返し（接続先 2 つで同じ答え）、口座の健全性の計算も通らない → 今は清算できない（infeasible、理由つき）。
値段が読める市場が 1 つでも残る・答えが不明な市場があるときは、判定なしのまま。
使い方：python coverage/liq_why.py
"""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

from common import Evm, RpcError, addr_word, ev, load, now, pad_addr, save, word
from liq_borrowers import ctokens
from liq_scan import arr_addrs, u


def solid(evm, urls, to, sig, *args):
    """接続先 2 つ以上で同じ答えのときだけ信じる。→ ("ok", 値) / ("revert", None) / ("?", None)"""
    got = []
    for url in urls:
        ok, r = u(Evm([url]), to, sig, *args)
        if ok is None:
            continue
        got.append(("ok", r) if ok is True and len(r) > 2 else ("revert", None))
        if len(got) == 2:
            break
    if len(got) == 2 and got[0][0] == got[1][0]:
        return got[0]
    return ("?", None) if len(got) != 1 else (got[0][0] + "1", got[0][1])     # 接続先が 1 つだけなら印を付ける


def main():
    conn, d = load("conn.json", {}), load("liq_borrowers.json", {})
    extra = {f"eip155:{x['chain_id']}": [e["url"] for e in x["endpoints"]] for x in load("relay_public_rpcs.json", [])}
    todo = [m for m in d["markets"] if m["status"] == "unexplored" and m["family"] == "compound_v2" and m.get("target")]
    print("対象", len(todo), flush=True)

    def one(m):
        urls = [h["url"] for h in (conn.get(m["chain"]) or {}).get("http_ok", [])]
        urls += [x for x in extra.get(m["chain"], []) if x not in urls]
        e, c, who = Evm(urls), m["debt_market"], m["target"]
        try:
            acct = solid(e, urls, m["contract"], "getAccountLiquidity(address)", pad_addr(who))
            ok, o = u(e, m["contract"], "oracle()")
            oracle = addr_word(o, 0) if ok is True and word(o, 0) else None
            ok, ai = u(e, m["contract"], "getAssetsIn(address)", pad_addr(who))
            mk = [c] + [a for a in (arr_addrs(ai) if ok is True and word(ai, 1) else []) if a.lower() != c.lower()][:8]
            px = {}
            for a in mk if oracle else []:
                k, r = solid(e, urls, oracle, "getUnderlyingPrice(address)", pad_addr(a))
                px[a] = k if k != "ok" and k != "ok1" else ("0" if word(r, 0) == 0 else "値あり")
        except RpcError as x:
            return m, {"error": str(x)[:80]}
        w = {"getAccountLiquidity": acct[0], "err": word(acct[1], 0) if acct[1] else None, "short": word(acct[1], 2) if acct[1] else None, "oracle": oracle, "price": px}
        if acct[0] == "revert" and any(k in ("revert", "0") for k in px.values()):      # この口座は値段で止まる。ほかの市場も全部見る
            rest = {}
            for a in ctokens(e, m["contract"]) or []:
                k, r = solid(e, urls, oracle, "getUnderlyingPrice(address)", pad_addr(a))
                rest[a] = k if not k.startswith("ok") else ("0" if word(r, 0) == 0 else "値あり")
            w["price_all"] = rest
        return m, w
    with ThreadPoolExecutor(12) as ex:
        res = list(ex.map(one, todo))
    for m, w in res:
        m["why_check"] = w
        al = w.get("price_all") or {}
        if al and all(k in ("revert", "0") for k in al.values()):
            r = f"今は全 {len(al)} 市場の値段が読めず清算できない（oracle の getUnderlyingPrice が全部取り消しか 0。借入のある口座の健全性の計算も取り消し）"
            m.update(status="infeasible", permission="broken", reason=r)
            m.setdefault("evidence", []).append(ev("onchain_state", "eth_call（接続先 2 つで同じ答え）", w))
    d["at"] = now()
    save("liq_borrowers.json", d)
    print(Counter(m["status"] for m, _ in res))
    print(Counter((m["chain_name"], m["status"], w.get("getAccountLiquidity"), w.get("err"), bool(w.get("short")), "/".join(sorted(set((w.get("price") or {}).values()))), str(m["sim"])[:40]) for m, w in res).most_common(70))


if __name__ == "__main__":
    main()
