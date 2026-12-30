#!/usr/bin/env python3
"""止めてある本番 bot を、オーナーが自分で動かすためのスイッチ live/owner_start.json を読む（qd-sync.sh・auto_release.py・live_health.py が使う）。

- 効くのは、オーナーが GitHub の画面（アプリも可）で作った・直したときだけ：最後の変更の committer が GitHub。手元から push したもの（AI の push は全部これ）は使わない。
  中身も、コミットした分だけを読む。AI はこのファイルを作らない・変えない。
  これは取り違え（AI がうっかり作る・書きかけが混ざる）を防ぐためのもので、鍵ではない。お金の守りは今までどおり、承認ファイル・停止スイッチ・limits.yaml・live/gate.py。
- 中身の例：{"id": "2026-12-30", "start": ["qd-live-liq-flash-l2.service"], "swap": true}
  start：deploy/stopped.txt の中で「owner_start」と書いてある行だけ外せる。
  swap：契約を 1 回だけ入れ替えてよい（live/auto_release.py）。true か、下の SWAP と同じ文のときだけ。ほかの文（「いいえ」など）では入れ替えない。
- 消せば（または stopped.txt の行から owner_start の字を消せば）、次の同期でまた止まる。同じ id で作り直せば、また動く。
- git を読めないときは「無い」とは言わず、失敗（終了コード 0 以外）で終わる。呼ぶ側は、前に読めたときのままにする（1 回の読み取りの失敗で本番を止めない）。

使い方：owner_start.py stopped（止める名前）／ start（動かす名前）／ id ／ show（いまの状態と、効いていない理由）
"""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FILE, MARK, WEB = "live/owner_start.json", "owner_start", "noreply@github.com"
SWAP = "Polygon の契約を新しい版（FlashLiquidatorWide）に 1 回だけ入れ替えてよい"


class Unread(OSError):
    """git を読めなかった（「スイッチが無い」とは違う）。"""


def git(root, *args):
    who = ["sudo", "-u", "ubuntu"] if hasattr(os, "geteuid") and os.geteuid() == 0 else []      # root のままだと、ubuntu の持ち物の git を読めない
    try:
        r = subprocess.run([*who, "git", "-C", str(root), *args], capture_output=True, timeout=30)
    except (OSError, subprocess.SubprocessError) as e:
        raise Unread(f"git {args[0]}：{type(e).__name__}") from e
    if r.returncode:
        raise Unread(f"git {args[0]}：終了コード {r.returncode}")
    return r.stdout.decode("utf-8", "replace")


def committed(root):
    """(コミットした中身, 最後に変えたコミットの committer のメール)。ファイルが無ければ (None, "")。
    親の無いコミット（履歴を途中で切った clone の端）は、全部のファイルを足したように見えるので、だれが変えたか分からないとみなす。"""
    if not git(root, "ls-tree", "HEAD", "--", FILE).strip():
        return None, ""
    who = git(root, "log", "-1", "--format=%ce %p", "--", FILE).split()
    return git(root, "show", f"HEAD:{FILE}"), who[0] if len(who) > 1 else ""


def judge(root=ROOT, got=committed):
    """({"id", "start", "swap"}, 気をつけること)。スイッチが効かないときは ({}, その理由)。"""
    text, by = got(root)
    if text is None:
        return {}, "スイッチのファイルが無い"
    if by != WEB:
        return {}, "GitHub の画面で作った・直したものではないので、使わない"
    try:
        d = json.loads(text)
    except ValueError as e:
        return {}, f"中身を読めない（{str(e)[:80]}）"
    if not isinstance(d, dict) or not re.fullmatch(r"[0-9A-Za-z_-]{1,60}", str(d.get("id") or "")):
        return {}, "id が無いか、使えない字がある（英数字と - _ だけ）"
    ask, notes = d.get("start") if isinstance(d.get("start"), list) else [], []
    start = [n for n in ask if isinstance(n, str) and n in marked(root)]
    if not start:
        notes.append("start に、動かせる名前が無い")
    elif len(start) < len(ask):
        notes.append("start に、動かせない名前がある（使わない）")
    swap = d.get("swap") is True or " ".join(str(d.get("swap") or "").split()) == SWAP
    if d.get("swap") and not swap:
        notes.append("swap が決まった文と違うので、契約は入れ替えない")
    return {"id": str(d["id"]), "start": start, "swap": SWAP if swap else ""}, "。".join(notes)


def read(root=ROOT, got=committed):
    """{"id", "start", "swap"}。無い・壊れている・GitHub の画面で入れたものでないときは {}。git を読めないときは Unread。"""
    return judge(root, got)[0]


def lines(root):
    """deploy/stopped.txt の [(名前, 後ろの説明)]。"""
    rows = [ln.split(None, 1) for ln in (Path(root) / "deploy/stopped.txt").read_text(encoding="utf-8").splitlines() if ln.strip() and not ln.startswith("#")]
    return [(r[0], r[1] if len(r) > 1 else "") for r in rows]


def marked(root):
    return {n for n, note in lines(root) if MARK in note}


def stop_names(root=ROOT, got=committed):
    """いま止めておくサービスの名前。git を読めないときは Unread。"""
    on = set(read(root, got).get("start", []))
    return [n for n, _ in lines(root) if n not in on]


def main(what):
    if what == "stopped":
        return "\n".join(stop_names())
    if what == "start":
        return "\n".join(read().get("start", []))
    if what == "id":
        return read().get("id", "")
    if what == "show":
        d, why = judge()
        head = f"スイッチ：入（id={d['id']}）\n動かす：{'、'.join(d['start']) or 'なし'}\n契約の入れ替え：{'1 回だけしてよい' if d['swap'] else 'しない'}" if d else "スイッチ：切（止めたまま）"
        return head + (f"\n{'気をつけること' if d else '理由'}：{why}" if why else "")
    sys.exit(__doc__)


if __name__ == "__main__":
    try:
        print(main(sys.argv[1] if len(sys.argv) > 1 else ""))
    except Unread as err:
        sys.exit(f"git を読めない：{err}（前に読めたときのまま）")
