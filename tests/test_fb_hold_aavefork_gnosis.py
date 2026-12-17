"""bots/fb_hold_aavefork_gnosis のテスト（ネットワークなし。rpc を手元のにせものに差し替える）。

確かめること：試算する取引が本番と同じ（プールの liquidationCall を仮の送り主から直接。置くのは残高と承認だけ）、
受け取りは Multicall3 経由の残高の差で測る、元手の上限、aToken でしか受け取れない担保は数えない、won_race / lost_race。
"""
import importlib.util
import json
import sys
from pathlib import Path

import pytest
import requests
from eth_abi import decode, encode

UNIT = "fb_hold_aavefork_gnosis"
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


def T(a):
    return "0x" + a[2:].rjust(64, "0")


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
    assert u.EARNER in man and u.EVIDENCE_TX in man and u.POOL in man
    head = src.split('"""', 2)[1]
    assert u.EARNER in head and u.EVIDENCE_TX in head
    # 自己資金の形なので本番用の契約は付けない。依頼（intents）も出さない
    assert not (UNITDIR / "live").exists() and "intents" not in src.split('"""', 2)[2]
    assert u.S_LIQCALL.hex() == "00a718a9"          # Aave の liquidationCall
    assert all(len(a) == 42 and a == a.lower() for a in u.EARNERS + u.SEED_USERS + u.EVIDENCE_ASSETS + (u.POOL,))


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
    assert u.value_usd(227 * 10 ** 6, 6, 10 ** 8, 10 ** 8, 1.0) == pytest.approx(227)
    cost, net = u.net_usd(1.0, 400_000, 2 * 10 ** 9)            # 400,000 × 2 gwei ＝ 0.0008 xDAI
    assert cost == pytest.approx(0.0008) and net == pytest.approx(0.9992)
    assert u.capped(90 * 10 ** 6, 6, 10 ** 8, 10 ** 8, 1.0, 10.0) == 10 * 10 ** 6
    assert u.capped(4 * 10 ** 6, 6, 10 ** 8, 10 ** 8, 1.0, 10.0) == 4 * 10 ** 6 and u.capped(5, 6, 0, 10 ** 8, 1.0, 10.0) == 0
    # 基準通貨：ステーブルが 1 前後ならドル建て。ETH 建て（USDC ＝ 0.0005）なら逆数。何も無ければ 8 桁のときだけドル建てと置く
    assert u.base_usd_of({u.USDC: 10 ** 8}, 10 ** 8) == 1.0
    assert u.base_usd_of({u.USDC: 5 * 10 ** 14}, E18) == pytest.approx(2000)
    assert u.base_usd_of({u.USDC: 0, u.WXDAI: 10 ** 8}, 10 ** 8) == 1.0
    assert u.base_usd_of({}, 10 ** 8) == 1.0 and u.base_usd_of({}, E18) == 0.0


def test_pick_pairs_takes_biggest_debt_and_two_collaterals():
    prices = {A(1): 10 ** 8, A(2): 50 * 10 ** 8, A(3): 2000 * 10 ** 8, A(4): 0}
    pos = [{"asset": A(1), "dec": 6, "coll": 0, "debt": 90 * 10 ** 6},
           {"asset": A(2), "dec": 18, "coll": 2 * E18, "debt": 0},               # 100 ドル
           {"asset": A(3), "dec": 18, "coll": E18 // 100, "debt": E18 // 1000},  # 担保 20 ドル・借入 2 ドル
           {"asset": A(4), "dec": 18, "coll": 10 ** 30, "debt": 10 ** 30},        # 価格なし → 使わない
           {"asset": A(5), "dec": 18, "coll": 3, "debt": 0}]
    ps = u.pick_pairs(pos, prices, 10 ** 8, 1.0)
    assert [(p["debt"], p["coll"]) for p in ps] == [(A(1), A(2)), (A(1), A(3))]
    assert ps[0]["amount"] == 90 * 10 ** 6 and ps[0]["debt_usd"] == pytest.approx(90) and ps[0]["coll_usd"] == pytest.approx(100)
    assert ps[0]["debt_dec"] == 6 and ps[0]["coll_dec"] == 18
    assert u.pick_pairs([pos[0]], prices, 10 ** 8, 1.0) == [] and u.pick_pairs([pos[1]], prices, 10 ** 8, 1.0) == []


def test_funds_override_covers_common_layouts():
    tok, owner, sp = A(0x70), A(0xABC), A(0x5E)
    ov = u.funds_override(tok, owner, sp)
    assert list(ov) == [tok] and list(ov[tok]) == ["stateDiff"]          # 置くのは残高と承認だけ。契約のコードは置かない
    diff = ov[tok]["stateDiff"]
    big = "0x" + u.BIG.to_bytes(32, "big").hex()
    assert set(diff.values()) == {big} and len(diff) == 2 * len(u.SLOTS)
    for slot in (0, 1, 9, 51):
        inner = u.kec(encode(["address", "uint256"], [owner, slot]))
        assert "0x" + inner.hex() in diff and "0x" + u.kec(encode(["address", "bytes32"], [sp, inner])).hex() in diff


def test_liq_data_is_the_pool_call():
    d = u.liq_data(A(2), A(1), A(0xB0B), 123, False)
    assert d[:4] == u.S_LIQCALL and len(d) == 4 + 32 * 5
    assert decode(["address", "address", "address", "uint256", "bool"], d[4:]) == (A(2), A(1), A(0xB0B), 123, False)
    assert decode(["address", "address", "address", "uint256", "bool"], u.liq_data(A(2), A(1), A(3), 1, True)[4:])[4] is True


def test_reserve_tokens_reads_v2_and_v3_layouts():
    a, s, v = A(0xA << 100), A(0x5 << 100), A(0xF << 100)      # v2 は 8 番目の語が aToken（大きい数）、v3 は id（小さい数）
    v3 = encode(["uint256"] * 8 + ["address"] * 3 + ["uint256"] * 4, [1] * 7 + [3] + [a, s, v] + [0] * 4)
    v2 = encode(["uint256"] * 7 + ["address"] * 3 + ["uint256"] * 2, [1] * 6 + [2 ** 40] + [a, s, v] + [0, 5])
    assert u.reserve_tokens(v3) == (a, s, v) and u.reserve_tokens(v2) == (a, s, v) and u.reserve_tokens(b"\x00" * 64) is None


def _liq_log(blk, user, liquidator, coll, debt, tx="0x77"):
    return {"address": u.POOL, "blockNumber": hex(blk), "transactionHash": tx, "topics": [u.T_LIQ, T(coll), T(debt), T(user)],
            "data": "0x" + encode(["uint256", "uint256", "address", "bool"], [7, 8, liquidator, False]).hex()}


def _borrow_log(blk, user, topic=None):
    return {"address": u.POOL, "blockNumber": hex(blk), "topics": [topic or u.T_BORROW_V3, T(A(1)), T(user), T(A(0))], "data": "0x"}


def test_parse_logs():
    logs = [_borrow_log(10, A(0xB0B)), _borrow_log(11, A(0xB0C), u.T_REPAY_V2), _liq_log(20, A(0xCAFE), u.EARNER, A(2), A(1)),
            {"topics": ["0x00"], "blockNumber": "0x1"}]
    b, liqs = u.parse_logs(logs)
    assert b == {A(0xB0B): 10, A(0xB0C): 11, A(0xCAFE): 20}
    assert liqs == [{"block": 20, "tx": "0x77", "liquidator": u.EARNER, "user": A(0xCAFE), "coll": A(2), "debt": A(1), "amount": 7}]


# ---------- にせのチェーン ----------

class FakeChain:
    """プール・オラクル・トークン・Multicall を手元の値で答える。借入は USDC（6 桁）、担保は WETH（18 桁、ここでは 50 ドルと置く）。"""
    BONUS = 110            # 清算の上乗せ 10%（相手の例と同じ）
    P_USDC, P_COLL, UNITV = 10 ** 8, 50 * 10 ** 8, 10 ** 8

    def __init__(self):
        self.head = 500_000
        self.pool, self.prov, self.oracle = u.POOL, A(0x9801), A(0x0AC1E)
        self.usdc, self.coll = u.USDC, u.WETH
        self.tok = {self.usdc: (A(0xA1), A(0x51), A(0xD1)), self.coll: (A(0xA2), A(0x52), A(0xD2))}
        self.user = A(0xB0B)
        self.debt = 90 * 10 ** 6                    # 借入 90 USDC
        self.coll_bal = 2 * E18                     # 担保 100 ドル
        self.hf = 95 * 10 ** 16
        self.close_factor = 2                       # 借入の半分まで
        self.fundable = True
        self.underlying_ok = True                   # 担保そのものを引き出せるか
        self.atoken_ok = True
        self.direct_ok = True
        self.reserves_ok = True
        self.gas = 400_000
        self.direct_calls, self.measured, self.logs_extra, self.methods = [], [], [], []

    def liquidate(self, data):
        """→ (払う USDC, 受け取る担保)。上限は借入の半分。"""
        coll, debt, user, amount, flag = decode(["address", "address", "address", "uint256", "bool"], data[4:])
        assert (coll.lower(), debt.lower(), user.lower()) == (self.coll, self.usdc, self.user)
        if self.hf >= E18 or self.debt == 0 or not (self.atoken_ok if flag else self.underlying_ok):
            raise u.RpcError({"code": 3, "message": "execution reverted", "data": "0x08c379a0" + "00" * 32})
        pay = min(amount, self.debt // self.close_factor)
        got = pay * 10 ** 12 * self.P_USDC * self.BONUS // (self.P_COLL * 100)
        return pay, got, flag

    def one(self, to, data, mc_state=None):
        s, arg = data[:4], data[4:]
        to = to.lower()
        if to == self.pool:
            if s == u.S_RESERVES and self.reserves_ok:
                return encode(["address[]"], [[self.usdc, self.coll]])
            if s == u.S_PROVIDER_V3:
                return encode(["address"], [self.prov])
            if s == u.S_RDATA:
                a = decode(["address"], arg)[0].lower()
                return encode(["uint256"] * 8 + ["address"] * 3 + ["uint256"] * 4, [1] * 7 + [3] + list(self.tok[a]) + [0] * 4)
            if s == u.S_ACCOUNT:
                mine = decode(["address"], arg)[0].lower() == self.user and self.debt > 0
                return encode(["uint256"] * 6, [100, 90 if mine else 0, 0, 0, 0, self.hf if mine else 2 ** 255])
            if s == u.S_LIQCALL and mc_state is not None:
                pay, got, flag = self.liquidate(data)
                mc_state["pay"], mc_state["got"], mc_state["flag"] = pay, got, flag
                self.measured.append((decode(["address", "address", "address", "uint256", "bool"], arg)[3], flag))
                return b""
        if to == self.prov and s == u.S_ORACLE:
            return encode(["address"], [self.oracle])
        if to == self.oracle:
            if s == u.S_UNIT:
                return encode(["uint256"], [self.UNITV])
            if s == u.S_PRICE:
                a = decode(["address"], arg)[0].lower()
                return encode(["uint256"], [{self.usdc: self.P_USDC, self.coll: self.P_COLL}.get(a, 0)])
        if s == u.S_DECIMALS and to in self.tok:
            return encode(["uint256"], [6 if to == self.usdc else 18])
        if s == u.S_BALANCE:
            who = decode(["address"], arg)[0].lower()
            if who == u.MULTICALL3.lower() and mc_state is not None:       # 測るための残高（清算の前後で変わる）
                done = "pay" in mc_state
                if to == self.usdc:
                    return encode(["uint256"], [u.BIG - (mc_state["pay"] if done else 0)])
                if to == self.coll:
                    return encode(["uint256"], [5 + (mc_state["got"] if done and not mc_state["flag"] else 0)])
                if to == self.tok[self.coll][0]:
                    return encode(["uint256"], [mc_state["got"] if done and mc_state["flag"] else 0])
            if who == self.user:
                if to == self.tok[self.coll][0]:
                    return encode(["uint256"], [self.coll_bal])
                if to == self.tok[self.usdc][2]:
                    return encode(["uint256"], [self.debt])
                return encode(["uint256"], [0])
        raise u.RpcError({"code": 3, "message": "execution reverted"})

    def rpc(self, method, params, timeout=20):
        self.methods.append(method)
        if method == "eth_blockNumber":
            return hex(self.head)
        if method == "eth_gasPrice":
            return hex(2 * 10 ** 9)      # 2 gwei
        if method == "eth_getLogs":
            f = params[0]
            assert f["address"] == u.POOL and f["topics"] == [u.LOG_TOPICS]
            lo, hi = int(f["fromBlock"], 16), int(f["toBlock"], 16)
            assert hi <= self.head - u.LOG_LAG and hi - lo < u.LOG_CHUNK
            return [lg for lg in self.logs_extra if lo <= int(lg["blockNumber"], 16) <= hi]
        if method == "eth_estimateGas":
            assert params[2] == u.funds_override(self.usdc, u.DRY_OWNER, u.POOL) and params[0]["to"] == u.POOL
            assert params[0]["from"] == u.DRY_OWNER
            return hex(self.gas)
        if method == "eth_call":
            tx = params[0]
            to, data = tx["to"].lower(), bytes.fromhex(tx["data"][2:])
            if to == u.MULTICALL3.lower():
                _, calls = decode(["bool", "(address,bytes)[]"], data[4:])
                mc_state = None
                if len(params) > 2:          # 測る呼び出し：Multicall3 に残高と承認だけを置く
                    assert params[2] == u.funds_override(self.usdc, u.MULTICALL3, u.POOL)
                    mc_state = {}
                out = []
                for t, d in calls:
                    try:
                        out.append((True, self.one(t, d, mc_state)))
                    except u.RpcError as e:
                        out.append((False, bytes.fromhex(e.data[2:])))
                return "0x" + encode(["(bool,bytes)[]"], [out]).hex()
            if to == self.usdc and data[:4] in (u.S_BALANCE, u.S_ALLOWANCE) and len(params) > 2:
                owner = decode(["address"], data[4:36])[0].lower()
                assert params[2] == u.funds_override(self.usdc, owner, u.POOL)
                return "0x" + encode(["uint256"], [u.BIG if self.fundable else 0]).hex()
            if to == self.pool and data[:4] == u.S_LIQCALL:
                # 本番で送るのと同じ取引：仮の送り主からプールを直接。置くのは借入の資産の残高と承認だけ（契約は置かない）
                assert tx["from"] == u.DRY_OWNER and list(params[2]) == [self.usdc] and "code" not in params[2][self.usdc]
                assert params[2] == u.funds_override(self.usdc, u.DRY_OWNER, u.POOL)
                self.direct_calls.append(decode(["address", "address", "address", "uint256", "bool"], data[4:])[3:])
                if not self.direct_ok:
                    raise u.RpcError({"code": 3, "message": "execution reverted", "data": "0xdeadbeef"})
                self.liquidate(data)
                return "0x"
            return "0x" + self.one(to, data).hex()
        raise AssertionError(method)


def _ready(monkeypatch, ch):
    monkeypatch.setattr(u, "rpc", ch.rpc)
    ch.logs_extra = [_borrow_log(ch.head - 100, ch.user)]
    return {}


def test_step_counts_capital_limited_hold_once(monkeypatch):
    ch = FakeChain()
    st = _ready(monkeypatch, ch)
    r = u.step(st)
    assert r["errors"] == 0, r
    assert r["reserves"] == 2 and r["base_unit"] == str(10 ** 8) and r["evidence_assets_listed"] == [ch.usdc]
    assert r["borrowers"] == 1 + len(u.SEED_USERS) and r["unhealthy_accounts"] == 1 and r["opportunities"] == 1
    assert r["sim_positive_step"] == 1 and r["positive"] == 1 and "intents" not in r
    # 測る：元手 10 ドルまで → 返済 10 USDC、そのあと借入の全部（プールが半分の 45 に切る）。直接の呼び出しは 10 USDC・担保そのもの
    assert ch.measured == [(10 * 10 ** 6, False), (90 * 10 ** 6, False)] and ch.direct_calls == [(10 * 10 ** 6, False)]
    # 受け取り 10 × 1.1 ＝ 11 ドル分の担保。差額 1.0 − ガス（400,000 × 2 gwei × 1 ドル ＝ 0.0008）
    assert r["est_net_usd"] == pytest.approx(1.0 - 0.0008, abs=1e-5) and r["base_usd"] == 1.0
    c = r["candidates"][0]
    assert c["result"] == "sim_ok" and c["mode"] == "underlying" and c["repay_usd"] == pytest.approx(10) and c["gas_src"] == "estimate"
    assert int(c["received"]) == 11 * E18 // 50 and c["coll"] == ch.coll and c["hf"] == 0.95
    assert c["calldata"] == {"to": u.POOL, "selector": "0x00a718a9", "bytes": 164}
    # 元手に上限が無ければ：返済 45 ドル・差額 4.5 ドル。これは観測で、est_net_usd には入れない
    assert c["full"] == {"repay_usd": 45.0, "hold_usd": 4.5}
    assert r["full_hold_usd_now"] == 4.5 and r["full_capital_usd_now"] == 45.0 and r["recv_modes"] == {"underlying": 1, "atoken": 0}
    assert not any("send" in m.lower() or "sign" in m.lower() for m in ch.methods)
    json.dumps(r), json.dumps(st)
    # 2 回目：同じ借り手の同じ機会は数え直さない
    ch.head += 100
    r2 = u.step(st)
    assert r2["sim_positive_step"] == 0 and r2["est_net_usd"] == 0.0 and r2["sim_positive_now"] == 1 and r2["open_episodes"] == 1
    # まねた相手が清算した（こちらが試算でプラスを見た後のブロック）→ won_race
    ch.head += 100
    ch.logs_extra = [_liq_log(ch.head - 10, ch.user, u.EARNER, ch.coll, ch.usdc)]
    ch.debt = 0
    r3 = u.step(st)
    assert r3["race"] == {"won_race": 1, "lost_race": 0, "unknown": 0} and r3["earner_seen"] == 1 and r3["open_episodes"] == 0
    assert r3["won_examples"][0]["their_tx"] == "0x77" and r3["fail_kind"] == {"no_opportunity": 1}
    assert r3["race_cum"] == {"won_race": 1, "lost_race": 0, "unknown": 0}


def test_small_debt_is_measured_once(monkeypatch):
    ch = FakeChain()
    ch.debt, ch.close_factor = 8 * 10 ** 6, 1          # 借入 8 ドル（全部返せる）＜ 元手 10 ドル → 測るのは 1 通り
    st = _ready(monkeypatch, ch)
    r = u.step(st)
    assert ch.measured == [(8 * 10 ** 6, False)] and r["sim_positive_step"] == 1
    assert r["candidates"][0]["full"] == {"repay_usd": 8.0, "hold_usd": 0.8}
    assert r["est_net_usd"] == pytest.approx(0.8 - 0.0008, abs=1e-5)


def test_atoken_only_collateral_is_not_counted(monkeypatch):
    ch = FakeChain()
    ch.underlying_ok = False        # 担保そのものは引き出せない（流動性なし・送金の制限）→ aToken でなら受け取れる
    st = _ready(monkeypatch, ch)
    r = u.step(st)
    assert r["fail_kind"] == {"model_only": 1} and r["sim_positive_step"] == 0 and r["est_net_usd"] == 0.0
    c = r["candidates"][0]
    assert c["result"] == "atoken_only" and c["mode"] == "atoken" and c["hold_usd"] == pytest.approx(1.0)
    assert r["recv_modes"] == {"underlying": 0, "atoken": 1} and ch.direct_calls == []
    assert r["revert_detail"] == {"underlying:0x08c379a0": 1}


def test_collateral_without_known_sell_route_is_not_counted(monkeypatch):
    ch = FakeChain()
    ch.coll = u.EVIDENCE_COLL       # 相手の例の担保：売り先を確かめていない → オラクル価格のプラスは数えない（P59）
    ch.tok = {ch.usdc: ch.tok[ch.usdc], ch.coll: ch.tok[u.WETH]}
    st = _ready(monkeypatch, ch)
    r = u.step(st)
    assert r["fail_kind"] == {"not_sellable": 1} and r["sim_positive_step"] == 0 and r["est_net_usd"] == 0.0 and r["positive"] == 0
    c = r["candidates"][0]
    assert c["result"] == "not_sellable" and c["mode"] == "underlying" and c["hold_usd"] == pytest.approx(1.0)
    assert r["unsold_hold_usd_now"] == pytest.approx(1.0) and r["evidence_assets_listed"] == [ch.coll, ch.usdc]
    assert r["full_hold_usd_now"] == 4.5 and "eth_estimateGas" not in ch.methods
    assert u.EVIDENCE_COLL not in u.LIQUID and set(u.LIQUID) == {u.USDC, u.WXDAI, u.WETH}


def test_revert_then_lost_race(monkeypatch):
    for kind in ("both", "direct"):
        ch = FakeChain()
        if kind == "both":
            ch.underlying_ok = ch.atoken_ok = False
        else:
            ch.direct_ok = False
        st = _ready(monkeypatch, ch)
        r = u.step(st)
        assert r["sim_positive_step"] == 0 and r["est_net_usd"] == 0.0 and r["fail_kind"] == {"sim_revert_protocol": 1}, r
        assert r["candidates"][0]["result"] == "sim_revert_protocol"
        assert ("direct:0xdeadbeef" in r["revert_detail"]) == (kind == "direct")
        ch.head += 50
        ch.logs_extra = [_liq_log(ch.head - 5, ch.user, A(0x51), ch.coll, ch.usdc),
                         _liq_log(ch.head - 4, A(0xFEED), A(0x51), ch.coll, ch.usdc)]
        n = len(ch.measured)
        r2 = u.step(st)
        assert r2["race"] == {"won_race": 0, "lost_race": 1, "unknown": 1} and r2["fail_kind"].get("race_lost") == 1
        assert r2["skipped_accounts"] == 1 and len(ch.measured) == n        # だめだった借り手はしばらく飛ばす


def test_gas_makes_it_negative(monkeypatch):
    ch = FakeChain()
    ch.gas = 600_000_000      # 1.2 ドルのガス > 1.0 ドルの差額
    st = _ready(monkeypatch, ch)
    r = u.step(st)
    assert r["sim_positive_step"] == 0 and r["est_net_usd"] == 0.0 and r["fail_kind"] == {"sim_negative": 1}


def test_unfundable_token_is_not_counted(monkeypatch):
    ch = FakeChain()
    ch.fundable = False
    st = _ready(monkeypatch, ch)
    r = u.step(st)
    assert r["fail_kind"] == {"model_only": 1} and r["opportunities"] == 0 and r["sim_positive_step"] == 0
    assert ch.measured == [] and ch.direct_calls == [] and st["funded"] == {ch.usdc + "|" + u.DRY_OWNER: False}


def test_too_good_to_be_true_is_price_unreliable(monkeypatch):
    ch = FakeChain()
    ch.BONUS = 300            # 受け取りが支払いの 3 倍：オラクルの読み違いを疑って数えない
    st = _ready(monkeypatch, ch)
    r = u.step(st)
    assert r["sim_positive_step"] == 0 and r["est_net_usd"] == 0.0 and r["fail_kind"] == {"price_unreliable": 1}
    assert r["candidates"][0]["result"] == "price_unreliable"


def test_dust_healthy_and_bad_market_config(monkeypatch):
    ch = FakeChain()
    ch.debt = 300_000         # 借入 0.3 ドル：塵
    st = _ready(monkeypatch, ch)
    r = u.step(st)
    assert r["fail_kind"] == {"dust_skipped": 1} and r["opportunities"] == 0 and ch.measured == []
    ch1 = FakeChain()
    ch1.hf = 12 * 10 ** 17    # 健全 → 何もしない
    st = _ready(monkeypatch, ch1)
    r = u.step(st)
    assert r["fail_kind"] == {"no_opportunity": 1} and r["unhealthy_accounts"] == 0 and "eth_gasPrice" not in ch1.methods
    ch2 = FakeChain()
    ch2.reserves_ok = False   # getReservesList が読めない → 止まる
    monkeypatch.setattr(u, "rpc", ch2.rpc)
    r = u.step({})
    assert r["fail_kind"] == {"market_config_bad": 1} and r["errors"] == 1 and r["sim_positive_step"] == 0
