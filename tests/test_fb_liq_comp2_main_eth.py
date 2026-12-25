"""bots/fb_liq_comp2_main_eth のテスト（fb_liq_moonwell_op のテストの写し＋cETH の分）。

前半はネットワークなし（rpc を手元のにせチェーンに差し替える）。後半は anvil に Compound v2 型のまね（contracts/test/Mocks.sol）を置き、
unit.py に埋め込んだ実行後バイトコードを state override で試算する（anvil・forge が無ければ飛ばす）。
"""
import importlib.util
import json
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest
import requests
from eth_abi import decode, encode

ROOT = Path(__file__).resolve().parents[1]
UNITDIR = ROOT / "bots" / "fb_liq_comp2_main_eth"
sys.path.insert(0, str(ROOT))


def tool(name):
    for d in (Path("/opt/tools"), Path.home() / ".foundry" / "bin"):
        if (d / name).exists():
            return str(d / name)
    return shutil.which(name)


def load():
    spec = importlib.util.spec_from_file_location("fb_liq_comp2_main_eth_unit", UNITDIR / "unit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


u = load()
REAL_SEED, u.SEED = u.SEED, ()               # 偽の市場に本物の借り手を混ぜない（種そのものは最後のテストで見る）
ANVIL, FORGE = tool("anvil"), tool("forge")
need_evm = pytest.mark.skipif(not (ANVIL and FORGE), reason="anvil/forge が無い")
REQUIRED = ("opportunities", "est_net_usd", "positive", "errors", "sim_positive_step", "fail_kind")


def A(n):
    return "0x%040x" % n


# ---------- ネットワークなし ----------

def test_gate_and_manifest():
    from agents_ds.builder import check_code
    src = (UNITDIR / "unit.py").read_text()
    assert check_code(src) == []
    assert 30 <= u.INTERVAL_SEC <= 120 and u.ENABLED is True and u.NAME == "fb_liq_comp2_main_eth"
    assert u.RELAY == "http://127.0.0.1:8545/paper/ethereum"
    man = (UNITDIR / "manifest.yaml").read_text()
    for key in ("name: fb_liq_comp2_main_eth", "type:", "template:", "earner_evidence:", "chain: ethereum", "exploration_only: false"):
        assert key in man
    assert u.EARNER in man and u.EARNER_CONTRACT in man


def test_step_returns_required_keys_when_rpc_is_down(monkeypatch):
    def boom(method, params, timeout=20):
        raise requests.ConnectionError("refused")
    monkeypatch.setattr(u, "rpc", boom)
    r = u.step({})
    for k in REQUIRED:
        assert k in r
    assert r["sim_positive_step"] == 0 and r["est_net_usd"] == 0.0 and r["errors"] == 1
    assert r["fail_kind"] == {"rpc_denied": 1}
    json.dumps(r)


def test_calldata_matches_contract_signature():
    assert u.S_LIQUIDATE == u.sel("liquidate(uint8,address,address,address,uint256,(address,uint8,address)[],uint256)")
    route = [[A(0x11), 0, A(0x22)], [A(0x33), 1, A(0x44)]]
    data = u.liq_data(1, A(1), A(2), A(3), 12345, route, 7)
    assert data[:4] == u.S_LIQUIDATE
    src, md, mc, b, repay, hops, minp = decode(
        ["uint8", "address", "address", "address", "uint256", "(address,uint8,address)[]", "uint256"], data[4:])
    assert (src, md, mc, b, repay, minp) == (1, A(1), A(2), A(3), 12345, 7)
    assert [list(h) for h in hops] == route
    # 試算は未デプロイの契約を仮のアドレスに置く：コード＋ slot 0〜3（owner・morpho・aavePool・wnative）
    o = u.dry_override()[u.DRY_ADDR]
    assert o["code"] == u.RUNTIME and u.RUNTIME.startswith("0x") and len(o["stateDiff"]) == 5
    assert o["stateDiff"]["0x" + "00" * 31 + "00"].endswith(u.DRY_OWNER[2:].lower())
    assert o["stateDiff"]["0x" + "00" * 31 + "03"].endswith(u.WETH[2:].lower())


def test_profit_math():
    # USDC（6 桁）のオラクル価格は 1e36/1e6 の目盛りで 1e30。利益 2.5 USDC ＝ 2.5 ドル
    assert u.usd(2_500_000, 10 ** 30) == pytest.approx(2.5)
    # WETH（18 桁）価格 3000e18。0.001 WETH ＝ 3 ドル
    assert u.usd(10 ** 15, 3000 * 10 ** 18) == pytest.approx(3.0)
    # ガス 500,000 × 0.01 gwei × 3000 ドル ＝ 0.015 ドル、L1 の分 0.02 ドル
    p, cost, net = u.net_usd(2_500_000, 10 ** 30, 500_000, 10 ** 7, 3000.0)
    assert p == pytest.approx(2.5) and cost == pytest.approx(0.015 + u.L1_FEE_USD) and net == pytest.approx(2.5 - 0.015 - u.L1_FEE_USD) and u.L1_FEE_USD == 0.0
    # ガスの方が大きければマイナス
    assert u.net_usd(10_000, 10 ** 30, 500_000, 10 ** 9, 3000.0)[2] < 0


def test_pick_pair():
    e18 = 10 ** 18
    pos = [{"m": A(1), "bal": 100 * e18, "borrow": 0, "rate": e18, "price": e18},
           {"m": A(2), "bal": 0, "borrow": 90 * e18, "rate": e18, "price": e18},
           {"m": A(3), "bal": 1 * e18, "borrow": 1 * e18, "rate": e18, "price": e18}]
    p = u.pick_pair(pos, e18 // 2, 11 * e18 // 10)
    assert p["m_debt"] == A(2) and p["m_coll"] == A(1)
    assert p["repay"] == 45 * e18 * 999 // 1000 and p["repay_usd"] == pytest.approx(44.955)
    # 担保が小さいとき：取れる担保（ボーナス込み）が担保の 98% を超えない額まで
    pos[0]["bal"] = 11 * e18
    p = u.pick_pair(pos, e18 // 2, 11 * e18 // 10)
    assert p["repay_usd"] == pytest.approx(11 * 0.98 / 1.1 * 0.999, rel=1e-6)
    assert p["repay_usd"] * 1.1 < 11
    assert u.pick_pair([pos[1]], e18 // 2, 11 * e18 // 10) is None


def test_classify_revert_and_rpc_kind():
    def err(name_sig, args=b""):
        return u.RpcError({"code": 3, "message": "execution reverted", "data": "0x" + (u.sel(name_sig) + args).hex()})
    assert u.classify_revert(err("SwapShort(uint256,uint256)", encode(["uint256", "uint256"], [1, 2]))) == ("sim_revert_swap", "SwapShort")
    assert u.classify_revert(err("BadRoute()"))[0] == "sim_revert_route"
    assert u.classify_revert(err("LiquidateFailed(uint256)", encode(["uint256"], [3]))) == ("sim_revert_protocol", "LiquidateFailed:3")
    assert u.classify_revert(err("RedeemFailed(uint256)", encode(["uint256"], [9])))[0] == "sim_revert_protocol"
    assert u.classify_revert(u.RpcError({"code": 3, "message": "execution reverted"})) == ("sim_revert_protocol", "revert_no_data")
    assert u.classify_revert(u.RpcError({"code": -32000, "message": "upstream denied"}))[0] == "rpc_denied"
    assert u.rpc_kind(RuntimeError("log query range must not exceed 1000")) == "rpc_range"
    assert u.rpc_kind(RuntimeError("block 5 is beyond the latest block 4")) == "rpc_lag"
    assert u.rpc_kind(RuntimeError("HTTPConnectionPool(host='127.0.0.1', port=8545): Max retries exceeded with url")) == "rpc_denied"
    assert u.rpc_kind(RuntimeError("rate limit exceeded")) == "rpc_denied"


def test_parse_logs():
    w = lambda a: encode(["address"], [a])  # noqa: E731
    n = lambda x: encode(["uint256"], [x])  # noqa: E731
    logs = [
        {"address": A(0xD), "blockNumber": "0x10", "topics": [u.T_BORROW], "data": "0x" + (w(A(7)) + n(1) + n(1) + n(1)).hex()},
        {"address": A(0xD), "blockNumber": "0x12", "transactionHash": "0xabc", "topics": [u.T_LIQ],
         "data": "0x" + (w(A(9)) + w(A(8)) + n(55) + w(A(0xC)) + n(60)).hex()},
        {"address": A(0xD), "blockNumber": "0x13", "topics": ["0x" + "00" * 32], "data": "0x"},
    ]
    b, liqs = u.parse_logs(logs)
    assert b == {A(7): 16, A(8): 18}
    assert liqs == [{"block": 18, "tx": "0xabc", "liquidator": A(9), "borrower": A(8), "m_debt": A(0xD), "m_coll": A(0xC), "repay": 55}]


class FakeChain:
    """rpc の差し替え：Comptroller・mToken・オラクル・Multicall・試算の契約を、手元の辞書で答える。"""
    E18 = 10 ** 18

    def __init__(self, sim="profit"):
        self.head = 1000
        self.comp, self.oracle = u.COMPTROLLER.lower(), A(0x0AC1E)
        self.m_debt, self.m_coll, self.m_weth = A(0xD1), A(0xC1), A(0xE1)
        self.under = {self.m_debt: u.USDC.lower(), self.m_coll: A(0xC0), self.m_weth: u.WETH.lower()}
        self.price = {self.m_debt: 10 ** 30, self.m_coll: self.E18, self.m_weth: 3000 * self.E18}
        self.borrower = A(0xB0B)
        self.liquidatable = True
        self.sim = sim            # profit / swapshort
        self.profit = 2_500_000   # 2.5 USDC
        self.sim_calls = []
        self.logs_extra = []
        self.methods = []

    def one(self, to, data):
        s, arg = data[:4], data[4:]
        to = to.lower()
        if to == self.comp:
            if s == u.S_ALL:
                return encode(["address[]"], [list(self.under)])
            if s == u.S_CF:
                return encode(["uint256"], [self.E18 // 2])
            if s == u.S_INC:
                return encode(["uint256"], [11 * self.E18 // 10])
            if s == u.S_ORACLE:
                return encode(["address"], [self.oracle])
            if s == u.S_LIQUIDITY:
                return encode(["uint256", "uint256", "uint256"], [0, 0, 10 * self.E18] if self.liquidatable else [0, 5, 0])
            if s == u.S_ASSETS:
                return encode(["address[]"], [[self.m_debt, self.m_coll]])
        if to in self.under:
            if s == u.S_COMPTROLLER:
                return encode(["address"], [self.comp])
            if s == u.S_UNDERLYING:
                return encode(["address"], [self.under[to]])
            if s == u.S_SNAP:
                bal, bor = (100 * self.E18, 0) if to == self.m_coll else (0, 90 * 10 ** 6)
                return encode(["uint256"] * 4, [0, bal, bor, self.E18])
        if to == self.oracle and s == u.S_PRICE:
            return encode(["uint256"], [self.price[decode(["address"], arg)[0].lower()]])
        raise u.RpcError({"code": 3, "message": "execution reverted"})

    def rpc(self, method, params, timeout=20):
        self.methods.append(method)
        if method == "eth_blockNumber":
            return hex(self.head)
        if method == "eth_gasPrice":
            return hex(10 ** 7)      # 0.01 gwei
        if method == "eth_getLogs":
            f = params[0]
            assert sorted(f["address"]) == sorted(self.under) and f["topics"] == [[u.T_BORROW, u.T_LIQ]]
            lo, hi = int(f["fromBlock"], 16), int(f["toBlock"], 16)
            assert hi - lo < u.LOG_CHUNK
            base = [{"address": self.m_debt, "blockNumber": hex(990), "topics": [u.T_BORROW],
                     "data": "0x" + (encode(["address"], [self.borrower]) + b"\x00" * 96).hex()}]
            return [lg for lg in base + self.logs_extra if lo <= int(lg["blockNumber"], 16) <= hi]
        if method == "eth_estimateGas":
            assert params[2] == u.dry_override()
            return hex(500_000)
        if method == "eth_call":
            tx = params[0]
            to, data = tx["to"].lower(), bytes.fromhex(tx["data"][2:])
            if to == u.MULTICALL3.lower():
                assert data[:4] == u.S_TRY
                _, calls = decode(["bool", "(address,bytes)[]"], data[4:])
                out = []
                for t, d in calls:
                    try:
                        out.append((True, self.one(t, d)))
                    except u.RpcError:
                        out.append((False, b""))
                return "0x" + encode(["(bool,bytes)[]"], [out]).hex()
            if to == u.DRY_ADDR.lower():
                # 本番で送るのと同じ取引：仮の owner から、契約のコードを state override で置いて呼ぶ
                assert tx["from"] == u.DRY_OWNER and params[2][u.DRY_ADDR]["code"] == u.RUNTIME
                args = decode(["uint8", "address", "address", "address", "uint256", "(address,uint8,address)[]", "uint256"], data[4:])
                assert data[:4] == u.S_LIQUIDATE
                self.sim_calls.append(args)
                if self.sim == "swapshort":
                    raise u.RpcError({"code": 3, "message": "execution reverted",
                                      "data": "0x" + (u.sel("SwapShort(uint256,uint256)") + encode(["uint256", "uint256"], [1, 2])).hex()})
                return "0x" + encode(["uint256"], [self.profit * args[4] // (45 * 10 ** 6 * 999 // 1000)]).hex()
            return "0x" + self.one(to, data).hex()
        raise AssertionError(method)


def _state_with_route(chain):
    key = chain.under[chain.m_coll] + "|" + chain.under[chain.m_debt]
    return {"routes": {key: {"t": time.time(), "r": [[[A(0x9001), 0, chain.under[chain.m_debt]]]]}}}


def test_step_counts_verified_profit_once(monkeypatch):
    ch = FakeChain()
    monkeypatch.setattr(u, "rpc", ch.rpc)
    st = _state_with_route(ch)
    r = u.step(st)
    # 12-19 18:20：1 回の時間の内訳（ログ・借り手の読み・現金待ち・試算）を成績に出す
    assert set(r["sec_parts"]) == {"markets", "logs", "accounts", "cash_wait", "candidates"}
    assert sum(r["sec_parts"].values()) <= r["sec"] + 0.1
    assert r["errors"] == 0, r
    assert r["markets"] == 3 and r["borrowers"] == 1 and r["shortfall_accounts"] == 1
    assert r["opportunities"] == 1 and r["sim_positive_step"] == 1 and r["positive"] == 1
    # 利益 2.5 ドル − ガス（500,000 × 0.01 gwei × 3000 ドル ＝ 0.015）。Ethereum なので L1 の分は無い
    assert r["est_net_usd"] == pytest.approx(2.5 - 0.015, abs=1e-6)
    c = r["candidates"][0]
    assert c["result"] == "sim_ok" and c["gas_src"] == "estimate" and c["repay_usd"] == pytest.approx(44.955)
    # 試算した取引の中身：src 0（Morpho）、借入の市場・担保の市場・借り手・返済額（closeFactor 50% の 99.9%）・ルート
    src, md, mc, b, repay, hops, minp = ch.sim_calls[0]
    assert (src, md, mc, b, repay, minp) == (0, ch.m_debt, ch.m_coll, ch.borrower, 45 * 10 ** 6 * 999 // 1000, 0)
    assert hops == ((A(0x9001), 0, u.USDC.lower()),)
    assert len(ch.sim_calls) == len(u.SIZES)       # 3 つの大きさを試し、最大の利益（全額）を選んだ
    assert "eth_sendRawTransaction" not in ch.methods
    json.dumps(r), json.dumps(st)
    # 2 回目：同じ借り手の同じ機会は数え直さない
    ch.head += 150
    r2 = u.step(st)
    assert r2["sim_positive_step"] == 0 and r2["est_net_usd"] == 0.0 and r2["sim_positive_now"] == 1 and r2["open_episodes"] == 1
    # 他人が清算した（こちらが試算でプラスを見た後のブロック）→ won_race
    ch.head += 150
    ch.logs_extra = [{"address": ch.m_debt, "blockNumber": hex(ch.head - 10), "transactionHash": "0x77", "topics": [u.T_LIQ],
                      "data": "0x" + (encode(["address"], [u.EARNER]) + encode(["address"], [ch.borrower]) + encode(["uint256"], [1])
                                      + encode(["address"], [ch.m_coll]) + encode(["uint256"], [1])).hex()}]
    ch.liquidatable = False
    r3 = u.step(st)
    assert r3["race"] == {"won_race": 1, "lost_race": 0, "unknown": 0} and r3["earner_seen"] == 1
    assert r3["won_examples"][0]["their_tx"] == "0x77" and r3["open_episodes"] == 0
    assert r3["fail_kind"] == {"no_opportunity": 1} and r3["sim_positive_step"] == 0


def test_step_reports_revert_reason_and_lost_race(monkeypatch):
    ch = FakeChain(sim="swapshort")
    monkeypatch.setattr(u, "rpc", ch.rpc)
    st = _state_with_route(ch)
    r = u.step(st)
    assert r["sim_positive_step"] == 0 and r["est_net_usd"] == 0.0 and r["positive"] == 0
    assert r["opportunities"] == 1 and r["fail_kind"] == {"sim_revert_swap": 1}
    assert r["revert_detail"] == {"SwapShort": 2 * len(u.SIZES)}       # Morpho・Aave の両方で試した
    assert r["candidates"][0]["result"] == "sim_revert_swap"
    # だめだった借り手はしばらく飛ばす
    r2 = u.step(st)
    assert r2["skipped_accounts"] == 1 and r2["opportunities"] == 0 and r2["fail_kind"] == {"no_opportunity": 1}
    # 試算でプラスを見ないまま他人が清算 → lost_race（理由コード race_lost）
    ch.head += 100
    ch.logs_extra = [{"address": ch.m_debt, "blockNumber": hex(ch.head - 5), "transactionHash": "0x78", "topics": [u.T_LIQ],
                      "data": "0x" + (encode(["address"], [A(0x51)]) + encode(["address"], [ch.borrower]) + encode(["uint256"], [1])
                                      + encode(["address"], [ch.m_coll]) + encode(["uint256"], [1])).hex()}]
    r3 = u.step(st)
    assert r3["race"]["lost_race"] == 1 and r3["fail_kind"].get("race_lost") == 1


def test_gas_makes_it_negative(monkeypatch):
    ch = FakeChain()
    ch.profit = 10_000      # 0.01 ドル：ガス（0.015 ドル）の後マイナス
    monkeypatch.setattr(u, "rpc", ch.rpc)
    r = u.step(_state_with_route(ch))
    assert r["sim_positive_step"] == 0 and r["est_net_usd"] == 0.0 and r["fail_kind"] == {"sim_negative": 1}
    assert r["candidates"][0]["net_usd"] < 0


def test_wrong_comptroller_is_reported(monkeypatch):
    ch = FakeChain()
    monkeypatch.setattr(u, "rpc", ch.rpc)
    monkeypatch.setattr(u, "COMPTROLLER", A(0xBAD))     # 市場の comptroller() と一致しない
    ch.comp_real = ch.comp

    def one(to, data, _orig=ch.one):
        if to.lower() == A(0xBAD) and data[:4] == u.S_ALL:
            return encode(["address[]"], [list(ch.under)])
        if to.lower() == A(0xBAD):
            return _orig(ch.comp, data)
        return _orig(to, data)
    ch.one = one
    r = u.step({})
    assert r["fail_kind"] == {"market_config_bad": 1} and r["errors"] == 1 and r["sim_positive_step"] == 0


def test_find_routes(monkeypatch):
    coll, debt, pool = A(0xC0), u.USDC, A(0x9002)

    def fake_multicall(calls):
        out = []
        for fac, data in calls:
            assert fac in (u.UNI_V3_FACTORY, u.UNI_V2_FACTORY)      # Ethereum に無い工場（空の番地）には聞かない
            hit = fac == u.UNI_V2_FACTORY and data[:4] == u.S_PAIR and decode(["address", "address"], data[4:]) == (coll, debt.lower())
            out.append((True, encode(["address"], [pool if hit else u.ZERO])))
        return out
    monkeypatch.setattr(u, "multicall", fake_multicall)
    assert u.find_routes(coll, debt) == [[[pool, 3, debt]]]
    assert u.find_routes(debt, debt.lower()) == [[]]


def _pool_world(monkeypatch, pools, depth, balance_ok=True):
    """にせの工場と残高：pools = {(a, b): [Uniswap v3 の 4 本, Slipstream の 6 本 の順のプール]}、depth = {(プール, 通貨): 残高}。"""
    def fake_multicall(calls):
        out = []
        for to, data in calls:
            if data[:4] == u.S_BALANCE:
                if not balance_ok:
                    raise u.RpcError({"code": -32000, "message": "header not found"})
                out.append((True, encode(["uint256"], [depth.get((decode(["address"], data[4:])[0], to.lower()), 0)])))
                continue
            hit = u.ZERO
            if data[:4] in (u.S_V3POOL, u.S_CLPOOL):
                v3 = data[:4] == u.S_V3POOL
                a, b, x = decode(["address", "address", "uint24" if v3 else "int24"], data[4:])
                i = u.UNI_V3_FEES.index(x) if v3 else len(u.UNI_V3_FEES) + u.CL_TICKS.index(x)
                ps = pools.get((a, b), [])
                hit = ps[i] if i < len(ps) else u.ZERO
            out.append((True, encode(["address"], [hit])))
        return out
    monkeypatch.setattr(u, "multicall", fake_multicall)


def test_find_routes_puts_deep_pools_first(monkeypatch):
    """12-24：工場の順では外れていた、後ろの方の深いプールが先頭に来る（直・2 段の後半とも）。上限の本数は同じ。"""
    coll, debt, weth = A(0xC0), u.USDC.lower(), u.WETH.lower()
    direct, first, second = [A(0x100 + i) for i in range(4)], [A(0x200 + i) for i in range(4)], [A(0x300 + i) for i in range(4)]
    pools = {(coll, debt): direct, (coll, weth): first, (weth, debt): second}
    depth = {(p, debt): 10 + i for i, p in enumerate(direct + second)}
    depth.update({(p, weth): 10 + i for i, p in enumerate(first)})
    _pool_world(monkeypatch, pools, depth)
    r = u.find_routes(coll, debt)
    assert len(r) == u.MAX_ROUTES
    assert r[:4] == [[[p, 0, debt]] for p in direct[::-1]]
    assert r[4] == [[first[3], 0, u.WETH], [second[3], 0, debt]]


def test_find_routes_keeps_old_order_when_balances_fail(monkeypatch):
    coll, debt = A(0xC0), u.USDC.lower()
    direct = [A(0x100 + i) for i in range(4)]
    _pool_world(monkeypatch, {(coll, debt): direct}, {}, balance_ok=False)
    assert u.find_routes(coll, debt) == [[[p, 0, debt]] for p in direct]          # 2 段が無ければ枠の余りに残りの直も入る


def test_find_routes_shares_slots_between_mids(monkeypatch):
    """借金が WETH・USDC 以外のとき、2 段の道は WETH 経由と USDC 経由を交互に入れる。"""
    coll, debt, weth, usdc = A(0xC0), A(0xDA1), u.WETH.lower(), u.USDC.lower()
    P = {k: [A(b + i) for i in range(3)] for k, b in {(coll, weth): 0x100, (weth, debt): 0x200, (coll, usdc): 0x300, (usdc, debt): 0x400}.items()}
    _pool_world(monkeypatch, P, {(p, k[1]): 9 - i for k, v in P.items() for i, p in enumerate(v)})
    r = u.find_routes(coll, debt)
    assert len(r) == u.MAX_ROUTES and [x[0][2] for x in r[:4]] == [u.WETH, u.USDC, u.WETH, u.USDC]
    assert r[0] == [[A(0x100), 0, u.WETH], [A(0x200), 0, debt]] and r[1] == [[A(0x300), 0, u.USDC], [A(0x400), 0, debt]]


# ---------- anvil：埋め込んだバイトコードそのものを試算する ----------

def _rpc(url, m, p):
    j = requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": m, "params": p}, timeout=10).json()
    if "error" in j:
        raise RuntimeError(j["error"])
    return j["result"]


def _receipt(url, h):
    for _ in range(100):
        r = _rpc(url, "eth_getTransactionReceipt", [h])
        if r:
            return r
        time.sleep(0.05)
    raise TimeoutError


def _art(name, file="Mocks.sol"):
    return json.loads((UNITDIR / "contracts" / "out" / file / f"{name}.json").read_text())


def _deploy(url, frm, name, types=(), args=()):
    code = _art(name)["bytecode"]["object"] + encode(list(types), list(args)).hex()
    return _receipt(url, _rpc(url, "eth_sendTransaction", [{"from": frm, "data": code, "gas": hex(8_000_000)}]))["contractAddress"]


def _tx(url, frm, to, sig, types=(), args=()):
    data = "0x" + (u.sel(sig) + encode(list(types), list(args))).hex()
    r = _receipt(url, _rpc(url, "eth_sendTransaction", [{"from": frm, "to": to, "data": data, "gas": hex(2_000_000)}]))
    assert r["status"] == "0x1"
    return r


E18 = 10 ** 18
ALICE, BOB, CAROL = A(0xA11CE), A(0xB0B), A(0xCA401)


@pytest.fixture(scope="module")
def env():
    subprocess.run([FORGE, "build", "-q"], cwd=UNITDIR / "contracts", check=True)
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    p = subprocess.Popen([ANVIL, "--port", str(port), "--chain-id", "8453", "--silent"])
    url = f"http://127.0.0.1:{port}"
    for _ in range(50):
        try:
            _rpc(url, "eth_chainId", [])
            break
        except Exception:  # noqa: BLE001
            time.sleep(0.1)
    try:
        admin = _rpc(url, "eth_accounts", [])[0]
        d = lambda *a: _deploy(url, admin, *a)  # noqa: E731
        t = lambda *a: _tx(url, admin, *a)  # noqa: E731
        debt, coll, weth = d("Token"), d("Token"), d("WNative")
        oracle = d("MockOracle")
        comp = d("MockComptroller", ["address"], [oracle])
        m_debt = d("MockMToken", ["address", "address", "bool"], [debt, comp, False])
        m_coll = d("MockMToken", ["address", "address", "bool"], [coll, comp, False])
        m_weth = d("MockMToken", ["address", "address", "bool"], [weth, comp, True])     # redeem でネイティブを送る
        for m, px in ((m_debt, E18), (m_coll, E18), (m_weth, 3000 * E18)):
            t(comp, "add(address)", ["address"], [m])
            t(oracle, "set(address,uint256)", ["address", "uint256"], [m, px])
        morpho, morpho_empty, aave, mc = d("MockMorpho"), d("MockMorpho"), d("MockAave"), d("MockMulticall")
        pool_cd = d("MockCLPool", ["address", "address", "uint256", "uint256"], [coll, debt, 1, 1])
        pool_wd = d("MockCLPool", ["address", "address", "uint256", "uint256"], [weth, debt, 3000, 1])
        for to, tok, amt in ((morpho, debt, 10 ** 24), (aave, debt, 10 ** 24), (pool_cd, debt, 10 ** 24), (pool_wd, debt, 10 ** 24),
                             (m_coll, coll, 10 ** 24), (admin, debt, 10 ** 24)):
            t(tok, "mint(address,uint256)", ["address", "uint256"], [to, amt])
        _rpc(url, "anvil_setBalance", [m_weth, hex(100 * E18)])
        # ALICE：担保 100 C・借入 90 D（担保係数 0.8 → shortfall 10）。BOB：担保 0.05 W（150 ドル）・借入 130 D。CAROL：健全
        t(m_coll, "setPosition(address,uint256,uint256)", ["address", "uint256", "uint256"], [ALICE, 100 * E18, 0])
        t(m_debt, "setPosition(address,uint256,uint256)", ["address", "uint256", "uint256"], [ALICE, 0, 90 * E18])
        t(m_weth, "setPosition(address,uint256,uint256)", ["address", "uint256", "uint256"], [BOB, E18 // 20, 0])
        t(m_debt, "setPosition(address,uint256,uint256)", ["address", "uint256", "uint256"], [BOB, 0, 130 * E18])
        t(m_coll, "setPosition(address,uint256,uint256)", ["address", "uint256", "uint256"], [CAROL, 100 * E18, 0])
        t(m_debt, "setPosition(address,uint256,uint256)", ["address", "uint256", "uint256"], [CAROL, 0, 10 * E18])
        yield {"url": url, "admin": admin, "debt": debt, "coll": coll, "weth": weth, "comp": comp, "oracle": oracle,
               "m_debt": m_debt, "m_coll": m_coll, "m_weth": m_weth, "morpho": morpho, "morpho_empty": morpho_empty,
               "aave": aave, "mc": mc, "pool_cd": pool_cd, "pool_wd": pool_wd}
    finally:
        p.terminate()


def _point(monkeypatch, env, morpho=None):
    monkeypatch.setattr(u, "RELAY", env["url"])
    monkeypatch.setattr(u, "COMPTROLLER", env["comp"])
    monkeypatch.setattr(u, "MORPHO", morpho or env["morpho"])
    monkeypatch.setattr(u, "AAVE_POOL", env["aave"])
    monkeypatch.setattr(u, "WETH", env["weth"])
    monkeypatch.setattr(u, "CETH", env["m_weth"])
    monkeypatch.setattr(u, "MULTICALL3", env["mc"])


def _state(env):
    now = time.time()
    return {"routes": {env["coll"] + "|" + env["debt"]: {"t": now, "r": [[[env["pool_cd"], 0, env["debt"]]]]},
                       env["weth"] + "|" + env["debt"]: {"t": now, "r": [[[env["pool_wd"], 0, env["debt"]]]]}}}


@need_evm
def test_embedded_bytecode_matches_source(env):
    """unit.py に埋め込んだ実行後バイトコードが、contracts/src/CompoundV2Liquidator.sol を今ビルドしたものと同じ。"""
    assert u.RUNTIME == _art("CompoundV2Liquidator", "CompoundV2Liquidator.sol")["deployedBytecode"]["object"]


@need_evm
def test_evm_simulate_exact_profit(env, monkeypatch):
    _point(monkeypatch, env)
    st = _state(env)
    u.load_markets(st, time.time())
    assert st["cf"] == E18 // 2 and st["inc"] == 11 * E18 // 10 and len(st["markets"]) == 3
    pair = u.pick_pair(u.positions_of(st, ALICE), st["cf"], st["inc"])
    assert pair["m_debt"] == env["m_debt"] and pair["m_coll"] == env["m_coll"]
    repay = 45 * E18 * 999 // 1000
    assert pair["repay"] == repay
    reverts = []
    best = u.simulate(st, ALICE, pair, time.time(), time.time() + 60, reverts)
    # 返済 44.955 → 担保 49.4505（ボーナス 10%）→ 1:1 で換金 → 利益 4.4955。Morpho（手数料なし）で、全額が最良
    assert best["src"] == 0 and best["repay"] == repay and best["profit"] == repay * 11 // 10 - repay and reverts == []
    gas, src = u.gas_of(best["data"])
    assert 100_000 < gas < 1_500_000
    # 利益が minProfit に届かなければ契約ごとリバート（本番での最大損失はガス代だけ）
    with pytest.raises(u.RpcError) as ei:
        u.call(u.DRY_ADDR, u.liq_data(0, env["m_debt"], env["m_coll"], ALICE, repay, st["routes"][env["coll"] + "|" + env["debt"]]["r"][0],
                                      5 * E18), frm=u.DRY_OWNER, override=u.dry_override())
    assert u.classify_revert(ei.value) == ("sim_negative", "NotEnoughProfit")
    # owner 以外は呼べない
    with pytest.raises(u.RpcError):
        u.call(u.DRY_ADDR, best["data"], frm=A(0xBAD), override=u.dry_override())
    # 健全な借り手は Moonwell 側が断る（番号 3）→ LiquidateFailed → sim_revert_protocol
    with pytest.raises(u.RpcError) as ei:
        u.call(u.DRY_ADDR, u.liq_data(0, env["m_debt"], env["m_coll"], CAROL, E18, best["route"]), frm=u.DRY_OWNER, override=u.dry_override())
    assert u.classify_revert(ei.value) == ("sim_revert_protocol", "LiquidateFailed:3")


@need_evm
def test_evm_falls_back_to_aave_and_wraps_native(env, monkeypatch):
    _point(monkeypatch, env, morpho=env["morpho_empty"])       # Morpho に借入の資産が無い → Aave v3（手数料 0.05%）
    st = _state(env)
    u.load_markets(st, time.time())
    pair = u.pick_pair(u.positions_of(st, BOB), st["cf"], st["inc"])
    assert pair["m_coll"] == env["m_weth"] and pair["repay"] == 65 * E18 * 999 // 1000
    reverts = []
    best = u.simulate(st, BOB, pair, time.time(), time.time() + 60, reverts)
    repay = pair["repay"]
    seized = repay * E18 // (3000 * E18) * 11 * E18 // 10 // E18     # ネイティブで届き、契約が WETH に包む
    assert best["src"] == 1 and best["repay"] == repay
    assert best["profit"] == seized * 3000 - repay - repay * 5 // 10000
    assert len(reverts) == len(u.SIZES)        # Morpho での 3 回はリバート


@need_evm
def test_evm_full_step_and_race(env, monkeypatch):
    _point(monkeypatch, env)
    # 12-22：anvil の版でガス価格が変わり、残りの清算（利益 2.25 ドル）がガス代負けになったので、1 gwei に固定する
    real = u.rpc
    monkeypatch.setattr(u, "rpc", lambda m, *a, **k: hex(10 ** 9) if m == "eth_gasPrice" else real(m, *a, **k))
    st = _state(env)
    r = u.step(st)
    for k in REQUIRED:
        assert k in r
    assert r["errors"] == 0, r
    assert r["markets"] == 3 and r["borrowers"] == 3 and r["shortfall_accounts"] == 2
    # 12-25：1 人分の依頼が出たら、その場で回を終えて送る係に渡す。もう 1 人は次の回（まだ頼んでいない人が先）
    ra = u.step(st)
    for y in (r, ra):
        assert y["errors"] == 0 and y["opportunities"] == y["sim_positive_step"] == y["positive"] == 1 and len(y["intents"]) == 1
    r = {**ra, "candidates": r["candidates"] + ra["candidates"], "est_net_usd": r["est_net_usd"] + ra["est_net_usd"]}
    assert len(r["candidates"]) == 2
    by = {c["borrower"]: c for c in r["candidates"]}
    assert by[ALICE]["profit_usd"] == pytest.approx(4.4955) and by[BOB]["profit_usd"] == pytest.approx(6.4935, abs=1e-3)
    assert r["est_net_usd"] == pytest.approx(sum(c["net_usd"] for c in r["candidates"]), abs=1e-5)
    assert all(0 < c["net_usd"] < c["profit_usd"] for c in r["candidates"])
    assert r["eth_usd"] == 3000.0 and r["fail_kind"] == {}
    # eth_call だけなので、チェーンの状態は変わっていない
    snap = decode(["uint256"] * 4, bytes.fromhex(_rpc(env["url"], "eth_call", [
        {"to": env["m_debt"], "data": "0x" + (u.S_SNAP + encode(["address"], [ALICE])).hex()}, "latest"])[2:]))
    assert snap[2] == 90 * E18
    # 他人（admin）が ALICE を清算 → 次の回で won_race（こちらは前のブロックでプラスを見ていた）
    _tx(env["url"], env["admin"], env["debt"], "approve(address,uint256)", ["address", "uint256"], [env["m_debt"], 45 * E18])
    _tx(env["url"], env["admin"], env["m_debt"], "liquidateBorrow(address,uint256,address)", ["address", "uint256", "address"],
        [ALICE, 45 * E18, env["m_coll"]])
    r2 = u.step(st)
    assert r2["race"]["won_race"] == 1 and r2["third_party_liqs"] == 1
    assert r2["top_liquidators"][0][0] == env["admin"].lower()
    # BOB は同じ機会のまま（数え直さない）。ALICE は半分清算されてもまだ shortfall（担保 50.5×0.8 < 借入 45）→ 残りは新しい機会として 1 回
    assert r2["sim_positive_step"] == 1 and r2["shortfall_accounts"] == 2 and 1 <= r2["sim_positive_now"] <= 2 and len(r2["intents"]) == 1
    r3 = u.step(st)
    assert r3["sim_positive_step"] == 0 and r3["est_net_usd"] == 0.0 and r3["open_episodes"] == 2


@need_evm
def test_evm_gas_estimate_uses_the_same_override(env, monkeypatch):
    _point(monkeypatch, env)
    st = _state(env)
    r = u.step(st)
    assert r["candidates"] and all(c["gas_src"] == "estimate" and c["gas"] != u.GAS_FALLBACK for c in r["candidates"]), r["candidates"]



def test_get_logs_splits_addresses_by_ten(monkeypatch):
    """12-16 07:00：公開ノードは 1 回 10 アドレスまで。21 市場なら 3 回に分けて読み、ブロック順につなぐ。"""
    calls = []

    def rpc(method, params, timeout=None):
        calls.append(params[0]["address"])
        n = len(calls)
        return [{"blockNumber": hex(100 - n), "logIndex": "0x0"}]
    monkeypatch.setattr(u, "rpc", rpc)
    out = u.get_logs(["0x%040x" % i for i in range(21)], 1, 2)
    assert [len(a) for a in calls] == [10, 10, 1]
    assert [int(x["blockNumber"], 16) for x in out] == [97, 98, 99]


def test_redeem_code_and_heavy_and_exclude():
    e = u.RpcError({"code": 3, "message": "execution reverted", "data": "0x" + (u.sel("RedeemFailed(uint256)") + encode(["uint256"], [14])).hex()})
    assert u.classify_revert(e) == ("sim_revert_protocol", "RedeemFailed:14")
    heavy = u.RpcError({"code": -32003, "message": "out of gas: gas required exceeds: 10000000"})
    assert u.classify_revert(heavy) == ("sim_too_heavy", "out_of_gas")
    pos = [{"m": "0xd", "bal": 0, "borrow": 100 * 10 ** 18, "rate": 10 ** 18, "price": 10 ** 18},
           {"m": "0xa", "bal": 1000 * 10 ** 18, "borrow": 0, "rate": 10 ** 18, "price": 10 ** 18},
           {"m": "0xb", "bal": 500 * 10 ** 18, "borrow": 0, "rate": 10 ** 18, "price": 10 ** 18}]
    assert u.pick_pair(pos, 10 ** 18 // 2, 11 * 10 ** 17)["m_coll"] == "0xa"
    assert u.pick_pair(pos, 10 ** 18 // 2, 11 * 10 ** 17, exclude={"0xa"})["m_coll"] == "0xb"


def test_pick_pair_caps_by_market_cash():
    E = 10 ** 18
    pos = [{"m": "0xd", "bal": 0, "borrow": 100 * E, "rate": E, "price": E},
           {"m": "0xa", "bal": 1000 * E, "borrow": 0, "rate": E, "price": E, "cash": 2 * E},      # 担保は多いが現金 2 しかない
           {"m": "0xb", "bal": 30 * E, "borrow": 0, "rate": E, "price": E, "cash": 500 * E}]
    pr = u.pick_pair(pos, E // 2, 11 * E // 10)
    assert pr["m_coll"] == "0xb"                                   # 引き出せる方を選ぶ
    assert pr["repay_usd"] <= 30 * 0.98 / 1.1 + 1e-6
    pos[2]["cash"] = E // 10
    pr = u.pick_pair(pos, E // 2, 11 * E // 10)
    assert pr["repay_usd"] <= 2 * 0.98 / 1.1 + 1e-6               # どちらも現金が少ない → 返済を現金に合わせて小さく


def test_cash_capped_dust_is_released_when_cash_returns(monkeypatch):
    """12-18 16:30 profit-fix：現金不足で塵になった借り手は、担保の市場の現金が戻れば 6 時間待たずに見直す。"""
    E = 10 ** 18
    pos = [{"m": "0xd", "bal": 0, "borrow": 100 * E, "rate": E, "price": E},
           {"m": "0xa", "bal": 1000 * E, "borrow": 0, "rate": E, "price": E, "cash": E // 10}]
    pr = u.pick_pair(pos, E // 2, 11 * E // 10)
    assert pr["cash_capped"] and pr["repay_usd"] < u.MIN_REPAY_USD and pr["cash"] == E // 10
    pos[1]["cash"] = 5000 * E
    assert not u.pick_pair(pos, E // 2, 11 * E // 10)["cash_capped"]

    state = {"cash_wait": {"0xb1": ["0xa", E // 10, E], "0xb2": ["0xa", E // 10, E], "0xgone": ["0xa", 0, E]}}
    skip = {"0xb1": 9e18, "0xb2": 9e18}
    res = {"fail_kind": {}, "errors": 0}
    monkeypatch.setattr(u, "multicall", lambda calls: [(True, encode(["uint256"], [E // 10 + E // 4]))])   # +0.25 ドル：まだ
    u.release_cash_wait(state, skip, res)
    assert set(skip) == {"0xb1", "0xb2"} and "0xgone" not in state["cash_wait"] and res["cash_released"] == 0
    monkeypatch.setattr(u, "multicall", lambda calls: [(True, encode(["uint256"], [50 * E]))])            # 現金が戻った
    u.release_cash_wait(state, skip, res)
    assert skip == {} and state["cash_wait"] == {} and res["cash_released"] == 2


def test_multicall_splits_on_out_of_gas(monkeypatch):
    """12-20：まとめ読みが中継のガス上限で落ちたら半分に割って読み直す（件数と順番は変わらない）。"""
    seen = []

    def fake_call(to, data, frm=None, override=None, gas=None):
        part = decode(["bool", "(address,bytes)[]"], bytes(data)[4:])[1]
        seen.append(len(part))
        if len(part) > 40:
            raise u.RpcError({"code": -32003, "message": "out of gas: gas required exceeds: 10000000"})
        return encode(["(bool,bytes)[]"], [[(True, p[1]) for p in part]])

    monkeypatch.setattr(u, "call", fake_call)
    calls = [("0x" + "11" * 20, i.to_bytes(4, "big")) for i in range(150)]
    out = u.multicall(calls)
    assert [bytes(r[1]) for r in out] == [c[1] for c in calls]
    assert seen == [150, 75, 37, 38, 75, 37, 38]


def test_multicall_other_errors_still_raise(monkeypatch):
    def fake_call(to, data, frm=None, override=None, gas=None):
        raise u.RpcError({"code": -32603, "message": "Internal error"})

    monkeypatch.setattr(u, "call", fake_call)
    try:
        u.multicall([("0x" + "11" * 20, b"\x00\x00\x00\x01")] * 3)
        assert False
    except u.RpcError:
        pass


def test_contract_differs_from_the_reviewed_one_only_for_ceth():
    """審査済みの fb_liq_moonwell_base の契約との違いは、注釈・名前・cNative の 4 行だけ。"""
    def code(d):
        s = (ROOT / "bots" / d / "live" / "Contract.sol").read_text(encoding="utf-8").replace("CompoundV2Liquidator", "CForkLiquidator")
        return [x.split(" //")[0].rstrip() for x in s.splitlines() if x.strip() and not x.strip().startswith("///")]
    a, b = code("fb_liq_moonwell_base"), code("fb_liq_comp2_main_eth")
    gone, new = [x.strip() for x in a if x not in b], [x.strip() for x in b if x not in a]
    assert gone == ["constructor(address owner_, address morpho_, address aavePool_, address wnative_) {", "address tokenIn = IMToken(mColl).underlying();"]
    assert new == ["address public cNative;", "constructor(address owner_, address morpho_, address aavePool_, address wnative_, address cNative_) {",
                   "cNative = cNative_;", "address tokenIn = mColl == cNative ? wnative : IMToken(mColl).underlying();"]
    assert (UNITDIR / "live" / "Contract.sol").read_bytes() == (UNITDIR / "contracts" / "src" / "CompoundV2Liquidator.sol").read_bytes()


def test_constants_and_live_config():
    from live import ai_live
    v = load()
    assert v.CHAIN == "ethereum" and v.AERO_NEW_FACTORIES == () and v.CL_FACTORIES == () and not v.AERO_V2_FACTORY
    assert v.COMPTROLLER == "0x3d9819210a31b4961b30ef54be2aed79b9c9cd3b" and v.CETH == "0x4ddc2d193948926d02f9b1fe9e1daa0718270ed5"
    cfg = ai_live.load_yaml_flat(UNITDIR / "live" / "live.yaml")
    assert cfg["guarantor"] == "atomic_revert" and cfg["entry"] == "liquidate" and cfg["contract"] == "CompoundV2Liquidator" and cfg["chains"] == ["ethereum"]
    assert [a.lower() for a in cfg["args_ethereum"]] == [v.MORPHO, v.AAVE_POOL, v.WETH, v.CETH]
    assert ai_live.PRIVATE["fb_liq_comp2_main_eth"] == "ethereum"                 # 先に取られてもガス代を払わない口だけに出す
    assert ai_live.selector_of((UNITDIR / "live" / "Contract.sol").read_text(encoding="utf-8"), "liquidate") == "0x" + v.S_LIQUIDATE.hex()


def test_ceth_is_weth_as_collateral_and_never_a_debt(monkeypatch):
    """cETH には underlying() を聞かない（ガスを食い尽くす）。中身は WETH とみなす。ETH の借金は、いちばん大きくても選ばない。"""
    ch = FakeChain()
    monkeypatch.setattr(u, "rpc", ch.rpc)
    monkeypatch.setattr(u, "CETH", ch.m_weth)
    real = ch.one

    def one(to, data):
        assert not (to.lower() == ch.m_weth and data[:4] == u.S_UNDERLYING)
        return real(to, data)
    ch.one = one
    st = {}
    u.load_markets(st, time.time())
    assert st["markets"][ch.m_weth] == u.WETH and st["markets"][ch.m_debt] == u.USDC.lower() and st["markets_skipped"] == 0
    e18 = 10 ** 18
    pos = [{"m": ch.m_weth, "bal": 100 * e18, "borrow": 90 * e18, "rate": e18, "price": e18}, {"m": A(2), "bal": 0, "borrow": 5 * e18, "rate": e18, "price": e18}]
    p = u.pick_pair(pos, e18 // 2, 11 * e18 // 10)
    assert p["m_debt"] == A(2) and p["m_coll"] == ch.m_weth
    assert u.pick_pair(pos[:1], e18 // 2, 11 * e18 // 10) is None


@need_evm
def test_evm_reviewed_contract_fails_on_ceth_but_this_one_works(env, monkeypatch):
    """違いが効いていること：cNative を教えないと cETH 担保は取り消し、教えると通る。"""
    _point(monkeypatch, env)
    st = _state(env)
    u.load_markets(st, time.time())
    pair = u.pick_pair(u.positions_of(st, BOB), st["cf"], st["inc"])
    assert pair["m_coll"] == env["m_weth"]
    assert u.simulate(st, BOB, pair, time.time(), time.time() + 60, [])["profit"] > 0
    monkeypatch.setattr(u, "dry_override", lambda real=u.dry_override: {k: {"code": v["code"], "stateDiff": {s: w for s, w in v["stateDiff"].items() if not s.endswith("07")}} for k, v in real().items()})
    assert u.simulate(st, BOB, pair, time.time(), time.time() + 60, []) is None


def test_seen_debt_is_counted_a_little_at_a_time(monkeypatch):
    """見えている借金：まとめ読み 1 回ぶんずつ。読んでいない人が先、一巡したら最初から。失敗しても回は止まらない。"""
    ms = ["0x" + f"{i:040x}" for i in range(1, 15)]
    bs = ["0x" + f"{i:040x}" for i in range(1000, 1025)]
    n, asked = u.MC_CHUNK // len(ms) - 1, []

    def mc(calls):
        asked.append(calls)
        return [(True, (10 ** 18).to_bytes(32, "big"))] * len(ms) + [(True, (5 * 10 ** 18).to_bytes(32, "big"))] * (len(calls) - len(ms))
    monkeypatch.setattr(u, "multicall", mc)
    st = {"markets": {m: m for m in ms}, "oracle": ms[0], "borrowers": {b: 0 for b in bs}, "debt": {"0xgone": 9.0}}
    now, res = 1000.0, {}
    while len(st["debt"]) < len(bs) or "0xgone" in st["debt"]:
        u.note_debts(st, res, now)
        now += u.DEBT_EVERY_SEC
    assert len(asked) == -(-len(bs) // n) and all(len(c) <= u.MC_CHUNK for c in asked)
    assert res["debts_known"] == 25 and res["debt_total_usd"] == 25 * 14 * 5
    assert asked[0][len(ms)][1][:4] == u.sel("borrowBalanceStored(address)")
    u.note_debts(st, res, now - u.DEBT_EVERY_SEC + 1)          # 間隔が来るまでは読まない
    assert len(asked) == -(-len(bs) // n)
    u.note_debts(st, res, now)                                  # 一巡した後は最初から
    assert len(asked) == -(-len(bs) // n) + 1 and st["debt_at"] == n
    monkeypatch.setattr(u, "multicall", lambda c: 1 / 0)
    u.note_debts(st, res, now + u.DEBT_EVERY_SEC)
    assert res["debt_error"] and res["debt_total_usd"] == 25 * 14 * 5


def test_a_timeout_on_old_logs_narrows_the_range(monkeypatch):
    """12-25：サーバーで同じ 2 万ブロックを頼み続け、毎回 30 秒の時間切れになっていた。時間切れでも幅を半分にし、読めたら進む。"""
    asked = []

    def logs(markets, frm, to):
        asked.append(to - frm + 1)
        if to - frm + 1 > 5000:
            raise RuntimeError("HTTPConnectionPool(host='127.0.0.1', port=8545): Read timed out. (read timeout=30)")
        return []
    monkeypatch.setattr(u, "get_logs", logs)
    state = {"markets": {"0x" + "11" * 20: {}}, "fwd": 26_704_001, "back": 26_661_108, "back_floor": 0}
    for _ in range(3):
        state["back_t"] = 0
        u.scan(state, 26_704_000, {"fail_kind": {}, "errors": 0})
    assert asked == [20_000, 10_000] + [5_000] * u.BACK_CHUNKS and state["back"] == 26_661_108 - 5_000 * u.BACK_CHUNKS and state["back_chunk"] == 5_000


def test_seeds_are_added_once_to_a_running_unit(monkeypatch):
    monkeypatch.setattr(u, "SEED", REAL_SEED)
    assert len(u.SEED) == len(set(u.SEED)) == 28 and all(len(a) == 42 and a == a.lower() for a in u.SEED)
    monkeypatch.setattr(u, "get_logs", lambda *a: [])
    state = {"markets": {A(1): {}}, "fwd": 101, "back": 100, "back_floor": 0, "borrowers": {A(7): 55, u.SEED[0]: 60}}
    u.scan(state, 100, {"fail_kind": {}, "errors": 0})
    assert len(state["borrowers"]) == 29 and state["borrowers"][A(7)] == 55 and state["borrowers"][u.SEED[0]] == 60
    del state["borrowers"][u.SEED[1]]
    u.scan(state, 100, {"fail_kind": {}, "errors": 0})
    assert u.SEED[1] not in state["borrowers"]
