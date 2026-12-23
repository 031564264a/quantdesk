"""12-23：試しに動かしてログを出す方法が無いチェーン（Avalanche・Flare・Kaia・Scroll）で、残高を直接比べて閉じ込めを確かめる。"""
import importlib.util
import re
import shutil
import subprocess
from pathlib import Path

import pytest
from eth_abi import decode, encode

ROOT = Path(__file__).resolve().parents[1]
CTR, WAVAX, USDC, JUNK, POOL = "0x" + "22" * 20, "0xb31f66aa3c1e785363f0875a1b74e27b85fd66c7", "0xb97ef9ef8734c71904d8002f8b6bc66dd9c48a6e", "0x" + "ab" * 20, "0x" + "cd" * 20
BAD = 2 ** 256 - 1


@pytest.fixture
def m(monkeypatch):
    spec = importlib.util.spec_from_file_location("ai_live_probe", ROOT / "live" / "ai_live.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    monkeypatch.setattr(mod, "native_usd", lambda c: 20.0)
    monkeypatch.setattr(mod, "_llama_usd", lambda k: 20.0)
    return mod


def node(m, monkeypatch, delta, listed=(POOL,), acl_error=None, override=True, half_read=None, dec=6):
    """delta：{トークン: 契約に増える量}。計りものを置いた eth_call の答えを作る。"""
    calls = []

    def rpc(chain, method, params, timeout=15):
        calls.append((method, params))
        if method == "eth_createAccessList":
            return {"accessList": [{"address": a, "storageKeys": []} for a in (*listed, *delta)], **({"error": acl_error} if acl_error else {})}
        if method == "eth_call" and len(params) == 3:
            assert params[0]["from"] == params[0]["to"] == m.OWNER and params[2] == {m.OWNER: {"code": m.PROBE_CODE}}
            if not override:
                return "0x"
            _, _, toks = decode(["address", "bytes", "address[]"], bytes.fromhex(params[0]["data"][10:]))
            a, b = [], []
            for t in toks:
                is_tok = t in delta or t in m.CASH[chain]
                a += [5, 7] if is_tok else [BAD, BAD]
                b += [5, 7 + delta.get(t, 0)] if is_tok else [BAD, BAD]
                if t == half_read:
                    b[-1] = BAD
            return "0x" + encode(["uint256[]", "uint256[]"], [a + [10, 0], b + [10, 0]]).hex()
        if method == "eth_call":
            return hex(dec)
        raise RuntimeError('{"code": -32601, "message": "the method does not exist"}')
    monkeypatch.setattr(m, "rpc", rpc)
    return calls


def test_profit_in_cash_passes_and_junk_is_refused(m, monkeypatch):
    calls = node(m, monkeypatch, {USDC: 2_000_000})
    ok, why, net = m.no_trap_check("avalanche", CTR, "0x12345678", 0.05, (500_000, 25 * 10 ** 9))
    assert ok and abs(net - 1.95) < 1e-9
    assert calls[0][0] == "eth_createAccessList" and calls[0][1][0]["gas"] == hex(750_000)      # ログの方法を待たずに始める
    node(m, monkeypatch, {USDC: 2_000_000, JUNK: 1})
    ok, why, _ = m.no_trap_check("avalanche", CTR, "0x12345678", 0.05)
    assert not ok and "閉じ込め" in why
    node(m, monkeypatch, {USDC: 2_000_000})
    ok, why, _ = m.no_trap_check("avalanche", CTR, "0x12345678", 2.5)
    assert not ok and "ガス代以下" in why


@pytest.mark.parametrize("bad", [{"acl_error": "execution reverted"}, {"override": False}, {"half_read": USDC},
                                 {"listed": tuple("0x" + f"{i:040x}" for i in range(1, 200))}])
def test_never_sends_when_it_cannot_tell(m, monkeypatch, bad):
    node(m, monkeypatch, {USDC: 2_000_000}, **bad)
    ok, why, net = m.no_trap_check("avalanche", CTR, "0x12345678", 0.05)
    assert not ok and net is None


def test_addresses_in_the_calldata_are_measured_too(m, monkeypatch):
    calls = node(m, monkeypatch, {USDC: 2_000_000})
    m.no_trap_check("avalanche", CTR, "0x12345678" + "0" * 24 + "ab" * 20, 0.05)
    toks = decode(["address", "bytes", "address[]"], bytes.fromhex(calls[1][1][0]["data"][10:]))[2]
    assert JUNK in toks and WAVAX in toks and CTR.lower() not in toks


def test_log_way_stays_first_where_it_works(m, monkeypatch):
    calls = node(m, monkeypatch, {USDC: 1})
    m.no_trap_check("base", CTR, "0x12345678", 0.05)
    assert [c[0] for c in calls[:3]] == ["eth_simulateV1", "debug_traceCall", "eth_createAccessList"]


def test_embedded_code_is_the_compiled_source(m):
    solc = shutil.which("solc")
    if not solc or "0.8.24" not in subprocess.run([solc, "--version"], capture_output=True, text=True).stdout:
        pytest.skip("solc 0.8.24 が無い")
    out = subprocess.run([solc, "--optimize", "--evm-version", "london", "--metadata-hash", "none", "--bin-runtime",
                          str(ROOT / "live/probe/BalanceProbe.sol")], capture_output=True, text=True).stdout
    assert re.findall(r"^[0-9a-f]{200,}$", out, re.M) == [m.PROBE_CODE[2:]]
