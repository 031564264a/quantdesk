"""12-22：中継の入れ替えの数秒だけの失敗で「要対応」を出さない。続く失敗・別の失敗は今までどおり知らせる。"""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import live_health as h  # noqa: E402

DOWN = "HTTPConnectionPool(host='127.0.0.1', port=8545): Max retries exceeded with url: /live/ethereum (Caused by NewConnectionError(...))"


@pytest.mark.parametrize("n,err,alert", [(3, DOWN, False), (6, DOWN, True), (3, "cu limit exceeded", True)])
def test_relay_restart_blip(monkeypatch, tmp_path, n, err, alert):
    d = tmp_path / "liq_flash_l2"
    d.mkdir()
    (d / "stats_send.json").write_text(json.dumps({"updated": 10_000, "ethereum": {"watching": 5, "blocks": 153, "errors": 10 + n, "last_error": err}}))
    monkeypatch.setattr(h, "LIVE", tmp_path)
    prev = {"liq_flash_l2@ethereum": {"blocks": 100, "errors": 10, "updated": 9_000, "checked": 9_000}}
    probs, _ = h.check(now=10_010, prev=prev, relay={})
    assert ("rpc_errors" in [p["kind"] for p in probs]) is alert
