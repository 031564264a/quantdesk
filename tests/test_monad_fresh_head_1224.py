"""12-24：できたばかりのブロックが空で返っても、遅れたノードと取り違えない（fb_liq_morpho_monad・fb_liq_euler_monad）。"""
import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


@pytest.mark.parametrize("unit", ["fb_liq_morpho_monad", "fb_liq_euler_monad"])
@pytest.mark.parametrize("behind", [0, 1, 10])
def test_new_block_not_served_yet(unit, behind, monkeypatch):
    sp = importlib.util.spec_from_file_location(unit + "_t", ROOT / "bots" / unit / "unit.py")
    m = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m)
    tip, now = 133_443_177, 1_798_071_922

    def rpc(method, params, timeout=20):
        if method == "eth_blockNumber":
            return hex(tip)
        n = int(params[0], 16)
        return {"timestamp": hex(now - (tip - n))} if n <= tip - behind else None
    monkeypatch.setattr(m, "rpc", rpc)
    monkeypatch.setattr(m.time, "sleep", lambda s: None)
    head, age = m.fresh_head(now)
    assert head == tip and age <= m.HEAD_MAX_AGE_SEC


@pytest.mark.parametrize("unit", ["fb_liq_morpho_monad", "fb_liq_euler_monad"])
def test_really_old_node_is_still_refused(unit, monkeypatch):
    sp = importlib.util.spec_from_file_location(unit + "_t", ROOT / "bots" / unit / "unit.py")
    m = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m)
    monkeypatch.setattr(m, "rpc", lambda method, params, timeout=20: hex(127_544_189) if method == "eth_blockNumber" else {"timestamp": hex(1_000)})
    monkeypatch.setattr(m.time, "sleep", lambda s: None)
    assert m.fresh_head(1_798_071_922)[1] > m.HEAD_MAX_AGE_SEC
