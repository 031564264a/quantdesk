"""12-20 live-ops：multicall の 1 回が読み取りタイムアウトなら半分に分けて読み直す（polygon の seed_stale）。"""
import importlib.util
import sys
from pathlib import Path

import pytest
import requests

pytest.importorskip("eth_abi")
pytest.importorskip("Crypto")
P = Path(__file__).resolve().parents[1] / "live" / "bots" / "liq_flash_l2" / "bot.py"


def load():
    spec = importlib.util.spec_from_file_location("lf_bot_mc", P)
    m = importlib.util.module_from_spec(spec)
    sys.modules["lf_bot_mc"] = m
    spec.loader.exec_module(m)
    return m


def test_timeout_splits(monkeypatch):
    m = load()
    from eth_abi import encode
    sizes = []

    def fake_rpc(chain, method, params, *a, **k):
        n = len(m.decode(["bool", "(address,bytes)[]"], bytes.fromhex(params[0]["data"][10:]))[1])
        sizes.append(n)
        if n > 40:
            raise requests.exceptions.ReadTimeout("Read timed out. (read timeout=15)")
        return "0x" + encode(["(bool,bytes)[]"], [[(True, b"")] * n]).hex()

    monkeypatch.setattr(m, "rpc", fake_rpc)
    calls = [("0x" + "11" * 20, b"") for _ in range(150)]
    out = m.multicall("polygon", calls)
    assert len(out) == 150 and sizes[0] == 150 and max(s for s in sizes[1:]) <= 75


def test_small_timeout_raises(monkeypatch):
    m = load()

    def fake_rpc(chain, method, params, *a, **k):
        raise requests.exceptions.ReadTimeout("x")

    monkeypatch.setattr(m, "rpc", fake_rpc)
    with pytest.raises(requests.exceptions.Timeout):
        m.multicall("polygon", [("0x" + "11" * 20, b"")] * 5)


def _bot(m, users, watch):
    b = object.__new__(m.Market) if hasattr(m, "Market") else object.__new__(next(c for c in vars(m).values() if isinstance(c, type) and hasattr(c, "full_scan")))
    b.n, b.c, b.users, b.watch, b.warm, b.s = "polygon", {"pool": "0x" + "11" * 20}, set(users), watch, [], {"errors": 0}
    return b


def test_full_scan_reads_only_the_failed_parts_again(monkeypatch):
    """12-23：約 300 回に分けた読み取りの 1 回が「no capacity」でも全体を捨てない（polygon の seed_stale 87 分）。"""
    m = load()
    monkeypatch.setattr(m.time, "sleep", lambda s: None)
    monkeypatch.setattr(m, "MODE", "send")
    users = ["0x" + f"{i:040x}" for i in range(1, m.CHUNK * 10 + 1)]
    near = m.encode(["uint256"] * 6, [10 ** 11, 5 * 10 ** 10, 0, 8000, 7500, int(1.001 * 10 ** 18)])
    seen, dead = [], set()

    def mc(chain, part, want=0):
        seen.append(part[0])
        if len(seen) == 3 or part[0] in dead:
            raise RuntimeError('{"code": -32005, "message": "no capacity for lane paper"}')
        return [(True, near)] * len(part)
    monkeypatch.setattr(m, "_mc", mc)
    b = _bot(m, users, [])
    b.full_scan()
    assert len(seen) == 11 and b.s["scan_missed"] == 0 and len(b.watch) == min(m.WATCH_MAX, len(users))
    # 最後まで読めない分：前の見張りに居た人は残し、全体は使う
    old = list(b.users)[0]
    dead.add((b.c["pool"], m.S_UAD + m.encode(["address"], [old])))
    b.watch = [old]
    b.full_scan()
    assert b.s["scan_missed"] == 1 and old in b.watch
    # ほとんど読めないときは、前の一覧のまま
    monkeypatch.setattr(m, "_mc", lambda c, p, want=0: (_ for _ in ()).throw(RuntimeError("no capacity")))
    before = list(b.watch)
    with pytest.raises(RuntimeError):
        b.full_scan()
    assert b.watch == before
