"""12-22 meta（P138）：auto_release は送る前に失敗の印を残す。途中で止められても・状態が読めなくても、同じ市場を出し直さない。"""
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(p, name):
    s = importlib.util.spec_from_file_location(name, ROOT / p)
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


@pytest.fixture
def m(tmp_path, monkeypatch):
    m = load("live/auto_release.py", "ar_mark")
    for k in ("SWITCH", "KILL", "ENV", "STATE", "OUT"):
        monkeypatch.setattr(m, k, tmp_path / k)
    m.SWITCH.write_text("")
    m.ENV.write_text("KMS_KEY_ID=k\n")
    monkeypatch.setattr(m, "markets", lambda: ["base"])
    monkeypatch.setattr(m, "no_ticket", lambda x: None)      # 見込みの票の関門は test_auto_release_markets.py で見る
    monkeypatch.setattr(m, "resting", lambda: set())      # 休ませる市場の表は test_auto_release_markets.py で見る
    monkeypatch.setattr(m, "load_limits", lambda p: {"max_gas_gwei": {"base": 1}})
    monkeypatch.setattr(m.subprocess, "run", lambda *a, **k: None)
    return m


def deployer(on_send):
    return lambda market, key, send: on_send() if send else (0, "残高 $5.0 （x） 上限の費用 $0.1")


def failed(m):
    return [d.get("deploy_failed") for d in json.loads(m.STATE.read_text())["days"].values()][0]


@pytest.mark.parametrize("stop", [KeyboardInterrupt, TimeoutError])
def test_mark_survives_an_interrupted_send(m, stop):
    sent = []

    def boom():
        sent.append(failed(m))          # 送る時には、もう印が残っている
        raise stop()
    try:
        m.main(deploy=deployer(boom), morpho=lambda *a: None)
    except KeyboardInterrupt:
        pass
    r = m.main(deploy=deployer(boom), morpho=lambda *a: None)
    assert sent == [["base"]] and "今日はもう出さない" in r["markets"]["base"]


def test_success_clears_the_mark(m):
    r = m.main(deploy=deployer(lambda: (0, "status 0x1 契約のアドレス: 0x" + "a" * 40)), morpho=lambda *a: None)
    assert r["markets"]["base"].startswith("deployed") and failed(m) == []


def test_unreadable_state_does_nothing(m):
    m.STATE.write_text('{"days": {')
    r = m.main(deploy=lambda *a: pytest.fail("送ってはいけない"), morpho=lambda *a: pytest.fail("送ってはいけない"))
    assert r["note"].startswith("state_unreadable") and m.STATE.read_text() == '{"days": {'


def test_unwritable_state_sends_nothing(m, monkeypatch):
    monkeypatch.setattr(m, "save_state", lambda st: (_ for _ in ()).throw(OSError("full")))
    r = m.main(deploy=deployer(lambda: pytest.fail("送ってはいけない")), morpho=lambda *a: None)
    assert r["markets"]["base"].startswith("state_unwritable")


def test_morpho_marks_before_send(m, monkeypatch):
    monkeypatch.setattr(m, "MORPHO_ENV", m.STATE.parent / "morpho.env")
    m.MORPHO_ENV.write_text("KMS_KEY_ID=k\n")
    today, saved = {"deploys": 0, "spent_est_usd": 0.0}, []
    lim = {"max_gas_gwei": {"base": 1}}
    dep = lambda key, send: (1, "だめ") if send else (0, "残高 $5.0 （x） 上限の費用 $0.1")  # noqa: E731
    assert m.morpho_redeploy({"deployed": []}, today, lim, lambda: saved.append(list(today["deploy_failed"])), deploy=dep, code=lambda c, a: "0x") is False
    assert saved == [["liq_morpho_base"]] == [today["deploy_failed"]]


def test_silo_callback_needs_the_caller_check():
    a = load("live/ai_live.py", "ail_silo")
    src = (ROOT / "bots/fb_liq_silo1_all_arb/live/Contract.sol").read_text(encoding="utf-8")
    assert a.static_check(src, "liquidate") == []
    bad = src.replace("if (msg.sender != silo || silo == address(0)) revert BadCallback();", "")
    assert bad != src and [p for p in a.static_check(bad, "liquidate") if "siloLiquidationCallback" in p]
