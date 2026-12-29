"""12-25 15:00 判定役：借り手の枠（MAX_BORROWERS）があふれた時、借金のある人から先に残す。落ちた人を拾うため、さかのぼりを 1 回だけ戻す。

なぜ：fb_liq_hypurrfi_hyperevm は、枠があふれた前後で見えている借金が 1,033,981 → 534,850 ドルに減っていた（サーバーの成績表、12-25 09:54 → 11:20）。
ネットワークなし。
"""
import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def A(n):
    return "0x%040x" % n


@pytest.fixture(params=["fb_liq_hypurrfi_hyperevm", "fb_liq_aavefork_sake_soneium"])
def u(request):
    spec = importlib.util.spec_from_file_location(request.param + "_cap", ROOT / "bots" / request.param / "unit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_real_debt_stays_when_the_table_overflows(u, monkeypatch):
    monkeypatch.setattr(u, "MAX_BORROWERS", 3)
    monkeypatch.setattr(u, "get_logs", lambda *a, **k: [])
    big = u.HOT_MIN_USD
    # A1：古いが借金が大きい。A2：新しいが借金 0。A3：まだ読んでいない。A4：小口で新しい。A5：古くて借金あり
    state = {"borrowers": {A(1): 10, A(2): 900, A(3): 500, A(4): 800, A(5): 20}, "acct": {A(1): (big * 9, 1.2), A(2): None, A(4): (big / 10, 1.5), A(5): (big, 1.1)},
             "fwd": 1000, "back": 5, "back_floor": 5, "cut_undone": 1, "seed_n": u.seed_id() if hasattr(u, "seed_id") else len(getattr(u, "SEED_HEX", ""))}
    u.scan(state, 1000, {"fail_kind": {}, "errors": 0})
    assert set(state["borrowers"]) == {A(1), A(5), A(3)}


def test_the_back_scan_goes_back_once(u):
    state = {"back": 0, "seed_n": 7}
    u.undo_cut(state)
    assert state["back"] == u.CUT_FROM and "seed_n" not in state
    state["back"] = 3
    u.undo_cut(state)
    assert state["back"] == 3                      # 2 回目は戻さない
    ahead = {"back": u.CUT_FROM + 5, "seed_n": 7}
    u.undo_cut(ahead)
    assert ahead["back"] == u.CUT_FROM + 5 and ahead["seed_n"] == 7      # まだそこまで読んでいなければ触らない
    new = {}
    u.undo_cut(new)
    assert "back" not in new
