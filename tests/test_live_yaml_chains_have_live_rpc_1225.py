"""12-25：robinhood に本番用（live）の読み取り口があること。
robinhood は公開ノードが 1 つだけで、config/agentdesk.yaml に paper・research だけで書いてあったため、
config/public_rpcs.json からの自動の追加（live つき）が「同じ URL」として飛ばされ、live が 0 だった
（送る係が「no capacity for lane live」で止まり、審査済みの 2 単位が置けなかった）。
ほかのチェーンの公開の口はサーバーにある一覧（config/public_rpcs.json）から足されるので、ここでは見られない。"""
from pathlib import Path

import yaml

from quantdesk.agentdesk import rpc_relay as rr

ROOT = Path(__file__).resolve().parents[1]


def _live_chains(monkeypatch):
    monkeypatch.setenv("QD_RELAY_KEYED", "0")      # 鍵付きの口は確かめに行かない
    cfg = yaml.safe_load((ROOT / "config" / "agentdesk.yaml").read_text(encoding="utf-8"))
    return {c for p in rr.build_router(cfg).providers if "live" in p.lanes for c in p.chains}


def test_robinhood_has_live(monkeypatch):
    assert "robinhood" in _live_chains(monkeypatch)
