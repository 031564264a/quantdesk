"""live/moon_timed.py：Moonwell の値段の更新の直前から続けて送る（12-29 オーナー許可）。時計を進めるまねで、送信はしない。"""
import json
import time as real_time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime as real_dt
from datetime import timezone
from pathlib import Path

import pytest
from eth_abi import decode, encode

from live import ai_live
from live import moon_timed as mt

ROOT = Path(__file__).resolve().parents[1]
E, C = "fb_liq_moonwell_early_base", "fb_liq_moonwell_timed_base"
PF = next(iter(mt.FEEDS))
AGG, BOT = "0x" + "ab" * 20, "0x" + "22" * 20
USDC = "0x833589fcd6edb6e08f4c7c32d4f71b54bda02913"
LIM = {"x_per_tx_usd": 5, "n_daily_loss_usd": 20, "max_gas_gwei": {"base": 2}}
RID = (2 << 64) + 100
T0, H0 = 1_800_000_000.0, 1000
WHO, MKT = "0x" + "44" * 20, "0x" + "55" * 20
SHAPE = {-3: 1, -2: 3, -1: 5, 0: 8, 1: 5, 2: 3, 3: 1}      # 予想のブロックとの差 → 本数（いちばん多い並べ方）
HIT, DUD = 3_800_000, 60_000


def data(people=1, proxy=PF, after=RID, gas=2_000_000, floor=5, who=None):
    js = [(0, MKT, "0x" + "77" * 20, who or "0x" + "%040x" % (0x44 + i), 10 ** 6, [("0x" + "66" * 20, 0, USDC)], floor, 9, gas) for i in range(people)]
    return mt.ENTRY + encode(["address", "uint256", mt.JOBS], [proxy, after, js]).hex()


def tip60(b):
    return 2_000_000 + (b * 7919) % 900_000 if b % 7 else 0      # 0 のブロックもある（平均から除く）


def wants(target, k):
    """相手と更新と同じ計算：target の k + 1 個前で終わる 10 ブロックの、0 を除く平均より 1 wei 下。"""
    z = [tip60(b) for b in range(target - k - 10, target - k) if tip60(b)]
    return sum(z) // len(z) - 1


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
        self.k = {"usd": 7.5, "token": USDC, "bal": 10 ** 18, "base": 5 * 10 ** 6, "rid": RID, "now": 39 * 10 ** 6, "status": "0x1", "other": 0.0, "lost": 0.0, "won": 1.0, "wins": None, "done": (0, 1, 0), "dud": DUD, "fee": True, "l1": 10 ** 10, "busy": False, "refuse": (), **kw}
        self.clock, self.sent, self.sims, self.asked, self.OUT = clock, [], [], [], tmp / "ai_live.json"
        self.KILL, self.SWITCH = tmp / "KILL", tmp / "SWITCH"
        self.SWITCH.write_text("")
        if self.k["lost"]:
            mt.book(self, day(), {mt.DAY_KEY: self.k["lost"], mt.WON_KEY: self.k["won"]})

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
            self.sims.append(p[0]["blockStateCalls"])
            one = lambda n, i: {"status": self.k["status"], "gasUsed": hex(HIT if i == 1 else self.k["dud"]), "logs": self.logs() if n else [], "returnData": w(n)}  # noqa: E731
            a, b, c = (one(n, i) for i, n in enumerate(self.k["done"]))
            return [{"calls": [a]}, {"calls": [b, c]}]
        if method == "eth_feeHistory":
            assert p[1:] == ["latest", [60]]
            if not self.k["fee"]:
                raise RuntimeError("読めない")
            n, lo = int(p[0], 16), self.head() - int(p[0], 16) + 1
            self.asked.append(n)
            return {"oldestBlock": hex(lo), "reward": [[hex(tip60(b))] for b in range(lo, lo + n)]}
        if method == "eth_call" and p[0]["to"] == mt.GAS_ORACLE:
            raw = decode(["bytes"], bytes.fromhex(p[0]["data"][10:]))[0]
            assert p[0]["data"].startswith("0x49948e0e") and raw[:4].hex() == mt.ENTRY[2:] and len(raw) % 32 == 4      # 送る中身 ＋ 160 バイト
            return w(self.k["l1"]) if self.k["l1"] else "0x"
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
        return {"status": "0x1", "gasUsed": hex(HIT if won else DUD), "effectiveGasPrice": hex(6_200_000), "blockNumber": "0x1", "transactionIndex": "0x4",
                "logs": self.logs() if won else []}


def tick(d=None, **kw):
    """単位の依頼。値段は線の 1.1 倍のすぐ手前（送る係の計算では 0.4）で、単位の見込み p も 0.4。"""
    return {"chain": "base", "data": d or data(), "why": "x", "timed": {"kind": "tick", "proxy": PF, "block": H0 + 20, "answer": int(39 * 10 ** 6 * 0.9945), "after_round": RID & (2 ** 64 - 1), "p": 0.4, **kw}}


@pytest.fixture
def world(tmp_path, monkeypatch):
    def go(unit, it, lim=LIM, **kw):
        ck = Clock()
        monkeypatch.setattr(mt, "time", ck)
        monkeypatch.setattr(ai_live, "rpc", lambda chain, me, p, timeout=0: hex(6))        # decimals()
        monkeypatch.setattr(ai_live, "_token_usd", lambda *a: 1.0)
        monkeypatch.setattr(mt, "POOL", type("P", (), {"map": staticmethod(map), "submit": lambda _s, f, *a, **k: settled(f, *a, **k)})())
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


MISS_USD = DUD * 6_200_000 / 1e18 * 1575      # 空振り 1 本の本当のガス代


def test_a_ladder_is_laid_on_each_block_around_the_predicted_one(world):
    a, row = world(E, tick(data(3)), wins=20)
    assert "skipped" not in row, row
    # ブロック h が見えた時に送ると h + 2 に入る：狙いは H0+17 〜 H0+23 → 送るのは H0+15 〜 H0+21 が見える時刻
    at = {k: [x for t, x in a.sent if t == pytest.approx(3.6 + 0.2 * k, abs=0.01)] for k in SHAPE}
    assert {k: len(v) for k, v in at.items()} == SHAPE and [x["nonce"] for _, x in a.sent] == list(range(7, 7 + 26))
    for k, xs in at.items():
        tips = [x["tip"] for x in xs]
        ok = {wants(H0 + 20 + k, j) for j in range(2, 13)}      # 署名の時に見えているのは、狙うブロックの 3〜4 つ前まで
        assert tips == sorted(set(tips), reverse=True) and set(tips) <= ok and min(tips) == min(ok)
    assert len(set(a.asked)) == len(a.asked) == 14               # 長さが毎回違う（中継が前の答えを返さない）
    x, (before, after) = a.sent[0][1], a.sims[0]
    miss, full = int((DUD + 3 * 17_000) * 1.3), 3 * (2_000_000 + 2_000_000 // 63 + 60_000)
    assert x["to"] == BOT and x["gas"] == miss + full + 60_000 and all(x["top"] == 7_500_000 + x["tip"] for _, x in a.sent)
    assert "stateOverrides" not in before and list(after["stateOverrides"]) == [AGG] and after["stateOverrides"][AGG]["code"].startswith("0x60003560e01c63313ce567")
    assert len(before["calls"]) == 1 and after["calls"] == before["calls"] * 2      # 更新の前・後・もう一度
    top = 7_500_000 + mt.TIP_MAX
    assert row["held_usd"] == pytest.approx((26 * miss + full) * top / 1e18 * 1575 + 26 * 0.001, abs=1e-5) and row["held_usd"] <= mt.SCENE_USD
    d = ai_live.ledger()[1]
    assert a.booked["loss_usd"] == a.booked[mt.DAY_KEY] == pytest.approx(row["held_usd"]) and row["held_usd"] > d["loss_usd"]      # 送る前に最悪の額が書いてある
    assert (d["sent"], d["landed"], d["reverted"]) == (26, 1, 25) and d["profit_usd"] == d[mt.WON_KEY] == pytest.approx(7.5)      # 何もせず終わった 25 本は、取れたと数えない
    gas = HIT * 6_200_000 / 1e18 * 1575 + 25 * MISS_USD
    assert d["loss_usd"] == pytest.approx(gas, abs=1e-4) and d[mt.DAY_KEY] == pytest.approx(gas, abs=1e-4)      # 取れても枠は増えない
    f = json.loads(a.OUT.with_name("ai_live_moon.json").read_text(encoding="utf-8"))
    assert f["total"]["scenes"] == 1 and f["total"]["landed"] == 1 and f["total"]["sent"] == 26 and len(f["rows"][0]["txs"]) == 26 and f["rows"][0]["known"] in (-4, -3)
    assert not mt.quiet("base", a.clock.t)                                  # 終わったら、ほかの送信を止めない


def test_fixed_tip_when_the_fee_history_cannot_be_read(world):
    a, row = world(E, tick(), fee=False)
    assert [x["tip"] for _, x in a.sent] == [mt.TIP_LOW] * 7 and row["known"] is None      # 1 ブロック 1 本（同じ値を何本並べても同じ）


def test_ladder_counts_only_whole_windows_and_never_pays_over_the_limit():
    rw = {b: 3_000_000 for b in range(80, 97)}
    assert mt.ladder(rw, 100, 8) == [2_999_999] and mt.ladder({}, 100, 8) == [mt.TIP_LOW] and mt.ladder({b: 0 for b in rw}, 100, 8) == [mt.TIP_LOW]
    assert mt.ladder({b: 10 ** 12 for b in rw}, 100, 8) == [mt.TIP_MAX]
    rw = {b: tip60(b) for b in range(70, 97)}
    del rw[88]                                                       # 1 つでも欠けた窓は使わない
    got = mt.ladder(rw, 100, 99)
    assert got == sorted({wants(100, j) for j in range(12, 13)}, reverse=True)


def test_feehistory_answer_is_read():
    assert mt.rewards({"oldestBlock": "0x5", "reward": [["0x1"], ["0x2"]], "baseFeePerGas": ["0x9"] * 3}) == {5: 1, 6: 2}


@pytest.mark.parametrize("d,why", [("0x11", "liquidateAfter でない"), (data(proxy=BOT), "口か番号"), (data(after=RID + 1), "口か番号"), (data(5), "人数"), (data(gas=2_500_001), "人数"),
                                   (data(floor=0), "人数"), (data(2, who=WHO), "人数")])
def test_the_calldata_is_opened_and_checked(world, d, why):
    a, row = world(E, tick(d))
    assert a.sent == [] and why in row["skipped"] and ai_live.ledger()[1]["loss_usd"] == 0


def test_refuses_before_sending(world):
    for it, kw, why in ((tick(), {"done": (0, 0, 0)}, "1 人も取れない"), (tick(), {"done": (1, 1, 0)}, "空振りが"), (tick(), {"done": (0, 1, 1)}, "空振りが"), (tick(), {"dud": 6 * 10 ** 6}, "上限に収まらない"),
                        (tick(), {"status": "0x0"}, "取り消し"), (tick(), {"token": "0x" + "77" * 20}, "閉じ込め"), (tick(), {"usd": 0.05}, "期待純利益"), (tick(), {"bal": 0}, "残高不足"),
                        (tick(), {"lost": 3.0}, "1 日の損の上限"), (tick(), {"other": 20.0}, "1 日の損の上限"), (tick(), {"rid": RID + 1}, "もう新しい更新"),
                        (tick(proxy=BOT), {}, "表に無い"), (tick(answer=40 * 10 ** 6), {}, "今より安くない"), (tick(answer=30 * 10 ** 6), {}, "離れすぎ"),
                        (tick(answer=int(39 * 10 ** 6 * 0.998)), {}, "期待純利益"), (tick(), {"base": 10 ** 9}, "上限に収まらない"), (tick(block=H0 - 1), {}, "間に合わない"), (tick(block=H0 + 500), {}, "遠すぎる"), (tick(), {"stale": 3}, "知らせが古い"), (tick(), {"busy": True}, "いつもの送信の結果")):
        a, row = world(E, it, **kw)
        assert a.sent == [] and why in row["skipped"] and ai_live.ledger()[1]["sent"] == 0 and ai_live.ledger()[1]["loss_usd"] == 0, (why, row)
    a, row = world(E, tick(), lim={**LIM, "max_gas_gwei": {"base": 0}})
    assert a.sent == [] and "ガスの上限" in row["skipped"]


STRANGE = [None, "0.4", "", "高い", -0.1, -1, 1.0001, 2, 10 ** 30, float("nan"), float("inf"), float("-inf"), True, False, [0.4], {"p": 0.4}]


@pytest.mark.parametrize("p", STRANGE)
def test_a_chance_that_is_missing_or_strange_is_never_read_as_more_than_a_tenth(p):
    assert [mt.likely({"p": p}, own) for own in (0.0, 0.1, 0.4, 0.7)] == [0.0, 0.1, 0.1, 0.1] == [mt.likely({}, own) for own in (0.0, 0.1, 0.4, 0.7)]


def test_the_smaller_of_the_two_chances_is_used():
    for own in (0.0, 0.1, 0.4, 0.7):
        for p in (0, 0.0, 0.05, 0.1, 0.4, 0.7, 1, 1.0):
            assert mt.likely({"p": p}, own) == min(own, p)      # 単位が高く言っても、ここの計算より上にはならない


NEAR = int(39 * 10 ** 6 * (1 - 0.005 * 1.02))      # 単位は、取引所の値段がまだ線の手前でも、来た時の値段（線の 1.02 倍）で試す


def test_a_scene_the_unit_calls_a_tenth_is_not_counted_as_four_tenths(world):
    """12-31 の審査が見つけた：値段がいつも線の 1.02 倍以上なので、ここの計算は必ず 0.4 以上。期待純利益の確かめが、単位の見込み 0.1 の場面で 4 倍ゆるかった。"""
    assert mt.p_move((1 - NEAR / (39 * 10 ** 6)) / 0.005) == 0.4
    a, row = world(E, tick(answer=NEAR, p=0.1))      # 受け取り 7.5 ドル：0.1 で数えてもプラス
    f = json.loads(a.OUT.with_name("ai_live_moon.json").read_text(encoding="utf-8"))
    assert len(a.sent) == 26 and row["p"] == f["rows"][-1]["p"] == 0.1      # 記録に残るのは、使った方
    lose = lambda p: ((DUD + 17_000) * 26 + HIT * p) * 7_400_000 / 1e18 * 1575 + 26 * 10 ** 10 / 1e18 * 1575  # noqa: E731
    assert lose(0.4) / (0.4 * mt.WIN) < 1.0 < lose(0.1) / (0.1 * mt.WIN)      # 受け取り 1 ドルは、0.4 ならプラス・0.1 ならマイナス
    for p, sent in [(0.4, 26), (1, 26), (0.1, 0), (0.05, 0), (0, 0)] + [(x, 0) for x in STRANGE]:
        a, row = world(E, json.loads(json.dumps(tick(answer=NEAR, p=p))), usd=1.0)      # 依頼は、JSON のファイルを通って届く
        assert len(a.sent) == sent and (row.get("p") == 0.4 if sent else "期待純利益" in row["skipped"]), (p, row)
        assert sent or ai_live.ledger()[1]["loss_usd"] == 0
    it = tick(answer=NEAR)
    del it["timed"]["p"]                             # 前の版の単位の依頼
    a, row = world(E, it, usd=1.0)
    assert a.sent == [] and "起きる見込み 0.10" in row["skipped"]
    a, row = world(E, it)
    assert len(a.sent) == 26 and row["p"] == 0.1


def test_scene_limit_holds_for_any_base_fee():
    seen = set()
    for base in (5 * 10 ** 6, 3 * 10 ** 7, 10 ** 8, 3 * 10 ** 8, 10 ** 9):
        for room in (0.05, 0.3, 0.5, 0.999):
            for people in (1, 4):
                full, top = people * 2_091_746, base * 3 // 2 + mt.TIP_MAX
                try:
                    lay, worst = mt.shots(base, 90_000, full, 1575.0, 2.0, room, 0.002)
                except RuntimeError:
                    assert top > 2 * 10 ** 9 or mt.scene_worst(5, 90_000, full, top, 1575.0, 0.002) > room
                    continue
                n = sum(lay.values())
                seen.add(n)
                assert n * (90_000 * top / 1e18 * 1575 + 0.002) + full * top / 1e18 * 1575 == pytest.approx(worst) and worst <= room and top <= 2 * 10 ** 9 and max(lay, key=lay.get) == 0
    assert seen >= {26, 11, 5}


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
    assert d["sent"] == 1 and d["loss_usd"] == d[mt.DAY_KEY] == pytest.approx(MISS_USD, abs=1e-5)      # 出さなかった分は戻す


def test_day_limit_really_counts_scene_after_scene(world):
    """本物の帳簿で続けて動かす：空振りが積み上がり、3 ドルを超える前に止まる。"""
    lost = []
    for _ in range(4):
        a, row = world(E, tick(), keep=bool(lost))
        lost.append(ai_live.ledger()[1][mt.DAY_KEY])
    one = 26 * MISS_USD
    assert lost == pytest.approx([one * i for i in (1, 2, 3, 4)], abs=1e-4)
    mt.book(a, day(), {mt.DAY_KEY: 2.99 - lost[-1]})
    a, row = world(E, tick(), keep=True)
    assert a.sent == [] and "上限に収まらない" in row["skipped"] and ai_live.ledger()[1][mt.DAY_KEY] == pytest.approx(2.99)      # 残り 1 セントでは 1 場面も出せない


def test_restart_in_the_middle_keeps_the_worst_case(world, monkeypatch):
    monkeypatch.setattr(mt, "settle", lambda *x: (_ for _ in ()).throw(RuntimeError("止まった")))
    a, row = world(E, tick())
    d = ai_live.ledger()[1]
    assert len(a.sent) == 26 and d["loss_usd"] == d[mt.DAY_KEY] == pytest.approx(row["held_usd"])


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


def test_the_l1_cost_is_read_every_time_and_counted_for_every_one(world):
    """12-05 の値下がりの日は 1 本 0.011 ドル（ふだんの約 1,000 倍）。前は 0.001 ドルに決め打ちで、1 ドルの上限をわずかに超ええた（12-29 の審査）。"""
    wei = lambda usd: int(usd / 1575 * 1e18)  # noqa: E731
    a, row = world(E, tick(data(3)), l1=wei(0.011))
    top, full = 7_500_000 + mt.TIP_MAX, 3 * (2_000_000 + 2_000_000 // 63 + 60_000)
    want = lambda n, l1: n * (int((DUD + 51_000) * 1.3) * top / 1e18 * 1575 + l1) + full * top / 1e18 * 1575  # noqa: E731
    assert row["held_usd"] == pytest.approx(want(26, 0.0165), abs=1e-4) and len(a.sent) == 26
    a, row = world(E, tick(data(3)), l1=wei(0.02))
    assert want(26, 0.03) > 1 > want(18, 0.03) and [len(a.sent), row["held_usd"]] == [18, pytest.approx(want(18, 0.03), abs=1e-4)]      # 高い時は本数を減らす
    for l1, why in ((wei(0.2), "上限に収まらない"), (0, "L1 の費用が読めない")):
        a, row = world(E, tick(data(3)), l1=l1)
        assert a.sent == [] and why in row["skipped"] and ai_live.ledger()[1]["loss_usd"] == 0
    a, row = world(E, tick(data(3)), l1=wei(0.02), usd=5.0)
    assert a.sent == [] and "期待純利益" in row["skipped"]                    # 取れる見込みの額が、空振りの費用（18 本の L1 だけで 0.36 ドル）に届かない


def test_late_blocks_are_not_signed_nor_sent(world, monkeypatch):
    real = Api.rpc

    def slow(sec, on):
        def rpc(self, chain, method, p, timeout=0):
            if method == on and not getattr(self, "did", False):
                self.did, self.clock.t = True, self.clock.t + sec
            return real(self, chain, method, p, timeout)
        monkeypatch.setattr(Api, "rpc", rpc)
    slow(3.0, "eth_chainId")                                          # 番号を読む間に、手前の 3 ブロック分の時刻が過ぎた
    a, row = world(E, tick())
    n = len(a.sent)
    assert 0 < n < 26 and [x["nonce"] for _, x in a.sent] == list(range(7, 7 + n)) and max(x["late_ms"] for x in row["txs"]) <= 200, row
    slow(3.6, "eth_chainId")
    a, row = world(E, tick())
    assert a.sent == [] and "間に合わない" in row["skipped"] and ai_live.ledger()[1]["loss_usd"] == ai_live.ledger()[1][mt.DAY_KEY] == 0
    slow(0.5, "eth_feeHistory")                                       # 途中で止まった：過ぎたブロックは番号を使わずに飛ばす
    a, row = world(E, tick())
    n = len(a.sent)
    assert row["late"] >= 1 and 0 < n < 26 and [x["nonce"] for _, x in a.sent] == list(range(7, 7 + n)) and max(x["late_ms"] for x in row["txs"]) <= 400


def test_slow_signatures_stop_the_rest(world, monkeypatch):
    real = Api.raw_tx

    def raw(self, cid, nonce, *a):
        self.clock.t += 0.7 if nonce == 12 else 0
        return real(self, cid, nonce, *a)
    monkeypatch.setattr(Api, "raw_tx", raw)
    a, row = world(E, tick())
    assert [x["nonce"] for _, x in a.sent] == [7, 8, 9, 10] and row["unsigned"] == "署名が遅い"


@pytest.mark.parametrize("bad", [None, {}, {"oldestBlock": "0x1", "reward": None}, {"oldestBlock": "0x1", "reward": [[]]}, {"oldestBlock": "x", "reward": [["0x1"]]}])
def test_a_strange_fee_history_never_breaks_the_scene(world, monkeypatch, bad):
    real = Api.rpc
    monkeypatch.setattr(Api, "rpc", lambda self, c, m, p, timeout=0: bad if m == "eth_feeHistory" else real(self, c, m, p, timeout))
    a, row = world(E, tick())
    assert [x["tip"] for _, x in a.sent] == [mt.TIP_LOW] * 7 and "broke" not in row and ai_live.nonce_pick("base", 7) == 14


def test_a_break_in_the_middle_still_counts_what_was_sent(world, monkeypatch):
    real, n = mt.ladder, []
    monkeypatch.setattr(mt, "ladder", lambda *a: n.append(1) or (real(*a) if len(n) < 3 else 1 / 0))
    a, row = world(E, tick())
    assert "division" in row["broke"] and 0 < len(a.sent) < 26 and ai_live.nonce_pick("base", 7) == 7 + len(a.sent)
    assert ai_live.ledger()[1]["loss_usd"] == pytest.approx(len(a.sent) * MISS_USD, abs=1e-5)


def test_a_hold_erased_by_another_program_is_put_back(world, monkeypatch):
    """デプロイが、押さえの前に読んだ帳簿を後から書いて押さえが消えても、結果の後の損は 0 未満にならない。"""
    real = Api.wait_receipt

    def wait(self, *a):
        if not getattr(self, "did", False):
            self.did = True
            led, _ = ai_live.ledger()
            led[day()].update(loss_usd=0.5, **{mt.DAY_KEY: 0.0})
            ai_live.jsave_atomic(ai_live.LEDGER, led)
        return real(self, *a)
    monkeypatch.setattr(Api, "wait_receipt", wait)
    world(E, tick())
    d = ai_live.ledger()[1]
    assert d[mt.DAY_KEY] == pytest.approx(26 * MISS_USD, abs=1e-4) and d["loss_usd"] == pytest.approx(0.5 + 26 * MISS_USD, abs=1e-4)


def test_the_last_scene_fits_into_what_is_left_of_the_total(world):
    a, _ = world(E, tick())
    mt.book(a, "2026-12-01", {mt.DAY_KEY: 2.7})
    b, row = world(E, tick(data(3)), keep=True)
    assert row["held_usd"] <= 3.0 - 2.7 and (b.sent or "上限に収まらない" in row["skipped"]) if "held_usd" in row else "上限に収まらない" in row["skipped"]


def test_ledger_waits_for_the_other_program(tmp_path, monkeypatch):
    """帳簿の鍵：空くまで待つ・空かなければ鍵なしで書く・鍵が開けなくても書く。（fcntl は Linux だけなので、まねで確かめる）"""
    calls = []

    class F:
        LOCK_EX, LOCK_NB = 2, 4
        busy = 2

        @classmethod
        def flock(cls, f, how):
            calls.append(how)
            if len(calls) <= cls.busy:
                raise BlockingIOError
    monkeypatch.setattr(ai_live, "fcntl", F)
    monkeypatch.setattr(ai_live, "LEDGER", tmp_path / "l.json")
    ai_live.save_ledger({"2026-12-29": {"loss_usd": 1.0}}, {})
    assert calls == [6, 6, 6] and json.loads((tmp_path / "l.json").read_text())["2026-12-29"]["loss_usd"] == 1.0
    F.busy = 10 ** 9
    with ai_live.ledger_file_lock(0.02):
        pass
    assert len(calls) > 3
    monkeypatch.setattr(ai_live, "LEDGER", tmp_path / "no" / "l.json")
    with ai_live.ledger_file_lock(0.02):
        pass


def test_an_unknown_one_keeps_the_worst_case_of_the_whole_scene(world, monkeypatch):
    """結果の分からない 1 本は、全員分の清算に失敗したガス代まで払ったとして残す（どの 1 本が払ったかは分からないため）。"""
    real = Api.wait_receipt
    monkeypatch.setattr(Api, "wait_receipt", lambda self, c, h, n: None if int(h, 16) == 12 else real(self, c, h, n))
    _, row = world(E, tick())
    top = 7_500_000 + mt.TIP_MAX
    worst = (int((DUD + 17_000) * 1.3) + 2_000_000 + 2_000_000 // 63 + 60_000) * top / 1e18 * 1575 + mt.L1_USD
    assert row["unknown"] == 1 and ai_live.ledger()[1]["loss_usd"] == pytest.approx(25 * MISS_USD + worst, abs=1e-4)


def test_nothing_goes_out_after_a_signature_fails(world, monkeypatch):
    real = Api.raw_tx

    def raw(self, cid, nonce, *a):
        if nonce == 12:
            raise RuntimeError("署名できない")
        return real(self, cid, nonce, *a)
    monkeypatch.setattr(Api, "raw_tx", raw)
    a, row = world(E, tick())
    assert [x["nonce"] for _, x in a.sent] == [7, 8, 9, 10] and "署名できない" in row["unsigned"]      # 12 が入る組（11〜15）は 1 本も出さない
    assert ai_live.ledger()[1]["loss_usd"] == pytest.approx(4 * MISS_USD, abs=1e-5) and ai_live.nonce_pick("base", 11) == 11


def test_total_loss_over_all_days_stops_the_road(world):
    a, _ = world(E, tick())
    mt.book(a, "2026-12-01", {mt.DAY_KEY: 4.0, mt.WON_KEY: 0.9})      # 記録のファイルでなく、帳簿の全部の日から数える
    b, row = world(E, tick(), keep=True)
    assert "通算の赤字" in row["skipped"] and b.sent == []
    mt.book(a, "2026-12-02", {mt.WON_KEY: 0.5})
    assert world(E, tick(), keep=True)[0].sent


def test_outcome_is_recorded(world, monkeypatch):
    real = Api.rpc

    def rpc(self, chain, method, p, timeout=0):
        if method == "eth_getLogs":
            assert p[0]["fromBlock"] == hex(H0 + 15)
            if p[0]["address"] == AGG:
                return [{"blockNumber": hex(H0 + 21), "transactionHash": "0xc"}]
            assert p[0]["address"] == [MKT]
            w = lambda v: "%064x" % v  # noqa: E731
            return [{"data": "0x" + w(1) + w(int(b, 16)) + w(3) + w(4) + w(5), "blockNumber": hex(H0 + 21), "transactionIndex": "0x3", "transactionHash": h} for b, h in (("0x" + "66" * 20, "0xa"), (WHO, "0xb"))]
        if method == "eth_getTransactionReceipt":
            return {"transactionIndex": "0x2", "effectiveGasPrice": hex(5 * 10 ** 6 + 2_495_212)}
        return real(self, chain, method, p, timeout)
    monkeypatch.setattr(Api, "rpc", rpc)
    _, row = world(E, tick(data(who=WHO)))
    assert row["came"] is False and row["update"] == [1, 2, 2_495_212] and row["taken"] == [[1, 3, "0xb", "44444444"]], row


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
    rev = {E: "", C: "", "_moon_timed": "sha256:" + mt.VERSION}
    go = lambda u=E, it=None, r=rev, to=BOT, now=T0: mt.arm(None, u, to, it or tick(), lambda: "s", LIM, now, r)  # noqa: E731
    assert "審査" in go(r={E: "", C: ""}) and "審査" in go(r={k: v for k, v in rev.items() if k != C}) and "審査" in go(r={**rev, "_moon_timed": "sha256:" + "0" * 64}) and "審査" in go(r={"_moon_timed": rev["_moon_timed"]})
    assert "許していない" in go(it=tick(kind="gov")) and "許していない" in go(it={**tick(), "chain": "optimism"}) and "許していない" in go(to=None)
    assert "足りない" in go(it={**tick(), "timed": {"kind": "tick"}})
    assert ran == [] and go() == "直前から送る：受けた"
    assert "もう受けた" in go() and "前の場面" in go(it=tick(block=H0 + 170))
    real_time.sleep(0.4)
    assert go(it=tick(block=H0 + 170)) == "直前から送る：受けた"
    real_time.sleep(0.3)
    assert ran == [H0 + 20, H0 + 170]


def test_only_the_permitted_unit_and_limits(monkeypatch):
    """許可の範囲と上限。今の版の審査の印（sha256）が live/ai_reviewed.json に無い間は、依頼が来ても始めない。
    印が今の版かは tests/test_reviewed_versions_1223.py が見る（前はここでも同じことを見ていて、部品を直してから審査が書かれるまで、許可の範囲のほうが守れているかが見えなかった）。"""
    assert mt.MOON_TIMED == {E: {"chain": "base", "kind": "tick", "contract": C}} and (mt.SCENE_USD, mt.DAY_USD, mt.STOP_USD) == (1.0, 3.0, 3.0)
    rev, ran = json.loads((ROOT / "live/ai_reviewed.json").read_text(encoding="utf-8")), []
    monkeypatch.setattr(mt, "fire", lambda *a: ran.append(1))
    monkeypatch.setattr(mt, "_ARM", {"th": None, "quiet": {}, "done": {}})
    said = mt.arm(None, E, BOT, tick(), lambda: "s", LIM, T0, rev)
    if mt._ARM["th"]:
        mt._ARM["th"].join(5)
    assert (said, ran) == (("直前から送る：受けた", [1]) if "sha256:" + mt.VERSION in str(rev.get("_moon_timed")) else ("直前から送る：まだ審査されていない", []))


def test_ordinary_sends_wait_while_quiet_and_timed_intents_never_take_the_ordinary_road(monkeypatch):
    monkeypatch.setattr(mt, "_ARM", {"th": None, "quiet": {"base": 100.0}, "done": {}})
    assert ai_live.burst_quiet("base", 99.0) and not ai_live.burst_quiet("optimism", 99.0) and not ai_live.burst_quiet("base", 101.0)
    src = (ROOT / "live/ai_live.py").read_text(encoding="utf-8")
    assert 'its = [i for i in its if not i.get("timed") and not i.get("wait")]' in src and src.index("moon_timed.arm(") < src.index('its = [i for i in its if not i.get("timed") and not i.get("wait")]')


def test_the_contract_is_placed_with_the_unit_that_asks(tmp_path, monkeypatch):
    """専用の契約は試算のプログラムを持たないので、動かす一覧（only_units.txt）には書かず、依頼を出す単位と一緒に置く。"""
    for u in (E, C, "fb_other"):
        (tmp_path / "bots" / u / "live").mkdir(parents=True)
        (tmp_path / "bots" / u / "live" / "live.yaml").write_text("x")
    (tmp_path / "live").mkdir()
    looked = []
    for k, v in {"ROOT": tmp_path, "REG": tmp_path / "reg.json", "LEDGER": tmp_path / "l.json", "SHARED_REG": tmp_path / "s.json", "ready": lambda r: "k", "load_limits": lambda: {}, "board": lambda: {},
                 "finish": lambda r: r, "gate": lambda u, b: looked.append(u) or (False, ["x"], None)}.items():
        monkeypatch.setattr(ai_live, k, v)
    (tmp_path / "live" / "only_units.txt").write_text(E + "\n", encoding="utf-8")
    ai_live.deploy(compile_fn=None, signer_cls=None)
    assert sorted(looked) == sorted([E, C]) and C in ai_live.PLACE_AHEAD
    looked.clear()
    (tmp_path / "live" / "only_units.txt").write_text("fb_other\n", encoding="utf-8")
    ai_live.deploy(compile_fn=None, signer_cls=None)
    assert looked == ["fb_other"]


def test_entry_and_shape_match_the_contract_and_the_unit():
    src = (ROOT / "bots" / C / "live" / "Contract.sol").read_text(encoding="utf-8")
    cfg = ai_live.load_yaml_flat(ROOT / "bots" / C / "live" / "live.yaml")
    assert ai_live.selector_of(src, cfg["entry"]) == mt.ENTRY and "KEEP_GAS = 60_000;" in src and mt.JOB_KEEP == 60_000
    assert ai_live.static_check(src, cfg["entry"]) == []
    early = (ROOT / "bots" / E / "live" / "Contract.sol").read_text(encoding="utf-8")
    cut = lambda t: t[t.index("function onMorphoFlashLoan"):]  # noqa: E731
    assert cut(src) == cut(early)      # 返済・清算・換金・受け口は、審査済みの契約と同じ文
