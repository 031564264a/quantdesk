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
