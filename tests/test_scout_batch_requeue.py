"""tools/scout_batch_requeue.py：答え待ちのまとめ依頼を小さく・候補だけに組み直す（読むだけ）。"""
import importlib.util
import os

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("rq", os.path.join(HERE, "..", "tools", "scout_batch_requeue.py"))
rq = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rq)


def _hit(chain, tx, fr, to, t, net=2.0, gas=0.1):
    return {"chain": chain, "tx": tx, "from": fr, "to": to, "t": t, "net_usd": net, "gas_usd": gas}


def test_candidate_pairs_only_and_per_pair_cap():
    rows = [_hit("base", "0xa%d" % i, "0xf1", "0xc1", i * 3600, net=1.0 + i) for i in range(10)]
    rows += [_hit("base", "0xb%d" % i, "0xu%d" % i, "0xrouter", i * 3600) for i in range(9)]   # 9 人が呼ぶ＝公開の入口
    rows += [_hit("base", "0xc0", "0xf2", "0xc2", 0)]                                           # 1 回だけ＝小さい
    keep, known, npairs = rq.candidate_txs(rows, set(), "")
    assert npairs == 1
    assert len(keep) == rq.PER_PAIR and ("base", "0xa9") in keep and ("base", "0xa0") not in keep
    assert ("base", "0xb0") in known and ("base", "0xb0") not in keep


def test_ledger_and_public_entry_are_dropped():
    rows = [_hit("base", "0xa%d" % i, "0xf1aaaaaaaa", "0xc1bbbbbbbb", i * 3600) for i in range(5)]
    assert rq.candidate_txs(rows, set(), "notes 0xf1aaaaaa")[2] == 0
    assert rq.candidate_txs(rows, {"0xc1bbbbbb"}, "")[2] == 0
    assert rq.candidate_txs(rows, set(), "")[2] == 1


def test_plan_drops_answered_and_non_candidates_keeps_unknown():
    pend = [("r1", "base", ["0x1", "0x2", "0x3", "0x4"]), ("r2", "base", ["0x4", "0x5"])]
    out, drop = rq.plan(pend, {("base", "0x1")}, {("base", "0x2")}, {("base", "0x2"), ("base", "0x3")})
    assert out["base"] == ["0x2", "0x4", "0x5"]          # 0x4・0x5 は当たりに無い（台帳などから集めたもの）ので残す
    assert drop == {"answered": 1, "not_candidate": 1}


def test_chunks_small_and_slow_chain_sorts_last():
    by = {"ethereum": ["0x%d" % i for i in range(650)], "polygon": ["0x1"], "zksync": ["0x2"]}
    reqs = rq.chunks("scout-x-rq", by)
    assert max(len(r["txs"]) for r in reqs) <= rq.CHUNK
    ids = sorted(r["id"] for r in reqs)
    assert ids[-1] == "scout-x-rq-zz-ethereum-03" and ids[0] == "scout-x-rq-polygon-01"
    assert all(r["by"] == "scout" and r["chain"] for r in reqs)
