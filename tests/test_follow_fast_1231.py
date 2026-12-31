"""12-31 の早い道（live/bots/liq_flash_l2/follow.py）：手元の予想 → 軽い試算と署名を同時に → 守り → 先に署名した 1 本を出す。"""
import importlib.util
import json
import sys
import threading
import time
from collections import deque
from pathlib import Path
from types import SimpleNamespace

import pytest
from eth_abi import decode, encode

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from quantdesk.agentdesk import pending_feed as pf  # noqa: E402

BOT = ROOT / "live" / "bots" / "liq_flash_l2"


def load(name, path=None):
    spec = importlib.util.spec_from_file_location(f"t1231f_{name}", path or BOT / f"{name}.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


bot, follow, batch = load("bot"), load("follow"), load("batch")
FEED, FEED2 = "0x" + "ab" * 20, "0x" + "ac" * 20
USER, USER2, USER3 = "0x" + "11" * 20, "0x" + "12" * 20, "0x" + "13" * 20
USDC = "0x3c499c542cef5e3811e1192ce70d8cc03d5c3359"
WPOL = "0x0d500b1d8e8ef31e21c99d1db9a6444d3adf1270"
WETH = "0x7ceb23fd6bc0add59e62ac25578270cff1b9f619"
LINK = "0x53e0bca35ec356bd5dddfebbd1fc0fd03fabad39"
P = 325 * 10 ** 9
PX = {USDC: 10 ** 8, WPOL: 5_400_000, WETH: 3000 * 10 ** 8, LINK: 13 * 10 ** 8}
DEC = {USDC: 6, WPOL: 18, WETH: 18, LINK: 18}


def w(n):
    return (n % (1 << 256)).to_bytes(32, "big")


def update(answer, to=FEED, price=P, n=1, seen=None, **k):
    """本物と同じ形の更新。answer：観測値の中央。"""
    seen = seen or [answer - 8 + i for i in range(16)]
    rep = b"".join(map(w, [1, 2, 128, 3, len(seen), *seen]))
    a = w(9) * 3 + w(224) + w(256 + len(rep)) + w(288 + len(rep)) + w(0) + w(len(rep)) + rep + w(0) + w(0)
    d = bytes.fromhex(follow.TRANSMIT) + a
    body = bytes.fromhex(to[2:].rjust(64, "0")) + w(64) + w(len(d)) + d + bytes(-len(d) % 32)
    return {"hash": "0x" + w(n).hex(), "from": "0x" + "22" * 20, "to": "0x" + "33" * 20, "gas": "0x7a120", "gasPrice": hex(price), "type": "0x0",
            "input": follow.FORWARD + body.hex(), **k}


class Led:
    def __init__(self):
        self.rows, self.held = [], 0

    def loss_today(self):
        return sum(r.get("loss_usd", 0) for r in self.rows)

    def add(self, **k):
        self.rows.append(k)

    def hold(self, usd, day_cap):
        ok = self.loss_today() + self.held + usd <= day_cap
        self.held += usd if ok else 0
        return ok

    def release(self, usd):
        self.held = round(self.held - usd, 12)


def plan(usd=15.0, debt=USDC, coll=LINK, fee="direct:500", used=900_000, **k):
    return {"est_usd": usd, "collateral": coll, "debt": debt, "amount": 10 ** 8, "fee": fee, "path": b"\x01" * 43, "debt_price": 10 ** 8, "debt_dec": 6, **({"gas_used": used} if used else {}), **k}


def owes(coll=LINK, usd=1000.0):
    """借入 USDC・担保 1 つの人の量（見張りが読んだ形）。"""
    return time.time(), [(USDC, int(usd * 1e6), 6, 0), (coll, int(usd * 1.3 * 1e8 * 10 ** DEC[coll] / PX[coll]), DEC[coll], 1)]


@pytest.fixture
def fx(monkeypatch, tmp_path):
    monkeypatch.setattr(bot, "KILL", tmp_path / "KILL")
    monkeypatch.setattr(bot, "log_event", lambda e: None)
    monkeypatch.setenv("QD_NONCE_DIR", str(tmp_path))
    bot._OUT.clear()
    now = time.time()
    ch = SimpleNamespace(n="polygon", c=bot.CHAINS["polygon"], s={"sent": 0, "landed": 0, "reverted": 0}, reserves={a: (i, "0x", "0x", DEC[a]) for i, a in enumerate(PX)},
                         oracle="0x" + "44" * 20, contract="0x" + "55" * 20, ledger=Led(), signer=None, watch=[USER], fills=False, bonus={}, inflight={}, busy=set(), lost={}, fell={}, uad={},
                         hf={USER: 1.0005}, head_at=now, head_no=100, _px=(now, dict(PX)), _held={USER: owes()}, newest=lambda k: {"nonce": "0x7"}[k], sent_calls={},
                         limits={"x_per_tx_usd": 1, "n_daily_loss_usd": 2, "max_gas_gwei": {"polygon": 500}})
    f = follow.Follow(ch, bot)
    ch.batch = batch.Batch(ch, bot, follow)
    f.feeds, f.native, f.balance = {FEED, FEED2}, 0.054, 17 * 10 ** 18
    f.marks, f.lt = {FEED: [(LINK, "same", None)], FEED2: [(WETH, "same", None)]}, {LINK: 7500, WETH: 8000, WPOL: 7000}
    f.plans = {USER: (now, [plan()])}
    f.drill_at = now                      # 練習は、練習のテストでだけ
    f.evs = []
    f._later = lambda ev, sent: (ev.update(sent=sent), f.evs.append(ev))
    monkeypatch.setattr(follow, "SEND", True)
    monkeypatch.setattr(bot, "MODE", "send")
    return f


def read(c):
    """清算の呼び出しの中身：(借り手, 最低利益)。"""
    v = decode(["address", "address", "address", "uint256", "bytes", "uint256"], bytes.fromhex(c["data"][10:]))
    return v[2], v[5]


class Net:
    """中継の偽物。hf：更新の後の HF。old：試した状態のブロックの番号。"""
    def __init__(self, monkeypatch, hf, profit=18 * 10 ** 6, used=900_000, no=101, count="0x7"):
        self.hf, self.profit, self.used, self.no, self.count = hf, profit, used, no, count
        self.calls, self.out, self.signed, self.on = [], [], [], {}      # 問い合わせ（種類, 中身, 急ぎか）／出した取引／署名した取引／種類 → 差し込む動き
        monkeypatch.setattr(bot, "rpc", self.rpc)
        monkeypatch.setattr(bot, "sign_tx", self.sign)

    def sign(self, tx, signer):
        self.signed.append(tx)
        if "sign" in self.on:
            self.on["sign"](tx)
        return dict(tx)

    def kinds(self, k):
        return [c for c in self.calls if c[0] == k]

    def rpc(self, chain, m, p, timeout=8, bulk=False, fan=0):
        race = getattr(bot._TL, "race", False)
        if m == "eth_getTransactionCount":
            self.calls.append(("nonce", p, race))
            return self.count
        if m == "eth_sendRawTransaction":
            if "send" in self.on:
                self.on["send"](p[0])
            self.out.append(p[0])
            return "0xh%d" % p[0]["nonce"]
        assert m == "eth_simulateV1", m
        calls = p[0]["blockStateCalls"][0]["calls"]
        k = sum(c["data"].startswith(follow.FORWARD) for c in calls)
        assert k >= 1 and all(c["data"].startswith(follow.FORWARD) for c in calls[:k])      # 必ず更新を先に置いて試す
        big = calls[k]["to"] == bot.MULTICALL3
        kind = "big" if big else "light" if read(calls[k])[1] else "one"
        self.calls.append((kind, calls, race))
        no = self.on[kind](calls) if kind in self.on else None
        rows = [{"status": "0x1", "returnData": "0x", "gasUsed": "0x1"}] * k
        for c in calls[k:]:
            if c["to"] == bot.MULTICALL3:
                asked = decode(["bool", "(address,bytes)[]"], bytes.fromhex(c["data"][10:]))[1]
                rows.append({"status": "0x1", "gasUsed": "0x1", "returnData": "0x" + encode(["(bool,bytes)[]"], [[
                    (True, encode(["uint256"] * 6, [0, 0, 0, 0, 0, int(self.hf.get("0x" + b[-20:].hex(), 2) * 1e18)])) for _, b in asked]]).hex()})
                continue
            u, least = read(c)
            got = self.profit.get(u, 0) if isinstance(self.profit, dict) else self.profit
            ok = self.hf.get(u, 2) < 1 and got >= least and got > 0
            rows.append({"status": "0x1", "gasUsed": hex(self.used), "returnData": hex(got)} if ok else {"status": "0x0", "gasUsed": "0x1", "returnData": "0x930bb771"})
        return [{"calls": rows, "number": hex(self.no if no is None else no)}]


def go(f, tx=None, t=None):
    return f.on_update({"t": t or time.time(), "tx": tx or update(int(PX[LINK] * 0.999))})


def until(ok, sec=3):
    end = time.time() + sec
    while time.time() < end and not ok():
        time.sleep(0.01)
    return ok()


def clean(f):
    """何も押さえていない（番号・残高・帳簿・印）。"""
    b = f.box
    return b.claimed == set() and b.holes == [] and b.wei == 0 and f.ch.ledger.held == 0 and not f.ch.lost and USER not in f.done


# ---- 報告の読み取り ----
REAL = json.loads((ROOT / "tests" / "data" / "ocr_updates_1231.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("x", REAL, ids=[x["pair"] for x in REAL])
def test_report_of_real_updates(x):
    """本物の更新：入った後の AnswerUpdated と同じ値。"""
    assert follow.report_answer({"input": x["input"]}) == x["answer"] and follow.inner_target({"input": x["input"]}) == x["agg"]


def test_report_that_looks_different_is_not_read(fx, monkeypatch):
    good = update(1000)
    d = good["input"]
    assert follow.report_answer(good) == 1000
    at = 10 + 2 * (96 + 4)                 # transmit の引数の始まり
    word = lambda s, i, v: s[:at + 64 * i] + w(v).hex() + s[at + 64 * i + 64:]  # noqa: E731
    bad = ["", None, 5, "0x", follow.FORWARD, d[:200], d[:-400], d.replace(follow.TRANSMIT, "deadbeef"), "0x12345678" + d[10:],
           word(d, 3, 225), word(d, 3, 1 << 200), word(d, 7, 10), word(d, 7 + 3, 96), word(d, 7 + 5, 0), word(d, 7 + 5, 32), word(d, 7 + 5, 1 << 90),
           update(0, seen=[5, 4, 9])["input"], update(0, seen=[0, 1, 2])["input"], update(0, seen=[1, 2, 1 << 200])["input"], update(0, seen=[-5, 1, 2])["input"], d[:300] + "zz" + d[302:]]
    for s in bad:
        assert follow.report_answer({"input": s}) is None, s
    assert follow.report_answer({}) is None and follow.report_answer(None) is None
    # 読めない更新は予想しないだけ：今までの道（大きい試算）で、同じように見つけて出す
    net = Net(monkeypatch, {USER: 0.999})
    got = go(fx, {**good, "input": d[:74] + "00" * 64})
    assert got["path"] == "old" and got["sent"] and net.kinds("light") == [] and [t["nonce"] for t in net.out] == [7, 8]


# ---- 対応と予想 ----
def test_where_each_price_comes_from(fx, monkeypatch):
    """更新の宛先 → (資産, 決まり方)。そのまま／上限つき／元の資産 × 比率／分からない。"""
    a = SimpleNamespace(multicall=lambda n, calls: [(True, w(104_000_000)) for _ in calls], sel=bot.sel)
    monkeypatch.setattr(fx, "api", a)
    gets = [b"agg", b"ratio", b"cap", b"peg", b"base"]
    src = {LINK: "s1", USDC: "s2", WETH: "s3", "wsteth": "s4", "odd": "s5", "ghst": "s6", "lonely": "s7"}
    kids = {("s1", b"agg"): "A1", ("s2", b"cap"): "p2", ("p2", b"agg"): "A2", ("s3", b"agg"): "A3", ("s4", b"ratio"): "p3", ("p3", b"agg"): "A3", ("s5", b"peg"): "p5", ("p5", b"agg"): "A5",
            ("s7", b"ratio"): "p7", ("p7", b"agg"): "A7"}
    m = fx.mark(src, kids, gets)
    assert m["A1"] == [(LINK, "same", None)] and m["A2"] == [(USDC, "cap", 104_000_000)] and sorted(m["A3"]) == [(WETH, "same", None), ("wsteth", "ratio", WETH)]
    assert m["A5"] == [("odd", None, None)] and m["A7"] == [("lonely", None, None)] and m["s6"] == [("ghst", "same", None)]      # A7：元と同じ値段の資産が、ほかに無い


def test_new_prices_after_an_update(fx):
    fx.ch._px = (time.time(), {**PX, "w": 6000 * 10 ** 8})
    fx.marks["m"] = [(WETH, "same", None), ("w", "ratio", WETH), (USDC, "cap", 104_000_000), (LINK, None, None)]
    got = fx.moved("m", update(2970 * 10 ** 8))
    assert got == {WETH: 2970 * 10 ** 8, "w": 5940 * 10 ** 8, USDC: 104_000_000, LINK: None}
    assert fx.moved("m", update(105_000_000))[USDC] == 104_000_000 and fx.moved("m", update(99_000_000))[USDC] == 99_000_000
    assert fx.moved(FEED, update(PX[LINK] // 2)) == {LINK: None} and fx.moved(FEED, update(PX[LINK] * 2)) == {LINK: None}      # 半分・2 倍は読み間違いとみなす
    assert fx.moved("知らない", update(1)) is None
    fx.ch._px = (time.time() - follow.PX_OLD_SEC - 1, PX)
    assert fx.moved(FEED, update(PX[LINK])) is None                                                                         # 値段が古い


def test_hf_after_the_update(fx):
    """担保と借入の値打ちの変わり方だけを、見張りの HF に掛ける。"""
    now, hf = time.time(), None
    fx.ch._held[USER] = (now, [(USDC, 1000 * 10 ** 6, 6, 0), (LINK, 60 * 10 ** 18, 18, 1), (WETH, 2 * 10 ** 17, 18, 1)])      # 担保 780 ドル（線 75%）と 600 ドル（80%）
    hf = (780 * .75 + 600 * .8) / 1000
    assert fx.guess(USER, hf, {LINK: int(PX[LINK] * .98)}) == pytest.approx((780 * .75 * .98 + 600 * .8) / 1000, rel=1e-8)
    assert fx.guess(USER, hf, {USDC: 101_000_000}) == pytest.approx(hf / 1.01, rel=1e-9)                                    # 借入が値上がり
    assert fx.guess(USER, 0.95 * 1380 / 1000, {LINK: int(PX[LINK] * .98)}) == pytest.approx(0.95 * (780 * .98 + 600) / 1000, rel=1e-8)      # eMode：線は全部同じとみなす
    assert fx.guess(USER, hf, {WPOL: 1}) == pytest.approx(hf) and fx.guess(USER, hf, {WPOL: None}) == pytest.approx(hf)      # 持っていない資産は関係ない
    assert fx.guess(USER, hf, {LINK: None}) is None and fx.guess(USER2, hf, {}) is None
    fx.ch._held[USER] = (now - follow.HELD_OLD_SEC - 1, fx.ch._held[USER][1])
    assert fx.guess(USER, hf, {}) is None
    fx.ch._held[USER] = (now, [("知らない", 5, 18, 1), (USDC, 1, 6, 0)])
    assert fx.guess(USER, hf, {}) is None


def test_people_come_from_the_watcher_not_from_a_20_second_old_list(fx, monkeypatch):
    """12-31：20 秒前の一覧（self.near）に居なくても、いま近い人は候補に入る。"""
    fx.near = []
    net = Net(monkeypatch, {USER: 0.9996})
    assert go(fx)["user"] == USER and net.out
    fx.ch.watch, fx.ch.hf = [USER, USER2, USER3], {USER: 1.0005, USER2: 0.98, USER3: 1.3}
    rows, after = fx.people({LINK: int(PX[LINK] * .999)})
    assert [u for _, u in rows] == [USER, USER3] and set(after) == {USER} and after[USER] == pytest.approx(1.0005 * .999, rel=1e-6)      # もう割れている人は見張りの側
    fx.near = [(1.001, USER2)]
    fx.ch.head_at = time.time() - follow.HF_OLD_SEC - 1
    assert fx.people({LINK: 1}) == ([(1.001, USER2)], {})      # 見張りが止まっている：前の一覧


# ---- 早い道 ----
def test_one_presigned_tx_right_behind_the_update(fx, monkeypatch):
    """予想で割れる人：軽い試算の間に署名し、更新とちょうど同じ値段・次の番号の 1 本だけを出す。中身は署名した物＝試した物と同じ。"""
    net = Net(monkeypatch, {USER: 0.9995})
    seen = threading.Event()
    net.on["sign"] = lambda tx: seen.set() if tx["to"] == fx.ch.contract else None
    net.on["light"] = lambda calls: None if seen.wait(2) else pytest.fail("軽い試算の返事より前に、清算の署名が始まっていない")
    ev = go(fx)
    assert ev["path"] == "fast" and ev["direct"] and ev["user"] == USER and ev["guess_hf"] == [pytest.approx(1.0005 * .999, abs=1e-5)] and ev["profit_usd"] == 18
    [t] = net.out
    gas = int(900_000 * 1.3) + 100_000
    cost = (gas + 21_000) * (P + 1) / 1e18 * 0.054
    assert (t["nonce"], t["maxFeePerGas"], t["maxPriorityFeePerGas"], t["gas"], t["value"], t["to"]) == (7, P, P, gas, 0, fx.ch.contract)
    assert read(t) == (USER, int(15 * follow.LEAST_PART * 1e6)) and read(t)[1] > (cost + bot.SAFETY_USD) * 1e6      # 最低利益＝見込みの 1 割（費用＋余裕より大きい）
    [(_, calls, race)] = net.kinds("light")
    assert race is True and len(calls) == 2 and calls[1] == {"from": bot.OWNER, "to": t["to"], "data": t["data"], "gas": hex(gas)}
    assert ev["sent"][0] == "0xh7" and ev["sent"][3] == {7: t} and fx.box.last == 7 and fx.box.out[7][0] == t and fx.box.claimed == set()
    assert fx.s["sent"] == fx.ch.s["sent"] == fx.fast["sent"] == 1 and fx.ch.ledger.held == pytest.approx(cost) and fx.box.wei == (gas + 21_000) * (P + 1)
    assert until(lambda: sum(x["to"] == fx.ch.contract for x in net.signed) == 2)                    # 同じ署名を 2 つ頼んで、早い方だけを出す
    assert fx.fast_signed[1] == 2 and len(net.out) == 1


def test_first_of_two_signatures(fx):
    a, b, c = (follow.Future() for _ in range(3))
    b.set_exception(RuntimeError("x"))
    c.set_result("raw")
    assert fx.first_of([a, b, c], 1) == "raw" and fx.first_of([b], 1) is None and fx.first_of([], 1) is None
    t = time.time()
    assert fx.first_of([a, b], 0.05) is None and time.time() - t < 1


def test_the_nonce_is_read_from_the_watcher_and_the_box(fx):
    assert fx.numbers(7, 3) == [7, 8, 9]
    fx.box.holes, fx.box.last, fx.box.at = [5, 8, 11], 12, time.time()
    assert fx.numbers(7, 3) == [8, 13, 14] and fx.box.holes == [5, 8, 11] and fx.box.claimed == set()      # 押さえない。空いた番号を先に
    with fx.box.lock:
        assert fx.box.claim(7) == 8                                                                       # 押さえるときと同じ決まり


def test_content_that_changed_after_signing_is_not_sent(fx, monkeypatch):
    """署名した後で費用が上がった（POL の値段が変わった）：先に署名した物は使わず、今までの道で署名し直す。"""
    net = Net(monkeypatch, {USER: 0.9995})
    monkeypatch.setattr(follow, "LEAST_PART", 0)
    net.on["light"] = lambda calls: setattr(fx, "native", 0.2)
    ev = go(fx)
    assert fx.fast["changed"] == 1 and [t["nonce"] for t in net.out] == [7, 8] and "direct" not in ev
    liq = net.out[1]
    assert read(liq)[1] >= int(ev["gas_cost_usd"] * 1e6) and liq["maxFeePerGas"] == P + 1 and fx.box.claimed == set() and fx.box.holes == []


STOPS = {
    "kill_switch": lambda f, mp: bot.KILL.write_text(""),
    "balance": lambda f, mp: setattr(f, "balance", 10 ** 17),
    "losing": lambda f, mp: f.spent.append((time.time(), 10 ** 19)),
    "daily_loss_limit": lambda f, mp: f.ch.ledger.add(loss_usd=1.999),
    "gas_price_over_cap": lambda f, mp: f.ch.limits["max_gas_gwei"].update(polygon=300),
    "gas_cost_over_per_tx_limit": lambda f, mp: f.ch.limits.update(x_per_tx_usd=0.001),
    "quiet": lambda f, mp: mp.setattr(bot, "quiet", lambda n: True),
    "hold": lambda f, mp: mp.setattr(f.ch.ledger, "hold", lambda usd, cap: False),
    "inflight": lambda f, mp: f.ch.inflight.update({USER: 1}),
    "busy": lambda f, mp: f.ch.busy.add(USER),
    "done": lambda f, mp: f.done.update({USER: time.time()}),
}


@pytest.mark.parametrize("why", STOPS)
@pytest.mark.parametrize("when", ["後", "前"])
def test_every_guard_still_stops_a_presigned_tx(fx, monkeypatch, why, when):
    """軽い試算の間に状況が変わっても、守りは送る直前に全部見る。止まれば、署名済みは出さず、番号・残高・帳簿を返す。前から止まっているときは、署名もしない。"""
    net = Net(monkeypatch, {USER: 0.9995})
    if when == "前":
        STOPS[why](fx, monkeypatch)
    else:
        net.on["light"] = lambda calls: STOPS[why](fx, monkeypatch)
    ev = go(fx)
    assert net.out == [] and fx.s["sent"] == 0 and fx.ch.s["sent"] == 0
    assert (ev or {}).get("skip") == (None if why in ("inflight", "busy", "done") else "daily_loss_limit" if why == "hold" else why)
    fx.done.pop(USER, None) if why == "done" else None
    assert clean(fx)
    mine = [t for t in net.signed if t["to"] == fx.ch.contract]
    if when == "後":
        assert until(lambda: len([t for t in net.signed if t["to"] == fx.ch.contract]) >= 2)      # 署名はしてあった（出していないだけ）
    elif why != "hold":                                                                          # 帳簿の空きは、押さえるときに初めて分かる
        assert mine == [] and net.kinds("light") == []


def test_not_enough_profit_or_not_cash_is_never_tried(fx, monkeypatch):
    net = Net(monkeypatch, {USER: 0.9995}, profit=20_000)
    fx.plans[USER][1][0]["est_usd"] = 0.02      # 見込みがガス代に届かない
    assert go(fx)["skip"] == "not_positive" and net.kinds("light") == [] and net.out == []
    fx.plans[USER] = (time.time(), [plan(debt=LINK)])
    assert go(fx)["skip"] == "not_cash" and net.kinds("light") == [] and net.out == []
    # 見込みは良かったが、軽い試算では最低利益に届かない：契約が取り消す＝出さない
    fx.plans[USER] = (time.time(), [plan()])
    got = go(fx)
    assert got["skip"] == "not_positive" and len(net.kinds("light")) == 1 and net.out == [] and fx.fast["none"] == 1 and clean(fx)


def test_late_light_answer_leaves_it_to_the_big_one(fx, monkeypatch):
    """軽い試算が時間切れ・失敗：大きい試算の答えで、今までの道で出す（1 番目の案も、改めて試す）。"""
    monkeypatch.setattr(follow, "SLACK_SEC", 0.02)
    net = Net(monkeypatch, {USER: 0.9995})
    net.on["light"] = lambda calls: time.sleep(0.6)
    t = time.time()
    ev = go(fx)
    assert ev["path"] == "old" and ev["sent"] and time.time() - t < 0.55 and fx.fast["failed"] == 1 and [t["nonce"] for t in net.out] == [7, 8]
    assert fx.missed == {}


def test_both_simulations_failing_sends_nothing(fx, monkeypatch):
    net = Net(monkeypatch, {USER: 0.9995})

    def bad(calls):
        raise RuntimeError("timeout")
    net.on.update(light=bad, big=bad)
    real, n = net.rpc, []

    def rpc(chain, m, p, timeout=8, bulk=False, fan=0):
        n.append((m, timeout))
        return real(chain, m, p, timeout, bulk, fan)
    monkeypatch.setattr(bot, "rpc", rpc)
    with pytest.raises(RuntimeError):
        go(fx)
    assert net.out == [] and clean(fx) and fx.s["batch_failed"] == 1 and all(t <= follow.SIM_SEC for m, t in n if m == "eth_simulateV1")


def test_answer_from_an_older_block_is_not_used(fx, monkeypatch):
    """中継の別の口が、見えているブロックより古い状態で試した答え：早い道では使わない。"""
    net = Net(monkeypatch, {USER: 0.9995})
    net.on["light"] = lambda calls: 100
    ev = go(fx)
    assert fx.fast["old_state"] == 1 and ev["path"] == "old" and [t["nonce"] for t in net.out] == [7, 8]
    fx.done, net.out[:] = {}, []
    net.on["light"] = lambda calls: 101
    monkeypatch.setattr(fx.ch, "newest", lambda k: "0x9")
    assert go(fx)["path"] == "fast"


def test_update_already_in_a_block(fx, monkeypatch):
    net = Net(monkeypatch, {USER: 0.9995})
    real = net.rpc

    def rpc(chain, m, p, timeout=8, bulk=False, fan=0):
        r = real(chain, m, p, timeout, bulk, fan)
        if m == "eth_simulateV1":
            r[0]["calls"][0] = {**r[0]["calls"][0], "status": "0x0"}
        return r
    monkeypatch.setattr(bot, "rpc", rpc)
    assert go(fx) is None and fx.fast["gone"] == 1 and fx.s["update_failed"] == 1 and net.out == [] and clean(fx)


def two(fx, est=(15.0, 9.0)):
    fx.ch.watch, fx.ch.hf = [USER, USER2], {USER: 1.0005, USER2: 1.0004}
    fx.ch._held[USER2] = owes()
    fx.plans = {u: (time.time(), [plan(usd)]) for u, usd in zip((USER, USER2), est)}


def test_two_people_go_out_with_consecutive_numbers(fx, monkeypatch):
    two(fx)
    net = Net(monkeypatch, {USER: 0.9995, USER2: 0.9994})
    ev = go(fx)
    assert ev["user"] == USER and [(t["nonce"], t["maxFeePerGas"] - P, read(t)[0]) for t in net.out] == [(7, 0, USER), (8, 1, USER2)]
    assert [e.get("follows") for e in fx.evs] == [None, USER] and all(e["direct"] and e["path"] == "fast" for e in fx.evs) and fx.s["sent"] == 2 and fx.s["sent_more"] == 1
    assert fx.box.last == 8 and fx.box.claimed == set() and len(net.kinds("light")) == 1 and set(fx.ch.lost) == {USER, USER2}


def test_first_one_fails_then_the_second_is_signed_again(fx, monkeypatch):
    """1 人目が割れていなければ、2 人目の署名済みは番号も値段も違う：使わずに、今までの道で出す。1 人目の番号の穴は残さない。"""
    two(fx)
    net = Net(monkeypatch, {USER: 1.0001, USER2: 0.9994})
    ev = go(fx)
    assert ev["user"] == USER2 and [(t["nonce"], t["to"] == fx.ch.contract) for t in net.out] == [(7, False), (8, True)] and fx.fast["changed"] == 1
    assert fx.box.claimed == set() and fx.box.holes == [] and fx.missed[USER][1] == pytest.approx(1.0005 * .999, abs=1e-5) and fx.fast["why"] == {"HealthFactorNotBelowThreshold": 1}


def test_first_one_is_skipped_by_a_guard(fx, monkeypatch):
    two(fx)
    net = Net(monkeypatch, {USER: 0.9995, USER2: 0.9994})
    net.on["light"] = lambda calls: fx.ch.busy.add(USER)
    ev = go(fx)
    assert ev["user"] == USER2 and [read(t)[0] for t in net.out if t["to"] == fx.ch.contract] == [USER2] and fx.box.holes == [] and USER not in fx.done


def test_someone_else_took_the_number(fx, monkeypatch):
    """署名した後で、見張りの側が同じ番号を出した：署名済みは使わない。押さえ直した番号も穴にしない。"""
    net = Net(monkeypatch, {USER: 0.9995}, count="0x8")

    def other(calls):
        with fx.box.lock:
            assert fx.box.claim(7) == 7
            fx.box.settle(7, True)
    net.on["light"] = other
    ev = go(fx)
    assert fx.fast["number_moved"] == 1 and [t["nonce"] for t in net.out] == [8, 9] and "direct" not in ev and fx.box.claimed == set() and fx.box.holes == []


def test_slow_signatures_fall_back(fx, monkeypatch):
    monkeypatch.setattr(follow, "SIGN_SEC", 0.05)
    net = Net(monkeypatch, {USER: 0.9995})
    net.on["sign"] = lambda tx: time.sleep(0.5) if tx["maxFeePerGas"] == P and tx["to"] == fx.ch.contract else None      # 早い道の署名だけ遅い
    go(fx)
    assert fx.fast["unsigned"] == 1 and [t["nonce"] for t in net.out] == [7, 8] and fx.box.holes == [] and fx.box.claimed == set()


@pytest.mark.parametrize("msg,sent", [("nonce too low", [7, 8]), ("replacement transaction underpriced", [7, 8])])
def test_refused_then_the_old_way(fx, monkeypatch, msg, sent):
    """はっきり断られた：番号を返し、今までの道でもう一度（番号を読み直して）出す。"""
    net = Net(monkeypatch, {USER: 0.9995})

    def send(t):
        if t["to"] == fx.ch.contract and t["maxFeePerGas"] == P:
            raise RuntimeError(msg)
    net.on["send"] = send
    ev = go(fx)
    assert fx.fast["refused"] == 1 and [t["nonce"] for t in net.out] == sent and ev["sent"] and fx.box.holes == [] and fx.box.claimed == set()


def test_no_reply_to_the_send_counts_as_sent(fx, monkeypatch):
    """返事が無い：届いたかもしれないので、2 本目を出さない。同じ署名済みを裏で出し直す。"""
    net, again = Net(monkeypatch, {USER: 0.9995}), []

    def send(t):
        raise TimeoutError("read timed out")
    net.on["send"] = send
    monkeypatch.setattr(bot, "send_again", lambda n, raw, nonce: again.append(nonce))
    monkeypatch.setattr(bot, "kec", lambda b: b"\x01" * 32)
    monkeypatch.setattr(bot, "sign_tx", lambda tx, signer: "0x02" if tx["to"] == fx.ch.contract else "0x01")
    ev = go(fx)
    assert ev["sent"][0] == "0x" + "01" * 32 and ev["sent"][3] == {7: "0x02"} and until(lambda: again == [7]) and fx.s["send_unknown"] == 1 and fx.box.last == 7 and net.out == []


def test_tight_gas_is_signed_again(fx, monkeypatch):
    """署名した枠が、試算で使った分の 1.15 倍に足りない：枠を取り直して署名し直す。"""
    fx.plans[USER][1][0]["gas_used"] = 700_000      # 枠は 101 万
    net = Net(monkeypatch, {USER: 0.9995}, used=950_000)
    go(fx)
    assert fx.fast["tight"] == 1 and [t["gas"] for t in net.out] == [21_000, int(950_000 * 1.3)]
    fx.done = {}
    fx.learn({**plan(), "gas_used": 950_000})
    fx.plans[USER] = (time.time(), [plan(used=None)])
    assert fx.gas_for(plan(used=None)) == int(950_000 * 1.3) + 100_000 and fx.gas_for(plan(used=None, coll=WETH)) == follow.GAS_FIRST
    assert fx.gas_for(plan(used=None, fee="split:500+3000")) == follow.GAS_SPLIT and fx.gas_for(plan(used=None, fee="step:3")) == follow.GAS_STEP and fx.gas_for(plan(used=2_900_000)) == follow.GAS_SIM
    fx.ch.fills = True                             # 契約が利益でガスを足す回：その分の枠も残す
    assert fx.gas_for(plan(used=500_000)) == 950_000 and fx.gas_for(plan(used=2_000_000)) == 2_700_000


def test_people_who_did_not_break_are_not_signed_again_and_again(fx, monkeypatch):
    """1 のすぐ上に居続ける人：試して割れていなければ、見込みがさらに下がるまで署名しない（大きい試算は続ける）。"""
    net = Net(monkeypatch, {USER: 1.0000})
    monkeypatch.setattr(follow, "FAST_HF", 1.0003)
    fx.ch.hf[USER] = 1.0011
    tx = update(int(PX[LINK] * .999))
    for _ in range(3):
        assert go(fx, tx) is None
    assert len(net.kinds("light")) == 1 and len(net.kinds("big")) == 3 and fx.fast_signed[1] == 2
    fx.ch.hf[USER] = 1.0009
    assert go(fx, tx) is None and len(net.kinds("light")) == 2
    fx.missed[USER] = (time.time() - follow.AGAIN_SEC - 1, 0.5)
    assert go(fx, tx) is None and len(net.kinds("light")) == 3


def test_signatures_per_day(fx, monkeypatch):
    """1 日の合計は PRESIGN_MAX_DAY まで。1 本目（自分あて）は、早い道の分（1/5）を残して止まる。使い切った後も、試算の後に署名して出せる。"""
    monkeypatch.setattr(follow, "PRESIGN_MAX_DAY", 10)
    day = time.strftime("%Y-%m-%d", time.gmtime())
    fx.pre_day[:] = [day, 8]
    early = bot.submit(lambda: "0x7")
    net = Net(monkeypatch, {USER: 0.9995})
    fx.presign(early, follow.Fee(P))
    assert fx.s["presign_over_day"] == 1 and net.signed == []
    assert [fx.may_sign() for _ in range(3)] == [True, True, False] and fx.fast["over_day"] == 1 and fx.pre_day == [day, 10] and fx.fast_signed == [day, 2]
    ev = go(fx)
    assert ev["sent"] and [t["nonce"] for t in net.out] == [7, 8] and sum(t["to"] == fx.ch.contract for t in net.signed) == 1
    fx.pre_day[0] = fx.fast_signed[0] = "昨日"
    assert fx.may_sign() and fx.pre_day == [day, 1] == fx.fast_signed


def test_two_updates_that_only_break_someone_together(fx, monkeypatch):
    """まだ入っていない前の更新（別の値段の元・値段は同じか高い）を、先に入ったことにして予想し、試す。"""
    fx.ch._held[USER] = (time.time(), [(USDC, 1000 * 10 ** 6, 6, 0), (LINK, 60 * 10 ** 18, 18, 1), (WETH, 2 * 10 ** 17, 18, 1)])
    fx.ch.hf[USER] = 1.0004
    a, b = update(int(PX[WETH] * .9994), to=FEED2, n=1), update(int(PX[LINK] * .9994), n=2)
    net = Net(monkeypatch, {USER: 1.0001})
    assert go(fx, a) is None and net.kinds("light") == []
    net.hf[USER] = 0.9999
    ev = go(fx, b)
    [(_, calls, _)] = net.kinds("light")
    assert ev["path"] == "fast" and ev["stack"] == 1 and [c["data"] for c in calls[:2]] == [a["input"], b["input"]] and len(net.out) == 1
    # 先に入らないもの・もう値段に出ているもの・古いもの・同じ元のものは並べない
    for prev in (update(int(PX[WETH] * .9994), to=FEED2, price=P - 1), update(PX[WETH], to=FEED2), update(int(PX[LINK] * .999))):
        fx.recent.clear()
        fx.expect(follow.inner_target(prev), prev, follow.gas_price(prev))
        assert fx.expect(FEED, b, follow.gas_price(b))[0] == []
    fx.recent.clear()
    fx.expect(FEED2, a, follow.gas_price(a))
    x = fx.recent.pop()
    fx.recent.append((x[0] - follow.STACK_SEC - 1, *x[1:]))
    assert fx.expect(FEED, b, follow.gas_price(b))[0] == []
    monkeypatch.setattr(follow, "STACK", False)
    fx.recent.clear()
    fx.expect(FEED2, a, follow.gas_price(a))
    assert fx.expect(FEED, b, follow.gas_price(b))[0] == []


def test_someone_we_did_not_expect_is_still_found_by_the_big_simulation(fx, monkeypatch):
    """予想の外れ：予想では割れないのに割れた人は、並行の大きい試算が見つけて、今までの道で出す。外れの数を数える。"""
    fx.ch.hf[USER] = 1.0015
    net = Net(monkeypatch, {USER: 0.9999})
    ev = go(fx)
    assert ev["path"] == "old" and net.kinds("light") == [] and [t["nonce"] for t in net.out] == [7, 8]
    assert fx.s["guess"] == {"broke_not_guessed": 1, "guessed_not_broke": 0, "right": 0} and len(fx.gaps) == 1
    # 予想できない人（量が分からない）は、前と同じ幅で大きい試算に並べる
    fx.done, fx.ch._held = {}, {}
    fx.ch.hf[USER] = 1.0109
    assert go(fx)["path"] == "old" and "clear" not in fx.s["guess"]
    assert fx.s["guess"]["broke_not_guessed"] == 1


def test_gap_is_only_counted_for_the_same_block(fx):
    fx.compare({USER: 1.001}, {USER: 1.0}, 100, {"no": 102})
    fx.compare({USER: 1.001}, {USER: 1.0}, 0, {"no": 101})
    fx.compare({}, {USER: 1.0}, 100, {"no": 101})
    assert len(fx.gaps) == 0 and "guess" not in fx.s
    fx.compare({USER: 1.001, USER2: 0.999}, {USER: 1.0, USER2: 0.9985, USER3: 5}, 100, {"no": 101})
    assert [round(x, 2) for x in fx.gaps] == [10.0, 5.01] and fx.s["guess"] == {"broke_not_guessed": 0, "guessed_not_broke": 0, "right": 1}
    fx.sum_up()
    assert fx.s["guess_bps"]["n"] == 2 and fx.s["guess_bps"]["max"] == 10.0 and json.dumps(fx.s)


def test_second_plan_is_tried_when_the_first_one_reverts(fx, monkeypatch):
    """早い道で試した 1 番目の案が落ちても、大きい試算に 2 番目の案を並べてあるので、もう 1 往復しない。"""
    fx.plans[USER] = (time.time(), [plan(20.0, path=b"\x01" * 43), plan(12.0, path=b"\x02" * 43, fee="direct:3000")])
    net = Net(monkeypatch, {USER: 0.9995})
    real = net.rpc

    def rpc(chain, m, p, timeout=8, bulk=False, fan=0):
        r = real(chain, m, p, timeout, bulk, fan)
        if m == "eth_simulateV1":
            for i, c in enumerate(p[0]["blockStateCalls"][0]["calls"]):
                if "0101010101" in c["data"] and c["to"] == fx.ch.contract:
                    r[0]["calls"][i] = {"status": "0x0", "gasUsed": "0x1", "returnData": "0x"}
        return r
    monkeypatch.setattr(bot, "rpc", rpc)
    ev = go(fx)
    assert ev["path"] == "old" and ev["fee"] == "direct:3000" and net.kinds("one") == [] and net.out


def test_one_slow_answer_does_not_hold_up_the_others(fx, monkeypatch):
    """2 回目の試算（1 本ずつ）：通った物があれば、遅い・失敗した 1 件を待たない。"""
    monkeypatch.setattr(follow, "MORE_SEC", 0.1)
    ok, slow, bad = follow.Future(), follow.Future(), follow.Future()
    ok.set_result({"profit_usd": 5})
    bad.set_exception(RuntimeError("x"))
    t = time.time()
    assert fx.passed([slow, bad, ok]) == [{"profit_usd": 5}] and time.time() - t < 0.5 and fx.s["errors"] == 0
    monkeypatch.setattr(follow, "SIM_SEC", 0.1)
    assert fx.passed([slow, bad]) == [] and fx.s["errors"] == 1 and fx.passed([]) == []


def test_the_same_person_in_two_updates_at_once(fx, monkeypatch):
    """続けて来た 2 つの更新が同じ人を割っても、出すのは 1 本だけ。"""
    gate = threading.Barrier(2, timeout=3)
    net = Net(monkeypatch, {USER: 0.9995})
    net.on["light"] = lambda calls: gate.wait() and None
    ts = [threading.Thread(target=go, args=(fx, update(int(PX[LINK] * .999), n=i, price=P + i))) for i in (1, 2)]
    [t.start() for t in ts]
    [t.join(5) for t in ts]
    assert len(net.out) == 1 and fx.s["sent"] == 1 and fx.box.claimed == set() and fx.box.holes == []


def test_switching_it_off_is_the_old_way(fx, monkeypatch):
    monkeypatch.setattr(follow, "FAST", False)
    net = Net(monkeypatch, {USER: 0.9995})
    ev = go(fx)
    assert ev["path"] == "old" and net.kinds("light") == [] and [t["nonce"] for t in net.out] == [7, 8] and fx.fast_signed == ["", 0]


@pytest.mark.parametrize("where", ["expect", "people", "choose", "begin", "quick"])
def test_unexpected_error_in_the_fast_path_leaves_the_old_way(fx, monkeypatch, where):
    """早い道のどこかで思わぬ失敗をしても、その更新を捨てず、今までの道で 1 回だけ出す。"""
    def boom(*a, **k):
        raise ValueError(where)
    monkeypatch.setattr(fx, where, boom)
    fx.near = [(1.0005, USER)]
    net = Net(monkeypatch, {USER: 0.9995})
    ev = go(fx)
    assert ev["path"] == "old" and [t["nonce"] for t in net.out] == [7, 8] and [t["to"] for t in net.out] == [bot.OWNER, fx.ch.contract]
    assert fx.s["errors"] >= 1 and where in fx.s["last_error"]


def test_error_after_a_send_does_not_send_the_same_person_twice(fx, monkeypatch):
    """早い道で出した後の後始末で失敗しても、同じ人にもう 1 本は出さない。"""
    net = Net(monkeypatch, {USER: 0.9995})
    monkeypatch.setattr(fx, "_later", lambda ev, sent: (_ for _ in ()).throw(ValueError("later")))
    go(fx)
    assert [t["nonce"] for t in net.out] == [7] and "later" in fx.s["last_error"]


def test_dryrun_never_signs(fx, monkeypatch):
    monkeypatch.setattr(bot, "MODE", "dryrun")
    net = Net(monkeypatch, {USER: 0.9995})
    monkeypatch.setattr(bot, "sign_tx", lambda *a: pytest.fail("署名してはいけない"))
    ev = go(fx)
    assert ev["path"] == "fast" and ev["sent"] is None and net.out == [] and net.kinds("nonce") == []


# ---- 練習 ----
def test_drill_never_signs_or_sends(fx, monkeypatch):
    """10 分に 1 回、いちばん近い人で、軽い試算までを通す。割れていないので取り消しになるのが正しい。署名も送信もしない。"""
    net = Net(monkeypatch, {USER: 1.004})
    monkeypatch.setattr(follow, "PRESIGN", False)
    monkeypatch.setattr(bot, "sign_tx", lambda *a: pytest.fail("署名してはいけない"))
    for k in ("decide", "guarded_send", "send", "send_ready", "send_more", "_put", "_sign"):
        monkeypatch.setattr(fx, k, lambda *a, k=k, **kw: pytest.fail(k))
    fx.ch.hf[USER], fx.drill_at, fx.s["sign_ms"] = 1.005, 0.0, {"p50": 26, "p90": 85, "n": 50}
    assert go(fx) is None and until(lambda: fx.s.get("drills") == 1)
    [d] = fx.s["drill"]
    assert d["ok"] is False and d["why"] == "HealthFactorNotBelowThreshold" and d["sign_ms_est"] == 26 and d["total_ms_est"] >= d["light_ms"] and d["hf_guess"] == pytest.approx(1.005 * .999, abs=1e-5)
    assert net.out == [] and len(net.kinds("light")) == 1 and net.kinds("light")[0][2] is True
    go(fx)
    time.sleep(0.05)
    assert len(net.kinds("light")) == 1                                        # 10 分は次をしない
    fx.sum_up()
    assert fx.fast["ms"]["drill_total_est"]["n"] == 1 and json.dumps(fx.s)


def test_drill_of_an_update_already_in_a_block_is_done_again_soon(fx, monkeypatch):
    monkeypatch.setattr(fx, "light", lambda *a: (False, [], 101))
    fx.drill({"input": ""}, (), USER, plan(), follow.Fee(P), {"recv_ms": 1.0, "guess_ms": 1.0}, 1.01)
    assert "drills" not in fx.s and fx.s["drill_gone"] == 1 and follow.DRILL_SEC - 31 < time.time() - fx.drill_at < follow.DRILL_SEC - 29
    monkeypatch.setattr(fx, "light", lambda *a: (_ for _ in ()).throw(RuntimeError("x")))
    fx.drill({"input": ""}, (), USER, plan(), follow.Fee(P), {}, 1.01)
    assert fx.s["drill_failed"] == 1


# ---- 案 ----
def rehearsed(profit=20 * 10 ** 6, gas=880_000, path=b"\x07" * 43, coll=LINK):
    j = (coll, "full", 10 ** 8, "direct:500", path)
    return {j: (profit, gas), (coll, "half", 5 * 10 ** 7, "direct:500", path): (profit // 3, 700_000), (coll, "full", 10 ** 8, "direct:100", b"\x08" * 43): (None, 0)}


def test_plans_use_what_the_watcher_already_tried(fx):
    """案の順：割れる前の試算で通った組（使うガスつき）→ 見積もりだけの案 → ほかの人に通った道。"""
    b, now = fx.ch.batch, time.time()
    b.prev[USER], b.tried[USER] = (now, USDC, rehearsed()), (now + 1, 1.002)
    got = fx.plans_of(USER)
    assert [p["path"] for p in got] == [b"\x07" * 43] * 2 and got[0]["gas_used"] == 880_000 and got[0]["amount"] == 10 ** 8 and got[0]["debt_price"] == 10 ** 8
    assert follow.EARLY_HF == batch.REHEARSE_HF
    assert got[0]["est_usd"] == pytest.approx(20 - 100 * 1.05 * (1 - 0.995 / 1.002), abs=1e-3)      # 担保を安くして試した分（この人は 0.7%）を引く
    assert fx.plans_of(USER)[0] is got[0]                                               # 同じ試算の間は作り直さない
    b.prev[USER] = (now - follow.READY_SEC - 1, USDC, rehearsed())
    assert fx.plans_of(USER) == fx.plans[USER][1]
    b.prev[USER] = (now, USDC, {j: (None, 0) for j in rehearsed()})
    assert fx.plans_of(USER) == fx.plans[USER][1]
    fx.plans = {}
    assert fx.plans_of(USER) == []
    b.good[(LINK, USDC)] = (now, [("direct:3000", b"\x05" * 43)])
    fx.ch._held[USER] = owes(usd=30_000.0)
    lent = fx.plans_of(USER)
    assert lent and all(p["lent"] and p["path"] == b"\x05" * 43 and p["usd"] <= follow.LEND_USD for p in lent[:1]) and lent[0]["usd"] == pytest.approx(5000, rel=1e-3)
    b.good[(LINK, USDC)] = (now - follow.LEND_SEC - 1, [("direct:3000", b"\x05" * 43)])
    assert fx.plans_of(USER) == []


def test_book_plans_are_made_only_for_a_few_near_big_people(fx, monkeypatch):
    """帳面の組：HF 1.01 未満で借金の大きい人だけ、動いた時だけ決め直す。"""
    asked = []
    row = (31.0, (LINK, "full", 9 * 10 ** 8, "step:3", b"step" + b"\x01" * 60), 1_900_000, None, None)
    shelf = SimpleNamespace(fresh=lambda: True, book=SimpleNamespace(curves=lambda: "E"), b=fx.ch.batch, one=lambda u, pos, edges, px: asked.append((u, pos[0][0][0], edges, px[USDC])) or [row])
    fx.ch.shelf = lambda: shelf
    fx.ch._held = {USER: owes(usd=5000), USER2: owes(usd=900), USER3: owes(usd=9000)}      # 見張りの uad（借金）は、割れた人の分しか無い：持ち高の量から数える
    near = [(1.002, USER), (1.003, USER2), (1.011, USER3)]
    fx.by_book(near)
    assert asked == [(USER, USDC, "E", 1e-6)]          # 小さい人・遠い人は決めない
    p = fx.plans_of(USER)
    assert p[0]["fee"] == "step:3" and p[0]["gas_used"] == 1_900_000 and p[0]["est_usd"] == 31.0 and fx.gas_for(p[0]) == int(1_900_000 * 1.3) + 100_000 and follow.gas_cap(p[0]) == follow.GAS_STEP
    fx.by_book(near)
    assert len(asked) == 1                             # HF が動いていない：決め直さない
    fx.by_book([(1.0016, USER), (1.009, USER3)])
    assert [x[0] for x in asked[1:]] == [USER3, USER]  # 大きい人から
    monkeypatch.setattr(follow, "BOOK_WORK", -1)
    fx.by_book([(1.0001, USER)])
    assert len(asked) == 3 and fx.s["book_cut"] == 1   # 時間切れ：残りは次の回に
    at, plans, h = fx.booked[USER]
    fx.booked[USER] = (time.time() - follow.BOOK_SEC - 3 * follow.PREP_SEC - 1, plans, h)
    assert fx.plans_of(USER)[0]["fee"] == "direct:500"
    shelf.fresh = lambda: False
    fx.by_book([(1.0001, USER)])
    assert len(asked) == 3


def test_known_gas_lets_more_people_into_the_first_simulation(fx):
    """帳面の組は上限が 1,200 万ガス：上限で数えると 1 回に 2 人しか並ばない。使うガスが分かっていれば、その分で数える。"""
    spec = [(str(i), plan(fee="step:4", used=2_000_000)) for i in range(5)]
    assert len(follow.within_gas(spec)) == 2 and len(follow.within_gas(spec, fx.gas_for)) == 5
    assert len(follow.within_gas([(u, {**p, "gas_used": 9_000_000}) for u, p in spec], fx.gas_for)) == 2      # 使うガスが多ければ、合計の上限は同じ


def test_the_spare_plan_is_of_another_kind():
    one, book = lambda f: {"fee": f}, {"fee": "step:4"}
    assert follow.Follow.spare([book, book, one("direct:500")]) == 2 and follow.Follow.spare([one("dodo"), one("direct:500"), book]) == 2
    assert follow.Follow.spare([one("dodo"), one("direct:500")]) == 1 and follow.Follow.spare([book]) == 0


def test_prep_uses_what_the_watcher_read(fx, monkeypatch):
    """準備（20 秒ごと）：HF は見張りの値を使い、読み直さない。量は、近くて古い人の分だけ読む。割れる前の試算がある人の見積もりは省く。"""
    now, asked, made = time.time(), [], []
    fx.feeds_at = now
    fx.ch.watch = [USER, USER2, USER3]
    fx.ch.hf = {USER: 1.002, USER2: 1.012, USER3: 1.2}
    fx.ch._held = {USER: owes()}
    fx.ch.read_held = lambda us: asked.append(list(us))
    fx.ch.balance_quote, fx.ch.native_usd, fx.ch.shelf = lambda: 5 * 10 ** 18, lambda: 0.06, lambda: None
    fx.ch.batch.prev[USER] = (now, USDC, rehearsed())
    fx.plans = {USER3: (now, [plan()]), "昔": (now - follow.PLAN_SEC - 1, [plan()])}
    monkeypatch.setattr(bot, "multicall", lambda *a, **k: pytest.fail("読み直してはいけない"))
    monkeypatch.setattr(fx, "make_plan", lambda u: made.append(u) or [plan(7.0)])
    fx.prep()
    assert asked == [[USER2]] and made == [USER2] and fx.near == [(1.002, USER), (1.012, USER2)] and set(fx.plans) == {USER2, USER3} and fx.s["planned"] == 2 and fx.balance == 5 * 10 ** 18
    assert fx.s["best_plans"][0]["user"] == USER and json.dumps(fx.s)
    # 急に人が増えた日：20 秒を超えたら、残りは次の回に
    monkeypatch.setattr(follow, "PREP_SEC", 0)
    fx.plans, made[:], fx.ch.batch.prev = {}, [], {}
    monkeypatch.setattr(fx, "make_plan", lambda u: made.append(u) or time.sleep(0.02) or [plan(7.0)])
    fx.prep()
    assert len(made) == 1 and fx.s["prep_cut"] == 1


# ---- 急ぎの合図・急ぎの並走 ----
def test_urgent_seconds_only_while_someone_valuable_is_near(fx):
    fx.near = [(1.003, USER)]
    fx.ch.hf[USER] = 1.003
    assert fx.asking(None) == [0, 0] and fx.asking(5) == [5, 2000, follow.URGENT_SEC]
    fx.plans[USER][1][0]["est_usd"] = 2.9
    assert fx.asking(5) == [5, 2000]
    fx.plans[USER][1][0]["est_usd"], fx.ch.hf[USER] = 50.0, 1.005
    assert fx.asking(5) == [5, 2000]
    fx.ch.hf[USER] = 0.999                       # もう割れている人は、見張りの側
    assert fx.asking(5) == [5, 2000]
    f = {"polygon": pf.Feed("polygon", "wss://x", [])}
    assert pf.answer(f, "polygon", "qd_pendingTx", [0, 0, 30]) == pf.answer(f, "polygon", "qd_pendingTx", [0, 0])      # いまの中継は 3 つ目を読まない


def test_race_header_is_only_for_hurried_reads(fx, monkeypatch):
    on = lambda m, **k: "X-QD-Race" in bot.head_lines("polygon", m, **k)  # noqa: E731
    assert not on("eth_simulateV1")
    assert fx.hurry(lambda: [on("eth_simulateV1"), on("eth_getTransactionCount"), on("eth_sendRawTransaction"), on("eth_call"), on("eth_simulateV1", bulk=True)]) == [True, False, False, False, False]
    with pytest.raises(ZeroDivisionError):
        fx.hurry(lambda: 1 / 0)
    assert not on("eth_simulateV1") and bot.submit(lambda: on("eth_simulateV1")).result(2) is False      # 終われば戻る。ほかのスレッドには付かない
    monkeypatch.setattr(fx, "api", SimpleNamespace(_TL=bot._TL, MODE="measure"))
    assert fx.hurry(lambda: on("eth_simulateV1")) is False              # 計測だけの市場（follow_v2）は、3 か所分の枠を使わない
    monkeypatch.setattr(fx, "api", bot)
    monkeypatch.setattr(bot, "MODE", "dryrun")
    assert fx.hurry(lambda: on("eth_simulateV1")) is False


def test_kms_warm_only_touches_the_ping_door_and_its_time_is_shown(fx):
    """接続を温めるのは /ping だけ（署名も鍵の番号も使わない）。往復の ms を統計に出す：署名が遅い時、口が切れていたかが分かる。"""
    pytest.importorskip("botocore")
    got = []
    sg = bot.KmsSigner.__new__(bot.KmsSigner)
    sg.pings, sg.kms = [500] * 80, SimpleNamespace(meta=SimpleNamespace(endpoint_url="https://kms.us-east-1.amazonaws.com"),
                                                   _endpoint=SimpleNamespace(http_session=SimpleNamespace(send=lambda r: got.append((r.method, r.url)))))
    for _ in range(80):
        sg.warm()
    assert set(got) == {("GET", "https://kms.us-east-1.amazonaws.com/ping")} and len(sg.pings) == 80 and max(sg.pings) < 500
    fx.sum_up()
    assert "kms_ping_ms" not in fx.s              # 署名の部品が無い（試し打ち）
    sg.pings = [12] * 9 + [60]
    fx.ch.signer = sg
    fx.sum_up()
    assert fx.s["kms_ping_ms"] == {"p50": 12, "p90": 12, "n": 10}


# ---- 急落の日の記録 ----
def test_people_who_broke_without_being_looked_at_are_counted(fx, monkeypatch):
    rows, now = [], time.time()
    monkeypatch.setattr(bot, "log_event", rows.append)
    fx.born = now - 3600
    fx.looked.extend([(now - 3, {USER}, set(), 100, {LINK}), (now - 2, set(), set(), 100, {LINK})])
    fx.ch.fell, fx.ch.uad = {USER: now, USER2: now, USER3: now - 100, "小さい": now}, {USER: 900.0, USER2: 800.0, USER3: 70.0, "小さい": 3.0}
    fx.tally()
    fx.tally()                                   # 同じ人は 1 回だけ
    assert fx.s["fell"] == {"looked": 1, "no_plan": 0, "not_looked": 1, "no_update": 1}
    assert [(r["event"], r["user"], r["why"]) for r in rows] == [("follow_out", USER2, "not_looked"), ("follow_out", USER3, "no_update")] and rows[0]["debt_usd"] == 800.0
    monkeypatch.setitem(follow.LOG_DAY, "follow_out", 2)
    fx.told = {}
    fx.tally()
    assert len(rows) == 2 and fx.s["log_cut"] == 2 and fx.s["fell"]["not_looked"] == 2      # 行は書かないが、数は数える


def liq_log(u, block, usd=1000, coll=LINK, who="0x" + "77" * 20, tx="0xt"):
    """本物と同じ形の LiquidationCall の記録（借入は USDC）。"""
    top = lambda a: "0x" + a[2:].rjust(64, "0")  # noqa: E731
    return {"topics": [bot.T_LIQCALL, top(coll), top(USDC), top(u)], "data": "0x" + (w(usd * 10 ** 6) + w(5) + w(int(who, 16)) + w(0)).hex(),
            "blockNumber": hex(block), "transactionIndex": "0x9", "transactionHash": tx}


def test_liquidations_taken_by_others_are_split_by_what_we_saw(fx, monkeypatch):
    """更新のすぐ後ろで取られた人は、ブロックの終わりには割れていない：清算の記録から数える。"""
    rows, asked, u4, u5, u6 = [], [], "0x" + "14" * 20, "0x" + "15" * 20, "0x" + "16" * 20
    logs = [liq_log(USER, 1010, 2000), liq_log(USER2, 1010), liq_log(USER3, 1010), liq_log(u4, 1010), liq_log(u5, 1010), liq_log(USER, 1010, coll=WETH),
            liq_log(USER, 1020), liq_log(u6, 1010), liq_log(USER, 1010, who=fx.ch.contract), liq_log(USER, 1010, 30)]
    monkeypatch.setattr(bot, "log_event", rows.append)
    monkeypatch.setattr(bot, "get_logs", lambda n, pool, topic, lo, hi: asked.append((pool, topic, lo, hi)) or logs)
    fx.ch.watch, fx.told, fx.ch.head_no = [USER, USER2, USER3, u5], {u5: time.time()}, 1002
    fx.taken()                                   # 起動した時は、どこから数えるかだけを決める
    assert asked == [] and fx.taken_at[1] == 1000 and fx.s["taken"] == {}
    fx.looked.extend([(0, {USER}, {USER2}, 1008, {LINK}), (0, set(), set(), 1009, {LINK})])
    fx.ch.head_no = 1032
    fx.taken()
    assert asked == []                           # 1 分に 1 回
    fx.taken_at[0] = 0
    fx.taken()
    assert asked == [(fx.ch.c["pool"], bot.T_LIQCALL, 1001, 1030)]
    assert fx.s["taken"] == {"looked": [1, 2000.0], "no_plan": [1, 1000.0], "not_looked": [1, 1000.0], "not_watched": [2, 2000.0], "broken": [1, 1000.0],
                             "no_update": [2, 2000.0], "mine": [1, 1000.0]}      # 担保 WETH と 1020 は、その人の値段を動かす更新が見えていない。30 ドルは数えない
    assert len(rows) == 9 and {k: rows[0][k] for k in ("event", "block", "index", "user", "why", "updates", "debt_usd", "tx")} == {
        "event": "follow_taken", "block": 1010, "index": 9, "user": USER, "why": "looked", "updates": 2, "debt_usd": 2000.0, "tx": "0xt"}


def test_taken_goes_on_from_where_it_failed(fx, monkeypatch):
    fx.taken_at, fx.ch.head_no, errors = [0, 1000], 1032, fx.s["errors"]
    monkeypatch.setattr(bot, "get_logs", lambda *a: 1 / 0)
    fx.taken()
    assert fx.taken_at[1] == 1000 and fx.s["errors"] == errors + 1      # 読めなかった：次の回に、同じ所から
    asked = []
    monkeypatch.setattr(bot, "get_logs", lambda n, pool, topic, lo, hi: asked.append((lo, hi)) or [])
    fx.taken_at[0], fx.ch.head_no = 0, 9002
    fx.taken()
    assert asked == [(8800, 9000)] and fx.taken_at[1] == 9000           # 長く止まっていても、1 回に読むのは 200 ブロックまで


def test_people_without_a_plan_are_remembered(fx, monkeypatch):
    Net(monkeypatch, {USER: 0.9990})
    fx.ch.watch, fx.ch.hf, fx.ch._held = [USER, USER2], {USER: 1.0005, USER2: 1.0004}, {USER: owes(), USER2: owes()}
    go(fx)
    t, seen, bare, head, moved = fx.looked[-1]
    assert (seen, bare, head, moved) == ({USER}, {USER2}, 100, {LINK})


def test_log_rows_per_day(fx, monkeypatch):
    rows = []
    monkeypatch.setattr(bot, "log_event", rows.append)
    monkeypatch.setattr(follow.time, "sleep", lambda s: None)
    monkeypatch.setitem(follow.LOG_DAY, "follow", 2)
    monkeypatch.setattr(fx, "check", lambda ev, sent: None)
    for i in range(4):
        fx._check_safe({"i": i}, None)
    fx._check_safe({"i": "出した"}, ("0xh", 0, 0.01, {}))
    assert [r["i"] for r in rows] == [0, 1, "出した"] and fx.s["log_cut"] == 2      # 出した分は、上限に関係なく書く
    fx.log_day[0] = "昨日"
    fx._check_safe({"i": 9}, None)
    assert rows[-1]["i"] == 9


@pytest.mark.parametrize("kw,fee_gas,ok", [({"direct": True}, 900_000, True), ({"follows": USER2}, 900_000, True), ({}, 921_000, True), ({"direct": True}, 900_000, False)])
def test_result_of_a_direct_send(fx, monkeypatch, kw, fee_gas, ok):
    """結果：自分あての 1 本目を付けていない分の費用・更新の後ろの何本目か・成功と取り消しの本数。"""
    r = {"status": "0x1" if ok else "0x0", "gasUsed": hex(900_000), "effectiveGasPrice": hex(P), "transactionIndex": "0x6", "blockNumber": "0x65", "logs": []}
    monkeypatch.setattr(bot, "rpc", lambda *a, **k: r)
    monkeypatch.setattr(bot, "received", lambda rec, token, who: 9 * 10 ** 6)
    monkeypatch.setattr(bot, "gas_added", lambda rec, c: 0)
    ev = {"t": 1.0, "debt": USDC, "debt_price": 10 ** 8, "debt_dec": 6, "profit_usd": 10.0, "oracle_block": 101, "oracle_index": 4, **kw}
    fx.settle(ev, ("0xh", 1.05, 0.03))
    fee = fee_gas * P / 1e18 * fx.native
    [row] = fx.ch.ledger.rows
    assert ev["fee_usd"] == pytest.approx(fee) and ev["behind"] == 2 and ev["blocks_late"] == 0 and ev["sent_ms"] == 50
    assert (row["landed"], row["reverted"]) == (int(ok), int(not ok)) and row["profit_usd"] == pytest.approx(9 - fee if ok else 0) and row["loss_usd"] == pytest.approx(0 if ok else fee)
    r["blockNumber"] = "0x67"
    late = {k: v for k, v in ev.items() if k not in ("behind", "blocks_late")}
    fx.settle(late, ("0xh", 1.05, 0.03))
    assert late["blocks_late"] == 2 and "behind" not in late


# ---- 帳簿 ----
def test_book_counts_wins_and_reverts_and_reads_old_files(tmp_path):
    """12-31：成功・取り消しの本数。昔の日の行（数が無い）も読め、損益の見張り（tools/pnl_watch.py）の合計も変わらない。"""
    p, day = tmp_path / "ledger.json", time.strftime("%Y-%m-%d", time.gmtime())
    p.write_text(json.dumps({"2026-12-05": {"loss_usd": 0.5, "profit_usd": 3.0, "sent": 4}, day: {"loss_usd": 0.1, "profit_usd": 0.0, "sent": 1}}))
    led = bot.Ledger(p)
    led.add(loss_usd=0.2, reverted=1)
    led.add(profit_usd=2.0, landed=1)
    led.add(loss_usd=0.01)
    d = json.loads(p.read_text())
    assert d["2026-12-05"] == {"loss_usd": 0.5, "profit_usd": 3.0, "sent": 4}
    assert d[day] == {"loss_usd": pytest.approx(0.31), "profit_usd": 2.0, "sent": 4, "landed": 1, "reverted": 1}
    pnl = load("pnl_watch", ROOT / "tools" / "pnl_watch.py")
    t = pnl.totals(d)
    assert (t["landed"], t["reverted"], t["sent"]) == (1, 1, 8) and t["loss_usd"] == pytest.approx(0.81) and t["profit_usd"] == 5.0


# ---- 起動 ----
def test_nothing_of_the_thread_is_overwritten(fx, monkeypatch):
    """Follow は Thread の子：start や name などを同じ名前で上書きすると、起動しなくなる。"""
    own = {k for k in vars(follow.Follow) if not k.startswith("__")} | set(vars(fx)) - set(vars(threading.Thread()))
    assert own & {k for k in dir(threading.Thread) if not k.startswith("__")} == {"run"}
    ran = []
    monkeypatch.setattr(fx, "run", lambda: ran.append(1))
    fx.start()
    assert until(lambda: ran == [1])


def test_run_asks_for_updates_and_hands_them_over(fx, monkeypatch):
    got, asked = [], []
    monkeypatch.setattr(fx, "prep_loop", lambda: None)
    monkeypatch.setattr(fx, "on_update", lambda item: got.append(item["n"]))

    def rpc(chain, m, p, timeout=8, bulk=False, fan=0):
        asked.append(p)
        if len(asked) > 3:
            raise SystemExit
        return {"seq": len(asked), "now": 100.0, "txs": [{"n": len(asked), "t": 99.0}, {"n": "古い", "t": 90.0}]}
    monkeypatch.setattr(bot, "rpc", rpc)
    with pytest.raises(SystemExit):
        fx.run()
    assert asked[0] == [0, 0] and [p[0] for p in asked[1:]] == [1, 2, 3] and until(lambda: sorted(got) == [2, 3])      # 起動したときに溜まっていた物・3 秒より古い物は見ない


def test_deque_is_enough_for_a_crash_day(fx):
    assert isinstance(fx.looked, deque) and fx.looked.maxlen >= 40 and fx.recent.maxlen >= 8


# ---- 更新の次の組の先頭に、高い値段で並ぶ（JUMP） ----
G = 10 ** 9


@pytest.fixture
def jx(fx, monkeypatch):
    """本番に近い上限（3,000 gwei・1 回 5 ドル・1 日 20 ドル）。"""
    fx.ch.limits = {"x_per_tx_usd": 5, "n_daily_loss_usd": 20, "max_gas_gwei": {"polygon": 3000}}
    monkeypatch.setattr(follow, "JUMP_SEC", 0.06)
    monkeypatch.setattr(follow, "NEXT_SEC", 0.05)
    monkeypatch.setattr(follow, "NEXT_MAX", 1.0)
    return fx


def test_refused_for_another_reason_gives_up(fx, monkeypatch):
    """番号でない断り：全部の口が断ったのに届いていた時に 2 本目を出さないよう、この人は諦めて、押さえた物を全部返す。"""
    net = Net(monkeypatch, {USER: 0.9995})

    def send(t):
        raise RuntimeError("insufficient funds")
    net.on["send"] = send
    go(fx)
    assert fx.fast["refused"] == 1 and net.out == [] and clean(fx)


def test_a_big_one_waits_and_jumps_to_the_next_group(jx, monkeypatch):
    """見込み 15 ドル：1,000 gwei の 1 本だけを、更新が見えてから JUMP_SEC 後に出す。試算・署名・送信は同じ取引。"""
    net, at = Net(monkeypatch, {USER: 0.9995}), []
    net.on["send"] = lambda t: at.append(time.time())
    t0 = time.time()
    ev = go(jx, t=t0)
    [t] = net.out
    assert (t["nonce"], t["maxFeePerGas"], t["maxPriorityFeePerGas"]) == (7, 1000 * G, 1000 * G) and ev["jump"] == 1000 and ev["gas_gwei"] == P / 1e9
    assert 0.06 <= at[0] - t0 < 0.5 and net.kinds("light")[0][1][1]["data"] == t["data"]
    assert jx.jumped[USER][:2] == (ev["oracle_tx"], 7) and jx.ch.ledger.held == pytest.approx(ev["gas_cost_usd"])


@pytest.mark.parametrize("usd,balance,cap,price,want", [
    (15.0, 17, 3000, P, 1000), (9.0, 17, 3000, P, None), (15.0, 1.0, 3000, P, 700), (15.0, 0.5, 3000, P, None), (15.0, 17, 850, P, 700),
    (15.0, 17, 3000, 900 * G, 1000), (15.0, 17, 3000, 1200 * G, None), (11.0, 17, 3000, P, 1000)])
def test_which_price(jx, monkeypatch, usd, balance, cap, price, want):
    """残高・単価の上限・更新の値段・見込みで、値段が決まる。払えなければ、前と同じ（更新と同じ値段で、待たない）。"""
    net = Net(monkeypatch, {USER: 0.9995})
    jx.plans, jx.balance = {USER: (time.time(), [plan(usd)])}, int(balance * 10 ** 18)
    jx.ch.limits["max_gas_gwei"]["polygon"] = cap
    ev = go(jx, tx=update(int(PX[LINK] * 0.999), price=price))
    if want is None:
        assert "jump" not in ev and (not net.out or net.out[0]["maxFeePerGas"] == price)
    else:
        assert ev["jump"] == want and [t["maxFeePerGas"] for t in net.out] == [want * G]


def test_cost_share_and_off_switch(jx, monkeypatch):
    p = plan(10.0)
    assert jx.bid(follow.Fee(P), 10.0, p, 1_270_000) == (1000 * G, True)
    assert jx.bid(follow.Fee(P), 10.0, p, 11_000_000) == (700 * G, True)              # 費用は見込みの 5% まで（1,000 gwei なら 0.6 ドル）
    monkeypatch.setattr(follow, "JUMP", False)
    assert jx.bid(follow.Fee(P), 1e6, p, 1_270_000) == (P, False)


def test_kill_switch_while_waiting(jx, monkeypatch):
    """組が閉じるまで待つ間に停止スイッチが入った：出さずに、全部返す。"""
    net = Net(monkeypatch, {USER: 0.9995})
    monkeypatch.setattr(follow, "JUMP_SEC", 0.3)
    threading.Timer(0.15, lambda: bot.KILL.write_text("")).start()
    ev = go(jx)
    assert net.out == [] and ev["skip"] == "kill_switch" and clean(jx)


def nxt(jx, sec=0.1):
    """次のブロックが見えた。"""
    def f():
        jx.ch.head_at, jx.ch.head_no = time.time(), 101
    threading.Timer(sec, f).start()


def test_still_waiting_at_the_next_block_goes_out_once_more(jx, monkeypatch):
    """次のブロックが見えても、更新がまだ入っていない：もう 1 本だけ（次の番号・同じ値段・ブロックが見えてから NEXT_SEC 後）。3 本目は出さない。"""
    net, at = Net(monkeypatch, {USER: 0.9995}), []
    net.on["send"] = lambda t: at.append(time.time())
    net.on["light"] = lambda calls: jx.ch.head_no + 1
    nxt(jx)
    jx._one({"t": time.time(), "tx": update(int(PX[LINK] * 0.999))})
    assert [(t["nonce"], t["maxFeePerGas"]) for t in net.out] == [(7, 1000 * G), (8, 1000 * G)] and at[1] - jx.ch.head_at >= 0.05
    assert [e.get("again") for e in jx.evs] == [None, True] and jx.s["updates"] == 1 and jx.ch.ledger.held > 0


def test_already_in_the_block_frees_the_watcher(jx, monkeypatch):
    """次のブロックで更新が入っていた（試算の先頭が失敗する）：2 本目は出さない。1 本目もブロックに入っていれば、見張りの側の印を外す。"""
    net = Net(monkeypatch, {USER: 0.9995})
    gone, real = [], net.rpc
    monkeypatch.setattr(bot, "rpc", lambda c, m, p, *a, **k: (lambda r: [{**r[0], "calls": [{**x, "status": "0x0"} for x in r[0]["calls"]]}] if m == "eth_simulateV1" and jx.ch.head_no > 100 and not gone.append(1) else r)(real(c, m, p, *a, **k)))

    def f():
        jx.box.done, jx.ch.head_at, jx.ch.head_no = 7, time.time(), 101
    threading.Timer(0.1, f).start()
    jx._one({"t": time.time(), "tx": update(int(PX[LINK] * 0.999))})
    assert len(net.out) == 1 and gone and USER not in jx.ch.lost
    jx.ch.lost[USER] = mark = (0, time.time() + 3)      # 見張りの側が付け直した印には触らない
    jx.jumped[USER] = ("0xother", 7, (0, 1.0))
    jx.once_more({"t": time.time(), "tx": {"hash": "0xother"}, "head": 0} | {"tx": {**update(1), "hash": "0xother"}})
    assert jx.ch.lost[USER] is mark


def test_the_second_shot_does_not_trust_the_block_before(jx, monkeypatch):
    """次のブロックが見えた直後の試算が、早い道も大きい試算も 1 つ前のブロックの状態で答えた時は、2 組目を出さない（01-01 の審査。前は 1000 gwei で自分あて＋清算の 2 本が出た）。"""
    net = Net(monkeypatch, {USER: 0.9995}, no=101)
    nxt(jx, 0.1)
    jx._one({"t": time.time(), "tx": update(int(PX[LINK] * 0.999))})
    assert [t["nonce"] for t in net.out] == [7] and jx.s["again_old"] == 1


def test_a_failed_second_shot_keeps_the_marks_of_the_first(jx, monkeypatch):
    """2 回目が断られても、まだ飛んでいる 1 本目の印（同じ人に 10 秒は出さない）は残る。別の更新で、同じ人に出さない。"""
    net = Net(monkeypatch, {USER: 0.9995})
    net.on["light"] = lambda calls: jx.ch.head_no + 1

    def send(t):
        if t["nonce"] > 7:
            raise RuntimeError("insufficient funds")
    net.on["send"] = send
    nxt(jx)
    jx._one({"t": time.time(), "tx": update(int(PX[LINK] * 0.999))})
    assert [t["nonce"] for t in net.out] == [7] and USER in jx.done and USER in jx.ch.lost and len(jx.spent) == 1
    net.on.pop("send")
    jx.ch._px = (time.time(), dict(PX))
    go(jx, tx=update(int(PX[LINK] * 0.998), n=2))
    assert [t["nonce"] for t in net.out] == [7]


def test_never_a_third_shot_after_an_error(jx, monkeypatch):
    net = Net(monkeypatch, {USER: 0.9995})
    net.on["light"] = net.on["big"] = lambda calls: jx.ch.head_no + 1
    n, real = [0], jx.quick

    def quick(*a, **k):
        out = real(*a, **k)
        n[0] += 1
        if n[0] == 2:
            raise ValueError("after the second send")
        return out
    jx.quick = quick
    nxt(jx)
    jx._one({"t": time.time(), "tx": update(int(PX[LINK] * 0.999))})
    assert len([t for t in net.out if t["to"] != bot.OWNER]) == 2


def test_shots_that_are_still_waiting_count_as_spent(jx, monkeypatch):
    """残高 6.37 POL。別々の人が、別々の更新で 0.05 秒の間に 4 人割れる。待っている分も数えて、使ってよい合計は残高の半分まで。"""
    net = Net(monkeypatch, {}, profit=40 * 10 ** 6)
    shared_keep(jx)
    jx.balance = int(6.37 * 10 ** 18)
    us = ["0x" + f"{i:02x}" * 20 for i in (0x31, 0x32, 0x33, 0x34)]
    net.hf = {u: 0.9995 for u in us}
    jx.ch.watch, jx.ch.hf, jx.ch._held = list(us), {u: 1.0005 for u in us}, {u: owes() for u in us}
    jx.plans = {u: (time.time(), [plan(40.0)]) for u in us}
    fit, tl = jx.fit, threading.local()
    jx.fit = lambda near, after, plans, again=(): [u for u in fit(near, after, plans, again) if u == tl.u]

    def one(i):
        tl.u = us[i]
        go(jx, tx=update(int(PX[LINK] * 0.999), n=20 + i))
    ts = [threading.Thread(target=one, args=(i,)) for i in range(4)]
    for t in ts:
        t.start()
        time.sleep(0.012)
    [t.join() for t in ts]
    assert net.out and sum(w for _, w in jx.spent) <= 0.5 * jx.balance


def test_small_ones_do_not_pay_the_high_price(jx, monkeypatch):
    """値段は、いちばん大きい人で決まる。大きい人が割れず、0.095 ドルの人だけが割れた時に、費用 0.07 ドルの値段では出さない。その人の利益で決め直した値段（更新と同じ）で出す。"""
    net = Net(monkeypatch, {USER: 1.0005, USER2: 0.9995}, profit={USER: 0, USER2: 95_000})
    jx.ch.watch = [USER, USER2]
    jx.ch.hf[USER2], jx.ch._held[USER2] = 1.0005, owes()
    jx.plans = {USER: (time.time(), [plan(40.0)]), USER2: (time.time(), [plan(0.1)])}
    ev = go(jx)
    assert [t["maxFeePerGas"] for t in net.out] == [P, P + 1] and "jump" not in ev and ev["user"] == USER2


def test_the_price_comes_down_when_the_profit_is_smaller_than_expected(jx, monkeypatch):
    """見込み 40 ドルで 1,000 gwei に決めたが、試算は 28 ドル。30 ドル未満の人は 1,000 万ガス分を残す決まりなので、残高 6.4 POL では、その値段ではだれも出せない → 28 ドルで決め直した値段で、2 人とも出す（01-01 の審査。前は 0 本）。"""
    net = Net(monkeypatch, {USER: 0.9995, USER2: 0.9995}, profit={USER: 28 * 10 ** 6, USER2: 15 * 10 ** 6})
    shared_keep(jx)
    jx.balance = int(6.4 * 10 ** 18)
    jx.ch.watch = [USER, USER2]
    jx.ch.hf[USER2], jx.ch._held[USER2] = 1.0005, owes()
    jx.plans = {USER: (time.time(), [plan(40.0)]), USER2: (time.time(), [plan(20.0)])}
    ev = go(jx)
    liq = [t for t in net.out if t["to"] != bot.OWNER]
    assert 325 < ev["jump"] < 1000 and jx.fast["lower"] == 1 and len(liq) == 2 and {t["maxFeePerGas"] for t in liq} <= {ev["jump"] * G, ev["jump"] * G + 1}
    assert (net.out[-1]["gas"] + 21000) * net.out[-1]["maxFeePerGas"] < 6.4 * 10 ** 18


def test_the_price_of_people_we_did_not_guess_is_theirs(jx, monkeypatch):
    """見込み 40 ドルの人は割れず、予想できなかった人（28 ドル）だけが割れた：40 ドルの人の値段でなく、28 ドルの人の利益で決めた値段で出す。"""
    net = Net(monkeypatch, {USER: 1.0005, USER2: 0.9995}, profit={USER: 0, USER2: 28 * 10 ** 6})
    shared_keep(jx)
    jx.balance = int(6.4 * 10 ** 18)
    jx.ch.watch, jx.ch.hf[USER2] = [USER, USER2], 1.0006      # 量が読めていないので、予想できない
    jx.plans = {USER: (time.time(), [plan(40.0)]), USER2: (time.time(), [plan(28.0)])}
    ev = go(jx)
    assert ev["path"] == "old" and ev["user"] == USER2 and 325 < ev["jump"] < 1000 and net.out[-1]["maxFeePerGas"] == ev["jump"] * G + 1


def several(jx, monkeypatch, rows, balance):
    """rows：[(借り手, 見込みのドル, 試算のドル)]。全員が割れる更新。残す決まりは本物。"""
    shared_keep(jx)
    jx.balance = int(balance * 10 ** 18)
    jx.ch.watch = [u for u, *_ in rows]
    for u, est, _ in rows:
        jx.ch.hf[u], jx.ch._held[u], jx.plans[u] = 1.0005, owes(), (time.time(), [plan(est)])
    return Net(monkeypatch, {u: 0.9995 for u, *_ in rows}, profit={u: int(got * 10 ** 6) for u, _, got in rows})


def test_a_small_one_does_not_pull_the_big_one_down(jx, monkeypatch):
    """早い道は、見込み 35・試算 5 ドルの人だけ。150 ドルの人は予想できず、大きい試算で見つかる：先に 5 ドルの人を安い値段で出さず、150 ドルの人の値段で、150 ドルの人から出す（01-01 の審査）。"""
    net = several(jx, monkeypatch, [(USER, 35, 5), (USER2, 150, 150)], 6.4)
    jx.ch._held.pop(USER2)
    ev = go(jx)
    liq = [t for t in net.out if t["to"] != bot.OWNER]
    assert ev["user"] == USER2 and read(liq[0])[0] == USER2 and liq[0]["maxFeePerGas"] == 1000 * G + 1


def test_someone_who_was_refused_is_not_tried_again_at_a_lower_price(jx, monkeypatch):
    """1 人目が番号と関係ない理由で断られ、2 人目は残高の決まりで出せない：値段を決め直しても、断られた人はもう出さない。"""
    net, tries = several(jx, monkeypatch, [(USER, 12, 5), (USER2, 3.5, 1.0)], 17.0), []

    def send(t):
        tries.append(t)
        if len(tries) == 1:
            raise RuntimeError("insufficient funds")
    net.on["send"] = send
    go(jx)
    assert read(tries[0])[0] == USER and USER not in [read(t)[0] for t in tries[1:] if t["to"] != bot.OWNER]


def test_the_price_is_not_decided_by_someone_already_sent(jx, monkeypatch):
    """100 ドルの人は 3 秒前に出した（まだブロックに入っていない）。軽い試算が時間切れ：100 ドルの人の利益で 1,000 gwei に決めると、15 ドルの人が残高の決まりで出せない。"""
    net = several(jx, monkeypatch, [(USER, 100, 100), (USER2, 15, 15)], 6.4)
    jx.done[USER] = time.time() - 3

    def light(calls):
        raise RuntimeError("timeout")
    net.on["light"] = light
    ev = go(jx)
    assert ev["user"] == USER2 and 325 < ev["jump"] < 1000 and net.out[-1]["maxFeePerGas"] == ev["jump"] * G + 1


def test_a_price_that_still_works_is_kept(jx, monkeypatch):
    """見込み 12・試算 8 ドル、残高 17 POL：10 ドル未満でも、もう決めた 1,000 gwei で守りを通るなら、更新と同じ値段まで下げない。"""
    net = several(jx, monkeypatch, [(USER, 12, 8)], 17.0)

    def light(calls):
        raise RuntimeError("timeout")
    net.on["light"] = light
    ev = go(jx)
    assert ev["path"] == "old" and ev["jump"] == 1000 and net.out[-1]["maxFeePerGas"] == 1000 * G + 1


def test_the_second_look_asks_again_when_the_answer_is_old(jx, monkeypatch):
    """次のブロックが見えた直後の答えが 1 つ前のブロックの状態だった：1 回だけ聞き直し、新しい状態でもまだ入っていなければ 2 本目を出す。"""
    net, n = Net(monkeypatch, {USER: 0.9995}, no=101), [0]

    def big(calls):
        n[0] += jx.ch.head_no == 101
        return 102 if n[0] == 2 else 101
    net.on["big"] = big
    nxt(jx)
    jx._one({"t": time.time(), "tx": update(int(PX[LINK] * 0.999))})
    assert [t["nonce"] for t in net.out] == [7, 8, 9] and jx.s["again_old"] == 1 and jx.s["again_new"] == 1 and n[0] == 2


def test_a_win_of_another_one_while_waiting_does_not_hide_this_shot(jx, monkeypatch):
    """組が閉じるのを待っている間に、ほかの人の勝ちで「使った分」が全部消えた：この 1 本は、出した後も数える。"""
    net = Net(monkeypatch, {USER: 0.9995})
    net.on["send"] = lambda t: jx.spent.clear()
    go(jx)
    assert len(net.out) == 1 and len(jx.spent) == 1 and jx.spent[0] is jx.paid["0xh7"]


def test_a_number_refused_after_it_was_counted_is_filled(monkeypatch):
    """7・8 を出したことにした後で、どちらも断られた（返事なし → 出し直しで断り）。次の人たちは 7・8・9 で出る（前は 8 を飛ばして 7・9・10。8 が空いたままで、後ろが全部止まる）。"""
    box, no = bot.Outbox(), "insufficient funds for gas * price + value"
    with box.lock:
        for n in (7, 8):
            assert box.claim(7) == n
            box.settle(n, True, raw="r%d" % n)
        for n in (7, 8):
            box.refused(n, no, "r%d" % n)
        got = []
        for _ in range(3):
            got.append(box.claim(7))
            box.settle(got[-1], True, raw="s%d" % got[-1])
    assert got == [7, 8, 9]


def test_no_next_block_no_second_one(jx, monkeypatch):
    net = Net(monkeypatch, {USER: 0.9995})
    monkeypatch.setattr(follow, "NEXT_MAX", 0.1)
    jx._one({"t": time.time(), "tx": update(int(PX[LINK] * 0.999))})
    assert len(net.out) == 1


def test_someone_we_could_not_guess_gets_the_price_after_the_simulation(jx, monkeypatch):
    """予想できない人（量が読めていない）：今までの道で、試算の利益から値段を決める。自分あての 1 本目も同じ値段。"""
    net = Net(monkeypatch, {USER: 0.9995})
    jx.ch._held = {}
    jx.near = [(1.0005, USER)]
    ev = go(jx)
    assert ev["path"] == "old" and ev["jump"] == 1000 and [t["maxFeePerGas"] for t in net.out] == [1000 * G, 1000 * G + 1]


def test_answer_without_a_block_number_is_left_to_the_old_way(fx, monkeypatch):
    net = Net(monkeypatch, {USER: 0.9995})
    net.on["light"] = lambda calls: 0
    ev = go(fx)
    assert fx.fast["old_state"] == 1 and ev["path"] == "old"


def test_enough_to_break_but_less_than_expected_is_tried_again(fx, monkeypatch):
    """割れたが、見込みの 1 割に届かない：同じ案を、今までの道で試し直す。"""
    net = Net(monkeypatch, {USER: 0.9995}, profit=10 ** 6)
    real = net.rpc
    low = "0xc7cdcdad"

    def rpc(c, m, p, *a, **k):
        r = real(c, m, p, *a, **k)
        if m == "eth_simulateV1":
            for x in r[0]["calls"]:
                if x["returnData"] == "0x930bb771":
                    x["returnData"] = low
        return r
    monkeypatch.setattr(bot, "rpc", rpc)
    ev = go(fx)
    assert ev["path"] == "old" and ev["profit_usd"] == 1 and net.out and USER not in fx.missed


def test_emode_user_with_other_collateral(fx):
    """eMode の人が、組の外の担保も持つ：線を同じとみなした時と、表で見た時の、低い方を使う。"""
    now = time.time()
    rows = [(USDC, 700 * 10 ** 6, 6, 0), (LINK, int(500 * 1e8 * 10 ** DEC[LINK] / PX[LINK]), DEC[LINK], 1), (WETH, int(500 * 1e8 * 10 ** DEC[WETH] / PX[WETH]), DEC[WETH], 1)]
    fx.ch._held[USER] = (now, rows)
    for a in (LINK, WETH):
        g = fx.guess(USER, 1.3, {a: PX[a] * 0.99})      # 表の線（75%・80%）では 1.107。1.3 は表と合わない
        w = {LINK: 7500, WETH: 8000}
        assert g == pytest.approx(1.3 * min(0.995, 1 - 0.01 * w[a] / (w[LINK] + w[WETH])), abs=1e-6)


def test_numbers_are_never_given_twice():
    """2 つ押さえて両方返す：後ろに何も残っていなければ、空きには数えない（次の番号としてだけ配る）。"""
    b = bot.Outbox()
    n = [b.claim(7), b.claim(7)]
    for x in n:
        b.settle(x, False, "")
    got = [b.claim(7), b.claim(7), b.claim(7)]
    assert n == [7, 8] and got == [7, 8, 9] and b.holes == []


def test_results_are_counted_by_kind(fx, monkeypatch):
    monkeypatch.setattr(bot, "rpc", lambda c, m, p, *a, **k: {"gasUsed": hex(456_000), "effectiveGasPrice": hex(1000 * G), "status": "0x0", "transactionIndex": "0x1", "blockNumber": "0x1"})
    ev = {"t": time.time(), "jump": 1000, "stack": 1, "direct": True, "debt": USDC, "debt_price": 10 ** 8, "debt_dec": 6, "profit_usd": 1.0}
    fx.settle(ev, ("0xh", time.time(), 0.1))
    k = fx.s["by_kind"]
    assert k["jump"] == k["stack"] == {"landed": 0, "reverted": 1, "fee_usd": pytest.approx(0.456 * 0.054), "got_usd": 0.0} and "again" not in k


def test_the_price_is_decided_by_someone_we_really_try(jx, monkeypatch):
    """割れない見込みの大きい人（予想 1.0015）がいても、割れる小さい人（9 ドル）は高い値段で出さない。"""
    net = Net(monkeypatch, {USER: 0.9995})
    jx.ch.hf[USER2], jx.ch._held[USER2] = 1.0025, owes()
    jx.plans = {USER: (time.time(), [plan(9.0)]), USER2: (time.time(), [plan(500.0)])}
    ev = go(jx)
    assert "jump" not in ev and ev["user"] == USER and net.out[0]["maxFeePerGas"] == P


def test_tip_decides_whether_the_update_is_already_higher(jx):
    """チップ 100・上限 5,000 gwei の更新：並ぶ所はチップで決まるので、1,000 gwei なら次の組の先頭に並べる。"""
    p = plan(15.0)
    assert jx.bid(follow.Fee(5000 * G, 100 * G), 15.0, p, 1_270_000) == (1000 * G, True)
    assert jx.bid(follow.Fee(5000 * G, 1500 * G), 15.0, p, 1_270_000) == (5000 * G, False)


def shared_keep(jx):
    """残高を残す決まりは、本物（bot.py の Chain.keep）を使う。"""
    me = SimpleNamespace(n="polygon", fills=True)
    jx.ch.keep = lambda usd, price, native, big=0: bot.Chain.keep(me, usd, price, native, big)


@pytest.mark.parametrize("usd,balance,want", [(40.0, 6.37, 1000), (20.0, 6.37, 500), (12.0, 5.0, "同じ"), (12.0, 3.0, None), (20.0, 55, 1000), (40.0, 2.5, 850), (40.0, 1.0, None)])
def test_low_balance_still_lets_a_big_one_through(jx, monkeypatch, usd, balance, want):
    """残高 6.37 POL：大きい人（30 ドル以上）は、もう 1 回分のガスを残して 1,000 gwei で出せる。小口は、前と同じく次の大きい人の分（1,000 万ガス）を残せる値段まで下げる（更新と同じ値段でも残せなければ、出さない）。"""
    net = Net(monkeypatch, {USER: 0.9995}, profit=int(usd * 1e6))
    shared_keep(jx)
    jx.plans, jx.balance = {USER: (time.time(), [plan(usd)])}, int(balance * 10 ** 18)
    ev = go(jx)
    price = {"同じ": [P], None: []}.get(want, [want * G if isinstance(want, int) else 0])
    assert [t["maxFeePerGas"] for t in net.out] == price and (ev or {}).get("jump") == (want if isinstance(want, int) else None)


def test_two_tries_then_rest_until_the_result_is_known(jx, monkeypatch):
    """大きい人の 2 回目（同じ更新）までは出せる。3 回目は、600 秒に残高の半分までの決まりで止まる。取り消しと分かれば、実際に払った額だけを数える。"""
    Net(monkeypatch, {USER: 0.9995}, profit=40 * 10 ** 6)
    shared_keep(jx)
    jx.balance, p, gas = int(6.37 * 10 ** 18), plan(40.0), 1_270_000
    jx.spent.append([time.time(), int(1.29 * 10 ** 18)])
    b, ok = jx.bid(follow.Fee(P), 40.0, p, gas)
    assert (b, ok) == (1000 * G, True) and jx.why_not({**p, "profit_usd": 40.0}, gas, 0.07, b) is None and jx.why_not({**p, "profit_usd": 40.0}, gas, 0.03, follow.Fee(P)) == "losing"
    jx.spent.append([time.time(), int(1.29 * 10 ** 18)])
    assert jx.bid(follow.Fee(P), 40.0, p, gas) == (P, False) and jx.why_not({**p, "profit_usd": 40.0}, gas, 0.07, b) == "losing"
    for i, r in enumerate(jx.spent):
        jx.paid[f"0xh{i}"] = r
        monkeypatch.setattr(bot, "rpc", lambda c, m, q, *a, **k: {"gasUsed": hex(300_000), "effectiveGasPrice": hex(1000 * G), "status": "0x0", "transactionIndex": "0x1", "blockNumber": "0x1"})
        jx.settle({"t": time.time(), "direct": True, "debt": USDC, "debt_price": 10 ** 8, "debt_dec": 6, "profit_usd": 40.0}, (f"0xh{i}", time.time(), 0.07))
    assert [r[1] for r in jx.spent] == [3 * 10 ** 17] * 2 and jx.paid == {} and jx.bid(follow.Fee(P), 40.0, p, gas) == (1000 * G, True)


def test_reverted_result_without_a_receipt_keeps_the_worst(jx, monkeypatch):
    jx.spent.append([time.time(), 10 ** 18])
    jx.paid["0xh"] = jx.spent[0]
    monkeypatch.setattr(bot, "rpc", lambda *a, **k: None)
    jx.settle({"t": time.time(), "direct": True}, ("0xh", time.time(), 0.07))
    assert jx.spent[0][1] == 10 ** 18 and jx.paid == {}
