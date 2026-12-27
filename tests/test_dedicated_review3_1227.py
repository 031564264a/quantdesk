"""12-27：専用の本番 bot 4 本（arb_cycle_polygon・liq_flash_l2・liq_morpho_base・morpho_hold_base）の、外部レビューで本当に起きると確かめた分の直し。
通信は全部偽物。実際の中継・チェーンには出ない（notes/2026-12-27-1200-review3-dedicated.md）。"""
import importlib.util
import json
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

pytest.importorskip("eth_abi")
from eth_abi import decode, encode  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
BOTS = ROOT / "live" / "bots"
T_TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
GWEI = 10 ** 9


def today(days=0):
    return (datetime.now(timezone.utc) + timedelta(days=days)).strftime("%Y-%m-%d")


def A(n):
    return "0x" + format(0xB0B0B0B0000 + n, "040x")


def load(name, tmp_path, monkeypatch, file="bot.py"):
    monkeypatch.setenv("QD_NONCE_DIR", str(tmp_path / "nonce"))
    d = BOTS / name
    sys.path.insert(0, str(d))
    try:
        spec = importlib.util.spec_from_file_location(f"ded1227_{name}_{file[:-3]}", d / file)
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
    finally:
        sys.path.remove(str(d))
    if file == "bot.py":
        monkeypatch.setattr(m, "MODE", "send")
        monkeypatch.setattr(m, "KILL", tmp_path / "KILL")
        monkeypatch.setattr(m, "HERE", tmp_path / "bots" / name)
        (tmp_path / "bots" / name).mkdir(parents=True, exist_ok=True)
        m.EVENTS = []
        monkeypatch.setattr(m, "log_event", m.EVENTS.append, raising=False)
        monkeypatch.setattr(m, "sign_tx", lambda tx, signer: "0x02" + format(tx["nonce"], "064x"))
    return m


def no_wait(m, monkeypatch):
    """受領書を待つ 1 秒ずつの待ちを飛ばす（時計は進める）。"""
    clock = [time.time()]
    monkeypatch.setattr(m, "time", SimpleNamespace(time=lambda: clock[0], sleep=lambda s: clock.__setitem__(0, clock[0] + s), monotonic=time.monotonic))
    return clock


def transfer(token, frm, to, amount):
    word = lambda a: "0x" + a[2:].lower().rjust(64, "0")  # noqa: E731
    return {"address": token, "topics": [T_TRANSFER, word(frm), word(to)], "data": "0x" + format(amount, "064x")}


def receipt(ok=True, gas=300_000, price=GWEI, logs=(), **kw):
    return {"status": "0x1" if ok else "0x0", "gasUsed": hex(gas), "effectiveGasPrice": hex(price), "logs": list(logs), **kw}


# ---------- 帳簿：1 日の上限は、ほかの bot の結果待ちも合わせて数える（4 本とも同じ形） ----------
ALL = ("arb_cycle_polygon", "liq_flash_l2", "liq_morpho_base", "morpho_hold_base")


def books(m, tmp_path):
    led = m.Ledger(tmp_path / "bots" / "me" / "ledger.json")
    led.path.parent.mkdir(parents=True, exist_ok=True)
    led.others = [tmp_path / "ai_ledger.json", tmp_path / "bots" / "other" / "ledger.json"]
    (tmp_path / "bots" / "other").mkdir(parents=True, exist_ok=True)
    led.recover()
    return led


@pytest.mark.parametrize("name", ALL)
def test_daily_cap_counts_what_other_bots_are_waiting_for(name, tmp_path, monkeypatch):
    m = load(name, tmp_path, monkeypatch)
    led = books(m, tmp_path)
    other = tmp_path / "bots" / "other"
    assert led.loss_today() == 0
    (other / "ledger.json").write_text(json.dumps({today(): {"loss_usd": 3.0, "deploy_usd": 1.0}}))
    (other / "ledger_held.json").write_text(json.dumps({"day": today(), "usd": 4.0}))
    (tmp_path / "ai_pending.json").write_text(json.dumps({"jobs": {"a": {"cost": 5.0}, "b": {"cost": 1.5}}}))
    assert led.loss_today() == pytest.approx(2.0 + 4.0 + 6.5)
    assert led.hold(8.0, 20.0) is False and led.hold(7.0, 20.0) is True
    led.release(7.0)
    (other / "ledger_held.json").write_text(json.dumps({"day": today(-1), "usd": 4.0}))      # きのうの分は、その bot が起動した時にきのうの損へ入る
    assert led.loss_today() == pytest.approx(8.5)
    (tmp_path / "ai_pending.json").write_text("{こわれた")
    assert led.loss_today() == float("inf") and led.hold(0.01, 20.0) is False      # あるのに読めない：送らない


@pytest.mark.parametrize("name", ALL)
def test_two_programs_holding_at_the_same_moment_do_not_pass_the_cap_together(name, tmp_path, monkeypatch):
    m = load(name, tmp_path, monkeypatch)
    led = books(m, tmp_path)
    theirs, real = tmp_path / "bots" / "other" / "ledger_held.json", m.Ledger._write

    def write(path, d):                       # 自分が押さえを書くのと同時に、相手も 15 ドルを押さえた
        real(path, d)
        if path.name == "ledger_held.json" and d["usd"] > 0:
            theirs.write_text(json.dumps({"day": today(), "usd": 15.0}))
    monkeypatch.setattr(m.Ledger, "_write", staticmethod(write))
    assert led.hold(10.0, 20.0) is False
    assert json.loads(led.held_path.read_text())["usd"] == 0      # 引いた側の押さえは残らない


@pytest.mark.parametrize("name", ALL)
def test_unreadable_ledger_stops_instead_of_starting_from_zero(name, tmp_path, monkeypatch):
    m = load(name, tmp_path, monkeypatch)
    p = tmp_path / "ledger.json"
    p.write_text('{"held": [{"collateral_token"')
    with pytest.raises(ValueError):
        m.Ledger(p)
    assert p.read_text() == '{"held": [{"collateral_token"'
    p.unlink()
    assert m.Ledger(p).loss_today() == 0


@pytest.mark.parametrize("name", ALL)
def test_received_reads_the_net_amount_from_the_receipt(name, tmp_path, monkeypatch):
    m = load(name, tmp_path, monkeypatch)
    tok, me, x = A(1), A(2), A(3)
    rec = receipt(logs=[transfer(tok, x, me, 100), transfer(tok, me, x, 30), transfer(A(9), x, me, 7),
                        {"address": tok, "topics": ["0x" + "11" * 32], "data": "0x"}])
    assert m.received(rec, tok.upper().replace("0X", "0x"), me) == 70
    assert m.received(rec, A(8), me) is None and m.received({}, tok, me) is None


@pytest.mark.parametrize("name", ("arb_cycle_polygon", "liq_morpho_base"))
def test_empty_code_is_not_taken_as_an_old_contract(name, tmp_path, monkeypatch):
    """遅れている提供元は契約の中身を空で返すことがある。「古い契約」と決めずに読み直し、確かめ終わるまで始めない。"""
    m = load(name, tmp_path, monkeypatch)
    code = ["0x"]
    b = m.Bot({}, m.Ledger(tmp_path / "l.json"), None)
    monkeypatch.setattr(m, "rpc", lambda method, params, *a, **k: code[0])
    b.check_contract()
    assert b.checked is False and b.outdated is False and b.s["contract_check_error"]
    code[0] = "0x" + m.RUNTIME.lower().removeprefix("0x")
    b.check_contract()
    assert b.checked is True and b.outdated is False and "contract_check_error" not in b.s
    code[0] = "0x6001"
    b.check_contract()
    assert b.checked is True and b.outdated is True


def one_round(m, monkeypatch, b):
    """run() を 1 周だけ回す。"""
    class Stop(BaseException):
        pass

    def sleep(s):
        raise Stop
    monkeypatch.setattr(m, "time", SimpleNamespace(time=time.time, sleep=sleep, monotonic=time.monotonic))
    with pytest.raises(Stop):
        b.run()


@pytest.mark.parametrize("name,first", [("arb_cycle_polygon", "refresh"), ("liq_morpho_base", "fetch_watch")])
def test_nothing_starts_until_the_contract_is_checked(name, first, tmp_path, monkeypatch):
    m = load(name, tmp_path, monkeypatch)
    b, seen = m.Bot({}, m.Ledger(tmp_path / "l.json"), None), []

    def rpc(method, params, *a, **k):
        seen.append(method)
        raise RuntimeError("no_answer")
    monkeypatch.setattr(m, "rpc", rpc)
    monkeypatch.setattr(b, first, lambda *a: seen.append(first))
    one_round(m, monkeypatch, b)
    assert set(seen) == {"eth_getCode"} and "contract not checked" in b.s["last_error"]


# ---------- 003 liq_morpho_base ----------
USER, MKT = "0x" + "11" * 20, "0x" + "22" * 32


@pytest.fixture()
def mo(tmp_path, monkeypatch):
    m = load("liq_morpho_base", tmp_path, monkeypatch)
    monkeypatch.setattr(m, "CONTRACT", "0x" + "33" * 20)
    monkeypatch.setattr(m, "bid", lambda chain, p, base, tip, *a, **k: (base * 2 + tip, tip))
    m.DATA = []
    monkeypatch.setattr(m, "liq_data", lambda *a: m.DATA.append(a[-1]) or b"\x01")
    return m


def morpho(m, tmp_path, rec=None, send=None, est=300_000, profit=2 * 10 ** 6):
    cash = sorted(m.CASH_TOKENS[m.CHAIN])[0]
    calls = []

    def rpc(method, params, timeout=8):
        calls.append(method)
        if method == "eth_sendRawTransaction":
            return send(params[0]) if send else "0xabc"
        if method == "eth_getTransactionReceipt":
            return rec(params[0]) if callable(rec) else rec
        return {"eth_getBalance": hex(10 ** 18), "eth_estimateGas": hex(est), "eth_getTransactionCount": "0x7"}[method]
    m.rpc = rpc
    b = m.Bot({"x_per_tx_usd": 5, "n_daily_loss_usd": 20, "max_gas_gwei": {m.CHAIN: 50}}, m.Ledger(tmp_path / "ledger.json"), None)
    b.eth_usd = 3000.0
    best = {"mp": [cash], "seized": 1, "shares": 0, "route": [], "profit": profit, "profit_usd": profit / 1e6}
    go = lambda: b.send(best, {"block": 1, "user": USER, "market": MKT}, 10 ** 8, 2 * 10 ** 8, 0, 3000.0, {"user": USER, "market": MKT, "lpx": 1.0, "ldec": 6})  # noqa: E731
    return b, go, cash, calls


def day_of(m, tmp_path, name="ledger.json"):
    return json.loads((tmp_path / name).read_text())[today()]


def test_morpho_books_what_really_arrived(mo, tmp_path):
    rec = receipt(price=10 ** 8, l1Fee=hex(10 ** 12))                                   # ガス 300,000 × 0.1 gwei ＝ 0.09 ドル、L1 は 0.003 ドル
    b, go, cash, _ = morpho(mo, tmp_path, rec)
    rec["logs"] = [transfer(cash, mo.CONTRACT, mo.OWNER, 1_500_000)]                     # 試算は 2.0 ドル、届いたのは 1.5 ドル
    go().join(10)
    d = day_of(mo, tmp_path)
    assert d["profit_usd"] == pytest.approx(1.5 - 0.093) and d["loss_usd"] == 0 and b.s["landed"] == 1 and "unpriced" not in b.s
    rec["logs"] = [transfer(cash, mo.CONTRACT, mo.OWNER, 50_000)]                        # 0.05 ドルしか届かなければ損
    go().join(10)
    assert day_of(mo, tmp_path)["loss_usd"] == pytest.approx(0.043)


def test_morpho_landing_without_a_readable_amount_is_not_counted_as_profit(mo, tmp_path):
    b, go, _, _ = morpho(mo, tmp_path, receipt(price=10 ** 8))
    go().join(10)
    d = day_of(mo, tmp_path)
    assert d["profit_usd"] == 0 and d["loss_usd"] == pytest.approx(0.09 + mo.L1_FEE_USD)
    assert b.s["unpriced"] == 1 and b.s["profit_est_usd"] == pytest.approx(2.0 - 0.09 - mo.L1_FEE_USD)


def test_morpho_does_not_send_when_gas_does_not_fit_or_cut_the_limit(mo, tmp_path):
    b, go, _, calls = morpho(mo, tmp_path, est=mo.GAS_LIMIT_MAX + 1)
    assert go() is None and "eth_sendRawTransaction" not in calls and b.s["skip_gas_over"] == 1 and b.ledger.held == 0


def test_morpho_min_profit_never_exceeds_the_simulated_profit(mo, tmp_path, monkeypatch):
    """費用＋余裕がちょうど試算の利益と同じ境目：切り上げで最低額が利益を 1 単位超えると、送っても必ず取り消しになる。"""
    no_wait(mo, monkeypatch)
    cost, n = 390_000 * (2 * 10 ** 8) / 1e18 * 3000.0 + mo.L1_FEE_USD, 0
    for profit in range(300_000, 300_040):
        mo.SAFETY_USD = profit / 1e6 - cost
        _, go, _, _ = morpho(mo, tmp_path, receipt(False, gas=1, price=1), profit=profit)
        t = go()
        if t:
            t.join(10)
            n += 1
            assert mo.DATA[-1] <= profit
    assert n >= 10


def test_morpho_no_answer_from_the_relay_is_followed_by_hash(mo, tmp_path, monkeypatch):
    """中継の「どの提供元からも返事が無い」は、断られたのではない。枠と番号を押さえたままハッシュで追う。"""
    no_wait(mo, monkeypatch)
    asked = []

    def silent(raw):
        raise RuntimeError('{"code": -32000, "message": "no_answer: all providers"}')
    b, go, _, _ = morpho(mo, tmp_path, lambda h: asked.append(h), send=silent)
    go().join(20)
    assert b.s["sent"] == 1 and b.last_nonce == 7 and len(set(asked)) == 1 and len(asked[0]) == 66
    assert day_of(mo, tmp_path)["loss_usd"] > 0 and b.ledger.held == 0      # 結果が分からないので最悪の額を損に


def market(user, mid):
    return {"user": {"address": user}, "market": {"marketId": mid, "lltv": str(86 * 10 ** 16), "loanAsset": {"address": A(1), "decimals": 6},
                                                 "collateralAsset": {"address": A(2), "decimals": 18}},
            "state": {"borrowAssets": "1000000", "borrowAssetsUsd": 1.0, "collateralUsd": 2.0}}


def test_morpho_api_error_keeps_the_old_watch_list(mo, tmp_path, monkeypatch):
    b, *_ = morpho(mo, tmp_path)
    b.params = {MKT: 1}
    replies = []

    class R:
        def __init__(self, j):
            self.json = lambda: j
    monkeypatch.setattr(mo.requests, "post", lambda *a, **k: R(replies.pop(0)))
    monkeypatch.setattr(mo.requests, "get", lambda *a, **k: R({}))
    replies[:] = [{"data": {"marketPositions": {"items": [market(A(5), MKT), market(A(6), MKT), market(A(7), MKT)]}}}]
    b.apply_watch(b.fetch_watch([]))
    assert len(b.watch) == 3
    b.snap = {f"{A(6)}:{MKT}": (0, 1)}                                    # 返し終わった人は、残す側に入れない
    for bad in ({"errors": [{"message": "busy"}]}, {"data": None}):
        replies[:] = [bad]
        b.apply_watch(b.fetch_watch([]))
        assert set(b.watch) == {f"{A(5)}:{MKT}", f"{A(7)}:{MKT}"} and b.s["watch_partial"] is True
    replies[:] = [{"data": {"marketPositions": {"items": [market(A(5), MKT)]}}}]
    b.apply_watch(b.fetch_watch([]))
    assert set(b.watch) == {f"{A(5)}:{MKT}"} and b.s["watch_partial"] is False


def batch_bot(m, tmp_path, monkeypatch, answers):
    """answers(route) → 利益（0 は取り消し）。まとめ読みだけを偽物にする。"""
    b, *_ = morpho(m, tmp_path)
    b.params = {MKT: (A(1), A(2), A(3), A(4), 86 * 10 ** 16)}
    r1, r2 = [(A(11), 0, A(1))], [(A(12), 0, A(1))]
    monkeypatch.setattr(b, "market_routes", lambda mid, p: [r1, r2])
    monkeypatch.setattr(m, "liq_data", lambda mp, user, seized, shares, route, mn: route[0][0].encode())
    asked = []

    def call(to, data, frm=None, override=None):
        rows = decode(["bool", "(address,bytes)[]"], data[4:])[1]
        out = []
        for _, d in rows:
            asked.append(d.decode())
            p = answers(d.decode())
            out.append((False, m.S_NEP + encode(["uint256", "uint256"], [p, 0]) if p else b"\x12\x34\x56\x78"))
        return encode(["(bool,bytes)[]"], [out])
    monkeypatch.setattr(m, "call", call)
    return b, r1, r2, asked


def test_morpho_looks_at_all_routes_again_when_the_remembered_one_fails(mo, tmp_path, monkeypatch):
    """同じ市場の別の人で覚えた道が全滅しても、同じ回のうちに残りの道を試す（前は失敗に数え、次の回まで待った）。"""
    b, r1, r2, asked = batch_bot(mo, tmp_path, monkeypatch, lambda r: 1_000_000 if r == A(12) else 0)
    b.good[MKT] = (time.time(), [r1])
    best = b.simulate({"user": USER, "market": MKT, "lpx": 1.0, "ldec": 6}, 10 ** 6, 10 ** 18)
    assert best and best["route"][0][0] == A(12) and b.s["good_refound"] == 1 and b._cut is False


def test_morpho_running_out_of_time_is_not_a_failure(mo, tmp_path, monkeypatch):
    b, r1, r2, asked = batch_bot(mo, tmp_path, monkeypatch, lambda r: 0)
    w = {"user": USER, "market": MKT, "lpx": 1.0, "ldec": 6}
    assert b.handle(w, 10 ** 6, 10 ** 18, 1, time.time() - 1) is None and asked == []      # 時間切れ：1 本も試していない
    assert b.handle(w, 10 ** 6, 10 ** 18, 1, time.time() + 60) is False                      # 全部試して取れない：失敗
    b.good[MKT] = (time.time(), [r1])
    real = mo.time.time
    monkeypatch.setattr(mo, "time", SimpleNamespace(time=lambda: real() + (100 if asked[-1:] == [A(11)] and len(asked) > n else 0), sleep=time.sleep))
    n = len(asked)
    assert b.handle(w, 10 ** 6, 10 ** 18, 1, real() + 60) is None                            # 覚えていた道だけで時間が尽きた


# ---------- 002 liq_flash_l2 ----------
USDC_P, WETH_P, ODD = "0x3c499c542cef5e3811e1192ce70d8cc03d5c3359", "0x7ceb23fd6bc0add59e62ac25578270cff1b9f619", A(77)


@pytest.fixture()
def fl(tmp_path, monkeypatch):
    return load("liq_flash_l2", tmp_path, monkeypatch)


def flash(b, monkeypatch, tmp_path, rec=None, send=None, est=300_000, gas_price=(100, 230, 30), profit=20_000_000, limits=None, sim=True):
    c = b.Chain("polygon", dict(b.CHAINS["polygon"]), {}, limits or {"x_per_tx_usd": 5, "n_daily_loss_usd": 20, "max_gas_gwei": {"polygon": 3000}},
                b.Ledger(tmp_path / "l.json"), None)
    c.contract, c.reserves = "0x" + "cc" * 20, {}
    sent = []

    def rpc(chain, method, params, *a, **k):
        if method == "eth_sendRawTransaction":
            sent.append(params[0])
            return send(params[0]) if send else "0xabc"
        if method == "eth_getTransactionReceipt":
            return rec(params[0]) if callable(rec) else rec
        return {"eth_getTransactionCount": "0x7", "eth_estimateGas": hex(est), "eth_getBalance": hex(10 ** 20)}[method]
    monkeypatch.setattr(b, "rpc", rpc)
    monkeypatch.setattr(c, "ask_quotes", lambda h: None)
    monkeypatch.setattr(c, "quotes", lambda h: (0.05, tuple(g * GWEI for g in gas_price)))
    best = {"collateral": A(1), "debt": USDC_P, "amount": 1, "path": "00", "profit": profit, "profit_usd": profit / 1e6, "debt_price": 10 ** 8, "debt_dec": 6}
    if sim:
        monkeypatch.setattr(c, "simulate", lambda u: dict(best))
    return c, sent


def settle(c):
    for _ in range(500):
        if not c.inflight:
            return
        time.sleep(0.01)
    raise AssertionError("結果の待ちが終わらない")


def test_flash_books_what_really_arrived(fl, tmp_path, monkeypatch):
    rec = receipt(gas=900_000, price=130 * GWEI, logs=[transfer(USDC_P, "0x" + "cc" * 20, fl.OWNER, 12_000_000)])
    c, _ = flash(fl, monkeypatch, tmp_path, rec)
    c.handle(A(5), 1)
    settle(c)
    fee = 900_000 * 130e9 / 1e18 * 0.05
    assert day_of(fl, tmp_path, "l.json")["profit_usd"] == pytest.approx(12.0 - fee, abs=1e-5) and "unpriced" not in c.s
    rec["logs"] = []
    c.handle(A(6), 2)
    settle(c)
    d = day_of(fl, tmp_path, "l.json")
    assert d["profit_usd"] == pytest.approx(12.0 - fee, abs=1e-5) and d["loss_usd"] == pytest.approx(fee, abs=1e-5)
    assert c.s["unpriced"] == 1 and c.s["profit_est_usd"] == pytest.approx(20.0 - fee, abs=1e-5)


def test_flash_reads_the_l1_fee_only_where_it_is_charged_apart(fl):
    rec = receipt(gas=10 ** 6, price=GWEI, l1Fee=hex(10 ** 15))
    assert fl.fee_usd_of("base@x", rec, 1, 3000.0, 0.02) == pytest.approx(3.0 + 3.0)
    assert fl.fee_usd_of("scroll", rec, 1, 3000.0, 0.02) == pytest.approx(6.0)
    assert fl.fee_usd_of("polygon", rec, 1, 3000.0, 0.0) == pytest.approx(3.0)
    assert fl.fee_usd_of("base", receipt(gas=10 ** 6, price=GWEI), 1, 3000.0, 0.02) == pytest.approx(3.02)


def test_flash_no_answer_is_followed_by_hash_and_a_refusal_is_not(fl, tmp_path, monkeypatch):
    asked = []

    def silent(raw):
        raise RuntimeError("no_answer: all providers")
    rec = receipt(gas=900_000, price=130 * GWEI, logs=[transfer(USDC_P, "0x" + "cc" * 20, fl.OWNER, 12_000_000)])
    c, sent = flash(fl, monkeypatch, tmp_path, lambda h: asked.append(h) or rec, send=silent)
    c.handle(A(5), 1)
    settle(c)
    assert c.s["send_unknown"] == 1 and c.s["landed"] == 1 and len(asked[0]) == 66 and c.ledger.held == 0

    def refused(raw):
        raise RuntimeError("insufficient funds for gas")
    c, sent = flash(fl, monkeypatch, tmp_path, send=refused)
    with pytest.raises(RuntimeError):
        c.handle(A(5), 1)
    assert c.ledger.held == 0 and not c.inflight and c.s["sent"] == 0


def test_flash_private_send_is_dropped_only_when_the_answer_was_really_no(fl, tmp_path, monkeypatch):
    """非公開の口：受領書を 1 度も読めなかった時に「入らなかった（損 0）」と決めない。"""
    no_wait(fl, monkeypatch)
    c, _ = flash(fl, monkeypatch, tmp_path)

    def blind(chain, method, params, *a, **k):
        raise RuntimeError("no_answer")
    finish = lambda: c._finish("0xaa", {"user": A(5), "profit_usd": 3.0}, 0.7, 0, GWEI, 0.05, "latest", private=True)  # noqa: E731
    monkeypatch.setattr(fl, "rpc", blind)
    c.ledger.hold(0.7, 20)
    finish()
    assert day_of(fl, tmp_path, "l.json")["loss_usd"] == pytest.approx(0.7) and not c.s.get("private_dropped")
    monkeypatch.setattr(fl, "rpc", lambda *a, **k: None)            # 「無い」と答えが返り続けた：入らなかった
    c.ledger.hold(0.7, 20)
    finish()
    assert day_of(fl, tmp_path, "l.json")["loss_usd"] == pytest.approx(0.7) and c.s["private_dropped"] == 1


def test_flash_counts_lost_liquidations_before_learning_the_borrower(fl, tmp_path, monkeypatch):
    """清算のログで初めて知った人を「前から知っていたのに取られた」と数えない。起点のブロックも読む。"""
    monkeypatch.setattr(fl, "MODE", "dryrun")
    c = fl.Chain("base@x", {"pool": A(1), "block_sec": 2, "log_chunk": 1000, "chain_id": 8453, "router": A(2), "wnative": A(3)}, {}, {}, None, None)
    c.graph_backfill = lambda: None
    seen, known = [], []

    def get_logs(chain, addr, topic, lo, hi, depth=0):
        seen.append((lo, hi))
        pad = lambda a: "0x" + a[2:].rjust(64, "0")  # noqa: E731
        return [{"topics": [topic, pad(A(8)), pad(A(9)), pad(USER)]}] if topic == fl.T_LIQCALL and lo <= 1_000_050 <= hi else []
    monkeypatch.setattr(fl, "get_logs", get_logs)
    monkeypatch.setattr(c, "count_lost", lambda lo, hi: known.append(USER in c.users))
    c.collect_borrowers(1_000_000)
    assert max(hi for _, hi in seen) == 1_000_000                       # 起点のブロックも読んだ
    c.collect_borrowers(1_000_100)
    assert known == [False] and USER in c.users


def test_flash_people_pushed_out_of_the_watch_list_stay_in_the_warm_list(fl, tmp_path, monkeypatch):
    c, _ = flash(fl, monkeypatch, tmp_path)
    monkeypatch.setattr(fl, "WATCH_MAX", 3)
    hf = {A(1): 1.001, A(2): 1.049, A(3): 1.03, A(4): 1.02, A(5): 1.045, A(6): 1.12}
    row = lambda u: encode(["uint256"] * 6, [2 * 10 ** 11, 10 ** 11, 0, 8000, 0, int(hf[u] * 1e18)])  # noqa: E731
    monkeypatch.setattr(fl, "multicall", lambda n, calls, **k: [(True, row("0x" + d[-20:].hex())) for _, d in calls])
    c.watch, c.warm = [A(1), A(3), A(2)], [A(4), A(5), A(6)]
    c.hf = {u: hf[u] for u in c.watch}
    c.read_warm()
    assert set(c.watch) == {A(1), A(4), A(3)} and set(c.warm) == {A(2), A(5), A(6)}      # 6 人とも、どちらかで見ている
    assert c.s["warm_promoted"] == 1


def positions(b, monkeypatch, tmp_path, pos, profit, cash=1 << 200, name="polygon"):
    c, _ = flash(b, monkeypatch, tmp_path, sim=False)      # 試算は本物を使う
    monkeypatch.setattr(c, "positions", lambda u: pos)
    monkeypatch.setattr(c, "lend_cash", lambda a: cash)
    asked = []

    def fake(data, override):
        coll, debt, user, amount, path, _ = decode(["address", "address", "address", "uint256", "bytes", "uint256"], data[4:])
        asked.append((debt, amount, len(path)))
        p = profit(debt, amount, len(path))
        return (encode(["uint256"], [p]), None) if p else (None, RuntimeError("execution reverted"))
    monkeypatch.setattr(c, "_try", fake)
    return c, asked


def quotes(c, base_gwei, native):
    done = lambda v: SimpleNamespace(result=lambda *a: v)  # noqa: E731
    c._quotes = {"blk": done({"baseFeePerGas": hex(base_gwei * GWEI)}), "tip": done(30 * GWEI), "native": done(native)}


def test_flash_uses_the_cashable_debt_when_the_largest_is_not(fl, tmp_path, monkeypatch):
    """いちばん大きい借入が換金できない資産だと、試算が通っても送る所で必ず見送りになる。次に大きい換金できる借入を先に使う。"""
    debts = [(ODD, 900 * 10 ** 6, 6, 10 ** 8, 900.0), (USDC_P, 300 * 10 ** 6, 6, 10 ** 8, 300.0)]
    c, asked = positions(fl, monkeypatch, tmp_path, (debts, [(WETH_P, 10 ** 18, 18, 1500 * 10 ** 8, 1500.0)]), lambda *a: 5_000_000)
    assert c.simulate(A(5))["debt"].lower() == USDC_P and all(d.lower() == USDC_P for d, _, _ in asked)
    debts = [(ODD, 900 * 10 ** 6, 6, 10 ** 8, 900.0)]                    # 換金できる借入が無ければ今までどおり（送る所で見送る）
    c, asked = positions(fl, monkeypatch, tmp_path, (debts, [(WETH_P, 10 ** 18, 18, 1500 * 10 ** 8, 1500.0)]), lambda *a: 5_000_000)
    assert c.simulate(A(5))["debt"] == ODD


def test_flash_tries_two_hops_when_the_direct_route_does_not_pay_the_gas(fl, tmp_path, monkeypatch):
    pos = ([(USDC_P, 300 * 10 ** 6, 6, 10 ** 8, 300.0)], [(WETH_P, 10 ** 18, 18, 1500 * 10 ** 8, 1500.0)])
    profit = lambda debt, amount, n: 4_000_000 if n > 43 else 1_000  # noqa: E731  直の道は 0.001 ドル、2 段は 4 ドル
    c, asked = positions(fl, monkeypatch, tmp_path, pos, profit)
    quotes(c, 100, 0.05)                              # ガス代の見込み：90 万 × 230 gwei × 0.05 ＝ 約 0.01 ドル
    assert c.simulate(A(5))["profit"] == 4_000_000
    c, asked = positions(fl, monkeypatch, tmp_path, pos, lambda debt, amount, n: 4_000_000 if n > 43 else 2_000_000)
    quotes(c, 100, 0.05)
    assert c.simulate(A(5))["profit"] == 2_000_000 and all(n == 43 for _, _, n in asked)      # 直で足りるなら、道を増やさない（今までどおり）


def test_flash_tries_the_whole_stock_when_the_pool_has_less_than_the_first_probe(fl, tmp_path, monkeypatch):
    stock = 600 * 10 ** 6                             # 在庫 600 ドル。最初の試しは 1,000 ドルなので、前は全部落ちて終わっていた
    pos = ([(USDC_P, 9_000 * 10 ** 6, 6, 10 ** 8, 9000.0)], [(WETH_P, 10 ** 19, 18, 1500 * 10 ** 8, 15000.0)])
    c, asked = positions(fl, monkeypatch, tmp_path, pos, lambda debt, amount, n: amount // 50 if amount <= stock else 0, cash=stock)
    best = c.simulate(A(5))
    assert best["amount"] == stock * 99 // 100 and best["profit_usd"] == pytest.approx(594 / 50)


def test_flash_does_not_send_when_gas_does_not_fit(fl, tmp_path, monkeypatch):
    # 上限のガスだと 1 回の上限を超えるので、本当のガスを見積もる道に入る
    kw = dict(gas_price=(1000, 2030, 30), limits={"x_per_tx_usd": 0.2, "n_daily_loss_usd": 20, "max_gas_gwei": {"polygon": 3000}})
    c, sent = flash(fl, monkeypatch, tmp_path, est=fl.GAS_LIMIT_MAX + 1, **kw)
    c.handle(A(5), 1)
    assert sent == [] and c.s["skip_gas_over"] == 1 and c.ledger.held == 0


def test_flash_min_profit_never_exceeds_the_simulated_profit(fl, tmp_path, monkeypatch):
    """bot.py の send と、follow.py の 1 人目・2 人目の 3 か所。費用＋余裕がちょうど試算の利益と同じ境目。"""
    mins = lambda data: decode(["address", "address", "address", "uint256", "bytes", "uint256"], data[4:])[5]  # noqa: E731
    fo = load("liq_flash_l2", tmp_path, monkeypatch, "follow.py")
    ch = SimpleNamespace(n="polygon", c=fl.CHAINS["polygon"], s={}, reserves={}, oracle=A(4), contract=A(5), ledger=None, signer=None, watch=[], limits={})
    f, got, n = fo.Follow(ch, fl), [], 0
    monkeypatch.setattr(f, "_send2", lambda data, *a: got.append(mins(data)))
    txs = []
    monkeypatch.setattr(fl, "sign_tx", lambda tx, s: txs.append(tx) or "0x02aa")
    no_wait(fl, monkeypatch)
    for profit in range(300_000, 300_040):
        best = {"collateral": A(1), "debt": USDC_P, "user": A(3), "amount": 1, "path": b"\x01" * 43, "profit": profit, "profit_usd": profit / 1e6, "debt_price": 10 ** 8, "debt_dec": 6}
        cost = profit / 1e6 - fl.SAFETY_USD
        assert mins(f.more_data(best, cost)) <= profit
        f.send(best, 1, cost, 1)
        assert got[-1] <= profit
        # 送る所（bot.py）：受け取った費用のまま送る道（cap_gas × max_fee）
        c, _ = flash(fl, monkeypatch, tmp_path, receipt(False, gas=1, price=1))
        real, fl.SAFETY_USD = fl.SAFETY_USD, profit / 1e6 - 0.2
        ev = {"user": A(5), "cap_gas": 10 ** 6, "net_usd_worst": 1.0, "gas_cost_cap_usd": 0.2, "profit_usd": profit / 1e6, "t_detect": time.time()}
        k = len(txs)
        c.send({**best, "path": "00"}, ev, GWEI, 1, 0.05)
        fl.SAFETY_USD = real
        if len(txs) > k:
            n += 1
            assert mins(bytes.fromhex(txs[-1]["data"][2:])) <= profit
        settle(c)
    assert n >= 10


def test_follow_counts_no_answer_and_what_really_arrived(fl, tmp_path, monkeypatch):
    fo = load("liq_flash_l2", tmp_path, monkeypatch, "follow.py")
    rows = []
    led = SimpleNamespace(add=lambda **k: rows.append(k), hold=lambda u, c: True, release=lambda u: None, loss_today=lambda: 0.0)
    ch = SimpleNamespace(n="polygon", c=fl.CHAINS["polygon"], s={"sent": 0, "landed": 0, "reverted": 0}, reserves={}, oracle=A(4), contract=A(5),
                         ledger=led, signer=None, watch=[USER], limits={"x_per_tx_usd": 1, "n_daily_loss_usd": 2, "max_gas_gwei": {"polygon": 500}})
    f = fo.Follow(ch, fl)
    f.native = 0.05
    r = receipt(gas=900_000, price=130 * GWEI, logs=[transfer(USDC_P, A(5), fl.OWNER, 7_000_000)], transactionIndex="0x3")
    ev = lambda: {"t": 1.0, "profit_usd": 18.0, "debt": USDC_P, "debt_price": 10 ** 8, "debt_dec": 6}  # noqa: E731
    fee = (900_000 + 21_000) * 130e9 / 1e18 * 0.05
    monkeypatch.setattr(fl, "rpc", lambda *a, **k: r)
    f.settle(ev(), ("0xaa", 2.0, 0.5))
    assert rows[-1]["profit_usd"] == pytest.approx(7.0 - fee) and rows[-1]["loss_usd"] == 0
    r["logs"] = []
    f.settle(ev(), ("0xaa", 2.0, 0.5))
    assert rows[-1]["profit_usd"] == 0 and rows[-1]["loss_usd"] == pytest.approx(fee) and ch.s["unpriced"] == 1
    assert ch.s["profit_est_usd"] == pytest.approx(18.0 - fee, abs=1e-5)
    assert fl.maybe_sent(RuntimeError("no_answer: x")) and fl.maybe_sent(TimeoutError("t")) and not fl.maybe_sent(RuntimeError("nonce too low"))


# ---------- 001 arb_cycle_polygon ----------
@pytest.fixture()
def arb(tmp_path, monkeypatch):
    m = load("arb_cycle_polygon", tmp_path, monkeypatch)
    monkeypatch.setattr(m, "CONTRACT", A(33))
    return m


def cycle(m, tmp_path, monkeypatch, profits, recheck=None, rec=None, send=None, est=300_000):
    """profits：道の名前 → 試算の利益（USDC の最小単位）。recheck：送る直前の確かめ直し（None なら同じ、例外は取り消し）。"""
    b = m.Bot({"x_per_tx_usd": 5, "n_daily_loss_usd": 20, "max_gas_gwei": {"polygon": 3000}}, m.Ledger(tmp_path / "ledger.json"), None)
    b.checked, b.pol_usd = True, 0.05
    b.routes = [{"name": n, "hops": n} for n in profits]
    sizes, calls = m.SIZES_USDC, []
    monkeypatch.setattr(m, "exec_data", lambda amount, hops, mn: f"{hops}|{amount}|{mn}".encode())
    monkeypatch.setattr(m, "sim_override", lambda who: {})
    monkeypatch.setattr(m, "multicall", lambda cs, override=None: [(True, encode(["uint256"], [profits[d.decode().split("|")[0]] + i % len(sizes)]))
                                                                 for i, (_, d) in enumerate(cs)])

    def call(to, data, frm=None, override=None):
        name = data.decode().split("|")[0]
        calls.append(name)
        v = (recheck or {}).get(name, profits[name])
        if v is None:
            raise RuntimeError("execution reverted")
        return encode(["uint256"], [v])
    monkeypatch.setattr(m, "call", call)
    sent = []

    def rpc(method, params, *a, **k):
        if method == "eth_sendRawTransaction":
            sent.append(params[0])
            return send(params[0]) if send else "0xabc"
        if method == "eth_getTransactionReceipt":
            return rec(params[0]) if callable(rec) else rec
        return {"eth_getBlockByNumber": {"baseFeePerGas": hex(100 * GWEI)}, "eth_maxPriorityFeePerGas": hex(30 * GWEI),
                "eth_estimateGas": hex(est[calls[-1]] if isinstance(est, dict) and calls else 0 if isinstance(est, dict) else est), "eth_getTransactionCount": "0x7"}[method]
    monkeypatch.setattr(m, "rpc", rpc)
    return b, calls, sent


def test_arb_goes_to_the_next_route_when_the_best_one_fails(arb, tmp_path, monkeypatch):
    no_wait(arb, monkeypatch)
    rec = receipt(price=130 * GWEI, logs=[transfer(arb.USDC, A(33), arb.OWNER, 900_000)])
    b, calls, sent = cycle(arb, tmp_path, monkeypatch, {"a": 3_000_000, "b": 2_000_000, "c": 1_000_000}, recheck={"a": None}, rec=rec,
                           est={"a": 1, "b": arb.GAS_LIMIT_MAX + 1, "c": 300_000})
    b.scan(100)
    assert calls == ["a", "b", "c"] and len(sent) == 1 and b.s["sent"] == 1 and b.s["landed"] == 1      # a は取り消し、b はガスが上限超、c を送る
    d = day_of(arb, tmp_path)
    assert d["profit_usd"] == pytest.approx(0.9 - 300_000 * 130e9 / 1e18 * 0.05, abs=1e-5) and d["loss_usd"] == 0      # 届いた 0.9 ドルで数える（試算は 1.0）
    b.scan(101)
    assert len(sent) == 2 and json.loads((tmp_path / "nonce" / "polygon.json").read_text())["nonce"] == b.last_nonce == 8


def test_arb_does_not_send_without_the_price_of_pol(arb, tmp_path, monkeypatch):
    b, calls, sent = cycle(arb, tmp_path, monkeypatch, {"a": 3_000_000})
    b.pol_usd = None
    b.scan(100)
    assert calls == [] and sent == [] and arb.EVENTS[-1]["event"] == "skip_no_price"


def test_arb_unknown_result_holds_the_worst_case(arb, tmp_path, monkeypatch):
    no_wait(arb, monkeypatch)
    during = []

    def silent(raw):
        during.append(json.loads(b.ledger.held_path.read_text())["usd"])
        raise TimeoutError("read timed out")
    b, calls, sent = cycle(arb, tmp_path, monkeypatch, {"a": 3_000_000}, send=silent)
    b.ledger.recover()
    b.scan(100)
    d = day_of(arb, tmp_path)
    assert during[0] > 0 and d["loss_usd"] == pytest.approx(during[0], abs=1e-5) and b.ledger.held == 0 and b.s["sent"] == 1      # 前は「出ていない」として損 0・枠なし
    assert json.loads(b.ledger.held_path.read_text())["usd"] == 0

    def refused(raw):
        raise RuntimeError("insufficient funds")
    b2, _, _ = cycle(arb, tmp_path, monkeypatch, {"a": 3_000_000}, send=refused)
    with pytest.raises(RuntimeError):
        b2.scan(101)
    assert b2.s["sent"] == 0 and b2.ledger.held == 0 and b2.ledger.own_today() == d["loss_usd"]


def test_arb_daily_cap_stops_before_sending(arb, tmp_path, monkeypatch):
    b, calls, sent = cycle(arb, tmp_path, monkeypatch, {"a": 3_000_000, "b": 2_000_000})
    b.ledger.others = [tmp_path / "bots" / "other" / "ledger.json"]
    (tmp_path / "bots" / "other").mkdir(parents=True)
    (tmp_path / "bots" / "other" / "ledger_held.json").write_text(json.dumps({"day": today(), "usd": 19.999}))
    b.scan(100)
    assert sent == [] and calls == ["a"] and arb.EVENTS[-1]["event"] == "skip_daily_loss_limit"      # 上限で止まったら、次の道も試さない


# ---------- 004 morpho_hold_base（売れ残りの売り直しだけ） ----------
TOK = A(44)


@pytest.fixture()
def hold(tmp_path, monkeypatch):
    m = load("morpho_hold_base", tmp_path, monkeypatch)
    no_wait(m, monkeypatch)
    return m


def keeper(m, tmp_path, monkeypatch, quote, allowance=0, balance=100, rec=None, est=200_000, limits=None, send=None):
    """手元の担保 1 つ（元値 10**15 wei）を売り直す bot。quote：いま売ったら届く WETH。"""
    p = tmp_path / "hold.json"
    if not p.exists():
        p.write_text(json.dumps({"held": [{"collateral_token": TOK, "collateral_amount": "100", "repaid_weth": str(9 * 10 ** 14), "cost_weth": str(10 ** 15), "cost_usd": 3.0}]}))
    b = m.Bot(limits or {"X_total_at_risk_usd": 150, "x_per_tx_usd": 5, "n_daily_loss_usd": 20, "max_gas_gwei": {"base": 2}}, m.Ledger(p), None)
    b.sent, state = [], {"allowance": allowance}
    monkeypatch.setattr(b, "eth_usd", lambda: 3000.0)
    monkeypatch.setattr(b, "sell_weth", lambda t, a: (quote, 500))

    def call(to, data, frm=None, override=None):
        return encode(["uint256"], [balance if data[:4] == m.S_BALANCE and to == TOK else state["allowance"] if data[:4] == m.S_ALLOWANCE else 0])
    monkeypatch.setattr(m, "call", call)
    monkeypatch.setattr(m, "sign_tx", lambda tx, signer: b.sent.append(tx) or "0x02" + format(len(b.sent), "064x"))

    def rpc(method, params, *a, **k):
        if method == "eth_sendRawTransaction":
            if b.sent[-1]["to"] == TOK:
                state["allowance"] = 100
            return send(params[0]) if send else "0xabc%d" % len(b.sent)
        if method == "eth_getTransactionReceipt":
            return rec(params[0]) if callable(rec) else rec
        if method == "eth_estimateGas" and est is None:
            raise m.RpcError("execution reverted: Too little received")
        return {"eth_getBlockByNumber": {"baseFeePerGas": hex(10 ** 7)}, "eth_maxPriorityFeePerGas": hex(10 ** 6), "eth_estimateGas": hex(est or 0),
                "eth_getTransactionCount": "0x7"}[method]
    monkeypatch.setattr(m, "rpc", rpc)
    b.t_watch = 10 ** 12
    monkeypatch.setattr(b, "positions", lambda: [])
    return b


def test_hold_sells_even_when_the_watch_list_cannot_be_read(hold, tmp_path, monkeypatch):
    b, seen = keeper(hold, tmp_path, monkeypatch, 0), []
    b.t_watch = 0

    def dead():
        raise TimeoutError("api")
    monkeypatch.setattr(b, "refresh_watch", dead)
    monkeypatch.setattr(b, "retry_unsold", lambda e: seen.append(e))
    for _ in range(2):
        with pytest.raises(TimeoutError):
            b.step()
    assert seen == [3000.0, 3000.0]


def test_hold_stops_on_the_kill_switch_even_after_signing(hold, tmp_path, monkeypatch):
    posted = []
    b = keeper(hold, tmp_path, monkeypatch, 2 * 10 ** 15, send=posted.append)
    hold.KILL.write_text("")
    b.step()
    assert b.sent == [] and b.s["skip_reasons"]["kill_switch"] == 1
    hold.KILL.unlink()
    monkeypatch.setattr(hold, "sign_tx", lambda tx, signer: hold.KILL.write_text("") and "" or "0x02aa")      # 署名の間に入った
    b.step()
    assert posted == [] and b.ledger.wait == 0 and b.ledger.loss_total() == 0 and len(b.ledger.d["held"]) == 1


@pytest.mark.parametrize("change", [{"x_per_tx_usd": 0.001}, {"max_gas_gwei": {}}, {"max_gas_gwei": {"base": 0.001}}, {"n_daily_loss_usd": 0.0}])
def test_hold_checks_every_limit_before_selling(hold, tmp_path, monkeypatch, change):
    lim = {"X_total_at_risk_usd": 150, "x_per_tx_usd": 5, "n_daily_loss_usd": 20, "max_gas_gwei": {"base": 2}, **change}
    b = keeper(hold, tmp_path, monkeypatch, 2 * 10 ** 15, limits=lim)
    b.step()
    assert b.sent == [] and sum(b.s["skip_reasons"].values()) == 1 and b.s["errors"] == 0


def test_hold_can_sell_while_holding_near_the_total_cap_but_not_after_losing_it(hold, tmp_path, monkeypatch):
    """持ちすぎは売る理由であって、止める理由ではない。使ったお金の合計は今までどおり 10 ドルまで。"""
    b = keeper(hold, tmp_path, monkeypatch, 2 * 10 ** 15)
    b.ledger.d["held"][0]["cost_usd"] = 9.99
    chk = lambda **k: hold.risk_check(b.limits, b.ledger, 0.0, 0.05, 10 ** 8, 10 ** 7, **k)  # noqa: E731
    assert chk() == "total_at_risk_limit" and chk(sell=True) is None
    b.ledger.d["2026-01-01"] = {"loss_usd": 9.99}
    assert chk(sell=True) == "total_at_risk_limit"


def test_hold_does_not_pay_for_the_same_approval_twice(hold, tmp_path, monkeypatch):
    b = keeper(hold, tmp_path, monkeypatch, 2 * 10 ** 15, rec=receipt(gas=46_000, price=10 ** 7), est=None)      # 売りの見積もりは毎回落ちる
    for _ in range(4):
        b.step()
    assert [t["to"] for t in b.sent] == [TOK] and len(b.ledger.d["held"]) == 1      # 前は 4 回とも承認を送っていた


def test_hold_does_not_even_approve_when_the_sale_would_not_cover_its_own_cost(hold, tmp_path, monkeypatch):
    b = keeper(hold, tmp_path, monkeypatch, 10 ** 15 + 10 ** 12)                   # 元値より 0.003 ドルだけ上。売る費用（約 0.07 ドル）に届かない
    b.step()
    assert b.sent == [] and b.s["sell_below_cost"] == 1
    b = keeper(hold, tmp_path, monkeypatch, 2 * 10 ** 15, balance=99)              # もう手元に無い
    b.step()
    assert b.sent == [] and b.s["sell_no_balance"] == 1


def test_hold_counts_the_weth_in_the_receipt_not_the_wallet_difference(hold, tmp_path, monkeypatch):
    got = 18 * 10 ** 14
    b = keeper(hold, tmp_path, monkeypatch, 2 * 10 ** 15, allowance=100,
               rec=receipt(gas=150_000, price=10 ** 7, l1Fee="0x0", logs=[transfer(hold.WETH, A(1), hold.OWNER, got)]))
    b.step()
    d = json.loads((tmp_path / "hold.json").read_text())
    assert d["held"] == [] and d[today()]["profit_usd"] == pytest.approx((got - 9 * 10 ** 14) / 1e18 * 3000)
    assert len(b.sent) == 1 and d[today()]["loss_usd"] == pytest.approx(150_000 * 10 ** 7 / 1e18 * 3000, abs=1e-6)
    word = b.sent[0]["data"][-128:-64]                                             # 最低受け取り＝元値＋この売りの費用
    assert int(word, 16) > 10 ** 15


def test_hold_books_the_gas_when_the_receipt_cannot_be_read_and_does_not_sell_twice(hold, tmp_path, monkeypatch):
    state = {"rec": RuntimeError("no_answer")}

    def rec(h):
        if isinstance(state["rec"], Exception):
            raise state["rec"]
        return state["rec"]
    b = keeper(hold, tmp_path, monkeypatch, 2 * 10 ** 15, allowance=100, rec=rec)
    b.step()
    worst = b.ledger.loss_total()
    assert worst > 0 and b.ledger.wait == 0 and b.ledger.d["held"][0]["sell_tx"] == "0xabc1"      # 前は例外で抜け、ガス代も記録も残らなかった
    state["rec"] = None
    b.step()
    assert len(b.sent) == 1                                                                       # 結果が分からない間は、もう 1 回売らない
    state["rec"] = receipt(gas=150_000, price=10 ** 7, logs=[transfer(hold.WETH, A(1), hold.OWNER, 18 * 10 ** 14)])
    b.step()
    assert len(b.sent) == 1 and b.ledger.d["held"] == [] and b.ledger.day()["profit_usd"] == pytest.approx(2.7)


def test_hold_watch_list_error_is_not_an_empty_list(hold, tmp_path, monkeypatch):
    b = keeper(hold, tmp_path, monkeypatch, 0)
    b.watch = {"old": 1}
    for j in ({"errors": [{"message": "x"}]}, {"data": None}):
        monkeypatch.setattr(hold.SESSION, "post", lambda *a, **k: SimpleNamespace(json=lambda: j))
        with pytest.raises(RuntimeError):
            b.refresh_watch()
        assert b.watch == {"old": 1} and b.t_watch == 10 ** 12


def test_notice_shows_unconfirmed_landings_of_the_dedicated_bots(tmp_path):
    """受け取った額が読めなかった成功を、見込みのまま利益と知らせない（件数と見込みを分けて出す）。"""
    spec = importlib.util.spec_from_file_location("nl1227", ROOT / "tools" / "notify_live.py")
    n = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(n)
    (tmp_path / "live" / "bots" / "liq_flash_l2").mkdir(parents=True)
    (tmp_path / "live" / "bots" / "liq_morpho_base").mkdir(parents=True)
    (tmp_path / "live" / "bots" / "liq_flash_l2" / "stats_send.json").write_text(json.dumps({
        "polygon": {"landed": 2, "sent": 2, "unpriced": 1, "profit_est_usd": 1.5}, "base": {"landed": 1, "sent": 1, "unpriced": 1, "profit_est_usd": 0.25}}))
    (tmp_path / "live" / "bots" / "liq_morpho_base" / "stats_send.json").write_text(json.dumps({"landed": 1, "unpriced": 1, "profit_est_usd": 0.5}))
    s = n.snapshot(tmp_path)
    assert (s["liq_flash_l2"]["unpriced"], s["liq_flash_l2"]["profit_est_usd"]) == (2, 1.75)
    assert (s["liq_morpho_base"]["unpriced"], s["liq_morpho_base"]["profit_est_usd"]) == (1, 0.5)
