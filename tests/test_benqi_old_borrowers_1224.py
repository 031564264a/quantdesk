"""fb_liq_benqi_avax：90 日より前に借りたままの人を、報酬の配布のログから拾う。"""
import importlib.util
import pathlib

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]


def A(n):
    return "0x" + f"{n:040x}"


@pytest.fixture
def u():
    spec = importlib.util.spec_from_file_location("benqi_old", ROOT / "bots" / "fb_liq_benqi_avax" / "unit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def log(u, who):
    return {"topics": [u.T_DBR, "0x" + "0" * 64, "0x" + A(99)[2:].rjust(64, "0"), "0x" + who[2:].rjust(64, "0")], "data": "0x"}


def state(u, **kw):
    return {"core": A(7), "back": 95_000_000, "back_floor": 95_000_000, "borrowers": {A(1): 5}, "markets": {}, "oracle": A(8), **kw}


def test_topic_matches_the_chain(u):      # 12-24 に公開ノードが返した本物の印
    assert u.T_DBR == "0xa1b6a046664a0ecf068059f26de56878f8d0e799907ca2e42d9148ccbdc717a7"


def test_adds_only_people_with_debt_and_leaves_no_gap(u, monkeypatch):
    asked, read = [], []

    def rpc(m, p, t=30):
        asked.append((int(p[0]["fromBlock"], 16), int(p[0]["toBlock"], 16)))
        assert m == "eth_getLogs" and p[0]["address"] == A(7) and p[0]["topics"] == [[u.T_DBR]]
        return [log(u, A(1)), log(u, A(2)), log(u, A(3)), log(u, A(3))]
    monkeypatch.setattr(u, "rpc", rpc)
    monkeypatch.setattr(u, "read_debts", lambda st, bs: read.append(list(bs)) or {b: 1000.0 if b == A(2) else 0.0 for b in bs})
    st = state(u)
    u.scan_old(st)
    u.scan_old(st)                                   # 1 分たっていない回は読まない
    assert asked == [(94_990_000, 94_999_999)]
    st["old_t"] = 0
    u.scan_old(st)
    assert asked == [(94_990_000, 94_999_999), (94_980_000, 94_989_999)]
    assert read == [[A(2), A(3)]]                    # 知っている人・さっき借金なしと分かった人は読み直さない
    assert set(st["borrowers"]) == {A(1), A(2)} and st["debt"] == {A(2): 1000.0}
    assert st["old"]["at"] == 94_980_000 and st["old"]["found"] == 1 and st["old"]["found_usd"] == 1000.0


def test_refused_or_partial_reads_are_retried_not_skipped(u, monkeypatch):
    def boom(*a):
        raise RuntimeError("limit exceeded")
    monkeypatch.setattr(u, "rpc", boom)
    st = state(u)
    u.scan_old(st)
    assert st["old"]["at"] == 95_000_000 and st["old"]["chunk"] == u.OLD_CHUNK // 2 and "limit" in st["old"]["err"]
    st["old_t"] = 0
    monkeypatch.setattr(u, "rpc", lambda *a: [log(u, A(2))])
    monkeypatch.setattr(u, "read_debts", lambda st, bs: {})        # 借金が読めなかった
    u.scan_old(st)
    assert st["old"]["at"] == 95_000_000 and A(2) not in st["borrowers"]


def test_waits_for_the_near_side_and_stops_at_the_floor(u, monkeypatch):
    monkeypatch.setattr(u, "rpc", lambda *a: pytest.fail("読まない"))
    st = state(u, back=96_000_000)
    u.scan_old(st)
    assert "old" not in st
    st = state(u, old={"at": u.OLD_FLOOR, "chunk": 10_000, "found": 0, "found_usd": 0.0, "seen": [], "err": None})
    u.scan_old(st)


def test_seed_has_no_duplicates(u):
    s = u.SEED_HEX.split()
    assert len(s) == len(set(s)) and all(len(x) == 40 and int(x, 16) for x in s)


def test_crowded_range_is_finished_over_several_runs(u, monkeypatch):
    """1 回に読むのは OLD_PEOPLE 人まで。残りが居る間は、同じ所にとどまる。"""
    people, read = [A(i) for i in range(100, 100 + u.OLD_PEOPLE + 5)], []
    monkeypatch.setattr(u, "rpc", lambda *a: [log(u, a) for a in people])
    monkeypatch.setattr(u, "read_debts", lambda st, bs: read.append(list(bs)) or {b: 0.0 for b in bs})
    st = state(u)
    u.scan_old(st)
    assert len(read[0]) == u.OLD_PEOPLE and st["old"]["at"] == 95_000_000
    st["old_t"] = 0
    u.scan_old(st)
    assert read[1] == people[u.OLD_PEOPLE:] and st["old"]["at"] == 94_990_000


def test_rests_when_the_same_run_is_already_slow(u, monkeypatch):
    clock, called = [1000.0], []
    monkeypatch.setattr(u.time, "time", lambda: clock[0])
    monkeypatch.setattr(u, "scan_old", lambda st: called.append(1))
    monkeypatch.setattr(u, "refresh_debts", lambda st: clock.__setitem__(0, clock[0] + took[0]))
    monkeypatch.setattr(u, "stored_liquidity", lambda st, bs: {})
    for took, n in (([u.OLD_SLOW_SEC + 1], 0), ([0.5], 1)):
        u.refresh({"borrowers": {}, "heavy": True}, clock[0], {"fail_kind": {}, "errors": 0})
        assert len(called) == n
