import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import pnl_watch as pw  # noqa: E402


def test_events(tmp_path):
    b = tmp_path / "live" / "bots" / "liq_flash_l2"
    b.mkdir(parents=True)
    (tmp_path / "wiki" / "status").mkdir(parents=True)
    pw.R, pw.OUT = tmp_path, tmp_path / "wiki" / "status" / "pnl.json"
    (b / "ledger.json").write_text(json.dumps({"2026-12-16": {"loss_usd": 0.0, "profit_usd": 0.0, "sent": 0}}))
    r = pw.main(1000)
    assert r["new_events"] == []
    (b / "ledger.json").write_text(json.dumps({"2026-12-16": {"loss_usd": 0.01, "profit_usd": 0.2, "sent": 1}}))
    r = pw.main(2000)
    e = r["new_events"]
    assert len(e) == 1 and e[0]["bot"] == "liq_flash_l2" and e[0]["profit_usd"] == 0.2 and e[0]["sent"] == 1
    assert r["sum"]["profit_usd"] == 0.2 and len(r["events"]) == 1
    assert pw.main(3000)["new_events"] == []


def test_unsold_collateral_is_not_profit():
    """12-22：売れない担保（sUSDX）は、買った額を出ていったお金として数え、評価益は利益に入れない。"""
    book = {"2026-12-17": {"loss_usd": 0.0018, "profit_usd": 0.1315, "sent": 1},
            "held": [{"cost_usd": 3.0, "mark_usd_at_entry": 3.1315}]}
    t = pw.totals(book)
    assert t["unsold_cost_usd"] == 3.0 and abs(t["net_cash_usd"] + 3.0018) < 1e-6 and t["profit_usd"] == 0.1315
    book["held"][0]["sold_weth"] = "1"
    assert pw.totals(book)["unsold_cost_usd"] == 0
