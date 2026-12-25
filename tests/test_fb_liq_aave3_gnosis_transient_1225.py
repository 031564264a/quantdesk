"""fb_liq_aave3_gnosis：借りて同じ取引で返す人を借り手に入れない・借金 0 の人を枠から外す（12-25）。

なぜ：Gnosis の Aave v3 は、同じ取引で Borrow と Repay が対になる人が 1,000 ブロックに 1,925 組いた（公開 RPC で数えた）。
サーバーの 4 回目の数字は accounts_known 3,000・with_debt 0・debt_total_usd 0 で、本当の借り手（借入 約 891 万ドル）が 1 人も読めていなかった。
ネットワークなし。
"""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load():
    spec = importlib.util.spec_from_file_location("fb_liq_aave3_gnosis_unit", ROOT / "bots" / "fb_liq_aave3_gnosis" / "unit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def A(n):
    return "0x%040x" % n


def lg(topic0, user, tx, blk=100):
    w = lambda a: "0x" + "00" * 12 + a[2:]
    return {"topics": [topic0, w(A(1)), w(user), w(A(0))], "data": "0x" + "00" * 160, "blockNumber": hex(blk), "transactionHash": tx}


def test_same_tx_borrow_repay_is_not_a_borrower():
    u = load()
    logs = [lg(u.T_BORROW_V3, A(10), "0xaa"), lg(u.T_REPAY_V3, A(10), "0xaa"),          # 借りて同じ取引で返す → 入れない
            lg(u.T_BORROW_V3, A(11), "0xbb", 101),                                      # 借りただけ → 入れる
            lg(u.T_REPAY_V3, A(12), "0xcc", 102),                                       # 返しただけ（借金が残っているかもしれない）→ 入れる
            lg(u.T_BORROW_V3, A(13), "0xdd", 103), lg(u.T_BORROW_V3, A(13), "0xdd", 103), lg(u.T_REPAY_V3, A(13), "0xdd", 103),   # 2 回借りて 1 回返す → 入れる
            lg(u.T_BORROW_V3, A(10), "0xee", 104), lg(u.T_REPAY_V3, A(14), "0xee", 104)]  # 同じ取引でも別の人どうしは対にしない
    b, liqs = u.parse_logs(logs)
    assert liqs == []
    assert set(b) == {A(10), A(11), A(12), A(13), A(14)}
    assert b[A(10)] == 104                      # 0xaa の分（ブロック 100）は数えていない
    only = u.parse_logs(logs[:2])[0]
    assert only == {}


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
