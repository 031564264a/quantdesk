"""12-20 オーナー指示「利益が出ない要因を全て修正して」：清算の本番 bot の見張り方と、中継の接続の使い回し・時間の記録。"""
import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def _bot():
    pytest.importorskip("eth_abi")
    sp = importlib.util.spec_from_file_location("liq_flash_l2_1220", ROOT / "live/bots/liq_flash_l2/bot.py")
    m = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m)
    return m


def test_big_debts_are_watched_and_zombies_are_not():
    b = _bot()
    assert b.DEBT_MAX >= 1_000_000          # 借入 35,247・16,596 ドル（24 時間の利益の 98%）が見張りに入る
    assert b.is_zombie(0, 8400)             # 担保 0（arbitrum 0x0451…）
    assert b.is_zombie(8194 * 10 ** 8, 5)   # 清算の閾値 0.05%（polygon 0x3360…）
    assert not b.is_zombie(39493 * 10 ** 8, 8960)


def test_watch_order_is_nearest_to_one_first():
    b = _bot()
    got = [u for u, _ in b.watch_order([("zombie_like", 0.0068), ("soon", 1.0038), ("now", 0.995), ("far", 1.049)])]
    assert got == ["soon", "now", "far", "zombie_like"]


def test_relay_reuses_connections_and_falls_back(monkeypatch):
    import requests
    from quantdesk.agentdesk import rpc_relay as rr

    class Resp:
        status_code = 200
        def raise_for_status(self): pass
        def json(self): return {"result": "0x1"}

    class P:
        def resolved_url(self): return "https://example.invalid/rpc"
    calls = []

    class S:
        def post(self, url, **k):
            calls.append("session")
            raise requests.ConnectionError("stale")
    monkeypatch.setattr(rr, "_SESSION", S())
    monkeypatch.setattr(requests, "post", lambda url, **k: calls.append("plain") or Resp())
    body, ms = rr.http_send(P(), {"method": "eth_chainId"})
    assert body == {"result": "0x1"} and calls == ["session", "session", "plain"]   # 12-24：切れていた接続は、まず置き場の中で張り直す。それも駄目なら前と同じ requests
    monkeypatch.setenv("QD_RELAY_KEEPALIVE", "0")
    calls.clear()
    rr.http_send(P(), {"method": "eth_chainId"})
    assert calls == ["plain"]                                            # スイッチで元の動きに戻せる


def test_relay_records_time_spent_inside():
    from quantdesk.agentdesk import rpc_relay as rr
    rr.HANDLER_MS.clear()
    rr.note_handler_ms("live", 300.0)
    rr.note_handler_ms("live", 2700.0)
    assert rr.handler_ms_stats()["live"] == {"n": 2, "avg_ms": 1500.0, "max_ms": 2700.0, "over_2s": 1}
