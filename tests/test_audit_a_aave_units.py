"""12-23 監査（組 a）で直した 3 点：担保がほぼ無い借り手を試算しない／WAVAX の先のプールを 3 つ比べる／小さい借金は全部返す額で道を比べる。
それと、前もって集めた借り手の一覧（SEED_HEX）の形。"""
import importlib.util
import re
from pathlib import Path

import pytest

BOTS = Path(__file__).resolve().parents[1] / "bots"
DUST = ["fb_liq_aave2_avax", "fb_liq_aave2v3_avax", "fb_liq_aave2_curve_avax", "fb_liq_aave3_avax", "fb_liq_aave3_linea", "fb_liq_aave4_avax",
        "fb_liq_aavefork_bsc_cb06", "fb_liq_hyperlend_alg_hyperevm", "fb_liq_aave_mantle_agni", "fb_liq_aavefork_avax_b702", "fb_liq_aavefork_arb"]
SEEDED = ["fb_liq_aave2_poly_3f4a", "fb_liq_aave2_curve_poly", "fb_liq_aave2_loop_poly", "fb_liq_aave3_linea",
          "fb_liq_aave2_avax", "fb_liq_aave2v3_avax", "fb_liq_aave2_curve_avax", "fb_liq_aave3_avax"]
A = "0x" + "11" * 20


def load(name):
    spec = importlib.util.spec_from_file_location("audit_a_" + name, BOTS / name / "unit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


@pytest.mark.parametrize("name", DUST)
def test_dust_looks_at_the_smaller_of_debt_and_collateral(name):
    src = (BOTS / name / "unit.py").read_text(encoding="utf-8")
    # fb_liq_aave2_avax は、判定役が同じ日に入れた同じ直し（担保の下限 MIN_COLL_USD）を残した
    want = ('if pair["debt_usd"] < MIN_DEBT_USD or pair["coll_usd"] < MIN_COLL_USD:' if name == "fb_liq_aave2_avax"
            else 'if min(p["debt_usd"], p["coll_usd"]) >= MIN_DEBT_USD]' if name == "fb_liq_aave_mantle_agni"      # 12-25：組を全部並べ、塵でない組だけを残す
            else 'if min(pair["debt_usd"], pair["coll_usd"]) < MIN_DEBT_USD:')
    if name == "fb_liq_aave_mantle_agni":
        # 12-25 05:22 の直しで、組を全部試す前に同じ条件でふるう形になった（小さい方が下限未満なら外す。中身は同じ）
        want = 'pairs = [p for p in pairs if min(p["debt_usd"], p["coll_usd"]) >= MIN_DEBT_USD]'
    assert want in src
    assert 'if pair["debt_usd"] < MIN_DEBT_USD:' not in src


@pytest.mark.parametrize("name", SEEDED)
def test_seed_list_is_clean_and_stops_the_back_scan(name):
    u = load(name)
    us = u.SEED_HEX.split()
    assert len(us) == len(set(us)) > 300 and all(re.fullmatch(r"[0-9a-f]{40}", x) for x in us)
    st, known = {"back_floor": u.SEED_FROM + 1}, {}
    u.apply_seed(st, known)
    assert st["back_floor"] == u.SEED_TO and len(known) == len(us)
    known.clear()
    u.apply_seed(st, known)
    assert not known                                     # 2 回目は入れ直さない（外した人が毎回戻らない）


def test_aave3_avax_compares_three_pools_after_wavax(monkeypatch):
    u = load("fb_liq_aave3_avax")
    btcb, usdt = u.EVIDENCE_ASSETS
    tbl = {(btcb, u.WNATIVE): ["0xa1"], (u.WNATIVE, u.USDC): ["0xb1", "0xb2", "0xb3", "0xb4"], (u.USDC, usdt): ["0xc1"]}
    monkeypatch.setattr(u, "direct_pools", lambda a, b, v=None: [(p, 0) for p in tbl.get((a.lower(), b.lower()), [])])
    assert [[h[0] for h in r] for r in u.find_routes(btcb, u.USDC)] == [["0xa1", "0xb1"], ["0xa1", "0xb2"], ["0xa1", "0xb3"]]
    assert [[h[0] for h in r] for r in u.find_routes(btcb, usdt)] == [["0xa1", "0xb1", "0xc1"], ["0xa1", "0xb2", "0xc1"], ["0xa1", "0xb3", "0xc1"]]


@pytest.mark.parametrize("name", ["fb_liq_aave3_avax", "fb_liq_aave3_linea"])
def test_small_debt_that_cannot_be_split_compares_routes_with_the_full_amount(name, monkeypatch):
    u = load(name)
    r1, r2 = [["0x" + "a1" * 20, 0, A]], [["0x" + "a2" * 20, 0, A]]
    monkeypatch.setattr(u, "routes_for", lambda *a: [r1, r2])

    def call(to, data, **k):
        if (600).to_bytes(32, "big") not in data:
            raise u.RpcError({"code": 3, "message": "execution reverted", "data": "0xb629b0e4"})
        return (9 if bytes.fromhex("a2" * 20) in data else 4).to_bytes(32, "big")
    monkeypatch.setattr(u, "call", call)
    pair = {"coll": A, "debt": "0x" + "22" * 20, "amount": 600, "debt_usd": 600.0, "coll_usd": 700.0}
    best = u.simulate({}, "0x" + "33" * 20, pair, 0, 9e12, [])
    assert best["profit"] == 9 and best["route"] == r2 and best["amount"] == 600
