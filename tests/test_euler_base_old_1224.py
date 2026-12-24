"""fb_liq_euler_base_c64f：約 23 日より前に借りた人を、EVC の印からさかのぼって足す。"""
import importlib.util
import pathlib

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]


def A(n):
    return "0x" + f"{n:040x}"


@pytest.fixture
def u():
    spec = importlib.util.spec_from_file_location("euler_base_old", ROOT / "bots" / "fb_liq_euler_base_c64f" / "unit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def log(u, acct, vault, on=1, blk=5):
    return {"address": u.EVC, "blockNumber": hex(blk), "data": "0x" + on.to_bytes(32, "big").hex(),
            "topics": [u.T_CONTROLLER, "0x" + acct[2:].rjust(64, "0"), "0x" + vault[2:].rjust(64, "0")]}


def base(**kw):
    return {"accounts": {A(1): [A(50), 70_000_000]}, "active": {}, "back": 62_853_630, "back_floor": 62_853_630, **kw}


def test_adds_live_debt_and_its_vault(u, monkeypatch):
    asked = []

    def rpc(m, p, t=20):
        asked.append((int(p[0]["fromBlock"], 16), int(p[0]["toBlock"], 16)))
        assert p[0]["address"] == u.EVC and p[0]["topics"] == [[u.T_CONTROLLER]]
        return [log(u, A(1), A(51)), log(u, A(2), A(52)), log(u, A(3), A(53)), log(u, A(4), A(54), on=0), log(u, A(5), A(55))] if len(asked) == 1 else []
    liab = {A(52): 9 * 10 ** 18, A(53): 0}
    monkeypatch.setattr(u, "rpc", rpc)
    monkeypatch.setattr(u, "multicall", lambda calls: [(c in liab, (10 ** 19).to_bytes(32, "big") + liab.get(c, 0).to_bytes(32, "big") if c in liab else b"") for c, _ in calls])
    st = base()
    u.scan_old(st, 1000.0)
    assert set(st["accounts"]) == {A(1), A(2)} and st["accounts"][A(1)] == [A(50), 70_000_000]     # 知っている人は上書きしない
    assert st["active"] == {A(52): 0} and st["old"]["found"] == 1
    assert len(asked) == u.OLD_CHUNKS and asked[0] == (62_851_630, 62_853_629)
    assert all(b[1] == a[0] - 1 for a, b in zip(asked, asked[1:])) and st["old"]["at"] == asked[-1][0]
    u.scan_old(st, 1010.0)                 # 30 秒たっていない
    assert len(asked) == u.OLD_CHUNKS


def test_refused_range_is_retried(u, monkeypatch):
    def boom(*a):
        raise RuntimeError("query exceeds max block range")
    monkeypatch.setattr(u, "rpc", boom)
    st = base()
    u.scan_old(st, 1000.0)
    assert st["old"]["at"] == 62_853_630 and st["old"]["chunk"] == u.OLD_CHUNK // 2 and "range" in st["old"]["err"]


def test_waits_for_near_side_and_stops_at_floor(u, monkeypatch):
    monkeypatch.setattr(u, "rpc", lambda *a: pytest.fail("読まない"))
    st = base(back=63_000_000)
    u.scan_old(st, 1000.0)
    assert "old" not in st
    u.scan_old(base(old={"at": u.OLD_FLOOR, "chunk": 2000, "found": 0, "err": None}), 1000.0)
