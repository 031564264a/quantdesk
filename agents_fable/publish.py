#!/usr/bin/env python3
"""稼ぎ手（API）が作ったコミットを、確かめてから main に出す係（ubuntu で動く。12-24）。

稼ぎ手（qdbot）は自分の clone にコミットするだけで、push はできない。この係が、そのコミットを 1 件ずつのパッチで受け取り、
自分の clone（origin/main の上）に当て、次を満たすときだけ push する。稼ぎ手のコードは実行しない（読むだけ）。
- 触ってよい場所だけ：bots/fb_*、notes/、requests/rpc/、tests/test_fb_*（単位のテスト）。それ以外（live/・deploy/・runner/・.claude/・CLAUDE.md など）が 1 つでもあれば全部出さない。
- リンク（symlink）・submodule は出さない。
- bots/ に足した行に、鍵の言葉（private_key・secret・mnemonic）や本番のレーン（8545/live）が無い。
- 新しい単位と、契約（live/）を新しく付けた単位には、見込みの票（prospect.json）があり、tools/prospect.py を通る（12-31。ほかの作り手と同じ関門）。
- もう main に入っているパッチ（patch-id が同じ）は飛ばす。
- main とぶつかるパッチは、それと、それに頼るコードだけを残し、ほかは出す（残したものは結果の left）。
使い方：publish.py <push 用の clone> <パッチのフォルダ（git format-patch の出力）>   → 結果を JSON で 1 行出す。
"""
import importlib.util
import json
import re
import subprocess
import sys
from email.header import decode_header, make_header
from pathlib import Path

ALLOW = re.compile(r"^(bots/fb_[A-Za-z0-9_]+/.+|notes/.+|requests/rpc/[A-Za-z0-9_.\-]+\.json|tests/test_fb_[A-Za-z0-9_]+\.py)$")      # 票・関門・送る係のテストは、作る側に書き換えさせない（12-31。これまでの 99 コミットが触ったテストは test_fb_* だけ）
BAD_WORDS = re.compile(r"private_key|secret|mnemonic|8545/live", re.I)


def scrub(s):
    """記録に残す文から、リモートの URL に入っているかもしれない認証の部分を消す。"""
    return re.sub(r"://[^@\s/]+@", "://", s or "")


def git(repo, *a, **kw):
    return subprocess.run(["git", "-C", str(repo), *a], capture_output=True, text=True, encoding="utf-8", errors="replace", **kw)


def patch_ids(repo, text):
    p = subprocess.run(["git", "-C", str(repo), "patch-id", "--stable"], input=text, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return {x.split()[0] for x in p.stdout.splitlines() if x.strip()}


def tickets(repo):
    """新しく足した単位と、契約（live/）を新しく付けた単位の、見込みの票のだめな点。票は JSON として読むだけで、稼ぎ手のコードは実行しない（確かめる道具は、この係と同じ版のもの）。"""
    s = importlib.util.spec_from_file_location("prospect", Path(__file__).resolve().parent.parent / "tools" / "prospect.py")
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    out, seen, old = [], set(), m.grandfathered()
    plus = set(m.names(m.RUNNING)) - set(m.names(m.RUNNING, plus=False))      # 試算でプラスが出た単位（一覧の行に「# plus 日付」）は、票が無くても契約を付けてよい
    has = lambda path: bool(git(repo, "ls-tree", "--name-only", "HEAD", path).stdout.strip())  # noqa: E731

    def ticket(u):
        r = git(repo, "show", f"HEAD:bots/{u}/prospect.json")
        try:
            return json.loads(r.stdout) if r.returncode == 0 else None
        except ValueError:
            return "読めない"
    for path in git(repo, "diff", "--name-only", "--diff-filter=A", "--no-renames", "origin/main", "HEAD", "--", "bots").stdout.splitlines():
        f = path.split("/")
        made = len(f) == 3 and f[2] == "unit.py"
        if len(f) < 3 or f[1] in seen or not (made or f[2] == "live"):
            continue
        if not made and git(repo, "ls-tree", "--name-only", "origin/main", f"bots/{f[1]}/live/").stdout.strip():
            continue                                  # live/ は前からある（中のファイルを足しただけ）
        seen.add(f[1])
        p = ticket(f[1])
        if p is None and not made and f[1] in plus:
            continue
        bad = ["見込みの票（prospect.json）が無い"] if p is None else m.check(p, has_live=has(f"bots/{f[1]}/live/"), fresh=True, known=f[1] in old, made=made)
        out += [f"{f[1]}：{b}" for b in bad[:3]]
    for path in git(repo, "diff", "--name-only", "--diff-filter=AM", "--no-renames", "origin/main", "HEAD", "--", "bots/*/prospect.json").stdout.splitlines():
        u = path.split("/")[1]                        # 票だけを足した・直したとき：書き方がおかしい票は出さない（全部の単位を見るテストが落ちて、ほかの役の push も止まるため）
        if u not in seen:
            out += [f"{u}：{b}" for b in m.check(ticket(u), known=u in old)[:3]]
    return out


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
    return out + tickets(repo)


def touched(text):
    return set(re.findall(r"^diff --git a/(\S+)", text, re.M))


def left(files, held=()):
    """main に出ていないパッチ（ファイル名と題名）。run_earner.sh が回の終わりに別の場所へ残す。"""
    out = []
    for f in files:
        m = re.search(r"^Subject: (.*(?:\n[ \t].*)*)", f.read_text(encoding="utf-8", errors="replace"), re.M)
        subject = str(make_header(decode_header(m.group(1).replace("\n", "")))) if m else ""
        out.append({"file": f.name, "subject": re.sub(r"^\[PATCH[^]]*\]\s*", "", subject)[:80], **({"why": held[f]} if f in held else {})})
    return out


def apply_each(repo, new):
    """1 件ずつ当てる。当たらないものだけを残し、ほかは出す（12-24 09:37：1 件のぶつかりで全部が止まった）。
    残したものと同じ単位・同じファイルのコード（bots/・tests/）は、半分だけ出ると壊れるので一緒に残す。"""
    held, units, paths, detail = {}, set(), set(), ""
    for f in new:
        text = f.read_text(encoding="utf-8", errors="replace")
        mine = touched(text)
        code = {x for x in mine if x.startswith(("bots/", "tests/"))}
        if code and (code & paths or any(u in text for u in units)):
            held[f] = "depends"
        else:
            a = git(repo, "-c", "user.name=Fable earner (API)", "-c", "user.email=fable-api@quantdesk.local", "am", "-q", "--3way", str(f))
            if a.returncode == 0:
                continue
            git(repo, "am", "--abort")
            held[f] = "conflict"
            detail = detail or scrub((a.stdout or "") + " | " + (a.stderr or ""))[-500:]
        paths |= code
        units |= {x.split("/")[1] for x in code if x.startswith("bots/")}
    return held, detail


def publish_once(repo, files):
    for cmd in (("am", "--abort"), ("fetch", "-q", "origin", "main"), ("checkout", "-q", "-B", "work", "origin/main"), ("reset", "-q", "--hard", "origin/main"), ("clean", "-qfd")):
        git(repo, *cmd)
    have = patch_ids(repo, git(repo, "log", "-p", "-300", "--no-merges", "origin/main").stdout)
    new = [f for f in files if not (patch_ids(repo, f.read_text(encoding="utf-8", errors="replace")) & have)]
    if not new:
        return {"result": "nothing", "already": len(files)}
    held, detail = apply_each(repo, new)
    rest = {"left": left(held, held)} if held else {}
    n = int(git(repo, "rev-list", "--count", "origin/main..HEAD").stdout.strip() or 0)
    if not n:
        git(repo, "reset", "-q", "--hard", "origin/main")
        return {"result": "apply_failed", "detail": detail, **rest} if held else {"result": "nothing", "already": len(files)}
    bad = problems(repo)
    if bad:
        git(repo, "reset", "-q", "--hard", "origin/main")
        return {"result": "rejected", "reason": bad[:8], "commits": n, "left": left(new, held)}
    p = git(repo, "push", "-q", "origin", "HEAD:main")
    if p.returncode != 0:
        return {"result": "push_failed", "detail": scrub(p.stderr)[-200:], "commits": n, "left": left(new, held)}
    return {"result": "pushed", "commits": n, "head": git(repo, "rev-parse", "--short", "HEAD").stdout.strip(), **rest}


def publish(repo, patches, tries=3):
    repo, files = Path(repo).resolve(), sorted(Path(patches).resolve().glob("*.patch"))
    if not files:
        return {"result": "nothing"}
    for _ in range(tries):      # ほかの役が先に push したときは、最新に当て直してすぐやり直す
        r = publish_once(repo, files)
        if r["result"] != "push_failed":
            break
    return r


if __name__ == "__main__":
    print(json.dumps(publish(sys.argv[1], sys.argv[2]), ensure_ascii=False))
