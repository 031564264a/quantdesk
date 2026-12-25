import os
import sys

import pytest

pytest.importorskip("eth_abi")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
import scout_batch_comp2price as c  # noqa: E402


def row(comp, sym, price, borrow=10.0, cash=10.0):
    return {"chain": "x", "comp": comp, "sym": sym, "price": price, "borrow": borrow, "cash": cash}


def test_names_are_joined():
    assert c.name("WETH") == c.name("ETH") == "ETH"
    assert c.name("WBTC") == c.name("BTCB") == "BTC"


def test_only_the_off_market_is_flagged():
    rows = [row(str(i), "WETH", 1500.0) for i in range(3)] + [row("old", "ETH", 2500.0), row("dust", "ETH", 2500.0, 0.01, 0.0)]
    out = c.flag(rows, 0.1, 200)
    assert [r["comp"] for r in out] == ["old"]


def test_missing_price_is_flagged_not_dropped():
    rows = [row(str(i), "WETH", 1500.0) for i in range(3)] + [row("none", "WETH", None)]
    assert [r["comp"] for r in c.flag(rows, 0.1, 200)] == ["none"]
