"""fb_lp_kitten_hyperevm（Kittenswap の狭い幅の預け入れと報酬の試算）のテスト。通信なし（まねのチェーン 1 本。1 ブロック＝1 秒）。"""
import importlib.util
import json
import random
from pathlib import Path

import pytest
from eth_abi import decode, encode

ROOT = Path(__file__).resolve().parents[1]
UNIT = ROOT / "bots" / "fb_lp_kitten_hyperevm"
BASE = -234000                       # HYPE が 約 69 ドルになる目盛り
T0 = 1798556400                      # 2026-12-30 00:00（日本時間）
B0 = 1000


def load():
    spec = importlib.util.spec_from_file_location("fb_lp_kitten_hyperevm", UNIT / "unit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def w(v):
    return f"{int(v) % (1 << 256):064x}"


class Chain:
    """まねのチェーン。ticks[i] はブロック B0+i の終わりの目盛り。"""

    def __init__(self, u, ticks, liq=7 * 10 ** 17, rate=60.0, left=10 ** 24, kitten=18800.0, t0=T0):
        self.u, self.ticks, self.t0, self.rate, self.left, self.on = u, list(ticks), t0, rate, left, True
        self.liq, self.ksq = [liq] * len(self.ticks), [int(kitten ** 0.5 * 2 ** 96)] * len(self.ticks)
        self.sqs = []                                                            # 値段は swap のたびに違う数になる（本物と同じ）
        for i, x in enumerate(self.ticks):
            self.sqs.append(int(1.0001 ** ((x + 0.5) / 2) * 2 ** 96) + i if not i or x != self.ticks[i - 1] else self.sqs[-1])
        self.extra, self.head, self.calls, self.bad, self.gwei = {}, B0, [], lambda m, p: None, {}

    def logs(self, lo, hi):
        u, out = self.u, []
        for b in range(max(lo, B0 + 1), min(hi, B0 + len(self.ticks) - 1) + 1):
            i, n = b - B0, 0
            rows = list(self.extra.get(b, []))
            if self.liq[i] != self.liq[i - 1]:
                d = self.liq[i] - self.liq[i - 1]
                rng = ["0x" + w(self.ticks[i - 1] - 1000), "0x" + w(self.ticks[i - 1] + 1000)]
                rows.insert(0, (u.POOL, [u.T_MINT, "0x" + w(1), *rng], "0x" + w(9) + w(d) + w(0) * 2) if d > 0 else (u.POOL, [u.T_BURN, "0x" + w(1), *rng], "0x" + w(-d) + w(0) * 2))
            if self.ticks[i] != self.ticks[i - 1]:
                rows.append((u.POOL, [u.T_SWAP, "0x" + w(1), "0x" + w(2)], "0x" + w(5) + w(-5) + w(self.sqs[i]) + w(self.liq[i]) + w(self.ticks[i])))
            if self.ksq[i] != self.ksq[i - 1]:
                rows.append((u.KPOOL, [u.T_SWAP, "0x" + w(1), "0x" + w(2)], "0x" + w(5) + w(-5) + w(self.ksq[i]) + w(1) + w(0)))
            for a, t, d in rows:
                out.append({"address": a, "topics": t, "data": d, "blockNumber": hex(b), "logIndex": hex(n), "transactionHash": f"0x{b:x}"})
                n += 1
        return out

    def post(self, url, json=None, headers=None, timeout=None):
        assert url.startswith("http://127.0.0.1:8545/paper/") and headers["X-QD-Caller"] == self.u.NAME
        m, p = json["method"], json["params"]
        self.calls.append((m, p))
        r = self.bad(m, p)
        if r is None:
            r = {"result": getattr(self, m)(p)}
        return type("R", (), {"json": staticmethod(lambda: r)})

    def eth_blockNumber(self, p):
        return hex(self.head)

    def eth_getLogs(self, p):
        return self.logs(int(p[0]["fromBlock"], 16), int(p[0]["toBlock"], 16))

    def eth_getBlockByNumber(self, p):
        return {"timestamp": hex(self.t0 + int(p[0], 16) - B0), "baseFeePerGas": self.fee(int(p[0], 16))}

    def fee(self, b):
        return hex(int(self.gwei.get(b, 0.1) * 1e9))

    def eth_feeHistory(self, p):
        n, hi = int(p[0], 16), int(p[1], 16)
        return {"oldestBlock": hex(hi - n + 1), "baseFeePerGas": [self.fee(b) for b in range(hi - n + 1, hi + 2)]}

    def eth_call(self, p):
        i, u = int(p[1], 16) - B0, self.u
        out = []
        for a, _, d in decode(["(address,bool,bytes)[]"], bytes.fromhex(p[0]["data"][10:]))[0]:
            key = (a.lower(), bytes(d))
            v = {(u.POOL, u.sel("globalState()")): w(self.sqs[i]) + w(self.ticks[i]) + w(0) * 4, (u.POOL, u.sel("liquidity()")): w(self.liq[i]),
                 (u.KPOOL, u.sel("globalState()")): w(self.ksq[i]) + w(0) * 5, (u.VPOOL, u.sel("rewardRates()")): w(self.rate * 1e18) + w(0),
                 (u.VPOOL, u.sel("rewardReserves()")): w(self.left) + w(0), (u.PLUGIN, u.sel("incentive()")): w(int(u.VPOOL, 16) if self.on else 0)}[key]
            out.append((True, bytes.fromhex(v)))
        return "0x" + encode(["(bool,bytes)[]"], [out]).hex()


def walk(n, seed=1, p=0.05, size=8):
    """でたらめに動く目盛り。"""
    r, x, out = random.Random(seed), BASE + 25, []
    for _ in range(n):
        if r.random() < p:
            x += r.randint(-size, size)
        out.append(x)
    return out


def go(u, chain, heads, state=None):
    """heads の順に最新のブロックを進めて step を回す。状態は毎回 JSON を通す（runner と同じ）。"""
    u.SESSION, state, res = chain, state if state is not None else {}, []
    for h in heads:
        chain.head = h
        res.append(u.step(state))
        json.dumps(res[-1])
        state = json.loads(json.dumps(state))
    return state, res


def end(chain, u):
    return B0 + len(chain.ticks) - 1 + u.LAG


def one(u, **kw):
    """主の決まりだけ（計算を軽くする）。"""
    u.VARIANTS = {"main": {**u.VARIANTS["main"], **kw}}
    return u


def equity(u, st, name="main"):
    s = st["sims"][name]
    p, ku = u.usd(st["px"])
    x, y = u.held(s, st["px"]["sq"] / 2 ** 96) if s["in"] else (0, 0)
    return (x + s["X"]) * p + y + s["Y"] + s["Z"] + s["K"] * ku * u.KSELL


def test_rules_and_files():
    from agents_ds.builder import check_code
    u, src, man = load(), (UNIT / "unit.py").read_text(encoding="utf-8"), (UNIT / "manifest.yaml").read_text(encoding="utf-8")
    assert check_code(src) == []
    assert not (UNIT / "live").exists() and "intents\"" not in src and "\r" not in src
    assert "exploration_only: true" in man and "guarantor: none_paper_only" in man and f"interval_sec: {u.INTERVAL_SEC}" in man
    for text in (src, man):
        assert "0x218c601cc1cd4edabbd25c7631fc2c294f7efccb" in text and "0x09174e3ccab69b10d4a450d54857d995da5a7b94" in text
    # チェーンの記録で見た番号と同じ
    assert (u.T_SWAP[:10], u.T_MINT[:10], u.T_BURN[:10], u.T_ENTER[:10], u.T_END[:10]) == ("0xc42079f9", "0x7a53080b", "0x0c396cd9", "0x19bc2161", "0x7f2557bb")
    v = u.VARIANTS
    assert v["main"] == {"C": 300, "k": 5, "delay": 5, "W": 600, "m": 6.0}
    assert {x["delay"] for x in v.values()} == {2, 5, 10, 20} and {x["C"] for x in v.values()} == {100, 300, 700} and {x["k"] for x in v.values()} == {3, 5, 10}


def test_split_run_equals_straight_run():
    u = load()
    ticks = walk(12_000, 3)
    a = Chain(u, ticks)
    a.liq = [7 * 10 ** 17 + (i // 700) * 10 ** 15 for i in range(len(ticks))]
    a.ksq = [int((18800 + i // 900) ** 0.5 * 2 ** 96) for i in range(len(ticks))]
    last = end(a, u)
    st1, _ = go(u, a, [B0 + u.LAG] + [last] * 8)                                      # まとめて
    st2, r2 = go(u, a, [B0 + u.LAG] + list(range(B0 + u.LAG, last, 217)) + [last] * 3)      # 細かく切って、そのつど状態から再開
    assert st1 == st2 and st1["px"]["b"] == 12_500 and st1["sims"]["main"]["tot"]["n"] + st1["sims"]["main"]["d"]["n"] >= 8
    n, h = u.total(st2["sims"]["main"])
    assert sum(r["est_net_usd"] for r in r2) == pytest.approx(n - h, abs=1e-3)
    assert sum(r["opportunities"] for r in r2) == st2["sims"]["main"]["d"]["n"] and all("intents" not in r and not r["errors"] for r in r2)


def test_profit_equals_change_in_money():
    u = load()
    c = Chain(u, walk(9_000, 5))
    c.ksq = [int((18800 - i / 3) ** 0.5 * 2 ** 96) for i in range(9_000)]
    st, _ = go(u, c, [B0 + u.LAG] + [end(c, u)] * 6)
    for name, s in st["sims"].items():
        assert u.total(s)[0] == pytest.approx(equity(u, st, name) - u.VARIANTS[name]["C"], abs=1e-6), name
    s = st["sims"]["main"]
    assert s["d"]["rew"] > 0 and s["d"]["gas"] > 0 and s["d"]["sw"] > 0 and s["d"]["kpx"] != 0
    assert s["d"]["pos"] + s["d"]["idle"] + s["d"]["wait"] == pytest.approx(st["mkt"]["obs"])


def test_decision_uses_only_the_past():
    u = one(load())
    t = walk(6_000, 7)
    a, b = Chain(u, t), Chain(u, t[:3_501] + [x + 400 for x in t[3_501:]])       # B0+3500 までは同じ
    sa, _ = go(u, a, [B0 + u.LAG, B0 + 2_000 + u.LAG, B0 + 3_500 + u.LAG])
    sb, _ = go(u, b, [B0 + u.LAG, B0 + 2_000 + u.LAG, B0 + 3_500 + u.LAG])
    assert sa == sb
    sa, _ = go(u, a, [end(a, u)] * 2, sa)
    sb, _ = go(u, b, [end(b, u)] * 2, sb)
    assert sa["sims"] != sb["sims"]


@pytest.mark.parametrize("delay", [2, 5, 10, 20])
def test_exit_lands_after_the_delay_at_that_blocks_price(delay):
    """外れたブロック 1,510。遅れの分だけ後の値段で外れる（その間の下げも受ける）。"""
    u = one(load(), delay=delay)
    fall = [BASE + 25] * 600 + [BASE + 26] * 910 + [BASE - 30 - 10 * i for i in range(200)] + [BASE - 2_020] * 300
    c = Chain(u, fall[:2_001])
    st, _ = go(u, c, [B0 + u.LAG, B0 + 1_500 + u.LAG])
    s = st["sims"]["main"]
    assert s["in"] == 1 and (s["lo"], s["hi"]) == (BASE, BASE + 50)
    seen = []
    land = u.land
    u.land = lambda s_, v, px, p, ku, b, t: (seen.append((b, px["tick"], s_["in"])), land(s_, v, px, p, ku, b, t))[1]
    st, _ = go(u, c, [B0 + 2_000 + u.LAG], st)
    assert seen[0] == (B0 + 1_510 + delay, BASE - 30 - 10 * delay, 1)
    d = st["sims"]["main"]["d"]
    assert d["n"] >= 1 and d["lag"] == delay * d["n"]
    assert u.show(st["sims"]["main"])["exit_blocks"] == delay


def test_entry_that_arrives_out_of_range_only_costs_gas():
    u = one(load())
    c = Chain(u, [BASE + 25] * 600 + [BASE + 26] * 3 + [BASE + 300] * 398)       # 600 で決め、605 に着く。603 で範囲の外へ
    seen, land = [], u.land

    def spy(s, v, px, p, ku, b, t):
        land(s, v, px, p, ku, b, t)
        seen.append((b, s["in"], s["l"], dict(s["d"])))
    u.land = spy
    go(u, c, [B0 + u.LAG, B0 + 1_000 + u.LAG])
    b, inside, liq, d = seen[0]
    assert b == B0 + 605 and not inside and liq == 0 and d["miss"] == 1 and d["n"] == 0 and d["rew"] == 0 and d["sw"] == 0
    assert d["gas"] == pytest.approx(u.GAS["miss"] * (0.1 + u.TIP_GWEI) / 1e9 * 1.0001 ** (BASE + 300) * 1e12, rel=1e-3)


def test_reward_formula_by_hand():
    u = one(load())
    c = Chain(u, [BASE + 25] * 600 + [BASE + 26] * 2_401, rate=5.0)
    st, _ = go(u, c, [B0 + u.LAG, B0 + 1_000 + u.LAG, B0 + 2_000 + u.LAG])
    s = json.loads(json.dumps(st["sims"]["main"]))
    p, ku = u.usd(st["px"])
    st, _ = go(u, c, [B0 + 3_000 + u.LAG], st)
    got = st["sims"]["main"]["d"]["rew"] - s["d"]["rew"]
    assert s["in"] == 1 and got == pytest.approx(5.0 * 1_000 * s["l"] / (7 * 10 ** 17 + s["l"]) * ku, rel=1e-9)
    assert 0.3 < got < 0.4 and ku == pytest.approx(p / 18800, rel=1e-6)
    assert st["sims"]["main"]["d"]["inr"] - s["d"]["inr"] == 1_000


@pytest.mark.parametrize("case", ["rate0", "empty", "ended"])
def test_no_reward_no_entry(case):
    u = one(load())
    c = Chain(u, walk(3_000, 9, 0.02))
    if case == "rate0":
        c.rate = 0.0
    elif case == "empty":
        c.left = 0
    else:
        c.on = False
    st, res = go(u, c, [B0 + u.LAG, end(c, u)])
    s = st["sims"]["main"]
    assert s["d"]["pos"] == 0 and s["d"]["gas"] == 0 and s["d"]["rew"] == 0 and s["d"]["idle"] == st["mkt"]["obs"]
    assert "rate_low" in st["stops"] and res[-1]["market"]["rate"] == 0 and not res[-1]["errors"]


def test_reward_stops_while_inside():
    """入っている間に報酬が 0 になったら、次の区切りから報酬 0。位置はそのまま範囲から外れるまで持つ。"""
    u = one(load())
    c = Chain(u, [BASE + 25] * 600 + [BASE + 26] * 2_901)
    st, _ = go(u, c, [B0 + u.LAG, B0 + 1_500 + u.LAG])
    c.rate = 0.0
    st, _ = go(u, c, [B0 + 2_000 + u.LAG], st)
    before = st["sims"]["main"]["d"]["rew"]
    st, _ = go(u, c, [B0 + 3_000 + u.LAG], st)
    assert st["sims"]["main"]["in"] == 1 and before > 0 and st["sims"]["main"]["d"]["rew"] == before


def test_rests_when_rough_and_enters_when_calm():
    u = one(load())
    rough = [BASE + 5 + 10 * (i // 4 % 2) for i in range(3_001)]                  # 4 秒ごとに目盛りを横切る
    st, _ = go(u, Chain(u, rough), [B0 + u.LAG, B0 + 3_000 + u.LAG, B0 + 3_000 + u.LAG])
    assert st["sims"]["main"]["d"]["pos"] == 0 and st["sims"]["main"]["d"]["idle"] == 3_000 and st["mkt"]["cross"] > 700
    st, _ = go(u, Chain(u, [BASE + 25] * 700 + [BASE + 26] * 2_301), [B0 + u.LAG, B0 + 3_000 + u.LAG, B0 + 3_000 + u.LAG])
    s = st["sims"]["main"]["d"]
    assert s["idle"] == 700 and s["wait"] == 5 and s["pos"] == 2_295             # 最初の 10 分は荒さが分からないので必ず休む


def test_gas_is_paid_at_the_landing_block_and_waits_when_too_high():
    """1,510 で外れ、1,515 に着くはず。1,512〜1,540 は基本料 1,000 gwei（1,525 だけは大きいブロックで 0.1。ここには入れない）。
    1,541 も 1 つ前が高いので待ち、1,542 に 3 gwei で払う。1,535 からは池に動きが無く、着くブロックに出来事は無い。"""
    u = one(load())
    c = Chain(u, [BASE + 25] * 600 + [BASE + 26] * 910 + [BASE - 30 - i for i in range(25)] + [BASE - 54] * 75 + [BASE - 300 + 10 * (i // 4 % 2) for i in range(391)])
    c.gwei = {B0 + i: 1000.0 for i in range(1_512, 1_541)} | {B0 + 1_525: 0.1, B0 + 1_541: 3.0}
    st, _ = go(u, c, [B0 + u.LAG, B0 + 1_500 + u.LAG])
    seen, pay = [], u.pay_gas
    u.pay_gas = lambda s, px, p, kind: (seen.append((kind, px["gwei"], px["tick"], s["d"]["lag"])), pay(s, px, p, kind))[1]
    st, _ = go(u, c, [B0 + 2_000 + u.LAG], st)
    d = st["sims"]["main"]["d"]
    assert seen[0] == ("exit", pytest.approx(3.0), BASE - 54, 32) and d["lag"] == 32 + 5 * (d["n"] - 1)      # 2 回目からは 5 ブロック
    assert d["gas"] >= u.GAS["exit"] * 3.05 / 1e9 * 68


def test_no_entry_while_gas_is_too_high():
    u = one(load())
    c = Chain(u, [BASE + 25] * 600 + [BASE + 26] * 200 + [BASE + 27] * 1_201)
    c.gwei = {B0 + 600: 50.0}
    st, _ = go(u, c, [B0 + u.LAG, B0 + 2_000 + u.LAG])
    d = st["sims"]["main"]["d"]
    assert d["idle"] == 800 and d["wait"] == 5 and st["sims"]["main"]["in"] == 1


def test_short_fee_answer_is_asked_again():
    """5 ブロック分しか返さない提供元に当たったら、本数を変えて聞き直す。ずっと短ければ進めない。"""
    u = one(load())
    c = Chain(u, walk(2_000, 29))
    full = c.eth_feeHistory
    left = [2]

    def short(m, p):
        if m != "eth_feeHistory" or not left[0]:
            return None
        left[0] -= 1
        return {"result": full(["0x5", p[1], []])}
    c.bad = short
    st, res = go(u, c, [B0 + u.LAG, B0 + 500 + u.LAG])
    asked = [p[0] for m, p in c.calls if m == "eth_feeHistory"]
    assert asked == [hex(501), hex(502), hex(503)] and st["px"]["b"] == B0 + 500 and not res[-1]["errors"]
    left[0] = 99
    st, res = go(u, c, [B0 + 1_000 + u.LAG], st)
    assert st["px"]["b"] == B0 + 500 and res[-1]["errors"] == 1 and res[-1]["fail_kind"] == {"rpc_lag": 1}


@pytest.mark.parametrize("bad", ["empty", "zero", "refused", "short", "shape", "down", "fees"])
def test_unreadable_values_do_not_move_the_cursor(bad):
    import requests
    u = one(load())
    t = walk(4_000, 11)
    c, good = Chain(u, t), Chain(u, t)
    st, _ = go(u, c, [B0 + u.LAG, B0 + 1_000 + u.LAG])
    keep = json.dumps({k: v for k, v in st.items() if k != "stuck"})

    def broken(m, p):
        if bad == "empty" and m == "eth_call":
            return {"result": "0x"}
        if bad == "zero" and m == "eth_call":
            return {"result": "0x" + encode(["(bool,bytes)[]"], [[(True, bytes(192))] * 6]).hex()}
        if bad == "refused" and m == "eth_getLogs":
            return {"error": {"message": "query exceeds max block range"}}
        if bad == "short" and m == "eth_getLogs":                                 # 遅れた提供元が途中までしか返さない
            return {"result": c.eth_getLogs(p)[:-3]}
        if bad == "shape" and m == "eth_getLogs":
            return {"result": [{"address": u.POOL, "topics": [u.T_SWAP], "data": "0x", "blockNumber": "0x1", "logIndex": "0x0"}]}
        if bad == "fees" and m == "eth_feeHistory":
            return {"error": {"message": "method not available"}}
        if bad == "down" and m == "eth_getLogs":
            raise requests.ConnectionError("x")
        return None

    c.bad = broken
    st, res = go(u, c, [B0 + 3_000 + u.LAG], st)
    assert res[0]["errors"] == 1 and res[0]["last_error"] and sum(res[0]["fail_kind"].values()) == 1 and res[0]["est_net_usd"] == 0
    assert json.dumps({k: v for k, v in st.items() if k != "stuck"}) == keep and st["stuck"] == [B0 + 1_000, 1]
    c.bad = lambda m, p: None                                                    # 直れば、初めから読めた時と同じ数字
    st, _ = go(u, c, [B0 + 3_000 + u.LAG] * 2, st)
    ok, _ = go(u, good, [B0 + u.LAG] + [B0 + 3_000 + u.LAG] * 2)
    assert st == ok


def test_gap_is_counted_not_filled():
    """1 つの区切りが読めないまま：欠けとして数え、その間に HYPE が 2.2% 上がっても損益に入れない。"""
    u = one(load())
    c = Chain(u, [BASE + 25] * 600 + [BASE + 26] * 1_000 + [BASE + 246] * 1_901)
    st, _ = go(u, c, [B0 + u.LAG, B0 + 1_500 + u.LAG])
    s = st["sims"]["main"]
    assert s["in"] == 1
    e0, p0 = equity(u, st), u.usd(st["px"])[0]
    c.bad = lambda m, p: {"error": "x"} if m == "eth_getLogs" and int(p[0]["fromBlock"], 16) == B0 + 1_501 else None
    st, res = go(u, c, [B0 + 2_000 + u.LAG] * u.GAP_TRIES, st)
    g = st["gaps"]
    assert (g["n"], g["blocks"], g["sec"]) == (1, 500, 500) and g["last"][0][:2] == [B0 + 1_501, B0 + 2_000] and st["mkt"]["gap"] == 500
    assert [r["errors"] for r in res] == [1] * u.GAP_TRIES and st["stuck"] is None and st["px"]["b"] == B0 + 2_000
    s = st["sims"]["main"]
    p1 = u.usd(st["px"])[0]
    assert p1 / p0 == pytest.approx(1.0222, abs=1e-3) and s["in"] == 0 and s["d"]["n"] == 1
    assert equity(u, st) == pytest.approx(e0 - u.GAS["exit"] * (0.1 + u.TIP_GWEI) / 1e9 * p0, abs=1e-6)      # 外すガスだけ
    assert u.total(s)[0] == pytest.approx(equity(u, st) - 300, abs=1e-6) and st["mkt"]["obs"] == 1_500
    c.bad = lambda m, p: None
    st, _ = go(u, c, [B0 + 2_500 + u.LAG], st)
    assert st["sims"]["main"]["in"] == 0                                         # 欠けの後も 10 分は休む
    st, _ = go(u, c, [B0 + 3_500 + u.LAG], st)
    assert st["sims"]["main"]["in"] == 1 or st["sims"]["main"]["d"]["idle"] > 1_000


def test_long_outage_jumps_to_the_present_and_splits_days():
    """古い区間の値がもう読めない時は、いまの手前まで飛ぶ。欠けた秒数は日ごとに分ける。"""
    u = one(load())
    c = Chain(u, walk(100_001, 13, 0.01), t0=T0 + 86_400 - 1_500)
    st, _ = go(u, c, [B0 + u.LAG, B0 + 1_000 + u.LAG])
    old = B0 + 95_000
    c.bad = lambda m, p: {"error": {"message": "missing trie node"}} if m == "eth_call" and int(p[1], 16) < old or m == "eth_getLogs" and int(p[0]["toBlock"], 16) < old else None
    st, _ = go(u, c, [B0 + 100_000 + u.LAG] * u.GAP_TRIES, st)
    assert st["px"]["b"] >= B0 + 100_000 - 500 and st["gaps"]["n"] == 1 and st["gaps"]["blocks"] == 99_000
    assert [d[2] for d in st["mdays"]] == [500, 86_400] and st["mkt"]["gap"] == 99_000 - 500 - 86_400
    assert st["mdays"][0][1] == 1_000 and st["mdays"][1][1] == 0


def test_days_are_japanese_dates():
    u = one(load())
    c = Chain(u, walk(3_000, 15), t0=T0 - 1_200)
    st, _ = go(u, c, [B0 + u.LAG, end(c, u), end(c, u)])
    s = st["sims"]["main"]
    assert u.day_str(s["days"][0][0]) == "2026-12-29" and u.day_str(st["day"]) == "2026-12-30" and len(s["days"]) == 1
    assert st["mdays"][0][1] == pytest.approx(1_200, abs=60) and st["mdays"][0][1] + st["mkt"]["obs"] == pytest.approx(2_500, abs=1)
    assert u.judge(st)["days"] == 0                                              # 始めた日は途中からなので、合否に入れない


def test_judge_takes_off_the_best_day_not_the_best_trade():
    u = load()
    st = {"since": T0, "sims": {"main": {"days": []}}}
    d0 = u.day_of(T0)
    for i in range(16):
        row = {**u.zero(), "rew": 50.0 if i == 3 else 1.0, "gas": 2.0, "mv": 7.0, "hold": 7.0}
        st["sims"]["main"]["days"].append([d0 + i, *(row[k] for k in u.DAY_KEYS)])
    j = u.judge(st)
    assert j["days"] == 14 and j["ex"] == 48 - 13 and j["net"] == 35 + 98 and j["ex_minus_best_day"] == -13 and j["pass"] is False and j["worst_day"] == -1


def test_stop_conditions_keep_first_time_and_reason():
    u = one(load())
    c = Chain(u, walk(3_000, 17), kitten=18800 * 2)                               # KITTEN が半額
    st, res = go(u, c, [B0 + u.LAG, end(c, u)])
    assert set(st["stops"]) == {"kitten_60pct"}
    first = dict(st["stops"]["kitten_60pct"])
    st["sims"]["main"]["d"]["gas"] += 60                                          # 累計 −15%
    st, res = go(u, c, [end(c, u)], st)
    assert "loss_15pct" in st["stops"] and st["stops"]["kitten_60pct"] == first and "累計" in st["stops"]["loss_15pct"]["why"] and res[-1]["chunks"] >= 1
    st["sims"]["main"]["days"] = [[1, *[-1.0 if k == "rew" else 0.0 for k in u.DAY_KEYS]]] * 6
    st["mkt"].update({"obs": 80_000.0, "rng": 80_000.0 * 6_000})
    u.close_day(st, st["px"], *u.usd(st["px"]), st["day"] + 1)
    assert "week_minus" in st["stops"] and "range_1.5x" in st["stops"]


def test_dead_plan_stops_and_others_go_on():
    u = load()
    c = Chain(u, walk(4_000, 19))
    st, _ = go(u, c, [B0 + u.LAG, B0 + 1_000 + u.LAG])
    s = st["sims"]["cap100"]
    s["X"], s["Y"], s["v"] = s["X"] * 0.01, s["Y"] * 0.01, s["v"] * 0.01
    s.update({"in": 0, "l": 0.0, "pb": 0})
    s["in"], s["pb"], s["ob"], s["lo"], s["hi"] = 1, B0 + 1_010, B0 + 1_005, BASE, BASE + 50
    st, _ = go(u, c, [end(c, u)] * 2, st)
    n = st["sims"]["cap100"]["d"]["n"]
    assert st["sims"]["cap100"]["dead"] and n <= 2 and st["sims"]["main"]["d"]["n"] > 2


def test_state_does_not_grow():
    u = load()
    c = Chain(u, walk(3_000, 21))
    for b in range(B0 + 1, B0 + 2_900):                                          # ほかの人の位置が 2,900 件開いたまま
        c.extra[b] = [(u.POOL, [u.T_MINT, "0x" + w(1), "0x" + w(BASE), "0x" + w(BASE + 50)], "0x" + w(9) + w(0) + w(0) * 2), (u.FARM, [u.T_ENTER, "0x" + w(b), "0x" + w(7)], "0x" + w(0))]
    st, _ = go(u, c, [B0 + u.LAG, end(c, u), end(c, u)])
    assert len(st["track"]) == u.TRACK_MAX
    for _ in range(60):
        u.close_day(st, st["px"], *u.usd(st["px"]), st["day"] + 1)
    assert {len(s["days"]) for s in st["sims"].values()} == {u.KEEP_DAYS} and len(st["mdays"]) == len(st["rdays"]) == u.KEEP_DAYS == 40
    assert len(json.dumps(st)) < 60_000 and len(st["cross"]) < 1_000


def test_rival_income_is_compared_with_our_formula():
    """0x218c の位置：入って 400 秒、うち範囲内 300 秒。外れてから 4 ブロックで出た。"""
    u = one(load())
    tid, liq = 77, 10 ** 17
    ticks = [BASE + 25] * 400 + [BASE + 90] * 1_101
    c = Chain(u, ticks, rate=5.0)
    a, z = B0 + 100, B0 + 404
    c.liq = [7 * 10 ** 17 + (liq if a <= B0 + i < B0 + 400 else 0) for i in range(len(ticks))]
    c.extra[a] = [(u.FARM, [u.T_ENTER, "0x" + w(tid), "0x" + w(7)], "0x" + w(liq))]
    want = 5.0 * 300 * liq / (8 * 10 ** 17)
    c.extra[z] = [(u.FARM, [u.T_END, "0x" + w(tid), "0x" + w(7), "0x" + w(3)], "0x" + w(0) + w(int(u.RIVAL, 16)) + w(want * 1e18) + w(0)),
                  (u.FARM, [u.T_END, "0x" + w(5), "0x" + w(7), "0x" + w(3)], "0x" + w(0) + w(123) + w(9e18) + w(0))]       # ほかの人の分は数えない
    mint = c.logs
    c.logs = lambda lo, hi: [({**x, "topics": x["topics"][:2] + ["0x" + w(BASE), "0x" + w(BASE + 50)]} if x["topics"][0] == u.T_MINT else x) for x in mint(lo, hi)]
    st, res = go(u, c, [B0 + u.LAG, B0 + 1_000 + u.LAG])
    r = res[-1]["rival"]
    assert r["n"] == 1 and r["kitten"] == round(want) and r["ratio"] == pytest.approx(1.0, abs=0.004) and r["exit_blocks"] == 4


def test_call_count_and_log_range():
    u = one(load())
    c = Chain(u, walk(9_000, 23))
    st, res = go(u, c, [B0 + u.LAG, B0 + 250 + u.LAG, B0 + 500 + u.LAG, end(c, u)])
    assert [r["calls"] for r in res] == [3, 1, 5, 1 + 4 * u.MAX_CHUNKS] and res[-1]["behind_blocks"] > u.LAG
    for m, p in c.calls:
        if m == "eth_getLogs":
            assert int(p[0]["toBlock"], 16) - int(p[0]["fromBlock"], 16) == u.GRID - 1
    assert len(c.calls) == sum(r["calls"] for r in res)


def test_new_rules_start_over():
    u = one(load())
    c = Chain(u, walk(3_000, 25))
    st, _ = go(u, c, [B0 + u.LAG, end(c, u)])
    u.VERSION = "next"
    st, res = go(u, c, [end(c, u)], st)
    assert st["v"] == "next" and st["since"] == c.t0 + st["px"]["b"] - B0 and u.total(st["sims"]["main"]) == (0.0, 0.0) and res[0]["est_net_usd"] == 0
