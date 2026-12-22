"""12-22 オーナー指示「Polygon と Arbitrum の RPC の待ちも直して」：本番の提供元を足し、毎秒の窓を本番に残し、待ちを細かく刻む。"""
import importlib.util
from pathlib import Path

import yaml

from quantdesk.agentdesk.rpc_relay import Provider, Router

ROOT = Path(__file__).resolve().parents[1]


def test_config_gives_live_solid_nodes_with_reserved_share():
    ps = {p["name"]: p for p in yaml.safe_load((ROOT / "config/agentdesk.yaml").read_text(encoding="utf-8"))["rpc"]["providers"]}
    for n in ("arb_publicnode", "drpc_arbitrum", "drpc_polygon", "polygon_public"):
        assert "live" in ps[n]["lanes"] and ps[n]["live_share"] == 0.4
    assert "live" in ps["arb_public"]["lanes"]


def test_live_share_keeps_room_for_live_even_when_slowed():
    p = Provider("polygon_public", ["polygon"], "http://x", 10, 10**9, ["live", "paper"], live_share=0.4)
    r = Router([p], clock=lambda: 100.0)
    p.window.extend([100.0] * 6)
    assert r.pick("paper", "polygon") is None and r.pick("live", "polygon") is p
    p.window.clear()
    p.rate_now = 3.0                       # 断られて遅くなっているときも 1 つは残す
    p.window.extend([100.0] * 2)
    assert r.pick("paper", "polygon") is None and r.pick("live", "polygon") is p


def _wait(lane):
    t, slept = [100.0], []
    p = Provider("n", ["polygon"], "http://x", 1, 10**9, ["live", "paper"])
    p.window.append(100.0)

    def sleep(s):
        slept.append(s)
        t[0] += s
    r = Router([p], clock=lambda: t[0], sleep=sleep, max_waits=50)
    res = r.call(lane, "polygon", "eth_call", [{}, "latest"], lambda q, b: ({"result": "0x1"}, 1.0), fresh=True)
    assert res == {"result": "0x1"}
    return slept, r.rps_wait_by[f"{lane}:polygon"], t[0] - 100


def test_live_waits_in_small_steps_and_counts_the_same_unit():
    s, n, took = _wait("live")
    assert set(s) == {0.05} and took < 1.11 and n == -(-len(s) // 4)
    s, n, took = _wait("paper")
    assert set(s) == {0.2} and n == len(s)


def test_live_total_wait_limit_unchanged():
    slept = []
    p = Provider("n", ["polygon"], "http://x", 1, 10**9, ["live", "paper"])
    p.window.append(100.0)
    r = Router([p], clock=lambda: 100.0, sleep=slept.append, max_waits=3)
    assert "error" in r.call("live", "polygon", "eth_call", [{}, "latest"], None, fresh=True)
    assert abs(sum(slept) - 0.6) < 1e-9


def test_paper_twin_polls_slower_only_where_live_runs(monkeypatch):
    spec = importlib.util.spec_from_file_location("lfl2_wait", ROOT / "live/bots/liq_flash_l2/bot.py")
    b = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(b)

    class X:
        watch, c = {"0x1": 1}, {"block_sec": 0.25}
    b.TAG.v = "latest"
    for mode, n, want in (("dryrun", "arbitrum", 1.0), ("dryrun", "polygon@x", 1.0), ("dryrun", "optimism", 0.2), ("send", "arbitrum", 0.2)):
        monkeypatch.setattr(b, "MODE", mode)
        X.n = n
        assert b.Chain.poll_sec(X) == want, (mode, n)
