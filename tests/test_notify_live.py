import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import notify_live as nl  # noqa: E402


def test_change_and_message(tmp_path, monkeypatch):
    b = tmp_path / "live" / "bots" / "liq_flash_l2"
    b.mkdir(parents=True)
    (b / "ledger.json").write_text("{}")
    (b / "stats_send.json").write_text(json.dumps({"base": {"landed": 0, "reverted": 0}}))
    monkeypatch.setattr(nl, "R", tmp_path)
    monkeypatch.setattr(nl, "STATE", tmp_path / "st.json")
    sent = []
    monkeypatch.setattr(nl, "notify", lambda t, m, url=None, slack=None: sent.append((t, m)))
    prev = nl.snapshot()
    prev = nl.step(prev)
    assert sent == []
    (b / "ledger.json").write_text(json.dumps({"2026-12-17": {"profit_usd": 0.12, "loss_usd": 0.01, "sent": 1}}))
    (b / "stats_send.json").write_text(json.dumps({"base": {"landed": 1, "reverted": 0}}))
    nl.step(prev)
    assert len(sent) == 1 and "利益" in sent[0][0] and "+$0.1200" in sent[0][1] and "成功 1 件" in sent[0][1]


def test_slack_payload(monkeypatch):
    calls = []
    monkeypatch.setattr(nl.requests, "post", lambda u, json=None, timeout=None, **k: calls.append((u, json)))
    assert nl.notify("利益：x", "本文", url="", slack="https://hooks.slack.com/services/T/B/X")
    assert calls == [("https://hooks.slack.com/services/T/B/X", {"text": "*利益：x*\n本文"})]


def test_flat_stats_morpho(tmp_path, monkeypatch):
    b = tmp_path / "live" / "bots" / "liq_morpho_base"
    b.mkdir(parents=True)
    (b / "stats_send.json").write_text(json.dumps({"watching": 5, "landed": 2, "reverted": 1, "revert_by_kind": {"x": 9}}))
    monkeypatch.setattr(nl, "R", tmp_path)
    s = nl.snapshot()
    assert s["liq_morpho_base"]["landed"] == 2 and s["liq_morpho_base"]["reverted"] == 1


def test_health_alert_debounce(tmp_path, monkeypatch):
    (tmp_path / "live").mkdir(exist_ok=True)
    sent = []
    monkeypatch.setattr(nl, "notify", lambda t, m, url=None, slack=None: sent.append((t, m)))
    nl.HEALTH.update({"last": None, "seen": {}, "alerted": set()})
    hp = tmp_path / "live" / "health_now.json"
    prob = {"bot": "liq_flash_l2", "chain": "base", "kind": "stalled", "detail": "x"}
    hp.write_text(json.dumps({"updated": "1", "problems": [prob]}))
    nl.health_step(tmp_path)
    assert sent == []                        # 1 回目は知らせない（一時的な揺れを除く）
    hp.write_text(json.dumps({"updated": "2", "problems": [prob]}))
    nl.health_step(tmp_path)
    assert len(sent) == 1 and "要対応" in sent[0][0]
    hp.write_text(json.dumps({"updated": "3", "problems": [prob]}))
    nl.health_step(tmp_path)
    assert len(sent) == 1                    # 同じ問題は繰り返さない
    hp.write_text(json.dumps({"updated": "4", "problems": []}))
    nl.health_step(tmp_path)
    assert len(sent) == 1                    # 解決は知らせない（問題があった時のみ）
