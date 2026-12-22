"""12-23 meta（P142）：u_earner_follow が、取引の増えない同じ相手を毎回選び続けない。"""
import importlib.util
import json
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def uf(tmp_path, monkeypatch):
    sp = importlib.util.spec_from_file_location("u_earner_follow_1223", ROOT / "bots" / "u_earner_follow" / "unit.py")
    m = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m)
    monkeypatch.setattr(m, "ROOT", tmp_path)
    monkeypatch.setattr(m, "HERE", tmp_path)
    ed = tmp_path / "notes" / "earners"
    ed.mkdir(parents=True)
    names = []
    for i in range(30):
        a = "0x%040x" % (i + 1)
        n = f"base-{i:02d}.md"
        names.append(n)
        (ed / n).write_text(f"# base {a}\n\n- 推定利益 {1000 - i} ドル\n- 証拠の取引：0x{i + 1:064x}\n", encoding="utf-8")
    (tmp_path / "runner").mkdir()
    (tmp_path / "runner" / "scoreboard.json").write_text(json.dumps({"board": {"u_earner_verify": {"latest": {
        "cumulative": {"verdicts": {n: "plausible" for n in names}, "plausible": names, "plausible_evented": ["base-29.md"]}}}}}), encoding="utf-8")
    return m


def test_empty_targets_rotate(uf, monkeypatch):
    tried = []
    monkeypatch.setattr(uf, "rpc", lambda chain, m, p, timeout=30: "0x100000")
    monkeypatch.setattr(uf, "get_logs", lambda *a, **k: [])
    monkeypatch.setattr(uf, "analyze", lambda chain, tx, w, pc: (_ for _ in ()).throw(RuntimeError("not found")))
    state = {}
    for _ in range(3):
        before = {n for n, d in state.get("data", {}).items() if d.get("empty_at")}
        uf.step(state)
        tried.append({n for n, d in state["data"].items() if d.get("empty_at")} - before)
    assert [len(t) for t in tried] == [12, 12, 6]      # 直す前は、毎回同じ 12 人


def test_evented_first_and_rested_come_back(uf):
    assert uf.targets({})[0]["note"] == "base-29.md"   # イベントで裏付けのある相手を先に
    now = time.time()
    d = {"base-00.md": {"rows": [], "empty_at": now}}
    assert uf.targets(d)[-1]["note"] == "base-00.md"
    d["base-00.md"]["empty_at"] = now - uf.REST_EMPTY_SEC - 1
    assert uf.targets(d)[1]["note"] == "base-00.md"


def test_new_rows_keep_the_target_in_front(uf, monkeypatch):
    monkeypatch.setattr(uf, "rpc", lambda chain, m, p, timeout=30: "0x100000")
    monkeypatch.setattr(uf, "get_logs", lambda *a, **k: [])
    monkeypatch.setattr(uf, "analyze", lambda chain, tx, w, pc: {"tx": tx, "net_usd": 1.0, "gas_usd": 0.1, "status": 1, "tokens": [], "peers": [], "unpriced": 0, "sel": "0x"})
    state = {}
    assert uf.step(state)["new_rows"] == 12
    assert not any(d.get("empty_at") for d in state["data"].values())


def test_no_new_people_when_full(uf, monkeypatch):
    monkeypatch.setattr(uf, "MAX_WITH_ROWS", 1)
    d = {"base-20.md": {"rows": [{"status": 1, "net_usd": 1, "gas_usd": 0}]}}
    assert uf.targets(d)[0]["note"] == "base-20.md"
