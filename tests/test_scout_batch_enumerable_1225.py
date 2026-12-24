"""調査の道具（番号で並ぶ位置・止まっている貸し借り）の読み取りの部分だけを、RPC なしで確かめる。"""
import importlib.util
import os

import pytest

pytest.importorskip("eth_utils")
pytest.importorskip("eth_abi")
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools")


def load(name):
    s = importlib.util.spec_from_file_location(name, os.path.join(ROOT, name + ".py"))
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


def w(*v):
    return b"".join(x.to_bytes(32, "big") for x in v)


def test_enumerable_values():
    m = load("scout_batch_enumerable")
    assert m.value("loanCount()", (True, w(12))) == 12
    assert m.value("loanCount()", (True, w(0))) is None
    assert m.value("loanCount()", (True, w(10 ** 9))) is None      # 番地や額を数と間違えない
    assert m.value("loanCount()", (False, b"")) is None
    assert m.value("getAllAccounts()", (True, w(32, 2, 5, 6))) == 2
    assert m.value("getAllAccounts()", (True, w(32, 3, 5))) is None  # 途中で切れた答え


def test_aave_flags_and_debt_token():
    m = load("scout_batch_pausedlend")
    assert m.aave_flags(1 << 56 | 1 << 60) == (True, False, True)
    assert m.aave_flags(1 << 56 | 1 << 57) == (True, True, False)
    v3, v2 = [0] * 15, [0] * 12
    v3[10], v2[9] = 0xAB, 0xCD
    assert m.debt_token((True, w(*v3))).endswith("ab")
    assert m.debt_token((True, w(*v2))).endswith("cd")
    assert m.debt_token((False, b"")) is None


def test_kill_reason():
    m = load("scout_batch_killvaults")
    d = "0x08c379a0" + (w(32, 14) + b"not liquidator".ljust(32, b"\0")).hex()
    assert m.reason({"data": d}) == "not liquidator"
    assert m.reason({"data": "0xf61780fb"}) == "0xf61780fb"
