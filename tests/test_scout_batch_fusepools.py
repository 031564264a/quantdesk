"""tools/scout_batch_fusepools.py の計算（RPC は呼ばない）"""
import importlib.util
import os

import pytest

pytest.importorskip("eth_abi")
P = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools", "scout_batch_fusepools.py")
s = importlib.util.spec_from_file_location("fusepools", P)
g = importlib.util.module_from_spec(s)
s.loader.exec_module(g)
E18 = 10 ** 18


def u(*a):
    return True, b"".join(x.to_bytes(32, "big") for x in a)


def test_liquidity():
    assert g.liquidity(u(0, 5, 0)) == (5, 0)
    assert g.liquidity(u(0, 0, 7)) == (0, 7)
    assert g.liquidity(u(1, 0, 7)) is None
    assert g.liquidity((False, b"")) is None
    assert g.liquidity(None) is None


def test_best_pair_close_factor_and_bonus():
    # 担保 10 枚（値段 1）・借金 4 枚（値段 1）：半分の 2 を返して 2.2 を受け取る
    got, pay, j, i = g.best_pair([(10 * E18, 0, E18), (0, 4 * E18, E18)], [(E18, 100 * E18), (E18, 0)], 0.5, 1.1)
    assert (j, i) == (0, 1)
    assert abs(got - 2.2) < 1e-9 and abs(pay - 2.0) < 1e-9


def test_best_pair_capped_by_cash():
    got, _, _, _ = g.best_pair([(10 * E18, 0, E18), (0, 4 * E18, E18)], [(E18, E18 // 2), (E18, 0)], 0.5, 1.1)
    assert abs(got - 0.5) < 1e-9


def test_best_pair_no_debt():
    assert g.best_pair([(10 * E18, 0, E18)], [(E18, E18)], 0.5, 1.1)[0] == 0.0
