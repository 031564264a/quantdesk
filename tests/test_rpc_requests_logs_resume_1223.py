"""12-23 meta（P145）：途中で切れた大きなログの読み取りは、捨てずに続きから読む。進んでいる間は「済み」にしない。順番は交互。"""
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
B = "0x" + "22" * 20


@pytest.fixture
def rr():
    sp = importlib.util.spec_from_file_location("rpc_requests_1223b", ROOT / "tools" / "rpc_requests.py")
    m = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m)
    return m


def call(lo, hi):
    return {"method": "eth_getLogs", "params": [{"address": B, "fromBlock": hex(lo), "toBlock": hex(hi)}]}


def write(root, rid, calls):
    d = root / "requests" / "rpc"
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{rid}.json").write_text(json.dumps({"id": rid, "chain": "hyperevm", "calls": calls}), encoding="utf-8")


def ans(root, rid):
    return json.loads((root / "data" / "rpc_answers" / f"{rid}.json").read_text(encoding="utf-8"))


def post_log(seen):
    def post(url, body):
        f = body["params"][0]
        seen.append((int(f["fromBlock"], 16), int(f["toBlock"], 16)))
        return {"result": [f["fromBlock"]]}
    return post


def test_big_log_read_continues_until_done_without_rereading(tmp_path, rr):
    write(tmp_path, "a", [call(1, 50000)])
    seen, runs = [], []
    for _ in range(8):                      # 1 回に 2 区切りしか読めない。前は 3 回で「済み」になり、毎回 1 から読んでいた
        runs.append(rr.step(tmp_path, post=post_log(seen), budget=rr.Budget(2, 60))["answered_this_run"])
        if runs[-1]:
            break
    c = ans(tmp_path, "a")["calls"][0]
    assert "error" not in c and c["chunks"] == 10
    assert seen == [(1 + 5000 * i, 5000 * (i + 1)) for i in range(10)]      # どの区切りも 1 回だけ、抜けなし
    assert c["result"] == [hex(1 + 5000 * i) for i in range(10)]


def test_resume_keeps_the_narrow_range(rr):
    seen = []

    def rpc(m, p):
        lo, hi = int(p[0]["fromBlock"], 16), int(p[0]["toBlock"], 16)
        if hi - lo + 1 > 4000:
            return {"error": {"message": "log range 5000 needs more than 40 chunks of 100; ask for a smaller range"}}
        if len(seen) == 2:
            return {"error": "budget_exhausted"}
        seen.append((lo, hi))
        return {"result": [lo]}
    p = call(1, 12000)["params"]
    first = rr.get_logs_split(rpc, p)
    assert first["error"] == "budget_exhausted" and first["max_calls"] == rr.MAX_RELAY_SPLIT_CALLS
    got = rr.get_logs_split(lambda m, q: {"result": [int(q[0]["fromBlock"], 16)]}, p, json.loads(json.dumps(first)))
    assert got["result"] == [1, 4001, 8001] and got["chunk_blocks"] == 4000


def test_broken_or_foreign_prev_starts_over(rr):
    p = call(1, 12000)["params"]
    for prev in (None, {}, {"failed_from_block": "0x1", "chunks": 1, "chunk_blocks": 5000, "result_so_far": []},
                 {"failed_from_block": "0xffffff", "chunks": 1, "chunk_blocks": 5000, "result_so_far": []}, {"failed_from_block": "0x10"}):
        assert rr.get_logs_split(lambda m, q: {"result": [int(q[0]["fromBlock"], 16)]}, p, prev)["result"] == [1, 5001, 10001]


def test_no_progress_still_finishes(tmp_path, rr, monkeypatch):
    monkeypatch.setattr(rr, "RETRY_WAITS", (0, 0))
    write(tmp_path, "a", [call(1, 50000)])
    busy = lambda u, b: {"error": {"code": -32005, "message": "no capacity for lane research"}}  # noqa: E731
    assert [rr.step(tmp_path, post=busy)["answered_this_run"] for _ in range(4)] == [[], [], [], ["a"]]


def test_new_and_unfinished_requests_take_turns(rr):
    logs = [{"method": "eth_getLogs", "params": [{}]}]
    reqs = [{"id": x, "calls": logs} for x in ("n1", "n2", "n3", "old", "older", "fin")]
    got = [r["id"] for r in rr.in_turn(reqs, {"fin": "t"}, {"old": 20, "older": 10})]
    assert got == ["n1", "older", "n2", "old", "n3"]


def test_light_requests_go_before_log_reads(rr):         # P158
    logs, call = [{"method": "eth_getLogs", "params": [{}]}], [{"method": "eth_call", "params": []}]
    reqs = [{"id": "log", "calls": logs}, {"id": "a", "calls": call * 30}, {"id": "b", "txs": ["0x1"] * 100}, {"id": "big", "txs": ["0x1"] * 101},
            {"id": "mixed", "calls": call + logs}, {"id": "old", "calls": logs}, {"id": "retry", "calls": call}]
    got = [r["id"] for r in rr.in_turn(reqs, {}, {"old": 10, "retry": 20})]
    assert got == ["a", "b", "log", "old", "big", "retry", "mixed"]      # 一度読んで残った軽い依頼は、続きの列で順番を待つ
