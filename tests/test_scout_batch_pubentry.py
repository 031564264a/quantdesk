"""tools/scout_batch_pubentry.py の集計（送り主の人数でふるう・同じ取引を 2 回数えない）。"""
import importlib.util, os

spec = importlib.util.spec_from_file_location(
    "pubentry", os.path.join(os.path.dirname(__file__), "..", "tools", "scout_batch_pubentry.py"))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


def _h(i, frm, to="0xAA", sel="0x01", net=1.0, gas=0.1, chain="base", t=86400):
    return {"t": t, "chain": chain, "tx": f"0x{i:064x}", "from": frm, "to": to, "sel": sel, "net_usd": net, "gas_usd": gas}


def test_min_senders_and_dedup():
    rows = [_h(i, f"0x{i:040x}") for i in range(8)] + [_h(0, "0x" + "0" * 40)]  # 最後は同じ取引の重なり
    rows += [_h(100 + i, "0xbb", to="0xCC") for i in range(20)]  # 1 人だけが 20 回＝入口ではない
    out = m.aggregate(rows, 8)
    assert len(out) == 1
    r = out[0]
    assert r["to"] == "0xaa" and r["n"] == 8 and r["senders"] == 8 and r["pos"] == 8
    assert abs(r["net"] - 8.0) < 1e-9 and abs(r["top_share"] - 0.125) < 1e-9


def test_selector_split_and_days():
    rows = [_h(i, f"0x{i:040x}", sel="0x01" if i < 8 else "0x02", t=86400 * (1 + i % 2)) for i in range(12)]
    out = m.aggregate(rows, 8)
    assert [(r["sel"], r["n"], r["days"]) for r in out] == [("0x01", 8, 2)]
