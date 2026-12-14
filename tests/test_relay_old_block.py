from quantdesk.agentdesk.rpc_relay import REQUEST_SHAPE_CODES, REQUEST_SHAPE_ERR


def test_old_block_errors_go_to_other_providers():
    for msg in ["keyless requests are served for the most recent 10000 blocks only; block 69764724 is older",
                "missing trie node 0xabc (path )", "Payload Too Large", "header not found"]:
        assert REQUEST_SHAPE_ERR.search(msg), msg
    assert 413 in REQUEST_SHAPE_CODES


def test_normal_errors_are_not_rerouted():
    for msg in ["execution reverted", "insufficient funds"]:
        assert not REQUEST_SHAPE_ERR.search(msg)
