"""fb_liq_aave3_multi（Aave v3 型の清算を 1 本で全市場ぶん試算する単位）のテスト。RPC は偽物。"""
import ast
import importlib.util
import json
import time
from pathlib import Path

import pytest
from eth_abi import decode, encode

ROOT = Path(__file__).resolve().parent.parent
DIR = ROOT / "bots" / "fb_liq_aave3_multi"


def load(name="fb_liq_aave3_multi"):
    spec = importlib.util.spec_from_file_location("t_" + name, ROOT / "bots" / name / "unit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


@pytest.fixture
def u():
    return load()


A = lambda n: "0x" + f"{n:040x}"  # noqa: E731
POOL, ORACLE, PROV, WN, USD, COLL = A(0x100), A(0x101), A(0x102), A(0x201), A(0x202), A(0x203)
W = lambda *xs: b"".join(x.to_bytes(32, "big") for x in xs)  # noqa: E731


def cash_table():
    for n in ast.parse((ROOT / "live" / "ai_live.py").read_text(encoding="utf-8")).body:
        if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "CASH":
            return ast.literal_eval(n.value)


def test_paper_only_and_table_is_sane(u):
    assert not (DIR / "live").exists() and '"intents"' not in (DIR / "unit.py").read_text(encoding="utf-8")
    tb, cash = json.loads((DIR / "markets.json").read_text(encoding="utf-8")), cash_table()
    keys = [(c, p) for c, p, _, _ in tb["markets"]]
    assert len(keys) == len(set(keys)) >= 70 and {c for c, _ in keys} == set(tb["chains"])
    for c, x in tb["chains"].items():
        every = [x["wnative"], *x["keep"], *x["mids"], *x["stables"], *(a for a, _ in x["cash"]), *x["alg"], *(f for f, _ in x["v3"] + x["cl"]), *(a for r in x["v2"] for a in r)]
        assert all(a == a.lower() and len(a) == 42 for a in every) and x["cash"], c
        if c in cash:         # 送る係の「換金できるお金」の表に無い通貨を、利益として数えない
            assert {a for a, _ in x["cash"]} | set(x["keep"]) <= {a.lower() for a in cash[c]} | {x["wnative"]}, c


def test_hand_made_abi_is_the_same_as_eth_abi(u):
    calls = [(A(i + 1), bytes([i]) * n) for i, n in enumerate((4, 36, 32, 0, 68))]
    assert u.enc_try(calls) == u.S_TRY + encode(["bool", "(address,bytes)[]"], [False, calls])
    res = [(True, b"\1" * 192), (False, b""), (True, b"\2" * 33)]
    assert u.dec_try(encode(["(bool,bytes)[]"], [res]), 3) == res
    with pytest.raises(ValueError):
        u.dec_try(encode(["(bool,bytes)[]"], [res]), 2)


def test_steps_are_the_same_as_the_reviewed_sonic_unit(u):
    s = load("fb_liq_aave3_sonic")
    assert u.RUNTIME == s.RUNTIME
    s.POOL, me = POOL, A(0xe)
    for flash in (["simple", POOL], ["v3", A(0x55), True, 9], ["v3", A(0x55), False, 9]):
        for route, ex in (([[A(0x61), 0, WN], [A(0x62), 3, COLL]], []), ([[A(0x61), 0, COLL]], [[A(0x63), 0, USD]])):
            full = lambda r: [[*h, None] for h in r]  # noqa: E731
            assert u.run_data(POOL, flash, WN, COLL, A(7), 123, route, ex, 5, me) == s.run_data(flash, WN, COLL, A(7), 123, full(route), full(ex), 5, me)


def test_borrowers_survive_packing(u):
    acct = {A(1): (0.0, -1.0), A(2): (125.5, 1.25), A(3): (3.0, 1e30)}
    back = u.unpack(u.pack(acct))
    assert set(back) == set(acct) and back[A(2)] == (125.5, 1.25) and back[A(1)][1] < 0 and u.unpack(None) == {}


@pytest.mark.parametrize("raw,px,want", [(10 ** 8, 10 ** 8, (10 ** 8, 1.0)), (8, 10 ** 8, (10 ** 8, 1.0)), (0, 10 ** 18, (10 ** 18, 1.0)), (0, 10 ** 8, (10 ** 8, 1.0)),
                                         (0, 5 * 10 ** 14, (10 ** 18, 2000.0)), (10 ** 8, 0, (10 ** 8, 1.0))])
def test_price_scale(u, raw, px, want):
    unit, base = u.scale({USD: px}, [USD], raw)
    assert unit == want[0] and base == pytest.approx(want[1])


def test_near_people_every_time_and_far_people_slowly(u):
    now = 10_000.0
    acct = {A(i + 1000): (100.0, 2.0) for i in range(1200)} | {A(1): (100.0, 1.01), A(2): (100.0, 0.9), A(3): (1.0, 0.9), A(4): (0.0, -1.0)}
    mm = {"acct": acct, "at": {}, "skip": {A(2): (now + 100, 1)}, "read_t": now - 30}
    got = u.due(mm, now)
    assert A(1) in got and A(4) in got and A(2) not in got and len(got) < 30      # 試算が通らなかった人は、間があくまで読まない
    seen = set(got)
    for i in range(1, 121):
        seen |= set(u.due(mm, now + 30 * i))
    assert set(acct) <= seen                                                    # 1 周の時間（60 分）で全員を読む


def chain_state(u, **acct):
    return {"m": {POOL: {"name": "x", "acct": acct.get("acct", {}), "tiers": {}, "at": {}, "gone": acct.get("gone", {}), "skip": {}, "seen": acct.get("seen", {}), "race": {}, "by": {}}},
            "pos": {}, "pack_t": 0}


def test_race_counts(u):
    cm = chain_state(u, acct={A(1): (5.0, 1.1), A(9): (0.0, -1.0)}, gone={A(2): 1}, seen={A(1): {"t": 1, "block": 90, "net": 2.0}, A(2): {"t": 1, "block": 100, "net": 2.0}})
    out = {"race": {}, "liqs": []}
    u.judge(cm, [{"pool": POOL, "block": 100, "tx": "0x", "liquidator": A(5), "user": A(n)} for n in (1, 2, 3, 9)], out)
    # 1＝先に試算できていたが取られた、2＝同じブロックなので先ではない（借金 0 になって外した人も「知っていた」）、3・9＝知らなかった・まだ読んでいなかった
    assert out["race"] == {"sim_first": 1, "lost_race": 2, "unknown": 2} == cm["m"][POOL]["race"]


class Fake:
    """1 市場の偽のチェーン。担保 COLL・借入 USD。割れた人 A(1) の清算は 12 ドルの利益。"""

    def __init__(self, u):
        self.u, self.hf, self.sims, self.down, self.head, self.logs, self.left = u, 9 * 10 ** 17, 0, set(), 5000, [], 0

    def view(self, to, d):
        u, s = self.u, d[:4]
        if to == POOL:
            if s == u.S_RESERVES:
                return encode(["address[]"], [[COLL, USD, WN]])
            if s == u.S_PROVIDER_V3:
                return u.pad(PROV)
            if s == u.S_RDATA:
                i = int(d[-1]) & 0xf
                return W(0, 0, 0, 0, 0, 0, 0, i) + b"".join(u.pad(A(0x300 + 16 * i + k)) for k in range(3)) + W(0)
            if s == u.S_USERCONF:
                return W(2 ** 256 - 1)
            if s == u.S_ACCOUNT:
                return W(2000 * 10 ** 8, 1000 * 10 ** 8, 0, 0, 0, self.hf) if d[-1] == 1 else W(0, 0, 0, 0, 0, 2 ** 256 - 1)
        if to == PROV:
            return u.pad(ORACLE)
        if to == ORACLE:
            return W(10 ** 8) if s in (u.S_UNIT, u.S_PRICE) else None
        if s == u.S_DECIMALS:
            return W(6)
        if s == u.S_V3POOL:
            return u.pad(A(0x900)) if d[-32:] == W(500) else W(0)
        if s == u.S_BALANCE:
            return W({A(0x330): 2000, A(0x322): 1000}.get(to, 0) * 10 ** 6) if d[-1] == 1 else W(10 ** 12)
        return None

    def __call__(self, chain, method, params, timeout=10):
        u = self.u
        u.LOCAL.calls = getattr(u.LOCAL, "calls", 0) + 1
        if chain in self.down:
            raise ConnectionError("connection refused")
        if method == "eth_blockNumber":
            return hex(self.head)
        if method == "eth_getBlockByNumber":
            return {"timestamp": params[0]}
        if method == "eth_getLogs":
            lo, hi = (int(params[0][k], 16) for k in ("fromBlock", "toBlock"))
            return [x for x in self.logs if lo <= int(x["blockNumber"], 16) <= hi]
        if method == "eth_gasPrice":
            return hex(10 ** 9)
        if method == "eth_estimateGas":
            return hex(500_000)
        tx = params[0]
        d = bytes.fromhex(tx["data"][2:])
        if tx["to"] == u.DRY_ADDR:
            self.sims += 1
            paid = decode([u.STEP + "[]", "address", "uint256", "address[]"], d[4:])[1]
            got = self.left if paid == COLL else 12 * 10 ** 6      # 数える通貨が担保なら、売れ残り
            raise u.RpcError({"message": "execution reverted", "data": "0x" + (u.E_NOPROFIT + W(got, u.BIG)).hex()})
        if tx["to"] == u.MULTICALL3:
            calls = decode(["bool", "(address,bytes)[]"], d[4:])[1]
            return "0x" + encode(["(bool,bytes)[]"], [[(r is not None, r or b"") for r in (self.view(t, c) for t, c in calls)]]).hex()
        return "0x" + self.view(tx["to"], d).hex()


def borrow(u, user, block):
    t = next(iter(u.USER_TOPICS))
    return {"address": POOL, "topics": [t, "0x" + "0" * 64, "0x" + user[2:].rjust(64, "0")], "data": "0x", "blockNumber": hex(block)}


def liq(u, user, block, by):
    pad = lambda a: a[2:].rjust(64, "0")  # noqa: E731
    return {"address": POOL, "topics": [u.T_LIQ, "0x" + pad(COLL), "0x" + pad(USD), "0x" + pad(user)], "data": "0x" + "0" * 128 + pad(by) + "0" * 64,
            "blockNumber": hex(block), "transactionHash": "0xaa"}


@pytest.fixture
def world(u, monkeypatch):
    cfg = {"wnative": WN, "cash": [[USD, 6]], "stables": [USD], "keep": [WN, USD], "mids": [WN, USD], "v3": [[A(0x800), []]], "cl": [], "alg": [], "v2": []}
    tb = {"chains": {"a": cfg, "b": cfg}, "markets": [["a", POOL, "ma", A(5)], ["b", POOL, "mb", A(5)]]}
    monkeypatch.setattr(u, "table", lambda: tb)
    f = Fake(u)
    f.logs = [borrow(u, A(1), 4000), borrow(u, A(2), 4001)]
    monkeypatch.setattr(u, "rpc", f)
    return f


def run(u, st):
    st = json.loads(json.dumps(st))      # runner と同じく、毎回 JSON から読み直す
    r = u.step(st)
    json.dumps(r)
    return st, r


def test_whole_step_finds_counts_once_and_other_chain_failure_does_not_stop_it(u, world):
    world.down = {"b"}
    st, r = run(u, {})                                   # 1 回目：設定とログ
    assert r["markets_ready"] == 1 and "b" in [c for c, o in r["chains"].items() if "err" in o] and r["accounts"] == 2
    st, r = run(u, st)                                   # 2 回目：読んで試算
    assert r["opportunities"] == r["positive"] == r["sim_positive_step"] == 1 and 10 < r["est_net_usd"] < 12 and "intents" not in r
    assert r["accounts"] == 1                            # 借金の無い A(2) は外れた
    st, r = run(u, st)
    assert r["positive"] == 0 and r["est_net_usd"] == 0 and r["last_ok"]      # 同じ機会は 1 回だけ数える
    world.head, world.hf = 5100, 2 * 10 ** 18
    world.logs.append(liq(u, A(1), 5050, A(5)))
    u.MEM["a"]["log_t"] = 0
    st, r = run(u, st)
    assert r["race_cum"] == {"sim_first": 1, "lost_race": 1} and r["last_liqs"][0]["ours"]["net"] > 10


def test_list_and_log_position_are_saved_together(u, world):
    st, _ = run(u, {})
    assert "pos" not in st["c"]["a"] and "z" not in st["c"]["a"]["m"][POOL]      # まだ詰めていない回は、どちらも入れない
    u.MEM["a"]["pack_t"] = 0
    st, _ = run(u, st)
    s = st["c"]["a"]
    assert s["pos"]["fwd"] > 0 and set(u.unpack(s["m"][POOL]["z"])) == {A(1)}
    u.MEM.pop("a")                                       # 入れ直し
    st, r = run(u, st)
    assert r["accounts"] >= 1 and u.MEM["a"]["pos"]["fwd"] >= s["pos"]["fwd"]


def test_failed_sims_back_off(u, world, monkeypatch):
    monkeypatch.setattr(u, "simulate", lambda *a: a[-1].append(("sim_revert_swap", "x")))
    st, _ = run(u, {})
    st, r = run(u, st)
    assert r["fail_kind"]["sim_revert_swap"] == 2 and r["positive"] == 0
    skip = st["c"]["a"]["m"][POOL]["skip"][A(1)]
    assert skip[1] == 1 and 20 < skip[0] - time.time() <= 25
    st, r = run(u, st)
    assert r["opportunities"] == 0                       # 間があくまで試さない


def test_leftover_collateral_is_not_a_profit(u, world):
    world.left = 1
    st, _ = run(u, {})
    st, r = run(u, st)
    assert r["positive"] == 0 and r["fail_kind"]["sim_revert_swap"] == 2 and r["candidates"][0]["detail"] == "leftover_collateral"


def test_unread_people_come_back_after_a_failed_read(u, world, monkeypatch):
    st, _ = run(u, {})
    real = u.multicall
    monkeypatch.setattr(u, "multicall", lambda c, calls: (_ for _ in ()).throw(ConnectionError("connection reset")))
    st, r = run(u, st)
    assert r["errors"] == 2 and r["positive"] == 0
    monkeypatch.setattr(u, "multicall", real)
    st, r = run(u, st)
    assert r["positive"] == 2


def test_no_reading_past_the_time_limit(u):
    u.LOCAL.until = time.time() - 1
    with pytest.raises(TimeoutError):
        u.rpc("a", "eth_blockNumber", [])


def test_slow_setup_continues_where_it_stopped(u, world, monkeypatch):
    """混むチェーンでは準備の 4 段が 1 回に収まらない。読めた段は残し、次の回は続きから読む。"""
    real, budget, asked = u._part, [0], []

    def slow(chain, part):
        if budget[0] <= 0:
            raise TimeoutError("timed out")
        budget[0] -= 1
        asked.append((chain, part[0][1][:4]))
        return real(chain, part)
    monkeypatch.setattr(u, "_part", slow)
    monkeypatch.setattr(u, "WORKERS", 1)
    st, n = {}, 0
    while n < 12 and not (st and all(m.get("info") for c in "ab" for m in u.MEM[c]["m"].values())):
        budget[0], n = 1, n + 1
        st, r = run(u, st)
    assert n == 8 and len([a for a in asked if a[1] == u.S_RESERVES]) == 2      # 2 チェーン × 4 段。同じ段を読み直していない
