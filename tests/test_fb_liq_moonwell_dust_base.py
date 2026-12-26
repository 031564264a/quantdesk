"""bots/fb_liq_moonwell_dust_base のテスト（tests/test_fb_liq_comp2_base_fd68.py を写して、返済 0.05〜0.5 ドルの帯に合わせた）。

前半はネットワークなし（rpc を手元のにせチェーンに差し替える）。後半は anvil に Compound v2 型のまね（contracts/test/Mocks.sol）を置き、
unit.py に埋め込んだ実行後バイトコードを state override で試算する（anvil・solc が無ければ飛ばす）。
"""
import hashlib
import importlib.util
import json
import re
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest
import requests
from eth_abi import decode, encode

UNIT = "fb_liq_moonwell_dust_base"
ROOT = Path(__file__).resolve().parents[1]
UNITDIR = ROOT / "bots" / UNIT
sys.path.insert(0, str(ROOT))


def tool(name):
    for d in (Path("/opt/tools"), Path.home() / ".foundry" / "bin"):
        if (d / name).exists():
            return str(d / name)
    return shutil.which(name)


def load():
    spec = importlib.util.spec_from_file_location(UNIT + "_unit", UNITDIR / "unit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


u = load()
ANVIL, SOLC = tool("anvil"), tool("solc")
need_evm = pytest.mark.skipif(not (ANVIL and SOLC), reason="anvil/solc が無い")
# live/Contract.sol は fb_liq_moonwell_base の契約（12-17 に Opus が確かめた中身）と 1 字も違わない。その中身の sha256
REVIEWED_SHA256 = "69d99cb8da5ad85613bae4722575666ed1972ac8bb55e63acf90ade0cb4dd877"
REQUIRED = ("opportunities", "est_net_usd", "positive", "errors", "sim_positive_step", "fail_kind")


def A(n):
    return "0x%040x" % n


def solc_json(path):
    out = subprocess.run([SOLC, "--optimize", "--optimize-runs", "200", "--combined-json", "bin,bin-runtime", str(path)],
                         capture_output=True, text=True, check=True).stdout
    return {k.split(":")[-1]: v for k, v in json.loads(out)["contracts"].items()}


# ---------- ネットワークなし ----------

def test_gate_and_manifest():
    from agents_ds.builder import check_code
    from live import ai_live
    src = (UNITDIR / "unit.py").read_text()
    assert check_code(src) == []
    assert 30 <= u.INTERVAL_SEC <= 120 and u.ENABLED is True and u.NAME == UNIT
    assert u.RELAY == "http://127.0.0.1:8545/paper/base" and u.CHAIN == "base"
    man = (UNITDIR / "manifest.yaml").read_text()
    for key in ("name: " + UNIT, "type:", "template:", "earner_evidence:", "chain: base", "exploration_only: false"):
        assert key in man
    # まねた相手と証拠は、単位の先頭にも manifest にも書く
    for x in u.EARNERS + (u.EVIDENCE_TX, u.EVIDENCE_TX2, u.EVIDENCE_POOL):
        assert x in man and x in src.split('"""')[1]
    assert all(t in man for t in u.EVIDENCE_TARGETS[:2]) and len(set(u.EVIDENCE_TARGETS)) == 3 and len(set(u.EARNERS)) == 4
    # fb_liq_moonwell_base との分担：あちらが捨てる小さい返済を見る。12-26 からあちらは 0.2 ドルまで取る（この単位は止めてある）
    base = ROOT / "bots" / "fb_liq_moonwell_base" / "unit.py"
    if base.exists():
        assert u.MIN_REPAY_USD <= float(re.search(r"^MIN_REPAY_USD = ([0-9.]+)", base.read_text(encoding="utf-8"), re.M).group(1)) <= u.MAX_REPAY_USD
    assert 0 < u.MIN_REPAY_USD < u.MAX_REPAY_USD and u.MAX_SIMS <= u.MAX_CANDIDATES
    assert "import quantdesk" not in src and "from bots" not in src and "from quantdesk" not in src
    # 本番用の契約：機械の関門の静的検査を通り、calldata の関数が entry と同じ、constructor の引数が単位の設定と同じ
    sol = (UNITDIR / "live" / "Contract.sol").read_text()
    cfg = ai_live.load_yaml_flat(UNITDIR / "live" / "live.yaml")
    assert cfg["guarantor"] == "atomic_revert" and cfg["entry"] == "liquidate" and cfg["chains"] == ["base"]
    assert cfg["contract"] == "CForkLiquidator"
    assert ai_live.static_check(sol, cfg["entry"]) == []
    assert ai_live.selector_of(sol, cfg["entry"]) == "0x" + u.S_LIQUIDATE.hex()
    assert [a.lower() for a in cfg["args_base"]] == [x.lower() for x in (u.MORPHO, u.AAVE_POOL, u.WETH)]
    assert not (ROOT / "live" / "ai_reviewed.json").read_text().count('"' + UNIT + '"')   # 関門まかせ（載せない）


def test_contract_is_the_reviewed_one():
    """契約は Opus が確かめた CForkLiquidator と 1 字も違わない（中身の sha256。元の単位が残っていればファイルどうしも比べる）。"""
    mine = (UNITDIR / "live" / "Contract.sol").read_bytes()
    assert hashlib.sha256(mine).hexdigest() == REVIEWED_SHA256
    base = ROOT / "bots" / "fb_liq_moonwell_base" / "live" / "Contract.sol"
    if base.exists():
        assert base.read_bytes() == mine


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
    assert o["code"] == u.RUNTIME and u.RUNTIME.startswith("0x") and len(o["stateDiff"]) == 4
    assert o["stateDiff"]["0x" + "00" * 31 + "00"].endswith(u.DRY_OWNER[2:].lower())
    assert o["stateDiff"]["0x" + "00" * 31 + "03"].endswith(u.WETH[2:].lower())


def test_profit_math():
    # USDC（6 桁）のオラクル価格は 1e36/1e6 の目盛りで 1e30。利益 2.5 USDC ＝ 2.5 ドル
    assert u.usd(2_500_000, 10 ** 30) == pytest.approx(2.5)
    # WETH（18 桁）価格 3000e18。0.001 WETH ＝ 3 ドル
    assert u.usd(10 ** 15, 3000 * 10 ** 18) == pytest.approx(3.0)
    # ガス 500,000 × 0.01 gwei × 3000 ドル ＝ 0.015 ドル、L1 の分 0.02 ドル
    p, cost, net = u.net_usd(2_500_000, 10 ** 30, 500_000, 10 ** 7, 3000.0)
    assert p == pytest.approx(2.5) and cost == pytest.approx(0.015 + u.L1_FEE_USD) and net == pytest.approx(2.5 - 0.035)
    # ガスの方が大きければマイナス
    assert u.net_usd(10_000, 10 ** 30, 500_000, 10 ** 9, 3000.0)[2] < 0
    # L1 の分が読めたとき：その wei をドルにして足す（1e9 wei × 3000 ドル ＝ 0.000003 ドル）
    p, cost, net = u.net_usd(9_000, 10 ** 30, 500_000, 10 ** 6, 3000.0, 10 ** 9)
    assert p == pytest.approx(0.009) and cost == pytest.approx(0.0015 + 0.000003) and net == pytest.approx(0.009 - 0.001503)
    # 同じ塵でも、L1 の分が読めず見積もり（0.02 ドル）に戻るとマイナス
    assert u.net_usd(9_000, 10 ** 30, 500_000, 10 ** 6, 3000.0)[2] < 0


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
    assert u.classify_revert(err("LiquidateFailed(uint256)", encode(["uint256"], [3]))) == ("sim_revert_protocol", "LiquidateFailed")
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
        self.comp, self.oracle = A(0xC0FFEE), A(0x0AC1E)
        self.m_debt, self.m_coll, self.m_weth = u.EVIDENCE_TARGETS[0].lower(), A(0xC1), u.EVIDENCE_TARGETS[1].lower()
        self.l1_wei = 10 ** 9     # None：GasPriceOracle が読めない
        self.gas_price = 10 ** 7  # 0.01 gwei
        self.under = {self.m_debt: u.USDC.lower(), self.m_coll: A(0xC0), self.m_weth: u.WETH.lower()}
        self.price = {self.m_debt: 10 ** 30, self.m_coll: self.E18, self.m_weth: 3000 * self.E18}
        self.borrower = A(0xB0B)
        self.liquidatable = True
        self.sim = sim            # profit / swapshort
        self.borrow = 600_000     # 借入 0.6 USDC → 返済は closeFactor 50% の 99.9% ＝ 0.2997 ドル
        self.profit = 20_000      # 全額の返済での利益 0.02 USDC（相手の証拠は 0.25 ドルで +0.012〜0.016 ドル）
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
                bal, bor = (100 * self.E18, 0) if to == self.m_coll else (0, self.borrow)
                return encode(["uint256"] * 4, [0, bal, bor, self.E18])
        if to == u.GAS_ORACLE and s == u.S_L1FEE and self.l1_wei is not None:
            assert decode(["uint256"], arg)[0] > u.TX_OVERHEAD_BYTES + 4
            return encode(["uint256"], [self.l1_wei])
        if to == self.oracle and s == u.S_PRICE:
            return encode(["uint256"], [self.price[decode(["address"], arg)[0].lower()]])
        raise u.RpcError({"code": 3, "message": "execution reverted"})

    def rpc(self, method, params, timeout=20):
        self.methods.append(method)
        if method == "eth_blockNumber":
            return hex(self.head)
        if method == "eth_gasPrice":
            return hex(self.gas_price)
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
                return "0x" + encode(["uint256"], [self.profit * args[4] // (self.borrow // 2 * 999 // 1000)]).hex()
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
    assert r["errors"] == 0, r
    assert r["markets"] == 3 and r["borrowers"] == 1 and r["shortfall_accounts"] == 1
    assert r["comptroller"] == ch.comp and r["evidence_markets_match"] == list(u.EVIDENCE_TARGETS[:2])
    assert r["evidence_pool_in_routes"] is False and r["candidates"][0]["l1_src"] == "oracle" and r["above_band"] == 0
    assert r["opportunities"] == 1 and r["sim_positive_step"] == 1 and r["positive"] == 1
    # 利益 0.02 ドル − ガス（500,000 × 0.01 gwei × 3000 ドル ＝ 0.015）− L1 0.000003
    assert r["est_net_usd"] == pytest.approx(0.02 - 0.015 - 0.000003, abs=1e-6)
    c = r["candidates"][0]
    assert c["result"] == "sim_ok" and c["gas_src"] == "estimate" and c["repay_usd"] == pytest.approx(0.2997)
    # 試算した取引の中身：src 0（Morpho）、借入の市場・担保の市場・借り手・返済額（closeFactor 50% の 99.9%）・ルート
    src, md, mc, b, repay, hops, minp = ch.sim_calls[0]
    assert (src, md, mc, b, repay, minp) == (0, ch.m_debt, ch.m_coll, ch.borrower, 299_700, 0)
    assert hops == ((A(0x9001), 0, u.USDC.lower()),)
    assert len(ch.sim_calls) == len(u.SIZES)       # 全部・半分を試し、最大の利益（全額）を選んだ
    assert "eth_sendRawTransaction" not in ch.methods
    json.dumps(r), json.dumps(st)
    # 2 回目：同じ借り手の同じ機会は数え直さない
    ch.head += 150
    r2 = u.step(st)
    assert r2["sim_positive_step"] == 0 and r2["est_net_usd"] == 0.0 and r2["sim_positive_now"] == 1 and r2["open_episodes"] == 1
    # 他人が清算した（こちらが試算でプラスを見た後のブロック）→ won_race
    ch.head += 150
    ch.logs_extra = [{"address": ch.m_debt, "blockNumber": hex(ch.head - 10), "transactionHash": "0x77", "topics": [u.T_LIQ],
                      "data": "0x" + (encode(["address"], [u.EARNER2]) + encode(["address"], [ch.borrower]) + encode(["uint256"], [1])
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
    ch.profit = 10_000      # 0.01 ドル：ガス 0.015 ドルの後はマイナス
    monkeypatch.setattr(u, "rpc", ch.rpc)
    r = u.step(_state_with_route(ch))
    assert r["sim_positive_step"] == 0 and r["est_net_usd"] == 0.0 and r["fail_kind"] == {"sim_negative": 1}
    assert r["candidates"][0]["net_usd"] < 0 and "intents" not in r


def _with_borrow(monkeypatch, borrow, **kw):
    ch = FakeChain()
    ch.borrow = borrow
    for k, v in kw.items():
        setattr(ch, k, v)
    monkeypatch.setattr(u, "rpc", ch.rpc)
    return ch


def test_dust_like_the_earner_is_positive_only_when_l1_fee_is_read(monkeypatch):
    """相手の証拠と同じ大きさ（EURC 0.210538 の返済・残り約 0.0123 ドル分）：L1 の分が読めればガス後プラスで依頼を出す。
    読めなければ見積もり 0.02 ドルでマイナス。"""
    def run(l1_wei):
        ch = _with_borrow(monkeypatch, 421_498, gas_price=10 ** 6, l1_wei=l1_wei, profit=12_300)   # 0.001 gwei
        st = _state_with_route(ch)
        st["routes"][ch.under[ch.m_coll] + "|" + ch.under[ch.m_debt]]["r"] = [[[u.EVIDENCE_POOL, 0, ch.under[ch.m_debt]]]]
        return u.step(st), ch
    r, ch = run(10 ** 9)
    c = r["candidates"][0]
    assert ch.sim_calls[0][4] == 210_538 and c["repay_usd"] == pytest.approx(0.210538)
    assert c["l1_src"] == "oracle" and c["profit_usd"] == pytest.approx(0.0123, abs=2e-6)
    # ガス 500,000 × 0.001 gwei × 3000 ドル ＝ 0.0015、L1 0.000003
    assert c["gas_usd"] == pytest.approx(0.0015, abs=1e-5) and r["est_net_usd"] == pytest.approx(0.0123 - 0.0015, abs=1e-5)
    assert r["sim_positive_step"] == 1 and r["evidence_pool_in_routes"] is True
    it = r["intents"][0]
    args = decode(["uint8", "address", "address", "address", "uint256", "(address,uint8,address)[]", "uint256"], bytes.fromhex(it["data"][10:]))
    assert it["chain"] == "base" and it["data"][:10] == "0x" + u.S_LIQUIDATE.hex() and set(it) == {"chain", "why", "data"}
    assert args[4] == 210_538 and args[6] == 12_300 // 2 and args[5][0][0] == u.EVIDENCE_POOL      # minProfit は試算の利益の半分
    r, _ = run(None)
    assert r["sim_positive_step"] == 0 and r["fail_kind"] == {"sim_negative": 1} and r["candidates"][0]["l1_src"] == "fallback"
    assert "intents" not in r


def test_repay_below_the_floor_is_dust(monkeypatch):
    ch = _with_borrow(monkeypatch, 80_000)        # 借入 0.08 USDC → 返済 0.04 ドル
    r = u.step(_state_with_route(ch))
    assert r["fail_kind"] == {"dust_skipped": 1} and r["opportunities"] == 0 and ch.sim_calls == []


def test_repay_above_the_band_is_left_to_moonwell_base(monkeypatch):
    """返済 0.5 ドル以上は fb_liq_moonwell_base の持ち分：試算しない・数えない・依頼を出さない（二重に数えない）。"""
    ch = _with_borrow(monkeypatch, 90 * 10 ** 6)  # 返済 44.955 ドル
    st = _state_with_route(ch)
    r = u.step(st)
    assert r["above_band"] == 1 and r["opportunities"] == 0 and ch.sim_calls == [] and "intents" not in r
    assert r["sim_positive_step"] == 0 and r["est_net_usd"] == 0.0 and r["fail_kind"] == {"no_opportunity": 1}
    assert u.step(st)["skipped_accounts"] == 1
    # 境目：返済がちょうど帯の内側（0.4995 ドル）なら試算する
    ch = _with_borrow(monkeypatch, 1_000_000)
    r = u.step(_state_with_route(ch))
    assert r["above_band"] == 0 and r["opportunities"] == 1 and ch.sim_calls[0][4] == 499_500


def test_simulates_at_most_max_sims_per_step(monkeypatch):
    """1 回に仕分けるのは MAX_CANDIDATES 人、試算は MAX_SIMS 人まで（残りは次の回）。"""
    ch = FakeChain()
    many = [A(0x1000 + i) for i in range(u.MAX_CANDIDATES + 5)]

    def rpc(method, params, timeout=20, _orig=ch.rpc):
        if method == "eth_getLogs":
            lo, hi = int(params[0]["fromBlock"], 16), int(params[0]["toBlock"], 16)
            return [{"address": ch.m_debt, "blockNumber": hex(990), "topics": [u.T_BORROW],
                     "data": "0x" + (encode(["address"], [b]) + b"\x00" * 96).hex()} for b in many] if lo <= 990 <= hi else []
        return _orig(method, params, timeout)
    monkeypatch.setattr(u, "rpc", rpc)
    r = u.step(_state_with_route(ch))
    assert r["borrowers"] == len(many) and r["shortfall_accounts"] == len(many)
    assert r["opportunities"] == u.MAX_SIMS and r["sim_positive_step"] == u.MAX_SIMS and len(r["intents"]) == u.MAX_SIMS
    assert len({c[3] for c in ch.sim_calls}) == u.MAX_SIMS


def test_wrong_market_config_is_reported(monkeypatch):
    # 証拠の市場の comptroller() が読めない
    ch = FakeChain()
    monkeypatch.setattr(u, "rpc", ch.rpc)
    monkeypatch.setattr(u, "EVIDENCE_TARGETS", (A(0xBAD),) + u.EVIDENCE_TARGETS[1:])
    r = u.step({})
    assert r["fail_kind"] == {"market_config_bad": 1} and r["errors"] == 1 and r["sim_positive_step"] == 0
    # Comptroller は引けるが、その市場の一覧に証拠の市場が無い
    ch = FakeChain()

    def one(to, data, _orig=ch.one):
        if to.lower() == ch.comp and data[:4] == u.S_ALL:
            return encode(["address[]"], [[ch.m_coll, ch.m_weth]])
        return _orig(to, data)
    ch.one = one
    monkeypatch.undo()
    monkeypatch.setattr(u, "rpc", ch.rpc)
    r = u.step({})
    assert r["fail_kind"] == {"market_config_bad": 1} and r["errors"] == 1
    # 中継が落ちているだけなら market_config_bad にしない
    def boom(method, params, timeout=20):
        raise requests.ConnectionError("refused")
    monkeypatch.setattr(u, "rpc", boom)
    assert u.step({})["fail_kind"] == {"rpc_denied": 1}


def test_find_routes(monkeypatch):
    coll, debt, pool = A(0xC0), u.USDC, A(0x9002)

    def fake_multicall(calls):
        out = []
        for fac, data in calls:
            hit = fac == u.AERO_V2_FACTORY and data[:4] == u.S_AEROPOOL and decode(["address", "address", "bool"], data[4:]) == (coll, debt.lower(), False)
            out.append((True, encode(["address"], [pool if hit else u.ZERO])))
        return out
    monkeypatch.setattr(u, "multicall", fake_multicall)
    assert u.find_routes(coll, debt) == [[[pool, 1, debt]]]
    assert u.find_routes(debt, debt.lower()) == [[]]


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


def _tx(url, frm, to, sig, types=(), args=()):
    data = "0x" + (u.sel(sig) + encode(list(types), list(args))).hex()
    r = _receipt(url, _rpc(url, "eth_sendTransaction", [{"from": frm, "to": to, "data": data, "gas": hex(2_000_000)}]))
    assert r["status"] == "0x1"
    return r


E18 = 10 ** 18
ALICE, BOB, CAROL = A(0xA11CE), A(0xB0B), A(0xCA401)


@pytest.fixture(scope="module")
def env():
    arts = solc_json(UNITDIR / "contracts" / "test" / "Mocks.sol")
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
        def d(name, types=(), args=()):
            code = "0x" + arts[name]["bin"] + encode(list(types), list(args)).hex()
            r = _receipt(url, _rpc(url, "eth_sendTransaction", [{"from": admin, "data": code, "gas": hex(8_000_000)}]))
            assert r["status"] == "0x1"
            return r["contractAddress"]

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
        # 塵の大きさ。ALICE：担保 1 C・借入 0.9 D（担保係数 0.8 → shortfall 0.1）。BOB：担保 0.0005 W（1.5 ドル）・借入 1.3 D。CAROL：健全
        t(m_coll, "setPosition(address,uint256,uint256)", ["address", "uint256", "uint256"], [ALICE, E18, 0])
        t(m_debt, "setPosition(address,uint256,uint256)", ["address", "uint256", "uint256"], [ALICE, 0, 9 * E18 // 10])
        t(m_weth, "setPosition(address,uint256,uint256)", ["address", "uint256", "uint256"], [BOB, E18 // 2000, 0])
        t(m_debt, "setPosition(address,uint256,uint256)", ["address", "uint256", "uint256"], [BOB, 0, 13 * E18 // 10])
        t(m_coll, "setPosition(address,uint256,uint256)", ["address", "uint256", "uint256"], [CAROL, E18, 0])
        t(m_debt, "setPosition(address,uint256,uint256)", ["address", "uint256", "uint256"], [CAROL, 0, E18 // 10])
        # GasPriceOracle のまね：どの呼び出しにも 1e9 wei を返す（PUSH4 1e9, PUSH0, MSTORE, PUSH1 32, PUSH0, RETURN）
        _rpc(url, "anvil_setCode", [u.GAS_ORACLE, "0x633b9aca005f5260205ff3"])
        yield {"url": url, "admin": admin, "debt": debt, "coll": coll, "weth": weth, "comp": comp, "oracle": oracle,
               "m_debt": m_debt, "m_coll": m_coll, "m_weth": m_weth, "morpho": morpho, "morpho_empty": morpho_empty,
               "aave": aave, "mc": mc, "pool_cd": pool_cd, "pool_wd": pool_wd}
    finally:
        p.terminate()


def _point(monkeypatch, env, morpho=None):
    monkeypatch.setattr(u, "RELAY", env["url"])
    monkeypatch.setattr(u, "EVIDENCE_TARGETS", (env["m_debt"].lower(), env["m_weth"].lower()))
    monkeypatch.setattr(u, "MORPHO", morpho or env["morpho"])
    monkeypatch.setattr(u, "AAVE_POOL", env["aave"])
    monkeypatch.setattr(u, "WETH", env["weth"])
    monkeypatch.setattr(u, "MULTICALL3", env["mc"])
    # anvil の gasPrice（1 gwei 以上）では塵は残らない。Base と同じ桁（0.001 gwei）にする。ほかの呼び出しは anvil へそのまま
    real = u.rpc
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=20: hex(10 ** 6) if m == "eth_gasPrice" else real(m, p, timeout))


def _state(env):
    now = time.time()
    return {"routes": {env["coll"] + "|" + env["debt"]: {"t": now, "r": [[[env["pool_cd"], 0, env["debt"]]]]},
                       env["weth"] + "|" + env["debt"]: {"t": now, "r": [[[env["pool_wd"], 0, env["debt"]]]]}}}


@need_evm
def test_embedded_bytecode_matches_source():
    """unit.py に埋め込んだ実行後バイトコードが、live/Contract.sol を今コンパイルしたものと同じ（末尾のメタデータは除く）。"""
    now = solc_json(UNITDIR / "live" / "Contract.sol")["CForkLiquidator"]["bin-runtime"]
    assert len(now) > 2000 and u.RUNTIME[2:-106] == now[:-106]


@need_evm
def test_evm_simulate_exact_profit(env, monkeypatch):
    _point(monkeypatch, env)
    st = _state(env)
    u.load_markets(st, time.time())
    assert st["cf"] == E18 // 2 and st["inc"] == 11 * E18 // 10 and len(st["markets"]) == 3
    assert st["comptroller"] == env["comp"].lower()
    pair = u.pick_pair(u.positions_of(st, ALICE), st["cf"], st["inc"])
    assert pair["m_debt"] == env["m_debt"] and pair["m_coll"] == env["m_coll"]
    repay = 45 * E18 // 100 * 999 // 1000
    assert pair["repay"] == repay and u.MIN_REPAY_USD < pair["repay_usd"] < u.MAX_REPAY_USD
    reverts = []
    best = u.simulate(st, ALICE, pair, time.time(), time.time() + 60, reverts)
    # 返済 0.44955 → 担保 0.494505（ボーナス 10%）→ 1:1 で換金 → 利益 0.044955。Morpho（手数料なし）で、全額が最良
    assert best["src"] == 0 and best["repay"] == repay and best["profit"] == repay * 11 // 10 - repay and reverts == []
    gas, src = u.gas_of(best["data"])
    assert 100_000 < gas < 1_500_000
    # 利益が minProfit に届かなければ契約ごとリバート（本番での最大損失はガス代だけ）
    with pytest.raises(u.RpcError) as ei:
        u.call(u.DRY_ADDR, u.liq_data(0, env["m_debt"], env["m_coll"], ALICE, repay, st["routes"][env["coll"] + "|" + env["debt"]]["r"][0],
                                      E18 // 20), frm=u.DRY_OWNER, override=u.dry_override())
    assert u.classify_revert(ei.value) == ("sim_negative", "NotEnoughProfit")
    # owner 以外は呼べない
    with pytest.raises(u.RpcError):
        u.call(u.DRY_ADDR, best["data"], frm=A(0xBAD), override=u.dry_override())
    # 健全な借り手は貸し出し側が断る（番号 3）→ LiquidateFailed → sim_revert_protocol
    with pytest.raises(u.RpcError) as ei:
        u.call(u.DRY_ADDR, u.liq_data(0, env["m_debt"], env["m_coll"], CAROL, E18 // 100, best["route"]), frm=u.DRY_OWNER, override=u.dry_override())
    assert u.classify_revert(ei.value) == ("sim_revert_protocol", "LiquidateFailed")


@need_evm
def test_evm_falls_back_to_aave_and_wraps_native(env, monkeypatch):
    _point(monkeypatch, env, morpho=env["morpho_empty"])       # Morpho に借入の資産が無い → Aave v3（手数料 0.05%）
    st = _state(env)
    u.load_markets(st, time.time())
    pair = u.pick_pair(u.positions_of(st, BOB), st["cf"], st["inc"])
    assert pair["m_coll"] == env["m_weth"] and pair["repay"] == 65 * E18 // 100 * 999 // 1000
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
    st = _state(env)
    r = u.step(st)
    for k in REQUIRED:
        assert k in r
    assert r["errors"] == 0, r
    assert r["markets"] == 3 and r["borrowers"] == 3 and r["shortfall_accounts"] == 2
    # ALICE（返済 0.44955 ドル）だけを試算する。BOB（返済 0.649 ドル）は帯の外＝fb_liq_moonwell_base の持ち分
    assert r["opportunities"] == 1 and r["sim_positive_step"] == 1 and r["positive"] == 1 and r["above_band"] == 1
    assert len(r["intents"]) == 1 and [c["borrower"] for c in r["candidates"]] == [ALICE]
    by = {c["borrower"]: c for c in r["candidates"]}
    assert by[ALICE]["profit_usd"] == pytest.approx(0.044955, abs=1e-6)
    assert r["est_net_usd"] == pytest.approx(sum(c["net_usd"] for c in r["candidates"]), abs=1e-5)
    assert all(0 < c["net_usd"] < c["profit_usd"] for c in r["candidates"])
    assert r["eth_usd"] == 3000.0 and r["fail_kind"] == {}
    # eth_call だけなので、チェーンの状態は変わっていない
    snap = decode(["uint256"] * 4, bytes.fromhex(_rpc(env["url"], "eth_call", [
        {"to": env["m_debt"], "data": "0x" + (u.S_SNAP + encode(["address"], [ALICE])).hex()}, "latest"])[2:]))
    assert snap[2] == 9 * E18 // 10
    # 他人（admin）が ALICE を清算 → 次の回で won_race（こちらは前のブロックでプラスを見ていた）
    _tx(env["url"], env["admin"], env["debt"], "approve(address,uint256)", ["address", "uint256"], [env["m_debt"], 45 * E18 // 100])
    _tx(env["url"], env["admin"], env["m_debt"], "liquidateBorrow(address,uint256,address)", ["address", "uint256", "address"],
        [ALICE, 45 * E18 // 100, env["m_coll"]])
    r2 = u.step(st)
    assert r2["race"]["won_race"] == 1 and r2["third_party_liqs"] == 1
    assert r2["top_liquidators"][0][0] == env["admin"].lower()
    # BOB は帯の外で飛ばしたまま。ALICE は半分清算されてもまだ shortfall（担保 0.505×0.8 < 借入 0.45）→ 残り（返済 0.2248 ドル）は新しい機会として 1 回
    assert r2["sim_positive_step"] == 1 and r2["shortfall_accounts"] == 2 and r2["sim_positive_now"] == 1 and r2["skipped_accounts"] == 1
    r3 = u.step(st)
    assert r3["sim_positive_step"] == 0 and r3["est_net_usd"] == 0.0 and r3["open_episodes"] == 1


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
