"""12-23 監査 c で直したところ（moonwell 2 本・benqi・dolomite_bera・euler_hyperevm）。通信なし。"""
import importlib.util
import pathlib

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
B = "0x" + "b0" * 20
E18 = 10 ** 18


def load(name):
    spec = importlib.util.spec_from_file_location("audit_c_" + name, ROOT / "bots" / name / "unit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


@pytest.fixture(scope="module")
def base():
    return load("fb_liq_moonwell_base")


@pytest.fixture(scope="module")
def split():
    return load("fb_liq_moonwell_split_base")


def test_base_seed_list(base):
    rows = base.SEED_DEBTS.split()
    n = len(rows)                                    # 12-30：抜けていた人を足したので、人数は決め打ちにしない（12-23 は 828 人）
    assert n >= 995 and all(len(x) == 46 for x in rows) and len({x[:40] for x in rows}) == n
    known, st = {}, {"markets": {str(i): 1 for i in range(21)}}
    base.apply_seed(st, known)
    assert len(known) == len(st["debt"]) == n and sum(st["debt"].values()) > 13e6
    known.popitem()
    base.apply_seed(st, known)                       # 2 回目は足さない
    assert len(known) == n - 1
    small, st2 = {}, {"markets": {"a": 1}}
    base.apply_seed(st2, small)
    assert small == {} and "seed_n" not in st2


@pytest.mark.parametrize("which", ["base", "split"])
def test_zero_cash_picks_the_biggest_collateral_and_is_marked_capped(which, request):
    """どの担保の市場にも現金が無いとき、いちばん大きい担保を選んで「現金待ち」にできる（前は最初の市場を選んでいた）。"""
    u = request.getfixturevalue(which)
    p6 = 10 ** 30                                    # 6 桁の通貨 1 個 = 1 ドル
    pos = [{"m": "0xd", "bal": 0, "borrow": 100 * 10 ** 6, "rate": E18, "price": p6, "cash": 0},
           {"m": "0xs", "bal": 3 * 10 ** 6, "borrow": 0, "rate": E18, "price": p6, "cash": 0, "cash_now": 0},
           {"m": "0xl", "bal": 90 * 10 ** 6, "borrow": 0, "rate": E18, "price": p6, "cash": 0, "cash_now": 0}]
    pair = u.pick_pair(pos, E18 // 2, 11 * E18 // 10)
    assert pair["m_coll"] == "0xl" and pair["cash_capped"] is True and pair["repay"] == 0


def test_split_release_uses_cash_after_split(split):
    p6, res = 10 ** 30, {}
    st = {"inc": 11 * E18 // 10, "cash_wait": {B: ["0xm", 1_000_000, p6]}, "split_cash": {"0xm": [10, 1_000_000]}}
    skip = {B: 9e9}
    split.release_cash_wait(st, skip, res)
    assert B in skip and res["cash_waiting"] == 1      # 増えていない → 待つ
    st["split_cash"]["0xm"] = [10, 1_200_000]          # 分配の前の現金は 10 のままでも、分配後が増えたら試す
    split.release_cash_wait(st, skip, res)
    assert B not in skip and res["cash_released"] == 1
    st = {"inc": 11 * E18 // 10, "cash_wait": {B: ["0xm", 0, p6]}, "split_cash": {"0xm": [0, 100_000]}}
    skip = {B: 9e9}
    split.release_cash_wait(st, skip, res)
    assert B in skip                                   # 増えても MIN_REPAY_USD の返済に足りなければ待つ


def test_split_seed_list(split):
    rows = split.SEED_HEX.split()                    # 12-30：抜けていた人を足したので、人数は決め打ちにしない（12-23 は 431 人）
    assert len(rows) == len(set(rows)) >= 572 and all(len(x) == 40 and int(x, 16) > 0 for x in rows)


def test_bera_debt_without_exit_is_no_route_not_an_rpc_failure(monkeypatch):
    u = load("fb_liq_dolomite_bera")
    byusd, srusd = "0x688e72142674041f8f6af4c808a4045ca1d6ac82", "0x" + "5a" * 20
    assert byusd not in u.CASH and byusd not in u.EXIT
    monkeypatch.setattr(u, "positions", lambda accts, block="latest": [[(40, byusd, -99 * 10 ** 6, 99 * 10 ** 6), (31, srusd, 87 * E18, 87 * E18)]])
    monkeypatch.setattr(u, "prices", lambda ms, block="latest": {40: 10 ** 30, 31: E18})
    monkeypatch.setattr(u, "multi", lambda calls, block="latest", override=None: [(True, (5 * E18 // 100).to_bytes(32, "big"))])
    row = u.attempt((B, 0), 40, 31, 0.06, 10 ** 9)
    assert row["why"] == "no_route" and row["debt_usd"] == 99.0


def test_hyperevm_small_profit_is_not_killed_by_the_race_gas_price():
    u = load("fb_liq_euler_hyperevm_f9bb")
    # 利益 0.5 ドル・ガス 122 万・HYPE 66.67 ドル：83 gwei では赤字、3 gwei では黒字
    old = u.net_usd(500_000, 6, 1.0, 1_220_000, u.GAS_FLOOR_WEI, 66.67)
    new = u.net_usd(500_000, 6, 1.0, 1_220_000, u.GAS_MIN_WEI, 66.67)
    assert old[1] > 6 and old[2] < 0 and 0.2 < new[1] < 0.3 and new[2] > 0.2
