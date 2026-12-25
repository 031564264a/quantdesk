"""live/early.py：利息だけで割れる Aave v2 の借り手に、割れる最初のブロックに合わせて 1 本だけ送る（12-23 オーナー許可、6 単位だけ）。
時計を進めるまねで動かす。ネットワークにはつながず、送信もしない。"""
import importlib.util
import json
import sys
from pathlib import Path

import pytest

from live import ai_live
from live import early as e

ROOT = Path(__file__).resolve().parents[1]
P, A = "fb_liq_aave2_poly_3f4a", "fb_liq_aave2v3_avax"
USER, OTHER, TO = "0x" + "a1" * 20, "0x" + "a2" * 20, "0x" + "c0" * 20
SEL = "0x12345678"
CASH_TOK = {"polygon": "0x2791bca1f2de4661ed88a30c99a7a9449aa84174", "avalanche": "0xb97ef9ef8734c71904d8002f8b6bc66dd9c48a6e"}
BAD = "0x" + "bd" * 20
T0 = 1_800_000_000
OPEN = T0 + 120
LIM = {"interest_max_usd": 10, "interest_max_gwei": {"polygon": 400000}, "early_max_gwei": {"avalanche": 2500},
       "max_gas_gwei": {"polygon": 3000, "avalanche": 570}, "n_daily_loss_usd": 20}


def data(chain="polygon", user=USER, floor=1_900_000, amount=10 ** 6):
    w = lambda x: (x[2:] if isinstance(x, str) else hex(x)[2:]).rjust(64, "0")  # noqa: E731
    return SEL + "".join(map(w, ["0x" + "51" * 20, "0x" + "52" * 20, CASH_TOK[chain], user, amount, 224, floor, 0]))


class Clock:
    def __init__(self, t):
        self.t = t

    def time(self):
        return self.t

    def sleep(self, s):
        self.t += s


class Api:
    """ai_live のうち early が使う分だけのまね。お金の計算（cash_delta・_net_usd）と時刻の計算は本物。"""
    CASH, OWNER, T_TRANSFER, PROBE_FIRST = ai_live.CASH, ai_live.OWNER, ai_live.T_TRANSFER, ai_live.PROBE_FIRST
    jload, jload_strict, jsave, jsave_atomic = map(staticmethod, (ai_live.jload, ai_live.jload_strict, ai_live.jsave, ai_live.jsave_atomic))
    cash_delta, _net_usd, opening_block, _retry = map(staticmethod, (ai_live.cash_delta, ai_live._net_usd, ai_live.opening_block, ai_live._retry))
    jst = staticmethod(lambda t=None: "t")

    def __init__(self, tmp, clock, chain="polygon", **kw):
        self.chain, self.clock, self.ROOT, self.sent = chain, clock, tmp, []
        self.k = {"opens": OPEN, "usd": 2.0, "bal": 10 ** 24, "base": 250 * 10 ** 9 if chain == "polygon" else 7 * 10 ** 9, "token": CASH_TOK[chain], "status": "0x1",
                  "need": 800_000, "npx": 0.0565 if chain == "polygon" else 6.0, "others": 0.0, "hook": None, "sim_fail": False, "quiet": False, **kw}
        (tmp / "live").mkdir(exist_ok=True)
        self.OUT, self.KILL, self.SWITCH = tmp / "ai_live.json", tmp / "KILL", tmp / "SWITCH"
        self.SWITCH.write_text("")
        self.led = {"d": {"loss_usd": 0.0, "sent": 0, "deploys": 0}}

    def stamp(self):
        t = self.clock.t
        return int(T0 + (t - T0) // 1.5 * 1.5) if self.chain == "polygon" else int(t)

    def _stamps(self, chain):
        n = (self.clock.t - T0) // 1.5
        return [int(T0 + (n - i) * 1.5) for i in range(4, -1, -1)]

    def rpc(self, chain, method, p, timeout=0):
        assert chain == self.chain
        if self.k["hook"]:
            self.k["hook"](self, method)
        if method == "eth_getBlockByNumber":
            return {"timestamp": hex(self.stamp()), "baseFeePerGas": hex(self.k["base"]), "number": "0x64"}
        if method == "eth_getBalance":
            return hex(self.k["bal"])
        if method == "eth_getTransactionCount":
            return "0x7"
        if method == "eth_sendRawTransaction":
            self.sent.append((self.clock.t, p[0]))
            return "0x" + "ab" * 32
        assert method == "eth_call"
        at = int(p[3]["time"], 16) if len(p) > 3 else self.stamp()
        if at < self.stamp():
            raise RuntimeError("execution reverted: SafeMath: subtraction overflow")
        if p[0]["to"] == e.CHAINS[chain]["pool"]:
            hf = 10 ** 18 + (self.k["opens"] - at) * 10 ** 9 - 1
            return "0x" + "".join(hex(x)[2:].rjust(64, "0") for x in (1, 1, 0, 0, 0, hf))
        if self.k["sim_fail"] or at < self.k["opens"]:
            raise RuntimeError("execution reverted: 42")
        if int(p[0]["gas"], 16) < self.k["need"]:
            raise RuntimeError("out of gas")
        return "0x"

    def _sim_at(self, chain, to, d, at, gas):
        if self.k["hook"]:
            self.k["hook"](self, "eth_simulateV1")
        return self.logs(self.k["token"]), 700_000

    def logs(self, tok, top=lambda a: "0x" + a[2:].lower().rjust(64, "0")):
        return [{"address": tok, "topics": [self.T_TRANSFER, top("0x" + "99" * 20), top(self.OWNER)], "data": hex(int(self.k["usd"] * 1e6))}]

    def _probe_read(self, chain, to, d, toks, at):
        assert CASH_TOK[chain] in toks and "0x" + "52" * 20 in toks and "0x" + "77" * 20 in toks      # CASH・担保・市場の証
        return {self.k["token"]: int(self.k["usd"] * 1e6)}

    def native_usd(self, chain):
        return self.k["npx"]

    def load_limits(self):
        return LIM

    def ledger(self):
        return self.led, self.led["d"]

    def save_ledger(self, led, before):
        self.led = led

    def others_loss(self):
        return self.k["others"]

    def burst_quiet(self, chain):
        return self.k["quiet"]

    def raw_tx(self, cid, nonce, signer, to, d, gas, top, tip):
        return {"cid": cid, "nonce": nonce, "to": to, "data": d, "gas": gas, "top": top, "tip": tip}

    def wait_receipt(self, chain, h, tries):
        return {"status": self.k["status"], "gasUsed": hex(700_000), "effectiveGasPrice": hex(self.sent[-1][1]["top"]), "blockNumber": "0x65", "transactionIndex": "0x0",
                "logs": self.logs(CASH_TOK[chain]) if self.k["status"] == "0x1" else []}


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    for d in (e._ROWS, e._WATCH, e._CLAIM, e._COST, e._TOKENS, e._DONE):
        d.clear()
    monkeypatch.setattr(ai_live, "_DEC", {(c, t): 6 for c, t in CASH_TOK.items()})
    e._TOKENS["avalanche"] = (0, frozenset({"0x" + "77" * 20}))
    monkeypatch.setattr(e, "pool_tokens", lambda api, chain, refresh=False: e._TOKENS[chain][1])


def setup(tmp_path, monkeypatch, chain="polygon", start=T0 + 1, **kw):
    clock = Clock(start)
    off = kw.pop("off", {})
    api = Api(tmp_path, clock, chain, **kw)
    monkeypatch.setattr(e, "time", clock)
    monkeypatch.setattr(e.Watch, "start", lambda self: None)       # 同じスレッドで run() を呼ぶ
    monkeypatch.setattr(e, "OFF", off)               # 仕組みのテストは、止めていない状態で行う
    return api, clock


def give(api, unit=None, reviewed=None, to=TO, **kw):
    unit = unit or (P if api.chain == "polygon" else A)
    it = {"chain": api.chain, "data": data(api.chain), "user": USER, "due_at": OPEN + 5, "why": "", **kw}
    return e.arm(api, unit, to, it, SEL, lambda: "signer", api.clock.t, e.UNITS if reviewed is None else reviewed)


def go(api):
    """見張りを最後まで動かす。単位は生きている間ずっと同じ依頼を出し続ける。"""
    w = next(iter(e._WATCH.values()))
    w.rows = lambda: list(e._ROWS[(w.chain, w.user)].values())
    w.run()
    return w.log


def test_polygon_lands_in_the_first_open_block(tmp_path, monkeypatch):
    api, _ = setup(tmp_path, monkeypatch)
    assert give(api) == "割れる時刻を待っている"
    log = go(api)
    assert len(api.sent) == 1, log
    t, tx = api.sent[0]
    first, stamp = ai_live.opening_block([T0 + int(1.5 * i) for i in range(5)], OPEN)
    assert stamp >= OPEN and abs(t - (first - 1.5 + 0.30)) < 0.06          # 最初に割れるブロックを作り始めてから 0.30 秒後
    assert tx["to"] == TO and tx["nonce"] == 7 and tx["cid"] == 137
    assert tx["gas"] * tx["top"] / 1e18 * 0.0565 <= 1.9 * e.KEEP + 1e-6     # 最悪のガス代でも契約の最低利益より小さい
    assert 1.5 < 700_000 * tx["top"] / 1e18 * 0.0565 <= 2.0 * e.SHARE
    d = api.led["d"]
    assert d["sent"] == 1 and d["landed"] == 1 and d["profit_usd"] == pytest.approx(2.0) and 1.5 < d["loss_usd"] <= 1.6
    assert json.loads((tmp_path / "ai_live_early.json").read_text(encoding="utf-8"))["rows"][0]["status"] == "0x1"


def test_avalanche_sends_at_the_opening_second(tmp_path, monkeypatch):
    api, _ = setup(tmp_path, monkeypatch, "avalanche")
    give(api)
    log = go(api)
    assert len(api.sent) == 1, log
    t, tx = api.sent[0]
    assert OPEN - 0.01 <= t <= OPEN + 0.1 and tx["cid"] == 43114
    assert tx["top"] <= 2500 * 10 ** 9 and tx["gas"] * tx["top"] / 1e18 * 6 <= 2.0 * e.SHARE + 1e-6


def test_caps(tmp_path, monkeypatch):
    """大口でも 1 回 10 ドル・2500 gwei まで。"""
    api, _ = setup(tmp_path, monkeypatch, "avalanche", usd=60.0)
    give(api, data=data("avalanche", floor=57_000_000))
    go(api)
    tx = api.sent[0][1]
    assert tx["gas"] * tx["top"] / 1e18 * 6 <= 10 + 1e-6 and tx["top"] <= 2500 * 10 ** 9


def no(api, text):
    log = go(api)
    assert api.sent == [] and text in log["skipped"], log
    assert api.led["d"]["sent"] == 0


def test_too_early_is_not_sent(tmp_path, monkeypatch):
    """割れる時刻が見込みよりずっと先（だれかが一部を返した）。"""
    api, _ = setup(tmp_path, monkeypatch, opens=OPEN + 5000)
    give(api)
    no(api, "まだ割れない")


def test_already_taken_or_already_open(tmp_path, monkeypatch):
    api, _ = setup(tmp_path, monkeypatch, opens=T0 - 10)          # もう割れている：いつもの道に任せる
    give(api)
    no(api, "もう割れている")
    e._WATCH.clear(), e._DONE.clear(), e._ROWS.clear()
    api, _ = setup(tmp_path, monkeypatch, sim_fail=True)          # 借金が無くなり、試算が取り消し
    give(api)
    no(api, "取り消し")


def test_price_moved_during_the_last_seconds(tmp_path, monkeypatch):
    """値段が動き、割れるのが 200 秒後ろへ → その時刻まで待ち直す。早くは送らない。"""
    def hook(api, method):
        if api.clock.t > OPEN - 2.6:
            api.k["opens"] = OPEN + 200
    api, _ = setup(tmp_path, monkeypatch, hook=hook)
    give(api)
    go(api)
    assert len(api.sent) == 1 and api.sent[0][0] >= OPEN + 198

    def gone(api, method):
        if api.clock.t > OPEN - 2.6:
            api.k["usd"] = 0.01
    e._WATCH.clear(), e._DONE.clear(), e._ROWS.clear(), (tmp_path / "live" / "ai_early.json").unlink()
    api, _ = setup(tmp_path, monkeypatch, hook=gone)              # 直前にもうけが消えた
    give(api)
    no(api, "黒字にならない")


def test_low_balance(tmp_path, monkeypatch):
    api, _ = setup(tmp_path, monkeypatch, bal=5 * 10 ** 18)       # 5 POL：出したい値段の半分に届かない
    give(api)
    no(api, "残高不足")


@pytest.mark.parametrize("chain", ["polygon", "avalanche"])
def test_trapped_token(tmp_path, monkeypatch, chain):
    api, _ = setup(tmp_path, monkeypatch, chain, token=BAD)
    give(api)
    no(api, "閉じ込めの恐れ")


def test_second_tx_for_the_same_borrower(tmp_path, monkeypatch):
    """3 単位が同じ人を出しても見張りは 1 つ・送るのは 1 本。時刻合わせの結果を待つ間は、いつもの依頼も止める。"""
    api, _ = setup(tmp_path, monkeypatch)
    give(api), give(api, unit="fb_liq_aave2_curve_poly"), give(api, unit="fb_liq_aave2_loop_poly")
    assert len(e._WATCH) == 1 and len(e._ROWS[("polygon", USER)]) == 3
    during = []
    wait = api.wait_receipt
    api.wait_receipt = lambda *a: (during.append((e.claim_data(P, data())[0], e.claim_data(P, data(user=OTHER))[0])), wait(*a))[1]
    go(api)
    assert len(api.sent) == 1 and during == [(False, True)]
    assert e.claim_data(P, data())[0] is True                       # 結果が出たら解く
    e._CLAIM.clear(), e._DONE.clear()
    api.k["opens"] = int(api.clock.t + 60)                               # 同じ人がもう一度割れそうでも、1 時間は時刻合わせで出さない
    give(api, due_at=int(api.clock.t + 60))
    assert "もう 1 本出した" in go(api)["skipped"] and len(api.sent) == 1


def test_other_units_are_not_touched_by_claims():
    assert e.claim_data("fb_liq_aave_mantle", "0x00")[0] is True and e._CLAIM == {}


def test_kill_switch(tmp_path, monkeypatch):
    api, _ = setup(tmp_path, monkeypatch)
    api.KILL.write_text("")
    give(api)
    no(api, "停止スイッチ")

    def late(api, method):
        if api.clock.t > OPEN - 2.5:                                # 最後の確認の後に置かれても止まる
            api.KILL.write_text("")
    e._WATCH.clear(), e._DONE.clear(), e._ROWS.clear()
    api, _ = setup(tmp_path, monkeypatch, hook=late)
    api.KILL.unlink()
    give(api)
    no(api, "停止スイッチ")


def test_daily_limit_and_quiet_window(tmp_path, monkeypatch):
    api, _ = setup(tmp_path, monkeypatch, others=19.99)
    give(api)
    no(api, "黒字にならないか、上限を超える")
    e._WATCH.clear(), e._DONE.clear(), e._ROWS.clear()
    api, _ = setup(tmp_path, monkeypatch, quiet=True)
    give(api)
    no(api, "番号を譲る")


def test_unreadable_means_no_send(tmp_path, monkeypatch):
    def dead(api, method):
        if api.clock.t > OPEN - 30:
            raise RuntimeError("429")
    api, _ = setup(tmp_path, monkeypatch, hook=dead)
    give(api)
    no(api, "確かめられない")


def test_empty_reads_long_before_opening_do_not_end_the_watch(tmp_path, monkeypatch):
    """12-24 20:30：割れる 15 分前に、最新のブロックの読みの空（null）が続いて見張りが終わった。"""
    def flaky(api, method):
        if method == "eth_getBlockByNumber" and api.clock.t < T0 + 40:
            raise TypeError("'NoneType' object is not subscriptable")
    api, _ = setup(tmp_path, monkeypatch, hook=flaky)
    give(api)
    log = go(api)
    assert log["reread"] >= 4 and len(api.sent) == 1 and "skipped" not in log


def test_empty_reads_until_the_opening_still_mean_no_send(tmp_path, monkeypatch):
    def dead(api, method):
        if method == "eth_getBlockByNumber":
            raise TypeError("'NoneType' object is not subscriptable")
    api, _ = setup(tmp_path, monkeypatch, hook=dead)
    give(api)
    log = go(api)
    assert not api.sent and "確かめられない" in log["skipped"] and api.clock.t < OPEN


def test_a_failed_tx_costs_only_gas(tmp_path, monkeypatch):
    api, _ = setup(tmp_path, monkeypatch, status="0x0")
    give(api)
    go(api)
    d = api.led["d"]
    assert d["reverted"] == 1 and d["profit_usd"] == 0 and 0 < d["loss_usd"] <= 10


def test_arm_refuses(tmp_path, monkeypatch):
    api, _ = setup(tmp_path, monkeypatch)
    assert "許していない" in give(api, unit="fb_liq_aave_mantle")
    assert "許していない" in give(api, unit=A)                      # 単位とチェーンの組が違う
    assert "審査" in give(api, reviewed={})
    assert "契約が無い" in give(api, to=None)
    assert "entry" in give(api, data="0xdeadbeef" + data()[10:])
    assert "近くない" in give(api, due_at=OPEN + 5000)
    assert "近くない" in give(api, due_at=str(OPEN))
    assert "借り手" in give(api, user=OTHER)
    assert "最低利益" in give(api, data=data(floor=1))
    assert e._WATCH == {}


def test_only_the_six_units():
    assert sorted(e.UNITS) == sorted(["fb_liq_aave2_avax", "fb_liq_aave2v3_avax", "fb_liq_aave2_curve_avax", "fb_liq_aave2_poly_3f4a", "fb_liq_aave2_curve_poly", "fb_liq_aave2_loop_poly"])
    lim = ai_live.load_limits()
    assert lim["interest_max_usd"] == 10 and lim["n_daily_loss_usd"] == 20 and lim["early_max_gwei"] == {"avalanche": 2500} and "avalanche" not in lim["interest_max_gwei"]


# ---------- ai_live.execute とのつなぎ ----------
@pytest.mark.parametrize("busy", [False, True])
def test_execute_hands_over_dated_intents_only(tmp_path, monkeypatch, busy):
    from test_ai_live import GOOD, _load
    m = _load(tmp_path, monkeypatch)
    monkeypatch.setitem(sys.modules, m.__name__, m)
    m.SWITCH.write_text("")
    ctr, usdc = "0x" + "22" * 20, "0x833589fcd6edb6e08f4c7c32d4f71b54bda02913"
    m.REG.write_text(json.dumps({"cx_a": {"base": ctr}}))
    d = m.selector_of(GOOD, "liquidate") + data()[10:]
    dated = {"chain": "base", "data": d + "00", "user": USER, "due_at": 1_000_060}
    monkeypatch.setattr(m, "board", lambda: {"cx_a": {"last_ok": 1_000_000.0 - 10, "totals": {"positive_verified": 1},
                                                      "latest": {"intents": [dated, dated, dated, {"chain": "base", "data": d}]}}})
    top = lambda a: "0x" + "0" * 24 + a[2:].lower()  # noqa: E731
    logs = [{"address": usdc, "topics": [m.T_TRANSFER, top("0x" + "99" * 20), top(m.OWNER)], "data": hex(10 ** 6)}]
    monkeypatch.setattr(m, "rpc", lambda chain, method, params, timeout=15: {
        "eth_call": hex(6), "eth_simulateV1": [{"calls": [{"status": "0x1", "logs": logs}]}], "eth_estimateGas": "0x5208",
        "eth_getBlockByNumber": {"baseFeePerGas": "0x1"}, "eth_maxPriorityFeePerGas": "0x0",
        "eth_getTransactionReceipt": {"status": "0x1", "gasUsed": "0x5208", "effectiveGasPrice": "0x1", "logs": logs}}[method])
    monkeypatch.setattr(m, "native_usd", lambda c: 3000.0)
    sent, armed = [], []
    monkeypatch.setattr(m, "send_tx", lambda chain, signer, to, x, *a: sent.append(x) or "0xh")
    monkeypatch.setattr(m.time, "sleep", lambda s: None)
    monkeypatch.setattr(m.early, "UNITS", {"cx_a": "base"})
    monkeypatch.setattr(m.early, "arm", lambda api, unit, to, it, *a: armed.append((unit, to, it["due_at"])) or "待ち")
    if busy:
        assert m.early.claim("base", USER)
    r = m.execute(signer_cls=lambda k: object(), now=1_000_000.0)
    assert armed == [("cx_a", ctr, 1_000_060)] * 3                 # 時刻つきの依頼は渡すだけ
    assert sent == ([] if busy else [d]), r["skipped"]              # いつもの依頼は、時刻つきに押し出されずに今までどおり
    assert ("同じ借り手" in str(r["skipped"])) == busy and list(r["early"].values()) == ["待ち"]


# ---------- 単位の側 ----------
def load(u):
    spec = importlib.util.spec_from_file_location("early_" + u, ROOT / "bots" / u / "unit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


@pytest.mark.parametrize("unit", sorted(e.UNITS))
def test_unit_makes_a_dated_intent(unit, monkeypatch):
    m = load(unit)
    clock = Clock(float(T0))
    monkeypatch.setattr(m, "time", clock)
    seen = []

    def rpc(method, params, timeout=20):
        seen.append(params)
        raise m.RpcError({"message": "execution reverted"})
    monkeypatch.setattr(m, "rpc", rpc)
    m._AT["t"] = T0 + 5
    with pytest.raises(Exception):
        m.call(m.POOL, b"\1")
    m._AT["t"] = None
    with pytest.raises(Exception):
        m.call(m.POOL, b"\1")
    assert seen[0][2:] == [{}, {"time": hex(T0 + 5)}] and len(seen[1]) == 2          # 時刻を進めるのは early の間だけ

    hf = lambda us: {u: 10 ** 18 + int((T0 + 600 - m._AT["t"]) * 10 ** 11) for u in us}  # noqa: E731
    monkeypatch.setattr(m, "early_hf", hf)
    monkeypatch.setattr(m, "early_near", lambda s: [USER])
    monkeypatch.setattr(m, "read_prices", lambda s, *a: {})
    monkeypatch.setattr(m, "base_and_native", lambda *a: (1.0, 1.0))
    monkeypatch.setattr(m, "value_usd", lambda *a: 2.0)
    k = "lender" if "best_of" in dir(m) else "src"
    asked = []

    def best(state, user, prices, base, now):
        asked.append(m._AT["t"])
        return {"coll": BAD, "debt": BAD, "debt_dec": 6}, {k: 0, "amount": 5, "route": 0, "profit": 2_000_000}
    monkeypatch.setattr(m, "early_best", best)
    monkeypatch.setattr(m, "liq_data", lambda src, c, d, u, a, r, floor: bytes([floor == 1_900_000]))
    st, res = {"reserves": {"x": 1}, "unit": 1}, {}
    m.early(st, res)
    (it,) = res["intents"]
    assert it == {"chain": m.CHAIN, "user": USER, "due_at": T0 + 600, "usd": 2.0, "why": it["why"], "data": "0x01"}
    assert asked == [T0 + 630] and m._AT["t"] is None
    clock.t += 30
    m.early(st, {})
    assert len(asked) == 1                                                          # 60 秒は同じ取引
    clock.t += 60
    monkeypatch.setattr(m, "early_best", lambda *a: (None, None))                   # 値段が動いて通らない：古い依頼を残さない
    res = {}
    m.early(st, res)
    assert "intents" not in res


@pytest.mark.parametrize("unit", sorted(e.UNITS))
def test_unit_failure_keeps_the_usual_intents(unit, monkeypatch):
    m = load(unit)
    monkeypatch.setattr(m, "_step", lambda s, r: r.setdefault("intents", []).append("usual"))

    def boom(*a):
        raise RuntimeError("x")
    monkeypatch.setattr(m, "early", boom)
    assert m.step({})["intents"] == ["usual"]


def test_avalanche_is_off_and_polygon_is_on(tmp_path, monkeypatch):
    """12-23 夜：30 日の再現で赤字だった Avalanche は依頼を受けない。Polygon は受ける。"""
    off = dict(e.OFF)
    assert list(off) == ["avalanche"]
    api, _ = setup(tmp_path, monkeypatch, "avalanche", off=off)
    assert "止めている" in give(api)
    assert ("avalanche", USER.lower()) not in e._WATCH and ("avalanche", USER.lower()) not in e._ROWS and api.sent == []
    api, _ = setup(tmp_path, monkeypatch, "polygon", off=off)
    assert give(api) == "割れる時刻を待っている"
