"""12-24 18:00 paper-judge：silo2_arb は「要求が大きすぎる」と断られた束だけ分けて聞き直す。審査した 4 単位。"""
import importlib.util
import json
from pathlib import Path

import pytest
from eth_abi import decode, encode

ROOT = Path(__file__).resolve().parent.parent


def _unit(name):
    sp = importlib.util.spec_from_file_location(name + "_1800", ROOT / "bots" / name / "unit.py")
    m = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m)
    return m


def _relay(m, monkeypatch, limit, err):
    asked = []

    def rpc(method, params, timeout=20):
        calls = decode(["(address,bool,bytes)[]"], bytes.fromhex(params[0]["data"][10:]))[0]
        asked.append(len(calls))
        if len(calls) > limit:
            raise m.RpcError(err)
        return "0x" + encode(["(bool,bytes)[]"], [[(True, c[2]) for c in calls]]).hex()
    monkeypatch.setattr(m, "rpc", rpc)
    return asked


CALLS = [("0x%040x" % (i + 1), "0x%064x" % i) for i in range(36)]


def test_silo2_splits_only_the_refused_bundle_and_keeps_the_order(monkeypatch):
    m = _unit("fb_liq_silo2_arb")
    asked = _relay(m, monkeypatch, 10, {"code": 413, "message": "Payload Too Large"})
    assert [int.from_bytes(b, "big") for b in m.multicall(CALLS)] == list(range(36))
    assert asked == [36, 18, 9, 9, 18, 9, 9]


def test_silo2_does_not_split_other_errors_or_forever(monkeypatch):
    m = _unit("fb_liq_silo2_arb")
    asked = _relay(m, monkeypatch, 0, {"code": -32005, "message": "no capacity for lane paper"})
    with pytest.raises(m.RpcError):
        m.multicall(CALLS)
    assert asked == [36]
    asked = _relay(m, monkeypatch, 0, {"code": 413, "message": "Payload Too Large"})
    with pytest.raises(m.RpcError):
        m.multicall(CALLS)
    assert len(asked) <= 4


def test_fluid_poly_is_reviewed_and_placed_ahead():
    # 12-30 オーナー「利益が1ドルでも出るなら本番に出すことに優先してほしい」で、プラスを待たずに置く（前：待つ）
    import live.ai_live as al
    reviewed = json.loads((ROOT / "live" / "ai_reviewed.json").read_text(encoding="utf-8"))
    unit = "fb_liq_fluid_poly"
    src = (ROOT / "bots" / unit / "live" / "Contract.sol").read_text(encoding="utf-8")
    assert "sha256:" in reviewed[unit] and not al.changed_after_review(unit, src)
    assert al.plus_seen(unit, "polygon", {"totals": {"positive_verified": 0}, "latest": {}}) is True
    m = _unit(unit)
    assert all(t.lower() in al.CASH["polygon"] for t in m.CASH)          # 利益の通貨は全部、換金できるお金の表にある
    for u in ("fb_liq_aave2_tri_avax", "fb_keeper_vlcvx_lean_eth"):
        assert u not in reviewed
