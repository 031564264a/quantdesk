"""12-31（2 つ目の監査の 2.3）：AI の役ごとに、読む決まりが違っていた。
作り手（Codex）は CLAUDE.md の末尾 4,500 字、作り手（DeepSeek）は末尾 3,500 字、判定役は先頭 4,500 字だけで、
作り手には「お金と鍵」が、判定役には「やらないこと」が入っていなかった。3 つの役が同じ 1 枚（agents/rules.md）を全文読むことを確かめる。"""
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SHEET = (ROOT / "agents" / "rules.md").read_text(encoding="utf-8")


def load(rel, name):
    s = importlib.util.spec_from_file_location(name, ROOT / rel)
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


@pytest.mark.parametrize("rel", ["agents_cx/builder.py", "agents_ds/builder.py", "agents_gpt/judge.py"])
def test_every_role_reads_the_whole_sheet(rel):
    c = load(rel, "role_" + rel.split("/")[0]).context()
    assert SHEET in c
    assert "bot を大量に作る" not in c and "1時間 10 個" not in c      # 12-14 の古い方針（agents/objective.md の末尾）は渡さない


def test_small_model_also_reads_the_whole_sheet(monkeypatch):
    m = load("agents_ds/builder.py", "role_small")
    monkeypatch.setattr(m, "API", "http://127.0.0.1:11434/api/chat")
    assert SHEET in m.context() and m.ticket_guide().strip()[-200:] in m.context()


def test_the_sheet_covers_what_the_owner_decided():
    """CLAUDE.md の消してはいけない決まりが、1 枚にも入っている。"""
    law = (ROOT / "CLAUDE.md").read_text(encoding="utf-8")
    for w in ("サンドイッチ", "フロントラン", "オラクル操作", "ミキサー", "賭博", "予測市場", "制裁対象", "0→1 をしない", "自己完結", "停止スイッチ", "live/ai_reviewed.json",
              "live/limits.yaml", "AUTO_RELEASE", "live/bridge_request.json", "live/ai_live.py"):
        assert w in law and w in SHEET, w
    for w in ("本番 bot の起動をしない", "読まない・書かない・表示しない", "prospect.json", "tools/prospect.py", "live/only_units.txt", "0 本で終わってよい", "推測で埋めず"):
        assert w in SHEET, w
    assert len(SHEET) < 3000                                                  # 長くして読まれなくなるのを防ぐ


def test_old_orders_are_gone_from_the_builder():
    s = load("agents_cx/builder.py", "role_cx").SYSTEM
    assert "数打てば当たる" not in s and "1 市場 1 単位で作る" not in s and "skip してよいのは" not in s
    assert "prospect.json" in s and "prospect.json" in load("agents_ds/builder.py", "role_ds").SYSTEM


def test_builders_refuse_a_unit_without_a_ticket(tmp_path):
    m = load("agents_ds/builder.py", "role_gate")
    d = tmp_path / "cx_new"
    d.mkdir()
    (d / "unit.py").write_text("")
    assert "prospect.json" in m.ticket_problems(d)[0]
    p = {"kind": "research", "chain": "base", "copied_from": "なし（数えるだけ）", "measured_at": str(m._prospect().jst_today()), "decision": "watch", "why": "清算を数える"}
    (d / "prospect.json").write_text(json.dumps(p), encoding="utf-8")
    assert m.ticket_problems(d) == []
    (d / "prospect.json").write_text(json.dumps({**p, "kind": "repeat", "decision": "build"}), encoding="utf-8")
    assert m.ticket_problems(d)


def test_codex_builder_does_not_push_without_a_ticket(monkeypatch, tmp_path):
    """実際の流れで：票の無い単位は、試運転も push もせずに断る。"""
    m, seen = load("agents_cx/builder.py", "role_cx_flow"), []
    addr = "0x" + "12" * 20
    (tmp_path / "bots").mkdir()
    (tmp_path / "notes" / "earners").mkdir(parents=True)
    out = {"kind": "new_unit", "name": "cx_test_unit", "why": "a", "earner_evidence": addr, "files": {"unit.py": "INTERVAL_SEC = 300\n", "manifest.yaml": "a: 1\n"}}
    monkeypatch.setattr(m, "ROOT", tmp_path)
    monkeypatch.setattr(m, "fable_active", lambda: False)
    monkeypatch.setattr(m, "COOL", tmp_path / "none")
    monkeypatch.setattr(m, "slot", lambda: (True, ""))
    monkeypatch.setattr(m, "context", lambda: "")
    monkeypatch.setattr(m, "log", seen.append)
    monkeypatch.setattr(m, "market_addrs", lambda: [addr])
    monkeypatch.setattr(m, "liq_earners", lambda: [])
    monkeypatch.setattr(m, "no_edge_notes", lambda: [])
    monkeypatch.setattr(m.GPT, "codex_ready", lambda: True)
    monkeypatch.setattr(m.GPT, "ask_codex", lambda t: (json.dumps(out), {}))
    monkeypatch.setattr(m.DS, "blocked_by_disabled", lambda n: False)
    monkeypatch.setattr(m.DS, "check_code", lambda s: [])
    ran, gits = [], []
    monkeypatch.setattr(m.DS, "dry_run", lambda d: (ran.append(d), (False, "x"))[1])
    monkeypatch.setattr(m.DS, "git", lambda *a: gits.append(a))
    monkeypatch.setenv("BUILDER_LEGACY", "1")
    m.main()
    assert seen[-1]["result"] == "rejected" and "prospect.json" in seen[-1]["reason"][0], seen
    assert not ran and not any(a[0] in ("add", "push") for a in gits) and not (tmp_path / "bots" / "cx_test_unit").exists()
