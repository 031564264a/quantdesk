"""2026-12-14 01:30 JST の改善ループで直した部分のテスト（ネットワークに出ない）。"""
import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def _aave():
    for m in ("requests", "Crypto", "eth_abi"):
        pytest.importorskip(m)
    spec = importlib.util.spec_from_file_location("t_liq_paper_aave", ROOT / "bots" / "liq_paper_aave" / "bot.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_aave_plan_from_assets_uses_real_bonus_and_seizable_collateral():
    m = _aave()
    a = lambda **k: {"asset": k.get("asset", "x"), "coll_usd": k.get("c", 0.0), "debt_usd": k.get("d", 0.0),  # noqa: E731
                     "collateral_enabled": k.get("en", True), "lt": k.get("lt", 0.8), "bonus": k.get("b", 0.05),
                     "paused": k.get("p", False)}
    # 担保 1,124 ドルが清算しきい値 0（担保に使えない）→ 取れる担保なし、ガス代だけ負け
    out = m.plan_from_assets([a(asset="C", c=1124.0, lt=0.0), a(asset="D", d=986.0, en=False)], 0.9576, 0.03)
    assert out["reason"] == "no_seizable_collateral" and out["net"] == -0.03 and out["unseizable_usd"] == 1124.0
    # 停止中の担保も取れない
    assert m.plan_from_assets([a(asset="C", c=1000.0, p=True), a(asset="D", d=900.0, en=False)], 0.9, 0.0)["repay"] == 0.0
    # 資産ごとのボーナス 10%、HF 0.97 → 半分まで返済：493 × (0.10 − 0.0015) − 0.03
    out = m.plan_from_assets([a(asset="C", c=1124.0, b=0.10), a(asset="D", d=986.0, en=False)], 0.97, 0.03)
    assert out["repay"] == pytest.approx(493.0) and out["net"] == pytest.approx(493 * 0.0985 - 0.03, abs=0.01)
    assert out["coll_asset"] == "C" and out["debt_asset"] == "D" and out["bonus"] == 0.10
    # 担保が小さければ担保 /(1+ボーナス) で頭打ち
    out = m.plan_from_assets([a(asset="C", c=105.0, b=0.05), a(asset="D", d=500.0, en=False)], 0.5, 0.0)
    assert out["repay"] == pytest.approx(100.0)


def test_morpho_hilif_decodes_liquidate_log():
    for m in ("requests", "Crypto", "eth_abi"):
        pytest.importorskip(m)
    from eth_abi import encode
    spec = importlib.util.spec_from_file_location("t_hilif", ROOT / "bots" / "liq_paper_morpho_hilif" / "unit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    # Morpho Blue EventsLib.Liquidate の topic0（公式の値）
    assert m.T_LIQUIDATE == "0xa4946ede45d0c6f06a0f5ce92c9ad3b4751452d2fe0e25010783bcab57a67e41"
    mid = "0x" + "ab" * 32
    lg = {"topics": [m.T_LIQUIDATE, mid, "0x" + "00" * 12 + "11" * 20, "0x" + "00" * 12 + "22" * 20],
          "data": "0x" + encode(["uint256"] * 5, [100, 90, 120, 0, 0]).hex(), "blockNumber": "0x10", "transactionHash": "0xff"}
    d = m.decode_liquidate(lg)
    assert d["id"] == mid and d["caller"] == "0x" + "11" * 20 and d["borrower"] == "0x" + "22" * 20
    assert (d["repaid"], d["seized"], d["bad_debt"], d["block"]) == (100, 120, 0, 16)
