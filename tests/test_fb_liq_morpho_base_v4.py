"""bots/fb_liq_morpho_base_v4 のテスト（ネットワークなし。rpc・api を手元のにせものに差し替える）。

確かめること：相手（0x0b1fa504、Morpho のフラッシュ＋Uniswap v4 で売る）と同じ形の数え方 ＝ 清算の eth_call の戻り値の担保を
V4Quoter の見積もりで借入の資産に売り、売った額 − 返済 − ガス代がプラスのときだけ 1 回数える。Quoter を確かめられない間は何も数えない。
"""
import importlib.util
import json
import math
import sys
from pathlib import Path

import pytest
import requests
from eth_abi import decode, encode

UNIT = "fb_liq_morpho_base_v4"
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
MPT = ["(address,address,address,address,uint256)", "address", "uint256", "uint256", "bytes"]
ETH_USD = 3000


def A(n):
    return "0x%040x" % n


def test_gate_and_manifest():
    from agents_ds.builder import check_code
    src = (UNITDIR / "unit.py").read_text(encoding="utf-8")
    assert check_code(src) == []
    assert 30 <= u.INTERVAL_SEC <= 120 and u.ENABLED is True and u.NAME == UNIT
    assert u.RELAY == "http://127.0.0.1:8545/paper/" + u.CHAIN
    man = (UNITDIR / "manifest.yaml").read_text(encoding="utf-8")
    for key in ("name: " + UNIT, "type:", "template:", "earner_evidence:", "chain: " + u.CHAIN, "capital: 元手なし"):
        assert key in man
    for must in (u.EARNERS[0], u.EVIDENCE_TX, u.MORPHO, u.POOL_MANAGER, u.V4_QUOTER):
        assert must in man and must in src
    # まねた相手と証拠の取引は先頭のコメントにも書く
    head = src.split('"""', 2)[1]
    assert u.EARNERS[0] in head and u.EVIDENCE_TX in head and "0x9e5faafc" in head
    # 本番用の契約は付けない（v4 の unlock の中で売る契約がまだ無い）。依頼（intents）も出さない
    assert not (UNITDIR / "live").exists() and "intents" not in src.split('"""', 2)[2]
    assert u.S_LIQUIDATE.hex() == "d8eabcb8" and u.S_V4QUOTE.hex() == "aa9d21cb"
    note = "".join(p.read_text(encoding="utf-8") for p in (ROOT / "notes" / "fb").glob("*" + UNIT + ".md"))
    assert u.EVIDENCE_TX in note and u.EARNERS[0] in note


def test_step_returns_required_keys_when_rpc_is_down(monkeypatch):
    def boom(method, params, timeout=20):
        raise requests.ConnectionError("refused")
    monkeypatch.setattr(u, "rpc", boom)
    r = u.step({})
    for k in REQUIRED:
        assert k in r
    assert r["sim_positive_step"] == 0 and r["est_net_usd"] == 0.0 and r["errors"] == 1 and r["fail_kind"] == {"rpc_denied": 1}
    json.dumps(r)


def test_v4_key_and_quote_calldata():
    # 通貨はアドレスの小さい順。ETH（0x0）は必ず currency0 ＝ ETH を入れるなら zeroForOne
    k = u.v4_key(u.USDC, u.ZERO, 500, 10)
    assert k == (u.ZERO, u.USDC.lower(), 500, 10, u.ZERO)
    d = u.v4_quote_data(u.ZERO, u.USDC, 10 ** 16, 500, 10)
    assert d[:4] == u.S_V4QUOTE
    key, zfo, amount, hook = decode([u.V4_PARAMS], d[4:])[0]
    assert key == k and zfo is True and amount == 10 ** 16 and hook == b""
    key, zfo, _amt, _h = decode([u.V4_PARAMS], u.v4_quote_data(u.USDC, u.ZERO, 5, 3000, 60)[4:])[0]
    assert key == (u.ZERO, u.USDC.lower(), 3000, 60, u.ZERO) and zfo is False
    # WETH（0x42…06）と USDC（0x83…13）：WETH が currency0
    key, zfo, _amt, _h = decode([u.V4_PARAMS], u.v4_quote_data(u.USDC, u.WNATIVE, 5, 100, 1)[4:])[0]
    assert key[0] == u.WNATIVE.lower() and zfo is False


def test_sell_v4_routes(monkeypatch):
    coll = A(0xC011)
    book = {}

    def quotes(pairs):
        return [book.get((a.lower(), b.lower()), lambda x: (0, 0, 0))(amt) for a, b, amt in pairs]
    monkeypatch.setattr(u, "v4_quotes", quotes)
    usdc, weth = u.USDC.lower(), u.WNATIVE.lower()
    assert u.sell_v4(coll, 100, usdc) == (0, 0, "")                       # どこにもプールが無い
    assert u.sell_v4(usdc, 77, usdc) == (77, 0, "same")
    assert u.sell_v4(coll, 2 ** 130, usdc) == (0, 0, "")                  # uint128 に入らない量は見積もらない
    book[(coll, usdc)] = lambda x: (x * 2, 100_000, 3000)
    assert u.sell_v4(coll, 100, usdc) == (200, 100_000, "v4 3000")
    # ETH を挟む 2 段のほうが多く受け取れる
    book[(coll, u.ZERO)] = lambda x: (x * 5, 110_000, 10000)
    book[(u.ZERO, usdc)] = lambda x: (x, 90_000, 500)
    assert u.sell_v4(coll, 100, usdc) == (500, 200_000, "v4 10000 > eth 500")
    # 借入が WETH：ETH で受けて包むだけ（2 段目の見積もりは要らない）
    assert u.sell_v4(coll, 100, weth) == (500, 140_000, "v4 10000 > wrap")


class FakeChain:
    """rpc・api の差し替え：Morpho・オラクル・トークン・Multicall・V4Quoter を、手元の値で答える。"""
    LLTV = 86 * E18 // 100
    PRICE = 2000 * 10 ** 24

    def __init__(self):
        self.head = 50_000
        self.market = "0x" + "ab" * 32
        self.loan, self.coll, self.oracle = u.USDC.lower(), A(0xC0 << 100), A(0x0AC1E)
        self.user = A(0xB0B)
        self.borrowed = 90 * 10 ** 6
        self.collateral = E18 // 20
        self.fundable = True
        self.sellable = True          # v4 に 担保→USDC のプール（0.3%/60）があるか
        self.sell_pct = 100           # v4 の売値 ÷ オラクルの値段
        self.max_fill = None          # プールが受けられる担保の量（これを超えた分は 0 で売れる）
        self.pm = u.POOL_MANAGER
        self.revert = False
        self.api_down = False
        self.sim_calls, self.logs_extra, self.methods, self.quote_gas = [], [], [], []
        self.gas = 200_000

    def api(self, query, variables):
        assert variables == {"c": [u.CHAIN_ID]} and "healthFactor_lte:1.02" in query
        self.api_calls = getattr(self, "api_calls", 0) + 1
        if self.api_down:
            raise RuntimeError("api: down")
        return {"marketPositions": {"items": [{
            "healthFactor": 0.95, "user": {"address": self.user},
            "market": {"marketId": self.market, "lltv": str(self.LLTV), "loanAsset": {"address": self.loan, "decimals": 6},
                       "collateralAsset": {"address": self.coll, "decimals": 18}},
            "state": {"borrowAssets": str(self.borrowed), "borrowAssetsUsd": self.borrowed / 1e6, "collateralUsd": 100.0}}]}}

    def quote(self, arg):
        key, zfo, amount, hook = decode([u.V4_PARAMS], arg)[0]
        assert hook == b"" and key[4] == u.ZERO and int(key[0], 16) < int(key[1], 16)
        tin, tout = (key[0], key[1]) if zfo else (key[1], key[0])
        tier = (key[2], key[3])
        assert tier in u.V4_TIERS
        if (tin, tout, tier) == (u.ZERO, u.USDC.lower(), (500, 10)):
            return encode(["uint256", "uint256"], [amount * ETH_USD * 10 ** 6 // E18, 90_000])
        if self.sellable and (tin, tout, tier) == (self.coll, self.loan, (3000, 60)):
            fill = amount if self.max_fill is None else min(amount, self.max_fill)
            return encode(["uint256", "uint256"], [fill * self.PRICE // 10 ** 36 * self.sell_pct // 100, 150_000])
        raise u.RpcError({"code": 3, "message": "execution reverted"})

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
            return encode(["address"], [A(0x9001)])
        if to == A(0x9001) and s == u.S_SLOT0:
            return encode(["uint256"] * 2, [int(math.sqrt(ETH_USD * 1e6 / 1e18) * 2 ** 96), 0])
        if to == u.V4_QUOTER and s == u.S_PM:
            return encode(["address"], [self.pm])
        if to == u.V4_QUOTER and s == u.S_V4QUOTE:
            return self.quote(arg)
        raise u.RpcError({"code": 3, "message": "execution reverted"})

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
            assert params[2] == u.funds_override(self.loan) and params[0]["to"] == u.MORPHO
            return hex(self.gas)
        if method == "eth_call":
            tx = params[0]
            to, data = tx["to"].lower(), bytes.fromhex(tx["data"][2:])
            if to == u.MULTICALL3.lower():
                _, calls = decode(["bool", "(address,bytes)[]"], data[4:])
                if any(t.lower() == u.V4_QUOTER for t, _d in calls):
                    self.quote_gas.append(tx.get("gas"))       # 見積もりのまとめ読みにはガス上限を付ける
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
                # 仮の送り主から Morpho を直接。置くのは借入の資産の残高と承認だけ（フラッシュで借りた直後と同じ。契約は置かない）
                assert tx["from"] == u.DRY_OWNER and list(params[2]) == [self.loan] and "code" not in params[2][self.loan]
                mp, borrower, seized, shares, cb = decode(MPT, data[4:])
                assert mp == (self.loan, self.coll, self.oracle, A(1), self.LLTV) and borrower == self.user and cb == b""
                assert (seized == 0) != (shares == 0)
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


def _liq_log(blk, market, user, liquidator, tx="0x77"):
    t = lambda a: "0x" + a[2:].rjust(64, "0")  # noqa: E731
    return {"address": u.MORPHO, "blockNumber": hex(blk), "transactionHash": tx, "topics": [u.T_LIQ, market, t(liquidator), t(user)],
            "data": "0x" + encode(["uint256"] * 5, [7, 8, 9, 0, 0]).hex()}


def test_full_size_sold_on_v4_is_counted_once_then_won_race(monkeypatch):
    ch = FakeChain()
    _patch(monkeypatch, ch)
    st = {}
    r = u.step(st)
    assert r["errors"] == 0, r
    assert r["watching"] == 1 and r["liquidatable"] == 1 and r["opportunities"] == 1
    assert r["sim_positive_step"] == 1 and r["positive"] == 1 and "intents" not in r
    assert r["quoter"] == {"ok": True, "why": ""} and r["mark"].startswith("atomic_sell_v4")
    lif = u.lif_of(ch.LLTV)
    # フラッシュで借りる形：借入の全部 90 を返し、担保 90 × 倍率 ドル分を受け取って v4 で売る。
    # ガス ＝（清算 200,000 ＋ 売り 150,000 ＋ フラッシュの分 120,000）× 0.01 gwei × 3000 ドル ＋ L1 の分
    gas_usd = (200_000 + 150_000 + u.V4_OVERHEAD_GAS) * 1e7 / 1e18 * ETH_USD + u.L1_FEE_USD
    want = 90 * (lif - 1) - gas_usd
    assert r["est_net_usd"] == pytest.approx(want, abs=2e-4) and r["native_usd"] == pytest.approx(ETH_USD, rel=1e-6)
    c = r["candidates"][0]
    assert c["result"] == "sim_ok" and c["size"] == "1/1" and c["route"] == "v4 3000" and c["repay_usd"] == pytest.approx(90)
    assert c["sell_usd"] == pytest.approx(90 * lif, abs=1e-3) and c["net_atomic_usd"] == pytest.approx(want, abs=2e-4)
    assert c["gas"] == 200_000 + 150_000 + u.V4_OVERHEAD_GAS and c["gas_usd"] == pytest.approx(gas_usd, abs=1e-6)
    assert c["calldata"] == {"to": u.MORPHO, "selector": "0xd8eabcb8", "bytes": c["calldata"]["bytes"]}
    assert ch.sim_calls == [(0, 90 * 10 ** 12)]
    assert ch.quote_gas and all(g == hex(u.QUOTE_GAS) for g in ch.quote_gas)
    assert not any("send" in m.lower() or "sign" in m.lower() for m in ch.methods)
    json.dumps(r), json.dumps(st)
    # 2 回目：同じ借り手の同じ機会は数え直さない。Quoter の確かめも 1 時間は繰り返さない
    ch.head += 100
    ch.pm = A(0xBAD)
    r2 = u.step(st)
    assert r2["sim_positive_step"] == 0 and r2["est_net_usd"] == 0.0 and r2["sim_positive_now"] == 1 and r2["open_episodes"] == 1
    assert ch.api_calls == 1                 # API の一覧は 5 分使い回す
    # まねた相手が清算した（こちらが試算でプラスを見た後のブロック）→ won_race
    ch.head += 100
    ch.logs_extra = [_liq_log(ch.head - 10, ch.market, ch.user, u.EARNERS[0])]
    ch.borrowed = 0
    r3 = u.step(st)
    assert r3["race"] == {"won_race": 1, "lost_race": 0, "unknown": 0} and r3["earner_seen"] == 1 and r3["open_episodes"] == 0
    assert r3["won_examples"][0]["their_tx"] == "0x77" and r3["fail_kind"] == {"no_opportunity": 1}


def test_quoter_unverified_counts_nothing(monkeypatch):
    """Quoter の候補のアドレスが違う（poolManager() が合わない）間は、清算の試算もせず何も数えない。"""
    ch = FakeChain()
    ch.pm = A(0xBAD)
    _patch(monkeypatch, ch)
    st = {}
    r = u.step(st)
    assert r["fail_kind"] == {"quoter_unverified": 1, "no_opportunity": 1} and r["opportunities"] == 0 and r["positive"] == 0
    assert ch.sim_calls == [] and r["quoter"]["ok"] is False and "poolManager" in r["quoter"]["why"]
    # ETH→USDC の見積もりが v3 の値段と 5% より離れているときも同じ
    ch2 = FakeChain()
    _patch(monkeypatch, ch2)
    monkeypatch.setattr(u, "native_price", lambda state, now: 2000.0)
    r = u.step({})
    assert r["fail_kind"].get("quoter_unverified") == 1 and r["positive"] == 0 and "eth_usdc" in r["quoter"]["why"]


def test_quoter_read_error_is_retried_soon(monkeypatch):
    st = {}

    def boom(to, data, frm=None, override=None):
        raise requests.ConnectionError("refused")
    monkeypatch.setattr(u, "call", boom)
    ok, why = u.quoter_ok(st, 10_000.0, 3000.0)
    assert ok is False and "refused" in why
    assert 10_000.0 - st["quoter"]["t"] == 3300        # 5 分後に確かめ直す（1 時間は待たない）


def test_loan_not_cash_is_not_counted(monkeypatch):
    """利益が USDC・WETH 以外で残る市場は本番で送れない形なので数えない。"""
    ch = FakeChain()
    ch.loan = A(0xDA1)
    _patch(monkeypatch, ch)
    r = u.step({})
    assert r["fail_kind"] == {"loan_not_cash": 1} and r["opportunities"] == 0 and ch.sim_calls == []


def test_not_sellable_collateral_is_not_counted_and_skipped_for_hours(monkeypatch):
    ch = FakeChain()
    ch.sellable = False
    _patch(monkeypatch, ch)
    clock = {"t": 2_000_000.0}
    monkeypatch.setattr(u.time, "time", lambda: clock["t"])
    st = {}
    r = u.step(st)
    assert r["errors"] == 0, r
    assert r["fail_kind"] == {"not_sellable": 1} and r["sim_positive_step"] == 0 and r["est_net_usd"] == 0.0 and r["positive"] == 0
    c = r["candidates"][0]
    assert c["result"] == "not_sellable" and c["sell_usd"] == 0.0 and c["hold_usd"] > 0
    assert len(ch.sim_calls) == 1            # 売り先が無ければ小さい大きさは試さない
    clock["t"] += 3600
    r = u.step(st)
    assert r["opportunities"] == 0 and r["skipped_positions"] == 1
    clock["t"] += u.SKIP_LONG_SEC["not_sellable"]
    r = u.step(st)
    assert r["opportunities"] == 1 and r["fail_kind"].get("not_sellable") == 1


def test_sale_below_repay_is_sell_short_at_every_size(monkeypatch):
    ch = FakeChain()
    ch.sell_pct = 95      # 評価ではプラスだが、売ると 5% 安い（倍率の上乗せ 4.4% より大きい差）
    _patch(monkeypatch, ch)
    r = u.step({})
    assert r["errors"] == 0, r
    assert r["fail_kind"] == {"sell_short": 1} and r["positive"] == 0 and r["est_net_usd"] == 0.0
    c = r["candidates"][0]
    assert c["result"] == "sell_short" and c["net_atomic_usd"] < 0 < c["hold_usd"] and c["size"] == "1/16"
    assert len(ch.sim_calls) == len(u.SIZE_STEPS) and ch.sim_calls[1][1] == 0 and ch.sim_calls[1][0] > ch.sim_calls[2][0] > 0


def test_thin_pool_is_counted_at_smaller_size(monkeypatch):
    """プールが浅くて全部は売れないが、1/4 なら売れる → 1/4 の大きさの分だけ数える。"""
    ch = FakeChain()
    lif = u.lif_of(ch.LLTV)
    full_seized = int(ch.borrowed * lif * 10 ** 36 / ch.PRICE)
    ch.max_fill = full_seized // 4
    _patch(monkeypatch, ch)
    r = u.step({})
    assert r["errors"] == 0, r
    c = r["candidates"][0]
    assert r["positive"] == 1 and c["result"] == "sim_ok" and c["size"] == "1/4"
    assert c["repay_usd"] == pytest.approx(22.5, abs=1e-3) and r["est_net_usd"] == pytest.approx(c["net_atomic_usd"])
    assert 0 < r["est_net_usd"] < 22.5 * (lif - 1)
    assert ch.sim_calls == [(0, 90 * 10 ** 12), (full_seized // 4, 0)]


def test_revert_then_lost_race(monkeypatch):
    ch = FakeChain()
    ch.revert = True
    _patch(monkeypatch, ch)
    st = {}
    r = u.step(st)
    assert r["sim_positive_step"] == 0 and r["est_net_usd"] == 0.0 and r["fail_kind"] == {"sim_revert_protocol": 1}
    assert r["candidates"][0]["result"] == "sim_revert_protocol" and sum(r["revert_detail"].values()) == 1
    ch.head += 50
    ch.logs_extra = [_liq_log(ch.head - 5, ch.market, ch.user, A(0x51)), _liq_log(ch.head - 4, ch.market, A(0xFEED), A(0x51))]
    r2 = u.step(st)
    assert r2["race"] == {"won_race": 0, "lost_race": 1, "unknown": 1} and r2["fail_kind"].get("race_lost") == 1
    assert r2["skipped_positions"] == 1


def test_gas_makes_it_negative(monkeypatch):
    ch = FakeChain()
    ch.gas = 200_000_000       # 6 ドルのガス > 3.9 ドルの差額（どの大きさでもマイナス）
    _patch(monkeypatch, ch)
    r = u.step({})
    assert r["sim_positive_step"] == 0 and r["est_net_usd"] == 0.0 and r["fail_kind"] == {"sell_short": 1}


def test_unfundable_dust_and_api_down(monkeypatch):
    ch = FakeChain()
    ch.fundable = False
    _patch(monkeypatch, ch)
    r = u.step({})
    assert r["fail_kind"] == {"model_only": 1} and r["opportunities"] == 0 and r["sim_positive_step"] == 0 and ch.sim_calls == []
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


def test_watch_list_is_refreshed_after_ttl(monkeypatch):
    ch = FakeChain()
    _patch(monkeypatch, ch)
    clock = {"t": 3_000_000.0}
    monkeypatch.setattr(u.time, "time", lambda: clock["t"])
    st = {}
    u.step(st)
    clock["t"] += u.WATCH_TTL_SEC - 1
    u.step(st)
    assert ch.api_calls == 1
    clock["t"] += 2
    u.step(st)
    assert ch.api_calls == 2
