"""fb_keeper_ripcord：偽のチェーンで動かす（ネットワークなし）。数字は 11-08 の本物の回（公開 RPC で読んだ）に合わせた。"""
import importlib.util
from pathlib import Path

import pytest
from eth_abi import decode, encode

ROOT = Path(__file__).resolve().parents[1]
UNIT = ROOT / "bots" / "fb_keeper_ripcord" / "unit.py"
ETH3X = "0x1434f1eae027b0f30071e0b858449a522a5c4b25"
KEY = "ethereum:" + ETH3X
VENUE = "UniswapV3ExchangeAdapterV2"
# 0x13855ad551e9e802fd661a95c97b0deb783ba335049180891ca0e9b5b9524834 の入力
REAL_INPUT = ("0x095f0273" + "20".rjust(64, "0") + "1a".rjust(64, "0") + "556e6973776170563345786368616e6765416461707465725632".ljust(64, "0"))


class Chain:
    def __init__(self, u):
        self.u, self.now, self.head = u, 1_000_000.0, {"ethereum": 1000, "base": 5000, "arbitrum": 9000}
        self.lev, self.reward_from, self.reward_to = {}, None, None      # ETH3x の報酬が出ているブロックの範囲
        self.gas_price, self.logs, self.down, self.revert, self.bad = 300_000_000, [], set(), None, set()
        u.rpc = self.rpc
        u.time = self

    def time(self):
        return self.now

    def sleep(self, s):
        self.now += s

    def tick(self, n=3):
        self.now += 30
        self.head = {"ethereum": self.head["ethereum"] + n, "base": self.head["base"] + 150, "arbitrum": self.head["arbitrum"] + 120}

    def open_at(self, addr, b):
        return addr == ETH3X and self.reward_from is not None and self.reward_from <= b < (self.reward_to or 1 << 60)

    def view(self, chain, to, d, b):
        u, w = self.u, lambda *x: encode(["uint256"] * len(x), x)
        s = d[:4]
        if s == u.S_BALANCE:
            return w(7 * 10 ** 17)
        if s == u.S_PRICE:
            return w(147_779_000_000)
        if s == u.S_LEVERAGE:
            return w(3_605_000_000_000_000_000 if self.open_at(to, b) else self.lev.get(to, 2 * 10 ** 18))
        if s == u.S_REWARD:
            return w(10 ** 17 if self.open_at(to, b) else 0)
        if s == u.S_CONFIG:
            return w(10 ** 17, 3_535_500_000_000_000_000, 2 * 10 ** 16, 1)
        assert s == u.S_VENUES
        return encode(["string[]"], [[VENUE]])

    def rpc(self, chain, method, params, timeout=0):
        if chain in self.down:
            raise RuntimeError("timeout")
        if method == "eth_blockNumber":
            return hex(self.head[chain])
        if method == "eth_gasPrice":
            return hex(self.gas_price)
        if method == "eth_getLogs":
            f = params[0]
            return [x for x in self.logs if x["chain"] == chain and int(f["fromBlock"], 16) <= int(x["blockNumber"], 16) <= int(f["toBlock"], 16)]
        tx, tag = params
        b = self.head[chain] if tag == "latest" else int(tag, 16)
        d = bytes.fromhex(tx["data"][2:])
        if d[:4] == self.u.S_AGG:
            rows = decode(["(address,bool,bytes)[]"], d[4:])[0]
            return "0x" + encode(["(bool,bytes)[]"], [[(t.lower() not in self.bad, self.view(chain, t.lower(), x, b)) for t, _, x in rows]]).hex()
        if d[:4] == self.u.S_RIPCORD:
            why = self.revert or (None if self.open_at(tx["to"], b) else "Must be above incentivized leverage ratio")
            if why:
                raise self.u.RpcError({"code": 3, "message": "execution reverted: " + why, "data": "0x08c379a0" + encode(["string"], [why]).hex()})
            return "0x" if method == "eth_call" else hex(828_356)
        return "0x" + self.view(chain, tx["to"], d, b).hex()

    def take(self, b, tx="0xaa"):
        self.reward_to = b
        self.logs.append({"chain": "ethereum", "address": ETH3X, "blockNumber": hex(b), "transactionHash": tx,
                          "data": "0x" + encode(["uint256"] * 4, [36 * 10 ** 17, 32 * 10 ** 17, 1, 10 ** 17]).hex()})


@pytest.fixture
def u():
    s = importlib.util.spec_from_file_location("ripcord", UNIT)
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


@pytest.fixture
def c(u):
    return Chain(u)


def test_calldata_is_the_winners(u):
    assert u.ripcord_data(VENUE) == REAL_INPUT


def test_quiet(u, c):
    st = {}
    r = u.step(st)
    assert (r["opportunities"], r["positive"], r["errors"], len(r["table"])) == (0, 0, 0, 10)
    assert r["fail_kind"] == {"no_opportunity": 1} and r["eth_usd"] == 1477.79


def test_distance_matches_note(u):
    assert round(u.drop_to_line(3.101, 3.5355) * 100, 1) == 5.5
    assert round(u.drop_to_line(1.936, 3.0) * 100, 1) == 27.5
    assert u.drop_to_line(1.0, 3.0) is None                              # 畳まれている指数


def test_open_counts_once_then_won(u, c):
    st = {}
    u.step(st)
    c.reward_from = 1002
    c.tick()                                                             # 1003
    r = u.step(st)
    want = 0.1 - 828_356 * 300_000_000 * 1.25 / 1e18
    assert (r["opportunities"], r["positive"]) == (1, 1)
    assert r["est_net_usd"] == pytest.approx(want * 1477.79, rel=1e-3)
    assert r["ready"][0]["data"] == REAL_INPUT and r["ready"][0]["to"] == ETH3X
    c.tick()
    r = u.step(st)
    assert (r["opportunities"], r["positive"], r["est_net_usd"], len(r["ready"])) == (0, 0, 0, 1)
    c.take(1008)
    c.tick()                                                             # 1009
    r = u.step(st)
    t = r["last_takes"][0]
    assert t["race"] == "won_race" and t["reward_eth"] == 0.1 and (t["open_sec"], t["open_end"]) == (60, "closed")
    assert r["race_cum"] == {"won_race": 1} and st["open"] == {}
    c.tick()
    assert u.step(st)["race_cum"] == {"won_race": 1}                      # 同じ取引を 2 回数えない


def test_taken_between_looks_is_lost(u, c):
    st = {}
    u.step(st)
    c.reward_from = 1001
    c.take(1002)
    c.tick()
    r = u.step(st)
    assert r["race_cum"] == {"lost_race": 1} and r["fail_kind"]["race_lost"] == 1 and r["positive"] == 0


def test_race_of(u):
    assert [u.race_of(f, b) for f, b in ((None, 5), (5, 5), (5, 6), (5, 7))] == ["lost_race", "lost_race", "unknown", "won_race"]


def test_gas_eats_reward(u, c):
    c.reward_from, c.gas_price = 0, 124 * 10 ** 9                        # 12-04 の値下がりのときのガス価格
    r = u.step({})
    assert (r["opportunities"], r["positive"], r["ready"]) == (1, 0, []) and r["fail_kind"] == {"sim_negative": 1}


def test_revert_is_not_positive(u, c):
    c.reward_from, c.revert = 0, "Too little received"
    st = {}
    r = u.step(st)
    assert r["positive"] == 0 and r["fail_kind"] == {"sim_revert_protocol": 1} and st["open"][KEY]["why"] == "Too little received"


def test_closed_without_take(u, c):
    """12-25 から、開いている間は 1 回の中で 約 24 秒見続ける（ここの先頭は進まない）ので、閉じたと分かるのは 24 + 30 秒後。"""
    st = {}
    c.reward_from = 0
    u.step(st)
    c.reward_to = 1001
    c.tick()
    r = u.step(st)
    assert r["last_closed"][0]["sec"] == 54 and not st["open"] and not st["race_cum"]


def test_one_chain_down_does_not_stop_others(u, c):
    c.down = {"base"}
    c.reward_from = 0
    r = u.step({})
    assert r["positive"] == 1 and r["errors"] == 1 and len(r["table"]) == 6


def test_unread_contract_is_an_error_not_closed(u, c):
    st = {}
    c.reward_from = 0
    u.step(st)
    c.bad = {ETH3X}
    c.tick()
    r = u.step(st)
    assert r["errors"] == 1 and KEY in st["open"] and not st["closed"]


def test_no_price_no_positive(u, c):
    c.reward_from, c.bad = 0, {u.ETH_USD}
    r = u.step({})
    assert r["positive"] == 0 and r["fail_kind"] == {"price_unreliable": 1}


def test_long_stop_skips_and_says_so(u, c):
    st = {}
    u.step(st)
    c.head["base"] += 10_000
    r = u.step(st)
    assert r["skipped_blocks"] == 10_000 - u.MAX_LOG_RANGE - 1


def test_paper_only():
    t = UNIT.read_text(encoding="utf-8")
    assert "8545/paper/" in t and "8545/live" not in t and "sendRawTransaction" not in t
    assert not (UNIT.parent / "live").exists()


def moving(u, c, every=12):
    """Ethereum の先頭が、時間とともに 1 ブロックずつ進む偽のチェーン。"""
    t0, h0, inner = c.now, c.head["ethereum"], c.rpc

    def rpc(chain, method, params, timeout=0):
        c.head["ethereum"] = h0 + int((c.now - t0) // every)
        return inner(chain, method, params, timeout)
    u.rpc = rpc


def test_near_line_watches_each_block_and_sees_a_two_block_window(u, c):
    """線のすぐ手前では毎ブロック見る。2 ブロックだけ開いて取られた回でも、開いたブロックで見つけている。"""
    moving(u, c)
    c.lev[ETH3X] = 3_520_000_000_000_000_000                              # 線 3.5355 まで 約 0.2%
    c.reward_from = 1001                                                 # 12 秒後に開く
    st = {}
    r = u.step(st)
    assert r["watched"] >= 1 and (r["opportunities"], r["positive"], len(r["ready"])) == (1, 1, 1)
    assert st["open"][KEY]["first_ok"] == 1001
    c.take(1003)
    c.now += 14
    r = u.step(st)
    assert r["race_cum"] == {"won_race": 1}


def test_far_from_line_looks_once(u, c):
    moving(u, c)
    t = c.now
    r = u.step({})
    assert r["watched"] == 0 and c.now == t


def test_watch_stops_on_time_and_on_error(u, c):
    c.lev[ETH3X] = 3_520_000_000_000_000_000
    t = c.now
    r = u.step({})                                                       # 先頭が進まない：読み直さず、時間でやめる
    assert r["watched"] == 0 and r["errors"] == 0 and u.WATCH_SEC <= c.now - t <= u.WATCH_SEC + u.WATCH_GAP
    calls, inner = [], c.rpc

    def rpc(chain, method, params, timeout=0):
        if chain == "ethereum" and method == "eth_blockNumber":
            calls.append(1)
            if len(calls) > 1:
                raise RuntimeError("timeout")
        return inner(chain, method, params, timeout)
    u.rpc = rpc
    r = u.step({})
    assert len(calls) == 2 and r["errors"] == 1


@pytest.mark.parametrize("msg,errors", (("no capacity for lane paper", 0), ("timeout", 1)))
def test_busy_relay_is_asked_once_more(u, c, msg, errors):
    inner, n = c.rpc, []

    def rpc(chain, method, params, timeout=0):
        if chain == "arbitrum" and not n:
            n.append(1)
            raise RuntimeError(msg)
        return inner(chain, method, params, timeout)
    u.rpc = rpc
    r = u.step({})
    assert r["errors"] == errors and len(r["table"]) == (10 if not errors else 9)
