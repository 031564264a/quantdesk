"""bots/fb_arb_sdai_cycle_gnosis のテスト（ネットワークなし。rpc を手元のにせチェーンに差し替える）。"""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("fb_arb_sdai_cycle_gnosis_unit", ROOT / "bots" / "fb_arb_sdai_cycle_gnosis" / "unit.py")
U = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(U)

E18 = 10 ** 18


def w(*vals):
    return "0x" + "".join(hex(v)[2:].rjust(64, "0") for v in vals)


def a32(addr):
    return "0x" + addr[2:].rjust(64, "0")


def balanced_pools():
    # 値段：GNO = 100 WXDAI、wstETH = 3,000 WXDAI（= 30 GNO）、sDAI = 1.2 WXDAI（previewDeposit 1/1.2）
    P = U
    return {
        P.P_GNO_WX: {"t0": P.WXDAI, "t1": P.GNO, "r0": 1_000_000 * E18, "r1": 10_000 * E18, "fee": 30},
        P.P_WST_GNO: {"t0": P.WSTETH, "t1": P.GNO, "r0": 100 * E18, "r1": 3_000 * E18, "fee": 30},
        P.P_SDAI_WST_A: {"t0": P.SDAI, "t1": P.WSTETH, "r0": 250_000 * E18, "r1": 100 * E18, "fee": 30},
        P.P_WX_SDAI: {"t0": P.WXDAI, "t1": P.SDAI, "r0": 120_000 * E18, "r1": 100_000 * E18, "fee": 30},
        P.P_SDAI_WST_B: {"t0": P.SDAI, "t1": P.WSTETH, "r0": 250_000 * E18, "r1": 100 * E18, "fee": 30},
    }


RATE = (E18 * 10 // 12, E18 * 12 // 10)


def test_v2_out_matches_formula():
    assert U.v2_out(1000, 10_000, 10_000, 30) == 1000 * 9970 * 10_000 // (10_000 * 10_000 + 1000 * 9970)
    assert U.v2_out(0, 1, 1, 30) == 0


def test_balanced_has_no_profit():
    name, amt, gross, net = U.evaluate(balanced_pools(), RATE, 1_000_000_000)
    assert net < 0


def test_gno_dump_makes_cycle_a_profitable():
    pools = balanced_pools()
    # 誰かが GNO を大量に売って GNO/WXDAI の GNO が安くなった → WXDAI で GNO を買う逆回りが得
    p = pools[U.P_GNO_WX]
    p["r0"], p["r1"] = 900_000 * E18, 11_100 * E18
    name, amt, gross, net = U.evaluate(pools, RATE, 1_000_000_000)
    assert name in ("A_rev", "B_rev")
    assert net > 1
    assert 0 < amt < U.MAX_IN / E18


def test_gas_is_capped_at_limits():
    assert abs(U.gas_cost_xdai(2_000 * 10 ** 9) - 400_000 * 5e9 / 1e18) < 1e-12


def test_race_verdict():
    assert U.race_verdict(100, 101, 100) == "won_race"
    assert U.race_verdict(100, 101, 105) == "lost_race"
    assert U.race_verdict(100, None, None) == "unknown"


class FakeChain:
    def __init__(self, pools, head=1000):
        self.pools = pools
        self.head = head
        self.logs = []

    def rpc(self, method, params, timeout=20):
        if method == "eth_blockNumber":
            return hex(self.head)
        if method == "eth_gasPrice":
            return hex(10 ** 9)
        if method == "eth_getLogs":
            f = params[0]
            lo, hi = int(f["fromBlock"], 16), int(f["toBlock"], 16)
            return [lg for lg in self.logs if lo <= int(lg["blockNumber"], 16) <= hi]
        if method == "eth_call":
            to, data = params[0]["to"].lower(), params[0]["data"]
            assert params[0]["gas"] == U.SIM_GAS
            if to == U.SDAI:
                return w(RATE[0]) if data.startswith(U.SEL_PREVIEW_DEPOSIT) else w(RATE[1])
            p = self.pools[to]
            if data == U.SEL_TOKEN0:
                return a32(p["t0"])
            if data == U.SEL_TOKEN1:
                return a32(p["t1"])
            if data == U.SEL_RESERVES:
                return w(p["r0"], p["r1"], 0)
            if data == U.SEL_SWAPFEE:
                raise U.RpcError("execution reverted")
        raise AssertionError(method)

    def sync(self, block, pool, r0, r1, idx=0, to="0x" + "ab" * 20):
        self.logs.append({"address": pool, "blockNumber": hex(block), "logIndex": hex(idx * 2 + 1),
                          "topics": [U.SYNC_TOPIC], "data": w(r0, r1), "transactionHash": "0x" + "11" * 32})
        self.logs.append({"address": pool, "blockNumber": hex(block), "logIndex": hex(idx * 2),
                          "topics": [U.SWAP_TOPIC, a32("0x" + "cd" * 20), a32(to)], "data": w(0, 0, 0, 0),
                          "transactionHash": "0x" + hex(block)[2:].rjust(64, "0")})


def test_step_records_lost_race(monkeypatch):
    chain = FakeChain(balanced_pools())
    monkeypatch.setattr(U, "rpc", chain.rpc)
    state = {}
    r = U.step(state)
    assert r["errors"] == 0, r
    assert r["opportunities"] == 0
    # ブロック 1003 で GNO が投げ売られ、1004 で相手の契約が戻した（こちらは 1010 で見る）
    chain.sync(1003, U.P_GNO_WX, 900_000 * E18, 11_100 * E18)
    chain.sync(1004, U.P_GNO_WX, 1_000_000 * E18, 10_000 * E18, to=U.EARNER)
    chain.head = 1010
    r = U.step(state)
    assert r["errors"] == 0, r
    assert r["opportunities"] == 1
    assert r["races"][0]["race"] == "lost_race"
    assert r["races"][0]["taker_is_earner"] is True
    assert r["positive"] == 0 and r["est_net_usd"] == 0


def test_step_records_won_race_when_seen_first(monkeypatch):
    chain = FakeChain(balanced_pools())
    monkeypatch.setattr(U, "rpc", chain.rpc)
    state = {}
    U.step(state)
    chain.sync(1003, U.P_GNO_WX, 900_000 * E18, 11_100 * E18)
    chain.head = 1004
    r = U.step(state)
    assert r["opportunities"] == 0 and r["open_opportunity"]["first_seen"] == 1004
    chain.sync(1006, U.P_GNO_WX, 1_000_000 * E18, 10_000 * E18)
    chain.head = 1008
    r = U.step(state)
    assert r["races"][0]["race"] == "won_race"
    assert r["positive"] == 1 and r["est_net_usd"] > 0


def test_unsupported_pool_is_reported(monkeypatch):
    pools = balanced_pools()
    chain = FakeChain(pools)
    orig = chain.rpc

    def rpc(method, params, timeout=20):
        if method == "eth_call" and params[0]["to"].lower() == U.P_SDAI_WST_B and params[0]["data"] == U.SEL_RESERVES:
            raise U.RpcError("execution reverted")
        return orig(method, params, timeout)

    monkeypatch.setattr(U, "rpc", rpc)
    r = U.step({})
    assert U.P_SDAI_WST_B in r["unsupported_pool"]
    assert r["errors"] == 0


def test_no_forbidden_words():
    src = (ROOT / "bots" / "fb_arb_sdai_cycle_gnosis" / "unit.py").read_text(encoding="utf-8").lower()
    for bad in ("private_key", "privatekey", "mnemonic", "eth_sendrawtransaction", "import quantdesk"):
        assert bad not in src
    assert "127.0.0.1:8545/paper/gnosis" in src
