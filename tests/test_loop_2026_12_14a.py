"""2026-12-14 01:30 JST の改善ループで直した部分のテスト（ネットワークに出ない）。"""
import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def test_relay_fails_over_on_allnodes_address_restriction():
    """publicnode（allnodes）の -32701「Please specify an address」は eth_getLogs だけ外して別の提供元へ回す。"""
    from quantdesk.agentdesk.rpc_relay import Provider, Router, is_plan_error
    msg = ("Please specify an address in your request or, to remove restrictions, order a dedicated full node here: "
           "https://www.allnodes.com/ink/host")
    assert is_plan_error({"code": -32701, "message": msg})
    t = [0.0]
    pn = Provider("ink_pub1", ["ink"], "http://pn", 1000, 10**9, ["paper"])
    gel = Provider("ink_pub0", ["ink"], "http://g", 1000, 10**8, ["paper"])
    r = Router([pn, gel], clock=lambda: t[0], sleep=lambda s: None)

    def send(p, payload):
        if p.name == "ink_pub1" and payload["method"] == "eth_getLogs":
            return {"error": {"code": -32701, "message": msg}}, 1.0
        return {"result": []}, 1.0
    assert r.call("paper", "ink", "eth_getLogs", [{"fromBlock": "0x1", "toBlock": "0x2"}], send)["result"] == []
    assert pn.bad_methods.get("eth_getLogs", 0) > 0 and pn.cooldown_until == 0   # 提供元ごとは外さない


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
