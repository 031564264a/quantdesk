"""12-16 06:30 の再設計（機会カード・型・市場の表）のテスト。"""
import importlib.util
import json
from pathlib import Path

from eth_abi import encode

ROOT = Path(__file__).resolve().parents[1]


def _load(name, rel):
    s = importlib.util.spec_from_file_location(name, ROOT / rel)
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


CF = _load("cardfill", "agents/cardfill.py")
WD = _load("wiki_digest", "tools/wiki_digest.py")
POOL, ROUTER, WN, FAC = "0x" + "11" * 20, "0x" + "22" * 20, "0x" + "33" * 20, "0x" + "44" * 20
CARD = {"id": "liq_aave_fork:aave_x", "template": "liq_aave_fork", "chain": "scroll", "pool": POOL, "wnative": WN, "evidence": []}


def fake_rpc(weth=WN):
    def rpc(chain, method, params, timeout=15):
        if method == "eth_chainId":
            return "0x82750"
        if method == "eth_blockNumber":
            return "0x1000"
        if method == "eth_getBlockByNumber":
            return {"timestamp": hex(10_000 if params[0] == "0x1000" else 10_000 - 300)}
        if method == "eth_getCode":
            return "0x6000"
        if method == "eth_call":
            to, sel = params[0]["to"], params[0]["data"]
            if sel == "0x" + CF.kec("getReservesList()")[:4].hex():
                return "0x" + encode(["address[]"], [[WN]]).hex()
            if sel == "0x" + CF.kec("WETH9()")[:4].hex():
                return "0x" + encode(["address"], [weth]).hex()
            return "0x" + encode(["address"], [FAC]).hex()
        raise AssertionError(method)
    return rpc


def test_cardfill_accepts_matching_router(monkeypatch):
    monkeypatch.setattr(CF, "rpc", fake_rpc())
    problems, e = CF.check_liq_aave_fork(CARD, "scroll", {"router": ROUTER, "pool": "0x" + "99" * 20})
    assert problems == []
    assert e["pool"] == POOL and e["chain_id"] == 534352 and e["block_sec"] == 3.0 and e["log_chunk"] == 2000


def test_cardfill_rejects_wrong_router_and_chain(monkeypatch):
    monkeypatch.setattr(CF, "rpc", fake_rpc(weth="0x" + "55" * 20))
    problems, _ = CF.check_liq_aave_fork(CARD, "scroll", {"router": ROUTER})
    assert any("WETH9" in p for p in problems)
    problems, _ = CF.check_liq_aave_fork(CARD, "base", {"router": ROUTER})
    assert any("チェーン" in p for p in problems)
    problems, _ = CF.check_liq_aave_fork(CARD, "scroll", {"router": "unknown"})
    assert problems == ["router がアドレスでない"]


def test_market_table_marks_low_competition_targets(monkeypatch):
    monkeypatch.setattr(WD, "FOCUS_CHAINS", set())   # 点数の式だけを見る（チェーンの絞り込みは下の試験）
    b = {"u_liq_missed": {"latest": {"summary_24h": {
        "busy": {"count": 50, "net_pos_usd": 500, "n_liquidators": 9, "slow_share": 0.05},
        "quiet": {"count": 4, "net_pos_usd": 12, "n_liquidators": 1, "slow_share": 0.0},
        "slow": {"count": 9, "net_pos_usd": 30, "n_liquidators": 6, "speed": {">300s": 4, "same_block": 4, "not_checked": 3}},
        "dust": {"count": 9, "net_pos_usd": 0, "n_liquidators": 1}}}}}
    rows = WD.markets(b, {})
    by = {r["market"]: r for r in rows}
    assert by["slow"]["slow_share"] == 0.5 and by["dust"]["score"] == 0 and not by["dust"]["target"]
    # 点数＝純益×(遅い割合+0.1)÷清算者：quiet 12×0.1/1=1.2、slow 30×0.6/6=3.0、busy 500×0.15/9=8.33
    assert [r["market"] for r in rows[:3]] == ["busy", "slow", "quiet"] and all(by[m]["target"] for m in ("busy", "slow", "quiet"))


def test_focus_chains_limit_targets_and_cards(monkeypatch):
    """12-16 07:45 オーナー指示：狙う市場とカードは Arbitrum・Ethereum・HyperEVM だけ。表には全チェーンを残す。"""
    monkeypatch.setattr(WD, "FOCUS_CHAINS", {"arbitrum", "ethereum", "hyperevm"})
    monkeypatch.setattr(WD, "covered_liq_aave", lambda: set())
    monkeypatch.setattr(WD, "live_chains", lambda: {"arbitrum"})
    monkeypatch.setattr(WD, "builder_attempts", lambda: {})
    b = {"u_liq_missed": {"latest": {"summary_24h": {
        "aave_base": {"count": 50, "net_pos_usd": 900, "n_liquidators": 2, "slow_share": 0.5},
        "hyperlend_hyperevm": {"count": 5, "net_pos_usd": 40, "n_liquidators": 3, "slow_share": 0.2}}}}}
    srcs = {"aave_base": {"chain": "base", "kind": "aave", "addr": POOL, "native": WN},
            "hyperlend_hyperevm": {"chain": "hyperevm", "kind": "aave", "addr": POOL, "native": WN}}
    rows = WD.markets(b, srcs)
    by = {r["market"]: r for r in rows}
    assert len(rows) == 2 and not by["aave_base"]["target"] and by["hyperlend_hyperevm"]["target"]
    cds = WD.cards(rows, b, {"liq_aave_fork": {"status": "ready"}})
    assert [c["market"] for c in cds] == ["hyperlend_hyperevm"] and cds[0]["live_allowed"] is False


def test_liq_flash_l2_targets_overlay(tmp_path):
    m = _load("lfl2", "live/bots/liq_flash_l2/bot.py")
    p = tmp_path / "t.json"
    p.write_text(json.dumps({"scroll": {"chain_id": 534352, "pool": POOL, "router": ROUTER, "wnative": WN, "block_sec": 3, "log_chunk": 2000},
                             "base": {"chain_id": 1}, "ink": {"pool": POOL}}))
    t = m.load_targets(p)
    assert list(t) == ["scroll"] and t["scroll"]["l1_fee_usd"] == 0.0   # 既にある base・欄の足りない ink は入れない
    assert json.loads((ROOT / "live" / "bots" / "liq_flash_l2" / "targets.json").read_text()) is not None


def test_anthropic_backend_shapes_reply(monkeypatch):
    """12-16 06:40：Fable 5.2（Anthropic の Messages API）の返事を OpenAI と同じ形にして、JSON だけを取り出す。"""
    import requests
    monkeypatch.setenv("DS_API_URL", "https://api.anthropic.com/v1/messages")
    monkeypatch.setenv("DS_MODEL", "claude-fable-5-2")
    monkeypatch.setenv("DS_LLM_NAME", "fable")
    monkeypatch.setenv("DS_API_KEY", "k")
    ds = _load("dsb", "agents_ds/builder.py")
    seen = {}

    def post(url, headers=None, json=None, timeout=None):
        seen.update(url=url, headers=headers, body=json)
        r = requests.Response()
        r.status_code = 200
        r._content = __import__("json").dumps({"content": [{"type": "text", "text": 'ok {"kind": "skip", "why": "x"}'}],
                                               "usage": {"input_tokens": 3, "output_tokens": 4}}).encode()
        return r
    monkeypatch.setattr(ds.requests, "post", post)
    monkeypatch.setattr(ds, "ROOT", Path("/tmp/_fable_test"))
    Path("/tmp/_fable_test").mkdir(parents=True, exist_ok=True)
    assert ds.ask_llm("sys", "user") == {"kind": "skip", "why": "x"}
    assert seen["body"]["model"] == "claude-fable-5-2" and seen["body"]["system"] == "sys"
    assert seen["headers"]["x-api-key"] == "k" and seen["headers"]["anthropic-version"] == "2023-06-01"


def test_related_pages_with_empty_market_does_not_crash():
    """12-16 22:20：market・chain が空のカードで glob("**.md") になり、作り手が 2 時間止まっていた。"""
    import importlib.util
    s = importlib.util.spec_from_file_location("cf_empty", ROOT / "agents" / "cardfill.py")
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    m.related_pages({"market": "", "chain": "", "liquidators": [""]})
    m.related_pages({"market": None, "chain": "**", "liquidators": [None]})
