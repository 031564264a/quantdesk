"""12-22：清算の見込みの純益から、ブロックの作り手への直接の支払いを引く。"""
import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("u_liq_missed_bp", Path(__file__).resolve().parents[1] / "bots/u_liq_missed/unit.py")
u = importlib.util.module_from_spec(spec)
spec.loader.exec_module(u)
M = "0x" + "ab" * 20


def _rpc(trace):
    return lambda c, m, p: {"miner": M.upper().replace("0X", "0x")} if m == "eth_getBlockByNumber" else trace


def test_pay_is_subtracted_once_and_reverted_calls_ignored(monkeypatch):
    t = {"type": "CALL", "to": "0x1", "value": "0x0", "calls": [
        {"type": "CALL", "to": M, "value": hex(10**18)}, {"type": "DELEGATECALL", "to": M, "value": hex(10**18)},
        {"type": "CALL", "to": "0x2", "error": "execution reverted", "calls": [{"type": "CALL", "to": M, "value": hex(10**18)}]}]}
    monkeypatch.setattr(u, "rpc", _rpc(t))
    monkeypatch.setattr(u, "native_usd", lambda c, k: 1500.0)
    e = {"chain": "ethereum", "tx": "0x1", "block": 1, "net_usd": 1479.0, "slow": True}
    u.take_builder_pay(e, {})
    u.take_builder_pay(e, {})
    assert e["builder_pay_usd"] == 1500.0 and e["net_usd"] == -21.0 and e["slow"] is False


def test_unreadable_trace_keeps_estimate_and_other_chains_untouched(monkeypatch):
    def boom(*a):
        raise RuntimeError("no trace")
    monkeypatch.setattr(u, "rpc", boom)
    monkeypatch.setattr(u, "native_usd", lambda c, k: 1500.0)
    e = {"chain": "ethereum", "tx": "0x1", "block": 1, "net_usd": 100.0, "slow": True}
    u.take_builder_pay(e, {})
    assert e["net_usd"] == 100.0 and e["builder_pay_usd"] is None and e["slow"] is True
    b = {"chain": "base", "tx": "0x1", "block": 1, "net_usd": 100.0}
    u.take_builder_pay(b, {})
    assert "builder_pay_usd" not in b
