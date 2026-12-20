import importlib.util
import json
from pathlib import Path

P = Path(__file__).resolve().parents[1] / "tools" / "tx_skim.py"
spec = importlib.util.spec_from_file_location("tx_skim", P)
s = importlib.util.module_from_spec(spec)
spec.loader.exec_module(s)

WETH = "0x" + "42" * 20
USDC = "0x" + "83" * 20
BOT, POOL = "0x" + "b0" * 20, "0x" + "c0" * 20
HEAD = 1000


def w(a):
    return "0x" + "0" * 24 + a[2:]


def fake_rpc(chain, method, params, timeout=30):
    if method == "eth_blockNumber":
        return hex(HEAD + 2)
    b = int(params[0], 16)
    if method == "eth_getBlockByNumber":
        return {"timestamp": hex(1_800_000_000 + b * 2), "transactions": [
            {"hash": f"0x{b:x}a", "from": BOT, "to": POOL, "input": "0x12345678", "value": "0x0"},
            {"hash": f"0x{b:x}b", "from": "0x" + "11" * 20, "to": POOL, "input": "0x", "value": "0x0"}]}
    if method == "eth_getBlockReceipts":
        logs = [{"address": USDC, "topics": [s.T_TRANSFER, w(BOT), w("0x" + "99" * 20)], "data": "0x" + (10 * 10 ** 6).to_bytes(32, "big").hex()},
                {"address": WETH, "topics": [s.T_TRANSFER, w("0x" + "99" * 20), w(BOT)], "data": "0x" + (5 * 10 ** 15).to_bytes(32, "big").hex()}]
        return [{"transactionHash": f"0x{b:x}a", "status": "0x1", "gasUsed": hex(100000), "effectiveGasPrice": hex(10 ** 7), "logs": logs},
                {"transactionHash": f"0x{b:x}b", "status": "0x1", "gasUsed": hex(21000), "effectiveGasPrice": hex(10 ** 7), "logs": []}]
    raise AssertionError(method)


def test_skim_accumulates_and_finds_profit(tmp_path, monkeypatch):
    monkeypatch.setattr(s, "rpc", fake_rpc)
    monkeypatch.setattr(s, "relay_chains", lambda: ["base", "newchain"])
    monkeypatch.setattr(s, "DB", tmp_path / "t.db")
    monkeypatch.setattr(s, "EXPORT", tmp_path / "e.json")
    monkeypatch.setattr(s, "MAX_BLOCKS", 5)

    def prices(keys, cache):
        for k in keys:
            cache[k] = {"base:" + USDC: (1.0, 6, 9e18), "base:" + WETH: (3000.0, 18, 9e18), s.ETH: (3000.0, 18, 9e18)}.get(k, (None, None, 9e18))
        return cache
    monkeypatch.setattr(s, "prices", prices)
    st = {"cur": {"base": HEAD - 5, "newchain": HEAD - 5}}              # 前回の続きから 5 ブロック
    out = s.step(st)
    assert out["txs_scanned"] == 20 and out["blocks_scanned"] == 10          # 2 チェーン × 5 ブロック × 2 取引（価格の無いチェーンも数える）
    assert out["profitable_txs_found"] == 5                                   # base だけ：WETH 15 ドル受け取り − USDC 10 ドル − ガス
    assert set(st["chains"]) == {"base", "newchain"} and st["cur"]["base"] == HEAD
    rep = json.loads((tmp_path / "e.json").read_text())
    assert rep["txs_total"] == 20 and rep["tokens"] == 4 and rep["earner_actors"] == 1 and rep["contracts"] == 2
    assert rep["earners"][0]["address"] == BOT and abs(rep["earners"][0]["est_profit_usd_7d"] - 5 * (15 - 10 - 0.003)) < 1e-6
    st["export_at"] = 0
    out2 = s.step(st)                                                         # 2 回目：新しいブロックが無いので増えない（二重に数えない）
    assert out2["txs_scanned"] == 0 and out2["txs_total"] == 20
    assert json.dumps(st)


def test_skips_counted_once_and_missing_block(tmp_path, monkeypatch):
    calls = {"n": 0}

    def rpc(chain, method, params, timeout=30):
        if method == "eth_blockNumber":
            return hex(HEAD + 2)
        if method == "eth_getBlockByNumber":
            calls["n"] += 1
            return None                                   # まだ無いブロック
        raise AssertionError(method)
    monkeypatch.setattr(s, "rpc", rpc)
    monkeypatch.setattr(s, "relay_chains", lambda: ["base"])
    monkeypatch.setattr(s, "DB", tmp_path / "t.db")
    monkeypatch.setattr(s, "EXPORT", tmp_path / "e.json")
    st = {"cur": {"base": HEAD - 500}}
    for _ in range(3):
        st["export_at"] = 0
        out = s.step(st)
    assert out["errors"] == 0 and st["cur"]["base"] == HEAD - 500 and out["blocks_skipped"] == 0


def test_single_receipt_fallback_and_recovery(tmp_path, monkeypatch):
    seen = {"bulk": 0, "single": 0}

    def rpc(chain, method, params, timeout=30):
        if method == "eth_blockNumber":
            return hex(HEAD + 2)
        if method == "eth_getBlockByNumber":
            b = int(params[0], 16)
            if chain == "flaky" and b == HEAD - 3:
                raise RuntimeError("internal error")               # このブロックだけいつも失敗
            if chain == "old" and b < HEAD - 2:
                raise RuntimeError("Historical queries outside the latest 128 blocks require an API key")
            return {"timestamp": hex(1_800_000_000 + b * 2), "transactions": [{"hash": f"0x{b:x}{chain}", "from": BOT, "to": POOL,
                                                                                 "input": "0x", "value": "0x0"}]}
        if method == "eth_getBlockReceipts":
            seen["bulk"] += 1
            if chain == "nobulk":
                raise RuntimeError("{'code': -32601, 'message': 'the method eth_getBlockReceipts does not exist/is not available'}")
            return [{"transactionHash": f"0x{int(params[0], 16):x}{chain}", "status": "0x1", "gasUsed": "0x1", "effectiveGasPrice": "0x1", "logs": []}]
        if method == "eth_getTransactionReceipt":
            seen["single"] += 1
            return {"transactionHash": params[0], "status": "0x1", "gasUsed": "0x1", "effectiveGasPrice": "0x1", "logs": []}
        raise AssertionError(method)
    monkeypatch.setattr(s, "rpc", rpc)
    monkeypatch.setattr(s, "relay_chains", lambda: ["nobulk", "flaky", "old"])
    monkeypatch.setattr(s, "DB", tmp_path / "t.db")
    monkeypatch.setattr(s, "EXPORT", tmp_path / "e.json")
    st = {"cur": {"nobulk": HEAD - 5, "flaky": HEAD - 5, "old": HEAD - 50}}
    for _ in range(4):
        st["export_at"] = 0
        s.step(st)
    m = st["cmeta"]
    assert m["nobulk"]["mode"] == "single" and st["cur"]["nobulk"] == HEAD and seen["single"] >= 5    # 1 取引ずつで最後まで読めた
    assert st["cur"]["flaky"] == HEAD and m["flaky"]["failed_blocks"] == 1                            # 失敗し続けるブロックは飛ばして先へ
    assert st["cur"]["old"] == HEAD and m["old"]["jumps"] >= 1                                          # 古いブロックを断る提供元は最新の近くへ
    rep = json.loads((tmp_path / "e.json").read_text())
    assert rep["chains_single_mode"] == 1 and {r["chain"] for r in rep["by_chain"]} == {"nobulk", "flaky", "old"}


def test_pick_chains_does_not_drop_bad_priced_chains_forever(monkeypatch):
    """12-20 meta：価格の分かるチェーンは bad でも外さない。外れた残りのチェーンは bad を 0 に戻して次の選び直しで試す。"""
    monkeypatch.setattr(s, "TARGET_CHAINS", 3)
    priced = [c for c in s.CHAINS][:2]
    known = priced + ["x1", "x2", "x3"]
    bad = {priced[0]: 7, "x1": 9}
    got = s.pick_chains(known, bad)
    assert got[:2] == priced                       # bad 7 の価格の分かるチェーンも入る
    assert "x1" not in got and len(got) == 3       # 残りは失敗の続くものを後回し
    assert bad["x1"] == 0 and bad[priced[0]] == 7  # 外れたものは 0 に戻る（選ばれたものは読んだ結果で決まる）
    got2 = s.pick_chains(known, bad)
    assert len(got2) == 3


def test_need_repick_when_priced_chain_left_out():
    """12-20 21:00 meta（P121）：前の選びで価格の分かるチェーンが外れていれば、6 時間を待たずに選び直す。"""
    import time as _t
    now = _t.time()
    priced = list(s.CHAINS)[:2]
    st = {"chains": [priced[0], "x1"], "chains_at": now, "known": priced + ["x1"]}
    assert s.need_repick(st, now)                              # priced[1] が外れている
    st["chains"] = priced + ["x1"]
    assert not s.need_repick(st, now)                          # 全部入っていれば選び直さない
    st2 = {"chains": priced, "chains_at": now}
    assert s.need_repick(st2, now)                             # known の無い前の版の状態は 1 回選び直す
    st3 = {"chains": [priced[0]], "chains_at": now, "known": [priced[0], "x1"]}
    assert not s.need_repick(st3, now)                         # 中継に無い価格の分かるチェーンは理由にしない
