"""tools/scout_batch_gatecheck.py の判定（RPC は呼ばない）"""
import importlib.util
import os

import pytest

pytest.importorskip("eth_utils")
P = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools", "scout_batch_gatecheck.py")
s = importlib.util.spec_from_file_location("gatecheck", P)
g = importlib.util.module_from_spec(s)
s.loader.exec_module(g)


def test_judge():
    fee = 5 * 10 ** 30
    assert g.judge([1, fee, 1]) == "private"
    assert g.judge([0, fee, 0]) == "open"
    assert g.judge([None, fee, 0]) is None
    assert g.judge([0, None, 0]) is None
    assert g.judge([12345, fee, 0]) is None


def test_as_uint_only_one_word():
    assert g.as_uint((True, (7).to_bytes(32, "big"))) == 7
    assert g.as_uint((True, b"")) is None
    assert g.as_uint((False, (7).to_bytes(32, "big"))) is None
    assert g.as_uint(None) is None


def test_fixed_state():
    assert g.fixed_state({"error": {"code": 3, "data": "0xfa5cd00f00"}}, "fa5cd00f") == "private"
    assert g.fixed_state({"error": {"code": 3, "data": "0x095bf333"}}, "fa5cd00f") == "changed"
    assert g.fixed_state({"result": "0x"}, "fa5cd00f") == "changed"
    assert g.fixed_state({"error": "budget_exhausted"}, "fa5cd00f") == "unread"
    assert g.fixed_state({}, "fa5cd00f") == "unread"
