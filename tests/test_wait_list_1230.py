"""12-30：送る係が、結果待ち・間隔・混んでいて入れない値段・読み取りの失敗で見送った清算の依頼を、最大 30 秒取っておいて確かめ直す（notes/2026-12-30-0345-price-not-speed.md）。
前は捨てていた。単位は同じ借り手を 30〜60 秒に 1 回しか頼まないので、急落の日に同時に割れた 2 人目からは、次に頼まれる前に終わっていた。"""
import importlib.util
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_s = importlib.util.spec_from_file_location("t_crowd_base", ROOT / "tests" / "test_crowd_fee_1230.py")
C = importlib.util.module_from_spec(_s)
_s.loader.exec_module(C)
S, G, CTR = C.S, C.G, C.CTR
A, B = "fb_liq_a_avax", "fb_liq_b_avax"


def _data(m, n):
    return m.selector_of(S.B.GOOD, "liquidate") + "00" * 31 + f"{n:02x}" + "00" * 64


def _it(m, n, who, net=1.0, chain="avalanche", **kw):
    return {"chain": chain, "data": _data(m, n), "why": f"0x{who * 8} 純益 {net} ドル", **kw}


def _board(m, monkeypatch, now, its):
    """its：{単位: [依頼]}。単位がもう一度回った後の成績表（依頼は、出した回にだけ載る）。"""
    monkeypatch.setattr(m, "board", lambda: {u: {"last_ok": now - 0.5, "totals": {"positive_verified": 1}, "latest": {"intents": x}} for u, x in its.items()})


def _world(tmp_path, monkeypatch, units=(A, B), hist=C.IDLE, chain="avalanche"):
    return C._world(tmp_path, monkeypatch, tuple((u, chain, CTR) for u in units), hist, "x_per_tx_usd: 5\nn_daily_loss_usd: 20\nmax_gas_gwei: {avalanche: 570, base: 570}\n")


def _go(m, now):
    return m.execute(signer_cls=lambda k: object(), now=now)


def test_second_borrower_waits_for_the_receipt_and_is_sent(tmp_path, monkeypatch):
    m, now, sent, _ = _world(tmp_path, monkeypatch)
    gate, real = threading.Event(), m.wait_receipt
    monkeypatch.setattr(m, "wait_receipt", lambda c, h, tries=60: (gate.wait(20), real(c, h, tries))[1])
    monkeypatch.setattr(m, "ASYNC_RECEIPT", True)
    try:
        _board(m, monkeypatch, now, {A: [_it(m, 1, "a", 9.0)], B: [_it(m, 2, "b", 5.0)]})
        r = _go(m, now)
        assert len(sent) == 1 and "結果を待っている" in r["skipped"][B + "@avalanche"]
        _board(m, monkeypatch, now + 2, {A: [], B: []})             # 単位は次の回に進み、依頼はもう載っていない
        assert _go(m, now + 2)["skipped"] == {B + "@avalanche": "同じチェーンの前の取引の結果を待っている"} and len(sent) == 1
        gate.set()
        S._wait(lambda: m._DONE)
        _go(m, now + 6)
        S._wait(lambda: len(sent) == 2 and m._DONE)
        assert sent[1][3] == _data(m, 2)
        row = _go(m, now + 7)["sent"][0]
        assert row["unit"] == B and row["stage_ms"]["waited_ms"] >= 0 and not m._WAIT
        assert len(sent) == 2                                       # 同じ依頼は 2 度送らない
    finally:
        gate.set()


def test_kept_only_30s_and_replaced_by_a_newer_one(tmp_path, monkeypatch):
    m, now, sent, _ = _world(tmp_path, monkeypatch, units=(A,))
    busy = [True]
    monkeypatch.setattr(m, "chain_busy", lambda c: busy[0])
    _board(m, monkeypatch, now, {A: [_it(m, 1, "a"), _it(m, 2, "b")]})
    _go(m, now)
    assert len(m._WAIT) == 2
    _board(m, monkeypatch, now + 5, {A: [_it(m, 3, "a")]})          # a の新しい依頼が来た → 古い a は捨てる
    _go(m, now + 5)
    assert sorted(k[2] for k in m._WAIT) == [_data(m, 2), _data(m, 3)]
    _board(m, monkeypatch, now + 32, {A: []})
    _go(m, now + 32)
    assert [k[2] for k in m._WAIT] == [_data(m, 3)]                 # b は 30 秒を過ぎた
    busy[0] = False
    _board(m, monkeypatch, now + 40, {A: []})
    _go(m, now + 40)
    assert sent == [] and not m._WAIT                               # a も過ぎた：古い依頼は送らない


def test_who_tells_borrowers_apart_in_every_live_unit(tmp_path, monkeypatch):
    """QiDao は「金庫の番地 ＋ 番号」で借り手が決まる。番地だけで見分けると、同じ金庫の別の借り手を捨ててしまう。Dolomite は返済の額が毎回変わる。"""
    m = S.B._load(tmp_path, monkeypatch)
    w = lambda why: m._who({"why": why})  # noqa: E731
    assert w("QiDao の清算 0xa9d8aaaa の 12 番 純益 3.10 ドル") != w("QiDao の清算 0xa9d8aaaa の 13 番 純益 3.10 ドル")
    assert w("QiDao の清算 0xa9d8aaaa の 12 番 純益 3.10 ドル") == w("QiDao の清算 0xa9d8aaaa の 12 番 純益 9.99 ドル")
    assert w("Dolomite の清算 0xef532911 返済 4068 ドル 純益 113.55 ドル") == w("Dolomite の清算 0xef532911 返済 4,120.5 ドル 純益 90.00 ドル")
    assert w("0x804dba42 純益 464.7079 ドル") == "0x804dba42" and w("0x804dba42 利息で割れる 試算 3 ドル") is None and w("純益 1 ドル") is None and w("") is None
    _it2 = lambda n, k: {"chain": "avalanche", "data": _data(m, n), "why": f"QiDao の清算 0xa9d8aaaa の {k} 番 純益 1.00 ドル"}  # noqa: E731
    m.wait_keep(A, _it2(1, 12), 1000.0, None, 1001.0)
    m.wait_keep(A, _it2(2, 13), 1000.0, None, 1001.0)
    assert len(m.wait_take(A, [_it2(3, 13)], {"last_ok": 1003.0}, 1004.0)) == 2      # 12 番は残り、13 番は新しいほうだけ


def test_price_out_of_reach_is_checked_again_on_the_next_block(tmp_path, monkeypatch):
    m, now, sent, calls = _world(tmp_path, monkeypatch, units=(A,), hist={**C.FULL, "reward": [[hex(900 * G)] * 6]})
    _board(m, monkeypatch, now, {A: [_it(m, 1, "a")]})
    assert "混んでいて入れない値段" in _go(m, now)["skipped"][A + "@avalanche"]
    _board(m, monkeypatch, now + 1, {A: []})
    n = len(calls)
    _go(m, now + 1)
    assert len(calls) == n and len(m._WAIT) == 1                    # 2 秒たつまでは聞かない（中継に負担をかけない）
    monkeypatch.setattr(m, "crowd_read", lambda c: {"base": 100 * G, "ratio": 0.3, "tips": [], "limit": 0})
    _go(m, now + 3)
    assert len(sent) == 1 and not m._WAIT


def test_same_checks_and_limits_for_a_kept_one(tmp_path, monkeypatch):
    m, now, sent, _ = _world(tmp_path, monkeypatch, units=(A,))
    busy = [True]
    monkeypatch.setattr(m, "chain_busy", lambda c: busy[0])
    for k, (name, val, said) in enumerate((("no_trap_check", lambda *a, **kw: (False, "閉じ込めの恐れ", None), "閉じ込めの恐れ"),
                                           ("load_limits", lambda: {"x_per_tx_usd": 0.001, "n_daily_loss_usd": 20, "max_gas_gwei": {"avalanche": 570}}, "上限"))):
        busy[0], t = True, now + 100 * k
        _board(m, monkeypatch, t, {A: [_it(m, 10 + k, "a")]})
        _go(m, t)
        busy[0] = False
        _board(m, monkeypatch, t + 1, {A: []})
        with monkeypatch.context() as mp:
            mp.setattr(m, name, val)
            assert said in _go(m, t + 1)["skipped"][A + "@avalanche"]
        assert sent == [] and not m._WAIT                           # 断られたら取っておかない
    _board(m, monkeypatch, now + 300, {A: [_it(m, 20, "a")]})
    busy[0] = True
    _go(m, now + 300)
    m.KILL.write_text("")
    busy[0] = False
    _go(m, now + 301)
    assert sent == []                                               # 停止スイッチ


def test_reverts_and_failed_sends_are_not_kept_but_timeouts_are(tmp_path, monkeypatch):
    m, now, sent, _ = _world(tmp_path, monkeypatch, units=(A,))
    real = m.rpc
    for k, (msg, kept) in enumerate((("execution reverted: HF", 0), ("read timed out", 1))):
        def bad(c, me, p, timeout=15, msg=msg):
            if me == "eth_estimateGas":
                raise RuntimeError(msg)
            return real(c, me, p, timeout)
        monkeypatch.setattr(m, "rpc", bad)
        _board(m, monkeypatch, now + 100 * k, {A: [_it(m, k, "a")]})
        _go(m, now + 100 * k)
        assert len(m._WAIT) == kept, msg
    m._WAIT.clear()
    monkeypatch.setattr(m, "rpc", real)
    monkeypatch.setattr(m, "send_tx", lambda *a: (_ for _ in ()).throw(RuntimeError("read timed out")))
    _board(m, monkeypatch, now + 300, {A: [_it(m, 9, "a")]})
    _go(m, now + 300)
    assert not m._WAIT                                              # 送る命令の後の失敗は、入っているかもしれないので出し直さない


def test_only_ordinary_liquidation_intents_are_kept(tmp_path, monkeypatch):
    m = S.B._load(tmp_path, monkeypatch)
    for unit, kw, n in ((A, {}, 1), ("fb_arb_x_avax", {}, 0), ("fb_liq_moonwell_base", {}, 0), (A, {"opens_at": 1}, 0), (A, {"due_at": 1}, 0), (A, {"timed": 1}, 0)):
        m._WAIT.clear()
        m.wait_keep(unit, _it(m, 1, "a", **kw), 1000.0, None, 1001.0)
        assert len(m._WAIT) == n, (unit, kw)
    m._WAIT.clear()
    m.wait_keep(A, _it(m, 1, "a"), 1000.0, None, 1031.0)
    assert not m._WAIT                                              # もう 30 秒を過ぎている


def test_bigger_kept_one_goes_before_a_small_new_one(tmp_path, monkeypatch):
    m, now, sent, _ = _world(tmp_path, monkeypatch)
    busy = [True]
    monkeypatch.setattr(m, "chain_busy", lambda c: busy[0] or bool(sent))
    _board(m, monkeypatch, now, {A: [], B: [_it(m, 7, "b", 30.0)]})
    _go(m, now)
    busy[0] = False
    _board(m, monkeypatch, now + 2, {A: [_it(m, 8, "a", 0.4)], B: []})
    _go(m, now + 2)
    assert [x[3] for x in sent] == [_data(m, 7)]
