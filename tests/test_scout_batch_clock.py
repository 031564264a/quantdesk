import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import scout_batch_clock as K  # noqa: E402


def tx(to, sel, gas, frm="0xa"):
    return {"to": to, "input": sel + "00", "gasPrice": hex(gas), "hash": "0x" + sel[2:], "from": frm}


def block(*t):
    return {"transactions": list(t)}


def test_same_time_two_days_is_listed_and_transfer_is_not():
    quiet = [tx("0x1", "0x11111111", 10), tx("0x2", "0x22222222", 10), tx("0x3", "0x33333333", 10)]
    day = 86400
    g = [(d * day, [block(*quiet, tx("0xc", "0xad8f5008", 1000), tx("0xd", "0xa9059cbb", 1000))]) for d in (1, 2)]
    r = K.rows(K.spikes(g, 8))
    assert [x[4] for x in r] == [("0xc", "0xad8f5008")] and r[0][0] == 2 and r[0][1] == [0]


def test_one_day_only_or_unread_blocks_give_nothing():
    q = [tx("0x1", "0x11111111", 10)] * 3
    assert K.rows(K.spikes([(86400, [block(*q, tx("0xc", "0xad8f5008", 1000))]), (2 * 86400, [None])], 8)) == []
