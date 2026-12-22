"""12-22 オーナー指示：本番ダッシュボードの下に paper のダッシュボード。ネットに出ない。"""
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
T0 = 1797944400.0


@pytest.fixture
def ln(tmp_path):
    s = importlib.util.spec_from_file_location("live_now_paper", ROOT / "tools/live_now.py")
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    m.R = tmp_path
    (tmp_path / "runner").mkdir()
    (tmp_path / "bots" / "fb_a").mkdir(parents=True)
    (tmp_path / "bots" / "fb_a" / "manifest.yaml").write_text("name: fb_a\nauthor: opus\nchain: celo\n", encoding="utf-8")
    (tmp_path / "runner" / "scoreboard.json").write_text(json.dumps({"board": {"u_old": {"runs": 1, "last_ok": 0, "totals": {}}}}))
    return m


def board(m, **units):
    (m.R / "runner" / "scoreboard_ds.json").write_text(json.dumps({"board": {
        u: {"runs": r, "last_ok": T0, "totals": {"est_net_usd": e, "positive_verified": pv, "opportunities": 5}, "latest": {"race_cum": {"won_race": 1, "lost_race": 2}}}
        for u, (e, pv, r) in units.items()}}))


def test_only_verified_profit_is_counted(ln):
    board(ln, fb_a=(6.5, 8, 10), ds_model=(26018.5, None, 10))
    p = ln.paper_view(None, {"fb_a": {}}, T0)
    assert p["total"] == {"profit_usd": 6.5, "loss_usd": 0.0, "count": 8} and p["calc_only"] == 1 and p["events"] == [] and p["stopped"] == 1
    a, d = p["units"]
    assert (a["bot"], a["chain"], a["author"], a["live"], a["net_usd"], a["won"], a["lost"]) == ("fb_a", "celo", "opus", True, 6.5, 1, 2)
    assert d["net_usd"] is None and d["calc_usd"] == 26018.5


def test_today_and_events_follow_the_differences(ln):
    board(ln, fb_a=(1.0, 1, 10))
    p = ln.paper_view(None, {}, T0)
    board(ln, fb_a=(1.4, 2, 11), fb_new=(0.2, 1, 3))
    p = ln.paper_view(p, {}, T0 + 60)
    assert p["today"]["profit_usd"] == pytest.approx(0.6) and [e["bot"] for e in p["events"]] == ["fb_a", "fb_new"]
    board(ln, fb_a=(1.1, 2, 12), fb_new=(0.2, 1, 4))
    p = ln.paper_view(p, {}, T0 + 120)
    assert p["today"]["loss_usd"] == pytest.approx(0.3)
    board(ln, fb_a=(0.0, 1, 1), fb_new=(0.2, 1, 5))                      # 成績の作り直しは損失にしない
    p = ln.paper_view(p, {}, T0 + 180)
    assert p["today"]["loss_usd"] == pytest.approx(0.3) and len(p["events"]) == 3
    good = (ln.R / "runner" / "scoreboard_ds.json").read_text()
    (ln.R / "runner" / "scoreboard_ds.json").write_text("{")             # 読めない回は前の値のまま
    assert ln.paper_view(p, {}, T0 + 240) == p
    (ln.R / "runner" / "scoreboard_ds.json").write_text(good)
    assert ln.paper_view(p, {}, T0 + 86400)["today"]["profit_usd"] == 0.0


def test_old_unsellable_marks_are_not_profit(ln):
    board(ln, fb_morpho_hold_arb=(6.5245, 8, 10), fb_morpho_hold_base=(4.0789, 10, 10))
    p = ln.paper_view(None, {}, T0)
    assert p["total"]["profit_usd"] == pytest.approx(0.2) and p["total"]["count"] == 1 and p["calc_only"] == 0


def test_page_has_paper_part_below_live():
    h = (ROOT / "index.html").read_text(encoding="utf-8")
    assert h == (ROOT / "docs/index.html").read_text(encoding="utf-8")
    assert h.index("quantdesk 本番ダッシュボード</h1>") < h.index("quantdesk paper ダッシュボード</h1>")
