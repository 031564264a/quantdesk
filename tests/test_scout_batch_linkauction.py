"""tools/scout_batch_linkauction.py の読み取り（RPC なし）。"""
import importlib.util
import os

P = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools", "scout_batch_linkauction.py")
spec = importlib.util.spec_from_file_location("linkauction", P)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


def test_selector_and_arguments():
    method, (tx, block) = m.need_call(5000 * 10**6, 26700152)
    assert method == "eth_call" and block == hex(26700152)
    assert tx["data"].startswith("0xc195bf81") and tx["to"] == m.AUCTION


def test_need_is_second_word_of_the_refusal():
    need = 632124863390017582714
    data = "0x6b733cfb" + f"{1:064x}" + f"{need:064x}"
    assert m.need_of({"error": {"code": 3, "data": data}}) == need


def test_need_is_none_when_auction_is_closed():
    assert m.need_of({"error": {"code": 3, "data": "0x8cb5c85b" + "0" * 64}}) is None
    assert m.need_of({"error": "budget_exhausted"}) is None
    assert m.need_of({"result": "0x"}) is None


def test_quote_reads_first_word():
    assert m.quote_of({"result": "0x" + f"{7:064x}" + f"{9:064x}"}) == 7
    assert m.quote_of({"error": {"code": 3}}) is None
