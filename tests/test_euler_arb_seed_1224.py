"""fb_liq_euler_arb_0a1e：29 日より前に借りた人と、その金庫も見張る。"""
import importlib.util
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("euler_arb_seed", ROOT / "bots" / "fb_liq_euler_arb_0a1e" / "unit.py")
u = importlib.util.module_from_spec(spec)
spec.loader.exec_module(u)
BIG = "0x6afb8d3f6d4a34e9cb2f217317f4dc8e05aa673b"


def test_seed_is_clean():
    who = [a for x in u.SEED_ACCOUNTS.values() for a in x.split()]
    assert len(who) == len(set(who)) > 90 and all(len(a) == 40 and int(a, 16) for a in who)
    assert all(v == v.lower() and len(v) == 42 for v in u.SEED_ACCOUNTS) and BIG in u.SEED_ACCOUNTS


def test_running_unit_gets_the_seed_once_and_keeps_newer_moves(monkeypatch):
    monkeypatch.setattr(u, "get_logs", lambda a, b: [])
    first = "0x" + u.SEED_ACCOUNTS[BIG].split()[0]
    st = {"accounts": {first: ["0x" + "11" * 20, 530_000_000]}, "active": {}, "fwd": 536_000_000, "back": 524_299_482, "back_floor": 524_299_482}
    u.scan(st, 536_000_100, {"fail_kind": {}, "errors": 0}, 0)
    assert st["accounts"][first] == ["0x" + "11" * 20, 530_000_000]        # ログで見た新しい金庫のまま
    assert BIG in st["active"] and len(st["accounts"]) >= 90
    second = "0x" + u.SEED_ACCOUNTS[BIG].split()[1]
    st["accounts"].pop(second)                                             # 返し終わって外れた人
    u.scan(st, 536_000_200, {"fail_kind": {}, "errors": 0}, 0)
    assert second not in st["accounts"]                                    # 入れ直さない


def test_seeded_vault_is_checked_for_health(monkeypatch):
    monkeypatch.setattr(u, "get_logs", lambda a, b: [])
    st = {"fwd": 536_000_000, "back": 524_299_482, "back_floor": 524_299_482}
    u.scan(st, 536_000_100, {"fail_kind": {}, "errors": 0}, 0)
    monkeypatch.setattr(u, "multicall", lambda calls: [(True, (90).to_bytes(32, "big") + (100).to_bytes(32, "big"))] * len(calls))
    bad, watched = u.unhealthy(st)
    assert watched >= 90 and BIG in {v for _, v, _, _ in bad}
