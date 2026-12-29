"""12-25：本番の単位を 2 つのプロセスに分ける。どの瞬間も 1 単位は 1 か所だけで動く・動かない単位が無い・状態と累計が続く。

本物の runner を 2〜3 個動かす（中継は偽物）。単位は始まりと終わりの時刻を書き、重なりが 1 件も無いことを最後に全部の記録で確かめる。
"""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
UNIT = '''import os, time
from pathlib import Path
INTERVAL_SEC = 30
def w(k, n):
    with open(Path(__file__).parent / "log.txt", "a") as f:
        f.write(f"{k} {os.environ['WHO']} {os.getpid()} {time.time()} {n}\\n")
def step(st):
    n = st["n"] = st.get("n", 0) + 1
    st.setdefault("episodes", []).append(n)
    w("s", n)
    time.sleep(0.12)
    w("e", n)
    return {"positive": 1, "intents": [{"n": n}]}
'''
LIVE = {"fb_a": ["avalanche"], "fb_b": ["base"], "fb_multi": ["avalanche", "base"], "fb_newchain": ["zzz"]}


def _mod(name="runner_split_t", **env):
    old = {k: os.environ.get(k) for k in env}
    os.environ.update(env)
    try:
        s = importlib.util.spec_from_file_location(name, ROOT / "runner" / "runner.py")
        m = importlib.util.module_from_spec(s)
        s.loader.exec_module(m)
        return m
    finally:
        for k, v in old.items():
            os.environ.pop(k) if v is None else os.environ.__setitem__(k, v)


class World:
    def __init__(self, tmp):
        self.tmp, self.rd, self.ps, t0 = tmp, tmp / "runner", {}, time.time()
        for d in ("runner", "live"):
            (tmp / d).mkdir()
        for f in ("runner.py", "fast2.py"):
            shutil.copy(ROOT / "runner" / f, self.rd / f)
        for u in (*LIVE, "fb_paper"):
            self.unit(u)
        self.deployed(LIVE)
        self.split(["avalanche"])

        class H(BaseHTTPRequestHandler):
            def do_POST(self):
                self.rfile.read(int(self.headers["Content-Length"]))
                out = json.dumps({"result": hex(int((time.time() - t0) * 3) + 1)}).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(out)))
                self.end_headers()
                self.wfile.write(out)

            def log_message(self, *a):
                pass

        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def unit(self, u):
        (self.tmp / "bots" / u).mkdir(parents=True)
        (self.tmp / "bots" / u / "unit.py").write_text(UNIT)

    def deployed(self, d):
        t = self.tmp / "live" / "x"
        time.sleep(0.05)
        t.write_text(json.dumps({u: {c: "0x1" for c in cs} for u, cs in d.items()}))
        os.replace(t, self.tmp / "live" / "ai_deployed.json")

    def split(self, chains, groups=2, raw=None):
        t = self.rd / "x"
        t.write_text(raw if raw is not None else json.dumps({"groups": groups, "chains2": chains}))
        os.replace(t, self.rd / "fast_split.json")

    def start(self, who, kind=None):
        kind = kind or who
        kw = {"ds": {"RUNNER_OUT": "scoreboard_ds.json"}, "fast": {"RUNNER_FAST_ONLY": "1", "RUNNER_OUT": "scoreboard_fast.json"},
              "fast2": {"RUNNER_FAST_ONLY": "1", "RUNNER_FAST_GROUP": "2", "RUNNER_OUT": "scoreboard_fast2.json"}}[kind]
        env = {**os.environ, "RUNNER_HEAD_RELAY": f"http://127.0.0.1:{self.srv.server_port}/", "RUNNER_ONLY_PREFIX": "ds_,cx_,fb_", "RUNNER_SCAN_SEC": "1",
               "RUNNER_HEAD_MIN_SEC": "0.2", "WHO": who, **kw, "RUNNER_OUT": str(self.rd / kw["RUNNER_OUT"])}
        if who != kind:                 # 同じ組の 2 つ目：成績表の置き場だけ分ける（ロックは同じ所）
            env["RUNNER_OUT"] = str(self.rd / f"scoreboard_{who}.json")
        self.ps[who] = subprocess.Popen([sys.executable, str(self.rd / ("fast2.py" if kind == "fast2" else "runner.py"))], env=env)

    def kill(self, who, stale=None):
        p = self.ps.pop(who)
        p.kill()
        p.wait()
        if stale:                       # 止まって長くたった
            os.utime(self.rd / stale, (time.time() - 999,) * 2)

    def log(self, u):
        f = self.tmp / "bots" / u / "log.txt"
        return [(k, w, int(p), float(t), int(n)) for k, w, p, t, n in (x.split() for x in f.read_text().splitlines())] if f.exists() else []

    def now_run_by(self, want, sec=30):
        assert all(p.poll() is None for p in self.ps.values()), "runner が落ちている"
        """この時点から後の回が、want（単位 → 誰）だけになるまで待ち、そのあと 1 秒、変わらないことを見る。"""
        end, last = time.time() + sec, None
        while time.time() < end:
            t = time.time()
            time.sleep(1.2)
            last = {u: {w for k, w, _, s, _ in self.log(u) if k == "s" and s > t} for u in want}
            if all(last[u] == {who} for u, who in want.items()):
                return True
        raise AssertionError((want, last))

    def check(self):
        """全部の記録：回が重ならない・番号が続く（途中で殺された回だけは、状態を書く前なので同じ番号をやり直す）。"""
        for u in [p.name for p in (self.tmp / "bots").iterdir()]:
            open_, prev = None, 0
            for k, w, p, t, n in self.log(u):
                if k == "s":
                    assert open_ is None or open_[1] in self.dead, (u, "重なり", open_, (w, p, t, n))
                    assert n in (prev + 1, prev), (u, "状態が続いていない", prev, n)
                    open_, prev = (w, p, n), n
                else:
                    assert open_ == (w, p, n), (u, "重なり", open_, (w, p, t, n))
                    open_ = None
            assert prev, u + " が 1 回も動いていない"

    dead = frozenset()

    def close(self):
        for p in self.ps.values():
            p.kill()
            p.wait()
        self.srv.shutdown()


@pytest.fixture
def world(tmp_path):
    w = World(tmp_path)
    yield w
    w.close()


def _pid(w, who):
    p = w.ps[who].pid
    w.dead = w.dead | {q for k, a, q, _, _ in w.log("fb_a") + w.log("fb_b") + w.log("fb_multi") + w.log("fb_newchain") if a == who} | {p}


G1 = {"fb_b": "fast", "fb_multi": "fast", "fb_newchain": "fast"}


def test_rollout_crash_and_restart_order(world):
    w = world
    w.start("ds")
    w.now_run_by({u: "ds" for u in LIVE})                         # 専用の runner が無い間
    w.start("fast")
    w.now_run_by({**G1, "fb_a": "fast"})                          # 組 2 がまだ入っていない：組 1 が全部（動かない単位は無い）
    w.start("fast2")
    w.now_run_by({**G1, "fb_a": "fast2"})                         # 分かれる。複数チェーン・知らないチェーンは組 1
    _pid(w, "fast2")
    w.kill("fast2", stale="scoreboard_fast2.json")
    w.now_run_by({**G1, "fb_a": "fast"})                          # 組 2 が止まった：組 1 が引き取る
    w.start("fast2")
    w.now_run_by({**G1, "fb_a": "fast2"})
    _pid(w, "fast")
    w.kill("fast", stale="scoreboard_fast.json")
    w.now_run_by({**{u: "ds" for u in G1}, "fb_a": "fast2"})      # 組 1 が止まった：いつもの runner
    w.start("fast")
    w.now_run_by({**G1, "fb_a": "fast2"})
    for who in ("fast2", "ds", "fast"):                           # 順番を変えた再起動（成績表は新しいまま）
        _pid(w, who)
        w.kill(who)
    for who in ("fast2", "fast", "ds"):
        w.start(who)
    w.now_run_by({**G1, "fb_a": "fast2"})
    w.check()
    st = json.loads((w.tmp / "bots" / "fb_a" / "state.json").read_text())
    assert st["episodes"] == list(range(1, st["n"] + 1))          # 状態は 1 件も抜けていない


def test_new_unit_moved_chains_broken_split_and_back_to_one(world):
    w = world
    for who in ("ds", "fast", "fast2"):
        w.start(who)
    w.now_run_by({**G1, "fb_a": "fast2"})
    w.unit("fb_late")                                             # 新しい単位：paper で動いてから本番に入る
    assert _wait(lambda: w.log("fb_late"))
    w.deployed({**LIVE, "fb_late": ["avalanche"]})
    w.now_run_by({**G1, "fb_a": "fast2", "fb_late": "fast2"})
    w.split(["base"])                                             # 割り当てが変わる
    w.now_run_by({"fb_a": "fast", "fb_late": "fast", "fb_b": "fast2", "fb_multi": "fast", "fb_newchain": "fast"})
    w.split([], raw="{こわれた")                                    # 読めない：前のまま
    w.now_run_by({"fb_a": "fast", "fb_b": "fast2", "fb_multi": "fast", "fb_newchain": "fast"})
    w.start("twin", kind="fast2")                                 # 同じ組がもう 1 つ動いても、ロックで二重にならない
    w.start("twin1", kind="fast")
    time.sleep(4)
    w.kill("twin")
    w.kill("twin1")
    w.dead = w.dead | {p for u in (*LIVE, "fb_late") for _, a, p, _, _ in w.log(u) if a.startswith("twin")}
    w.split(["base"], groups=1)                                   # 1 つに戻す
    w.now_run_by({u: "fast" for u in (*LIVE, "fb_late")})
    assert w.ps["fast2"].poll() is None
    # 累計：表の回数は、記録の回数と同じ（手放すときに渡しているので減らない）。最後の書き出しの分だけ遅れる
    assert _wait(lambda: abs(json.loads((w.rd / "scoreboard_ds.json").read_text())["board"]["fb_b"]["runs"] - len([1 for x in w.log("fb_b") if x[0] == "e"])) <= 8)
    (w.rd / "fast_split.json").unlink()                           # コミットごと戻した：組 2 は自分で終わる
    assert _wait(lambda: w.ps["fast2"].poll() is not None)
    w.ps.pop("fast2")
    w.now_run_by({u: "fast" for u in (*LIVE, "fb_late")})
    w.check()


def _wait(fn, sec=25):
    end = time.time() + sec
    while time.time() < end:
        try:
            if fn():
                return True
        except (OSError, ValueError, KeyError):
            pass
        time.sleep(0.1)
    return False


def test_every_unit_has_exactly_one_group():
    m = _mod()
    sp = m.read_split(ROOT / "runner" / "fast_split.json")
    assert isinstance(sp, frozenset) and sp
    for chains, two in ((["avalanche"], True), (["base"], False), (["avalanche", "base"], False), (["avalanche", "optimism"], True), ([], False), (None, False), (["new"], False)):
        assert m.in_group2(chains, sp) is two
    assert m.in_group2(["base"], sp, "fb_auction_folio_base") and not m.in_group2(["base"], sp, "fb_liq_moonwell_early_base")      # 名前で組 2 に移した単位
    assert not m.in_group2([], sp, "fb_auction_folio_base") and not m.in_group2(["avalanche"], None) and not m.in_group2(["avalanche"], "gone")
    assert "polygon" not in sp                                    # 本番 bot の follow は組 1 の成績表（scoreboard_fast.json）から Polygon の見張りを読む


def test_split_file_that_cannot_be_read(tmp_path):
    m, f = _mod(), tmp_path / "s.json"
    assert m.read_split(f) == "gone"
    for bad in ("{", "[]", '{"groups": 3, "chains2": []}', '{"groups": 2}', '{"groups": 2, "chains2": [1]}', '{"groups": 2, "chains2": [], "units2": "a"}'):
        f.write_text(bad)
        assert m.read_split(f) is None
    f.write_text('{"groups": 1, "chains2": ["avalanche"], "units2": ["a"]}')
    assert m.read_split(f) == frozenset()


def test_second_group_waits_while_a_runner_without_locks_is_alive(tmp_path):
    m, f, now = _mod(), tmp_path / "b.json", time.time()
    assert not m.runs_without_locks(f, now)                       # 無い
    f.write_text('{"serving": ["a"]}')
    assert m.runs_without_locks(f, now)                           # 古い版が動いている
    f.write_text("{")
    assert m.runs_without_locks(f, now)                           # 読めない：動いているとみなす
    assert not m.runs_without_locks(f, now + m.FAST_ALIVE_SEC + 5)
    f.write_text('{"locks": 1}')
    assert not m.runs_without_locks(f, now)


def test_lock_that_cannot_be_made_means_not_running(tmp_path, monkeypatch):
    if sys.platform == "win32":
        monkeypatch.setitem(sys.modules, "fcntl", None)           # tests/conftest.py の「何もしない代わり」を使わず、本物のロック（msvcrt）で確かめる
    m = _mod()
    (tmp_path / "file").write_text("x")
    o = m.Own(tmp_path / "file" / "own")
    assert not o.take("u") and o.error and not o.held
    a, b = m.Own(tmp_path / "own"), m.Own(tmp_path / "own")
    assert a.take("u") and a.take("u") and not b.take("u", now=100.0) and not b.take("u", now=100.1)
    a.drop("u", {"runs": 7})
    assert b.take("u", now=101.0) and b.left("u") == {"runs": 7} and b.left("v") is None


def test_alerts_are_counted_over_both_groups():
    m = _mod()
    a, b, now = m.Pace(), m.Pace(), 1_000_000.0
    b.px[("native_usd", "x")] = [(now - 60, 100.0)]
    a.px[("native_usd", "y")] = [(now - 60, 100.0)]
    a.px[("native_usd", "z")] = [(now - 60, 100.0)]
    b.note("x", ["avalanche"], {"native_usd": 101.5}, now)
    a.note("y", ["base"], {"native_usd": 101.5}, now)
    a.note("z", ["arbitrum"], {"native_usd": 101.5}, now)
    assert not a.crash(now) and not b.crash(now)
    a.learn(b.share(), now)
    b.learn(a.share(), now)
    assert a.crash(now) and b.crash(now)                          # 3 チェーンで 1% 以上
    end = a.crash_until
    for i in range(20):
        a.learn(b.share(), now + 10)
        b.learn(a.share(), now + 10)
    assert a.crash_until <= max(end, now + 10 + m.ALERT_SEC) and not a.crash(now + 2 * m.ALERT_SEC + 20)
    for bad in ({}, {"moved": 3}, {"chain_alert": {"base": 1}}, []):
        a.learn(bad, now)


def test_entry_and_deploy_files():
    e = {k: v for k, v in os.environ.items() if not k.startswith("RUNNER_")}
    assert subprocess.run([sys.executable, str(ROOT / "runner" / "fast2.py")], env=e, capture_output=True, timeout=30).returncode
    s = (ROOT / "deploy" / "qd-sync.sh").read_text(encoding="utf-8")
    assert "restarted qd-runner-fast2" in s and "deploy/qd-runner-fast2.service deploy/" in s and "runner_fast2.json" in s
    assert "qd-runner-fast2.service|qd-runner-fast.service) w=500" in s
    u = (ROOT / "deploy" / "qd-runner-fast2.service").read_text(encoding="utf-8")
    assert "User=qdbot" in u and "NoNewPrivileges=true" in u and "RUNNER_FAST_GROUP=2" in u and "runner/fast2.py" in u and "scoreboard_fast2.json" in u
