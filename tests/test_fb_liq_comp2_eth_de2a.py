"""bots/fb_liq_comp2_eth_de2a のテスト（tests/test_fb_liq_comp2_base_fd68.py を写して、Ethereum 向けに変えた点に合わせた）。

ネットワークなし（rpc を手元のにせチェーンに差し替える）。契約と埋め込みのバイトコードは fb_liq_moonwell_base と 1 字も違わない写しなので、
anvil で契約を動かすテストは写していない（元の tests/test_fb_liq_moonwell_base.py・test_fb_liq_comp2_base_fd68.py が同じバイトコードを動かす）。
solc があれば、埋め込みのバイトコードが live/Contract.sol を今コンパイルしたものと同じことだけ確かめる。
"""
import hashlib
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

UNIT = "fb_liq_comp2_eth_de2a"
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
SOLC = tool("solc")
need_solc = pytest.mark.skipif(not SOLC, reason="solc が無い")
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
    assert u.RELAY == "http://127.0.0.1:8545/paper/ethereum" and u.CHAIN == "ethereum"
    man = (UNITDIR / "manifest.yaml").read_text()
    for key in ("name: " + UNIT, "type:", "template:", "earner_evidence:", "chain: ethereum", "exploration_only: false"):
        assert key in man
    # まねた相手と証拠は、単位の先頭にも manifest にも書く
    for x in (u.EARNER, u.EARNER_CONTRACT, u.EVIDENCE_TX, u.EVIDENCE_TARGETS[0], u.EVIDENCE_UNDERLYING):
        assert x in man and x in src.split('"""')[1]
    assert "import quantdesk" not in src and "from bots" not in src and "from quantdesk" not in src
    # 本番用の契約：機械の関門の静的検査を通り、calldata の関数が entry と同じ、constructor の引数が単位の設定と同じ
    sol = (UNITDIR / "live" / "Contract.sol").read_text()
    cfg = ai_live.load_yaml_flat(UNITDIR / "live" / "live.yaml")
    assert cfg["guarantor"] == "atomic_revert" and cfg["entry"] == "liquidate" and cfg["chains"] == ["ethereum"]
    assert cfg["contract"] == "CForkLiquidator"
    assert ai_live.static_check(sol, cfg["entry"]) == []
    assert ai_live.selector_of(sol, cfg["entry"]) == "0x" + u.S_LIQUIDATE.hex()
    assert [a.lower() for a in cfg["args_ethereum"]] == [x.lower() for x in (u.MORPHO, u.AAVE_POOL, u.WETH)]
    assert not (ROOT / "live" / "ai_reviewed.json").read_text().count('"' + UNIT + '"')   # 関門まかせ（載せない）


def test_not_a_duplicate_of_existing_units():
    """同じ市場（cToken 0xde2af899…）を見る単位・本番が他に無い。"""
    hits = []
    for base in (ROOT / "bots", ROOT / "live" / "bots"):
        for p in base.glob("*/*.py"):
            if p.parent.name != UNIT and u.EVIDENCE_TARGETS[0] in p.read_text(errors="ignore").lower():
                hits.append(p.parent.name)
    assert hits == []


def test_contract_and_bytecode_are_the_reviewed_ones():
    """契約は Opus が確かめた CForkLiquidator と 1 字も違わない。埋め込みのバイトコードも元の単位のものと同じ。"""
    mine = (UNITDIR / "live" / "Contract.sol").read_bytes()
    assert hashlib.sha256(mine).hexdigest() == REVIEWED_SHA256
    base = ROOT / "bots" / "fb_liq_moonwell_base"
    if base.exists():
        assert (base / "live" / "Contract.sol").read_bytes() == mine
        spec = importlib.util.spec_from_file_location("fb_liq_moonwell_base_unit_ref", base / "unit.py")
        ref = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(ref)
        assert ref.RUNTIME == u.RUNTIME and ref.S_LIQUIDATE == u.S_LIQUIDATE


@need_solc
def test_embedded_bytecode_matches_source():
    now = solc_json(UNITDIR / "live" / "Contract.sol")["CForkLiquidator"]["bin-runtime"]
    assert len(now) > 2000 and u.RUNTIME[2:-106] == now[:-106]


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
    # 相手の形：借入の市場も担保の市場も同じ、ルートは空
    data = u.liq_data(0, A(1), A(1), A(3), 12345, [], 7)
    assert data[:4] == u.S_LIQUIDATE
    src, md, mc, b, repay, hops, minp = decode(
        ["uint8", "address", "address", "address", "uint256", "(address,uint8,address)[]", "uint256"], data[4:])
    assert (src, md, mc, b, repay, minp, hops) == (0, A(1), A(1), A(3), 12345, 7, ())
    o = u.dry_override()[u.DRY_ADDR]
    assert o["code"] == u.RUNTIME and u.RUNTIME.startswith("0x") and len(o["stateDiff"]) == 4
    assert o["stateDiff"]["0x" + "00" * 31 + "00"].endswith(u.DRY_OWNER[2:].lower())
    assert o["stateDiff"]["0x" + "00" * 31 + "01"].endswith(u.MORPHO[2:].lower())
    assert o["stateDiff"]["0x" + "00" * 31 + "02"].endswith(u.AAVE_POOL[2:].lower())
    assert o["stateDiff"]["0x" + "00" * 31 + "03"].endswith(u.WETH[2:].lower())


def test_profit_math_and_units():
    # 18 桁の資産・価格 5000e18。利益 0.0002 枚 ＝ 1 ドル。ガス 400,000 × 1 gwei × 1500 ドル ＝ 0.6 ドル
    p, cost, net = u.net_usd(2 * 10 ** 14, 5000 * 10 ** 18, 400_000, 10 ** 9, 1500.0)
    assert p == pytest.approx(1.0) and cost == pytest.approx(0.6) and net == pytest.approx(0.4)
    # ガスが 3 gwei ならマイナス
    assert u.net_usd(2 * 10 ** 14, 5000 * 10 ** 18, 400_000, 3 * 10 ** 9, 1500.0)[2] < 0
    # ETH 建てのオラクル（価格 3.3333 ETH、目盛り 1 つ ＝ 1500 ドル）でも同じドルになる
    p2, _, _ = u.net_usd(2 * 10 ** 14, 5000 * 10 ** 18 * 10 // 15000, 400_000, 10 ** 9, 1500.0, 1500.0)
    assert p2 == pytest.approx(1.0, rel=1e-3)
    # ETH の価格：USDC が token0 のプールで 1 ETH ＝ 3000 USDC
    s = int(math.sqrt(1e12 / 3000) * 2 ** 96)
    assert u.eth_from_sqrt(s, True) == pytest.approx(3000, rel=1e-9)
    assert u.eth_from_sqrt(int(math.sqrt(3000 / 1e12) * 2 ** 96), False) == pytest.approx(3000, rel=1e-9)
    assert u.eth_from_sqrt(0, True) == 0.0
    assert u.USDC.lower() < u.WETH.lower()       # Ethereum では USDC が token0
    # 目盛り：USDC の市場が 1 前後ならドル建て、ETH 建てなら逆数、USDC が無く WETH が 1 前後なら ETH の価格、どれも無ければドル建てとみなす
    mk = {A(1): u.USDC.lower(), A(2): u.WETH.lower(), A(3): A(0x99)}
    assert u.quote_scale(mk, {A(1): 10 ** 30}, 1500.0) == (1.0, "usdc_market_usd")
    sc, how = u.quote_scale(mk, {A(1): 10 ** 30 // 1500}, 1500.0)
    assert how == "usdc_market" and sc == pytest.approx(1500.0, rel=1e-6)
    assert u.quote_scale({A(2): u.WETH.lower()}, {A(2): 10 ** 18}, 1500.0) == (1500.0, "weth_is_one")
    assert u.quote_scale({A(2): u.WETH.lower()}, {A(2): 1500 * 10 ** 18}, 1500.0) == (1.0, "default")
    assert u.quote_scale({A(3): A(0x99)}, {}, 1500.0) == (1.0, "default")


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
    assert u.pick_pair([pos[1]], e18 // 2, 11 * e18 // 10) is None
    # 相手の形：借入も担保も同じ市場（預けた資産を自分で借りている）。目盛りが ETH 建て（scale 1500）ならドルの表示だけ変わる
    same = [{"m": A(5), "bal": 100 * e18, "borrow": 95 * e18, "rate": e18, "price": e18}]
    p = u.pick_pair(same, e18 // 2, 108 * e18 // 100, 1500.0)
    assert p["m_debt"] == p["m_coll"] == A(5) and p["repay"] == 95 * e18 // 2 * 999 // 1000
    assert p["repay_usd"] == pytest.approx(47.5 * 0.999 * 1500)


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
    assert u.rpc_kind(RuntimeError("rate limit exceeded")) == "rpc_denied"


def test_parse_logs():
    w = lambda a: encode(["address"], [a])  # noqa: E731
    n = lambda x: encode(["uint256"], [x])  # noqa: E731
    logs = [
        {"address": A(0xD), "blockNumber": "0x10", "topics": [u.T_BORROW], "data": "0x" + (w(A(7)) + n(1) + n(1) + n(1)).hex()},
        {"address": A(0xD), "blockNumber": "0x12", "transactionHash": "0xabc", "topics": [u.T_LIQ],
         "data": "0x" + (w(A(9)) + w(A(8)) + n(55) + w(A(0xD)) + n(60)).hex()},
        {"address": A(0xD), "blockNumber": "0x13", "topics": ["0x" + "00" * 32], "data": "0x"},
    ]
    b, liqs = u.parse_logs(logs)
    assert b == {A(7): 16, A(8): 18}
    assert liqs == [{"block": 18, "tx": "0xabc", "liquidator": A(9), "borrower": A(8), "m_debt": A(0xD), "m_coll": A(0xD), "repay": 55}]


E18 = 10 ** 18
ASSET_PRICE = 5000 * E18      # にせの値（18 桁の資産のドル価格）


class FakeChain:
    """rpc の差し替え：Comptroller・cToken・オラクル・Multicall・ETH の価格のプール・試算の契約を、手元の辞書で答える。
    借り手は相手の証拠と同じ形：証拠の市場（m_ev）に預けて、同じ市場から借りている。"""

    def __init__(self, sim="profit", eth_quoted=False):
        self.head = 1000
        self.comp, self.oracle, self.pool = A(0xC0FFEE), A(0x0AC1E), A(0xE7B)
        self.m_ev, self.m_usdc, self.m_eth = u.EVIDENCE_TARGETS[0], A(0xC1), A(0xCE)
        self.eth_usd = 1500.0
        self.gas_price = 10 ** 9          # 1 gwei
        self.under = {self.m_ev: u.EVIDENCE_UNDERLYING, self.m_usdc: u.USDC.lower()}
        self.all_markets = [self.m_ev, self.m_usdc, self.m_eth]       # m_eth は underlying() が無い（ネイティブの市場）→ 使わない
        q = 1500 if eth_quoted else 1                                  # ETH 建てのオラクルなら価格は 1500 分の 1
        self.price = {self.m_ev: ASSET_PRICE // q, self.m_usdc: 10 ** 30 // q}
        self.borrower = A(0xB0B)
        self.liquidatable = True
        self.bal, self.borrow = 10 ** 16, 8 * 10 ** 15                 # 預け 0.01 枚（50 ドル）・借入 0.008 枚（40 ドル）
        self.sim = sim                    # profit / protocol
        self.bonus_bps = 800              # 試算の利益 ＝ 返済額の 8%
        self.pool_ok = True
        self.morpho_bal = 10 ** 20
        self.sim_calls = []
        self.logs_extra = []
        self.methods = []
        self.log_calls = 0

    def one(self, to, data):
        s, arg = data[:4], data[4:]
        to = to.lower()
        if to == self.comp:
            if s == u.S_ALL:
                return encode(["address[]"], [self.all_markets])
            if s == u.S_CF:
                return encode(["uint256"], [E18 // 2])
            if s == u.S_INC:
                return encode(["uint256"], [108 * E18 // 100])
            if s == u.S_ORACLE:
                return encode(["address"], [self.oracle])
            if s == u.S_LIQUIDITY:
                return encode(["uint256", "uint256", "uint256"], [0, 0, 10 * E18] if self.liquidatable else [0, 5, 0])
            if s == u.S_ASSETS:
                return encode(["address[]"], [[self.m_ev, self.m_eth]])
        if to in self.under or to == self.m_eth:
            if s == u.S_COMPTROLLER:
                return encode(["address"], [self.comp])
            if s == u.S_UNDERLYING and to in self.under:
                return encode(["address"], [self.under[to]])
            if s == u.S_SNAP and to == self.m_ev:
                return encode(["uint256"] * 4, [0, self.bal, self.borrow, E18])
        if to == self.oracle and s == u.S_PRICE:
            return encode(["uint256"], [self.price[decode(["address"], arg)[0].lower()]])
        if to == u.UNI_V3_FACTORY.lower() and s == u.S_V3POOL and self.pool_ok:
            a, b, fee = decode(["address", "address", "uint24"], arg)
            assert {a.lower(), b.lower()} == {u.WETH.lower(), u.USDC.lower()} and fee == u.ETH_USD_FEE
            return encode(["address"], [self.pool])
        if to == self.pool and s == u.S_SLOT0 and self.pool_ok:
            return encode(["uint160", "int24"], [int(math.sqrt(1e12 / self.eth_usd) * 2 ** 96), 0])
        if to == u.EVIDENCE_UNDERLYING and s == u.S_BALANCE:
            assert decode(["address"], arg)[0].lower() == u.MORPHO.lower()
            return encode(["uint256"], [self.morpho_bal])
        raise u.RpcError({"code": 3, "message": "execution reverted"})

    def rpc(self, method, params, timeout=20):
        self.methods.append(method)
        if method == "eth_blockNumber":
            return hex(self.head)
        if method == "eth_gasPrice":
            return hex(self.gas_price)
        if method == "eth_getLogs":
            self.log_calls += 1
            f = params[0]
            assert sorted(f["address"]) == sorted(self.under) and f["topics"] == [[u.T_BORROW, u.T_LIQ]]
            lo, hi = int(f["fromBlock"], 16), int(f["toBlock"], 16)
            assert hi - lo < u.LOG_CHUNK
            base = [{"address": self.m_ev, "blockNumber": hex(990), "topics": [u.T_BORROW],
                     "data": "0x" + (encode(["address"], [self.borrower]) + b"\x00" * 96).hex()}]
            return [lg for lg in base + self.logs_extra if lo <= int(lg["blockNumber"], 16) <= hi]
        if method == "eth_estimateGas":
            assert params[2] == u.dry_override()
            return hex(400_000)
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
                assert data[:4] == u.S_LIQUIDATE
                args = decode(["uint8", "address", "address", "address", "uint256", "(address,uint8,address)[]", "uint256"], data[4:])
                self.sim_calls.append(args)
                if self.sim == "protocol":
                    raise u.RpcError({"code": 3, "message": "execution reverted",
                                      "data": "0x" + (u.sel("LiquidateFailed(uint256)") + encode(["uint256"], [3])).hex()})
                return "0x" + encode(["uint256"], [args[4] * self.bonus_bps // 10000]).hex()
            return "0x" + self.one(to, data).hex()
        raise AssertionError(method)


FULL = 4 * 10 ** 15 * 999 // 1000      # 借入 0.008 枚 × closeFactor 50% × 99.9%


def _liq_log(ch, liquidator, tx, back=10):
    return {"address": ch.m_ev, "blockNumber": hex(ch.head - back), "transactionHash": tx, "topics": [u.T_LIQ],
            "data": "0x" + (encode(["address"], [liquidator]) + encode(["address"], [ch.borrower]) + encode(["uint256"], [1])
                            + encode(["address"], [ch.m_ev]) + encode(["uint256"], [1])).hex()}


def test_step_same_asset_like_the_earner(monkeypatch):
    """相手の形：同じ市場で借りて預けている借り手 → ルートは空（売らない）。Morpho（src 0）で通り、ガス後プラスを 1 回だけ数える。"""
    ch = FakeChain()
    monkeypatch.setattr(u, "rpc", ch.rpc)
    st = {}
    r = u.step(st)
    assert r["errors"] == 0, r
    # ネイティブの市場（underlying() が無い）は使わない
    assert r["markets"] == 2 and r["markets_skipped"] == 1 and r["borrowers"] == 1 and r["shortfall_accounts"] == 1
    assert r["comptroller"] == ch.comp and r["evidence_markets_match"] == list(u.EVIDENCE_TARGETS)
    assert r["evidence_underlying_match"] is True
    assert r["eth_usd"] == pytest.approx(1500.0, abs=0.01) and r["eth_src"] == "pool"
    assert r["unit_src"] == "usdc_market_usd" and r["unit_scale"] == 1.0
    assert r["opportunities"] == 1 and r["sim_positive_step"] == 1 and r["positive"] == 1
    c = r["candidates"][0]
    assert c["result"] == "sim_ok" and c["same_asset"] is True and c["hops"] == 0 and c["src"] == 0 and c["gas_src"] == "estimate"
    assert c["repay_usd"] == pytest.approx(19.98)
    # 利益：返済 19.98 ドルの 8% ＝ 1.5984 ドル。ガス 400,000 × 1 gwei × 1500 ドル ＝ 0.6 ドル
    assert c["profit_usd"] == pytest.approx(1.5984, abs=1e-4) and c["gas_usd"] == pytest.approx(0.6, abs=1e-3)
    assert r["est_net_usd"] == pytest.approx(0.9984, abs=1e-3)
    # 試算した取引の中身：src 0（Morpho）、借入の市場 ＝ 担保の市場 ＝ 証拠の市場、ルートなし
    src, md, mc, b, repay, hops, minp = ch.sim_calls[0]
    assert (src, md, mc, b, repay, hops, minp) == (0, ch.m_ev, ch.m_ev, ch.borrower, FULL, (), 0)
    assert len(ch.sim_calls) == len(u.SIZES)       # 大きさを全部試し、最大の利益（全額）を選んだ。src 0 で通ったので src 1 は試さない
    # 本番の依頼：fb_liq_moonwell_base と同じ形。minProfit は試算の利益の半分
    it = r["intents"][0]
    assert set(it) == {"chain", "why", "data"} and it["chain"] == "ethereum" and it["data"][:10] == "0x" + u.S_LIQUIDATE.hex()
    args = decode(["uint8", "address", "address", "address", "uint256", "(address,uint8,address)[]", "uint256"], bytes.fromhex(it["data"][10:]))
    profit = FULL * 800 // 10000
    # 12-18 P69：minProfit は利益の半分とガス代の 1.5 倍の大きい方（ここはガス 0.6 ドル × 1.5 ＞ 利益 1.5984 ドルの半分）
    assert args[4] == FULL and args[6] == u.min_profit_floor(profit, c["profit_usd"], c["gas_usd"]) > profit // 2 and args[5] == ()
    assert "eth_sendRawTransaction" not in ch.methods and "eth_sendTransaction" not in ch.methods
    json.dumps(r), json.dumps(st)
    # 2 回目：同じ借り手の同じ機会は数え直さない
    ch.head += 20
    r2 = u.step(st)
    assert r2["sim_positive_step"] == 0 and r2["est_net_usd"] == 0.0 and r2["sim_positive_now"] == 1 and r2["open_episodes"] == 1
    # 相手が清算した（こちらが試算でプラスを見た後のブロック）→ won_race
    ch.head += 20
    ch.logs_extra = [_liq_log(ch, u.EARNER_CONTRACT, "0x77")]
    ch.liquidatable = False
    r3 = u.step(st)
    assert r3["race"] == {"won_race": 1, "lost_race": 0, "unknown": 0} and r3["earner_seen"] == 1
    assert r3["won_examples"][0]["their_tx"] == "0x77" and r3["open_episodes"] == 0
    assert r3["fail_kind"] == {"no_opportunity": 1} and r3["sim_positive_step"] == 0


def test_eth_quoted_oracle_gives_the_same_dollars(monkeypatch):
    """オラクルが ETH 建て（USDC の価格が 1500 分の 1）でも、ドルの数字は同じ。"""
    ch = FakeChain(eth_quoted=True)
    monkeypatch.setattr(u, "rpc", ch.rpc)
    r = u.step({})
    assert r["unit_src"] == "usdc_market" and r["unit_scale"] == pytest.approx(1500.0, rel=1e-3)
    c = r["candidates"][0]
    assert c["repay_usd"] == pytest.approx(19.98, rel=2e-3) and c["profit_usd"] == pytest.approx(1.5984, rel=2e-3)
    assert r["sim_positive_step"] == 1 and r["est_net_usd"] == pytest.approx(0.9984, abs=5e-3)


def test_revert_reason_morpho_liquidity_and_lost_race(monkeypatch):
    ch = FakeChain(sim="protocol")
    ch.morpho_bal = 0
    monkeypatch.setattr(u, "rpc", ch.rpc)
    st = {}
    r = u.step(st)
    assert r["sim_positive_step"] == 0 and r["est_net_usd"] == 0.0 and r["positive"] == 0 and "intents" not in r
    assert r["opportunities"] == 1 and r["fail_kind"] == {"sim_revert_protocol": 1}
    assert r["revert_detail"] == {"LiquidateFailed": 2 * len(u.SIZES)}       # Morpho・Aave の両方で試した
    c = r["candidates"][0]
    assert c["result"] == "sim_revert_protocol" and c["morpho_has"] is False      # Morpho にその資産が無いことが分かる
    # だめだった借り手はしばらく飛ばす
    r2 = u.step(st)
    assert r2["skipped_accounts"] == 1 and r2["opportunities"] == 0 and r2["fail_kind"] == {"no_opportunity": 1}
    # 試算でプラスを見ないまま他人が清算 → lost_race（理由コード race_lost）
    ch.head += 100
    ch.logs_extra = [_liq_log(ch, A(0x51), "0x78", back=5)]
    r3 = u.step(st)
    assert r3["race"]["lost_race"] == 1 and r3["fail_kind"].get("race_lost") == 1 and r3["earner_seen"] == 0


def test_gas_makes_it_negative(monkeypatch):
    ch = FakeChain()
    ch.gas_price = 5 * 10 ** 9      # 5 gwei：ガス 3 ドル > 利益 1.6 ドル
    monkeypatch.setattr(u, "rpc", ch.rpc)
    r = u.step({})
    assert r["sim_positive_step"] == 0 and r["est_net_usd"] == 0.0 and r["fail_kind"] == {"sim_negative": 1}
    assert r["candidates"][0]["net_usd"] < 0 and "intents" not in r


def test_repay_below_the_floor_is_dust(monkeypatch):
    ch = FakeChain()
    ch.borrow = 6 * 10 ** 14        # 借入 0.0006 枚（3 ドル）→ 返済 1.5 ドル < 2 ドル
    monkeypatch.setattr(u, "rpc", ch.rpc)
    r = u.step({})
    assert r["fail_kind"] == {"dust_skipped": 1} and r["opportunities"] == 0 and ch.sim_calls == []


def test_eth_price_falls_back_and_missing_price_is_not_counted(monkeypatch):
    # プールが読めず、WETH の市場も無い → ETH の価格なし → 試算しない（price_unreliable）
    ch = FakeChain()
    ch.pool_ok = False
    monkeypatch.setattr(u, "rpc", ch.rpc)
    r = u.step({})
    assert r["eth_usd"] == 0.0 and r["eth_src"] == "none" and r["fail_kind"] == {"price_unreliable": 1}
    assert r["opportunities"] == 0 and ch.sim_calls == [] and r["sim_positive_step"] == 0
    # WETH を裏付けにする市場があれば、そのオラクル価格に戻る
    ch = FakeChain()
    ch.pool_ok = False
    m_weth = A(0xC2)
    ch.under[m_weth] = u.WETH.lower()
    ch.all_markets.append(m_weth)
    ch.price[m_weth] = 1500 * E18
    monkeypatch.setattr(u, "rpc", ch.rpc)
    r = u.step({})
    assert r["eth_usd"] == 1500.0 and r["eth_src"] == "market_oracle" and r["sim_positive_step"] == 1


def test_wrong_market_config_is_reported(monkeypatch):
    # 証拠の市場の comptroller() が読めない
    ch = FakeChain()
    monkeypatch.setattr(u, "rpc", ch.rpc)
    monkeypatch.setattr(u, "EVIDENCE_TARGETS", (A(0xBAD),))
    r = u.step({})
    assert r["fail_kind"] == {"market_config_bad": 1} and r["errors"] == 1 and r["sim_positive_step"] == 0
    monkeypatch.undo()
    # Comptroller は引けるが、その市場の一覧に証拠の市場が無い
    ch = FakeChain()
    ch.all_markets = [ch.m_usdc]
    monkeypatch.setattr(u, "rpc", ch.rpc)
    r = u.step({})
    assert r["fail_kind"] == {"market_config_bad": 1} and r["errors"] == 1

    # 中継が落ちているだけなら market_config_bad にしない
    def boom(method, params, timeout=20):
        raise requests.ConnectionError("refused")
    monkeypatch.setattr(u, "rpc", boom)
    assert u.step({})["fail_kind"] == {"rpc_denied": 1}


def test_find_routes(monkeypatch):
    coll, debt, pool, pair = A(0xC0), u.USDC, A(0x9002), A(0x9003)

    def fake_multicall(calls):
        out = []
        for fac, data in calls:
            hit = None
            if fac == u.UNI_V3_FACTORY and data[:4] == u.S_V3POOL and decode(["address", "address", "uint24"], data[4:]) == (coll, debt.lower(), 3000):
                hit = pool
            if fac == u.UNI_V2_FACTORIES[0] and data[:4] == u.S_PAIR and decode(["address", "address"], data[4:]) == (coll, debt.lower()):
                hit = pair
            out.append((True, encode(["address"], [hit or u.ZERO])))
        return out
    monkeypatch.setattr(u, "multicall", fake_multicall)
    # 種類 0 ＝ 集中流動性、種類 3 ＝ Uniswap v2 型（契約が受け付ける種類だけ）
    assert u.find_routes(coll, debt) == [[[pool, 0, debt]], [[pair, 3, debt]]]

    # 同じ資産ならルートは空（売らずに返す）。工場は読まない
    def no_read(calls):
        raise AssertionError("読まないはず")
    monkeypatch.setattr(u, "multicall", no_read)
    assert u.find_routes(debt, debt.lower()) == [[]]


def test_scan_stops_reading_old_logs_when_over_budget(monkeypatch):
    ch = FakeChain()
    ch.head = 1_000_000
    monkeypatch.setattr(u, "rpc", ch.rpc)
    st = {"markets": dict(ch.under)}
    res = {"fail_kind": {}, "errors": 0}
    u.scan(st, ch.head, res, deadline=time.time() - 1)       # 時間切れ：新しい側だけ読み、古い側は読まない
    assert st["fwd"] == ch.head + 1 and st["back"] == ch.head - u.FWD_START and res.get("scan_cut") == 1
    n = ch.log_calls
    u.scan(st, ch.head, res, deadline=time.time() + 60)
    assert st["back"] == ch.head - u.FWD_START - u.BACK_CHUNKS * u.LOG_CHUNK and ch.log_calls == n + u.BACK_CHUNKS
    assert st["back_floor"] == ch.head - u.BACK_MAX


def test_get_logs_splits_addresses_by_ten(monkeypatch):
    """公開ノードは 1 回 10 アドレスまで。21 市場なら 3 回に分けて読み、ブロック順につなぐ。"""
    calls = []

    def rpc(method, params, timeout=None):
        calls.append(params[0]["address"])
        n = len(calls)
        return [{"blockNumber": hex(100 - n), "logIndex": "0x0"}]
    monkeypatch.setattr(u, "rpc", rpc)
    out = u.get_logs(["0x%040x" % i for i in range(21)], 1, 2)
    assert [len(a) for a in calls] == [10, 10, 1]
    assert [int(x["blockNumber"], 16) for x in out] == [97, 98, 99]
