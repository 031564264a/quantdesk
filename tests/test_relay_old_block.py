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
