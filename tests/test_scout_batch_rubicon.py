import importlib.util
import pathlib

spec = importlib.util.spec_from_file_location("scout_batch_rubicon", pathlib.Path(__file__).resolve().parents[1] / "tools" / "scout_batch_rubicon.py")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


def test_price_gap_sign():
    # 2,322.40 USDC.e で 0.11 WBTC を買う注文：BTC 20,000 ドルならまたぐ、50,000 ドルならまたがない
    assert m.price_gap(2322_400000, 11_000000, 6, 8, 1, 20000) > 0
    assert m.price_gap(2322_400000, 11_000000, 6, 8, 1, 50000) < 0
