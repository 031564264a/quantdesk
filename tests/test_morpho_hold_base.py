import importlib.util
import json
from pathlib import Path

import pytest

pytest.importorskip("eth_abi")
P = Path(__file__).resolve().parents[1] / "live" / "bots" / "morpho_hold_base" / "bot.py"
spec = importlib.util.spec_from_file_location("morpho_hold_bot", P)
mb = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mb)

LIM = {"X_total_at_risk_usd": 10.0, "x_per_tx_usd": 0.5, "n_daily_loss_usd": 2.0, "max_gas_gwei": {"base": 0.5}}


def ledger(tmp_path, d=None):
    p = tmp_path / "ledger.json"
    if d is not None:
        p.write_text(json.dumps(d))
    return mb.Ledger(p)


def test_risk_ok(tmp_path, monkeypatch):
    monkeypatch.setattr(mb, "KILL", tmp_path / "KILL")
    assert mb.risk_check(LIM, ledger(tmp_path), 3.0, 0.03, 10 ** 8, 10 ** 7) is None


@pytest.mark.parametrize("repay,gas,held,why", [
    (3.5, 0.01, 0, "repay_over_cap"),
    (3.0, 0.1, 0, "per_tx_limit"),             # 3 × 15% + 0.1 > 0.5
    (3.0, 0.03, 7.0, "total_at_risk_limit"),   # 持っている 7 ＋ 3 ＞ 10
])
def test_risk_limits(tmp_path, monkeypatch, repay, gas, held, why):
    monkeypatch.setattr(mb, "KILL", tmp_path / "KILL")
    lg = ledger(tmp_path, {"held": [{"cost_usd": held}]} if held else None)
    assert mb.risk_check(LIM, lg, repay, gas, 10 ** 8, 10 ** 7) == why


def test_risk_daily_kill_and_gas(tmp_path, monkeypatch):
    monkeypatch.setattr(mb, "KILL", tmp_path / "KILL")
    lg = ledger(tmp_path)
    assert mb.risk_check(LIM, lg, 1.0, 0.03, 10 ** 10, 10 ** 7) == "gas_price_over_cap"     # 10 gwei ＞ 0.5
    assert mb.risk_check({**LIM, "max_gas_gwei": {}}, lg, 1.0, 0.03, 10 ** 8, 10 ** 7) == "chain_not_allowed"
    lg.day()["loss_usd"] = 1.99
    assert mb.risk_check(LIM, lg, 1.0, 0.03, 10 ** 8, 10 ** 7) == "daily_loss_limit"
    (tmp_path / "KILL").write_text("")
    assert mb.risk_check(LIM, lg, 1.0, 0.03, 10 ** 8, 10 ** 7) == "kill_switch"


def test_seize_for_caps_repay():
    price = 2 * 10 ** 36          # 担保 1 単位 = WETH 2 単位
    lltv = 86 * 10 ** 16
    cap = 10 ** 15
    s = mb.seize_for(cap, 10 ** 30, price, lltv)
    repay = s * price / 10 ** 36 / mb.lif_of(lltv)
    assert abs(repay - cap) / cap < 1e-6
    assert mb.seize_for(cap, 10, price, lltv) == 10       # 担保が少なければ全部


def test_ledger_held_and_totals(tmp_path):
    lg = ledger(tmp_path)
    lg.add(loss_usd=0.01, profit_usd=0.2, held={"cost_usd": 2.5})
    lg.add(loss_usd=0.02, sent=0)
    assert round(lg.loss_total(), 6) == 0.03 and lg.held_cost() == 2.5
    d = json.loads((tmp_path / "ledger.json").read_text())
    assert d[lg.today()]["sent"] == 1 and len(d["held"]) == 1


def test_calldata_selector():
    mp = [mb.WETH, mb.USDC, "0x" + "11" * 20, "0x" + "22" * 20, 86 * 10 ** 16]
    data = mb.liq_data(mp, "0x" + "33" * 20, 123)
    assert data[:4].hex() == "d8eabcb8"
