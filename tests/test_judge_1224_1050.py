"""12-24 10:50 paper-judge：公開ノードの一覧の作り直しで、実績のあるログの口を落とさない（P200）。"""
import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _mod(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["build_public_rpcs.py"])
    sp = importlib.util.spec_from_file_location("build_public_rpcs", ROOT / "tools" / "build_public_rpcs.py")
    m = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m)
    return m


PUB = [{"name": "base", "endpoints": [{"url": "https://good"}, {"url": "https://busy"}, {"url": "https://few"}]}]
STATS = {"providers": [{"name": "pub_base_0", "calls": 5631, "errors": {"request_shape": 12, "log_range": 2}},
                       {"name": "pub_base_1", "calls": 457, "errors": {"timeout": 218}},
                       {"name": "pub_base_2", "calls": 7, "errors": {}}, {"name": "infura_base", "calls": 999, "errors": {}}]}


def test_proven_needs_calls_and_few_failures(monkeypatch):
    m = _mod(monkeypatch)
    assert m.proven_urls(PUB, STATS) == {"https://good"}       # 幅や古さの断りは失敗に数えない
    assert m.proven_urls([], {}) == set()


def test_slow_proven_log_node_beats_fast_node_without_logs(monkeypatch):
    m = _mod(monkeypatch)
    found = [(100, "https://nolog", False), (300, "https://newlog", True), (900, "https://good", True)]
    assert [u for _, u, _ in m.pick(found, {"https://good"}, 2)] == ["https://good", "https://newlog"]
    assert [u for _, u, _ in m.pick(found, set(), 3)] == ["https://newlog", "https://good", "https://nolog"]


class _R:
    def __init__(self, body):
        self.body = body

    def json(self):
        return self.body


def test_main_probes_logs_and_writes_list(monkeypatch, tmp_path):
    m = _mod(monkeypatch)
    (tmp_path / "config").mkdir()
    (tmp_path / "wiki" / "status").mkdir(parents=True)
    (tmp_path / "config" / "public_rpcs.json").write_text(json.dumps(PUB))
    (tmp_path / "wiki" / "status" / "relay_stats.json").write_text(json.dumps(STATS))
    monkeypatch.setattr(m, "ROOT", tmp_path)
    monkeypatch.setattr(m.requests, "get", lambda *a, **k: _R([{"chainId": 8453, "name": "Base", "tvl": 1,
                        "rpc": ["https://good", "https://nolog", "https://dead"]}]))

    def post(url, json, timeout):  # noqa: A002
        if url == "https://dead":
            raise OSError("down")
        if json["method"] == "eth_getLogs":
            f = json["params"][0]
            assert int(f["toBlock"], 16) - int(f["fromBlock"], 16) == m.LOG_SPAN - 1 and f["address"]
            return _R({"result": []} if url == "https://good" else {"error": {"code": -32601}})
        return _R({"result": hex(8453) if json["method"] == "eth_chainId" else hex(5000)})
    monkeypatch.setattr(m.requests, "post", post)
    m.main()
    out = json.loads((tmp_path / "config" / "public_rpcs.json").read_text())
    assert [(e["url"], e["logs"]) for e in out[0]["endpoints"]] == [("https://good", True), ("https://nolog", False)]


def test_abra_is_reviewed_and_pinned():
    sys.path.insert(0, str(ROOT))
    from live import ai_live
    u = "fb_liq_abra_weth_arb"
    src = (ROOT / "bots" / u / "live" / "Contract.sol").read_text(encoding="utf-8")
    assert u in ai_live.jload(ROOT / "live" / "ai_reviewed.json", {}) and not ai_live.changed_after_review(u, src)
    assert "0x82af49447d8a07e3bd95bd0d56f35241523fbab1" in {a.lower() for a in ai_live.CASH["arbitrum"]}   # 利益の WETH は換金できるお金
