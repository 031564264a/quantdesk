"""偵察役：流し見の当たり（wiki status/scout_tx_hits/*.jsonl の全部の日）を「呼び出し先 × 関数」でまとめ、
大勢の送り主がプラスで呼んでいるのに、番地がノートのどこにも出ない入口を並べる（2026-12-25 scout-fable-pc）。

ねらい：tools/scout_batch_hits.py は 8 人以上が呼ぶ宛先を「公開の入口」として候補から外す。
ルーターが大半だが、だれでも呼べて呼んだ人に報酬が出る入口（清算以外）も同じ所に落ちる。それを関数ごとに拾う。
読むだけ。RPC は呼ばない。
使い方（clone の根で）: PYTHONUTF8=1 python tools/scout_batch_pubentry.py [--min-senders 8] [--top 60] [--out notes/ledger/batch-....md]
"""
import argparse, glob, importlib.util, json, os, subprocess, sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))


def git(*args):
    return subprocess.run(["git", *args], capture_output=True, text=True, encoding="utf-8").stdout


def public_entry():
    spec = importlib.util.spec_from_file_location("cl", os.path.join(HERE, "scout_batch_classify.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return {x.lower() for x in m.PUBLIC_ENTRY}


def notes_text(skip=""):
    out = []
    for f in glob.glob("notes/**/*.md", recursive=True):
        if skip and os.path.basename(f) == os.path.basename(skip):
            continue
        try:
            out.append(open(f, encoding="utf-8").read().lower())
        except Exception:
            pass
    return "\n".join(out)


def aggregate(rows, min_senders=8):
    """rows：当たりの dict の並び。返り値：(chain, to, sel) ごとの集計の list（送り主が min_senders 以上）。"""
    g = defaultdict(lambda: {"n": 0, "net": 0.0, "gas": 0.0, "senders": defaultdict(int), "days": set(), "tx": "", "pos": 0})
    seen = set()
    for h in rows:
        if not h.get("tx") or not h.get("to"):
            continue
        k0 = (h.get("chain"), h["tx"])
        if k0 in seen:
            continue
        seen.add(k0)
        r = g[(h["chain"], h["to"].lower(), h.get("sel") or "")]
        r["n"] += 1
        net = float(h.get("net_usd") or 0)
        gas = float(h.get("gas_usd") or 0)
        r["net"] += net
        r["gas"] += gas
        r["pos"] += 1 if net - gas > 0 else 0
        r["senders"][(h.get("from") or "").lower()] += 1
        r["days"].add(int(h.get("t", 0)) // 86400)
        r["tx"] = h["tx"]
    out = []
    for (chain, to, sel), r in g.items():
        if len(r["senders"]) < min_senders:
            continue
        top = max(r["senders"].values())
        out.append({"chain": chain, "to": to, "sel": sel, "n": r["n"], "senders": len(r["senders"]), "top_share": top / r["n"],
                    "days": len(r["days"]), "net": r["net"], "gas": r["gas"], "pos": r["pos"], "tx": r["tx"]})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--min-senders", type=int, default=8)
    ap.add_argument("--top", type=int, default=60)
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    names = [n for n in git("ls-tree", "-r", "--name-only", "origin/wiki", "status/scout_tx_hits").split()
             if "/scan-" not in n and n.endswith(".jsonl")]
    rows = []
    for n in names:
        for line in git("show", "origin/wiki:" + n).splitlines():
            try:
                rows.append(json.loads(line))
            except Exception:
                continue
    agg = aggregate(rows, a.min_senders)
    pub = public_entry()
    txt = notes_text(a.out)
    new = [r for r in agg if r["to"] not in pub and r["to"][:10] not in txt]
    new.sort(key=lambda r: -(r["net"] - r["gas"]))
    lines = [f"当たり {len(rows)} 行・{len(names)} 日分。送り主 {a.min_senders} 人以上の「宛先×関数」{len(agg)} 組、"
             f"うち番地（頭 10 桁）がノートに無いもの {len(new)} 組。額はサーバーの流し見の値（受領書での確かめは別）。", "",
             "| チェーン | 呼び出し先 | 関数 | 回数 | 送り主 | いちばん多い人の割合 | 日数 | 純益(USD) | プラスの回 | 例の取引 |", "|---|---|---|---|---|---|---|---|---|---|"]
    for r in new[:a.top]:
        lines.append(f"| {r['chain']} | {r['to']} | {r['sel']} | {r['n']} | {r['senders']} | {r['top_share']:.2f} | {r['days']} | "
                     f"{r['net'] - r['gas']:.2f} | {r['pos']} | {r['tx']} |")
    s = "\n".join(lines)
    if a.out:
        open(a.out, "a", encoding="utf-8", newline="\n").write(s + "\n")
    print(s)


if __name__ == "__main__":
    main()
