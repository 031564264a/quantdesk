"""bots/fb_redeem_spectra_pt_multi のテスト。ネットワークなし。偽のチェーン（名簿・PT・IBT・Curve のプール）を Multicall の形で答える。"""
import importlib.util
import time
from pathlib import Path

import pytest
from eth_abi import decode, encode

UNIT = "fb_redeem_spectra_pt_multi"
ROOT = Path(__file__).resolve().parents[1]
UNITDIR = ROOT / "bots" / UNIT
USDC = "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48"


def load():
    s = importlib.util.spec_from_file_location(UNIT + "_unit", UNITDIR / "unit.py")
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


def a(n):
    return "0x" + hex(n)[2:].rjust(40, "0")


def to_addr(arg):
    return "0x" + arg[12:32].hex()


class Fake:
    """PT 4 個：0＝満期を過ぎて安い（USDC）、1＝満期を過ぎて差なし、2＝満期前、3＝満期を過ぎて安いが元の通貨がドルでない。"""

    def __init__(self, u, now):
        self.u, self.now = u, now
        self.reg, self.fac = u.CHAINS["ethereum"][0], u.CHAINS["ethereum"][1][0]
        self.pts = [a(0x100 + i) for i in range(4)]
        self.ibts = [a(0x200 + i) for i in range(4)]
        self.pools = [a(0x300 + i) for i in range(4)]
        self.mat = [now - 86400, now - 86400, now + 5 * 86400, now - 86400]
        self.und = [USDC, USDC, USDC, a(0x999)]
        # プールでの PT の値段（IBT 1 枚で買える PT の枚数）。定価は 1 PT ＝ 1 IBT、IBT 1 枚 ＝ 元の通貨 1.25 枚
        self.rate = [1.02, 0.999, 1.05, 1.03]
        self.calls = 0
        self.dead = False

    def one(self, to, data):
        u, s, arg = self.u, data[:4], data[4:]
        n = int.from_bytes(arg[:32], "big") if len(arg) >= 32 else 0
        word = lambda v: (True, int(v).to_bytes(32, "big"))              # noqa: E731
        adr = lambda v: (True, bytes.fromhex(v[2:]).rjust(32, b"\0"))    # noqa: E731
        if to == self.reg:
            return word(4) if s == u.S["pTCount()"] else adr(self.pts[n])
        if to == self.fac:
            return word(4) if s == u.S["pool_count()"] else adr(self.pools[n])
        if to in u.CHAINS["ethereum"][1]:
            return word(0)
        if to in self.pts:
            i = self.pts.index(to)
            if s == u.S["maturity()"]:
                return word(self.mat[i])
            if s == u.S["getIBT()"]:
                return adr(self.ibts[i])
            if s == u.S["decimals()"]:
                return word(18)
            if s == u.S["previewRedeemForIBT(uint256)"]:
                return word(n)
        if to in self.ibts:
            i = self.ibts.index(to)
            if s == u.S["decimals()"]:
                return word(18)
            if s == u.S["asset()"]:
                return adr(self.und[i])
            if s == u.S["convertToAssets(uint256)"]:
                return word(n * 125 // 100 // 10 ** 12)                 # IBT 18 桁 → 元の通貨 6 桁
            if s == u.S["maxRedeem(address)"]:                          # 持ち主が引き出せる量。IBT を持つのは PT の契約だけ
                return word(10 ** 24 if to_addr(arg) == self.pts[i] else 0)
        if to in self.pools:
            i = self.pools.index(to)
            if s == u.S["coins(uint256)"]:
                return adr((self.ibts[i], self.pts[i])[n])              # 0＝IBT、1＝PT
            if s == u.S["balances(uint256)"]:
                return word(100_000 * 10 ** 18)
            if s == u.S["get_dy(uint256,uint256,uint256)"]:
                amt = int.from_bytes(arg[64:96], "big")
                # 入れるほど値段が悪くなる：10 万枚入れると率が 0.05 下がる
                return word(int(amt * (self.rate[i] - 0.05 * amt / (100_000 * 10 ** 18))))
            if s == u.S["get_dy(int128,int128,uint256)"]:
                return (False, b"")
        if to in (USDC, a(0x999)) and s == u.S["decimals()"]:
            return word(6)
        return (False, b"")

    def rpc(self, chain, method, params, timeout=25):
        self.calls += 1
        if self.dead:
            raise self.u.RpcError('{"message": "no capacity"}')
        assert chain == "ethereum" and method == "eth_call" and params[0]["to"] == self.u.MULTICALL
        raw = bytes.fromhex(params[0]["data"][2:])
        assert raw[:4] == self.u.S_TRY
        _, calls = decode(["bool", "(address,bytes)[]"], raw[4:])
        return "0x" + encode(["(bool,bytes)[]"], [[self.one(t.lower(), d) for t, d in calls]]).hex()


@pytest.fixture()
def env(monkeypatch):
    u = load()
    f = Fake(u, time.time())
    monkeypatch.setattr(u, "rpc", f.rpc)
    monkeypatch.setattr(u, "ORDER", ["ethereum"])
    return u, f


def test_counts_only_expired_usd_gap(env):
    u, f = env
    st = {}
    r = u.step(st)
    assert r["errors"] == 0, r
    c = r["chains"]["ethereum"]
    assert c["n_pt"] == 4 and c["pools"] == 4 and c["expired_pools"] == 3
    # 満期を過ぎた USDC の 1 個だけが機会。満期前（率 1.05）は数えない
    assert r["opportunities"] == 1 and [o["pt"] for o in c["opps"]] == [f.pts[0]]
    o = c["opps"][0]
    # 率 1.02 − 0.05x の最大は x＝0.2（2 万枚）で 2 万 × 0.01 ＝ 200 IBT ＝ 250 USDC
    assert o["gap"] == pytest.approx(250.0, rel=1e-6) and o["size"] == pytest.approx(25_000.0, rel=1e-6)
    assert o["net_usd"] == pytest.approx(250.0 - u.GAS_USD["ethereum"], rel=1e-6)
    # 試算ではないので positive は数えない
    assert r["positive"] == 0 and r["positive_verified"] == 0 and r["fail_kind"]["model_only"] == 1
    # ドルでない元の通貨は観測だけ
    assert [x["pt"] for x in c["gaps_other"]] == [f.pts[3]] and "net_usd" not in c["gaps_other"][0]
    # 満期が近い PT が出る
    assert [x["pt"] for x in c["next_maturities"]] == [f.pts[2]] and c["next_maturities"][0]["pool"] is True


def test_listing_is_cached_and_gap_close_is_recorded(env):
    u, f = env
    st = {}
    u.step(st)
    first = f.calls
    st["seen"]["ethereum"][f.pools[0]] -= 7200          # 2 時間前から開いていたことにする
    r = u.step(st)
    assert f.calls - first < first                       # 名簿は読み直さない
    assert r["chains"]["ethereum"]["opps"][0]["open_hours"] == pytest.approx(2.0, abs=0.1)
    f.rate[0] = 0.99                                     # 差が消えた
    r = u.step(st)
    assert r["opportunities"] == 0 and r["fail_kind"].get("no_opportunity") == 1
    assert r["closed"][-1]["pool"] == f.pools[0] and r["closed"][-1]["open_hours"] >= 2.0
    assert st["seen"]["ethereum"] == {}


def test_dust_and_rpc_failure(env):
    u, f = env
    f.rate[0] = 1.0002                                   # 最大でも 1 ドル未満
    r = u.step({})
    assert r["opportunities"] == 0 and r["fail_kind"].get("dust_skipped") == 1
    f.dead = True
    st = {}
    r = u.step(st)
    assert r["errors"] == 1 and r["fail_kind"] == {"rpc_denied": 1} and r["opportunities"] == 0
    assert "lists" in st and st["lists"] == {}


def test_rotates_chains(monkeypatch):
    u = load()
    seen = []

    def rpc(chain, method, params, timeout=25):
        seen.append(chain)
        raise u.RpcError("x")

    monkeypatch.setattr(u, "rpc", rpc)
    st = {}
    for _ in range(len(u.ORDER) + 1):
        u.step(st)
    assert seen == u.ORDER + u.ORDER[:1]


def test_self_contained_and_paper_only():
    src = (UNITDIR / "unit.py").read_text(encoding="utf-8")
    for bad in ("private" + "_key", "mnemo" + "nic", "8545/" + "live", "import quantdesk", "from bots"):
        assert bad not in src
    assert not (UNITDIR / "live").exists()
    assert "0xdb731450e065ea7f6bef6d27e88dd07d6e2d1af5" in src and "0x4ef5fd0a6f3707527f5c2a8358eeffaeed4307a5f2243df2f5d31d16b7e0ea42" in src
