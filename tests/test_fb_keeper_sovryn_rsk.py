"""fb_keeper_sovryn_rsk：偽のチェーンで動かす（ネットワークなし）。"""
import importlib.util
import json
from pathlib import Path

import pytest
from eth_abi import decode, encode

ROOT = Path(__file__).resolve().parents[1]
UNIT = ROOT / "bots" / "fb_keeper_sovryn_rsk" / "unit.py"
A, B, C = "aa" * 32, "bb" * 32, "cc" * 32
DAY = 86400
WINNER = "0x7e316034d5d0057d8a6924eba790de9fc46caedf"


@pytest.fixture
def u(monkeypatch):
    s = importlib.util.spec_from_file_location("sov", UNIT)
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


class Chain:
    """30 秒 1 ブロック。loans：id → [(そのブロックから, 期限)]。"""

    def __init__(self, u, clock):
        self.u, self.clock, self.paused, self.calls = u, clock, False, []
        self.head, self.loans, self.token, self.coll, self.reverts, self.txs, self.usd = 1000, {}, {}, {}, {}, {}, 45000
        self.gas_price, self.down = 26_000_000, False
        u.rpc = self.rpc
        u.time = clock

    def add(self, i, end, token=None, coll=10 ** 17):
        self.loans[i], self.token[i], self.coll[i] = [(0, end)], token or self.u.WRBTC, coll

    def end(self, i, blk):
        return [e for b, e in self.loans.get(i, [(0, 0)]) if b <= blk][-1]

    def row(self, i, blk):
        x = [0] * 15
        x[0], x[1], x[2], x[4], x[12] = bytes.fromhex(i), self.u.DOC, self.token.get(i, self.u.WRBTC), self.coll.get(i, 0), self.end(i, blk)
        return tuple(x)

    def blk(self, tag):
        return self.head + 1 if tag == "pending" else self.head if tag == "latest" else int(tag, 16)

    def view(self, to, d, tag):
        u, b, w = self.u, self.blk(tag), lambda *x: encode(["uint256"] * len(x), x)
        s = d[:4]
        if s == u.S_AGG:
            return encode(["(bool,bytes)[]"], [[(True, self.view(t, x, tag)) for t, _, x in decode(["(address,bool,bytes)[]"], d[4:])[0]]])
        if s == u.S_LOAN:
            return encode([u.LOAN], [self.row(d[4:36].hex(), b)])
        if s == u.S_LIST:
            return encode([u.LOAN + "[]"], [[self.row(i, b) for i in self.loans if self.end(i, b)]])
        return {u.sel("isProtocolPaused()"): lambda: w(int(self.paused)), u.sel("getCurrentBlockTimestamp()"): lambda: w(int(self.clock.now)),
                u.sel("getBlockNumber()"): lambda: w(b), u.sel("rolloverBaseReward()"): lambda: w(15 * 10 ** 13),
                u.sel("queryRate(address,address)"): lambda: w(self.usd * 10 ** 18, 10 ** 18)}[s]()

    def rpc(self, method, params, timeout=0):
        self.calls.append((method, params))
        if self.down:
            raise RuntimeError("timeout")
        if method == "eth_gasPrice":
            return hex(self.gas_price)
        if method == "eth_getBlockByNumber":
            b = int(params[0], 16)
            return {"timestamp": hex(int(self.clock.now) - 30 * (self.head - b)), "transactions": [t for t in self.txs.values() if t["blk"] == b]}
        if method == "eth_getTransactionReceipt":
            return self.txs[params[0]]["receipt"]
        tx, tag = params[0], params[1]
        d = bytes.fromhex(tx["data"][2:])
        if d[:4] != self.u.S_ROLL:
            return "0x" + self.view(tx["to"], d, tag).hex()
        i = d[4:36].hex()
        why = "Paused" if self.paused else "healthy position" if self.end(i, self.blk(tag)) - 3600 > self.clock.now else self.reverts.get(i)
        if why:      # 本物の Rootstock のノードの返し方
            raise self.u.RpcError({"code": -32015, "message": "VM Exception while processing transaction: revert " + why, "data": "0x08c379a0" + encode(["string"], [why]).hex()})
        return "0x" if method == "eth_call" else hex(1_260_028)

    def take(self, i, blk, by=WINNER, reward=3 * 10 ** 14, status="0x1"):
        self.loans[i].append((blk, self.end(i, blk) + 28 * DAY))
        h = "0x" + i[:4] + "%060x" % blk
        data = encode(["uint256", "uint256", "uint256", "address", "uint256"], [1, 1, 1, by, reward])
        self.txs[h] = {"hash": h, "blk": blk, "to": self.u.PROTOCOL, "from": by, "input": self.u.roll_data(i), "transactionIndex": "0x2", "gasPrice": "0x4532be0",
                       "receipt": {"status": status, "gasUsed": "0x131a47", "logs": [{"topics": [self.u.T_ROLL, "0x", "0x", "0x" + i], "data": "0x" + data.hex()}]}}


class Clock:
    def __init__(self):
        self.now, self.slept = 1_800_000_000.0, 0

    def time(self):
        return self.now

    def sleep(self, s):
        self.slept += s
        self.now += s


@pytest.fixture
def ch(u):
    return Chain(u, Clock())


def go(ch, state, blocks=1):
    ch.head += blocks
    ch.clock.now += 30 * blocks
    return ch.u.step(state)


def test_calldata_is_what_the_winner_sent(u):
    i = "11d58b3fb62b8f324fe68ecc9cd04c6c1a7dfb93ea2a1558d190c9363a717a8c"      # 0x593879c8… の入力
    assert u.roll_data(i) == "0xcf0eda84" + i + "0" * 62 + "40" + "0" * 64


def test_paused_reads_once_a_minute_and_counts_nothing(ch):
    ch.paused = True
    ch.add(A, int(ch.clock.now) - DAY)
    st = {}
    for _ in range(10):
        r = go(ch, st)
        assert (r["paused"], r["opportunities"], r["positive"], r["est_net_usd"], r["errors"]) == (1, 0, 0, 0.0, 0)
        assert "ready" not in r and "intents" not in r
    assert len(ch.calls) == 5 and {m for m, _ in ch.calls} == {"eth_call"}


def test_unpause_counts_each_overdue_loan_once(ch):
    ch.paused = True
    now, st = int(ch.clock.now), {}
    ch.add(A, now - DAY)
    ch.add(B, now - 9 * DAY)
    ch.reverts[B] = "unhealthy position"
    go(ch, st)
    ch.paused = False
    r = go(ch, st, 3)
    assert r["paused"] == 0 and r["unpaused"]["block"] == ch.head + 1
    assert (r["opportunities"], r["positive"], r["sim_positive_step"]) == (1, 1, 1)
    want = (3e14 - int(1_260_028 * 1.05) * 26e6 * 3) / 1e18 * 45000
    assert r["est_net_usd"] == pytest.approx(want, abs=1e-3) and 0 < want < 13.5
    assert r["ready"][0]["loan"] == A and r["ready"][0]["data"] == ch.u.roll_data(A)
    assert r["fail_kind"] == {"sim_revert_protocol": 1} and r["open_by_why"] == {"ok": 1, "unhealthy position": 1}
    n = len(ch.calls)
    r = go(ch, st, 3)
    assert r["opportunities"] == 1 and r["positive"] == 0 and r["est_net_usd"] == 0
    assert not [1 for m, p in ch.calls[n:] if B in json.dumps(p) and ch.u.S_ROLL.hex() in json.dumps(p)]      # 断られた借りは 1 時間 試さない


def test_token_collateral_and_tiny_loans_are_not_counted(ch):
    now = int(ch.clock.now)
    ch.add(A, now - DAY, token=ch.u.DOC, coll=10 ** 24)
    ch.add(B, now - DAY, coll=5 * 10 ** 14)
    r = go(ch, {})
    assert r["opportunities"] == 0 and r["open_by_why"] == {"not_counted": 2} and r["fail_kind"] == {"no_opportunity": 1}


def test_waits_for_the_window_then_simulates(ch):
    ch.add(A, int(ch.clock.now) + 3600 + 30 + 31 + 20)
    st = {}
    r = go(ch, st)
    assert r["opportunities"] == 0 and r["next_open_in_sec"] == 51
    r = go(ch, st)
    assert 20 < ch.clock.slept < 25 and r["positive"] == 1 and r["ready"][0]["late_sec"] <= 2


@pytest.mark.parametrize("gap,race", [(1, "unknown"), (2, "won_race")])
def test_race_after_our_simulation(ch, gap, race):
    ch.add(A, int(ch.clock.now) - DAY)
    st = {}
    go(ch, st)
    first = ch.head
    ch.take(A, first + gap)
    r = go(ch, st, 5)
    t = r["last_takes"][0]
    assert (t["race"], t["block"], t["by"], t["gas"], t["index"], t["bids"]) == (race, first + gap, WINNER, 1251911, 2, 1)
    assert r["race_cum"][race] == 1 and r["reward_check"] == {"same": 1, "different": 0}
    assert st["book"][A]["end"] == ch.end(A, ch.head) and "first_ok" not in st["book"][A]
    assert go(ch, st)["race_cum"][race] == 1


def test_taken_before_we_saw_it_is_lost(ch):
    ch.add(A, int(ch.clock.now) - DAY)
    ch.reverts[A] = "price disagreement"
    st = {}
    go(ch, st)
    ch.take(A, ch.head + 7, reward=2 * 10 ** 14)
    r = go(ch, st, 25)
    assert r["last_takes"][0]["race"] == "lost_race" and r["last_takes"][0]["block"] == ch.head - 18
    assert r["fail_kind"]["race_lost"] == 1 and r["reward_check"] == {"same": 0, "different": 1}


def test_closed_loan_and_borrower_change_are_not_races(ch):
    now = int(ch.clock.now)
    ch.add(A, now - DAY)
    ch.add(B, now - DAY)
    st = {}
    go(ch, st)
    ch.loans[A].append((ch.head + 1, 0))
    ch.loans[B].append((ch.head + 1, now + 40 * DAY))
    r = go(ch, st, 2)
    assert A not in st["book"] and st["book"][B]["end"] == now + 40 * DAY and r["race_cum"] is None


def test_gas_above_reward_is_negative(ch):
    ch.add(A, int(ch.clock.now) - DAY)
    ch.gas_price = 10 ** 8
    r = go(ch, {})
    assert r["positive"] == 0 and r["est_net_usd"] == 0 and r["fail_kind"] == {"sim_negative": 1}


def test_no_price_counts_nothing(ch):
    ch.add(A, int(ch.clock.now) - DAY)
    ch.usd = 0
    r = go(ch, {})
    assert r["positive"] == 0 and r["fail_kind"] == {"price_unreliable": 1}


def test_rpc_failure_is_an_error_not_paused(ch):
    ch.down = True
    r = go(ch, {})
    assert r["errors"] == 1 and "paused" not in r and r["fail_kind"] == {"rpc_denied": 1}


def test_paused_again_drops_the_old_list(ch):
    ch.add(A, int(ch.clock.now) - DAY)
    st = {}
    go(ch, st)
    ch.paused = True
    r = go(ch, st)
    assert r["paused"] == 1 and "book" not in st and r["opportunities"] == 0
    json.dumps(st)


def test_paper_only():
    s = UNIT.read_text(encoding="utf-8")
    assert "127.0.0.1:8545/paper/rsk" in s and "/live/" not in s and "sendRaw" not in s and "intents" not in s
    assert not (UNIT.parent / "live").exists()
