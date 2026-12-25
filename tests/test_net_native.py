"""tools/net_native.py：native の出入りを入れた手残り（12-25 の BOLD の償還の誤りを、同じ数字で再現する）。"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import net_native as N  # noqa: E402

TX, F, C, W = "0x" + "6e" * 32, "0x" + "1a" * 20, "0x" + "92" * 20, N.WRAPPED["ethereum"]
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
USDC = "0x" + "a0" * 20


def rpc_with(native_to, nonce_step=1, extra=(), old_state=True, native_from=-927175540569005, others=None):
    pad = lambda a: "0x" + a[2:].rjust(64, "0")  # noqa: E731
    logs = [{"address": W, "topics": [TRANSFER, pad("0x" + "ee" * 20), pad(C)], "data": hex(114453246736274880)}, *extra]

    def rpc(m, p):
        if m == "eth_getTransactionByHash":
            return {"result": {"from": F, "to": C, "input": "0x0196a8a9", "value": "0x0"}}
        if m == "eth_getTransactionReceipt":
            return {"result": {"gasUsed": hex(2012345), "effectiveGasPrice": hex(460743829), "blockNumber": hex(100), "status": "0x1", "logs": logs}}
        at = int(p[1], 16)
        assert at in (99, 100)
        if m == "eth_getTransactionCount":
            return {"result": hex(7 + (nonce_step if at == 100 else 0))}
        if not old_state and at == 99:
            return {"error": "missing trie node"}
        base = 10 ** 18
        d = {F: native_from, C: native_to, **(others or {})}[p[0]]
        return {"result": hex(base + (d if at == 100 else 0))}
    return rpc


def test_native_out_is_counted():
    r = N.net_of(rpc_with(-111947086868797800), "ethereum", TX)
    assert r["wrapped_only"] == pytest.approx(0.114453, abs=1e-6)
    assert r["net_own"] == pytest.approx(0.001579, abs=1e-6)          # 前の数え方の 約 1/70
    assert "note" not in r and r["accounts"]["to"]["other"] == {}


def test_other_tokens_and_shared_block_are_flagged():
    pad = lambda a: "0x" + a[2:].rjust(64, "0")  # noqa: E731
    lg = {"address": USDC, "topics": [TRANSFER, pad(C), pad("0x" + "ee" * 20)], "data": hex(5)}
    r = N.net_of(rpc_with(0, nonce_step=2, extra=(lg,)), "ethereum", TX)
    assert r["accounts"]["to"]["other"] == {USDC: "-5"} and "混ざる" in r["note"]


def test_unreadable_state_is_an_error_not_a_zero():
    r = N.net_of(rpc_with(0, old_state=False), "ethereum", TX)
    assert "error" in r and "net_own" not in r


def test_reward_paid_by_protocol_is_seen_on_the_sender():
    """宛先がプロトコルで、呼んだ人に 0.1 ETH を払う形（Index Coop の ripcord）。合計は消し合うので、送り主だけの値を見る。"""
    paid = 10 ** 17
    r = N.net_of(rpc_with(-paid, native_from=paid - 927175540569005), "ethereum", TX)
    assert r["net_sender"] == pytest.approx(0.1 - 0.000927, abs=1e-6)
    assert r["accounts"]["to"]["native"] == pytest.approx(-0.1)


def test_third_account():
    x = "0x" + "17" * 20
    r = N.net_of(rpc_with(0, others={x: 352 * 10 ** 15}), "ethereum", TX, x)
    assert r["accounts"]["also"]["net"] == pytest.approx(0.352)


@pytest.mark.parametrize("a", (["ethereum"], ["ethereum", "0x12"], ["ethereum", ",".join([TX] * 8)], ["ethereum", TX, "0x12"], ["ethereum", ",".join([TX] * 7), F]))
def test_bad_input(a):
    with pytest.raises(SystemExit):
        N.main(a)
