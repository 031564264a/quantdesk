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


def test_per_trade_net_without_running_total():
    """12-23 オーナー指示：累計は出さず、1 回あたりの純利益を書く。"""
    z = dict.fromkeys(nl.KEYS, 0)
    _, one = nl.message("ai_live", {**z, "profit_usd": 0.0339, "loss_usd": 0.0119, "landed": 1, "sent": 1}, {})
    _, many = nl.message("ai_live", {**z, "profit_usd": 9.8, "loss_usd": 0.6, "deploy_usd": 0.4, "landed": 1, "reverted": 7, "sent": 8, "deploys": 1}, {})
    title, deploy = nl.message("auto_release", {**z, "loss_usd": 0.03, "deploy_usd": 0.03, "deploys": 1}, {})
    assert "累計" not in one + many + deploy
    assert title == "動き：auto_release" and deploy == "デプロイ 1 回（デプロイ代 $0.0300）" and "損失 -$0.2000" in many      # 12-31：デプロイ代は損失に入れず、別に書く
    assert one.endswith("1 回あたりの純利益：+$0.0220") and many.endswith("1 回あたりの純利益：+$1.2000（8 件の平均。合計 +$9.6000）") and "純利益" not in deploy
    assert nl.changes({"x": {"sent": 1}}, {"x": {"sent": 1, "deploy_usd": 1.8}}) == []      # 項目を足した最初の回に、誤って知らせない
