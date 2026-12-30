"""12-30：止めてある本番 bot を、オーナーが GitHub の画面から自分で動かすスイッチ（live/owner_start.json）。手元からの push では効かない。"""
import importlib.util
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
LIVE, DRY, OLD = "qd-live-liq-flash-l2.service", "qd-bot-liq-flash-dryrun.service", "qd-bot-atomic-arb.service"


def _mod(name="owner_start_t", path=ROOT / "live/owner_start.py"):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


O = _mod()
GOOD = {"id": "2026-12-30", "start": [LIVE, DRY], "swap": O.SWAP.replace("に 1 回", "に\n1 回")}


def repo(tmp, body=GOOD, who="noreply@github.com", old=True):
    """stopped.txt とスイッチの入った小さな git。who：最後のコミットの committer。"""
    (tmp / "deploy").mkdir(parents=True), (tmp / "live").mkdir()
    (tmp / "deploy/stopped.txt").write_text(f"# 説明\n{OLD}    # 古い\n{LIVE}   # owner_start\n{DRY}   # owner_start（本番と一緒）\nqd-runner.service\n", encoding="utf-8")
    env = {**os.environ, "GIT_AUTHOR_NAME": "a", "GIT_AUTHOR_EMAIL": "a@example.com", "GIT_COMMITTER_NAME": "c", "GIT_COMMITTER_EMAIL": who, "GIT_CONFIG_NOSYSTEM": "1"}
    git = lambda *a: subprocess.run(["git", "-C", str(tmp), "-c", "commit.gpgsign=false", *a], check=True, capture_output=True, env=env)  # noqa: E731
    git("init", "-q")
    if old:
        git("add", "-A"), git("commit", "-qm", "前からある分")
    if body is not None:
        (tmp / "live/owner_start.json").write_text(body if isinstance(body, str) else json.dumps(body, ensure_ascii=False), encoding="utf-8")
    git("add", "-A"), git("commit", "-q", "--allow-empty", "-m", "x")
    return tmp


def test_works_only_when_made_on_the_github_page(tmp_path):
    d = O.read(repo(tmp_path / "web"))
    assert d == {"id": "2026-12-30", "start": [LIVE, DRY], "swap": O.SWAP}      # 文の中の改行は気にしない
    assert O.stop_names(tmp_path / "web") == [OLD, "qd-runner.service"]
    r = repo(tmp_path / "push", who="someone@example.com")      # 手元から push したもの
    assert O.read(r) == {} and O.stop_names(r) == [OLD, LIVE, DRY, "qd-runner.service"]
    assert O.read(repo(tmp_path / "cut", old=False)) == {}      # 親の無いコミット（履歴を途中で切った clone の端）：だれが足したか分からない


@pytest.mark.parametrize("body", [None, "{", "[]", {**GOOD, "id": ""}, {**GOOD, "id": "a b;rm"}, {**GOOD, "id": "x" * 61}])
def test_broken_or_missing_switch_keeps_everything_stopped(tmp_path, body):
    r = repo(tmp_path / "r", body)
    assert O.read(r) == {} and len(O.stop_names(r)) == 4


def test_only_marked_lines_can_be_lifted(tmp_path):
    """古い bot や知らない名前を書いても外れない。印を消せば、スイッチがあってもまた止まる。"""
    r = repo(tmp_path / "r", {**GOOD, "start": [OLD, "qd-runner.service", "x; rm -rf /", 5, LIVE]})
    assert O.read(r)["start"] == [LIVE] and O.stop_names(r) == [OLD, DRY, "qd-runner.service"]
    p = r / "deploy/stopped.txt"
    p.write_text(p.read_text(encoding="utf-8").replace(f"{LIVE}   # owner_start", LIVE), encoding="utf-8")
    assert LIVE in O.stop_names(r) and O.read(r)["start"] == []
    assert O.read(repo(tmp_path / "s", {**GOOD, "start": LIVE}))["start"] == []      # 並びでないとき


def test_only_true_or_the_exact_sentence_allows_the_swap(tmp_path):
    """12-30 の確認：前は、空でない文なら何でも（「いいえ」でも）契約の入れ替えの許可になっていた。"""
    def read(swap):
        return O.judge("x", lambda r: (json.dumps({**GOOD, "swap": swap}), O.WEB))
    O_lines, O.lines = O.lines, lambda root: [(LIVE, "owner_start"), (DRY, "owner_start")]
    try:
        for ok in (True, O.SWAP, f" {O.SWAP}\n"):
            assert read(ok)[0]["swap"] == O.SWAP and read(ok)[1] == ""
        for no in ("いいえ", "まだ", "no", "yes", 1, "true", O.SWAP + "か？", ["x"], {"a": 1}):
            d, why = read(no)
            assert d["swap"] == "" and d["start"] == [LIVE, DRY] and "入れ替えない" in why      # 起動の方はそのまま効く。理由は出す
        for no in (False, "", None):
            assert read(no) == ({"id": "2026-12-30", "start": [LIVE, DRY], "swap": ""}, "")
    finally:
        O.lines = O_lines


def test_only_what_is_committed_counts(tmp_path):
    """12-30 の確認：前は中身を作業フォルダから読み、だれが入れたかだけを git で見ていた（書きかけ・手元の書き換えが混ざる）。"""
    r = repo(tmp_path / "r", {**GOOD, "swap": False})
    f = r / "live/owner_start.json"
    f.write_text(json.dumps(GOOD), encoding="utf-8")
    assert O.read(r)["swap"] == ""
    f.unlink()
    assert O.read(r)["start"] == [LIVE, DRY]
    r = repo(tmp_path / "s", None)
    (r / "live/owner_start.json").write_text(json.dumps(GOOD), encoding="utf-8")      # コミットしていない
    assert O.read(r) == {}


def test_a_failed_read_is_not_the_same_as_no_switch(tmp_path, monkeypatch, capsys):
    """git が動かない回は「止める名前は全部」とは答えず、失敗で終わる（qd-sync が前のままにする）。"""
    r = repo(tmp_path / "r")
    monkeypatch.setattr(O, "ROOT", r)
    for bad in (lambda *a, **k: (_ for _ in ()).throw(OSError("fork")), lambda *a, **k: (_ for _ in ()).throw(subprocess.TimeoutExpired("git", 30)),
                lambda *a, **k: subprocess.CompletedProcess(a, 128, b"", b"fatal")):
        with monkeypatch.context() as m:
            m.setattr(O.subprocess, "run", bad)
            for what in ("read", "stop_names"):
                with pytest.raises(O.Unread):
                    getattr(O, what)(r)


def test_show_says_why_it_is_not_on(tmp_path):
    for i, (body, who, word) in enumerate(((None, O.WEB, "ファイルが無い"), (GOOD, "x@example.com", "GitHub の画面"), ("{", O.WEB, "読めない"),
                                           ({**GOOD, "id": "a b"}, O.WEB, "id が無い"))):
        d, why = O.judge(repo(tmp_path / f"r{i}", body, who))
        assert d == {} and word in why
    d, why = O.judge(repo(tmp_path / "x", {**GOOD, "start": [OLD, LIVE], "swap": "いいえ"}))
    assert d["start"] == [LIVE] and "動かせない名前" in why and "入れ替えない" in why
    assert "動かせる名前が無い" in O.judge(repo(tmp_path / "y", {**GOOD, "start": [OLD]}))[1]


def test_the_repository_itself_is_still_stopped():
    marked = O.marked(ROOT)
    assert marked == {LIVE, DRY} and {n for n, _ in O.lines(ROOT)} >= marked
    assert O.stop_names(ROOT, got=lambda r: (None, "")) == [n for n, _ in O.lines(ROOT)]


def test_auto_release_reads_the_same_switch(tmp_path):
    m = _mod("ar_switch", ROOT / "live/auto_release.py")
    m.ROOT = repo(tmp_path / "web")
    shutil.copy(ROOT / "live/owner_start.py", m.ROOT / "live/owner_start.py")
    assert m.owner_ok() == f"2026-12-30 {O.SWAP}" and m.SPLIT_ART.removesuffix(".json") in O.SWAP      # 許可の文は、置く版の名前を言っている
    assert not m.is_stopped(LIVE.removesuffix(".service")) and m.is_stopped("qd-runner")
    m.switch = lambda: 1 / 0
    assert m.is_stopped(LIVE.removesuffix(".service"))      # 分からないときは、止めてあるとみなす
    m = _mod("ar_switch2", ROOT / "live/auto_release.py")
    for k, who in (({**GOOD, "swap": ""}, "noreply@github.com"), (GOOD, "x@example.com"), (None, "noreply@github.com")):
        m.ROOT = repo(tmp_path / f"r{len(list(tmp_path.iterdir()))}", k, who)
        shutil.copy(ROOT / "live/owner_start.py", m.ROOT / "live/owner_start.py")
        assert m.owner_ok() == ""


SH = (ROOT / "deploy/qd-sync.sh").read_text(encoding="utf-8")


def part(a, b):
    i = SH.index(a)
    return SH[i:SH.index(b, i)]


READ, START, STOP = part("OWN=", "JST() {"), part("if [ -f $R/live/owner_start.json ]; then\n  OS_ID", "# 12-17 00:26"), part("if [ -f deploy/stopped.txt ]; then\n  for n in $STOPPED", "# 新しい paper bot")


def test_sync_reads_the_list_through_the_switch():
    """止める名前を読む所は 1 つだけ。取り込みの後にも読み直す。起動は AUTO_RELEASE があり停止スイッチが無いときだけ・本番の名前だけ。"""
    assert SH.count("deploy/stopped.txt 2>/dev/null") == 1 and SH.count("\nread_stopped\n") == 1 and "reset -q --hard origin/main\n  read_stopped\n" in SH
    assert SH.index("\nS=/var/lib/quantdesk") < SH.index("\nread_stopped\n") < SH.index("stopped qd-tx-skim.service") and "for n in $STOPPED; do" in SH
    assert "[ -f /etc/quantdesk/AUTO_RELEASE ] && [ ! -f /etc/quantdesk/KILL ] && OS_ID=$($OWN id" in START and "grep '^qd-live-'" in START
    assert SH.index("live/auto_release.py $R >") < SH.index(START)      # 契約の入れ替えが先、起動は後


@pytest.mark.skipif(not shutil.which("bash"), reason="bash が無い")
def test_sync_really_starts_and_stops(tmp_path):
    """qd-sync.sh の「読む・起動・止める」をそのまま動かす（systemctl は作り物）。止まる道と、止まってはいけない道を全部通す。"""
    import sys
    r, s, etc = tmp_path / "web", tmp_path / "state", tmp_path / "etc"
    repo(r), s.mkdir(), etc.mkdir()
    shutil.copy(ROOT / "live/owner_start.py", r / "live/owner_start.py")
    (r / "live/bots/x").mkdir(parents=True), (r / "wiki/status").mkdir(parents=True)
    (r / "live/bots/x" / LIVE).write_text("[Service]\n", encoding="utf-8")
    (etc / "AUTO_RELEASE").write_text("")
    up, sw = s / "up", r / "live/owner_start.json"
    env = {**os.environ, "GIT_AUTHOR_NAME": "a", "GIT_AUTHOR_EMAIL": "a@example.com", "GIT_COMMITTER_NAME": "c", "GIT_CONFIG_NOSYSTEM": "1"}

    def commit(body, who="noreply@github.com"):
        sw.unlink(missing_ok=True) if body is None else sw.write_text(json.dumps(body), encoding="utf-8")
        for a in (["add", "-A", "live"], ["commit", "-qm", "x"]):
            subprocess.run(["git", "-C", str(r), "-c", "commit.gpgsign=false", *a], check=True, capture_output=True, env={**env, "GIT_COMMITTER_EMAIL": who})

    def sync(py=Path(sys.executable).as_posix(), dies=False):
        """1 回の同期。→ いま動いている名前。dies：起動しても、すぐ落ちる。"""
        fake = f'''systemctl() {{ local n="${{@: -1}}"; case "$1" in
          enable) {"true" if dies else 'grep -qx "$n" "$UP" 2>/dev/null || echo "$n" >> "$UP"'} ;;
          disable) grep -vx "$n" "$UP" > "$UP.t"; mv "$UP.t" "$UP" ;;
          is-active|is-enabled) grep -qx "$n" "$UP" 2>/dev/null ;;
        esac; }}
        journalctl() {{ :; }}; sleep() {{ :; }}; JST() {{ echo t; }}
        py() {{ "{py}" "$@" | tr -d '\\r'; return ${{PIPESTATUS[0]}}; }}
'''
        body = f'set -u; U=; R="{r.as_posix()}"; S="{s.as_posix()}"; UP="{up.as_posix()}"; cd "$R"\n{fake}{READ}\nread_stopped\n{START}\n{STOP}\n'
        f = tmp_path / "t.sh"
        f.write_text(body.replace("/home/ubuntu/qd/bin/python", "py").replace("/etc/quantdesk", etc.as_posix()), encoding="utf-8", newline="\n")
        out = subprocess.run(["bash", f.as_posix()], capture_output=True, text=True, encoding="utf-8", timeout=120)
        assert "unbound" not in out.stderr and "syntax" not in out.stderr, out.stderr
        return up.read_text().split() if up.exists() else []
    said = lambda: (r / "wiki/status/owner_start.txt").read_text(encoding="utf-8")  # noqa: E731
    assert sync(dies=True) == [] and f"--- {LIVE}" in said()      # 起動に失敗した回：印を付けない
    assert sync() == [LIVE] and "スイッチ：入（id=2026-12-30）" in said() and f"{LIVE} active" not in said()
    up.write_text("")
    assert sync() == []                           # 一度動いた後に止まったもの（人が止めた・落ちた）は、ここでは起こさない
    up.write_bytes(LIVE.encode() + b"\n")
    assert sync(py="/no/such/python") == [LIVE]   # 読めない回：前のまま
    commit(GOOD, who="x@example.com")
    assert sync() == [] and "GitHub の画面" in said()      # 手元から push したもの：止まる
    commit({**GOOD, "note": 1})
    assert sync() == [LIVE]                       # 同じ id で作り直せば、また動く
    commit(None)
    assert sync(py="/no/such/python") == []       # ファイルが無ければ、読めない回でも止まる
    assert not list(s.glob("owner_start_*"))
    commit(GOOD)
    assert sync(py="/no/such/python") == []       # 前に入だったことがあっても、消した後の読めない回は止めたまま
    (etc / "KILL").write_text("")
    assert sync() == [] and "停止スイッチがある" in said()
    (etc / "KILL").unlink()
    assert sync() == [LIVE]


@pytest.mark.skipif(not shutil.which("bash"), reason="bash が無い")
def test_a_stopped_bot_is_not_woken_by_an_old_start_request(tmp_path):
    """12-31：止める一覧にある間は、起動の依頼（live/start_request.json）の id が新しくなっても、承認ファイルを置かず、起動もしない。一覧に無ければ、前と同じに 1 回だけ起動する。"""
    import sys
    name = "qd-live-morpho-hold-base"
    r, s, etc = tmp_path / "srv", tmp_path / "state", tmp_path / "etc"
    for d in (r / "live/bots/morpho_hold_base", r / "wiki/status", s, etc):
        d.mkdir(parents=True)
    (r / "live/start_request.json").write_text(json.dumps({"id": "new-id", "approval": {"X_total_at_risk_usd": 10}}), encoding="utf-8")
    (r / f"live/bots/morpho_hold_base/{name}.service").write_text("[Service]\n", encoding="utf-8")
    (etc / "AUTO_RELEASE").write_text("")
    a = SH.index("if [ -f /etc/quantdesk/AUTO_RELEASE ] && [ ! -f /etc/quantdesk/KILL ] && [ -f $R/live/start_request.json ]")
    block, log = SH[a:SH.index("\nfi\n", a) + 4], s / "log"

    def sync(stopped):
        py = Path(sys.executable).as_posix()
        fake = f'''systemctl() {{ echo "$*" >> "{log.as_posix()}"; }}; journalctl() {{ :; }}; sleep() {{ :; }}; chown() {{ :; }}; cp() {{ :; }}
        py() {{ "{py}" "$@" | tr -d '\\r'; }}
        STOPPED="{stopped}"; stopped() {{ echo "$STOPPED" | grep -qx "$1"; }}
'''
        assert 'stopped() { echo "$STOPPED" | grep -qx "$1"; }' in SH[:a]      # 本物の関数も、この行より前にある
        body = f'set -u; R="{r.as_posix()}"\n{fake}{block}'.replace("/home/ubuntu/qd/bin/python", "py").replace("/etc/quantdesk", etc.as_posix()).replace("/var/lib/quantdesk", s.as_posix())
        f = tmp_path / "t.sh"
        f.write_text(body, encoding="utf-8", newline="\n")
        out = subprocess.run(["bash", f.as_posix()], capture_output=True, text=True, encoding="utf-8", timeout=60)
        assert out.stderr == "", out.stderr
        return log.read_text().count(f"enable --now {name}") if log.exists() else 0
    assert sync(f"{name}.service") == 0 and not (etc / "live-approved").exists() and not list(s.glob("start_done_*"))
    assert sync("qd-tx-skim.service") == 1 and (etc / "live-approved/morpho_hold_base.json").exists()
    assert sync("qd-tx-skim.service") == 1      # 同じ id は 1 回だけ
