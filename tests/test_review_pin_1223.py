"""12-23 paper-judge（P144）：審査した版と違う契約はデプロイしない。"""
import hashlib
import json
from pathlib import Path

from live import ai_live as al

ROOT = Path(__file__).resolve().parents[1]


def test_pin_blocks_only_changed_contracts(tmp_path, monkeypatch):
    src = "contract A {}\n"
    (tmp_path / "live").mkdir()
    (tmp_path / "live" / "ai_reviewed.json").write_text(json.dumps(
        {"pinned": "読んだ sha256:" + hashlib.sha256(src.encode()).hexdigest() + "、", "old": "sha256 116797451fd2…"}), encoding="utf-8")
    monkeypatch.setattr(al, "ROOT", tmp_path)
    assert not al.changed_after_review("pinned", src)
    assert al.changed_after_review("pinned", src + "// x")
    assert not al.changed_after_review("old", src) and not al.changed_after_review("none", src)      # 版を書いていない審査は今までどおり


def test_deploy_skips_a_changed_contract(tmp_path, monkeypatch):
    d = tmp_path / "bots" / "u1" / "live"
    d.mkdir(parents=True)
    (d / "live.yaml").write_text("chains: [base]\n", encoding="utf-8")
    (tmp_path / "live").mkdir()
    (tmp_path / "live" / "ai_reviewed.json").write_text(json.dumps({"u1": "sha256:" + "0" * 64}), encoding="utf-8")
    monkeypatch.setattr(al, "ROOT", tmp_path)
    monkeypatch.setattr(al, "ready", lambda r: "key")
    monkeypatch.setattr(al, "load_limits", lambda: {})
    monkeypatch.setattr(al, "jload_strict", lambda p: {})
    monkeypatch.setattr(al, "gate", lambda u, b=None: (True, [], {"chains": ["base"], "src": "contract A {}"}))
    monkeypatch.setattr(al, "finish", lambda r, *a, **k: r)

    def boom(*a, **k):
        raise AssertionError("デプロイに進んだ")
    monkeypatch.setattr(al, "send_tx", boom)
    rep = al.deploy(compile_fn=boom)
    assert "審査の後に変わった" in rep["units"]["u1"]["base"]


def test_pinned_reviews_match_the_repo():
    """載せた版と今の契約が違えば、ここで気づく（デプロイ前の単位だけが対象になる）。"""
    rv = json.loads((ROOT / "live" / "ai_reviewed.json").read_text(encoding="utf-8"))
    src = (ROOT / "bots" / "fb_liq_midnight_base" / "live" / "Contract.sol").read_text(encoding="utf-8")
    assert "sha256:" in rv["fb_liq_midnight_base"] and not al.changed_after_review("fb_liq_midnight_base", src)
