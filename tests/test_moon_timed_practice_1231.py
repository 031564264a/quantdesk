"""live/moon_timed.py の、同時の読み取りと、送らない練習（12-31）。

前半：署名の前の読み取りが本当に同時に飛ぶこと・中継への印がほかの糸に移らないこと・1 つでも読めなければ送らないこと・番号は、いつもの送信を止めた後に読むこと。
後半：練習が、署名・送信・帳簿・番号の取り置きに 1 度も触れないこと（呼んだら落ちる形）・休む条件・単位の作り物の場面が本物の依頼に混ざらないこと。送信はしない。
"""
import copy
import json
import threading
import time
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path

import pytest
from eth_abi import decode, encode

from live import ai_live
from live import moon_timed as mt
from runner import runner as R
from test_fb_liq_moonwell_early_base import A, E18, _next, _quick, chain, u  # noqa: F401
from test_moon_timed_1229 import BOT, H0, LIM, PF, RID, SHAPE, T0, USDC, Api, C, Clock, E, data, settled, tick

ROOT = Path(__file__).resolve().parents[1]
READS = {"r_round_ms", "r_agg_ms", "r_dec_ms", "r_base_ms", "r_l1_ms", "r_bal_ms", "clock_ms"}
ALL_READS = READS | {"r_sim_ms", "r_nonce_ms", "r_cid_ms"}
SIG = {"0xfeaf968c": "round", "0x245a7bfc": "agg", "0x313ce567": "dec"}


def name_of(method, p):
    if method == "eth_call":
        return "l1" if p[0]["to"] == mt.GAS_ORACLE else SIG[p[0]["data"]]
    return method


class Real:
    """本物の時計（Api の T0 からの時刻に直す）。"""

    def __init__(self):
        self.t0 = time.time()

    t = property(lambda s: T0 + time.time() - s.t0)


@pytest.fixture
def money(tmp_path, monkeypatch):
    """帳簿・番号・記録を、空の置き場所に向ける。"""
    monkeypatch.setattr(ai_live, "LEDGER", tmp_path / "led.json")
    monkeypatch.setattr(ai_live, "_NONCE", {})
    monkeypatch.setenv("QD_NONCE_DIR", str(tmp_path / "n"))
    monkeypatch.setattr(ai_live, "rpc", lambda chain, me, p, timeout=0: hex(6))        # decimals()
    monkeypatch.setattr(ai_live, "_token_usd", lambda *a: 1.0)
    monkeypatch.setattr(mt, "_ARM", {"th": None, "quiet": {}, "done": {}})
    return tmp_path


@pytest.fixture
def fly(money, monkeypatch):
    """本物の糸と本物の時計で fire を動かす。送る所（volley）は、呼ばれた印だけ残す。"""
    went = []
    monkeypatch.setattr(mt, "volley", lambda api, chain, to, d, signer, p, block, due, nonce, cid, row, jobs, ms: went.append({"nonce": nonce, "cid": cid, "p": p, "booked": ai_live.ledger()[1]["loss_usd"]}))

    def go(cls=Api, it=None, **kw):
        a = cls(money, Real(), **kw)
        a.timed = ai_live.timed
        return a, mt.fire(a, E, BOT, it or tick(), "signer", LIM), went
    return go


# ---------------- 同時の読み取り ----------------

def test_reads_are_in_flight_together_and_only_the_simulation_waits(fly):
    """順番に聞いていたら、待ち合わせ（Barrier）が時間切れになって送らない。"""
    log, alone = [], ("eth_simulateV1", "qd_newHead")

    class Together(Api):
        gate = {"reads": threading.Barrier(6), "numbers": threading.Barrier(2)}

        def rpc(self, chain, method, p, timeout=0):
            n = name_of(method, p)
            g = "numbers" if n in ("eth_getTransactionCount", "eth_chainId") else None if n in alone else "reads"
            log.append(("始め", n))
            if g:
                self.gate[g].wait(3)
            r = super().rpc(chain, method, p, timeout)
            log.append(("終わり", n))
            return r
    _, row, went = fly(Together)
    assert "skipped" not in row and len(went) == 1, row
    at = {x: i for i, x in enumerate(log)}
    first, last = {"round", "agg", "dec", "l1", "eth_getBlockByNumber", "eth_getBalance"}, ("eth_getTransactionCount", "eth_chainId")
    assert {n for _, n in log} == first | {*alone, *last} and len(log) == 20      # 聞くのは、前と同じ 9 つ（と、中継が自分で答える時計）を 1 回ずつ
    assert all(at[("始め", "eth_simulateV1")] > at[("終わり", n)] for n in ("round", "agg", "dec"))      # 試算は、値段の口の答えを使う
    assert at[("始め", "qd_newHead")] > max(at[("終わり", n)] for n in first | {"eth_simulateV1"}) and all(at[("始め", n)] > at[("終わり", "qd_newHead")] for n in last)
    assert ALL_READS <= set(row["ms"]) and row["plan_ms"] <= row["ready_ms"] < 3000


def test_the_relay_mark_is_only_on_the_reads(money, monkeypatch):
    """本物の ai_live.rpc と timed を通す：速い所へ同時に聞く印は読み取りだけに付き、署名・送信・ほかの糸には移らない。"""
    fake, seen, signed = Api(money, Real()), [], []

    class Answer:
        def __init__(self, r):
            self.r = r

        def json(self):
            return {"result": self.r}

    def post(url, json=None, headers=None, timeout=0):  # noqa: A002
        seen.append((json["method"], headers.get("X-QD-Race"), url))
        r = "0x01" if json["method"] == "eth_sendRawTransaction" else [] if json["method"] == "eth_getLogs" else fake.rpc("base", json["method"], json["params"])
        return Answer(r)
    monkeypatch.undo()
    monkeypatch.setattr(ai_live.requests, "post", post)
    for k, v in {"LEDGER": money / "led.json", "_NONCE": {}, "OUT": money / "ai_live.json", "KILL": money / "KILL", "SWITCH": money / "SWITCH", "native_usd": lambda c: 1575.0, "_token_usd": lambda *a: 1.0,
                 "_DEC": {("base", USDC): 6}, "chain_busy": lambda c: False, "others_loss": lambda: 0.0, "wait_receipt": lambda *a: None}.items():
        monkeypatch.setattr(ai_live, k, v)
    monkeypatch.setenv("QD_NONCE_DIR", str(money / "n"))
    monkeypatch.setattr(ai_live, "raw_tx", lambda cid, nonce, *a: signed.append((nonce, bool(getattr(ai_live._FAST, "on", False)))) or "0x%x" % nonce)
    monkeypatch.setattr(mt, "_ARM", {"th": None, "quiet": {}, "done": {}})
    row = mt.fire(ai_live, E, BOT, tick(block=H0 + 15), "signer", LIM)
    assert "skipped" not in row and "broke" not in row and 0 < len(row["txs"]) <= 26, row
    reads = [m for m, race, _ in seen if race]
    assert sorted(reads[:10]) == sorted(["eth_call"] * 4 + ["eth_getBlockByNumber", "eth_getBalance", "qd_newHead", "eth_simulateV1", "eth_getTransactionCount", "eth_chainId"])
    assert set(reads[10:]) == {"eth_feeHistory"} and len(reads) == 10 + 14
    assert {race for m, race, _ in seen if m == "eth_sendRawTransaction"} == {None} and sorted(n for n, _ in signed) == [x["nonce"] for x in row["txs"]] == list(range(7, 7 + len(signed))) and not any(on for _, on in signed)
    assert {url for *_, url in seen} == {ai_live.RELAY + "base"}
    gate = threading.Barrier(8)
    probe = list(mt.POOL.map(lambda _: (gate.wait(5), bool(getattr(ai_live._FAST, "on", False)))[1], range(8)))      # 印を付けた糸も、終わったら外れている
    assert not any(probe) and not getattr(ai_live._FAST, "on", False)


@pytest.mark.parametrize("how", ["error", "none"])
@pytest.mark.parametrize("what", ["round", "agg", "dec", "l1", "eth_getBlockByNumber", "eth_getBalance", "qd_newHead", "eth_simulateV1", "eth_getTransactionCount", "eth_chainId"])
def test_one_missing_answer_stops_everything(fly, money, what, how):
    class Hole(Api):
        def rpc(self, chain, method, p, timeout=0):
            if name_of(method, p) == what:
                if how == "error":
                    raise RuntimeError("読めない")
                return None
            return super().rpc(chain, method, p, timeout)
    a, row, went = fly(Hole)
    assert went == [] and row["txs"] == [] and row["skipped"], row
    assert not (money / "led.json").exists() and not a.sent and mt._ARM["quiet"] == {}      # 帳簿にも書かない・いつもの送信も止めたままにしない


def test_the_nonce_is_read_only_after_the_normal_sends_are_stopped(fly):
    """止める前の番号は 7、止めた後は 9（間に 2 本入った）。使うのは 9。"""
    log = []

    class Moves(Api):
        def chain_busy(self, chain):
            log.append(("busy", ai_live.burst_quiet("base")))
            return False

        def rpc(self, chain, method, p, timeout=0):
            if method == "eth_getTransactionCount":
                assert p == [self.OWNER, "pending"]
                log.append(("nonce", ai_live.burst_quiet("base")))
                return hex(9 if mt.quiet("base") else 7)
            if method == "eth_simulateV1":
                log.append(("sim", ai_live.burst_quiet("base")))
            return super().rpc(chain, method, p, timeout)
    _, row, went = fly(Moves)
    assert [w["nonce"] for w in went] == [9] and went[0]["cid"] == 8453, row
    assert log[:3] == [("sim", False), ("busy", True), ("nonce", True)] and [x for x, _ in log].count("nonce") == 1
    assert went[0]["booked"] == pytest.approx(row["held_usd"]) and row["held_usd"] > 0      # 送る前に、最悪の額が帳簿に書いてある


def test_notices_that_stop_while_checking_are_seen(fly):
    """ブロックの時計は、前と同じく確かめ（plan）の後に見る。読み取りと一緒に先に見ると、確かめの間に知らせが止まっても気づけない。"""
    class Stops(Api):
        def rpc(self, chain, method, p, timeout=0):
            r = super().rpc(chain, method, p, timeout)
            if method == "eth_simulateV1":
                self.k["stale"] = 3
            return r
    _, row, went = fly(Stops)
    assert went == [] and "知らせが古い" in row["skipped"] and row["expected_usd"] == 7.5


def test_a_send_that_started_before_the_stop_is_not_overlapped(fly):
    class Busy(Api):
        def rpc(self, chain, method, p, timeout=0):
            assert method != "eth_getTransactionCount"
            return super().rpc(chain, method, p, timeout)
    _, row, went = fly(Busy, busy=True)
    assert went == [] and "いつもの送信の結果" in row["skipped"]


def test_the_permitted_amounts_are_the_same():
    assert (mt.SCENE_USD, mt.DAY_USD, mt.STOP_USD, mt.WIN) == (1.0, 3.0, 3.0, 0.2) and mt.SHOTS[0] == SHAPE
    assert (mt.LATE_SEC, mt.SIGN_SEC, mt.FEE_SEC, mt.BLOCK_SEC, mt.LAND, mt.JOBS_MAX, mt.JOB_GAS_MAX, mt.WAITING, mt.TIP_LOW, mt.TIP_MAX, mt.MISS_ROOM, mt.L1_USD, mt.L1_ROOM) == \
        (0.2, 0.15, 0.1, 0.2, 2, 4, 2_500_000, 16, 1_200_000, 20_000_000, 1.3, 0.001, 1.5)
    assert mt.MOON_TIMED == {E: {"chain": "base", "kind": "tick", "contract": C}}


def test_a_different_day_of_the_same_numbers_gives_the_same_plan(money, monkeypatch):
    """同時に聞いても、使う数字と出す形は前と同じ（12-29 の版で計算した値）。"""
    a = Api(money, Clock())
    p = mt.plan(a, E, BOT, tick()["timed"], tick()["data"], LIM)
    miss, full = int((60_000 + 17_000) * 1.3), 2_000_000 + 2_000_000 // 63 + 60_000
    top = 7_500_000 + mt.TIP_MAX
    assert (p["n"], p["shots"], p["gas"], p["top"]) == (26, SHAPE, miss + full + 60_000, top) and p["usd"] == 7.5 and p["p"] == 0.4
    assert p["worst"] == pytest.approx((26 * miss + full) * top / 1e18 * 1575 + 26 * 0.001)


# ---------------- 送らない練習 ----------------
FORBIDDEN = ("raw_tx", "save_ledger", "nonce_note", "wait_receipt", "fee_paid_usd", "jload_strict", "send_tx", "cached_signer", "hold_add")


def scene(**kw):
    """単位が成績表に置く、作り物の場面（番号は古い）。"""
    return {"at": T0, "chain": "base", "sym": "AERO", "drop": 0.0055, "people": 1, "usd": 7.5, "p": 0.4, "proxy": PF, "answer": int(39 * 10 ** 6 * 0.9945), "data": data(after=RID - 3), **kw}


@pytest.fixture
def dry(money, monkeypatch):
    """練習が触ってはいけないものを 1 つでも呼んだら、印（touched）を残して落ちる。時計はまね。"""
    touched, before = [], None

    def trap(name):
        def f(*a, **k):
            touched.append(name)
            raise AssertionError(f"練習が {name} を呼んだ")
        return f

    class Strict(Api):
        def rpc(self, chain, method, p, timeout=0):
            if method not in mt.Dry.METHODS:
                trap(method)()
            self.calls.append(name_of(method, p))
            self.clock.t += self.slow
            return super().rpc(chain, method, p, timeout)
        calls, slow = None, 0.0
    for n in ("book", "volley", "replies", "settle", "outcome", "fire", "arm", "_quiet_receipt"):
        monkeypatch.setattr(mt, n, trap("moon_timed." + n))
    ck = Clock()
    monkeypatch.setattr(mt, "time", ck)
    sync = type("P", (), {"submit": lambda _s, f, *a, **k: settled(f, *a, **k)})()
    monkeypatch.setattr(mt, "DRY_POOL", sync)
    monkeypatch.setattr(mt, "POOL", type("X", (), {"submit": trap("POOL（本物の場面の席）"), "map": trap("POOL（本物の場面の席）")})())

    def go(src=None, lim=LIM, to=BOT, cls=Strict, slow=0.0, **kw):
        nonlocal before
        a = cls(money, ck, **kw)
        a.calls, a.slow, a.timed = [], slow, ai_live.timed
        for n in FORBIDDEN:
            setattr(a, n, trap(n))
        before = copy.deepcopy({k: dict(v) if isinstance(v, dict) else None for k, v in mt._ARM.items()})
        files = {x for x in money.rglob("*") if x.is_file()}
        row = mt.practice(a, E, to, scene() if src is None else src, lim)
        assert touched == [] and {k: dict(v) if isinstance(v, dict) else None for k, v in mt._ARM.items()} == before
        assert {x.name for x in money.rglob("*") if x.is_file()} - {x.name for x in files} <= {"ai_live_moon.json", "SWITCH"} and not (money / "led.json").exists() and ai_live._NONCE == {}
        return a, row
    go.touched, go.Strict, go.clock = touched, Strict, ck
    return go


def saved(tmp):
    return json.loads((tmp / "ai_live_moon.json").read_text(encoding="utf-8"))


def test_practice_goes_to_the_moment_before_signing_and_touches_nothing(dry, money):
    a, row = dry()
    assert row["ok"] is True and "why" not in row and "no_scene" not in row, row
    assert (row["n"], row["expected_usd"], row["sym"], row["drop"], row["people"], row["p"]) == (26, 7.5, "AERO", 0.0055, 1, 0.4) and 0 < row["worst_usd"] <= mt.SCENE_USD
    assert ALL_READS | {"r_tips41_ms", "r_tips42_ms"} == set(row["ms"]) and row["known"] == -3 and row["tips"] == 8      # 手数料の履歴とチップの計算まで通っている
    assert (row["need_blocks"], row["need_blocks_all"]) == (4, 7) and row["ready_ms"] == 0
    assert a.sent == [] and a.calls.count("eth_simulateV1") == 1 and a.calls.count("eth_getTransactionCount") == 1
    d = saved(money)
    assert d["practice"] == [row] and "rows" not in d and "total" not in d      # 本物の場面の記録とは別の項目
    sent = decode(["address", "uint256", mt.JOBS], bytes.fromhex(a.sims[0][0]["calls"][0]["data"][10:]))
    assert sent[1] == RID                                         # 番号だけを、いまの番号に合わせて組み直している
    assert a.sims[0][0]["calls"][0]["to"] == BOT and list(a.sims[0][1]["stateOverrides"])


def test_the_chance_of_the_unit_goes_through_the_practice_too(dry):
    """見込みは、本物と同じく小さい方。成績表に無ければ 0.1 までしか見ない。"""
    for p, used in ((0.1, 0.1), (0.9, 0.4), (None, 0.1), ("0.4", 0.1)):
        _, row = dry(scene(p=p))
        assert row["ok"] and row["p"] == used, (p, row)
    _, row = dry(scene(p=0.1), usd=1.0)
    assert row["ok"] is False and "起きる見込み 0.10" in row["why"] and "p" not in row


def test_practice_uses_the_same_functions_as_the_real_scene(dry, monkeypatch):
    used = []
    for n in ("plan", "reads", "ahead", "jobs_of", "simulate", "shots", "numbers", "ask_tips", "take_tips", "ladder", "clock", "rewards"):
        real = getattr(mt, n)
        monkeypatch.setattr(mt, n, lambda *a, _n=n, _f=real, **k: used.append(_n) or _f(*a, **k))
    _, row = dry()
    assert row["ok"] and set(used) == {"plan", "reads", "ahead", "jobs_of", "simulate", "shots", "numbers", "ask_tips", "take_tips", "ladder", "clock", "rewards"}
    assert used.index("plan") < used.index("numbers") < used.index("ask_tips") < used.index("ladder")


def test_dry_reaches_only_what_it_may_read():
    d = mt.Dry(ai_live)
    names = [n for n in dir(ai_live) if not n.startswith("__")]
    open_ = {n for n in names if _ok(lambda: getattr(d, n))}
    assert open_ == set(mt.Dry.NAMES) | {"rpc"} and {"raw_tx", "save_ledger", "nonce_note", "send_tx", "cached_signer", "KILL", "SWITCH", "hold_add", "jsave", "requests"} <= set(names) - open_
    for m in ("eth_sendRawTransaction", "eth_sendRawTransactionSync", "eth_sendTransaction", "eth_sign", "eth_sendBundle", "eth_getLogs"):
        with pytest.raises(RuntimeError, match="練習では使えない"):
            d.rpc("base", m, [])
    assert d.pool is mt.DRY_POOL is not mt.POOL


def _ok(f):
    try:
        f()
        return True
    except RuntimeError:
        return False


@pytest.mark.parametrize("src,why", [({}, "まだ場面を置いていない"), ({"at": T0, "none": "どの値段を 9% まで下げても、割れて取れる人がいない"}, "割れて取れる人がいない"), (None, "古い"), ("x", "まだ場面を置いていない")])
def test_without_a_scene_the_other_steps_are_still_measured(dry, src, why):
    a, row = dry(scene(at=T0 - mt.SCENE_OLD_SEC - 1) if src is None else src)
    assert why in row["no_scene"] and row["ok"] is False and a.sims == []
    assert READS | {"r_nonce_ms", "r_cid_ms", "r_tips41_ms", "r_tips42_ms"} == set(row["ms"]) and row["tips"] == 8 and "ready_ms" in row and "need_blocks" not in row      # 試算を測っていないので、間に合うかは出さない


def test_a_refused_scene_keeps_the_reason_and_goes_on(dry):
    for kw, why in (({"usd": 0.05}, "期待純利益"), ({"done": (0, 0, 0)}, "1 人も取れない"), ({"token": "0x" + "77" * 20}, "閉じ込め"), ({"bal": 0}, "残高不足"), ({"base": 10 ** 9}, "上限に収まらない"), ({"stale": 3}, "知らせが古い")):
        _, row = dry(**kw)
        assert row["ok"] is False and why in row["why"], (why, row)
        assert "r_nonce_ms" in row["ms"] and row["need_blocks"] >= 4
    _, row = dry(scene(answer=int(39 * 10 ** 6 * 0.89)))
    assert "離れすぎ" in row["why"] and "need_blocks" not in row      # 試算まで行かなかった時は、間に合うかを出さない
    _, row = dry(to=None)
    assert "契約が、まだ置かれていない" in row["no_scene"]


def test_practice_stops_when_a_real_scene_arrives(dry, monkeypatch):
    class Arrives(dry.Strict):
        def rpc(self, chain, method, p, timeout=0):
            r = super().rpc(chain, method, p, timeout)
            if method == "eth_simulateV1":
                self.late = True
            return r
        late = False

        def chain_busy(self, chain):
            return self.late
    a, row = dry(cls=Arrives)
    assert "途中でやめた" in row["why"] and row["ok"] is False and "eth_getTransactionCount" not in a.calls and "eth_feeHistory" not in a.calls
    mt._ARM["done"]["x"] = dry.clock.t + 5 - mt.REST_SEC      # 60 秒以内に、本物の場面を受けていた
    a, row = dry()
    assert "途中でやめた" in row["why"] and a.calls == ["round"]      # 最初の読み取りの後、何も聞かない
    mt._ARM["done"].clear()


def test_scene_near_reads_the_same_marks_as_the_real_road(money):
    now = time.time()
    assert not mt.scene_near("base", now)
    mt._ARM["done"][(E, PF, 5)] = now - 59
    assert mt.scene_near("base", now) and not mt.scene_near("base", now + 2)
    mt._ARM["done"].clear()
    mt._ARM["quiet"]["base"] = now + 1
    assert mt.scene_near("base", now) and not mt.scene_near("base", now + 2)
    mt._ARM["quiet"].clear()
    stop = threading.Event()
    mt._ARM["th"] = threading.Thread(target=stop.wait, daemon=True)
    mt._ARM["th"].start()
    assert mt.scene_near("base", now)
    stop.set()
    mt._ARM["th"].join(5)
    assert not mt.scene_near("base", now)


def test_the_practice_mark_can_never_be_sent(fly, money):
    it = tick(practice=True)
    ok = {E: 1, C: 1, "_moon_timed": "sha256:" + mt.VERSION}
    a, row, went = fly(it=it)
    assert went == [] and "練習の場面は送らない" in row["skipped"] and a.sims == [] and not (money / "led.json").exists()
    assert "許していない" in mt.arm(a, E, BOT, it, lambda: 1 / 0, LIM, time.time(), ok) and mt._ARM["done"] == {} and mt._ARM["th"] is None


@pytest.mark.parametrize("phase", [0.0, 0.07, 0.13, 0.199])
@pytest.mark.parametrize("sim,nonce", [(0.0, 0.0), (0.147, 0.073), (0.3, 0.15), (0.52, 0.08), (0.9, 0.3)])
def test_need_blocks_is_enough_for_the_real_scene(money, monkeypatch, phase, sim, nonce):
    """練習が書く「何ブロック前に届いていれば間に合ったか」で本物の fire を動かすと、必ず間に合う（ブロックのどの途中で届いても）。"""
    class Slow(Api):
        def rpc(self, chain, method, p, timeout=0):
            self.clock.t += {"eth_simulateV1": sim, "eth_getTransactionCount": nonce}.get(method, 0.0)
            return super().rpc(chain, method, p, timeout)
    monkeypatch.setattr(mt, "POOL", type("P", (), {"map": staticmethod(map), "submit": lambda _s, f, *a, **k: settled(f, *a, **k)})())
    need = mt.need_blocks(sim + nonce)
    for n, all_ in ((need, False), (need + 3, True)):
        ck = Clock()
        ck.t += phase
        monkeypatch.setattr(mt, "time", ck)
        monkeypatch.setattr(ai_live, "LEDGER", money / f"led{n}.json")
        a = Slow(money, ck)
        row = mt.fire(a, E, BOT, tick(block=H0 + n), "signer", LIM)
        assert "skipped" not in row and [x["offset"] for x in row["txs"]].count(0) == SHAPE[0] and (not all_ or len(a.sent) == 26), (n, row)
    assert mt.need_blocks(0.24) == 5 and mt.need_blocks(0.66) == 8


def test_records_do_not_erase_each_other(dry, money, monkeypatch):
    a, _ = dry()
    f = a.OUT.with_name("ai_live_moon.json")
    f.write_text(json.dumps({"total": {"scenes": 1}, "rows": [{"unit": E}], "practice": [{"i": i} for i in range(70)], "practice_rest": {"why": "x"}}), encoding="utf-8")
    dry()
    d = saved(money)
    assert d["total"] == {"scenes": 1} and d["rows"] == [{"unit": E}] and len(d["practice"]) == 60 and d["practice"][0] == {"i": 11} and d["practice"][-1]["ok"] and d["practice_rest"] == {"why": "x"}


def test_a_real_scene_keeps_the_practice_records(fly, money):
    (money / "ai_live_moon.json").write_text(json.dumps({"practice": [{"i": 1}]}), encoding="utf-8")
    _, row, went = fly()
    d = saved(money)
    assert len(went) == 1 and d["practice"] == [{"i": 1}] and len(d["rows"]) == 1 and d["rows"][0]["ms"].keys() >= ALL_READS and d["total"]["scenes"] == 1


def test_two_threads_writing_the_record_lose_nothing(money):
    a = Api(money, Clock())

    def add(key):
        for i in range(25):
            mt.keep(a, lambda old: {key: (old.get(key) or []) + [i]})
    ths = [threading.Thread(target=add, args=(k,)) for k in ("rows", "practice")]
    [t.start() for t in ths]
    [t.join(20) for t in ths]
    d = saved(money)
    assert d["rows"] == d["practice"] == list(range(25))


def test_practice_with_real_threads_uses_its_own_seats(money, monkeypatch):
    who = set()

    class Seats(Api):
        def rpc(self, chain, method, p, timeout=0):
            who.add(threading.current_thread().name)
            time.sleep(0.02)
            return super().rpc(chain, method, p, timeout)
    monkeypatch.setattr(mt, "CACHE_SEC", 0.0)
    pool = ThreadPoolExecutor(8, thread_name_prefix="dry")
    monkeypatch.setattr(mt, "DRY_POOL", pool)
    monkeypatch.setattr(mt, "POOL", None)      # 本物の場面の席を使えば落ちる
    a = Seats(money, Real())
    a.timed = ai_live.timed
    row = mt.practice(a, E, BOT, scene(at=time.time()), LIM)
    assert row["ok"] and row["tips"] and row["ready_ms"] >= 60 and ALL_READS <= set(row["ms"]), row      # 3 往復 × 20 ms
    assert {n.split("_")[0] for n in who - {threading.current_thread().name}} == {"dry"}


# ---------------- 送る係の側：いつ練習するか ----------------
@pytest.fixture
def calm(money, monkeypatch):
    """何も起きていない時（成績表は新しく、警報は無い）。"""
    now = time.time()
    files = [money / n for n in ("fast.json", "fast2.json", "ds.json")]
    for f in files[1:]:
        f.write_text(json.dumps({"updated": int(now), "alert": {"crash": False, "chains": {}}, "board": {}}), encoding="utf-8")
    files[0].write_text(json.dumps({"updated": int(now), "alert": {"crash": False, "why": "", "chains": {"polygon": "x"}}, "board": {}}), encoding="utf-8")
    for k, v in {"ALARM_FILES": files, "OUT": money / "ai_live.json", "KILL": money / "KILL", "REG": money / "reg.json", "INTENTS_DIR": money / "intents", "SB": [files[2]], "BURST": {}, "_WAIT": {},
                 "_MOON": {"th": None, "go": 0.0, "at": 0.0, "why": "", "why_at": 0.0}, "chain_busy": lambda c: False, "load_limits": lambda: LIM, "PRACTICE_GAP_SEC": 0}.items():
        monkeypatch.setattr(ai_live, k, v)
    (money / "reg.json").write_text(json.dumps({C: {"base": BOT}}), encoding="utf-8")
    ran = []
    monkeypatch.setattr(mt, "practice", lambda api, unit, to, src, lim: ran.append((unit, to, src, lim)))
    return now, files, ran


def board(f, now, latest, alert=None):
    f.write_text(json.dumps({"updated": int(now), "alert": alert or {}, "board": {E: {"last_ok": now, "latest": latest}}}), encoding="utf-8")


def test_calm_time_runs_the_practice_with_the_unit_scene(calm):
    now, files, ran = calm
    board(files[2], now, {"practice_timed": {"sym": "AERO", "data": "0x1"}, "practice": {"chain": "base"}})
    assert ai_live.moon_practice(now) is True and ran == [(E, BOT, {"sym": "AERO", "data": "0x1"}, LIM)] and ai_live._MOON["at"] == now
    assert ai_live.practice_input_of(E) == {"chain": "base"}      # ほかの単位の練習が読む項目は、前のまま


def test_it_rests_while_anything_real_may_happen(calm, money, monkeypatch):
    now, files, ran = calm

    def rests(word):
        ai_live._MOON.update(why="", why_at=0.0)
        assert ai_live.moon_practice(now) is False and ran == [] and ai_live._MOON["at"] == 0.0
        d = saved(money)
        assert word in d["practice_rest"]["why"] and "practice" not in d, d
    (money / "KILL").write_text("")
    rests("停止スイッチ")
    (money / "KILL").unlink()
    with monkeypatch.context() as m:
        m.setattr(ai_live, "chain_busy", lambda c: c == "base")
        rests("いつもの送信")
    mt._ARM["quiet"]["base"] = now + 5
    rests("いつもの送信")
    mt._ARM["quiet"].clear()
    board(files[2], now, {"intents": [{"chain": "base", "data": "0x12"}]})
    rests("依頼がある")
    board(files[2], now, {})
    mt._ARM["done"][(E, PF, 1)] = now - 30
    rests("本物の場面")
    mt._ARM["done"].clear()
    for a, word in (({"crash": True, "why": "3 チェーンで値段が動いた"}, "値段が動いた"), ({"crash": False, "chains": {"base": "fb_x に機会"}}, "fb_x に機会")):
        board(files[1], now, {}, a)
        rests(word)
    board(files[1], now, {}, {})
    assert ai_live.moon_rest("base", now) is None
    for f in files:
        f.write_text(json.dumps({"updated": int(now) - ai_live.ALARM_OLD_SEC - 1, "alert": {}}), encoding="utf-8")
    rests("警報が読めない")
    for f in files:
        f.unlink()
    rests("警報が読めない")


def test_the_rest_reason_is_written_only_when_it_changes(calm, monkeypatch):
    now, _, ran = calm
    wrote = []
    monkeypatch.setattr(mt, "keep", lambda api, make: wrote.append(make({})["practice_rest"]["why"]))
    why = ["a"]
    monkeypatch.setattr(ai_live, "moon_rest", lambda c, n: why[0])
    for t in (0, 45, 90):
        ai_live.moon_practice(now + t)
    why[0] = "b"
    ai_live.moon_practice(now + 135)
    ai_live.moon_practice(now + 180)
    ai_live.moon_practice(now + 135 + ai_live.MOON_PRACTICE_SEC)
    assert wrote == ["a", "b", "b"] and ran == []


def test_ten_minutes_apart_one_at_a_time_and_nobody_waits(calm, monkeypatch):
    _, _, ran = calm
    go, started = threading.Event(), []
    monkeypatch.setattr(ai_live, "moon_practice", lambda: (started.append(1), go.wait(10)))
    t = time.time()
    ai_live.moon_practice_start()
    ai_live.moon_practice_start()      # 前のものが終わっていない
    assert time.time() - t < 1.0       # 始めるだけで、終わりを待たない（ほかの 2 単位の練習を遅らせない）
    go.set()
    first = ai_live._MOON["th"]
    first.join(5)
    ai_live._MOON["at"] = time.time() - ai_live.MOON_PRACTICE_SEC + 30
    ai_live.moon_practice_start()      # まだ 10 分たっていない
    assert ai_live._MOON["th"] is first and len(started) == 1
    ai_live._MOON["at"] -= 31
    ai_live.moon_practice_start()
    assert ai_live._MOON["th"] is not first
    ai_live._MOON["th"].join(5)
    assert len(started) == 2


def test_the_other_practices_come_first_and_errors_do_not_mix(money, monkeypatch):
    """割引買い（Moonwell のちょうど間）→ ほかの 2 単位 → 直前から、の順。どれが落ちても、残りは決まった時刻に始まる。"""
    log, now = [], [1000.0]

    class Stop(BaseException):
        pass

    def nap(s):
        if len(log) >= 6:
            raise Stop
        now[0] += s
    monkeypatch.setattr(ai_live, "time", type("T", (), {"sleep": staticmethod(nap), "time": staticmethod(lambda: now[0])}))
    monkeypatch.setattr(ai_live, "KILL", money / "KILL")
    monkeypatch.setattr(ai_live, "burst_quiet", lambda c, now=None: False)
    for name, word in (("practice_stock_once", "割引買い"), ("practice_once", "ほかの 2 単位"), ("moon_practice_start", "直前から")):
        monkeypatch.setattr(ai_live, name, lambda w=word: log.append((w, now[0] - 1000)) or 1 / 0)
    with pytest.raises(Stop):
        ai_live._practice_loop()
    sec = ai_live.PRACTICE_SEC
    assert log == [("割引買い", sec / 2), ("ほかの 2 単位", sec), ("直前から", sec), ("割引買い", sec * 1.5), ("ほかの 2 単位", sec * 2), ("直前から", sec * 2)]


def test_the_stock_practice_can_see_that_this_one_is_running(calm, monkeypatch):
    """割引買いの練習は、この練習が動いている間だけ休む。止まったままの糸が、ほかの練習をずっと止めることはない。"""
    go = threading.Event()
    assert not ai_live.moon_running(time.time())
    monkeypatch.setattr(ai_live, "moon_practice", lambda: go.wait(10))
    ai_live.moon_practice_start()
    t = time.time()
    assert ai_live.moon_running(t) and ai_live.moon_running(t + ai_live.PRACTICE_SEC / 2) and not ai_live.moon_running(t + ai_live.PRACTICE_SEC + 1)
    go.set()
    ai_live._MOON["th"].join(5)
    assert not ai_live.moon_running(time.time())


# ---------------- 単位の側：作り物の場面 ----------------
WETH_PF = "0x50015f8b17fb2c290dde41fdc246ed0dcee93a8b"


@pytest.fixture
def calm_unit(chain, monkeypatch):  # noqa: F811
    """1 ETH を担保に 1,550 USDC を借りた人（いまの値段 2,000 ドルでは割れていない。1,937.5 ドルで割れる。境目の 0.5% 手前から試す）。先回りの仕事は無い。"""
    old = chain.pw
    for d in (chain.new, chain.rid, chain.upd):
        d[WETH_PF] = d.pop(old)
    chain.pw = WETH_PF
    st, _ = _next(chain, monkeypatch, lead=70)
    monkeypatch.setattr(u, "WATCH_SEC", 0.0)
    u.REHEARSE.update(job=None, routes={})
    u.__dict__.pop("RUNNER_CTX", None)
    yield chain, st
    u.__dict__.pop("RUNNER_CTX", None)
    u.REHEARSE.update(job=None, routes={})


def test_the_unit_makes_a_scene_by_deepening_only_the_price(calm_unit):
    chain, st = calm_unit  # noqa: F811
    keep = copy.deepcopy(st)
    r = u.rehearse(st)
    assert (r["sym"], r["drop"], r["people"], r["proxy"], r["answer"], r["chain"], r["p"]) == ("WETH", 0.03, 1, WETH_PF, 1940 * 10 ** 8, "base", 0.7), r      # 1〜2% では割れず、3% で割れる
    pf, after, jobs = decode(["address", "uint256", u.JOBS], bytes.fromhex(r["data"][10:]))
    assert (pf, after, len(jobs)) == (WETH_PF, chain.rid[WETH_PF], 1) and jobs[0][:4] == (0, chain.mu, chain.mw, chain.bob) and jobs[0][6] > 1 and r["data"][:10] == mt.ENTRY
    assert {x["code"] for x in chain.stubs} == {u.feed_stub(chain.rid[WETH_PF] + 1, 1940 * 10 ** 8, chain.t, 8)}
    assert st == keep and "timed" not in r and "intents" not in r and abs(r["at"] - time.time()) < 5 and len(chain.sims) == 1
    json.dumps(r)


def test_the_unit_says_so_when_nobody_can_break(calm_unit, monkeypatch):
    chain, st = calm_unit  # noqa: F811
    st["pos"][chain.bob][chain.mu] = [0, 1400 * 10 ** 6]      # 12.5% 下がらないと割れない
    st["seen"][chain.bob] = [time.time(), 1600.0, 1400.0]
    assert "割れて取れる人がいない" in u.rehearse(st)["none"] and chain.sims == []
    st["pos"][chain.bob][chain.mu] = [0, 1550 * 10 ** 6]
    st["seen"][chain.bob] = [time.time(), 1600.0, 1550.0]
    chain.cash[chain.mw] = 0                                  # 担保の市場に現金が無い
    assert "割れて取れる人がいない" in u.rehearse(st)["none"] and chain.sims == []
    chain.cash[chain.mw] = 100 * E18
    chain.err = {"code": 3, "message": "execution reverted"}
    r = u.rehearse(st)
    assert "試算が 1 つも通らない" in r["none"] and "data" not in r and 0 < len(chain.sims) <= u.TRY_MAX


def test_routes_read_for_the_scene_stay_out_of_the_watch(calm_unit, monkeypatch):
    chain, st = calm_unit  # noqa: F811
    asked = []
    monkeypatch.setattr(u, "find_routes", lambda a, b: asked.append((a, b)) or [[[A(0x9001), 0, b]]])
    st["routes"] = {}
    assert u.rehearse(st)["people"] == 1 and u.rehearse(st)["people"] == 1
    assert asked == [(u.WETH.lower(), u.USDC.lower())] and st["routes"] == {}      # 1 度読んだら覚える。見張りの状態には入れない


def step_until_scene(st):
    for _ in range(200):
        r = u.step(st)
        if "practice_timed" in r:
            return r
        time.sleep(0.01)
    raise AssertionError("場面が置かれない")


def test_the_scene_goes_to_the_board_and_never_into_the_requests(calm_unit, tmp_path, monkeypatch):
    chain, st = calm_unit  # noqa: F811
    st["practice_t"] = 0
    r = step_until_scene(st)
    assert r["practice_timed"]["people"] == 1 and "intents" not in r and (r["opportunities"], r["positive"], r["sim_positive_step"], r["est_net_usd"], r["errors"]) == (0, 0, 0, 0.0, 0)
    assert abs(st["practice_t"] - time.time()) < 5 and u.REHEARSE["job"] is None
    for _ in range(3):
        assert "practice_timed" not in u.step(st) and u.REHEARSE["job"] is None      # REHEARSE_SEC たつまで作り直さない
    json.dumps(st)
    monkeypatch.setattr(R, "INTENTS_DIR", tmp_path / "intents")
    sb = {"runs": 0, "totals": {}, "latest": {}}
    for res in (r, u.step(st)):      # 次の回も、置いた場面は成績表に残り、依頼は空のまま
        res = R.sanitize(E, ROOT / "bots" / E, res)
        R.merge(sb, res)
        R.write_intents(E, res, time.time(), {"base": 1})
        assert json.loads((tmp_path / "intents" / f"{E}.json").read_text(encoding="utf-8"))["intents"] == []
        assert "intents" not in sb["latest"] and sb["latest"]["practice_timed"] == r["practice_timed"]
    f = tmp_path / "sb.json"
    f.write_text(json.dumps({"updated": 1, "board": {E: {"last_ok": time.time(), **sb}}}), encoding="utf-8")
    monkeypatch.setattr(ai_live, "SB", [f])
    monkeypatch.setattr(ai_live, "INTENTS_DIR", tmp_path / "intents")
    b = ai_live.board()
    assert not (b[E]["latest"].get("intents") or []) and not ai_live._hot(b, E, time.time()) and ai_live.practice_input_of(E, "practice_timed") == r["practice_timed"]
    src = (ROOT / "live" / "ai_live.py").read_text(encoding="utf-8")
    assert src.count('"practice_timed"') == 1 and '"practice_timed"' in src[src.index("def moon_practice("):src.index("def _moon_practice_bg(")]      # 読むのは練習だけ


def test_the_unit_rests_during_an_alarm_and_a_real_look_ahead(calm_unit, monkeypatch):
    chain, st = calm_unit  # noqa: F811
    made = []
    monkeypatch.setattr(u, "rehearse", lambda s: made.append(1) or {"at": 1, "none": "x"})
    st["practice_t"] = 0
    u.RUNNER_CTX = {"alert": True}
    u.step(st)
    u.RUNNER_CTX = {"alert": False}
    u.FORE["jobs"] = [Future()]                              # 先回りの試算が動いている
    u.step(st)
    assert made == [] and st["practice_t"] == 0 and u.REHEARSE["job"] is None
    u.FORE["jobs"] = []
    r = step_until_scene(st)
    assert made == [1] and r["practice_timed"] == {"at": 1, "none": "x"}
    st.pop("practice_t")                                     # 始めの回は、時刻を覚えるだけ
    u.step(st)
    assert u.REHEARSE["job"] is None and u.REHEARSE_SEC - 70 < time.time() - st["practice_t"] < u.REHEARSE_SEC


def test_a_broken_scene_maker_does_not_stop_the_watch(calm_unit, monkeypatch):
    chain, st = calm_unit  # noqa: F811
    monkeypatch.setattr(u, "rehearse", lambda s: 1 / 0)
    st["practice_t"] = 0
    r = step_until_scene(st)
    assert "場面を作れない" in r["practice_timed"]["none"] and r["errors"] == 0 and "last_error" not in r and r["watch"]["n"] >= 1


def test_the_watch_goes_on_while_a_scene_is_being_made(calm_unit, monkeypatch):
    chain, st = calm_unit  # noqa: F811
    go = threading.Event()
    monkeypatch.setattr(u, "rehearse", lambda s: go.wait(10) and {"at": 1, "none": "x"})
    st["practice_t"] = 0
    u.step(st)
    t = time.time()
    rs = [u.step(st) for _ in range(3)]
    assert time.time() - t < 3 and all(r["watch"]["n"] >= 1 and "practice_timed" not in r for r in rs)
    chain.rid[chain.pw] += 1                                 # その間に本物の更新が来ても、依頼はふつうに出る
    chain.new[chain.pw], chain.upd[chain.pw] = 1900 * 10 ** 8, chain.t - 1
    r = u.step(st)
    assert len(r["intents"]) == 1 and "timed" not in r["intents"][0] and "practice_timed" not in r
    go.set()


def test_the_scene_of_the_unit_passes_the_practice_of_the_sender(calm_unit, dry):
    """単位が置いた形を、送る係の練習がそのまま読めて、最後まで通る。"""
    chain, st = calm_unit  # noqa: F811
    src = {**u.rehearse(st), "at": T0}

    class Weth(dry.Strict):
        def rpc(self, chain, method, p, timeout=0):
            if method == "eth_call" and p[0]["to"] in mt.FEEDS:
                assert p[0]["to"] == WETH_PF
                p = [{**p[0], "to": PF}, *p[1:]]
            return super().rpc(chain, method, p, timeout)
    a, row = dry(json.loads(json.dumps(src)), cls=Weth, now=2000 * 10 ** 8, rid=chain.rid[WETH_PF] + 4)
    assert row["ok"] and (row["sym"], row["drop"], row["people"], row["p"]) == ("WETH", 0.03, 1, 0.7), row
    sent = decode(["address", "uint256", mt.JOBS], bytes.fromhex(a.sims[0][0]["calls"][0]["data"][10:]))
    old = decode(["address", "uint256", mt.JOBS], bytes.fromhex(src["data"][10:]))
    assert sent[1] == chain.rid[WETH_PF] + 4 and old[1] == chain.rid[WETH_PF] and sent[2] == old[2]      # 変えるのは番号だけ
    assert encode(["address", "uint256", mt.JOBS], sent).hex() == a.sims[0][0]["calls"][0]["data"][10:]
