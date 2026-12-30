"""見込みの票（tools/prospect.py）。12-30 オーナー指示：調査 → 作成 → 本番の進め方の直し。
新しい単位は、作る前に「自分の遅れ・上限・残高で、月にいくら取れるか」を測った票が要る。
相手が稼いでいるだけでは通らない（開いていた秒が自分の遅れより短ければ、取れる見込みは小さい）。"""
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("prospect_1230", ROOT / "tools" / "prospect.py")
P = importlib.util.module_from_spec(spec)
spec.loader.exec_module(P)

TXS = ["0x" + f"{i:064x}" for i in (1, 2, 3)]


def good(**kw):
    p = {"kind": "repeat", "chain": "avalanche", "copied_from": "notes/earners/avalanche-0x12345678.md", "measured_at": "2026-12-30",
         "decision": "build", "why": "8 秒より長く開く件が月 40 件", "window_days": 30, "events": 120, "winners": 6, "winner_net_usd": 900.0,
         "max_day_usd": 500.0, "open_sec": {"p10": 1, "p50": 14, "measured": 60}, "our_delay_sec": 8.2, "catchable_events": 40,
         "catchable_usd": 260.0, "catchable_max_day_usd": 150.0, "deploy_usd": 0.4, "evidence_txs": TXS,
         "source": {"what": "清算の上乗せ 5%", "refills": True, "now": "健全度 1.05 未満の借金 12 万ドル", "checked_at": "2026-12-30"}}
    p.update(kw)
    p.setdefault("unseen_usd", p["catchable_usd"] / 3)
    return p


REV = "開いていた秒の中央が 8 秒を超えたら"


def test_every_new_unit_has_a_ticket_that_passes():
    """名簿（12-30 より前からある 490 本）に無い単位は、票が無い・通らないと落ちる。"""
    bad = P.problems()
    assert not bad, "\n".join(f"{k}: {'；'.join(v)}" for k, v in bad.items())
    old = P.grandfathered()
    assert len(old) >= 480 and "fb_liq_moonwell_split_base" in old


def test_a_measured_ticket_passes_and_the_month_figure_leaves_out_the_best_day():
    p = good()
    assert P.check(p, has_live=True) == []
    assert abs(P.month_usd(p) - (260.0 - 150.0) / 29 * 30) < 1e-9          # いちばん多い 1 日は「毎月の見込み」に数えない


def test_winner_earnings_alone_do_not_pass():
    """相手が月 900 ドル稼いでいても、開いていた秒が自分の遅れより短く、取れる見込みが小さければ作らない。"""
    p = good(open_sec={"p10": 0, "p50": 0.4, "measured": 60}, catchable_events=3, catchable_usd=12.0, catchable_max_day_usd=4.0)
    bad = P.check(p)
    assert any("届かない" in b for b in bad)
    w = dict(p, decision="watch", why="開いていた秒の中央 0.4 秒。自分の遅れ 4.2 秒では取れない", revisit=REV)
    assert P.check(w) == []                                                 # 見張りだけなら通る


def test_a_dropped_idea_says_when_to_look_again():
    """12-31（2 つ目の監査）：やめた理由だけが残り、いつ見直すかが分からなかった。"""
    for d in ("watch", "skip"):
        for r in (None, "", " ", 30):
            assert any("revisit" in b for b in P.check(good(decision=d, revisit=r))), (d, r)
        assert P.check(good(decision=d, revisit=REV)) == []


def test_a_figure_only_from_the_days_it_was_tuned_on_does_not_pass():
    """12-31（2 つ目の監査）：作り方を決めるのに使った期間だけの額では、合わせ過ぎが見えない。"""
    for u in (None, 0, 0.0, -1, "多い", 260.1):
        assert any("unseen_usd" in b for b in P.check(good(unseen_usd=u))), u
    assert P.check(good(unseen_usd=260.0)) == [] == P.check(good(unseen_usd=0.5))
    e = good(kind="event", next_event="運営の投票の実行（2027-01-05 12:00 UTC）", unseen_usd=None)
    assert P.check(e) == []                                                 # 一度きりの出来事には、分ける期間が無い


def test_numbers_that_cannot_both_be_true_are_refused():
    assert any("半分より多く" in b for b in P.check(good(open_sec={"p10": 0, "p50": 2, "measured": 60}, catchable_events=100)))
    assert any("相手が取った件数・額より大きい" in b for b in P.check(good(catchable_usd=1200.0)))
    assert any("合計より大きい" in b for b in P.check(good(catchable_max_day_usd=400.0)))
    assert any("下限" in b for b in P.check(good(our_delay_sec=0.3)))                      # 実測の無いチェーンで「0.3 秒で入る」とは書けない
    assert P.check(good(chain="base", our_delay_sec=1.0, open_sec={"p10": 2, "p50": 14, "measured": 60})) == []
    assert any("3 件に足りない" in b for b in P.check(good(evidence_txs=TXS[:2] + ["0x12"])))
    assert any("測った件数" in b for b in P.check(good(open_sec={"p10": 1, "p50": 14, "measured": 2})))
    assert any("30 以上" in b for b in P.check(good(window_days=7)))
    assert any("30 日で戻らない" in b for b in P.check(good(deploy_usd=500.0)))


def test_a_crash_day_only_figure_is_not_a_monthly_figure():
    """月の見込みの全部が 1 日に寄っているなら、毎月の見込みは 0。急落の日を待つ単位は event として書く。"""
    p = good(catchable_usd=3000.0, catchable_max_day_usd=3000.0, winner_net_usd=9000.0, max_day_usd=9000.0)
    assert any("届かない" in b for b in P.check(p))
    e = dict(p, kind="event", next_event="値下がりの日（最後は 2026-12-05。次は分からない）", window_days=30)
    assert P.check(e) == []
    assert any("next_event" in b for b in P.check(dict(e, next_event="")))


def test_a_profit_that_was_used_up_is_not_a_monthly_figure():
    """12-30：急落の日の大口は、池に残っていた古い値段が源で、もう使い切られていた。源がいまも残っているかを票に書く。"""
    gone = {"what": "凍結した預かり証の池の値段が市場の 2.7 倍", "refills": False, "now": "いまは 0.84 倍", "checked_at": "2026-12-30"}
    assert any("一度きり" in b for b in P.check(good(source=gone)))
    assert P.check(good(kind="event", next_event="池の値段がまたずれた日", source=gone)) == []
    ok = good()["source"]
    for bad in (None, "清算の上乗せ", {}, dict(ok, now=" "), dict(ok, refills="はい"), dict(ok, checked_at="きのう"), {k: v for k, v in ok.items() if k != "what"}):
        assert any("source" in b for b in P.check(good(source=bad))), bad


def test_live_folder_needs_a_build_ticket():
    w = {"kind": "port", "chain": "sei", "copied_from": "notes/earners/base-0xabcdef12.md", "measured_at": "2026-12-30", "decision": "watch",
         "why": "行き先で 90 日に 0 回", "revisit": "行き先で 90 日に 1 回でも起きたら"}
    assert P.check(w) == []
    assert any("build の単位だけ" in b for b in P.check(w, has_live=True))
    assert any("dest" in b for b in P.check(good(kind="port")))
    assert P.check(good(kind="port", dest={"size_usd": 1200000, "events_90d": 0})) == []
    r = {"kind": "research", "chain": "multi", "copied_from": "なし（数えるだけ）", "measured_at": "2026-12-30", "decision": "watch", "why": "清算を数える"}
    assert P.check(r) == [] and any("live/" in b for b in P.check(r, has_live=True))


def test_missing_and_broken_tickets_are_reported(tmp_path, monkeypatch):
    b = tmp_path / "bots"
    for n in ("old_one", "new_none", "new_bad", "new_ok"):
        (b / n).mkdir(parents=True)
        (b / n / "unit.py").write_text("")
    (b / "new_bad" / "prospect.json").write_text("{")
    (b / "new_ok" / "prospect.json").write_text(json.dumps(good()))
    (tmp_path / "agents").mkdir()
    (tmp_path / "agents" / "prospect_grandfathered.txt").write_text("# 説明\nold_one\n")
    monkeypatch.setattr(P, "ROOT", tmp_path)
    monkeypatch.setattr(P, "GRANDFATHERED", tmp_path / "agents" / "prospect_grandfathered.txt")
    bad = P.problems()
    assert set(bad) == {"new_none", "new_bad"} and "無い" in bad["new_none"][0] and "読めない" in bad["new_bad"][0]
    assert "new_ok" in P.table() and "old_one" not in P.table()


def test_crash_type_is_judged_on_separate_crashes():
    """12-31（2 つ目の監査）：「最大の日を除く」は日常型の数え方。急落型は、別々の急落で数える（前はいつも 0 になって落ちていた）。"""
    ep = [{"day": "2026-02-05", "usd": 900.0}, {"day": "2026-08-19", "usd": 700.0}, {"day": "2026-12-05", "usd": 1400.0}]
    c = good(kind="crash", window_days=365, events=300, winner_net_usd=90000.0, max_day_usd=50000.0, catchable_events=60, catchable_usd=3000.0,
             catchable_max_day_usd=1400.0, open_sec={"p10": 1, "p50": 14, "measured": 60}, episodes=ep)
    assert P.check(c, has_live=True) == []
    assert abs(P.month_usd(c) - 1600.0 / 12) < 1e-9                              # いちばん大きい 1 回（1,400）を除いた合計を 1 年で割って 12 で割る
    assert any("別々の急落" in b for b in P.check(dict(c, episodes=ep[:2])))
    near = [dict(ep[0]), dict(ep[0], day="2026-02-06"), dict(ep[2])]              # 続いた 2 日は 1 回の急落
    assert any("別々の急落" in b for b in P.check(dict(c, episodes=near)))
    assert any("365" in b for b in P.check(dict(c, window_days=60)))
    assert any("合わない" in b for b in P.check(dict(c, catchable_usd=9000.0)))
    one = [dict(x, usd=u) for x, u in zip(ep, (5.0, 5.0, 2990.0))]                 # 1 回だけが大きい：線に届かない
    assert any("届かない" in b for b in P.check(dict(c, episodes=one, catchable_max_day_usd=2990.0)))
    for bad in (None, [], [{"day": "きのう", "usd": 1}], [dict(x, usd="多い") for x in ep]):
        assert any("episodes" in b for b in P.check(dict(c, episodes=bad))), bad


def test_a_stopped_unit_needs_a_ticket_to_come_back(tmp_path, monkeypatch):
    """12-31（2 つ目の監査）：前からある 484 本は票の対象外で、一覧に 1 行足すだけで本番に戻せた。"""
    for n in ("runs_now", "old_back", "old_small", "old_paper", "old_watch"):
        (tmp_path / "bots" / n).mkdir(parents=True)
        (tmp_path / "bots" / n / "unit.py").write_text("")
    (tmp_path / "agents").mkdir()
    (tmp_path / "live").mkdir()
    (tmp_path / "agents" / "g.txt").write_text("runs_now\nold_back\nold_small\nold_paper\nold_watch\n")
    (tmp_path / "agents" / "b.txt").write_text("# base\nruns_now\n")
    (tmp_path / "live" / "only.txt").write_text("runs_now\nold_back   # x\nold_small\npaper:old_paper\nold_watch\n", encoding="utf8")
    monkeypatch.setattr(P, "ROOT", tmp_path)
    monkeypatch.setattr(P, "GRANDFATHERED", tmp_path / "agents" / "g.txt")
    monkeypatch.setattr(P, "BASELINE", tmp_path / "agents" / "b.txt")
    monkeypatch.setattr(P, "RUNNING", tmp_path / "live" / "only.txt")
    assert set(P.problems()) == {"old_back", "old_small", "old_watch"}            # 動いているもの・試算だけのものは要らない
    small = good(catchable_usd=6.0, catchable_max_day_usd=4.0, deploy_usd=0.0)       # 月 2.07 ドル：新しく作る線（30）には届かないが、戻す線（1）には届く
    (tmp_path / "bots" / "old_small" / "prospect.json").write_text(json.dumps(small))
    (tmp_path / "bots" / "old_back" / "prospect.json").write_text(json.dumps(dict(small, catchable_usd=4.5, unseen_usd=1.0)))
    (tmp_path / "bots" / "old_watch" / "prospect.json").write_text(json.dumps(dict(small, decision="watch", revisit=REV)))
    bad = P.problems()
    assert set(bad) == {"old_back", "old_watch"} and "線 1 ドル" in bad["old_back"][0] and "build" in bad["old_watch"][0]
    assert any("線 30 ドル" in b for b in P.check(small))


def test_the_running_list_is_the_one_that_was_checked():
    """いま動かしている一覧は、12-30 に精査した 33 本のまま（足したら票が要る）。"""
    base = P.names(P.BASELINE)
    assert len(base) == 33 and P.restored() == []
    assert set(P.names(P.RUNNING)) <= set(base) | {d.name for d in P.units() if (d / "prospect.json").exists()}
