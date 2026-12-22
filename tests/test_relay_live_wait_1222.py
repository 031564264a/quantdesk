"""12-22 オーナー指示「Polygon と Arbitrum の RPC の待ちも直して」：本番の提供元を足し、毎秒の窓を本番に残し、待ちを細かく刻む。"""
import importlib.util
import json
import time
from pathlib import Path

import yaml

from quantdesk.agentdesk.rpc_relay import Provider, Router

ROOT = Path(__file__).resolve().parents[1]


def test_live_has_solid_nodes_on_every_live_chain(monkeypatch):
    from quantdesk.agentdesk import rpc_relay as rr
    ps = {p["name"]: p for p in yaml.safe_load((ROOT / "config/agentdesk.yaml").read_text(encoding="utf-8"))["rpc"]["providers"]}
    for n in ("arb_publicnode", "arb_public", "polygon_public", "eth_public", "base_public"):
        assert "live" in ps[n]["lanes"], n
    monkeypatch.setenv("QD_RELAY_KEYED", "0")
    for c in ("ETHEREUM", "BASE", "BSC", "ARBITRUM", "ZKSYNC"):
        monkeypatch.setenv(f"DRPC_{c}_URL", f"http://drpc/{c}")
    r = rr.build_router(yaml.safe_load((ROOT / "config/agentdesk.yaml").read_text(encoding="utf-8")))
    lanes = {p.name: p.lanes for p in r.providers}
    for c in ("ethereum", "base", "bsc", "arbitrum"):
        assert "live" in lanes[f"drpc_{c}"]
    assert "live" not in lanes["drpc_zksync"]        # 本番で送れないチェーンは今までどおり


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


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    b = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(b)
    return b


def test_paper_twin_polls_slower_only_while_live_runs(monkeypatch, tmp_path):
    b = _load("lfl2_wait", "live/bots/liq_flash_l2/bot.py")

    class X:
        watch, c = {"0x1": 1}, {"block_sec": 0.25}
    b.TAG.v = "latest"
    monkeypatch.setattr(b, "HERE", tmp_path)

    def sec(mode, n):
        monkeypatch.setattr(b, "MODE", mode)
        b._TWIN[:] = [0.0, {}]
        X.n = n
        return b.Chain.poll_sec(X)
    assert sec("dryrun", "arbitrum") == 0.2                                # 本番の記録が無い
    f = tmp_path / "stats_send.json"
    f.write_text(json.dumps({"updated": time.time(), "arbitrum": {}, "bsc@x": {}}))
    assert (sec("dryrun", "arbitrum"), sec("dryrun", "bsc@x"), sec("dryrun", "optimism"), sec("send", "arbitrum")) == (1.0, 1.0, 0.2, 0.2)
    f.write_text(json.dumps({"updated": time.time() - 3600, "arbitrum": {}}))
    assert sec("dryrun", "arbitrum") == 0.2                                # 本番が止まれば元の速さ


def test_morpho_twin(monkeypatch, tmp_path):
    b = _load("lmb_wait", "live/bots/liq_morpho_base/bot.py")
    monkeypatch.setattr(b, "HERE", tmp_path)

    def on(mode):
        monkeypatch.setattr(b, "MODE", mode)
        b._TWIN[:] = [0.0, False]
        return b.live_twin()
    assert on("dryrun") is False
    (tmp_path / "stats_send.json").write_text(json.dumps({"updated": time.time()}))
    assert on("dryrun") is True and on("send") is False
