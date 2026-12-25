"""tools/scout_batch_pubsel.py の集計（呼び出し先 × 関数）。RPC・git は呼ばない。"""
import importlib.util
import os

P = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools", "scout_batch_pubsel.py")
spec = importlib.util.spec_from_file_location("scout_batch_pubsel", P)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


def _h(i, fr, to="0xaa", sel="0x11", net=10.0, gas=1.0, chain="base"):
    return {"t": 1798000000 + i * 90000, "chain": chain, "tx": "0x%064x" % i, "from": fr, "to": to, "sel": sel,
            "net_usd": net, "gas_usd": gas, "block": i}


def test_group_keeps_public_function_with_many_senders():
    rows = [_h(i, "0x%02x" % (i % 5)) for i in range(12)]
    out = m.group(rows, min_senders=4, min_usd=50)
    assert len(out) == 1
    r = out[0]
    assert (r["n"], r["senders"]) == (12, 5)
    assert abs(r["pnl"] - 108.0) < 1e-9 and r["pos"] == 1.0


def test_group_drops_private_bot_small_and_outliers():
    one_sender = [_h(i, "0x01", to="0xbb") for i in range(20)]            # 送り主 1 者＝自分の bot
    small = [_h(100 + i, "0x%02x" % (i % 6), to="0xcc", net=1.5) for i in range(12)]   # 合計 6 ドル
    wild = [_h(200 + i, "0x%02x" % (i % 6), to="0xdd", net=9999.0) for i in range(12)]  # 外れ値だけ
    assert m.group(one_sender + small + wild, min_senders=4, min_usd=50) == []
