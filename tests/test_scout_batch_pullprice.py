"""tools/scout_batch_pullprice.py：値段の更新を呼ぶと動く係の見分け（RPC は呼ばない）。"""
import importlib.util
import pathlib

P = pathlib.Path(__file__).resolve().parents[1] / "tools" / "scout_batch_pullprice.py"
spec = importlib.util.spec_from_file_location("pullprice", P)
M = importlib.util.module_from_spec(spec)
spec.loader.exec_module(M)


def test_moved():
    assert M.moved(100, 100) is None and M.moved(None, 5) is None and M.moved(0, 5) is None
    assert M.moved(100000, 100001) is None  # 丸めの差は数えない
    assert abs(M.moved(68841, 44873) + 0.3482) < 0.001


def test_raw_selector_kept():
    assert M.sel("0x207c64fb") == "207c64fb"
    assert M.sel("getAllMarkets()") == "b0772d0b"


def test_probe_reads_before_and_after(monkeypatch):
    """束の前と後ろの値段を、同じ市場どうしで比べる。"""
    a, b = "0x" + "11" * 20, "0x" + "22" * 20

    def fake(chain, subs):
        n = [0]
        out = []
        for t, d in subs:
            if d.startswith(M.V.SEL_UPRICE):
                n[0] += 1
                v = {1: 10, 2: 20, 3: 10, 4: 15}[n[0]]
                out.append((True, v.to_bytes(32, "big")))
            else:
                out.append((False, b""))
        return out

    monkeypatch.setattr(M.V, "multicall", fake)
    px, lost = M.probe("x", "0x" + "33" * 20, M.V.SEL_UPRICE, [(a, None), (b, None)], {})
    assert px == {a: (10, 10), b: (20, 15)} and lost == 0


def test_probe_counts_lost(monkeypatch):
    monkeypatch.setattr(M.V, "multicall", lambda c, s: [None] * len(s))
    assert M.probe("x", "0x" + "33" * 20, M.V.SEL_UPRICE, [("0x" + "11" * 20, None)], {}) == ({}, 1)
