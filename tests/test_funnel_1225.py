"""tools/funnel.py：成績表 2 版の差の数え方（12-25 meta）。"""
import importlib.util
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location("funnel", Path(__file__).resolve().parents[1] / "tools" / "funnel.py")
F = importlib.util.module_from_spec(spec)
spec.loader.exec_module(F)


def unit(runs=0, won=0, lost=0, pos=0, est=0.0, **k):
    return {"runs": runs, "latest": {"race_cum": {"won_race": won, "lost_race": lost, "unknown": 0}}, "totals": {"positive": pos, "est_net_usd": est}, **k}


def test_diff_and_split():
    old = {"updated": 1000, "board": {"a": unit(100, 1, 5, 2, 1.0), "p": unit(10)}}
    new = {"updated": 1100, "board": {"a": unit(200, 1, 8, 3, 1.5, fast=1, had_intent=1, cpu_ms=100, state_ms=40), "p": unit(20, lost=2),
                                      "r": unit(5, lost=9, research=1)}}
    rs = F.rows(old, new)
    assert {r["unit"] for r in rs} == {"a", "p"}                                  # 調査専用は入れない
    live, paper = F.total([r for r in rs if r["live"]]), F.total([r for r in rs if not r["live"]])
    assert (live["won_race"], live["lost_race"], live["positive"], live["intent_ever"], live["seen_any"]) == (0, 3, 1, 1, 1)
    assert live["est"] == pytest.approx(0.5) and paper["lost_race"] == 2
    assert live["core"] == pytest.approx(0.1) and live["state_core"] == pytest.approx(0.04)      # 1 回 0.1 秒 × 100 回 ÷ 100 秒


def test_reset_is_zero_and_new_unit_has_no_cpu():
    rs = {r["unit"]: r for r in F.rows({"updated": 0, "board": {"a": unit(50, lost=9)}},
                                       {"updated": 10, "board": {"a": unit(3, lost=1), "n": unit(7, lost=2, cpu_ms=500)}})}
    assert rs["a"]["lost_race"] == 0
    assert rs["n"]["new"] and rs["n"]["lost_race"] == 2 and rs["n"]["core"] == 0


def test_bad_shapes():
    new = {"updated": 1, "board": {"x": {"latest": {"race_cum": None}, "totals": None}, "y": {"latest": []}, "z": None}}
    assert F.total(F.rows({}, new))["lost_race"] == 0


def test_pick():
    log = "c 300\nb 200\na 100\n"
    assert F.pick(log, 150) == (("c", 300), ("b", 200))
    assert F.pick(log, 0) == (("c", 300), ("a", 100))
    assert F.pick("", 0) is None
