import importlib.util
import os

P = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools", "scout_batch_staleoracle.py")
spec = importlib.util.spec_from_file_location("scout_batch_staleoracle", P)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


def test_addr_of():
    assert m.addr_of("0x" + "0" * 24 + "ab" * 20) == "0x" + "ab" * 20
    assert m.addr_of("0x" + "0" * 64) is None
    assert m.addr_of({"code": 3}) is None


def test_first_reserves():
    listing = "0x" + hex(32)[2:].rjust(64, "0") + hex(3)[2:].rjust(64, "0") + "".join(("%02x" % i * 20).rjust(64, "0") for i in (1, 2, 3))
    assert m.first_reserves(listing) == ["0x" + "01" * 20, "0x" + "02" * 20]
    assert m.first_reserves("0x") == []


def test_verdict():
    assert m.verdict(["0x" + "0" * 63 + "5"])[0] == "動いている"
    assert m.verdict([{"code": 3, "data": "0x19abf40e"}]) == ("止まっている（Pyth の StalePrice）", "0x19abf40e")
    assert m.verdict([{"code": 3, "message": "execution reverted"}])[0] == "取り消し"
    assert m.verdict([])[0] == "読めない"
    assert m.verdict(["0x" + "0" * 64])[0] == "値段 0"
