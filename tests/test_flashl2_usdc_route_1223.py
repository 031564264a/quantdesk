"""本番の liq_flash_l2：USDC を挟む 2 段の道が、USDC の番地を持つべきチェーンの全部の市場で試されること（12-23）。"""
import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
D = ROOT / "live" / "bots" / "liq_flash_l2"
spec = importlib.util.spec_from_file_location("flashl2_usdc_1223", D / "bot.py")
bot = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bot)
CFG = json.loads((D / "targets.json").read_text(encoding="utf-8"))
WAVAX, USDT_AVAX, USDC_AVAX = "0xB31f66AA3C1e785363F0875A1B74E27b85FD66c7", "0x9702230A8Ea53601f5cD2dc00fDBc13d4dF4A8c7", "0xB97EF9Ef8734C71904D8002F8b6Bc66Dd9c48a6E"


def test_wavax_to_usdt_goes_through_usdc_on_avalanche():
    rs = bot.routes(WAVAX, USDT_AVAX, CFG["avalanche"], "avalanche")
    mids = [p.hex()[46:86] for n, p in rs if n.startswith("hop")]
    assert len(rs) == 4 + 6 and set(mids) == {USDC_AVAX[2:].lower()}                  # WAVAX が担保なので、挟むのは USDC だけ
    assert len({p for _, p in rs}) == len(rs)


@pytest.mark.parametrize("name", [n for n in CFG if n.split("@")[0] in ("avalanche", "ethereum", "optimism", "polygon", "arbitrum", "base")])
def test_every_market_has_the_usdc_hop_and_usdc_is_cash(name):
    chain, usdc = name.split("@")[0], (CFG[name].get("usdc") or bot.USDC[name.split("@")[0]])
    assert usdc.lower() in bot.CASH_TOKENS[chain]                                      # 換金できるお金の表にある本物の USDC と同じ番地
    a, b = "0x" + "11" * 20, "0x" + "22" * 20
    rs = bot.routes(a, b, CFG[name], name)
    assert len(rs) == 4 + 6 + 6 and sum(p.hex()[46:86] == usdc[2:].lower() for n, p in rs if n.startswith("hop")) == 6
    assert not any(p.hex()[46:86] == usdc[2:].lower() for n, p in bot.routes(usdc, b, CFG[name], name) if n.startswith("hop"))


def test_usdt_hop_only_for_dai_on_polygon():
    weth, usdc, dai, usdt = "0x7ceB23fD6bC0adD59E62ac25578270cFf1b9f619", bot.USDC["polygon"], "0x8f3Cf7ad23Cd3CaDbD9735AFf958023239c6A063", "0xc2132D05D31c914a87C6611C10748AEb04B58e8F"
    for a, b in ((weth, dai), (dai, usdc)):
        rs = bot.usdt_routes(a, b, "polygon")
        assert len(rs) == 6 and all(p.hex()[46:86] == usdt[2:].lower() and n.startswith("hop:usdt:") for n, p in rs)
        assert not {p for _, p in rs} & {p for _, p in bot.routes(a, b, {"wnative": bot.WETH_MID["polygon"]}, "polygon")}
    assert bot.usdt_routes(weth, usdc, "polygon") == bot.usdt_routes(usdt, dai, "polygon") == bot.usdt_routes(dai, dai, "polygon") == []
    assert bot.usdt_routes(weth, dai, "arbitrum") == [] and bot.USDT_ONLY["polygon"] in bot.CASH_TOKENS["polygon"] and bot.USDT_MID["polygon"] in bot.CASH_TOKENS["polygon"]
