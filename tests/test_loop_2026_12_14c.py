"""2026-12-14 02:40 の改善ループ：arb_paper_celo の eth_getLogs の窓分けとエラーの段階別の記録、
keeper_probe_equilibria の分母の候補探し（ネットワークに出ない）。"""
import importlib.util
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def load(path, name):
    pytest.importorskip("requests")
    pytest.importorskip("Crypto")
    pytest.importorskip("eth_abi")
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _celo(tmp_path, monkeypatch):
    monkeypatch.setenv("OUT_DIR", str(tmp_path))
    b = load("bots/arb_paper_celo/bot.py", "t_celo_bot")
    monkeypatch.setattr(b, "OUT_DIR", str(tmp_path), raising=False)
    return b


def test_celo_logs_window_keeps_progress(tmp_path, monkeypatch):
    b = _celo(tmp_path, monkeypatch)
    assert b.LOG_WINDOW == 1000
    c = b.new_ctx()
    c.update(pools=[{"addr": "0x" + "01" * 20, "t0": "a", "t1": "b"}], t_disc=time.time(), last_log_block=10_000)
    head = 12_500
    monkeypatch.setattr(b, "read_state", lambda pools: [])
    monkeypatch.setattr(b, "rpc", lambda method, params: hex(head) if method == "eth_blockNumber" else "0x1")
    calls = []

    def fake(pba, frm, to):
        calls.append((frm, to))
        assert to - frm + 1 <= 1000
        if len(calls) == 2:
            raise RuntimeError("{'code': -32602, 'message': 'block range greater than 1000 max'}")
        return [], 5

    monkeypatch.setattr(b, "others_arbs", fake)
    st = b.tick(c)
    assert calls[0] == (10_001, 11_000)
    assert c["last_log_block"] == 11_000
    assert st["swap_logs"] == 5 and st["log_errors"] == 1 and st["errors"] == 0


def test_celo_error_kinds_by_stage(tmp_path, monkeypatch):
    b = _celo(tmp_path, monkeypatch)
    c = b.new_ctx()
    c.update(pools=[], t_disc=time.time())

    def boom(pools):
        raise RuntimeError("no capacity")

    monkeypatch.setattr(b, "read_state", boom)
    b.tick(c)
    st = b.tick(c)
    assert st["errors"] == 2
    assert st["error_kinds"] == {"read_state:no capacity": 2}
    assert st["last_error_at"] > 0


def test_equilibria_find_denominator():
    m = load("bots/keeper_probe_equilibria/unit.py", "t_eqb_unit")
    vals = {"FEE_DENOMINATOR()": None, "DENOMINATOR()": 10000}
    assert m.find_denominator("x", "0x", reader=lambda c, t, s: vals.get(s)) == ("DENOMINATOR()", 10000)
    assert m.find_denominator("x", "0x", reader=lambda c, t, s: None) == (None, None)
    # 50 のような小さすぎる値は分母とみなさない
    assert m.find_denominator("x", "0x", reader=lambda c, t, s: 50) == (None, None)
