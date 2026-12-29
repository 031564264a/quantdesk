"""fb_liq_aave3_scroll：借金 0 の人を枠から外す・あふれるときは借金のある人を先に残す・古い側を 1 回だけ読み直す（12-25）。

なぜ：サーバーの 12-25 12:25 の数字は accounts_known 12,000（枠いっぱい）・with_debt 575・debt_total_usd 45,482 で、
市場の借入（約 17.6 万ドル）の 26% しか見えていなかった。枠は「新しい順」に残すので、古いログで見つけた本当の借り手が落ちていた。
ネットワークなし。
"""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load():
    spec = importlib.util.spec_from_file_location("fb_liq_aave3_scroll_unit_z", ROOT / "bots" / "fb_liq_aave3_scroll" / "unit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def A(n):
    return "0x%040x" % n


def test_zero_debt_accounts_leave_the_table(monkeypatch):
    u = load()
    state = {"unit": 10 ** 8, "borrowers": {A(i): i for i in range(1, 7)}, "acct": {}}
    debts = {A(1): (5000.0, 1.2), A(2): None, A(3): None, A(4): (200.0, 0.99), A(5): None, A(6): (50.0, 2.0)}
    monkeypatch.setattr(u, "read_accounts", lambda st, bs: {b: debts[b] for b in bs})
    res = {}
    bad = u.unhealthy(state, res)
    assert set(state["borrowers"]) == {A(1), A(4), A(6)} and set(state["acct"]) == {A(1), A(4), A(6)}
    assert res["accounts_known"] == 3 and res["with_debt"] == 3 and res["dropped_zero"] == 3 and res["debt_total_usd"] == 5250
    assert [x[0] for x in bad] == [A(4)]
    u.unhealthy(state, res)                     # 2 回目も数は変わらない
    assert res["dropped_zero"] == 3 and res["with_debt"] == 3


def test_overflow_keeps_accounts_with_debt_and_rescans_once(monkeypatch):
    u = load()
    monkeypatch.setattr(u, "MAX_BORROWERS", 4)
    monkeypatch.setattr(u, "get_logs", lambda frm, to, timeout=30: [])
    asked = []
    monkeypatch.setattr(u, "parse_logs", lambda logs: (asked.append(1) or {}, []))
    done = {"back_floor": 0}
    u.apply_seed(done, {})                      # 名簿はもう入れてある（12-27：印は文字数ではなく中身）
    # 古い（ブロック 1・2）が借金あり、新しい 4 人はまだ読んでいない
    state = {"borrowers": {A(1): 1, A(2): 2, A(3): 30, A(4): 40, A(5): 50, A(6): 60}, "acct": {A(1): (900.0, 1.5), A(2): (10.0, 1.1)},
             "fwd": 1000, "back": 10, "back_floor": 0, "back_chunk": 125, "seed_n": done["seed_n"]}
    u.scan(state, 1000 + u.LOG_LAG, {})
    assert state["rescan_1225"] == 1 and state["back"] < 1000 and state["back"] > 10      # 古い側を頭から読み直し始めた
    assert set(state["borrowers"]) == {A(1), A(2), A(6), A(5)}                           # 借金のある 2 人は古くても残る
    back = state["back"]
    u.scan(state, 1000 + u.LOG_LAG, {})
    assert state["back"] <= back and state["rescan_1225"] == 1                          # 2 回目は頭に戻さない
