"""2026-12-13 22:30 の改善ループで足した単位の純粋な計算部分のテスト（ネットワークに出ない）。"""
import importlib.util
from datetime import datetime, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def load(name):
    pytest.importorskip("requests")
    spec = importlib.util.spec_from_file_location(f"t_{name}", ROOT / "bots" / name / "unit.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_redeem_evaluate_and_selectors():
    pytest.importorskip("Crypto")
    pytest.importorskip("eth_abi")
    m = load("redeem_paper_liquity2")
    assert m.sel("coins(uint256)")[:4].hex() == "c6610657"
    assert m.sel("get_dy(int128,int128,uint256)")[:4].hex() == "5e0d443f"
    # 1% 安く買えて手数料 0.5%・売却 0.1%・ガス 3 ドル → 約 +37.4 ドル
    assert m.evaluate(10_101, 0.005, 10_000, 3) == pytest.approx(37.39, abs=0.05)
    # ペッグ通り（割引なし）なら必ずマイナス
    assert m.evaluate(10_000, 0.005, 10_000, 0) < 0


def test_gold_window_and_stress(monkeypatch, tmp_path):
    m = load("liq_window_gold")
    ts = lambda *a: datetime(*a, tzinfo=timezone.utc).timestamp()  # noqa: E731
    assert m.in_window(ts(2026, 12, 13, 22, 0))        # 日曜 22 時
    assert m.in_window(ts(2026, 12, 14, 2, 0))         # 月曜 2 時
    assert not m.in_window(ts(2026, 12, 15, 12, 0))    # 火曜
    pos = [{"hf": 1.015, "debt": 100, "coll": 150}, {"hf": 1.025, "debt": 50, "coll": 80},
           {"hf": 0.5, "debt": 100, "coll": 50}]
    s = m.stress(pos)
    assert s["-1%"]["n"] == 0 and s["-2%"]["n"] == 1 and s["-3%"]["n"] == 2

    # step：初回の HF<1 は baseline、次回に新しく HF<1 になったものだけ shot、消えたら taken
    monkeypatch.setattr(m, "HERE", tmp_path)
    monkeypatch.setattr(m.requests, "get", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("offline")))
    rows = [[{"key": "1:a:u1", "chain": "ethereum", "hf": 0.95, "debt": 1000, "coll": 1100, "pair": "PAXG/USDC", "lltv": 0.86}],
            [{"key": "1:a:u1", "chain": "ethereum", "hf": 0.95, "debt": 1000, "coll": 1100, "pair": "PAXG/USDC", "lltv": 0.86},
             {"key": "1:a:u2", "chain": "ethereum", "hf": 0.99, "debt": 500, "coll": 520, "pair": "PAXG/USDC", "lltv": 0.86}],
            []]
    it = iter(rows)
    monkeypatch.setattr(m, "gold_positions", lambda: next(it))
    st = {}
    t0 = ts(2026, 12, 13, 22, 0)
    m.step(st, t0)
    assert st["stats"]["baseline"] == 1 and st["stats"]["shots"] == 0
    r = m.step(st, t0 + 300)
    assert r["opportunities"] == 1 and st["stats"]["shots_in_window"] == 1
    m.step(st, t0 + 600)
    assert st["stats"]["taken"] == 1 and st["stats"]["taken_lag_sec"] == [300]


def test_runner_load_board_flattens_nested(tmp_path):
    import json
    spec = importlib.util.spec_from_file_location("t_runner", ROOT / "runner" / "runner.py")
    r = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(r)
    f = tmp_path / "scoreboard.json"
    f.write_text(json.dumps({"updated": 1, "units": 2, "active": 2, "board": {
        "updated": 0, "units": 1, "active": 1, "a": {"runs": 5, "totals": {}},
        "board": {"a": {"runs": 1, "totals": {}}, "b": {"runs": 3, "totals": {}}}}}))
    r.OUT = f
    b = r.load_board()
    assert set(b) == {"a", "b"} and b["a"]["runs"] == 5   # 外側（新しい方）を優先


def test_comet_discount_and_pegkeeper_usd():
    pytest.importorskip("Crypto")
    pytest.importorskip("eth_abi")
    c = load("auction_paper_comet")
    assert c.S["getReserves()"].hex() == "0902f1ac"
    assert c.discount(0.5, 0.9) == pytest.approx(0.05)
    assert c.evaluate(10_000, 0.05, 5) == pytest.approx(10_000 * 0.047 - 5)
    k = load("keeper_paper_pegkeeper")
    gross, net = k.caller_usd(10 * 10**18, 10**18, 2000, 1.0)   # 10 LP、ガス 35 万 × 1 gwei × 2000 ドル = 0.7 ドル
    assert gross == pytest.approx(10) and net == pytest.approx(9.3)


def test_morpho_hilif_plan_and_lif():
    pytest.importorskip("Crypto")
    pytest.importorskip("eth_abi")
    m = load("liq_paper_morpho_hilif")
    assert m.lif(0.625) == pytest.approx(1.1268, abs=1e-3)   # Dune の li 0.1268 と一致
    assert m.lif(0.86) == pytest.approx(1.0438, abs=1e-3)
    p = {"market": {"lltv": str(int(0.625e18))},
         "state": {"borrowAssetsUsd": 100.0, "collateralUsd": 105.0, "collateral": str(105 * 10**18), "borrowAssets": str(100 * 10**6)}}
    pl = m.plan(p, 0.05)
    # 担保 105 ドル / LIF 1.1268 = 返済 93.18 ドルまで、受け取り 105 ドル
    assert pl["repay_usd"] == pytest.approx(93.18, abs=0.05)
    assert pl["seize_usd"] == pytest.approx(105.0, abs=0.05)
    assert pl["est_net"] == pytest.approx(11.77, abs=0.05)
    assert not pl["bad_debt"]
    assert pl["loan_usd_per_raw"] == pytest.approx(1e-6)


def test_get_logs_fallbacks(monkeypatch):
    pytest.importorskip("Crypto")
    pytest.importorskip("eth_abi")
    import importlib.util as iu
    spec = iu.spec_from_file_location("t_arb_ink_bot", ROOT / "bots" / "arb_paper_ink" / "bot.py")
    b = iu.module_from_spec(spec)
    spec.loader.exec_module(b)
    calls = []

    def fake_rpc(method, params):
        q = params[0]
        calls.append(q)
        if "address" not in q:
            raise RuntimeError("{'code': -32701, 'message': 'Please specify an address in your request'}")
        if int(q["toBlock"], 16) - int(q["fromBlock"], 16) > 1000:
            raise RuntimeError("{'message': 'ranges over 1000 blocks are not supported', 'code': 35}")
        return [{"address": a} for a in q["address"]]

    monkeypatch.setattr(b, "rpc", fake_rpc)
    addrs = [f"0x{i:040x}" for i in range(25)]
    out = b.get_logs({"fromBlock": hex(0), "toBlock": hex(1500), "topics": []}, addrs)
    # 25 アドレス → 10 個ずつ 3 組、範囲 1501 → 2 つに割る = 各ログ 2 回ずつ
    assert len(out) == 50
    assert all(len(q.get("address", [])) <= 10 for q in calls)


def test_beefy_pick_and_evaluate():
    pytest.importorskip("Crypto")
    pytest.importorskip("eth_abi")
    b = load("keeper_paper_beefy")
    assert b.S["callReward()"].hex() == "97fd323d"
    assert b.S["harvest(address)"].hex() == "0e5c011e"
    vaults = [{"chain": "base", "status": "active", "strategy": "0x" + "1" * 40},
              {"chain": "base", "status": "eol", "strategy": "0x" + "2" * 40},
              {"chain": "base", "status": "active", "strategy": "0x" + "1" * 40},   # 重複
              {"chain": "fantom", "status": "active", "strategy": "0x" + "3" * 40},  # 見ないチェーン
              {"chain": "arbitrum", "status": "active", "strategy": None}]
    p = b.pick_strategies(vaults)
    assert p["base"] == ["0x" + "1" * 40] and p["arbitrum"] == []
    # 0.0001 ETH の報酬（3000 ドル → 0.3 ドル）、50 万ガス × 0.01 gwei → 0.015 ドル + L1 0.003
    r, g, n = b.evaluate(10**14, 3000, 500_000, 10**7, 0.003)
    assert r == pytest.approx(0.3) and g == pytest.approx(0.018) and n == pytest.approx(0.282)


def test_beefy_step_shot_then_taken(monkeypatch, tmp_path):
    pytest.importorskip("Crypto")
    pytest.importorskip("eth_abi")
    from eth_abi import encode as enc
    b = load("keeper_paper_beefy")
    monkeypatch.setattr(b, "HERE", tmp_path)
    monkeypatch.setattr(b, "CHAINS", {"base": ("base", "ethereum", 0.003)})
    s1 = "0x" + "1" * 40
    monkeypatch.setattr(b, "load_strategies", lambda now: {"base": [s1]})
    monkeypatch.setattr(b, "prices", lambda keys: {"coingecko:ethereum": 3000.0})
    world = {"lh": 100, "cr": 10**14, "head": 1000}

    def fake_rpc(chain, method, params):
        if method == "eth_blockNumber":
            return hex(world["head"])
        if method == "eth_gasPrice":
            return hex(10**7)
        if method == "eth_estimateGas":
            return hex(500_000)
        if method == "eth_getLogs":
            return [{"topics": [b.T_STRAT_HARVEST, "0x" + "0" * 24 + "ab" * 20]}]
        if method == "eth_simulateV1":   # 2026-12-14 02:30 から shot は試算の額で判定（ここでは callReward と同額）
            return [{"calls": [{"returnData": "0x" + "0" * 64}, {"status": "0x1"},
                               {"returnData": "0x" + format(world["cr"], "064x")}]}]
        raise AssertionError(method)
    monkeypatch.setattr(b, "rpc", fake_rpc)
    monkeypatch.setattr(b, "multicall", lambda chain, calls, batch=100: [(True, enc(["uint256"], [world["cr"]])),
                                                                         (True, enc(["uint256"], [world["lh"]]))])
    st = {}
    r = b.step(st, 1_000_000)
    assert r["opportunities"] == 1 and r["est_net_usd"] == pytest.approx(0.282, abs=1e-3)
    world.update(lh=200, cr=0, head=1450)
    r = b.step(st, 1_000_900)
    cs = st["stats"]["base"]
    assert cs["taken"] == 1 and cs["taken_lag_sec"] == [900] and cs["harvests_seen"] == 1
    assert cs["harvesters"] == {"0x" + "ab" * 20: 1} and cs["seen_reward_usd"] == pytest.approx(0.3)

def test_morpho_hilif_quoter_without_code_is_error(monkeypatch):
    pytest.importorskip("Crypto")
    pytest.importorskip("eth_abi")
    m = load("liq_paper_morpho_hilif")
    monkeypatch.setattr(m, "rpc", lambda chain, method, params: "0x")
    with pytest.raises(RuntimeError):
        m.best_quote("base", "0x" + "11" * 20, "0x" + "22" * 20, "0x" + "33" * 20, 10**18)
