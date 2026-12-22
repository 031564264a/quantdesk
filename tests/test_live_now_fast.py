"""12-18：livestatus が 10:09 JST から止まった（毎分の live_now が 50 秒を超えて黙って終わっていたとみられる）。
遅い調査（金庫・DEX のプール）を 30 分に 1 回にし、健康診断を先に書き、所要時間を記録する。ネットに出ない。"""
import importlib.util
import json
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
try:
    import requests  # noqa: F401
except ImportError:   # 手元に requests が無くても読み込めるように（呼ばない）。本物があるときは差し替えない（ほかのテストを壊さない）
    sys.modules["requests"] = types.ModuleType("requests")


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
    for k in ("t", "t_info", "t_vault", "t_dex_pools"):                  # 30 分たったら読み直す（12-19：調査ごとに時刻を持つ）
        cache["0xabc"][k] -= m.SLOW_EVERY_SEC + 1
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
    assert "health" in order
    rep = json.loads(m.OUT.read_text())
    assert set(rep["took_sec"]) >= {"health", "bots", "balances", "holdings", "diag", "total"}
    assert rep["health"] == {"ok": True}


def test_slow_health_does_not_block_write(tmp_path):
    """12-18 P66：健康診断や残高が遅くても、上限の時間で見切って live_now.json を必ず書く"""
    import time as _t
    m = _load(tmp_path)
    m.TOTAL_SEC = 1
    m.health_now = lambda: _t.sleep(30) or {"ok": True}
    m.bots = lambda: []
    m.balances = lambda: _t.sleep(30) or {}
    m.holdings = lambda eth, out=None: {}
    m.diag = lambda: {}
    t0 = _t.time()
    m.main()
    assert _t.time() - t0 < 14            # 残高 10 秒の見切り＋α（50 秒の打ち切りより十分前）
    rep = json.loads(m.OUT.read_text())
    # 12-20：時間切れの印 {"timeout_sec": ...} を残高の表に出さない（チェーン名として表示されていた）。前回の値が無ければ空
    assert rep["balances"] == {}
    assert rep["health"]["problems"][0]["kind"] == "timeout"
    assert str(rep["took_sec"]["balances"]).startswith("timeout")


def test_trading_view_leaves_out_deploys_and_susdx_bot(tmp_path):
    m = _load(tmp_path)
    books = {"morpho_hold_base": {"2026-12-17": {"profit_usd": 0.13, "loss_usd": 0.002, "sent": 1}},
             "ai_live": {"2026-12-19": {"profit_usd": 0.02, "loss_usd": 0.5, "sent": 1, "deploys": 4},
                         "2026-12-20": {"profit_usd": 0.03, "loss_usd": 0.011, "sent": 1, "deploys": 0}}}
    t = m.trading_view(books, [{"gas_usd": 0.01}, {"gas_usd": 0.014}])
    assert round(t["total"]["profit_usd"], 4) == 0.05 and round(t["total"]["loss_usd"], 4) == 0.023 and t["total"]["sent"] == 2
    ev = m.shown_events([{"bot": "morpho_hold_base", "sent": 1}, {"bot": "ai_live", "sent": 0, "deploys": 3, "loss_usd": 1},
                         {"bot": "ai_live", "sent": 1, "deploys": 1, "loss_usd": 0.04}], 0.012)
    assert ev == [{"bot": "ai_live", "sent": 1, "loss_usd": 0.012}]


def test_limits_view_reads_the_real_file(tmp_path):
    m = _load(tmp_path)
    v = m.limits_view((ROOT / "live/limits.yaml").read_text(encoding="utf-8"))
    assert v["x_per_tx_usd"] > 0 and "base" in v["chains"]
