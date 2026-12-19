"""tools/rpc_requests.py（クラウドの役の RPC の依頼に、サーバーが中継で答える）のオフラインのテスト。"""
import importlib.util
import json
from pathlib import Path

spec = importlib.util.spec_from_file_location("rpc_requests", Path(__file__).resolve().parents[1] / "tools" / "rpc_requests.py")
rr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rr)

TX = "0x" + "ab" * 32
A = "0x" + "11" * 20
B = "0x" + "22" * 20
TOK = "0x" + "33" * 20


def topic(addr):
    return "0x" + "0" * 24 + addr[2:]


def fake_post(log):
    def post(url, body):
        log.append((url, body["method"]))
        m = body["method"]
        if m == "eth_getTransactionByHash":
            return {"result": {"from": A, "to": B, "input": "0x12345678ffff", "value": "0x0", "gasPrice": "0x2"}}
        if m == "eth_getTransactionReceipt":
            return {"result": {"blockNumber": "0x10", "status": "0x1", "gasUsed": "0x64", "effectiveGasPrice": "0x3", "l1Fee": "0x5",
                               "logs": [{"address": TOK, "topics": [rr.TRANSFER, topic(B), topic(A)], "data": hex(700)}]}}
        if m == "eth_getCode":
            return {"result": "0x6080"}
        return {"error": {"code": -32601, "message": "nope"}}
    return post


def write_req(root, name, obj):
    d = root / "requests" / "rpc"
    d.mkdir(parents=True, exist_ok=True)
    (d / name).write_text(json.dumps(obj), encoding="utf-8")


def test_answers_once_with_tx_flows_and_calls(tmp_path):
    write_req(tmp_path, "a.json", {"id": "scout-1", "chain": "base", "txs": [TX],
                                   "calls": [{"method": "eth_getCode", "params": [B, "latest"]},
                                             {"method": "eth_sendRawTransaction", "params": ["0x00"]}]})
    log = []
    idx = rr.step(tmp_path, post=fake_post(log))
    assert idx["answered_this_run"] == ["scout-1"] and idx["pending"] == []
    ans = json.loads((tmp_path / "data" / "rpc_answers" / "scout-1.json").read_text(encoding="utf-8"))
    t = ans["txs"][0]
    assert t["status"] == 1 and t["selector"] == "0x12345678" and t["gas_cost_wei"] == str(100 * 3 + 5)
    assert t["erc20_net"] == {A: {TOK: "700"}, B: {TOK: "-700"}}
    assert ans["calls"][0]["result"] == "0x6080"
    assert ans["calls"][1]["error"].startswith("method_not_allowed")  # 送信は受けない
    assert all(u.endswith("/research/base") for u, _ in log)  # research レーンだけ
    assert ("eth_sendRawTransaction" not in [m for _, m in log])
    # 2 回目は答え直さない
    log.clear()
    idx2 = rr.step(tmp_path, post=fake_post(log))
    assert idx2["answered_this_run"] == [] and log == []


def test_bad_request_and_budget(tmp_path):
    write_req(tmp_path, "b.json", {"id": "../etc", "chain": "base"})
    write_req(tmp_path, "c.json", {"id": "ok-2", "chain": "base", "txs": [TX, TX, TX]})
    log = []
    idx = rr.step(tmp_path, post=fake_post(log), budget=rr.Budget(2, 60))
    names = sorted(p.name for p in (tmp_path / "data" / "rpc_answers").glob("*.json"))
    assert ".._etc.json" in names  # パスを抜け出さない名前で書く
    bad = json.loads((tmp_path / "data" / "rpc_answers" / ".._etc.json").read_text(encoding="utf-8"))
    assert "error" in bad
    ans = json.loads((tmp_path / "data" / "rpc_answers" / "ok-2.json").read_text(encoding="utf-8"))
    assert len(log) == 2  # 予算 2 回で止まる
    assert ans["incomplete"] >= 1 and any(t.get("error") == "budget_exhausted" for t in ans["txs"])
    assert "ok-2" in idx["pending"]   # 予算切れの依頼は「済み」にせず、次の回にやり直す


def test_wide_get_logs_is_split(tmp_path):
    """12-18 15:40：広い範囲の eth_getLogs は LOG_CHUNK ごとに分けて読み、つなげる"""
    seen = []

    def post(url, body):
        f = body["params"][0]
        lo, hi = int(f["fromBlock"], 16), int(f["toBlock"], 16)
        seen.append((lo, hi))
        return {"result": [{"blockNumber": hex(lo)}]}
    write_req(tmp_path, "w.json", {"id": "wide-1", "chain": "base",
                                   "calls": [{"method": "eth_getLogs", "params": [{"address": B, "fromBlock": hex(1), "toBlock": hex(12000)}]}]})
    rr.step(tmp_path, post=post)
    ans = json.loads((tmp_path / "data" / "rpc_answers" / "wide-1.json").read_text(encoding="utf-8"))
    c = ans["calls"][0]
    assert c["chunks"] == 3 and len(c["result"]) == 3
    assert seen == [(1, 5000), (5001, 10000), (10001, 12000)]


def test_thousands_of_txs_in_parallel(tmp_path):
    """12-18 16:10「1 回あたり数千件」：取引 2,000 件の依頼を、1 呼び出し 5ms でも並べて数秒で答える"""
    import time as _t
    write_req(tmp_path, "big.json", {"id": "big-1", "chain": "base", "txs": ["0x%064x" % i for i in range(2000)]})
    log = []
    slow = fake_post(log)

    def post(url, body):
        _t.sleep(0.005)
        return slow(url, body)
    t0 = _t.time()
    idx = rr.step(tmp_path, post=post)
    assert idx["answered_this_run"] == ["big-1"]
    ans = json.loads((tmp_path / "data" / "rpc_answers" / "big-1.json").read_text(encoding="utf-8"))
    assert len(ans["txs"]) == 2000 and all(t.get("status") == 1 for t in ans["txs"])
    assert ans["txs"][5]["tx"] == "0x%064x" % 5      # 順番は依頼のまま
    assert _t.time() - t0 < 4000 * 0.005 / 2          # 順に読めば 20 秒


def test_relay_down_is_not_marked_done(tmp_path):
    """12-19 live-ops：中継が再起動中でつながらない回は「済み」にせず、次の回に読み直す。"""
    import urllib.error
    write_req(tmp_path, "a.json", {"id": "x-down", "chain": "base", "calls": [{"method": "eth_getCode", "params": [A, "latest"]}]})

    def down(url, body):
        raise urllib.error.URLError(ConnectionRefusedError(111, "Connection refused"))
    idx = rr.step(tmp_path, post=down)
    assert idx["answered_this_run"] == [] and idx["pending"] == ["x-down"]
    ans = json.loads((tmp_path / "data" / "rpc_answers" / "x-down.json").read_text(encoding="utf-8"))
    assert ans["relay_down"] == 1
    log = []
    idx = rr.step(tmp_path, post=fake_post(log))
    assert idx["answered_this_run"] == ["x-down"] and idx["pending"] == []


def test_small_requests_are_answered_first(tmp_path):
    """12-19：小さい確認が、大きな依頼の後ろで待たされない。"""
    import json as _j
    d = tmp_path / "requests" / "rpc"
    d.mkdir(parents=True)
    (d / "a-big.json").write_text(_j.dumps({"id": "a-big", "chain": "base", "txs": ["0x" + "11" * 32] * 50}), encoding="utf-8")
    (d / "z-small.json").write_text(_j.dumps({"id": "z-small", "chain": "base", "calls": [{"method": "eth_blockNumber", "params": []}]}), encoding="utf-8")
    import importlib.util
    from pathlib import Path as _P
    sp = importlib.util.spec_from_file_location("rpcreq_order", _P(__file__).resolve().parents[1] / "tools" / "rpc_requests.py")
    m = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m)
    assert [r["id"] for r in m.load_requests(tmp_path)] == ["z-small", "a-big"]


def test_get_logs_resplits_on_provider_max(tmp_path):
    """12-19 P92：提供元が logs_range_too_large（max 100）で断れば、100 ブロックずつに分け直して読む"""
    seen = []

    def post(url, body):
        f = body["params"][0]
        lo, hi = int(f["fromBlock"], 16), int(f["toBlock"], 16)
        seen.append((lo, hi))
        if hi - lo + 1 > 100:
            return {"error": {"code": -32602, "message": "logs_range_too_large",
                              "data": {"reason": "logs_range_too_large", "max": 100}}}
        return {"result": [{"blockNumber": hex(lo)}]}
    write_req(tmp_path, "s.json", {"id": "small-max", "chain": "base",
                                   "calls": [{"method": "eth_getLogs", "params": [{"address": B, "fromBlock": hex(1), "toBlock": hex(250)}]},
                                             {"method": "eth_getLogs", "params": [{"address": B, "fromBlock": hex(1), "toBlock": hex(7000)}]}]})
    rr.step(tmp_path, post=post)
    ans = json.loads((tmp_path / "data" / "rpc_answers" / "small-max.json").read_text(encoding="utf-8"))
    c0, c1 = ans["calls"]
    assert "error" not in c0 and len(c0["result"]) == 3 and c0["chunk_blocks"] == 100
    assert "error" not in c1 and len(c1["result"]) == 70 and c1["chunks"] == 71  # 1 回断られて 70 回
