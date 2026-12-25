"""12-20 オーナー指示「全ての bot が同じブロックに届くようにして」：本番に契約がある AI の単位をブロックごとに動かし、
依頼を回の直後に送る係へ渡す。"""
import importlib.util
import json
import os
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def runner(tmp_path, monkeypatch):
    monkeypatch.setenv("RUNNER_OUT", str(tmp_path / "scoreboard.json"))
    monkeypatch.setenv("RUNNER_DEPLOYED", str(tmp_path / "ai_deployed.json"))
    sp = importlib.util.spec_from_file_location("runner_fast_1220", ROOT / "runner/runner.py")
    m = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m)
    return m


def test_deployed_units_run_on_every_new_block(tmp_path, monkeypatch):
    m = runner(tmp_path, monkeypatch)
    (tmp_path / "ai_deployed.json").write_text(json.dumps({"fb_liq_moonwell_base": {"base": "0xc470"}, "fb_x": {"arbitrum": "0x1", "base": "0x2"}}))
    assert m.fast_units() == {"fb_liq_moonwell_base": ["base"], "fb_x": ["arbitrum", "base"]}
    now = 1000.0
    assert not m.fast_due(["base"], {"base": 10}, {"base": 10}, now - 1, now)       # 同じブロック：動かさない
    assert m.fast_due(["base"], {"base": 11}, {"base": 10}, now - 1, now)           # 新しいブロック：すぐ動かす
    assert m.fast_due(["base"], {}, {}, now - 31, now)                                # ブロックが読めなくても 30 秒ごと
    assert m.fast_due(["arbitrum", "base"], {"arbitrum": 5, "base": 10}, {"arbitrum": 4, "base": 10}, now - 1, now)


def test_intents_are_written_right_after_the_step(tmp_path, monkeypatch):
    m = runner(tmp_path, monkeypatch)
    m.write_intents("fb_a", {"intents": [{"chain": "base", "data": "0x12", "why": "net 0.5"}]}, 123.0, {"base": 9})
    j = json.loads((tmp_path / "intents" / "fb_a.json").read_text())
    assert j == {"t": 123.0, "heads": {"base": 9}, "intents": [{"chain": "base", "data": "0x12", "why": "net 0.5"}]}
    m.write_intents("fb_a", {}, 124.0, {"base": 10})                                # 依頼の無い回は空にする（古い依頼を残さない）
    assert json.loads((tmp_path / "intents" / "fb_a.json").read_text())["intents"] == []


def ail(tmp_path, monkeypatch):
    sp = importlib.util.spec_from_file_location("ail_fast_1220", ROOT / "live/ai_live.py")
    m = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m)
    monkeypatch.setattr(m, "SB", [tmp_path / "scoreboard_ds.json"])
    monkeypatch.setattr(m, "INTENTS_DIR", tmp_path / "intents")
    return m


def test_sender_prefers_the_newer_intent_file(tmp_path, monkeypatch):
    m = ail(tmp_path, monkeypatch)
    (tmp_path / "scoreboard_ds.json").write_text(json.dumps({"board": {"fb_a": {"last_ok": 100, "latest": {"intents": [{"old": 1}], "head": 5}}}}))
    (tmp_path / "intents").mkdir()
    (tmp_path / "intents" / "fb_a.json").write_text(json.dumps({"t": 160.5, "heads": {"base": 77}, "intents": [{"new": 1}]}))
    v = m.board()["fb_a"]
    assert v["latest"]["intents"] == [{"new": 1}] and v["last_ok"] == 160.5 and v["intent_heads"] == {"base": 77}
    assert v["latest"]["head"] == 5                                                   # ほかの最新値は成績表のまま
    (tmp_path / "intents" / "fb_a.json").write_text(json.dumps({"t": 50, "intents": []}))   # 古いファイルは使わない
    assert m.board()["fb_a"]["latest"]["intents"] == [{"old": 1}]


def test_sender_wakes_up_when_an_intent_file_changes(tmp_path, monkeypatch):
    m = ail(tmp_path, monkeypatch)
    assert m.intents_signature() == ()
    (tmp_path / "intents").mkdir()
    f = tmp_path / "intents" / "fb_a.json"
    f.write_text("{}")
    s1 = m.intents_signature()
    os.utime(f, ns=(time.time_ns() + 10 ** 9, time.time_ns() + 10 ** 9))
    assert s1 and m.intents_signature() != s1
    src = (ROOT / "live/ai_live.py").read_text(encoding="utf-8")
    # 12-24：待ち方は Waiter（inotify が使えなければ同じ 0.05 秒の見張り）に変わった。12-26：0.05 → 0.01 秒（オーナー「0.4秒になるまで改善」）
    assert "sig != last_sig" in src and "waiter.wait(EXEC_WATCH_SEC)" in src and m.EXEC_WATCH_SEC == 0.01


@pytest.mark.parametrize("unit", ["fb_liq_moonwell_base", "fb_liq_aave2_poly_3f4a"])
def test_slow_backfill_runs_at_most_every_30_seconds(unit):
    sp = importlib.util.spec_from_file_location(f"{unit}_fast", ROOT / "bots" / unit / "unit.py")
    m = importlib.util.module_from_spec(sp)
    try:
        sp.loader.exec_module(m)
    except ImportError:
        pytest.skip("eth_abi が無い")
    st = {}
    assert m.back_due(st) and not m.back_due(st)          # 2 回目（同じ 30 秒の中）はさかのぼらない
    st["back_t"] -= m.BACK_EVERY_SEC
    assert m.back_due(st)


def test_redeem_unit_studies_earners_every_30_seconds():
    src = (ROOT / "bots/fb_redeem_base_6b29/unit.py").read_text(encoding="utf-8")
    assert "STUDY_EVERY_SEC = 30" in src and 'state["study_t"] = t0' in src
