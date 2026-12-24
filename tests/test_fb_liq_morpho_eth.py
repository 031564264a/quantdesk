"""bots/fb_liq_morpho_eth のテスト（ネットワークなし。rpc・api を手元のにせものに差し替える）。

確かめること：本番と同じ契約のコードを仮のアドレスに置いて liquidate を eth_call していること（owner・Morpho の slot、ガス上限、入口の関数番号）、
ルート探し（直のプールと 2 段）、売り切れないときに小さく取る形へ下げること、利益は借入の資産で数えること、依頼（intents）を出さないこと。
"""
import importlib.util
import json
import math
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest
import requests
from eth_abi import decode, encode

UNIT = "fb_liq_morpho_eth"
ROOT = Path(__file__).resolve().parents[1]
UNITDIR = ROOT / "bots" / UNIT
sys.path.insert(0, str(ROOT))


def load():
    spec = importlib.util.spec_from_file_location(UNIT + "_unit", UNITDIR / "unit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


u = load()
REQUIRED = ("opportunities", "est_net_usd", "positive", "errors", "sim_positive_step", "fail_kind")
E18 = 10 ** 18
RUN_T = ["(address,address,address,address,uint256)", "address", "uint256", "uint256", "(address,uint8,address)[]", "uint256"]


def A(n):
    return "0x%040x" % n


def without_unwrap(sol):
    """12-24 に足した所（見出し・interface・kind 4 の段・作り手に払う入口）を取り除く。"""
    def cut(s, a, b):
        i = s.index(a)
        return s[:i] + s[s.index(b, i):]
    sol = sol.replace("に、包みをほどく段（kind 4）と、利益から作り手に払う入口（liquidateBid）を足した版（fb_liq_morpho_eth、2026-12-24）", "")
    sol = cut(sol, "///     4 = 1:1", "/// 流れ：")
    sol = cut(sol, "/// 1:1 で中身に戻せる包み", "interface IUniV2Pair")
    sol = sol.replace("    error PayFailed();\n", "")
    sol = cut(sol, "    /// WETH をほどいたときの ETH を", "    /// Morpho のコールバック：")
    return cut(sol, "        if (h.kind == 4) {", "        bool zeroForOne")


def test_gate_and_manifest():
    from agents_ds.builder import check_code
    src = (UNITDIR / "unit.py").read_text(encoding="utf-8")
    assert check_code(src) == []
    assert 30 <= u.INTERVAL_SEC <= 120 and u.ENABLED is True and u.NAME == UNIT
    assert u.RELAY == "http://127.0.0.1:8545/paper/" + u.CHAIN and u.CHAIN_ID == 1
    man = (UNITDIR / "manifest.yaml").read_text(encoding="utf-8")
    for key in ("name: " + UNIT, "type:", "template:", "earner_evidence:", "chain: " + u.CHAIN):
        assert key in man
    assert all(e in man for e in u.EARNERS) and u.EVIDENCE_TX in man and u.MORPHO in man and u.EARNER_CONTRACT in man
    # 本番用の契約は、Base の本番のものに「包みをほどく段」を足しただけ。足した所を取り除くと 1 字も違わない。関門の静的検査を通り、入口の番号は依頼と同じ
    from live import ai_live
    sol = (UNITDIR / "live" / "Contract.sol").read_text(encoding="utf-8")
    assert without_unwrap(sol) == (ROOT / "live/bots/liq_morpho_base/contracts/src/MorphoLiquidator.sol").read_text(encoding="utf-8")
    assert ai_live.static_check(sol, "liquidateBid") == [] and ai_live.selector_of(sol, "liquidateBid") == "0x" + u.S_BID.hex()
    assert ai_live.load_yaml_flat(UNITDIR / "live" / "live.yaml")["entry"] == "liquidateBid"
    assert set(u.BID_POOLS) == u.CASH and ai_live.PRIVATE[UNIT] == "ethereum"
    assert u.CASH == set(ai_live.CASH["ethereum"])
    bad = sol.replace("if (msg.sender != morpho || active != 1) revert BadCallback();", "")
    assert any("onMorphoLiquidate" in p for p in ai_live.static_check(bad, "liquidateBid"))     # 呼び元を確かめない形は通さない
    assert u.S_LIQUIDATE.hex() == "d8eabcb8"


def test_runtime_is_the_live_contract_and_has_the_entry():
    art = json.loads((ROOT / "live" / "bots" / "liq_morpho_base" / "MorphoLiquidator.json").read_text(encoding="utf-8"))
    fn = [a for a in art["abi"] if a["type"] == "function" and a["name"] == "liquidate"][0]
    assert [i["type"] for i in fn["inputs"]] == ["tuple", "address", "uint256", "uint256", "tuple[]", "uint256"]
    assert u.S_RUN.hex() in u.RUNTIME                           # 入口の関数番号がコードの中にある
    for k in ("SwapShort(uint256,uint256)", "NotEnoughProfit(uint256,uint256)"):
        assert u.sel(k).hex() in u.RUNTIME
    ov = u.sim_override()
    assert list(ov) == [u.DRY_ADDR] and ov[u.DRY_ADDR]["code"] == u.RUNTIME
    sd = ov[u.DRY_ADDR]["stateDiff"]
    assert sd["0x" + "00" * 32] == "0x" + u.DRY_OWNER[2:].rjust(64, "0")          # slot 0 = owner
    assert sd["0x" + "00" * 31 + "01"] == "0x" + u.MORPHO[2:].lower().rjust(64, "0")   # slot 1 = morpho


def test_step_returns_required_keys_when_rpc_is_down(monkeypatch):
    def boom(method, params, timeout=20):
        raise requests.ConnectionError("refused")
    monkeypatch.setattr(u, "rpc", boom)
    r = u.step({})
    for k in REQUIRED:
        assert k in r
    assert r["sim_positive_step"] == 0 and r["est_net_usd"] == 0.0 and r["errors"] == 1 and r["fail_kind"] == {"rpc_denied": 1}
    json.dumps(r)


def test_keep_floor_is_gas_based():
    """払った後に残す下限：ガス代の 1.5 倍。利益がそれより小さければ利益そのもの（払いは 0）。"""
    assert u.keep_for(1_000_000, 0.20, 1.0, 6) == 300_000 and u.keep_for(100_000, 0.20, 1.0, 6) == 100_000
    assert u.keep_for(1_000_000, 0.20, 0.0, 6) == 1_000_000


def _liq_log(blk, market, user, liquidator, tx="0x77"):
    t = lambda a: "0x" + a[2:].rjust(64, "0")  # noqa: E731
    return {"address": u.MORPHO, "blockNumber": hex(blk), "transactionHash": tx, "topics": [u.T_LIQ, market, t(liquidator), t(user)],
            "data": "0x" + encode(["uint256"] * 5, [7, 8, 9, 0, 0]).hex()}


class FakeChain:
    """rpc・api の差し替え：Morpho・オラクル・Uniswap v3 の工場・プールの残高・契約の試算を、手元の値で答える。"""
    LLTV = 86 * E18 // 100
    PRICE = 2000 * 10 ** 24            # 担保 1 個（18 桁）＝ 2000 借入（6 桁）

    def __init__(self):
        self.head = 500_000
        self.market = "0x" + "ab" * 32
        self.loan, self.coll, self.oracle = u.USDC.lower(), A(0xC0 << 100), A(0x0AC1E)
        self.user = A(0xB0B)
        self.borrowed = 90 * 10 ** 6
        self.collateral = E18 // 20
        self.api_down = False
        self.gas = 400_000
        self.pools = {(self.coll, self.loan, 500): A(0x7001), (self.coll, u.WNATIVE.lower(), 3000): A(0x7002),
                      (u.WNATIVE.lower(), self.loan, 500): A(0x9001)}
        self.depth = {A(0x7001): 10 ** 12, A(0x7002): 10 ** 20, A(0x9001): 10 ** 13}
        self.max_seize = 10 ** 30       # これより多く取ると売り切れない（SwapShort）
        self.sell_pct = {A(0x7001): 100, A(0x7002): 99}     # ルートの最初のプールごとの売値（オラクル比）
        self.revert_all = False
        self.sims, self.logs_extra, self.methods = [], [], []

    def api(self, query, variables):
        assert variables == {"c": [u.CHAIN_ID]} and ("healthFactor_lte:1.02" in query or "healthFactor_gte:0.95, healthFactor_lte:1.03" in query)
        if self.api_down:
            raise RuntimeError("api: down")
        return {"marketPositions": {"items": [{
            "healthFactor": 0.95, "user": {"address": self.user},
            "market": {"marketId": self.market, "lltv": str(self.LLTV), "loanAsset": {"address": self.loan, "decimals": 6},
                       "collateralAsset": {"address": self.coll, "decimals": 18}},
            "state": {"borrowAssets": str(self.borrowed), "borrowAssetsUsd": self.borrowed / 1e6, "collateralUsd": 100.0}}]}}

    def one(self, to, data):
        s, arg = data[:4], data[4:]
        to = to.lower()
        if to == u.MORPHO.lower():
            if s == u.S_PARAMS:
                return encode(["address", "address", "address", "address", "uint256"], [self.loan, self.coll, self.oracle, A(1), self.LLTV])
            if s == u.S_MKT:
                return encode(["uint256"] * 6, [0, 0, 10 ** 12, 10 ** 18, 0, 0])
            if s == u.S_POS:
                mine = decode(["bytes32", "address"], arg)[1].lower() == self.user
                return encode(["uint256"] * 3, [0, self.borrowed * 10 ** 6 if mine else 0, self.collateral if mine else 0])
        if to == self.oracle and s == u.S_PRICE:
            return encode(["uint256"], [self.PRICE])
        if to == u.V3_FACTORY.lower() and s == u.S_V3POOL:
            a, b, fee = decode(["address", "address", "uint24"], arg)
            p = self.pools.get((a.lower(), b.lower(), fee)) or self.pools.get((b.lower(), a.lower(), fee))
            return encode(["address"], [p or u.ZERO])
        if to == A(0x9001) and s == u.S_SLOT0:
            raw = 3000e6 / 1e18 if u.WNATIVE.lower() < u.USDC.lower() else 1e18 / 3000e6
            return encode(["uint256"] * 2, [int(math.sqrt(raw) * 2 ** 96), 0])
        if s == u.S_BALANCE:
            return encode(["uint256"], [self.depth.get(decode(["address"], arg)[0].lower(), 0)])
        raise u.RpcError({"code": 3, "message": "execution reverted"})

    def run(self, tx, params):
        """契約の試算：仮の owner から、本番と同じコードを置いた仮のアドレスへ。"""
        assert tx["from"] == u.DRY_OWNER and tx["gas"] == hex(u.SIM_GAS) and params[2] == u.sim_override()
        if tx["data"][2:10] == u.S_BID.hex():             # 本番の入口：同じ清算をして、keep を越えた分の割合を払う
            *a, (pool, weth, bps, keep) = decode(RUN_T[:-1] + ["(address,address,uint256,uint256)"], bytes.fromhex(tx["data"][10:]))
            assert pool == u.BID_POOLS[self.loan] and weth == u.WNATIVE.lower() and bps == u.BID_BPS
            n = len(self.sims)
            profit = int(self.run(dict(tx, data="0x" + (u.S_RUN + encode(RUN_T, [*a, keep])).hex()), params), 16)
            del self.sims[n:]
            return "0x" + encode(["uint256"], [profit - (profit - keep) * bps // 10_000]).hex()
        mp, borrower, seized, shares, route, min_profit = decode(RUN_T, bytes.fromhex(tx["data"][10:]))
        assert mp == (self.loan, self.coll, self.oracle, A(1), self.LLTV) and borrower == self.user
        assert (seized == 0) != (shares == 0) and route and route[-1][2].lower() == self.loan and all(h[1] == 0 for h in route)
        self.sims.append((seized, shares, tuple(h[0].lower() for h in route), min_profit))
        lif = u.lif_of(self.LLTV)
        if self.revert_all:
            raise u.RpcError({"code": 3, "message": "execution reverted: position is healthy"})
        if seized:
            repaid = int(seized * self.PRICE // 10 ** 36 / lif)
        else:
            repaid, seized = self.borrowed, int(self.borrowed * lif * 10 ** 36 / self.PRICE)
        got = seized * self.PRICE // 10 ** 36 * self.sell_pct[route[0][0].lower()] // 100
        if seized > self.max_seize or got < repaid:
            raise u.RpcError({"code": 3, "message": "execution reverted", "data": "0x" + u.sel("SwapShort(uint256,uint256)").hex() + "00" * 64})
        if got - repaid < min_profit:
            raise u.RpcError({"code": 3, "message": "execution reverted", "data": "0x" + u.sel("NotEnoughProfit(uint256,uint256)").hex() + "00" * 64})
        return "0x" + encode(["uint256"], [got - repaid]).hex()

    def rpc(self, method, params, timeout=20):
        self.methods.append(method)
        if method == "eth_blockNumber":
            return hex(self.head)
        if method == "eth_gasPrice":
            return hex(10 ** 7)      # 0.01 gwei
        if method == "eth_getLogs":
            f = params[0]
            assert f["address"] == u.MORPHO and f["topics"] == [u.T_LIQ]
            lo, hi = int(f["fromBlock"], 16), int(f["toBlock"], 16)
            assert hi <= self.head - u.LOG_LAG and hi - lo < u.LOG_CHUNK
            return [lg for lg in self.logs_extra if lo <= int(lg["blockNumber"], 16) <= hi]
        if method == "eth_estimateGas":
            assert params[2] == u.sim_override() and params[0]["to"] == u.DRY_ADDR and params[0]["from"] == u.DRY_OWNER
            return hex(self.gas)
        if method == "eth_call":
            tx = params[0]
            to, data = tx["to"].lower(), bytes.fromhex(tx["data"][2:])
            if to == u.MULTICALL3.lower():
                _, calls = decode(["bool", "(address,bytes)[]"], data[4:])
                out = []
                for t, d in calls:
                    try:
                        out.append((True, self.one(t, d)))
                    except u.RpcError:
                        out.append((False, b""))
                return "0x" + encode(["(bool,bytes)[]"], [out]).hex()
            if to == u.DRY_ADDR.lower():
                assert data[:4] in (u.S_RUN, u.S_BID)
                return self.run(tx, params)
            return "0x" + self.one(to, data).hex()
        raise AssertionError(method)


def _patch(monkeypatch, ch):
    monkeypatch.setattr(u, "rpc", ch.rpc)
    monkeypatch.setattr(u, "api", ch.api)


def test_find_routes_direct_then_two_hop(monkeypatch):
    ch = FakeChain()
    _patch(monkeypatch, ch)
    st = {}
    r = u.find_routes(st, ch.coll, ch.loan, 1000.0)
    assert r == [[(A(0x7001), 0, ch.loan)], [(A(0x7002), 0, u.WNATIVE.lower()), (A(0x9001), 0, ch.loan)]]
    n = len(ch.methods)
    assert u.find_routes(st, ch.coll, ch.loan, 1100.0) == r and len(ch.methods) == n      # 1 時間は覚えている
    assert u.find_routes({}, ch.loan, ch.loan, 0.0) == [[]]                               # 担保 = 借入なら空のルート
    ch.depth[A(0x7001)] = 0                                                                # 空のプールは使わない
    assert u.find_routes({}, ch.coll, ch.loan, 0.0) == [[(A(0x7002), 0, u.WNATIVE.lower()), (A(0x9001), 0, ch.loan)]]


def test_third_deepest_last_pool_is_kept(monkeypatch):
    """12-24：WETH/USDT 0.05% は残高では 3 番目で、先頭 2 本で切ると外れていた（0xf7de8a の清算で 239 → 358 USDT）。"""
    ch = FakeChain()
    _patch(monkeypatch, ch)
    weth = u.WNATIVE.lower()
    ch.pools.update({(weth, ch.loan, 3000): A(0x9002), (weth, ch.loan, 100): A(0x9003), (weth, ch.loan, 10000): A(0x9004)})
    ch.depth.update({A(0x9002): 10 ** 14, A(0x9003): 10 ** 12, A(0x9004): 10 ** 11})
    r = u.find_routes({}, ch.coll, ch.loan, 0.0)
    assert [x[1][0] for x in r if len(x) == 2] == [A(0x9002), A(0x9001), A(0x9003)]      # 深い順に 3 本。4 本目は入らない
    assert len(r) <= u.MAX_ROUTES_BATCH


def test_btc_collateral_gets_three_hop_routes(monkeypatch):
    """12-23：cbBTC → WBTC → WETH か USDT → USDC。WBTC → USDC の直しか深くなければ、2 段は 0.3% の手数料を払う。"""
    wbtc, cb, weth, usdc, usdt = u.WIDE_MIDS[0].lower(), u.WIDE_MIDS[1].lower(), u.WNATIVE.lower(), u.USDC.lower(), u.MIDS[2].lower()
    pools = {(cb, wbtc, 100): A(1), (wbtc, usdc, 3000): A(2), (wbtc, weth, 500): A(3), (weth, usdc, 500): A(4), (wbtc, usdt, 500): A(5), (usdt, usdc, 100): A(6)}

    def mc(calls, *a, **k):
        out = []
        for to, d in calls:
            if d[:4] == u.S_V3POOL:
                x, y, f = decode(["address", "address", "uint24"], d[4:])
                out.append((True, encode(["address"], [pools.get((x, y, f), u.ZERO)])))
            else:
                out.append((True, encode(["uint256"], [10 ** 18 if d[:4] == u.S_BALANCE else 0])))
        return out
    monkeypatch.setattr(u, "multicall", mc)
    r = u.find_routes({}, cb, usdc, 0.0)
    assert r[0] == [(A(1), 0, wbtc), (A(2), 0, usdc)]                                     # 前からの 2 段が先
    assert [(A(1), 0, wbtc), (A(3), 0, weth), (A(4), 0, usdc)] in r and [(A(1), 0, wbtc), (A(5), 0, usdt), (A(6), 0, usdc)] in r
    assert max(map(len, r)) == 3 and all(len(x) < 3 for x in u.find_routes({}, wbtc, usdc, 0.0))


def after_bid(profit, gas_usd):
    keep = gas_usd * 1.5
    return keep + (profit - keep) * (1 - u.BID_BPS / 10_000)


def test_step_counts_callback_liquidation_once(monkeypatch):
    ch = FakeChain()
    _patch(monkeypatch, ch)
    st = {}
    r = u.step(st)
    assert r["errors"] == 0, r
    assert r["watching"] == 1 and r["liquidatable"] == 1 and r["opportunities"] == 1
    assert r["sim_positive_step"] == 1 and r["positive"] == 1 and len(r["intents"]) == 1
    it = r["intents"][0]
    assert it["chain"] == "ethereum" and it["data"].startswith("0x" + u.S_BID.hex()) and "純益" in it["why"]
    gas_usd = (400_000 + u.BID_GAS) * 10 ** 7 / 1e18 * 3000
    keep = decode(RUN_T[:-1] + ["(address,address,uint256,uint256)"], bytes.fromhex(it["data"][10:]))[5][3]
    assert keep == pytest.approx(gas_usd * 1.5 * 1e6, abs=2)                                                  # 払った後に残す下限：ガス代の 1.5 倍
    lif = u.lif_of(ch.LLTV)
    # 借入 90 を全部返す：担保 90 × 倍率 を直のプール（オラクルと同じ値）で売る → 利益 90 ×（倍率 − 1）。そこから下限を越えた分の 85% を払い、ガス代を引く
    want = after_bid(90 * (lif - 1), gas_usd) - gas_usd
    assert r["est_net_usd"] == pytest.approx(want, abs=1e-3) and r["native_usd"] == pytest.approx(3000, rel=1e-6)
    c = r["candidates"][0]
    assert c["result"] == "sim_ok" and c["size"] == "full" and c["hops"] == 1 and c["gas_src"] == "estimate"
    assert c["calldata"]["selector"] == "0x" + u.S_BID.hex() and c["bid_usd"] == pytest.approx(90 * (lif - 1) - want - gas_usd, abs=1e-3)
    assert int(c["profit_loan"]) == pytest.approx(90e6 * (lif - 1), rel=1e-6)
    # 2 つのルートを両方試し（全部返す形：seized 0・shares あり）、最低利益は 1
    assert [s[:2] + s[3:] for s in ch.sims] == [(0, 90 * 10 ** 12, 1)] * 2 and {len(s[2]) for s in ch.sims} == {1, 2}
    assert not any("send" in m.lower() or "sign" in m.lower() for m in ch.methods)
    json.dumps(r), json.dumps(st)
    # 2 回目：同じ借り手の同じ機会は数え直さない
    ch.head += 100
    r2 = u.step(st)
    assert r2["sim_positive_step"] == 0 and r2["est_net_usd"] == 0.0 and r2["sim_positive_now"] == 1 and r2["open_episodes"] == 1
    # まねた相手が清算した（こちらが試算でプラスを見た後のブロック）→ won_race
    ch.head += 100
    ch.logs_extra = [_liq_log(ch.head - 10, ch.market, ch.user, u.EARNERS[0])]
    ch.borrowed = 0
    r3 = u.step(st)
    assert r3["race"] == {"won_race": 1, "lost_race": 0, "unknown": 0} and r3["earner_seen"] == 1 and r3["open_episodes"] == 0
    assert r3["fail_kind"] == {"no_opportunity": 1}


def test_too_big_for_pool_falls_back_to_smaller_size(monkeypatch):
    ch = FakeChain()
    ch.max_seize = ch.collateral // 4          # 全部は売り切れない。担保の 1/4 なら売れる
    _patch(monkeypatch, ch)
    r = u.step({})
    c = r["candidates"][0]
    assert c["result"] == "sim_ok" and c["size"] == "1/4" and r["sim_positive_step"] == 1
    assert r["revert_detail"] == {"sim_revert_swap": 2}
    lif = u.lif_of(ch.LLTV)
    seized_usd = ch.collateral // 4 * ch.PRICE // 10 ** 36 / 1e6
    gas_usd = (400_000 + u.BID_GAS) * 10 ** 7 / 1e18 * 3000
    assert r["est_net_usd"] == pytest.approx(after_bid(seized_usd * (1 - 1 / lif), gas_usd) - gas_usd, abs=1e-3)


def test_swap_short_everywhere_is_not_counted(monkeypatch):
    ch = FakeChain()
    ch.sell_pct = {A(0x7001): 90, A(0x7002): 90}       # 売値が返済に届かない
    _patch(monkeypatch, ch)
    r = u.step({})
    assert r["fail_kind"] == {"sim_revert_swap": 1} and r["sim_positive_step"] == 0 and r["est_net_usd"] == 0.0
    assert r["candidates"][0]["result"] == "sim_revert_swap" and r["skipped_positions"] == 0
    assert len(ch.sims) == 2 * (1 + len(u.SIZE_DIVS))


def test_unsellable_positions_are_skipped_for_hours(monkeypatch):
    """売り先の無い担保・売り切れない担保は長く飛ばす（数百ある売れない担保の上位だけを 15 分おきに見直し続けない）。"""
    ch = FakeChain()
    ch.sell_pct = {A(0x7001): 90, A(0x7002): 90}
    _patch(monkeypatch, ch)
    st = {}
    u.step(st)
    key = ch.user + ":" + ch.market
    left = st["skip"][key] - __import__("time").time()
    assert u.SKIP_LONG_SEC["sim_revert_swap"] - 5 < left <= u.SKIP_LONG_SEC["sim_revert_swap"] and left > u.SKIP_FAIL_SEC
    n = len(ch.sims)
    ch.head += 100
    r2 = u.step(st)
    assert len(ch.sims) == n and r2["skipped_positions"] == 1 and r2["fail_kind"] == {"no_opportunity": 1}
    ch3 = FakeChain()
    ch3.pools = {(u.WNATIVE.lower(), ch3.loan, 500): A(0x9001)}
    _patch(monkeypatch, ch3)
    st3 = {}
    u.step(st3)
    assert st3["skip"][key] - __import__("time").time() > u.SKIP_LONG_SEC["no_route"] - 5


def test_no_route_and_protocol_revert_and_lost_race(monkeypatch):
    ch = FakeChain()
    ch.pools = {(u.WNATIVE.lower(), ch.loan, 500): A(0x9001)}      # 担保を売れるプールが無い
    _patch(monkeypatch, ch)
    r = u.step({})
    assert r["fail_kind"] == {"no_route": 1} and r["opportunities"] == 0 and ch.sims == []
    # 12-19 13:58：売り場の無かった担保は成績に残る（担保・理由・回数・借金・清算報酬の見込み）
    assert len(r["unsold_colls"]) == 1 and r["unsold_colls"][0][:3] == [ch.coll, "no_route", 1] and r["unsold_colls"][0][4] > 0
    ch2 = FakeChain()
    ch2.revert_all = True
    _patch(monkeypatch, ch2)
    st = {}
    r2 = u.step(st)
    assert r2["fail_kind"] == {"sim_revert_protocol": 1} and r2["sim_positive_step"] == 0
    ch2.head += 50
    ch2.logs_extra = [_liq_log(ch2.head - 5, ch2.market, ch2.user, A(0x51)), _liq_log(ch2.head - 4, ch2.market, A(0xFEED), A(0x51))]
    r3 = u.step(st)
    assert r3["race"] == {"won_race": 0, "lost_race": 1, "unknown": 1} and r3["fail_kind"].get("race_lost") == 1
    assert r3["skipped_positions"] == 1


def test_gas_makes_it_negative_and_dust_and_api_down(monkeypatch):
    ch = FakeChain()
    ch.gas = 200_000_000       # 6 ドルのガス > 3.9 ドルの利益
    _patch(monkeypatch, ch)
    r = u.step({})
    assert r["sim_positive_step"] == 0 and r["est_net_usd"] == 0.0 and r["fail_kind"] == {"sim_negative": 1}
    assert r["candidates"][0]["net_usd"] < 0
    ch2 = FakeChain()
    ch2.borrowed, ch2.collateral = 300_000, 16 * 10 ** 13     # 借入 0.3 ドル：塵
    _patch(monkeypatch, ch2)
    r2 = u.step({})
    assert r2["fail_kind"] == {"dust_skipped": 1} and r2["opportunities"] == 0 and ch2.sims == []
    ch3 = FakeChain()
    ch3.api_down = True
    _patch(monkeypatch, ch3)
    r3 = u.step({})
    assert r3["fail_kind"].get("rpc_denied") == 1 and r3["watching"] == 0 and r3["errors"] == 1


def test_rpc_retries_once_on_connection_reset(monkeypatch):
    n = {"c": 0}

    class R:
        def json(self):
            return {"result": "0x10"}

    def post(url, json=None, headers=None, timeout=None):
        n["c"] += 1
        assert url == u.RELAY and headers == {"X-QD-Caller": u.NAME}
        if n["c"] == 1:
            raise requests.ConnectionError("reset")
        return R()
    monkeypatch.setattr(u.SESSION, "post", post)
    assert u.rpc("eth_blockNumber", []) == "0x10" and n["c"] == 2


def test_log_range_refused_shrinks_chunk_and_catches_up(monkeypatch):
    """12-19 13:45：eth_getLogs の幅が 100 ブロックまでの提供元（logs_range_too_large）に当たっても、幅を狭めて他人の清算を読める。
    前は幅 10000 のまま毎回断られていた（成績表の rpc_range）。"""
    ch = FakeChain()
    _patch(monkeypatch, ch)
    widths = []
    inner = ch.rpc

    def rpc(method, params, timeout=20):
        if method == "eth_getLogs":
            w = int(params[0]["toBlock"], 16) - int(params[0]["fromBlock"], 16) + 1
            widths.append(w)
            if w > 100:
                raise u.RpcError({"code": -32602, "message": "logs_range_too_large; see https://example.invalid"})
            return []
        return inner(method, params, timeout)

    monkeypatch.setattr(u, "rpc", rpc)
    st = {"fwd": ch.head - 5000}      # 遅れて再開したとき
    kinds = []
    for _ in range(6):
        r = u.step(st)
        kinds.append(r["fail_kind"].get("rpc_range", 0))
    assert kinds[:3] == [1, 1, 1] and kinds[3:] == [0, 0, 0]      # 2000 → 500 → 125 → 100
    assert st["log_chunk"] == u.LOG_CHUNK_MIN == 100 and widths[-1] <= 100
    tip = ch.head - u.LOG_LAG
    assert st["fwd"] == tip + 1                                   # 先頭まで追いついた
    assert r["log_chunk"] == 100 and r["log_skipped"] == st["log_skipped"] > 0


def test_sim_budget_starts_after_reading(monkeypatch):
    """12-19 13:50：読み（API・ログ・multicall）に STEP_BUDGET_SEC を超える時間がかかっても、1 件目は必ず試算する。"""
    ch = FakeChain()
    _patch(monkeypatch, ch)
    clock = {"t": 1_000_000.0}
    inner = ch.rpc

    def rpc(method, params, timeout=20):
        clock["t"] += 30.0          # 中継の 1 呼び出しが 30 秒かかる（読みだけで上限 40 秒を超える）
        return inner(method, params, timeout)

    monkeypatch.setattr(u, "rpc", rpc)
    monkeypatch.setattr(u.time, "time", lambda: clock["t"])
    r = u.step({})
    assert r["read_sec"] > u.STEP_BUDGET_SEC
    assert r["opportunities"] == 1 and "budget_cut" not in r


def test_replay_uses_the_block_before_and_prices_the_liquidated_user(monkeypatch):
    """他人の清算を 1 つ前のブロックで試算し、そのあと最新のブロックに戻す。"""
    ch = FakeChain()
    _patch(monkeypatch, ch)
    seen, inner = set(), ch.rpc

    def rpc(method, params, timeout=20):
        if method == "eth_call":
            seen.add(params[1])
        return inner(method, params, timeout)
    monkeypatch.setattr(u, "rpc", rpc)
    st = {"loan_px": {ch.loan: [6, 1.0]}}
    lq = u.parse_liqs([_liq_log(ch.head - 3, ch.market, ch.user, A(0x51))])
    r = {}
    u.replay(st, lq, r)
    assert r["replay_cum"] == {"positive": 1} and r["replay_last"][0]["net_usd"] > 0
    assert hex(ch.head - 4) in seen and u.BLOCK == ["latest"]
    ch.borrowed = 0          # 1 つ前では清算できなかった
    u.replay(st, lq, r)
    assert r["replay_cum"] == {"positive": 1, "healthy_before": 1} and u.BLOCK == ["latest"]


def test_newly_unhealthy_borrower_goes_before_old_bad_debt(monkeypatch):
    ch = FakeChain()
    _patch(monkeypatch, ch)
    st = {}
    big = {"key": "old", "user": A(1), "market": ch.market, "mp": [ch.loan, ch.coll, ch.oracle, A(1), ch.LLTV], "borrowed": 10 ** 15, "shares": 1,
           "collateral": 1, "price": ch.PRICE, "lltv": ch.LLTV, "ldec": 6, "lpx": 1.0}
    new = dict(big, key="new", user=A(2), borrowed=90 * 10 ** 6)
    st["unhealthy"] = ["old"]
    order = []
    monkeypatch.setattr(u, "read_positions", lambda s, w: [dict(big), dict(new)])
    monkeypatch.setattr(u, "plan", lambda *a: order.append(a[0]) or {"full_repay": 0, "full": (0, 1), "cap": None})
    r = u.step(st)
    assert order == [90 * 10 ** 6, 10 ** 15] and r["new_unhealthy"] == 1


def test_profit_in_unknown_token_is_not_positive(monkeypatch):
    ch = FakeChain()
    _patch(monkeypatch, ch)
    monkeypatch.setattr(u, "CASH", set())
    r = u.step({})
    assert r["fail_kind"].get("loan_not_cash") == 1 and r["sim_positive_step"] == 0 and "intents" not in r


def test_near_liquidation_borrowers_are_read_apart_from_bad_debt(monkeypatch):
    """12-22：2,000 人の枠を不良債権が使い切り、健全度が 1 に近い借り手が見張りからあふれていた。"""
    seen = []

    def api(q, v):
        seen.append(q)
        near = "healthFactor_gte:0.95, healthFactor_lte:1.03," in q
        n = 1000 if "healthFactor_gte" not in q else 3
        return {"marketPositions": {"items": [{"user": {"address": "0x" + ("a" if near else "b") + format(i, "039x")}, "market": {
            "marketId": "0x" + "1" * 64, "lltv": "1", "loanAsset": {"address": u.USDC, "decimals": 6}, "collateralAsset": {"address": u.WNATIVE, "decimals": 18}},
            "state": {"borrowAssets": 1e6, "borrowAssetsUsd": 1.0}} for i in range(n)]}}
    monkeypatch.setattr(u, "api", api)
    st = {}
    w = u.refresh_watch(st)
    assert len(seen) == 2 and "healthFactor_gte" in seen[0] and "healthFactor_gte" not in seen[1]
    assert st["near_n"] == 3 and len(w) == 1003


def test_interest_makes_a_borrower_visible(monkeypatch):
    """12-22：値段が動かず利息だけで割れた借り手。更新の時の借入のままでは健全、いまの時刻までの利息を足すと割れ。数字は実際の清算（Base 0x6d87cdedda…）。"""
    last, at, rate, tba, tbs, bs, coll, price, lltv = (1797896476, 1797896500, 1950968044, 38283832801289, 36079170441177462321, 68290607631045,
                                                       153934240, 753190130000000000000000000000000000, 625 * 10 ** 15)
    m = "0x" + "ab" * 32
    now = [at]

    def fake(calls):
        out = []
        for to, d in calls:
            s = bytes(d[:4])
            v = {u.S_PARAMS: lambda: encode(["address"] * 4 + ["uint256"], [A(11), A(12), A(13), A(14), lltv]), u.S_MKT: lambda: encode(["uint256"] * 6, [0, 0, tba, tbs, last, 0]),
                 u.S_PRICE: lambda: encode(["uint256"], [price]), u.S_POS: lambda: encode(["uint256"] * 3, [0, bs, coll]), u.S_MC_TS: lambda: encode(["uint256"], [now[0]]),
                 u.S_RATE: lambda: encode(["uint256"], [rate])}[s]()
            assert s != u.S_RATE or (to == A(14) and len(d) == 4 + 32 * 11)
            out.append((True, v))
        return out
    monkeypatch.setattr(u, "multicall", fake)
    w, st = {"k": {"market": m, "user": A(7), "ldec": 6, "lpx": 1.0}}, {}
    assert [p["key"] for p in u.read_positions(st, w)] == ["k"] and st["interest"] == {"rates": 1, "markets": 1, "by_interest": 1}
    now[0] = last
    assert u.read_positions(st, w) == []
    now[0] = 0                                     # 時刻が読めないときは前と同じ見方
    assert u.read_positions(st, w) == []


def _base_test():
    """本番の Morpho の契約のテスト（偽の Morpho・プール・Multicall3 を anvil に置く道具）を借りる。"""
    import importlib.util
    from pathlib import Path
    s = importlib.util.spec_from_file_location("morpho_base_test_tools", Path(__file__).with_name("test_liq_morpho_base.py"))
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


base_t = _base_test()
env = base_t.env          # anvil と偽の契約


def solc_json(path):
    out = subprocess.run([base_t.SOLC if hasattr(base_t, "SOLC") else shutil.which("solc"), "--optimize", "--optimize-runs", "200", "--combined-json", "bin,bin-runtime", str(path)],
                         capture_output=True, text=True, check=True).stdout
    return {k.split(":")[-1]: v for k, v in json.loads(out)["contracts"].items()}


@base_t.need_evm
def test_runtime_matches_source():
    cut = lambda h: h[: -2 * (int(h[-4:], 16) + 2)]  # noqa: E731    # 末尾の metadata は比べない
    assert cut(u.RUNTIME[2:]) == cut(solc_json(UNITDIR / "live" / "Contract.sol")["MorphoLiquidator"]["bin-runtime"])


@base_t.need_evm
def test_wrapped_collateral_is_unwrapped_sold_and_repaid(env, monkeypatch):
    """dCOMP の形：担保は包みで、プールは中身にしか無い。清算 → ほどく → 売る → 返す が 1 取引で通り、利益は中身を直に売る形と同じ。何も残らない。"""
    url = env["url"]
    admin, other = base_t._rpc(url, "eth_accounts", [])[:2]

    def rpc(method, params, timeout=20):
        j = requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).json()
        if "error" in j:
            raise u.RpcError(j["error"])
        return j["result"]

    def deploy(code, types, args):
        h = rpc("eth_sendTransaction", [{"from": admin, "data": "0x" + code + encode(types, args).hex(), "gas": hex(6_000_000)}])
        for _ in range(200):
            r = rpc("eth_getTransactionReceipt", [h])
            if r:
                assert r["status"] == "0x1"
                return r["contractAddress"].lower()
            time.sleep(0.02)
        raise TimeoutError
    wrap = deploy(solc_json(UNITDIR / "contracts" / "test" / "Wrapped.sol")["Wrapped"]["bin"], ["address"], [env["coll"]])
    bot = deploy(solc_json(UNITDIR / "live" / "Contract.sol")["MorphoLiquidator"]["bin"], ["address", "address"], [admin, env["morpho"]])
    base_t._tx(url, admin, wrap, "mint(address,uint256)", ["address", "uint256"], [env["morpho"], 10 ** 24])
    base_t._tx(url, admin, env["coll"], "mint(address,uint256)", ["address", "uint256"], [wrap, 10 ** 24])
    monkeypatch.setattr(u, "rpc", rpc)
    monkeypatch.setattr(u, "MORPHO", env["morpho"])
    sell, un = (env["pool"], 0, env["loan"]), (wrap, 4, env["coll"])
    mp = lambda c: [env["loan"], c, "0x" + "22" * 20, "0x" + "33" * 20, 625 * 10 ** 15]  # noqa: E731
    want = u.simulate(mp(env["coll"]), A(0xBEEF), 100 * E18, 0, [sell])[0]
    got, data = u.simulate(mp(wrap), A(0xBEEF), 100 * E18, 0, [un, sell])
    assert got == want > 0
    for bad in ([(env["pool"], 4, env["coll"]), sell],              # 包みでない番地をほどかせない
                [(wrap, 4, env["loan"])],                           # 中身と違う受け取りを言わせない
                [sell]):                                            # ほどかずに売ろうとする
        with pytest.raises(u.RpcError):
            u.simulate(mp(wrap), A(0xBEEF), 100 * E18, 0, bad)
    bal = lambda t, w: int(rpc("eth_call", [{"to": t, "data": "0x" + (u.S_BALANCE + encode(["address"], [w])).hex()}, "latest"]), 16)  # noqa: E731
    send = lambda frm, d: base_t._rpc(url, "eth_call", [{"from": frm, "to": bot, "data": "0x" + d.hex(), "gas": hex(3_000_000)}, "latest"])  # noqa: E731
    with pytest.raises(Exception):
        send(other, data)                                           # owner 以外は呼べない
    snap = rpc("evm_snapshot", [])
    b0 = bal(env["loan"], admin)
    h = rpc("eth_sendTransaction", [{"from": admin, "to": bot, "data": "0x" + data.hex(), "gas": hex(3_000_000)}])
    for _ in range(200):
        r = rpc("eth_getTransactionReceipt", [h])
        if r:
            break
        time.sleep(0.02)
    assert r["status"] == "0x1" and bal(env["loan"], admin) - b0 == want
    assert bal(wrap, bot) == bal(env["coll"], bot) == bal(env["loan"], bot) == 0
    rpc("evm_revert", [snap])
    base_t._tx(url, admin, wrap, "setCut(uint256)", ["uint256"], [50 * E18])      # 包みが半分しか返さなければ、返済に届かず全部取り消し
    with pytest.raises(u.RpcError) as e:
        u.simulate(mp(wrap), A(0xBEEF), 100 * E18, 0, [un, sell])
    assert u.revert_kind(e.value) == "sim_revert_swap"


@base_t.need_evm
def test_bid_pays_the_builder_only_from_profit(env, monkeypatch):
    """利益の 85%（下限を越えた分）が ETH で block.coinbase に届き、残りは全部 owner へ。下限に届かなければ、作り手にも 1 wei も渡らない。"""
    url = env["url"]
    admin, other = base_t._rpc(url, "eth_accounts", [])[:2]
    rpc = lambda m, p: base_t._rpc(url, m, p)  # noqa: E731
    dep = lambda code, types=(), args=(): base_t._receipt(url, rpc("eth_sendTransaction", [{"from": admin, "data": "0x" + code + encode(list(types), list(args)).hex(),  # noqa: E731
                                                                                         "gas": hex(6_000_000)}]))["contractAddress"].lower()
    arts = solc_json(UNITDIR / "contracts" / "test" / "Wrapped.sol")
    weth = dep(arts["WethMock"]["bin"])
    bot = dep(solc_json(UNITDIR / "live" / "Contract.sol")["MorphoLiquidator"]["bin"], ["address", "address"], [admin, env["morpho"]])
    pool = base_t._deploy(url, admin, "MockCLPool", ["address", "address", "uint256", "uint256"], [env["loan"], weth, 1, 2000]).lower()
    base_t._tx(url, admin, weth, "mint(address,uint256)", ["address", "uint256"], [pool, 100 * E18])
    base_t._receipt(url, rpc("eth_sendTransaction", [{"from": admin, "to": weth, "value": hex(50 * E18)}]))
    miner = "0x" + "c0" * 20
    rpc("anvil_setCoinbase", [miner])
    monkeypatch.setattr(u, "WNATIVE", weth)
    monkeypatch.setattr(u, "BID_POOLS", {env["loan"].lower(): pool})
    mp = [env["loan"], env["coll"], "0x" + "22" * 20, "0x" + "33" * 20, 625 * 10 ** 15]
    route, profit = [(env["pool"], 0, env["loan"])], 100 * E18 - 100 * E18 * 10_000 // 10_500
    bal = lambda t, w: int(rpc("eth_call", [{"to": t, "data": "0x" + (u.S_BALANCE + encode(["address"], [w])).hex()}, "latest"]), 16)  # noqa: E731
    eth = lambda w: int(rpc("eth_getBalance", [w, "latest"]), 16)  # noqa: E731

    def send(data, frm=admin):
        return base_t._receipt(url, rpc("eth_sendTransaction", [{"from": frm, "to": bot, "data": "0x" + data.hex(), "gas": hex(3_000_000), "maxPriorityFeePerGas": "0x0",
                                                              "maxFeePerGas": hex(10 ** 10)}]))
    b0, m0, keep = bal(env["loan"], admin), eth(miner), E18 // 10
    for bad, who in ((u.bid_data(mp, A(0xBEEF), 100 * E18, 0, route, profit + 1), admin), (u.bid_data(mp, A(0xBEEF), 100 * E18, 0, route, keep), other)):
        assert send(bad, who)["status"] == "0x0" and eth(miner) == m0 and bal(env["loan"], admin) == b0      # 下限に届かない・owner 以外 → 何も起きない
    assert send(u.bid_data(mp, A(0xBEEF), 100 * E18, 0, route, keep))["status"] == "0x1"
    paid = (profit - keep) * u.BID_BPS // 10_000
    assert eth(miner) - m0 == paid // 2000 > 0 and bal(env["loan"], admin) - b0 == profit - paid >= keep
    assert bal(env["loan"], bot) == bal(weth, bot) == bal(env["coll"], bot) == eth(bot) == 0
    b1, m1 = bal(env["loan"], admin), eth(miner)
    assert send(u.bid_data(mp, A(0xBEEF), 100 * E18, 0, route, profit))["status"] == "0x1"                   # 利益が下限ちょうど → 払いは 0
    assert eth(miner) == m1 and bal(env["loan"], admin) - b1 == profit
    monkeypatch.setattr(u, "BID_BPS", 9901)
    assert send(u.bid_data(mp, A(0xBEEF), 100 * E18, 0, route, keep))["status"] == "0x0"                     # 99% を越える払いは契約が断る


def test_wrapped_routes_and_dollar_sizes(monkeypatch):
    """包みの担保は「ほどく → 中身の道」。大口は、借金の 1/100 より小さいドル建ての額も試す。小口の試し方は前のまま。"""
    ch = FakeChain()
    _patch(monkeypatch, ch)
    w = A(0xD0C0)
    monkeypatch.setattr(u, "WRAPPED", {w: ch.coll})
    inner = u.find_routes({}, ch.coll, ch.loan, 0.0)
    assert u.find_routes({}, w, ch.loan, 0.0) == [[(w, 4, ch.coll)] + r for r in inner] and max(map(len, inner)) == 2
    assert u.find_routes({}, w, ch.coll, 0.0) == [[(w, 4, ch.coll)]]
    asked = []

    def probe(p, trials):
        asked.append([t[1:3] for t in trials])
        return {}, {}, 1
    monkeypatch.setattr(u, "probe", probe)
    p = {"mp": [ch.loan, ch.coll, A(1), A(2), 625 * 10 ** 15], "user": A(5), "borrowed": 15_000_000 * 10 ** 6, "shares": 15 * E18, "collateral": 2_000_000 * E18,
         "price": 12 * 10 ** 24, "lltv": 625 * 10 ** 15, "ldec": 6, "lpx": 1.0}
    u.best_batch(p, inner)
    assert asked[0] == [(0, 10 ** 16)] * 2                                        # 道は 1 万ドル分で比べる
    assert {(0, v * 10 ** 12) for v in (5_000, 15_000, 40_000, 100_000)} <= set(asked[1])
    asked.clear()
    u.best_batch(dict(p, borrowed=5_000 * 10 ** 6), inner)
    assert asked[0] == [(0, 15 * E18 // 50)] * 2 and len(asked[1]) == 2 * (1 + len(u.SIZE_DIVS) + len(u.SHARE_DIVS))
    c = "0x91d14789071e5e195ffc9f745348736677de3292"
    assert load().WRAPPED == {c: "0xc00e94cb662c3520282e6f5717214004a7f26888"}


@base_t.need_evm
def test_probe_on_real_contract_finds_the_sixth_route(env, monkeypatch):
    """12-23：良い道が 6 本目より後でも見つける。利益は本物の契約の 1 件ずつの試算と同じで、チェーンの上は何も変わらない。"""
    admin = base_t._rpc(env["url"], "eth_accounts", [])[0]
    mc = base_t._deploy(env["url"], admin, "MockMulticall")

    def rpc(method, params, timeout=20):
        j = __import__("requests").post(env["url"], json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).json()
        if "error" in j:
            raise u.RpcError(j["error"])
        return j["result"]
    monkeypatch.setattr(u, "rpc", rpc)
    monkeypatch.setattr(u, "MORPHO", env["morpho"])
    monkeypatch.setattr(u, "MULTICALL3", mc)
    good, dead = [(env["pool"], 0, env["loan"])], [("0x" + "66" * 20, 0, env["loan"])]
    p = {"mp": [env["loan"], env["coll"], "0x" + "22" * 20, "0x" + "33" * 20, 86 * E18 // 100], "user": A(0xBEEF), "borrowed": 190 * E18, "shares": 190 * E18,
         "collateral": 200 * E18, "price": 10 ** 36, "lltv": 86 * E18 // 100}
    routes = [dead] * 9 + [good]
    head = rpc("eth_blockNumber", [])
    assert u.best_one(p, routes[:u.MAX_ROUTES])[0] is None                 # 前の形：5 本で打ち切って見つからない
    best, kinds = u.best_sim(p, routes)
    assert best["route"] == good and best["size"] == "full" and kinds
    assert best["profit"] == u.simulate(p["mp"], p["user"], best["seized"], best["shares"], good)[0] > 0
    assert rpc("eth_blockNumber", []) == head


def test_probe_splits_when_gas_is_refused_and_falls_back(monkeypatch):
    p = {"mp": [A(1), A(2), A(3), A(4), 86 * E18 // 100], "user": A(5), "borrowed": 100, "shares": 1000, "collateral": 1000, "price": 10 ** 36, "lltv": 86 * E18 // 100}
    sizes = []

    def call(to, data, frm=None, override=None, gas=None):
        n = len(decode(["bool", "(address,bytes)[]"], data[4:])[1])
        sizes.append(n)
        if n > 2:
            raise u.RpcError({"code": -32000, "message": "out of gas: gas required exceeds: 10000000"})
        return encode(["(bool,bytes)[]"], [[(False, u.S_NEP + encode(["uint256", "uint256"], [7, u.NO_PROFIT]))] * n])
    monkeypatch.setattr(u, "call", call)
    got, _, answered = u.probe(p, [([(A(9), 0, A(1))], 0, 5)] * 6)
    assert answered == 6 and set(got.values()) == {7} and max(sizes) == 6
    monkeypatch.setattr(u, "call", lambda *a, **k: (_ for _ in ()).throw(u.RpcError({"code": -32602, "message": "state override not supported"})))
    monkeypatch.setattr(u, "best_one", lambda p, rs: ("old", len(rs)))
    assert u.best_sim(p, [[(A(9), 0, A(1))]] * 12) == ("old", u.MAX_ROUTES)


def test_fresh_borrower_is_retried_but_old_one_is_skipped(monkeypatch):
    """割れたばかりの大きい人は、売り切れなくても次の回にまた試す。起動の時点で割れていた人は前のまま長く飛ばす。"""
    ch = FakeChain()
    ch.sell_pct = {A(0x7001): 90, A(0x7002): 90}
    ch.borrowed, ch.collateral = 9000 * 10 ** 6, 5 * E18
    _patch(monkeypatch, ch)
    key = ch.user + ":" + ch.market
    st = {"unhealthy": []}
    u.step(st)
    assert key not in st["skip"]
    n = len(ch.sims)
    ch.head += 1
    r = u.step(st)
    assert len(ch.sims) > n and r["skipped_positions"] == 0
    st2 = {}
    u.step(st2)
    assert key in st2["skip"]
