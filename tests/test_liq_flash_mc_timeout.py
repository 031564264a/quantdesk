"""12-20 live-ops：multicall の 1 回が読み取りタイムアウトなら半分に分けて読み直す（polygon の seed_stale）。"""
import importlib.util
import sys
from pathlib import Path

import pytest
import requests

pytest.importorskip("eth_abi")
pytest.importorskip("Crypto")
P = Path(__file__).resolve().parents[1] / "live" / "bots" / "liq_flash_l2" / "bot.py"


def load():
    spec = importlib.util.spec_from_file_location("lf_bot_mc", P)
    m = importlib.util.module_from_spec(spec)
    sys.modules["lf_bot_mc"] = m
    spec.loader.exec_module(m)
    return m


def test_timeout_splits(monkeypatch):
    m = load()
    from eth_abi import encode
    sizes = []

    def fake_call(chain, to, data):
        n = len(m.decode(["bool", "(address,bytes)[]"], data[4:])[1])
        sizes.append(n)
        if n > 40:
            raise requests.exceptions.ReadTimeout("Read timed out. (read timeout=15)")
        return encode(["(bool,bytes)[]"], [[(True, b"")] * n])

    monkeypatch.setattr(m, "call", fake_call)
    calls = [("0x" + "11" * 20, b"") for _ in range(150)]
    out = m.multicall("polygon", calls)
    assert len(out) == 150 and sizes[0] == 150 and max(s for s in sizes[1:]) <= 75


def test_small_timeout_raises(monkeypatch):
    m = load()

    def fake_call(chain, to, data):
        raise requests.exceptions.ReadTimeout("x")

    monkeypatch.setattr(m, "call", fake_call)
    with pytest.raises(requests.exceptions.Timeout):
        m.multicall("polygon", [("0x" + "11" * 20, b"")] * 5)
