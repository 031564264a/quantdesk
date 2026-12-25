"""12-26（earner-pc）：残ったトークンに市場の値段が無い清算を、利益に数えない。
見本は Base の Morpho の 0xf76e76e30d442d5392ba95c82923c2aed756b74cf5c2418e7719edd25f000198（自作のトークン 94,050 枚。8,557,868 ドルと数えていた）。"""
import importlib.util
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
TOK = "0x78d1ec04bae839bb0d2f7653ecf32b1578558b07"


def unit():
    pytest.importorskip("eth_abi")
    sp = importlib.util.spec_from_file_location("u_liq_missed_1226", ROOT / "bots/u_liq_missed/unit.py")
    m = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m)
    return m


def ev(net, kept_usd, tx, bucket=">300s", **more):
    route = {"contract": "0x" + "15" * 20, "flash": [{"by": "morpho", "lender": "0x" + "bb" * 20}], "swaps": [], "kept": {TOK: "94050000000000000000000"}, "paid": {}}
    return {"src": "morpho_base", "chain": "base", "kind": "morpho", "addr": "0x" + "bb" * 20, "t": time.time() - 60, "tx": tx, "log_index": "0x1", "block": 75089199,
            "liquidator": "0x" + "15" * 20, "net_usd": net, "bonus_usd": net, "bucket": bucket, "slow": bucket != "same_block", "route": route, "kept_usd": kept_usd, **more}


def test_unpriced_profit_is_kept_apart():
    m = unit()
    s = m.summarize([ev(8557868.4314, None, "0x01"), ev(1247849.6, None, "0x02", "same_block"), ev(12.5, 12.0, "0x03")], time.time())["morpho_base"]
    assert s["net_pos_usd"] == 12.5 and s["max_net_usd"] == 12.5 and s["slow_catchable_net_usd"] == 12.5 and s["slow_catchable"] == 1
    assert s["unpriced"] == 2 and s["unpriced_net_usd"] == pytest.approx(9805718.03, abs=0.01) and s["count"] == 3
    assert s["evidence"][0]["tx"] == "0x03" and [e["unpriced"] for e in s["evidence"]] == [False, True, True]      # 本物が先頭、偽の値段は後ろ


def test_real_and_small_ones_are_unchanged():
    m = unit()
    assert not m.unpriced(ev(100.0, 98.0, "0x1")) and not m.unpriced(ev(4.9, None, "0x2"))      # 値段が読めた・小口
    e = ev(100.0, None, "0x3")
    e.pop("kept_usd")
    assert not m.unpriced(e)                                                                     # まだ調べていないものは決めつけない
    assert not m.unpriced({"net_usd": 100.0, "kept_usd": None})                                  # 受領書が無い
    assert m.unpriced(ev(100.0, None, "0x4")) and not m.catchable(ev(100.0, None, "0x4"))
