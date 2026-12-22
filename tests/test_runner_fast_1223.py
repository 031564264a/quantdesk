"""12-23：本番の単位だけの runner（qd-runner-fast）。引き継ぎで二重に動かない・止まったら戻る・成績と累計は 1 枚に残る。"""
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

ROOT = Path(__file__).resolve().parents[1]

UNIT = '''import os, time
from pathlib import Path
INTERVAL_SEC = 30
def step(st):
    st["n"] = st.get("n", 0) + 1
    with open(Path(__file__).parent / "log.txt", "a") as f:
        f.write(f"{os.environ['WHO']} {time.time()} {st['n']}\\n")
    return {"positive": 1, "intents": [{"n": st["n"]}]}
'''


def _load(name, path):
    s = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


def _tree(tmp):
    for d in ("runner", "live", "bots/fb_live", "bots/ds_paper"):
        (tmp / d).mkdir(parents=True)
    shutil.copy(ROOT / "runner" / "runner.py", tmp / "runner" / "runner.py")
    for u in ("fb_live", "ds_paper"):
        (tmp / "bots" / u / "unit.py").write_text(UNIT)
    (tmp / "live" / "ai_deployed.json").write_text(json.dumps({"fb_live": {"base": "0x1"}}))


def _log(tmp, u):
    f = tmp / "bots" / u / "log.txt"
    return [(w, float(t), int(n)) for w, t, n in (x.split() for x in f.read_text().splitlines())] if f.exists() else []


def _until(fn, sec=25):
    end = time.time() + sec
    while time.time() < end:
        try:
            if fn():
                return True
        except (OSError, ValueError, KeyError):
            pass
        time.sleep(0.1)
    return False


def test_handover_no_double_run_and_takes_back(tmp_path):
    _tree(tmp_path)
    t0 = time.time()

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

    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    rd = tmp_path / "runner"
    env = {**os.environ, "RUNNER_HEAD_RELAY": f"http://127.0.0.1:{srv.server_port}/", "RUNNER_ONLY_PREFIX": "ds_,cx_,fb_",
           "RUNNER_SCAN_SEC": "1"}

    def start(who, **kw):
        return subprocess.Popen([sys.executable, str(rd / "runner.py")], env={**env, "WHO": who, **kw})

    ds = start("ds", RUNNER_OUT=str(rd / "scoreboard_ds.json"))
    fast = None
    try:
        assert _until(lambda: len(_log(tmp_path, "fb_live")) >= 4)                       # 専用の runner が無い間は今までどおり
        assert _until(lambda: json.loads((rd / "scoreboard_ds.json").read_text())["board"]["fb_live"]["runs"] >= 3)
        fast = start("fast", RUNNER_FAST_ONLY="1", RUNNER_OUT=str(rd / "scoreboard_fast.json"))
        assert _until(lambda: sum(w == "fast" for w, _, _ in _log(tmp_path, "fb_live")) >= 5)
        lg = _log(tmp_path, "fb_live")
        first = next(t for w, t, _ in lg if w == "fast")
        assert not [1 for w, t, _ in lg if w == "ds" and t > first]                      # 二重に動かない
        assert [n for _, _, n in lg] == list(range(1, len(lg) + 1))                      # 状態も続きから
        assert {w for w, _, _ in _log(tmp_path, "ds_paper")} == {"ds"}                   # 調査用は専用の runner では動かない
        assert _until(lambda: json.loads((rd / "scoreboard_ds.json").read_text())["board"]["fb_live"]["runs"] >= len(lg))
        b = json.loads((rd / "scoreboard_fast.json").read_text())
        assert b["serving"] == ["fb_live"] and set(b["board"]) == {"fb_live"}
        fast.kill()
        fast.wait()
        old = time.time() - 999                                                          # 専用の runner が止まって長くたった
        os.utime(rd / "scoreboard_fast.json", (old, old))
        n = len(_log(tmp_path, "fb_live"))
        (rd / "scoreboard_fast.json").write_text((rd / "scoreboard_fast.json").read_text())
        os.utime(rd / "scoreboard_fast.json", (old, old))
        assert _until(lambda: [w for w, _, _ in _log(tmp_path, "fb_live")][n:].count("ds") >= 2)   # いつもの runner に戻る
        assert json.loads((rd / "intents" / "fb_live.json").read_text())["intents"]
    finally:
        for p in (ds, fast):
            if p and p.poll() is None:
                p.kill()
                p.wait()
        srv.shutdown()


def test_elsewhere_ignores_stale_and_broken_files(tmp_path):
    m = _load("qd_runner_fast_t", ROOT / "runner" / "runner.py")
    f = tmp_path / "f.json"
    e = m.Elsewhere(f)
    now = time.time()
    assert e.refresh(now) == frozenset()                      # 無い
    m.write_board(f, {"serving": ["a"], "board": {"a": {"runs": 3}}})
    assert e.refresh(now) == {"a"}
    f.write_text("{")                                         # 書きかけ：前のものを使う
    assert e.refresh(now) == {"a"} and e.refresh(now + m.FAST_ALIVE_SEC + 60) == frozenset()
    assert m.more_runs({"runs": 5}, {"runs": 3}) == {"runs": 5} and m.more_runs(None, {"runs": 1}) == {"runs": 1}


def test_skimmer_reads_the_same_blocks_spread_out(monkeypatch):
    t = _load("tx_skim_pace_t", ROOT / "tools" / "tx_skim.py")
    clock, slept = {"t": 1_800_000_000.0}, []

    def read(chain, b, meta):
        clock["t"] += 1.0
        return int(clock["t"]), []

    def nap(s):
        slept.append(s)
        clock["t"] += s

    monkeypatch.setattr(t.time, "time", lambda: clock["t"])
    monkeypatch.setattr(t.time, "sleep", nap)
    monkeypatch.setattr(t, "rpc", lambda *a, **k: hex(1002))
    monkeypatch.setattr(t, "read_block", read)
    r = t.scan_chain("base", {"base": 900}, {}, clock["t"] + t.STEP_BUDGET_SEC, {})
    assert len(r["blocks"]) in (50, 51) and r["cur"] == 900 + len(r["blocks"])         # 休みなしで 50 秒読むのと同じ数
    assert t.STEP_BUDGET_SEC / (1 + t.PACE) == 50 and t.STEP_BUDGET_SEC < t.CYCLE_SEC and max(slept) <= 2.0


def test_sync_installs_and_prioritises_the_fast_runner():
    s = (ROOT / "deploy" / "qd-sync.sh").read_text(encoding="utf-8")
    assert s.index("qd-runner-fast.service) w=500") < s.index("qd-runner*|")
    assert "deploy/qd-runner-fast.service" in s and "restarted qd-runner-fast" in s
    u = (ROOT / "deploy" / "qd-runner-fast.service").read_text(encoding="utf-8")
    assert "User=qdbot" in u and "NoNewPrivileges=true" in u and "RUNNER_FAST_ONLY=1" in u
