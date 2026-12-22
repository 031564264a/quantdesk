"""12-22 meta P132・P133：帳簿を書きかけで読んでも 0 に戻さない、別のプログラムの分を消さない、再起動の後の増分をマイナスにしない。"""
import copy
import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import pnl_watch as pw  # noqa: E402
import relay_doctor as rd  # noqa: E402

DAY = "2026-12-22"


def _ai(tmp, monkeypatch):
    s = importlib.util.spec_from_file_location("ail_safe", ROOT / "live" / "ai_live.py")
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    monkeypatch.setattr(m, "LEDGER", tmp / "led.json")
    monkeypatch.setattr(m.time, "sleep", lambda s: None)
    return m


def test_broken_ledger_stops_instead_of_zero(tmp_path, monkeypatch):
    m = _ai(tmp_path, monkeypatch)
    assert m.ledger()[1]["loss_usd"] == 0.0          # 無いときは新しく始める
    for broken in ("", '{"2026-12-22": {"loss_usd": 1.9'):
        m.LEDGER.write_text(broken)
        with pytest.raises(RuntimeError):
            m.ledger()
        assert m.LEDGER.read_text() == broken        # 空の帳簿で上書きしない


def test_broken_ledger_sends_and_deploys_nothing(tmp_path, monkeypatch):
    m = _ai(tmp_path, monkeypatch)
    monkeypatch.setattr(m, "ready", lambda r: "k")
    monkeypatch.setattr(m, "load_limits", lambda: {})
    monkeypatch.setattr(m, "REG", tmp_path / "reg.json")
    monkeypatch.setattr(m, "send_tx", lambda *a, **k: pytest.fail("送ってはいけない"))
    m.LEDGER.write_text("")
    for f in (m.execute, m.deploy):
        with pytest.raises(RuntimeError):
            f(signer_cls=lambda k: pytest.fail("署名してはいけない"))


def test_two_writers_keep_both(tmp_path, monkeypatch):
    m = _ai(tmp_path, monkeypatch)
    base = {DAY: {"loss_usd": 0.5, "sent": 1, "deploys": 0}, "_sent_hashes": ["a"], "_last_send": {"u": 1}}
    m.LEDGER.write_text(json.dumps(base))
    dep, exe = copy.deepcopy(base), copy.deepcopy(base)
    exe[DAY].update(loss_usd=0.6, sent=2, profit_usd=0.2)
    exe["_sent_hashes"].append("b")
    exe["_last_send"]["u"] = 9
    m.save_ledger(exe, base)
    dep[DAY].update(loss_usd=0.8, deploys=1)
    m.save_ledger(dep, base)
    got = json.loads(m.LEDGER.read_text())
    assert got[DAY] == {"loss_usd": 0.9, "sent": 2, "deploys": 1, "profit_usd": 0.2}
    assert got["_sent_hashes"] == ["a", "b"] and got["_last_send"] == {"u": 9}
    assert list(tmp_path.glob(".*tmp")) == []


def test_unchanged_ledger_is_not_rewritten(tmp_path, monkeypatch):
    m = _ai(tmp_path, monkeypatch)
    monkeypatch.setattr(m, "jsave_atomic", lambda *a: pytest.fail("書かなくてよい"))
    m.save_ledger({DAY: {"sent": 1}}, {DAY: {"sent": 1}})


def test_pnl_keeps_last_value_and_cancels_blip(tmp_path, monkeypatch):
    (tmp_path / "live").mkdir()
    monkeypatch.setattr(pw, "R", tmp_path)
    monkeypatch.setattr(pw, "OUT", tmp_path / "wiki" / "status" / "pnl.json")
    monkeypatch.setattr(pw.time, "sleep", lambda s: None)
    led = tmp_path / "live" / "ai_ledger.json"
    good = json.dumps({DAY: {"loss_usd": 0.93, "profit_usd": 0.1, "sent": 7, "deploys": 12}})
    led.write_text(good)
    first = pw.main(1000)
    led.write_text("")
    r = pw.main(2000)
    assert r["totals"] == first["totals"] and r["new_events"] == [] and r["unreadable"] == ["ai_live"]
    # すでに 0 と出てしまった版（12-22 21:45）の次の回：打ち消し合う 2 件を出さない
    old = json.loads(pw.OUT.read_text())
    n = len(old["events"])
    old["totals"]["ai_live"] = pw.totals({})
    old["events"].append({"bot": "ai_live", "profit_usd": -0.1, "loss_usd": -0.93, "sent": -7, "deploys": -12})
    pw.OUT.write_text(json.dumps(old))
    led.write_text(good)
    r = pw.main(3000)
    assert r["new_events"] == [] and len(r["events"]) == n and r["totals"]["ai_live"]["sent"] == 7


def test_relay_restart_with_more_calls_is_not_negative():
    prev = {"n": {"live": 100, "paper": 100}, "calls": {"live:base": 100}, "waits": {"live:base": 500}, "denied": {}, "slow": {}, "nodes": {}}
    cur = {"n": {"live": 300, "paper": 100}, "calls": {"live:base": 300}, "waits": {"live:base": 20}, "denied": {}, "slow": {}, "nodes": {}}
    assert rd.diff(cur, prev)["waits"] == {"live:base": 20}
