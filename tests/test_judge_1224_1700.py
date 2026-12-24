"""12-24 17:00 paper-judge：fluid_poly のログの読みが遅れから戻る・途中から続きを読む。savax の借り手の追加。審査した 2 単位。"""
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _unit(name):
    sp = importlib.util.spec_from_file_location(name + "_1700", ROOT / "bots" / name / "unit.py")
    m = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m)
    return m


def _res():
    return {"errors": 0, "fail_kind": {}, "error_detail": []}


def _setup(monkeypatch, bad=()):
    m, asked, clock = _unit("fb_liq_fluid_poly"), [], [1_800_000_000.0]
    monkeypatch.setattr(m.time, "time", lambda: clock[0])

    def rpc(method, params, timeout=20):
        p = params[0]
        asked.append((len(p["address"]), int(p["fromBlock"], 16), int(p["toBlock"], 16)))
        if len(asked) in bad:
            raise m.RpcError({"code": -32005, "message": "no capacity for lane paper"})
        return []
    monkeypatch.setattr(m, "rpc", rpc)
    return m, asked, clock, {"vaults": [("0x%040x" % i,) for i in range(23)]}


def test_fluid_jumps_to_the_head_when_far_behind(monkeypatch):
    m, asked, _, st = _setup(monkeypatch)
    st["fwd"] = 1000
    res = _res()
    m.study(st, res, 9005, 2000.0)
    assert {a[1:] for a in asked} == {(8900, 9000)} and st["fwd"] == 9001
    assert res["log"] == {"lag": 100, "skipped": 7900}


def test_fluid_does_not_jump_when_only_a_little_behind(monkeypatch):
    m, asked, _, st = _setup(monkeypatch)
    st["fwd"] = 1000
    m.study(st, _res(), 1000 + m.LOG_MAX_LAG + m.LOG_LAG, 2000.0)
    assert asked[0][1] == 1000 and "log_skipped" not in st


def test_fluid_continues_from_the_refused_part(monkeypatch):
    m, asked, clock, st = _setup(monkeypatch, bad=(2,))
    st["fwd"] = 1000
    m.study(st, _res(), 1200, 2000.0)
    assert st["fwd"] == 1000 and st["log_part"]["i"] == 10
    m.study(st, _res(), 1230, 2000.0)                      # 休みの間は聞かない
    assert len(asked) == 2
    clock[0] += m.LOG_REST_SEC + 1
    m.study(st, _res(), 1250, 2000.0)                      # 残りの番地だけを、同じ範囲で聞く
    assert [a[0] for a in asked] == [10, 10, 10, 3] and {a[1:] for a in asked} == {(1000, 1195)}
    assert st["fwd"] == 1196 and "log_part" not in st
    json.dumps(st)


def test_fluid_keeps_the_logs_read_before_a_refusal(monkeypatch):
    m, asked, clock, st = _setup(monkeypatch)
    st["fwd"], st["first_block"] = 1000, 1
    vault = st["vaults"][0][0]
    log = {"address": vault, "blockNumber": hex(1100), "transactionHash": "0x1", "data": "0x" + "0" * 256}
    n = []

    def rpc(method, params, timeout=20):
        n.append(1)
        if len(n) == 2:
            raise m.RpcError({"code": -32005, "message": "no capacity for lane paper"})
        return [log] if len(n) == 1 else []
    monkeypatch.setattr(m, "rpc", rpc)
    monkeypatch.setattr(m, "look", lambda vs, block="latest": [])
    m.study(st, _res(), 1200, 2000.0)
    assert not st.get("takes")
    clock[0] += m.LOG_REST_SEC + 1
    m.study(st, _res(), 1200, 2000.0)
    assert [t["block"] for t in st["takes"]] == [1100] and st["race_cum"]["lost_race"] == 1


def test_savax_seed_has_the_borrowers_from_the_server_answer():
    m = _unit("fb_liq_aave4_savax_avax")
    seed = m.SEED_HEX.split()
    assert len(seed) == len(set(seed)) == 45 and all(len(a) == 40 and int(a, 16) for a in seed)
    st, known = {"seed_n": 1, "back_floor": 90_300_000}, {}
    m.apply_seed(st, known)
    assert len(known) == 45 and st["back_floor"] == 90_300_000


def test_two_keepers_are_reviewed_private_and_wait_for_a_plus():
    import live.ai_live as al
    reviewed = json.loads((ROOT / "live" / "ai_reviewed.json").read_text(encoding="utf-8"))
    none = {"totals": {"positive_verified": 0}, "latest": {}}
    for unit in ("fb_keeper_curve_fees_eth", "fb_keeper_cooler_eth"):
        src = (ROOT / "bots" / unit / "live" / "Contract.sol").read_text(encoding="utf-8")
        assert "sha256:" in reviewed[unit] and not al.changed_after_review(unit, src)
        assert al.PRIVATE[unit] == "ethereum" and al.plus_seen(unit, "ethereum", none) is False
    for unit in ("fb_liq_tectonic_cro", "fb_redeem_zkusd_linea", "fb_redeem_yamato_eth"):
        assert unit not in reviewed
