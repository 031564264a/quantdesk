"""偵察役：調査の表（wiki status/llama_survey/<chain>.json）の行のうち、契約の番地も名前も notes・bots・requests に出ないものを TVL の順に並べる（12-23 scout-fable-pc）。

なぜ：「番地がノートに無い」行を毎回その場の書き捨てで数えていた（12-23 22:29・22:52）。cap（TVL 1.27 億ドル）はこの見方で初めて出た。
読むだけ・RPC は呼ばない。番地は頭 10 文字（0x＋8 桁）、名前は slug と name の小文字で全文を引く。

使い方（clone の根で）:
  git fetch origin +refs/heads/wiki:refs/remotes/origin/wiki
  PYTHONUTF8=1 python tools/scout_batch_llama_unseen.py [--cats Lending,CDP] [--min-tvl 200000] [--top 40] [--with-candidates]
"""
import argparse
import io
import json
import os
import subprocess
import tarfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TEXT_EXT = (".md", ".py", ".json", ".yaml", ".yml", ".sol", ".txt")


def corpus(root=ROOT, dirs=("notes", "bots", "requests")):
    parts = []
    for d in dirs:
        for dp, _dn, fn in os.walk(os.path.join(root, d)):
            for f in fn:
                if f.endswith(TEXT_EXT):
                    try:
                        with open(os.path.join(dp, f), encoding="utf8", errors="ignore") as fh:
                            parts.append(fh.read().lower())
                    except OSError:
                        pass
    return "\n".join(parts)


def survey_files(ref="origin/wiki"):
    raw = subprocess.run(["git", "-C", ROOT, "archive", ref, "status/llama_survey"], capture_output=True).stdout
    out = {}
    with tarfile.open(fileobj=io.BytesIO(raw)) as tf:
        for m in tf.getmembers():
            if m.isfile() and m.name.endswith(".json") and not m.name.endswith("index.json"):
                try:
                    out[os.path.basename(m.name)[:-5]] = json.load(tf.extractfile(m))
                except ValueError:
                    pass
    return out


def parts_of(row):
    """1 行を（子の）部分に開く。親の行は parts、単独の行はそのまま。"""
    ps = row.get("parts")
    if ps:
        return [dict(p, tvl_chain=row.get("tvl_chain") if len(ps) == 1 else p.get("tvl_chain", row.get("tvl_chain")),
                     parent=row.get("name")) for p in ps]
    return [row]


def unseen_rows(files, text, cats=None, min_tvl=0.0, with_candidates=False):
    """番地（頭 10 文字）も slug・name も text に無い部分を返す。"""
    out = []
    for chain, d in files.items():
        for row in d.get("protocols") or []:
            for p in parts_of(row):
                cat = p.get("category") or ""
                if cats and cat not in cats:
                    continue
                tvl = float(p.get("tvl_chain") or 0)
                if tvl < min_tvl:
                    continue
                if with_candidates and not p.get("earner_candidates"):
                    continue
                addrs = [a.lower() for a in (p.get("contracts_live") or [])]
                if any(a[:10] in text for a in addrs):
                    continue
                names = [str(p.get(k) or "").lower() for k in ("slug", "name")]
                if any(n and len(n) >= 4 and n in text for n in names):
                    continue
                out.append({"chain": d.get("relay_chain") or chain, "name": p.get("name"), "slug": p.get("slug"),
                            "category": cat, "tvl": tvl, "reason": p.get("reason"), "contracts": addrs[:4],
                            "candidates": len(p.get("earner_candidates") or [])})
    out.sort(key=lambda r: -r["tvl"])
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cats", default="Lending,CDP")
    ap.add_argument("--min-tvl", type=float, default=200000)
    ap.add_argument("--top", type=int, default=40)
    ap.add_argument("--with-candidates", action="store_true")
    a = ap.parse_args()
    cats = set(x for x in a.cats.split(",") if x) or None
    rows = unseen_rows(survey_files(), corpus(), cats, a.min_tvl, a.with_candidates)
    print(json.dumps({"rows": len(rows)}))
    for r in rows[:a.top]:
        print(json.dumps(r, ensure_ascii=False))


if __name__ == "__main__":
    main()
