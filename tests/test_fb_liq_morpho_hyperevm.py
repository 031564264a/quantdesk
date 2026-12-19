"""bots/fb_liq_morpho_hyperevm のテスト（fb_liq_morpho_arb のテストの写し。工場を相手のプールから読む・HYPE の価格を足した）（ネットワークなし。rpc・api を手元のにせものに差し替える）。

確かめること：本番と同じ契約のコードを仮のアドレスに置いて liquidate を eth_call していること（owner・Morpho の slot、ガス上限、入口の関数番号）、
ルート探し（直のプールと 2 段）、売り切れないときに小さく取る形へ下げること、利益は借入の資産で数えること、依頼（intents）を出さないこと。
"""
import importlib.util
import json
import sys
from pathlib import Path

import pytest
import requests
from eth_abi import decode, encode

UNIT = "fb_liq_morpho_hyperevm"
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


FAC = A(0xFAC70)                       # にせの工場（相手のプールの factory() が返す）
FAC2 = A(0xFAC71)                      # 2 つ目の取引所の工場
EV_T0, EV_T1, EV_FEE = A(0xE001), A(0xE002), 3000


def test_gate_and_manifest():
    from agents_ds.builder import check_code
    src = (UNITDIR / "unit.py").read_text(encoding="utf-8")
    assert check_code(src) == []
    assert 30 <= u.INTERVAL_SEC <= 120 and u.ENABLED is True and u.NAME == UNIT
    assert u.RELAY == "http://127.0.0.1:8545/paper/" + u.CHAIN and u.CHAIN_ID == 999
    man = (UNITDIR / "manifest.yaml").read_text(encoding="utf-8")
    for key in ("name: " + UNIT, "type:", "template:", "earner_evidence:", "chain: " + u.CHAIN):
        assert key in man
    assert all(e in man for e in u.EARNERS) and u.EVIDENCE_TX in man and u.MORPHO in man and u.EARNER_CONTRACT in man
    # この単位は本番用の契約を付けない・依頼（intents）も出さない
    assert not (UNITDIR / "live").exists() and "intents" not in src.split('"""', 2)[2]
    assert u.S_LIQUIDATE.hex() == "d8eabcb8"


def test_runtime_is_the_live_contract_and_has_the_entry():
    art = json.loads((ROOT / "live" / "bots" / "liq_morpho_base" / "MorphoLiquidator.json").read_text(encoding="utf-8"))
    assert u.RUNTIME == art["deployedBytecode"]                 # 本番の liq_morpho_base と同じコード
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


def test_min_profit_floor_is_gas_based():
    # 利益 1.00（6 桁）・ガス 0.20 ドル → 半分 0.50 とガスの 1.5 倍 0.30 の大きい方
    assert u.min_profit_for(1_000_000, 0.20, 1.0, 6) == 500_000
    # 利益 0.40・ガス 0.20 ドル → ガスの 1.5 倍 0.30（半分の 0.20 ではない）
    assert u.min_profit_for(400_000, 0.20, 1.0, 6) == 300_000
    # 試算の利益は超えない
    assert u.min_profit_for(100_000, 0.20, 1.0, 6) == 100_000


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
        self.venue_pools = {u.EVIDENCE_POOLS[0].lower(): FAC}     # 相手 1 のプールだけが工場を答える
        self.factory_says = u.EVIDENCE_POOLS[0].lower()            # 工場の getPool が返すプール（一致すれば信じる）
        self.pools2 = {}                                           # 2 つ目の取引所のプール（venue_pools に 2 つ目を足したときだけ使う）

    def api(self, query, variables):
        assert variables == {"c": [u.CHAIN_ID]} and "healthFactor_lte:1.02" in query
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
        if to in self.venue_pools:                 # 相手のプール：工場・通貨・手数料
            if s == u.S_FACTORY:
                return encode(["address"], [self.venue_pools[to]])
            if to == u.EVIDENCE_POOLS[1].lower() and s in (u.S_TOKEN0, u.S_TOKEN1, u.S_FEE):     # 2 つ目の取引所のプール
                return encode(["address" if s != u.S_FEE else "uint256"], [{u.S_TOKEN0: EV_T0, u.S_TOKEN1: EV_T1, u.S_FEE: 500}[s]])
            if s == u.S_TOKEN0:
                return encode(["address"], [EV_T0])
            if s == u.S_TOKEN1:
                return encode(["address"], [EV_T1])
            if s == u.S_FEE:
                return encode(["uint256"], [EV_FEE])
        if to == FAC2 and s == u.S_V3POOL:           # 2 つ目の取引所（工場）
            a, b, fee = decode(["address", "address", "uint24"], arg)
            if {a.lower(), b.lower()} == {EV_T0, EV_T1} and fee == 500:
                return encode(["address"], [u.EVIDENCE_POOLS[1].lower()])
            p = self.pools2.get((a.lower(), b.lower(), fee)) or self.pools2.get((b.lower(), a.lower(), fee))
            return encode(["address"], [p or u.ZERO])
        if to == FAC and s == u.S_V3POOL:
            a, b, fee = decode(["address", "address", "uint24"], arg)
            if {a.lower(), b.lower()} == {EV_T0, EV_T1} and fee == EV_FEE:
                return encode(["address"], [self.factory_says])
            p = self.pools.get((a.lower(), b.lower(), fee)) or self.pools.get((b.lower(), a.lower(), fee))
            return encode(["address"], [p or u.ZERO])
        if s == u.S_BALANCE:
            return encode(["uint256"], [self.depth.get(decode(["address"], arg)[0].lower(), 0)])
        raise u.RpcError({"code": 3, "message": "execution reverted"})

    def run(self, tx, params):
        """契約の試算：仮の owner から、本番と同じコードを置いた仮のアドレスへ。"""
        assert tx["from"] == u.DRY_OWNER and tx["gas"] == hex(u.SIM_GAS) and params[2] == u.sim_override()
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
                assert data[:4] == u.S_RUN
                return self.run(tx, params)
            return "0x" + self.one(to, data).hex()
        raise AssertionError(method)


def _patch(monkeypatch, ch):
    monkeypatch.setattr(u, "rpc", ch.rpc)
    monkeypatch.setattr(u, "api", ch.api)
    monkeypatch.setattr(u, "price_fetch", lambda: 3000.0)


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


def test_step_counts_callback_liquidation_once(monkeypatch):
    ch = FakeChain()
    _patch(monkeypatch, ch)
    st = {}
    r = u.step(st)
    assert r["errors"] == 0, r
    assert r["watching"] == 1 and r["liquidatable"] == 1 and r["opportunities"] == 1
    assert r["sim_positive_step"] == 1 and r["positive"] == 1 and "intents" not in r
    lif = u.lif_of(ch.LLTV)
    # 借入 90 を全部返す：担保 90 × 倍率 を直のプール（オラクルと同じ値）で売る → 利益 90 ×（倍率 − 1）。ガス 400,000 × 0.01 gwei × 3000 ＋ L1 の分
    want = 90 * (lif - 1) - 0.012 - u.L1_FEE_USD
    assert r["est_net_usd"] == pytest.approx(want, abs=1e-3) and r["native_usd"] == pytest.approx(3000, rel=1e-6)
    c = r["candidates"][0]
    assert c["result"] == "sim_ok" and c["size"] == "full" and c["hops"] == 1 and c["gas_src"] == "estimate"
    assert c["calldata"]["selector"] == "0x" + u.S_RUN.hex()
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
    assert r["est_net_usd"] == pytest.approx(seized_usd * (1 - 1 / lif) - 0.012 - u.L1_FEE_USD, abs=1e-3)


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


def test_collateral_is_blocked_after_repeated_swap_short(monkeypatch):
    """12-19 17:50：同じ担保が COLL_BLOCK_AFTER 人続けて売り切れなければ、その担保の残りの借り手は試算しない（ほかの市場に枠を回す）。"""
    ch = FakeChain()
    ch.sell_pct = {A(0x7001): 90, A(0x7002): 90}
    _patch(monkeypatch, ch)
    st = {"unsold": {ch.coll: {"n": u.COLL_BLOCK_AFTER - 1, "kind": "sim_revert_swap", "debt_usd": 1.0, "potential_usd": 1.0}}}
    r = u.step(st)
    assert r["fail_kind"] == {"sim_revert_swap": 1} and st["unsold"][ch.coll]["n"] == u.COLL_BLOCK_AFTER
    left = st["coll_block"][ch.coll] - __import__("time").time()
    assert u.SKIP_LONG_SEC["sim_revert_swap"] - 5 < left <= u.SKIP_LONG_SEC["sim_revert_swap"]
    # 同じ担保の別の借り手（飛ばす表に無い）も、担保が止まっている間は試算しない
    st["skip"] = {}
    n = len(ch.sims)
    ch.head += 100
    r2 = u.step(st)
    assert len(ch.sims) == n and r2["coll_blocked_positions"] == 1 and r2["fail_kind"] == {"no_opportunity": 1}
    # 止める時間が過ぎたらまた試す
    st["coll_block"][ch.coll] = 1
    st["skip"] = {}
    ch.head += 100
    u.step(st)
    assert len(ch.sims) > n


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
    st = {}
    kinds = []
    for _ in range(6):
        r = u.step(st)
        kinds.append(r["fail_kind"].get("rpc_range", 0))
    assert kinds[:4] == [1, 1, 1, 1] and kinds[4:] == [0, 0]      # 10000 → 2500 → 625 → 156 → 100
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


def test_factory_is_read_from_the_earner_pool_and_distrusted_when_it_disagrees(monkeypatch):
    """工場のアドレスは書かない：相手のプールの factory() を読み、工場の getPool が同じプールを返すときだけ使う。"""
    ch = FakeChain()
    _patch(monkeypatch, ch)
    st = {}
    assert u.load_factory(st, 1000.0) == FAC and st["factory"]["pools"] == [u.EVIDENCE_POOLS[0].lower()]
    n = len(ch.methods)
    assert u.load_factory(st, 2000.0) == FAC and len(ch.methods) == n         # 6 時間は覚えている
    # 工場が別のプールを返す（形の違う取引所）→ 信じない・ルートなし・理由は market_config_bad
    ch2 = FakeChain()
    ch2.factory_says = A(0xDEAD)
    _patch(monkeypatch, ch2)
    st2 = {}
    assert u.load_factory(st2, 1000.0) == "" and u.find_routes(st2, ch2.coll, ch2.loan, 1000.0) == []
    r = u.step({})
    assert r["fail_kind"].get("market_config_bad") == 1 and r["sim_positive_step"] == 0 and r["est_net_usd"] == 0.0
    assert r["factory"] == "" and ch2.sims == []


def test_native_price_keeps_last_value_when_the_price_api_is_down(monkeypatch):
    st = {}
    monkeypatch.setattr(u, "price_fetch", lambda: 63.2)
    assert u.native_price(st, 0.0) == 63.2
    monkeypatch.setattr(u, "price_fetch", lambda: (_ for _ in ()).throw(RuntimeError("down")))
    assert u.native_price(st, 1000.0) == 63.2            # 取れなければ前の値
    assert u.native_price({}, 0.0) == 0.0                # 1 度も取れていなければ 0（試算は price_unreliable で数えない）
    assert u.L1_FEE_USD == 0.0 and u.PRICE_KEY == "coingecko:hyperliquid"


def test_two_venues_are_both_used_for_routes(monkeypatch):
    """相手 1 のプールと Euler の相手のプールで取引所が違えば、両方の工場からルートを探す。"""
    ch = FakeChain()
    ch.venue_pools[u.EVIDENCE_POOLS[1].lower()] = FAC2
    ch.pools = {(u.WNATIVE.lower(), ch.loan, 500): A(0x9001)}           # 1 つ目の取引所には担保のプールが無い
    ch.pools2 = {(ch.coll, ch.loan, 100): A(0x7001)}                     # 2 つ目にだけある
    _patch(monkeypatch, ch)
    st = {}
    assert u.load_factory(st, 0.0) in (FAC, FAC2) and sorted(st["factory"]["all"]) == sorted([FAC, FAC2])
    assert st["factory"]["fees"] == [3000, 500] or sorted(st["factory"]["fees"]) == [500, 3000]
    assert u.find_routes(st, ch.coll, ch.loan, 0.0) == [[(A(0x7001), 0, ch.loan)]]
    r = u.step({})
    assert r["sim_positive_step"] == 1 and sorted(r["factories"]) == sorted([FAC, FAC2])
