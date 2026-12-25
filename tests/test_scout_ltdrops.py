import importlib.util
import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
spec = importlib.util.spec_from_file_location("ltdrops", os.path.join(HERE, "..", "tools", "scout_batch_ltdrops.py"))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


def w(*xs):
    return b"".join(x.to_bytes(32, "big") for x in xs)


def test_lt_reserve_reads_bits_16_to_31():
    assert m.lt_reserve(w(7750 | 8300 << 16 | 10500 << 32)) == 8300
    assert m.lt_reserve(b"") is None


@pytest.mark.parametrize("b,want", [(w(32, 9300, 9500, 10100, 0, 160, 0), 9500), (w(9300, 9500, 10100), 9500), (b"", None)])
def test_lt_emode_both_shapes(b, want):
    assert m.lt_emode(b) == want


def test_drops_only_lower_and_known():
    assert m.drops(["a", "b", "c", "d"], (8000, 7000, None, 0), (7900, 7100, 1, 5)) == {"a": (8000, 7900)}
    assert m.drops(["a"], (8000,), (None,)) == {}
    assert m.drops(["a"], (8000,), (0,)) == {"a": (8000, 0)}
