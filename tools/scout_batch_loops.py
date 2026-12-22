"""偵察役：受領書の答えから「輪が閉じて呼び出し先に利益が残った」取引を契約ごとに集める（12-22 scout-pc）。

読むだけ。RPC は呼ばない。

なぜ：
- サーバーの流し見（status/scout_tx_hits）と u_earner_verify は送り主（EOA）の増減を中心に見るので、利益を契約に残す相手は
  流し見の当たりに出ず、one_sided になる。ここでは送り主＋呼び出し先の合計で見る。
- 受領書の erc20_net には native（ETH・BNB など）の動きが出ない。V4 の PoolManager などに native で払った取引は
  「増えただけ」に見えて利益が大きく出る（bsc 0x5dafdaad：WBNB +0.4514 と見えたが、
  0x28e2ea09 が ETH を出しただけの行がある＝BNB で払ったと推測）。相手の側でない・0 番地でない口座が「減っただけ」なら native の足ありとして分ける。

判定:
  輪（閉じている）   : 相手の側は増えただけ、ほかの口座に「減っただけ」が無い（プールはどれも出と入りの両方がある）
  native の足あり    : 相手の側は増えただけだが、ほかに「減っただけ」の口座がある（native の支払い・引き出し・受け取りの見分けがつかない）
                       清算の借り手（担保が減っただけ）や、LP を別の口座に置くプールもここに入るので、額の大きいものは受領書を見る
  （swap・pay・flat・fail は数えるだけ）

使い方（clone の根で）:
  git fetch origin +refs/heads/wiki:refs/remotes/origin/wiki
  PYTHONUTF8=1 python tools/scout_batch_loops.py --id-prefix scout-20261222-1930 [--out x.md] [--top 80]
"""
import argparse
import glob
import json
import os
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scout_batch_classify as C  # noqa: E402

ZERO = "0x" + "0" * 40


def kind(t):
    """→ (種類, 相手の側の差し引き)。種類は classify_tx の gain・loop_pos を loop と native に分け直したもの。"""
    k, net = C.classify_tx(t)
    if k not in ("gain", "loop_pos"):
        return k, net
    actor = {(t.get("from") or "").lower(), (t.get("to") or "").lower(), ZERO}
    for addr, toks in (t.get("erc20_net") or {}).items():
        vals = [int(v) for v in toks.values()]
        if addr.lower() not in actor and any(v < 0 for v in vals) and not any(v > 0 for v in vals):
            return "native", net
    return "loop", net


def ledger_text():
    s = [os.path.basename(p) for p in glob.glob("notes/ledger/*")]
    s += [open(p, encoding="utf-8").read() for p in glob.glob("notes/ledger/batch-*.md")]
    return "\n".join(s).lower()


def load(prefix):
    seen, out = set(), []
    for p in C.list_answers():
        if not os.path.basename(p).startswith(prefix):
            continue
        d = json.loads(C.git_show(p))
        for t in d.get("txs") or []:
            h = (t.get("tx") or "").lower()
            if t.get("error") or not h or (d.get("chain"), h) in seen:
                continue
            seen.add((d.get("chain"), h))
            out.append((d.get("chain"), t))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--id-prefix", required=True)
    ap.add_argument("--out", default="")
    ap.add_argument("--top", type=int, default=80)
    a = ap.parse_args()
    led = ledger_text()
    txs = load(a.id_prefix)
    cnt, g = Counter(), defaultdict(list)
    for ch, t in txs:
        k, net = kind(t)
        cnt[k] += 1
        if k in ("loop", "native") and (t.get("to") or "")[:10] not in C.PUBLIC_ENTRY:
            g[(ch, t.get("to") or "")].append((k, t, net))
    rows = []
    for (ch, to), v in g.items():
        loops = [x for x in v if x[0] == "loop"]
        if not loops:
            continue
        net = Counter()
        for _, _, n in loops:
            for tok, x in n.items():
                net[tok] += x
        fr = {t["from"] for _, t, _ in loops}
        rows.append((len(loops), ch, to, sorted(fr), len(v) - len(loops), net,
                     sum(int(t.get("gas_cost_wei") or 0) for _, t, _ in loops) / 1e18, loops[0][1]))
    rows.sort(key=lambda r: (-r[0], r[1]))
    L = ["取引 %d 件：%s。輪が閉じた契約 %d。" % (len(txs), "、".join("%s %d" % kv for kv in cnt.most_common()), len(rows)), "",
         "| チェーン | 呼び出し先 | 送り主（人数） | 輪 | native の足 | 差し引き（送り主＋呼び出し先） | ガス(native) | 関数 | 台帳 | 例の取引 |",
         "|---|---|---|---|---|---|---|---|---|---|"]
    for n, ch, to, fr, nn, net, gas, t in rows[:a.top]:
        s = []
        for tok, x in net.most_common(3):
            f = C.fmt_known(ch, tok, x)
            s.append("%s %+.5g" % f if f else "%s %+.4g(生)" % (tok[:10], x))
        L.append("| %s | %s | %s（%d） | %d | %d | %s | %.3g | %s | %s | %s |" % (
            ch, to, fr[0][:10], len(fr), n, nn, "・".join(s), gas, t.get("selector"),
            "あり" if to[:10].lower() in led else "無し", t["tx"]))
    text = "\n".join(L) + "\n"
    if a.out:
        open(a.out, "w", encoding="utf-8", newline="\n").write(text)
    print(text if not a.out else L[0])


if __name__ == "__main__":
    main()
