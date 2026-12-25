import importlib.util
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))


def load(n):
    spec = importlib.util.spec_from_file_location(n, os.path.join(HERE, "..", "tools", n + ".py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


c, s = load("scout_batch_cometdrops"), load("scout_batch_sourceswap")


def test_comet_info_words():
    b = b"".join(x.to_bytes(32, "big") for x in (1, 0xAA, 0xBB, 10**18, 8 * 10**17, 85 * 10**16, 9 * 10**17, 5))
    assert c.info(b) == ("0x" + "0" * 38 + "aa", "0x" + "0" * 38 + "bb", 0.85)
    assert c.info(b"") is None


def test_comet_diff_lower_removed_and_feed():
    a = {"x": ("f1", 0.8), "y": ("f2", 0.7), "z": ("f3", 0.5)}
    b = {"x": ("f1", 0.75), "y": ("f9", 0.7)}
    assert c.diff(a, b) == ({"x": (0.8, 0.75), "z": (0.5, 0)}, ["y"])


def test_source_steps():
    assert s.steps(["a", "b", "c"], [100, 0, None], [98, 5, 5]) == {"a": 98 / 100 - 1, "b": None, "c": None}
