"""2026-12-14 01:20 の改善ループで足した liq_paper_euler のテスト（ネットワークに出ない）。"""
import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def load(name):
    pytest.importorskip("requests")
    pytest.importorskip("Crypto")
    pytest.importorskip("eth_abi")
    spec = importlib.util.spec_from_file_location(f"t_{name}", ROOT / "bots" / name / "unit.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


A = "0x" + "aa" * 20       # 借り手
V = "0x" + "bb" * 20       # 借入 vault（controller）
C = "0x" + "cc" * 20       # 担保 vault
DEBT = "0x" + "dd" * 20    # 借入トークン
UNDER = "0x" + "ee" * 20   # 担保の中身
ORACLE = "0x" + "0f" * 20
W = "0x" + "99" * 20       # 実際の清算者


def test_selectors_topics_and_controller_logs():
    e = load("liq_paper_euler")
    assert e.S["accountLiquidity(address,bool)"].hex() == "a824bf67"
    assert e.S["checkLiquidation(address,address,address)"].hex() == "88aa6f12"
    cs = e.new_chain()
    t = lambda a: "0x" + "0" * 24 + a[2:]  # noqa: E731
    e.apply_controller_logs(cs, [{"topics": [e.T_CONTROLLER, t(A), t(V)], "data": "0x" + "0" * 63 + "1"}])
    assert f"{A}:{V}" in cs["accounts"]
    e.apply_controller_logs(cs, [{"topics": [e.T_CONTROLLER, t(A), t(V)], "data": "0x" + "0" * 64}])
    assert cs["accounts"] == {}
    assert e.plan(100, 105, 104, 0.1) == (pytest.approx(4.9), pytest.approx(3.9))
    assert e.plan(100, 105, None, 0.1)[1] is None


def test_step_baseline_then_shot_then_taken(monkeypatch, tmp_path):
    e = load("liq_paper_euler")
    from eth_abi import encode as enc
    monkeypatch.setattr(e, "HERE", tmp_path)
    q = "0x" + "11" * 20
    monkeypatch.setattr(e, "CHAINS", {"base": (8453, "0x" + "ec" * 20, q, 0.10, 2.0, 2000, "base")})
    t = lambda a: "0x" + "0" * 24 + a[2:]  # noqa: E731
    world = {"head": 1000, "hf": [(90, 100)], "liq_logs": []}
    a2 = "0x" + "a2" * 20

    def fake_rpc(chain, method, params):
        if method == "eth_blockNumber":
            return hex(world["head"])
        if method == "eth_getCode":
            return "0x6000"
        if method == "eth_getLogs":
            qq = params[0]
            if qq["topics"][0] == e.T_CONTROLLER:
                # 初回の遡りで A と a2 を見つける
                if int(qq["toBlock"], 16) < 1000 and int(qq["fromBlock"], 16) <= 999 <= int(qq["toBlock"], 16):
                    return [{"topics": [e.T_CONTROLLER, t(A), t(V)], "data": "0x1"},
                            {"topics": [e.T_CONTROLLER, t(a2), t(V)], "data": "0x1"}]
                return []
            return world["liq_logs"]
        raise AssertionError(method)

    def fake_multicall(chain, calls, batch=80):
        out = []
        for to, data in calls:
            acct = "0x" + data[4 + 12:4 + 32].hex()
            cv, lv = world["hf"][0] if acct == A else (200, 100)
            out.append((True, enc(["uint256", "uint256"], [cv, lv])))
        return out

    def fake_call(chain, to, data):
        s = data[:4]
        if s == e.S["oracle()"]:
            return enc(["address"], [ORACLE])
        if s == e.S["unitOfAccount()"]:
            return enc(["address"], [e.USD])
        if s == e.S["asset()"]:
            return enc(["address"], [DEBT if to == V else UNDER])
        if s == e.S["getCollaterals(address)"]:
            return enc(["address[]"], [[C]])
        if s == e.S["checkLiquidation(address,address,address)"]:
            return enc(["uint256", "uint256"], [100 * 10**6, 50 * 10**18])
        if s == e.S["getQuote(uint256,address,address)"]:
            from eth_abi import decode as dec
            amt, base, _ = dec(["uint256", "address", "address"], data[4:])
            return enc(["uint256"], [100 * 10**18 if base.lower() == DEBT else 106 * 10**18])
        if s == e.S["convertToAssets(uint256)"]:
            return enc(["uint256"], [51 * 10**18])
        if s == e.S["cash()"]:
            return enc(["uint256"], [10**30])
        if s == e.S["quoteExactInputSingle((address,address,uint256,uint24,uint160))"]:
            return enc(["uint256"], [105 * 10**6])   # 売ると 105 USDC
        raise AssertionError(s.hex())

    monkeypatch.setattr(e, "rpc", fake_rpc)
    monkeypatch.setattr(e, "multicall", fake_multicall)
    monkeypatch.setattr(e, "call", fake_call)
    st = {}
    r = e.step(st)
    cs = st["stats"]["base"]
    assert cs["baseline"] == 1 and r["opportunities"] == 0 and cs["n_borrowing"] == 2   # 初めて見た時点で HF<1 → baseline
    # A が一度健全に戻ってから HF<1 になる → shot
    world["hf"] = [(200, 100)]
    e.step(st)
    world["hf"] = [(95, 100)]
    world["head"] = 1100
    r = e.step(st)
    assert r["opportunities"] == 1 and cs["shots"] == 1
    assert cs["verified"] == 1 and cs["verified_pos"] == 1
    assert r["est_net_usd"] == pytest.approx(4.9, abs=0.01)    # 105 − 100 − 0.10
    # 他者が清算 → winners と lag
    world["head"] = 1200
    world["liq_logs"] = [{"address": V, "topics": [e.T_LIQUIDATE, t(W), t(A)], "data": "0x"}]
    e.step(st)
    assert cs["winners"] == {W: 1} and cs["matched"] == 1 and cs["open"] == {}


def test_beefy_large_reward_is_suspect_not_shot(monkeypatch, tmp_path):
    """callReward が 5 ドルを超える（＝1 回の収益 1 万ドル超）ものは shot に数えず suspect として記録する。"""
    b = load("keeper_paper_beefy")
    from eth_abi import encode as enc
    monkeypatch.setattr(b, "HERE", tmp_path)
    monkeypatch.setattr(b, "CHAINS", {"base": ("base", "ethereum", 0.003)})
    s1 = "0x" + "1" * 40
    monkeypatch.setattr(b, "load_strategies", lambda now: {"base": [s1]})
    monkeypatch.setattr(b, "prices", lambda keys: {"coingecko:ethereum": 3000.0})
    monkeypatch.setattr(b, "rpc", lambda chain, method, params: {"eth_blockNumber": "0x10", "eth_gasPrice": hex(10**7),
                                                                  "eth_estimateGas": hex(500_000)}[method])

    def mc(chain, calls, batch=100):
        if len(calls) == 1:
            return [(True, enc(["address"], ["0x" + "42" * 20]))]
        return [(True, enc(["uint256"], [4 * 10**16])), (True, enc(["uint256"], [100]))]   # 0.04 ETH = 120 ドル
    monkeypatch.setattr(b, "multicall", mc)
    st = {}
    r = b.step(st, 1_000_000)
    assert r["opportunities"] == 0 and r["est_net_usd"] == 0 and st["stats"]["base"]["suspect"] == 1
    assert '"native": "0x4242' in (tmp_path / "paper.jsonl").read_text()
