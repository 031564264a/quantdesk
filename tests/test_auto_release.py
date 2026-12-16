"""12-16 19:20：本番への自動展開（オーナーのスイッチ・limits・残高・1 日の上限を守るか）。"""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load(tmp, monkeypatch):
    s = importlib.util.spec_from_file_location("ar", ROOT / "live" / "auto_release.py")
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    m.SWITCH, m.KILL, m.ENV = tmp / "AUTO_RELEASE", tmp / "KILL", tmp / "liq.env"
    m.STATE, m.OUT = tmp / "state.json", tmp / "out.json"
    m.markets = lambda: ["arbitrum", "base", "ink", "polygon"]
    monkeypatch.setattr(m.subprocess, "run", lambda *a, **k: None)
    m.ENV.write_text("KMS_KEY_ID=abc\nCONTRACT_BASE=0x" + "1" * 40 + "\n")
    return m


def test_nothing_without_owner_switch(tmp_path, monkeypatch):
    m = _load(tmp_path, monkeypatch)
    calls = []
    r = m.main(deploy=lambda *a: calls.append(a) or (0, ""))
    assert not calls and r["switch"] is False


def test_respects_limits_balance_and_writes_env(tmp_path, monkeypatch):
    m = _load(tmp_path, monkeypatch)
    m.SWITCH.write_text("")
    def deploy(market, key, send):
        bal = {"arbitrum": 3.0, "polygon": 0.001}[market]
        if not send:
            return 0, f"{market}: owner 0x 残高 ${bal:.4f} / ガス 1 / maxFee 0.1 gwei / 上限の費用 $0.0100\n"
        return 0, "送信: 0xabc\nstatus 0x1 契約のアドレス: 0x" + "2" * 40 + "\n"
    r = m.main(deploy=deploy)
    assert r["markets"]["base"] == "live"                         # 既にある
    assert r["markets"]["ink"].startswith("limits_missing")      # limits.yaml に無いチェーンには出さない
    assert r["markets"]["polygon"].startswith("deposit_needed")  # 残高不足は飛ばす
    assert r["markets"]["arbitrum"].startswith("deployed")
    assert "CONTRACT_ARBITRUM=0x" + "2" * 40 in m.ENV.read_text()


def test_kill_switch_stops(tmp_path, monkeypatch):
    m = _load(tmp_path, monkeypatch)
    m.SWITCH.write_text("")
    m.KILL.write_text("")
    calls = []
    m.main(deploy=lambda *a: calls.append(a) or (0, ""))
    assert not calls
