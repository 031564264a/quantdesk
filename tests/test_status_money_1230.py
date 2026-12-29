"""12-30：毎回読む要約（STATUS）と日誌が、受け取りではなく手取りを出し、判断を「後のブロックでも残ったプラス」と手取りで決める。
前は、清算をやめた常駐 bot の古い数字で「本番の着地が少ない（1/45）」と毎回出し、合計の手取り（−17.91 ドル）はどこにも出ていなかった。"""
import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))


def _load(name, rel):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


DR = _load("daily_report_1230", "tools/daily_report.py")
WD = _load("wiki_digest_1230", "tools/wiki_digest.py")
NOW = 1798566524.0
SUM = {"profit_usd": 0.501422, "loss_usd": 15.284204, "sent": 38, "deploys": 81, "unsold_cost_usd": 3.0, "net_cash_usd": -17.914282}


def _status(tmp_path, s=SUM):
    st = tmp_path / "status"
    st.mkdir()
    (st / "pnl.json").write_text(json.dumps({"t": NOW, "events": [], "sum": s}), encoding="utf-8")
    return st


def test_pnl_line_leads_with_net_cash_not_receipts(tmp_path):
    line = DR.pnl_lines(_status(tmp_path), NOW)[1]
    assert "手取り -17.91 ドル" in line and "受け取り 0.50" in line and "売れずに持っている分 3.00" in line
    assert "送信 38 回・デプロイ 81 回" in line


def test_pnl_line_without_net_field_is_receipts_minus_costs(tmp_path):
    st = _status(tmp_path, {"profit_usd": 5.03, "loss_usd": 9.31, "sent": 13, "deploys": 3})
    assert "手取り -4.28 ドル" in DR.pnl_lines(st, NOW)[1]


def test_verdict_says_the_catchable_amount_is_small(tmp_path, monkeypatch):
    monkeypatch.setattr(WD, "ST", _status(tmp_path))
    board = {"fb_liq_a": {"runs": 500, "totals": {"positive": 71, "positive_verified": 71, "est_net_usd": 24.16, "kept_verified": 6, "est_net_kept_usd": 0.074}},
             "ds_b": {"runs": 500, "totals": {"positive": 20785, "est_net_usd": 26019.0}}}
    cal = WD.calibration(board)
    f = cal["funnel"]
    assert f["paper_kept_units"] == 1 and f["paper_kept_usd"] == 0.07 and f["net_cash_usd"] == -17.914282
    assert "取れる額そのものが小さい" in cal["verdict"] and "-17.91" in cal["verdict"] and "agents/process.md" in cal["verdict"]


def test_verdict_keeps_the_old_reading_when_money_is_coming_in(tmp_path, monkeypatch):
    monkeypatch.setattr(WD, "ST", _status(tmp_path, dict(SUM, net_cash_usd=42.0)))
    cal = WD.calibration({"fb_liq_a": {"runs": 500, "totals": {"positive": 3, "positive_verified": 3, "kept_verified": 3, "est_net_kept_usd": 50.0}}})
    assert "取れる額そのものが小さい" not in cal["verdict"]
