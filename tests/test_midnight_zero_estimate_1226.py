"""12-26 判定役：ガスの見積もりが 0 で返ると、ガス代 0 の偽のプラスになっていた（fb_liq_midnight_bid_eth、00:26）。最低（21,000）より小さい答えは使わない。"""
import importlib.util
import pathlib

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("name", ["fb_liq_midnight_bid_eth", "fb_liq_midnight_eth", "fb_liq_midnight_base"])
@pytest.mark.parametrize("answer,src", [("0x0", "fallback"), (hex(640_000), "estimate")])
def test_zero_estimate_is_not_used(monkeypatch, name, answer, src):
    spec = importlib.util.spec_from_file_location(name + "_zero", ROOT / "bots" / name / "unit.py")
    u = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(u)
    monkeypatch.setattr(u, "liq_data", lambda *a: b"\x00" * 4)
    monkeypatch.setattr(u, "rpc", lambda method, params: answer)
    cost, gas, got = u.gas_usd({"mid": "0x", "index": 0, "users": ["a"], "borrow": 1, "route": []}, 1500.0, 10 ** 9)
    assert got == src and gas >= 500_000 and cost > 0.1
