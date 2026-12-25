"""12-26：1 本だけ残して止める仕組み（live/only_units.txt と deploy/stopped.txt）。"""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load(name, rel):
    s = importlib.util.spec_from_file_location(name, ROOT / rel)
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


def test_both_readers_agree(tmp_path, monkeypatch):
    from live import ai_live as a
    r = _load("runner_only_1226", "runner/runner.py")
    (tmp_path / "live").mkdir()
    monkeypatch.setattr(r, "BOTS", tmp_path / "bots")
    monkeypatch.setattr(a, "ROOT", tmp_path)
    assert r.only_units() == a.only_units() == frozenset()          # 無ければ全部動く
    f = tmp_path / "live" / "only_units.txt"
    f.write_text("# 説明\n\nfb_a  # 理由\n fb_b\n", encoding="utf-8")
    assert r.only_units() == a.only_units() == {"fb_a", "fb_b"}


def test_kept_unit_still_has_everything_it_needs():
    f = ROOT / "live" / "only_units.txt"
    if not f.exists():
        return
    for n in {ln.split("#")[0].strip() for ln in f.read_text(encoding="utf-8").splitlines()} - {""}:
        assert (ROOT / "bots" / n / "unit.py").exists() and not (ROOT / "bots" / n / "DISABLED").exists()
    names = {ln.split()[0] for ln in (ROOT / "deploy/stopped.txt").read_text(encoding="utf-8").splitlines() if ln.strip() and not ln.startswith("#")}
    # 残す単位に要るもの：動かす係・成績を写す係・送る係・中継・同期・通知
    assert not names & {"qd-runner-fast.service", "qd-runner-ds.service", "qd-ai-exec.service", "qd-relay.service", "qd-sync.timer", "qd-notify.service"}
