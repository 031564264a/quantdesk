"""bots/fb_liq_euler_eth のテスト。前半はネットワークなし。後半は anvil に Euler（EVC・金庫）・集中流動性のプール・Aave・Fluid・ERC-4626 のまね
（contracts/test/Mocks.sol）と、共有の実行契約そのもの（live/shared/Executor.sol）を置き、単位が作る calldata を流す（anvil・solc が無ければ飛ばす）。"""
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
from eth_abi import encode

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
NAME = "fb_liq_euler_eth"
UNIT = ROOT / "bots" / NAME
E18 = 10 ** 18


def A(n):
    return "0x%040x" % n


@pytest.fixture
def u():
    spec = importlib.util.spec_from_file_location(NAME + "_unit", UNIT / "unit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def tool(name):
    for d in (Path("/opt/tools"), Path.home() / ".foundry" / "bin"):
        if (d / name).exists():
            return str(d / name)
    return shutil.which(name)


ANVIL, SOLC = tool("anvil"), tool("solc")
need_evm = pytest.mark.skipif(not (ANVIL and SOLC), reason="anvil/solc が無い")


# ---------- ネットワークなし ----------

def test_gate_and_manifest(u):
    from agents_ds.builder import check_code
    from live import ai_live
    src = (UNIT / "unit.py").read_text(encoding="utf-8")
    assert check_code(src) == ["使えない import: concurrent.futures"]        # 土台の fb_liq_euler_multi と同じ
    assert ai_live.PRIVATE[NAME] == "ethereum"                               # 先に取られてもガス代を払わない口だけに出す
    assert u.INTERVAL_SEC >= 30 and u.ENABLED is True and u.NAME == NAME and u.BASE_URL == "http://127.0.0.1:8545/paper/" and "8545/live" not in src
    man = (UNIT / "manifest.yaml").read_text(encoding="utf-8")
    for key in ("name: " + NAME, "type:", "earner_evidence:", "0x184bb6e1c473c96808fce4a5754de6b8ad46edad7151c062dc44cde61b808e0d", "guarantor: atomic_revert"):
        assert key in man
    for w in ("まねた相手", "期待値", "うまくいっている印", "だめな印", "待っている出来事", "一度きり"):
        assert w in src[:4500]
    cfg = ai_live.load_yaml_flat(UNIT / "live" / "live.yaml")
    assert cfg["guarantor"] == "atomic_revert" and cfg["entry"] == "run" and cfg["shared"] == "executor" and not (UNIT / "live" / "Contract.sol").exists()
    assert ai_live.selector_of((ROOT / "live" / "shared" / "Executor.sol").read_text(encoding="utf-8"), "run") == "0x" + u.S_RUN.hex()
    assert sorted(cfg["chains"]) == sorted(c for c, x in u.CHAINS.items() if x["send"])
    for c in cfg["chains"]:                     # 利益が残る通貨は、送る係が換金できるお金と認めるものだけ
        assert set(u.CHAINS[c]["cash"]) <= {k.lower() for k in ai_live.CASH[c]} and u.CHAINS[c]["native"] == ai_live.NATIVE_CG[c]


def test_config_and_seeds(u):
    assert set(u.CHAINS) == set(u.SEEDS) and len(u.CHAINS) == 1
    ok = lambda a: len(a) == 42 and a == a.lower()  # noqa: E731
    for c, x in u.CHAINS.items():
        assert ok(x["evc"]) and all(map(ok, (*x["cash"], *x["mids"], *x["facs"], *(a for _, a in x["lenders"]), *(a for v in x["venues"] for a in v[1:]))))
        assert all(ok(v) and us and all(map(ok, us)) for v, us in u.SEEDS[c].items())
    assert sum(len(us) for x in u.SEEDS.values() for us in x.values()) >= 40


def test_min_profit(u):
    assert u.min_profit_for(1000, 0.0001, 1e-6) == 500                 # 半分
    assert u.min_profit_for(1000, 0.0005, 1e-6) in (750, 751)          # ガス代の 1.5 倍
    assert u.min_profit_for(1000, 1, 1e-6) == 1000                     # 見込みは超えない


def test_revert_reason_is_kept(u, monkeypatch):
    """割れた人の試算が取り消された時、何番目の手順の何という理由かが行に残る（12-25 paper-judge）。"""
    boom = bytes.fromhex("08c379a0") + encode(["string"], ["no cash"])
    data = u.E_STEP + encode(["uint256", "bytes"], [0, u.E_STEP + encode(["uint256", "bytes"], [2, boom])])
    err = u.RpcError({"message": "execution reverted", "data": "0x" + data.hex()})
    assert u.revert_name(err) == "0.2:no cash"
    assert u.revert_name(u.RpcError({"message": "reverted", "data": "0x12345678"})) == ":0x12345678"
    assert u.revert_name(u.RpcError({"message": "execution reverted"})) == ":no_data"
    monkeypatch.setattr(u, "rpc", lambda *a, **k: (_ for _ in ()).throw(err))
    monkeypatch.setattr(u, "run_data", lambda *a, **k: b"")
    q = {"user": A(1), "vault": A(9), "hf": 0.98, "usd": 100.0, "coll": A(2), "casset": A(3), "debt": A(4), "repay": 64, "yield": 70}
    monkeypatch.setattr(u, "quotes", lambda *a: ([q], None))
    monkeypatch.setattr(u, "forms", lambda *a: [{"how": "loan", "route": [], "lender": None, "out": []}])
    res = {"candidates": [], "opportunities": 0, "fail_kind": {}, "errors": 0}
    assert u.evaluate("ethereum", {}, res, {"user": A(1), "vault": A(9), "hf": 0.98, "usd": 100.0}, 0, {}) is False
    row = res["candidates"][0]
    assert row["result"] == "sim_revert_protocol" and row["tried"] == [{"coll": A(3), "debt": A(4), "repay": 64, "reverts": {"loan 0.2:no cash": len(u.SIZES)}}]
    assert json.dumps(res)


def test_unsellable_collateral_is_not_an_opportunity(u, monkeypatch):
    """12-25 paper-judge：売ると赤字の担保（pmUSD）だけの人は、機会に数えず理由だけを残す。ほかの担保も持つ人は、その担保で試す。"""
    pm, other = next(iter(u.BAD_COLLATERAL)), A(33)
    vaults = {A(9): (A(4),), A(2): (pm,), A(3): (other,)}
    w = lambda *x: b"".join(n.to_bytes(32, "big") for n in x)      # noqa: E731
    held = [A(2)]

    def multi(chain, calls):
        return [encode(["address[]"], [held]) if d[:4] == u.S_COLLS else w(1000, 1000) for _, d in calls]
    monkeypatch.setattr(u, "multi", multi)
    monkeypatch.setattr(u, "vault_info", lambda *x: None)
    p = {"user": A(1), "vault": A(9), "hf": 0.97, "usd": 362.0}
    res = {"candidates": [], "opportunities": 0, "fail_kind": {}, "errors": 0}
    assert u.evaluate("ethereum", {"vaults": vaults}, res, p, 0, {}) is False
    assert res["opportunities"] == 0 and res["fail_kind"] == {"collateral_unsellable": 1}
    held.append(A(3))
    qs, why = u.quotes("ethereum", {"vaults": vaults}, p, 0)
    assert why is None and [q["casset"] for q in qs] == [other]


def test_executor_comes_from_runner(u):
    assert u.executor("ethereum") is None
    u.RUNNER_CTX = {"executors": {"ethereum": "0x" + "AB" * 20}}
    assert u.executor("ethereum") == "0x" + "ab" * 20 and u.executor("bsc") is None


def test_step_survives_a_dead_relay(u, monkeypatch):
    monkeypatch.setattr(u, "rpc", lambda *a, **k: (_ for _ in ()).throw(requests.ConnectionError("refused")))
    monkeypatch.setattr(u, "prices", lambda *a: {})
    st = {}
    r = u.step(st)
    assert r["errors"] == 1 and r["positive"] == 0 and r["fail_kind"]["rpc_denied"] == 1 and json.dumps(r) and json.dumps(st)


def test_race_counts(u):
    st, res = {"acc": {A(1): A(9), A(2): A(9)}, "episodes": {A(1): {"t": 0, "block": 10}}}, {"fail_kind": {}, "errors": 0}
    for who in (A(1), A(2), A(3)):
        u.judge("ethereum", st, res, {"blockNumber": hex(12), "transactionHash": "0x1", "address": A(9)}, A(5), who, 1)
    assert st["race"] == {"won_race": 1, "lost_race": 1, "unknown": 1} and res["fail_kind"] == {"race_lost": 1}


# ---------- anvil ----------

def solc_json(path):
    out = subprocess.run([SOLC, "--optimize", "--optimize-runs", "200", "--combined-json", "bin,bin-runtime", str(path)], capture_output=True, text=True, check=True).stdout
    return {k.split(":")[-1]: v for k, v in json.loads(out)["contracts"].items()}


def _rpc(url, m, p):
    j = requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": m, "params": p}, timeout=15).json()
    if "error" in j:
        raise RuntimeError(j["error"])
    return j["result"]


def _receipt(url, h):
    for _ in range(200):
        r = _rpc(url, "eth_getTransactionReceipt", [h])
        if r:
            return r
        time.sleep(0.05)
    raise TimeoutError


@pytest.fixture(scope="module")
def chain():
    if not (ANVIL and SOLC):
        pytest.skip("anvil/solc が無い")
    arts = solc_json(UNIT / "contracts" / "test" / "Mocks.sol")
    arts["SharedExecutor"] = solc_json(ROOT / "live" / "shared" / "Executor.sol")["SharedExecutor"]
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    p = subprocess.Popen([ANVIL, "--port", str(port), "--silent"])
    url = f"http://127.0.0.1:{port}"
    for _ in range(80):
        try:
            _rpc(url, "eth_chainId", [])
            break
        except Exception:  # noqa: BLE001
            time.sleep(0.1)
    yield url, arts
    p.terminate()


class Env:
    def __init__(self, u, url, arts):
        self.u, self.url, self.arts = u, url, arts
        self.me = _rpc(url, "eth_accounts", [])[0]

    def tx(self, d):
        r = _receipt(self.url, _rpc(self.url, "eth_sendTransaction", [{"from": self.me, "gas": hex(9_000_000), **d}]))
        assert r["status"] == "0x1"
        return r

    def d(self, name, types=(), args=()):
        return self.tx({"data": "0x" + self.arts[name]["bin"] + encode(list(types), list(args)).hex()})["contractAddress"].lower()

    def t(self, to, sig, args=()):
        return self.tx({"to": to, "data": "0x" + self.u.call(sig, [x for x in sig[sig.index("(") + 1:-1].split(",") if x], args).hex()})

    def bal(self, tok, who):
        return int(_rpc(self.url, "eth_call", [{"to": tok, "data": "0x" + self.u.call("balanceOf(address)", ["address"], [who]).hex()}, "latest"]), 16)


USD18 = E18          # 18 桁のドルの px（値打ち ＝ 量）
USD6 = 10 ** 30      # 6 桁のドルの px


@pytest.fixture
def env(u, chain, monkeypatch):
    url, arts = chain
    e = Env(u, url, arts)
    e.cash, e.other, e.evc = e.d("Token", ["uint8"], [6]), e.d("Token", ["uint8"], [18]), e.d("MockEVC")
    e.fac, e.mc, e.aave = e.d("MockV3Factory"), e.d("MockMulticall"), e.d("MockAave")
    e.t(e.cash, "mint(address,uint256)", [e.aave, 10 ** 13])
    cfg = {"evc": e.evc, "native": "ethereum", "send": True, "cash": {e.cash: (6, "usd")}, "mids": (e.cash,), "lenders": [("aave", e.aave)], "facs": {e.fac: ("uint24", (500,))}, "venues": []}
    monkeypatch.setattr(u, "CHAINS", {"t": cfg})
    monkeypatch.setattr(u, "SEEDS", {"t": {}})
    monkeypatch.setattr(u, "MULTICALL3", e.mc)
    monkeypatch.setattr(u, "rpc", lambda c, m, p, timeout=0: _anvil(u, url, m, p))
    monkeypatch.setattr(u, "prices", lambda *a: {"ethereum": 1500.0})
    e.cfg = cfg
    return e


def _anvil(u, url, m, p):
    j = requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": m, "params": p}, timeout=30).json()
    if "error" in j:
        raise u.RpcError(j["error"])
    return j["result"]


def market(e, debt, coll, debt_px, coll_px, debt_amt, coll_amt, cash=None):
    """借入の金庫・担保の金庫・割れた借り手を 1 組作る。"""
    n = e.n = getattr(e, "n", 0) + 1
    dv = e.d("MockEVault", ["address", "address", "uint256", "uint256"], [debt, e.evc, debt_px, 500])
    cv = e.d("MockEVault", ["address", "address", "uint256", "uint256"], [coll, e.evc, coll_px, 500])
    who = A(0xB000 + n)
    e.t(dv, "setLtv(address,uint256)", [cv, 9000])
    e.t(e.evc, "setAccount(address,address,address[])", [who, dv, [cv]])
    e.t(dv, "setDebt(address,uint256)", [who, debt_amt])
    e.t(cv, "setShares(address,uint256)", [who, coll_amt])
    e.t(coll, "mint(address,uint256)", [cv, coll_amt if cash is None else cash])
    e.u.SEEDS["t"][dv] = (who,)
    return dv, cv, who


def pool(e, a, b, rate, amt_a, amt_b, fee=5):
    p = e.d("MockV3", ["address", "address", "uint256", "uint256"], [a, b, rate, fee])
    e.t(a, "mint(address,uint256)", [p, amt_a])
    e.t(b, "mint(address,uint256)", [p, amt_b])
    e.t(e.fac, "set(address,address,uint24,address)", [a, b, 500, p])
    return p


def deliver(e, res, tokens):
    """依頼の calldata を、本物に置いた共有の契約へ流す → owner の現金の増え方。契約には何も残らない。"""
    data = res["intents"][-1]["data"]
    before = e.bal(e.cash, e.me)
    r = _receipt(e.url, _rpc(e.url, "eth_sendTransaction", [{"from": e.me, "to": e.ex, "gas": hex(6_000_000), "data": data}]))
    assert r["status"] == "0x1"
    assert all(e.bal(t, e.ex) == 0 for t in tokens)
    return e.bal(e.cash, e.me) - before


def with_executor(e):
    e.ex = e.d("SharedExecutor", ["address"], [e.me])
    e.u.RUNNER_CTX = {"executors": {"t": e.ex}}


@need_evm
def test_embedded_runtime_is_the_shared_executor(u, chain):
    now, got = chain[1]["SharedExecutor"]["bin-runtime"], u.RUNTIME[2:]
    own = u.DRY_OWNER[2:].rjust(64, "0")
    assert len(now) == len(got) > 4000 and got.count(own) >= 1 and got.replace(own, "0" * 64)[:-106] == now[:-106]


@need_evm
def test_pool_form_without_lender(env):
    """担保 18 桁のドル、借金 6 桁の現金。貸し手なしでも、プールから先に受け取る形で取れる。試算の利益 ＝ 本当に増える額。"""
    e, u = env, env.u
    with_executor(e)
    e.cfg["lenders"] = []
    pool(e, e.other, e.cash, 10 ** 6, 10 ** 24, 10 ** 12)                # 18 桁 1 個 ＝ 6 桁 1 個
    dv, cv, who = market(e, e.cash, e.other, USD6, USD18, 1000 * 10 ** 6, 1050 * E18)      # 1050×0.9 ＝ 945 < 1000
    st = {}
    res = u.step(st)
    row = res["candidates"][0]
    assert res["positive"] == 1 and row["result"] == "sim_ok" and row["how"] == "pool" and row["user"] == who
    assert 40 < row["profit"] / 1e6 < 50 and "gas_guess" not in row              # 5% の割引 − 売り買いの 0.05%
    assert deliver(e, res, [e.cash, e.other, cv]) == row["profit"]
    assert u.step(st)["opportunities"] == 0                                       # 返済したので、もう割れていない


@need_evm
def test_loan_and_fluid(env):
    """売り場が Fluid だけの担保：Aave から借りて返す（手数料 0.05% を払う）。"""
    e, u = env, env.u
    with_executor(e)
    f = e.d("MockFluid", ["address", "address"], [e.other, e.cash])
    e.t(e.cash, "mint(address,uint256)", [f, 10 ** 12])
    e.cfg["venues"] = [("fluid", f, e.other, e.cash)]
    _, cv, _ = market(e, e.cash, e.other, USD6, USD18, 1000 * 10 ** 6, 1050 * E18)
    res = u.step({})
    row = res["candidates"][0]
    assert row["how"] == "loan" and 40 < row["profit"] / 1e6 < 50
    assert deliver(e, res, [e.cash, e.other, cv]) == row["profit"]


@need_evm
def test_mint_form_for_wrapped_debt(env):
    """借金が ERC-4626 の持分（sUSDC の形）：担保と同じ現金を借りて、ちょうどの持分を作って返す。"""
    e, u = env, env.u
    with_executor(e)
    w = e.d("MockWrap", ["address", "uint8"], [e.cash, 18])
    e.cfg["venues"] = [("wrap", w, w, e.cash)]
    _, cv, _ = market(e, w, e.cash, E18 * 11 // 10, USD6, 900 * E18, 1050 * 10 ** 6)       # 借金 990 ドル
    res = u.step({})
    row = res["candidates"][0]
    assert row["how"] == "mint" and 45 < row["profit"] / 1e6 < 50.5
    assert deliver(e, res, [e.cash, w, cv]) == row["profit"]


@need_evm
def test_two_hops_and_noncash_debt(env):
    """担保 → 現金 → 借金の通貨（現金でない）の 2 段。利益は現金で残る。"""
    e, u = env, env.u
    with_executor(e)
    d3 = e.d("Token", ["uint8"], [18])
    pool(e, e.other, e.cash, 10 ** 6, 10 ** 24, 10 ** 12)
    pool(e, e.cash, d3, 10 ** 30, 10 ** 12, 10 ** 24)
    _, cv, _ = market(e, d3, e.other, USD18, USD18, 1000 * E18, 1050 * E18)
    res = u.step({})
    row = res["candidates"][0]
    assert row["result"] == "sim_ok" and row["cash"] == e.cash[:10] and 40 < row["profit"] / 1e6 < 50
    assert deliver(e, res, [e.cash, e.other, d3, cv]) == row["profit"]


@need_evm
def test_frozen_and_thin_collateral(env):
    """金庫に現金が無い担保は数えない。一部だけ引き出せるなら、その分だけ取る。"""
    e, u = env, env.u
    pool(e, e.other, e.cash, 10 ** 6, 10 ** 24, 10 ** 12)
    market(e, e.cash, e.other, USD6, USD18, 1000 * 10 ** 6, 1050 * E18, cash=0)
    st = {}
    res = u.step(st)
    assert res["opportunities"] == 0 and res["fail_kind"]["collateral_not_redeemable"] == 1 and "intents" not in res or not res["intents"]
    e.u.SEEDS["t"].clear()
    market(e, e.cash, e.other, USD6, USD18, 1000 * 10 ** 6, 1050 * E18, cash=210 * E18)
    row = u.step({})["candidates"][0]
    assert row["result"] == "sim_ok" and 0.19 < row["repay"] / 1e9 < 0.2 and 7 < row["profit"] / 1e6 < 10


@need_evm
def test_minimum_profit_reverts_everything(env):
    e, u = env, env.u
    with_executor(e)
    pool(e, e.other, e.cash, 10 ** 6, 10 ** 24, 10 ** 12)
    dv, cv, who = market(e, e.cash, e.other, USD6, USD18, 1000 * 10 ** 6, 1050 * E18)
    q = {"user": who, "vault": dv, "coll": cv, "casset": e.other, "debt": e.cash, "repay": 1000 * 10 ** 6}
    f = u.forms("t", {}, q, time.time())[0]
    got, why = u.simulate("t", q, q["repay"], f)
    assert why is None and got > 0
    for n, ok in ((got + 1, False), (got, True)):
        tx = {"from": e.me, "to": e.ex, "data": "0x" + u.run_data("t", q, q["repay"], f, n, e.ex).hex()}
        if ok:
            _rpc(e.url, "eth_call", [tx, "latest"])
        else:
            with pytest.raises(RuntimeError):
                _rpc(e.url, "eth_call", [tx, "latest"])
    with pytest.raises(RuntimeError):                                    # owner 以外は呼べない
        _rpc(e.url, "eth_call", [{**tx, "from": A(0xBAD)}, "latest"])


@need_evm
def test_vault_seen_only_in_logs_is_counted_but_not_sent(env):
    """ログで初めて見た金庫（SEEDS に無い）は、番地を確かめていないので依頼を出さない。プラスは数える（12-25 paper-judge）。"""
    e, u = env, env.u
    with_executor(e)
    pool(e, e.other, e.cash, 10 ** 6, 10 ** 24, 10 ** 12)
    dv, _, who = market(e, e.cash, e.other, USD6, USD18, 1000 * 10 ** 6, 1050 * E18)
    e.u.SEEDS["t"].clear()
    res = u.step({"chains": {"t": {"acc": {who: dv}}}})
    assert res["positive"] == 1 and res["candidates"][0]["unchecked_vault"] == 1 and not res["intents"]


@need_evm
def test_unsold_collateral_is_never_left(env):
    """売り場が途中で尽きると担保が残る。利益の額は出ていても、その大きさは使わない（換金できない通貨を持たない）。"""
    e, u = env, env.u
    with_executor(e)
    p = pool(e, e.other, e.cash, 10 ** 6, 10 ** 24, 10 ** 12)
    e.t(p, "setCap(uint256)", [280 * E18])
    _, cv, _ = market(e, e.cash, e.other, USD6, USD18, 1000 * 10 ** 6, 1050 * E18)
    e.cfg["lenders"] = [("aave", e.aave)]
    res = u.step({})
    row = res["candidates"][0]
    assert row["result"] == "sim_ok"
    deliver(e, res, [e.cash, e.other, cv])
    assert e.bal(e.other, e.me) == 0


def test_new_seeds_reach_a_running_unit(u, monkeypatch):
    """前は種を読むのが最初の 1 回だけで、後から足した借り手は動いている単位に入らなかった。"""
    who = [a for us in u.SEEDS["ethereum"].values() for a in us]
    assert len(who) == len({x.lower() for x in who}) == 137
    monkeypatch.setattr(u, "rpc", lambda *a, **k: (_ for _ in ()).throw(u.RpcError({"message": "stop"})))
    st = {"acc": {"0x" + "ab" * 20: "0x" + "cd" * 20}}
    u.one_chain("ethereum", st, 0, {})
    assert len(st["acc"]) == 138
    st["acc"].pop(who[0])                                             # 返し終えて外した人は、同じ版の間は戻さない
    u.one_chain("ethereum", st, 0, {})
    assert len(st["acc"]) == 137
