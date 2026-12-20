"""bots/fb_arb_sdai_cycle_gnosis のテスト（ネットワークなし。rpc を手元のにせチェーンに差し替える）。

にせチェーンの v3 プールは定数積で近似し（手数料は path の値）、QuoterV2 の quoteExactInput の calldata を読み解いて答える。
"""
import importlib.util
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
        self.v3 = {
            frozenset((U.WSTETH, U.GNO)): {U.WSTETH: 100 * E18, U.GNO: 3_000 * E18},
            frozenset((U.WSTETH, U.SDAI)): {U.WSTETH: 100 * E18, U.SDAI: 250_000 * E18},
            frozenset((U.SDAI, U.WXDAI)): {U.SDAI: 100_000 * E18, U.WXDAI: 120_000 * E18},
        }
        self.v2 = [10_000 * E18, 1_000_000 * E18]     # token0 = GNO, token1 = WXDAI
        self.curve = {U.WSTETH: 100 * E18, U.SDAI: 250_000 * E18}   # coins(0) = wstETH, coins(1) = sDAI
        self.old_state_error = False

    def quote(self, data):
        body = data[len(U.SEL_QUOTE_IN):]
        amount = int(body[64:128], 16)
        n = int(body[128:192], 16)
        path = body[192:192 + 2 * n]
        toks, fees, i = [], [], 0
        while i < len(path):
            toks.append("0x" + path[i:i + 40])
            i += 40
            if i < len(path):
                fees.append(int(path[i:i + 6], 16))
                i += 6
        x = amount
        for k, fee in enumerate(fees):
            p = self.v3[frozenset((toks[k], toks[k + 1]))]
            x = cp_out(x, p[toks[k]], p[toks[k + 1]], fee)
        return w(x, 0, 0, 0)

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
            return [lg for lg in self.logs if lo <= int(lg["blockNumber"], 16) <= hi]
        if method == "eth_call":
            to, data = params[0]["to"].lower(), params[0]["data"]
            assert params[0]["gas"] == U.SIM_GAS
            if to == U.SDAI:
                return w(RATE[0]) if data.startswith(U.SEL_PREVIEW_DEPOSIT) else w(RATE[1])
            if to == U.QUOTER:
                if self.old_state_error and params[1] != hex(self.head):
                    raise U.RpcError("{'code': -32000, 'message': 'missing trie node'}")
                return self.quote(data)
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


def test_encode_path_and_calldata():
    p = U.encode_path([U.SDAI, 3000, U.WSTETH])
    assert p == U.SDAI[2:] + "000bb8" + U.WSTETH[2:]
    cd = U.quote_calldata([U.SDAI, 3000, U.WSTETH], 5)
    assert cd.startswith("0xcdca1753")
    assert (len(cd) - 10) % 64 == 0
    assert int(cd[10 + 128:10 + 192], 16) == 43


def test_gas_is_capped_at_limits():
    assert abs(U.gas_cost_xdai(2_000 * 10 ** 9) - 400_000 * 5e9 / 1e18) < 1e-12


def test_race_verdict():
    assert U.race_verdict(100, 101, 100) == "won_race"
    assert U.race_verdict(100, 101, 105) == "lost_race"
    assert U.race_verdict(100, None, None) == "unknown"


def market(chain, block):
    return U.Market(block, tuple(chain.v2), True, RATE, call=lambda to, d, b: chain.rpc("eth_call", [{"to": to, "data": d, "gas": U.SIM_GAS}, b]),
                    curve_idx={U.WSTETH: 0, U.SDAI: 1})


def test_balanced_has_no_profit():
    chain = FakeChain()
    name, amt, gross, net = U.evaluate(market(chain, hex(chain.head)), 10 ** 9)
    assert name is None and net < 0


def test_gno_dump_makes_reverse_cycle_profitable():
    chain = FakeChain()
    chain.v2 = [11_100 * E18, 900_000 * E18]   # GNO が投げ売られて安い
    name, amt, gross, net = U.evaluate(market(chain, hex(chain.head)), 10 ** 9)
    assert name in ("A_rev", "D_rev")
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
    assert name == "D" and net > 0      # Curve で安い wstETH を sDAI で買い、GNO を経て WXDAI に戻す


def test_curve_coins_checked_at_setup(monkeypatch):
    chain = FakeChain()
    monkeypatch.setattr(U, "rpc", chain.rpc)
    state = {}
    r = U.step(state)
    assert state["curve_idx"] == {U.WSTETH: 0, U.SDAI: 1}
    assert "curve_coins_mismatch" not in r["fail_kind"]
