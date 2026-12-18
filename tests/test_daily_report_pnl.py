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
    assert "累計：+1.50 ドル（本番の送信 2 回" in text
