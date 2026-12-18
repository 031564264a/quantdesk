"""bots/fb_morpho_hold_robinhood のテスト（fb_morpho_hold_arb のテストを写し、設定の確かめ・ETH の価格の読み方・ガス上限の分を足した）。

前半はネットワークなし（rpc・api を手元のにせものに差し替える）。後半は anvil に Morpho の清算のまね（contracts/test/Mocks.sol）を置き、
「仮の送り主に残高と承認を state override で置いて Morpho.liquidate を eth_call する」試算そのものを確かめる（anvil・solc が無ければ飛ばす）。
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

UNIT = "fb_morpho_hold_robinhood"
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
MPT = ["(address,address,address,address,uint256)", "address", "uint256", "uint256", "bytes"]


def A(n):
    return "0x%040x" % n


# ---------- ネットワークなし ----------

def test_gate_and_manifest():
    from agents_ds.builder import check_code
    src = (UNITDIR / "unit.py").read_text()
    assert check_code(src) == []
    assert 30 <= u.INTERVAL_SEC <= 120 and u.ENABLED is True and u.NAME == UNIT
    assert u.RELAY == "http://127.0.0.1:8545/paper/" + u.CHAIN
    man = (UNITDIR / "manifest.yaml").read_text()
    for key in ("name: " + UNIT, "type:", "template:", "earner_evidence:", "chain: " + u.CHAIN, "capital: 自己資金"):
        assert key in man
    assert all(e in man for e in u.EARNERS[:2]) and u.EVIDENCE_TX in man and u.MORPHO in man
    # 自己資金の形なので本番用の契約は付けない。依頼（intents）も出さない
    assert not (UNITDIR / "live").exists() and "intents" not in src.split('"""', 2)[2]
    # 相手が呼んだ関数（Morpho.liquidate、0xd8eabcb8）と同じ
    assert u.S_LIQUIDATE.hex() == "d8eabcb8"


def test_step_returns_required_keys_when_rpc_is_down(monkeypatch):
    def boom(method, params, timeout=20):
        raise requests.ConnectionError("refused")
    monkeypatch.setattr(u, "rpc", boom)
    r = u.step({})
    for k in REQUIRED:
        assert k in r
    assert r["sim_positive_step"] == 0 and r["est_net_usd"] == 0.0 and r["errors"] == 1 and r["fail_kind"] == {"rpc_denied": 1}
    json.dumps(r)


def test_morpho_math_and_plan():
    lltv = 86 * E18 // 100
    lif = u.lif_of(lltv)
    assert lif == pytest.approx(1 / 0.958) and u.lif_of(0) == 1.15
    price = 2000 * 10 ** 24            # 担保 1 個（18 桁）＝ 2000 借入（6 桁）
    coll, borrowed, shares = E18 // 20, 90 * 10 ** 6, 90 * 10 ** 12
    assert u.liquidatable(borrowed, coll, price, lltv) and not u.liquidatable(86 * 10 ** 6, coll, price, lltv)
    assert u.to_assets_up(shares, 10 ** 12, 10 ** 18) == 90 * 10 ** 6
    # 元手 10 → 担保の一部だけ取る。元手が十分 → 借入の全部（shares）
    p = u.plan(borrowed, shares, coll, price, lltv, 10 * 10 ** 6)
    assert p["full"] == (0, shares) and p["full_repay"] == borrowed and p["cap"][1] == 0
    assert p["cap"][0] == pytest.approx(10 * lif / 2000 * E18, rel=1e-9)
    assert u.plan(borrowed, shares, coll, price, lltv, 10 ** 12)["cap"] == (0, shares)
    # 担保が足りない（不良債権）→ 担保の全部を取る
    bad = u.plan(200 * 10 ** 6, 200 * 10 ** 12, coll, price, lltv, 10 ** 12)
    assert bad["full"] == (coll, 0) and bad["full_repay"] == int(100 * 10 ** 6 / lif)
    assert u.hold_profit(coll, 95 * 10 ** 6, price) == 5 * 10 ** 6
    cost, net = u.net_usd(0.5, 200_000, 10 ** 7, 3000.0)
    assert cost == pytest.approx(0.006 + u.L1_FEE_USD) and net == pytest.approx(0.5 - 0.006 - u.L1_FEE_USD)


def test_funds_override_covers_common_layouts():
    tok = A(0x70)
    diff = u.funds_override(tok)[tok]["stateDiff"]
    for slot in (3, 9):       # WETH9 は 3・4、USDC（FiatToken）は 9・10
        inner = u.kec(encode(["address", "uint256"], [u.DRY_OWNER, slot]))
        assert diff["0x" + inner.hex()] == "0x" + u.BIG.to_bytes(32, "big").hex()
        inner2 = u.kec(encode(["address", "uint256"], [u.DRY_OWNER, slot + 1]))
        assert "0x" + u.kec(encode(["address", "bytes32"], [u.MORPHO, inner2])).hex() in diff
    assert u.BIG < 2 ** 255       # USDC は残高の最上位ビットを別の用途に使う


def _liq_log(blk, market, user, liquidator, tx="0x77"):
    t = lambda a: "0x" + a[2:].rjust(64, "0")  # noqa: E731
    return {"address": u.MORPHO, "blockNumber": hex(blk), "transactionHash": tx, "topics": [u.T_LIQ, market, t(liquidator), t(user)],
            "data": "0x" + encode(["uint256"] * 5, [7, 8, 9, 0, 0]).hex()}


def test_parse_liqs():
    m = "0x" + "ab" * 32
    assert u.parse_liqs([_liq_log(20, m, A(0xB0B), u.EARNERS[0]), {"topics": ["0x00"], "blockNumber": "0x1"}]) == [
        {"block": 20, "tx": "0x77", "market": m, "liquidator": u.EARNERS[0], "user": A(0xB0B), "repaid": 7, "seized": 9}]


class FakeChain:
    """rpc・api の差し替え：Morpho・オラクル・トークン・Multicall を、手元の値で答える。"""
    LLTV = 86 * E18 // 100
    PRICE = 2000 * 10 ** 24

    def __init__(self):
        self.head = 50_000
        self.market = "0x" + "ab" * 32
        self.loan, self.coll, self.oracle = A(0x10A7 << 80), A(0xC0 << 100), A(0x0AC1E)
        self.wnative, self.code, self.weth9_ok, self.native_quote = A(0xE7 << 60), "0x6080", True, True
        self.user = A(0xB0B)
        self.borrowed = 90 * 10 ** 6
        self.collateral = E18 // 20
        self.fundable = True
        self.sellable = True      # Uniswap v3 の見積もり（P59 の「今売れるか」）が返るか
        self.revert = False
        self.api_down = False
        self.sim_calls, self.logs_extra, self.methods = [], [], []
        self.gas = 200_000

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
        if to == u.QUOTER_V2.lower() and s == u.S_WETH9 and self.weth9_ok:
            return encode(["address"], [self.wnative])
        if to == u.QUOTER_V2.lower() and s == u.S_QUOTE and self.native_quote:
            tin, tout, amount, fee, _lim = decode(["(address,address,uint256,uint24,uint160)"], arg)[0]
            if tin.lower() == self.wnative and tout.lower() == self.loan and fee in (500, 3000):   # WETH 1 個 ＝ 3000（0.3% の帯は薄くて安い）
                return encode(["uint256"], [amount * (3000 if fee == 500 else 2900) * 10 ** 6 // E18])
        if to == u.QUOTER_V2.lower() and s == u.S_QUOTE and self.sellable:
            tin, tout, amount, _fee, _lim = decode(["(address,address,uint256,uint24,uint160)"], arg)[0]
            if tin.lower() == self.coll and tout.lower() == self.loan:      # オラクルと同じ値で借入の資産に売れる
                return encode(["uint256"], [amount * self.PRICE // 10 ** 36])
        raise u.RpcError({"code": 3, "message": "execution reverted"})

    def rpc(self, method, params, timeout=20):
        self.methods.append(method)
        if method == "eth_blockNumber":
            return hex(self.head)
        if method == "eth_getCode":
            assert params[0] == u.MORPHO
            return self.code
        if method == "eth_gasPrice":
            return hex(10 ** 7)      # 0.01 gwei
        if method == "eth_getLogs":
            f = params[0]
            assert f["address"] == u.MORPHO and f["topics"] == [u.T_LIQ]
            lo, hi = int(f["fromBlock"], 16), int(f["toBlock"], 16)
            assert hi <= self.head - u.LOG_LAG and hi - lo < u.LOG_CHUNK
            return [lg for lg in self.logs_extra if lo <= int(lg["blockNumber"], 16) <= hi]
        if method == "eth_estimateGas":
            assert params[2] == u.funds_override(self.loan) and params[0]["to"] == u.MORPHO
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
            if to == self.loan and data[:4] in (u.S_BALANCE, u.S_ALLOWANCE):
                assert params[2] == u.funds_override(self.loan)
                return "0x" + encode(["uint256"], [u.BIG if self.fundable else 0]).hex()
            if to == u.MORPHO.lower() and data[:4] == u.S_LIQUIDATE:
                # 本番で送るのと同じ取引：仮の送り主から Morpho を直接。置くのは借入の資産の残高と承認だけ（契約は置かない）
                assert tx["from"] == u.DRY_OWNER and list(params[2]) == [self.loan] and "code" not in params[2][self.loan]
                assert tx["gas"] == hex(u.SIM_GAS)        # 試算にはガス上限を付ける
                mp, borrower, seized, shares, cb = decode(MPT, data[4:])
                assert mp == (self.loan, self.coll, self.oracle, A(1), self.LLTV) and borrower == self.user and cb == b""
                self.sim_calls.append((seized, shares))
                if self.revert:
                    raise u.RpcError({"code": 3, "message": "execution reverted: position is healthy"})
                lif = u.lif_of(self.LLTV)
                if seized:
                    repaid = int(seized * self.PRICE // 10 ** 36 / lif)
                else:
                    repaid, seized = self.borrowed, int(self.borrowed * lif * 10 ** 36 / self.PRICE)
                return "0x" + encode(["uint256", "uint256"], [seized, repaid]).hex()
            return "0x" + self.one(to, data).hex()
        raise AssertionError(method)


def _patch(monkeypatch, ch):
    monkeypatch.setattr(u, "rpc", ch.rpc)
    monkeypatch.setattr(u, "api", ch.api)


def test_step_counts_capital_limited_hold_once(monkeypatch):
    ch = FakeChain()
    _patch(monkeypatch, ch)
    st = {}
    r = u.step(st)
    assert r["errors"] == 0, r
    assert r["watching"] == 1 and r["liquidatable"] == 1 and r["opportunities"] == 1
    assert r["sim_positive_step"] == 1 and r["positive"] == 1 and "intents" not in r
    lif = u.lif_of(ch.LLTV)
    # 元手 10 ドルまで：担保を 10 ×（倍率 − 1）ドル分多く受け取る − ガス（200,000 × 0.01 gwei × 3000）− L1 の分
    want = 10 * (lif - 1) - 0.006 - u.L1_FEE_USD
    assert r["est_net_usd"] == pytest.approx(want, abs=2e-4) and r["native_usd"] == pytest.approx(3000, rel=1e-6)
    c = r["candidates"][0]
    assert c["result"] == "sim_ok" and c["repay_usd"] == pytest.approx(10, abs=1e-3) and c["gas_src"] == "estimate"
    assert c["calldata"] == {"to": u.MORPHO, "selector": "0xd8eabcb8", "bytes": c["calldata"]["bytes"]}
    # 元手に上限が無ければ：返済 90 ドル・差額 90 ×（倍率 − 1）。これは観測で、est_net_usd には入れない
    assert c["full"]["repay_usd"] == pytest.approx(90) and c["full"]["hold_usd"] == pytest.approx(90 * (lif - 1), abs=1e-3)
    assert r["full_hold_usd_now"] == pytest.approx(90 * (lif - 1), abs=1e-3) and r["full_capital_usd_now"] == pytest.approx(90)
    assert len(ch.sim_calls) == 2 and ch.sim_calls[0][1] == 0 and ch.sim_calls[1] == (0, 90 * 10 ** 12)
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
    assert r3["won_examples"][0]["their_tx"] == "0x77" and r3["fail_kind"] == {"no_opportunity": 1}



def test_not_sellable_collateral_is_not_counted(monkeypatch):
    """P59：試算は通っても、担保に今の売り先が無ければプラスに数えない。"""
    ch = FakeChain()
    ch.sellable = False
    _patch(monkeypatch, ch)
    r = u.step({})
    assert r["errors"] == 0, r
    assert r["fail_kind"] == {"not_sellable": 1} and r["sim_positive_step"] == 0 and r["est_net_usd"] == 0.0 and r["positive"] == 0
    c = r["candidates"][0]
    assert c["result"] == "not_sellable" and c["sell_usd"] == 0.0
    assert not any("send" in m.lower() or "sign" in m.lower() for m in ch.methods)


def test_revert_then_lost_race(monkeypatch):
    ch = FakeChain()
    ch.revert = True
    _patch(monkeypatch, ch)
    st = {}
    r = u.step(st)
    assert r["sim_positive_step"] == 0 and r["est_net_usd"] == 0.0 and r["fail_kind"] == {"sim_revert_protocol": 1}
    assert r["candidates"][0]["result"] == "sim_revert_protocol" and sum(r["revert_detail"].values()) == 2
    ch.head += 50
    ch.logs_extra = [_liq_log(ch.head - 5, ch.market, ch.user, A(0x51)), _liq_log(ch.head - 4, ch.market, A(0xFEED), A(0x51))]
    r2 = u.step(st)
    assert r2["race"] == {"won_race": 0, "lost_race": 1, "unknown": 1} and r2["fail_kind"].get("race_lost") == 1
    assert r2["skipped_positions"] == 1


def test_gas_makes_it_negative(monkeypatch):
    ch = FakeChain()
    ch.gas = 20_000_000       # 0.6 ドルのガス > 0.44 ドルの差額
    _patch(monkeypatch, ch)
    r = u.step({})
    assert r["sim_positive_step"] == 0 and r["est_net_usd"] == 0.0 and r["fail_kind"] == {"sim_negative": 1}


def test_unfundable_token_is_not_counted(monkeypatch):
    ch = FakeChain()
    ch.fundable = False
    _patch(monkeypatch, ch)
    r = u.step({})
    assert r["fail_kind"] == {"model_only": 1} and r["opportunities"] == 0 and r["sim_positive_step"] == 0 and ch.sim_calls == []


def test_dust_and_api_down(monkeypatch):
    ch = FakeChain()
    ch.borrowed, ch.collateral = 300_000, 16 * 10 ** 13     # 借入 0.3 ドル・担保 0.32 ドル → 見込み 0.013 ドル：塵
    _patch(monkeypatch, ch)
    r = u.step({})
    assert r["fail_kind"] == {"dust_skipped": 1} and r["opportunities"] == 0
    ch2 = FakeChain()
    ch2.api_down = True
    _patch(monkeypatch, ch2)
    r = u.step({})
    assert r["fail_kind"] == {"rpc_denied": 1, "no_opportunity": 1} and r["errors"] == 1 and r["watching"] == 0


# ---------- anvil：state override で残高と承認を置いて、同じ取引を試算する ----------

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


@pytest.fixture(scope="module")
def env():
    out = subprocess.run([SOLC, "--optimize", "--combined-json", "bin", str(UNITDIR / "contracts" / "test" / "Mocks.sol")],
                         capture_output=True, text=True, check=True).stdout
    arts = {k.split(":")[-1]: v["bin"] for k, v in json.loads(out)["contracts"].items()}
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    p = subprocess.Popen([ANVIL, "--port", str(port), "--silent"])
    url = f"http://127.0.0.1:{port}"
    for _ in range(50):
        try:
            _rpc(url, "eth_chainId", [])
            break
        except Exception:  # noqa: BLE001
            time.sleep(0.1)
    try:
        admin = _rpc(url, "eth_accounts", [])[0]

        def d(name):
            r = _receipt(url, _rpc(url, "eth_sendTransaction", [{"from": admin, "data": "0x" + arts[name], "gas": hex(3_000_000)}]))
            assert r["status"] == "0x1"
            return r["contractAddress"].lower()

        def t(to, sig, types=(), args=()):
            data = "0x" + (u.sel(sig) + encode(list(types), list(args))).hex()
            assert _receipt(url, _rpc(url, "eth_sendTransaction", [{"from": admin, "to": to, "data": data, "gas": hex(1_000_000)}]))["status"] == "0x1"

        loan, coll, odd, morpho = d("Token"), d("Token"), d("OddToken"), d("MockMorphoBlue")
        alice = A(0xA11CE)
        t(coll, "mint(address,uint256)", ["address", "uint256"], [morpho, 10 * E18])
        t(morpho, "set(uint256,uint256,address)", ["uint256", "uint256", "address"], [2000 * 10 ** 24, 105 * E18 // 100, alice])
        yield {"url": url, "loan": loan, "coll": coll, "odd": odd, "morpho": morpho, "alice": alice}
    finally:
        p.terminate()


@need_evm
def test_evm_own_funds_liquidation_via_override(env, monkeypatch):
    monkeypatch.setattr(u, "RELAY", env["url"])
    monkeypatch.setattr(u, "MORPHO", env["morpho"])
    st = {}
    assert u.funded(st, env["loan"]) is True and u.funded(st, env["odd"]) is False and st["funded"] == {env["loan"]: True, env["odd"]: False}
    mp = [env["loan"], env["coll"], A(0x0AC1E), A(1), 86 * E18 // 100]
    # 担保 0.00525 個（= 10.5 借入）を取り、返済 10（6 桁）を払う。仮の送り主は実際には残高 0（override だけ）
    seized, repaid, data = u.simulate(mp, env["alice"], 525 * 10 ** 13, 0)
    assert (seized, repaid) == (525 * 10 ** 13, 10 * 10 ** 6) and data[:4] == u.S_LIQUIDATE
    assert u.hold_profit(seized, repaid, 2000 * 10 ** 24) == 500_000        # 0.5 借入の差額
    gas, src = u.gas_of(mp, data)
    assert src == "estimate" and 40_000 < gas < 300_000
    with pytest.raises(u.RpcError):           # 健全な借り手はリバート
        u.simulate(mp, A(0xCA401), 525 * 10 ** 13, 0)
    # override なしでは残高が無いので通らない（＝ 試算は「自己資金があれば」の取引）
    with pytest.raises(u.RpcError):
        u.call(env["morpho"], data, frm=u.DRY_OWNER)


def test_bad_chain_config_stops_with_reason(monkeypatch):
    # Morpho のアドレスにコードが無い → 借り手を読む前に market_config_bad で止まる（機会 0 件のまま気づかない、を避ける）
    ch = FakeChain()
    ch.code = "0x"
    _patch(monkeypatch, ch)
    r = u.step({})
    assert r["fail_kind"] == {"market_config_bad": 1} and r["opportunities"] == 0 and r["morpho"] == u.MORPHO and ch.sim_calls == []
    # QuoterV2 の WETH9() が返らない → 同じ
    ch2 = FakeChain()
    ch2.weth9_ok = False
    _patch(monkeypatch, ch2)
    st = {}
    assert u.step(st)["fail_kind"] == {"market_config_bad": 1} and "cfg" not in st
    # 直れば次の回から動く（確かめた結果は state に覚える）
    ch2.weth9_ok = True
    r = u.step(st)
    assert r["sim_positive_step"] == 1 and st["cfg"] == {"morpho": u.MORPHO, "wnative": ch2.wnative} and r["wnative"] == ch2.wnative


def test_native_price_from_quoter_and_unreliable(monkeypatch):
    ch = FakeChain()
    _patch(monkeypatch, ch)
    pos = [{"mp": [ch.loan, ch.coll, ch.oracle, A(1), ch.LLTV], "lpx": 1.0, "ldec": 6}]
    assert u.native_price({}, 1000, ch.wnative, pos) == pytest.approx(3000)          # 手数料の帯のうち高く売れる方
    # 借入の資産が WETH そのもの → API の価格をそのまま使う
    assert u.native_price({}, 1000, ch.wnative, [{"mp": [ch.wnative, ch.coll, ch.oracle, A(1), ch.LLTV], "lpx": 1500.0, "ldec": 18}]) == 1500.0
    # 見積もりが返らない → 0 → その回は price_unreliable で数えない
    ch.native_quote = False
    assert u.native_price({}, 1000, ch.wnative, pos) == 0.0
    r = u.step({})
    assert r["fail_kind"] == {"price_unreliable": 1} and r["sim_positive_step"] == 0 and r["est_net_usd"] == 0.0


def test_rpc_retries_once_on_connection_reset(monkeypatch):
    calls = []

    class Resp:
        def json(self):
            return {"result": "0x10"}

    def post(url, json=None, headers=None, timeout=None):
        calls.append((url, json["method"], headers))
        if len(calls) == 1:
            raise requests.ConnectionError("Connection reset by peer")
        return Resp()
    monkeypatch.setattr(u.SESSION, "post", post)
    assert u.rpc("eth_blockNumber", []) == "0x10" and len(calls) == 2
    assert calls[0][0] == u.RELAY and calls[0][2] == {"X-QD-Caller": u.NAME}

    def always(url, json=None, headers=None, timeout=None):
        calls.append(1)
        raise requests.ConnectionError("refused")
    calls.clear()
    monkeypatch.setattr(u.SESSION, "post", always)
    with pytest.raises(requests.ConnectionError):
        u.rpc("eth_blockNumber", [])
    assert len(calls) == 2          # やり直しは 1 回だけ
