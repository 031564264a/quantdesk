"""依頼をチェーンごとに並べて読む（12-24、P191）：違うチェーンは同時、同じチェーンは 1 本ずつ、答えは 1 本ずつの時と同じ。"""
import importlib.util
import json
import threading
import time
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[1] / "tools" / "rpc_requests.py"


@pytest.fixture
def rr():
    spec = importlib.util.spec_from_file_location("rpc_requests_par", SRC)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def put(root, rid, chain, n=1):
    d = root / "requests" / "rpc"
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{rid}.json").write_text(json.dumps({"id": rid, "chain": chain, "calls": [
        {"method": "eth_getLogs", "params": [{"fromBlock": hex(i), "toBlock": hex(i)}]} for i in range(n)]}), encoding="utf-8")


def watcher(delay=0.05):
    """チェーンごとの「いま読んでいる数」と、同時に読んでいたチェーンの数の最大。"""
    lock, now, seen = threading.Lock(), {}, {"chains": 0, "ids": []}

    def post(url, body):
        chain = url.rsplit("/", 1)[1]
        with lock:
            now[chain] = now.get(chain, 0) + 1
            seen["chains"] = max(seen["chains"], sum(1 for v in now.values() if v))
            seen[chain] = max(seen.get(chain, 0), now[chain])
        time.sleep(delay)
        with lock:
            now[chain] -= 1
        return {"result": [chain]}
    return post, seen


def test_different_chains_run_together_same_chain_one_by_one(tmp_path, rr):
    for i in range(3):
        put(tmp_path, f"a{i}", "base")
    put(tmp_path, "b", "bsc")
    put(tmp_path, "c", "ethereum")
    post, seen = watcher()
    idx = rr.step(tmp_path, post=post, workers=3)
    assert sorted(idx["answered_this_run"]) == ["a0", "a1", "a2", "b", "c"] and idx["pending"] == []
    assert seen["chains"] == 3 and seen["base"] == 1          # base の 3 本は重ならない
    for rid, chain in (("a2", "base"), ("b", "bsc"), ("c", "ethereum")):
        ans = json.loads((tmp_path / "data" / "rpc_answers" / f"{rid}.json").read_text(encoding="utf-8"))
        assert ans["calls"][0]["result"] == [chain]           # 答えが混ざらない
    assert set(json.loads((tmp_path / "data" / "rpc_answers" / "state.json").read_text())["done"]) == {"a0", "a1", "a2", "b", "c"}


def test_one_worker_is_the_old_order(tmp_path, rr):
    for rid, chain, n in (("x", "base", 3), ("y", "bsc", 1), ("z", "ethereum", 2)):
        put(tmp_path, rid, chain, n)
    post, seen = watcher(0)
    assert rr.step(tmp_path, post=post, workers=1)["answered_this_run"] == ["y", "z", "x"] and seen["chains"] == 1


def test_a_slow_chain_does_not_hold_the_others(tmp_path, rr, monkeypatch):
    monkeypatch.setattr(rr, "PER_REQUEST_SEC", 1.0)
    put(tmp_path, "slow", "base", 30)
    for i in range(6):
        put(tmp_path, f"q{i}", "bsc", 40)

    def post(url, body):
        time.sleep(0.3 if url.endswith("/base") else 0.001)
        return {"result": []}
    idx = rr.step(tmp_path, post=post, workers=2)
    assert {f"q{i}" for i in range(6)} <= set(idx["answered_this_run"])
    st = json.loads((tmp_path / "data" / "rpc_answers" / "state.json").read_text())
    assert idx["pending"] == ["slow"] and "slow" in st["tried"]      # 時間切れの依頼は次の回に続きから


def test_total_calls_are_shared_and_relay_down_stops_all(tmp_path, rr):
    for i, c in enumerate(("base", "bsc", "ethereum")):
        put(tmp_path, f"r{i}", c, 5)
    b = rr.Budget(7, 60)
    calls = []
    rr.step(tmp_path, post=lambda u, x: (calls.append(u), {"result": []})[1], budget=b, workers=3)
    assert len(calls) == 7 and b.calls == 0                   # 全体の枠を 3 本で分け合う（超えない）

    def down(url, body):
        raise ConnectionRefusedError("[Errno 111] Connection refused")
    d2 = tmp_path / "two"
    for i in range(20):
        put(d2, f"s{i}", f"chain{i}")
    idx = rr.step(d2, post=down, workers=3)
    assert idx["answered_this_run"] == [] and len(idx["pending"]) == 20
    assert len(list((d2 / "data" / "rpc_answers").glob("s[0-9]*.json"))) <= 3     # つながらないと分かったら新しい依頼を始めない
