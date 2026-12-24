"""日誌の損益は pnl.json の sum を使う（12-18 meta：stats_send に profit_usd_total が無い bot で +0.00 と食い違った）。"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import daily_report  # noqa: E402


def _write(st, name, obj):
    (st / name).write_text(json.dumps(obj))


def test_daily_uses_pnl_json(tmp_path):
    st = tmp_path / "status"
    st.mkdir()
    (tmp_path / "bots").mkdir()
    _write(st, "pnl.json", {"sum": {"profit_usd": 0.131524, "loss_usd": 0.030276, "sent": 1}})
    _write(st, "live_morpho_hold_base.stats_send.json", {"sent": 1, "landed": 1, "reverted": 0})
    day = daily_report.report(tmp_path, st, {})
    text = (st / "daily" / f"{day}.md").read_text()
    assert "累計：+0.10 ドル（利益 0.13・損失 0.03" in text
    assert "送信 1 回・成功 1 回" in text


def test_daily_without_pnl_json_falls_back(tmp_path):
    st = tmp_path / "status"
    st.mkdir()
    (tmp_path / "bots").mkdir()
    _write(st, "live_x.stats_send.json", {"sent": 2, "landed": 2, "reverted": 0, "profit_usd_total": 1.5})
    day = daily_report.report(tmp_path, st, {})
    text = (st / "daily" / f"{day}.md").read_text()
    assert "累計：+1.50 ドル（単位を除く本番 bot の送信 2 回" in text


def test_daily_24h_and_units(tmp_path):
    """P216：単位の送る係の送信と、直近 24 時間の損益が載る。24 時間より古いものは数えない。"""
    st = tmp_path / "status"
    st.mkdir()
    (tmp_path / "bots").mkdir()
    now = 1798123931.0
    ev = [{"t": now - 90000, "bot": "ai_live", "profit_usd": 5, "loss_usd": 7, "sent": 3, "deploys": 2},
          {"t": now - 80000, "bot": "ai_live", "profit_usd": 0.03, "loss_usd": 0.48, "sent": 9, "deploys": 1},
          {"t": now - 11000, "bot": "ai_live", "profit_usd": 0.0, "loss_usd": 1.834219, "sent": 1, "deploys": 0}]
    _write(st, "pnl.json", {"t": now, "events": ev, "sum": {"profit_usd": 5.03, "loss_usd": 9.31, "sent": 13, "deploys": 3}})
    day = daily_report.report(tmp_path, st, {}, now)
    text = (st / "daily" / f"{day}.md").read_text()
    assert "24 時間：-2.28 ドル（利益 0.03・損失 2.31・送信 10 回・デプロイ 1 回" in text
    assert "送信 13 回・デプロイ 3 回" in text
    assert "更新されていない" not in text
    assert "更新されていない" in daily_report.pnl_lines(st, now + 7200)[0]


def test_pnl_lines_unreadable(tmp_path):
    assert daily_report.pnl_lines(tmp_path, 0) == []
    (tmp_path / "pnl.json").write_text('{"sum": {"sent": 1}}')
    assert daily_report.pnl_lines(tmp_path, 0) == []
