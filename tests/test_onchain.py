import math

from quantdesk.onchain.amm import Pool
from quantdesk.onchain.arb import optimal_input, route_out, scan
from quantdesk.onchain.liquidation import Asset, LiqParams, Position, best_liquidation, health_factor


def two_pools(skew=1.02):
    a = Pool("a", "WETH", "USDC", 1000, 3_000_000, 0.003)
    b = Pool("b", "WETH", "USDC", 1000, 3_000_000 * skew, 0.003)
    return a, b


def test_amm_constant_product_after_swap():
    p = Pool("p", "A", "B", 100.0, 100.0, 0.0)
    k = p.r0 * p.r1
    p.swap("A", 10)
    assert math.isclose(p.r0 * p.r1, k)


def test_no_arb_when_prices_equal():
    a, b = two_pools(1.0)
    assert scan([a, b], "WETH", 0.0, 0.0) == []


def test_arb_found_and_optimal_is_interior():
    a, b = two_pools(1.02)  # b の方が ETH 高い → a で買って b で売る
    opps = scan([a, b], "WETH", 0.0, 0.0)
    assert opps and opps[0].gross > 0
    o = opps[0]
    pools = {"a": a, "b": b}
    route = [pools[i] for i in o.path]
    f = lambda x: route_out(route, o.tokens, x) - x  # noqa: E731
    assert f(o.amount_in) >= f(o.amount_in * 0.8) and f(o.amount_in) >= f(o.amount_in * 1.2)


def test_gas_kills_small_arb():
    a, b = two_pools(1.007)  # 往復手数料0.6%をわずかに超える歪み
    assert scan([a, b], "WETH", 0.0, 0.0)
    assert scan([a, b], "WETH", 10.0, 0.0) == []


def test_liquidation_only_below_hf1_and_profitable():
    eth = Asset("WETH", 3000, 0.83, 0.05, 0.10)
    usdc = Asset("USDC", 1, 0.0, 0.0)
    pos = Position("u", {"WETH": 1.0}, {"USDC": 2400})
    assets = {"WETH": eth, "USDC": usdc}
    assert health_factor(pos, assets) > 1
    assert best_liquidation(pos, assets, LiqParams()) is None
    eth.price = 2800  # HF = 2800*0.83/2400 = 0.968
    o = best_liquidation(pos, assets, LiqParams())
    assert o is not None and o.net_before_bid > 0
    assert math.isclose(o.repay_usd, 1200.0)   # HF 0.95〜1 はクローズファクター50%
    eth.price = 2600                             # HF 0.90 < 0.95 → 全額清算可
    o = best_liquidation(pos, assets, LiqParams())
    assert math.isclose(o.repay_usd, 2400.0)
