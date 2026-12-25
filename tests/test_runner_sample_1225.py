"""runner の計測（P227）：1 コアを何に使っているか（cpu_sample）と、状態の読み書きの重さ（state_kb・state_ms）。"""
import importlib.util
import json
import pathlib
import threading
import time

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("runner_sample", ROOT / "runner" / "runner.py")
r = importlib.util.module_from_spec(spec)
spec.loader.exec_module(r)


def test_busy_thread_is_counted_and_waiting_thread_is_not():
    stop, ev = threading.Event(), threading.Event()

    def spin_here():
        while not stop.is_set():
            pass
    ts = [threading.Thread(target=spin_here, daemon=True), threading.Thread(target=ev.wait, daemon=True)]
    [t.start() for t in ts]
    acc = {}
    try:
        for _ in range(20):
            r.sample_once(acc, threading.get_ident())
            time.sleep(0.005)
    finally:
        stop.set()
        ev.set()
    s = r.sample_stats(acc)
    assert s["samples"] == 20 and any("spin_here" in k for k, _ in s["top"])
    assert not any(k.startswith("threading.py:wait") for k, _ in s["top"])
    json.dumps(s)


def test_empty_stats():
    assert r.sample_stats({}) == {"samples": 0, "hz": r.SAMPLE_HZ, "busy_avg": None, "top": []}


def test_board_has_state_size(tmp_path, monkeypatch):
    """main を本物のまま回して、成績表に state_kb・state_ms が出る。"""
    d = tmp_path / "bots" / "fb_x"
    d.mkdir(parents=True)
    (d / "unit.py").write_text("INTERVAL_SEC = 30\nENABLED = True\ndef step(state):\n    state['a'] = 'x' * 5000\n    return {'errors': 0}\n")
    out = tmp_path / "board.json"
    for k, v in {"BOTS": tmp_path / "bots", "OUT": out, "ONLY": (), "SKIP": (), "SCAN_SEC": 0.2, "DEPLOYED": tmp_path / "none.json", "SAMPLE_HZ": 0}.items():
        monkeypatch.setattr(r, k, v)

    class Stop(Exception):
        pass
    real, t0 = time.sleep, time.time()

    def sleep(s):
        real(min(s, 0.05))
        if threading.current_thread() is main_thread:
            b = json.loads(out.read_text())["board"].get("fb_x", {}) if out.exists() else {}
            if "state_kb" in b:
                raise Stop
            assert time.time() - t0 < 20
    main_thread = threading.current_thread()
    monkeypatch.setattr(r.time, "sleep", sleep)
    with pytest.raises(Stop):
        r.main()
    b = json.loads(out.read_text())["board"]["fb_x"]
    assert 4.5 < b["state_kb"] < 6 and b["state_ms"] >= 0 and b["runs"] == 1
