"""12-16 14:10：u_copy_replay（稼ぎ手の取引を自分から出したらプラスか）の判定。RPC は差し替える。"""
import importlib.util
from pathlib import Path

from eth_abi import encode

ROOT = Path(__file__).resolve().parents[1]


def _load():
    s = importlib.util.spec_from_file_location("ucr", ROOT / "bots" / "u_copy_replay" / "unit.py")
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


def test_swap_addr_replaces_padded_earner():
    m = _load()
    a = "0x" + "ab" * 20
    d, n = m.swap_addr("a9059cbb" + "0" * 24 + "ab" * 20 + "0" * 64, [a], m.PROBE)
    assert n == 1 and m.PROBE[2:] in d and "ab" * 20 not in d


def test_replay_copy_ok_and_revert(monkeypatch):
    m = _load()
    earner, tok = "0x" + "11" * 20, "0x" + "22" * 20
    tx = {"from": earner, "to": "0x" + "33" * 20, "input": "0xdeadbeef" + "0" * 24 + "11" * 20, "value": "0x0"}
    rc = {"blockNumber": "0x64", "gasUsed": "0x5208", "effectiveGasPrice": "0x3b9aca00",
          "logs": [{"address": tok, "topics": [m.T_TRANSFER, "0x" + "0" * 24 + "44" * 20, "0x" + "0" * 24 + "11" * 20], "data": "0x" + "00" * 32}]}
    state = {"ok": True}

    def rpc(chain, method, params, timeout=30):
        if method == "eth_getTransactionByHash":
            return tx
        if method == "eth_getTransactionReceipt":
            return rc
        if params[0]["to"] == m.PROBE:
            assert params[2][m.PROBE]["code"] == m.RUNTIME
            return "0x" + encode(["bool", "bytes", "int256[]", "int256"], [state["ok"], b"", [3 * 10 ** 18], 0]).hex()
        return "0x"
    monkeypatch.setattr(m, "rpc", rpc)
    monkeypatch.setattr(m, "prices", lambda keys, c: c.update({k: (1.0, 18) for k in keys}) or c)
    r = m.replay("base", "0x" + "aa" * 32, earner, {})
    assert r["verdict"] == "copy_ok" and r["copy_net_usd"] > 2.9 and r["addr_substituted"] == 1
    state["ok"] = False
    assert m.replay("base", "0x" + "aa" * 32, earner, {})["verdict"] == "copy_revert"
