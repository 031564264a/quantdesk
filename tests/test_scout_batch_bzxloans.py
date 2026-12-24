"""tools/scout_batch_bzxloans.py の読み取りと計算（RPC は呼ばない）"""
import importlib.util
import os

import pytest

pytest.importorskip("eth_abi")
P = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools", "scout_batch_bzxloans.py")
s = importlib.util.spec_from_file_location("bzxloans", P)
g = importlib.util.module_from_spec(s)
s.loader.exec_module(g)
E18 = 10 ** 18


def raw(rows):
    return "0x" + "".join("%064x" % x for x in [32, len(rows)] + [v for r in rows for v in r])


def test_parse_ooki_17():
    v = [7, 0, 0xAA, 0xBB, 100, 50, 0, 0, 0, 0, 0, 10 * E18, 2419200, 80, 44, 0, 0]
    x = g.parse(raw([v, v]))
    assert len(x) == 2 and x[0]["principal"] == 100 and x[0]["max_pay"] == 80 and x[0]["max_seize"] == 44 and x[0]["margin"] == 10


def test_parse_sovryn_15():
    v = [7, 0xAA, 0xBB, 100, 50, 0, 0, 0, 0, 0, 10 * E18, 2419200, 1, 80, 44]
    x = g.parse(raw([v]))[0]
    assert x["loan"].endswith("aa") and x["coll"].endswith("bb") and x["principal"] == 100 and x["collateral"] == 50 and x["max_pay"] == 80 and x["max_seize"] == 44


def test_parse_empty_and_unreadable():
    assert g.parse(raw([])) == []
    assert g.parse(None) is None
    assert g.parse("0x") is None


def test_gain():
    # 借金 100・担保 50 枚・余り 10% → 1 枚 2.2。80 返して 40 枚（88）受け取る → 残り 8
    pay, left = g.gain({"principal": 100, "collateral": 50, "margin": 10, "max_pay": 80, "max_seize": 40})
    assert pay == 80 and abs(left - 8) < 1e-9
    assert g.gain({"principal": 100, "collateral": 50, "margin": 0, "max_pay": 80, "max_seize": 40}) is None
