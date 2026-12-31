"""12-31 オーナー指示「サーバーの15分の同期を待つんじゃなくてすぐ再起動して同期して確かめるようにしてすべてのことをね」。
deploy/qd-pull.sh（15 秒ごとの取り込み）を、本物の git と作り物の systemctl でそのまま動かす。"""
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PULL = (ROOT / "deploy/qd-pull.sh").read_text(encoding="utf-8")
SYNC = (ROOT / "deploy/qd-sync.sh").read_text(encoding="utf-8")
UP = ("qd-relay", "qd-ai-exec", "qd-live-liq-flash-l2", "qd-bot-liq-flash-dryrun", "qd-runner-ds", "qd-runner-fast", "qd-runner-fast2", "qd-notify", "qd-pull", "qd-sync")
STUB = '''systemctl() {
  case "$1" in
    list-units) for n in $ACTIVE; do echo "$n.service loaded active running x"; done ;;
    show) case "$3$4" in
        WorkingDirectory*|--valueqd-live-*|--valueqd-bot-*) echo "$R/live/bots/liq_flash_l2" ;;
        *) case " $BUSY " in *" $5 "*) echo activating ;; *) echo inactive ;; esac ;;
      esac ;;
    *) echo "$*" >> "$LOG" ;;
  esac; }
flock() { :; }
timeout() { shift; "$@"; }
date() { if [ "$*" = "-u +%u%H%M" ]; then echo "$NOW"; else command date "$@"; fi; }
'''


class Server:
    def __init__(self, tmp):
        self.tmp, self.o, self.r, self.s, self.etc = tmp, tmp / "origin", tmp / "srv", tmp / "state", tmp / "etc"
        self.env = {**os.environ, "GIT_AUTHOR_NAME": "a", "GIT_AUTHOR_EMAIL": "a@example.com", "GIT_COMMITTER_NAME": "c", "GIT_COMMITTER_EMAIL": "c@example.com", "GIT_CONFIG_NOSYSTEM": "1"}
        for d in (self.o, self.s, self.etc, tmp / "units"):
            d.mkdir()
        self.git(self.o, "init", "-q", "-b", "main")
        self.push({"deploy/stopped.txt": "# 説明\nqd-tx-skim.service\n", "deploy/qd-runner-fast.service": "[Service]\n", "deploy/qd-pull.timer": "[Timer]\n", "runner/runner.py": "1", "live/ai_live.py": "1",
                   "live/limits.yaml": "a", "live/bots/liq_flash_l2/bot.py": "1", "bots/fb_a/unit.py": "1", "config/agentdesk.yaml": "1", "notes/a.md": "1", "tools/live_now.py": "1"})
        self.git(tmp, "clone", "-q", self.o.as_posix(), "srv")
        (self.etc / "AUTO_RELEASE").write_text("")
        (self.r / "livestatus").mkdir()
        self.f = tmp / "pull.sh"
        t = PULL.replace("URL=https://github.com/031564264a/quantdesk.git", f"URL='{self.o.as_posix()}'").replace('U="sudo -u ubuntu"', "U=").replace("/home/ubuntu/quantdesk", self.r.as_posix())
        t = t.replace("/var/lib/quantdesk", self.s.as_posix()).replace("/etc/quantdesk", self.etc.as_posix()).replace("/etc/systemd/system/", (tmp / "units").as_posix() + "/")
        assert "/home/ubuntu" not in t and "/etc/systemd" not in t and "sudo" not in re.sub(r"#.*", "", t)
        self.f.write_text(t.replace("set -u\n", "set -u\n" + STUB, 1), encoding="utf-8", newline="\n")

    def git(self, d, *a):
        return subprocess.run(["git", "-C", str(d), "-c", "commit.gpgsign=false", "-c", "core.autocrlf=false", *a], check=True, capture_output=True, text=True, env=self.env).stdout.strip()

    def push(self, files):
        for k, v in files.items():
            (self.o / k).parent.mkdir(parents=True, exist_ok=True)
            (self.o / k).write_text(v, encoding="utf-8")
        self.git(self.o, "add", "-A"), self.git(self.o, "commit", "-qm", "x")
        return self.git(self.o, "rev-parse", "HEAD")

    def tick(self, now="31200", busy="", active=UP):
        """15 秒ごとの 1 回。→ systemctl に頼んだこと"""
        log = self.tmp / "log.txt"
        log.write_text("")
        out = subprocess.run(["bash", self.f.as_posix()], capture_output=True, text=True, encoding="utf-8", timeout=120,
                             env={**self.env, "LOG": log.as_posix(), "NOW": now, "BUSY": busy, "ACTIVE": " ".join(active)})
        assert out.returncode == 0 and "unbound" not in out.stderr and "syntax" not in out.stderr, out.stderr
        return log.read_text().splitlines()

    head = property(lambda self: self.git(self.r, "rev-parse", "HEAD"))
    pull = property(lambda self: json.loads((self.s / "pull.json").read_text()))


def restarted(calls):
    return sorted(n.removesuffix(".service") for c in calls if c.startswith("restart ") for n in c.split()[1:])


@pytest.fixture
def srv(tmp_path):
    if not shutil.which("bash"):
        pytest.skip("bash が無い")
    s = Server(tmp_path)
    s.tick()
    return s


KICK = ["start --no-block qd-sync.service", "start --no-block qd-livestatus.service"]


def test_nothing_new_does_nothing(srv):
    assert srv.tick() == [] and not (srv.s / "pull.json").exists()


@pytest.mark.parametrize("files,want", [
    ({"notes/a.md": "2"}, []),
    ({"tools/live_now.py": "2"}, []),                       # 1 分ごとに新しいコードで動く
    ({"bots/fb_a/unit.py": "2"}, []),                       # runner が印を見て読み直す
    ({"runner/runner.py": "2"}, ["qd-runner-ds", "qd-runner-fast", "qd-runner-fast2"]),
    ({"deploy/qd-runner-fast.service": "[Service]\n#\n"}, ["qd-runner-fast"]),
    ({"live/ai_live.py": "2"}, ["qd-ai-exec"]),
    ({"live/limits.yaml": "b"}, ["qd-live-liq-flash-l2"]),
    ({"live/bots/liq_flash_l2/bot.py": "2"}, ["qd-bot-liq-flash-dryrun", "qd-live-liq-flash-l2"]),
    ({"config/agentdesk.yaml": "2"}, ["qd-relay"]),
    ({"tools/notify_live.py": "2"}, ["qd-notify"]),
])
def test_only_what_changed_is_restarted_at_once(srv, files, want):
    new = srv.push(files)
    calls = srv.tick()
    assert srv.head == new and restarted(calls) == want and calls[-2:] == KICK
    assert srv.pull["head"] == new and [n.removesuffix(".service") for n in sorted(srv.pull["restarted"])] == want
    assert srv.pull["units"] == (["fb_a"] if "bots/fb_a/unit.py" in files else []) and (srv.s / "pulled").exists()
    assert ("daemon-reload" in calls) == any(k.startswith("deploy/") for k in files)
    assert not [c for c in calls if c.split()[0] in ("enable", "stop", "disable") or (c.startswith("start") and c not in KICK)]      # 起動も停止もしない
    (srv.r / "livestatus/live_now.json").write_text("{}")
    (srv.s / "sync_again").write_text("1")
    assert srv.tick() == []                                  # 1 回だけ


def test_real_money_bots_wait_for_the_owner_switches(srv):
    """AUTO_RELEASE が無い・停止スイッチがあるときは、本番 bot と送る係に触らない（取り込みはする）。"""
    (srv.etc / "KILL").write_text("")
    new = srv.push({"live/ai_live.py": "2", "live/bots/liq_flash_l2/bot.py": "2"})
    assert restarted(srv.tick()) == ["qd-bot-liq-flash-dryrun"] and srv.head == new
    (srv.etc / "KILL").unlink(), (srv.etc / "AUTO_RELEASE").unlink()
    srv.push({"live/ai_live.py": "3", "live/limits.yaml": "c"})
    assert restarted(srv.tick()) == []


def test_never_starts_what_is_not_running_or_is_to_be_stopped(srv):
    srv.push({"runner/runner.py": "2", "live/bots/liq_flash_l2/bot.py": "2"})
    assert restarted(srv.tick(active=("qd-runner-ds",))) == ["qd-runner-ds"]
    srv.push({"runner/runner.py": "3", "deploy/stopped.txt": "qd-runner-ds.service   # 止める\n#qd-runner-fast.service\nqd-live-liq-flash-l2.service # owner_start\n", "live/limits.yaml": "z"})
    assert restarted(srv.tick()) == ["qd-live-liq-flash-l2", "qd-runner-fast", "qd-runner-fast2"]      # 印のある行は、オーナーのスイッチ次第（qd-sync が決める）


@pytest.mark.parametrize("only,now,rests", [
    ("fb_a\nfb_keeper_vlcvx_kick_eth   # 木曜\n", "32340", True), ("fb_a\nfb_keeper_vlcvx_kick_eth\n", "32355", True), ("fb_a\nfb_keeper_vlcvx_kick_eth\n", "40000", True),
    ("fb_a\nfb_keeper_vlcvx_kick_eth\n", "42355", False), ("fb_a\nfb_keeper_vlcvx_kick_eth\n", "50000", False),      # ほかの曜日
    ("fb_a\npaper:fb_keeper_vlcvx_kick_eth\n", "32355", False), ("fb_a\n", "32355", False), ("fb_a\n", "40000", False),      # 送っていない
    ("# 説明だけ\n", "32355", True)])                                                                                        # 空＝全部を動かしている
def test_rests_only_before_the_thursday_event_and_only_while_that_unit_runs(srv, only, now, rests):
    """12-31：RAIN（毎日 00:00 UTC）をやめた後も、毎日 21 分（日本 8:40〜9:01）取り込みを止めていた。"""
    srv.push({"live/only_units.txt": only}), srv.tick()
    old, new = srv.head, srv.push({"runner/runner.py": "2"})
    if rests:
        assert srv.tick(now=now) == [] and srv.head == old
        now = "40001"
    assert restarted(srv.tick(now=now)) and srv.head == new


def test_commit_not_sent_yet_is_not_thrown_away(srv):
    (srv.r / "notes/b.md").write_text("サーバーが書いたノート", encoding="utf-8")
    srv.git(srv.r, "add", "-A"), srv.git(srv.r, "commit", "-qm", "earn/harvest")
    mine, new = srv.head, srv.push({"notes/a.md": "2"})
    assert srv.tick() == [] and srv.head == mine
    srv.git(srv.r, "pull", "-q", "--rebase", "origin", "main"), srv.git(srv.o, "config", "receive.denyCurrentBranch", "updateInstead"), srv.git(srv.r, "push", "-q", "origin", "HEAD:main")
    srv.tick()
    assert srv.head == srv.git(srv.o, "rev-parse", "HEAD") != new and (srv.r / "notes/b.md").exists()


def test_takes_in_even_when_the_public_address_refuses(srv):
    srv.f.write_text(srv.f.read_text(encoding="utf-8").replace(f"URL='{srv.o.as_posix()}'", "URL='/no/such/place'"), encoding="utf-8", newline="\n")
    new = srv.push({"runner/runner.py": "2"})
    assert restarted(srv.tick()) and srv.head == new


def test_full_run_is_asked_again_until_it_starts(srv):
    srv.push({"notes/a.md": "2"})
    assert srv.tick(busy="qd-sync.service qd-livestatus.service") == []      # いま動いている回が終わるまで待つ
    assert srv.tick() == KICK


def test_full_run_keeps_working_without_the_quick_one():
    """qd-sync は、15 秒ごとの係が止まっていても今までどおり取り込む。デプロイ・コミットと取り込みは同じ鍵を取り合う。"""
    assert "reset -q --hard origin/main" in SYNC and "stopped qd-pull.timer" in SYNC and "systemctl enable -q qd-pull.timer" in SYNC
    body = [x.strip() for x in SYNC.splitlines()]
    on = False
    for x in body:      # 危ない所は、鍵を持っている間だけ
        if re.search(r"(^|; )lock\b(?!\()", x):
            on = True
        elif x == "unlock":
            on = False
        for risky in ("live/ai_live.py deploy >", "live/auto_release.py $R >", "relay_bridge.py \"$CH\"", "tools/harvest_earners.py $R >", "reset -q --hard origin/main", "systemctl restart $s; echo", "systemctl restart qd-relay; echo"):
            assert on or risky not in x, x
    assert not on and "wait" not in SYNC.split("lock() {")[0]
    assert re.search(r'if \[ "\$\(cat \$S/sync_again 2>/dev/null\)" = 2 \]; then echo 1 > \$S/sync_again; else rm -f \$S/sync_again; fi', SYNC)
    assert "OnCalendar=*:*:0/15" in (ROOT / "deploy/qd-pull.timer").read_text(encoding="utf-8") and "/tmp/" not in PULL


# ---- 1 分ごとのデータ（sync）と、手元で確かめる道具 ----
def _load(name, path):
    s = importlib.util.spec_from_file_location(name, ROOT / path)
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


@pytest.fixture
def ln(tmp_path):
    m = _load("live_now_sync", "tools/live_now.py")
    m.R, m.STATE = tmp_path, tmp_path / "state"
    for d in ("state", "runner", "wiki/status"):
        (tmp_path / d).mkdir(parents=True)
    return m


def _run(journal="", err="", again=0, state="active"):
    def run(*a):
        if a[0] == "git":
            return "abc\n", ""
        if a[0] == "systemctl":
            return "\n\n".join(f"Id={n}\nActiveState={state}\nNRestarts={again}\nActiveEnterTimestampMonotonic=5" for n in a[4:]) + "\n", ""
        return journal, err
    return run


def test_sync_view_shows_the_version_and_the_restarted_services(ln):
    assert ln.sync_view(1000, _run()) == {"head": "abc"}      # まだ記録が無い
    (ln.STATE / "pull.json").write_text(json.dumps({"head": "abc", "pulled": 900, "restarted_at": 910, "restarted": ["qd-relay.service", "qd-ai-exec.service"], "units": ["fb_a", "fb_b", "fb_c"]}))
    (ln.R / "runner/scoreboard_fast.json").write_text(json.dumps({"board": {"fb_a": {"last_ok": 950}, "fb_b": {"last_ok": 800, "fail_streak": 3, "last_error": "KeyError: 'x' https://node.example/v2/abc"}}}))
    (ln.R / "wiki/status/ai_live_deploy.txt").write_text(json.dumps({"units": {"fb_n": {"base": "deployed 0x1"}}}))
    v = ln.sync_view(1000, _run())
    assert v["services"] == {"qd-relay": {"state": "active", "again": 0}, "qd-ai-exec": {"state": "active", "again": 0}} and v["tracebacks"] == 0
    assert v["units"]["fb_a"] == {"ran": True} and v["units"]["fb_b"]["error"] == "KeyError: 'x' <url>" and "fb_c" not in v["units"]
    assert "deployed" in v["deploy"]["units"]["fb_n"] and v["deploy"]["at"] > 0
    v = ln.sync_view(1000, _run("x\nTraceback (most recent call last):\n  File y\nrequests.exceptions.ConnectionError: https://node.example/v2/abc だめ\n"))
    assert v["tracebacks"] == 1 and v["errors"] == ["requests.exceptions.ConnectionError: <url> だめ"]
    head = "Exception occurred during processing of request from ('127.0.0.1', %d)\nTraceback (most recent call last):\n  File y\n"
    v = ln.sync_view(1000, _run((head % 1) + "KeyError: 'x'\n" + (head % 2) + "KeyError: 'x'\n" + (head % 3) + "ValueError: y\n"))
    assert v["tracebacks"] == 3 and v["errors"] == ["KeyError: 'x'", "ValueError: y"]      # 前置きの行（番号が毎回違う）で、本当の名前を押し出さない
    assert ln.sync_view(1000, _run(err="No journal files were opened due to insufficient permissions."))["tracebacks"] is None      # 読めないときに 0 件と言わない
    (ln.STATE / "pull.json").write_text(json.dumps({"head": "old", "pulled": 1}))
    assert "pulled" not in ln.sync_view(1000, _run())      # qd-sync が後から取り込んだ：古い記録を今のものとして出さない


def _data(**k):
    return {"t": 1000, "took_sec": {"total": 13}, "sync": {"head": "a", "pulled": 980, "restarted_at": 985, "services": {"qd-relay": {"state": "active", "again": 0}}, "units": {}, "tracebacks": 0, **k}}


def test_check_waits_until_it_is_settled_and_names_what_is_wrong():
    ap = _load("after_push_t", "tools/after_push.py")
    assert ap.judge(_data())[:2] == (True, [])
    assert ap.judge(_data(restarted_at=1000))[0] is False      # 入れ直して 13 秒：まだ「落ちていない」と言わない
    assert ap.judge(_data(services={"qd-relay": {"state": "activating", "again": 2}}))[1] == ["qd-relay"]
    done, bad, say = ap.judge(_data(tracebacks=1, errors=["KeyError: 'x'"]))
    assert bad == ["エラーの記録"] and "KeyError" in " ".join(say)
    assert ap.judge(_data(units={"fb_a": {"ran": False}}))[0] is False
    assert ap.judge(_data(units={"fb_a": {"ran": False, "error": "KeyError"}}))[:2] == (True, ["fb_a"])
    assert ap.judge(_data(deploy={"at": 900, "units": {}}), deploys=True)[0] is False and ap.judge(_data(deploy={"at": 990, "units": {}}), deploys=True)[0] is True
    assert ap.DEPLOY.match("bots/fb_a/live/Contract.sol") and not ap.DEPLOY.match("bots/fb_a/unit.py")


def test_check_ends_with_2_when_the_server_did_not_take_it_in(monkeypatch, capsys):
    ap = _load("after_push_t2", "tools/after_push.py")
    clock, seen = [2000.0], [_data(head="old"), _data(head="want")]
    monkeypatch.setattr(ap, "git", lambda *a: {"rev-parse": "want", "show": "1990" if "-s" in a else "notes/a.md"}[a[0]])
    monkeypatch.setattr(ap, "contains", lambda head, want: head == want)
    monkeypatch.setattr(ap, "latest", lambda: seen[0])
    args = dict(sleep=lambda s: clock.__setitem__(0, clock[0] + s), now=lambda: clock[0])
    assert ap.main(["x", "--wait", "30"], **args) == 2 and "入っていない" in capsys.readouterr().out
    monkeypatch.setattr(ap, "latest", lambda: seen.pop(0) if len(seen) > 1 else seen[0])
    assert ap.main(["x", "--wait", "30"], **args) == 0 and "問題なし" in capsys.readouterr().out


def test_runner_reloads_changed_units_as_soon_as_main_is_taken_in(tmp_path):
    """見直しの間隔（60 秒）を待たない。本物の runner を 1 つ動かす。"""
    import time
    rd = tmp_path / "runner"
    rd.mkdir(), (tmp_path / "live").mkdir()
    shutil.copy(ROOT / "runner/runner.py", rd / "runner.py")
    u = tmp_path / "bots/fb_a/unit.py"
    u.parent.mkdir(parents=True)
    u.write_text("INTERVAL_SEC = 30\ndef step(st):\n    return {'positive': 1}\n")
    mark = tmp_path / "pulled"
    p = subprocess.Popen([sys.executable, str(rd / "runner.py")], cwd=rd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         env={**os.environ, "RUNNER_ONLY_PREFIX": "fb_", "RUNNER_OUT": str(rd / "sb.json"), "RUNNER_PULLED": str(mark), "RUNNER_SCAN_SEC": "3600"})
    board = lambda: json.loads((rd / "sb.json").read_text())["board"]  # noqa: E731

    def wait(fn, sec=20):
        end = time.time() + sec
        while time.time() < end:
            try:
                if fn():
                    return True
            except (OSError, ValueError, KeyError):
                pass
            time.sleep(0.1)
        return False
    try:
        assert wait(lambda: "fb_a" in json.loads((rd / "sb.json").read_text()).get("board", {}) or json.loads((rd / "sb.json").read_text())["units"] == 1)
        u.write_text("raise RuntimeError('新しい版')\n", encoding="utf-8")
        time.sleep(2.5)
        assert "load_error" not in board().get("fb_a", {})      # 印が無ければ、見直しの時刻まで読まない
        mark.write_text("")
        assert wait(lambda: "新しい版" in board()["fb_a"]["load_error"])
    finally:
        p.kill()
        p.wait()
