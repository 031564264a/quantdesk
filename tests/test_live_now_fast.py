"""12-18：livestatus が 10:09 JST から止まった（毎分の live_now が 50 秒を超えて黙って終わっていたとみられる）。
遅い調査（金庫・DEX のプール）を 30 分に 1 回にし、健康診断を先に書き、所要時間を記録する。ネットに出ない。"""
import importlib.util
import json
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.modules.setdefault("requests", types.ModuleType("requests"))   # 手元に requests が無くても読み込めるように（呼ばない）


def _load(tmp_path):
    s = importlib.util.spec_from_file_location("live_now_t", ROOT / "tools/live_now.py")
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    m.R = tmp_path
    m.OUT = tmp_path / "out" / "live_now.json"
    m.OUT.parent.mkdir(parents=True)
    led = tmp_path / "live" / "bots" / "morpho_hold_base"
    led.mkdir(parents=True)
    (led / "ledger.json").write_text(json.dumps({"held": [{"collateral_token": "0xabc", "market": "0x" + "1" * 64,
                                                          "collateral_amount": "100"}]}))
    return m


def test_slow_checks_are_cached_for_30_minutes(tmp_path):
    m = _load(tmp_path)
    calls = {"vault": 0, "dex": 0, "info": 0, "sell": 0}

    def count(k, v):
        def f(*a):
            calls[k] += 1
            return v
        return f
    m.vault_info, m.dex_pools = count("vault", {"balance": "1"}), count("dex", [])
    m.token_info, m.sell_quote = count("info", {"symbol": "X"}), count("sell", None)
    m._call = lambda *a: (_ for _ in ()).throw(RuntimeError("no rpc"))
    m.holdings(1000.0)
    m.holdings(1000.0)
    assert calls == {"vault": 1, "dex": 1, "info": 1, "sell": 2}      # 売値は毎回、遅い調査は 1 回だけ
    cache = json.loads((m.OUT.parent / "holdings_cache.json").read_text())
    cache["0xabc"]["t"] -= m.SLOW_EVERY_SEC + 1                         # 30 分たったら読み直す
    (m.OUT.parent / "holdings_cache.json").write_text(json.dumps(cache))
    m.holdings(1000.0)
    assert calls["vault"] == 2


def test_main_writes_health_first_and_records_timing(tmp_path):
    m = _load(tmp_path)
    order = []
    m.health_now = lambda: order.append("health") or {"ok": True}
    m.bots = lambda: order.append("bots") or []
    m.balances = lambda: order.append("balances") or {}
    m.holdings = lambda eth: order.append("holdings") or {}
    m.diag = lambda: {}
    m.main()
    assert order[0] == "health"
    rep = json.loads(m.OUT.read_text())
    assert set(rep["took_sec"]) >= {"health", "bots", "balances", "holdings", "diag", "total"}
