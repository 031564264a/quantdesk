import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import live_health as lh  # noqa: E402


def setup(tmp_path, send, dry, exec_=None):
    b = tmp_path / "live" / "bots" / "liq_flash_l2"
    b.mkdir(parents=True)
    (b / "stats_send.json").write_text(json.dumps(send))
    (b / "stats_dryrun.json").write_text(json.dumps(dry))
    st = tmp_path / "wiki" / "status"
    st.mkdir(parents=True)
    if exec_:
        (st / "ai_live_exec.json").write_text(json.dumps(exec_))
    lh.R, lh.LIVE = tmp_path, tmp_path / "live" / "bots"


def test_blind_and_no_seed(tmp_path):
    now = time.time()
    setup(tmp_path, {"updated": now, "base": {"watching": 2}}, {"base": {"watching": 200}},
          {"skipped": {"fb@base": "関数が live.yaml の entry でない"}})
    kinds = {p["kind"] for p in lh.check(now)}
    assert {"blind", "no_seed", "exec_skip"} <= kinds


def test_healthy(tmp_path):
    now = time.time()
    setup(tmp_path, {"updated": now, "base": {"watching": 150, "seeded_from_dryrun": 200}}, {"base": {"watching": 200}})
    assert lh.check(now) == []


def test_stale(tmp_path):
    now = time.time()
    setup(tmp_path, {"updated": now - 3600, "base": {"watching": 150, "seeded_from_dryrun": 1}}, {"base": {"watching": 200}})
    assert [p["kind"] for p in lh.check(now)] == ["stale"]
