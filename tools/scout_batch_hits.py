"""偵察役：流し見の当たり（wiki status/scout_tx_hits/*.jsonl）をサーバーの値だけで一度に仕分ける（12-19 scout-pc）。

読むだけ。RPC は呼ばない。受領書の答え（status/rpc_answers）を待たずに、サーバーの流し見（中継の RPC で取った
受領書から tools 側が出した net_usd・gas_usd）を (チェーン, 送り主, 呼び出し先) ごとに集計して、
受領書で確かめる順番を決めるための表を出す。ここの額は「サーバーの流し見の値」で、受領書での確かめは別
（tools/scout_batch_classify.py）。

判定（集計の行）:
  深掘り候補 : 3 回以上・2 時間以上にわたる・純益（net − gas）の合計 > 1 ドル・マイナスの回が 2 割以下・台帳に無い・
               呼び出し先が公開の入口でない
  台帳にあり : notes/ledger のファイル名か batch-*.md の本文に送り主の先頭 10 文字がある
  公開の入口 : 呼び出し先が PUBLIC_ENTRY か、5 者以上の送り主がそれぞれ 2 回以下しか呼ばない、または 8 者以上の送り主が呼ぶ
  小さい     : それ以外（回数が少ない・額が小さい）
  外れ値あり : 1 回の net_usd が 10,000 ドルを超える（値段の付け違いのことが多い。合計からは除く）

使い方（clone の根で）:
  git fetch origin +refs/heads/wiki:refs/remotes/origin/wiki
  PYTHONUTF8=1 python tools/scout_batch_hits.py [--claim <役の名前>] [--since-t <unix 秒>] [--top 60] [--out notes/ledger/batch-....md]
  --claim scout-pc など：ほかの調査役が仕分け終えた所の続きだけを仕分け、終わった所を notes/claims/hits--<役の名前>.txt に書く（すぐ commit・push する）。
"""
import argparse
import glob
import importlib.util
import json
import os
import re
import subprocess
import time
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
OUTLIER_USD = 10000.0


def git(*args):
    return subprocess.run(["git", *args], capture_output=True, text=True, encoding="utf-8").stdout


def usd_of(h):
    """1 件の額。ほどいた WETH を出金に数えた下限（net_low_usd）があればそちら（12-25 earner-pc）。
    v4 の池へ native の ETH を払う輪は、net_usd だと払った分が見えず、丸ごと利益に見えていた（0x7244a9c5）。"""
    return h.get("net_low_usd", h.get("net_usd")) or 0


def load_public_entry():
    spec = importlib.util.spec_from_file_location("cl", os.path.join(HERE, "scout_batch_classify.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return set(m.PUBLIC_ENTRY)


def ledger_text(skip=""):
    # skip：この回の --out（前の実行の自分の出力を台帳として読むと、上位の候補が「台帳にあり」に化ける。12-19 18:15）
    led = " ".join(n for n in os.listdir("notes/ledger") if n != os.path.basename(skip)).lower()
    for f in glob.glob("notes/ledger/batch-*.md"):
        if skip and os.path.basename(f) == os.path.basename(skip):
            continue
        text = open(f, encoding="utf-8").read().lower()
        if "candcheck" in os.path.basename(f):
            # 確かめ直しの表の「答え待ち」の行は、まだ受領書で確かめていない。台帳に数えると
            # 依頼が出なくなる（12-19 22:35：14 組の依頼が出ず、表を外して書き直した）。
            text = "\n".join(l for l in text.split("\n") if not l.startswith("| 答え待ち"))
        led += text
    return led


def verify_verdicts():
    """u_earner_verify が受領書と値段で出した判定（wiki の runner.scoreboard.json）。{"<chain>-<addr8>": 判定}"""
    try:
        d = json.loads(git("show", "origin/wiki:status/runner.scoreboard.json"))
        v = d["board"]["u_earner_verify"]["latest"]["cumulative"]["verdicts"]
        return {k[:-3].lower(): x for k, x in v.items() if k.endswith(".md")}
    except Exception:
        return {}


def requested_txs():
    seen = set()
    for f in glob.glob("requests/rpc/*.json"):
        try:
            seen.update(t.lower() for t in json.load(open(f, encoding="utf-8")).get("txs") or [])
        except Exception:
            pass
    return seen


MANY_CALLERS = 8

# 12-24 meta（P192）：PC と API の調査役が同じ当たりを別々に仕分けていた（12-24 06:57 の 25,657 件と 07:20 の 31,985 件。同じ候補の受領書を 3 組以上 2 回読んだ）。
CLAIMS = "notes/claims"
CONTEXT_SEC = 24 * 3600   # 「3 回以上・2 時間以上」を見るため、集計には続きの始まりより前の分も入れる
OVERLAP_SEC = 900         # 遅れて wiki に入った当たりを落とさないための重なり


def claimed_until(root="."):
    """どの調査役かが仕分け終えた最後の時刻（unix 秒）。origin/main と手元の両方を見る。無ければ 0。"""
    texts = []
    for p in glob.glob(os.path.join(root, CLAIMS, "hits--*.txt")):
        texts.append(open(p, encoding="utf-8").read())
    for n in git("ls-tree", "-r", "--name-only", "origin/main", CLAIMS).split():
        if os.path.basename(n).startswith("hits--"):
            texts.append(git("show", "origin/main:" + n))
    ends = [0]
    for t in texts:
        w = t.split()
        if len(w) >= 2 and w[1].isdigit() and int(w[1]) <= time.time() + 600:
            ends.append(int(w[1]))
    return max(ends)


PC_CLAIMS = os.environ.get("QD_PC_CLAIMS", r"C:\Users\kokor\qd-roles\claims")   # 同じ PC の調査役どうしの名札（git には無い）
RUNNING_SEC = 900


def pc_running(who, d=None, now=None):
    """同じ PC のほかの調査役が、いま（15 分以内に）流し見の続きを仕分け始めていれば、その名前を返す。いなければ自分の印を置いて None。

    12-25 01:09：scout-pc と scout-fable-pc が同じ分に始め、どちらも相手の名札（git、push の後にしか見えない）を見る前に
    同じ続き 6,053 件を仕分けた（12-25 00:26・00:28 も同じ）。始める時に PC のフォルダへ印を置き、後から来た方は任せて飛ばす。
    フォルダが無い所（サーバー）では何もしない。"""
    d = PC_CLAIMS if d is None else d
    now = time.time() if now is None else now
    if not d or not os.path.isdir(d):
        return None
    p = os.path.join(d, "hits-running.txt")
    for _ in range(2):
        try:
            w = open(p, encoding="utf-8").read().split()
            if len(w) >= 2 and w[0] != who and w[1].isdigit() and now - int(w[1]) < RUNNING_SEC:
                return w[0]
            os.remove(p)           # 古い印か自分の印
        except FileNotFoundError:
            pass
        except OSError:
            return None
        try:
            fd = os.open(p, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            continue               # 同時に置かれた。読み直す
        except OSError:
            return None
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write("%s %d\n" % (who, now))
        return None
    return None


def write_claim(who, start, end, root="."):
    os.makedirs(os.path.join(root, CLAIMS), exist_ok=True)
    p = os.path.join(root, CLAIMS, "hits--%s.txt" % who)
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write("%d %d %s %s JST\n" % (start, end, who, time.strftime("%Y-%m-%d %H:%M", time.gmtime(time.time() + 9 * 3600))))
    return p


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--since-t", type=int, default=0)
    ap.add_argument("--top", type=int, default=60)
    ap.add_argument("--out", default="")
    ap.add_argument("--request", default="", help="深掘り候補の取引（1 組 3 件まで・まだ頼んでいないもの）を requests/rpc/<prefix>-<chain>.json に書く")
    ap.add_argument("--request-chains", default="", help="依頼を書くチェーン（, 区切り。空なら全部）")
    ap.add_argument("--claim", default="", help="役の名前。ほかの調査役が終えた所の続きだけを仕分け、終わった所を notes/claims に書く")
    a = ap.parse_args()
    if a.claim and not re.match(r"^[a-z0-9\-]{3,40}$", a.claim):
        ap.error("--claim は役の名前（英小文字・数字・-）")
    new_from = 0
    if a.claim:
        other = pc_running(a.claim)
        if other:
            print("いま %s が同じ続きを仕分けている（15 分以内に始めた）。この回の流し見は任せて飛ばす（深掘りと見ていない軸へ）。" % other)
            return
        until = claimed_until()
        new_from = a.since_t or (max(0, until - OVERLAP_SEC) if until else 0)
        a.since_t = max(0, new_from - CONTEXT_SEC) if new_from else 0

    names = [n for n in git("ls-tree", "-r", "--name-only", "origin/wiki", "status/scout_tx_hits").split()
             if "/scan-" not in n and n.endswith(".jsonl")]
    seen = set()
    rows = []
    for n in names:
        for line in git("show", "origin/wiki:" + n).splitlines():
            try:
                h = json.loads(line)
            except Exception:
                continue
            if not h.get("tx") or h.get("t", 0) < a.since_t:
                continue
            k = (h.get("chain"), h["tx"])
            if k in seen:
                continue
            seen.add(k)
            rows.append(h)

    pub = load_public_entry()
    led = ledger_text(a.out)
    ver = verify_verdicts()
    g = defaultdict(list)
    callers = defaultdict(lambda: defaultdict(int))
    for h in rows:
        fr = (h.get("from") or "").lower()
        to = (h.get("to") or "").lower()
        g[(h["chain"], fr, to)].append(h)
        callers[(h["chain"], to)][fr] += 1
    # 12-19 13:45：同じ呼び出し先を 8 人以上が呼ぶものも公開の入口（Uniswap のルーター・Aave の Pool など。
    # 1 人が 3 回以上呼ぶ利用者がいると上の条件から漏れ、深掘り候補に混ざっていた。前 659 組 → 後は notes のまとめに記録）
    auto_pub = {k for k, v in callers.items()
                if (len(v) >= 5 and max(v.values()) <= 2) or len(v) >= MANY_CALLERS}

    total_rows = len(rows)
    if new_from:          # 続きの分に当たりがある組だけを出す（回数・幅・純益は前の 24 時間も入れて数える）
        g = {k: hs for k, hs in g.items() if any(h.get("t", 0) >= new_from for h in hs)}
        rows = [h for h in rows if h.get("t", 0) >= new_from]

    out = []
    verdicts = defaultdict(int)
    for (chain, fr, to), hs in g.items():
        ok = [h for h in hs if abs(usd_of(h)) <= OUTLIER_USD]
        nout = len(hs) - len(ok)
        net = sum(usd_of(h) for h in ok)
        gas = sum((h.get("gas_usd") or 0) for h in ok)
        pnl = net - gas
        neg = sum(1 for h in ok if usd_of(h) - (h.get("gas_usd") or 0) <= 0)
        ts = [h.get("t", 0) for h in hs]
        span_h = (max(ts) - min(ts)) / 3600.0
        blocks = [h.get("block") for h in hs if h.get("block")]
        sels = defaultdict(int)
        for h in hs:
            sels[h.get("sel") or "-"] += 1
        sel = max(sels, key=sels.get)
        # 12-19 18:15：台帳は notes/ledger だけを見ていたので、u_earner_verify が受領書で one_sided などと決めた送り主
        # （notes/earners の自動ノート）や、呼び出し先が台帳にある組が深掘り候補に残っていた。前後の数は notes のまとめに記録。
        vv = ver.get("%s-%s" % (chain, fr[:10]))
        if fr[:10] in led:
            v = "台帳にあり"
        elif vv and vv != "plausible":
            v = "確かめ済み（%s）" % vv
        elif to and to[:10] in led:
            v = "台帳にあり（呼び出し先）"
        elif to[:10] in pub or (chain, to) in auto_pub:
            v = "公開の入口"
        elif len(ok) >= 3 and span_h >= 2 and pnl > 1.0 and neg <= 0.2 * len(ok):
            v = "深掘り候補"
            if all(h.get("past") for h in hs):      # 12-25 scout-pc：t は読んだ時刻、額は今の値段。昔の片道の両替が毎回プラスに見える（Nova 0x819fec21・Abstract 0x696a072d）
                v += "（昔の取引・額は今の値段）"
        else:
            v = "小さい"
        if nout:
            v += "（外れ値あり）"
        verdicts[v] += 1
        ex = max(ok or hs, key=lambda h: usd_of(h))
        out.append(dict(v=v, chain=chain, fr=fr, to=to, n=len(hs), span_h=span_h, net=net, gas=gas, pnl=pnl,
                        neg=neg, sel=sel, nsel=len(sels), tx=ex["tx"], nout=nout,
                        txs=[h["tx"] for h in sorted(ok or hs, key=lambda h: -usd_of(h))[:3]],
                        nblocks=len(set(blocks)), past=sum(1 for h in hs if h.get("past"))))

    def key(r):
        return (0 if r["v"].startswith("深掘り候補") else 1, -r["pnl"])
    out.sort(key=key)

    L = []
    L.append("当たり %d 件（重なり除く）、送り主×呼び出し先 %d 組、チェーン %d。額はサーバーの流し見の値（受領書での確かめは別）。"
             % (len(rows), len(g), len({r["chain"] for r in out})))
    if new_from:
        L.append("続きだけ：%s JST より後に当たりのある組。回数・幅・純益はその前の 24 時間も入れた値（集計に使った当たり %d 件）。"
                 % (time.strftime("%m-%d %H:%M", time.gmtime(new_from + 9 * 3600)), total_rows))
    L.append("")
    L.append("判定ごとの組数：" + "、".join("%s %d" % kv for kv in sorted(verdicts.items(), key=lambda kv: -kv[1])))
    L.append("")
    by_chain = defaultdict(lambda: [0, 0, 0.0])
    for r in out:
        c = by_chain[r["chain"]]
        c[0] += r["n"]
        if r["v"].startswith("深掘り候補"):
            c[1] += 1
            c[2] += r["pnl"]
    L.append("| チェーン | 当たり | 深掘り候補の組 | 候補の純益の合計(USD) |")
    L.append("|---|---|---|---|")
    for ch, c in sorted(by_chain.items(), key=lambda kv: -kv[1][0]):
        L.append("| %s | %d | %d | %.2f |" % (ch, c[0], c[1], c[2]))
    L.append("")
    L.append("## 上位 %d 組（深掘り候補を先に、純益の大きい順。チェーンの優先なし）" % a.top)
    L.append("")
    L.append("| 判定 | チェーン | 送り主 | 呼び出し先 | 回数 | 幅(時間) | net(USD) | ガス(USD) | 純益(USD) | 1 回あたり | マイナスの回 | 主な関数(種類数) | 例の取引 |")
    L.append("|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    for r in out[:a.top]:
        L.append("| %s | %s | %s | %s | %d | %.1f | %.2f | %.2f | %.2f | %.3f | %d | %s(%d) | %s |" % (
            r["v"], r["chain"], r["fr"], r["to"], r["n"], r["span_h"], r["net"], r["gas"], r["pnl"],
            r["pnl"] / max(1, r["n"] - r["nout"]), r["neg"], r["sel"], r["nsel"], r["tx"]))
    if a.request:
        want = {c for c in a.request_chains.split(",") if c}
        done = requested_txs()
        by = defaultdict(list)
        for r in out:
            if r["v"].startswith("深掘り候補") and (not want or r["chain"] in want):
                by[r["chain"]] += [t for t in r["txs"] if t.lower() not in done]
        for ch, txs in sorted(by.items()):
            if not txs:
                continue
            rid = "%s-%s" % (a.request, ch)
            json.dump({"id": rid, "by": "scout", "why": "流し見の当たりの深掘り候補（tools/scout_batch_hits.py）の受領書",
                       "chain": ch, "txs": txs[:3000]}, open("requests/rpc/%s.json" % rid, "w", encoding="utf-8"),
                      ensure_ascii=False, indent=1)
            L.append("")
            L.append("依頼 %s：%d 件" % (rid, len(txs[:3000])))
    text = "\n".join(L) + "\n"
    if a.out:
        head = "# 流し見の当たりのまとめ仕分け（%s JST、tools/scout_batch_hits.py）\n\n" % time.strftime("%Y-%m-%d %H:%M")
        open(a.out, "w", encoding="utf-8").write(head + text)
    if a.claim and rows:
        print("名札：" + write_claim(a.claim, new_from, max(h.get("t", 0) for h in rows)) + "（すぐ commit・push する）")
    print(text[:6000])


if __name__ == "__main__":
    main()
