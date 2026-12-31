"""12-22：本番に出た作り手の単位は paper の列で呼ぶが、中継では本番の次に優先する。ただの paper は今までどおり後回し。"""
import json

from quantdesk.agentdesk import rpc_relay as rr
from quantdesk.agentdesk.rpc_relay import Provider, Router


def _router(rps=10, lanes=("live", "paper", "research")):
    return Router([Provider("n", ["base"], "http://x", rps, 10**9, list(lanes))], clock=lambda: 100.0, sleep=lambda s: None, max_waits=2)


def test_only_deployed_units_and_only_reads_move(tmp_path, monkeypatch):
    f = tmp_path / "ai_deployed.json"
    f.write_text(json.dumps({"fb_a": {"base": "0x1"}, "fb_gone": {}}))
    monkeypatch.setattr(rr, "DEPLOYED_FILE", str(f))
    monkeypatch.setattr(rr, "_DEPLOYED", {"at": -1e18, "units": frozenset()})
    assert rr.effective_lane("paper", "fb_a", "eth_call") == "unit"
    assert rr.effective_lane("paper", "fb_a", "eth_sendRawTransaction") == "paper"
    assert rr.effective_lane("paper", "fb_gone", "eth_call") == "paper" and rr.effective_lane("paper", "fb_b", "eth_call") == "paper"
    assert rr.effective_lane("research", "fb_a", "eth_call") == "research" and rr.effective_lane("live", "fb_a", "eth_call") == "live"
    for u in rr.MEASURE_UNITS:                                            # 契約を置く前に、置いた後と同じ列で速さを測る単位。送信の命令と、ほかの列は移さない
        assert [rr.effective_lane(a, u, b) for a, b in (("paper", "eth_call"), ("paper", "eth_sendRawTransaction"), ("research", "eth_call"), ("live", "eth_call"))] == ["unit", "paper", "research", "live"]
    f.write_text("broken")
    rr._DEPLOYED["at"] = -1e18
    assert rr.effective_lane("paper", "fb_a", "eth_call") == "unit"      # 読めない時は前のまま
    assert "unit" not in rr.LANE_RANK                                     # 外から直接は選べない


def test_unit_uses_the_full_window_while_paper_is_held_back():
    r = _router()
    r.live_seen["base"] = 99.0
    r.providers[0].window.extend([100.0] * 7)
    assert r.pick("paper", "base") is None and r.pick("unit", "base") is not None
    r.providers[0].window.clear()
    r.unit_waiting["base"] = 1
    assert r.pick("paper", "base") is None and r.pick("unit", "base") is not None
    r.live_waiting["base"] = 1
    assert r.pick("unit", "base") is None and r.pick("live", "base") is not None    # 清算の本番 bot が先


def test_unit_can_use_paper_only_nodes_and_leaves_no_waiting_mark():
    assert _router(lanes=("paper",)).pick("unit", "base") is not None and _router(lanes=("research",)).pick("unit", "base") is None
    r = _router(rps=1)
    r.providers[0].window.append(100.0)
    assert "error" in r.call("unit", "base", "eth_call", [{}, "latest"], None, fresh=True)
    assert r.unit_waiting["base"] == 0 and r.live_waiting["base"] == 0 and r.rps_wait_by["unit:base"] > 0
