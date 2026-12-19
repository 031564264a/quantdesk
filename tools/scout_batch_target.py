"""偵察役：答え待ちの相手を「呼び出し先」で引き直す（12-19 scout-pc）。
読むだけ。RPC は呼ばない。

tools/scout_batch_plausible.py は、ノートの証拠の取引そのものの受領書が届くまで「答え待ち」にする。
でも同じ呼び出し先を呼ぶ別の取引の受領書は、前の回の答え（wiki status/rpc_answers/*.json）に届いていることがある。
ここでは、まとめの表（notes/ledger/batch-*.md）の「答え待ち」の行の (チェーン, 呼び出し先の先頭 10 文字) を集め、
すべての答えから to がそれに当たる取引を探して、差し引きの形で呼び出し先ごとに仕分ける。

形（成功した取引ごと）:
  inventory_swap : 送り主に ERC20 の出入りが無く、呼び出し先の契約が増えたものと減ったものの両方を持つ
                   （契約の在庫で売り買い＝自己資金）
  sender_swap    : 送り主に増えたものと減ったものの両方（利用者の売買）
  gain           : 送り主＋呼び出し先で増えたものだけ（片側の受け取りか、輪の差し引き）
  pay / flat     : 減っただけ／出入り無し
判定（呼び出し先ごと。成功 2 件以上）:
  まねない（在庫の売買）       : inventory_swap が過半
  まねない（利用者の売買）     : sender_swap が過半
  深掘り候補（受け取りだけ）   : gain が過半
  保留                         : それ以外・成功 1 件以下

使い方（clone の根で）:
  git fetch origin +refs/heads/wiki:refs/remotes/origin/wiki
  PYTHONUTF8=1 python tools/scout_batch_target.py --table notes/ledger/batch-20261219-1410-plausible.md [--out x.md]
"""
import argparse
import importlib.util
import json
import os
import subprocess
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))


def _classify_mod():
    spec = importlib.util.spec_from_file_location("cl", os.path.join(HERE, "scout_batch_classify.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def waiting_targets(table_text):
    """表の「答え待ち」の行から {(chain, 呼び出し先の先頭): [送り主の先頭…]} を返す。"""
    out = defaultdict(list)
    for line in table_text.splitlines():
        c = [x.strip() for x in line.strip().strip("|").split("|")]
        if len(c) < 4 or not c[0].startswith("答え待ち"):
            continue
        chain, sender, target = c[1], c[2].lower(), c[3].lower()
        if target.startswith("0x") and len(target) >= 10:
            out[(chain, target[:10])].append(sender)
    return out


def shape(t):
    """成功した取引 1 件の形と、(送り主の差し引き, 呼び出し先の差し引き) を返す。"""
    if t.get("status") != 1:
        return "fail", {}, {}
    fr, to = (t.get("from") or "").lower(), (t.get("to") or "").lower()
    s, c = defaultdict(int), defaultdict(int)
    for addr, toks in (t.get("erc20_net") or {}).items():
        a = addr.lower()
        for tok, v in toks.items():
            if a == fr:
                s[tok.lower()] += int(v)
            if a == to and to != fr:
                c[tok.lower()] += int(v)
    s = {k: v for k, v in s.items() if v}
    c = {k: v for k, v in c.items() if v}
    sp, sn = any(v > 0 for v in s.values()), any(v < 0 for v in s.values())
    cp, cn = any(v > 0 for v in c.values()), any(v < 0 for v in c.values())
    if not s and cp and cn:
        return "inventory_swap", s, c
    if sp and sn:
        return "sender_swap", s, c
    if (sp or cp) and not (sn or cn):
        return "gain", s, c
    if sn or cn:
        return "pay", s, c
    return "flat", s, c


def verdict(kinds):
    ok = sum(v for k, v in kinds.items() if k != "fail")
    if ok < 2:
        return "保留（成功 1 件以下）"
    for k, name in (("inventory_swap", "まねない（在庫の売買＝自己資金）"), ("sender_swap", "まねない（利用者の売買）"),
                    ("gain", "深掘り候補（受け取りだけ）")):
        if kinds.get(k, 0) * 2 > ok:
            return name
    return "保留"


def collect(targets, answers):
    """answers: [(id, dict)]。{(chain, 先頭): {"to", "txs": {tx: t}}}。"""
    by_chain = defaultdict(set)
    for chain, pre in targets:
        by_chain[chain].add(pre)
    found = defaultdict(lambda: {"to": "", "txs": {}})
    for _id, d in answers:
        chain = d.get("chain")
        if chain not in by_chain:
            continue
        for t in d.get("txs") or []:
            to = (t.get("to") or "").lower()
            if "status" in t and to[:10] in by_chain[chain]:
                g = found[(chain, to[:10])]
                g["to"] = to
                g["txs"][t["tx"]] = t
    return found


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--table", required=True)
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    cl = _classify_mod()
    targets = waiting_targets(open(a.table, encoding="utf-8").read())
    answers = []
    for name in cl.list_answers():
        try:
            answers.append((name, json.loads(cl.git_show(name))))
        except Exception:
            continue
    found = collect(targets, answers)
    rows = []
    for (chain, pre), senders in sorted(targets.items(), key=lambda kv: -len(kv[1])):
        g = found.get((chain, pre))
        if not g:
            rows.append((chain, pre, len(senders), 0, 0, "-", "-", "答え待ち（この呼び出し先の受領書が無い）"))
            continue
        kinds = defaultdict(int)
        ex = ""
        for t in g["txs"].values():
            k, s, c = shape(t)
            kinds[k] += 1
            if not ex and k not in ("fail", "flat"):
                parts = []
                for tok, v in list((c or s).items())[:3]:
                    f = cl.fmt_known(chain, tok, v)
                    parts.append("%s%+.4g" % f if f else "%s…%+d" % (tok[:10], v))
                ex = t["tx"][:12] + "… " + " ".join(parts)
        rows.append((chain, pre, len(senders), len(g["txs"]), len({t["from"] for t in g["txs"].values()}),
                     " ".join("%s%d" % kv for kv in sorted(kinds.items(), key=lambda kv: -kv[1])), ex or "-", verdict(kinds)))
    lines = ["| チェーン | 呼び出し先 | 答え待ちの送り主 | 受領書 | その送り主の数 | 形 | 例（契約か送り主の差し引き） | 判定 |",
             "|---|---|---|---|---|---|---|---|"]
    lines += ["| " + " | ".join(str(x) for x in r) + " |" for r in rows]
    n_s = sum(r[2] for r in rows)
    by_v = defaultdict(lambda: [0, 0])
    for r in rows:
        by_v[r[7]][0] += 1
        by_v[r[7]][1] += r[2]
    lines += ["", "合計：呼び出し先 %d・答え待ちの送り主 %d。" % (len(rows), n_s)
              + "、".join("%s＝呼び出し先 %d・送り主 %d" % (k, v[0], v[1]) for k, v in sorted(by_v.items(), key=lambda kv: -kv[1][1]))]
    text = "\n".join(lines) + "\n"
    if a.out:
        with open(a.out, "w", encoding="utf-8") as f:
            f.write(text)
    print(text)


if __name__ == "__main__":
    main()
