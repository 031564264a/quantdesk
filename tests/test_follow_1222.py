"""値段の更新の後ろに並ぶ清算（live/bots/liq_flash_l2/follow.py）と、中継の pending の受け取り（pending_feed.py）。"""
import importlib.util
import json
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest
from eth_abi import encode

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from quantdesk.agentdesk import pending_feed as pf  # noqa: E402

BOT = ROOT / "live" / "bots" / "liq_flash_l2"


def load(name):
    spec = importlib.util.spec_from_file_location(f"t1222_{name}", BOT / f"{name}.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


bot, follow = load("bot"), load("follow")
FEED = "0x" + "ab" * 20
USER = "0x" + "11" * 20
USDC = "0x3c499c542cef5e3811e1192ce70d8cc03d5c3359"
WPOL = "0x0d500b1d8e8ef31e21c99d1db9a6444d3adf1270"
LINK = "0x53e0bca35ec356bd5dddfebbd1fc0fd03fabad39"
P = 325 * 10 ** 9


def oracle_tx(to=FEED, **k):
    return {"hash": "0x" + "01" * 32, "from": "0x" + "22" * 20, "to": "0x" + "33" * 20, "gas": "0x7a120", "gasPrice": hex(P), "type": "0x0",
            "input": follow.FORWARD + to[2:].rjust(64, "0") + "00" * 64, **k}


def msg(tx):
    return json.dumps({"jsonrpc": "2.0", "method": "eth_subscription", "params": {"subscription": "0x1", "result": tx}})


# ---- 中継 ----
def test_feed_keeps_only_selected_txs_but_remembers_all_hashes():
    f = pf.Feed("polygon", "wss://x", [follow.FORWARD])
    other = {"hash": "0x" + "02" * 32, "input": "0xdeadbeef"}
    for m in (msg(oracle_tx()), msg(other), msg(oracle_tx()), '{"id":1,"result":"0x1"}'):
        f.on_message(m)
    r = f.pending(0, 0)
    assert r["seq"] == 1 and [x["tx"]["hash"] for x in r["txs"]] == ["0x" + "01" * 32]
    assert set(f.seen_at(["0x" + "01" * 32, "0x" + "02" * 32, "0x" + "03" * 32])) == {"0x" + "01" * 32, "0x" + "02" * 32}
    assert f.pending(1, 0)["txs"] == []
    assert len(f.pending(99, 0)["txs"]) == 1      # 中継が再起動して番号が戻っても取りこぼさない


def test_feed_wakes_a_waiting_caller_at_once():
    f = pf.Feed("polygon", "wss://x", [follow.FORWARD])
    threading.Timer(0.1, f.on_message, [msg(oracle_tx())]).start()
    t = time.monotonic()
    assert len(f.pending(0, 3000)["txs"]) == 1
    assert time.monotonic() - t < 1.5


def test_answer_errors_are_json_errors():
    assert "error" in pf.answer({}, "base", "qd_pendingTx", [0, 0])
    f = {"polygon": pf.Feed("polygon", "wss://x", [])}
    assert "error" in pf.answer(f, "polygon", "qd_pendingTx", [])
    assert "error" in pf.answer(f, "polygon", "qd_other", [])
    assert pf.answer(f, "polygon", "qd_seenAt", [[]]) == {"result": {}}


# ---- bot ----
class Led:
    def __init__(self):
        self.rows = []

    def loss_today(self):
        return sum(r.get("loss_usd", 0) for r in self.rows)

    def add(self, **k):
        self.rows.append(k)

    def hold(self, usd, day_cap):
        self.held = usd if self.loss_today() + usd <= day_cap else 0
        return bool(self.held)

    def release(self, usd):
        self.held = 0


@pytest.fixture
def fx(monkeypatch, tmp_path):
    monkeypatch.setattr(bot, "KILL", tmp_path / "KILL")
    monkeypatch.setattr(bot, "log_event", lambda e: None)
    bot._OUT.clear()
    ch = SimpleNamespace(n="polygon", c=bot.CHAINS["polygon"], s={"sent": 0, "landed": 0, "reverted": 0}, reserves={}, oracle="0x" + "44" * 20,
                         contract="0x" + "55" * 20, ledger=Led(), signer=None, watch=[USER],
                         limits={"x_per_tx_usd": 1, "n_daily_loss_usd": 2, "max_gas_gwei": {"polygon": 500}})
    f = follow.Follow(ch, bot)
    f.feeds, f.native, f.balance = {FEED}, 0.054, 17 * 10 ** 18
    f.near = [(1.0005, USER)]
    plan = {"est_usd": 15.0, "collateral": WPOL, "debt": USDC, "amount": 10 ** 8, "fee": "direct:500", "path": b"\x01" * 43,
            "debt_price": 10 ** 8, "debt_dec": 6}
    f.plans = {USER: (time.time(), [plan])}
    f._later = lambda ev, sent: ev.update(sent=sent)
    return f


def sim_rpc(hf=0.999, profit=18 * 10 ** 6, oracle_ok=True, liq_ok=True, log=None, batch=True):
    def rpc(chain, method, params, timeout=8, bulk=False):
        if method == "eth_getTransactionCount":
            return "0x7"
        assert method == "eth_simulateV1", method
        calls = params[0]["blockStateCalls"][0]["calls"]
        assert calls[0]["data"].startswith(follow.FORWARD)      # 必ず更新を先に置いて試す
        if log is not None:
            log.append(calls[1:])
        if not batch and len(calls) > 2:
            raise RuntimeError("too many calls")
        first = {"status": "0x1" if oracle_ok else "0x0", "returnData": "0x", "gasUsed": "0x1"}
        if calls[1]["to"] == bot.MULTICALL3:
            row = encode(["uint256"] * 6, [0, 0, 0, 0, 0, int(hf * 1e18)])
            liq = {"status": "0x1" if liq_ok and hf < 1 else "0x0", "gasUsed": hex(900_000), "returnData": hex(profit)}
            return [{"calls": [first, {"status": "0x1", "gasUsed": "0x1", "returnData": "0x" + encode(["(bool,bytes)[]"], [[(True, row)]]).hex()}] + [liq] * (len(calls) - 2)}]
        return [{"calls": [first, {"status": "0x1" if liq_ok else "0x0", "gasUsed": hex(900_000), "returnData": hex(profit)}]}]
    return rpc


def go(f, tx=None):
    return f.on_update({"t": time.time(), "tx": tx or oracle_tx()})


def test_ready_when_simulation_after_update_is_profitable(fx, monkeypatch):
    monkeypatch.setattr(bot, "MODE", "dryrun")
    monkeypatch.setattr(bot, "rpc", sim_rpc())
    ev = go(fx)
    assert ev["profit_usd"] == 18 and "skip" not in ev and fx.s["ready"] == 1
    assert ev["sent"] is None and fx.s["sent"] == 0          # 試し打ち（dryrun）の側は送らない
    assert ev["gas"] == 1_170_000 and ev["gas_cost_usd"] == pytest.approx((1_170_000 + 21000) * (P + 1) / 1e18 * 0.054, rel=1e-4)


def test_send_only_in_live_mode_after_guards(fx, monkeypatch):
    """12-23 オーナー許可で送信を始めた。本番（MODE=send）だけが送り、守りに掛かれば送らない。"""
    assert follow.SEND is True
    sent = []
    monkeypatch.setattr(bot, "rpc", sim_rpc())
    monkeypatch.setattr(bot, "MODE", "send")
    monkeypatch.setattr(fx, "send", lambda best, gas, cost, price, nonce=None: sent.append((best["user"], price)) or ("0xh", 0, cost))
    bot.KILL.write_text("")
    assert go(fx)["skip"] == "kill_switch" and sent == []
    bot.KILL.unlink()
    assert go(fx)["sent"][0] == "0xh" and sent == [(USER, P)]


def test_two_sends_in_a_row_do_not_share_a_nonce(fx, monkeypatch):
    out = []
    monkeypatch.setattr(bot, "rpc", lambda chain, m, p, timeout=8, bulk=False: "0x7" if m == "eth_getTransactionCount" else out.append(p[0]["nonce"]) or "0xh")
    monkeypatch.setattr(bot, "sign_tx", lambda tx, signer: tx)
    best = {**fx.plans[USER][1][0], "user": USER, "profit": 18 * 10 ** 6, "profit_usd": 18.0, "gas_used": 900_000}
    ts = [threading.Thread(target=fx.send, args=(best, 1_170_000, 0.02, P)) for _ in range(2)]
    [t.start() for t in ts], [t.join() for t in ts]
    assert sorted(out) == [7, 8, 9, 10] and all(out.index(n) < out.index(n + 1) for n in (7, 9))      # 12-30：署名と送信は番号の鍵の外。2 組は同時に出てよいが、組の中では必ず 1 本目が先
    assert fx.box.last == 10 and not fx.box.claimed and not fx.box.holes


def test_the_number_lock_is_free_while_signing_and_failures_give_the_numbers_back(fx, monkeypatch):
    """12-30：follow が番号の鍵を持ったまま署名・送信していて、見張りの側の送信が 0.15〜2.5 秒待っていた。いまは番号を押さえるときだけ。"""
    free, out = [], []

    def sign(tx, signer):
        free.append(fx.box.lock.acquire(timeout=0.2))
        fx.box.lock.release()
        return tx
    monkeypatch.setattr(bot, "rpc", lambda chain, m, p, timeout=8, bulk=False: "0x7" if m == "eth_getTransactionCount" else out.append(p[0]["nonce"]) or "0xh")
    monkeypatch.setattr(bot, "sign_tx", sign)
    best = {**fx.plans[USER][1][0], "user": USER, "profit": 18 * 10 ** 6, "profit_usd": 18.0, "gas_used": 900_000}
    fx.send(best, 1_170_000, 0.02, P)
    fx.send_more(best, 1_170_000, 0.02, P)
    assert free == [True] * 3 and out == [7, 8, 9]
    # 署名できない：2 つとも返し、次の人が同じ番号を使う
    monkeypatch.setattr(bot, "sign_tx", lambda tx, signer: (_ for _ in ()).throw(ValueError("kms")))
    with pytest.raises(ValueError):
        fx.send(best, 1_170_000, 0.02, P)
    assert not fx.box.claimed and not fx.box.holes and fx.box.next_nonce(7) == 10
    # 2 本目だけ断られた：1 本目の番号は使った
    monkeypatch.setattr(bot, "sign_tx", lambda tx, signer: Raw(tx))
    monkeypatch.setattr(bot, "rpc", answers(lambda t: "0xh" if t["gas"] == 21000 else RuntimeError("insufficient funds")))
    with pytest.raises(RuntimeError):
        fx.send(best, 1_170_000, 0.02, P)
    assert fx.box.last == 10 and not fx.box.claimed and not fx.box.holes


class Raw(str):
    """署名済みの取引のつもりの 16 進の文字列。中身は tx に残す（raw["nonce"] と読める）。"""
    def __new__(cls, tx):
        r = str.__new__(cls, "0x%08x" % tx["nonce"])
        r.tx = tx
        return r

    def __getitem__(self, k):
        return self.tx[k] if isinstance(k, str) else str.__getitem__(self, k)


def answers(send, log=None, sim=None):
    """送信に send(取引) の答え（例外なら投げる）を返す、作り物の rpc。"""
    def rpc(chain, m, p, timeout=8, bulk=False, fan=0):
        if m == "eth_getTransactionCount":
            return "0x7"
        if m == "eth_simulateV1":
            return sim(chain, m, p)
        if log is not None:
            log.append(p[0]["nonce"])
        got = send(p[0])
        if isinstance(got, Exception):
            raise got
        return got
    return rpc


def until(ok, sec=3.0):
    end = time.time() + sec
    while time.time() < end:
        if ok():
            return True
        time.sleep(0.01)
    return False


ONE = {"collateral": WPOL, "debt": USDC, "amount": 10 ** 8, "fee": "direct:500", "path": b"\x01" * 43, "debt_price": 10 ** 8, "debt_dec": 6,
       "user": USER, "profit": 18 * 10 ** 6, "profit_usd": 18.0, "gas_used": 900_000}


def test_a_send_without_an_answer_is_sent_again_until_it_is_answered(fx, monkeypatch):
    """12-30 の確認：清算に返事が無く届いてもいないと、番号の穴が残り、見張りの側の 30 本が 60 秒待たされた。いまは返事が来るまで、同じ署名のまま出し直す。"""
    monkeypatch.setattr(bot, "AGAIN_SEC", 0.02)
    monkeypatch.setattr(bot, "sign_tx", lambda tx, signer: Raw(tx))
    log = []
    monkeypatch.setattr(bot, "rpc", answers(lambda t: "0xh" if t["nonce"] == 7 or log.count(8) > 3 else TimeoutError("read timed out"), log))
    h, _, _, out = fx.send(ONE, 1_170_000, 0.02, P)
    assert sorted(out) == [7, 8] and h == "0x" + bot.kec(bytes.fromhex("00000008")).hex() and fx.s["send_unknown"] == 1      # ハッシュで結果を見る
    assert until(lambda: log.count(8) == 4) and set(fx.box.out) == {7, 8} and fx.box.last == 8 and not fx.box.holes
    time.sleep(0.1)
    assert log.count(8) == 4                      # 返事が来たら、もう出さない
    # 出し直したら、どの口にも断られた：空いた番号として返し、次の送信が埋める
    log.clear()
    monkeypatch.setattr(bot, "rpc", answers(lambda t: "0xh" if t["nonce"] == 9 else TimeoutError("t") if log.count(10) == 1 else RuntimeError("insufficient funds"), log))
    assert sorted(fx.send(ONE, 1_170_000, 0.02, P)[3]) == [9, 10] and until(lambda: fx.box.holes == [10]) and 10 not in fx.box.out
    with fx.box.lock:
        assert fx.box.claim(7) == 10 and fx.box.claim(7) == 11


def test_only_its_own_copies_are_dropped_when_the_result_is_known(fx, monkeypatch):
    """12-30 の確認：①1 本目（自分あて）の控えが、結果を見終わっても残り続けた ②断られて空いた番号をほかの人が使った後、前の人の後始末が、その人の控えを消した（届いていないとき出し直せない）。"""
    monkeypatch.setattr(bot, "sign_tx", lambda tx, signer: Raw(tx))
    monkeypatch.setattr(bot, "rpc", answers(lambda t: "0xh%d" % t["nonce"]))
    real = time.sleep
    monkeypatch.setattr(time, "sleep", lambda s: real(min(s, 0.01)))
    monkeypatch.setattr(fx, "check", lambda ev, sent: None)
    sent = fx.send(ONE, 1_170_000, 0.02, P)
    assert set(fx.box.out) == {7, 8}
    fx.box.out[8] = ("0xother", time.time())      # 8 番は断られて空き、ほかの人が使った
    type(fx)._check_safe(fx, {}, sent)
    assert set(fx.box.out) == {8} and fx.box.out[8][0] == "0xother"


def test_when_both_are_refused_the_first_number_comes_back_too(fx, monkeypatch):
    """12-30 の確認：1 本目（自分あて）は出した瞬間に「出した」と数え、断られても番号の穴のままだった。"""
    monkeypatch.setattr(bot, "AGAIN_SEC", 0.02)
    monkeypatch.setattr(bot, "sign_tx", lambda tx, signer: Raw(tx))
    log = []
    monkeypatch.setattr(bot, "rpc", answers(lambda t: RuntimeError("insufficient funds"), log))
    with pytest.raises(RuntimeError):
        fx.send(ONE, 1_170_000, 0.02, P)
    assert until(lambda: fx.box.holes == [7]) and sorted(log) == [7, 7, 8] and not fx.box.out and not fx.box.claimed      # 1 本目は 1 回だけ出し直す
    log.clear()
    monkeypatch.setattr(bot, "rpc", answers(lambda t: "0xh%d" % t["nonce"], log))
    assert fx.send(ONE, 1_170_000, 0.02, P)[0] == "0xh8" and log == [7, 8] and not fx.box.holes      # 次の組が同じ 2 つの番号を使う
    # 1 本目だけ断られ、清算は通った：清算は 1 本目の番号が埋まるまで入れないので、次の送信がそこを埋める
    monkeypatch.setattr(bot, "rpc", answers(lambda t: RuntimeError("busy") if t["nonce"] == 9 else "0xh%d" % t["nonce"]))
    assert fx.send(ONE, 1_170_000, 0.02, P)[0] == "0xh10" and until(lambda: fx.box.holes == [9])
    log.clear()
    monkeypatch.setattr(bot, "rpc", answers(lambda t: "0xh%d" % t["nonce"], log))
    assert fx.send(ONE, 1_170_000, 0.02, P)[0] == "0xh11" and log == [9, 11]


def test_the_rest_are_sent_when_the_best_one_is_already_being_handled(fx, monkeypatch):
    """12-30 の確認：いちばん大きい人を見張りの側が試している・もう出しただけで、残りの全員を見送っていた。"""
    users, out, laters = _three(fx, monkeypatch, [27, 58, 31])
    for k in ("busy", "inflight"):
        setattr(fx.ch, k, {users[1]})
        got = go(fx)
        assert got["user"] == users[2] and [ev["user"] for ev, s in laters if s] == [users[2], users[0]]
        assert [t["nonce"] for t in out] == [t["nonce"] for t in out[:1]] * 0 + list(range(out[0]["nonce"], out[0]["nonce"] + 3)) and laters[-1][0]["follows"] == users[2]
        setattr(fx.ch, k, set())
        fx.done, out[:], laters[:] = {}, [], []


def test_a_person_who_could_not_be_sent_is_given_back_at_once(fx, monkeypatch):
    """出せなかった人の印（見張りの側に 2 本目を出させない）は、すぐ外す。1 人目が断られても、次の人は出す。残高は、出した分だけ押さえて返す。"""
    fx.ch.lost = {}

    def send(t):
        if t["nonce"] == 8 and len(out) == 2:      # 1 人目の清算だけ断られる
            raise RuntimeError("insufficient funds")
        return "0xh%d" % t["nonce"]
    users, out, laters = _three(fx, monkeypatch, [58, 31], send)
    monkeypatch.setattr(follow, "HOLD_BLOCKS", 0.1)
    got = go(fx)
    assert got["user"] == users[1] and [t["nonce"] for t in out] == [7, 8, 8, 9] and set(fx.ch.lost) == {users[1]} == set(fx.done)
    assert fx.box.wei == (1_170_000 + 21_000) * (P + 1) and until(lambda: fx.box.wei == 0)


def test_no_second_send_to_someone_the_watcher_already_has(fx, monkeypatch):
    monkeypatch.setattr(bot, "rpc", sim_rpc())
    monkeypatch.setattr(fx, "guarded_send", lambda *a, **k: pytest.fail("送ってはいけない"))
    monkeypatch.setattr(follow, "SEND", True)
    monkeypatch.setattr(bot, "MODE", "send")
    for k in ("inflight", "busy"):
        fx.done.clear()
        setattr(fx.ch, k, {USER})
        assert go(fx) is None and USER not in fx.done
        setattr(fx.ch, k, set())
    assert fx.s["watched"] == 2


def test_one_round_trip_is_enough_and_falls_back(fx, monkeypatch):
    """12-23：HF と清算を 1 回の往復で試す。通らない提供元なら、前と同じく分けて聞く。"""
    log = []
    monkeypatch.setattr(bot, "rpc", sim_rpc(log=log))
    assert go(fx)["profit_usd"] == 18 and len(log) == 1 and [c["to"] for c in log[0]] == [bot.MULTICALL3, fx.ch.contract]
    fx.done, log[:] = {}, []
    monkeypatch.setattr(bot, "rpc", sim_rpc(log=log, batch=False))
    assert go(fx)["profit_usd"] == 18 and len(log) == 3 and fx.s["batch_failed"] == 1


def test_early_nonce_and_resend_of_the_first_tx(fx, monkeypatch):
    """番号は先に読んだものを使う。1 本目が断られたら 1 回だけ出し直す（無いと 2 本目が入れない）。"""
    out = []

    def rpc(chain, m, p, timeout=8, bulk=False, fan=0):
        assert m == "eth_sendRawTransaction"
        out.append(p[0]["nonce"])
        if out.count(7) == 1 and p[0]["nonce"] == 7:
            raise RuntimeError("busy")
        return "0xh%d" % p[0]["nonce"]
    monkeypatch.setattr(bot, "rpc", rpc)
    monkeypatch.setattr(bot, "sign_tx", lambda tx, signer: tx)
    best = {**fx.plans[USER][1][0], "user": USER, "profit": 18 * 10 ** 6, "profit_usd": 18.0, "gas_used": 900_000}
    assert fx.send(best, 1_170_000, 0.02, P, bot.submit(lambda: "0x7"))[0] == "0xh8" and until(lambda: out == [7, 8, 7])      # 清算の結果は、1 本目の返事を待たずに返す


def test_two_sources_use_the_first_and_measure_the_late_one():
    clock = [100.0]
    f = pf.Feed("polygon", ["wss://a.example", "wss://b.example"], [follow.FORWARD], clock=lambda: clock[0])
    f.on_message(msg(oracle_tx()), "wss://b.example")
    clock[0] += 0.3
    f.on_message(msg(oracle_tx()), "wss://a.example")
    s = f.stats()["sources"]
    assert f.seq == 1 and f.pending(0, 0)["txs"][0]["t"] == 100.0
    assert s["b.example"]["first_matched"] == 1 and s["a.example"]["late_ms_p50"] == 300 and s["a.example"]["first_matched"] == 0


@pytest.mark.parametrize("kw,key", [({"hf": 1.0001}, None), ({"oracle_ok": False}, "update_failed"), ({"profit": 20_000}, "not_positive"),
                                    ({"liq_ok": False}, None)])
def test_not_ready(fx, monkeypatch, kw, key):
    monkeypatch.setattr(bot, "rpc", sim_rpc(**kw))
    go(fx)
    assert fx.s["ready"] == 0
    if key:
        assert fx.s[key] == 1


def test_unrelated_feed_and_unreadable_price_make_no_rpc(fx, monkeypatch):
    """12-24：チップと上限が違う更新は対象になった（下の test_floating_…）。読めない価格の更新は今までどおり何もしない。"""
    monkeypatch.setattr(bot, "rpc", lambda *a, **k: pytest.fail("rpc"))
    assert go(fx, oracle_tx(to="0x" + "cd" * 20)) is None
    assert go(fx, oracle_tx(type="0x2", maxFeePerGas=hex(P))) is None                                          # チップが無い
    assert go(fx, oracle_tx(type="0x2", maxFeePerGas=hex(P), maxPriorityFeePerGas=hex(P + 5))) is None         # チップが上限より大きい
    assert go(fx, oracle_tx(type="0x2", maxFeePerGas="zz", maxPriorityFeePerGas=hex(P))) is None
    assert go(fx, oracle_tx(gasPrice="0x0")) is None


def test_guards_not_cash_kill_limit_balance(fx, monkeypatch):
    monkeypatch.setattr(bot, "rpc", sim_rpc())
    fx.plans[USER][1][0]["debt"] = LINK
    assert go(fx)["skip"] == "not_cash"
    fx.plans[USER][1][0]["debt"] = USDC
    fx.balance = 10 ** 17
    assert go(fx)["skip"] == "balance"
    fx.balance = 10 ** 19
    fx.ch.limits["max_gas_gwei"]["polygon"] = 300
    assert go(fx)["skip"] == "gas_price_over_cap"
    fx.ch.limits["max_gas_gwei"]["polygon"] = 500
    fx.ch.ledger.add(loss_usd=1.999)
    assert go(fx)["skip"] == "daily_loss_limit"
    bot.KILL.write_text("")
    assert go(fx)["skip"] == "kill_switch"
    assert fx.s["ready"] == 0


def test_small_ones_leave_the_balance_for_the_next_big_one(fx, monkeypatch):
    """見張りの側と同じ決まり（bot.py の Chain.keep）：更新の値段で 1,000 万ガス（勝っても POL が足されない小口は 3,000 万ガス）を残せるときだけ出す。"""
    ch = SimpleNamespace(n="polygon", fills=True)
    fx.ch.keep = lambda *a: bot.Chain.keep(ch, *a)
    need = (int(900_000 * 1.3) + 21_000) * (P + 1)
    for profit, fills, room in ((310, True, 10_000_000), (310, False, 10_000_000), (18, True, 10_000_000), (1, True, 30_000_000), (18, False, 30_000_000)):
        ch.fills = fills
        monkeypatch.setattr(bot, "rpc", sim_rpc(profit=profit * 10 ** 6))
        fx.done, fx.balance = {}, need + room * P - 1
        assert go(fx)["skip"] == "balance"
        fx.balance += 1
        assert "skip" not in go(fx)
    assert bot.Chain.keep(SimpleNamespace(n="arbitrum", fills=False), 1, P, 0.05) == 0 and bot.Chain.keep(ch, 1, 3000 * 10 ** 9, 0.05) == 50 * 10 ** 18
    assert bot.Chain.keep(ch, 30, P, 0.05) == 0 and bot.Chain.keep(ch, 30, P, 0.05, 10_000_000) == 10_000_000 * P


def test_the_balance_is_taken_before_the_send(fx, monkeypatch):
    """12-30：送った後に押さえていたので、署名と送信の間に見張りの側が同じ残高を配った（同時に送る 150 場面で 2 回、残高を約 3% 超えた → 180 場面で 0）。出せなかったら返す。"""
    monkeypatch.setattr(bot, "rpc", sim_rpc())
    monkeypatch.setattr(bot, "MODE", "send")
    one, held = (int(900_000 * 1.3) + 21_000) * (P + 1), []

    def send(what):
        def f(best, gas, cost, price, nonce=None):
            held.append(fx.box.wei)
            if what is Exception:
                raise RuntimeError("insufficient funds")
            return what
        return f
    for what, after in ((Exception, 0), (None, 0), (("0xh", time.time(), 0.02), one)):
        monkeypatch.setattr(fx, "send", send(what))
        fx.done = {}
        go(fx)
        assert held.pop() == one and fx.box.wei == after


def test_it_stops_after_a_quarter_of_the_balance_without_a_win(fx, monkeypatch):
    """急落の日に、更新のたびに外れて残高を使い切らない。勝てば（または 10 分たてば）また出せる。"""
    monkeypatch.setattr(bot, "rpc", sim_rpc())
    monkeypatch.setattr(bot, "MODE", "send")
    monkeypatch.setattr(fx, "send", lambda best, gas, cost, price, nonce=None: ("0xh", time.time(), cost))
    one = (int(900_000 * 1.3) + 21_000) * (P + 1)
    fx.balance = 12 * one + 10 ** 15      # ちょうど 3 本分が残高の 4 分の 1 に収まる
    seen = []
    for _ in range(5):
        fx.done = {}
        seen.append(go(fx).get("skip"))
    assert seen == [None, None, None, "losing", "losing"] and fx.s["losing"] == 2
    rec = {"gasUsed": hex(900_000), "effectiveGasPrice": hex(P), "status": "0x1", "transactionIndex": "0x1", "logs": []}
    monkeypatch.setattr(bot, "rpc", lambda *a, **k: rec)
    ev = {"t": time.time(), "debt": USDC, "debt_price": 10 ** 8, "debt_dec": 6, "profit_usd": 18.0}
    fx.settle(dict(ev), ("0xh", time.time(), 0.1))      # 勝ち
    monkeypatch.setattr(bot, "rpc", sim_rpc())
    fx.done = {}
    assert "skip" not in go(fx) and len(fx.spent) == 1
    fx.spent = [(time.time() - 599, 12 * one)]
    fx.done = {}
    assert go(fx)["skip"] == "losing"
    fx.spent = [(time.time() - 601, 12 * one)]
    assert "skip" not in go(fx)


def test_same_user_is_not_repeated_within_ten_seconds(fx, monkeypatch):
    monkeypatch.setattr(bot, "rpc", sim_rpc())
    assert go(fx) and go(fx) is None


def test_send_puts_a_same_price_self_tx_first_then_one_wei_more(fx, monkeypatch):
    out = []

    def rpc(chain, method, params, timeout=8, bulk=False):
        if method == "eth_getTransactionCount":
            return "0x7"
        out.append((method, params[0]))
        return "0xhash%d" % len(out)
    monkeypatch.setattr(bot, "rpc", rpc)
    monkeypatch.setattr(bot, "sign_tx", lambda tx, signer: tx)
    best = {**fx.plans[USER][1][0], "user": USER, "profit": 18 * 10 ** 6, "profit_usd": 18.0, "gas_used": 900_000}
    h, _, cost, _ = fx.send(best, 1_170_000, 0.02, P)
    a, b = out[0][1], out[1][1]
    assert h == "0xhash2" and (a["nonce"], b["nonce"]) == (7, 8)
    assert a["to"] == bot.OWNER and a["value"] == 0 and a["gas"] == 21000 and a["maxFeePerGas"] == a["maxPriorityFeePerGas"] == P
    assert b["to"] == fx.ch.contract and b["value"] == 0 and b["maxFeePerGas"] == b["maxPriorityFeePerGas"] == P + 1
    assert int(b["data"][-64:], 16) or b["data"]             # 最低利益が入っている
    want = bot.liq_data(WPOL, USDC, USER, 10 ** 8, b"\x01" * 43, 18 * 10 ** 6 * 8 // 10).hex()
    assert b["data"] == "0x" + want


def test_amounts():
    assert follow.amounts(10 ** 9, 1000, 1000) == [10 ** 9 + 10 ** 6 + 1]
    assert follow.amounts(8000, 3000, 3000) == [4000, 8009]
    assert follow.amounts(9000, 9000, 9000) == [4500, 2500]
    assert follow.amounts(88000, 88000, 88000) == [44000, 10000, 5000, 2500]


def test_race_is_judged_by_when_the_winner_was_seen(fx, monkeypatch):
    win = {"transactionHash": "0xw", "blockNumber": "0x10", "transactionIndex": "0x5", "topics": [0, 0, 0, "0x" + "0" * 24 + USER[2:]]}
    t = 1000.0

    def rpc(chain, method, params, timeout=8, bulk=False):
        return {"eth_getTransactionReceipt": {"blockNumber": "0x10", "transactionIndex": "0x3"}, "eth_getLogs": [win],
                "qd_seenAt": {"0xw": t + 0.3}}[method]
    monkeypatch.setattr(bot, "rpc", rpc)
    for ms, k in ((200, "won_race"), (400, "lost_race")):
        ev = {"t": t, "oracle_tx": "0xo", "user": USER, "hit": [USER], "profit_usd": 5.0, "ready_ms": ms}
        fx.check(ev, None)
        assert ev["race"] == k and ev["winner_ms"] == 300 and fx.s[k] == 1


def test_the_same_update_is_looked_up_once_for_everyone(fx, monkeypatch):
    """12-30 の確認：1 つの更新で 5 人を見送ると、記録のためだけの問い合わせが 2 → 10 回に増えていた。"""
    asked = []
    monkeypatch.setattr(bot, "rpc", lambda chain, m, p, *a, **k: asked.append(m) or {"eth_getTransactionReceipt": {"blockNumber": "0x10", "transactionIndex": "0x3"}, "eth_getLogs": []}[m])
    ts = [threading.Thread(target=fx.check, args=({"t": 1.0, "oracle_tx": "0xo", "user": USER, "hit": [USER], "skip": "not_positive"}, None)) for _ in range(5)]
    [x.start() for x in ts]
    [x.join(5) for x in ts]
    assert sorted(asked) == ["eth_getLogs", "eth_getTransactionReceipt"]
    fx.check({"t": 1.0, "oracle_tx": "0xnext", "user": USER, "hit": [USER], "skip": "not_positive"}, None)
    assert len(asked) == 4 and set(fx.after) == {"0xo", "0xnext"}
    # 読めなかったら、待っている人にも失敗を渡す（黙って「だれも取っていない」にしない）
    monkeypatch.setattr(bot, "rpc", lambda *a, **k: 1 / 0)
    for _ in range(2):
        with pytest.raises(ZeroDivisionError):
            fx.check({"t": 1.0, "oracle_tx": "0xbad", "user": USER, "hit": [USER]}, None)


def test_quote_falls_back_to_single_when_a_thin_pool_burns_all_gas(fx, monkeypatch):
    def mc(chain, calls, par=False):
        if len(calls) > 1:
            raise RuntimeError('{"code": -32000, "message": "out of gas"}')
        return [(True, (5).to_bytes(32, "big"))]
    monkeypatch.setattr(bot, "multicall", mc)
    o = (WPOL, 1, 1, "direct:500", b"\x01" * 43)
    assert fx.quote([o, o, o]) == [5, 5, 5]


def test_plan_uses_the_weth_route_when_the_direct_pool_is_thin(fx, monkeypatch):
    """12-23：99489697（借金 17,955 ドル、担保 WPOL・借入 USDC.e）の形。直のプールは大きい額で滑り、WETH を挟む道がいちばん残る。"""
    usdce, asked = "0x2791bca1f2de4661ed88a30c99a7a9449aa84174", []
    fx.bonus = {WPOL: 1.1}
    fx.ch.positions = lambda u: ([(usdce, 17_955 * 10 ** 6, 6, 10 ** 8, 17_955.0)], [(WPOL, 455_000 * 10 ** 18, 18, 5_400_000, 24_596.0)])

    def quote(part):
        out = []
        for c, amt, got, name, path in part:
            asked.append(name)
            v = amt / 1e6
            gain = {"direct:500": v * .05 - v * v * 6e-5, "hop:weth:500/500": v * .06 - v * v * 6e-6}.get(name)
            out.append(int((v + gain) * 1e6) if gain is not None else None)
        return out
    monkeypatch.setattr(fx, "quote", quote)
    best = fx.make_plan(USER)[0]
    assert best["fee"] == "hop:weth:500/500" and 4_900 < best["amount"] / 1e6 < 5_100 and best["est_usd"] > 140
    assert {n for n in asked if "weth" in n} == {"hop:weth:500/500", "hop:weth:500/3000"}      # 読む回数を増やしすぎない
    # 担保か借入が WETH のときは足さない
    asked.clear()
    fx.ch.positions = lambda u: ([(bot.WETH_MID["polygon"], 10 ** 18, 18, 1460 * 10 ** 8, 1460.0)], [(WPOL, 40_000 * 10 ** 18, 18, 5_400_000, 2_160.0)])
    fx.make_plan(USER)
    assert asked and not [n for n in asked if "weth" in n]


def _three(fx, monkeypatch, profits, send=None):
    """1 回の更新で 3 人（以上）が割れる。profits：借り手の順の利益（USDC）。None は清算の試算が取り消し。"""
    users = ["0x%040x" % (0xA0 + i) for i in range(len(profits))]
    plan = fx.plans[USER][1][0]
    fx.near = [(1.0005, u) for u in users]
    fx.plans = {u: (time.time(), [{**plan, "est_usd": float(p or 1)}]) for u, p in zip(users, profits)}
    by, out, laters = dict(zip(users, profits)), [], []

    def rpc(chain, method, params, timeout=8, bulk=False):
        if method == "eth_getTransactionCount":
            return "0x7"
        if method == "eth_sendRawTransaction":
            out.append(params[0])
            return send(params[0]) if send else "0xh%d" % params[0]["nonce"]
        calls = params[0]["blockStateCalls"][0]["calls"]
        ok = {"status": "0x1", "gasUsed": hex(900_000), "returnData": "0x"}
        rows = [(True, encode(["uint256"] * 6, [0, 0, 0, 0, 0, int(.999e18)]))] * len(users)
        res = [ok]
        for c in calls[1:]:
            if c["to"] == bot.MULTICALL3:
                res.append({**ok, "returnData": "0x" + encode(["(bool,bytes)[]"], [rows]).hex()})
            else:
                u = next(u for u in users if u[2:] in c["data"])
                res.append({**ok, "returnData": hex(int(by[u] * 10 ** 6))} if by[u] is not None else {**ok, "status": "0x0"})
        return [{"calls": res}]
    monkeypatch.setattr(bot, "rpc", rpc)
    monkeypatch.setattr(bot, "sign_tx", lambda tx, signer: tx)
    monkeypatch.setattr(bot, "MODE", "send")
    fx._later = lambda ev, sent: laters.append((ev, sent))
    return users, out, laters


def test_one_update_sends_up_to_three_borrowers_behind_one_self_tx(fx, monkeypatch):
    """12-23：前は 1 回の更新で 1 人だけ。後は利益の大きい順に 3 人まで、番号を続けて出す。"""
    monkeypatch.setattr(follow, "MULTI_MAX", 3)
    users, out, laters = _three(fx, monkeypatch, [27, 58, None, 31, 5])
    go(fx)
    assert [t["nonce"] for t in out] == [7, 8, 9, 10] and out[0]["to"] == bot.OWNER and {t["to"] for t in out[1:]} == {fx.ch.contract}
    assert [t["maxFeePerGas"] for t in out] == [P, P + 1, P + 1, P + 1] and all(t["maxFeePerGas"] == t["maxPriorityFeePerGas"] and t["value"] == 0 for t in out)
    assert [ev["user"] for ev, _ in laters] == [users[1], users[3], users[0]]
    assert "follows" not in laters[0][0] and laters[1][0]["follows"] == users[1] and fx.s["sent"] == 3 and fx.s["sent_more"] == 2
    for t, p in zip(out[1:], (58, 31, 27)):                      # 最低利益（試算の 8 割）は 1 本ずつに入る
        assert int(t["data"][2 + 8 + 64 * 5:2 + 8 + 64 * 6], 16) == p * 10 ** 6 * 8 // 10


def test_followers_pass_the_same_guards(fx, monkeypatch):
    users, out, laters = _three(fx, monkeypatch, [58, 0.001, 31])        # 2 人目は赤字、3 人目は黒字
    go(fx)
    assert [ev["user"] for ev, s in laters if s] == [users[0], users[2]] and len(out) == 3
    fx.done, out[:], laters[:] = {}, [], []
    bot.KILL.write_text("")
    assert go(fx)["skip"] == "kill_switch" and not out and len(laters) == 1       # 1 人目を出せなければ、残りも出さない


def test_waiting_followers_never_pass_the_daily_cap(fx, monkeypatch, tmp_path):
    fx.ch.ledger = bot.Ledger(tmp_path / "l.json")
    users, out, laters = _three(fx, monkeypatch, [580, 310, 270])      # 100 ドル以上は、1 日の上限を満額まで使える
    go(fx)
    one = fx.ch.ledger.held / 3
    assert len(out) == 4 and one > 0
    fx.done, out[:], laters[:] = {}, [], []
    fx.ch.ledger.held, fx.ch.limits["n_daily_loss_usd"] = 0.0, one * 2.5
    go(fx)
    assert len(out) == 3 and fx.ch.ledger.held <= one * 2.5 and laters[-1][0]["skip"] == "daily_loss_limit"


@pytest.mark.parametrize("usd,part", [(27, 0.25), (58, 0.75), (580, 1.0)])
def test_a_small_follower_may_use_only_part_of_the_daily_cap(fx, monkeypatch, tmp_path, usd, part):
    """12-30：急落の日に、小口の外れのガス代が 1 日の上限を使い切って、その後の大口を出せなくならないように。"""
    fx.ch.ledger, cap = bot.Ledger(tmp_path / "l.json"), fx.ch.limits["n_daily_loss_usd"]
    users, out, laters = _three(fx, monkeypatch, [usd])
    fx.ch.ledger.held = cap * part - 1e-6                         # あと少しで、この見込みの人の分がなくなる
    assert go(fx)["skip"] == "daily_loss_limit" and not out
    fx.ch.ledger.held = max(0.0, cap * part - 0.5)
    go(fx)
    assert len(out) == 2 and fx.ch.ledger.held <= cap * part


def test_a_refused_follower_keeps_the_first_and_frees_its_hold(fx, monkeypatch, tmp_path):
    fx.ch.ledger = bot.Ledger(tmp_path / "l.json")

    def send(t):
        if t["nonce"] == 9:
            raise RuntimeError("insufficient funds")
        return "0xh%d" % t["nonce"]
    users, out, laters = _three(fx, monkeypatch, [58, 31], send)
    go(fx)
    assert [ev["user"] for ev, s in laters] == [users[0]] and laters[0][1][0] == "0xh8"
    assert fx.ch.ledger.held == pytest.approx(laters[0][1][2]) and fx.s["errors"] == 1 and fx.box.last == 8


# ---- 12-24：1 本目を先に署名する・チップと上限が違う更新（notes/2026-12-24-0200-polygon-follow-faster.md） ----
BEST = {"collateral": WPOL, "debt": USDC, "amount": 10 ** 8, "fee": "direct:500", "path": b"\x01" * 43, "debt_price": 10 ** 8, "debt_dec": 6,
        "est_usd": 15.0, "user": USER, "profit": 18 * 10 ** 6, "profit_usd": 18.0, "gas_used": 900_000}


def test_gas_price_copies_tip_and_cap():
    g = follow.gas_price
    assert g({"type": "0x0", "gasPrice": hex(P)}) == P and g({"type": "0x0", "gasPrice": hex(P)}).tip == P
    same = g({"type": "0x2", "maxFeePerGas": hex(P), "maxPriorityFeePerGas": hex(P), "gasPrice": hex(P - 9)})
    assert same == P and same.tip == P                                  # type 2 は gasPrice（実効の値）ではなく上限を使う
    fl = g({"type": "0x2", "maxFeePerGas": hex(4 * P), "maxPriorityFeePerGas": hex(P // 4)})
    assert fl == 4 * P and fl.tip == P // 4
    assert follow.fees(fl) == (P // 4, 4 * P) and follow.fees(fl, 1) == (P // 4 + 1, 4 * P + 1)
    assert follow.fees(P, 1) == (P + 1, P + 1)                          # ただの整数（前からの呼び方）はチップ＝上限


def live(fx, monkeypatch, hold_sim=True, sign=None, **kw):
    """本番（MODE=send）の 1 回分。署名と送信を順に記録する。hold_sim：試算の返事を、先の署名が終わるまで待たせる。"""
    log, sim = [], sim_rpc(**kw)

    def rpc(chain, method, params, timeout=8, bulk=False):
        if method == "eth_sendRawTransaction":
            log.append(("send", params[0]))
            return "0xh%d" % params[0]["nonce"]
        if method == "eth_simulateV1" and hold_sim and fx.pre_job is not None:
            fx.pre_job.result(5)
        if method == "eth_simulateV1":
            log.append(("sim", None))
        return sim(chain, method, params, timeout, bulk)

    def sign_tx(tx, signer):
        log.append(("sign", tx))
        return sign(tx) if sign else tx
    monkeypatch.setattr(bot, "rpc", rpc)
    monkeypatch.setattr(bot, "sign_tx", sign_tx)
    monkeypatch.setattr(bot, "MODE", "send")
    return log


def test_first_tx_is_signed_while_simulating_and_sent_before_the_second_signature(fx, monkeypatch):
    """前：試算の後に署名 2 回 → 1 本目。後：1 本目は試算の間に署名済みで、試算の後は「1 本目を送る → 清算を署名 → 清算を送る」。"""
    log = live(fx, monkeypatch)
    ev = go(fx)
    kinds = [k for k, _ in log]
    assert ev["sent"][0] == "0xh8" and kinds.index("sign") < kinds.index("sim")          # 1 本目の署名は試算の返事より前
    after = log[kinds.index("sim") + 1:]
    assert [k for k, _ in after if k == "sign"] == ["sign"]                               # 試算の後の署名は 1 回（清算）
    a, b = [t for k, t in after if k == "send"]
    assert (a["nonce"], a["to"], a["gas"], a["value"], a["data"]) == (7, bot.OWNER, 21000, 0, "0x") and a["maxFeePerGas"] == a["maxPriorityFeePerGas"] == P
    assert (b["nonce"], b["to"], b["value"]) == (8, fx.ch.contract, 0) and b["maxFeePerGas"] == b["maxPriorityFeePerGas"] == P + 1
    sends = [i for i, (k, t) in enumerate(after) if k == "send"]
    liq_sign = next(i for i, (k, t) in enumerate(after) if k == "sign")
    assert after[liq_sign][1]["to"] == fx.ch.contract and liq_sign < sends[1]             # 清算は署名してから送る
    assert fx.s["presigned"] == 1 and fx.s["presign_used"] == 1 and fx.anchors == {} and fx.box.last == 8
    assert fx.s["send_timing"][-1]["presigned"] is True and fx.s["sign_ms"]["n"] == 2


@pytest.mark.parametrize("kw,skip", [({"hf": 1.0001}, None), ({"liq_ok": False}, None), ({"profit": 20_000}, "not_positive"), ({}, "kill_switch"),
                                     ({}, "balance"), ({}, "daily_loss_limit"), ({}, "quiet")])
def test_a_presigned_first_tx_is_never_sent_without_the_guards(fx, monkeypatch, kw, skip):
    """先に署名してあっても、試算が通らない・赤字・停止スイッチ・残高・1 日の上限・RAIN の時間のどれかに掛かれば 1 本も送らない。"""
    log = live(fx, monkeypatch, **kw)
    if skip == "kill_switch":
        bot.KILL.write_text("")
    if skip == "balance":
        fx.balance = 10 ** 17
    if skip == "daily_loss_limit":
        fx.ch.ledger.add(loss_usd=1.999)
    if skip == "quiet":
        monkeypatch.setattr(bot, "quiet", lambda chain, now=None: True)
    ev = go(fx)
    fx.pre_job.result(5)
    assert [k for k, _ in log if k == "send"] == [] and fx.s["sent"] == 0 and fx.s["presigned"] == 1
    assert [t["to"] for k, t in log if k == "sign"] == [bot.OWNER]                        # 署名したのは自分あての 1 本だけ
    if skip:
        assert ev["skip"] == skip


def test_not_cash_debt_is_not_sent_even_with_a_presigned_first_tx(fx, monkeypatch):
    log = live(fx, monkeypatch)
    fx.plans[USER][1][0]["debt"] = LINK
    assert go(fx)["skip"] == "not_cash" and [k for k, _ in log if k == "send"] == []


def test_no_presign_outside_live_mode(fx, monkeypatch):
    log = live(fx, monkeypatch)
    monkeypatch.setattr(bot, "MODE", "dryrun")
    assert go(fx)["sent"] is None and fx.pre_job is None and [k for k, _ in log if k in ("sign", "send")] == []


def test_a_stale_presigned_tx_is_not_used_when_the_nonce_moved(fx, monkeypatch):
    """先の署名の後に、同じアドレスの別の送信で番号が進んだ：古い 1 本は使わず、前と同じく 2 本とも署名する。"""
    log = live(fx, monkeypatch)
    fx.anchors[(7, P, P)] = {"stale": True}
    fx.box.last, fx.box.at = 8, time.time()
    h, *_ = fx.send(BEST, 1_170_000, 0.02, follow.Fee(P))
    sent = [t for k, t in log if k == "send"]
    assert h == "0xh10" and [t["nonce"] for t in sent] == [9, 10] and all("stale" not in t for t in sent)
    assert sorted(t["nonce"] for k, t in log if k == "sign") == [9, 10] and fx.s.get("presign_used", 0) == 0
    assert fx.s["send_timing"][-1]["presigned"] is False


def test_a_presigned_tx_for_another_price_is_not_used(fx, monkeypatch):
    log = live(fx, monkeypatch)
    fx.anchors[(7, P - 1, P)] = {"other": True}
    fx.anchors[(7, P, P + 1)] = {"other": True}
    fx.send(BEST, 1_170_000, 0.02, follow.Fee(P))
    assert all("other" not in t for k, t in log if k == "send") and len([1 for k, _ in log if k == "sign"]) == 2


def test_same_nonce_and_price_is_signed_once(fx, monkeypatch):
    """更新が続いても、番号と価格が同じなら 1 本目の署名（KMS）は 1 回だけ。"""
    log = live(fx, monkeypatch, hf=1.0001)
    for _ in range(3):
        go(fx)
        fx.pre_job.result(5)
    assert len([1 for k, _ in log if k == "sign"]) == 1 and fx.s["presigned"] == 1 and fx.s["presign_cached"] == 2
    go(fx, oracle_tx(gasPrice=hex(P + 10 ** 9)))
    fx.pre_job.result(5)
    assert fx.s["presigned"] == 2 and set(fx.anchors) == {(7, P, P), (7, P + 10 ** 9, P + 10 ** 9)}


def test_presign_has_a_daily_cap_and_a_small_memory(fx, monkeypatch):
    log = live(fx, monkeypatch, hf=1.0001)
    monkeypatch.setattr(follow, "PRESIGN_MAX_DAY", 2)
    monkeypatch.setattr(follow, "PRESIGN_KEEP", 1)
    for i in range(4):
        go(fx, oracle_tx(gasPrice=hex(P + i)))
        fx.pre_job.result(5)
    assert len([1 for k, _ in log if k == "sign"]) == 2 and fx.s["presign_over_day"] == 2 and list(fx.anchors) == [(7, P + 1, P + 1)]


def test_the_most_used_price_stays_in_memory(fx, monkeypatch):
    """よく来る価格（12-24 の実測で 170 件中 125 件が同じ 325 gwei）の 1 本は、ほかの価格が続いても捨てない（最近使った順）。"""
    log = live(fx, monkeypatch, hf=1.0001)
    monkeypatch.setattr(follow, "PRESIGN_KEEP", 2)
    for d in (0, 1, 0, 2, 0, 3, 0):
        go(fx, oracle_tx(gasPrice=hex(P + d)))
        fx.pre_job.result(5)
    assert len([1 for k, _ in log if k == "sign"]) == 4 and list(fx.anchors) == [(7, P + 3, P + 3), (7, P, P)]


def test_send_still_works_when_presign_fails(fx, monkeypatch):
    """先の署名が失敗しても、前と同じ道（試算の後に 2 本とも署名）で送る。"""
    n = []

    def sign(tx):
        n.append(1)
        if len(n) == 1:
            raise OSError("kms throttled")
        return tx
    log = live(fx, monkeypatch, sign=sign)
    ev = go(fx)
    assert ev["sent"][0] == "0xh8" and fx.s["presign_failed"] == 1 and [t["nonce"] for k, t in log if k == "send"] == [7, 8]
    assert fx.s["send_timing"][-1]["presigned"] is False


def test_a_failed_second_signature_after_the_first_was_sent_counts_the_worst_case(fx, monkeypatch):
    """1 本目を出した後で清算の署名に失敗：番号を 1 つ進め、最悪の額を損に数える（1 日の上限に入る）。"""
    def sign(tx):
        if tx["to"] != bot.OWNER:
            raise RuntimeError("kms down")
        return tx
    log = live(fx, monkeypatch, sign=sign)
    assert go(fx) is None and fx.s["last_error"].startswith("AnchorSent")
    for _ in range(200):                  # 1 本目の送信は裏のスレッド
        if any(k == "send" for k, _ in log):
            break
        time.sleep(0.01)
    assert [t["nonce"] for k, t in log if k == "send"] == [7] and fx.box.last == 7
    assert fx.ch.ledger.rows and fx.ch.ledger.rows[-1]["loss_usd"] > 0 and fx.ch.ledger.held == 0 and fx.s["sent"] == 0


def test_floating_fee_update_is_followed_with_the_same_tip_and_cap(fx, monkeypatch):
    """12-24：type 2 でチップと上限が違う更新。1 本目は 2 つをそのまま写し、清算は両方 1 wei 高い。費用は上限で数える。"""
    tip, cap = 75 * 10 ** 9, 400 * 10 ** 9
    log = live(fx, monkeypatch)
    ev = go(fx, oracle_tx(type="0x2", maxFeePerGas=hex(cap), maxPriorityFeePerGas=hex(tip), gasPrice=hex(325 * 10 ** 9)))
    a, b = [t for k, t in log if k == "send"]
    assert (a["maxPriorityFeePerGas"], a["maxFeePerGas"]) == (tip, cap) and (b["maxPriorityFeePerGas"], b["maxFeePerGas"]) == (tip + 1, cap + 1)
    assert ev["gas_gwei"] == 400 and ev["tip_gwei"] == 75 and fx.s["float_updates"] == 1
    assert ev["gas_cost_usd"] == pytest.approx((1_170_000 + 21000) * (cap + 1) / 1e18 * 0.054, rel=1e-4)      # 実効の 325 ではなく上限の 400 で数える
    # 順位：min(チップ, 上限 − base fee) が、base fee がいくつでも「更新 = 1 本目 < 清算（+1）」
    for base in (0, 250 * 10 ** 9, 330 * 10 ** 9, 399 * 10 ** 9):
        eff = lambda t: min(t["maxPriorityFeePerGas"], t["maxFeePerGas"] - base)  # noqa: E731
        assert eff(a) == min(tip, cap - base) and eff(b) == eff(a) + 1


def test_floating_fee_is_checked_against_the_limits_by_its_cap(fx, monkeypatch):
    """上限（maxFeePerGas）がガス価格の上限を超える更新には、チップが小さくても並ばない。"""
    log = live(fx, monkeypatch)
    ev = go(fx, oracle_tx(type="0x2", maxFeePerGas=hex(501 * 10 ** 9), maxPriorityFeePerGas=hex(30 * 10 ** 9)))
    assert ev["skip"] == "gas_price_over_cap" and [k for k, _ in log if k == "send"] == []
    fx.done = {}
    fx.ch.limits["x_per_tx_usd"] = 0.02                                   # 1 回の上限も上限の価格で数える（400 gwei × 119 万ガス ＝ 0.0257 ドル）
    ev = go(fx, oracle_tx(type="0x2", maxFeePerGas=hex(400 * 10 ** 9), maxPriorityFeePerGas=hex(30 * 10 ** 9)))
    assert ev["skip"] == "gas_cost_over_per_tx_limit" and [k for k, _ in log if k == "send"] == []


def test_followers_copy_the_floating_fee_too(fx, monkeypatch):
    users, out, laters = _three(fx, monkeypatch, [27, 58, 31])
    tip, cap = 75 * 10 ** 9, 400 * 10 ** 9
    go(fx, oracle_tx(type="0x2", maxFeePerGas=hex(cap), maxPriorityFeePerGas=hex(tip)))
    assert [(t["maxPriorityFeePerGas"], t["maxFeePerGas"]) for t in out] == [(tip, cap)] + [(tip + 1, cap + 1)] * 3
    assert [t["nonce"] for t in out] == [7, 8, 9, 10]


def test_prep_reports_how_wide_the_watch_is(fx, monkeypatch):
    """12-24：見張りの幅（40 人）が足りているかを数字で見る。往復は増えない。"""
    users = ["0x%040x" % (0xB0 + i) for i in range(45)]
    hfs = [1.0 + (i + 1) * 0.0004 for i in range(45)]
    fx.ch.watch, fx.feeds_at = users, time.time()
    fx.ch.balance_quote, fx.ch.native_usd = lambda: 1, lambda: 0.05
    calls = []

    def mc(chain, cs, par=False):
        calls.append(len(cs))
        return [(True, encode(["uint256"] * 6, [0, 0, 0, 0, 0, int(h * 1e18)])) for h in hfs]
    monkeypatch.setattr(bot, "multicall", mc)
    monkeypatch.setattr(fx, "make_plan", lambda u: [])
    fx.prep()
    assert calls == [45] and fx.s["near_band"] == 45 and fx.s["near"] == 40 and fx.s["near_max_hf"] == round(hfs[39], 5)


# ---- 12-24：続けて送る数 3 → 5・2 人目からの署名を前倒し（notes/2026-12-24-0500-win-rate.md） ----
def _signed(fx, monkeypatch, profits, **kw):
    users, out, laters = _three(fx, monkeypatch, profits, **kw)
    signs = []

    def sign_tx(tx, signer):
        signs.append(dict(tx))
        return tx
    monkeypatch.setattr(bot, "sign_tx", sign_tx)
    return users, out, laters, signs


def test_one_update_sends_up_to_five_borrowers(fx, monkeypatch):
    """前：3 人まで。後：利益の大きい順に 5 人まで（6 人目は出さない）。番号は続き、値段は 1 人目と同じ。"""
    assert follow.MULTI_MAX == 5
    users, out, laters, signs = _signed(fx, monkeypatch, [27, 58, 9, 31, 5, 44, 12])
    go(fx)
    assert [t["nonce"] for t in out] == [7, 8, 9, 10, 11, 12] and out[0]["to"] == bot.OWNER and {t["to"] for t in out[1:]} == {fx.ch.contract}
    assert [ev["user"] for ev, _ in laters] == [users[i] for i in (1, 5, 3, 0, 6)] and fx.s["sent"] == 5 and fx.s["sent_more"] == 4
    assert [t["maxFeePerGas"] for t in out] == [P] + [P + 1] * 5 and all(t["value"] == 0 for t in out)
    for t, p in zip(out[1:], (58, 44, 31, 27, 12)):
        assert int(t["data"][2 + 8 + 64 * 5:2 + 8 + 64 * 6], 16) == p * 10 ** 6 * 8 // 10


def test_followers_are_signed_early_and_sent_unchanged(fx, monkeypatch):
    """2 人目からは、1 人目を出す前に署名が始まっている。送る取引は、前倒ししないときと 1 バイトも変わらない。"""
    users, out, laters, signs = _signed(fx, monkeypatch, [58, 31, 27])
    go(fx)
    assert fx.s["more_presigned"] == 2 and fx.s["more_presign_used"] == 2
    assert len([t for t in signs if t["to"] == fx.ch.contract]) == 3          # 清算 3 本の署名は 1 回ずつ（署名し直していない）
    early = out[:]
    fx.done, fx.box.last, fx.box.at, fx.box.out, out[:] = {}, -1, 0.0, {}, []
    (bot.nonce_dir() / "polygon.json").unlink()                              # 番号の共有の記録（案 C）も最初に戻す
    monkeypatch.setattr(follow, "MORE_PRESIGN", False)
    go(fx)
    assert out == early and [t["nonce"] for t in out] == [7, 8, 9, 10] and fx.s["more_presigned"] == 2


def test_an_early_signature_with_a_stale_nonce_is_not_used(fx, monkeypatch):
    """2 人目を見送ると 3 人目の番号が 1 つ前にずれる。先に署名したもの（番号が違う）は使わず、正しい番号で署名し直す。"""
    users, out, laters, signs = _signed(fx, monkeypatch, [58, 31, 27])
    fx.plans[users[1]][1][0]["debt"] = "0x" + "ee" * 20                       # 2 人目は CASH でない借入：見送る
    go(fx)
    assert [t["nonce"] for t in out] == [7, 8, 9] and users[2][2:] in out[2]["data"]
    assert fx.s.get("more_presign_used", 0) == 0
    assert sorted(t["nonce"] for t in signs if t["to"] == fx.ch.contract) == [8, 9, 9, 10]      # 9・10 が先の署名、もう 1 つの 9 が署名し直し
    assert not [t for t in out if t["nonce"] == 10]                          # 番号 10 で署名した取引は、どこにも出ていない


@pytest.mark.parametrize("guard", ["kill_switch", "daily_loss_limit", "not_cash"])
def test_early_signed_followers_are_never_sent_without_the_guards(fx, monkeypatch, tmp_path, guard):
    users, out, laters, signs = _signed(fx, monkeypatch, [58, 31, 27])
    if guard == "kill_switch":
        bot.KILL.write_text("")
    elif guard == "daily_loss_limit":                                        # 1 人目の分しか枠が無い
        fx.ch.ledger = bot.Ledger(tmp_path / "l.json")
        fx.ch.limits["n_daily_loss_usd"] = fx.gas_cost({"gas_used": 900_000, "fee": "direct:500"}, P)[1] * 1.5
    else:                                                                    # 2 人目・3 人目の借入が CASH でない
        for u in users[1:]:
            fx.plans[u][1][0]["debt"] = "0x" + "ee" * 20
    go(fx)
    assert len(out) == {"kill_switch": 0, "daily_loss_limit": 2, "not_cash": 2}[guard]
    assert not [t for t in out if t["nonce"] > 8]


def test_followers_go_out_when_early_signing_fails(fx, monkeypatch):
    users, out, laters = _three(fx, monkeypatch, [58, 31, 27])
    early = [2]

    def sign_tx(tx, signer):
        if tx["to"] == fx.ch.contract and tx["nonce"] > 8 and early[0] > 0:      # 先の署名 2 回だけ落ちる
            early[0] -= 1
            raise TimeoutError("kms")
        return tx
    monkeypatch.setattr(bot, "sign_tx", sign_tx)
    go(fx)
    assert [t["nonce"] for t in out] == [7, 8, 9, 10] and fx.s["sent"] == 3


# ---- 12-24：端数が残って必ず落ちる額を外し、「担保を全部受け取る」額を足す（notes/2026-12-24-0500-win-rate.md） ----
def test_plan_amounts_drops_doomed_amounts_and_adds_all_of_the_collateral():
    pa, usdc = follow.plan_amounts, 10 ** 6
    # 0x7bd0fd5c…（98479312）：借入 USDC 2,427、担保 AAVE 1,346（上乗せ 7.5%）。半分（1,213）は担保に 42 ドル残って落ちる → 担保を全部（1,252）
    got = pa([2427 * usdc // 2, 2430 * usdc], 2427 * usdc, 2427.0, 1346.0, 1.075, 2427.0)
    assert len(got) == 1 and 1251 * usdc < got[0][1] < 1253 * usdc and got[0][1] < got[0][0] < got[0][1] * 1.006
    # 担保が十分ある（今までどおり）：半分と全額をそのまま
    assert pa([1500 * usdc, 3003 * usdc], 3000 * usdc, 3000.0, 9000.0, 1.05, 3000.0) == [(1500 * usdc, 1500 * usdc), (3003 * usdc, 3003 * usdc)]
    # 借入が 2 つあって、この借入は 1,527 ドル：半分は借入に 763 ドル残って落ちる。全額は残す
    assert pa([763 * usdc, 1529 * usdc], 1527 * usdc, 1527.0, 4945.0, 1.085, 4018.0) == [(1529 * usdc, 1529 * usdc)]
    # 両方 2,000 ドル以上のときは半分まで：担保を全部受け取る額が半分を超えるなら足さない
    assert pa([5000 * usdc], 10_000 * usdc, 10_000.0, 8_000.0, 1.05, 10_000.0) == [(5000 * usdc, 5000 * usdc)]
    # 大口の小分け（1 万・5,000・2,500 ドル）は変わらない
    big = [50_000 * usdc, 10_000 * usdc, 5_000 * usdc, 2_500 * usdc]
    assert pa(big, 100_000 * usdc, 100_000.0, 150_000.0, 1.05, 100_000.0) == [(a, a) for a in big]


def test_make_plan_takes_all_of_a_small_collateral(fx, monkeypatch):
    """前：半分の返済だけを見積もり、本番の試算で MustNotLeaveDust。後：担保を全部受け取る額で計画が立つ（利益は実際に返る額で数える）。"""
    aave = "0xd6df932a45c0f255f85145f286ea0b292b21c90b"
    fx.bonus = {aave: 1.075}
    fx.ch.positions = lambda u: ([(USDC, 2427 * 10 ** 6, 6, 10 ** 8, 2427.0)], [(aave, 14 * 10 ** 18, 18, 9614 * 10 ** 6, 1346.0)])
    monkeypatch.setattr(fx, "quote", lambda part: [int(got / 1e18 * 96.14 * 0.99 * 1e6) for c, amt, got, name, path in part])
    plans = fx.make_plan(USER)
    assert plans and all(1252 * 10 ** 6 < p["amount"] < 1260 * 10 ** 6 for p in plans)          # 半分（1,213）の案は無い
    assert 60 < plans[0]["est_usd"] < 82                                                        # 1,346 × 0.99 − 1,252 ≒ 80（頼む額 1,258 で数えると 74）


def test_v2_keeps_its_amounts():
    spec = importlib.util.spec_from_file_location("follow_v2_t", Path(follow.__file__).with_name("follow_v2.py"))
    assert "def plan_amounts(amts, *_)" in Path(spec.origin).read_text(encoding="utf-8")
