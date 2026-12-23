"""12-22 の速さの直し：見張りを止めない・並べて読む・接続を使い回す。送る前の守りは変えない。"""
import importlib.util
import json
import sys
import threading
import time
from pathlib import Path

import pytest

pytest.importorskip("eth_abi")
pytest.importorskip("Crypto")
from eth_abi import encode  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def load(name, rel):
    sp = importlib.util.spec_from_file_location(name, ROOT / rel)
    m = importlib.util.module_from_spec(sp)
    sys.modules[name] = m
    sp.loader.exec_module(m)
    return m


def chain(m, n="arbitrum", block_sec=0.25):
    c = m.Chain(n, {**m.CHAINS["arbitrum"], "block_sec": block_sec}, {}, {}, None, None)
    c.last_full = time.time() + 1e6
    m.TAG.v = "latest"
    return c


def uad(hf):
    return True, encode(["uint256"] * 6, [10**11, 5 * 10**10, 0, 8000, 7500, hf])


def test_watch_keeps_running_during_full_scan(monkeypatch):
    m = load("lf_s1", "live/bots/liq_flash_l2/bot.py")
    c = chain(m)
    c.last_full = 0
    gate = threading.Event()
    monkeypatch.setattr(c, "scan", lambda head: gate.wait(5))
    monkeypatch.setattr(m, "head_of", lambda n: 7)
    t = time.time()
    c.tick(None)
    c.tick(7)
    assert time.time() - t < 1 and c._scan.is_alive()
    gate.set()


def test_slow_chain_reads_watch_only_on_new_block_and_fast_chain_every_time(monkeypatch):
    m = load("lf_s2", "live/bots/liq_flash_l2/bot.py")
    monkeypatch.setattr(m, "head_of", lambda n: 7)
    for sec, want in ((12.0, 1), (0.25, 2)):
        c, n = chain(m, block_sec=sec), []
        c.watch = ["0x" + "11" * 20]
        monkeypatch.setattr(c, "read_watch", lambda w: n.append(1) or [uad(2 * 10**18)])
        assert c.tick(None) == 7 and c.tick(7) == 7
        assert len(n) == want and c.s["blocks"] == 1


def test_only_unhealthy_borrowers_are_handled(monkeypatch):
    m = load("lf_s3", "live/bots/liq_flash_l2/bot.py")
    c, got = chain(m), []
    c.watch = ["0xa", "0xb", "0xc"]
    monkeypatch.setattr(m, "head_of", lambda n: 9)
    monkeypatch.setattr(c, "read_watch", lambda w: [uad(2 * 10**18), uad(9 * 10**17), (False, b"")])
    monkeypatch.setattr(c, "handle", lambda u, h: got.append((u, h)))
    c.tick(None)
    c.tick(9)      # 30 秒以内は試し直さない
    assert got == [("0xb", 9)]


def test_simulate_picks_best_direct_route_and_skips_hops(monkeypatch):
    m = load("lf_s4", "live/bots/liq_flash_l2/bot.py")
    monkeypatch.setattr(m, "MODE", "send")
    c = chain(m)
    c.reserves, seen = {1: 1}, []
    D, A = "0x" + "d1" * 20, "0x" + "a1" * 20
    monkeypatch.setattr(c, "positions", lambda u: ([(D, 10**9, 6, 10**8, 1000.0)], [(A, 10**21, 18, 10**8, 2000.0)]))
    pays = {100: None, 500: 3, 3000: 8, 10000: None}

    def call(n, to, data, frm=None, override=None, block="latest", gas=None):
        fee = next((f for f in pays if m.v3_path([A, D], [f]) in data), "hop")
        seen.append(fee)
        if pays.get(fee) is None:
            raise RuntimeError("execution reverted")
        return encode(["uint256"], [pays[fee] * 10**6])
    monkeypatch.setattr(m, "call", call)
    best = c.simulate("0x" + "22" * 20)
    assert best["fee"] == "direct:3000" and best["profit_usd"] == 8 and "hop" not in seen
    assert c.s["sim_revert"] == 2


def test_failed_quote_is_not_reused(monkeypatch):
    m = load("lf_s5", "live/bots/liq_flash_l2/bot.py")
    c, ok = chain(m), [False]

    def rpc(n, method, params, *a, **k):
        if not ok[0]:
            raise RuntimeError("x")
        return {"baseFeePerGas": "0xa"} if method == "eth_getBlockByNumber" else "0x1"
    monkeypatch.setattr(m, "rpc", rpc)
    monkeypatch.setattr(c, "native_usd", lambda: 2.0)
    with pytest.raises(RuntimeError):
        c.quotes(5)
    ok[0] = True
    assert c.quotes(5) == (2.0, (10, 21, 1))


def test_relay_keeps_the_connection_open():
    import requests
    from quantdesk.agentdesk import rpc_relay as r
    import socket
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    p = r.Provider("p", ["base"], "http://x", 100, 10**9, ["live"])
    old = r.build_router, r.http_send
    r.build_router = lambda cfg: r.Router([p], 0, 0, 2)
    r.http_send = lambda p, pl, timeout=None: ({"jsonrpc": "2.0", "id": 1, "result": "0x5"}, 1.0)
    try:
        threading.Thread(target=r.serve, args=({"rpc": {"listen": f"127.0.0.1:{port}"}},), daemon=True).start()
        time.sleep(0.4)
        s = requests.Session()
        s.trust_env = False
        ports = set()
        for _ in range(3):
            q = s.post(f"http://127.0.0.1:{port}/live/base", json={"jsonrpc": "2.0", "id": 3, "method": "eth_blockNumber", "params": []},
                       stream=True, timeout=5)
            ports.add(q.raw._connection.sock.getsockname()[1])
            assert json.loads(q.content) == {"jsonrpc": "2.0", "id": 3, "result": "0x5"}
        assert len(ports) == 1
        assert "providers" in s.get(f"http://127.0.0.1:{port}/", timeout=5).json()
    finally:
        r.build_router, r.http_send = old
