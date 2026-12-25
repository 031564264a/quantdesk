"""12-23 meta（P166）：流し見の書き出し。24 時間の数え方・総数の使い回し・中継の再起動を待つこと。"""
import sys
from pathlib import Path

import pytest
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import tx_skim as T  # noqa: E402

DAY = 86400


@pytest.fixture
def con(tmp_path, monkeypatch):
    monkeypatch.setattr(T, "DB", tmp_path / "s.db")
    monkeypatch.setattr(T, "EXPORT", tmp_path / "e.json")
    c = T.db()
    yield c
    c.close()


def test_24h_does_not_jump_at_utc_midnight(con):
    d = 20000
    con.executemany("INSERT INTO chain_day VALUES(?,?,?,?,?)", [("base", d - 1, 10, 900, 0), ("base", d, 10, 1000, 0), ("base", d + 1, 0, 0, 0)])
    before = T.export(con, (d + 1) * DAY - 1)          # 日付が変わる 1 秒前：今日 1000 ＋ 昨日のほぼ 0
    after = T.export(con, (d + 1) * DAY)               # 変わった直後：今日 0 ＋ 昨日 1000 の全部
    assert before["txs_24h"] == after["txs_24h"] == 1000
    assert before["by_chain"][0]["txs_24h"] == after["by_chain"][0]["txs_24h"] == 1000
    assert T.export(con, d * DAY + DAY // 4)["txs_24h"] == 1000 + 675


def test_counts_reused_until_due(con):
    now, st = 20000 * DAY, {}
    con.execute("INSERT INTO token VALUES('base','0x1',1,1)")
    assert T.export(con, now, {}, st)["tokens"] == 1
    con.execute("INSERT INTO token VALUES('base','0x2',1,1)")
    assert T.export(con, now + 600, {}, st)["tokens"] == 1
    assert T.export(con, now + T.COUNTS_SEC + 1, {}, st)["tokens"] == 2


def test_earner_top_contract_and_tx_count(con):
    d = 20000
    con.executemany("INSERT INTO profit VALUES(?,?,?,?,?,?,?,?)",
                    [("base", f"0x{i}", d * DAY + i, "0xa", "0xc1" if i < 3 else "0xc2", "0x", 1.0, 0.1) for i in range(4)])
    con.executemany("INSERT INTO actor_day VALUES(?,?,?,?,?,?)", [("base", d, "0xa", 5, 4, 4.0), ("base", d - 1, "0xa", 3, 0, 0.0), ("base", d - 9, "0xa", 50, 0, 0.0)])
    e = T.export(con, d * DAY + 100)["earners"][0]
    assert (e["contract"], e["count_7d"], e["txs_7d"], e["hit_rate"]) == ("0xc1", 4, 8, 0.5)


def test_rpc_waits_for_relay_restart(monkeypatch):
    calls, slept = [], []

    class R:
        def json(self):
            return {"result": "0x1"}

    def post(*a, **k):
        calls.append(1)
        if len(calls) < 5:
            raise requests.exceptions.ConnectionError("refused")
        return R()
    monkeypatch.setattr(T.requests, "post", post)
    monkeypatch.setattr(T.time, "sleep", slept.append)
    assert T.rpc("base", "eth_blockNumber", []) == "0x1" and sum(slept) > 10
    calls.clear()
    monkeypatch.setattr(T.requests, "post", lambda *a, **k: (_ for _ in ()).throw(requests.exceptions.ConnectionError("down")))
    with pytest.raises(requests.exceptions.ConnectionError):
        T.rpc("base", "eth_blockNumber", [])


def test_long_export_does_not_eat_the_reading_time():
    """12-23 11:24：書き出し 1,236 秒・読む＋保存 227 秒。前は毎周書き出していた。"""
    assert T.export_due({}, 1e9)
    assert not T.export_due({"export_at": 1000, "export_sec": 5}, 1500) and T.export_due({"export_at": 1000, "export_sec": 5}, 1601)
    slow = {"export_at": 1000, "export_sec": 1236}
    assert not T.export_due(slow, 1000 + 3500) and T.export_due(slow, 1000 + 3601)      # 最長 1 時間
    assert not T.export_due({"export_at": 1000, "export_sec": 400}, 1000 + 1100)


def _simulate(due, export_sec, hours=24):
    t, st, read = 0.0, {}, 0
    while t < hours * 3600:
        t0 = t
        t += 227
        read += 1
        if due(st, t0 + 1e6):
            t += export_sec
            st = {"export_at": t + 1e6, "export_sec": export_sec}
        t = max(t + 1, t0 + T.CYCLE_SEC)
    return read


def test_reading_rounds_per_day():
    old = _simulate(lambda s, t: True, 1236)
    new = _simulate(T.export_due, 1236)
    assert old < 62 and new > 4 * old, (old, new)


def test_tx_count_of_each_earner_uses_the_whole_index(con):
    """12-25（P231）：日の範囲で引くと actor が索引に使われず、1 人ごとにチェーンの全員を読んでいた。"""
    seen = []
    con.execute("INSERT INTO profit VALUES('base','0x1',?,'0xa','0xc1','0x',1.0,0.1)", (20000 * DAY,))
    con.set_trace_callback(seen.append)
    T.export(con, 20000 * DAY + 100)
    con.set_trace_callback(None)
    q = [s for s in seen if "SUM(n) FROM actor_day" in s]
    assert len(q) == 1
    plan = con.execute("EXPLAIN QUERY PLAN " + q[0]).fetchall()[0][3]
    assert "actor=?" in plan and "day=?" in plan
