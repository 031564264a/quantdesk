#!/usr/bin/env python3
"""稼ぎ手（API）が作ったコミットを、確かめてから main に出す係（ubuntu で動く。12-24）。

稼ぎ手（qdbot）は自分の clone にコミットするだけで、push はできない。この係が、そのコミットを 1 件ずつのパッチで受け取り、
自分の clone（origin/main の上）に当て、次を満たすときだけ push する。稼ぎ手のコードは実行しない（読むだけ）。
- 触ってよい場所だけ：bots/fb_*、notes/、requests/rpc/、tests/test_*。それ以外（live/・deploy/・runner/・.claude/・CLAUDE.md など）が 1 つでもあれば全部出さない。
- リンク（symlink）・submodule は出さない。
- bots/ に足した行に、鍵の言葉（private_key・secret・mnemonic）や本番のレーン（8545/live）が無い。
- もう main に入っているパッチ（patch-id が同じ）は飛ばす。
使い方：publish.py <push 用の clone> <パッチのフォルダ（git format-patch の出力）>   → 結果を JSON で 1 行出す。
"""
import json
import re
import subprocess
import sys
from pathlib import Path

ALLOW = re.compile(r"^(bots/fb_[A-Za-z0-9_]+/.+|notes/.+|requests/rpc/[A-Za-z0-9_.\-]+\.json|tests/test_[A-Za-z0-9_]+\.py)$")
BAD_WORDS = re.compile(r"private_key|secret|mnemonic|8545/live", re.I)


def scrub(s):
    """記録に残す文から、リモートの URL に入っているかもしれない認証の部分を消す。"""
    return re.sub(r"://[^@\s/]+@", "://", s or "")


def git(repo, *a, **kw):
    return subprocess.run(["git", "-C", str(repo), *a], capture_output=True, text=True, encoding="utf-8", errors="replace", **kw)


def patch_ids(repo, text):
    p = subprocess.run(["git", "-C", str(repo), "patch-id", "--stable"], input=text, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return {x.split()[0] for x in p.stdout.splitlines() if x.strip()}


def problems(repo):
    """origin/main から HEAD までの差で、出してはいけないもの。"""
    out = []
    for line in git(repo, "diff", "--raw", "--no-renames", "origin/main", "HEAD").stdout.splitlines():
        meta, _, path = line.partition("\t")
        f = meta.split()
        if len(f) < 5:
            continue
        if f[1] in ("120000", "160000"):
            out.append(f"リンク・submodule：{path}")
        if '"' in path or "\\" in path or ".." in path.split("/") or not ALLOW.match(path):
            out.append(f"触れない場所：{path}")
    for line in git(repo, "diff", "--no-renames", "-U0", "origin/main", "HEAD", "--", "bots").stdout.splitlines():
        if line.startswith("+") and not line.startswith("+++") and BAD_WORDS.search(line):
            out.append(f"鍵の言葉か本番のレーン：{line[:80]}")
    return out


def publish(repo, patches):
    repo, files = Path(repo).resolve(), sorted(Path(patches).resolve().glob("*.patch"))
    if not files:
        return {"result": "nothing"}
    for cmd in (("am", "--abort"), ("fetch", "-q", "origin", "main"), ("checkout", "-q", "-B", "work", "origin/main"), ("reset", "-q", "--hard", "origin/main"), ("clean", "-qfd")):
        git(repo, *cmd)
    have = patch_ids(repo, git(repo, "log", "-p", "-300", "--no-merges", "origin/main").stdout)
    new = [f for f in files if not (patch_ids(repo, f.read_text(encoding="utf-8", errors="replace")) & have)]
    if not new:
        return {"result": "nothing", "already": len(files)}
    a = git(repo, "-c", "user.name=Fable earner (API)", "-c", "user.email=fable-api@quantdesk.local", "am", "-q", "--3way", *[str(f) for f in new])
    if a.returncode != 0:
        git(repo, "am", "--abort")
        git(repo, "reset", "-q", "--hard", "origin/main")
        return {"result": "apply_failed", "detail": scrub((a.stdout or "") + " | " + (a.stderr or ""))[-500:], "files": sorted({x for f in new for x in re.findall(r"^diff --git a/(\S+)", f.read_text(encoding="utf-8", errors="replace"), re.M)})[:12]}
    bad = problems(repo)
    if bad:
        git(repo, "reset", "-q", "--hard", "origin/main")
        return {"result": "rejected", "reason": bad[:8], "commits": len(new)}
    p = git(repo, "push", "-q", "origin", "HEAD:main")
    if p.returncode != 0:      # ほかの役が先に push した：次の回（2 分後）にやり直す
        return {"result": "push_failed", "detail": scrub(p.stderr)[-200:], "commits": len(new)}
    return {"result": "pushed", "commits": len(new), "head": git(repo, "rev-parse", "--short", "HEAD").stdout.strip()}


if __name__ == "__main__":
    print(json.dumps(publish(sys.argv[1], sys.argv[2]), ensure_ascii=False))
