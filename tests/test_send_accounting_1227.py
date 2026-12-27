"""12-27 外部レビューの指摘（共有の送る係）のうち、今のコードで起きると確かめて直したもの。ネットワークなし・署名なし。"""
import importlib.util
import json
import threading
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _mod(path, name):
    s = importlib.util.spec_from_file_location(name, ROOT / path)
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


P = _mod("tests/test_send_path_1224.py", "t_send_path")
CTR = P.CTR


@pytest.fixture
def m(tmp_path, monkeypatch):
    return P._setup(tmp_path, monkeypatch)[0]


# ---------- 受領書の待ち ----------

def test_one_failed_read_does_not_end_the_wait(m, monkeypatch):
    slept, answers = [], [RuntimeError("HTTP 503"), None, TimeoutError("timed out"), {"status": "0x1"}]
    monkeypatch.setattr(m.time, "sleep", slept.append)

    def rpc(chain, method, params, timeout=15):
        a = answers.pop(0) if len(answers) > 1 else answers[0]
        if isinstance(a, Exception):
            raise a
        return a
    monkeypatch.setattr(m, "rpc", rpc)
    assert m.wait_receipt("base", "0xh", 30) == {"status": "0x1"} and len(slept) == 4       # 前は 1 回目の例外で終わっていた
    assert slept[0] <= 0.25 and max(slept) <= 0.1 + 0.15


@pytest.mark.parametrize("tries,total", [(30, 51), (60, 111), (12, 15)])
def test_wait_is_as_long_as_before_and_ends_with_unknown(m, monkeypatch, tries, total):
    slept = []
    monkeypatch.setattr(m.time, "sleep", slept.append)
    monkeypatch.setattr(m, "rpc", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("down")))
    assert m.wait_receipt("base", "0xh", tries) is None and abs(sum(slept) - total) < 0.01     # 読めないままなら「結果不明」。例外にしない
    clock = [0.0]
    monkeypatch.setattr(m.time, "sleep", lambda s: clock.__setitem__(0, clock[0] + s))
    monkeypatch.setattr(m.time, "time", lambda: clock[0])
    monkeypatch.setattr(m, "rpc", lambda *a, **k: clock.__setitem__(0, clock[0] + 15))         # 1 回の答えに 15 秒かかる
    assert m.wait_receipt("base", "0xh", tries) is None and clock[0] <= total + 16


def test_the_chain_is_free_before_the_landing_is_measured(tmp_path, monkeypatch):
    """着地の時刻（計測だけ）を読んでいる間も、同じチェーンの次の依頼を送れる。数字は後から履歴の同じ行に入る。"""
    m, now, sent, _ = P._setup(tmp_path, monkeypatch, units=(("cx_a", "base", CTR), ("cx_b", "base", CTR)))
    monkeypatch.setattr(m, "ASYNC_RECEIPT", True)
    gate, asked = threading.Event(), []
    monkeypatch.setattr(m, "landing", lambda chain, rec, last_ok, t_sent: (asked.append(rec), gate.wait(10), {"land_after_send_ms": 300, "land_after_intent_ms": 900, "tx_index": 3})[2])
    try:
        P._run(m, now)
        P._wait(lambda: m._DONE and asked)
        assert not m.chain_busy("base")
        r = P._run(m, now + 61)
        assert [x["unit"] for x in r["sent"]] == ["cx_a"] and [x["unit"] for x in r["pending"]] == ["cx_b"] and len(sent) == 2
        rows = lambda: json.loads(m.OUT.with_name("ai_live_sent.json").read_text(encoding="utf-8"))["sent"]  # noqa: E731
        assert "land_after_send_ms" not in rows()[0]["stage_ms"]
    finally:
        gate.set()
    P._wait(lambda: rows()[0]["stage_ms"].get("land_after_send_ms") == 300)
    P._wait(lambda: len(m._DONE) == 1)
    assert rows()[0]["tx"] == "0xh1"


def job(m, chain="base", **k):
    return {"unit": "fb_liq_moonwell_split_base", "chain": chain, "to": CTR, "h": "0xh1", "cost": 0.5, "npx": 2000.0, "why": "純益 0.02 ドル", "last_ok": 1.0, "t_seen": 1.1,
            "t_sent": 1.2, "stage": {}, "intent_head": 10, "pre": False, "now": 1.0, "gap": 3, "hold": None, **k}


def rec(m, chain="base", usd=1.0, **k):
    usdc = next(t for t, v in m.CASH[chain].items() if v == "usd")
    lg = {"address": usdc, "topics": [m.T_TRANSFER, "0x" + "0" * 24 + "99" * 20, "0x" + "0" * 24 + CTR[2:]], "data": hex(int(usd * 1e6))}
    return {"status": "0x1", "blockNumber": "0x10", "gasUsed": hex(10 ** 6), "effectiveGasPrice": hex(10 ** 7), "logs": [lg], **k}


# ---------- 帳簿 ----------

def test_l1_fee_is_part_of_the_cost(m):
    a, b = (m.settle_result(job(m), rec(m, **k))["used"] for k in ({}, {"l1Fee": hex(10 ** 12)}))
    assert a == pytest.approx(0.02) and b == pytest.approx(0.022)
    assert m.fee_paid_usd("polygon", rec(m, l1Fee=hex(10 ** 12)), 2000.0) == pytest.approx(0.02)                 # 別に引かれないチェーンでは足さない
    row = m.settle_result(job(m), rec(m))["row"]
    assert row["blocks_to_land"] == 6 and "blocks_to_land" not in m.settle_result(job(m), None)["row"]


def test_success_without_a_readable_amount_is_not_profit(m, monkeypatch):
    today = {"loss_usd": 0.0, "sent": 0}
    m.apply_result(m.settle_result(job(m), rec(m)), today, {})
    assert today["profit_usd"] == 1.0 and "unpriced" not in today
    monkeypatch.setattr(m, "cash_delta", lambda *a: (False, "値段が取れない", None))
    m.apply_result(m.settle_result(job(m), rec(m)), today, {})
    assert today["profit_usd"] == 1.0 and today["unpriced"] == 1 and today["profit_est_usd"] == pytest.approx(0.04)      # 見込み 0.02 ＋ ガス代 0.02。前は利益に足していた
    assert today["landed"] == 2 and today["loss_usd"] == pytest.approx(0.04)
    m.apply_result(m.settle_result(job(m), None), today, {})
    assert today["unknown"] == 1 and today["landed"] == 2 and today.get("reverted") is None and today["loss_usd"] == pytest.approx(0.54)


def test_amounts_waiting_in_other_bots_count_against_the_daily_limit(m, tmp_path):
    day = m.datetime.now(m.timezone.utc).strftime("%Y-%m-%d")
    d = tmp_path / "live" / "bots" / "liq_x"
    d.mkdir(parents=True)
    (d / "ledger.json").write_text(json.dumps({day: {"loss_usd": 1.0}}))
    assert m.others_loss() == 1.0
    (d / "ledger_held.json").write_text(json.dumps({"day": day, "usd": 0.7}))
    assert m.others_loss() == pytest.approx(1.7)
    (d / "ledger_held.json").write_text(json.dumps({"day": "2000-01-01", "usd": 9}))         # 止まった bot の古い記録では止めない
    assert m.others_loss() == 1.0
    (d / "ledger_held.json").write_text("{")
    with pytest.raises(RuntimeError):                                                        # あるのに読めなければ送らない
        m.others_loss()


def test_two_programs_holding_at_the_same_moment_do_not_pass_together(tmp_path, monkeypatch):
    """確かめた後・押さえる前に、ほかの bot が先に押さえた場合：押さえた後の数え直しで気づいて送らない。"""
    m, now, sent, _ = P._setup(tmp_path, monkeypatch)
    monkeypatch.setattr(m, "ASYNC_RECEIPT", True)
    day = m.datetime.now(m.timezone.utc).strftime("%Y-%m-%d")
    d = tmp_path / "live" / "bots" / "liq_x"
    d.mkdir(parents=True)
    real = m.hold_add

    def late(job):
        (d / "ledger_held.json").write_text(json.dumps({"day": day, "usd": 2.0}))            # 1 日の上限 2 ドルの全部
        return real(job)
    monkeypatch.setattr(m, "hold_add", late)
    r = P._run(m, now)
    assert not sent and "ほかの bot" in json.dumps(r["skipped"], ensure_ascii=False)
    assert m.held_usd() == 0 and not m.chain_busy("base") and not m.jload_strict(m.pending_path()).get("jobs")
    (d / "ledger_held.json").unlink()
    monkeypatch.setattr(m, "hold_add", real)
    assert len(P._run(m, now + 61)["pending"]) == 1 and len(sent) == 1
    P._wait(lambda: m._DONE)


def test_same_spend_is_booked_once_however_the_answer_is_lost(tmp_path, monkeypatch):
    """返事なし→採用、はっきり断られた、受領書の読み取りが止まって戻った、再起動：どの順でも、同じ支出は 1 回だけ帳簿に入る。"""
    for case in ("no_answer", "refused", "receipt_down", "restart"):
        d = tmp_path / case
        d.mkdir()
        fails = [RuntimeError("503")] * 5 if case == "receipt_down" else []
        m, now, sent, _ = P._setup(d, monkeypatch)
        real = m.rpc
        monkeypatch.setattr(m, "rpc", lambda c, me, p, timeout=15, real=real, fails=fails: (_ for _ in ()).throw(fails.pop()) if me == "eth_getTransactionReceipt" and fails else real(c, me, p, timeout))
        monkeypatch.setattr(m, "ASYNC_RECEIPT", True)
        monkeypatch.setattr(m, "landing", lambda *a: {})
        if case == "refused":
            monkeypatch.setattr(m, "send_tx", lambda *a: (_ for _ in ()).throw(RuntimeError("nonce too low")))
        if case == "restart":
            monkeypatch.setattr(m, "SETTLE_POOL", type("Off", (), {"submit": lambda self, *a: None})())
        P._run(m, now)
        if case == "refused":
            assert m.held_usd() == 0 and m.ledger()[1]["sent"] == 0
            continue
        if case == "restart":                              # 結果を受け取る前に止まった：次の起動が引き継ぐ
            (tmp_path / "restart2").mkdir()
            m2, _, _, _ = P._setup(tmp_path / "restart2", monkeypatch)
            monkeypatch.setattr(m2, "ASYNC_RECEIPT", True)
            monkeypatch.setattr(m2, "landing", lambda *a: {})
            for a, b in ((m.LEDGER, m2.LEDGER), (m.pending_path(), m2.pending_path())):
                b.write_bytes(a.read_bytes())
            assert m2.recover_pending() == 1
            m = m2
        P._wait(lambda: m._DONE)
        for k in range(3):
            P._run(m, now + 1 + k)
        t = m.ledger()[1]
        assert (t["sent"], t["landed"], t.get("unknown")) == (1, 1, None) and m.held_usd() == 0, (case, t)


# ---------- 通知 ----------

def test_notice_says_the_amount_is_unconfirmed():
    n = _mod("tools/notify_live.py", "t_notify")
    zero = {k: 0 for k in n.KEYS}
    title, body = n.message("ai_live", {**zero, "loss_usd": 0.01, "sent": 1, "landed": 1, "unpriced": 1, "profit_est_usd": 0.03}, {})
    assert "未確認 1 件" in body and "0.0300" in body and "利益 +" not in body
    assert n.changes({"ai_live": {**zero}}, {"ai_live": {**zero, "unpriced": 1}})
