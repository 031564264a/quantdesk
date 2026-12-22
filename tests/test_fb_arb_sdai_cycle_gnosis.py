"""bots/fb_arb_sdai_cycle_gnosis のテスト（ネットワークなし。rpc を手元のにせチェーンに差し替える）。

にせチェーンの v3 プールは、区切りの無い 1 つの範囲（liquidity 一定）として slot0・liquidity・tickBitmap・ticks に答える。
v3 の計算そのものは、相手の受領書の Swap のログ（答え scout-20261221-0110-gnosis-sdai-cycle）で確かめる。
"""
import importlib.util
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("fb_arb_sdai_cycle_gnosis_unit", ROOT / "bots" / "fb_arb_sdai_cycle_gnosis" / "unit.py")
U = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(U)

E18 = 10 ** 18
RATE = (E18 * 10 // 12, E18 * 12 // 10)      # sDAI = 1.2 WXDAI


def w(*vals):
    return "0x" + "".join(hex(v)[2:].rjust(64, "0") for v in vals)


def a32(addr):
    return "0x" + addr[2:].rjust(64, "0")


def cp_out(amount, r_in, r_out, fee_ppm):
    a = amount * (1_000_000 - fee_ppm)
    return a * r_out // (r_in * 1_000_000 + a)


class FakeChain:
    """GNO = 100 WXDAI、wstETH = 3,000 WXDAI、sDAI = 1.2 WXDAI で釣り合った状態から始める。"""

    def __init__(self, head=1000):
        self.head = head
        self.logs = []
        # v3 の近似：{(a, b): [r_a, r_b]}
        self.v3 = {   # 区切りの無い v3 の範囲（仮想の準備金）
            frozenset((U.WSTETH, U.GNO)): {U.WSTETH: 100 * E18, U.GNO: 3_000 * E18},
            frozenset((U.WSTETH, U.SDAI)): {U.WSTETH: 100 * E18, U.SDAI: 250_000 * E18},
            frozenset((U.SDAI, U.WXDAI)): {U.SDAI: 100_000 * E18, U.WXDAI: 120_000 * E18},
        }
        self.v2 = [10_000 * E18, 1_000_000 * E18]     # token0 = GNO, token1 = WXDAI
        self.curve = {U.WSTETH: 100 * E18, U.SDAI: 250_000 * E18}   # coins(0) = wstETH, coins(1) = sDAI
        self.old_state_error = False

    POOL_TOKENS = {U.V3_WST_GNO: (U.WSTETH, U.GNO), U.V3_WST_SDAI: (U.WSTETH, U.SDAI), U.V3_SDAI_WX: (U.SDAI, U.WXDAI)}
    FEES = {U.V3_WST_GNO: 3000, U.V3_WST_SDAI: 3000, U.V3_SDAI_WX: 500}

    def v3_answer(self, to, data):
        a, b = self.POOL_TOKENS[to]
        t0, t1 = sorted((a, b))
        r = self.v3[frozenset((a, b))]
        if data == U.SEL_TOKEN0:
            return a32(t0)
        if data == U.SEL_FEE:
            return w(self.FEES[to])
        if data == U.SEL_SPACING:
            return w(60 if self.FEES[to] == 3000 else 10)
        if data == U.SEL_SLOT0:
            sp = math.isqrt(r[t1] * (1 << 192) // r[t0])
            t = U.tick_at_sqrt(sp)
            return w(sp, t & ((1 << 256) - 1), 0, 0, 0, 0, 1)
        if data == U.SEL_LIQUIDITY:
            return w(math.isqrt(r[t0] * r[t1]))
        if data.startswith(U.SEL_BITMAP):
            return w(0)
        raise AssertionError((to, data))

    def rpc(self, method, params, timeout=20):
        if method == "eth_blockNumber":
            return hex(self.head)
        if method == "eth_gasPrice":
            return hex(10 ** 9)
        if method == "eth_getCode":
            return "0x" + "60" * 100
        if method == "eth_getLogs":
            f = params[0]
            lo, hi = int(f["fromBlock"], 16), int(f["toBlock"], 16)
            addr = f.get("address")
            addrs = {addr.lower()} if isinstance(addr, str) else ({a.lower() for a in addr} if addr else None)
            return [lg for lg in self.logs if lo <= int(lg["blockNumber"], 16) <= hi
                    and (addrs is None or lg["address"].lower() in addrs)]
        if method == "eth_call":
            to, data = params[0]["to"].lower(), params[0]["data"]
            assert params[0]["gas"] == U.SIM_GAS
            if to == U.SDAI:
                return w(RATE[0]) if data.startswith(U.SEL_PREVIEW_DEPOSIT) else w(RATE[1])
            if to in self.POOL_TOKENS:
                if self.old_state_error and params[1] not in (hex(self.head), "latest"):
                    raise U.RpcError("{'code': -32000, 'message': 'missing trie node'}")
                return self.v3_answer(to, data)
            if to == U.CURVE_WST_SDAI:
                if data.startswith(U.SEL_COINS):
                    return a32([U.WSTETH, U.SDAI][int(data[10:], 16)])
                if data.startswith(U.SEL_GET_DY):
                    i, j, dx = int(data[10:74], 16), int(data[74:138], 16), int(data[138:202], 16)
                    c = [U.WSTETH, U.SDAI]
                    return w(cp_out(dx, self.curve[c[i]], self.curve[c[j]], 400))
            if to == U.V2_GNO_WX:
                if data == U.SEL_TOKEN0:
                    return a32(U.GNO)
                if data == U.SEL_RESERVES:
                    return w(self.v2[0], self.v2[1], 0)
        raise AssertionError((method, params))

    def sync(self, block, r0, r1, to="0x" + "ab" * 20):
        self.v2 = [r0, r1]
        self.logs.append({"address": U.V2_GNO_WX, "blockNumber": hex(block), "logIndex": "0x1",
                          "topics": [U.SYNC_TOPIC], "data": w(r0, r1), "transactionHash": "0x" + "11" * 32})
        self.logs.append({"address": U.V2_GNO_WX, "blockNumber": hex(block), "logIndex": "0x2",
                          "topics": [U.V2_SWAP_TOPIC, a32("0x" + "cd" * 20), a32(to)], "data": w(0, 0, 0, 0),
                          "transactionHash": "0x" + hex(block)[2:].rjust(64, "0")})


def test_v2_out_matches_formula():
    assert U.v2_out(1000, 10_000, 10_000, 30) == 1000 * 9970 * 10_000 // (10_000 * 10_000 + 1000 * 9970)
    assert U.v2_out(0, 1, 1, 30) == 0


EARNER_V3_SWAPS = [
    # (プール, data)：相手の取引 0x22b16f09…（49888144）と 0x752bb8eb…（49888159）の v3 の Swap のログ
    (U.V3_WST_GNO, 3000, "0x00000000000000000000000000000000000000000000000001de0ed74027d1c0ffffffffffffffffffffffffffffffffffffffffffffffffce0a877f0355391800000000000000000000000000000000000000052df68a93cec94f89ee5551120000000000000000000000000000000000000000000000ae2db3671956b3a955000000000000000000000000000000000000000000000000000000000000807f"),
    (U.V3_SDAI_WX, 500, "0xfffffffffffffffffffffffffffffffffffffffffffffff505acc72fb44c017000000000000000000000000000000000000000000000000dfc7bac82428f4000000000000000000000000000000000000000000120e68f9bb906690231da9a1a00000000000000000000000000000000000000000001ab59d0ce3460aecb2df90000000000000000000000000000000000000000000000000000000000000972"),
    (U.V3_WST_SDAI, 3000, "0xfffffffffffffffffffffffffffffffffffffffffffffffffe75d133f44fc6790000000000000000000000000000000000000000000000091530a79b0955fa6f0000000000000000000000000000000000000026cd7aeff605ebdb3f5c023dc9000000000000000000000000000000000000000000000ea6c677b786941acafe0000000000000000000000000000000000000000000000000000000000011dd5"),
    (U.V3_WST_GNO, 3000, "0x000000000000000000000000000000000000000000000000018a2ecc0bb03987ffffffffffffffffffffffffffffffffffffffffffffffffd7120f0d58cacead000000000000000000000000000000000000000529bb05048b489c66b1bd91300000000000000000000000000000000000000000000000ae2db3671956b3a9550000000000000000000000000000000000000000000000000000000000008040"),
]


def test_tick_math_endpoints():
    assert U.sqrt_at_tick(0) == U.Q96
    assert U.sqrt_at_tick(U.MIN_TICK) == U.MIN_SQRT
    assert U.sqrt_at_tick(U.MAX_TICK) == U.MAX_SQRT
    for t in (1, 60, 12345, -12345, 400000):
        assert abs(U.sqrt_at_tick(t) / (1.0001 ** (t / 2) * U.Q96) - 1) < 1e-9


def test_v3_math_reproduces_earner_swaps():
    """区切りを越えない swap は、後の状態と額から前の値を戻し、同じ投入で同じ出る額になる（1 wei も違わない）。"""
    for pool, fee, data in EARNER_V3_SWAPS:
        v = [int(data[2 + i:66 + i], 16) for i in range(0, 320, 64)]
        a0, a1, sp, liq, tick = U.signed(v[0]), U.signed(v[1]), v[2], v[3], U.signed(v[4])
        assert U.tick_at_sqrt(sp) == tick
        zfo = a0 > 0
        if zfo:
            pre = sp + ((-a1) * U.Q96 + liq - 1) // liq
            got = U.swap_step(pre, U.MIN_SQRT + 1, liq, a0, fee)[2]
            assert got == -a1, (pool, got, -a1)
        else:
            pre = (liq * U.Q96 * sp) // (liq * U.Q96 + (-a0) * sp)
            got = U.swap_step(pre, U.MAX_SQRT - 1, liq, a1, fee)[2]
            assert got == -a0, (pool, got, -a0)


class OneTickPool(U.V3Pool):
    """現在の値の少し下に区切りが 1 つあり、そこを越えると liquidity が 0 になるプール。"""

    def __init__(self):
        self.addr, self.t0, self.fee, self.spacing = "0x" + "11" * 20, "0x" + "aa" * 20, 3000, 60
        self.block, self.n_calls = "latest", 0
        self.sqrt, self.tick, self.liq = U.sqrt_at_tick(30), 30, 10 ** 24
        self.nets = {0: 10 ** 24}
        self.bitmaps = {0: 1}           # 圧縮した区切り 0（tick 0）だけ立っている

    def bitmap(self, pos):
        return self.bitmaps.get(pos, 0)


def test_v3_crossing_into_empty_range_stops():
    p = OneTickPool()
    small = p.swap_in(10 ** 18, p.t0)
    assert small == U.swap_step(p.sqrt, U.sqrt_at_tick(0), p.liq, 10 ** 18, 3000)[2]
    assert p.swap_in(10 ** 30, p.t0) == 0     # 区切りの先は流動性 0 ＝ 埋まらない額は試さない


def test_gas_is_capped_at_limits():
    assert abs(U.gas_cost_xdai(2_000 * 10 ** 9) - 400_000 * 5e9 / 1e18) < 1e-12


def test_race_verdict():
    assert U.race_verdict(100, 101, 100) == "won_race"
    assert U.race_verdict(100, 101, 105) == "lost_race"
    assert U.race_verdict(100, None, None) == "unknown"


def market(chain, block):
    return U.Market(block, tuple(chain.v2), True, RATE, call=lambda to, d, b: chain.rpc("eth_call", [{"to": to, "data": d, "gas": U.SIM_GAS}, b]),
                    curve_idx={U.WSTETH: 0, U.SDAI: 1},
                    v3_static={pl: (sorted(FakeChain.POOL_TOKENS[pl])[0], FakeChain.FEES[pl], 60 if FakeChain.FEES[pl] == 3000 else 10)
                               for pl in FakeChain.POOL_TOKENS})


def test_balanced_has_no_profit():
    chain = FakeChain()
    name, amt, gross, net = U.evaluate(market(chain, hex(chain.head)), 10 ** 9)
    assert name is None and net < 0


def test_gno_dump_makes_reverse_cycle_profitable():
    chain = FakeChain()
    chain.v2 = [11_100 * E18, 900_000 * E18]   # GNO が投げ売られて安い
    name, amt, gross, net = U.evaluate(market(chain, hex(chain.head)), 10 ** 9)
    assert name in ("A_rev", "B_rev", "D_rev", "D2_rev")
    assert net > 1 and amt >= 20


def test_step_records_lost_race(monkeypatch):
    chain = FakeChain()
    monkeypatch.setattr(U, "rpc", chain.rpc)
    state = {}
    r = U.step(state)
    assert r["errors"] == 0, r
    chain.sync(1003, 11_100 * E18, 900_000 * E18)
    chain.sync(1004, 10_000 * E18, 1_000_000 * E18, to=U.EARNER)
    chain.head = 1010
    r = U.step(state)
    assert r["errors"] == 0, r
    assert r["opportunities"] == 1
    assert r["races"][0]["race"] == "lost_race"
    assert r["races"][0]["taker_is_earner"] is True
    assert r["positive"] == 0 and r["est_net_usd"] == 0


def test_step_records_won_race_when_seen_first(monkeypatch):
    chain = FakeChain()
    monkeypatch.setattr(U, "rpc", chain.rpc)
    state = {}
    U.step(state)
    chain.sync(1003, 11_100 * E18, 900_000 * E18)
    chain.head = 1004
    r = U.step(state)
    assert r["opportunities"] == 0 and r["open_opportunity"]["first_seen"] == 1004
    chain.sync(1006, 10_000 * E18, 1_000_000 * E18)
    chain.head = 1008
    r = U.step(state)
    assert r["races"][0]["race"] == "won_race"
    assert r["positive"] == 1 and r["est_net_usd"] > 0


def test_old_state_error_is_counted_not_hidden(monkeypatch):
    chain = FakeChain()
    chain.old_state_error = True
    monkeypatch.setattr(U, "rpc", chain.rpc)
    state = {}
    U.step(state)
    chain.sync(1003, 11_100 * E18, 900_000 * E18)
    chain.head = 1010
    r = U.step(state)
    assert r["errors"] == 0, r
    assert r["fail_kind"].get("rpc_old_state") == 1
    assert r["latest"]["net"] > 0      # 最新のブロックでは読める


def test_no_forbidden_words():
    src = (ROOT / "bots" / "fb_arb_sdai_cycle_gnosis" / "unit.py").read_text(encoding="utf-8").lower()
    for bad in ("private_key", "privatekey", "mnemonic", "eth_sendrawtransaction", "import quantdesk"):
        assert bad not in src
    assert "127.0.0.1:8545/paper/gnosis" in src


def test_curve_only_dislocation_uses_cycle_d():
    chain = FakeChain()
    chain.curve = {U.WSTETH: 110 * E18, U.SDAI: 227_000 * E18}   # Curve だけ wstETH が安い
    name, amt, gross, net = U.evaluate(market(chain, hex(chain.head)), 10 ** 9)
    assert name in ("D", "D2") and net > 0      # Curve で安い wstETH を sDAI で買い、GNO を経て WXDAI に戻す


def test_curve_coins_checked_at_setup(monkeypatch):
    chain = FakeChain()
    monkeypatch.setattr(U, "rpc", chain.rpc)
    state = {}
    r = U.step(state)
    assert state["curve_idx"] == {U.WSTETH: 0, U.SDAI: 1}
    assert state["v3_static"][U.V3_SDAI_WX][1] == 500 and state["v3_static"][U.V3_WST_GNO][2] == 60
    assert "curve_coins_mismatch" not in r["fail_kind"]
