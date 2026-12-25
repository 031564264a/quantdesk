"""tools/scout_batch_everyblock.py の数え方（RPC は呼ばない）。"""
import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("eb", Path(__file__).resolve().parents[1] / "tools" / "scout_batch_everyblock.py")
eb = importlib.util.module_from_spec(spec)
spec.loader.exec_module(eb)


def tx(to, price, sender="0x1", data="0xaabbccdd00"):
    return {"to": to, "gasPrice": hex(price), "from": sender, "input": data, "hash": "0xh"}


def block(n, first, price):
    rest = [tx(f"0xOther{n}{i}", 10, f"0x{i}") for i in range(20)]
    return {"number": hex(n), "transactions": [tx(first, price)] + rest}


def test_repeated_head_target_is_found_once_per_block():
    rows = eb.rank([block(n, "0xMint", 900) for n in range(4)])
    assert rows[0][:4] == ("0xmint", "0xaabbccdd", 4, 1)
    assert rows[0][4] == 90
    assert len(rows) == 1          # ほかの宛先は 1 回ずつなので出ない


def test_system_and_creation_txs_are_ignored():
    b = {"number": "0x1", "transactions": [tx("0xSys", 0), tx(None, 50), tx("0xA", 10), tx("0xB", 10)]}
    assert {r[0] for r in eb.rank([b], min_blocks=1)} == {"0xa", "0xb"}


def test_late_cheap_tx_is_not_counted():
    b = {"number": "0x1", "transactions": [tx(f"0x{i}", 10) for i in range(8)]}
    assert "0x7" not in {r[0] for r in eb.rank([b], min_blocks=1)}
    assert "0x0" in {r[0] for r in eb.rank([b], min_blocks=1)}
