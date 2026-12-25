import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("sbp", Path(__file__).resolve().parents[1] / "tools" / "scout_batch_pending.py")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
R = (9000, 0, 9200, 2000, 1000)     # 0 へ、1000 秒かけて 2000 に終わる


def test_ltv_goes_straight_down():
    assert m.ltv_at(R, 1000) == 9200 and m.ltv_at(R, 1500) == 4600 and m.ltv_at(R, 2000) == 0
    assert m.ltv_at((9000, 9200, 8000, 2000, 1000), 1500) == 9200     # 上げる時はすぐ


def test_ramping_only_while_going_down():
    assert m.ramping(R, 1500) and not m.ramping(R, 2000)
    assert not m.ramping((9000, 9200, 0, 0, 0), 1500)


def test_selector():
    assert m.data("LTVList()") == "0x" + m._k("LTVList()")[:4].hex()
    assert m.data("totalSupply()") == "0x18160ddd"
