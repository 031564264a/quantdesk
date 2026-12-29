"""live/moon_timed.py：Moonwell の値段の更新の直前から続けて送る（12-29 オーナー許可）。時計を進めるまねで、送信はしない。"""
import json
import time as real_time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime as real_dt
from datetime import timezone
from pathlib import Path

import pytest

from live import ai_live
from live import moon_timed as mt

ROOT = Path(__file__).resolve().parents[1]
E = "fb_liq_moonwell_early_base"
PF = next(iter(mt.FEEDS))
AGG, BOT = "0x" + "ab" * 20, "0x" + "22" * 20
USDC = "0x833589fcd6edb6e08f4c7c32d4f71b54bda02913"
LIM = {"x_per_tx_usd": 5, "n_daily_loss_usd": 20, "max_gas_gwei": {"base": 2}}
RID = (2 << 64) + 100
T0, H0 = 1_800_000_000.0, 1000


def day():
    return real_dt.now(timezone.utc).strftime("%Y-%m-%d")


def settled(f, *a, **k):
    j = ThreadPoolExecutor(1).submit(f, *a, **k)
    j.exception()
    return j


class Clock:
    def __init__(self):
        self.t = T0

    def time(self):
        return self.t

    def sleep(self, s):
        self.t += s


class Api:
    """ai_live のうち moon_timed が使う分だけのまね。ブロックは 0.2 秒ごと。"""
    CASH, OWNER, T_TRANSFER = ai_live.CASH, ai_live.OWNER, ai_live.T_TRANSFER
    cash_delta, chain_cap = staticmethod(ai_live.cash_delta), staticmethod(ai_live.chain_cap)
    # 帳簿と番号は本物を使う（12-29 の審査：まねの帳簿では「損が 1 円も残らない」のを見つけられなかった）
    ledger, save_ledger, jload_strict = staticmethod(ai_live.ledger), staticmethod(ai_live.save_ledger), staticmethod(ai_live.jload_strict)
    fee_paid_usd, nonce_pick, nonce_note = staticmethod(ai_live.fee_paid_usd), staticmethod(ai_live.nonce_pick), staticmethod(ai_live.nonce_note)
    jload, jsave, jst = staticmethod(ai_live.jload), staticmethod(ai_live.jsave), staticmethod(lambda t=None: "t")

    def __init__(self, tmp, clock, **kw):
        self.k = {"usd": 7.5, "token": USDC, "bal": 10 ** 18, "base": 5 * 10 ** 6, "rid": RID, "now": 39 * 10 ** 6, "status": "0x1", "other": 0.0, "lost": 0.0, "wins": None, "busy": False, "refuse": (), **kw}
        self.clock, self.sent, self.sims, self.OUT = clock, [], [], tmp / "ai_live.json"
        self.KILL, self.SWITCH = tmp / "KILL", tmp / "SWITCH"
        self.SWITCH.write_text("")
        self.BURST_POOL = type("P", (), {"map": staticmethod(map), "submit": lambda _s, f, *a, **k: settled(f, *a, **k)})()
        if self.k["lost"]:
            mt.book(self, day(), {mt.DAY_KEY: self.k["lost"]})

    def head(self):
        return H0 + int(round((self.clock.t - T0) / 0.2, 6))

    def chain_busy(self, chain):
        return self.k["busy"]

    def others_loss(self):
        return self.k["other"]

    def native_usd(self, chain):
        return 1575.0

    def raw_tx(self, cid, nonce, signer, to, d, gas, top, tip):
        return {"nonce": nonce, "gas": gas, "top": top, "tip": tip, "to": to, "cid": cid}

    def logs(self):
        top = lambda a: "0x" + a[2:].lower().rjust(64, "0")  # noqa: E731
        return [{"address": self.k["token"], "topics": [self.T_TRANSFER, top("0x" + "99" * 20), top(self.OWNER)], "data": hex(int(self.k["usd"] * 10 ** 6))}]

    def rpc(self, chain, method, p, timeout=0):
        assert chain == "base"
        w = lambda *x: "0x" + "".join("%064x" % v for v in x)  # noqa: E731
        if method == "eth_simulateV1":
            self.sims.append(p[0]["blockStateCalls"][0])
            return [{"calls": [{"status": self.k["status"], "gasUsed": hex(1_300_000), "logs": self.logs()} for _ in self.sims[-1]["calls"]]}]
        if method == "eth_call":
            assert p[0]["to"] == PF
            return {"0xfeaf968c": w(self.k["rid"], self.k["now"], 1, 1, self.k["rid"]), "0x245a7bfc": w(int(AGG, 16)), "0x313ce567": w(8)}[p[0]["data"]]
        if method == "qd_newHead":
            return {"n": self.head(), "t": T0 + (self.head() - H0) * 0.2 - self.k.get("stale", 0), "now": self.clock.t}
        if method == "eth_sendRawTransaction":
            if p[0]["nonce"] in self.k["refuse"]:
                raise RuntimeError("rate limit")
            self.sent.append((round(self.clock.t - T0, 3), p[0]))
            self.booked = ai_live.ledger()[1]      # 送った時に、帳簿にもう書いてあるか
            return "0x%x" % p[0]["nonce"]
        if method == "eth_getBlockByNumber":
            n = self.head() if p[0] == "latest" else int(p[0], 16)
            return {"baseFeePerGas": hex(self.k["base"]), "timestamp": hex(int(T0) + (n - H0 + 2) // 5)}      # 秒の変わり目は H0 + 3
        return {"eth_getBalance": hex(self.k["bal"]), "eth_getTransactionCount": hex(7), "eth_chainId": hex(8453)}[method]

    def wait_receipt(self, chain, h, tries):
        won = int(h, 16) == self.k["wins"]
        return {"status": "0x1" if won else "0x0", "gasUsed": hex(1_300_000 if won else 650_000), "effectiveGasPrice": hex(6_200_000), "blockNumber": "0x1", "transactionIndex": "0x4",
                "logs": self.logs() if won else []}


def tick(**kw):
    return {"chain": "base", "data": "0x11", "why": "x", "timed": {"kind": "tick", "proxy": PF, "block": H0 + 20, "answer": int(39 * 10 ** 6 * 0.9945), "after_round": RID & (2 ** 64 - 1), **kw}}


@pytest.fixture
def world(tmp_path, monkeypatch):
    def go(unit, it, lim=LIM, **kw):
        ck = Clock()
        monkeypatch.setattr(mt, "time", ck)
        monkeypatch.setattr(ai_live, "rpc", lambda chain, me, p, timeout=0: hex(6))        # decimals()
        monkeypatch.setattr(ai_live, "_token_usd", lambda *a: 1.0)
        mt._ARM["quiet"].clear()
        t = tmp_path / str(len(list(tmp_path.iterdir())))
        t.mkdir()
        if not kw.pop("keep", False):
            monkeypatch.setattr(ai_live, "LEDGER", t / "led.json")
            monkeypatch.setattr(ai_live, "_NONCE", {})
            monkeypatch.setenv("QD_NONCE_DIR", str(t / "n"))
        a = Api(t, ck, **kw)
        return a, mt.fire(a, unit, BOT, it, "signer", lim)
    return go


def test_tick_sends_one_per_block_around_the_predicted_block(world):
    a, row = world(E, tick(), wins=10)
    assert "skipped" not in row, row
    # ブロック h が見えた時に送ると h + 2 に入る：狙いは H0+17 〜 H0+23 → 送るのは H0+15 〜 H0+21 が見える時刻
    assert [s[0] for s in a.sent] == pytest.approx([3.0 + 0.2 * i for i in range(7)], abs=0.01) and [s[1]["nonce"] for s in a.sent] == list(range(7, 14))
    x, s = a.sent[0][1], a.sims[0]
    assert x["to"] == BOT and x["tip"] == 1_200_000 and x["top"] == 5_000_000 * 3 // 2 + 1_200_000 and x["gas"] == 1_625_000 and len(s["calls"]) == 1
    assert list(s["stateOverrides"]) == [AGG] and s["stateOverrides"][AGG]["code"].startswith("0x60003560e01c63313ce567")
    assert x["gas"] * x["top"] * 7 / 1e18 * 1575 <= mt.SCENE_USD
    d = ai_live.ledger()[1]
    assert a.booked["loss_usd"] == a.booked[mt.DAY_KEY] == pytest.approx(row["held_usd"]) and row["held_usd"] > d["loss_usd"]      # 送る前に最悪の額が書いてある
    assert (d["sent"], d["landed"], d["reverted"]) == (7, 1, 6) and d["profit_usd"] == pytest.approx(7.5)
    gas = (1_300_000 + 6 * 650_000) * 6_200_000 / 1e18 * 1575
    assert d["loss_usd"] == pytest.approx(gas, abs=1e-4) and d[mt.DAY_KEY] == pytest.approx(gas, abs=1e-4)      # 取れても枠は増えない
    f = json.loads(a.OUT.with_name("ai_live_moon.json").read_text(encoding="utf-8"))
    assert f["total"]["scenes"] == 1 and f["total"]["landed"] == 1 and f["total"]["sent"] == 7
    assert not mt.quiet("base", a.clock.t)                                  # 終わったら、ほかの送信を止めない


def test_refuses_before_sending(world):
    for it, kw, why in ((tick(), {"status": "0x0"}, "取り消し"), (tick(), {"token": "0x" + "77" * 20}, "閉じ込め"), (tick(), {"usd": 0.3}, "期待純利益"), (tick(), {"bal": 0}, "残高不足"),
                        (tick(), {"lost": 3.0}, "1 日の損の上限"), (tick(), {"other": 20.0}, "1 日の損の上限"), (tick(), {"rid": RID + 1}, "もう新しい更新"),
                        (tick(proxy=BOT), {}, "表に無い"), (tick(answer=40 * 10 ** 6), {}, "今より安くない"), (tick(answer=30 * 10 ** 6), {}, "離れすぎ"),
                        (tick(answer=int(39 * 10 ** 6 * 0.998)), {}, "期待純利益"), (tick(), {"base": 10 ** 9}, "上限に収まらない"), (tick(block=H0 - 1), {}, "間に合わない"), (tick(block=H0 + 500), {}, "遠すぎる"), (tick(), {"stale": 3}, "知らせが古い"), (tick(), {"busy": True}, "いつもの送信の結果")):
        a, row = world(E, it, **kw)
        assert a.sent == [] and why in row["skipped"] and ai_live.ledger()[1]["sent"] == 0 and ai_live.ledger()[1]["loss_usd"] == 0, (why, row)
    a, row = world(E, tick(), lim={**LIM, "max_gas_gwei": {"base": 0}})
    assert a.sent == [] and "ガスの上限" in row["skipped"]


def test_scene_and_day_limits_hold_for_any_base_fee():
    for base in (5 * 10 ** 6, 3 * 10 ** 7, 10 ** 8, 3 * 10 ** 8, 10 ** 9):
        for room in (0.05, 0.5, 0.999):
            for gas in (900_000, 1_600_000, 4_000_000):
                try:
                    n, top, tip = mt.fees(base, gas, 1575.0, 2.0, room)
                except RuntimeError:
                    continue
                assert n * gas * top / 1e18 * 1575 <= room and 0 < tip <= top <= 2 * 10 ** 9 and top >= base * 3 // 2


def test_stop_switch_stops_the_rest(world, monkeypatch):
    real = Api.rpc

    def rpc(self, chain, method, p, timeout=0):
        if method == "eth_sendRawTransaction":
            self.KILL.write_text("")
        return real(self, chain, method, p, timeout)
    monkeypatch.setattr(Api, "rpc", rpc)
    w, row = world(E, tick())
    assert len(w.sent) == 1 and row["stopped"]
    d = ai_live.ledger()[1]
    assert d["sent"] == 1 and d["loss_usd"] == d[mt.DAY_KEY] == pytest.approx(650_000 * 6_200_000 / 1e18 * 1575, abs=1e-5)      # 出さなかった分は戻す


def test_day_limit_really_counts_scene_after_scene(world):
    """本物の帳簿で続けて動かす：空振りが積み上がり、3 ドルを超える前に止まる。"""
    lost = []
    for _ in range(4):
        a, row = world(E, tick(), keep=bool(lost))
        lost.append(ai_live.ledger()[1][mt.DAY_KEY])
    one = 7 * 650_000 * 6_200_000 / 1e18 * 1575
    assert lost == pytest.approx([one * i for i in (1, 2, 3, 4)], abs=1e-4)
    mt.book(a, day(), {mt.DAY_KEY: 2.99 - lost[-1]})
    a, row = world(E, tick(), keep=True)
    assert a.sent == [] and "上限に収まらない" in row["skipped"] and ai_live.ledger()[1][mt.DAY_KEY] == pytest.approx(2.99)      # 残り 1 セントでは 1 場面も出せない


def test_restart_in_the_middle_keeps_the_worst_case(world, monkeypatch):
    monkeypatch.setattr(mt, "settle", lambda *x: (_ for _ in ()).throw(RuntimeError("止まった")))
    a, row = world(E, tick())
    d = ai_live.ledger()[1]
    assert len(a.sent) == 7 and d["loss_usd"] == d[mt.DAY_KEY] == pytest.approx(row["held_usd"])


def test_nothing_is_sent_when_the_ledger_cannot_be_written(world, monkeypatch):
    monkeypatch.setattr(Api, "save_ledger", staticmethod(lambda led, b: (_ for _ in ()).throw(OSError("書けない"))))
    a, row = world(E, tick())
    assert a.sent == [] and "書けない" in row["skipped"]


def test_a_refused_one_stops_the_rest_and_does_not_shift_the_next_number(world):
    a, row = world(E, tick(), refuse=(9,))
    assert [s[1]["nonce"] for s in a.sent] == [7, 8] and row["refused"]
    assert ai_live.nonce_pick("base", 9) == 9                               # いつもの送信は、抜けた番号から
    d = ai_live.ledger()[1]
    assert d["sent"] == 3 and d["unknown"] == 1 and d["loss_usd"] < row["held_usd"]


def test_total_loss_stops_the_road(world, tmp_path):
    a, _ = world(E, tick())
    a.OUT.with_name("ai_live_moon.json").write_text(json.dumps({"total": {"gas_usd": 4.0, "received_usd": 0.9}}), encoding="utf-8")
    n = len(a.sent)
    a.clock.t = T0
    assert "通算の赤字" in mt.fire(a, E, BOT, tick(), "s", LIM)["skipped"] and len(a.sent) == n


def test_outcome_is_recorded(world):
    who, mkt = "0x" + "44" * 20, "0x" + "55" * 20
    real = Api.rpc

    def rpc(self, chain, method, p, timeout=0):
        if method == "eth_getLogs":
            assert p[0]["address"] == mkt and p[0]["fromBlock"] == hex(H0 + 15)
            w = lambda v: "%064x" % v  # noqa: E731
            return [{"data": "0x" + w(1) + w(int(b, 16)) + w(3) + w(4) + w(5), "blockNumber": hex(H0 + 20), "transactionIndex": "0x3", "transactionHash": h} for b, h in (("0x" + "66" * 20, "0xa"), (who, "0xb"))]
        return real(self, chain, method, p, timeout)
    Api.rpc = rpc
    try:
        _, row = world(E, tick(who=who, market=mkt))
    finally:
        Api.rpc = real
    assert row["came"] is False and row["taken"] == [{"block": H0 + 20, "index": 3, "tx": "0xb"}]


def test_notice_never_calls_a_miss_a_profit():
    from tools import notify_live as nl
    zero = dict.fromkeys(nl.KEYS, 0)
    _, a = nl.message("ai_live", {**zero, "loss_usd": 0.16}, {})
    t, b = nl.message("ai_live", {**zero, "loss_usd": -0.112, "sent": 7, "reverted": 7}, {})
    assert "損失 -$0.1600" in a and "戻した $0.1120" in b and "純利益" not in b and "利益" not in t


def test_ledger_adds_nested_tables(tmp_path, monkeypatch):
    """Celo の続けて送る道（feed_burst）の損も残る。前は TypeError で、その回の損が全部消えていた。"""
    monkeypatch.setattr(ai_live, "LEDGER", tmp_path / "l.json")
    for i in (1, 2):
        led, today = ai_live.ledger()
        old = json.loads(json.dumps(led))
        today["loss_usd"] += 0.5
        f = today.setdefault("feed_loss_usd", {})
        f["fb_liq_moola_celo"] = f.get("fb_liq_moola_celo", 0) + 0.5
        ai_live.save_ledger(led, old)
        d = ai_live.ledger()[1]
        assert d["loss_usd"] == d["feed_loss_usd"]["fb_liq_moola_celo"] == 0.5 * i


def test_arm_needs_a_review_of_this_version_and_one_scene_at_a_time(monkeypatch):
    ran = []
    monkeypatch.setattr(mt, "fire", lambda api, u, to, it, s, lim: (ran.append(it["timed"]["block"]), real_time.sleep(0.15)))
    monkeypatch.setattr(mt, "_ARM", {"th": None, "quiet": {}, "done": {}})
    rev = {E: "", "_moon_timed": "sha256:" + mt.VERSION}
    go = lambda u=E, it=None, r=rev, to=BOT, now=T0: mt.arm(None, u, to, it or tick(), lambda: "s", LIM, now, r)  # noqa: E731
    assert "審査" in go(r={E: ""}) and "審査" in go(r={**rev, "_moon_timed": "sha256:" + "0" * 64}) and "審査" in go(r={"_moon_timed": rev["_moon_timed"]})
    assert "許していない" in go(it=tick(kind="gov")) and "許していない" in go(it={**tick(), "chain": "optimism"}) and "許していない" in go(to=None)
    assert "足りない" in go(it={**tick(), "timed": {"kind": "tick"}})
    assert ran == [] and go() == "直前から送る：受けた"
    assert "もう受けた" in go() and "前の場面" in go(it=tick(block=H0 + 170))
    real_time.sleep(0.4)
    assert go(it=tick(block=H0 + 170)) == "直前から送る：受けた"
    real_time.sleep(0.3)
    assert ran == [H0 + 20, H0 + 170]


def test_only_the_permitted_unit_and_limits():
    assert mt.MOON_TIMED == {E: {"chain": "base", "kind": "tick"}} and (mt.SCENE_USD, mt.DAY_USD) == (1.0, 3.0)
    rev = json.loads((ROOT / "live/ai_reviewed.json").read_text(encoding="utf-8"))
    if "_moon_timed" in rev:
        assert "sha256:" + mt.VERSION in rev["_moon_timed"]


def test_ordinary_sends_wait_while_quiet_and_timed_intents_never_take_the_ordinary_road(monkeypatch):
    monkeypatch.setattr(mt, "_ARM", {"th": None, "quiet": {"base": 100.0}, "done": {}})
    assert ai_live.burst_quiet("base", 99.0) and not ai_live.burst_quiet("optimism", 99.0) and not ai_live.burst_quiet("base", 101.0)
    src = (ROOT / "live/ai_live.py").read_text(encoding="utf-8")
    assert 'its = [i for i in its if not i.get("timed")]' in src and src.index("moon_timed.arm(") < src.index('its = [i for i in its if not i.get("timed")]')
