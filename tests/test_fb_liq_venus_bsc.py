"""bots/fb_liq_venus_bsc のテスト（tests/test_fb_liq_moonwell_base.py と tests/test_fb_liq_aavefork_bsc_cb06.py を写して、Venus の形に合わせた）。

前半はネットワークなし（rpc を手元のにせチェーンに差し替える）。後半は anvil に Venus 型のまね（contracts/test/Mocks.sol：清算は Liquidator 契約ごし）を置き、
unit.py に埋め込んだ実行後バイトコードを state override で試算する（anvil・solc が無ければ飛ばす）。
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

UNIT = "fb_liq_venus_bsc"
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
REQUIRED = ("opportunities", "est_net_usd", "positive", "errors", "sim_positive_step", "fail_kind")
E18 = 10 ** 18
LIQ_TYPES = ["uint8", "address", "address", "address", "uint256", "(address,uint8,address)[]", "uint256"]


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
    assert u.RELAY == "http://127.0.0.1:8545/paper/" + u.CHAIN and u.CHAIN == "bsc"
    man = (UNITDIR / "manifest.yaml").read_text()
    for key in ("name: " + UNIT, "type:", "template:", "earner_evidence:", "chain: bsc", "exploration_only: false"):
        assert key in man
    # まねた相手と証拠は、単位の先頭にも manifest にも書く
    for s in (u.EARNER, u.VENUS_LIQUIDATOR, u.EVIDENCE_TX):
        assert s in man and s in src.split('"""')[1]
    # 本番用の契約：機械の関門の静的検査を通り、calldata の関数が entry と同じ、constructor の引数が単位の設定と同じ
    sol = (UNITDIR / "live" / "Contract.sol").read_text()
    cfg = ai_live.load_yaml_flat(UNITDIR / "live" / "live.yaml")
    assert cfg["guarantor"] == "atomic_revert" and cfg["entry"] == "liquidate" and cfg["chains"] == ["bsc"]
    assert cfg["contract"] == "VenusLiquidator"
    assert ai_live.static_check(sol, cfg["entry"]) == []
    assert ai_live.selector_of(sol, cfg["entry"]) == "0x" + u.S_LIQUIDATE.hex()
    assert [a.lower() for a in cfg["args_bsc"]] == [x.lower() for x in (u.MORPHO, u.AAVE_POOL, u.WNATIVE, u.VENUS_LIQUIDATOR)]
    assert "pancakeV3SwapCallback" in ai_live.CALLBACKS
    assert not (ROOT / "live" / "ai_reviewed.json").read_text().count('"' + UNIT + '"')   # 関門まかせ（載せない）
    assert "import quantdesk" not in src and "from bots" not in src and "from quantdesk" not in src
    assert u.L1_FEE_USD == 0.0 and 2500 in u.V3_FEES and len(set(u.EVIDENCE_POOLS)) == len(u.EVIDENCE_POOLS)
    assert u.ANCHOR_MARKET in u.EVIDENCE_TARGETS


def test_contract_is_the_reviewed_one_plus_four_changes():
    """契約は fb_liq_moonwell_base の live/Contract.sol（Opus が確かめた中身）から、書いた 4 点だけが違う（読み比べるだけ。import はしない）。"""
    from live import ai_live
    code = lambda t: [ln.strip() for ln in ai_live.strip_comments(t).splitlines() if ln.strip()]  # noqa: E731
    mine = code((UNITDIR / "live" / "Contract.sol").read_text())
    base = code((ROOT / "bots" / "fb_liq_moonwell_base" / "live" / "Contract.sol").read_text())
    gone = [ln for ln in base if ln not in mine]
    assert gone == [
        "function liquidateBorrow(address borrower, uint256 repayAmount, address mTokenCollateral) external returns (uint256);",
        "contract CForkLiquidator {",
        "constructor(address owner_, address morpho_, address aavePool_, address wnative_) {",
        "_approve(debt, mDebt, repay);",
        "uint256 code = IMToken(mDebt).liquidateBorrow(borrower, repay, mColl);",
        "if (code != 0) revert LiquidateFailed(code);",
        "_approve(debt, mDebt, 0);",
        "code = IMToken(mColl).redeem(IERC20(mColl).balanceOf(address(this)));",
        "address tokenIn = IMToken(mColl).underlying();",
    ]
    added = [ln for ln in mine if ln not in base]
    assert added == [
        "interface IVenusLiquidator {",
        "function liquidateBorrow(address vToken, address borrower, uint256 repayAmount, address vTokenCollateral) external;",
        "contract VenusLiquidator {",
        "address public venusLiquidator;",
        "constructor(address owner_, address morpho_, address aavePool_, address wnative_, address venusLiquidator_) {",
        "venusLiquidator = venusLiquidator_;",
        "_approve(debt, venusLiquidator, repay);",
        "IVenusLiquidator(venusLiquidator).liquidateBorrow(mDebt, borrower, repay, mColl);",
        "_approve(debt, venusLiquidator, 0);",
        "uint256 got = IERC20(mColl).balanceOf(address(this));",
        "if (got == 0) revert LiquidateFailed(0);",
        "uint256 code = IMToken(mColl).redeem(got);",
        "address tokenIn = _underlyingOrNative(mColl);",
        "function pancakeV3SwapCallback(int256 amount0Delta, int256 amount1Delta, bytes calldata) external {",
        "function _underlyingOrNative(address vToken) private view returns (address u) {",
        "(bool ok, bytes memory ret) = vToken.staticcall(abi.encodeWithSelector(0x6f307dc3));",
        "u = ok && ret.length >= 32 ? abi.decode(ret, (address)) : wnative;",
    ]
    # 足した呼び戻しは uniswapV3SwapCallback と同じ中身（いま swap を呼んでいるプールからだけ受け付ける）
    i = mine.index("function pancakeV3SwapCallback(int256 amount0Delta, int256 amount1Delta, bytes calldata) external {")
    j = mine.index("function uniswapV3SwapCallback(int256 amount0Delta, int256 amount1Delta, bytes calldata) external {")
    assert mine[i + 1:i + 5] == mine[j + 1:j + 5] and "msg.sender != curPool" in mine[i + 1]
    assert u.sel("underlying()").hex() == "6f307dc3"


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


def test_calldata_and_override():
    assert u.S_LIQUIDATE == u.sel("liquidate(uint8,address,address,address,uint256,(address,uint8,address)[],uint256)")
    route = [[A(0x11), 0, A(0x22)], [A(0x33), 0, A(0x44)]]
    data = u.liq_data(1, A(1), A(2), A(3), 12345, route, 7)
    assert data[:4] == u.S_LIQUIDATE
    src, md, mc, b, repay, hops, minp = decode(LIQ_TYPES, data[4:])
    assert (src, md, mc, b, repay, minp) == (1, A(1), A(2), A(3), 12345, 7)
    assert [list(h) for h in hops] == route
    # 試算は未デプロイの契約を仮のアドレスに置く：コード＋ slot 0〜4（owner・morpho・aavePool・wnative・venusLiquidator）
    o = u.dry_override()[u.DRY_ADDR]
    assert o["code"] == u.RUNTIME and u.RUNTIME.startswith("0x") and len(o["stateDiff"]) == 5
    for i, a in enumerate((u.DRY_OWNER, u.MORPHO, u.AAVE_POOL, u.WNATIVE, u.VENUS_LIQUIDATOR)):
        assert o["stateDiff"]["0x" + "00" * 31 + "%02x" % i] == "0x" + "00" * 12 + a[2:].lower()


def test_profit_math():
    # USDT（bsc は 18 桁）のオラクル価格は 1e36/1e18 の目盛りで 1e18。利益 2.5 ＝ 2.5 ドル
    assert u.usd(25 * 10 ** 17, E18) == pytest.approx(2.5)
    # ガス 500,000 × 1 gwei × 600 ドル ＝ 0.3 ドル。L1 の分は無い
    p, cost, net = u.net_usd(25 * 10 ** 17, E18, 500_000, 10 ** 9, 600.0)
    assert p == pytest.approx(2.5) and cost == pytest.approx(0.3) and net == pytest.approx(2.2)
    assert u.net_usd(10 ** 17, E18, 500_000, 10 ** 9, 600.0)[2] < 0


def test_pick_pair():
    pos = [{"m": A(1), "bal": 100 * E18, "borrow": 0, "rate": E18, "price": E18},
           {"m": A(2), "bal": 0, "borrow": 90 * E18, "rate": E18, "price": E18},
           {"m": A(3), "bal": 1 * E18, "borrow": 1 * E18, "rate": E18, "price": E18}]
    p = u.pick_pair(pos, E18 // 2, 11 * E18 // 10)
    assert p["m_debt"] == A(2) and p["m_coll"] == A(1)
    assert p["repay"] == 45 * E18 * 999 // 1000 and p["repay_usd"] == pytest.approx(44.955)
    # ネイティブの市場の借入は選ばない（契約が借りて返せない）。次に大きい借入に回る。担保としては選べる
    p = u.pick_pair(pos, E18 // 2, 11 * E18 // 10, no_debt=[A(2)])
    assert p["m_debt"] == A(3) and p["m_coll"] == A(1)
    assert u.pick_pair(pos[:2], E18 // 2, 11 * E18 // 10, no_debt=[A(2)]) is None
    assert u.pick_pair(pos, E18 // 2, 11 * E18 // 10, no_debt=[A(1)])["m_coll"] == A(1)
    # 担保が小さいとき：取れる担保（ボーナス込み）が担保の 98% を超えない額まで
    pos[0]["bal"] = 11 * E18
    p = u.pick_pair(pos, E18 // 2, 11 * E18 // 10)
    assert p["repay_usd"] == pytest.approx(11 * 0.98 / 1.1 * 0.999, rel=1e-6) and p["repay_usd"] * 1.1 < 11
    assert u.pick_pair([pos[1]], E18 // 2, 11 * E18 // 10) is None


def test_classify_revert_and_rpc_kind():
    def err(name_sig, args=b""):
        return u.RpcError({"code": 3, "message": "execution reverted", "data": "0x" + (u.sel(name_sig) + args).hex()})
    assert u.classify_revert(err("SwapShort(uint256,uint256)", encode(["uint256", "uint256"], [1, 2]))) == ("sim_revert_swap", "SwapShort")
    assert u.classify_revert(err("BadRoute()"))[0] == "sim_revert_route"
    assert u.classify_revert(err("LiquidateFailed(uint256)", encode(["uint256"], [0]))) == ("sim_revert_protocol", "LiquidateFailed")
    assert u.classify_revert(err("RedeemFailed(uint256)", encode(["uint256"], [9])))[0] == "sim_revert_protocol"
    # Liquidator 契約が文字列で断ったとき（Error(string)）
    assert u.classify_revert(err("Error(string)", encode(["string"], ["liquidation failed"]))) == ("sim_revert_protocol", "0x08c379a0")
    assert u.classify_revert(u.RpcError({"code": 3, "message": "execution reverted"})) == ("sim_revert_protocol", "revert_no_data")
    assert u.classify_revert(u.RpcError({"code": -32000, "message": "upstream denied"}))[0] == "rpc_denied"
    assert u.rpc_kind(RuntimeError("log query range must not exceed 1000")) == "rpc_range"
    assert u.rpc_kind(RuntimeError("block 5 is beyond the latest block 4")) == "rpc_lag"
    assert u.rpc_kind(RuntimeError("rate limit exceeded")) == "rpc_denied"


def _liq_log(market, blk, liquidator, borrower, m_coll, tx="0x77"):
    return {"address": market, "blockNumber": hex(blk), "transactionHash": tx, "topics": [u.T_LIQ],
            "data": "0x" + (encode(["address"], [liquidator]) + encode(["address"], [borrower]) + encode(["uint256"], [55])
                            + encode(["address"], [m_coll]) + encode(["uint256"], [60])).hex()}


def test_parse_logs():
    w = lambda a: encode(["address"], [a])  # noqa: E731
    n = lambda x: encode(["uint256"], [x])  # noqa: E731
    logs = [
        {"address": A(0xD), "blockNumber": "0x10", "topics": [u.T_BORROW], "data": "0x" + (w(A(7)) + n(1) + n(1) + n(1)).hex()},
        _liq_log(A(0xD), 18, A(9), A(8), A(0xC), tx="0xabc"),
        {"address": A(0xD), "blockNumber": "0x13", "topics": ["0x" + "00" * 32], "data": "0x"},
    ]
    b, liqs = u.parse_logs(logs)
    assert b == {A(7): 16, A(8): 18}
    assert liqs == [{"block": 18, "tx": "0xabc", "liquidator": A(9), "borrower": A(8), "m_debt": A(0xD), "m_coll": A(0xC), "repay": 55}]


class FakeChain:
    """rpc の差し替え：Comptroller・vToken・Liquidator 契約・オラクル・Multicall・試算の契約を、手元の辞書で答える。"""

    def __init__(self, sim="profit"):
        self.head = 5000
        self.comp, self.oracle = A(0xC0A7), A(0x0AC1E)
        self.liquidator_contract = u.VENUS_LIQUIDATOR.lower()
        self.m_debt, self.m_coll, self.m_bnb = u.ANCHOR_MARKET.lower(), A(0xC1), A(0xE1)
        self.under = {self.m_debt: u.USDT.lower(), self.m_coll: A(0xC0)}          # m_bnb には underlying() が無い
        self.markets = [self.m_debt, self.m_coll, self.m_bnb]
        self.price = {self.m_debt: E18, self.m_coll: E18, self.m_bnb: 600 * E18}
        self.borrower = A(0xB0B)
        self.liquidatable = True
        self.sim = sim            # profit / swapshort
        self.profit = 25 * 10 ** 17   # 2.5 ドル
        self.sim_calls = []
        self.logs_extra = []
        self.methods = []
        self.tx_to = {}
        self.no_params = False    # True：closeFactor・ボーナス・liquidatorContract が読めない Comptroller

    def one(self, to, data):
        s, arg = data[:4], data[4:]
        to = to.lower()
        if to == self.comp:
            if s == u.S_ALL:
                return encode(["address[]"], [self.markets])
            if s == u.S_ORACLE:
                return encode(["address"], [self.oracle])
            if s in (u.S_CF, u.S_INC, u.S_LIQC) and self.no_params:
                raise u.RpcError({"code": 3, "message": "execution reverted"})
            if s == u.S_CF:
                return encode(["uint256"], [E18 // 2])
            if s == u.S_INC:
                return encode(["uint256"], [11 * E18 // 10])
            if s == u.S_LIQC:
                return encode(["address"], [self.liquidator_contract])
            if s == u.S_LIQUIDITY:
                hit = self.liquidatable and decode(["address"], arg)[0].lower() == self.borrower
                return encode(["uint256", "uint256", "uint256"], [0, 0, 10 * E18] if hit else [0, 5, 0])
            if s == u.S_ASSETS:
                return encode(["address[]"], [[self.m_debt, self.m_coll]])
        if to == u.VENUS_LIQUIDATOR.lower() and s == u.S_TREASURY_PCT:
            return encode(["uint256"], [5 * E18 // 100])
        if to in self.markets:
            if s == u.S_COMPTROLLER:
                return encode(["address"], [self.comp])
            if s == u.S_UNDERLYING and to in self.under:
                return encode(["address"], [self.under[to]])
            if s == u.S_SNAP:
                bal, bor = (100 * E18, 0) if to == self.m_coll else (0, 90 * E18)
                return encode(["uint256"] * 4, [0, bal, bor, E18])
        if to == self.oracle and s == u.S_PRICE:
            return encode(["uint256"], [self.price[decode(["address"], arg)[0].lower()]])
        raise u.RpcError({"code": 3, "message": "execution reverted"})

    def rpc(self, method, params, timeout=20):
        self.methods.append(method)
        if method == "eth_blockNumber":
            return hex(self.head)
        if method == "eth_gasPrice":
            return hex(10 ** 9)      # 1 gwei
        if method == "eth_getTransactionByHash":
            return {"to": self.tx_to.get(params[0])}
        if method == "eth_getLogs":
            f = params[0]
            assert sorted(f["address"]) == sorted(self.markets) and f["topics"] == [[u.T_BORROW, u.T_LIQ]]
            lo, hi = int(f["fromBlock"], 16), int(f["toBlock"], 16)
            assert hi - lo < u.LOG_CHUNK and hi <= self.head - u.LOG_LAG
            base = [{"address": self.m_debt, "blockNumber": hex(4990), "topics": [u.T_BORROW],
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
                assert len(calls) <= u.MC_CHUNK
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
                args = decode(LIQ_TYPES, data[4:])
                assert data[:4] == u.S_LIQUIDATE
                self.sim_calls.append(args)
                if self.sim == "swapshort":
                    raise u.RpcError({"code": 3, "message": "execution reverted",
                                      "data": "0x" + (u.sel("SwapShort(uint256,uint256)") + encode(["uint256", "uint256"], [1, 2])).hex()})
                return "0x" + encode(["uint256"], [self.profit * args[4] // (45 * E18 * 999 // 1000)]).hex()
            return "0x" + self.one(to, data).hex()
        raise AssertionError(method)


def _state_with_route(ch):
    key = ch.under[ch.m_coll] + "|" + ch.under[ch.m_debt]
    return {"routes": {key: {"t": time.time(), "r": [[[A(0x9001), 0, ch.under[ch.m_debt]]]]}}}


def test_step_counts_verified_profit_once_and_emits_intent(monkeypatch):
    ch = FakeChain()
    monkeypatch.setattr(u, "rpc", ch.rpc)
    st = _state_with_route(ch)
    r = u.step(st)
    assert r["errors"] == 0, r
    # Comptroller は証拠の市場の comptroller() から引いた。Liquidator 契約は相手のものと一致
    assert r["comptroller"] == ch.comp and r["liquidator_check"] == "match"
    assert r["markets"] == 3 and r["native_markets"] == 1 and r["evidence_markets_match"] == [u.ANCHOR_MARKET]
    assert r["params"] == {"cf": 0.5, "inc": 1.1, "treasury_pct": 0.05, "src": {"cf": "chain", "inc": "chain"}}
    assert r["borrowers"] == 1 + len(u.SEED_USERS) and r["shortfall_accounts"] == 1     # 相手が清算した借り手も最初から見る
    assert r["opportunities"] == 1 and r["sim_positive_step"] == 1 and r["positive"] == 1
    # 利益 2.5 ドル − ガス（500,000 × 1 gwei × 600 ドル ＝ 0.3）。L1 の分は無い
    assert r["est_net_usd"] == pytest.approx(2.5 - 0.3, abs=1e-6) and r["native_usd"] == 600.0
    c = r["candidates"][0]
    assert c["result"] == "sim_ok" and c["gas_src"] == "estimate" and c["repay_usd"] == pytest.approx(44.955)
    # 試算した取引の中身：src 0（Morpho）、借入の市場・担保の市場・借り手・返済額（closeFactor 50% の 99.9%）・ルート
    src, md, mc, b, repay, hops, minp = ch.sim_calls[0]
    assert (src, md, mc, b, repay, minp) == (0, ch.m_debt, ch.m_coll, ch.borrower, 45 * E18 * 999 // 1000, 0)
    assert hops == ((A(0x9001), 0, u.USDT.lower()),)
    assert len(ch.sim_calls) == len(u.SIZES)
    # 本番の依頼：同じ calldata で、minProfit だけ試算の利益の半分
    it = r["intents"]
    assert len(it) == 1 and it[0]["chain"] == "bsc" and set(it[0]) == {"chain", "why", "data"}
    args = decode(LIQ_TYPES, bytes.fromhex(it[0]["data"][10:]))
    assert it[0]["data"][:10] == "0x" + u.S_LIQUIDATE.hex() and args[:5] == ch.sim_calls[0][:5] and args[6] == ch.profit // 2
    assert "eth_sendRawTransaction" not in ch.methods and "eth_sendTransaction" not in ch.methods
    json.dumps(r), json.dumps(st)
    # 2 回目：同じ借り手の同じ機会は数え直さない（依頼は出し続ける）
    ch.head += 80
    r2 = u.step(st)
    assert r2["sim_positive_step"] == 0 and r2["est_net_usd"] == 0.0 and r2["sim_positive_now"] == 1 and r2["open_episodes"] == 1
    assert len(r2["intents"]) == 1
    # 他人が清算した（こちらが試算でプラスを見た後のブロック）→ won_race。取引の宛先が相手の契約なら earner_seen
    ch.head += 80
    ch.logs_extra = [_liq_log(ch.m_debt, ch.head - 10, u.VENUS_LIQUIDATOR, ch.borrower, ch.m_coll)]
    ch.tx_to = {"0x77": u.EARNER}
    ch.liquidatable = False
    r3 = u.step(st)
    assert r3["race"] == {"won_race": 1, "lost_race": 0, "unknown": 0} and r3["earner_seen"] == 1
    assert r3["top_liquidators"] == [(u.VENUS_LIQUIDATOR, 1)] and r3["top_callers"] == [(u.EARNER, 1)]
    assert r3["won_examples"][0]["their_tx"] == "0x77" and r3["open_episodes"] == 0
    assert r3["fail_kind"] == {"no_opportunity": 1} and r3["sim_positive_step"] == 0 and "intents" not in r3


def test_step_reports_revert_reason_and_lost_race(monkeypatch):
    ch = FakeChain(sim="swapshort")
    monkeypatch.setattr(u, "rpc", ch.rpc)
    st = _state_with_route(ch)
    r = u.step(st)
    assert r["sim_positive_step"] == 0 and r["est_net_usd"] == 0.0 and r["positive"] == 0 and "intents" not in r
    assert r["opportunities"] == 1 and r["fail_kind"] == {"sim_revert_swap": 1}
    assert r["revert_detail"] == {"SwapShort": 2 * len(u.SIZES)}       # Morpho・Aave の両方で試した
    assert r["candidates"][0]["result"] == "sim_revert_swap"
    r2 = u.step(st)                                                    # だめだった借り手はしばらく飛ばす
    assert r2["skipped_accounts"] == 1 and r2["opportunities"] == 0 and r2["fail_kind"] == {"no_opportunity": 1}
    # 試算でプラスを見ないまま他人が清算 → lost_race（理由コード race_lost）
    ch.head += 100
    ch.logs_extra = [_liq_log(ch.m_debt, ch.head - 5, u.VENUS_LIQUIDATOR, ch.borrower, ch.m_coll, tx="0x78")]
    r3 = u.step(st)
    assert r3["race"]["lost_race"] == 1 and r3["fail_kind"].get("race_lost") == 1 and r3["earner_seen"] == 0


def test_gas_makes_it_negative(monkeypatch):
    ch = FakeChain()
    ch.profit = 2 * 10 ** 17      # 0.2 ドル：ガス 0.3 ドルの後はマイナス
    monkeypatch.setattr(u, "rpc", ch.rpc)
    r = u.step(_state_with_route(ch))
    assert r["sim_positive_step"] == 0 and r["est_net_usd"] == 0.0 and r["fail_kind"] == {"sim_negative": 1}
    assert r["candidates"][0]["net_usd"] < 0 and "intents" not in r


def test_wrong_liquidator_contract_is_reported(monkeypatch):
    """Comptroller の liquidatorContract() が相手の Liquidator 契約と違う → 試算せずに market_config_bad。"""
    ch = FakeChain()
    ch.liquidator_contract = A(0xBAD)
    monkeypatch.setattr(u, "rpc", ch.rpc)
    r = u.step({})
    assert r["fail_kind"] == {"market_config_bad": 1} and r["errors"] == 1 and r["sim_positive_step"] == 0 and ch.sim_calls == []


def test_anchor_market_unreadable_is_reported(monkeypatch):
    ch = FakeChain()
    ch.markets = [A(0xC1), A(0xE1)]          # 証拠の市場が vToken でない（comptroller() が取り消し）
    monkeypatch.setattr(u, "rpc", ch.rpc)
    r = u.step({})
    assert r["fail_kind"] == {"market_config_bad": 1} and r["sim_positive_step"] == 0


def test_unreadable_params_fall_back_to_defaults(monkeypatch):
    """closeFactor・ボーナス・liquidatorContract が読めない Comptroller でも止まらず、既定の値で続ける（どこから取ったかを出す）。"""
    ch = FakeChain()
    ch.no_params = True
    monkeypatch.setattr(u, "rpc", ch.rpc)
    r = u.step(_state_with_route(ch))
    assert r["liquidator_check"] == "unreadable" and r["params"]["src"] == {"cf": "default", "inc": "default"}
    assert r["params"]["cf"] == 0.5 and r["params"]["inc"] == 1.1 and r["sim_positive_step"] == 1


def test_log_range_is_halved_when_refused(monkeypatch):
    ch = FakeChain()
    orig = ch.rpc

    def rpc(method, params, timeout=20):
        if method == "eth_getLogs":
            raise u.RpcError({"code": -32005, "message": "query returned more than 10000 results; block range too large"})
        return orig(method, params, timeout)
    monkeypatch.setattr(u, "rpc", rpc)
    st = {}
    r = u.step(st)
    assert r["fail_kind"].get("rpc_range") == 2 and st["chunk"] == u.LOG_CHUNK // 2      # 新しい側・古い側で 1 回ずつ
    u.step(st)
    assert st["chunk"] == u.LOG_CHUNK // 4


def test_get_logs_splits_addresses_by_ten(monkeypatch):
    calls = []

    def rpc(method, params, timeout=None):
        calls.append(params[0]["address"])
        return [{"blockNumber": hex(100 - len(calls)), "logIndex": "0x0"}]
    monkeypatch.setattr(u, "rpc", rpc)
    out = u.get_logs(["0x%040x" % i for i in range(21)], 1, 2)
    assert [len(a) for a in calls] == [10, 10, 1]
    assert [int(x["blockNumber"], 16) for x in out] == [97, 98, 99]


def test_venues_and_routes_come_from_the_earners_pools(monkeypatch):
    """取引所のアドレスは書かない：相手のプールの factory()・token0()・token1()・fee() から引き、同じプールを最初の候補にする。"""
    coll, debt, fac, other = A(0xC0), u.USDT.lower(), A(0xFAC), A(0x9009)
    p0, p1 = u.EVIDENCE_POOLS[0], u.EVIDENCE_POOLS[1]
    info = {p0: (fac, coll, debt, 500), p1: (fac, coll, u.WNATIVE.lower(), 2500)}

    def fake_multicall(calls):
        out = []
        for to, data in calls:
            s = data[:4]
            if to in info and s in (u.S_FACTORY, u.S_TOKEN0, u.S_TOKEN1):
                out.append((True, encode(["address"], [info[to][(u.S_FACTORY, u.S_TOKEN0, u.S_TOKEN1).index(s)]])))
            elif to in info and s == u.S_FEE:
                out.append((True, encode(["uint256"], [info[to][3]])))
            elif to == fac and s == u.S_V3POOL:
                a, b, fee = decode(["address", "address", "uint24"], data[4:])
                hit = {a.lower(), b.lower()} == {coll, debt} and fee == 100
                out.append((True, encode(["address"], [other if hit else u.ZERO])))
            elif s == u.S_BALANCE:
                out.append((True, encode(["uint256"], [5 if decode(["address"], data[4:])[0].lower() == p0 else 1])))
            else:
                out.append((False, b""))
        return out
    monkeypatch.setattr(u, "multicall", fake_multicall)
    st = {}
    v = u.load_venues(st, time.time())
    assert v["factories"] == [fac] and set(v["fees"]) == set(u.V3_FEES) and st["venues"] is v
    assert v["pools"] == {u.pair_key(coll, debt): [p0], u.pair_key(coll, u.WNATIVE): [p1]}
    routes = u.find_routes(coll, debt, v)
    assert routes[0] == [[p0, 0, debt]] and routes[1] == [[other, 0, debt]]      # 相手のプール（深い方）が先、工場から見つけたプールが次
    assert u.find_routes(debt, debt.upper().replace("0X", "0x"), v) == [[]]
    # 何も読めなければ覚えず、ルートは無い（試算は sim_revert_route になる）
    monkeypatch.setattr(u, "multicall", lambda calls: [(False, b"")] * len(calls))
    st2 = {}
    assert u.load_venues(st2, time.time())["pools"] == {} and "venues" not in st2
    assert u.find_routes(coll, debt, u.load_venues(st2, time.time())) == []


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


ALICE, BOB, CAROL = A(0xA11CE), A(0xB0B), A(0xCA401)
POS = ["address", "uint256", "uint256"]


@pytest.fixture(scope="module")
def env():
    arts = solc_json(UNITDIR / "contracts" / "test" / "Mocks.sol")
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    p = subprocess.Popen([ANVIL, "--port", str(port), "--chain-id", "56", "--silent"])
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
        debt, coll, wbnb = d("Token"), d("Token"), d("WNative")
        oracle = d("MockOracle")
        comp = d("MockComptroller", ["address"], [oracle])
        liq = d("MockVenusLiquidator")
        t(comp, "setLiquidator(address)", ["address"], [liq])
        m_debt = d("MockVToken", ["address", "address"], [debt, comp])
        m_coll = d("MockVToken", ["address", "address"], [coll, comp])
        m_bnb = d("MockVNative", ["address"], [comp])                    # underlying() が無く、redeem でネイティブを送る
        for m, px in ((m_debt, E18), (m_coll, E18), (m_bnb, 600 * E18)):
            t(comp, "add(address)", ["address"], [m])
            t(oracle, "set(address,uint256)", ["address", "uint256"], [m, px])
        morpho, morpho_empty, aave, mc = d("MockMorpho"), d("MockMorpho"), d("MockAave"), d("MockMulticall")
        rate = ["address", "address", "uint256", "uint256"]
        pool_cd = d("MockCLPool", rate, [coll, debt, 1, 1])
        pool_wd = d("MockCLPool", rate, [wbnb, debt, 600, 1])
        cake_cd = d("MockPancakePool", rate, [coll, debt, 1, 1])         # 呼び戻しが pancakeV3SwapCallback のプール
        for to, tok, amt in ((morpho, debt, 10 ** 24), (aave, debt, 10 ** 24), (pool_cd, debt, 10 ** 24), (pool_wd, debt, 10 ** 24),
                             (cake_cd, debt, 10 ** 24), (m_coll, coll, 10 ** 24), (admin, debt, 10 ** 24)):
            t(tok, "mint(address,uint256)", ["address", "uint256"], [to, amt])
        _rpc(url, "anvil_setBalance", [m_bnb, hex(100 * E18)])
        # ALICE：担保 100 C・借入 90 D（担保係数 0.8 → shortfall 10）。BOB：担保 0.25 BNB（150 ドル）・借入 130 D。CAROL：健全
        t(m_coll, "setPosition(address,uint256,uint256)", POS, [ALICE, 100 * E18, 0])
        t(m_debt, "setPosition(address,uint256,uint256)", POS, [ALICE, 0, 90 * E18])
        t(m_bnb, "setPosition(address,uint256,uint256)", POS, [BOB, E18 // 4, 0])
        t(m_debt, "setPosition(address,uint256,uint256)", POS, [BOB, 0, 130 * E18])
        t(m_coll, "setPosition(address,uint256,uint256)", POS, [CAROL, 100 * E18, 0])
        t(m_debt, "setPosition(address,uint256,uint256)", POS, [CAROL, 0, 10 * E18])
        _rpc(url, "anvil_mine", [hex(u.LOG_LAG + 1)])
        lower = lambda x: x.lower()  # noqa: E731
        yield {"url": url, "admin": admin, "debt": lower(debt), "coll": lower(coll), "wbnb": lower(wbnb), "comp": lower(comp),
               "liq": lower(liq), "m_debt": lower(m_debt), "m_coll": lower(m_coll), "m_bnb": lower(m_bnb), "morpho": morpho,
               "morpho_empty": morpho_empty, "aave": aave, "mc": mc, "pool_cd": pool_cd, "pool_wd": pool_wd, "cake_cd": cake_cd}
    finally:
        p.terminate()


def _point(monkeypatch, env, morpho=None):
    monkeypatch.setattr(u, "RELAY", env["url"])
    monkeypatch.setattr(u, "ANCHOR_MARKET", env["m_debt"])
    monkeypatch.setattr(u, "VENUS_LIQUIDATOR", env["liq"])
    monkeypatch.setattr(u, "MORPHO", morpho or env["morpho"])
    monkeypatch.setattr(u, "AAVE_POOL", env["aave"])
    monkeypatch.setattr(u, "WNATIVE", env["wbnb"])
    monkeypatch.setattr(u, "MULTICALL3", env["mc"])
    monkeypatch.setattr(u, "SEED_USERS", ())


def _state(env):
    now = time.time()
    return {"routes": {env["coll"] + "|" + env["debt"]: {"t": now, "r": [[[env["pool_cd"], 0, env["debt"]]]]},
                       env["wbnb"] + "|" + env["debt"]: {"t": now, "r": [[[env["pool_wd"], 0, env["debt"]]]]}}}


def _ours(seized):
    """Liquidator 契約のまねが呼び手に渡す分（国庫の分 ＝ 返済額の 5% ぶんを除く）。"""
    return seized - seized * (5 * E18 // 100) // (11 * E18 // 10)


def _sim(data, frm=None):
    return decode(["uint256"], u.call(u.DRY_ADDR, data, frm=frm or u.DRY_OWNER, override=u.dry_override()))[0]


@need_evm
def test_embedded_bytecode_matches_source():
    """unit.py に埋め込んだ実行後バイトコードが、live/Contract.sol を今コンパイルしたものと同じ（末尾のメタデータは除く）。"""
    now = solc_json(UNITDIR / "live" / "Contract.sol")["VenusLiquidator"]["bin-runtime"]
    assert len(now) > 2000 and u.RUNTIME[2:-106] == now[:-106]


@need_evm
def test_evm_simulate_exact_profit_through_the_liquidator_contract(env, monkeypatch):
    _point(monkeypatch, env)
    st = _state(env)
    u.load_markets(st, time.time())
    assert st["comptroller"] == env["comp"] and st["liquidator_check"] == "match" and st["treasury_pct"] == 0.05
    assert st["cf"] == E18 // 2 and st["inc"] == 11 * E18 // 10 and len(st["markets"]) == 3
    assert st["natives"] == [env["m_bnb"]] and st["markets"][env["m_bnb"]] == env["wbnb"]
    pair = u.pick_pair(u.positions_of(st, ALICE), st["cf"], st["inc"], st["natives"])
    assert pair["m_debt"] == env["m_debt"] and pair["m_coll"] == env["m_coll"]
    repay = 45 * E18 * 999 // 1000
    assert pair["repay"] == repay
    reverts = []
    best = u.simulate(st, ALICE, pair, time.time(), time.time() + 60, reverts)
    # 返済 44.955 → 担保 49.4505（ボーナス 10%）のうち国庫の分を除いた 47.20275 が届く → 1:1 で換金 → 利益 ＝ 返済の約 5%。Morpho で、全額が最良
    assert best["src"] == 0 and best["repay"] == repay and reverts == []
    assert best["profit"] == _ours(repay * 11 // 10) - repay and best["profit"] == pytest.approx(repay * 0.05, rel=1e-9)
    gas, src = u.gas_of(best["data"])
    assert src == "estimate" and 100_000 < gas < 1_500_000
    route = st["routes"][env["coll"] + "|" + env["debt"]]["r"][0]
    # 呼び戻しの名前が違うプール（pancakeV3SwapCallback）でも同じ利益
    assert _sim(u.liq_data(0, env["m_debt"], env["m_coll"], ALICE, repay, [[env["cake_cd"], 0, env["debt"]]])) == best["profit"]
    # 利益が minProfit に届かなければ契約ごとリバート（本番での最大損失はガス代だけ）
    with pytest.raises(u.RpcError) as ei:
        _sim(u.liq_data(0, env["m_debt"], env["m_coll"], ALICE, repay, route, 5 * E18))
    assert u.classify_revert(ei.value) == ("sim_negative", "NotEnoughProfit")
    # owner 以外は呼べない
    with pytest.raises(u.RpcError) as ei:
        _sim(best["data"], frm=A(0xBAD))
    assert ei.value.data[:10] == "0x" + u.sel("NotOwner()").hex()
    # 健全な借り手・返しすぎは Liquidator 契約が文字列で断る → 名前の無い sim_revert_protocol
    for who, amt in ((CAROL, E18), (ALICE, 80 * E18)):
        with pytest.raises(u.RpcError) as ei:
            _sim(u.liq_data(0, env["m_debt"], env["m_coll"], who, amt, route))
        assert u.classify_revert(ei.value)[0] == "sim_revert_protocol"
    # ルートの最後が借入の資産でない
    with pytest.raises(u.RpcError) as ei:
        _sim(u.liq_data(0, env["m_debt"], env["m_coll"], ALICE, repay, [[env["pool_cd"], 0, env["coll"]]]))
    assert u.classify_revert(ei.value) == ("sim_revert_route", "BadRoute")
    # 清算の外から呼び戻し・貸し手のコールバックを呼んでも、何も払わずに取り消す
    cbs = [u.sel(n + "(int256,int256,bytes)") + encode(["int256", "int256", "bytes"], [10 ** 6, 0, b""])
           for n in ("pancakeV3SwapCallback", "uniswapV3SwapCallback")]
    cbs.append(u.sel("onMorphoFlashLoan(uint256,bytes)") + encode(["uint256", "bytes"], [1, b""]))
    for cb in cbs:
        for frm in (env["cake_cd"], env["morpho"], u.DRY_OWNER, A(0xBAD)):
            with pytest.raises(u.RpcError) as ei:
                u.call(u.DRY_ADDR, cb, frm=frm, override=u.dry_override())
            assert ei.value.data[:10] == "0x" + u.sel("BadCallback()").hex()


@need_evm
def test_evm_direct_liquidation_is_refused_like_venus(env, monkeypatch):
    """まねの vToken は、Liquidator 契約ごしでない清算を番号 1 で断る（＝ fb_liq_moonwell_base の形では取れない、の確認）。"""
    _point(monkeypatch, env)
    _tx(env["url"], env["admin"], env["debt"], "approve(address,uint256)", ["address", "uint256"], [env["m_debt"], 45 * E18])
    data = u.sel("liquidateBorrow(address,uint256,address)") + encode(["address", "uint256", "address"], [ALICE, 45 * E18, env["m_coll"]])
    ret = _rpc(env["url"], "eth_call", [{"from": env["admin"], "to": env["m_debt"], "data": "0x" + data.hex()}, "latest"])
    assert int(ret, 16) == 1


@need_evm
def test_evm_falls_back_to_aave_and_wraps_native_collateral(env, monkeypatch):
    _point(monkeypatch, env, morpho=env["morpho_empty"])       # Morpho に借入の資産が無い → Aave v3（手数料 0.05%）
    st = _state(env)
    u.load_markets(st, time.time())
    pair = u.pick_pair(u.positions_of(st, BOB), st["cf"], st["inc"], st["natives"])
    assert pair["m_coll"] == env["m_bnb"] and pair["repay"] == 65 * E18 * 999 // 1000
    reverts = []
    best = u.simulate(st, BOB, pair, time.time(), time.time() + 60, reverts)
    repay = pair["repay"]
    seized = repay * E18 // (600 * E18) * (11 * E18 // 10) // E18     # ネイティブで届き、契約が WBNB に包む（担保の資産は wnative とみなす）
    assert best["src"] == 1 and best["repay"] == repay
    assert best["profit"] == _ours(seized) * 600 - repay - repay * 5 // 10000
    assert len(reverts) == len(u.SIZES)        # Morpho での 4 回はリバート


@need_evm
def test_evm_full_step_and_race(env, monkeypatch):
    _point(monkeypatch, env)
    monkeypatch.setattr(u, "EARNER", env["liq"])       # このテストでは他人（admin）が Liquidator 契約を直接呼ぶ。宛先の数え方を確かめる
    st = _state(env)
    r = u.step(st)
    for k in REQUIRED:
        assert k in r
    assert r["errors"] == 0, r
    assert r["markets"] == 3 and r["borrowers"] == 3 and r["shortfall_accounts"] == 2 and r["liquidator_check"] == "match"
    assert r["opportunities"] == 2 and r["sim_positive_step"] == 2 and r["positive"] == 2 and len(r["intents"]) == 2
    by = {c["borrower"]: c for c in r["candidates"]}
    assert by[ALICE]["profit_usd"] == pytest.approx(44.955 * 0.05, abs=1e-4) and by[BOB]["profit_usd"] == pytest.approx(64.935 * 0.05, abs=1e-3)
    assert r["est_net_usd"] == pytest.approx(sum(c["net_usd"] for c in r["candidates"]), abs=1e-5)
    assert all(c["gas_src"] == "estimate" and 0 < c["net_usd"] < c["profit_usd"] for c in r["candidates"])
    assert r["native_usd"] == 600.0 and r["fail_kind"] == {}
    # 依頼の calldata をそのまま試算すると通る（minProfit は利益の半分）
    assert all(_sim(bytes.fromhex(it["data"][2:])) > 0 for it in r["intents"])
    # eth_call だけなので、チェーンの状態は変わっていない
    snap = decode(["uint256"] * 4, bytes.fromhex(_rpc(env["url"], "eth_call", [
        {"to": env["m_debt"], "data": "0x" + (u.S_SNAP + encode(["address"], [ALICE])).hex()}, "latest"])[2:]))
    assert snap[2] == 90 * E18
    # 他人（admin）が Liquidator 契約ごしに ALICE を清算 → 次の回で won_race（こちらは前のブロックでプラスを見ていた）
    _tx(env["url"], env["admin"], env["debt"], "approve(address,uint256)", ["address", "uint256"], [env["liq"], 45 * E18])
    _tx(env["url"], env["admin"], env["liq"], "liquidateBorrow(address,address,uint256,address)",
        ["address", "address", "uint256", "address"], [env["m_debt"], ALICE, 45 * E18, env["m_coll"]])
    _rpc(env["url"], "anvil_mine", [hex(u.LOG_LAG + 1)])
    r2 = u.step(st)
    assert r2["race"]["won_race"] == 1 and r2["third_party_liqs"] == 1
    assert r2["top_liquidators"][0][0] == env["liq"] and r2["top_callers"] == [(env["liq"], 1)] and r2["earner_seen"] == 1
    # BOB は同じ機会のまま（数え直さない）。ALICE は半分清算されてもまだ shortfall（担保 50.5×0.8 < 借入 45）→ 残りは新しい機会として 1 回
    assert r2["sim_positive_step"] == 1 and r2["shortfall_accounts"] == 2 and r2["sim_positive_now"] == 2
    r3 = u.step(st)
    assert r3["sim_positive_step"] == 0 and r3["est_net_usd"] == 0.0 and r3["open_episodes"] == 2
