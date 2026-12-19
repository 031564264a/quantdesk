"""tx_skim の earners と event_ledger の top の送り主のうち、台帳に無いものをまとめて仕分ける（読むだけ・RPC は呼ばない）。

入力：wiki の status/tx_skim.json・status/event_ledger.json（git show origin/wiki:...）、notes/ledger、requests/rpc。
判定（サーバーの値だけ。受領書で確かめるまでは「読んだ数字」）：
  公開の入口の利用者 : 呼び出し先が scout_batch_classify.PUBLIC_ENTRY にある、または tx_skim の earners で 3 人以上の送り主が同じ呼び出し先を呼ぶ
  清算・harvest の送り主 : event_ledger の top の送り主（証拠の取引つき）→ 証拠の取引がまだ依頼されていなければ受領書を依頼
  保留               : それ以外 → 証拠の取引の受領書を依頼
出力：notes/ledger/batch-<時刻>-skim.md（同じ時刻で作り直すときは先に消す。自分の表を「台帳にあり」と数えるため）と、まだ依頼していない証拠の取引の requests/rpc/scout-<時刻>-skim-<chain>.json。

使い方：PYTHONUTF8=1 python tools/scout_batch_skim.py --stamp 20261219-1325
"""
import argparse, collections, glob, importlib.util, json, os, subprocess

HERE = os.path.dirname(os.path.abspath(__file__))


def wiki(p):
    return json.loads(subprocess.run(["git", "show", "origin/wiki:status/" + p], capture_output=True).stdout)


def public_entry():
    spec = importlib.util.spec_from_file_location("cl", os.path.join(HERE, "scout_batch_classify.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return {a.lower() for a in m.PUBLIC_ENTRY}


def ledger_text():
    t = " ".join(os.listdir("notes/ledger")).lower()
    for f in glob.glob("notes/ledger/batch-*.md"):
        t += open(f, encoding="utf-8").read().lower()
    return t


def requested_txs():
    s = set()
    for f in glob.glob("requests/rpc/*.json"):
        try:
            s.update(x.lower() for x in json.load(open(f, encoding="utf-8")).get("txs", []))
        except Exception:
            pass
    return s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stamp", required=True)
    a = ap.parse_args()
    sk, led = wiki("tx_skim.json"), wiki("event_ledger.json")
    txt, pub, asked = ledger_text(), public_entry(), requested_txs()
    senders = collections.defaultdict(set)
    for e in sk["earners"]:
        senders[(e.get("contract") or "").lower()].add(e["address"].lower())
    rows, want = [], collections.defaultdict(list)
    for e in sk["earners"]:
        s, c = e["address"].lower(), (e.get("contract") or "").lower()
        if s[:10] in txt:
            continue
        n = len(senders[c])
        if c in pub or n >= 3:
            v = "まねない（公開の入口の利用者・同じ呼び出し先の送り主 %d 人）" % n
        else:
            v = "保留（受領書の答え待ち）"
            for t in e.get("evidence_tx", [])[:3]:
                if t.lower() not in asked:
                    want[e["chain"]].append(t)
        rows.append((e["chain"], s, c, "流し見 7 日 %d 回／%d 取引" % (e["count_7d"], e.get("txs_7d", 0)),
                     "推定 %+.0f ドル" % e["est_profit_usd_7d"], v, (e.get("evidence_tx") or [""])[0]))
    for t in led["top"]:
        for x in t.get("top", []):
            s = x["from"].lower()
            if s[:10] in txt:
                continue
            if x["tx"].lower() not in asked:
                want[t["chain"]].append(x["tx"])
            rows.append((t["chain"], s, (x.get("to") or "").lower(),
                         "%s（%s）契約 %s の送り主・見本 %d 回／契約の 7 日 %d 件・送り主 %d 人" % (t["kind"], t["sig"], t["addr"][:10], x["n"], t["n_7d"], t["actors"]),
                         "—", "保留（受領書の答え待ち）", x["tx"]))
    rows.sort(key=lambda r: (r[5], r[0], r[2]))
    out = "notes/ledger/batch-%s-skim.md" % a.stamp
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write("# tx_skim の earners と event_ledger の top で台帳に無い送り主（%s・scout-pc）\n\n" % a.stamp)
        f.write("出典：wiki status/tx_skim.json（%s）・status/event_ledger.json（%s）。額と回数はサーバーの流し見の値（読んだ数字・**未確認**）。RPC は呼んでいない。\n\n" % (sk["updated"], led["updated"]))
        f.write("| 判定 | チェーン | 送り主 | 呼び出し先 | 種類・回数 | 差し引き | 証拠の取引 |\n|---|---|---|---|---|---|---|\n")
        for r in rows:
            f.write("| %s | %s | %s | %s | %s | %s | %s |\n" % (r[5], r[0], r[1], r[2], r[3], r[4], r[6]))
    n_req = 0
    for ch, txs in want.items():
        txs = sorted(set(txs))
        rid = "scout-%s-skim-%s" % (a.stamp, ch)
        json.dump({"id": rid, "by": "scout", "why": "tx_skim の earners・event_ledger の top で台帳に無い送り主の証拠の取引の受領書（%s）" % out,
                   "chain": ch, "txs": txs}, open("requests/rpc/%s.json" % rid, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        n_req += len(txs)
    c = collections.Counter(r[5].split("（")[0] for r in rows)
    print(json.dumps({"rows": len(rows), "verdicts": c, "requests": len(want), "txs_requested": n_req, "out": out}, ensure_ascii=False))


if __name__ == "__main__":
    main()
