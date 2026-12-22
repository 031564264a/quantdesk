"""12-23：過去のブロックを指定しても黙って今の状態で答える提供元（HyperEVM の公式ノード）に、過去の状態の読みを回さない。"""
from quantdesk.agentdesk.rpc_relay import Provider, Router

C = {"to": "0x" + "11" * 20, "data": "0x"}


def _router(both=True):
    now = Provider("hyperevm_pub0", ["hyperevm"], "https://rpc.hyperliquid.xyz/evm", 1000, 10 ** 9, ["paper"])
    old = Provider("hyperevm_pn1", ["hyperevm"], "https://hyperliquid-rpc.publicnode.com", 1000, 10 ** 6, ["paper"], used_month=500_000)
    r = Router([now, old] if both else [now], 0.2, 0.3, 0, clock=lambda: 0.0, sleep=lambda s: None, max_waits=1)
    now.heads["hyperevm"] = 1000
    used = []

    def send(p, payload):
        used.append(p.name)
        return {"jsonrpc": "2.0", "id": 1, "result": "0x01"}, 1.0
    return r, used, lambda m, params: r.call("paper", "hyperevm", m, params, send)


def test_past_reads_skip_it_and_present_reads_do_not():
    r, used, call = _router()
    for m, params in (("eth_call", [C, hex(900)]), ("eth_getBalance", ["0x" + "11" * 20, hex(900)]), ("eth_estimateGas", [C, hex(900)]),
                      ("eth_getStorageAt", ["0x" + "11" * 20, "0x0", hex(900)]), ("eth_call", [C, {"blockHash": "0x" + "22" * 32}])):
        call(m, params)
        assert used[-1] == "hyperevm_pn1", m
    for params in ([C, "latest"], [C], [C, hex(1000)], [C, hex(998)]):      # 最新とその直前は今までどおり（枠の多い方）
        call("eth_call", params)
        assert used[-1] == "hyperevm_pub0", params


def test_no_wrong_answer_when_it_is_the_only_one():
    r, used, call = _router(both=False)
    assert "no capacity" in call("eth_call", [C, hex(900)])["error"]["message"] and used == []
    assert call("eth_call", [C, "latest"])["result"] == "0x01"


def test_other_chains_are_unchanged():
    a = Provider("a", ["base"], "https://a/", 1000, 10 ** 6, ["paper"])
    r = Router([a], 0.2, 0.3, 0, clock=lambda: 0.0, sleep=lambda s: None, max_waits=1)
    a.heads["base"] = 1000
    assert r._latest_only("base", "eth_call", [C, "0x1"]) == set()
