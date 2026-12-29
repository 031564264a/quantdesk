"""12-27 外部レビューの指摘の直し（組 tools_a：観測だけの cx_*・ds_*）。ネットワークなし。"""
import importlib.util
from pathlib import Path

import pytest
import requests
from eth_abi import encode

ROOT = Path(__file__).resolve().parents[1]


def load(name):
    spec = importlib.util.spec_from_file_location(name + "_review3a", ROOT / "bots" / name / "unit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def fake_relay(monkeypatch, unit, handler):
    calls = []

    class Response:
        def __init__(self, body):
            self.body = body

        def raise_for_status(self):
            pass

        def json(self):
            return self.body

    class Session:
        def __init__(self):
            self.headers = {}

        def post(self, url, json=None, **kw):
            calls.append((json["method"], json["params"]))
            return Response({"result": handler(json["method"], json["params"])})

        def close(self):
            pass

    monkeypatch.setattr(unit.requests, "Session", Session)
    return calls


def word(a):
    return "0x" + a[2:].rjust(64, "0")


def data(types, values):
    return "0x" + encode(types, values).hex()


def h(n):
    return "0x" + format(n, "064x")


def a(n):
    return "0x" + format(n, "040x")


def log(address, topics, payload="0x", index=0):
    return {"address": address, "topics": topics, "data": payload, "logIndex": hex(index)}


# ---- cx_base_eurc_flash_settlement
def flash_receipt(u, extra_in=0):
    def move(token, src, dst, n, i):
        return log(token, [u.TRANSFER, word(src), word(dst)], data(["uint256"], [n]), i)

    logs = [
        move(u.WETH, u.MORPHO, u.EXECUTOR, 100, 0),
        log(u.MORPHO, [u.FLASH, word(u.EXECUTOR), word(u.WETH)], data(["uint256"], [100]), 1),
        move(u.WETH, u.EXECUTOR, u.MARKET, 100, 2),
        log(u.MARKET, [u.LIQ], data(["address", "address", "uint256", "address", "uint256"], [u.PEER, u.BORROWER, 100, u.COLL, 7]), 3),
        move(u.EURC, u.COLL, u.EXECUTOR, 50, 3),
        move(u.EURC, u.EXECUTOR, u.POOL, 50, 4),
        move(u.WETH, u.POOL, u.EXECUTOR, 130, 5),
        log(u.POOL, [u.SWAP, word(u.EXECUTOR), word(u.EXECUTOR)], data(["int256", "int256", "uint160", "uint128", "int24"], [50, -130, 1, 1, 0]), 6),
        move(u.WETH, u.EXECUTOR, u.MORPHO, 100, 7),
    ]
    if extra_in:
        logs.append(move(u.WETH, a(0x999), u.SENDER, extra_in, 8))
    receipt = {"status": "0x1", "logs": logs, "gasUsed": "0x1", "effectiveGasPrice": "0x1", "l1Fee": "0x0",
               "blockNumber": "0x10", "transactionIndex": "0x0"}
    tx = {"hash": h(1), "to": u.EXECUTOR, "from": u.SENDER, "input": "0x51d1ebd6", "value": "0x0"}
    return tx, receipt


def test_flash_unknown_inflow_is_not_profit():
    u = load("cx_base_eurc_flash_settlement")
    clean = u.inspect(*flash_receipt(u), u.EURC)
    assert clean["receipt_reconciled"] and clean["weth_delta_wei"] == "30"
    dirty = u.inspect(*flash_receipt(u, 1000), u.EURC)
    assert dirty["weth_delta_wei"] == "30" and dirty["observed_net_wei"] == clean["observed_net_wei"]
    assert not dirty["receipt_reconciled"] and "sender_outside_group" in dirty["unresolved"]


def test_flash_scans_while_pending_and_catches_up(monkeypatch):
    u = load("cx_base_eurc_flash_settlement")
    ranges = []

    def handler(method, params):
        if method == "eth_blockNumber":
            return hex(10000 + 8)
        if method == "eth_getLogs":
            ranges.append((int(params[0]["fromBlock"], 16), int(params[0]["toBlock"], 16)))
            return []
        raise AssertionError(method)

    calls = fake_relay(monkeypatch, u, handler)
    monkeypatch.setattr(u, "inspect", lambda *x: None)
    state = {"venue_checked": True, "token0": u.EURC, "pending": [h(1), h(2), h(3)], "cursor": 8000}
    u.step(state)
    assert ranges == [(8000, 8899), (8900, 9799)] and state["cursor"] == 9800
    assert any(m == "eth_getTransactionByHash" for m, _ in calls)


# ---- cx_base_eurc_peer_cycles
def peer_handler(u, head, receipts):
    def handler(method, params):
        if method == "eth_blockNumber":
            return hex(head + 6)
        if method == "eth_getLogs":
            return []
        if method == "eth_getTransactionReceipt":
            return receipts.get(params[0])
        if method == "eth_call":
            return word(u.EURC) if params[0]["data"] == u.topic("token0()")[:10] else word(u.WETH)
        raise AssertionError(method)
    return handler


def test_peer_cycles_missing_receipt_does_not_block(monkeypatch):
    u = load("cx_base_eurc_peer_cycles")
    fake_relay(monkeypatch, u, peer_handler(u, 1000, {h(2): {"status": "0x1", "logs": []}}))
    state = {"decimals_ok": True, "pending": [h(1), h(2)], "cursor": 990}
    u.step(state)
    assert h(2) in state["seen"] and state["pending"] == [h(1)]
    u.step(state)
    u.step(state)
    assert state["pending"] == [] and state["unresolved"] == [h(1)]


def test_peer_cycles_records_skipped_range(monkeypatch):
    u = load("cx_base_eurc_peer_cycles")
    fake_relay(monkeypatch, u, peer_handler(u, 5000, {}))
    state = {"decimals_ok": True, "cursor": 3000}
    out = u.step(state)
    assert state["skipped"] == [[3000, 4100]]
    assert out["latest"]["range"] == [4101, 4700]      # 1 周 450 ブロックより広く読む


# ---- cx_base_eurc_pool_liquidators
def test_pool_liquidators_keeps_large_swaps(monkeypatch):
    u = load("cx_base_eurc_pool_liquidators")
    logs = [{"data": data(["int256", "int256"], [n, -n]), "transactionHash": h(100 + n), "topics": [u.SWAP]} for n in range(1, 61)]
    seen = []

    def handler(method, params):
        if method == "eth_blockNumber":
            return hex(10000)
        if method == "eth_getLogs":
            return logs
        if method == "eth_getTransactionReceipt":
            seen.append(params[0])
            return {"status": "0x0"}
        raise AssertionError(method)

    fake_relay(monkeypatch, u, handler)
    state = {"tokens": [u.EURC, u.WETH], "pending": [], "cursor": 9900}
    u.step(state)
    assert h(160) in seen
    queued = set(state["pending"]) | {x[1] for x in state["backlog"]} | set(state["seen"])
    assert queued == {h(100 + n) for n in range(1, 61)}


# ---- cx_base_flash_executor_forensics
def test_forensics_keeps_every_candidate(monkeypatch):
    u = load("cx_base_flash_executor_forensics")
    logs = [{"transactionHash": h(100 + n), "blockNumber": hex(1000 + n)} for n in range(67)]

    def handler(method, params):
        if method == "eth_blockNumber":
            return hex(2008)
        if method == "eth_getLogs":
            lo, hi = int(params[0]["fromBlock"], 16), int(params[0]["toBlock"], 16)
            return [x for x in logs if lo <= int(x["blockNumber"], 16) <= hi]
        if method == "eth_getTransactionByHash":
            return {"to": a(1)}
        raise AssertionError(method)

    fake_relay(monkeypatch, u, handler)
    state = {"cursor": 1000, "span": 900, "pending": []}
    for _ in range(60):
        u.step(state)
    assert {h(100 + n) for n in range(67)} <= set(state["seen"])


def test_forensics_same_route_is_held_for_two_liquidations(monkeypatch):
    u = load("cx_base_flash_executor_forensics")
    liq = data(["address", "address", "uint256", "address", "uint256"], [u.LIQUIDATOR, a(5), 1, a(6), 1])
    logs = [log(u.MARKET, [u.LIQ], liq, 0), log(a(7), [u.LIQ], liq, 1),
            log(u.POOL, [u.SWAP], data(["int256", "int256", "uint160", "uint128", "int24"], [1, -1, 1, 1, 0]), 2),
            log(u.MORPHO, [u.FLASH], "0x", 3)]

    def handler(method, params):
        if method == "eth_blockNumber":
            return hex(108)
        if method == "eth_getLogs":
            return []
        if method == "eth_getTransactionByHash":
            return {"to": u.EXECUTOR, "input": u.SELECTOR, "blockHash": h(9), "from": u.SENDER}
        if method == "eth_getTransactionReceipt":
            return {"status": "0x1", "blockHash": h(9), "blockNumber": "0x10", "logs": logs, "gasUsed": "0x1",
                    "effectiveGasPrice": "0x1", "transactionIndex": "0x0"}
        raise ValueError("unavailable")

    def safe(method, params):
        return handler(method, params)

    fake_relay(monkeypatch, u, safe)
    out = u.step({"pending": [h(1)], "cursor": 101})
    assert out["latest"]["observations"][0]["same_route"] is None


# ---- cx_base_morpho_profit_audit
def test_morpho_audit_history_counts_tx_flows_once_and_retries_health(monkeypatch):
    u = load("cx_base_morpho_profit_audit")
    fake_relay(monkeypatch, u, lambda method, params: hex(1008) if method == "eth_blockNumber" else [])

    def analyse(r, event, cache):
        return {"tx": h(1), "peer": u.PEERS[0], "block": 900, "market_id": h(2), "borrower": event["b"], "market": {},
                "classification": "multi_liquidation", "cash_inflow_raw": {u.USDC: "5"}, "noncash_inflow": [], "calldata": {}}

    broken = {"on": True}

    def health(r, mid, borrower, params, block):
        if broken["on"]:
            raise ValueError("down")
        return {"hf": 0.9}

    monkeypatch.setattr(u, "analyse", analyse)
    monkeypatch.setattr(u, "health", health)
    state = {"cursor": 1009, "queue": [{"transactionHash": h(1), "logIndex": hex(i), "b": a(10 + i)} for i in range(2)]}
    u.step(state)
    assert sum(int(x["cash_inflow_raw"].get(u.USDC, 0)) for x in state["history"]) == 5
    broken["on"] = False
    out = u.step(state)
    assert out["latest"]["health_retried"]["previous_block_health"] == {"hf": 0.9}
    u.step(state)
    assert state["health_retry"] == []


# ---- cx_eth_morpho_venue_split_scout
def venue_item(u, tx, coll, sell_out, sell):
    swap = ({"pool": a(1), "in": coll, "out": u.WETH, "in_raw": "100", "out_raw": str(sell_out), "index": 1} if sell
            else {"pool": a(2), "in": u.WETH, "out": coll, "in_raw": "100", "out_raw": "100", "index": 2})
    return {"tx": tx, "block": 100, "collateral": coll, "route_complete": True, "swaps": [swap], "to": None, "selector": "0x"}


def test_venue_split_finds_pair_in_either_order(monkeypatch):
    u = load("cx_eth_morpho_venue_split_scout")
    coll, market = a(0x77), h(5)
    swap_abi = ["int256", "int256", "uint160", "uint128", "int24"]

    def run(current_is_sell):
        cur_pool, old_pool = (a(1), a(2)) if current_is_sell else (a(2), a(1))
        old = venue_item(u, h(1), coll, 120, not current_is_sell)
        amounts = [100, -120] if current_is_sell else [-100, 100]     # token0=coll, token1=WETH

        def handler(method, params):
            if method == "eth_blockNumber":
                return hex(112)
            if method == "eth_getTransactionReceipt":
                return {"status": "0x1", "blockHash": h(9), "transactionIndex": "0x0", "gasUsed": "0x1", "effectiveGasPrice": "0x1",
                        "logs": [log(cur_pool, [u.SWAP3], data(swap_abi, amounts + [1, 1, 0]), 3)]}
            if method == "eth_getTransactionByHash":
                return {"blockHash": h(9), "from": a(3)}
            if method == "eth_call":
                if params[0]["data"].startswith(u.digest("idToMarketParams(bytes32)")[:10]):
                    return data(["address", "address", "address", "address", "uint256"], [u.WETH, coll, a(8), a(9), 1])
                raise AssertionError("no health")
            raise AssertionError(method)

        def safe(method, params):
            if method == "eth_call" and not params[0]["data"].startswith(u.digest("idToMarketParams(bytes32)")[:10]):
                return data(["uint256"] * 6, [0] * 6)
            return handler(method, params)

        fake_relay(monkeypatch, u, safe)
        event = {"transactionHash": h(2), "logIndex": "0x0", "blockNumber": "0x64", "blockHash": h(9),
                 "topics": [u.LIQ, market, word(u.PEER), word(a(4))], "data": data(["uint256"] * 5, [1] * 5)}
        state = {"cursor": 101, "pending": [event], "history": [old], "pools": {a(1): [coll, u.WETH], a(2): [coll, u.WETH]}}
        out = u.step(state)
        assert old_pool != cur_pool and out["errors"] == 0
        return out["latest"]["candidate_count"]

    assert run(True) == 1
    assert run(False) == 1


# ---- cx_euler_eth_single_liquidator_scout
def test_euler_lists_every_liquidation_in_the_tx(monkeypatch):
    u = load("cx_euler_eth_single_liquidator_scout")
    vault = "0xc72706" + "0" * 34

    def liq(i, borrower):
        return log(vault, [u.LIQ, word(u.PEER), word(borrower), word(a(6))], data(["uint256", "uint256"], [10 + i, 20]), i)

    checked = []

    def handler(method, params):
        if method == "eth_blockNumber":
            return hex(112)
        if method == "eth_getTransactionReceipt":
            return {"status": "0x1", "blockHash": h(9), "blockNumber": "0x64", "transactionIndex": "0x0", "gasUsed": "0x1",
                    "effectiveGasPrice": "0x1", "logs": [liq(0, a(1)), liq(1, a(2))]}
        if method == "eth_getTransactionByHash":
            return {"blockHash": h(9), "from": a(3), "to": a(4), "input": "0x12345678"}
        if method == "eth_call":
            checked.append(params[0]["data"])
            return data(["uint256", "uint256"], [100, 1])
        return {"pre": {}, "post": {}}

    fake_relay(monkeypatch, u, handler)
    meta = {"address": a(8), "decimals": 6, "cash": None}
    out = u.step({"pending": [h(1)], "assets": {vault: meta, a(6): meta}})
    other = out["latest"]["records"][0]["other_liquidations"]
    assert [x["borrower"] for x in other] == [a(2)] and other[0]["previous_block_check"]["repay_possible"]
    assert len(checked) == 2


# ---- cx_gnosis_dual_liquidator_routes
def test_gnosis_retry_after_one_failure_is_sampled(monkeypatch):
    u = load("cx_gnosis_dual_liquidator_routes")
    pool = "0xfb9b49" + "0" * 34
    event = log(pool, [u.LIQ, word(a(1)), word(a(2)), word(a(3))], data(["uint256", "uint256", "address", "bool"], [5, 6, u.PEERS[0], False]), 0)
    event.update({"blockNumber": "0x64", "transactionIndex": "0x0", "transactionHash": h(1)})
    down = {"on": True}

    def handler(method, params):
        if method == "eth_blockNumber":
            return hex(200)
        if method == "eth_getLogs":
            return []
        if method == "eth_getTransactionReceipt":
            if down["on"]:
                raise requests.ConnectionError("down")
            return {"status": "0x1", "blockNumber": "0x64", "logs": [event], "from": a(9), "gasUsed": "0x1", "effectiveGasPrice": "0x1"}
        if method == "eth_call":
            return data(["uint256"] * 6, [0] * 6)
        raise AssertionError(method)

    fake_relay(monkeypatch, u, handler)
    state = {"pool": pool, "pending": [u.parse_liq(event)], "cursor": 200, "recent_head": 200,
             "decimals": {a(1): 18, a(2): 18}}
    u.step(state)
    down["on"] = False
    out = u.step(state)
    assert [x["tx"] for x in out["latest"]["samples"]] == [h(1)] and "attempts" not in out["latest"]["samples"][0]


# ---- ds_bridged_lag_measure
def test_lag_without_gas_price_is_not_counted(monkeypatch):
    u = load("ds_bridged_lag_measure")
    monkeypatch.setattr(u, "POOLS", u.POOLS[:1])
    down = {"on": True}

    def rpc(chain, method, params, timeout=25):
        if method == "eth_gasPrice":
            if down["on"]:
                raise RuntimeError("down")
            return "0x1"
        if method == "eth_blockNumber":
            return "0x100"
        if method == "eth_getLogs":
            return []
        s = {v: k for k, v in u.SEL.items()}[params[0]["data"]]
        return {"token0": h(0x11), "token1": h(0x22), "decimals": h(18), "fee": h(500),
                "liquidity": h(10 ** 30), "slot0": h(int(1.05 ** 0.5 * 2 ** 96))}[s]

    monkeypatch.setattr(u, "rpc", rpc)
    monkeypatch.setattr(u, "llama_prices", lambda coins: {c.lower(): 1.0 for c in coins})
    state = {}
    first = u.step(state)
    assert first["positive"] == 0 and first["model_only"] == 1 and not state["open_gaps"]
    assert first["fail_kind"] == {"price_unreliable": 1}
    down["on"] = False
    assert u.step(state)["positive"] == 1
    assert u.step(state)["positive"] == 0
