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
    assert "live" in lanes["drpc_zksync"]            # 12-22 オーナー指示：表に無いチェーンも本番に使う（0 と書いたチェーンだけ使わない）


def test_the_three_nodes_that_are_counted_together_stay_under_the_limit():
    """12-31：polygon・base・gnosis の publicnode の口は、断りが毎回 3 つ同時に出る（合わせて毎秒 約 27〜28 回）。合計を 24 までに保つ。"""
    ps = {p["name"]: p for p in yaml.safe_load((ROOT / "config/agentdesk.yaml").read_text(encoding="utf-8"))["rpc"]["providers"]}
    assert sum(ps[n]["rps"] for n in ("polygon_public", "base_public", "gnosis_public")) <= 24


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
    assert (sec("dryrun", "arbitrum"), sec("dryrun", "bsc@x"), sec("dryrun", "optimism"), sec("send", "arbitrum")) == (15.0, 15.0, 0.2, 0.2)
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


def test_twin_keeps_the_handoff_but_reads_no_watchers(monkeypatch, tmp_path):
    b = _load("lfl2_twin", "live/bots/liq_flash_l2/bot.py")
    monkeypatch.setattr(b, "HERE", tmp_path)
    monkeypatch.setattr(b, "MODE", "dryrun")
    monkeypatch.setattr(b, "head_of", lambda n: 7)
    b.TAG.v = "latest"
    c = b.Chain.__new__(b.Chain)
    scans = []
    c.n, c.c, c.s = "arbitrum", {"block_sec": 0.25}, {"blocks": 0, "errors": 0}
    c.watch, c.tried, c.wait, c.last_full, c._scan, c.t_gap = ["0x1"], {}, {}, 0, None, []
    c.warm, c.warm_at, c.warm_gap, c._warm, c.inflight, c.batch = [], 0.0, 60, None, {}, None
    c.scan = lambda head: scans.append(head)
    c.read_watch = lambda w: (_ for _ in ()).throw(AssertionError("本番と同じ市場では見張りを読まない"))
    (tmp_path / "stats_send.json").write_text(json.dumps({"updated": time.time(), "arbitrum": {}}))
    b._TWIN[:] = [0.0, {}]
    assert c.tick(None) == 7
    c._scan.join()
    assert scans == [7] and c.s["twin"] is True and c.watch == ["0x1"]      # 一覧作りは続ける
    # 本番が止まれば、また見張る
    (tmp_path / "stats_send.json").write_text(json.dumps({"updated": time.time() - 3600, "arbitrum": {}}))
    b._TWIN[:] = [0.0, {}]
    read = []
    c.read_watch = lambda w: read.append(w) or [(False, b"")]
    c.tick(7)
    assert read == [["0x1"]] and c.s["twin"] is False


def test_fast_aave_small_leaves_live_markets_to_live():
    a, b = _load("fas_wait", "bots/fast_aave_small/bot.py"), _load("lfl2_cov", "live/bots/liq_flash_l2/bot.py")
    live = {**b.CHAINS, **b.load_targets()}
    for n in a.LIVE_COVERED:                    # 本番が見ているのと同じプールだけを外している
        assert a.CHAINS[n]["pool"].lower() == live[n]["pool"].lower(), n
    assert set(a.CHAINS) - a.LIVE_COVERED == {"gnosis", "linea", "sonic", "celo", "mantle", "soneium"}


def test_stopped_twins_are_listed():
    names = [ln.split()[0] for ln in (ROOT / "deploy/stopped.txt").read_text(encoding="utf-8").splitlines() if ln.strip() and not ln.startswith("#")]
    assert {"qd-bot-liq-morpho-dryrun.service", "qd-bot-fast-morpho-base.service"} <= set(names)
    # dryrun は本番に借り手の一覧を渡しているので、本番の liq_flash_l2 が動いている間は止めない（12-26：両方いっしょに止めた）
    assert "qd-bot-liq-flash-dryrun.service" not in names or "qd-live-liq-flash-l2.service" in names
