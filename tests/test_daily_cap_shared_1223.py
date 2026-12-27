"""12-23 オーナー指示「1 日の上限 20 ドル。全体の上限 150 ドル」：1 日の上限は、全部の本番 bot の合計で数える。"""
import importlib.util
import json
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def _bot(name):
    d = ROOT / "live" / "bots" / name
    sys.path.insert(0, str(d))
    try:
        spec = importlib.util.spec_from_file_location("cap_" + name, d / "bot.py")
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        return m
    finally:
        sys.path.remove(str(d))


DAY = time.strftime("%Y-%m-%d", time.gmtime())


@pytest.mark.parametrize("name", ["liq_flash_l2", "liq_morpho_base", "arb_cycle_polygon"])
def test_other_books_count(tmp_path, name):
    m = _bot(name)
    a, b = tmp_path / "ai.json", tmp_path / "b.json"
    a.write_text(json.dumps({DAY: {"loss_usd": 9.0, "deploy_usd": 4.0}, "_sent_hashes": []}))
    b.write_text(json.dumps({"held": [], DAY: {"loss_usd": 3.0}, "2020-01-01": {"loss_usd": 99}}))
    led = m.Ledger(tmp_path / "own.json")
    led.add(loss_usd=1.0)
    assert led.loss_today() == 1.0
    led.others = [a, b, tmp_path / "none.json"]
    assert led.loss_today() == pytest.approx(9.0) and led.own_today() == 1.0       # 1 ＋（9 − デプロイ 4）＋ 3
    if hasattr(led, "hold"):                       # 待っている取引の分と、ほかの bot の分を両方数える
        assert not led.hold(12.0, 20) and led.hold(2.0, 20) and led.loss_today() == pytest.approx(11.0)
        led.release(2.0)
    b.write_text("{こわれ")
    assert led.loss_today() == float("inf")                                       # 数えられなければ送らない
    src = (ROOT / "live" / "bots" / name / "bot.py").read_text(encoding="utf-8")
    want = {"liq_flash_l2", "liq_morpho_base", "arb_cycle_polygon", "morpho_hold_base"} - {name}
    line = next(x for x in src.splitlines() if x.strip().startswith("ledger.others = "))
    assert all(f'"{w}"' in line for w in want) and f'"{name}"' not in line and 'HERE.parents[1] / "ai_ledger.json"' in line
    assert (m.HERE.parents[1] / "ai_live.py").exists()


def test_ai_live_counts_the_bots(tmp_path, monkeypatch):
    from live import ai_live as m
    monkeypatch.setattr(m, "ROOT", tmp_path)
    assert m.others_loss() == 0
    for n, v in (("x", 2.5), ("y", 4.0)):
        d = tmp_path / "live" / "bots" / n
        d.mkdir(parents=True)
        (d / "ledger.json").write_text(json.dumps({DAY: {"loss_usd": v}}))
    assert m.others_loss() == 6.5
    (d / "ledger.json").write_text("{")
    with pytest.raises(RuntimeError):
        m.others_loss()


def test_holding_bot_keeps_its_own_small_limit():
    m = _bot("morpho_hold_base")

    class L:
        held, day_loss, others = 8.0, 0.0, 0.0
        def day(self): return {"loss_usd": self.day_loss}
        def loss_today(self): return self.day_loss + self.others      # ほかの bot の損と結果待ちも入る（12-27）
        def loss_total(self): return 0.0
        def held_cost(self): return self.held
    lim = {"X_total_at_risk_usd": 150, "x_per_tx_usd": 2, "n_daily_loss_usd": 20, "max_gas_gwei": {"base": 0.5}}
    led = L()
    assert m.risk_check(lim, led, 3.0, 0.01, 10 ** 8, 10 ** 7) == "total_at_risk_limit"
    led.held, led.day_loss = 0.0, 2.0
    assert m.risk_check(lim, led, 1.0, 0.01, 10 ** 8, 10 ** 7) == "daily_loss_limit"
    led.day_loss, led.others = 0.0, 19.995      # この bot の損は 0 でも、全部の bot の合計が 20 ドルに届くなら送らない
    assert m.risk_check(lim, led, 1.0, 0.01, 10 ** 8, 10 ** 7) == "daily_loss_limit"
    led.others = 19.0
    assert m.risk_check(lim, led, 1.0, 0.01, 10 ** 8, 10 ** 7) is None
