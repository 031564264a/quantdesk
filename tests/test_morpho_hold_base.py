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


def test_retry_unsold_keeps_unsellable_and_never_sells_below_cost(tmp_path, monkeypatch):
    lg = ledger(tmp_path, {"held": [
        {"collateral_token": "0x" + "aa" * 20, "collateral_amount": "100", "cost_usd": 3.0},            # 以前の sUSDX（売り先なし）
        {"collateral_token": "0x" + "bb" * 20, "collateral_amount": "100", "repaid_weth": "90", "cost_weth": "95", "pending_sell": True},
    ]})
    b = mb.Bot.__new__(mb.Bot)
    b.ledger, b.s = lg, {}
    sold = []
    monkeypatch.setattr(b, "sell_weth", lambda tok, amt: (94, 500), raising=False)          # 元値 95 未満
    monkeypatch.setattr(b, "sell_now", lambda *a: sold.append(a) or (True, 99), raising=False)
    b.retry_unsold(3000.0)
    assert sold == [] and len(lg.d["held"]) == 2
    monkeypatch.setattr(b, "sell_weth", lambda tok, amt: (96, 500), raising=False)          # 元値以上
    b.retry_unsold(3000.0)
    assert len(sold) == 1 and sold[0][3] == 95                                               # 最低受け取り＝元値
    assert [h["collateral_token"][:4] for h in lg.d["held"]] == ["0xaa"]                    # 売れたものだけ消え、sUSDX は残る


def test_no_new_positions_after_trap_rule(monkeypatch):
    """12-18 17:30 オーナー指示：清算と売却が別の取引の bot は新しい清算を送らない（閉じ込めを 0 にできないため）。"""
    assert mb.NEW_POSITIONS is False
    b = mb.Bot.__new__(mb.Bot)
    b.s = {"blocks": 0, "skip_reasons": {}, "candidates": 0}
    b.t_watch = 10 ** 12
    b.skip = {}
    monkeypatch.setattr(b, "positions", lambda: [{"key": "k", "mp": (0, 0, 0, 0, 0), "user": "u", "collateral": 1, "price": 1}], raising=False)
    monkeypatch.setattr(b, "eth_usd", lambda: 3000.0, raising=False)
    monkeypatch.setattr(b, "retry_unsold", lambda e: None, raising=False)
    monkeypatch.setattr(mb, "rpc", lambda *a, **k: (_ for _ in ()).throw(AssertionError("新しい清算に進まない")))
    b.step()
    assert b.s["skip_reasons"]["no_new_positions"] == 1 and b.s["candidates"] == 0


def test_send_path_for_new_liquidations_is_removed():
    """12-19 オーナー指示「閉じ込めなどが起こらないように修正して」：新しい清算を送るコードが無い（旗を戻しても送れない）。"""
    import inspect
    src = inspect.getsource(mb.Bot.step)
    assert "self.send(" not in src and "liq_data" not in src and "simulate(" not in src and "ensure_weth" not in src


def test_old_format_holding_is_retried_at_cost_or_more(tmp_path, monkeypatch):
    """1 件目（sUSDX）は pending_sell・cost_weth の無い古い形。返済額を元値として売り直しを試し、元値未満では売らない。"""
    lg = ledger(tmp_path, {"held": [{"collateral_token": "0x" + "eb" * 20, "collateral_amount": "2233", "repaid_weth": "2139", "cost_usd": 3.0}]})
    b = mb.Bot.__new__(mb.Bot)
    b.ledger, b.s = lg, {}
    sold = []
    monkeypatch.setattr(b, "sell_weth", lambda tok, amt: (0, 0), raising=False)             # 売り先なし
    monkeypatch.setattr(b, "sell_now", lambda *a: sold.append(a) or (True, 2200), raising=False)
    b.retry_unsold(3000.0)
    assert sold == [] and len(lg.d["held"]) == 1 and b.s["retry_checked"] == 1
    monkeypatch.setattr(b, "sell_weth", lambda tok, amt: (2200, 500), raising=False)        # 元値 2139 以上
    b.retry_unsold(3000.0)
    assert len(sold) == 1 and sold[0][3] == 2139 and lg.d["held"] == []
