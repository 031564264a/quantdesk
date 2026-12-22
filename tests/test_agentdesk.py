import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
import yaml

from quantdesk.agentdesk import cli
from quantdesk.agentdesk.gates import check_bot, check_judge
from quantdesk.agentdesk.rpc_relay import Provider, Router
from quantdesk.agentdesk.store import Store
from quantdesk.agentdesk.wiki import DuplicatePage, Wiki

ROOT = Path(__file__).resolve().parents[1]
CFG = yaml.safe_load(open(ROOT / "config/agentdesk.yaml", encoding="utf-8"))


def test_wiki_refuses_duplicates_and_caps_results(tmp_path):
    w = Wiki(tmp_path / "w", k=3)
    a = w.write("Base 清算 ボーナス", "Aave v3 の清算ボーナスは5%。", "mechanism", "earner/ds")
    with pytest.raises(DuplicatePage):
        w.write("Base 清算 ボーナス まとめ", "Aave v3 の清算ボーナスは5%。", "mechanism", "earner/opus")
    w.write(a and "x", "追記", "mechanism", "earner/opus", update=a)
    topics = ["Curve 旧版プール 流動性", "Morpho 凍結市場の小口", "Compound v2 残高",
              "Aerodrome 投票報酬 期限", "Uniswap v2 移行前ペア", "Balancer 古いプール 手数料"]
    for t in topics:
        w.write(t, f"{t}: 残高と参加者を測定。結論は取れない。", "result", "earner/ds")
    assert len(w.search("プール 調査 流動性")) <= 3
    ev = w.evaluate([{"q": "清算 ボーナス", "expect": a}])
    assert ev["recall@3"] == 1.0
    assert "追記" in w.load(a).body


def fake_send(results):
    def send(p, payload):
        r = results[p.name]
        if isinstance(r, Exception):
            raise r
        return r, 5.0
    return send


def test_router_lanes_cooldown_cache():
    t = [0.0]
    a = Provider("a", ["base"], "u", rps=100, monthly=100, lanes=["live", "paper", "research"])
    b = Provider("b", ["base"], "u", rps=100, monthly=100, lanes=["live", "paper", "research"])
    r = Router([a, b], reserve_for_live=0.2, research_reserve_block=0.5, cache_ttl=2, clock=lambda: t[0], sleep=lambda s: None, max_waits=3)
    ok = {"jsonrpc": "2.0", "id": 1, "result": "0x1"}
    # a がレート制限 → クールダウンして b に回る
    res = r.call("paper", "base", "eth_blockNumber", [], fake_send({"a": {"error": {"code": 429}}, "b": ok}))
    assert res["result"] == "0x1" and a.cooldown_until > 0
    # 不変メソッドはキャッシュ
    r.call("paper", "base", "eth_chainId", [], fake_send({"a": ok, "b": ok}))
    r.call("paper", "base", "eth_chainId", [], fake_send({"a": ok, "b": ok}))
    assert r.cache_hits == 1
    # 枠が減ると research が先に断られ、live は残り枠を使える
    a.used_month = b.used_month = 85
    t[0] = 1000
    assert "error" in r.call("research", "base", "eth_gasPrice", [], fake_send({"a": ok, "b": ok}))
    assert "error" in r.call("paper", "base", "eth_gasPrice", [], fake_send({"a": ok, "b": ok}))
    assert r.call("live", "base", "eth_gasPrice", [1], fake_send({"a": ok, "b": ok}))["result"] == "0x1"


def make_bot(tmp_path, code="import json\n", **over):
    d = tmp_path / "bots" / "b1"
    d.mkdir(parents=True)
    (d / "bot.py").write_text(code)
    m = {"name": "b1", "author": "earner/deepseek", "category": "liquidation", "chain": "base",
         "balance_usd": 20, "max_loss_usd": 1, "guarantor": "flashloan_revert", "legal": "ok",
         "expectation": {"ev_usd_per_event": 0.5, "good_signs": ["x"], "bad_signs": ["y"], "waiting_for": "急落"}}
    m.update(over)
    return d, m


def test_gate_passes_clean_bot(tmp_path):
    d, m = make_bot(tmp_path)
    assert check_bot(d, m, CFG) == []


def test_gate_blocks_shared_import_banned_and_loss(tmp_path):
    d, m = make_bot(tmp_path, code="from quantdesk.onchain import arb\n# sandwich the victim\n",
                    max_loss_usd=50, guarantor="hope")
    f = " ".join(check_bot(d, m, CFG))
    assert "shared import" in f and "sandwich" in f and "max_loss_usd" in f and "guarantor" in f


def test_live_gate_total_exposure_and_daily_loss(tmp_path):
    d, m = make_bot(tmp_path)
    assert any("X" in x for x in check_bot(d, m, CFG, live_balances=95, for_live=True))
    assert any("daily loss" in x for x in check_bot(d, m, CFG, for_live=True, today_loss=-6))


def test_judge_must_differ():
    assert check_judge("earner/deepseek", "earner/opus")
    assert check_judge("earner/deepseek", "paper_judge/deepseek")
    assert check_judge("earner/deepseek", "paper_judge/opus") is None


def test_objective_subtracts_costs(tmp_path):
    st = Store(tmp_path / "s.db")
    st.add_pnl("b1", 10)
    st.add_pnl("b2", -1)
    st.add_cost("llm", "earner", 6)
    o = st.objective()
    assert o["J"] == pytest.approx(3.0)


def test_cli_flow(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    shutil.copytree(ROOT / "config", tmp_path / "config")
    run = lambda *a: cli.main(list(a))  # noqa: E731
    run("bot", "new", "b1", "--author", "earner/deepseek")
    with pytest.raises(SystemExit):           # テンプレートのままでは関門を通らない
        run("bot", "submit", "b1")
    man = yaml.safe_load((tmp_path / "bots/b1/manifest.yaml").read_text(encoding="utf-8"))
    man.update({"balance_usd": 10, "max_loss_usd": 1, "guarantor": "atomic_revert",
                "expectation": {"ev_usd_per_event": 1, "good_signs": ["a"], "bad_signs": ["b"], "waiting_for": "c"}})
    (tmp_path / "bots/b1/manifest.yaml").write_text(yaml.safe_dump(man, allow_unicode=True), encoding="utf-8")
    run("bot", "submit", "b1")
    with pytest.raises(SystemExit):           # 同じモデルは判定できない
        run("bot", "judge", "b1", "promote", "--by", "paper_judge/deepseek")
    run("bot", "judge", "b1", "promote", "--by", "paper_judge/opus", "--reason", "検知・模擬送信OK")
    st = Store("state/agentdesk.db")
    assert st.bot("b1")["state"] == "live"
    run("propose", "--kind", "money", "--title", "有料RPC $10/月", "--body", "遅延 250ms 短縮", "--by", "researcher/opus")
    run("answer", "1", "adopt")
    assert st.proposals("pending") == []


def test_router_waits_when_only_rps_limited():
    t = [0.0]
    p = Provider("p", ["eth"], "u", rps=1, monthly=1000, lanes=["research"])

    def sleep(sec):
        t[0] += sec
    r = Router([p], clock=lambda: t[0], sleep=sleep)
    ok = {"jsonrpc": "2.0", "id": 1, "result": "0x1"}
    send = lambda prov, payload: (ok, 1.0)  # noqa: E731
    assert r.call("research", "eth", "eth_getLogs", [{"a": 1}], send)["result"] == "0x1"
    assert r.call("research", "eth", "eth_getLogs", [{"a": 2}], send)["result"] == "0x1"   # 待ってから送れる
    assert t[0] >= 1.0


def test_chain_ledger_parse_and_markets(tmp_path):
    import sqlite3
    import pytest
    pytest.importorskip("Crypto")
    from quantdesk.agentdesk import chain_ledger as L
    w = lambda x: format(x, "064x")
    a = lambda h: "0x" + "0" * 24 + h * 40
    lg = {"topics": [L.AAVE_LIQ, a("1"), a("2"), a("3")], "data": "0x" + w(5) + w(7) + "0" * 24 + "4" * 40 + w(0)}
    ev = L.parse(L.SOURCES[0], lg)
    assert ev["collateral"] == "0x" + "1" * 40 and ev["liquidator"] == "0x" + "4" * 40
    assert ev["repaid"] == 5 and ev["seized"] == 7
    con = sqlite3.connect(tmp_path / "l.db")
    con.executescript(L.SCHEMA)
    import time
    now = int(time.time())
    for i, s in enumerate(["0xa", "0xa", "0xb"]):
        con.execute("insert into events values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    ("base", "aave_v3", 1, now, f"0x{i}", 0, "", "0xc", "0xd", "0xe", "1", "1", s, s, "0xf", "1000"))
    m = L.markets(con, 1)
    assert m[0]["liquidations"] == 3 and m[0]["senders"] == 2 and m[0]["top_share"] == 0.67
    assert L.earners(con, 1)[0]["sender"] == "0xa"


def test_router_cache_bounded_and_no_logs():
    from quantdesk.agentdesk import rpc_relay as rr
    from quantdesk.agentdesk.rpc_relay import Provider, Router
    t = [0.0]
    a = Provider("a", ["arbitrum"], "http://a", 1000, 10**9, ["paper"])
    r = Router([a], reserve_for_live=0.2, research_reserve_block=0.5, cache_ttl=2, clock=lambda: t[0], sleep=lambda s: None)
    send = lambda p, payload: ({"result": "0x1"}, 1.0)  # noqa: E731
    for i in range(rr.CACHE_MAX_ENTRIES + 50):
        r.call("paper", "arbitrum", "eth_call", [{"i": i}], send)
    assert len(r.cache) <= rr.CACHE_MAX_ENTRIES
    r.call("paper", "arbitrum", "eth_getLogs", [{"fromBlock": "0x1"}], send)
    r.call("paper", "arbitrum", "eth_getLogs", [{"fromBlock": "0x1"}], send)
    assert not any(k[1] == "eth_getLogs" for k in r.cache)
    big = lambda p, payload: ({"result": "0x" + "00" * rr.CACHE_MAX_ITEM_BYTES}, 1.0)  # noqa: E731
    r.call("paper", "arbitrum", "eth_call", [{"big": 1}], big)
    assert ("arbitrum", "eth_call", '[{"big": 1}]') not in r.cache


def test_router_fails_over_on_plan_errors():
    """無料枠・未対応のエラーは呼び出し元へ返さず、同じチェーンの別の提供元に回す（2026-12-13 celo・mantle・plasma）。"""
    from quantdesk.agentdesk.rpc_relay import Provider, Router, is_plan_error
    t = [0.0]
    d = Provider("drpc", ["celo"], "http://d", 1000, 10**9, ["paper"])
    f = Provider("forno", ["celo"], "http://f", 1000, 10**8, ["paper"])   # 月枠が小さい＝後回しにされる側
    r = Router([d, f], clock=lambda: t[0], sleep=lambda s: None)

    def send(p, payload):
        if p.name == "drpc":
            return {"error": {"code": -32601, "message": "the method eth_blockNumber does not exist/is not available"}}, 1.0
        return {"result": "0x10"}, 1.0
    assert r.call("paper", "celo", "eth_blockNumber", [], send)["result"] == "0x10"
    assert d.bad_methods.get("eth_blockNumber", 0) > 0 and d.cooldown_until == 0   # メソッドだけ外す
    calls = d.calls
    r.call("paper", "celo", "eth_chainId", [], send)   # 別メソッドはまだ drpc を試してよい
    assert d.calls == calls + 1
    # 無料枠のエラーは提供元ごと外す
    m = Provider("drpc_m", ["mantle"], "http://m", 1000, 10**9, ["paper"])
    r2 = Router([m], clock=lambda: t[0], sleep=lambda s: None)
    out = r2.call("paper", "mantle", "eth_call", [{}], lambda p, x: ({"error": {"code": 35, "message": "this method is not on the free plan, please upgrade"}}, 1.0))
    assert "free plan" in out["error"]["message"] and m.cooldown_until > 0
    # 引数の誤りや revert は提供元の問題ではない
    assert not is_plan_error({"code": -32000, "message": "block range too large"})
    assert not is_plan_error({"code": 3, "message": "execution reverted: market does not exist"})


def test_router_moves_address_required_getlogs_to_next_provider():
    """allnodes/publicnode の -32701「Please specify an address」は、提供元を止めずにその要求だけ別の提供元へ（2026-12-14 ink・soneium）。"""
    from quantdesk.agentdesk.rpc_relay import Provider, Router
    t = [0.0]
    pn = Provider("ink_pub1", ["ink"], "http://pn", 1000, 10**9, ["paper"])
    gel = Provider("ink_pub0", ["ink"], "http://gel", 1000, 10**8, ["paper"])
    r = Router([pn, gel], clock=lambda: t[0], sleep=lambda s: None)
    msg = "Please specify an address in your request or, to remove restrictions, order a dedicated full node here"

    def send(p, payload):
        if p.name == "ink_pub1" and payload["method"] == "eth_getLogs":
            return {"error": {"code": -32701, "message": msg}}, 1.0
        return {"result": [] if payload["method"] == "eth_getLogs" else "0x1"}, 1.0
    assert r.call("paper", "ink", "eth_getLogs", [{"fromBlock": "0x1", "toBlock": "0x2"}], send)["result"] == []
    assert pn.cooldown_until == 0 and not pn.bad_methods          # 提供元は止めない
    assert r.call("paper", "ink", "eth_blockNumber", [], send)["result"] == "0x1"
    # どこも受け付けなければ元のエラーを返す（呼び出し側が address で分けて取り直す）
    r2 = Router([pn], clock=lambda: t[0], sleep=lambda s: None)
    out = r2.call("paper", "ink", "eth_getLogs", [{"fromBlock": "0x1", "toBlock": "0x2"}], send)
    assert out["error"]["code"] == -32701


def test_router_moves_archive_refusal_to_next_provider():
    """publicnode の -32602「Archive requests require a personal token」は別の提供元へ回し、提供元は止めない（2026-12-14 arbitrum）。"""
    from quantdesk.agentdesk.rpc_relay import Provider, Router
    pn = Provider("arb_publicnode", ["arbitrum"], "http://pn", 1000, 10**9, ["research"])
    arb1 = Provider("arb_public", ["arbitrum"], "http://arb1", 1000, 10**8, ["research"])
    r = Router([pn, arb1], clock=lambda: 0.0, sleep=lambda s: None)
    msg = "Archive requests require a personal token. Get one at: https://www.allnodes.com/publicnode"

    def send(p, payload):
        if p.name == "arb_publicnode" and payload["method"] == "eth_getLogs":
            return {"error": {"code": -32602, "message": msg}}, 1.0
        return {"result": [] if payload["method"] == "eth_getLogs" else "0x1"}, 1.0
    assert r.call("research", "arbitrum", "eth_getLogs", [{"fromBlock": "0x1", "toBlock": "0x2"}], send)["result"] == []
    assert pn.cooldown_until == 0 and not pn.bad_methods
