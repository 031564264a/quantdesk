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


@pytest.fixture(autouse=True)
def _read_logs_every_step(monkeypatch):
    """ログ読みの間引き（12-23）は test_accounts_first で見る。ほかのテストは毎回読む。"""
    monkeypatch.setattr(u, "SCAN_SEC", 0)
    monkeypatch.setattr(u, "RACE_SEC", 0)
    monkeypatch.setattr(u, "WATCH_SEC", 0.0)
    monkeypatch.setattr(u, "DRILL_SEC", 1e12)
    u.LATE["job"] = None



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
SEEDS = u.SEED_BORROWERS
u.SEED_BORROWERS = ()        # にせチェーンは誰でも清算できると答えるので、下の専用のテスト以外では空にする
REQUIRED = ("opportunities", "est_net_usd", "positive", "errors", "sim_positive_step", "fail_kind")


def A(n):
    return "0x%040x" % n


# ---------- ネットワークなし ----------

def test_gate_and_manifest():
    from agents_ds.builder import check_code
    src = (UNITDIR / "unit.py").read_text()
    assert check_code(src) == ["使えない import: concurrent.futures"]        # 12-26：現金の見張りを重い処理と並べる（split と同じ）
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
    assert set(r["sec_parts"]) == {"markets", "logs", "accounts", "soon", "cash_wait", "candidates"}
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


def test_seed_borrowers_are_added_to_existing_state(monkeypatch):
    ch = FakeChain()
    ch.liquidatable = False
    monkeypatch.setattr(u, "rpc", ch.rpc)
    monkeypatch.setattr(u, "SEED_BORROWERS", SEEDS)
    st = {**_state_with_route(ch), "fwd": 1001, "back": 0, "back_floor": 0, "borrowers": {SEEDS[0]: 77}, "deep": {"x": 1}}
    u.step(st)
    assert len(SEEDS) == 4 and set(st["borrowers"]) == set(SEEDS) and st["borrowers"][SEEDS[0]] == 77
    assert all(len(b) == 42 and b == b.lower() for b in SEEDS) and "deep" not in st


def test_cash_wait_is_broken_down_by_collateral_market(monkeypatch):
    c1, c2 = "0xc1" + "0" * 38, "0xc2" + "0" * 38
    monkeypatch.setattr(u, "multicall", lambda calls: [(True, encode(["uint256"], [0])) for _ in calls])
    st = {"cash_wait": {A(1): [c1, 0, 10 ** 18], A(2): [c1, 0, 10 ** 18], A(3): [c2, 0, 10 ** 18], A(4): [c2, 0, 1]}}
    res = {"fail_kind": {}, "errors": 0}
    u.release_cash_wait(st, {A(1): 1, A(2): 1, A(3): 1}, res)       # 飛ばしていない A(4) は数えない
    assert res["cash_waiting"] == 3 and res["cash_wait_by"] == {c1[:10]: [2, [A(1), A(2)]], c2[:10]: [1, [A(3)]]}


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
    # 12-22：anvil の版でガス価格が変わり、残りの清算（利益 2.25 ドル）がガス代負けになったので、1 gwei に固定する
    real = u.rpc
    monkeypatch.setattr(u, "rpc", lambda m, *a, **k: hex(10 ** 9) if m == "eth_gasPrice" else real(m, *a, **k))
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
    # （12-23：試算を先にしたので、見比べの後の回 r3 で数える。依頼は r2 でも出ている）
    assert r2["sim_positive_step"] == 0 and r2["shortfall_accounts"] == 2 and r2["sim_positive_now"] == 2 and len(r2["intents"]) == 2
    r3 = u.step(st)
    assert r3["sim_positive_step"] == 1 and r3["open_episodes"] == 2
    r4 = u.step(st)
    assert r4["sim_positive_step"] == 0 and r4["est_net_usd"] == 0.0 and r4["open_episodes"] == 2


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


# ---------- 12-22：先に取られた清算の理由の記録（lost_reasons・lost_examples） ----------

def _lost(b, blk=100, tx="0x1"):
    return {"block": blk, "tx": tx, "liquidator": A(1), "borrower": b, "m_debt": A(2), "m_coll": A(3), "repay": 7}


def test_lost_reason_kinds_and_bounds():
    b = A(0xB0B)
    f = lambda **st: u.lost_reason(st, _lost(b))  # noqa: E731
    assert f(seen={b: ["dust", 90, 0.2]}, look_block=99) == ("dust", 90, 0.2)
    assert f(seen={}, look_block=99) == ("no_shortfall", 99, None)
    assert f(seen={}, skip={b: 9e9}, look_block=99)[0] == "skip_unrecorded"
    assert f()[0] == "not_recorded_yet"
    # 清算の後の姿しか残っていないとき（ログを読むのが遅れた）は、その判定を理由にしない
    assert f(seen={b: ["dust", 100, 0.2]}, look_block=100)[0] == "log_late" and f(look_block=100)[0] == "log_late"
    st = {"look_block": 99}
    for i in range(30):
        u.note_lost(st, _lost(A(i), tx=hex(i)), True)
    u.note_lost(st, _lost(b), False)              # 知らなかった借り手は数だけ
    assert st["lost_reasons"] == {"no_shortfall": 30, "unknown_borrower": 1}
    assert len(st["lost_examples"]) == 10 and st["lost_examples"][-1]["tx"] == hex(29)
    st = {"look_block": 99, "seen": {A(i): ["sim_fail:%d" % i, 90, None] for i in range(200)}}
    for i in range(200):
        u.note_lost(st, _lost(A(i)), True)
    assert len(st["lost_reasons"]) <= u.LOST_KEYS_MAX + 1 and sum(st["lost_reasons"].values()) == 200
    # 覚える判定は不足のある借り手だけ・上限つき。順番が回らなかった人は waiting、前の判定があれば残す
    st = {"seen": {A(1): ["dust", 5, 0.1], A(2): ["dust", 5, 0.1]}, "skip": {A(3): 9e9}}
    u.note_look(st, {A(1), A(3), A(4), A(5)}, [(A(5), 1)], 50, True, "waiting")
    assert st["seen"] == {A(1): ["dust", 5, 0.1], A(4): ["waiting", 50, None]} and st["look_block"] == 50
    u.note_look(st, {A(i) for i in range(5000)}, [], 60, False, "waiting")
    assert len(st["seen"]) == u.SEEN_MAX and st["look_block"] == 50
    assert len(json.dumps(st["seen"])) < 60_000
    # 記録が壊れても例外は外に出ない
    st = {"seen": 3}
    u.note_verdict(st, b, "dust", 1)
    u.note_look(st, {b}, [], 1, True, "waiting")
    u.note_lost(st, {}, True)
    assert "note_error" in st


@pytest.mark.parametrize("sim,profit,want", [("swapshort", 0, "sim_fail:SwapShort"), ("profit", 10_000, "sim_negative")])
def test_step_records_why_the_race_was_lost(monkeypatch, sim, profit, want):
    ch = FakeChain(sim=sim)
    ch.profit = profit
    monkeypatch.setattr(u, "rpc", ch.rpc)
    st = _state_with_route(ch)
    u.step(st)
    n = len(ch.methods)
    ch.head += 50
    r = u.step(st)                       # 飛ばし中の回
    assert r["lost_reasons"] == {} and r["skipped_accounts"] == 1
    plain = len(ch.methods) - n
    ch.head += 50
    ch.logs_extra = [{"address": ch.m_debt, "blockNumber": hex(ch.head - 5), "transactionHash": "0x78", "topics": [u.T_LIQ],
                      "data": "0x" + encode(["address", "address", "uint256", "address", "uint256"], [A(0x51), ch.borrower, 9, ch.m_coll, 1]).hex()}]
    n = len(ch.methods)
    r = u.step(json.loads(json.dumps(st)))        # 状態は JSON で保存されて戻る
    assert len(ch.methods) - n == plain           # 記録のために読む回数は増えない
    assert r["race"]["lost_race"] == 1 and r["lost_reasons"] == {want: 1} and r["note_error"] is None
    (e,) = r["lost_examples"]
    assert e["tx"] == "0x78" and e["repay"] == 9 and e["m_debt"] == ch.m_debt and e["borrower"] == ch.borrower
    assert e["judged_block"] == 1000 and e["look_block"] == 1050 and e["skipping"] is True and e["our_repay_usd"] == pytest.approx(44.955)


def test_step_records_healthy_dust_and_cash_short(monkeypatch):
    def lost(prep):
        ch = FakeChain()
        prep(ch)
        monkeypatch.setattr(u, "rpc", ch.rpc)
        st = _state_with_route(ch)
        u.step(st)
        ch.head += 50
        ch.logs_extra = [{"address": ch.m_debt, "blockNumber": hex(ch.head - 5), "transactionHash": "0x78", "topics": [u.T_LIQ],
                          "data": "0x" + encode(["address", "address", "uint256", "address", "uint256"], [A(0x51), ch.borrower, 9, ch.m_coll, 1]).hex()}]
        r = u.step(st)
        assert r["note_error"] is None
        return r["lost_reasons"]
    assert lost(lambda ch: setattr(ch, "liquidatable", False)) == {"no_shortfall": 1}
    pos = lambda bal, cash: [{"m": A(0xD1), "bal": 0, "borrow": 90 * 10 ** 6, "rate": 10 ** 18, "price": 10 ** 30, "cash": 10 ** 12},  # noqa: E731
                             {"m": A(0xC1), "bal": bal, "borrow": 0, "rate": 10 ** 18, "price": 10 ** 18, "cash": cash}]
    monkeypatch.setattr(u, "positions_of", lambda state, b: pos(10 ** 16, 10 ** 24))
    assert lost(lambda ch: None) == {"dust": 1}
    monkeypatch.setattr(u, "positions_of", lambda state, b: pos(10 ** 20, 10 ** 16))
    assert lost(lambda ch: None) == {"cash_short": 1}


def test_seen_debt_is_counted_a_little_at_a_time(monkeypatch):
    """見えている借金：まとめ読み 1 回ぶんずつ。読んでいない人が先、一巡したら最初から。失敗しても回は止まらない。"""
    ms = ["0x" + f"{i:040x}" for i in range(1, 15)]
    bs = ["0x" + f"{i:040x}" for i in range(1000, 1025)]
    n, asked = u.MC_CHUNK // len(ms) - 1, []

    def mc(calls):
        asked.append(calls)
        return [(True, (10 ** 18).to_bytes(32, "big"))] * len(ms) + [(True, (5 * 10 ** 18).to_bytes(32, "big"))] * (len(calls) - len(ms))
    monkeypatch.setattr(u, "multicall", mc)
    st = {"markets": {m: m for m in ms}, "oracle": ms[0], "borrowers": {b: 0 for b in bs}, "debt": {"0xgone": 9.0}}
    now, res = 1000.0, {}
    while len(st["debt"]) < len(bs) or "0xgone" in st["debt"]:
        u.note_debts(st, res, now)
        now += u.DEBT_EVERY_SEC
    assert len(asked) == -(-len(bs) // n) and all(len(c) <= u.MC_CHUNK for c in asked)
    assert res["debts_known"] == 25 and res["debt_total_usd"] == 25 * 14 * 5
    assert asked[0][len(ms)][1][:4] == u.sel("borrowBalanceStored(address)")
    u.note_debts(st, res, now - u.DEBT_EVERY_SEC + 1)          # 間隔が来るまでは読まない
    assert len(asked) == -(-len(bs) // n)
    u.note_debts(st, res, now)                                  # 一巡した後は最初から
    assert len(asked) == -(-len(bs) // n) + 1 and st["debt_at"] == n
    monkeypatch.setattr(u, "multicall", lambda c: 1 / 0)
    u.note_debts(st, res, now + u.DEBT_EVERY_SEC)
    assert res["debt_error"] and res["debt_total_usd"] == 25 * 14 * 5


def test_accounts_first(monkeypatch):
    """12-23（速さ）：2 回目からは口座を先に見る。ログは SCAN_SEC に 1 回、試すべき人が居る間は RACE_SEC に 1 回。"""
    monkeypatch.setattr(u, "SCAN_SEC", 5)
    monkeypatch.setattr(u, "RACE_SEC", 60)
    for name, short in (("calm", []), ("busy", ["x"])):
        order, st = [], {"fwd": 1, "scan_t": 0}
        clock = [10_000.0]
        monkeypatch.setattr(u.time, "time", lambda: clock[0])
        monkeypatch.setattr(u, "rpc", lambda m, p, *a: hex(100))
        monkeypatch.setattr(u, "scan", lambda *a: order.append("logs") or [])
        if hasattr(u, "shortfalls"):
            st.update({"markets": {}, "cf": 1, "inc": 1})
            monkeypatch.setattr(u, "load_markets", lambda *a: None)
            monkeypatch.setattr(u, "shortfalls", lambda *a: order.append("accounts") or [(b, 1) for b in short])
            monkeypatch.setattr(u, "eth_price", lambda s: 0.0)
        else:
            st.update({"reserves": [], "unit": 1})
            monkeypatch.setattr(u, "load_market", lambda *a: None)
            monkeypatch.setattr(u, "unhealthy", lambda *a: order.append("accounts") or [(b, 1, 1) for b in short])
            monkeypatch.setattr(u, "read_prices", lambda s: {})
            monkeypatch.setattr(u, "fix_unit", lambda *a: None)
            monkeypatch.setattr(u, "base_and_native", lambda *a: (0.0, 0.0))
        monkeypatch.setattr(u, "positions_of", lambda *a: [])
        monkeypatch.setattr(u, "pick_pair", lambda *a, **k: None)
        n = []
        for dt in (0, 1, 5, 60):
            clock[0] += dt
            st["skip"] = {}
            order.clear()
            r = {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "fail_kind": {}}
            u._step(st, r)
            assert order[0] == "accounts"
            n.append(order.count("logs"))
        assert n == ([1, 0, 1, 1] if name == "calm" else [1, 0, 0, 1]), (name, n)


def test_only_risky_borrowers_are_read_every_time(monkeypatch):
    """毎回読むのは、余裕が借金の 1 割より小さい人と、まだ分からない人だけ。試さない人（skip）は「不足あり」のまま残す。"""
    asked = []
    room = {"0xa": 5, "0xb": 500, "0xc": -40, "0xd": 7}

    def mc(calls):
        bs = [k for c in calls for k in room if u.addr_word(k.replace("0x", "0x" + "0" * 39)) in c[1]]
        asked.append(sorted(k[-1] for k in bs))
        return [(True, encode(["uint256"] * 3, [0, max(room[k], 0) * 10 ** 18, max(-room[k], 0) * 10 ** 18])) for k in bs]
    monkeypatch.setattr(u, "multicall", mc)
    monkeypatch.setattr(u, "MC_CHUNK", 1)
    ad = {k: k.replace("0x", "0x" + "0" * 39) for k in room}
    st = {"borrowers": {v: 0 for v in ad.values()}, "debt": {ad["0xa"]: 100, ad["0xb"]: 100, ad["0xc"]: 9}, "skip": {ad["0xc"]: u.time.time() + 999}}
    assert u.shortfalls(st) == [(ad["0xc"], 40 * 10 ** 18)] and asked[-1] == ["a", "b", "c", "d"]      # 初めては全員
    got = [u.shortfalls(st) for _ in range(2)]
    assert [x[:2] for x in asked[-2:]] == [["a", "b"], ["a", "c"]] or sorted(asked[-2:]) == [["a", "b", "d"], ["a", "c", "d"]]
    assert all([b for b, _ in g] == [ad["0xc"]] for g in got)
    room["0xc"] = 3                                 # 不足が無くなった人は、順ぐりに読んだ回で外れる
    assert [u.shortfalls(st) for _ in range(2)][-1] == []


# ---------- 先回しの道（12-26） ----------
VIRT, DEBT, WHO = A(0xde8d), A(0xdeb7), A(0x1a7c)


def _w(*xs):
    return b"".join(int(x).to_bytes(32, "big") for x in xs)


def _ready_state(now=1000):
    virtual = A(0x7171)
    st = {"markets": {VIRT: virtual, DEBT: u.USDC.lower()}, "inc": 107 * 10 ** 16, "cf": 5 * 10 ** 17,
          "routes": {(virtual + "|" + u.USDC).lower(): {"t": now, "r": [[["0x" + "52" * 20, 0, u.USDC]]]}}}
    u.note_ready(st, WHO, [{"m": VIRT, "bal": 408407 * 10 ** 18, "borrow": 0, "rate": 10 ** 18, "price": 332723650000000000},
                           {"m": DEBT, "bal": 0, "borrow": 85823234078, "rate": 10 ** 18, "price": 999741700000000000000000000000}], now)
    return st


def _fake(cash, profit, seen):
    def send(m, p, timeout=6):
        if p[0]["to"] == u.MULTICALL3:
            return "0x" + u.encode(["(bool,bytes)[]"], [[(True, _w(cash))]]).hex()
        seen.append(p)
        if not profit:
            raise u.RpcError({"message": "execution reverted"})
        return "0x" + _w(profit).hex()
    return send


def test_virtual_deposit_is_taken_with_the_prepared_borrower(monkeypatch):
    """12-24 23:40 の取り逃し：現金 0 → 10,576 VIRTUAL。用意した借り手・道・額で、今の現金いっぱいまで返す依頼を 1 本だけ出す。"""
    st, seen = _ready_state(), []
    assert list(st["ready"]) == [WHO]
    monkeypatch.setattr(u, "rpc_now", _fake(154449314, 1, seen))
    assert u.big_find(st, 1000) is None and not seen                # 現金が無い間は試算しない
    monkeypatch.setattr(u, "rpc_now", _fake(10576 * 10 ** 18, 175_000_000, seen))
    res = {}
    assert u.big_take(st, res, 1000, u.big_find(st, 1000)) and len(res["intents"]) == 1
    data = bytes.fromhex(res["intents"][0]["data"][2:])
    src, m_debt, m_coll, who, repay, route, floor = u.decode(["uint8", "address", "address", "address", "uint256", u.HOP, "uint256"], data[4:])
    assert (m_debt, m_coll, who) == (DEBT, VIRT, WHO) and 3270e6 < repay < 3290e6 and floor == 157_500_000
    assert all(len(p) == 3 and p[1] == u.EYE_TAG for p in seen)      # 本番と同じ中身を最新（確定前）の状態で


def test_unsellable_debts_are_left_out():
    st = {"markets": {VIRT: A(2), DEBT: A(3)}, "inc": 107 * 10 ** 16, "cf": 5 * 10 ** 17}
    p = lambda m, bal, bor: {"m": m, "bal": bal, "borrow": bor, "rate": 10 ** 18, "price": 10 ** 18}  # noqa: E731
    u.note_ready(st, WHO, [p(VIRT, 10 ** 21, 0), p(DEBT, 0, 10 ** 21)], 1)                 # 借入が CASH に無い
    assert not st["ready"]


def test_watch_does_not_wait_for_the_slow_part(monkeypatch):
    now, seen, go = time.time(), [], {"cash": 0}

    def slow(state):
        state["half"], go["cash"] = 1, 10576 * 10 ** 18
        time.sleep(4)
        return {"opportunities": 0}
    monkeypatch.setattr(u, "_step_run", slow)
    monkeypatch.setattr(u, "rpc_now", lambda m, p, timeout=6: _fake(go["cash"], 175_000_000, seen)(m, p))
    st = _ready_state(now)
    res = u.step(st)
    assert time.time() - now < 3.0 and len(res["intents"]) == 1 and "half" not in st
    assert res["lat_ms"]["hit"]["n"] >= 1
    json.dumps(st), json.dumps(res)


def test_fill_ready_reads_a_few_of_the_largest_each_time(monkeypatch):
    seen = []
    monkeypatch.setattr(u, "positions_of", lambda st, b: seen.append(b) or [])
    st, short = {}, [(A(i), i) for i in range(1, 8)]
    u.fill_ready(st, short, 1000, time.time() + 9)
    u.fill_ready(st, short, 1001, time.time() + 9)
    u.fill_ready(st, short, 1002, time.time() + 9)
    u.fill_ready(st, short, 1003, time.time() + 9)
    assert seen == [A(i) for i in (7, 6, 5, 4, 3, 2, 1)]


def test_slow_first_read_is_backed_up(monkeypatch):
    """1 本目の答えが遅いときだけ、もう 1 本聞いて先の答えを使う。両方だめなら例外。"""
    import threading
    import time as _t
    calls, free = [], threading.Event()

    def slow_first(m, p, timeout=6):
        calls.append(p[0]["gas"])
        if len(calls) == 1:
            free.wait(5)
            return "0xaa"
        return "0xbb"
    monkeypatch.setattr(u, "rpc_now", slow_first)
    t = _t.time()
    assert u.read_first({"gas": "0x10"}) == "0xbb" and _t.time() - t < 4 and calls == ["0x10", "0xf"]
    free.set()
    calls.append("x")
    monkeypatch.setattr(u, "rpc_now", lambda m, p, timeout=6: calls.append(1) or "0xcc")
    n = len(calls)
    assert u.read_first({"gas": "0x10"}) == "0xcc" and len(calls) == n + 1

    def broken(m, p, timeout=6):
        raise u.RpcError({"message": "x"})
    monkeypatch.setattr(u, "rpc_now", broken)
    with pytest.raises(u.RpcError):
        u.read_first({"gas": "0x10"})


def test_newly_broken_borrowers_go_first_and_together(monkeypatch):
    """値下がりで新しく割れた人だけを読み、その場で依頼にする。前から割れている人は対象にしない。"""
    base = _ready_state()
    st = {k: base[k] for k in ("markets", "inc", "cf", "routes")}
    read, seen = [], []
    pos = [{"m": VIRT, "bal": 408407 * 10 ** 18, "borrow": 0, "rate": 10 ** 18, "price": 332723650000000000},
           {"m": DEBT, "bal": 0, "borrow": 85823234078, "rate": 10 ** 18, "price": 999741700000000000000000000000}]
    monkeypatch.setattr(u, "positions_of", lambda s, b: read.append(b) or pos)
    monkeypatch.setattr(u, "rpc_now", _fake(10 ** 24, 175_000_000, seen))
    assert not u.fresh_first(st, {}, [(A(1), 5)], 1000) and not read          # 最初の回
    assert not u.fresh_first(st, {}, [(A(1), 5)], 1001) and not read
    res = {}
    assert u.fresh_first(st, res, [(WHO, 9), (A(1), 5)], 1002) and read == [WHO] and len(res["intents"]) == 1
    assert not u.fresh_first(st, {}, [(WHO, 9), (A(1), 5)], 1003) and read == [WHO]
    u.fresh_first(st, {}, [(A(1), 5)], 1004)                                  # 健全に戻り、また割れたら、もう一度新しい人
    assert u.fresh_first(st, {}, [(WHO, 9), (A(1), 5)], 1005) and read == [WHO, WHO]


def test_other_borrowers_are_tried_after_one_is_dead(monkeypatch):
    st, seen = _ready_state(), []
    for i in range(1, 5):
        st["ready"][A(i)] = dict(st["ready"][WHO], cap=st["ready"][WHO]["cap"] - i)
    monkeypatch.setattr(u, "rpc_now", _fake(10 ** 24, 0, seen))
    who = lambda: {u.decode(["uint8", "address", "address", "address"], bytes.fromhex(p[0]["data"][10:]))[3] for p in seen}  # noqa: E731
    u.big_find(st, 1000)
    first = who()
    u.big_find(st, 1001)
    u.big_find(st, 1002)
    assert len(first) == 5 and who() == {WHO, A(1), A(2), A(3), A(4)}          # 1 回目から 5 人とも試す（前は 2 人）
    for i in range(20):
        u.big_find(st, 1003 + i / 10)
    n = len(seen)
    u.big_find(st, 1006)
    assert len(seen) == n                                                      # 全員の全部の形がだめなら休む


def test_borrower_left_out_of_the_slots_is_not_rested(monkeypatch):
    """12-26（外のレビューの指摘。再現）：別の市場の人が 12 本の枠から漏れたとき、1 度も試さずに 30 秒休ませていた。"""
    st, seen = _ready_state(), []
    key, m0 = next(iter(st["routes"])), next(iter(st["ready"][WHO]["colls"]))
    st["routes"][key]["r"] = [[[A(0x100 + i), 0, A(0x99)]] for i in range(8)]
    for i in range(1, 9):
        st["ready"][A(i)] = dict(st["ready"][WHO], cap=st["ready"][WHO]["cap"] - i)
    monkeypatch.setattr(u, "rpc_now", _fake(10 ** 24, 0, seen))
    who = lambda: {u.decode(["uint8", "address", "address", "address"], bytes.fromhex(p[0]["data"][10:]))[3] for p in seen}  # noqa: E731
    u.big_find(st, 1000)
    assert len(seen) == u.BIG_TRY and len(who()) == 5
    rested = {x.split("|")[0] for x in st["big_dead"][m0][2]}
    assert rested == who() and len(st["big_dead"][m0][2]) == u.BIG_TRY         # 休むのは、本当に試した形だけ
    for i in range(12):
        u.big_find(st, 1000.1 + i / 10)
    assert who() == {WHO} | {A(i) for i in range(1, 9)}                        # 続けて全員を試す
    assert len({p[0]["data"] for p in seen}) == len(seen)                      # 同じ形は 2 度試さない


def test_slots_are_shared_only_when_there_are_many_borrowers():
    ten = lambda c: [c + str(i) for i in range(10)]  # noqa: E731
    count = lambda *ls: [sum(1 for y in u.spread(list(ls), 12) if y[0] == c) for c in "abcdef"[:len(ls)]]  # noqa: E731
    assert count(ten("a")) == [10] and count(ten("a"), ten("b")) == [10, 2]    # 2 人までは前と同じ配分
    assert count(*[ten(c) for c in "abcdef"]) == [6, 2, 2, 1, 1, 0]
    assert u.spread([], 12) == []


def test_same_market_repay_counts_as_cash(monkeypatch):
    """借りと担保が同じ市場：返済したお金が市場の現金になるので、現金の 1 ÷（上乗せ）倍まで取れる。別の市場では今までどおり。"""
    st = {"markets": {DEBT: u.USDC.lower(), VIRT: A(2)}, "inc": 110 * 10 ** 16, "cf": 5 * 10 ** 17, "routes": {}}
    px = 10 ** 30
    u.note_ready(st, WHO, [{"m": DEBT, "bal": 5000 * 10 ** 6, "borrow": 4000 * 10 ** 6, "rate": 10 ** 18, "price": px}], 1000)
    e = st["ready"][WHO]
    assert st["routes"][(u.USDC + "|" + u.USDC).lower()]["r"] == [[]]
    assert abs(u.ready_repay(st, e, DEBT, 100 * 10 ** 6) - 1000 * 10 ** 6) < 10 ** 6          # 現金 100 → 返済 1,000
    assert u.ready_repay(st, e, DEBT, 10 ** 12) == 2000 * 10 ** 6 * 9995 // 10000             # 返せる上限まで
    seen = []
    monkeypatch.setattr(u, "rpc_now", _fake(100 * 10 ** 6, 60 * 10 ** 6, seen))
    log, best = u.big_find(st, 1000)
    assert best and best[0] > 50 and seen
    p = [{"m": DEBT, "bal": 5000 * 10 ** 6, "borrow": 4000 * 10 ** 6, "rate": 10 ** 18, "price": px, "cash": 100 * 10 ** 6}]
    same = u.pick_pair(p, 5 * 10 ** 17, 110 * 10 ** 16)
    other = u.pick_pair([dict(p[0], borrow=0, m=VIRT), dict(p[0], bal=0)], 5 * 10 ** 17, 110 * 10 ** 16)
    assert 900 < same["repay_usd"] < 1000 and 80 < other["repay_usd"] < 91


def test_soon_broken_borrower_is_prepared_and_waits_for_the_time(monkeypatch):
    """価格の待ちが切れる時刻に割れる人：時刻つきで用意し、その時刻までは試さず、時刻の前後は取り消しでも休まない。"""
    st = _ready_state()
    ps = [{"m": VIRT, "bal": 408407 * 10 ** 18, "borrow": 0, "rate": 10 ** 18, "price": 332723650000000000},
          {"m": DEBT, "bal": 0, "borrow": 85823234078, "rate": 10 ** 18, "price": 999741700000000000000000000000}]
    st.update(ready={}, borrowers={WHO: 1, A(5): 1}, room={WHO: 10.0, A(5): 10.0}, debt={WHO: 85000.0, A(5): 85000.0})
    monkeypatch.setattr(u, "positions_of", lambda s, b: ps)
    monkeypatch.setattr(u.time, "time", lambda: 2000.4)
    asked = []

    def send(m, p, timeout=6):
        at = int(p[3]["time"], 16)
        asked.append(at)
        calls = u.decode(["bool", "(address,bytes)[]"], bytes.fromhex(p[0]["data"][10:]))[1]
        out = []
        for to, d in calls:
            hit = WHO[2:].lower() in d.hex() and at >= 2006
            out.append((True, u.encode(["uint256"] * 3, [0, 0 if hit else 10 ** 18, 10 ** 19 if hit else 0]) if d[:4] == u.S_LIQUIDITY else b""))
        return "0x" + u.encode(["(bool,bytes)[]"], [out]).hex()
    monkeypatch.setattr(u, "rpc_now", send)
    res = {}
    u.find_soon(st, res, [], 2000)
    assert res["soon"]["found"] == 1 and set(st["ready"]) == {WHO} and st["ready"][WHO]["opens"] == 2006 and "intents" not in res
    n = len(asked)
    u.find_soon(st, res, [], 2001)
    assert len(asked) == n + 1                                                 # もう用意した人は聞き直さない
    seen = []
    monkeypatch.setattr(u, "rpc_now", _fake(10 ** 24, 0, seen))
    assert u.big_find(st, 2004) is None and not seen                           # まだ割れない
    u.big_find(st, 2006)
    a = len(seen)
    u.big_find(st, 2006.1)
    assert a and len(seen) == 2 * a                                            # 取り消しでも続けて試す
    u.find_soon({**st, "borrowers": {}}, {}, [], 2040)
    assert WHO not in st["ready"]                                              # はずれた見込みは捨てる


def test_all_routes_are_tried_for_the_largest_borrower(monkeypatch):
    """深い順の上の道が売れないプールでも、通る道が後ろにあれば見つける（12-05 の cbXRP は 7 本目だけが通った）。"""
    st, seen = _ready_state(), []
    key = next(iter(st["routes"]))
    st["routes"][key]["r"] = [[["0x" + f"{i:040x}", 0, u.USDC]] for i in range(0x61, 0x69)]

    def send(m, p, timeout=6):
        if p[0]["to"] == u.MULTICALL3:
            return "0x" + u.encode(["(bool,bytes)[]"], [[(True, _w(10 ** 24))]]).hex()
        seen.append(1)
        if f"{0x67:040x}" not in p[0]["data"]:
            raise u.RpcError({"message": "execution reverted"})
        return "0x" + _w(22_610_000).hex()
    monkeypatch.setattr(u, "rpc_now", send)
    log, best = u.big_find(st, 1000)
    assert best and best[2][4][0][0].endswith("67") and len(seen) <= u.BIG_TRY


def test_soon_reports_why_it_could_not_read(monkeypatch):
    st = {"markets": {DEBT: u.USDC.lower()}, "borrowers": {A(i): 1 for i in range(1, 61)}, "room": {A(i): 1.0 for i in range(1, 61)}, "debt": {A(i): 100.0 for i in range(1, 61)}}
    n = []

    def heavy(m, p, timeout=6):
        n.append(m)
        raise u.RpcError({"code": -32003, "message": "out of gas"})
    monkeypatch.setattr(u, "rpc_now", heavy)
    res = {}
    u.find_soon(st, res, [], 1000)
    assert res["soon"]["read"] == 0 and "out of gas" in res["soon"]["err"][0] and n.count("eth_call") == 3      # 60 人は 25 人ずつ 3 組


def test_quick_best_does_not_wait_for_the_slow_answers():
    import threading
    import time
    ev = threading.Event()

    def ask(x):
        if x == "slow":
            ev.wait(5)
        return {"good": 100, "poor": 1, "slow": 200, "none": 0}[x]
    t = time.time()
    got = u.quick_best(ask, ["none", "good", "slow"], lambda g, x: g >= 50)
    assert got == [0, 100, None] and time.time() - t < 2             # 良い形が 1 つ：遅い答えを待たない
    threading.Timer(0.3, ev.set).start()
    assert u.quick_best(ask, ["poor", "slow"], lambda g, x: g >= 50) == [1, 200]      # 安い形だけなら全部待つ


def test_practice_input_is_only_a_measurement():
    st = _ready_state()
    pr = u.practice_input(st)
    if pr is not None:
        assert pr["chain"] == "base" and int(pr["cash"]["amount"]) > 0 and pr["cash"]["holder"] in next(iter(st["ready"].values()))["colls"]
    assert u.practice_input({"ready": {}, "markets": {}}) is None


def _plan_state():
    m = "0xf877acafa28c19b96727966690b2f44d35ad5976"      # 担保 mcbBTC・借り mWETH
    d, t1, t2 = "0x628ff693426583d9a7fb391e54366292f509d457", "0xcbb7c0000ab88b473b1f5afd9ef808440eed33bf", "0x4200000000000000000000000000000000000006"
    b = "0x" + "ab" * 20
    e = {"t": 10 ** 9, "m_debt": d, "cap": 10 ** 18, "price": 1500 * 10 ** 18, "colls": {m: [10 ** 7, 60000 * 10 ** 28]}}
    return m, b, {"inc": 107 * 10 ** 16, "cf": 5 * 10 ** 17, "markets": {m: t1, d: t2}, "ready": {b: e},
                  "routes": {t1 + "|" + t2: {"r": [[["0x" + "61" * 20, 0, t2]], [["0x" + "62" * 20, 0, t2]]]}}}


def test_plan_ahead_then_no_simulation_when_cash_arrives(monkeypatch):
    """12-26：現金が入る前に「入った場合」を試算しておき、入った瞬間は試算 0 回で依頼の形を返す。2 回目（送る係が断った後）はふつうの試算。"""
    m, b, st = _plan_state()
    monkeypatch.setattr(u, "PLAN", {})
    monkeypatch.setattr(u, "PLAN_USED", {})
    monkeypatch.setattr(u, "PLAN_N", {"t": 0.0, "fast": 0})
    seen = []

    def sim(data, over=None):
        seen.append(over)
        return (5 if b"\x62" * 20 in data else 3) * 10 ** 16
    monkeypatch.setattr(u, "live_now", sim)
    monkeypatch.setattr(u, "rpc_now", lambda me, p, t=6: hex(1_000_000) if me == "eth_estimateGas" else 1 / 0)
    now = 10 ** 9 + 5
    assert u.plan_some(st, now) == 2 and all(o and m in o for o in seen)      # 試算は必ず「現金がある」ことにした状態で
    assert u.plan_some(st, now + 1) == 0 and u.plan_some(st, now + 5) == 0      # 間隔をあける・新しい組は試し直さない
    pl = u.PLAN[(b, m)]
    assert pl["g"] == 5 * 10 ** 16 and pl["route"][0][0] == "0x" + "62" * 20      # いちばん良い道
    amt = pl["rep"] // 2
    tries = [(u.usd(amt, st["ready"][b]["price"]), m, b, amt, [("0x" + "61" * 20, 0, "0x" + "00" * 20)])]
    seen.clear()
    log, best = u.planned(st, tries, now + 10)
    assert log["gas"] == 1_250_000 and log["profit"] == int(best[1] / u.PLAN_HAIR)      # 送る係の署名の下書きに渡す見込み
    assert not seen and log["plan"] and best[2][4] == pl["route"] and best[2][3] == amt
    assert best[1] == int(pl["g"] * (amt / pl["rep"]) * u.PLAN_HAIR)      # 額に比例させ、さらに控えめに
    assert u.planned(st, tries, now + 11) is None                          # 同じ組を続けて出さない
    assert u.planned(st, tries, now + 11 + u.PLAN_RETRY) is not None
    assert u.planned(st, tries, now + u.PLAN_TTL + 1) is None              # 古い
    u.PLAN[(b, m)] = {**pl, "g": -1, "t": now + 200}
    assert u.planned(st, tries, now + 200) is None                         # 通らなかった組


def test_plan_intent_keeps_min_profit_and_retries_soon(monkeypatch):
    m, b, st = _plan_state()
    best = (10.0, 10 ** 16, (100.0, m, b, 10 ** 17, [("0x" + "61" * 20, 0, "0x4200000000000000000000000000000000000006")]), st["ready"][b]["m_debt"])
    for plan, back in ((True, u.BIG_AGAIN_SEC - 0.5), (False, 0)):
        s2, res = dict(st), {}
        assert u.big_take(s2, res, 1000.0, ({"plan": plan, "gas": 1_250_000, "profit": 9} if plan else {}, best))
        assert ("gas" in res["intents"][0]) == plan and res["intents"][0]["ptoken"].startswith("0x")
        assert s2["big_t"] == 1000.0 - back
        data = res["intents"][0]["data"]
        assert f"{int(10 ** 16 * u.BIG_KEEP):064x}" in data                # minProfit 付き（足りなければ取り消し）


def test_cash_over_touches_only_the_market_and_its_token():
    for m, (tok, key) in u.CASH_KEY.items():
        o = u.cash_over(m, 7)
        assert set(o) == {tok, m} and set(o[tok]["stateDiff"]) == {key} and len(o[m]["stateDiff"]) == 1
