"""12-24 14:00 paper-judge：fluid_poly のログは 10 番地ずつ聞く・savax の古いログは断られたら幅も狭める。"""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _unit(name):
    sp = importlib.util.spec_from_file_location(name + "_1400", ROOT / "bots" / name / "unit.py")
    m = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m)
    return m


def _fluid(monkeypatch, bad=None):
    m, asked = _unit("fb_liq_fluid_poly"), []

    def rpc(method, params, timeout=20):
        a = params[0]["address"]
        if len(a) > 10:
            raise m.RpcError({"code": -32602, "message": "A maximum of 10 addresses is allowed."})
        asked.append(a)
        if len(asked) == bad:
            raise m.RpcError({"code": -32005, "message": "no capacity for lane paper"})
        return []
    monkeypatch.setattr(m, "rpc", rpc)
    st = {"vaults": [("0x%040x" % i,) for i in range(23)], "fwd": 1000}
    res = {"errors": 0, "fail_kind": {}, "error_detail": []}
    m.study(st, res, 1200, 2000.0)
    return m, st, res, asked


def test_fluid_logs_are_asked_ten_addresses_at_a_time(monkeypatch):
    m, st, res, asked = _fluid(monkeypatch)
    assert [len(a) for a in asked] == [10, 10, 3] and sum(asked, []) == [v[0] for v in st["vaults"]]
    assert res["errors"] == 0 and st["fwd"] == 1200 - m.LOG_LAG + 1


def test_fluid_range_is_not_skipped_when_one_part_is_refused(monkeypatch):
    _, st, res, asked = _fluid(monkeypatch, bad=2)
    assert len(asked) == 2 and st["fwd"] == 1000 and res["errors"] == 1


def test_savax_narrows_old_reads_after_refusals(monkeypatch):
    m, clock, spans = _unit("fb_liq_aave4_savax_avax"), [1_800_000_000.0], []
    monkeypatch.setattr(m.time, "time", lambda: clock[0])

    def logs(frm, to):
        if to >= 102_000_000:
            return []
        spans.append(to - frm + 1)
        raise m.RpcError({"code": -32005, "message": "no capacity for lane paper"})
    monkeypatch.setattr(m, "get_logs", logs)
    st = {"fwd": 103_000_000, "back": 102_000_000, "back_floor": 90_300_000, "seed_n": m.seed_id() if hasattr(m, "seed_id") else len(m.SEED_HEX), "chunk": 2500}
    for _ in range(5):
        m.scan(st, 103_000_100, {"errors": 0, "fail_kind": {}, "error_detail": [], "fail_by_kind": {}})
        clock[0] += m.BACK_REST_SEC + 1
    assert spans == [2500, 1250, 625, 500, 500] and st["back"] == 102_000_000


def test_units_that_pay_the_builder_from_profit_are_reviewed_and_private():
    """12-24 オーナー決定：利益の一部を作り手に払う契約を本番に出してよい。Midnight だけ先に置き、残りはプラスを待つ。"""
    import json
    import live.ai_live as al
    none = {"totals": {"positive_verified": 0}, "latest": {}}
    reviewed = json.loads((ROOT / "live" / "ai_reviewed.json").read_text(encoding="utf-8"))
    for unit in ("fb_liq_midnight_bid_eth", "fb_keeper_fxusd_bid_eth", "fb_redeem_etherfi_eth"):
        src = (ROOT / "bots" / unit / "live" / "Contract.sol").read_text(encoding="utf-8")
        assert unit in reviewed and not al.changed_after_review(unit, src) and al.PRIVATE[unit] == "ethereum"
        assert al.plus_seen(unit, "ethereum", none) is (unit == "fb_liq_midnight_bid_eth")
    assert "fb_liq_monolith_eth" not in reviewed
