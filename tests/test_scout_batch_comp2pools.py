"""tools/scout_batch_comp2pools.py：答えの読み方と、読めないものを 0 と数えないこと。"""
import importlib.util
import os

from eth_abi import encode

P = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools", "scout_batch_comp2pools.py")
spec = importlib.util.spec_from_file_location("comp2pools", P)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


def test_num_ignores_extra_words_and_empty():
    # 代理の契約が 1 語の答えの後ろに 0 を付けても、1 語目だけを数にする（12-26 の EasyFi の現金が 1e158 に見えた）
    assert m.num((123).to_bytes(32, "big") + b"\0" * 64) == 123
    assert m.num(b"") is None


def test_text_and_markets():
    assert m.text(encode(["string"], ["eUSDT"])) == "eUSDT"
    assert m.text(b"MKR".ljust(32, b"\0")) == "MKR"
    a = "0x" + "11" * 20
    assert m.markets(encode(["address[]"], [[a]])) == [a]
    assert m.markets(b"") == []


def test_usd_unknown_is_none():
    assert m.usd(None, 10**18) is None
    assert m.usd(10**6, None) is None
    assert m.usd(5 * 10**6, 10**30) == 5.0


def test_accrue_topics():
    import sys
    sys.path.insert(0, os.path.dirname(P))
    import scout_batch_newmarkets as n
    assert n.topic(n.ACCRUE["accrue4"]).startswith("0x4dec04e7")
