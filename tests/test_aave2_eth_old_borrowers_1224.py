"""fb_liq_aave2_eth：プールの始まりまでさかのぼり、返し終わった人・塵を外し、健全度 1.1 以下だけを毎回読む（前は 4,000 人で切り、毎回全員を読んでいた）。"""
import importlib.util
import pathlib

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
E18 = 10 ** 18


def A(n):
    return "0x" + f"{n:040x}"


@pytest.fixture
def u(monkeypatch):
    spec = importlib.util.spec_from_file_location("a2eth", ROOT / "bots" / "fb_liq_aave2_eth" / "unit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def chain(u, monkeypatch, accts):
    """accts：借り手 → (借入 ETH, 健全度)。None は読めない人。"""
    asked = []

    def multi(calls):
        who = ["0x" + bytes(c[1])[-20:].hex() for c in calls]
        asked.append(who)
        out = []
        for b in who:
            v = accts.get(b, (0, 0))
            out.append((False, b"") if v is None else (True, b"".join(int(x).to_bytes(32, "big") for x in (0, v[0] * E18, 0, 0, 0, v[1] * E18))))
        return out
    monkeypatch.setattr(u, "multicall", multi)
    return asked


def test_keeps_only_live_debt_and_reads_near_every_run(u, monkeypatch):
    accts = {A(1): (1, 0.98), A(2): (2, 1.05), A(3): (3, 2.0), A(4): (0, 0), A(5): (0.001, 1.01), A(6): None}
    asked = chain(u, monkeypatch, accts)
    monkeypatch.setattr(u, "REST_PER_RUN", 0)
    st = {"unit": E18, "base_usd": 1500.0, "borrowers": {A(i): 0 for i in range(1, 7)}}
    assert [b for b, _, _ in u.unhealthy(st)] == [A(1)]
    assert set(st["borrowers"]) == {A(1), A(2), A(3), A(6)}            # 返し終わった人と塵（1.5 ドル）は外す。読めなかった人は残す
    assert st["read_stats"]["debt_total_usd"] == 9000.0 and st["read_stats"]["debt_healthy_usd"] == 7500.0
    accts[A(2)] = (2, 0.99)
    assert [b for b, _, _ in u.unhealthy(st)] == [A(2), A(1)]           # 1.1 以下の人は毎回読むので、すぐ気づく
    assert sorted(asked[1]) == [A(1), A(2), A(6)]


def test_rest_rotates_over_everyone(u, monkeypatch):
    accts = {A(i): (1, 2.0) for i in range(1, 8)}
    asked = chain(u, monkeypatch, accts)
    monkeypatch.setattr(u, "REST_PER_RUN", 3)
    st = {"unit": E18, "base_usd": 1500.0, "borrowers": {b: 0 for b in accts}}
    for _ in range(4):
        u.unhealthy(st)
    assert {b for a in asked[1:] for b in a} == set(accts)


def test_without_a_price_only_zero_debt_is_dropped(u, monkeypatch):
    chain(u, monkeypatch, {A(1): (0.000001, 1.5), A(2): (0, 0)})
    st = {"unit": E18, "borrowers": {A(1): 0, A(2): 0}}
    u.unhealthy(st)
    assert set(st["borrowers"]) == {A(1)}


def test_back_scan_continues_below_the_old_floor(u, monkeypatch):
    asked = []

    def logs(frm, to, topics=None, timeout=30):
        asked.append((frm, to, topics))
        return [{"topics": [u.T_BORROW_V2, "0x" + "0" * 64, "0x" + A(frm)[2:].rjust(64, "0")], "data": "0x", "blockNumber": hex(frm)}]
    monkeypatch.setattr(u, "get_logs", logs)
    st = {"borrowers": {A(9): 5}, "fwd": 26_000_000, "back": 25_000_033, "back_floor": 25_000_033}      # 動いている単位の 12-24 の記憶
    u.scan(st, 26_000_001, {})
    assert st["back_floor"] == u.BACK_FLOOR and asked == []
    u.scan_back(st, {})
    assert len(asked) == u.BACK_CHUNKS and asked[0][:2] == (25_000_033 - u.LOG_CHUNK, 25_000_032)
    assert all(a[1] == b[0] - 1 for b, a in zip(asked, asked[1:]))       # 抜けも重なりも無い
    assert len(st["borrowers"]) == 1 + len(u.SEED_USERS) + u.BACK_CHUNKS and u.T_REPAY_V2 not in asked[0][2]
    st["back"] = u.BACK_FLOOR
    asked.clear()
    u.scan_back(st, {})
    assert asked == []                                                  # 下限で止まる


def test_back_scan_waits_for_unread_borrowers(u, monkeypatch):
    monkeypatch.setattr(u, "get_logs", lambda *a: pytest.fail("読まない"))
    st = {"borrowers": {A(i): 0 for i in range(1, u.UNREAD_MAX + 3)}, "back": 20_000_000, "back_floor": u.BACK_FLOOR}
    res = {}
    u.scan_back(st, res)
    assert res["back_wait"] == 1


def test_back_timeout_narrows_and_retries_the_same_place(u, monkeypatch):
    asked, bad = [], [True]

    def logs(frm, to, topics=None, timeout=30):
        asked.append((frm, to))
        assert timeout == u.BACK_TIMEOUT
        if bad[0]:
            raise RuntimeError("Read timed out.")
        return []
    monkeypatch.setattr(u, "get_logs", logs)
    st, res = {"borrowers": {}, "back": 20_000_000, "back_floor": u.BACK_FLOOR}, {"fail_kind": {}, "errors": 0}
    for _ in range(6):
        u.scan_back(st, res)
    assert st["back"] == 20_000_000 and st["back_chunk"] == u.MIN_CHUNK and asked[1] == (20_000_000 - u.LOG_CHUNK // 2, 19_999_999)
    bad[0] = False
    asked.clear()
    u.scan_back(st, res)
    assert asked[0] == (20_000_000 - u.MIN_CHUNK, 19_999_999) and all(b[1] == a[0] - 1 for a, b in zip(asked, asked[1:]))
    assert st["back_chunk"] > u.MIN_CHUNK
