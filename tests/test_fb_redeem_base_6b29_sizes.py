"""12-23 監査の直し（間の量・往復を減らす）のテスト。手元の EVM は test_fb_redeem_base_6b29.py のものを使う。"""
import importlib.util
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location("redeem_6b29_base_tests", Path(__file__).with_name("test_fb_redeem_base_6b29.py"))
T = importlib.util.module_from_spec(spec)
spec.loader.exec_module(T)
u, E18, env = T.u, T.E18, T.env


def counted(e, monkeypatch):
    seen = []
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=20: (seen.append(m), e["ev"].rpc(m, p, timeout))[1])
    return seen


def ready(e, monkeypatch):
    T.earner_redeems(e, 10 ** 16)
    seen, st = counted(e, monkeypatch), {}
    first = u.step(st)
    seen.clear()
    return st, first, seen


def test_middle_size_wins_when_it_earns_more(env, monkeypatch):
    """0.15 は一部償還の上限で切られて赤字、1 は大きすぎて見積もれない（＝もとの 3 つでは 0.02 だけ）→ 間の量がいちばん得なら、それを依頼する。"""
    monkeypatch.setattr(u, "SIZES_WEI", (2 * 10 ** 16, 15 * 10 ** 16))
    st, r, _ = ready(env, monkeypatch)
    old = max(int(c["profit_raw"]) for c in r["candidates"] if c["result"] == "sim_ok")
    new = max(int(c["profit_raw"]) for c in r["fine"] if c["result"] == "sim_ok")
    assert new > 5 * old and len(r["fine"]) == u.FINE_KEEP
    amount, _, _, minp = T.decode(u.REDEEM_TYPES, bytes.fromhex(r["intents"][0]["data"][10:]))
    assert amount in u.FINE_WEI and new // 2 <= minp <= new


def test_no_extra_reads_when_there_is_no_gap(env, monkeypatch):
    st, _, seen = ready(env, monkeypatch)
    env["ev"].send(env["pool"], "setRate(address,uint256)", ["address", "uint256"], [env["weth"], 3000 * E18])
    r = u.step(st)
    assert "fine" not in r and "intents" not in r and r["fail_kind"] == {"sim_revert_swap": 1}
    assert seen.count("eth_call") == 5            # 見積もり＋価格＋手数料 1、Trove の並び 1、試算 3


def test_known_tail_is_dropped_when_the_order_changed(env, monkeypatch):
    st, _, _ = ready(env, monkeypatch)
    cfg = T.shape(env)
    true = u.read_tail(cfg, T.PRICE)
    assert u.read_tail(dict(cfg, tail_known=[t["addr"] for t in true]), T.PRICE) == true
    wrong = [true[1]["addr"], true[0]["addr"]] + [t["addr"] for t in true[2:]]
    assert u.read_tail(dict(cfg, tail_known=wrong), T.PRICE) == true


def test_failed_extra_quote_keeps_the_three_sizes(env, monkeypatch):
    real = u.quote

    def q(routes, stable, sizes=None, **kw):
        if sizes:
            raise RuntimeError("だめ")
        return real(routes, stable, sizes, **kw)
    monkeypatch.setattr(u, "quote", q)
    _, r, _ = ready(env, monkeypatch)
    assert r["fine_error"] == "だめ" and "fine" not in r and len(r["intents"]) == 1
