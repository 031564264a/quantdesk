"""12-24 meta（P187）：Fable の作り手に、カードの相手のノートの本文を渡す・同じカードを 24 時間に 1 回だけ聞く。"""
import importlib.util
import json
import os
import types
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CARDS = [{"id": "liq:x", "status": "ready"}, {"id": "earner:a", "status": "needs_template", "note": "notes/earners/base-0xaa.md"},
         {"id": "earner:b", "status": "needs_template", "note": "notes/earners/gone.md"}]


def load(tmp_path, monkeypatch):
    s = importlib.util.spec_from_file_location("ds_builder_card", ROOT / "agents_ds" / "builder.py")
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    (tmp_path / "notes" / "earners").mkdir(parents=True)
    (tmp_path / "notes" / "earners" / "base-0xaa.md").write_text("# base 0x" + "a" * 40 + "\n証拠の取引：0x" + "b" * 64, encoding="utf-8")
    (tmp_path / "CLAUDE.md").write_text("x", encoding="utf-8")
    monkeypatch.setattr(m, "ROOT", tmp_path)
    monkeypatch.setattr(m, "LOG", tmp_path / "log.jsonl")
    return m


def test_note_body_is_given_and_stays_inside_earners(tmp_path, monkeypatch):
    m = load(tmp_path, monkeypatch)
    assert "0x" + "a" * 40 in m.card_note(CARDS[1]) and "0x" + "b" * 64 in m.card_note(CARDS[1])
    assert m.card_note(CARDS[2]) == "" and m.card_note({"id": "x"}) == ""
    assert m.card_note({"note": "CLAUDE.md"}) == "" and m.card_note({"note": "notes/earners/../../CLAUDE.md"}) == ""


def test_each_card_is_asked_once_a_day(tmp_path, monkeypatch):
    m = load(tmp_path, monkeypatch)
    seen = []
    monkeypatch.setenv("DS_ROUND", "")
    monkeypatch.setenv("DS_CARD", "")
    monkeypatch.setattr(m, "LLM_NAME", "fable")
    monkeypatch.setattr(m, "git", lambda *a: None)
    monkeypatch.setattr(m, "main", lambda: seen.append((os.environ["DS_CARD"], os.environ["DS_ROUND"])))
    fake = types.SimpleNamespace(run=lambda *a: False)
    monkeypatch.setattr(m.importlib.util, "spec_from_file_location", lambda *a: types.SimpleNamespace(loader=types.SimpleNamespace(exec_module=lambda x: None)))
    monkeypatch.setattr(m.importlib.util, "module_from_spec", lambda s: fake)
    (tmp_path / "wiki" / "status").mkdir(parents=True)
    (tmp_path / "wiki" / "status" / "cards.json").write_text(json.dumps({"cards": CARDS}), encoding="utf-8")
    for _ in range(4):
        m.run_rounds()
    assert [c for c, _ in seen] == ["earner:a", "earner:b"]
    assert "0x" + "a" * 40 in seen[0][1]
    old = json.dumps({"ts": time.time() - 90000, "stage": "card", "card": "earner:a"})
    (tmp_path / "log.jsonl").write_text(old + "\n", encoding="utf-8")
    assert m.next_card(CARDS)["id"] == "earner:a"
