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
    assert out == [7, 8, 9, 10]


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

    def rpc(chain, m, p, timeout=8, bulk=False):
        assert m == "eth_sendRawTransaction"
        out.append(p[0]["nonce"])
        if out.count(7) == 1 and p[0]["nonce"] == 7:
            raise RuntimeError("busy")
        return "0xh%d" % p[0]["nonce"]
    monkeypatch.setattr(bot, "rpc", rpc)
    monkeypatch.setattr(bot, "sign_tx", lambda tx, signer: tx)
    best = {**fx.plans[USER][1][0], "user": USER, "profit": 18 * 10 ** 6, "profit_usd": 18.0, "gas_used": 900_000}
    assert fx.send(best, 1_170_000, 0.02, P, bot.submit(lambda: "0x7"))[0] == "0xh8" and out == [7, 8, 7]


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


def test_unrelated_feed_and_floating_price_make_no_rpc(fx, monkeypatch):
    monkeypatch.setattr(bot, "rpc", lambda *a, **k: pytest.fail("rpc"))
    assert go(fx, oracle_tx(to="0x" + "cd" * 20)) is None
    assert go(fx, oracle_tx(type="0x2", maxFeePerGas=hex(P), maxPriorityFeePerGas=hex(P - 5))) is None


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
    h, _, cost = fx.send(best, 1_170_000, 0.02, P)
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
    users, out, laters = _three(fx, monkeypatch, [58, 31, 27])
    go(fx)
    one = fx.ch.ledger.held / 3
    assert len(out) == 4 and one > 0
    fx.done, out[:], laters[:] = {}, [], []
    fx.ch.ledger.held, fx.ch.limits["n_daily_loss_usd"] = 0.0, one * 2.5
    go(fx)
    assert len(out) == 3 and fx.ch.ledger.held <= one * 2.5 and laters[-1][0]["skip"] == "daily_loss_limit"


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
