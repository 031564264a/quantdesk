import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load():
    s = importlib.util.spec_from_file_location("ds_builder", ROOT / "agents_ds" / "builder.py")
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


def test_disabled_family_is_blocked():
    m = load()
    assert m.blocked_by_disabled("ds_scout_dex_swap_linea")   # ds_scout_dex_swap_* は止めてある
    assert not m.blocked_by_disabled("ds_brand_new_thing_x")


def test_no_slot_when_too_many_active(monkeypatch):
    m = load()
    monkeypatch.setattr(m, "MAX_ACTIVE", 0)
    ok, why = m.new_slot()
    assert not ok and "上限" in why


def test_one_new_per_hour(monkeypatch, tmp_path):
    m = load()
    import json, time
    log = tmp_path / "log.jsonl"
    log.write_text("".join(json.dumps({"ts": int(time.time()) - 60, "kind": "new_scout", "result": "pushed"}) + "\n" for _ in range(m.NEW_PER_HOUR)))
    monkeypatch.setattr(m, "LOG", log)
    monkeypatch.setattr(m, "MAX_ACTIVE", 999)
    monkeypatch.setattr(m, "mem_available_mb", lambda: 999)
    ok, why = m.new_slot()
    assert not ok and "60分" in why


def test_same_unit_is_not_fixed_twice_before_it_runs(monkeypatch, tmp_path):
    m = load()
    import json, time
    log = tmp_path / "log.jsonl"
    log.write_text(json.dumps({"ts": int(time.time()), "kind": "fix_unit", "name": "ds_x", "result": "pushed"}) + "\n")
    monkeypatch.setattr(m, "LOG", log)
    monkeypatch.setattr(m, "ROOT", tmp_path)
    (tmp_path / "runner").mkdir()
    (tmp_path / "runner" / "scoreboard_ds.json").write_text(json.dumps({"board": {"ds_x": {"last_ok": int(time.time()) - 600}}}))
    assert m.fixed_recently("ds_x")
    assert not m.fixed_recently("ds_y")
