"""偵察役：イベントの名前の一覧から、notes・requests・tools・bots に一度も出ていない印（topic0）だけを出す（12-23 scout-fable-pc）。

なぜ：値下がりの日を「まだ使っていない印」で見直す探し方（tools/scout_batch_crashwin.py）は、使い済みの印を除く所で毎回手作業になっていた。
読むだけ・RPC は呼ばない。印の頭 16 桁（0x＋16 桁）で全文を引く。

使い方（clone の根で）:
  PYTHONUTF8=1 python tools/scout_batch_unusedsigs.py <名前の一覧のファイル（1 行 1 つ、例 Liquidate(address,uint256)）> [--out unused.json]
  出力の JSON は [[名前, 印], …]。24 個ずつに割って scout_batch_crashwin.py に渡す（70 個を超えると公開ノードが断る）。
"""
import argparse
import json
import os

from eth_utils import keccak

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TEXT_EXT = (".md", ".py", ".json")


def topic(sig):
    return "0x" + keccak(text=sig).hex().replace("0x", "")


def corpus(root=ROOT, dirs=("notes", "requests", "tools", "bots")):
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


def unused(sigs, text):
    """text に印の頭 16 桁が無い (名前, 印) を返す。"""
    out = []
    for s in sigs:
        s = s.strip()
        if not s or s.startswith("#"):
            continue
        h = topic(s)
        if h[:18] not in text:
            out.append((s, h))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("names")
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    with open(a.names, encoding="utf8") as fh:
        sigs = fh.read().split("\n")
    res = unused(sigs, corpus())
    for s, h in res:
        print(h, s)
    print("未使用", len(res), "/", len([s for s in sigs if s.strip() and not s.startswith("#")]))
    if a.out:
        with open(a.out, "w", encoding="utf8") as fh:
            json.dump(res, fh, ensure_ascii=False)


if __name__ == "__main__":
    main()
