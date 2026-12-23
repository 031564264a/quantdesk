"""fb_liq_revert_base_aero のテスト（ネットワークなし。中継の代わりに偽の rpc を差し込む）。"""
import importlib.util
import math
import pathlib
import re

import pytest
import requests
from eth_abi import decode, encode

ROOT = pathlib.Path(__file__).resolve().parents[1]
SRC = ROOT / "bots" / "fb_liq_revert_base_aero" / "unit.py"
NV = "0xb20000000000000000000078ee7ce2fe4908108c"      # NVDAc（8 桁）
POOL = "0xf668e21993f0acd7ab00bb1cfbaed0df28a3c8ec"
GAUGE = "0x230ec639ae09b4cdea38b5665910e3b10f1b8eb8"
SQRT = int(math.sqrt(1e8 / 130e6) * 2 ** 96)             # 1 NVDAc ＝ 130 USDC（token0 ＝ USDC、token1 ＝ NVDAc）


def load():
    spec = importlib.util.spec_from_file_location("fb_liq_revert_base_aero_unit", SRC)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


class Chain:
    """偽のチェーン。info：番号 → (借金, 評価額, 担保, 払う額, 受け取る額) か 取り消しの bytes。liq：番号 → (amount0, amount1) か 取り消しの 0x…。"""

    def __init__(self, u, info, liq=None, held=("111",), staked=("222",), logs=()):
        self.u, self.info, self.liq, self.held, self.staked, self.logs, self.head, self.calls = u, info, liq or {}, list(held), list(staked), list(logs), 1000, []

    def words(self, *xs):
        return b"".join(int(x, 16).to_bytes(32, "big") if isinstance(x, str) else x.to_bytes(32, "big") for x in xs)

    def answer(self, to, data):
        u, s, arg = self.u, data[:10], bytes.fromhex(data[10:])
        if to == u.ETH_USD_FEED:
            return True, self.words(1, 1500 * 10 ** 8, 0, 0, 1)
        if to == u.VAULT and s == u.S_VINFO:
            return True, self.words(sum(v[0] for v in self.info.values() if isinstance(v, tuple)), 0, 0, 0, 0, 0)
        if to == u.NFT and s == u.S_BAL:
            return True, self.words(len(self.held))
        if to == u.NFT and s == u.S_IDX:
            return True, self.words(int(self.held[u.word(arg, 1)]))
        if s == u.S_GAUGE:
            return True, self.words(GAUGE if to == POOL else u.ZERO)
        if s == u.S_STAKED:
            return True, encode(["uint256[]"], [[int(x) for x in self.staked] if to == GAUGE else []])
        if to == u.VAULT and s == u.S_LOANS:
            return True, self.words(1 if isinstance(self.info.get(str(u.word(arg))), (tuple, bytes)) else 0)
        if to == u.VAULT and s == u.S_INFO:
            v = self.info.get(str(u.word(arg)))
            return (True, self.words(*v)) if isinstance(v, tuple) else (False, v or bytes.fromhex("ddeb79ba"))
        if to == u.NFT and s == u.S_POS:
            return True, self.words(0, 0, u.USDC, NV, 10, 0, 0, 1, 0, 0, 0, 0)
        if s == u.S_POOL:
            hit = to == u.FACTORIES[0] and {u.adr(arg, 0), u.adr(arg, 1)} == {u.USDC, NV} and u.word(arg, 2) == 10
            return True, self.words(POOL if hit else u.ZERO)
        if s == u.S_BAL:
            return True, self.words(10 ** 12)
        if s == u.S_SLOT0:
            return True, self.words(SQRT, 0, 0, 0, 0, 1)
        if s == u.S_FEE:
            return True, self.words(100)
        return False, b""

    def rpc(self, method, params, timeout=20):
        u = self.u
        self.calls.append(method)
        if method == "eth_blockNumber":
            return hex(self.head)
        if method == "eth_gasPrice":
            return hex(7 * 10 ** 6)                       # 0.007 gwei
        if method == "eth_getLogs":
            return [x for x in self.logs if int(params[0]["fromBlock"], 16) <= int(x["blockNumber"], 16) <= int(params[0]["toBlock"], 16)]
        if method == "eth_estimateGas":
            return hex(1_500_000)
        call = params[0]
        assert method == "eth_call" and "gas" in call      # 試算にはガス上限を付ける
        if call["to"] == u.MULTICALL3:
            rows = decode(["(address,bool,bytes)[]"], bytes.fromhex(call["data"][10:]))[0]
            return "0x" + encode(["(bool,bytes)[]"], [[self.answer(a.lower(), "0x" + d.hex()) for a, _, d in rows]]).hex()
        assert call["to"] == u.VAULT and call["data"].startswith(u.SEL_LIQ) and call["from"] == u.DRY_ADDR and u.USDC in params[2]
        i = str(decode([u.LIQ_T], bytes.fromhex(call["data"][10:]))[0][0])
        v = self.liq.get(i, "0xddeb79ba")
        if isinstance(v, str):
            raise u.RpcError({"code": 3, "message": "execution reverted", "data": v})
        return "0x" + self.words(*v).hex()


def wire(monkeypatch, **kw):
    u = load()
    c = Chain(u, **kw)
    monkeypatch.setattr(u, "rpc", c.rpc)
    return u, c


OPEN = (60 * 10 ** 6, 62 * 10 ** 6, 59 * 10 ** 6, 60 * 10 ** 6, 61 * 10 ** 6)        # 払う額 60 USDC
SAFE = (100 * 10 ** 6, 300 * 10 ** 6, 250 * 10 ** 6, 0, 0)
HALT = bytes.fromhex("501973da")


def test_selectors_match_the_chain():
    u = load()
    assert u.SEL_LIQ == "0x55baeeb9"                       # 証拠②の input の先頭
    assert u.S_INFO == "0x8349d6be" and u.S_LOANS == "0xe1ec3c68" and u.S_IDX == "0x2f745c59"
    assert u.T_LIQ == "0xed06e9846d4eeeab7ba0ef79c085287948a840eb50234fd66642450a000447ca"
    assert u.S_POOL == u.sel("getPool(address,address,int24)")
    assert u.error_name("0x501973da") == "PriceDifferenceExceeded" and u.error_name(bytes.fromhex("ddeb79ba")) == "NotLiquidatable" and u.error_name("0x") == "revert_no_data"


def test_static_rules():
    u, s = load(), SRC.read_text(encoding="utf-8")
    assert u.INTERVAL_SEC >= 30 and u.RELAY == "http://127.0.0.1:8545/paper/base" and u.NAME == "fb_liq_revert_base_aero"
    for bad in ("private" + "_key", "sec" + "ret", "mnem" + "onic", "8545/" + "live", "eth_send", "quantdesk import", "from bots"):
        assert bad not in s
    assert set(re.findall(r"^(?:import|from) (\w+)", s, re.M)) <= {"json", "time", "requests", "Crypto", "eth_abi"}
    assert not (SRC.parent / "live").exists()              # 契約は未作成。live/ を付けない
    assert len(set(u.SEED_POOLS)) == 9 and all(re.fullmatch(r"0x[0-9a-f]{40}", x) for x in (u.VAULT, u.NFT, u.GAUGE_MANAGER, *u.FACTORIES, *u.SEED_POOLS))


def test_usdc_override_gives_balance_and_allowance():
    u = load()
    o = u.usdc_override()
    assert list(o) == [u.USDC] and len(o[u.USDC]["stateDiff"]) == 2
    # 12-24 に Base の USDC の balanceOf・allowance の eth_call で確かめた slot（残高 9・承認 10）
    assert "0x" + u.kec(bytes.fromhex(u.pad(u.DRY_ADDR)) + (9).to_bytes(32, "big")).hex() in o[u.USDC]["stateDiff"]


def test_quote_direction_fee_and_depth():
    u = load()
    out = u.quote(5 * 10 ** 7, NV, u.USDC, SQRT, 0, 10 ** 15)          # 0.5 NVDAc → 約 65 USDC
    assert abs(out - 65 * 10 ** 6) < 1000
    back = u.quote(65 * 10 ** 6, u.USDC, NV, SQRT, 0, 10 ** 15)        # 逆向き
    assert abs(back - 5 * 10 ** 7) < 1000
    assert u.quote(5 * 10 ** 7, NV, u.USDC, SQRT, 10000, 10 ** 15) < out * 0.9901      # 手数料 1%
    assert u.quote(5 * 10 ** 7, NV, u.USDC, SQRT, 0, 65 * 10 ** 6) < out * 0.51        # 浅いプールは半分
    assert u.quote(5 * 10 ** 7, NV, u.USDC, SQRT, 0, 0) == 0 and u.quote(1, NV, u.USDC, 0, 0, 1) == 0


def test_list_has_vault_held_and_gauge_staked(monkeypatch):
    u, c = wire(monkeypatch, info={"111": SAFE, "222": SAFE, "333": None}, held=("111", "333"), staked=("222",))
    st = {}
    r = u.step(st)
    assert r["errors"] == 0 and set(st["loans"]) == {"111", "222"} and r["staked"] == 1 and st["pools"][POOL] == GAUGE
    r = u.step(st)
    assert r["debt_usd_seen"] == r["debt_usd_market"] == 200.0 and r["with_debt"] == 2 and r["fail_kind"] == {"no_opportunity": 1}
    assert "intents" not in r and r["positive"] == 0


def test_open_loan_counts_once_and_sends_nothing(monkeypatch):
    u, c = wire(monkeypatch, info={"111": SAFE, "222": OPEN}, liq={"222": (0, 47 * 10 ** 6)})      # 0.47 NVDAc ＝ 約 61.1 USDC
    st = {}
    u.step(st)
    r = u.step(st)
    assert r["opportunities"] == 1 and r["positive"] == 1 and r["sim_positive_now"] == 1 and "intents" not in r
    row = r["candidates"][0]
    assert row["id"] == "222" and 1.0 < row["profit_usdc"] < 1.1 and row["route"] == [[], [[POOL, u.USDC]]]
    assert row["gas_usd"] == round(1_900_000 * 7e6 / 1e18 * 1500, 4) and abs(r["est_net_usd"] - (row["profit_usdc"] - 1_900_000 * 7e6 / 1e18 * 1500)) < 1e-3
    r = u.step(st)
    assert r["opportunities"] == 1 and r["positive"] == 0 and r["sim_positive_now"] == 1 and r["est_net_usd"] == 0.0
    assert "eth_sendRawTransaction" not in c.calls


def test_negative_and_small_are_not_positive(monkeypatch):
    u, c = wire(monkeypatch, info={"111": (4 * 10 ** 6, 4 * 10 ** 6, 4 * 10 ** 6, 4 * 10 ** 6, 4 * 10 ** 6), "222": OPEN}, liq={"222": (0, 46 * 10 ** 6)})    # 約 59.8 USDC ＜ 60
    st = {}
    u.step(st)
    r = u.step(st)
    assert r["opportunities"] == 1 and r["positive"] == 0 and r["fail_kind"].get("sim_negative") == 1 and r["candidates"][0]["net_usd"] < 0


def test_halted_is_not_healthy(monkeypatch):
    u, c = wire(monkeypatch, info={"111": SAFE, "222": HALT})
    st = {}
    u.step(st)
    r = u.step(st)
    assert r["halted_now"] == 1 and st["loans"]["222"]["halted"] == "PriceDifferenceExceeded" and "222" in st["loans"]
    c.info["111"] = SAFE
    st["sweep"]["t"] = 10 ** 12                              # 全員の読み直しを止めても、止まっている人は毎回読む
    r = u.step(st)
    assert r["read_now"] == 1 and r["halted_now"] == 1


def test_liquidate_revert_is_recorded(monkeypatch):
    u, c = wire(monkeypatch, info={"222": OPEN}, liq={"222": "0x501973da"}, held=(), staked=("222",))
    st = {}
    u.step(st)
    r = u.step(st)
    assert r["positive"] == 0 and r["candidates"][0]["why"] == "PriceDifferenceExceeded" and r["fail_kind"].get("sim_revert_protocol") == 1


def test_races(monkeypatch):
    u, c = wire(monkeypatch, info={"111": SAFE, "222": OPEN}, liq={"222": (0, 47 * 10 ** 6)})
    st = {}
    u.step(st)
    u.step(st)                                               # 222 を block 1000 で見つけた
    d = c.words("0x355725b01ec3f499c26a8c3f39d796e1b3cc6e66", u.ZERO, 0, 60 * 10 ** 6, 0, 0, 0, 0)

    def log(i, blk):
        return {"topics": [u.T_LIQ, "0x" + u.num(i)], "data": "0x" + d.hex(), "blockNumber": hex(blk), "transactionHash": "0x" + "ab" * 32}
    c.logs, c.head = [log(222, 1005), log(111, 1006), log(999, 1007)], 1020
    r = u.step(st)
    assert r["race_cum"] == {"won_race": 1, "lost_race": 1, "unknown": 1}
    assert r["last_takes"][0]["by"] == "0x355725b01ec3f499c26a8c3f39d796e1b3cc6e66" and r["last_takes"][0]["paid_usd"] == 60.0


def test_rpc_retries_connection_error_once(monkeypatch):
    u, n = load(), []

    class R:
        def json(self):
            return {"result": "0x10"}

    def post(url, **kw):
        n.append(kw["headers"]["X-QD-Caller"])
        if len(n) == 1:
            raise requests.ConnectionError("cut")
        return R()
    monkeypatch.setattr(u.SESSION, "post", post)
    monkeypatch.setattr(u.time, "sleep", lambda s: None)
    assert u.rpc("eth_blockNumber", []) == "0x10" and n == [u.NAME, u.NAME]


def test_step_survives_rpc_error(monkeypatch):
    u = load()

    def boom(m, p, timeout=20):
        raise u.RpcError({"code": -32000, "message": "upstream down"})
    monkeypatch.setattr(u, "rpc", boom)
    r = u.step({})
    assert r["errors"] == 1 and r["positive"] == 0 and "last_error" in r
