"""12-25 meta（P219）：直前のブロックでの再現がプラスになった市場だけを、本番 bot の市場の表に足す。"""
import importlib.util
import json
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
EV = {"tx": "0x1", "coll": "0xa", "debt": "0xb", "user": "0xc", "debt_amt": 5, "block": 9}
CARD = {"id": "liq_aave_fork:x", "template": "liq_aave_fork", "status": "ready", "chain": "base", "evidence": [EV]}
TPL = {"target_file": "targets.json", "status": "ready"}


@pytest.fixture
def m(tmp_path, monkeypatch):
    if "fcntl" not in sys.modules:
        try:
            import fcntl  # noqa: F401
        except ImportError:
            monkeypatch.setitem(sys.modules, "fcntl", types.ModuleType("fcntl"))
    s = importlib.util.spec_from_file_location("cardfill_replay", ROOT / "agents" / "cardfill.py")
    mod = importlib.util.module_from_spec(s)
    s.loader.exec_module(mod)
    monkeypatch.setattr(mod, "ROOT", tmp_path)
    monkeypatch.setattr(mod, "ST", tmp_path)
    monkeypatch.setattr(mod, "LOG", tmp_path / "log.jsonl")
    mod.calls = []
    monkeypatch.setattr(mod, "git", lambda *a: (mod.calls.append(a), types.SimpleNamespace(returncode=0))[1])
    (tmp_path / "targets.json").write_text("{}")
    (tmp_path / "live" / "prospects").mkdir(parents=True)
    (tmp_path / "live" / "prospects" / "base@x.json").write_text("{}")      # 見込みの票がある市場
    return mod


@pytest.mark.parametrize("results,want", [([], "unconfirmed"), (["unavailable"], "unconfirmed"), (["revert", "unavailable"], "unconfirmed"),
                                          (["revert"], "rejected"), (["positive"], "pushed"), (["revert", "positive"], "pushed")])
def test_only_a_positive_replay_is_pushed(m, tmp_path, monkeypatch, results, want):
    monkeypatch.setitem(m.CHECKS, "liq_aave_fork", (lambda *a: ([], {"pool": "0xp"}), lambda *a: [{"tx": "0x1", "result": r} for r in results]))
    assert m._apply(CARD, TPL, {"kind": "fill", "key": "base@x", "entry": {}}, "auto") is True
    assert json.loads((tmp_path / "log.jsonl").read_text(encoding="utf-8").splitlines()[-1])["result"] == want
    pushed = any("push" in c for c in m.calls)
    assert pushed == (want == "pushed") == ("base@x" in json.loads((tmp_path / "targets.json").read_text()))


def test_a_market_without_a_prospect_ticket_is_not_added(m, tmp_path, monkeypatch):
    """12-31 オーナー決定：再現がプラスでも、見込みの票が無い市場は本番 bot の表に足さない（rejected にはしない＝票が付いたら試せる）。"""
    monkeypatch.setitem(m.CHECKS, "liq_aave_fork", (lambda *a: ([], {"pool": "0xp"}), lambda *a: [{"tx": "0x1", "result": "positive"}]))
    assert m._apply(CARD, TPL, {"kind": "fill", "key": "base@noticket", "entry": {}}, "auto") is True
    last = json.loads((tmp_path / "log.jsonl").read_text(encoding="utf-8").splitlines()[-1])
    assert last["result"] == "unconfirmed" and "見込みの票" in last["reason"][0]
    assert json.loads((tmp_path / "targets.json").read_text()) == {} and not any("push" in c for c in m.calls)


def test_card_without_evidence_waits(m, tmp_path):
    (tmp_path / "agents" / "templates" / "code").mkdir(parents=True)
    (tmp_path / "agents" / "templates" / "code" / "registry.json").write_text(json.dumps({"liq_aave_fork": TPL}))

    def cards(*cs):
        (tmp_path / "cards.json").write_text(json.dumps({"cards": list(cs)}))
    cards({**CARD, "id": "none", "evidence": []}, {**CARD, "id": "half", "evidence": [{"tx": "0x1", "block": 9}]}, CARD)
    assert m.pick_card()[0]["id"] == CARD["id"]
    cards({**CARD, "evidence": None})
    assert m.pick_card() == (None, None)
