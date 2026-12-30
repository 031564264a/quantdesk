"""日誌の損益と体数（tools/daily_report.py）。損益の元は pnl.json（12-18 meta：stats_send に profit_usd_total が無い bot で +0.00 と食い違った）。
12-31 監査：デプロイ代を損失と分けた。止めた単位まで「稼働」と数えていた（33 本のところを 222 体）。市場ごとに分かれた送信の記録を 0 と数えていた。"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import daily_report  # noqa: E402

NOW = 1798123931.0
VIEW = {"trade_usd": -2.923211, "deploy_usd": 6.4454, "deploys": 106, "landed": 15, "reverted": 22, "unsold_usd": 3.001847, "net_usd": -12.370458}


def _write(st, name, obj):
    (st / name).write_text(obj if isinstance(obj, str) else json.dumps(obj), encoding="utf-8")


def _status(tmp_path):
    st = tmp_path / "status"
    st.mkdir()
    (tmp_path / "bots").mkdir()
    return st


def _text(tmp_path, st, board=None):
    return (st / "daily" / f"{daily_report.report(tmp_path, st, board or {}, NOW)}.md").read_text(encoding="utf-8")


def test_money_is_split_into_trades_deploys_and_unsold(tmp_path):
    st = _status(tmp_path)
    _write(st, "pnl.json", {"t": NOW, "events": [], "view": VIEW})
    t = _text(tmp_path, st)
    assert "手取り -12.37 ドル" in t and "売買 -2.92〔成功 15・取り消し 22〕" in t and "デプロイ代 −6.45〔契約 106 本。実際に払った額〕" in t and "売れずに持っている分 −3.00" in t


def test_last_24_hours_leave_out_older_events_and_the_susdx_bot(tmp_path):
    """P216：単位の送る係の送信と、直近 24 時間の損益が載る。24 時間より古いものは数えない。"""
    st = _status(tmp_path)
    ev = [{"t": NOW - 90000, "bot": "ai_live", "profit_usd": 5, "loss_usd": 7, "sent": 3, "deploys": 2},
          {"t": NOW - 80000, "bot": "ai_live", "profit_usd": 0.03, "loss_usd": 0.48, "sent": 9, "deploys": 1, "deploy_usd": 0.4, "landed": 1, "reverted": 8, "won_gas_usd": 0.01},
          {"t": NOW - 70000, "bot": "morpho_hold_base", "profit_usd": 0.13, "loss_usd": 0.1, "sent": 1, "deploys": 0},
          {"t": NOW - 11000, "bot": "ai_live", "profit_usd": 0.0, "loss_usd": 1.834219, "sent": 1, "deploys": 0}]
    _write(st, "pnl.json", {"t": NOW, "events": ev, "view": VIEW})
    line = daily_report.pnl_lines(st, NOW)[0]
    assert "売買 -1.88 ドル（利益 0.02・失敗のガス代 1.90・送信 10 回）・デプロイ代 0.40 ドル（1 回）" in line and "更新されていない" not in line
    assert "2 時間前から更新されていない" in daily_report.pnl_lines(st, NOW + 7200)[0]


def test_unreadable_pnl_is_said_not_shown_as_zero(tmp_path):
    st = _status(tmp_path)
    assert daily_report.pnl_lines(st, 0) == [] and "未計測（pnl.json が読めない）" in _text(tmp_path, st)
    _write(st, "pnl.json", '{"sum": {"sent": 1}}')
    assert daily_report.pnl_lines(st, 0) == []


def test_sends_split_by_market_are_added_up(tmp_path):
    """liq_flash_l2 の記録は市場ごと。前は、いちばん上に sent が無いので 0 と数えていた（12-31 の実物の形）。"""
    st = _status(tmp_path)
    _write(st, "live_liq_flash_l2.stats_send.json", {"base": {"blocks": 9, "sent": 0, "landed": 0, "reverted": 0}, "updated": 1, "mode": "send", "loss_today_usd": 0.0,
                                                    "ethereum": {"blocks": 5, "sent": 3, "landed": 0, "reverted": 1}})
    _write(st, "live_morpho_hold_base.stats_send.json", {"sent": 1, "landed": 1, "reverted": 0, "revert_by_kind": {"sent": 9}})
    _write(st, "live_x.stats_dryrun.json", {"sent": 50})
    assert daily_report.standing(st) == {"sent": 4, "landed": 1, "reverted": 1}
    assert "送信 4 回・成功 1 回・取り消し 1 回・ブロックに入らず 2 回" in _text(tmp_path, st)


def test_only_units_that_are_listed_and_turning_count_as_running(tmp_path):
    st = _status(tmp_path)
    (tmp_path / "live").mkdir()
    (tmp_path / "live" / "only_units.txt").write_text("# 一覧\nfb_a   # 理由\nfb_b\npaper:fb_c\nfb_off\n", encoding="utf-8")
    for n in ("fb_a", "fb_b", "fb_c", "fb_d", "fb_off"):
        (tmp_path / "bots" / n).mkdir()
        (tmp_path / "bots" / n / "unit.py").write_text("x = 1\n")
    (tmp_path / "bots" / "fb_off" / "DISABLED").write_text("x")
    row = lambda sec, bad: {"last_ok": NOW - sec, "totals": {"positive": 1, "fail_by_kind": {bad: 2}}}  # noqa: E731
    board = {"fb_a": row(60, "lost_race"), "fb_b": row(9000, "stale"), "fb_c": row(60, "lost_race"), "fb_d": row(60, "not_listed"), "fb_off": row(60, "off")}
    _write(st, "services.txt", "更新: x\nqd-live-liq-flash-l2.service active\nqd-bot-liq-flash-dryrun.service active\nqd-live-x.service inactive\nmem qd-live-liq-flash-l2.service 131MB\n")
    t = _text(tmp_path, st, board)
    assert "- 単位：2 本が稼働（本番 1・試算だけ 1。止めたもの 3 本）" in t          # fb_b は 2 時間以上回り切っていない、fb_d は一覧に無い
    assert "- 常駐の本番 bot：1 体（qd-live-liq-flash-l2.service）＋試し打ち 1 体" in t
    assert "- lost_race：4" in t and "not_listed" not in t and "- off" not in t
    (tmp_path / "live" / "only_units.txt").unlink()                                      # 一覧が無ければ全部を動かす決まり
    assert "- 単位：4 本が稼働" in _text(tmp_path, st, board)


def test_running_units_that_never_saw_a_chance_are_named(tmp_path):
    """12-31（2 つ目の監査の 2.2）：前からある単位の採算を、毎日機械で見直す。動いているのに機会が 0 回のものを名指しする。"""
    st = _status(tmp_path)
    (tmp_path / "live").mkdir()
    (tmp_path / "live" / "only_units.txt").write_text("fb_a\nfb_b\nfb_c\n", encoding="utf-8")
    for n in ("fb_a", "fb_b", "fb_c", "fb_stopped"):
        (tmp_path / "bots" / n).mkdir()
        (tmp_path / "bots" / n / "unit.py").write_text("x = 1\n")
    board = {"fb_a": {"last_ok": NOW, "totals": {"opportunities": 38}}, "fb_b": {"last_ok": NOW, "totals": {}},
             "fb_c": {"last_ok": NOW, "totals": {"opportunities": 5, "positive_verified": 2}}, "fb_stopped": {"last_ok": 0, "totals": {"opportunities": 900}}}
    t = _text(tmp_path, st, board)
    assert "機会を 1 回でも見たもの 2 本" in t and "fb_c 5・2・fb_a 38・0" in t
    assert "まだ機会が 0 回のもの 1 本" in t and "：fb_b\n" in t and "fb_stopped" not in t
    assert daily_report.seen_lines([]) == []
