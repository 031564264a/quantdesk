"""P150：結果を待つ間に本番 liq_flash_l2 が再起動されても、押さえた最悪の額が 1 日の上限の計算から消えない。"""
import importlib.util
import json
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[1] / "live" / "bots" / "liq_flash_l2" / "bot.py"


@pytest.fixture(scope="module")
def b():
    spec = importlib.util.spec_from_file_location("liq_flash_l2_held", SRC)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def start(b, p):
    led = b.Ledger(p)
    return led, led.recover()


def test_restart_while_waiting_counts_the_worst_case_once(b, tmp_path):
    p = tmp_path / "ledger.json"
    led, lost = start(b, p)
    assert lost == 0 and led.hold(2.0, 20) and led.hold(1.5, 20)
    led.add(loss_usd=0.1)
    led.release(1.5)                                  # 1 本は結果が出た。もう 1 本を待つ間に止まる
    led2, lost = start(b, p)
    assert lost == 2.0 and led2.loss_today() == pytest.approx(2.1) and led2.held == 0
    assert not led2.hold(18.0, 20)                    # 上限の計算に入っている
    led3, lost = start(b, p)
    assert lost == 0 and led3.loss_today() == pytest.approx(2.1)      # 2 度は数えない


def test_loss_goes_to_the_day_it_was_held(b, tmp_path):
    p = tmp_path / "ledger.json"
    (tmp_path / "ledger_held.json").write_text(json.dumps({"day": "2026-12-01", "usd": 1.0}))
    led, lost = start(b, p)
    assert lost == 1.0 and led.loss_today() == 0 and json.loads(p.read_text())["2026-12-01"]["loss_usd"] == 1.0


def test_settled_sends_leave_nothing(b, tmp_path):
    led, _ = start(b, tmp_path / "ledger.json")
    assert led.hold(2.0, 20)
    led.release(2.0)
    assert start(b, tmp_path / "ledger.json")[1] == 0


def test_cannot_write_means_not_sent_but_release_never_raises(b, tmp_path, monkeypatch):
    led, _ = start(b, tmp_path / "ledger.json")
    assert led.hold(1.0, 20)

    def full(*a):
        raise OSError("disk full")
    monkeypatch.setattr(led, "_write", full)
    with pytest.raises(OSError):
        led.hold(1.0, 20)
    assert led.held == 1.0
    led.release(1.0)                                  # _finish の後始末を止めない
    assert led.held == 0


def test_broken_ledger_stops_instead_of_zero(b, tmp_path):
    (tmp_path / "ledger.json").write_text("")
    with pytest.raises(ValueError):
        b.Ledger(tmp_path / "ledger.json")


def test_dryrun_does_not_touch_the_live_file(b, tmp_path):
    led = b.Ledger(tmp_path / "ledger.json")          # recover を呼ばない＝試し打ち
    assert led.hold(1.0, 20)
    led.release(1.0)
    assert not (tmp_path / "ledger_held.json").exists()
