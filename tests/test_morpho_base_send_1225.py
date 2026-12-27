"""12-25 レビューの直し（live/bots/liq_morpho_base）：受領書を裏で待つ・結果待ちの額を上限に数える・読めない帳簿で止まる・値段が無ければ送らない。"""
import importlib.util
import json
import sys
import threading
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "live" / "bots" / "liq_morpho_base"
USER, MKT = "0x" + "11" * 20, "0x" + "22" * 32


@pytest.fixture()
def m(tmp_path, monkeypatch):
    monkeypatch.setenv("QD_NONCE_DIR", str(tmp_path / "nonce"))
    sys.path.insert(0, str(D))
    try:
        spec = importlib.util.spec_from_file_location("mb1225", D / "bot.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    finally:
        sys.path.remove(str(D))
    monkeypatch.setattr(mod, "MODE", "send")
    monkeypatch.setattr(mod, "CONTRACT", "0x" + "33" * 20)
    monkeypatch.setattr(mod, "KILL", tmp_path / "KILL")
    monkeypatch.setattr(mod, "log_event", lambda ev: mod.EVENTS.append(ev), raising=False)
    mod.EVENTS = []
    monkeypatch.setattr(mod, "sign_tx", lambda tx, signer: "0x02" + format(tx["nonce"], "064x"))
    monkeypatch.setattr(mod, "liq_data", lambda *a: b"\x01")
    monkeypatch.setattr(mod, "bid", lambda chain, p, base, tip, *a, **k: (base * 2 + tip, tip))
    return mod


def paid(m, token, amount):
    """受領書のログ：契約から owner へ token が amount だけ届いた。"""
    word = lambda a: "0x" + a[2:].lower().rjust(64, "0")  # noqa: E731
    return {"address": token, "topics": [m.T_TRANSFER, word(m.CONTRACT), word(m.OWNER)], "data": "0x" + format(amount, "064x")}


def make(m, tmp_path, calls, receipt, send=None, cap=20.0):
    cash = sorted(m.CASH_TOKENS[m.CHAIN])[0]

    def rpc(method, params, timeout=8):
        calls.append(method)
        if method == "eth_getBalance":
            return hex(10 ** 18)
        if method == "eth_estimateGas":
            return hex(300000)
        if method == "eth_getTransactionCount":
            return hex(7)
        if method == "eth_sendRawTransaction":
            return send(params[0]) if send else "0xabc" + params[0][-4:]
        if method == "eth_getTransactionReceipt":
            r = receipt()
            return r and {"logs": [paid(m, cash, 2 * 10 ** 6)] if r["status"] == "0x1" else [], **r}      # 12-27：受け取りは受領書のログから数える
        raise AssertionError(method)

    m.rpc = rpc
    led = m.Ledger(tmp_path / "ledger.json")
    bot = m.Bot({"x_per_tx_usd": 5, "n_daily_loss_usd": cap, "max_gas_gwei": {m.CHAIN: 50}}, led, None)
    bot.eth_usd = 3000.0
    best = {"mp": [cash], "seized": 1, "shares": 0, "route": [], "profit": 10 ** 6, "profit_usd": 2.0}
    return bot, led, best


def w(user=USER):
    return {"user": user, "market": MKT, "lpx": 1.0, "ldec": 6}


def ev(user=USER):
    return {"block": 1, "user": user, "market": MKT, "t": time.time(), "mode": "send"}


def test_send_does_not_wait_for_receipt(m, tmp_path):
    """受領書が来なくても send はすぐ戻り（前は最長 60 秒止まった）、待つ間は最悪の額を上限に数え、同じ人には重ねて送らない。"""
    gate, calls = threading.Event(), []

    def receipt():
        return {"status": "0x1", "gasUsed": hex(200000), "effectiveGasPrice": hex(10 ** 8)} if gate.is_set() else None

    bot, led, best = make(m, tmp_path, calls, receipt)
    t0 = time.time()
    t = bot.send(best, ev(), 10 ** 8, 2 * 10 ** 8, 0, 3000.0, w())
    assert time.time() - t0 < 0.5 and bot.s["sent"] == 1 and len(bot.inflight) == 1
    assert led.held > 0 and led.loss_today() == pytest.approx(led.held) and led.own_today() == 0
    assert bot.send(best, ev(), 10 ** 8, 2 * 10 ** 8, 0, 3000.0, w()) is None and bot.s["sent"] == 1 and bot.s["skip_inflight"] == 1
    t2 = bot.send(best, ev("0x" + "44" * 20), 10 ** 8, 2 * 10 ** 8, 0, 3000.0, w("0x" + "44" * 20))     # 別の人は、待たずに次の番号で送れる
    assert bot.s["sent"] == 2 and bot.last_nonce == 8
    gate.set()
    t.join(10), t2.join(10)
    assert not bot.inflight and led.held == 0 and bot.s["landed"] == 2
    day = json.loads((tmp_path / "ledger.json").read_text())[led.today()]
    assert day["sent"] == 2 and day["loss_usd"] == 0 and day["profit_usd"] > 3.5


def test_hold_blocks_over_daily_cap(m, tmp_path):
    """結果を待っている分で 1 日の上限に届くなら、次は送らない。"""
    calls = []
    bot, led, best = make(m, tmp_path, calls, lambda: None, cap=0.3)      # 1 本の最悪の額は 390000×2e8 wei×3000 ドル＝約 0.23 ドル
    t = bot.send(best, ev(), 10 ** 8, 2 * 10 ** 8, 0, 3000.0, w())
    assert bot.s["sent"] == 1
    bot.send(best, ev("0x" + "44" * 20), 10 ** 8, 2 * 10 ** 8, 0, 3000.0, w("0x" + "44" * 20))
    assert bot.s["sent"] == 1 and calls.count("eth_sendRawTransaction") == 1
    assert any(e["event"] in ("skip_daily_loss_limit",) for e in m.EVENTS)
    assert t.is_alive()


def test_refused_send_releases_and_unknown_send_keeps(m, tmp_path, monkeypatch):
    monkeypatch.setattr(m.time, "sleep", lambda s: None)
    calls = []

    def refuse(raw):
        raise RuntimeError('{"message": "insufficient funds"}')

    bot, led, best = make(m, tmp_path, calls, lambda: None, send=refuse)
    with pytest.raises(RuntimeError):
        bot.send(best, ev(), 10 ** 8, 2 * 10 ** 8, 0, 3000.0, w())
    assert led.held == 0 and not bot.inflight and bot.s["sent"] == 0 and led.own_today() == 0       # 断られた：枠を返す

    def lost(raw):
        raise TimeoutError("read timed out")

    bot, led, best = make(m, tmp_path, calls, lambda: None, send=lost)
    t = bot.send(best, ev(), 10 ** 8, 2 * 10 ** 8, 0, 3000.0, w())
    assert bot.s["sent"] == 1 and bot.s["send_unknown"] == 1       # 返事が無い：届いたかもしれないので数える
    t.join(10)
    assert led.held == 0 and led.own_today() == pytest.approx(390000 * 2e8 * 3000 / 1e18 + m.L1_FEE_USD) and not bot.inflight      # 受領書が無い：最悪の額を損に

    def known(raw):
        raise RuntimeError('{"message": "already known"}')

    bot, led, best = make(m, tmp_path, calls, lambda: {"status": "0x0", "gasUsed": hex(100000), "effectiveGasPrice": hex(10 ** 8)}, send=known)
    before = led.own_today()
    t = bot.send(best, ev(), 10 ** 8, 2 * 10 ** 8, 0, 3000.0, w())
    t.join(10)
    assert bot.s["send_unknown"] == 1 and bot.s["reverted"] == 1 and led.own_today() > before and led.held == 0


def test_unreadable_ledger_stops_and_held_is_recovered(m, tmp_path):
    p = tmp_path / "ledger.json"
    p.write_text("{broken")
    with pytest.raises(Exception):
        m.Ledger(p)                     # 前は空とみなして今日の損を 0 に戻していた
    p.write_text("{}")
    led = m.Ledger(p)
    assert led.recover() == 0
    assert led.hold(1.5, 20) and json.loads((tmp_path / "ledger_held.json").read_text())["usd"] == 1.5
    led2 = m.Ledger(p)                  # 結果を待つ間に止まった後の起動
    assert led2.recover() == 1.5 and led2.own_today() == 1.5 and led2.recover() == 0


def test_no_price_no_send(m, tmp_path):
    calls = []
    bot, led, best = make(m, tmp_path, calls, lambda: None)
    bot.eth_usd = None
    bot.simulate = lambda *a: best
    bot.gas_quote = lambda: (10 ** 8, 2 * 10 ** 8, 0)
    bot.send = lambda *a: (_ for _ in ()).throw(AssertionError("sent"))
    assert bot.handle(w(), None, None, 1) is True
    assert bot.s["skip_no_price"] == 1 and "eth_sendRawTransaction" not in calls
