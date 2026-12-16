"""12-16 14:20：イベント起点（署名で全契約の清算を拾う）・換金ルートの読み取り・価格の誤りの除外。"""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load():
    s = importlib.util.spec_from_file_location("ulm2", ROOT / "bots" / "u_liq_missed" / "unit.py")
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


def _t(a):
    return "0x" + "0" * 24 + a[2:]


def test_cashout_reads_flash_swap_and_kept():
    m = _load()
    bot, ctr, pool, lender = "0x" + "b0" * 20, "0x" + "c0" * 20, "0x" + "90" * 20, "0x" + "a0" * 20
    weth, usdc = "0x" + "11" * 20, "0x" + "22" * 20
    flash = next(k for k, v in m.T_FLASH.items() if v == "aave_v3")
    v3 = next(k for k, v in m.T_SWAPS.items() if v == "v3")
    rc = {"from": bot, "logs": [
        {"logIndex": "0x1", "address": lender, "topics": [flash, _t(ctr), _t(usdc)], "data": "0x"},
        {"logIndex": "0x2", "address": weth, "topics": [m.T_TRANSFER, _t(ctr), _t(pool)], "data": "0x" + hex(5)[2:].rjust(64, "0")},
        {"logIndex": "0x3", "address": usdc, "topics": [m.T_TRANSFER, _t(pool), _t(ctr)], "data": "0x" + hex(900)[2:].rjust(64, "0")},
        {"logIndex": "0x4", "address": pool, "topics": [v3, _t(ctr), _t(ctr)], "data": "0x"},
        {"logIndex": "0x5", "address": usdc, "topics": [m.T_TRANSFER, _t(ctr), _t(bot)], "data": "0x" + hex(7)[2:].rjust(64, "0")}]}
    r = m.cashout(rc, ctr)
    assert r["flash"] == [{"by": "aave_v3", "lender": lender}]
    assert r["swaps"][0] == {"pool": pool, "kind": "v3", "in": weth, "in_amt": "5", "out": usdc, "out_amt": "900"}
    assert r["kept"] == {usdc: "895"} or usdc in r["kept"]


def test_discover_registers_unknown_market_and_reads_it(monkeypatch):
    m = _load()
    ct = "0x" + "77" * 20
    lg = {"address": ct, "topics": [m.T_COMP2], "data": "0x", "blockNumber": "0x63", "transactionHash": "0x" + "ab" * 32, "logIndex": "0x0"}

    def rpc(chain, method, params, timeout=25):
        if method == "eth_blockNumber":
            return "0x64"
        if method == "eth_getLogs":
            assert "address" not in params[0] and isinstance(params[0]["topics"][0], str)
            return [lg] if chain == "arbitrum" and params[0]["topics"][0] == m.T_COMP2 else []
        if method == "eth_getTransactionReceipt":
            return {"from": "0x" + "01" * 20, "gasUsed": "0x1", "effectiveGasPrice": "0x1", "logs": []}
        if method == "eth_getTransactionByHash":
            return {"to": "0x" + "02" * 20, "input": "0x12345678"}
        raise AssertionError(method)
    monkeypatch.setattr(m, "rpc", rpc)
    monkeypatch.setattr(m, "block_sec", lambda c, cache: 1.0)
    monkeypatch.setattr(m, "native_usd", lambda c, cache: 1.0)
    monkeypatch.setitem(m.READERS, "comp2", lambda src, lg, cache: {"user": "0xu", "liquidator": "0xliq", "bonus_usd": 5.0,
                                                                   "debt_usd": 100.0, "native_usd": 1.0, "bad_debt": False, "check": None})
    monkeypatch.setattr(m, "DISCOVER_CHAINS", ["ethereum", "arbitrum"])
    events, cnt = [], {"errors": 0, "opps": 0, "net": 0.0, "pos": 0, "errs": {}}
    auto = m.discover({}, __import__("time").time(), {}, events, cnt, set())
    mid = f"comp2_arbitrum_{ct[:8]}"
    assert mid in auto and events[0]["kind"] == "comp2" and events[0]["net_usd"] == 5.0 and events[0]["route"]["selector"] == "0x12345678"
    s = m.summarize(events, events[0]["t"])
    assert s[mid]["chain"] == "arbitrum" and s[mid]["addr"] == ct and s[mid]["routes"]["0xliq"]["n"] == 1


def test_price_error_not_counted_as_profit(monkeypatch):
    m = _load()
    monkeypatch.setitem(m.READERS, "aave", lambda src, lg, cache: {"user": "0xu", "liquidator": "0xl", "bonus_usd": 2_600_000.0,
                                                                  "debt_usd": 1000.0, "native_usd": 1.0, "bad_debt": False, "check": None})
    monkeypatch.setattr(m, "rpc", lambda *a, **k: {"from": "0x1", "gasUsed": "0x1", "effectiveGasPrice": "0x1", "logs": [], "to": "0x2", "input": "0x"})
    events, cnt = [], {"errors": 0, "opps": 0, "net": 0.0, "pos": 0, "errs": {}}
    src = {"id": "aave_ethereum", "chain": "ethereum", "kind": "aave", "addr": "0x" + "87" * 20, "block_sec": 12}
    m.process(src, [{"blockNumber": "0x1", "transactionHash": "0x" + "cd" * 32, "logIndex": "0x0", "topics": [], "data": "0x"}],
              1, __import__("time").time(), {}, events, cnt, set())
    assert events[0]["price_suspect"] and events[0]["bonus_usd"] is None and "net_usd" not in events[0]
