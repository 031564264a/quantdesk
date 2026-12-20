from quantdesk.agentdesk.rpc_relay import REQUEST_SHAPE_CODES, REQUEST_SHAPE_ERR


def test_old_block_errors_go_to_other_providers():
    for msg in ["keyless requests are served for the most recent 10000 blocks only; block 69764724 is older",
                "missing trie node 0xabc (path )", "Payload Too Large", "header not found"]:
        assert REQUEST_SHAPE_ERR.search(msg), msg
    assert 413 in REQUEST_SHAPE_CODES


def test_normal_errors_are_not_rerouted():
    for msg in ["execution reverted", "insufficient funds"]:
        assert not REQUEST_SHAPE_ERR.search(msg)


def test_fresh_skips_cache():
    from quantdesk.agentdesk.rpc_relay import Provider, Router
    t = [0.0]
    a = Provider("a", ["base"], "u", rps=100, monthly=100, lanes=["live", "paper", "research"])
    r = Router([a], reserve_for_live=0.2, research_reserve_block=0.5, cache_ttl=2, clock=lambda: t[0],
               sleep=lambda s: None, max_waits=3)
    n = [0]

    def send(p, payload):
        n[0] += 1
        return {"jsonrpc": "2.0", "id": 1, "result": hex(n[0])}, 1.0

    r.call("paper", "base", "eth_blockNumber", [], send)
    r.call("paper", "base", "eth_blockNumber", [], send)            # キャッシュから
    assert n[0] == 1
    r.call("paper", "base", "eth_blockNumber", [], send, fresh=True)  # 毎回取りに行く
    assert n[0] == 2


def test_live_falls_back_to_public_after_keyed_cooldown():
    """20:30：Base の live のキー付き提供元が両方冷まされても、公開ノードで live が通る。キー付きが使えるときはキー付き。"""
    from quantdesk.agentdesk import rpc_relay as rr
    keyed = rr.Provider("alchemy_base", ["base"], "http://k", 5, 1000, ["live", "paper"])
    pub = rr.Provider("pub_base_0", ["base"], "http://p", 4, 1000, ["paper", "research", "live"])
    r = rr.Router([keyed, pub], 0.2, 0.3, 2)
    assert r.pick("live", "base").name == "alchemy_base"
    keyed.cooldown_until = r.clock() + 3600
    assert r.pick("live", "base").name == "pub_base_0"


def test_public_tier_getlogs_refusal_is_plan_error():
    """12-15 23:20：公開ノードの『methods disabled on public tier』（-32600）は、そのメソッドだけ別の提供元へ回す。"""
    from quantdesk.agentdesk import rpc_relay
    err = {"code": -32600, "message": "Heavy indexing, filter, debug, and trace methods disabled on public tier. "
                                      "Auto-mint a Pro key via HTTP 402 USDC at POST https://example/v1/x402/mint"}
    assert rpc_relay.is_plan_error(err)


def test_infura_402_payment_required_is_plan_error():
    """12-20：Infura の 402 Payment Required は別の提供元へ回す（呼び出し元へ返さない）。"""
    from quantdesk.agentdesk import rpc_relay
    err = {"code": 402, "message": "{'code': -32005, 'message': 'Payment Required', 'data': {'see': 'https://infura.io/dashboard'}}"}
    assert rpc_relay.is_plan_error(err)
    assert rpc_relay.is_plan_error({"code": -32005, "message": "Payment Required"})


def test_blockvectra_state_window_goes_to_other_provider():
    """12-20：blockvectra の -32011 state_window はその要求だけ別の提供元へ回し、提供元は止めない。"""
    from quantdesk.agentdesk.rpc_relay import Provider, Router
    a = Provider("a", ["linea"], "u", 1000, 10 ** 6, ["paper"])
    b = Provider("b", ["linea"], "u", 1000, 10 ** 6, ["paper"])
    r = Router([a, b], 0.2, 0.3, 2, clock=lambda: 0.0, sleep=lambda s: None, max_waits=3)

    def send(p, payload):
        if p.name == "a":
            return {"jsonrpc": "2.0", "id": 1, "error": {"code": -32011, "message": "state_window; see https://blockvectra.com/go/state_window?chain=linea_mainnet",
                                                         "data": {"reason": "state_window"}}}, 1.0
        return {"jsonrpc": "2.0", "id": 1, "result": [{"blockNumber": "0x64"}]}, 1.0

    for _ in range(3):
        res = r.call("paper", "linea", "eth_getLogs", [{"fromBlock": hex(100), "toBlock": hex(100), "address": "0x1"}], send)
        assert res["result"] == [{"blockNumber": "0x64"}]
    assert a.cooldown_until <= 0.0 and "eth_getLogs" not in a.bad_methods


def _router(provs):
    from quantdesk.agentdesk.rpc_relay import Router
    return Router(provs, 0.2, 0.3, 2, clock=lambda: 0.0, sleep=lambda s: None, max_waits=3)


def test_log_range_error_learns_limit_and_splits():
    """12-16 06:30：「range must not exceed 25 blocks」を覚え、中継が 25 ブロックずつに分けて読み、つないで返す。"""
    from quantdesk.agentdesk.rpc_relay import Provider
    a = Provider("a", ["eth"], "u", 1000, 10 ** 6, ["paper"])
    r = _router([a])
    seen = []

    def send(p, payload):
        q = payload["params"][0]
        f, t = int(q["fromBlock"], 16), int(q["toBlock"], 16)
        seen.append((f, t))
        if t - f + 1 > 25:
            return {"jsonrpc": "2.0", "id": 1, "error": {"code": -32600, "message": "log query range must not exceed 25 blocks"}}, 1.0
        return {"jsonrpc": "2.0", "id": 1, "result": [{"blockNumber": hex(f)}]}, 1.0

    res = r.call("paper", "eth", "eth_getLogs", [{"fromBlock": hex(100), "toBlock": hex(159), "address": "0x1"}], send)
    assert a.log_range["eth"] == 25
    assert [int(x["blockNumber"], 16) for x in res["result"]] == [100, 125, 150]
    assert r.split_calls == 1


def test_log_range_error_reads_data_max():
    """12-19 meta（P92）：blockvectra の logs_range_too_large は文に数が無く data.max=100 にある。それを覚えて 100 ずつ読む。"""
    from quantdesk.agentdesk.rpc_relay import Provider
    a = Provider("a", ["base"], "u", 1000, 10 ** 6, ["paper"])
    r = _router([a])

    def send(p, payload):
        q = payload["params"][0]
        f, t = int(q["fromBlock"], 16), int(q["toBlock"], 16)
        if t - f + 1 > 100:
            return {"jsonrpc": "2.0", "id": 1, "error": {"code": -32602, "message": "logs_range_too_large; see https://example/go/logs_range_too_large?chain=base_mainnet",
                                                         "data": {"reason": "logs_range_too_large", "max": 100, "retryable": False}}}, 1.0
        return {"jsonrpc": "2.0", "id": 1, "result": [{"blockNumber": hex(f)}]}, 1.0

    res = r.call("paper", "base", "eth_getLogs", [{"fromBlock": hex(1000), "toBlock": hex(1249), "address": "0x1"}], send)
    assert a.log_range["base"] == 100
    assert [int(x["blockNumber"], 16) for x in res["result"]] == [1000, 1100, 1200]


def test_method_not_supported_underscore_goes_to_other_provider():
    """12-19 meta：「method_not_supported」（下線つき）を返す提供元は eth_getLogs だけ外し、別の提供元の結果を返す。"""
    from quantdesk.agentdesk.rpc_relay import Provider, is_plan_error
    assert is_plan_error({"message": "method_not_supported"})
    assert is_plan_error({"message": "method_not_found"})
    bad = Provider("bad", ["ink"], "u", 1000, 10 ** 6, ["research"])
    good = Provider("good", ["ink"], "u", 1000, 10 ** 6, ["research"])
    r = _router([bad, good])

    def send(p, payload):
        if p.name == "bad":
            return {"jsonrpc": "2.0", "id": 1, "error": "method_not_supported"}, 1.0
        return {"jsonrpc": "2.0", "id": 1, "result": [{"blockNumber": "0x1"}]}, 1.0

    for _ in range(2):
        res = r.call("research", "ink", "eth_getLogs", [{"fromBlock": hex(1000), "toBlock": hex(1009), "address": "0x1"}], send)
        assert res["result"] == [{"blockNumber": "0x1"}]
    assert "eth_getLogs" in bad.bad_methods


def test_range_error_variants():
    from quantdesk.agentdesk.rpc_relay import range_limit
    for msg, n in [("block range exceeds maximum 500", 500), ("eth_getLogs is limited to 10000 block range", 10000),
                   ("query exceeds max block range 2000", 2000), ("Log response size exceeded. You can make eth_getLogs requests with up to a 2000 block range", 2000)]:
        assert range_limit(msg) == n, msg
    assert range_limit("execution reverted") is None
    assert range_limit("keyless requests are served for the most recent 10000 blocks only") is None


def test_lagging_provider_skipped_for_new_blocks():
    """遅れている提供元（head が要るブロックより前）には、その先のブロックの eth_getLogs を送らない。"""
    from quantdesk.agentdesk.rpc_relay import Provider
    slow = Provider("slow", ["base"], "u", 1000, 10 ** 6, ["paper"])
    fast = Provider("fast", ["base"], "u", 1000, 10 ** 6, ["paper"])
    slow.heads["base"], fast.heads["base"] = 100, 200
    used = []

    def send(p, payload):
        used.append(p.name)
        return {"jsonrpc": "2.0", "id": 1, "result": []}, 1.0
    r = _router([slow, fast])
    for _ in range(3):
        r.call("paper", "base", "eth_getLogs", [{"fromBlock": hex(150), "toBlock": hex(160)}], send)
    assert set(used) == {"fast"}


def test_address_count_limit_goes_to_other_providers():
    assert REQUEST_SHAPE_ERR.search("A maximum of 10 addresses is allowed. No limit on a dedicated node: https://www.allnodes.com")


def test_empty_logs_are_double_checked():
    """12-16 07:20：ログを出さない提供元の空の [] を、別の提供元で 1 回確かめる。中身が出たら最初の提供元の getLogs を外す。"""
    from quantdesk.agentdesk.rpc_relay import Provider
    bad = Provider("bad", ["base"], "u", 1000, 10 ** 9, ["paper"])
    good = Provider("good", ["base"], "u", 1000, 10 ** 8, ["paper"])   # 残りの枠が少ないので後に選ばれる
    used = []

    def send(p, payload):
        used.append(p.name)
        return {"jsonrpc": "2.0", "id": 1, "result": [] if p.name == "bad" else [{"blockNumber": "0x1"}]}, 1.0
    r = _router([bad, good])
    q = [{"fromBlock": hex(100), "toBlock": hex(400), "address": ["0x1"]}]
    res = r.call("paper", "base", "eth_getLogs", q, send)
    assert used == ["bad", "good"] and res["result"] and r.empty_logs_caught == 1
    assert bad.bad_methods.get("eth_getLogs")
    used.clear()
    r.call("paper", "base", "eth_getLogs", q, send)     # 2 回目は good だけ（bad の getLogs は外れている）
    assert used == ["good"]


def test_empty_logs_agreed_are_returned():
    from quantdesk.agentdesk.rpc_relay import Provider
    a = Provider("a", ["base"], "u", 1000, 10 ** 9, ["paper"])
    b = Provider("b", ["base"], "u", 1000, 10 ** 8, ["paper"])
    used = []

    def send(p, payload):
        used.append(p.name)
        return {"jsonrpc": "2.0", "id": 1, "result": []}, 1.0
    r = _router([a, b])
    res = r.call("paper", "base", "eth_getLogs", [{"fromBlock": hex(100), "toBlock": hex(400)}], send)
    assert res["result"] == [] and used == ["a", "b"] and not a.bad_methods


def test_drpc_ranges_over_free_plan_is_range_limit_not_cooldown():
    """12-20 meta（P116）：dRPC の「ranges over 100 blocks are not supported on free plan」は範囲の上限。
    100 を覚えて分けて読み、提供元ごと 1 時間外さない。ほかの無料枠の文面の振り分けは変えない。"""
    from quantdesk.agentdesk.rpc_relay import Provider, range_limit_err, is_plan_error
    msg = "ranges over 100 blocks are not supported on free plan"
    assert range_limit_err({"code": 35, "message": msg}) == 100
    assert range_limit_err({"code": -32600, "message": "block range exceeds 10000"}) == 10000
    assert range_limit_err({"code": 35, "message": "Request timeout on the free plan, please upgrade to paid plan"}) is None
    assert is_plan_error({"code": 35, "message": "method is not available on free plan"})
    a = Provider("a", ["eth"], "u", 1000, 10 ** 6, ["paper"])
    r = _router([a])

    def send(p, payload):
        q = payload["params"][0]
        f, t = int(q["fromBlock"], 16), int(q["toBlock"], 16)
        if t - f + 1 > 100:
            return {"jsonrpc": "2.0", "id": 1, "error": {"code": 35, "message": msg}}, 1.0
        return {"jsonrpc": "2.0", "id": 1, "result": [{"blockNumber": hex(f)}]}, 1.0

    res = r.call("paper", "eth", "eth_getLogs", [{"fromBlock": hex(1000), "toBlock": hex(1249), "address": "0x1"}], send)
    assert a.log_range["eth"] == 100
    assert [int(x["blockNumber"], 16) for x in res["result"]] == [1000, 1100, 1200]
    assert a.cooldown_until == 0 or a.cooldown_until < r.clock() + 60
    assert a.errors["plan_limited"] == 0


def test_chainstack_archive_refusal_blocks_method_only():
    """12-20 meta（P115）：chainstack の「Archive, Debug and Trace requests are not available on your current plan」は
    eth_getLogs だけ外し、提供元ごと（eth_call まで）1 時間外さない。"""
    from quantdesk.agentdesk.rpc_relay import Provider
    a = Provider("a", ["eth"], "u", 1000, 10 ** 6, ["paper"])
    r = _router([a])
    msg = ("Archive, Debug and Trace requests are not available on your current plan. "
           "Visit https://console.chainstack.com/user/settings/billing to upgrade..")

    def send(p, payload):
        if p is a and payload["method"] == "eth_getLogs":
            return {"jsonrpc": "2.0", "id": 1, "error": {"code": -32002, "message": msg}}, 1.0
        return {"jsonrpc": "2.0", "id": 1, "result": []}, 1.0

    r.call("paper", "eth", "eth_getLogs", [{"fromBlock": hex(1), "toBlock": hex(5), "address": "0x1"}], send)
    assert a.errors["plan_limited"] == 1
    assert "eth_getLogs" in a.bad_methods
    assert a.cooldown_until < r.clock() + 60
