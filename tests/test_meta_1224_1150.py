"""12-24 11:50 meta（P203）：1 件の見本で inventory（在庫の売買）とした組を、枠が余れば別の取引でもう 1 回だけ確かめる。"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import coverage as c  # noqa: E402

ME, CT, P1 = ("0x" + x * 40 for x in "123")
USDC, WETH = "0x" + "a" * 40, "0x" + "b" * 40
T = lambda a: "0x" + "0" * 24 + a[2:]  # noqa: E731
K = f"base|{CT}|0xaa"


def rc(*moves):
    return {"from": ME, "to": CT, "logs": [{"address": t, "topics": [c.TRANSFER, T(a), T(b)], "data": hex(x)} for t, a, b, x in moves]}


SWAP = rc((USDC, CT, P1, 100), (WETH, P1, CT, 5))
LOOP = rc((USDC, CT, P1, 100), (USDC, P1, CT, 103))


def run(cache, second, limit=10, value="0x0", groups=None):
    asked = []

    def rpc(m, p):
        asked.append((m, p[0]))
        return {"result": {"value": value} if m == "eth_getTransactionByHash" else (SWAP if p[0] == "0x1" else second)}
    g = groups or {K: {"n": 9, "senders": 1, "med_usd": 1.0, "tx": "0x1", "tx2": "0x2"}}
    return c.classify_new(g, cache, lambda ch: rpc, 1000, limit), asked


def test_second_sample_flips_to_candidate_only_when_it_gains():
    cache = {K: {"kind": "inventory", "gain": {}, "at": 1}}                      # 前の版の記録（tx が無い）も確かめ直す
    n, asked = run(cache, LOOP)
    assert n == 1 and asked[0] == ("eth_getTransactionReceipt", "0x2")
    assert cache[K]["kind"] == "roundtrip" and cache[K]["second"] == "inventory" and cache[K]["tx"] == "0x2"
    assert run(cache, LOOP)[0] == 0                                             # 2 回目は読まない
    cache = {K: {"kind": "inventory", "gain": {}, "at": 1}}
    run(cache, SWAP)
    assert cache[K]["kind"] == "inventory" and cache[K]["second"] == "inventory" and run(cache, SWAP)[0] == 0
    cache = {K: {"kind": "inventory", "gain": {}, "at": 1}}
    run(cache, LOOP, value="0x5")                                               # native を払っていれば候補にしない
    assert cache[K]["kind"] == "inventory" and cache[K]["second"] == "native_paid"


def test_unread_second_sample_is_tried_again_and_new_groups_come_first():
    cache = {K: {"kind": "inventory", "gain": {}, "at": 1}}
    run(cache, None)
    assert "second" not in cache[K] and cache[K]["kind"] == "inventory"
    new = K.replace("base", "zzz")
    g = {k: {"n": 9, "senders": 1, "med_usd": 1.0, "tx": "0x1", "tx2": "0x2"} for k in (K, new)}
    run(cache, LOOP, limit=1, groups=g)
    assert cache[new]["kind"] == "inventory" and "second" not in cache[K]         # 枠が 1 つなら、まだ分けていない組が先
    same = {K: {"n": 9, "senders": 1, "med_usd": 1.0, "tx": "0x1", "tx2": "0x1"}}
    assert run({K: {"kind": "inventory", "gain": {}, "at": 1}}, LOOP, groups=same)[0] == 0


def test_candidate_shows_the_transaction_that_gained(tmp_path):
    (tmp_path / "bots").mkdir()
    st = tmp_path / "wiki/status"
    (st / "scout_tx_hits").mkdir(parents=True)
    (st / "scout_tx_hits/2026-12-24.jsonl").write_text("\n".join(
        json.dumps({"chain": "base", "tx": f"0x{i}", "from": ME, "to": CT, "sel": "0xaa", "net_usd": 1.0 + i}) for i in range(9)))
    data = tmp_path / "data"
    data.mkdir()
    rpc = lambda m, p: {"result": {"value": "0x0"} if m == "eth_getTransactionByHash" else (SWAP if p[0] == "0x4" else LOOP)}  # noqa: E731
    o, cache = c.build(tmp_path, st, data, 1_798_080_000, lambda ch: rpc)
    assert o["groups_by_kind"] == {"inventory": 1} and o["candidates"] == [] and cache[K]["tx"] == "0x4"
    (data / "coverage_cache.json").write_text(json.dumps(cache))
    o, _ = c.build(tmp_path, st, data, 1_798_083_600, lambda ch: rpc)
    assert o["flipped_by_second"] == 1 and o["candidates"][0]["tx"] == "0x2" and "tx2" not in o["candidates"][0]
    assert "0x2" in c.to_md(o)
