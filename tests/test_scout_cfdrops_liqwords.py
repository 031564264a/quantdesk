import importlib.util
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
spec = importlib.util.spec_from_file_location("cfdrops", os.path.join(HERE, "..", "tools", "scout_batch_cfdrops.py"))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
A, B, C = ("%040x" % n for n in (0xA1, 0xB2, 0xC3))


def pad(a):
    return a.rjust(64, "0")


def test_both_log_shapes_give_the_same_answer():
    old = {"topics": ["0xt"], "data": "0x" + pad(A) + pad(B) + "%064x" % 77 + pad(C) + "%064x" % 5}
    venus = {"topics": ["0xt", "0x" + pad(A), "0x" + pad(B), "0x" + pad(C)], "data": "0x" + "%064x" % 77 + "%064x" % 5}
    want = {"who": "0x" + A, "repay": 77, "seizeToken": "0x" + C}
    assert m.liq_words(old) == want and m.liq_words(venus) == want
