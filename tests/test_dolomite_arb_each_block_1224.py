"""fb_liq_dolomite_arb：毎ブロック試すのは割れそうな口座だけ。上の口座は回の最初のブロックで必ず試す。"""
import importlib.util
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("dolo_arb", ROOT / "bots" / "fb_liq_dolomite_arb" / "unit.py")
u = importlib.util.module_from_spec(spec)
spec.loader.exec_module(u)


def row(n, ratio=None):
    r = [["0x" + f"{n:040x}", str(n)], 1, 2]
    return r if ratio is None else r + [ratio]


def key(n):
    return "0x" + f"{n:040x}" + ":" + str(n)


def test_far_accounts_only_on_the_first_block():
    hot = [row(1, 1.1), row(2, 1.4), row(3, 1.45), row(4)]       # 4 は前の版が覚えた形（比が無い）
    ids = lambda xs: [a[1] for a, *_ in xs]  # noqa: E731
    assert ids(u.due_now(hot, set(), True)) == ["1", "2", "3", "4"]
    assert ids(u.due_now(hot, set(), False)) == ["1", "4"]
    assert ids(u.due_now(hot, {key(3)}, False)) == ["1", "3", "4"]      # いま割れている口座は続けて見る


def test_open_far_account_is_not_marked_gone(monkeypatch):
    asked = []

    def probe(items, block="latest"):
        asked.append([a[1] for a, *_ in items])
        return [i for i in items if i[0][1] == "3"]
    monkeypatch.setattr(u, "probe", probe)
    monkeypatch.setattr(u, "rpc", lambda *a, **k: "0x1")
    monkeypatch.setattr(u, "attempt", lambda *a, **k: {"why": "no_route"})
    st = {"hot": [row(1, 1.1), row(2, 1.4), row(3, 1.45)], "episodes": [{"key": key(3), "block": 9, "net_usd": 1.0}]}
    res = {"eth_usd": 1.0, "opportunities": 0, "errors": 0, "fail_kind": {}}
    u.once(st, res, 10, full=True)
    u.once(st, res, 11, full=False)
    assert asked == [["1", "2", "3"], ["1", "3"]]
    assert "gone_block" not in st["episodes"][0] and st["open_keys"] == [key(3)]


def test_warm_stores_the_ratio(monkeypatch):
    monkeypatch.setattr(u, "values", lambda accts, block="latest": [(130.0, 100.0) for _ in accts])
    monkeypatch.setattr(u, "positions", lambda accts, block="latest": [[(2, "0xaa", True, 10 ** 18)] for _ in accts])
    monkeypatch.setattr(u, "prices", lambda ms, block="latest": {2: 5 * 10 ** 18})        # 担保 5 ドル
    monkeypatch.setattr(u, "pick_pairs", lambda p, px: [(1, 2)])
    st = {"accts": {key(1): 0}}
    u.warm(st, {})
    assert st["hot"] == [[["0x" + f"{1:040x}", "1"], 1, 2, 1.3]]
