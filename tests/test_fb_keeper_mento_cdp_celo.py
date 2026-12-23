"""fb_keeper_mento_cdp_celo：偽のチェーンで動かす（ネットワークなし）。数字は 12-23 の本物の回（ブロック 86,107,598〜599）に合わせた。"""
import importlib.util
import json
from pathlib import Path

import pytest
from eth_abi import decode, encode

ROOT = Path(__file__).resolve().parents[1]
UNIT = ROOT / "bots" / "fb_keeper_mento_cdp_celo" / "unit.py"
SENDER = "0x734c6d8ad360dee39a72f63641da9574e1421396"
E18 = 10 ** 18
START = 86_107_598


@pytest.fixture()
def u():
    s = importlib.util.spec_from_file_location("mento_unit", UNIT)
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


class Chain:
    """GBPm のプールは空。安定プールの預かり sp のうち、下限 5,000 を超えた分（全体の 2 割まで）だけ補充できる。市場は 1 GBPm ＝ market USDT。"""

    def __init__(self, u):
        self.u, self.now, self.head = u, 1_798_008_000.0, START
        self.sp, self.market, self.last, self.logs, self.down, self.calls = 5000.8474, 1.3206, 1_796_973_127, [], set(), []
        self.quote_ok = True
        u.rpc, u.time = self.rpc, self

    def time(self):
        return self.now

    def sleep(self, s):
        self.now += s

    def refill(self):
        return max(0.0, min(self.sp * 0.2, self.sp - 5000)) if self.now >= self.last + 300 else 0.0

    def one(self, to, d, done):
        u, s, w = self.u, d[:4], lambda *x: encode(["uint256"] * len(x), [int(v) for v in x])
        name = next((k for k, v in u.POOLS.items() if to in v or (s in (u.S_CONFIG, u.S_REBALANCE) and "0x" + d[-20:].hex() == v[0])), None)
        gbp = name == "GBPm"
        if s == u.S_STATE:
            return w(E18, 1.27611 * E18 if gbp else E18, 1, 1, 0, 3333, 9999 if gbp else 500)
        if s == u.S_RESERVES:
            return w(7591 * E18, 10 ** 12 + (int(self.refill() * E18) if gbp and "GBPm" in done else 0), self.now)
        if s == u.S_CONFIG:
            return w(0, self.last, 300, 1, 0, 0, 0, 0)
        if s == u.S_SP:
            return w(int(self.sp * E18) if gbp else 6000 * E18)
        if s == u.S_REBALANCE:
            assert to == u.STRATEGY
            if not gbp or not self.refill():
                raise ValueError("be8070a8" if not gbp else "d69ce2e6")
            done.add(name)
            return b""
        if s == u.S_OUT:
            return w(E18 / 1.27995 if gbp else E18)
        assert to == u.QUOTER and self.quote_ok
        tin, tout, amt, fee, lim = decode(["(address,address,uint256,uint24,uint160)"], d[4:])[0]
        assert fee == 100 and lim == 0
        if s == u.S_QOUT:
            assert (tin, tout) == (u.USDT, u.USDM)
            return w(amt * 1.0011 / 1e12, 0, 0, 0)
        return w({u.WCELO: 0.0478, u.POOLS["GBPm"][1]: self.market}[tin] * amt / 1e12, 0, 0, 0)

    def rpc(self, method, params, timeout=0):
        self.calls.append(method)
        if method in self.down:
            raise RuntimeError("timeout")
        if method == "eth_blockNumber":
            return hex(self.head)
        if method == "eth_gasPrice":
            return hex(200 * 10 ** 9)
        if method == "eth_getLogs":
            lo, hi = int(params[0]["fromBlock"], 16), int(params[0]["toBlock"], 16)
            assert hi - lo < 5000 and params[0]["address"] == self.u.STRATEGY
            return [x[0] for x in self.logs if lo <= int(x[0]["blockNumber"], 16) <= hi]
        if method == "eth_getTransactionReceipt":
            return next(x[1] for x in self.logs if x[0]["transactionHash"] == params[0])
        d = bytes.fromhex(params[0]["data"][2:])
        if params[0]["to"] != self.u.MULTICALL3:
            return "0x" + encode(["uint256"], [int(self.sp_before * E18)]).hex()
        out, done = [], set()
        for to, allow, data in decode(["(address,bool,bytes)[]"], d[4:])[0]:
            assert allow
            try:
                out.append((True, self.one(to, data, done)))
            except (ValueError, AssertionError) as e:
                out.append((False, bytes.fromhex(str(e)) if isinstance(e, ValueError) else b""))
        return "0x" + encode(["(bool,bytes)[]"], [out]).hex()

    def take(self, block, moved, sp_before, usdt=35.880507, to=None):
        """相手の取引（LiquidityMoved と、送り主への USDT・USDm の移動）。"""
        u, pad = self.u, lambda a: "0x" + a[2:].rjust(64, "0")
        self.sp_before, h = sp_before, "0x" + hex(block)[2:].rjust(64, "a")
        lg = {"address": u.STRATEGY, "topics": [u.T_MOVED + "0" * 56, pad(u.POOLS["GBPm"][0]), pad("0x" + "0" * 40)], "blockNumber": hex(block), "transactionHash": h,
              "data": "0x" + encode(["address", "uint256", "address", "uint256"], [u.POOLS["GBPm"][1], int(moved * E18), u.USDM, int(moved * 1.27675 * E18)]).hex()}
        to = to or u.EARNER
        tr = lambda tok, v: {"address": tok, "topics": [u.T_TRANSFER, pad(to), pad(SENDER)], "data": hex(v)}  # noqa: E731
        self.logs.append((lg, {"from": SENDER, "to": to, "gasUsed": hex(957_000), "effectiveGasPrice": hex(200 * 10 ** 9), "logs": [lg, tr(u.USDT, int(usdt * 1e6)), tr(u.USDM, int(2.4 * E18))]}))


def go(u, st):
    r = u.step(st)
    json.dumps([r, st])
    return r


def test_floor_leaves_nothing_to_take(u):
    """相手の 1 ブロック前と同じ状態：預け入れなしで動く分は 0.8474 GBPm だけ → 機会は 0。"""
    c, st = Chain(u), {}
    r = go(u, st)
    assert r["errors"] == 0 and r["opportunities"] == 0 and r["fail_kind"] == {"no_opportunity": 1}, r
    g = r["table"]["GBPm"]
    assert g["rebalance"] and g["refill"] == pytest.approx(0.8474, abs=1e-3) and g["best"] is None and g["have"] == 0
    assert r["table"]["EURm"]["why"] == "0xbe8070a8" and r["celo_usd"] == 0.0478
    c.sp = 4000.0
    assert go(u, st)["table"]["GBPm"]["why"] == "0xd69ce2e6"


def test_deposits_above_floor_open_once(u):
    """預かりが 7,000 なら 1,400 GBPm が正規に動く。続いている間は 1 回だけ数え、市場の値段が下がれば閉じる。"""
    c, st = Chain(u), {}
    c.sp = 7000.0
    r = go(u, st)
    want = 1400 * 1.3206 - 1400 * 1.27995 * 1.0011
    assert r["positive"] == r["opportunities"] == 1 and r["table"]["GBPm"]["best"]["gross_usd"] == pytest.approx(want, abs=0.01), r
    assert r["est_net_usd"] == pytest.approx(want - u.GAS_UNITS * 200e9 / 1e18 * 0.0478, abs=0.01) and r["open"]["GBPm"]["first_ok"] == START
    c.now += 30
    r = go(u, st)
    assert r["positive"] == 0 and r["sim_positive_now"] == 1 and r["est_net_usd"] == 0
    c.market = 1.27
    r = go(u, st)
    assert r["open"] == {} and r["fail_kind"].get("sim_negative") == 1 and r["sim_positive_now"] == 0


def test_cooldown_and_unreadable_quote(u):
    c, st = Chain(u), {}
    c.sp, c.last = 7000.0, c.now - 299
    assert go(u, st)["opportunities"] == 0
    c.now += 1
    c.quote_ok = False
    r = go(u, st)
    assert r["opportunities"] == 0 and r["table"]["GBPm"]["best"] is None and r["celo_usd"] == 0 and r["gas_usd"] == pytest.approx(0.08)   # 値段が読めないときは高めの値


def test_takes_bypass_and_race(u):
    c, st = Chain(u), {}
    go(u, st)
    c.take(START + 1, 1250.1, 5000.8474)
    c.head, c.now = START + 20, c.now + 20
    r = go(u, st)
    t = r["last_takes"][0]
    assert t["bypass"] is True and t["kept_usd"] == pytest.approx(38.2805, abs=1e-3) and t["sp_before"] == 5000.85 and r["earner_seen"] == 1
    assert r["race_cum"] == {"lost_race": 1} and "race_lost" not in r["fail_kind"]           # 下限を越えた回は、こちらの取り逃しに数えない
    c.sp = 7000.0
    go(u, st)
    c.take(START + 25, 1400, 7000.0, to="0x" + "11" * 20)
    c.head += 20
    r = go(u, st)
    assert r["last_takes"][-1]["bypass"] is False and r["last_takes"][-1]["race"] == "won_race" and r["earner_seen"] == 1 and r["scan_left"] == 0


def test_starts_at_evidence_and_scans_in_chunks(u):
    c, st = Chain(u), {}
    c.head = u.LOG_FROM + 30_000
    c.take(86_107_599, 1250.1, 5000.8474)
    r = go(u, st)
    assert r["earner_seen"] == 1 and r["scan_left"] > 0 and "race" not in r["last_takes"][0]        # 動き始める前の回は勝ち負けに数えない
    go(u, st)
    assert go(u, st)["scan_left"] == 0 and len(st["takes"]) == 1


def test_errors_are_counted(u):
    c, st = Chain(u), {}
    c.down = {"eth_getLogs"}
    r = go(u, st)
    assert r["errors"] == 1 and set(r["table"]) == set(u.POOLS)
    c.down = {"eth_call"}
    r = go(u, st)
    assert r["errors"] >= 1 and "timeout" in r["last_error"] and r["positive"] == 0
