"""bots/fb_svr_morpho_base：競りの落札額と、うちの試算の比べ方。"""
import importlib.util
import json
from pathlib import Path

from eth_abi import encode

ROOT = Path(__file__).resolve().parents[1]


def load():
    sp = importlib.util.spec_from_file_location("svr_unit", ROOT / "bots/fb_svr_morpho_base/unit.py")
    m = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m)
    return m


def result_log(u, bid, ok=True, token="0x" + "0" * 40):
    return {"address": u.ATLAS, "transactionHash": "0xaa", "topics": [u.T_RESULT, "0x0", "0x0", "0x0"],
            "data": "0x" + encode(["address", "uint256", "bool", "bool", "uint256"], [token, bid, True, ok, 0]).hex()}


def liq_log(u, mid="0x" + "11" * 32, user="22" * 20):
    return {"address": u.MORPHO, "topics": [u.T_MORPHO, mid, "0x" + "0" * 64, "0x" + "0" * 24 + user], "data": "0x"}


def receipt(u, logs, gas=1_000_000, price=15 * 10 ** 9):
    return {"blockNumber": hex(1000), "gasUsed": hex(gas), "effectiveGasPrice": hex(price), "logs": logs}


def test_runtime_is_the_live_contract_and_topics_match_signatures():
    u = load()
    assert u.RUNTIME == json.loads((ROOT / "live/bots/liq_morpho_base/MorphoLiquidator.json").read_text())["deployedBytecode"]
    k = lambda s: "0x" + u.kec(s.encode()).hex()  # noqa: E731
    assert u.T_RESULT == k("SolverTxResult(address,address,address,address,uint256,bool,bool,uint256)")
    assert u.T_MORPHO == k("Liquidate(bytes32,address,address,uint256,uint256,uint256,uint256,uint256)")
    assert u.T_AAVE == k("LiquidationCall(address,address,address,uint256,uint256,address,bool)")


def test_never_sends_and_has_no_live_dir():
    s = (ROOT / "bots/fb_svr_morpho_base/unit.py").read_text(encoding="utf-8")
    for bad in ("sendRawTransaction", "submitSolverOperation", "/live/base", "wss://", "intents"):
        assert bad not in s
    assert not (ROOT / "bots/fb_svr_morpho_base/live").exists()


def test_winning_bid_counts_only_successful_native_bids():
    u = load()
    assert u.winning_bid(receipt(u, [result_log(u, 5), result_log(u, 7, ok=False)])) == 5
    assert u.winning_bid(receipt(u, [result_log(u, 5, token="0x" + "33" * 20)])) is None


def test_margin_is_ours_minus_gas_minus_bid(monkeypatch):
    u = load()
    mp = ("0x" + "a1" * 20, "0x" + "a2" * 20, "0x" + "a3" * 20, "0x" + "a4" * 20, 86 * 10 ** 16)
    seen = {}

    def call(to, data, tag="latest", override=None):
        if data[:4] == u.S_PARAMS:
            return encode(["address", "address", "address", "address", "uint256"], mp)
        if data[:4] == u.S_PRICE:
            assert tag == hex(1000)              # 値段は更新後（そのブロック）
            return encode(["uint256"], [123])
        assert data[:4] == u.S_POSITION and tag == hex(999)      # 建玉は 1 つ前
        return encode(["uint256", "uint128", "uint128"], [0, 1000, 2000])

    monkeypatch.setattr(u, "call", call)
    monkeypatch.setattr(u, "find_routes", lambda c, l: [[("0x" + "b1" * 20, 0, l)]])
    monkeypatch.setattr(u, "prices", lambda t, ts: {mp[0]: (1.0, 6), u.WETH.lower(): (1500.0, 18)})
    monkeypatch.setattr(u, "best_profit", lambda *a: seen.update(tag=a[5], ov=a[6]) or 100 * 10 ** 6)
    rc = receipt(u, [result_log(u, 4 * 10 ** 16), liq_log(u), liq_log(u)])      # 同じ人は 1 回だけ
    r = u.replay(rc, 1, {})
    assert r == {"bid_usd": 60.0, "gas_usd": 22.5, "ours_usd": 100.0, "margin_usd": 17.5, "n": 1}
    assert seen["tag"] == hex(999) and seen["ov"][mp[2]]["code"].startswith("0x7f" + (123).to_bytes(32, "big").hex())


def test_step_counts_wins_losses_other_protocols_and_survives_one_failure(monkeypatch):
    u = load()
    txs = {"0x01": [liq_log(u)], "0x02": [liq_log(u)], "0x03": [{"address": "0x0", "topics": [u.T_AAVE], "data": "0x"}], "0x04": None}

    def rpc(m, p, timeout=25):
        if m == "eth_blockNumber":
            return hex(100_000)
        if m == "eth_getLogs":
            assert p[0]["topics"][3].endswith(u.DAPP[2:])
            return [dict(result_log(u, 1), transactionHash=t) for t in txs]
        if m == "eth_getTransactionReceipt":
            if txs[p[0]] is None:
                raise u.RpcError("x")
            return dict(receipt(u, txs[p[0]]), tx=p[0])
        return {"timestamp": "0x1"}

    monkeypatch.setattr(u, "rpc", rpc)
    monkeypatch.setattr(u, "replay", lambda rc, ts, st: {"bid_usd": 10.0, "gas_usd": 1.0, "ours_usd": 20.0, "margin_usd": 9.0 if rc["tx"] == "0x01" else -3.0, "n": 1})
    st = {}
    r = u.step(st)
    assert (r["opportunities"], r["positive"], r["est_net_usd"], r["errors"]) == (2, 1, 9.0, 1)
    c = r["cum"]
    assert (c["auctions"], c["morpho"], c["aave"], c["replayed"], c["would_win"], c["margin_usd"]) == (4, 2, 1, 2, 1, 9.0)
    json.dumps(st)
    st["next"] = 1                                  # 長く止まっていたら飛ばした分を数える
    assert u.step(st)["cum"]["skipped_blocks"] > 0
