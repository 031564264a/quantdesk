"""12-30：取り消しの後の 60 秒の休みは、次の依頼の見込みが「取り消しのガス代 × 20」以上なら待たない（notes/2026-12-30-2330-comet-discount.md）。
小さい依頼・続けて 4 回の取り消し・結果が分からないとき・自分の送り方を持つ単位は、今までどおり休むことも確かめる。"""
import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
_s = importlib.util.spec_from_file_location("t_crowd_fee_base", ROOT / "tests" / "test_crowd_fee_1230.py")
C = importlib.util.module_from_spec(_s)
_s.loader.exec_module(C)
S, G = C.S, C.G
UNIT, CTR = "fb_auction_comet_multi", C.CTR


def _world(tmp_path, monkeypatch, unit=UNIT, chain="avalanche", status="0x0"):
    over = {"eth_getTransactionReceipt": status and {"status": status, "blockNumber": "0x10", "gasUsed": hex(100_000), "effectiveGasPrice": hex(100 * G), "logs": []}}
    m, now, sent, calls = S._setup(tmp_path, monkeypatch, units=((unit, chain, CTR),),
                                   over={"eth_feeHistory": C.IDLE, "eth_getBlockByNumber": {"baseFeePerGas": hex(100 * G), "gasLimit": hex(80_000_000)},
                                         "eth_estimateGas": hex(1_500_000), "eth_getBalance": hex(10 ** 20)})
    (tmp_path / "live" / "limits.yaml").write_text("x_per_tx_usd: 5\nn_daily_loss_usd: 20\nmax_gas_gwei: {avalanche: 570, base: 570}\n")
    monkeypatch.setattr(m, "ASYNC_RECEIPT", False)
    monkeypatch.setattr(m, "native_usd", lambda c: C.NPX)
    monkeypatch.setattr(m, "wait_receipt", lambda chain, h, tries=60: over["eth_getTransactionReceipt"] or None)
    monkeypatch.setattr(m, "no_trap_check", lambda chain, to, data, cost, fee, logs: (True, "", 100 - cost))
    return m, now, sent, over


def _ask(m, monkeypatch, unit, now, n, net, chain="avalanche"):
    sel = m.selector_of(S.B.GOOD, "liquidate")
    monkeypatch.setattr(m, "board", lambda: {unit: {"last_ok": now - 0.2, "totals": {"positive_verified": 1},
                        "latest": {"intents": [{"chain": chain, "data": sel + "00" * 31 + f"{n:02x}" + "00" * 64, "why": f"Comet 0xabc 純益 {net} ドル"}]}}})


def _go(m, monkeypatch, now, n, net, unit=UNIT, chain="avalanche"):
    _ask(m, monkeypatch, unit, now, n, net, chain)
    return S._run(m, now)


FEE = 100_000 * 100 * G / 1e18 * C.NPX          # 取り消し 1 回のガス代（約 0.059 ドル）


def test_a_big_one_does_not_wait_after_a_cheap_revert(tmp_path, monkeypatch):
    m, now, sent, over = _world(tmp_path, monkeypatch)
    _go(m, monkeypatch, now, 1, 50.0)
    assert len(sent) == 1 and m._BAD[UNIT][0] == 1 and m._BAD[UNIT][1] == pytest.approx(FEE, abs=1e-6)
    _go(m, monkeypatch, now + 1, 2, round(FEE * 19, 3))                     # 見込みが 20 倍に届かない：今までどおり休む
    assert len(sent) == 1
    over["eth_getTransactionReceipt"] = {**over["eth_getTransactionReceipt"], "status": "0x1"}
    _go(m, monkeypatch, now + 2, 3, round(FEE * 21, 3))                     # 20 倍以上：待たない
    assert len(sent) == 2 and UNIT not in m._BAD
    _go(m, monkeypatch, now + 3, 4, 0.5)                                    # 成功した後は、休みは終わり。成功した送信から 3 秒
    assert len(sent) == 2
    _go(m, monkeypatch, now + 5.5, 5, 0.5)
    assert len(sent) == 3


def test_four_in_a_row_then_rest(tmp_path, monkeypatch):
    m, now, sent, _ = _world(tmp_path, monkeypatch)
    for i in range(10):
        _go(m, monkeypatch, now + i, i + 1, 500.0)
    assert len(sent) == m.BAD_MAX == 4                                      # 続けて 4 回取り消されたら、見込みが大きくても休む
    _go(m, monkeypatch, now + 3 + 59, 20, 500.0)
    assert len(sent) == 4
    _go(m, monkeypatch, now + 3 + 61, 21, 500.0)                            # 60 秒たてば 1 本。また取り消されたら、また休む
    _go(m, monkeypatch, now + 3 + 63, 22, 500.0)
    assert len(sent) == 5 and m._BAD[UNIT][0] == 5
    assert sum(d["loss_usd"] for k, d in m.ledger()[0].items() if not k.startswith("_")) == pytest.approx(5 * FEE, abs=1e-5)      # 損の数え方は変わらない
    _go(m, monkeypatch, now + 3 + 61 + m.BAD_FORGET + 1, 23, 500.0)         # 10 分空けば、数え直す
    assert m._BAD[UNIT][0] == 1


def test_unknown_result_rests_as_before(tmp_path, monkeypatch):
    m, now, sent, _ = _world(tmp_path, monkeypatch, status=None)
    _go(m, monkeypatch, now, 1, 50.0)
    _go(m, monkeypatch, now + 5, 2, 5000.0)
    assert len(sent) == 1
    _go(m, monkeypatch, now + 61, 3, 50.0)
    assert len(sent) == 2


def test_units_with_their_own_way_rest_as_before(tmp_path, monkeypatch):
    m = S.B._load(tmp_path, monkeypatch)
    it = {"why": "純益 1000 ドル"}
    assert not m.worth_now("fb_liq_t_avax", it)                             # 覚えが無い（再起動の後）：休む
    for unit in [sorted(m.EV_UNITS)[0], sorted(m.BURST)[0], sorted(m.PRIVATE)[0], sorted(m.feed_burst.FEED_BURST)[0], "fb_liq_t_avax"]:
        m.note_rest(unit, False, True, 0.01, 1000.0)
        assert m.worth_now(unit, it) == (unit == "fb_liq_t_avax"), unit


def test_last_send_never_goes_later_than_the_state(tmp_path, monkeypatch):
    m = S.B._load(tmp_path, monkeypatch)
    assert m.last_send("u", {}) == 0 and m.last_send("u", {"u": 57.0}) == 57.0
    m.note_rest("u", False, True, 0.01, 0.0)
    m.note_rest("u", True, True, 0.01, 10.0)                                # 休みの間（57 秒まで）に送って成功した
    assert m.last_send("u", {"u": 57.0}) == 10.0 and m.last_send("u", {"u": 5.0}) == 5.0
    m.note_rest("u", False, True, 0.01, 20.0)
    assert m.last_send("u", {"u": 77.0}) == 77.0


def test_the_discount_unit_is_quick_after_success(tmp_path, monkeypatch):
    m, now, sent, _ = _world(tmp_path, monkeypatch, status="0x1")
    _go(m, monkeypatch, now, 1, 50.0)
    _go(m, monkeypatch, now + 2, 2, 50.0)
    assert len(sent) == 1
    _go(m, monkeypatch, now + 3.5, 3, 50.0)
    assert len(sent) == 2


# ---- 12-31：単位 1 本の 1 日の損の上限（2 つ目の監査の 4.2）----

def test_one_unit_cannot_use_up_the_day(tmp_path, monkeypatch):
    """前は 1 本ごとの枠が無く、1 本の失敗の繰り返しで、全部の bot の枠（1 日 20 ドル）を使い切れた。"""
    m, now, sent, over = _world(tmp_path, monkeypatch)
    monkeypatch.setattr(m, "UNIT_DAY_USD", 2.5 * FEE)
    for i in range(6):
        _go(m, monkeypatch, now + 61 * i, i + 1, 0.5)                        # 小さい依頼が、60 秒おきに取り消され続ける
    assert len(sent) == 3                                                   # 3 回目で枠に届き、その日はもう送らない
    lost = 3 * FEE
    assert m.ledger()[1]["unit_net_usd"][UNIT] == pytest.approx(-lost, abs=1e-5)
    over["eth_getTransactionReceipt"] = {**over["eth_getTransactionReceipt"], "status": "0x1"}
    _go(m, monkeypatch, now + 61 * 7, 20, round(m.BAD_MUL * lost * 0.9, 3))
    assert len(sent) == 3
    _go(m, monkeypatch, now + 61 * 8, 21, round(m.BAD_MUL * lost * 1.1, 3))     # 損の 20 倍を超える大きい機会は送る
    assert len(sent) == 4


def test_other_units_are_not_stopped_and_profit_counts(tmp_path, monkeypatch):
    m = S.B._load(tmp_path, monkeypatch)
    small = {"why": "純益 0.5 ドル"}
    assert m.UNIT_DAY_USD == 3.0 and m.unit_spent({}, "a", small) is None
    t = {"unit_net_usd": {"a": -3.2, "b": -2.9, "c": 40.0}}
    assert "3.20 ドル" in m.unit_spent(t, "a", small)
    assert [m.unit_spent(t, u, small) for u in ("b", "c", "d")] == [None] * 3
    assert m.unit_spent(t, "a", {"why": "純益 64 ドル"}) is None and m.unit_spent(t, "a", {"why": "純益 63.9 ドル"})


def test_the_unit_table_survives_two_writers(tmp_path, monkeypatch):
    """帳簿は増分を足して合わせる。同時に別の道が書いても、単位の差し引きは消えない。"""
    m, now, sent, _ = _world(tmp_path, monkeypatch)
    _go(m, monkeypatch, now, 1, 50.0)
    _go(m, monkeypatch, now + 61, 2, 50.0)
    day = m.ledger()[1]
    assert day["unit_net_usd"] == {UNIT: pytest.approx(-2 * FEE, abs=1e-5)} and day["loss_usd"] == pytest.approx(2 * FEE, abs=1e-5)


# ---- 12-31：小さい送信が使ってよい、1 日の枠の割合 ----

def test_small_ones_leave_most_of_the_day_for_the_big_ones(tmp_path, monkeypatch):
    m = S.B._load(tmp_path, monkeypatch)
    lim = {"n_daily_loss_usd": 20}
    monkeypatch.setattr(m, "others_loss", lambda: 2.0)
    ask = lambda net, cost, lost, dep=0.0: m.small_share(net, cost, {"loss_usd": lost, "deploy_usd": dep}, lim)  # noqa: E731
    assert ask(14.9, 0.5, 2.5) is None and "25%" in ask(14.9, 0.5, 2.51)       # ほかの bot の 2 ドルと、この 1 本の費用を合わせて 5 ドル＝20 ドルの 25% まで
    assert ask(30, 1.5, 11.5) is None and "75%" in ask(99, 1.5, 11.51)         # 30 ドル以上 100 ドル未満は 75% まで
    assert ask(100, 5, 12.9) is None                                         # 100 ドル以上は満額（この前にある 1 日の上限の確かめは今までどおり）
    assert ask(15, 0.5, 11) is None and ask(50, 0.5, 17) is None             # 額が小さくても、費用の 30 倍・100 倍に届けば大きいものと同じ扱い
    assert ask(0.01, 0.02, 17) is None and "25%" in ask(0.01, 0.0201, 17)      # 費用が 2 セントまでのものは止めない
    assert ask(5, 0.5, 6.0, dep=4.0) is None                                  # デプロイ代は数えない


def test_the_small_share_is_checked_before_sending(tmp_path, monkeypatch):
    m, now, sent, _ = _world(tmp_path, monkeypatch, status="0x1")
    monkeypatch.setattr(m, "others_loss", lambda: 5.5)
    monkeypatch.setattr(m, "no_trap_check", lambda chain, to, data, cost, fee, logs: (True, "", 12.0))
    r = _go(m, monkeypatch, now, 1, 12.0)
    assert not sent and "25%" in r["skipped"][f"{UNIT}@avalanche"]
    monkeypatch.setattr(m, "no_trap_check", lambda chain, to, data, cost, fee, logs: (True, "", 120.0))
    _go(m, monkeypatch, now + 5, 2, 120.0)
    assert len(sent) == 1
