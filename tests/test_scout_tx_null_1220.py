"""12-20 14:00 meta（P121）：u_scout_tx_earners は提供元の null の受領書で止まらず、そのブロックを飛ばして過去分を進める。"""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load():
    p = ROOT / "bots" / "u_scout_tx_earners" / "unit.py"
    spec = importlib.util.spec_from_file_location("u_scout_tx_earners_null", p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_null_receipts_skip_block_and_count(monkeypatch):
    m = load()
    monkeypatch.setattr(m.time, "sleep", lambda s: None)
    calls = []

    def rpc(chain, method, params, timeout=30):
        calls.append(method)
        if method == "eth_getBlockByNumber":
            return {"transactions": []}
        return None
    monkeypatch.setattr(m, "rpc", rpc)
    assert m.tx_profits("ethereum", 100, "ethereum", "coingecko:ethereum", {}) == []
    assert m.NULL_SKIPPED["ethereum"] == 1
    assert calls.count("eth_getBlockReceipts") == 3     # 3 回まで当たり直す


def test_null_retry_then_ok(monkeypatch):
    m = load()
    monkeypatch.setattr(m.time, "sleep", lambda s: None)
    n = {"r": 0}

    def rpc(chain, method, params, timeout=30):
        if method == "eth_getBlockByNumber":
            return {"transactions": []}
        n["r"] += 1
        return None if n["r"] == 1 else []
    monkeypatch.setattr(m, "rpc", rpc)
    monkeypatch.setattr(m, "prices", lambda keys, cache: cache)
    assert m.tx_profits("base", 5, "base", "coingecko:ethereum", {}) == []
    assert m.NULL_SKIPPED.get("base", 0) == 0


def test_past_advances_past_null_block(monkeypatch, tmp_path):
    m = load()
    monkeypatch.setattr(m.time, "sleep", lambda s: None)
    monkeypatch.setattr(m, "HITS_DIR", tmp_path / "hits")
    monkeypatch.setattr(m, "CHAINS", {"ethereum": m.CHAINS["ethereum"]})

    def rpc(chain, method, params, timeout=30):
        if method == "eth_blockNumber":
            return hex(1000)
        if method == "eth_getBlockByNumber":
            return {"transactions": []}
        return None
    monkeypatch.setattr(m, "rpc", rpc)
    state = {"back": {"ethereum": 500}}
    out = m.step(state)
    assert out["errors"] == 0
    assert state["back"]["ethereum"] == 500 - m.BACK_BLOCKS
    assert out["null_skipped"]["ethereum"] >= m.BACK_BLOCKS
