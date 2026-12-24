"""12-23 meta（P141）：調査の依頼の答え役。ログは同時に 3 本まで・混雑の失敗は出し直す・途中から続ける・大きな依頼が後ろを止めない。"""
import importlib.util
import json
import threading
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
B = "0x" + "22" * 20
NOCAP = {"error": {"code": -32005, "message": "no capacity for lane research"}}


@pytest.fixture
def rr(monkeypatch):
    sp = importlib.util.spec_from_file_location("rpc_requests_1223", ROOT / "tools" / "rpc_requests.py")
    m = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m)
    monkeypatch.setattr(m, "RETRY_WAITS", (0, 0), raising=False)
    return m


def logs(n):
    return [{"method": "eth_getLogs", "params": [{"address": B, "fromBlock": hex(i), "toBlock": hex(i)}]} for i in range(1, n + 1)]


def write(root, rid, calls):
    d = root / "requests" / "rpc"
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{rid}.json").write_text(json.dumps({"id": rid, "chain": "ethereum", "calls": calls}), encoding="utf-8")


def ans(root, rid):
    return json.loads((root / "data" / "rpc_answers" / f"{rid}.json").read_text(encoding="utf-8"))


def test_logs_are_read_three_at_a_time(tmp_path, rr):
    now, peak, lock = [0], [0], threading.Lock()

    def post(url, body):
        with lock:
            now[0] += 1
            peak[0] = max(peak[0], now[0])
        time.sleep(0.02)
        with lock:
            now[0] -= 1
        return {"result": []}
    write(tmp_path, "a", logs(20))
    rr.step(tmp_path, post=post)
    assert peak[0] <= 3


def test_busy_is_retried_in_the_same_run(tmp_path, rr):
    seen = {}

    def post(url, body):
        k = body["params"][0]["fromBlock"]
        seen[k] = seen.get(k, 0) + 1
        return NOCAP if seen[k] == 1 else {"result": [k]}
    write(tmp_path, "a", logs(4))
    idx = rr.step(tmp_path, post=post)
    assert idx["answered_this_run"] == ["a"]
    assert [c["result"] for c in ans(tmp_path, "a")["calls"]] == [["0x1"], ["0x2"], ["0x3"], ["0x4"]]


def test_unfinished_request_resumes_and_does_not_block_others(tmp_path, rr):
    log, slow = [], [True]

    def post(url, body):
        k = body["params"][0]["fromBlock"]
        log.append(k)
        return NOCAP if slow[0] and k == "0x2" else {"result": [k]}
    write(tmp_path, "small", logs(2))
    write(tmp_path, "z-big", [{"method": "eth_getLogs", "params": [{"address": B, "fromBlock": hex(i), "toBlock": hex(i)}]} for i in (7, 8, 9)])
    idx = rr.step(tmp_path, post=post)
    assert idx["pending"] == ["small"] and idx["answered_this_run"] == ["z-big"]   # 後ろの依頼は進む
    slow[0] = False
    log.clear()
    idx = rr.step(tmp_path, post=post)
    assert idx["answered_this_run"] == ["small"] and log == ["0x2"]                 # 読めなかった 1 件だけ読む
    assert "busy" not in ans(tmp_path, "small")


def test_gives_up_when_no_progress(tmp_path, rr):
    write(tmp_path, "a", logs(2))
    done = [rr.step(tmp_path, post=lambda u, b: NOCAP)["answered_this_run"] for _ in range(4)]
    assert done == [[], [], [], ["a"]]          # 1 回目 ＋ 進まない 3 回で済みにする
    assert ans(tmp_path, "a")["busy"] == 2


def test_time_limit_per_request(tmp_path, rr, monkeypatch):
    monkeypatch.setattr(rr, "PER_REQUEST_SEC", 2.0)      # 12-25：0.2 秒では、PC が混むと速い方の依頼も時間切れになった（遅さと上限を同じ比で 10 倍に）

    def post(url, body):
        if body["params"][0]["fromBlock"] != "0x63":
            time.sleep(0.5)
        return {"result": []}
    write(tmp_path, "a-big", logs(60))
    write(tmp_path, "b-bigger", [logs(99)[98]] * 61)
    idx = rr.step(tmp_path, post=post)
    assert "b-bigger" in idx["answered_this_run"] and idx["pending"] == ["a-big"]
    left = ans(tmp_path, "a-big")["incomplete"]
    rr.step(tmp_path, post=post)
    assert ans(tmp_path, "a-big").get("incomplete", 0) < left
