"""live/feed_burst.py：値段の更新の時刻に合わせて続けて送る（12-23 オーナー許可、Celo の Moola だけ）。時計を進めるまねで、送信はしない。"""
import json
import time as real_time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from eth_abi import encode

from live import ai_live
from live import feed_burst as fb

U = "fb_liq_moola_celo"
C = fb.FEED_BURST[U]
UP = 1_800_000_000
AT = UP + 270
BOT = "0x" + "22" * 20
USDT = "0x48065fbbe25f71c9282ddf5e1cd6d6a887483d5e"
LIM = {"x_per_tx_usd": 2, "n_daily_loss_usd": 20, "max_gas_gwei": {"celo": 250}}


def data(need=UP + 1, feed=C["feed"], relayer=C["relayer"], mp=10 ** 18):
    hop = [("0x" + "11" * 20, 0, USDT)]
    return "0x" + (ai_live.kec(fb.SIG.encode())[:4] + encode(["(address,uint256,address)", "uint8", "address", "address", "address", "uint256",
                                                              "((address,uint8,address)[],(address,uint8,address)[],uint16)", "uint256"],
                                                             [(feed, need, relayer), 3, BOT, BOT, BOT, 10 ** 18, (hop, [], 0), mp])).hex()


class Clock:
    def __init__(self, t):
        self.t = t

    def time(self):
        return self.t

    def sleep(self, s):
        self.t += s


class Api:
    """ai_live のうち feed_burst が使う分だけのまね。"""
    CASH, OWNER = ai_live.CASH, ai_live.OWNER
    kec, cash_delta, chain_cap = staticmethod(ai_live.kec), staticmethod(ai_live.cash_delta), staticmethod(ai_live.chain_cap)
    jload, jsave, jst = staticmethod(ai_live.jload), staticmethod(ai_live.jsave), staticmethod(lambda t=None: "t")

    def __init__(self, tmp, clock, **kw):
        self.k = {"usdt": 170, "token": USDT, "bal": 100 * 10 ** 18, "base": 200 * 10 ** 9, "updated": UP, "status": "0x1", "other": 0.0, "wins": None, "lost": 0.0, **kw}
        self.clock, self.sent, self.OUT = clock, [], tmp / "ai_live.json"
        self.KILL, self.SWITCH = tmp / "KILL", tmp / "SWITCH"
        self.SWITCH.write_text("")
        self.BURST_POOL = type("P", (), {"map": staticmethod(map), "submit": lambda _s, f, *a, **k: self._done(f, *a, **k)})()
        self.led = {"d": {"loss_usd": self.k["lost"], "sent": 0, "deploys": 0, "feed_loss_usd": {U: self.k["lost"]}}}

    @staticmethod
    def _done(f, *a, **k):
        e = ThreadPoolExecutor(1)
        return e.submit(f, *a, **k)

    def ledger(self):
        return self.led, self.led["d"]

    def save_ledger(self, led, before):
        self.led = led

    def others_loss(self):
        return self.k["other"]

    def native_usd(self, chain):
        return 0.046

    def logs(self, n):
        top = lambda a: "0x" + a[2:].lower().rjust(64, "0")  # noqa: E731
        return [{"address": self.k["token"], "topics": [ai_live.T_TRANSFER, top("0x" + "99" * 20), top(self.OWNER)], "data": hex(n * 10 ** 6)}]

    def raw_tx(self, cid, nonce, signer, to, d, gas, top, tip):
        return {"nonce": nonce, "gas": gas, "top": top, "tip": tip, "to": to, "cid": cid}

    def rpc(self, chain, method, p, timeout=0):
        assert chain == "celo"
        if method == "eth_simulateV1":
            assert p[0]["blockStateCalls"][0]["stateOverrides"][C["agg"]]["code"] == fb.feed_stub(int(4469000 * 0.985), AT)
            return [{"calls": [{"status": self.k["status"], "gasUsed": hex(1_900_000), "logs": self.logs(self.k["usdt"])}]}]
        if method == "eth_call":
            return "0x" + "".join("%064x" % x for x in (8, 4469000, self.k["updated"], self.k["updated"], 8))
        if method == "eth_sendRawTransaction":
            self.sent.append((round(self.clock.t - AT, 3), p[0]))
            return "0x%x" % p[0]["nonce"]
        return {"eth_getBlockByNumber": {"baseFeePerGas": hex(self.k["base"])}, "eth_getBalance": hex(self.k["bal"]), "eth_getTransactionCount": hex(7), "eth_chainId": hex(42220)}[method]

    def wait_receipt(self, chain, h, tries):
        won = int(h, 16) == self.k["wins"]
        return {"status": "0x1" if won else "0x0", "gasUsed": hex(1_900_000 if won else 43_000), "effectiveGasPrice": hex(202 * 10 ** 9), "blockNumber": "0x1", "transactionIndex": "0x4",
                "logs": self.logs(self.k["usdt"]) if won else []}


@pytest.fixture
def world(tmp_path, monkeypatch):
    def go(d=None, **kw):
        ck = Clock(AT - 60.0)
        monkeypatch.setattr(fb, "time", ck)
        monkeypatch.setattr(ai_live, "rpc", lambda chain, me, p, timeout=0: hex(6))        # decimals()
        monkeypatch.setattr(ai_live, "_token_usd", lambda *a: 1.0)
        t = tmp_path / str(len(list(tmp_path.iterdir())))
        t.mkdir()
        a = Api(t, ck, **kw)
        return a, fb.fire(a, U, BOT, d or data(), AT, "signer", LIM)
    return go


def test_sends_three_around_the_due_time_and_books_the_result(world):
    a, row = world(wins=8)
    assert "skipped" not in row, row
    assert [s[0] for s in a.sent] == list(C["offsets"]) and [s[1]["nonce"] for s in a.sent] == [7, 8, 9]
    x = a.sent[0][1]
    assert x["tip"] == 2 * 10 ** 9 and x["top"] == 227 * 10 ** 9 and x["gas"] == 2_280_000 and x["to"] == BOT
    t = a.led["d"]
    assert (t["sent"], t["landed"], t["reverted"]) == (3, 1, 2) and t["profit_usd"] == pytest.approx(170)
    gas = (1_900_000 + 2 * 43_000) * 202e9 / 1e18 * 0.046
    assert t["loss_usd"] == pytest.approx(gas, abs=1e-5) and t["feed_loss_usd"][U] == pytest.approx(gas, abs=1e-5)       # 取れても枠は増えない
    assert json.loads(a.OUT.with_name("ai_live_feed.json").read_text(encoding="utf-8"))["rows"][0]["feed_came_at"] == -270


def test_refuses_before_sending(world):
    for kw, why in (({"status": "0x0"}, "取り消し"), ({"token": "0x" + "77" * 20}, "閉じ込め"), ({"usdt": 4}, "見込みが小さい"), ({"bal": 0}, "残高不足"),
                    ({"base": 230 * 10 ** 9}, "上限を超える"), ({"lost": 2.96}, "1 日の損の上限"), ({"other": 19.99}, "1 日の損失の上限"), ({"updated": UP + 180}, "合わない"),
                    ({"d": data(need=UP)}, "次の更新"), ({"d": data(feed=BOT)}, "番地"), ({"d": data(relayer=BOT)}, "番地"), ({"d": data(mp=0)}, "最低利益"),
                    ({"d": "0x12345678" + data()[10:]}, "関数")):
        a, row = world(**kw)
        assert a.sent == [] and why in row["skipped"] and a.led["d"]["sent"] == 0, (kw, row)


def test_stop_switch_stops_the_rest(world, monkeypatch):
    real = Api.rpc

    def rpc(self, chain, method, p, timeout=0):
        if method == "eth_sendRawTransaction":
            self.KILL.write_text("")
        return real(self, chain, method, p, timeout)
    monkeypatch.setattr(Api, "rpc", rpc)
    monkeypatch.setattr(Api, "_done", staticmethod(lambda f, *a, **k: type("F", (), {"v": f(*a, **k), "result": lambda s, t=0: s.v})()))
    a, row = world()
    assert len(a.sent) == 1 and len(row["txs"]) == 1


def test_arm_needs_review_the_right_chain_and_time(tmp_path, monkeypatch):
    ran = []
    monkeypatch.setattr(fb, "fire", lambda *a: ran.append(a[4]))
    monkeypatch.setattr(fb, "_ARMED", {})
    it = {"chain": "celo", "opens_at": AT, "data": data()}
    go = lambda i=it, now=AT - 100, rev=(U,): fb.arm(None, U, BOT, i, lambda: "s", LIM, now, {x: "" for x in rev})  # noqa: E731
    assert "審査" in go(rev=()) and "許していない" in go({**it, "chain": "base"}) and "前でない" in go(now=AT - 3) and "前でない" in go(now=AT - 400)
    assert ran == [] and "待っている" in go()
    real_time.sleep(0.1)
    go()
    assert ran == [AT]                                        # 1 回の更新に 1 度だけ


def test_only_the_permitted_unit_and_the_executor_restarts_with_it():
    assert list(fb.FEED_BURST) == [U]
    sh = (Path(__file__).resolve().parents[1] / "deploy/qd-sync.sh").read_text(encoding="utf-8")
    assert "(ai_live|feed_burst|early|moon_timed|comet_wait)" in sh and "live/feed_burst.py $R/live/early.py $R/live/moon_timed.py $R/live/comet_wait.py 2>/dev/null" in sh
