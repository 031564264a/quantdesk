import collections
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
import scout_batch_candcheck as K  # noqa: E402


def test_judge():
    c = collections.Counter
    assert K.judge(c({"swap": 3})) == "まねない（両側の売買）"
    assert K.judge(c({"gain": 2, "swap": 1})) == "深掘り候補（受け取り）"
    assert K.judge(c({"swap": 1, "fail": 4})) == "答え待ち"
    assert K.judge(c()) == "答え待ち"
