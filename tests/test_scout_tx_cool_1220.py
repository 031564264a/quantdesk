"""12-20 16:00 meta（P123）：毎回 0 ブロックで失敗するチェーンは FAIL_STREAK 回で休ませ、成功したチェーンは休ませない。"""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load():
    p = ROOT / "bots" / "u_scout_tx_earners" / "unit.py"
    spec = importlib.util.spec_from_file_location("u_scout_tx_earners_cool", p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_failing_chain_cools_ok_chain_not(monkeypatch, tmp_path):
    m = load()
    monkeypatch.setattr(m.time, "sleep", lambda s: None)
    monkeypatch.setattr(m, "HITS_DIR", tmp_path / "hits")
    monkeypatch.setattr(m, "CHAINS", {"ethereum": m.CHAINS["ethereum"], "aurora": m.CHAINS["aurora"]})
    calls = {"aurora": 0}

    def rpc(chain, method, params, timeout=30):
        if chain == "aurora":
            calls["aurora"] += 1
            raise RuntimeError("{'code': -32005, 'message': 'no capacity for lane research'}")
        if method == "eth_blockNumber":
            return hex(1000)
        if method == "eth_getBlockByNumber":
            return {"transactions": []}
        return []
    monkeypatch.setattr(m, "rpc", rpc)
    monkeypatch.setattr(m, "prices", lambda keys, cache: cache)
    state = {}
    for _ in range(m.FAIL_STREAK):
        m.step(state)
    assert calls["aurora"] == m.FAIL_STREAK
    out = m.step(state)
    assert calls["aurora"] == m.FAIL_STREAK          # 休み中は呼ばない
    assert out["cooling"] == ["aurora"]
    assert state["cool"]["ethereum"]["until"] == 0
    state["cool"]["aurora"]["until"] = 1             # 明けたら 1 回試す
    m.step(state)
    assert calls["aurora"] == m.FAIL_STREAK + 1
