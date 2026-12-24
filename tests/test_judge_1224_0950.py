"""12-24 paper-judge：古い状態を持たない提供元の「insufficient changesets」を別の提供元へ回す（P199）。"""
from tests.test_relay_not_available_1223 import CALL, run

ERR = {"code": -32603, "message": "insufficient changesets to revert to block #37696493. Available changeset range: 45620873..45631000"}


def test_insufficient_changesets_goes_to_another_provider():
    res, asked, first = run(ERR, "eth_call", [CALL[0], "0x23f33ed"])
    assert res.get("result") and len(asked) == 2 and first.cooldown_until <= 0.0


def test_revert_with_the_same_words_is_returned():
    res, asked, _ = run({"code": 3, "message": "execution reverted: insufficient changesets", "data": "0x"}, "eth_call", CALL)
    assert res["error"]["code"] == 3 and len(asked) == 1
