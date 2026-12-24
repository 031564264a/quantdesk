"""12-25 earner：同時に何人も割れた時、2 人目からも依頼が送る係に届く。
送る係（live/ai_live.py の execute）は、1 本送ると同じチェーンの結果待ちと 60 秒の間隔（SEND_GAP）で、その間の依頼を捨てる。
単位が「同じ機会の依頼は 1 回だけ」だと、捨てられた人は二度と送られなかった。"""
import importlib.util
from pathlib import Path

import pytest

from live import ai_live

ROOT = Path(__file__).resolve().parents[1]
UNITS = ["fb_liq_aave2v3_avax"] + ["fb_liq_aave3_" + x for x in
                                   ("avax", "celo", "linea", "main_eth", "monad", "plasma", "scroll", "sei", "spark_eth", "xlayer", "zksync")]
WHO = ["0x" + c * 40 for c in "abcd"]


def load(unit, monkeypatch):
    sp = importlib.util.spec_from_file_location("ask_" + unit, ROOT / "bots" / unit / "unit.py")
    m = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m)
    clock, broken = [1_000_000.0], list(WHO)
    pair = {"coll": "0x" + "1" * 40, "debt": "0x" + "2" * 40, "amount": 10 ** 9, "debt_usd": 1000.0, "coll_usd": 1200.0, "debt_dec": 6, "coll_amt": 1}
    best = {"src": 2, "amount": 10 ** 9, "route": [], "profit": 10 ** 8, "data": b"", "exit": [], "sendable": True, "paid": "debt", "coll": pair["coll"], "lender": "0x" + "3" * 40}

    def best_of(*a, **k):
        clock[0] += 3                                      # 1 人の試算に 3 秒
        return pair, dict(best)
    fakes = {"rpc": lambda *a, **k: "0x64", "load_market": lambda *a, **k: None, "scan": lambda *a, **k: [], "judge_races": lambda *a, **k: {},
             "unhealthy": lambda st, *a, **k: [(u, 10 ** 9 - i, 99 * 10 ** 16) for i, u in enumerate(WHO) if u in broken],
             "read_prices": lambda *a, **k: {}, "fix_unit": lambda *a, **k: None, "base_and_native": lambda *a, **k: (1.0, 20.0),
             "positions_of": lambda *a, **k: [], "pick_pair": lambda *a, **k: pair, "best_of": best_of, "gas_of": lambda d: (10 ** 6, "x"),
             "paid_usd": lambda *a, **k: 100.0, "value_usd": lambda *a, **k: 100.0, "net_usd": lambda *a, **k: (0.1, 99.9),
             "liq_data": lambda *a, **k: next(x for x in a if x in WHO).encode(), "min_profit_floor": lambda *a, **k: 1}
    for k, v in fakes.items():
        if hasattr(m, k):
            monkeypatch.setattr(m, k, v)
    monkeypatch.setattr(m.time, "time", lambda: clock[0])
    return m, clock, broken


@pytest.mark.parametrize("unit", UNITS)
def test_every_broken_borrower_reaches_the_sender(unit, monkeypatch):
    m, clock, broken = load(unit, monkeypatch)
    st = {"borrowers": {}, "reserves": {}, "unit": 10 ** 8, "markets": {}}
    t0, last_send, sent, asked, first = clock[0], 0.0, [], {}, None
    while clock[0] < t0 + 400:
        r = m.step(st)
        assert r["errors"] == 0, r.get("last_error")
        its = r.get("intents") or []
        assert len(its) <= 1                                # 1 人分が出たら、すぐ渡す
        for it in its:
            who = bytes.fromhex(it["data"][2:]).decode()
            asked[who] = asked.get(who, 0) + 1
            first = first or clock[0] - t0
            if clock[0] - last_send >= ai_live.SEND_GAP:    # 送る係：間隔の間に来た依頼は捨てる
                last_send = clock[0]
                sent.append(who)
                broken.remove(who)                          # 通った＝もう割れていない
        clock[0] += 5
    assert first == 3                                       # 前は 4 人の試算が終わるまで（12 秒）渡さなかった
    assert sorted(sent) == WHO                              # 前は 1 人だけ
    assert max(asked.values()) <= m.ASK_MAX
    assert r["sim_positive_step"] == 0 and st["eps" if "eps" in st else "episodes"] == {}


@pytest.mark.parametrize("unit", UNITS)
def test_asking_stops_and_counts_once(unit, monkeypatch):
    """通らないまま割れ続ける人：30 秒おきに 6 回まで。成績に数えるのは 1 回だけ。"""
    m, clock, broken = load(unit, monkeypatch)
    broken[:] = WHO[:1]
    st, at, counted = {"borrowers": {}, "reserves": {}, "unit": 10 ** 8, "markets": {}}, [], 0
    for _ in range(100):
        r = m.step(st)
        counted += r["sim_positive_step"]
        if r.get("intents"):
            at.append(clock[0])
        clock[0] += 5
    assert len(at) == m.ASK_MAX and min(b - a for a, b in zip(at, at[1:])) >= m.ASK_GAP - 3 and counted == 1
