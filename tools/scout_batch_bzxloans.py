"""偵察役：bZx 型（Ooki・Sovryn）の貸し借りの、開いたままの借金を全部並べ、清算で残る額を出す（2026-12-25 scout-pc）。

なぜ：この型は契約が getActiveLoans(始め, 件数, 危ないものだけ) で借金の一覧と「返せる最大・受け取れる最大」を自分で答える。
ログも借り手の名簿も要らないので、止まった組に黒字の清算が残っていないかを公開ノードだけで見られる。読むだけ。
残り ＝ 受け取れる担保（借入通貨に換算）− 返す額。換算の値段は契約が答える今の担保の余り（currentMargin）から逆に出す（係の値段。DEX の売値ではない）。

使い方（clone の根で）:
  PYTHONUTF8=1 python tools/scout_batch_bzxloans.py [--chains bsc,polygon] [--out x.json]
"""
import argparse
import importlib.util
import json
import os

from eth_utils import keccak

HERE = os.path.dirname(os.path.abspath(__file__))
_s = importlib.util.spec_from_file_location("so", os.path.join(HERE, "scout_batch_staleoracle_survey.py"))
so = importlib.util.module_from_spec(_s)
_s.loader.exec_module(so)

PROTO = {
    "ethereum": "0xD8Ee69652E4e4838f2531732a46d1f7F584F0b7f",
    "bsc": "0xD154eE4982b83a87b0649E5a7DDA1514812aFE1f",
    "polygon": "0x059D60a9CEfBc70b9Ea9FFBb9a041581B1dFA6a8",
    "arbitrum": "0x37407F3178ffE07a6cF5C847F8f680FEcf319FAB",
    "optimism": "0xAcedbFd5Bc1fb0dDC948579d4195616c05E74Fd1",
    "rsk": "0x5A0D867e0D70Fcc6Ade25C3F1B89d618b5B4Eaa7",
}


def sel(x):
    return "0x" + keccak(text=x)[:4].hex()


def parse(raw):
    """getActiveLoans の戻り値 → 借金の並び。項目の数は全体の長さから出す（版で違う）"""
    h = (raw or "0x")[2:]
    if len(h) < 128:
        return None
    n = int(h[64:128], 16)
    if not n:
        return []
    size = (len(h) - 128) // 64 // n
    if size < 15:
        return None
    out = []
    for k in range(n):
        v = [int(h[128 + (k * size + j) * 64:128 + (k * size + j + 1) * 64], 16) for j in range(size)]
        # 15 項目＝Sovryn（loanId, loanToken, collateralToken, …, currentMargin=10, maxLiquidatable=13）、17 項目＝Ooki（2 番目に種類・期限が入る）
        lt, mg, pay = (1, 10, 13) if size == 15 else (2, 11, 13)
        out.append({"id": "0x%064x" % v[0], "loan": "0x%040x" % v[lt], "coll": "0x%040x" % v[lt + 1], "principal": v[lt + 2], "collateral": v[lt + 3], "margin": v[mg] / 1e18, "max_pay": v[pay], "max_seize": v[pay + 1]})
    return out


def gain(x):
    """(返す額, 残り)。借入通貨の最小の単位。担保が借金より少ない（margin 0）ものは値段を出せないので None"""
    if x["margin"] <= 0 or not x["collateral"] or not x["max_pay"]:
        return None
    price = x["principal"] * (1 + x["margin"] / 100) / x["collateral"]
    return x["max_pay"], x["max_seize"] * price - x["max_pay"]


def loans(chain, proto, page=10):
    head = so.quick(chain, [{"method": "eth_call", "params": [{"to": proto, "data": sel("getActiveLoansCount()")}, "latest"]}])[0]
    n = int(head, 16) if isinstance(head, str) and len(head) > 2 else None
    top = n if n is not None else 400
    rows, bad = [], 0
    starts = list(range(0, top, page))
    for i in range(0, len(starts), 20):
        calls = [{"method": "eth_call", "params": [{"to": proto, "data": sel("getActiveLoans(uint256,uint256,bool)") + "%064x%064x%064x" % (s, page, 0)}, "latest"]} for s in starts[i:i + 20]]
        for r in so.quick(chain, calls):
            p = parse(r)
            if p is None:
                bad += 1
            else:
                rows += p
    return n, rows, bad, len(starts)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--chains", default="")
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    allr = {}
    for c in [x for x in a.chains.split(",") if x] or PROTO:
        n, rows, bad, pages = loans(c, PROTO[c])
        allr[c] = rows
        toks = sorted({r["loan"] for r in rows} | {r["coll"] for r in rows})
        m = so.multicall(c, [x for t in toks for x in ((t, sel("symbol()")[2:]), (t, sel("decimals()")[2:]))])
        name = {t: ((m[2 * k][1][64:].replace(b"\0", b"").decode("utf8", "ignore") if m[2 * k] and m[2 * k][0] else "?"), int.from_bytes(m[2 * k + 1][1][:32], "big") if m[2 * k + 1] and m[2 * k + 1][0] else 18) for k, t in enumerate(toks)}
        un = [r for r in rows if r["max_pay"]]
        good = sorted([(gain(r), r) for r in un if gain(r)], key=lambda z: -z[0][1] / 10 ** name[z[1]["loan"]][1])
        print("##", c, "借金の数", n, "読めた", len(rows), "読めない頁", bad, "/", pages, "清算できる", len(un), "うち担保が残るもの", len(good), flush=True)
        for (pay, left), r in good[:15]:
            s, d = name[r["loan"]]
            print("  ", r["id"], name[r["coll"]][0], "→", s, "返す %.6g" % (pay / 10 ** d), "残り %.5g" % (left / 10 ** d), "余り %.2f%%" % r["margin"])
    if a.out:
        json.dump(allr, open(a.out, "w", encoding="utf-8"), ensure_ascii=False)


if __name__ == "__main__":
    main()
