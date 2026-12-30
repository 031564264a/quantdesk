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
    assert len(old) == 485 and "fb_liq_moonwell_split_base" in old      # 名簿は増やさない（名前を足すと、票なしで作れて、線も月 1 ドルに下がる）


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
    assert P.check(good(kind="port", dest={"size_usd": 1200000, "events_90d": 4})) == []
    assert any("行き先で 90 日に 1 回も" in b for b in P.check(good(kind="port", dest={"size_usd": 1200000, "events_90d": 0})))      # 12-31：元のチェーンの数字を写しただけでは通らない
    r = {"kind": "research", "chain": "multi", "copied_from": "なし（数えるだけ）", "measured_at": "2026-12-30", "decision": "watch", "why": "清算を数える"}
    assert P.check(r) == [] and any("live/" in b for b in P.check(r, has_live=True))
    assert any("unit.py を作ってよいのは" in b for b in P.check(w, made=True)) and P.check(w, made=True, known=True) == [] and P.check(r, made=True) == [] and P.check(good(), made=True) == []      # 12-31：watch・skip は票とノートだけ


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
    for far in ("2024-08-05", "2027-01-05"):                                       # 測った期間の外の急落（もっと昔・測った日より先）は数えない
        assert any("測った期間" in b for b in P.check(dict(c, episodes=[dict(ep[0], day=far), *ep[1:]]))), far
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
    (tmp_path / "agents" / "b.txt").write_text("runs_now\npaper:old_paper\n")      # 試算だけの単位を本番に上げる（「paper:」を外す）ときも票が要る
    (tmp_path / "live" / "only.txt").write_text("runs_now\nold_paper\n")
    assert "old_paper" in P.problems()
    (tmp_path / "agents" / "b.txt").unlink()                                       # 精査の一覧が無いときは、動かしている単位の全部に票が要る
    assert {"runs_now", "old_paper"} <= set(P.problems())


def test_a_unit_measured_again_can_keep_a_stop_ticket(tmp_path, monkeypatch, capsys):
    """12-31：作った後に測り直して「やめる」（watch・skip）と決めた票は、単位を止めれば（DISABLED）残せる。止めていない新しい単位は、build の票でなければ通さない。票だけのフォルダも、書き方は見る。"""
    d = tmp_path / "bots" / "fb_made_later"
    (d / "live").mkdir(parents=True)
    (d / "unit.py").write_text("")
    (d / "prospect.json").write_text(json.dumps(good(decision="skip", revisit=REV)), encoding="utf-8")
    (tmp_path / "bots" / "fb_only_ticket").mkdir()
    (tmp_path / "bots" / "fb_only_ticket" / "prospect.json").write_text(json.dumps(good(decision="watch")), encoding="utf-8")      # revisit が無い
    for k in ("GRANDFATHERED", "BASELINE", "RUNNING"):
        monkeypatch.setattr(P, k, tmp_path / k)
    (tmp_path / "RUNNING").write_text("fb_x\n")
    monkeypatch.setattr(P, "ROOT", tmp_path)
    assert set(P.problems()) == {"fb_only_ticket", "fb_made_later"} and "revisit" in P.problems()["fb_only_ticket"][0]
    assert "build の単位だけ" in " ".join(P.problems()["fb_made_later"]) and "build の単位だけ" in " ".join(P.problems({"fb_made_later"})["fb_made_later"])
    (d / "DISABLED").write_text("12-31 測り直して 0 件")
    assert list(P.problems()) == ["fb_only_ticket"]
    assert "| fb_made_later | repeat |" in P.table() and "revisit" in P.table()
    (tmp_path / "bots" / "fb_only_ticket" / "prospect.json").write_text(json.dumps(good(catchable_usd=6.0, catchable_max_day_usd=4.0, deploy_usd=0.0)), encoding="utf-8")
    assert "線 30 ドル" in P.problems()["fb_only_ticket"][0]      # 名簿に無い単位の線は 30 ドル（1 ドルは、前からある単位を戻すときだけ）
    m = tmp_path / "live" / "prospects"
    m.mkdir(parents=True)
    (m / "base@x.json").write_text(json.dumps(good(chain="polygon")), encoding="utf-8")
    assert P.main([str(m / "base@x.json")]) == 1 and "ファイル名のチェーン（base）が無い" in capsys.readouterr().out


def test_the_running_list_is_the_one_that_was_checked():
    """いま動かしている一覧は、12-30 に精査した 33 本のまま（足したら票が要る）。"""
    base = P.names(P.BASELINE)
    assert len(base) == 34 and not set(P.restored()) & set(P.problems())      # 33 本と、直前から送る専用の契約（fb_liq_moonwell_timed_base）。足した単位は、票が通っていること
    assert sum(len(x.split("#")[0].split()[1:]) for x in P.BASELINE.read_text(encoding="utf-8").splitlines()) == 37      # 後ろのチェーンも増やさない（足すと、そのチェーンには票なしで置ける）
    assert set(P.names(P.RUNNING, plus=False)) <= set(base) | {d.name for d in P.units() if (d / "prospect.json").exists()}


def test_a_unit_that_showed_a_profit_can_go_live_without_a_ticket(tmp_path, monkeypatch):
    """12-16 の決定 A「paper でプラスなら…そのまま本番に出す」・12-22「利益が出た時点で本番デプロイして」：行の後ろに試算でプラスが出た日を書けば、票は要らない。"""
    for k, t in (("BASELINE", "fb_runs base\npaper:fb_paper\n"), ("RUNNING", "fb_runs\nfb_paper   # plus 2026-12-31 14:05 試算 +0.42 ドル\nfb_more   # 12-31 戻した\npaper:fb_try\n")):
        (tmp_path / k).write_text(t, encoding="utf-8")
        monkeypatch.setattr(P, k, tmp_path / k)
    assert P.names(P.RUNNING) == ["fb_runs", "fb_paper", "fb_more", "fb_try"] and P.restored() == ["fb_more"]


def test_a_one_time_place_needs_as_many_txs_as_there_were():
    """12-24 オーナー指示：「古い場所」と「一度きり」は、相手の回数が少なくても作ってよい。前は event でも相手の取引が 3 件無いと通らなかった。"""
    ev = good()["evidence_txs"]
    one = dict(kind="event", next_event="次の競売（時刻は未定）", events=1, catchable_events=1, catchable_usd=60.0, catchable_max_day_usd=60.0, open_sec={"p10": 20.0, "p50": 20.0, "measured": 1})
    assert P.check(good(**one, evidence_txs=ev[:1])) == [] and any("2 件に足りない" in b for b in P.check(good(**{**one, "events": 2}, evidence_txs=ev[:1])))
    assert any("3 件に足りない" in b for b in P.check(good(evidence_txs=ev[:2])))                          # 続けて稼いでいる相手をまねる型は、今までどおり 3 件
    none = {**one, "events": 0, "winners": 0, "winner_net_usd": 0.0, "max_day_usd": 0.0, "evidence_txs": []}      # だれもまだ取っていない場所
    assert any("trial" in b for b in P.check(good(**none)))
    assert P.check(good(**none, trial={"block": 77196823, "net_usd": 61.0})) == []
    assert any("より大きい" in b for b in P.check(good(**none, trial={"block": 77196823, "net_usd": 12.0})))
    assert any("trial" in b for b in P.check(good(**none, trial={"block": 0, "net_usd": 61.0})))


def test_a_contract_only_folder_is_a_unit_too():
    """12-31：unit.py が無く live/ だけの単位（値段の更新の直前から送る専用の契約）も、票の確かめから漏れない。"""
    got = {d.name for d in P.units()}
    assert "fb_liq_moonwell_timed_base" in got and not (ROOT / "bots" / "fb_liq_moonwell_timed_base" / "unit.py").exists()
    assert {d.parent.parent.name for d in (ROOT / "bots").glob("*/live/live.yaml")} <= got


def test_the_list_says_not_to_delete_it():
    """12-31：動かす一覧を消すと、止めた単位も全部動く。戻し方の説明に「消す」と書かない。"""
    for f in ("live/only_units.txt", "deploy/stopped.txt"):
        s = (ROOT / f).read_text(encoding="utf-8")
        assert "消さない" in s and "live/only_units.txt を消す" not in s and "このファイルを消す。" not in s, f


def test_asking_about_one_unit_never_says_ok_without_a_ticket(tmp_path, monkeypatch, capsys):
    """作る前・審査の前の確かめ（名前を渡す）。前は、前からある単位・まだ無い単位・打ち間違いで、票が無くても「票は全部通った」と答えていた。"""
    monkeypatch.setattr(P, "ROOT", tmp_path)
    for k, t in (("GRANDFATHERED", "fb_old\nfb_runs\nfb_paper\n"), ("BASELINE", "fb_runs base\npaper:fb_paper\n"), ("RUNNING", "fb_runs\npaper:fb_paper\n")):
        (tmp_path / k).write_text(t, encoding="utf-8")
        monkeypatch.setattr(P, k, tmp_path / k)
    for u in ("fb_old", "fb_runs", "fb_paper"):
        (tmp_path / "bots" / u).mkdir(parents=True)
        (tmp_path / "bots" / u / "unit.py").write_text("A = 1\n")
    assert P.main(["bots/fb_runs"]) == 0                                    # いま動いている単位だけは、票が無くてよい
    for u in ("fb_old", "fb_paper", "fb_typo"):
        assert P.main([f"bots/{u}"]) == 1, u
    assert P.main(["bots/fb_old bots/fb_runs"]) == 1                        # 1 つの引数に 2 本を並べても、全部見る
    (tmp_path / "bots" / "fb_next").mkdir()                                 # unit.py を書く前に、票だけを確かめる
    (tmp_path / "bots" / "fb_next" / "prospect.json").write_text(json.dumps(good(measured_at=str(P.jst_today()), source={**good()["source"], "checked_at": str(P.jst_today())})), encoding="utf-8")
    assert P.main(["bots/fb_next"]) == 0
    (tmp_path / "bots" / "fb_next" / "prospect.json").write_text(json.dumps(good(decision="watch", revisit=REV)), encoding="utf-8")
    capsys.readouterr()
    assert P.main(["bots/fb_next"]) == 0 and "作らない・審査しない・置かない" in capsys.readouterr().out
    assert P.main([]) == 0                                                  # 全部を見る回は、前からある単位を落とさない
    (tmp_path / "bots" / "fb_old" / "live").mkdir()
    (tmp_path / "bots" / "fb_old" / "live" / "live.yaml").write_text("chains: [base]\n")
    for t in (good(decision="watch", revisit=REV), good(decision="skip", revisit=REV)):      # 前からある（契約つきの）単位を測り直して「やめる」と決めた票も残せる
        (tmp_path / "bots" / "fb_old" / "prospect.json").write_text(json.dumps(t), encoding="utf-8")
        assert P.main([]) == 0
    (tmp_path / "bots" / "fb_old" / "prospect.json").unlink()
    (tmp_path / "RUNNING").unlink()                                         # 一覧を消すと「全部を動かす」になる：契約のある単位は票が要る
    assert P.main([]) == 1 and "fb_old" in capsys.readouterr().out


def test_a_ticket_names_its_chains():
    assert "下限 26 秒" in " ".join(P.check(good(chain="base,ethereum", our_delay_sec=9.0)))      # 先頭でないチェーンが遅いとき
    assert any("数字が無い" in b for b in P.check(good(winner_net_usd=float("inf"))))
    for x in ("Ethereum", "Hyperliquid L1", "base/optimism", "base（Moonwell）", "base，optimism", ",", "、"):      # live.yaml と違う書き方は、遅れの下限も置く係の照らし合わせも外れる
        assert any("小文字の名前だけ" in b for b in P.check(good(chain=x))), x
    assert P.chains({"chain": "arbitrum"}) == ["arbitrum"] and P.chains({"chain": "arbitrum, optimism・base"}) == ["arbitrum", "optimism", "base"] and P.chains({}) == []
    assert P.check(good(chain="base", our_delay_sec=1.2)) == [] and "下限 8 秒" in " ".join(P.check(good(chain="base,optimism", our_delay_sec=1.2)))      # いちばん遅い所の下限で見る


def test_a_market_ticket_of_the_resident_bot_can_be_checked_by_path(tmp_path, capsys):
    d = tmp_path / "live" / "prospects"
    d.mkdir(parents=True)
    now = dict(chain="base", measured_at=str(P.jst_today()), source={**good()["source"], "checked_at": str(P.jst_today())})
    (d / "base.json").write_text(json.dumps(good(**now, catchable_usd=151.0, unseen_usd=1.0)), encoding="utf-8")      # 月 1.03 ドル：もうある bot の線（1 ドル）に届く
    assert P.main([str(d / "base.json")]) == 0
    (d / "base.json").write_text(json.dumps(good(measured_at="2026-10-01")), encoding="utf-8")
    capsys.readouterr()
    assert P.main([str(d / "base.json")]) == 1 and "測り直す" in capsys.readouterr().out


def test_the_resident_bot_runs_only_the_market_the_owner_started_or_ticketed_ones():
    """12-31：常駐の清算 bot（liq_flash_l2）の市場も同じ。休みの表（rest_chains.json）の行を消す・市場を足すときは、live/prospects/<市場>.json の票が要る。"""
    s = importlib.util.spec_from_file_location("ar_1231", ROOT / "live" / "auto_release.py")
    ar = importlib.util.module_from_spec(s)
    s.loader.exec_module(ar)
    awake = set(ar.markets()) - ar.resting()
    assert "polygon" in awake and {m: ar.no_ticket(m) for m in awake - {"polygon"} if ar.no_ticket(m)} == {}
