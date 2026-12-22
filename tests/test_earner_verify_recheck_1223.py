"""P140：推定額（24 時間の移動合計）が動いただけで、確かめたばかりの稼ぎ手を読み直さない。"""
import importlib.util
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load(tmp_path, claims):
    spec = importlib.util.spec_from_file_location("verify_1223", ROOT / "bots/u_earner_verify/unit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    m.EARNERS = tmp_path
    for i, (name, claim) in enumerate(claims.items()):
        (tmp_path / name).write_text(f"# base 0x{i:040x}\n- 直近24時間：3 回、推定利益 {claim} ドル\n- 証拠の取引：0x{i:064x}\n", encoding="utf-8")
    return m


def names(m, done):
    return [x["note"] for x in m.read_notes(done)]


def rec(mod, verdict, age, claim=1.0, **kw):
    return dict({"claim": claim, "verdict": verdict, "t": time.time() - age, "m": mod.METHOD}, **kw)


def test_claim_change_waits(tmp_path):
    m = load(tmp_path, {"a.md": 900.0})
    assert names(m, {"a.md": rec(m, "plausible", 600)}) == []
    assert names(m, {"a.md": rec(m, "plausible", 90000)}) == ["a.md"]
    assert names(m, {"a.md": rec(m, "no_profit", 600)}) == []
    assert names(m, {"a.md": rec(m, "no_profit", 7 * 3600)}) == ["a.md"]


def test_same_claim_is_not_reread(tmp_path):
    m = load(tmp_path, {"a.md": 1.0})
    assert names(m, {"a.md": rec(m, "plausible", 90000)}) == []


def test_old_method_and_connection_error_still_retry(tmp_path):
    m = load(tmp_path, {"a.md": 900.0})
    assert names(m, {"a.md": rec(m, "plausible", 600, m=m.METHOD - 1)}) == ["a.md"]
    assert names(m, {"a.md": rec(m, "unverified", 4000, conn_err=True)}) == ["a.md"]


def test_never_checked_comes_first(tmp_path):
    m = load(tmp_path, {"big.md": 900.0, "new.md": 0.1})
    assert names(m, {"big.md": rec(m, "plausible", 90000)}) == ["new.md", "big.md"]


def test_harvest_runs_only_in_the_15_minute_slot():
    line = [x for x in (ROOT / "deploy/qd-sync.sh").read_text(encoding="utf-8").splitlines() if "harvest_earners.py" in x]
    assert len(line) == 1 and line[0].startswith("[ $SLOT = 0 ] || ")
