import importlib.util
import os
import sys

TOOLS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools")
sys.path.insert(0, TOOLS)


def _load(name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(TOOLS, name + ".py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_changes_skips_unread_points():
    m = _load("scout_batch_cfdrops")
    assert m.changes([(1, (0.5,)), (2, None), (3, (0.4,)), (4, (0.4,))]) == [(1, 3, (0.5,), (0.4,))]
    assert m.changes([(1, None), (2, (0.5,)), (3, (0.5,))]) == []


def test_factors_word_and_failed_market():
    from eth_abi import encode
    m = _load("scout_batch_cfdrops")
    row = encode(["bool", "uint256", "bool", "uint256"], [True, 8 * 10**17, False, 85 * 10**16])
    res = "0x" + encode(["(bool,bytes)[]"], [[(True, row), (False, b"")]]).hex()
    assert m.factors(res) == (0.8, None)
    assert m.factors(res, 3) == (0.85, None)


def test_timelock_decode():
    from eth_abi import encode
    t = _load("scout_batch_timelocks")
    by = {k: s for s, k in t.TOPICS.items()}
    tgt = "0x" + "11" * 20
    call = bytes.fromhex("f2fde38b") + b"\0" * 32
    oz = {"topics": [by["oz"], "0x" + "aa" * 32, "0x" + "0" * 64], "address": "0xlock",
          "data": "0x" + encode(["address", "uint256", "bytes", "bytes32", "uint256"], [tgt, 0, call, b"\0" * 32, 3600]).hex()}
    d = t.decode(oz, 1000)
    assert (d["target"], d["sel"], d["eta"]) == (tgt, "0xf2fde38b", 4600)
    comp = {"topics": [by["comp"], "0x" + "aa" * 32, "0x" + "0" * 24 + "11" * 20], "address": "0xlock",
            "data": "0x" + encode(["uint256", "string", "bytes", "uint256"], [0, "setDelay(uint256)", b"\1" * 32, 777]).hex()}
    d = t.decode(comp, 1000)
    assert (d["target"], d["sel"], d["eta"]) == (tgt, "setDelay(uint256)", 777)
    assert t.decode({"topics": [by["oz"], "0x"], "address": "0x", "data": "0x"}, 0) is None
