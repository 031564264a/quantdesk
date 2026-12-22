"""偵察役：受領書の答えから「利益を送り主・呼び出し先とは別の口座に送る」「利益を native（ETH）で抜く」相手を集める（12-22 scout-pc）。

読むだけ。RPC は呼ばない。notes/coverage_axes.md の 2 つの軸（まだ見ていなかった）：
  payout : 送り主＋呼び出し先の ERC20 の出入りがゼロで、別の口座 1 つだけが「値段の要らないトークン（classify の KNOWN）が増えただけ」、
           ほかに「減っただけ」の口座が無い（＝誰かの支払いではなく、プールの間の差が残った）
  unwrap : 送り主＋呼び出し先に減ったトークンが無く、WETH が増えて、それをほとんどほどいた（wrap_net で打ち消す）。
           ほかに「減っただけ」の口座が無い。ほどいた ETH が手元に残ったのか、支払い（ブロックの作り手・売り手）に使ったのかは
           受領書では分からないので、残高の差（eth_getBalance を前のブロックと同じブロックで）で確かめる
どちらも、同じ (チェーン, 呼び出し先) で 2 回以上あり、送り主が 4 人以下のものだけ出す（多いのは公開の入口）。

使い方：
  PYTHONUTF8=1 python tools/scout_batch_payout.py [--id-prefix scout-] [--out x.md] [--min 2]
"""
import argparse
import json
import os
import subprocess
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scout_batch_classify as C  # noqa: E402

ZERO = "0x" + "0" * 40


def books(t):
    """口座 → {トークン: 差し引き}（ほどき・包みを足したもの）と、ほどき・包みだけのもの。"""
    b, w = defaultdict(Counter), defaultdict(Counter)
    for part in ("erc20_net", "wrap_net"):
        for a, toks in (t.get(part) or {}).items():
            for k, v in toks.items():
                b[a.lower()][k.lower()] += int(v)
                if part == "wrap_net":
                    w[a.lower()][k.lower()] += int(v)
    return b, w


def kind(chain, t):
    """→ (種類, 口座, トークン, 額) か None。"""
    if t.get("status") != 1:
        return None
    me = {(t.get("from") or "").lower(), (t.get("to") or "").lower()}
    b, w = books(t)
    known = C.KNOWN.get(chain, {})
    mine, gained, onlyup = Counter(), Counter(), []
    for a, toks in b.items():
        pos = [k for k, v in toks.items() if v > 0]
        neg = [k for k, v in toks.items() if v < 0]
        if a in me:
            mine.update(toks)
            for k, v in w[a].items():
                if v < 0:
                    gained[k] += -v
            continue
        if a == ZERO:
            continue
        if neg and not pos:
            return None
        if pos and not neg:
            onlyup.append((a, pos, toks))
    if any(v < 0 for v in mine.values()):
        return None
    left = {k: v for k, v in mine.items() if v}
    if gained and not onlyup:
        k, v = gained.most_common(1)[0]
        if k in known and all(x in known for x in left):
            return "unwrap", (t.get("to") or "").lower(), k, v
    if not left and len(onlyup) == 1:
        a, pos, toks = onlyup[0]
        if len(pos) == 1 and pos[0] in known:
            return "payout", a, pos[0], toks[pos[0]]
    return None


def answers(prefix):
    names = [p for p in C.list_answers() if os.path.basename(p).startswith(prefix)]
    p = subprocess.run(["git", "cat-file", "--batch"], input="".join("origin/wiki:%s\n" % n for n in names).encode(), capture_output=True)
    buf, i = p.stdout, 0
    for _ in names:
        j = buf.index(b"\n", i)
        n = int(buf[i:j].split()[-1])
        yield json.loads(buf[j + 1:j + 1 + n])
        i = j + 2 + n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--id-prefix", default="")
    ap.add_argument("--out", default="")
    ap.add_argument("--min", type=int, default=2)
    a = ap.parse_args()
    seen, g, n = set(), defaultdict(list), 0
    for d in answers(a.id_prefix):
        ch = d.get("chain")
        for t in d.get("txs") or []:
            h = (t.get("tx") or "").lower()
            if not h or t.get("error") or (ch, h) in seen:
                continue
            seen.add((ch, h))
            n += 1
            r = kind(ch, t)
            if r:
                g[(r[0], ch, (t.get("to") or "").lower())].append((t, r))
    rows = []
    for (k, ch, to), v in g.items():
        fr = Counter(t["from"].lower() for t, _ in v)
        if len(v) < a.min or len(fr) > 4 or to[:10] in C.PUBLIC_ENTRY:
            continue
        tot = Counter()
        for _, r in v:
            tot[r[2]] += r[3]
        gas = sum(int(t.get("gas_cost_wei") or 0) for t, _ in v) / 1e18
        rows.append((k, ch, to, fr, v, tot, gas))
    rows.sort(key=lambda r: (r[0], -len(r[4])))
    L = ["受領書 %d 件を読み、形に合ったのは payout %d・unwrap %d 取引。表は同じ呼び出し先で %d 回以上・送り主 4 人以下の %d 組。" % (
        n, sum(len(v) for k, v in g.items() if k[0] == "payout"), sum(len(v) for k, v in g.items() if k[0] == "unwrap"), a.min, len(rows)), "",
        "| 形 | チェーン | 呼び出し先 | 送り主 | 回数 | 増えた口座 | 合計（支払いを引く前） | ガス(native) | 例の取引 |", "|---|---|---|---|---|---|---|---|---|"]
    for k, ch, to, fr, v, tot, gas in rows:
        rec = Counter(r[1] for _, r in v)
        L.append("| %s | %s | %s | %s | %d | %s | %s | %.3g | %s |" % (
            k, ch, to, "・".join(x[:10] for x in fr), len(v), "・".join("%s×%d" % (x[:10], c) for x, c in rec.most_common(2)) if k == "payout" else "ほどいた",
            "・".join(C.fmt_known(ch, x, y) and "%s %+.5g" % C.fmt_known(ch, x, y) for x, y in tot.most_common(2)), gas, v[0][0]["tx"]))
    s = "\n".join(L) + "\n"
    if a.out:
        open(a.out, "w", encoding="utf-8", newline="\n").write(s)
    print(s if not a.out else L[0])


if __name__ == "__main__":
    main()
