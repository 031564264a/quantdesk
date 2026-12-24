"""bots/fb_follow_measure_bsc：更新のすぐ後ろか・勝者が公開の口に見えたかの数え方。"""
import importlib.util
import json
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def load():
    sp = importlib.util.spec_from_file_location("fm_bsc", ROOT / "bots/fb_follow_measure_bsc/unit.py")
    m = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m)
    return m


def test_read_only_and_feed_is_configured():
    s = (ROOT / "bots/fb_follow_measure_bsc/unit.py").read_text(encoding="utf-8")
    for bad in ("sendRawTransaction", "qd_sendPrivate", "/live/", "intents"):
        assert bad not in s
    assert not (ROOT / "bots/fb_follow_measure_bsc/live").exists()
    feeds = yaml.safe_load((ROOT / "config/agentdesk.yaml").read_text(encoding="utf-8"))["rpc"]["pending_feeds"]
    bsc = [f for f in feeds if f["chain"] == "bsc"]
    assert len(bsc) == 1 and bsc[0]["selectors"] == ["0x6fadcf72"] and all(u.startswith("wss://") for u in bsc[0]["urls"])
    assert [f for f in feeds if f["chain"] == "polygon"]          # Polygon の受け口は残す


def test_judge():
    u = load()
    assert u.judge(2, [(5, "0xa")], {}) == {"kind": "no_update"}
    assert u.judge(6, [(1, "0xa"), (5, "0xb"), (9, "0xc")], {"0xb": 1.0}) == {"kind": "behind_update", "gap": 1, "update": "0xb", "update_seen": True}


def test_step_counts_public_private_and_unknown(monkeypatch):
    u = load()
    liqs = [("0xl1", "0xb1", 2), ("0xl1", "0xb1", 2), ("0xl2", "0xb2", 7), ("0xl3", "0xb3", 4), ("0xl4", "0xb4", 0)]
    ups = {"0xb1": [(1, "0xu1")], "0xb2": [(3, "0xu2")], "0xb3": [(3, "0xu3")], "0xb4": [(1, "0xu4")]}
    seen = {"0xu1": 10.0, "0xl1": 10.25, "0xu2": 20.0}              # l1 公開・l2 見えず・b3 は受け口が更新も覚えていない

    def rpc(m, p, timeout=15):
        if m == "qd_pendingTx":
            return {"seq": 5, "now": 0, "txs": [{}, {}]}
        if m == "eth_blockNumber":
            return hex(1000)
        if m == "qd_seenAt":
            return {h: seen[h] for h in p[0] if h in seen}
        if "blockHash" in p[0]:
            return [{"transactionIndex": hex(i), "transactionHash": h} for i, h in ups[p[0]["blockHash"]]]
        assert p[0]["address"] == u.POOLS and p[0]["topics"] == [u.T_LIQ]
        return [{"transactionHash": t, "blockHash": b, "transactionIndex": hex(i), "blockNumber": "0x1", "address": u.POOLS[0]} for t, b, i in liqs]

    monkeypatch.setattr(u, "rpc", rpc)
    st = {}
    r = u.step(st)
    c = r["cum"]
    assert r["errors"] == 0 and r["positive"] == 0 and r["opportunities"] == 4
    assert (c["updates_seen"], c["liqs"], c["no_update"], c["behind_update"], c["gap1"], c["update_seen"], c["winner_public"], c["winner_private"]) == (2, 4, 1, 3, 2, 2, 1, 1)
    assert r["recent"][0]["winner_after_ms"] == 250
    json.dumps(st)
    st["next"] = 1
    assert u.step(st)["cum"]["skipped_blocks"] > 0
