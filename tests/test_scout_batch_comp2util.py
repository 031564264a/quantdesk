"""tools/scout_batch_comp2util.py：答えの並べ方（RPC は呼ばない）。"""
import importlib.util
from pathlib import Path

p = Path(__file__).resolve().parents[1] / "tools" / "scout_batch_comp2util.py"
spec = importlib.util.spec_from_file_location("scout_batch_comp2util", p)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


def w(n):
    return "0x" + hex(n)[2:].rjust(64, "0")


def s(text):
    b = text.encode()
    return "0x" + (32).to_bytes(32, "big").hex() + len(b).to_bytes(32, "big").hex() + b.ljust(32, b"\0").hex()


def test_calls_are_four_per_market():
    c = m.calls_for([["0xc", "0x" + "ab" * 20, "0x" + "cd" * 20]])
    assert len(c) == 4
    assert c[2]["params"][0]["data"].startswith("0xfc57d4df") and c[2]["params"][0]["data"].endswith("ab" * 20)


def test_table_flags_empty_cash_and_unreadable():
    markets = [["0xc", "0xm1", "0xo"], ["0xc", "0xm2", "0xo"], ["0xc", "0xm3", "0xo"]]
    calls = [
        {"result": w(6_000_000 * 10**6)}, {"result": w(555)}, {"result": w(10**30)}, {"result": s("mUSDC")},
        {"result": w(100 * 10**18)}, {"result": w(50 * 10**18)}, {"result": w(2000 * 10**18)}, {"result": s("mWETH")},
        {"error": {"code": 3}}, {"result": w(1)}, {}, {},
    ]
    rows = m.table("base", markets, calls)
    assert rows[0]["empty"] and rows[0]["sym"] == "mUSDC" and round(rows[0]["usd"]) == 6_000_000
    assert not rows[1]["empty"] and round(rows[1]["usd"]) == 200_000
    assert rows[2]["ok"] is False


def test_short_answer_is_unreadable_not_zero():
    rows = m.table("base", [["0xc", "0xm1", "0xo"]], [])
    assert rows == [{"chain": "base", "comp": "0xc", "market": "0xm1", "ok": False}]
