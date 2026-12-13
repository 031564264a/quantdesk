"""2026-12-14 02:30 の改善ループ：u_beefy_check の解析と、arb_paper_ink/soneium の eth_getLogs の窓分け（ネットワークに出ない）。"""
import importlib.util
import os
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def load(path, name):
    pytest.importorskip("requests")
    pytest.importorskip("Crypto")
    pytest.importorskip("eth_abi")
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


STRAT = "0x" + "ab" * 20
OTHER = "0x" + "cd" * 20
SENDER = "0x" + "11" * 20


def tlog(m, token, frm, to, amount):
    pad = lambda a: "0x" + "0" * 24 + a[2:]  # noqa: E731
    return {"address": token, "topics": [m.T_TRANSFER, pad(frm), pad(to)], "data": "0x" + format(amount, "064x")}


def test_beefy_check_parse_sim_and_trace():
    m = load("bots/u_beefy_check/unit.py", "t_u_beefy_check")
    assert m.S["harvest(address)"].hex() == "0e5c011e"
    probe = m.PROBE.lower()
    res = [{"calls": [
        {"returnData": "0x" + format(10 ** 18, "064x"), "status": "0x1", "gasUsed": "0x5208"},
        {"returnData": "0x", "status": "0x1", "gasUsed": "0x3d0900",
         "logs": [tlog(m, m.WETH, STRAT, probe, 5 * 10 ** 16), tlog(m, m.WETH, STRAT, OTHER, 9 * 10 ** 17)]},
        {"returnData": "0x" + format(105 * 10 ** 16, "064x"), "status": "0x1", "gasUsed": "0x5208"}]}]
    r = m.parse_sim(res, STRAT)
    assert r["ok"] and r["call_fee_weth"] == pytest.approx(0.05) and r["gas_used"] == 4_000_000
    assert len(r["out_transfers"]) == 2
    bad = [{"calls": [{"returnData": "0x"}, {"status": "0x0", "error": {"message": "execution reverted"}},
                      {"returnData": "0x"}]}]
    assert m.parse_sim(bad, STRAT)["ok"] is False
    tr = {"gasUsed": "0x10", "calls": [{"logs": [tlog(m, m.WETH, STRAT, probe, 3 * 10 ** 16)],
                                        "calls": [{"logs": [tlog(m, m.WETH, STRAT, OTHER, 10 ** 17)]}]}]}
    t = m.parse_trace(tr, STRAT)
    assert t["call_fee_weth"] == pytest.approx(0.03) and len(t["out_transfers"]) == 2


def test_beefy_check_parse_receipt_and_aggregate():
    m = load("bots/u_beefy_check/unit.py", "t_u_beefy_check2")
    rc = {"transactionHash": "0x01", "blockNumber": "0x10", "gasUsed": "0x100000", "effectiveGasPrice": "0x3b9aca00",
          "l1Fee": "0x" + format(10 ** 12, "x"),
          "logs": [tlog(m, m.WETH, STRAT, SENDER, 2 * 10 ** 16), tlog(m, m.WETH, STRAT, OTHER, 10 ** 17)]}
    r = m.parse_receipt(rc, {"from": SENDER, "to": STRAT}, STRAT)
    assert r["call_fee_weth"] == pytest.approx(0.02)
    assert r["gas_eth"] == pytest.approx(0x100000 * 1e9 / 1e18 + 1e-6)
    agg = m.aggregate([r, dict(r)])
    assert agg[SENDER]["n"] == 2 and agg[SENDER]["call_fee_weth"] == pytest.approx(0.04)


@pytest.mark.parametrize("name", ["arb_paper_ink", "arb_paper_soneium"])
def test_arb_logs_window_keeps_progress(name, tmp_path, monkeypatch):
    monkeypatch.setenv("OUT_DIR", str(tmp_path))
    b = load(f"bots/{name}/bot.py", f"t_{name}_bot")
    assert b.LOG_WINDOW == 1000
    c = b.new_ctx()
    c.update(pools=[{"addr": "0x" + "01" * 20, "t0": "a", "t1": "b"}], t_disc=time.time(), last_log_block=10_000)
    head = 12_500
    monkeypatch.setattr(b, "read_state", lambda pools: [])
    monkeypatch.setattr(b, "rpc", lambda method, params: hex(head) if method == "eth_blockNumber" else "0x1")
    calls = []

    def fake(pba, frm, to):
        calls.append((frm, to))
        assert to - frm + 1 <= 1000
        if len(calls) == 2:
            raise RuntimeError("{'code': -32602, 'message': 'block range greater than 1000 max'}")
        return [], 7

    monkeypatch.setattr(b, "others_arbs", fake)
    st = b.tick(c)
    assert calls[0] == (10_001, 11_000)
    assert c["last_log_block"] == 11_000          # 1 つ目の窓までは進む
    assert st["swap_logs"] == 7 and st["log_errors"] == 1 and st["errors"] == 0
    assert "block range" in list(st["log_error_kinds"])[0]


def test_beefy_shot_uses_simulated_fee_not_callreward(tmp_path, monkeypatch):
    """callReward() が 122 ドルでも、試算で入るのが 0.03 ドル未満なら shot にしない（u_beefy_check の結果）。"""
    b = load("bots/keeper_paper_beefy/unit.py", "t_beefy_sim")
    monkeypatch.setattr(b, "HERE", tmp_path)
    monkeypatch.setattr(b, "CHAINS", {"base": ("base", "ethereum", 0.003)})
    s1 = "0x" + "1" * 40
    monkeypatch.setattr(b, "load_strategies", lambda now: {"base": [s1]})
    monkeypatch.setattr(b, "prices", lambda keys: {"coingecko:ethereum": 1470.0})
    cr = 83 * 10 ** 15     # callReward 0.083 WETH
    sim = 19 * 10 ** 12    # 試算 0.000019 WETH

    def fake_rpc(chain, method, params):
        if method == "eth_blockNumber":
            return hex(1000)
        if method == "eth_gasPrice":
            return hex(7 * 10 ** 6)
        if method == "eth_estimateGas":
            return hex(4_000_000)
        if method == "eth_simulateV1":
            return [{"calls": [{"returnData": "0x" + "0" * 64}, {"status": "0x1"}, {"returnData": "0x" + format(sim, "064x")}]}]
        raise AssertionError(method)
    monkeypatch.setattr(b, "rpc", fake_rpc)
    word = lambda v: (0).to_bytes(12, "big") + bytes(20) if v is None else v.to_bytes(32, "big")  # noqa: E731
    monkeypatch.setattr(b, "multicall", lambda chain, calls, batch=100: [(True, word(cr)), (True, word(100))])
    st = {}
    r = b.step(st, 1_000_000)
    assert r["opportunities"] == 0 and r["est_net_usd"] == 0.0
    assert st["stats"]["base"]["sim_ok"] == 1
    assert st["stats"]["base"]["sim_ratio_last"] == pytest.approx(sim / cr, rel=1e-3)
    assert r["best_net_usd"]["base"] < 0
