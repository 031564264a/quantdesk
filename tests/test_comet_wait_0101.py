"""live/comet_wait.py（Base の割引買いを、公式の「条件つきの送信」で前もって待たせる。2027-01-01 オーナー許可：1 回 最大 5 ドル・この形の負けが 1 日 3 ドルに届いたら止める）。

前半：にせのチェーンで、確かめる → 出す → 見る → 精算、の 1 本ずつ。どの守りが欠けても、署名まで行かないこと。
後半：つなぎ（送る係の execute・中継・runner・入れ直しの一覧・画面）。"""
import json
import re
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

import pytest
import requests
import rlp

import test_arb_fast_path_1231 as DOOR
import test_crowd_fee_1230 as CROWD
from live import comet_wait as cw
from live import moon_timed
from quantdesk.agentdesk import rpc_relay as rr
from runner import runner as R

ROOT = Path(__file__).resolve().parents[1]
S = CROWD.S
UNIT, BOT = "fb_sweep_comet", "0x" + "55" * 20
POOL, WETH, USDC, COMET = ("0x" + c * 40 for c in "abcd")
Q = 1 << 96
STOCK = 50 * 10 ** 18
OK = {"_comet_wait": "sha256:" + cw.VERSION, UNIT: "確かめた"}
LIM = {"x_per_tx_usd": 5, "n_daily_loss_usd": 20, "max_gas_gwei": {"base": 2}}


def w32(v):
    return f"{v:064x}"


class Chain:
    """にせの Base。ブロックは、知らせ（qd_newHead）を聞かれるたびに 1 つ進む。"""

    def __init__(self, m):
        self.m, self.head, self.nonce, self.base, self.tip, self.bal = m, 1000, 7, 10 ** 7, 10 ** 6, 6 * 10 ** 15
        self.px, self.have, self.usd, self.used = 40 * Q, STOCK, 25.0, 1_500_000
        self.sent, self.log, self.sims, self.receipts = [], [], [], {}
        self.answer, self.lands, self.pending_counts, self.sim_status, self.extra, self.lie = None, None, False, "0x1", [], {}
        self.now_status, self.pushed = "0x0", None      # いまのままの試算の結果（黒字でないので取り消し）・押し役の答え（None：頼まれた線）

    def transfer(self, token, frm, to, amount):
        return {"address": token, "topics": [self.m.T_TRANSFER, "0x" + w32(int(frm, 16)), "0x" + w32(int(to, 16))], "data": "0x" + w32(amount)}

    def logs(self):
        return [self.transfer(USDC, COMET, self.m.OWNER, int(self.usd * 1e6)), *self.extra]

    def count(self, at):
        n = self.nonce
        if at == "pending" and self.pending_counts:
            n += len(self.sent)
        return n

    def rpc(self, chain, method, p, timeout=15):
        assert chain == "base"
        self.log.append(method)
        if method in self.lie:
            v = self.lie[method]
            if isinstance(v, Exception):
                raise v
            return v
        if method == "eth_call":
            to, data = p[0]["to"], p[0]["data"]
            if to == POOL:
                return "0x" + w32(self.px) + w32(5) * 6
            if to == WETH:
                assert data == "0x70a08231" + w32(int(COMET, 16))
                return "0x" + w32(self.have)
            assert to == moon_timed.GAS_ORACLE
            return "0x" + w32(10 ** 10)
        if method == "eth_getStorageAt":
            if p[0] == POOL:
                assert p[1] == "0x0"
                return "0x" + w32((0x1234 << 200) + self.px)      # 値段の上に、ほかの数字が詰めてある
            assert p[:2] == [WETH, cw.key_of(self.m, COMET, 3)]
            return "0x" + w32(self.have)
        if method == "eth_getBlockByNumber":
            return {"baseFeePerGas": hex(self.base)}
        if method == "eth_getBalance":
            return hex(self.bal)
        if method == "eth_chainId":
            return "0x2105"
        if method == "eth_getTransactionCount":
            assert p[0] == self.m.OWNER
            return hex(self.count(p[1]))
        if method == "eth_simulateV1":
            self.sims.append(p[0])
            calls = p[0]["blockStateCalls"][0]["calls"]
            rich = [self.transfer(USDC, POOL, self.m.OWNER, 10 ** 12)]      # 最後の取引のほかのログは、受け取りに数えてはいけない
            head = [{"status": "0x1", "logs": rich, "gasUsed": "0x1", "returnData": "0x" + c["data"][-64:] if self.pushed is None else self.pushed} if c["to"] == cw.PUSH_ADDR
                    else {"status": self.now_status, "logs": rich, "gasUsed": "0x1", "returnData": "0x"} for c in calls[:-1]]
            return [{"calls": head + [{"status": self.sim_status, "logs": self.logs(), "gasUsed": hex(self.used), **({} if self.sim_status == "0x1" else {"error": {"message": "revert"}})}]}]
        if method == "qd_newHead":
            self.head += 1
            for x in self.sent:
                if self.lands and self.head >= x["head"] + self.lands[0] and x["hash"] not in self.receipts and x["nonce"] == self.nonce:
                    self.nonce += 1
                    self.receipts[x["hash"]] = {"status": self.lands[1], "blockNumber": hex(self.head), "transactionIndex": "0x9", "gasUsed": hex(1_200_000), "effectiveGasPrice": hex(12 * 10 ** 6),
                                                "l1Fee": "0x0", "logs": self.logs() if self.lands[1] == "0x1" else []}
            return {"n": self.head, "t": time.time(), "now": time.time()}
        if method == "eth_getTransactionReceipt":
            return self.receipts.get(p[0])
        assert method == cw.METHOD, method
        raw, more = p
        f = rlp.decode(bytes.fromhex(raw[4:]))
        n = lambda b: int.from_bytes(b, "big")  # noqa: E731
        x = {"cid": n(f[0]), "nonce": n(f[1]), "tip": n(f[2]), "top": n(f[3]), "gas": n(f[4]), "to": "0x" + f[5].hex(), "value": n(f[6]), "data": "0x" + f[7].hex(), "conds": more["validity"],
             "head": self.head, "hash": "0x" + self.m.kec(bytes.fromhex(raw[2:])).hex(), "raw": raw}
        a = self.answer(x) if callable(self.answer) else self.answer
        if isinstance(a, Exception) and not getattr(a, "kept", False):
            raise a
        self.sent.append(x)
        if isinstance(a, Exception):
            raise a
        return a or x["hash"]


class Signer:
    def __init__(self):
        self.n = 0

    def sign_digest(self, digest):
        self.n += 1
        return 0, 1 + self.n, 1


@pytest.fixture
def m(tmp_path, monkeypatch):
    m = S.B._load(tmp_path, monkeypatch)
    c = m.chain = Chain(m)
    m.SWITCH.write_text("")
    monkeypatch.setenv("QD_NONCE_DIR", str(tmp_path / "n"))
    for k, v in {"rpc": c.rpc, "native_usd": lambda ch: 1600.0, "_token_usd": lambda *a: 1.0, "_DEC": {("base", USDC): 6}, "CASH": {"base": {USDC: 6}}, "others_loss": lambda: 0.0, "load_limits": lambda: LIM,
                 "fees": lambda ch, lim, **k: (2 * c.base + c.tip, c.tip, int(2e9))}.items():
        monkeypatch.setattr(m, k, v)
    for k, v in {"_ARM": {"th": None, "new": None, "made": 0.0, "open": {}, "busy": {}, "off": "", "skip": {}, "tried": 0.0, "door": {"passed": cw.VERSION[:16]}, "testing": False, "stuck": 0}, "BLOCK_SEC": 0.02, "LOOK_SEC": 0.001, "LATE_SEC": 0.4, "COUNT_SEC": 0.06, "STUCK_SEC": 0.1}.items():
        monkeypatch.setattr(cw, k, v)
    monkeypatch.setattr(moon_timed, "_ARM", {"th": None, "quiet": {}, "done": {}})
    return m


def intent(**kw):
    w = {"pool": POOL, "slot": 0, "up": True, "line": str(41 * Q), "pay": USDC, "pay_slot": "9", "comet": COMET, "asset": WETH, "asset_slot": "3", "least": str(STOCK // 2), "usd": 20.0, "gas": 4_000_000}
    return {"chain": "base", "data": "0xcebf408f" + "00" * 64, "why": "予約", "wait": {**w, **kw}}


def ready(m, it=None, ms=None):
    return cw.prepare(m, UNIT, BOT, it or intent(), LIM, {} if ms is None else ms)


def today(m):
    return m.ledger()[1]


def one(m, it=None):
    """1 本だけ：確かめる → 出す → 見る → 精算 → 記録"""
    s = Signer()
    x = cw.place(m, ready(m, it), s, LIM)
    assert cw.waiting("base")
    held = dict(today(m))
    x = cw.settle(m, x, cw.watch(m, x)[0])
    cw.note(m, x)
    assert not cw.waiting("base")
    return x, held, s


def book(m):
    return json.loads(m.OUT.with_name("ai_live_wait.json").read_text(encoding="utf-8"))


# ---------------- 1 本ずつ ----------------

def test_an_order_that_never_meets_its_conditions_costs_nothing(m):
    x, held, s = one(m)
    (o,), c = m.chain.sent, m.chain
    assert x["status"] == "expired" and s.n == 1 and len(c.sent) == 1
    # 出した取引：いつもの契約・値段は基本料金の 1.25 倍 ＋ いつものチップの 0.8 倍・お金は付けない
    assert (o["cid"], o["nonce"], o["to"], o["value"], o["data"]) == (8453, 7, BOT, 0, intent()["data"]) and o["top"] == 12_500_000 + 800_000 and o["tip"] == 800_000 and o["gas"] == 4_000_000
    # 条件：売り場の値段・在庫・期限（5 秒）。この 3 つだけ
    a, b, end = o["conds"]
    assert a == {"type": "storage", "params": {"address": POOL, "slot": "0x0", "op": ">=", "value": hex(41 * Q), "mask": "0x" + "f" * 40}}
    assert b == {"type": "storage", "params": {"address": WETH, "slot": cw.key_of(m, COMET, 3), "op": ">=", "value": hex(STOCK // 2)}}
    assert end == {"type": "block_number", "params": {"op": "<=", "value": hex(x["until"])}} and x["until"] - x["head"] == 25 == cw.LIFE and cw.LIFE * 0.2 <= 5
    # 待っている間は最悪の額が帳簿に載り、切れたら 0 に戻る
    worst = 4_000_000 * o["top"] / 1e18 * 1600 + cw.L1_USD
    assert held["loss_usd"] == held[cw.DAY_KEY] == pytest.approx(worst, abs=2e-6) and today(m)["loss_usd"] == today(m)[cw.DAY_KEY] == 0 and today(m)[cw.N_KEY] == 1 and today(m)["sent"] == 0
    d = book(m)
    assert d["total"]["orders"] == d["total"]["expired"] == 1 and len(d["idle"]) == 1 and "rows" not in d and "_" not in d["idle"][0]
    assert m._NONCE == {}                                            # 番号は使われていない：いつもの送信は、同じ番号から続ける


def test_the_pool_price_can_be_waited_for_from_above(m):
    one(m, intent(up=False, line=str(39 * Q)))
    assert m.chain.sent[0]["conds"][0]["params"]["op"] == "<=" and m.chain.sims[0]["blockStateCalls"][0]["calls"][1]["data"] == "0x534fa64e" + w32(int(POOL, 16)) + w32(1) + w32(39 * Q)


def test_a_win_is_booked_from_the_receipt(m):
    m.chain.lands = (4, "0x1")
    x, _, _ = one(m)
    gas = 1_200_000 * 12e6 / 1e18 * 1600
    assert x["status"] == "0x1" and x["received_usd"] == 25.0 and x["gas_usd"] == pytest.approx(gas, abs=1e-6) and x["index"] == 9 and x["block"] - x["head"] <= 6
    t = today(m)
    assert t["profit_usd"] == t[cw.WON_KEY] == 25.0 and t["loss_usd"] == pytest.approx(gas, abs=2e-6) and t[cw.DAY_KEY] == 0 and t["sent"] == t["landed"] == 1 and "reverted" not in t
    assert book(m)["rows"][0]["tx"] == m.chain.sent[0]["hash"] and m._NONCE["base"][0] == 7      # 番号は使われた：次は 8 から


def test_a_revert_costs_only_the_gas_and_counts_toward_the_day(m):
    m.chain.lands = (2, "0x0")
    x, _, _ = one(m)
    t = today(m)
    assert x["status"] == "0x0" and t["loss_usd"] == t[cw.DAY_KEY] == pytest.approx(0.02304, abs=2e-6) and t["reverted"] == t["sent"] == 1 and t.get("profit_usd", 0) == 0


@pytest.mark.parametrize("how", [RuntimeError('{"code": -32000, "message": "txpool is full"}'), requests.exceptions.ConnectionError("NewConnectionError: refused")])
def test_a_clear_refusal_gives_the_money_back(m, how):
    m.chain.answer = how
    with pytest.raises(type(how)):
        cw.place(m, ready(m), Signer(), LIM)
    assert not cw.waiting("base") and today(m)["loss_usd"] == today(m)[cw.DAY_KEY] == 0


@pytest.mark.parametrize("how", [RuntimeError('{"code": -32000, "message": "x", "data": "no_answer"}'), requests.exceptions.ReadTimeout()])
@pytest.mark.parametrize("lands", [None, (5, "0x1")])
def test_no_answer_is_watched_as_if_it_arrived(m, how, lands):
    how.kept, m.chain.answer, m.chain.lands = True, how, lands
    x, _, _ = one(m)
    assert x["unsure"] and x["status"] == ("0x1" if lands else "expired") and (today(m)["loss_usd"] == 0) is (lands is None)


def test_when_nobody_can_say_what_happened_the_worst_stays_booked(m):
    """番号は使われたのに、受領書も、いつもの送信が使った記録も無い。"""
    x = cw.place(m, ready(m), Signer(), LIM)
    m.chain.nonce = 8
    x = cw.settle(m, x, cw.watch(m, x)[0])
    assert x["status"] == "unknown" and today(m)["loss_usd"] == today(m)[cw.DAY_KEY] == pytest.approx(x["_"]["hold"], abs=1e-6) and not cw.waiting("base")


def test_replaced_by_the_usual_sender_costs_nothing_here(m, monkeypatch):
    monkeypatch.setattr(cw, "LATE_SEC", 3.3)
    x = cw.place(m, ready(m), Signer(), LIM)
    m.chain.nonce = 8
    m.nonce_note("base", 7)
    x = cw.settle(m, x, cw.watch(m, x)[0])
    assert x["status"] == "replaced" and today(m)["loss_usd"] == 0


def test_a_silent_block_feed_ends_the_watch_by_the_clock(m):
    x = cw.place(m, ready(m), Signer(), LIM)
    m.chain.lie["qd_newHead"] = RuntimeError("知らせが無い")
    t = time.time()
    assert cw.settle(m, x, cw.watch(m, x)[0])["status"] == "expired" and time.time() - t < 5


# ---------------- 出さない条件 ----------------

@pytest.mark.parametrize("led, lim, why", [
    ({cw.DAY_KEY: 3.0}, {}, "1 日の上限"), ({cw.N_KEY: cw.ORDERS_DAY}, {}, "本数"), ({"loss_usd": 19.95}, {}, "1 日の損失の上限"), ({}, {"n_daily_loss_usd": 0.01}, "1 日の損失の上限"),
    ({}, {"max_gas_gwei": {"base": 0.001}}, "ガス価格の上限")])
def test_the_limits_stop_it_before_signing(m, led, lim, why):
    p, s = ready(m), Signer()
    moon_timed.book(m, time.strftime("%Y-%m-%d", time.gmtime()), led)
    before = dict(today(m))
    with pytest.raises(cw.Skip, match=re.escape(why)):
        cw.place(m, p, s, {**LIM, **lim})
    assert s.n == 0 and not m.chain.sent and today(m) == before and not cw.waiting("base")


def test_the_worst_case_never_passes_five_dollars(m):
    """基本料金が急に上がった日：ガスの枠を、1 本の上限（5 ドル）に収まる所まで下げる。それでも足りなければ出さない。"""
    m.chain.base, m.chain.bal = 5 * 10 ** 8, 10 ** 18
    assert 4_000_000 * (5e8 * 1.25 + 8e5) / 1e18 * 1600 < 5 and ready(m)["gas"] == 4_000_000
    m.chain.base, m.chain.usd = 9 * 10 ** 8, 500.0
    p = ready(m)
    assert p["gas"] < 4_000_000 and 4.9 < p["worst"] <= 5 and p["gas"] >= p["used"] * cw.GAS_LEAST
    m.chain.base = 13 * 10 ** 8
    with pytest.raises(cw.Skip, match="収まらない"):
        ready(m)
    m.chain.base, m.chain.bal = 10 ** 7, 10 ** 13                     # 残高が足りない時も同じ
    with pytest.raises(cw.Skip, match="収まらない"):
        ready(m)
    with pytest.raises(cw.Skip, match="1 本の上限"):
        cw.place(m, {**p, "worst": 5.01}, Signer(), LIM)
    assert cw.TX_USD == 5.0 and cw.DAY_USD == 3.0 and cw.WAITS == {UNIT: "base"}      # オーナーの許可の範囲


@pytest.mark.parametrize("what", ["kill", "switch", "busy", "checking", "burst", "moon", "off"])
def test_nothing_is_signed_while_something_else_has_the_floor(m, monkeypatch, what):
    p, s, go = ready(m), Signer(), threading.Event()
    monkeypatch.setattr(cw, "FRESH_SEC", 0.3)
    if what == "kill":
        m.KILL.write_text("")
    elif what == "switch":
        m.SWITCH.unlink()
    elif what == "busy":
        monkeypatch.setattr(m, "chain_busy", lambda c: True)
    elif what == "checking":
        cw.hold_off("base", True)
    elif what == "burst":
        monkeypatch.setattr(m, "burst_quiet", lambda c, now=None: True)
    elif what == "moon":
        moon_timed._ARM["th"] = threading.Thread(target=go.wait, args=(5,), daemon=True)
        moon_timed._ARM["th"].start()
    else:
        cw._ARM["off"] = "止めた"
    try:
        with pytest.raises(cw.Skip):
            cw.place(m, p, s, LIM)
    finally:
        go.set()
    assert s.n == 0 and not m.chain.sent and today(m)["loss_usd"] == 0 and not cw.waiting("base")


def test_the_kill_switch_is_seen_again_after_signing(m):
    s = Signer()
    real = s.sign_digest
    s.sign_digest = lambda d: m.KILL.write_text("") and None or real(d)
    with pytest.raises(cw.Skip):
        cw.place(m, ready(m), s, LIM)
    assert s.n == 1 and not m.chain.sent and today(m)["loss_usd"] == today(m)[cw.DAY_KEY] == 0


def test_it_waits_for_a_short_check_of_the_usual_sender_to_end(m):
    p = ready(m)
    cw.hold_off("base", True)
    threading.Timer(0.15, cw.hold_off, ("base", False)).start()
    x = cw.place(m, p, Signer(), LIM)
    assert m.chain.sent and x["ready_ms"] >= 100


def test_no_ledger_no_order(m, monkeypatch):
    p, s = ready(m), Signer()
    monkeypatch.setattr(m, "save_ledger", lambda *a: (_ for _ in ()).throw(OSError("書けない")))
    with pytest.raises(OSError):
        cw.place(m, p, s, LIM)
    assert s.n == 0 and not m.chain.sent and not cw.waiting("base")


def test_what_the_conditions_point_at_must_be_the_real_price_and_the_real_stock(m, monkeypatch):
    c = m.chain
    real = c.rpc
    for who, v in ((POOL, c.px), (WETH, c.have)):
        for k, ok in ((0, False), (0.9, False), (1.1, False), (0.97, True), (1.03, True)):      # 別々のブロックの答えの、少しのずれは通す。番号が違えば、値はまったく違う
            monkeypatch.setattr(m, "rpc", lambda ch, me, p, timeout=15, who=who, x=int(v * k): "0x" + w32(x) if me == "eth_getStorageAt" and p[0] == who else real(ch, me, p, timeout))
            if ok:
                assert ready(m)
                continue
            with pytest.raises(cw.Skip, match="記録"):
                ready(m)
    monkeypatch.setattr(m, "rpc", real)
    c.have = STOCK // 2 - 1
    with pytest.raises(cw.Skip, match="半分"):
        ready(m)
    c.have = STOCK
    with pytest.raises(cw.Skip, match="半分"):
        ready(m, intent(least="0"))
    with pytest.raises(cw.Skip, match="番地の形"):
        ready(m, intent(pool="0x12"))


def test_the_same_transaction_must_pass_at_the_line(m):
    """売り場を線まで動かした状態で、本番と同じ取引を試す。失敗・換金できない物が残る・黒字でない、のどれでも出さない。動かす役のお金の動きは、もうけに数えない。"""
    c = m.chain
    p = ready(m)
    sim = c.sims[-1]
    now, a, b = sim["blockStateCalls"][0]["calls"]
    assert now == b                                                   # 1 つ目は、いまのままで同じ取引（取り消しになるはず）
    over = sim["blockStateCalls"][0]["stateOverrides"]
    assert (a["from"], a["to"]) == (cw.PUSHER, cw.PUSH_ADDR) and (b["from"], b["to"], b["data"], b["gas"]) == (m.OWNER, BOT, intent()["data"], hex(4_000_000)) and "value" not in b
    assert set(over) == {cw.PUSH_ADDR, USDC} and over[USDC] == {"stateDiff": {cw.key_of(m, cw.PUSH_ADDR, 9): "0x" + w32(1 << 100)}} and sim["traceTransfers"] is True
    assert p["usd"] == 25.0                                           # 動かす役が受け取った 100 万ドルは入っていない
    c.sim_status = "0x0"
    with pytest.raises(cw.Skip, match="取り消し"):
        ready(m)
    c.sim_status, c.extra = "0x1", [c.transfer(WETH, COMET, m.OWNER, 5)]
    with pytest.raises(cw.Skip):
        ready(m)
    c.extra, c.usd = [], 0.03                                         # ガス代の上限（150 万ガスで約 0.032 ドル）より少ない
    with pytest.raises(cw.Skip, match="受け取り"):
        ready(m)


def test_past_the_line_it_is_tried_as_it_is(m):
    m.chain.px = 41 * Q
    p = ready(m)
    b = m.chain.sims[-1]["blockStateCalls"][0]
    assert p["moved"] is True and len(b["calls"]) == 1 and b["stateOverrides"] == {}      # いつもの確認と同じ：何も仮に置かない


@pytest.mark.parametrize("method", ["eth_call", "eth_getStorageAt", "eth_getBlockByNumber", "eth_getBalance", "eth_simulateV1"])
def test_any_missing_answer_stops_it(m, method):
    m.chain.lie[method] = RuntimeError("読めない")
    with pytest.raises(Exception):  # noqa: B017
        ready(m)
    assert not m.chain.sent


@pytest.mark.parametrize("method", ["eth_getTransactionCount", "eth_chainId", "qd_newHead"])
def test_any_missing_number_stops_it_before_the_ledger(m, method):
    p, s = ready(m), Signer()
    m.chain.lie[method] = RuntimeError("読めない")
    with pytest.raises(RuntimeError):
        cw.place(m, p, s, LIM)
    assert s.n == 0 and not m.chain.sent and not m.LEDGER.exists() and not cw.waiting("base")


# ---------------- いつもの送信と、同じ番号を分け合う ----------------

def test_the_usual_sender_can_always_replace_it(m):
    x = cw.place(m, ready(m), Signer(), LIM)
    fits = lambda mf: True  # noqa: E731
    usual, tip = 2 * m.chain.base + m.chain.tip, m.chain.tip
    assert usual >= x["top"] * 1.125 and cw.over("base", usual, tip, 2e9, fits) == (usual, tip, None)      # ふつうの値段は、そのままで足りる
    up, more, why = cw.over("base", 12 * 10 ** 6, 10, 2e9, fits)                                                 # 薄利で下げた値段は、上げる
    assert why is None and up >= x["top"] * 1.125 and more >= x["tip"] * 1.125
    assert cw.over("base", 12 * 10 ** 6, 10, 13 * 10 ** 6, fits)[2] and cw.over("base", 12 * 10 ** 6, 10, 2e9, lambda mf: False)[2]      # 上限を超える・赤字になるなら、送らない
    assert cw.over("arbitrum", 5, 1, 10, None) == (5, 1, None)


def test_if_the_doors_count_it_as_pending_the_whole_road_closes(m):
    """数えられると、いつもの送信が 1 つ後の番号を使って詰まる。"""
    m.chain.pending_counts = True
    x, _, _ = one(m)
    assert x["counted"] and cw._ARM["off"]
    with pytest.raises(cw.Skip, match="番号に数えた"):
        cw.place(m, ready(m), Signer(), LIM)
    assert len(m.chain.sent) == 1


def test_a_landed_order_is_not_mistaken_for_a_pending_one(m):
    m.chain.lands = (1, "0x1")
    x = cw.place(m, ready(m), Signer(), LIM)
    m.chain.rpc("base", "qd_newHead", [0, 0])
    assert cw.watch(m, x)[0]["status"] == "0x1" and not cw._ARM["off"]


# ---------------- 続ける ----------------

def _feed(m, n, stop, gap=0.02, **kw):
    """単位のまね：新しい依頼を gap 秒ごとに渡す。"""
    s = Signer()
    for i in range(n):
        if stop():
            break
        cw.arm(m, UNIT, BOT, intent(**kw), lambda: s, time.time(), OK)
        time.sleep(gap)
    return s


def test_one_after_another_and_the_next_is_ready_before_the_first_ends(m, monkeypatch):
    monkeypatch.setattr(cw, "FRESH_SEC", 0.25)
    s = _feed(m, 400, lambda: len(m.chain.sent) >= 3)
    cw._ARM["th"].join(5)
    c = m.chain
    assert len(c.sent) >= 3 and s.n == len(c.sent) and not cw._ARM["th"].is_alive() and not cw.waiting("base")
    heads = [x["head"] for x in c.sent]
    until = [int(x["conds"][2]["params"]["value"], 16) for x in c.sent]
    assert all(b > u for b, u in zip(heads[1:], until)), (heads, until)      # 重ならない：前の期限が過ぎてから次
    assert today(m)["loss_usd"] == today(m)[cw.DAY_KEY] == 0 and today(m)[cw.N_KEY] == len(c.sent) == book(m)["total"]["expired"]


def test_a_day_of_losses_stops_at_three_dollars(m, monkeypatch):
    """全部取り消しになる日：この形の負けが 3 ドルに届いたら、もう署名しない。"""
    monkeypatch.setattr(cw, "FRESH_SEC", 0.25)
    m.chain.lands, m.chain.base, m.chain.bal, m.chain.usd = (1, "0x0"), 3 * 10 ** 8, 10 ** 18, 90.0
    monkeypatch.setattr(m, "fee_paid_usd", lambda *a: 0.8)
    _feed(m, 400, lambda: any("1 日の上限" in k for k in cw._ARM["skip"]))
    cw._ARM["th"].join(5)
    assert len(m.chain.sent) == 4 and today(m)[cw.DAY_KEY] == pytest.approx(3.2) and today(m)["reverted"] == 4


def test_an_old_one_still_in_the_way_is_outbid_once(m, monkeypatch):
    monkeypatch.setattr(cw, "FRESH_SEC", 0.25)
    tops = []
    m.chain.answer = lambda x: tops.append(x["top"]) or RuntimeError("replacement transaction underpriced") if len(tops) < 2 else None
    _feed(m, 1, lambda: False)
    cw._ARM["th"].join(5)
    assert len(tops) == 2 and tops[1] == int(tops[0] * 1.125) + 1 and not m.chain.sent and today(m)["loss_usd"] == 0      # 上げるのは 1 回だけ


def test_only_the_reviewed_version_the_allowed_unit_and_real_orders(m):
    def go(it=None, unit=UNIT, to=BOT, reviewed=OK, made=None):
        return cw.arm(m, unit, to, it or intent(), Signer, time.time() if made is None else made, reviewed)
    assert "審査" in go(reviewed={UNIT: "x"}) and "審査" in go(reviewed={UNIT: "x", "_comet_wait": "sha256:" + "0" * 64}) and "審査" in go(reviewed={"_comet_wait": OK["_comet_wait"]})
    assert "許していない" in go(to=None) and "許していない" in go({**intent(), "chain": "arbitrum"}) and "許していない" in go(intent(practice=1)) and "許していない" in go({**intent(), "wait": 1})
    assert "許していない" in cw.arm(m, "fb_auction_comet_multi", BOT, intent(), Signer, time.time(), {**OK, "fb_auction_comet_multi": "x"})
    assert cw._ARM["th"] is None and cw._ARM["new"] is None
    t = time.time()
    assert go(made=t) == "予約：受けた" and go(made=t) == "予約：もう受けた"
    cw._ARM["th"].join(10)


# ---------------- 練習と、公式の口の確かめ ----------------

def test_practice_goes_up_to_the_signature_and_touches_nothing(m, monkeypatch):
    for k in ("raw_tx", "save_ledger", "nonce_note", "send_tx", "cached_signer"):
        monkeypatch.setattr(m, k, lambda *a, k=k: pytest.fail(k))
    m.chain.have = 10 ** 18
    src = {**intent(practice=1, least=str(10 ** 18 + STOCK // 2)), "stock": {"token": WETH, "holder": COMET, "slot": 3, "add": str(STOCK)}, "t": time.time()}
    row = cw.practice(m, UNIT, BOT, src, LIM)
    assert row["ok"] is True and row["expected_usd"] == 25.0 and row["conds"] > 300 and {"r_px_ms", "r_sim_ms", "r_l1_ms", "r_fee_ms"} <= set(row["ms"]) and not m.chain.sent and not m.LEDGER.exists(), row
    assert m.chain.sims[-1]["blockStateCalls"][0]["stateOverrides"][WETH] == {"stateDiff": {cw.key_of(m, COMET, 3): "0x" + w32(10 ** 18 + STOCK)}}
    assert book(m)["practice"] == [row]
    assert "why" in cw.practice(m, UNIT, BOT, {**src, "t": time.time() - 1000}, LIM) and "why" in cw.practice(m, UNIT, BOT, {}, LIM) and "why" in cw.practice(m, UNIT, BOT, [], LIM)
    dry = cw.Dry(m)
    for name in ("raw_tx", "ledger", "save_ledger", "nonce_note", "send_tx", "cached_signer", "KILL", "OUT"):
        with pytest.raises(RuntimeError):
            getattr(dry, name)
    for method in (cw.METHOD, "eth_sendRawTransaction", "qd_sendPrivate"):
        with pytest.raises(RuntimeError):
            dry.rpc("base", method, [])


def _quiet(m, monkeypatch, tmp, reviewed=OK):
    cw._ARM["door"] = None                                            # まだ一度も確かめていない
    m.REG.write_text(json.dumps({UNIT: {"base": BOT}}))
    for k, v in {"_reviewed": lambda: reviewed, "board": lambda: {}, "alarm": lambda c, now: None, "moon_running": lambda now: False, "practice_input_of": lambda u, k: {}}.items():
        monkeypatch.setattr(m, k, v)


def test_the_door_is_tested_once_a_day_with_orders_that_can_never_be_included(m, monkeypatch, tmp_path):
    _quiet(m, monkeypatch, tmp_path)
    s = Signer()
    cw.tick(m, lambda: s)
    a, b, c = m.chain.sent
    for x, life in ((a, 15), (b, 10), (c, 5)):
        assert (x["to"], x["value"], x["data"], x["gas"], x["nonce"]) == (m.OWNER.lower(), 0, "0x", 21_000, 7)
        low, high, end = x["conds"]                                   # 契約の owner の番地が、1 以下になることも、2^255 以上になることも無い
        assert low == {"type": "storage", "params": {"address": BOT, "slot": "0x0", "op": "<=", "value": "0x1", "mask": hex(cw.MASK160)}} and high["params"] == {"address": BOT, "slot": "0x0", "op": ">=", "value": hex(1 << 255)}
        assert int(end["params"]["value"], 16) - x["head"] == life
    assert b["top"] >= a["top"] * 1.125 and b["tip"] >= a["tip"] * 1.125 and b["head"] < a["head"] + 15 and c["head"] > a["head"] + 15      # 2 本目は 1 本目が待っている間に、3 本目は切れた後に
    d = book(m)
    assert [r["status"] for r in d["door"]["rows"]] == ["expired"] * 3 and d["door"]["v"] == cw.VERSION[:16] and today(m)["loss_usd"] == 0 and len(d["practice"]) == 1
    cw.tick(m, lambda: s)                                             # すぐには繰り返さない
    cw._ARM["tried"] = 0.0
    cw.tick(m, lambda: s)                                             # 間隔が空いたら、練習だけ。口の確かめは 1 日 1 回
    assert len(m.chain.sent) == 3 and len(book(m)["practice"]) == 2


def test_when_the_replacement_is_refused_the_first_one_is_still_on_the_books(m, monkeypatch, tmp_path):
    """口が 2 本目（同じ番号の置き換え）を断っても、1 本目が待っている印は切れるまで残る（いつもの送信が、値段を上げて置き換えられるように）。押さえた額は全部戻る。"""
    _quiet(m, monkeypatch, tmp_path)
    seen, real = [], cw.settle
    m.chain.answer = lambda x: RuntimeError('{"code": -32000, "message": "replacement transaction underpriced"}') if len(m.chain.sent) == 1 and not seen else None
    monkeypatch.setattr(cw, "settle", lambda api, x, rec: seen.append((cw._ARM["open"].get("base") is x, x["why"][-4:])) or real(api, x, rec))
    cw.tick(m, Signer)
    d = book(m)["door"]["rows"]
    assert [r.get("status") for r in d] == [None, "expired", "expired"] and "underpriced" in d[0]["error"] and seen == [(True, "1 本目"), (True, "じ番号で")]
    assert today(m)["loss_usd"] == 0 == today(m)[cw.DAY_KEY] and not cw._ARM["open"]


@pytest.mark.parametrize("what", ["review", "alarm", "hot", "moon", "waiting"])
def test_the_door_is_not_tested_when_not_reviewed_or_not_quiet(m, monkeypatch, tmp_path, what):
    _quiet(m, monkeypatch, tmp_path, {UNIT: "x"} if what == "review" else OK)
    if what == "alarm":
        monkeypatch.setattr(m, "alarm", lambda c, now: "警報")
    if what == "hot":
        monkeypatch.setattr(m, "_hot", lambda b, u, now: True)
    if what == "moon":
        monkeypatch.setattr(m, "moon_running", lambda now: True)
    if what == "waiting":
        cw._ARM["open"]["base"] = {"_": {"dead": time.time() + 9}}
    cw.tick(m, Signer)
    assert not m.chain.sent and (what == "review") is m.OUT.with_name("ai_live_wait.json").exists()      # 審査の前でも、署名しない練習だけはする


# ---------------- 01-01 の審査で見つかった所 ----------------

@pytest.mark.parametrize("up, px, ok", [(True, 41 * Q, True), (True, 41 * Q - 1, False), (False, 39 * Q, True), (False, 39 * Q + 1, False), (False, None, False), (True, None, False)])
def test_the_push_must_really_have_reached_the_line(m, up, px, ok):
    """押し役が「成功」と言うだけでは足りない。動かした後の値段が線を越えていること。答えが空なら、0 とは読まずに止める（下向きの線では 0 が「越えた」に見える）。"""
    m.chain.pushed = "0x" + (w32(px) if px else "")
    it = intent(up=up, line=str((41 if up else 39) * Q))
    if ok:
        assert ready(m, it)
        return
    with pytest.raises(cw.Skip, match="動かせない"):
        ready(m, it)


def test_what_already_pays_is_left_to_the_usual_way(m):
    """いまのままで黒字なら、条件は関係が無い（関係の無い売り場の条件を付けた依頼も、ここで止まる）。答えが無い時も止める。"""
    for now in ("0x1", None):
        m.chain.now_status = now
        with pytest.raises(cw.Skip, match="いつもの道"):
            ready(m)


@pytest.mark.parametrize("key", ["pool", "asset", "comet", "pay"])
def test_the_actors_of_the_trial_cannot_be_named_in_the_conditions(m, key):
    for a in (cw.PUSH_ADDR, cw.PUSHER, BOT, m.OWNER):
        with pytest.raises(cw.Skip, match="番地が違う"):
            ready(m, intent(**{key: a}))


@pytest.mark.parametrize("kw", [{"line": "-5"}, {"line": "0"}, {"line": str(1 << 160)}, {"slot": -1}, {"slot": 1 << 256}, {"gas": -1}, {"gas": 0}])
def test_numbers_that_make_no_sense_stop_before_any_question(m, kw):
    n = len(m.chain.log)
    with pytest.raises(cw.Skip, match="数字が違う"):
        ready(m, intent(**kw))
    assert len(m.chain.log) == n


def test_the_gas_limit_stays_under_the_cap_of_one_transaction(m):
    """単位は使う量の約 4 倍の枠を付けるので、大きい手順では上限を超えうる。超えたものは口が受け付けない。"""
    m.chain.used = 5_000_000
    p = ready(m, intent(gas=20_000_000))
    assert p["gas"] == cw.GAS_CAP == 16_777_216 and {c["gas"] for c in m.chain.sims[-1]["blockStateCalls"][0]["calls"]} == {hex(cw.GAS_CAP), hex(cw.PUSH_GAS)}
    m.chain.used = 14_000_000
    with pytest.raises(cw.Skip, match="ガスの枠"):
        ready(m, intent(gas=20_000_000))


def test_a_mark_does_not_outlive_its_order(m):
    """何かが途中で落ちて印だけが残っても、期限の後は、ほかの送り方を止めない。"""
    x = cw.place(m, ready(m), Signer(), LIM)
    left = x["_"]["dead"] - time.time()
    assert cw.waiting("base") and cw.LIFE * cw.BLOCK_SEC + cw.LATE_SEC < left < cw.LIFE * cw.BLOCK_SEC + cw.LATE_SEC + 6
    x["_"]["dead"] = time.time() - 0.01
    assert not cw.waiting("base") and cw.over("base", 5, 1, 10 ** 12, lambda mf: True) == (5, 1, None)
    x["_"].update(dead=time.time() + 9, done=True)                    # 精算が済んだ 1 本も同じ
    assert not cw.waiting("base")


@pytest.mark.parametrize("bad", [0, 1])
def test_a_ledger_that_fails_in_the_middle_of_the_door_test_leaves_no_mark(m, monkeypatch, tmp_path, bad):
    _quiet(m, monkeypatch, tmp_path)
    real, n = moon_timed.book, []

    def book_(api, day, add):
        n.append(add)
        if add["loss_usd"] < 0 and sum(a["loss_usd"] < 0 for a in n) == bad + 1:
            raise OSError("書けない")
        return real(api, day, add)
    monkeypatch.setattr(moon_timed, "book", book_)
    cw.tick(m, Signer)
    d = book(m)["door"]
    assert [r["status"] for r in d["rows"]].count("unknown") == 1 and "書けない" in d["rows"][bad]["error"] and not d["passed"] and not cw._ARM["open"] and not cw._ARM["testing"]
    assert 0 < today(m)["loss_usd"] < 0.01                            # 直せなかった 1 本の最悪の額は、損として残る


def test_no_real_order_before_this_version_has_passed_the_door_test(m, monkeypatch, tmp_path):
    _quiet(m, monkeypatch, tmp_path)
    monkeypatch.setattr(cw, "run", lambda api, s: None)
    ask = lambda t: cw.arm(m, UNIT, BOT, intent(), Signer, t, OK)  # noqa: E731
    now = time.time()
    assert "口の確かめがまだ" in ask(now) and cw._ARM["new"] is None
    m.OUT.with_name("ai_live_wait.json").write_text(json.dumps({"door": {"passed": "ほかの版"}}), encoding="utf-8")
    cw._ARM["door"] = None
    assert "口の確かめがまだ" in ask(now)
    cw.tick(m, Signer)
    assert book(m)["door"]["passed"] == cw.VERSION[:16]
    cw._ARM["door"] = None                                            # 入れ直しの後は、記録から読む
    cw._ARM["testing"] = True
    assert "最中" in ask(now) and cw._ARM["made"] == 0.0             # 確かめの最中の依頼は、受けたことにしない（すぐ後の回で受ける）
    cw._ARM["testing"] = False
    assert ask(now) == "予約：受けた"


@pytest.mark.parametrize("what, keeps", [("refused", True), ("landed", False), ("counted", False)])
def test_a_later_door_test_closes_the_road_only_for_a_real_reason(m, monkeypatch, tmp_path, what, keeps):
    """口の一時の不調では、前に通った印を消さない（急落の直前に、本物が 1 日止まらないように）。入った・番号に数えられた時は消す。"""
    _quiet(m, monkeypatch, tmp_path)
    cw._ARM["door"] = {"passed": cw.VERSION[:16], "day": "2026-01-01"}
    if what == "refused":
        m.chain.answer = RuntimeError('{"code": -32000, "message": "txpool is full"}')
    if what == "landed":
        m.chain.lands = (2, "0x1")
    m.chain.pending_counts = what == "counted"
    cw.tick(m, Signer)
    assert (book(m)["door"]["passed"] == cw.VERSION[:16]) is keeps and book(m)["door"]["day"] != "2026-01-01"


def test_the_door_test_and_a_real_order_never_overlap(m, monkeypatch, tmp_path):
    _quiet(m, monkeypatch, tmp_path)
    cw._ARM["th"] = type("T", (), {"is_alive": lambda self: True})()
    cw.tick(m, Signer)
    assert not m.chain.sent and not cw._ARM["testing"]
    cw._ARM.update(th=None, tried=0.0)
    seen = []
    monkeypatch.setattr(cw, "door_test", lambda *a: seen.append(cw._ARM["testing"]))
    cw.tick(m, Signer)
    assert seen == [True] and not cw._ARM["testing"]


@pytest.mark.parametrize("text, gone", [("txpool is full", True), ("replacement transaction underpriced", True), ("insufficient funds for gas * price + value", True), ("nonce too low", True), ("official door: none", True),
                                        ("already known", False), ("internal error", False), ("gateway timeout", False), ("something new", False)])
def test_only_a_clear_refusal_gives_the_money_back_at_once(m, text, gone):
    """「もう知っている」・門番の誤り・知らない文は、届いているかもしれない：期限まで見て、入って取り消しになっていれば、損に数える。"""
    e = RuntimeError(json.dumps({"code": -32000, "message": text}))
    e.kept = not gone
    m.chain.answer, m.chain.lands = e, (2, "0x0")
    if gone:
        with pytest.raises(RuntimeError, match=text.split(" ")[0]):
            cw.place(m, ready(m), Signer(), LIM)
        assert today(m)["loss_usd"] == 0 and not cw.waiting("base")
        return
    x, held, _ = one(m)
    assert x["status"] == "0x0" and text in x["unsure"] and held["loss_usd"] > today(m)["loss_usd"] == pytest.approx(0.02304, abs=2e-6)


@pytest.mark.parametrize("code, gone", [(-32602, True), (-32601, True), (-32003, True), (-32603, False), (-32015, False)])
def test_the_codes_that_mean_a_clear_refusal(m, code, gone):
    assert cw.refused(m, RuntimeError(json.dumps({"code": code, "message": "x"}))) is gone
    assert not cw.refused(m, RuntimeError(json.dumps({"code": -32000, "message": "official door: ReadTimeout", "data": "no_answer"}))) and not cw.refused(m, requests.exceptions.ReadTimeout())


def test_a_slow_receipt_or_the_usual_sender_is_not_mistaken_for_counting(m, monkeypatch):
    """入った直後（受領書だけが遅れて見える）・いつもの送信が同じ番号で置き換えた時・片方の 1 回だけ多く見えた時は、この送り方を止めない。"""
    x = cw.place(m, ready(m), Signer(), LIM)
    m.chain.nonce = 8                                                 # 入った：latest も pending も増えた。受領書はまだ
    cw.watch(m, x)
    assert not cw._ARM["off"] and "counted" not in x
    m.chain.nonce, m.chain.pending_counts = 7, True
    x = cw.place(m, ready(m), Signer(), LIM)
    m.nonce_note("base", 7)                                           # いつもの送信が、同じ番号で待っている
    n = len(m.chain.log)
    cw.watch(m, x)
    assert not cw._ARM["off"] and m.chain.log[n:].count("eth_getTransactionCount") == 2
    m._NONCE.clear()
    monkeypatch.setattr(m, "nonce_shared", lambda c, now=None: -1)
    x = cw.place(m, ready(m), Signer(), LIM)
    real, n = m.chain.count, []

    def once(at):
        n.append(at)
        return 8 if at == "pending" and n.count("pending") == 1 else 7
    m.chain.count = once
    cw.watch(m, x)
    assert n.count("pending") == 2 and not cw._ARM["off"]
    m.chain.count = real
    x = cw.place(m, ready(m), Signer(), LIM)
    cw.watch(m, x)
    assert cw._ARM["off"] and x["counted"]


def test_if_the_usual_sender_cannot_replace_it_the_road_closes(m, monkeypatch):
    """いつもの送信が受け付けられたのに、期限まで番号が使われない＝道がふさがれた。続けて 2 回で止める。間で 1 回でも置き換えられていれば、数え直す。"""
    monkeypatch.setattr(cw, "LATE_SEC", 0.3)

    def blocked():
        x = cw.place(m, ready(m), Signer(), LIM)
        m.nonce_note("base", x["nonce"])                              # 受け付けられたが、入らない
        x = cw.settle(m, x, cw.watch(m, x)[0])
        m._NONCE.clear()
        (m.nonce_dir() / "base.json").unlink()
        return x
    assert blocked()["blocked"] == 1 and not cw._ARM["off"]
    x = cw.place(m, ready(m), Signer(), LIM)
    m.chain.nonce = x["nonce"] + 1
    m.nonce_note("base", x["nonce"])
    assert cw.settle(m, x, cw.watch(m, x)[0])["status"] == "replaced" and cw._ARM["stuck"] == 0
    m.chain.nonce = 7
    m._NONCE.clear()
    (m.nonce_dir() / "base.json").unlink()
    assert blocked()["blocked"] == 1 and blocked()["blocked"] == 2 and "置き換えられない" in cw._ARM["off"] and today(m)["loss_usd"] == 0
    cw._ARM.update(off="", stuck=0)
    x = cw.place(m, ready(m), Signer(), LIM)
    rec = cw.watch(m, x)[0]
    m.nonce_note("base", x["nonce"])                                  # 切れる直前に出したものは、まだ入っていなくて当たり前
    assert "blocked" not in cw.settle(m, x, rec) and not cw._ARM["stuck"]


def test_the_last_order_of_the_day_cannot_push_the_loss_past_five_dollars(m):
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    moon_timed.book(m, day, {"loss_usd": 2.99, cw.DAY_KEY: 2.99})
    assert cw.room(m, LIM, 2.0) is None and "大きくなりすぎる" in cw.room(m, LIM, 2.02)


def test_another_program_that_books_at_the_same_moment_is_seen(m, monkeypatch):
    """上限を見てから帳簿に書くまでの間に、別のプログラムが損を書いた：書いた後の値で見直し、超えていれば署名しない。"""
    s, real, more = Signer(), moon_timed.book, {"usd": 0.0}
    monkeypatch.setattr(m, "others_loss", lambda: more["usd"])

    def book_(api, day, add):
        row = real(api, day, add)
        more["usd"] = 19.999
        return row
    monkeypatch.setattr(moon_timed, "book", book_)
    with pytest.raises(cw.Skip, match="1 日の損失の上限"):
        cw.place(m, ready(m), s, LIM)
    assert s.n == 0 and not m.chain.sent and today(m)["loss_usd"] == 0 == today(m)[cw.DAY_KEY]


def test_replaced_by_another_program_costs_nothing_here(m, monkeypatch):
    """同じ番号を使ったのが別のプログラムでも、共有の控えで分かる。"""
    x = cw.place(m, ready(m), Signer(), LIM)
    m.nonce_share("base", 7)
    m.chain.nonce = 8
    assert m._NONCE.get("base", (-1, 0))[0] < 7 and cw.settle(m, x, cw.watch(m, x)[0])["status"] == "replaced" and today(m)["loss_usd"] == 0


# ---------------- 01-01 の 2 回目の審査で見つかった所 ----------------

def _pour(m, stop, gap=0.02):
    """依頼を続けて渡す（新しいものほど made が大きい）"""
    def go():
        while not stop.is_set():
            with cw._LOCK:
                cw._ARM["new"] = (time.time(), UNIT, BOT, intent())
            time.sleep(gap)
    th = threading.Thread(target=go, daemon=True)
    th.start()
    return th


def test_an_expired_order_is_settled_while_the_next_one_keeps_being_refused(m, monkeypatch):
    """次の用意が断られ続けても、期限の切れた 1 本は、切れたすぐ後に精算する（前は、用意が戻るまで押さえた額と印が残り、普通の置き換えも「ふさがれた」と数えた）。"""
    done, stop, real, n = [], threading.Event(), cw.prepare, []
    monkeypatch.setattr(cw, "note", lambda api, x: done.append((time.time(), x["status"], x.get("blocked"), today(m)["loss_usd"], cw.waiting("base"))))

    def prepare(*a, **k):
        n.append(time.time())
        if len(n) > 1:
            raise cw.Skip("割に合わない")
        return real(*a, **k)
    monkeypatch.setattr(cw, "prepare", prepare)
    _pour(m, stop)
    th = threading.Thread(target=cw.run, args=(m, Signer), daemon=True)
    th.start()
    end = time.time() + 6
    while not done and time.time() < end:
        time.sleep(0.01)
    late = done[0][0] - n[1]                                          # 2 回目の用意が始まってから、精算が済むまで
    going = len(n)
    time.sleep(0.2)
    assert done[0][1:] == ("expired", None, 0.0, False) and late < 1.0 and len(n) > going > 2      # 用意は、まだ断られ続けている
    stop.set()
    th.join(6)
    assert not th.is_alive() and len(m.chain.sent) == 1


def test_a_number_seen_as_taken_is_remembered_after_the_shared_note_is_gone(m, monkeypatch):
    x = cw.place(m, ready(m), Signer(), LIM)
    monkeypatch.setattr(m, "nonce_shared", lambda c, now=None: 7)
    rec = cw.watch(m, x)[0]
    monkeypatch.setattr(m, "nonce_shared", lambda c, now=None: -1)    # 共有の控えは約 10 秒で消える
    m.chain.nonce = 8
    assert cw.settle(m, x, rec)["status"] == "replaced" and today(m)["loss_usd"] == 0


def test_it_is_only_placed_where_the_usual_sender_can_still_outbid_it(m):
    """値段の 1.125 倍がガス価格の上限（2 gwei）を超えると、いつもの送信が置き換えられない。"""
    m.chain.base, m.chain.used = int(1.40e9), 800_000
    p = ready(m)
    with pytest.raises(cw.Skip, match="ガス価格の上限"):
        cw.place(m, {**p, "top": int(1.8e9)}, Signer(), LIM)
    assert int(p["top"] * cw.BUMP) + 1 <= 2e9 and cw.place(m, p, Signer(), LIM) and cw.over("base", int(2e9), 10 ** 9, int(2e9), lambda mf: True)[2] is None
    m.chain.base = int(1.45e9)
    with pytest.raises(cw.Skip, match="ガス価格の上限"):
        ready(m)


def test_the_gas_limit_shrinks_into_what_is_left_of_the_day(m):
    """ガス代が高い時は、枠を 1 本の上限いっぱいまで取る。きょう少し負けた後も、残り（5 ドル − 負け）に収まる枠で続ける（前は、1 度でも負けるとその日が終わった）。"""
    m.chain.base, m.chain.bal, m.chain.usd = int(0.8e9), 10 ** 17, 50.0
    big = intent(gas=16_000_000)
    p = ready(m, big)
    assert 4.9 < p["worst"] < 5.0
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    moon_timed.book(m, day, {"loss_usd": 1.2, cw.DAY_KEY: 1.2})
    p = ready(m, big)
    assert 3.6 < p["worst"] < 3.8 and cw.room(m, LIM, p["worst"]) is None and p["gas"] >= p["used"] * cw.GAS_LEAST
    x = cw.place(m, p, Signer(), LIM)
    assert today(m)[cw.DAY_KEY] == pytest.approx(1.2 + p["worst"], abs=1e-5) and cw.lost(m, "base") == pytest.approx(1.2, abs=1e-5)
    assert ready(m, big)["worst"] == pytest.approx(p["worst"], rel=1e-6)      # 待っている 1 本の押さえは、次の用意では引かない
    with pytest.raises(cw.Skip, match="この送り方の"):
        cw.place(m, ready(m, big), Signer(), LIM)                     # 出す直前には、押さえも入れて見る
    cw.settle(m, x, None)


def test_a_prepared_order_waits_out_the_usual_check_instead_of_being_thrown_away(m, monkeypatch):
    p, t0 = ready(m), time.time()
    made, real, n = [], cw.place, []

    def place(api, q, *a):
        n.append(q)
        if len(n) == 1:
            cw.hold_off("base", True)                                 # 用意した後、番号を読んでいる間に、いつもの確認が始まった
            monkeypatch.setattr(cw, "checking", lambda c: len(n) == 1 and bool(made.append(1)) is False and len(made) > 1)
        return real(api, q, *a)
    monkeypatch.setattr(cw, "place", place)
    monkeypatch.setattr(cw, "ready", lambda api, once=[p]: once.pop() if once else None)      # noqa: B006
    cw.run(m, Signer)
    assert len(n) == 2 and n[0] is n[1] is p and len(m.chain.sent) == 1 and time.time() - t0 < 5 and cw._ARM["skip"] == {cw.BUSY: 1}


def test_the_door_test_uses_the_same_shape_as_the_real_thing(m, monkeypatch, tmp_path):
    _quiet(m, monkeypatch, tmp_path)
    cw.tick(m, Signer)
    real = cw.conditions(m, intent()["wait"], 5)
    for s in m.chain.sent:
        c = s["conds"]
        assert [(x["type"], sorted(x["params"])) for x in c] == [(x["type"], sorted(x["params"])) for x in real]
        a, b = c[0]["params"], c[1]["params"]
        owner = int(m.OWNER, 16)                                      # 契約の記録の 0 番は owner の番地
        assert a["address"] == b["address"] == BOT and a["slot"] == b["slot"] == "0x0" and not (owner & int(a["mask"], 16)) <= int(a["value"], 16) and not owner >= int(b["value"], 16)
    assert len(m.chain.sent) == 3


# ---------------- つなぎ：送る係 ----------------

CTR = CROWD.CTR


def _world(tmp_path, monkeypatch, its, got=100):
    m, now, sent, calls = CROWD._world(tmp_path, monkeypatch, ((UNIT, "base", CTR),), CROWD.IDLE, "x_per_tx_usd: 5\nn_daily_loss_usd: 20\nmax_gas_gwei: {base: 570}\n", got=got)
    monkeypatch.setitem(sys.modules, "ail", m)                         # 送る係は、自分自身を部品に渡す
    sel = m.selector_of(S.B.GOOD, "liquidate")
    its = [{**i, "data": sel + "00" * 31 + f"{n + 1:02x}" + "00" * 64} for n, i in enumerate(its)]
    monkeypatch.setattr(m, "board", lambda: {UNIT: {"last_ok": now - 0.5, "totals": {"positive_verified": 1}, "latest": {"intents": its}}})
    for k, v in {"_ARM": {"th": None, "new": None, "made": 0.0, "open": {}, "busy": {}, "off": "", "skip": {}, "tried": 0.0, "door": {"passed": cw.VERSION[:16]}, "testing": False, "stuck": 0}}.items():
        monkeypatch.setattr(cw, k, v)
    return m, now, sent, its


REAL = {"chain": "base", "why": "純益 9 ドル"}


def test_execute_hands_the_order_over_and_never_sends_it_the_usual_way(tmp_path, monkeypatch):
    m, now, sent, its = _world(tmp_path, monkeypatch, [intent()])
    got = []
    monkeypatch.setattr(cw, "arm", lambda api, unit, to, it, signer_fn, made, reviewed: got.append((unit, to, it, made)) or "受けた")
    r = S._run(m, now)
    assert sent == [] and got == [(UNIT, CTR, its[0], now - 0.5)] and r["wait"] == {UNIT: "受けた"} and not r["sent"]
    its[0]["data"] = "0x12345678"
    assert "entry" in S._run(m, now)["wait"][UNIT] and len(got) == 1
    monkeypatch.setattr(cw, "WAITS", {})                               # 許した単位を空にすれば、渡しもしないし、いつもの道でも送らない
    r = S._run(m, now)
    assert "wait" not in r and sent == [] and len(got) == 1


def test_execute_sends_the_real_offer_next_to_the_waiting_one(tmp_path, monkeypatch):
    m, now, sent, its = _world(tmp_path, monkeypatch, [REAL, intent()])
    monkeypatch.setattr(cw, "arm", lambda *a: "受けた")
    r = S._run(m, now)
    assert len(sent) == 1 and sent[0][3] == its[0]["data"] and cw._ARM["busy"] == {}, r["skipped"]


@pytest.mark.parametrize("when", ["無し", "確かめる前", "押さえる時"])
def test_the_usual_sender_sees_what_was_booked_after_the_round_began(tmp_path, monkeypatch, when):
    """1 日の上限は、回の始めの写しでなく、いまの帳簿で見る：回の途中に、予約が最悪の額を押さえた時も超えない。"""
    m, now, sent, _ = _world(tmp_path, monkeypatch, [REAL], got=10 ** 8)      # 大きい見込み：小さい送信の割合（small_share）には掛からない
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    monkeypatch.setattr(m, "ASYNC_RECEIPT", True)
    moon_timed.book(m, day, {"loss_usd": 15.1})
    at = {"確かめる前": "unit_spent", "押さえる時": "hold_add"}.get(when)
    if at:
        real = getattr(m, at)
        monkeypatch.setattr(m, at, lambda *a: (moon_timed.book(m, day, {"loss_usd": 4.9, cw.DAY_KEY: 4.9}), real(*a))[1])
    r = S._run(m, now)
    assert bool(sent) is (when == "無し") and any("1 日の損失の上限" in x for x in r["skipped"].values()) is (when != "無し"), r["skipped"]
    assert json.loads(m.LEDGER.read_text(encoding="utf-8"))[day]["loss_usd"] >= 15.1 + (4.9 if at else 0)      # 回の終わりの書き込みで、途中に書かれた分を消さない


@pytest.mark.parametrize("got, ok", [(100, True), (1.0, False)])
def test_execute_outbids_the_waiting_order_or_stays_home(tmp_path, monkeypatch, got, ok):
    """いつもの送信は maxFee 200 gwei・チップ 0（にせの相場）。待っている 1 本が 300 gwei・2 gwei なら、337.5 と 2.25 まで上げる。上げると赤字なら送らない。"""
    m, now, sent, _ = _world(tmp_path, monkeypatch, [REAL], got=got)
    monkeypatch.setattr(m, "fee_plan", lambda unit, chain, limits, data, c, g, safe, why, room, gas, max_fee, tip, *a: (None, max_fee, tip, False))
    G = 10 ** 9
    cw._ARM["open"]["base"] = {"top": 300 * G, "tip": 2 * G, "_": {"dead": time.time() + 9}}
    r = S._run(m, now)
    if ok:
        assert len(sent) == 1 and sent[0][5] == int(337.5 * G) + 1 and sent[0][6] == int(2.25 * G) + 1, r["skipped"]
    else:
        assert sent == [] and "置き換える値段" in r["skipped"][UNIT + "@base"]
    assert cw._ARM["busy"] == {}


def test_execute_keeps_the_road_closed_while_it_checks(tmp_path, monkeypatch):
    m, now, sent, _ = _world(tmp_path, monkeypatch, [REAL])
    seen, real = [], m.no_trap_check
    monkeypatch.setattr(m, "no_trap_check", lambda *a: seen.append(cw.checking("base")) or real(*a))
    S._run(m, now)
    assert seen == [True] and len(sent) == 1 and not cw.checking("base")


def test_moonwell_scenes_are_taken_after_the_waiting_order_is_gone():
    src = (ROOT / "live" / "ai_live.py").read_text(encoding="utf-8")
    a = src.index('elif comet_wait.waiting(str(it.get("chain", ""))):')
    assert a < src.index("why = moon_timed.arm(sys.modules[__name__]") < a + 900


# ---------------- つなぎ：中継・runner・入れ直し・画面 ----------------

BODY = ["0x02c0", {"validity": [{"type": "block_number", "params": {"op": "<=", "value": "0x5"}}]}]


def _ask(r, send, lane="live", chain="base"):
    return r.call(lane, chain, rr.WAIT_SEND, BODY, send)


def test_the_relay_gives_it_to_the_official_door_only():
    assert rr.WAIT_SEND == cw.METHOD == "base_sendRawTransactionValidity"
    r, asked = DOOR.router(chain="base"), []
    ok = DOOR.sender(asked, {"result": DOOR.HASH}, {"result": "0xdead"})
    assert _ask(r, ok)["result"] == _ask(r, ok)["result"] == DOOR.HASH and asked == [("seq_base", rr.WAIT_SEND)] * 2      # 同じ中身でも、まとめない・使い回さない
    err = {"error": {"code": -32000, "message": "txpool is full"}}
    assert _ask(r, DOOR.sender(asked, err))["error"] == err["error"]
    st = r.stats()["live_send"]["base"]["by"]["seq_base_wait"]
    assert (st["sent"], st["ok"], st["refused"]) == (3, 2, 1)
    for lane in ("paper", "research"):
        n = len(asked)
        assert _ask(r, ok, lane)["error"]["message"] == "live only" and len(asked) == n
    assert "none" in _ask(DOOR.router(chain="base", door=False), ok)["error"]["message"] and len(asked) == 3


def test_the_relay_says_whether_it_may_have_left():
    for bad, left in ((TimeoutError(), True), (requests.ConnectionError("reset"), True), ({"result": 5}, True), (None, True), (requests.exceptions.ConnectTimeout(), False)):
        r, asked = DOOR.router(chain="base"), []
        e = _ask(r, DOOR.sender(asked, bad))["error"]
        assert (e.get("data") == "no_answer") is left and len(asked) == 1, bad
    r = DOOR.router(chain="base")
    for _ in range(rr.SEND_DOOR_TRIES):
        _ask(r, DOOR.sender([], TimeoutError()))
    asked = []
    assert "none" in _ask(r, DOOR.sender(asked, {"result": DOOR.HASH}))["error"]["message"] and asked == []      # 続けて返事が無ければ、休ませる
    d = r.send_doors["base"]
    assert d.streak == 0 and d.cooldown_until <= r.clock() and 0 < r.wait_rest["base"][1] - r.clock() <= rr.WAIT_REST <= 60      # いつもの送信の口は、休ませない


def test_the_runner_does_not_take_a_waiting_order_for_a_chance():
    w = {"intents": [intent()]}
    assert not R.gain(w) and not R.found(w) and R.gain({"intents": [intent(), REAL]}) and R.gain({"intents": [REAL]}) and not R.gain({"intents": []}) and not R.gain({}) and R.gain({"sim_positive_now": 1})
    ai = (ROOT / "live" / "ai_live.py").read_text(encoding="utf-8")
    assert 'not i.get("due_at") and not i.get("wait")' in ai           # 契約を置くきっかけにもしない


def test_the_server_restarts_the_sender_when_this_part_changes():
    pull, sync = ((ROOT / "deploy" / f).read_text(encoding="utf-8") for f in ("qd-pull.sh", "qd-sync.sh"))
    assert r"live/(ai_live|feed_burst|early|moon_timed|comet_wait)\.py" in pull and r"live/(ai_live|feed_burst|early|moon_timed|comet_wait)\.py" in sync and "$R/live/comet_wait.py" in sync


def test_what_landed_is_shown_on_the_board_and_what_expired_is_not(m, tmp_path, monkeypatch):
    from tools import live_now
    m.chain.lands = (3, "0x1")
    one(m)
    m.chain.lands = None
    one(m)
    st = tmp_path / "wiki" / "status"
    st.mkdir(parents=True)
    (st / "ai_live_wait.json").write_text(json.dumps(book(m)), encoding="utf-8")
    monkeypatch.setattr(live_now, "R", tmp_path)
    rows = [x for x in live_now.trades_view() if x["bot"] == UNIT] if not isinstance(live_now.trades_view(), dict) else [x for x in live_now.trades_view()["trades"] if x["bot"] == UNIT]
    assert len(rows) == 1 and rows[0]["ok"] is True and rows[0]["net_usd"] == pytest.approx(25 - 0.02304, abs=1e-6) and rows[0]["chain"] == "base"
