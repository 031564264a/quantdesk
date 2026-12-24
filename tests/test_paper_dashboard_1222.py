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
    """(取れた額, 取れた回数, 回数[, 見えただけの額])"""
    (m.R / "runner" / "scoreboard_ds.json").write_text(json.dumps({"board": {
        u: {"runs": r, "last_ok": T0, "totals": {"est_net_usd": seen[0] if seen else e, "positive_verified": pv, "opportunities": 5,
                                                           **({"est_net_kept_usd": e, "kept_verified": pv} if pv and not seen else {})}, "latest": {"race_cum": {"won_race": 1, "lost_race": 2}}}
        for u, (e, pv, r, *seen) in units.items()}}))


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


def test_sim_positive_is_counted_even_if_taken_later(ln):
    """12-24 オーナー指示「試算でプラスになった時点で ok にして」：後のブロックで消えた分も数える（12-23 の数え方は取り消し）。
    P59 より前の誤った分（fb_morpho_hold_arb の 8 回）は引いたまま。"""
    board(ln, fb_peg=(0, 41, 10, 5.89), fb_morpho_hold_arb=(0, 8, 10, 6.5245), fb_a=(0.5, 1, 10))
    p = ln.paper_view(None, {}, T0)
    assert p["total"] == {"profit_usd": pytest.approx(6.39), "loss_usd": 0.0, "count": 42} and p["calc_only"] == 0 and p["basis"] == "sim"
    u = {x["bot"]: x for x in p["units"]}
    assert (u["fb_peg"]["net_usd"], u["fb_peg"]["seen_usd"]) == (5.89, None) and u["fb_morpho_hold_arb"]["net_usd"] is None


def test_changing_the_way_of_counting_is_not_a_loss(ln):
    board(ln, fb_a=(0.5, 1, 10))
    old = {"day": "2026-12-22", "last": {"fb_a": [5.89, 9]}, "today": {"profit_usd": 3.0, "loss_usd": 0.0, "since": "x"}, "events": [{"bot": "fb_a"}]}
    p = ln.paper_view({**old, "day": ln.time.strftime("%Y-%m-%d", ln.time.gmtime(T0))}, {}, T0)
    assert p["today"]["loss_usd"] == p["today"]["profit_usd"] == 0.0 and p["events"] == [] and p["basis"] == ln.PAPER_BASIS


def test_page_has_paper_part_below_live():
    h = (ROOT / "index.html").read_text(encoding="utf-8")
    assert h == (ROOT / "docs/index.html").read_text(encoding="utf-8")
    assert h.index("quantdesk 本番ダッシュボード</h1>") < h.index("quantdesk paper ダッシュボード</h1>")


def test_unit_in_both_boards_is_listed_once(ln):
    """12-24：2 つの成績表の両方にいる単位が、見えただけ（kept 0）のとき表に 2 回出ていた。"""
    board(ln, fb_a=(0.0, 3, 10, 0.24))
    (ln.R / "runner" / "scoreboard.json").write_text((ln.R / "runner" / "scoreboard_ds.json").read_text())
    p = ln.paper_view(None, {}, T0)
    assert [u["bot"] for u in p["units"]] == ["fb_a"] and p["units"][0]["net_usd"] == 0.24 and p["stopped"] == 0
    assert p["total"]["profit_usd"] == 0.24 and p["total"]["count"] == 3            # 合計にも 1 回だけ
