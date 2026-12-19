import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import live_health as lh  # noqa: E402


def setup(tmp_path, send, dry, exec_=None):
    b = tmp_path / "live" / "bots" / "liq_flash_l2"
    b.mkdir(parents=True, exist_ok=True)
    (b / "stats_send.json").write_text(json.dumps(send))
    (b / "stats_dryrun.json").write_text(json.dumps(dry))
    st = tmp_path / "wiki" / "status"
    st.mkdir(parents=True, exist_ok=True)
    if exec_:
        (st / "ai_live_exec.json").write_text(json.dumps(exec_))
    lh.R, lh.LIVE = tmp_path, tmp_path / "live" / "bots"


OKRELAY = {"providers": [], "usage": {}, "denied": {"live": 0}}


def kinds(p):
    return {x["kind"] for x in p}


def test_blind_and_no_seed(tmp_path):
    now = time.time()
    setup(tmp_path, {"updated": now, "base": {"watching": 2}}, {"base": {"watching": 200}},
          {"skipped": {"fb@base": "関数が live.yaml の entry でない"}})
    probs, _ = lh.check(now, {}, OKRELAY)
    assert {"blind", "no_seed", "exec_skip"} <= kinds(probs)


def test_healthy(tmp_path):
    now = time.time()
    setup(tmp_path, {"updated": now, "base": {"watching": 150, "seeded_from_dryrun": 200}}, {"base": {"watching": 200}})
    assert lh.check(now, {}, OKRELAY)[0] == []


def test_stale_and_relay_down(tmp_path):
    now = time.time()
    setup(tmp_path, {"updated": now - 3600, "base": {"watching": 150, "seeded_from_dryrun": 1}}, {"base": {"watching": 200}})
    # 12-19：中継が答えないのが 1 回目なら知らせない（再起動中）。2 回続いたら知らせる
    probs, cur = lh.check(now, {}, None)
    assert kinds(probs) == {"stale"} and cur["_relay_down"] == 1
    assert kinds(lh.check(now, cur, None)[0]) == {"stale", "relay_down"}


def test_stalled_and_rpc_errors(tmp_path):
    now = time.time()
    setup(tmp_path, {"updated": now, "base": {"watching": 150, "seeded_from_dryrun": 1, "blocks": 100, "errors": 0},
                     "arbitrum": {"watching": 150, "seeded_from_dryrun": 1, "blocks": 1000, "errors": 50}}, {})
    prev = {"liq_flash_l2@base": {"blocks": 100, "errors": 0, "updated": now - 60},
            "liq_flash_l2@arbitrum": {"blocks": 500, "errors": 10, "updated": now - 60}}
    probs, cur = lh.check(now, prev, OKRELAY)
    assert {(p["chain"], p["kind"]) for p in probs} == {("base", "stalled"), ("arbitrum", "rpc_errors")}
    assert cur["liq_flash_l2@arbitrum"]["blocks"] == 1000


def test_stalled_needs_window(tmp_path):
    # 12-20 P106：前回の基準が 1 分前なら比べず、基準を持ち越す。10 分たてば比べる
    now = time.time()
    setup(tmp_path, {"updated": now, "base": {"watching": 150, "seeded_from_dryrun": 1, "blocks": 100, "errors": 0}}, {})
    base = {"blocks": 100, "errors": 0, "updated": now - 120, "checked": now - 60}
    probs, cur = lh.check(now, {"liq_flash_l2@base": base}, OKRELAY)
    assert probs == [] and cur["liq_flash_l2@base"] == base
    base["checked"] = now - 700
    probs, cur = lh.check(now, {"liq_flash_l2@base": base}, OKRELAY)
    assert kinds(probs) == {"stalled"} and cur["liq_flash_l2@base"]["checked"] == now


def test_relay_quota_and_denied(tmp_path):
    now = time.time()
    setup(tmp_path, {"updated": now, "base": {"watching": 150, "seeded_from_dryrun": 1}}, {})
    rs = {"providers": [{"name": "alchemy_base", "remaining": 0.1}, {"name": "x", "remaining": 0.01}],
          "usage": {"live:alchemy_base": 5, "paper:x": 3}, "denied": {"live": 12}}
    probs, _ = lh.check(now, {"_relay_denied_live": 10}, rs)
    assert kinds(probs) == {"quota_low", "live_denied"} and len(probs) == 2


def test_seed_stale(tmp_path):
    import os
    now = time.time()
    setup(tmp_path, {"updated": now, "polygon": {"watching": 50, "seeded_from_dryrun": 38}}, {})
    wf = tmp_path / "live" / "bots" / "liq_flash_l2" / "watch_polygon.json"
    wf.write_text("{}")
    os.utime(wf, (now - 7200, now - 7200))
    assert kinds(lh.check(now, {}, OKRELAY)[0]) == {"seed_stale"}
