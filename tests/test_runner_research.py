"""12-19 オーナー指示：止めた調査用の単位（DISABLED＋RESEARCH）を、成績に数えない調査専用として回す。"""
import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _runner():
    try:
        s = importlib.util.spec_from_file_location("qd_runner_research", ROOT / "runner" / "runner.py")
        m = importlib.util.module_from_spec(s)
        s.loader.exec_module(m)
        return m
    except ImportError as e:      # Windows には fcntl が無い
        pytest.skip(str(e))


def test_research_needs_both_markers_and_is_never_counted(tmp_path):
    rn = _runner()
    d = tmp_path / "ds_x"
    d.mkdir()
    assert not rn.is_research(d)
    (d / "RESEARCH").write_text("x")
    assert not rn.is_research(d)                    # DISABLED が無ければ、いつもの単位（調査専用ではない）
    (d / "DISABLED").write_text("x")
    assert rn.is_research(d) and rn.is_exploration("ds_x", d)
    res = rn.sanitize("ds_x", d, {"opportunities": 3, "positive": 2, "est_net_usd": 99.0, "candidates": ["0xabc"]})
    assert "positive" not in res and res["observed_positive"] == 2 and res["candidates"] == ["0xabc"]


def test_research_rotation_is_slow_and_spread():
    rn = _runner()
    assert rn.RESEARCH_INTERVAL_SEC >= 3600 and rn.RESEARCH_WORKERS <= 4
    offs = {rn.stagger(f"ds_scout_{i}", rn.RESEARCH_INTERVAL_SEC) for i in range(50)}
    assert len(offs) > 25 and max(offs) < rn.RESEARCH_INTERVAL_SEC


def test_marked_units_stay_disabled_and_use_the_relay():
    marked = [p.parent for p in (ROOT / "bots").glob("*/RESEARCH")]
    assert len(marked) >= 50
    for d in marked:
        assert (d / "DISABLED").exists() and d.name.startswith(("ds_", "cx_"))
        assert "127.0.0.1:8545" in (d / "unit.py").read_text(encoding="utf-8", errors="ignore")
