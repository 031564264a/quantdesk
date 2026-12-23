"""12-23 稼ぎ手（P178）：zkSync の送る直前の確認。触る契約は呼び出しの木から並べ、残るトークンは残高の前後で数える（trace にログは無い）。"""
import importlib.util
from pathlib import Path

import pytest
from eth_abi import decode, encode

ROOT = Path(__file__).resolve().parents[1]
CTR, POOL, JUNK, IMPL = "0x" + "22" * 20, "0x" + "cd" * 20, "0x" + "ab" * 20, "0x" + "ef" * 20
USDC, BAD = "0x1d17cbcf0d6d143135ae902365d2e5e2a16538d4", 2 ** 256 - 1


@pytest.fixture
def m(monkeypatch):
    spec = importlib.util.spec_from_file_location("ai_live_zk", ROOT / "live" / "ai_live.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    monkeypatch.setattr(mod, "native_usd", lambda c: 1500.0)
    monkeypatch.setattr(mod, "_llama_usd", lambda k: 1500.0)
    return mod


def tree(m, **top):
    """本物の形（12-23 18:07 に公開ノードで読んだもの）：type は小文字、error・revertReason は null、logs の欄は無い。"""
    f = lambda a, b, t="call", c=(): {"type": t, "from": a, "to": b, "value": "0x0", "error": None, "revertReason": None, "calls": list(c)}  # noqa: E731
    inner = f(m.OWNER.lower(), CTR, c=[f(CTR, POOL, c=[f(POOL, IMPL, "delegateCall", [f(POOL, JUNK)]), f(POOL, USDC)]), f(CTR, "0x" + "0" * 36 + "800a")])
    return {**f("0x" + "0" * 40, "0x" + "0" * 36 + "8001", c=[inner]), **top}


def node(m, monkeypatch, delta, tr):
    calls = []

    def rpc(chain, method, params, timeout=15):
        calls.append((method, params))
        if method == "debug_traceCall":
            assert params[2]["tracerConfig"]["onlyTopCall"] is False         # 書かないと -32602 で断られる
            return tr
        if method == "eth_call" and len(params) == 3:
            toks = decode(["address", "bytes", "address[]"], bytes.fromhex(params[0]["data"][10:]))[2]
            a = [v for t in toks for v in ((5, 7) if t in (USDC, JUNK) else (BAD, BAD))]
            b = [v for t in toks for v in ((5, 7 + delta.get(t, 0)) if t in (USDC, JUNK) else (BAD, BAD))]
            calls.append(("toks", toks))
            return "0x" + encode(["uint256[]", "uint256[]"], [a + [10, 0], b + [10, 0]]).hex()
        if method == "eth_call":
            return hex(6)
        raise RuntimeError("Method not found")
    monkeypatch.setattr(m, "rpc", rpc)
    return calls


def test_measures_every_contract_in_the_call_tree(m, monkeypatch):
    calls = node(m, monkeypatch, {USDC: 2_000_000}, tree(m))
    ok, _, net = m.no_trap_check("zksync", CTR, "0x12345678", 0.05, (900_000, 10 ** 8))
    assert ok and abs(net - 1.95) < 1e-9
    toks = dict(calls)["toks"]
    assert {POOL, IMPL, JUNK, USDC} <= set(toks) and not any(int(t, 16) <= 0xffff for t in toks) and m.OWNER.lower() not in toks
    assert [c[0] for c in calls][:2] == ["debug_traceCall", "eth_call"]      # 使えない読み取りを先に待たない


def test_refuses_trapped_token_and_revert_and_empty_tree(m, monkeypatch):
    node(m, monkeypatch, {USDC: 2_000_000, JUNK: 1}, tree(m))
    ok, why, _ = m.no_trap_check("zksync", CTR, "0x12345678", 0.05)
    assert not ok and "閉じ込め" in why and JUNK in why
    for bad in ({"revertReason": "Error function_selector = 0x147ceab3"}, {"error": "Execution reverted"}, {"calls": []}):
        node(m, monkeypatch, {USDC: 2_000_000}, tree(m, **bad))
        ok, _, net = m.no_trap_check("zksync", CTR, "0x12345678", 0.05)
        assert not ok and net is None, bad


def test_never_falls_back_to_the_logless_trace(m, monkeypatch):
    calls = node(m, monkeypatch, {}, tree(m))
    monkeypatch.setattr(m, "_probe_net", lambda *a: (_ for _ in ()).throw(RuntimeError("no capacity")))
    assert m.no_trap_check("zksync", CTR, "0x12345678", -1.0)[0] is False
    assert calls == []
