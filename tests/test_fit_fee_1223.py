"""12-23：基本料金が高い時の Arbitrum。上限に収まるまで maxFeePerGas を下げ、次のブロックに入れる下限は割らない。"""
import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "live" / "bots" / "liq_flash_l2"))
from live import ai_live  # noqa: E402

spec = importlib.util.spec_from_file_location("lf2_bot_fit", ROOT / "live" / "bots" / "liq_flash_l2" / "bot.py")
bot = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bot)
G, ETH = 10 ** 9, 1457.0


@pytest.mark.parametrize("m", [ai_live, bot])
def test_fit_fee(m):
    base, gas = int(1.2 * G), 900_000
    floor = base * 9 // 8
    assert m.fit_fee(2 * base, floor, 100_000, ETH, 2) == 2 * base                       # 収まっていれば触らない
    f = m.fit_fee(2 * base, floor, gas, ETH, 2)
    assert floor <= f < 2 * base and gas * f / 1e18 * ETH <= 2                          # 2 倍なら 3.15 ドルで見送りだった
    assert m.fit_fee(2 * base, floor, gas, ETH, 1) == 2 * base                          # 下限を割るなら元のまま（後で見送る）
    assert m.fit_fee(2 * base, floor, gas, ETH, 2, 648_730_534_399_586) == 2 * base     # 今の残高では足りない
    f = m.fit_fee(2 * base, floor, gas, ETH, 2, 1_300_000_000_000_000)
    assert floor <= f and gas * f <= 1_300_000_000_000_000
    assert m.fit_fee(7, 1, 0, ETH, 2) == 7 and m.fit_fee(7, 1, 5, 0, 2) == 7


def test_limits_file_and_timed_cap():
    lim = ai_live.load_limits()
    assert lim["max_gas_gwei"]["arbitrum"] == 3 and lim["x_per_tx_usd"] <= lim["n_daily_loss_usd"] == 20 and lim["X_total_at_risk_usd"] == 150
    assert ai_live.timed_cap(lim) == 1 and ai_live.timed_cap({"x_per_tx_usd": 0.5, "n_daily_loss_usd": 2}) == 0.5 and ai_live.timed_cap({}) == 0


def test_daily_cap_still_stops():
    class L:
        def loss_today(self):
            return 18.5
    assert bot.preflight(1.6, ai_live.load_limits(), L(), "arbitrum", 2 * G, G) == "daily_loss_limit"
    assert bot.preflight(1.4, ai_live.load_limits(), L(), "arbitrum", 2 * G, G) is None
