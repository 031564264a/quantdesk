"""2026-12-13 22:30 の改善ループで足した単位の純粋な計算部分のテスト（ネットワークに出ない）。"""
import importlib.util
from datetime import datetime, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def load(name):
    pytest.importorskip("requests")
    spec = importlib.util.spec_from_file_location(f"t_{name}", ROOT / "bots" / name / "unit.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_redeem_evaluate_and_selectors():
    pytest.importorskip("Crypto")
    pytest.importorskip("eth_abi")
    m = load("redeem_paper_liquity2")
    assert m.sel("coins(uint256)")[:4].hex() == "c6610657"
    assert m.sel("get_dy(int128,int128,uint256)")[:4].hex() == "5e0d443f"
    # 1% 安く買えて手数料 0.5%・売却 0.1%・ガス 3 ドル → 約 +37.4 ドル
    assert m.evaluate(10_101, 0.005, 10_000, 3) == pytest.approx(37.39, abs=0.05)
    # ペッグ通り（割引なし）なら必ずマイナス
    assert m.evaluate(10_000, 0.005, 10_000, 0) < 0


def test_gold_window_and_stress(monkeypatch, tmp_path):
    m = load("liq_window_gold")
    ts = lambda *a: datetime(*a, tzinfo=timezone.utc).timestamp()  # noqa: E731
    assert m.in_window(ts(2026, 12, 13, 22, 0))        # 日曜 22 時
    assert m.in_window(ts(2026, 12, 14, 2, 0))         # 月曜 2 時
    assert not m.in_window(ts(2026, 12, 15, 12, 0))    # 火曜
    pos = [{"hf": 1.015, "debt": 100, "coll": 150}, {"hf": 1.025, "debt": 50, "coll": 80},
           {"hf": 0.5, "debt": 100, "coll": 50}]
    s = m.stress(pos)
    assert s["-1%"]["n"] == 0 and s["-2%"]["n"] == 1 and s["-3%"]["n"] == 2

    # step：初回の HF<1 は baseline、次回に新しく HF<1 になったものだけ shot、消えたら taken
    monkeypatch.setattr(m, "HERE", tmp_path)
    monkeypatch.setattr(m.requests, "get", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("offline")))
    rows = [[{"key": "1:a:u1", "chain": "ethereum", "hf": 0.95, "debt": 1000, "coll": 1100, "pair": "PAXG/USDC", "lltv": 0.86}],
            [{"key": "1:a:u1", "chain": "ethereum", "hf": 0.95, "debt": 1000, "coll": 1100, "pair": "PAXG/USDC", "lltv": 0.86},
             {"key": "1:a:u2", "chain": "ethereum", "hf": 0.99, "debt": 500, "coll": 520, "pair": "PAXG/USDC", "lltv": 0.86}],
            []]
    it = iter(rows)
    monkeypatch.setattr(m, "gold_positions", lambda: next(it))
    st = {}
    t0 = ts(2026, 12, 13, 22, 0)
    m.step(st, t0)
    assert st["stats"]["baseline"] == 1 and st["stats"]["shots"] == 0
    r = m.step(st, t0 + 300)
    assert r["opportunities"] == 1 and st["stats"]["shots_in_window"] == 1
    m.step(st, t0 + 600)
    assert st["stats"]["taken"] == 1 and st["stats"]["taken_lag_sec"] == [300]


def test_runner_load_board_flattens_nested(tmp_path):
    import json
    spec = importlib.util.spec_from_file_location("t_runner", ROOT / "runner" / "runner.py")
    r = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(r)
    f = tmp_path / "scoreboard.json"
    f.write_text(json.dumps({"updated": 1, "units": 2, "active": 2, "board": {
        "updated": 0, "units": 1, "active": 1, "a": {"runs": 5, "totals": {}},
        "board": {"a": {"runs": 1, "totals": {}}, "b": {"runs": 3, "totals": {}}}}}))
    r.OUT = f
    b = r.load_board()
    assert set(b) == {"a", "b"} and b["a"]["runs"] == 5   # 外側（新しい方）を優先


def test_comet_discount_and_pegkeeper_usd():
    pytest.importorskip("Crypto")
    pytest.importorskip("eth_abi")
    c = load("auction_paper_comet")
    assert c.S["getReserves()"].hex() == "0902f1ac"
    assert c.discount(0.5, 0.9) == pytest.approx(0.05)
    assert c.evaluate(10_000, 0.05, 5) == pytest.approx(10_000 * 0.047 - 5)
    k = load("keeper_paper_pegkeeper")
    gross, net = k.caller_usd(10 * 10**18, 10**18, 2000, 1.0)   # 10 LP、ガス 35 万 × 1 gwei × 2000 ドル = 0.7 ドル
    assert gross == pytest.approx(10) and net == pytest.approx(9.3)
