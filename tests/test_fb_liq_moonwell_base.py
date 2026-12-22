"""bots/fb_liq_moonwell_base のテスト。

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
UNITDIR = ROOT / "bots" / "fb_liq_moonwell_base"
sys.path.insert(0, str(ROOT))


def tool(name):
    for d in (Path("/opt/tools"), Path.home() / ".foundry" / "bin"):
        if (d / name).exists():
            return str(d / name)
    return shutil.which(name)


def load():
    spec = importlib.util.spec_from_file_location("fb_liq_moonwell_base_unit", UNITDIR / "unit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


u = load()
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
    assert 30 <= u.INTERVAL_SEC <= 120 and u.ENABLED is True and u.NAME == "fb_liq_moonwell_base"
    assert u.RELAY == "http://127.0.0.1:8545/paper/base"
    man = (UNITDIR / "manifest.yaml").read_text()
    for key in ("name: fb_liq_moonwell_base", "type:", "template:", "earner_evidence:", "chain: base", "exploration_only: false"):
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
    assert p == pytest.approx(2.5) and cost == pytest.approx(0.015 + u.L1_FEE_USD) and net == pytest.approx(2.5 - 0.015 - u.L1_FEE_USD)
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
    # 利益 2.5 ドル − ガス（500,000 × 0.01 gwei × 3000 ドル ＝ 0.015）− L1 0.02
    assert r["est_net_usd"] == pytest.approx(2.5 - 0.015 - u.L1_FEE_USD, abs=1e-6)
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
    ch.profit = 10_000      # 0.01 ドル：ガス後マイナス
    monkeypatch.setattr(u, "rpc", ch.rpc)
    r = u.step(_state_with_route(ch))
    assert r["sim_positive_step"] == 0 and r["est_net_usd"] == 0.0 and r["fail_kind"] == {"sim_negative": 1}
    assert r["candidates"][0]["net_usd"] < 0


# ---------- 古い借り手（12-22：BACK_MAX より前の借り手を市場の始まりまで集める） ----------

def _deep_chain(monkeypatch, debts, blocks):
    """debts：{借り手: USDC の借入}、blocks：{借り手: Borrow のブロック}。最新の側にはログが無い。"""
    ch = FakeChain()
    ch.head, ch.liquidatable = 60_000, False
    ch.under = {ch.m_debt: u.USDC.lower(), ch.m_coll: A(0xC0), ch.m_weth: u.WETH.lower()}
    ch.widths, ch.max_width, ch.liquidity = [], 10 ** 9, {}

    def one(to, data, _orig=ch.one):
        if data[:4] == u.S_DEBT:
            return encode(["uint256"], [debts.get(decode(["address"], data[4:])[0].lower(), 0) if to.lower() == ch.m_debt else 0])
        if data[:4] == u.S_LIQUIDITY:
            liq, sf = ch.liquidity.get(decode(["address"], data[4:])[0].lower(), (50 * ch.E18, 0))
            return encode(["uint256"] * 3, [0, liq, sf])
        return _orig(to, data)
    ch.one = one

    def rpc(method, params, timeout=20, _orig=ch.rpc):
        if method != "eth_getLogs":
            return _orig(method, params, timeout)
        lo, hi = int(params[0]["fromBlock"], 16), int(params[0]["toBlock"], 16)
        ch.widths.append(hi - lo + 1)
        if hi - lo + 1 > ch.max_width:
            raise u.RpcError({"code": -32602, "message": "logs_range_too_large"})
        return [{"address": ch.m_debt, "blockNumber": hex(b), "topics": [u.T_BORROW],
                 "data": "0x" + (encode(["address"], [a]) + b"\x00" * 96).hex()} for a, b in blocks.items() if lo <= b <= hi]
    monkeypatch.setattr(u, "rpc", rpc)
    monkeypatch.setattr(u, "DEEP_FLOOR", 1000)
    st = {**_state_with_route(ch), "fwd": 60_001, "back": 50_000, "back_floor": 50_000}
    return ch, st


def test_deep_finds_old_open_borrowers_and_liquidates(monkeypatch):
    old, closed, dust = A(0xB0B), A(0xC105ED), A(0xD057)
    ch, st = _deep_chain(monkeypatch, {old: 90 * 10 ** 6, dust: 10 ** 5}, {old: 20_000, closed: 20_001, dust: 1_000})
    ch.liquidity[old] = (0, 10 * ch.E18)
    r = u.step(st)
    assert r["errors"] == 0, r
    # 市場の始まりまで読み、いまも 0.5 ドル以上借りている人だけを残す（端のブロックも読む）
    assert st["deep"]["back"] == 1000 and set(st["deep"]["users"]) == {old}
    assert r["deep"]["logs"] == 3 and r["deep"]["closed"] == 2
    # 同じ回で清算の試算まで進み、依頼が出る
    assert r["sim_positive_step"] == 1 and len(r["intents"]) == 1 and r["deep"]["candidates"] == 1
    json.dumps(st), json.dumps(r)


def test_cash_wait_is_broken_down_by_collateral_market(monkeypatch):
    monkeypatch.setattr(u, "multicall", lambda calls: [(True, encode(["uint256"], [0])) for _ in calls])
    st = {"cash_wait": {A(1): [A(0xC1), 0, 10 ** 18], A(2): [A(0xC1), 0, 10 ** 18], A(3): [A(0xC2), 0, 10 ** 18], A(4): [A(0xC2), 0, 1]}}
    res = {"fail_kind": {}, "errors": 0}
    u.release_cash_wait(st, {A(1): 1, A(2): 1, A(3): 1}, res)       # 飛ばしていない A(4) は数えない
    assert res["cash_waiting"] == 3
    assert sum(v[0] for v in res["cash_wait_by"].values()) == 3 and set(res["cash_wait_by"]) == {A(0xC1)[:10]}


def test_deep_failures_back_off_and_come_after_recent_borrowers(monkeypatch):
    old, recent = A(0x01D), A(0x4EC)
    ch, st = _deep_chain(monkeypatch, {}, {})
    ch.sim = "swapshort"
    ch.liquidity = {old: (0, 99 * ch.E18), recent: (0, ch.E18)}
    st["borrowers"] = {recent: 5}
    st["deep"] = {"back": 1000, "chunk": 5000, "users": {old: [90.0, 1]}, "logs": 0, "closed": 0, "errors": 0}
    r = u.step(st)
    assert [c["borrower"] for c in r["candidates"]] == [recent, old]      # 不足額が大きくても、いつもの借り手が先
    waits = []
    for _ in range(6):
        waits.append(round((st["skip"][old] - time.time()) / u.SKIP_FAIL_SEC))
        assert round((st["skip"][recent] - time.time()) / u.SKIP_FAIL_SEC) == 1
        st["skip"] = {}
        st["deep"]["users"][old][1] = 1
        u.step(st)
    assert waits == [1, 2, 4, 8, 12, 12]                                   # 30 分 → 6 時間で止まる
    ch.sim, st["skip"], st["deep"]["users"][old][1] = "profit", {}, 1
    assert u.step(st)["positive"] == 2 and st["deep_fails"] == {}


def test_deep_waits_for_recent_scan_and_keeps_place_on_error(monkeypatch):
    ch, st = _deep_chain(monkeypatch, {A(5): 10 ** 9}, {A(5): 45_100})
    ch.max_width = 1250
    st["back"] = 50_001                      # 30 日分がまだ残っている → 始めない
    monkeypatch.setattr(u, "BACK_CHUNKS", 0)
    u.step(st)
    assert "deep" not in st
    st["back"] = 50_000
    for want in (2500, 1250):                # 幅で断られたら場所は進めず、幅だけ半分にする
        st.get("deep", {})["t"] = 0
        u.step(st)
        assert st["deep"]["back"] == 50_000 and st["deep"]["chunk"] == want
    n = len(ch.widths)
    u.step(st)
    assert len(ch.widths) == n               # 30 秒たつまでは読まない
    st["deep"]["t"] = 0
    u.step(st)
    assert st["deep"]["back"] == 1000 and st["deep"]["chunk"] == 1250 and A(5) in st["deep"]["users"]
    n = len(ch.widths)
    st["deep"]["t"] = 0
    u.step(st)
    assert len(ch.widths) == n               # 読み終えたら、もう読まない


def test_deep_reads_near_liquidation_every_time_and_rest_in_turn(monkeypatch):
    ch, st = _deep_chain(monkeypatch, {}, {})
    users = {A(0x1000 + i): [100.0, 0] for i in range(400)}
    near = A(0x1000 + 399)
    users[near][1] = 1
    st["borrowers"], st["deep"] = {A(0x1001): 5}, {"back": 1000, "chunk": 5000, "users": users, "logs": 0, "closed": 0, "errors": 0}
    picks = [u.deep_pick(st) for _ in range(3)]
    assert all(near in p for p in picks) and A(0x1001) not in st["deep"]["users"]      # いつもの一覧に居る人は外す
    assert set().union(*picks) == set(st["deep"]["users"]) and max(map(len, picks)) <= u.DEEP_SLICE + 1
    ch.liquidity[near] = (50 * ch.E18, 0)        # 余力 50 ドル ÷ 借入 100 ドル → 順番待ちへ
    cold = A(0x1000)
    ch.liquidity[cold] = (5 * ch.E18, 0)         # 余力 5% → 毎回読む
    for _ in range(3):
        u.shortfalls(st)
    assert st["deep"]["users"][near][1] == 0 and st["deep"]["users"][cold][1] == 1
    # 塵で飛ばしている人は飛ばす間は毎回読まず、飛ばす期限も消さない
    ch.liquidity[cold] = (0, ch.E18)
    st["skip"] = {cold: time.time() + 999}
    u.shortfalls(st)
    assert st["deep"]["users"][cold][1] == 0
    st["deep"]["cur"] = u.DEEP_SLICE
    u.step(st)
    assert cold in st["skip"]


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
    monkeypatch.setattr(u, "MULTICALL3", env["mc"])


def _state(env):
    now = time.time()
    return {"routes": {env["coll"] + "|" + env["debt"]: {"t": now, "r": [[[env["pool_cd"], 0, env["debt"]]]]},
                       env["weth"] + "|" + env["debt"]: {"t": now, "r": [[[env["pool_wd"], 0, env["debt"]]]]}}}


@need_evm
def test_embedded_bytecode_matches_source(env):
    """unit.py に埋め込んだ実行後バイトコードが、contracts/src/CForkLiquidator.sol を今ビルドしたものと同じ。"""
    assert u.RUNTIME == _art("CForkLiquidator", "CForkLiquidator.sol")["deployedBytecode"]["object"]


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
    st = _state(env)
    r = u.step(st)
    for k in REQUIRED:
        assert k in r
    assert r["errors"] == 0, r
    assert r["markets"] == 3 and r["borrowers"] == 3 and r["shortfall_accounts"] == 2
    assert r["opportunities"] == 2 and r["sim_positive_step"] == 2 and r["positive"] == 2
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
    assert r2["sim_positive_step"] == 1 and r2["shortfall_accounts"] == 2 and r2["sim_positive_now"] == 2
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
