"""bots/fb_hold_comp2_sei のテスト（tests/test_fb_moonwell_hold_base.py を写して、この市場の設定に合わせた。ネットワークなし）。

確かめること：Comptroller を相手の cToken から読む、試算する取引が相手と同じ（借入の cToken の liquidateBorrow を仮の送り主から直接。
置くのは残高と承認だけ）、受け取る cToken の計算（押収 − プロトコルの取り分）、元手の上限、引き出せない担保は数えない、
売り先を確かめていない担保は数えない（P59）、SEI の価格が取れないときは高めの仮の値、ログの幅を断られたら半分、won_race / lost_race。
"""
import importlib.util
import json
import sys
from pathlib import Path

import pytest
import requests
from eth_abi import decode, encode

UNIT = "fb_hold_comp2_sei"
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


def A(n):
    return "0x%040x" % n


# ---------- 決まり ----------

def test_gate_and_manifest():
    from agents_ds.builder import check_code
    src = (UNITDIR / "unit.py").read_text()
    assert check_code(src) == []
    assert 30 <= u.INTERVAL_SEC <= 120 and u.ENABLED is True and u.NAME == UNIT
    assert u.RELAY == "http://127.0.0.1:8545/paper/" + u.CHAIN and u.STEP_BUDGET_SEC < u.INTERVAL_SEC
    man = (UNITDIR / "manifest.yaml").read_text()
    for key in ("name: " + UNIT, "type:", "template:", "earner_evidence:", "chain: " + u.CHAIN, "capital: 自己資金", "guarantor: none"):
        assert key in man
    assert u.EARNER in man and u.EVIDENCE_TX in man and all(t in man for t in u.EVIDENCE_TARGETS)
    assert "COMPTROLLER" not in src.replace("S_COMPTROLLER", "")       # Comptroller は書かず、相手の cToken から読む
    head = src.split('"""', 2)[1]
    assert u.EARNER in head and u.EVIDENCE_TX in head
    # 自己資金の形なので本番用の契約は付けない。依頼（intents）も出さない
    assert not (UNITDIR / "live").exists() and "intents" not in src.split('"""', 2)[2]
    # 相手が呼んだ関数（cToken.liquidateBorrow、0xf5e3c462）と同じ
    assert u.S_LIQUIDATE.hex() == "f5e3c462"
    assert all(len(a) == 42 and a == a.lower() for a in u.EARNERS + u.SEED_USERS + u.EVIDENCE_TARGETS + (u.WNATIVE,))
    assert u.L1_FEE_USD == 0.0 and u.NATIVE_USD_CAP >= 1.0 and "import quantdesk" not in src and "from bots" not in src


def test_step_returns_required_keys_when_rpc_is_down(monkeypatch):
    def boom(method, params, timeout=20):
        raise requests.ConnectionError("refused")
    monkeypatch.setattr(u, "rpc", boom)
    r = u.step({})
    for k in REQUIRED:
        assert k in r
    assert r["sim_positive_step"] == 0 and r["est_net_usd"] == 0.0 and r["errors"] == 1 and r["fail_kind"] == {"rpc_denied": 1}
    json.dumps(r)


# ---------- 計算 ----------

def test_math():
    assert u.usd(2_700_000, 10 ** 30) == pytest.approx(2.7)                 # USDC（6 桁）の価格は 1e30
    assert u.kept_tokens(1000, 3 * 10 ** 16) == 970 and u.kept_tokens(33, 3 * 10 ** 16) == 33     # 取り分は切り捨て
    # 担保の cToken（8 桁）の最小単位 5e8 × exchangeRate 2e26 ÷ 1e18 ＝ 0.1 WETH ＝ 300 ドル
    got, paid, diff = u.hold_usd(5 * 10 ** 8, 2 * 10 ** 26, 3000 * E18, 280 * 10 ** 6, 10 ** 30)
    assert got == pytest.approx(300) and paid == pytest.approx(280) and diff == pytest.approx(20)
    cost, net = u.net_usd(0.5, 200_000, 10 ** 7, 3000.0)
    assert cost == pytest.approx(0.006 + u.L1_FEE_USD) and net == pytest.approx(0.5 - 0.006 - u.L1_FEE_USD)
    assert u.capped(90 * 10 ** 6, 10 ** 30, 10.0) == 10 * 10 ** 6 and u.capped(4 * 10 ** 6, 10 ** 30, 10.0) == 4 * 10 ** 6
    assert u.capped(5, 0, 10.0) == 0


def test_pick_pair_caps_by_close_factor_and_collateral():
    pos = [{"m": A(1), "bal": 0, "borrow": 100 * 10 ** 6, "rate": E18, "price": 10 ** 30},
           {"m": A(2), "bal": 5 * 10 ** 8, "borrow": 0, "rate": 2 * 10 ** 26, "price": 3000 * E18},     # 担保 300 ドル
           {"m": A(3), "bal": 10 ** 8, "borrow": 10 ** 6, "rate": 2 * 10 ** 26, "price": 10 * E18}]
    p = u.pick_pair(pos, E18 // 2, 11 * E18 // 10)
    assert (p["m_debt"], p["m_coll"]) == (A(1), A(2)) and p["repay"] == 50 * 10 ** 6 * 999 // 1000
    assert p["coll_price"] == 3000 * E18 and p["rate"] == 2 * 10 ** 26 and p["debt_price"] == 10 ** 30
    pos[1]["bal"] = 5 * 10 ** 6                                             # 担保 3 ドル → 返済は 3 × 0.98 ÷ 1.1 まで
    assert u.pick_pair(pos, E18 // 2, 11 * E18 // 10)["repay_usd"] == pytest.approx(3 * 0.98 / 1.1 * 0.999, rel=1e-4)
    assert u.pick_pair([pos[1]], E18 // 2, 11 * E18 // 10) is None


def test_funds_override_covers_common_layouts():
    tok, spender = A(0x70), A(0x71)
    ov = u.funds_override(tok, spender)
    assert list(ov) == [tok] and "code" not in ov[tok]
    diff = ov[tok]["stateDiff"]
    for slot in (3, 9):       # WETH9 は 3・4、USDC・EURC（FiatToken）は 9・10
        inner = u.kec(encode(["address", "uint256"], [u.DRY_OWNER, slot]))
        assert diff["0x" + inner.hex()] == "0x" + u.BIG.to_bytes(32, "big").hex()
        inner2 = u.kec(encode(["address", "uint256"], [u.DRY_OWNER, slot + 1]))
        assert "0x" + u.kec(encode(["address", "bytes32"], [spender, inner2])).hex() in diff
    assert u.BIG < 2 ** 255       # FiatToken は残高の最上位ビットを別の用途に使う


def _liq_log(blk, m_debt, borrower, liquidator, m_coll, tx="0x77", repay=7):
    return {"address": m_debt, "blockNumber": hex(blk), "logIndex": "0x1", "transactionHash": tx, "topics": [u.T_LIQ],
            "data": "0x" + encode(["address", "address", "uint256", "address", "uint256"], [liquidator, borrower, repay, m_coll, 9]).hex()}


def test_parse_logs():
    borrow = {"address": A(1), "blockNumber": hex(10), "topics": [u.T_BORROW],
              "data": "0x" + encode(["address", "uint256", "uint256", "uint256"], [A(0xB0B), 1, 2, 3]).hex()}
    b, liqs = u.parse_logs([borrow, _liq_log(20, A(1), A(0xCAFE), u.EARNER, A(2)), {"topics": ["0x00"], "blockNumber": "0x1"}])
    assert b == {A(0xB0B): 10, A(0xCAFE): 20}
    assert liqs == [{"block": 20, "tx": "0x77", "liquidator": u.EARNER, "borrower": A(0xCAFE), "m_debt": A(1), "m_coll": A(2), "repay": 7}]


# ---------- にせのチェーン ----------

class FakeChain:
    """Comptroller・cToken・オラクル・トークン・Multicall を手元の値で答える。借入は 6 桁の資産（相手が呼んだ cToken）、
    担保は 18 桁・3000 ドルの資産（相手が押収した cToken）。SEI の市場（0.25 ドル）もある。"""
    INC = 11 * E18 // 10
    RATE = 2 * 10 ** 26           # 担保の cToken（8 桁）の最小単位 1 ＝ 2e8 wei（exchangeRate は 1e18 の目盛り）
    P_USDC, P_WETH = 10 ** 30, 3000 * E18

    def __init__(self):
        self.head = 50_000
        self.comp, self.oracle = A(0xC0817011E4), A(0x0AC1E)
        self.m_comp = self.comp
        self.m_usdc, self.m_weth = u.EVIDENCE_TARGETS[0], u.EVIDENCE_TARGETS[1]
        self.usdc, self.weth = A(0x05DC << 80), A(0x3E7 << 80)
        self.m_sei, self.p_sei = A(0x5E1), E18 // 4          # SEI の市場（オラクル価格 0.25 ドル）
        self.has_sei = True
        self.user = A(0xB0B)
        self.borrow = 90 * 10 ** 6                       # 借入 90 USDC
        self.coll_bal = int(100 / 3000 * E18) * E18 // self.RATE      # 担保 100 ドル分の 担保の cToken
        self.shortfall = 5 * E18
        self.share = 3 * 10 ** 16
        self.share_readable = True
        self.cash = 10 ** 30
        self.fundable = True
        self.ret_code = 0
        self.revert = False
        self.gas = 300_000
        self.sim_calls, self.logs_extra, self.methods, self.log_ranges = [], [], [], []
        self.max_range = None
        self.empty_return = False

    def seize(self, repay):
        """Compound 型の計算：返済 × 倍率 × 借入の価格 ÷（担保の価格 × exchangeRate）。"""
        return repay * self.INC * self.P_USDC // (self.P_WETH * self.RATE)

    def one(self, to, data):
        s, arg = data[:4], data[4:]
        to = to.lower()
        if to == self.comp:
            if s == u.S_ALL:
                return encode(["address[]"], [[self.m_usdc, self.m_weth, A(0xDEAD)] + ([self.m_sei] if self.has_sei else [])])
            if s == u.S_CF:
                return encode(["uint256"], [E18 // 2])
            if s == u.S_INC:
                return encode(["uint256"], [self.INC])
            if s == u.S_ORACLE:
                return encode(["address"], [self.oracle])
            if s == u.S_LIQUIDITY:
                mine = decode(["address"], arg)[0].lower() == self.user and self.borrow > 0
                return encode(["uint256"] * 3, [0, 0, self.shortfall if mine else 0])
            if s == u.S_ASSETS:
                return encode(["address[]"], [[self.m_usdc, self.m_weth]])
            if s == u.S_SEIZE:
                md, mc, repay = decode(["address", "address", "uint256"], arg)
                assert (md.lower(), mc.lower()) == (self.m_usdc, self.m_weth)
                return encode(["uint256", "uint256"], [0, self.seize(repay)])
        if to in (self.m_usdc, self.m_weth):
            if s == u.S_COMPTROLLER:
                return encode(["address"], [self.m_comp])
            if s == u.S_UNDERLYING:
                return encode(["address"], [self.usdc if to == self.m_usdc else self.weth])
            if s == u.S_SNAP:
                if to == self.m_usdc:
                    return encode(["uint256"] * 4, [0, 0, self.borrow, 2 * 10 ** 14])
                return encode(["uint256"] * 4, [0, self.coll_bal, 0, self.RATE])
            if s == u.S_SHARE and self.share_readable:
                return encode(["uint256"], [self.share])
            if s == u.S_CASH:
                return encode(["uint256"], [self.cash])
        if to == self.m_sei and self.has_sei:
            if s == u.S_COMPTROLLER:
                return encode(["address"], [self.comp])
            if s == u.S_UNDERLYING:
                return encode(["address"], [u.WNATIVE])
        if to == self.oracle and s == u.S_PRICE:
            m = decode(["address"], arg)[0].lower()
            return encode(["uint256"], [{self.m_usdc: self.P_USDC, self.m_sei: self.p_sei}.get(m, self.P_WETH)])
        raise u.RpcError({"code": 3, "message": "execution reverted"})

    def rpc(self, method, params, timeout=20):
        self.methods.append(method)
        if method == "eth_blockNumber":
            return hex(self.head)
        if method == "eth_gasPrice":
            return hex(10 ** 11)     # 100 gwei（SEI 0.25 ドルなら 300,000 ガスで 0.0075 ドル）
        if method == "eth_getLogs":
            f = params[0]
            assert len(f["address"]) <= u.ADDR_PER_CALL and f["topics"] == [[u.T_BORROW, u.T_LIQ]]
            lo, hi = int(f["fromBlock"], 16), int(f["toBlock"], 16)
            assert hi <= self.head and hi - lo < u.LOG_CHUNK
            if self.max_range and hi - lo >= self.max_range:
                raise u.RpcError({"code": -32602, "message": "query exceeds max block range"})
            self.log_ranges.append((lo, hi))
            return [lg for lg in self.logs_extra if lo <= int(lg["blockNumber"], 16) <= hi and lg["address"] in f["address"]]
        if method == "eth_estimateGas":
            assert params[2] == u.funds_override(self.usdc, self.m_usdc) and params[0]["to"] == self.m_usdc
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
            if to == self.usdc and data[:4] in (u.S_BALANCE, u.S_ALLOWANCE):
                assert params[2] == u.funds_override(self.usdc, self.m_usdc)
                return "0x" + encode(["uint256"], [u.BIG if self.fundable else 0]).hex()
            if to == self.m_usdc and data[:4] == u.S_LIQUIDATE:
                # 本番で送るのと同じ取引：仮の送り主から借入の cToken を直接。置くのは借入の資産の残高と承認だけ（契約は置かない）
                assert tx["from"] == u.DRY_OWNER and list(params[2]) == [self.usdc] and "code" not in params[2][self.usdc]
                borrower, repay, m_coll = decode(["address", "uint256", "address"], data[4:])
                assert borrower.lower() == self.user and m_coll.lower() == self.m_weth
                self.sim_calls.append(repay)
                if self.revert:
                    raise u.RpcError({"code": 3, "message": "execution reverted", "data": "0x08c379a0" + "00" * 32})
                if self.empty_return:
                    return "0x"
                return "0x" + encode(["uint256"], [self.ret_code]).hex()
            return "0x" + self.one(to, data).hex()
        raise AssertionError(method)


def _borrow_log(ch, blk):
    return {"address": ch.m_usdc, "blockNumber": hex(blk), "logIndex": "0x0", "topics": [u.T_BORROW],
            "data": "0x" + encode(["address", "uint256", "uint256", "uint256"], [ch.user, 1, 2, 3]).hex()}


def _ready(monkeypatch, ch, liquid=True):
    """liquid=True：にせの担保の資産を「売れると確かめた資産」に入れる（数え方のテスト用。単位の既定は空）。"""
    monkeypatch.setattr(u, "rpc", ch.rpc)
    monkeypatch.setattr(u, "LIQUID", (ch.weth,) if liquid else ())
    ch.logs_extra = [_borrow_log(ch, ch.head - 100)]
    return {}


def test_step_counts_capital_limited_hold_once(monkeypatch):
    ch = FakeChain()
    st = _ready(monkeypatch, ch)
    r = u.step(st)
    assert r["errors"] == 0, r
    assert r["comptroller"] == ch.comp and st["comptroller"] == ch.comp       # 相手の cToken の comptroller() から読んだ
    assert r["markets"] == 3 and r["markets_skipped"] == 1 and r["evidence_markets_match"] == [ch.m_usdc, ch.m_weth]
    assert r["borrowers"] == 1 + len(u.SEED_USERS) and r["shortfall_accounts"] == 1 and r["opportunities"] == 1
    assert r["sim_positive_step"] == 1 and r["positive"] == 1 and "intents" not in r
    # 上限：借入 90 × closeFactor 0.5 ＝ 45 ドル（×0.999）。元手 10 ドルまで → 返済 10 USDC
    assert ch.sim_calls == [10 * 10 ** 6, 45 * 10 ** 6 * 999 // 1000]
    # 受け取り：10 × 1.1 × (1 − 0.03) ＝ 10.67 ドル分の cToken。差額 0.67 − ガス（300,000 × 100 gwei × 0.25 ドル ＝ 0.0075）
    want = 10 * 1.1 * 0.97 - 10 - 0.0075
    assert r["est_net_usd"] == pytest.approx(want, abs=2e-4) and r["native_usd"] == 0.25 and r["native_src"] == "oracle"
    c = r["candidates"][0]
    assert c["result"] == "sim_ok" and c["repay_usd"] == pytest.approx(10) and c["gas_src"] == "estimate" and c["redeemable"] is True
    assert c["seize_share"] == 0.03 and c["seize_share_src"] == "onchain" and c["coll_asset"] == ch.weth
    assert int(c["kept_ctokens"]) == u.kept_tokens(ch.seize(10 * 10 ** 6), ch.share) and "ret" not in c
    assert c["calldata"] == {"to": ch.m_usdc, "selector": "0xf5e3c462", "bytes": 100}
    # 元手に上限が無ければ：返済 44.955 ドル・差額 6.7%。これは観測で、est_net_usd には入れない
    assert c["full"]["repay_usd"] == pytest.approx(44.955) and c["full"]["hold_usd"] == pytest.approx(44.955 * 0.067, abs=1e-3)
    assert r["full_hold_usd_now"] == pytest.approx(44.955 * 0.067, abs=1e-3) and r["full_capital_usd_now"] == pytest.approx(44.96, abs=0.01)
    assert not any("send" in m.lower() or "sign" in m.lower() for m in ch.methods)
    json.dumps(r), json.dumps(st)
    # 2 回目：同じ借り手の同じ機会は数え直さない
    ch.head += 100
    r2 = u.step(st)
    assert r2["sim_positive_step"] == 0 and r2["est_net_usd"] == 0.0 and r2["sim_positive_now"] == 1 and r2["open_episodes"] == 1
    # まねた相手が清算した（こちらが試算でプラスを見た後のブロック）→ won_race
    ch.head += 100
    ch.logs_extra = [_liq_log(ch.head - 10, ch.m_usdc, ch.user, u.EARNER, ch.m_weth)]
    ch.borrow = 0
    r3 = u.step(st)
    assert r3["race"] == {"won_race": 1, "lost_race": 0, "unknown": 0} and r3["earner_seen"] == 1 and r3["open_episodes"] == 0
    assert r3["won_examples"][0]["their_tx"] == "0x77" and r3["fail_kind"] == {"no_opportunity": 1}
    assert r3["race_cum"] == {"won_race": 1, "lost_race": 0, "unknown": 0}


def test_small_debt_is_not_capped(monkeypatch):
    ch = FakeChain()
    ch.borrow = 8 * 10 ** 6            # 上限 4 ドル（×0.999）＜ 元手 10 ドル → 試算は 1 通り
    st = _ready(monkeypatch, ch)
    r = u.step(st)
    assert ch.sim_calls == [4 * 10 ** 6 * 999 // 1000] and r["sim_positive_step"] == 1
    assert r["candidates"][0]["full"]["repay_usd"] == pytest.approx(3.996) == r["candidates"][0]["repay_usd"]
    assert r["est_net_usd"] == pytest.approx(3.996 * 0.067 - 0.0075, abs=2e-4)


def test_error_code_and_revert_then_lost_race(monkeypatch):
    for kind in ("code", "revert"):
        ch = FakeChain()
        ch.ret_code, ch.revert = (3, False) if kind == "code" else (0, True)
        st = _ready(monkeypatch, ch)
        r = u.step(st)
        assert r["sim_positive_step"] == 0 and r["est_net_usd"] == 0.0 and r["fail_kind"] == {"sim_revert_protocol": 1}, r
        assert r["candidates"][0]["result"] == "sim_revert_protocol" and sum(r["revert_detail"].values()) == 2
        assert ("0x08c379a0" in r["revert_detail"]) == (kind == "revert")
        ch.head += 50
        ch.logs_extra = [_liq_log(ch.head - 5, ch.m_usdc, ch.user, A(0x51), ch.m_weth),
                         _liq_log(ch.head - 4, ch.m_usdc, A(0xFEED), A(0x51), ch.m_weth)]
        r2 = u.step(st)
        assert r2["race"] == {"won_race": 0, "lost_race": 1, "unknown": 1} and r2["fail_kind"].get("race_lost") == 1
        assert r2["skipped_accounts"] == 1 and ch.sim_calls.count(10 * 10 ** 6) == 1        # だめだった借り手はしばらく飛ばす


def test_gas_makes_it_negative(monkeypatch):
    ch = FakeChain()
    ch.gas = 30_000_000       # 0.75 ドルのガス > 0.67 ドルの差額
    st = _ready(monkeypatch, ch)
    r = u.step(st)
    assert r["sim_positive_step"] == 0 and r["est_net_usd"] == 0.0 and r["fail_kind"] == {"sim_negative": 1}


def test_unfundable_token_is_not_counted(monkeypatch):
    ch = FakeChain()
    ch.fundable = False
    st = _ready(monkeypatch, ch)
    r = u.step(st)
    assert r["fail_kind"] == {"model_only": 1} and r["opportunities"] == 0 and r["sim_positive_step"] == 0 and ch.sim_calls == []
    assert st["funded"] == {ch.usdc + "|" + ch.m_usdc: False}


def test_not_redeemable_collateral_is_not_counted(monkeypatch):
    ch = FakeChain()
    ch.cash = 1000            # 担保の市場に現金がほとんど無い → cToken を持っても戻せない
    st = _ready(monkeypatch, ch)
    r = u.step(st)
    assert r["fail_kind"] == {"model_only": 1} and r["sim_positive_step"] == 0 and r["est_net_usd"] == 0.0
    assert r["candidates"][0]["result"] == "not_redeemable" and r["candidates"][0]["redeemable"] is False


def test_unreadable_seize_share_uses_default_and_says_so(monkeypatch):
    ch = FakeChain()
    ch.share_readable = False
    st = _ready(monkeypatch, ch)
    r = u.step(st)
    c = r["candidates"][0]
    assert c["seize_share_src"] == "default" and c["seize_share"] == 0.03 and r["sim_positive_step"] == 1


def test_dust_and_bad_market_config(monkeypatch):
    ch = FakeChain()
    ch.borrow = 600_000       # 返済の上限 0.3 ドル：塵
    st = _ready(monkeypatch, ch)
    r = u.step(st)
    assert r["fail_kind"] == {"dust_skipped": 1} and r["opportunities"] == 0 and ch.sim_calls == []
    ch2 = FakeChain()
    ch2.m_comp = u.ZERO         # 相手の cToken から Comptroller が読めない → 止まる
    monkeypatch.setattr(u, "rpc", ch2.rpc)
    r = u.step({})
    assert r["fail_kind"] == {"market_config_bad": 1} and r["errors"] == 1 and r["sim_positive_step"] == 0


# ---------- この市場だけのテスト ----------

def test_native_price_falls_back_to_a_high_cap(monkeypatch):
    ch = FakeChain()
    ch.has_sei = False        # SEI の市場が無い → 高めの仮の値でガス代を多めに引く（数えるのは止めない）
    st = _ready(monkeypatch, ch)
    r = u.step(st)
    assert r["native_src"] == "cap" and r["native_usd"] == u.NATIVE_USD_CAP and r["markets"] == 2
    gas_usd = 300_000 * 10 ** 11 / 1e18 * u.NATIVE_USD_CAP
    assert r["candidates"][0]["gas_usd"] == pytest.approx(gas_usd) and r["sim_positive_step"] == 1
    assert r["est_net_usd"] == pytest.approx(10 * 1.1 * 0.97 - 10 - gas_usd, abs=2e-4)
    ch3 = FakeChain()
    ch3.p_sei = 900 * E18     # おかしい価格（桁ちがい）も使わない
    st = _ready(monkeypatch, ch3)
    assert u.step(st)["native_src"] == "cap"


def test_empty_return_counts_as_success_and_says_so(monkeypatch):
    ch = FakeChain()
    ch.empty_return = True    # 戻り値を返さない型（リバートだけで断る型）
    st = _ready(monkeypatch, ch)
    r = u.step(st)
    assert r["sim_positive_step"] == 1 and r["candidates"][0]["ret"] == "empty"


def test_log_range_is_halved_when_refused(monkeypatch):
    ch = FakeChain()
    ch.max_range = u.LOG_CHUNK // 2 + 1
    st = _ready(monkeypatch, ch)
    r = u.step(st)
    assert r["fail_kind"].get("rpc_range") == 2 and st["chunk"] == u.LOG_CHUNK // 2 and ch.log_ranges == []
    r2 = u.step(st)
    assert "rpc_range" not in r2["fail_kind"] and ch.log_ranges and r2["scan"]["chunk"] == u.LOG_CHUNK // 2
    assert all(hi - lo < u.LOG_CHUNK // 2 for lo, hi in ch.log_ranges)
    assert all(s in st["borrowers"] for s in u.SEED_USERS)



def test_unverified_collateral_is_not_counted(monkeypatch):
    """P59：売り先を確かめていない担保は、オラクル価格でプラスでも数えない（単位の既定。相手の例と同じ「担保と借入が別の資産」）。"""
    assert u.LIQUID == ()
    ch = FakeChain()
    st = _ready(monkeypatch, ch, liquid=False)
    r = u.step(st)
    assert r["opportunities"] == 1 and r["sim_positive_step"] == 0 and r["positive"] == 0 and r["est_net_usd"] == 0.0
    assert r["fail_kind"] == {"not_sellable": 1} and r["candidates"][0]["result"] == "not_sellable"
    assert r["candidates"][0]["net_usd"] > 0 and r["unsold_hold_usd_now"] == pytest.approx(10 * 1.1 * 0.97 - 10 - 0.0075, abs=2e-4)
    assert r["open_episodes"] == 0 and st["unsold_eps"] == {ch.user: ch.head}
    # 相手が後から清算 → lost_race（数えていないので won ではない）。ただし先に見ていたことは別に数える
    ch.head += 100
    ch.logs_extra = [_liq_log(ch.head - 10, ch.m_usdc, ch.user, u.EARNER, ch.m_weth)]
    ch.borrow = 0
    r2 = u.step(st)
    assert r2["race"] == {"won_race": 0, "lost_race": 1, "unknown": 0} and r2["unsold_seen_first_cum"] == 1 and r2["earner_seen"] == 1
    assert st["unsold_eps"] == {}


def test_same_asset_collateral_is_counted(monkeypatch):
    ch = FakeChain()
    ch.weth = ch.usdc          # 担保の資産が借入と同じ（引き出せば元手に戻る）→ 売り先は要らない
    st = _ready(monkeypatch, ch, liquid=False)
    r = u.step(st)
    assert r["sim_positive_step"] == 1 and r["fail_kind"] == {} and r["unsold_hold_usd_now"] == 0.0
