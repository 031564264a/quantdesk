"""12-16 19:20：あいかわさんと同じ形（DefiLlama の調査表・毎日の日誌）。"""
import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load(p, n):
    s = importlib.util.spec_from_file_location(n, ROOT / p)
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


def test_survey_lists_evm_protocol_chains_and_marks_no_touch(monkeypatch, tmp_path):
    m = _load("bots/u_protocol_survey/unit.py", "ups")
    data = [{"name": "Aave V3", "slug": "aave-v3", "category": "Lending", "chains": ["Ethereum", "Ink", "Solana"],
             "chainTvls": {"Ethereum": 1e10, "Ink": 5e8, "Ethereum-borrowed": 1}},
            {"name": "Poly", "slug": "poly", "category": "Prediction Market", "chains": ["Polygon"], "chainTvls": {"Polygon": 1e8}},
            {"name": "Binance", "category": "CEX", "chains": ["Ethereum"], "chainTvls": {"Ethereum": 1e11}}]
    monkeypatch.setattr(m.requests, "get", lambda *a, **k: type("R", (), {"json": lambda self: data})())
    monkeypatch.setattr(m, "market_kinds", lambda: {"ink": [("aave_ink", 200, 5)]})
    monkeypatch.setattr(m, "NOTES", tmp_path)
    r = m.step({})
    st = {(x["chain"], x["protocol"]): x["status"] for x in r["queue"]}
    assert r["protocol_chains"] == 3 and r["chains"] == 3
    assert st == {("ethereum", "Aave V3"): "todo"}                       # Ink は市場の表で測っている、Polygon の予測市場は触らない
    assert r["by_chain"]["polygon"]["no_touch"] == 1 and r["by_chain"]["ink"]["done"] == 1


def test_daily_report_has_fixed_sections(tmp_path):
    sys.path.insert(0, str(ROOT / "tools"))
    dr = _load("tools/daily_report.py", "dr")
    (tmp_path / "live_x.stats_send.json").write_text(json.dumps({"sent": 2, "landed": 1, "reverted": 1}))
    day = dr.report(ROOT, tmp_path, {})
    t = (tmp_path / "daily" / f"{day}.md").read_text()
    for h in ("## 損益（本番）", "## 体数", "## ラベル別", "## RPC", "## 取れなかった理由", "## モデル別"):
        assert h in t
    assert "送信 2 回・成功 1 回" in t
