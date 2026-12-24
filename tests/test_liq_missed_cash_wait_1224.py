"""12-24 稼ぎ手：割れていても担保の市場に現金が無い清算（Compound v2 型）を「長く残っていた機会」に数えない。
見本は Sei の Takara（0x64982256eb8128bb54fbe0c765f6647f861c9203c0030e61c123923ce58f84fd）：60 秒前の現金は 22 最小単位。"""
import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def unit(monkeypatch, cash, seen=None):
    pytest.importorskip("eth_abi")
    sp = importlib.util.spec_from_file_location("u_liq_missed_cash", ROOT / "bots/u_liq_missed/unit.py")
    m = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m)

    def call(chain, to, data, block="latest"):
        if seen is not None:
            seen.append((to, data, block))
        return cash.to_bytes(32, "big")
    monkeypatch.setattr(m, "call", call)
    monkeypatch.setattr(m, "ctoken_underlying", lambda *a: "0xusdt0")
    monkeypatch.setattr(m, "decimals", lambda *a: 6)
    monkeypatch.setattr(m, "llama_usd", lambda *a: 1.0)
    return m


def ev(**k):
    return {"kind": "comp2", "chain": "sei", "c_coll": "0xa82a", "block": 1000, "debt_usd": 9400.0, "net_usd": 937.0, "slow": True, "bucket": ">300s"} | k


def test_empty_market_is_not_catchable(monkeypatch):
    seen = []
    m = unit(monkeypatch, 22, seen)
    e = ev()
    m.cash_gate(e, 0.4, {})
    assert e["bucket"] == "cash_wait" and not m.catchable(e) and e["cash_before_usd"] == 0.0
    assert seen == [("0xa82a", m.sel("getCash()"), 850)]      # 60 秒前（0.4 秒のチェーンで 150 ブロック前）
    m.cash_gate(ev(slow=False), 0.4, {})
    m.cash_gate(ev(kind="aave"), 0.4, {})
    assert len(seen) == 1                                     # 遅くない当たり・ほかの型では読まない


def test_market_with_cash_stays_catchable(monkeypatch):
    m = unit(monkeypatch, 5000 * 10 ** 6)
    e = ev()
    m.cash_gate(e, 0.4, {})
    assert e["bucket"] == ">300s" and m.catchable(e) and e["cash_before_usd"] == 5000.0
