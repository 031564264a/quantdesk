"""12-25 earner：同時に何人も割れた時、2 人目からも依頼が送る係に届く。
送る係（live/ai_live.py の execute）は、1 本送ると同じチェーンの結果待ちと 60 秒の間隔（SEND_GAP）で、その間の依頼を捨てる。
単位が「同じ機会の依頼は 1 回だけ」だと、捨てられた人は二度と送られなかった。"""
import importlib.util
from pathlib import Path

import pytest

from live import ai_live

ROOT = Path(__file__).resolve().parents[1]
UNITS = ["fb_liq_aave2v3_avax", "fb_liq_aave2_curve_avax"] + ["fb_liq_aave3_" + x for x in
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


MORE = ["fb_liq_" + x for x in ("aave4_arc", "aave4_eth", "aave4_ethena_eth", "aave4_op", "aave4_weeth_eth", "aave4_xaut_eth", "aave3_megaeth",
                               "aave3_neverland_monad", "venus_arb", "venus_zksync", "moonwell_op", "mendi_linea", "tectonic_cro")]


@pytest.mark.parametrize("unit", UNITS + MORE)
def test_same_part_everywhere(unit):
    """25 単位の部品（ask_ok）は同じ動き：30 秒おき・10 回まで・機会が終わったら数え直し。試す順は、頼んでいない人が先。"""
    src = (ROOT / "bots" / unit / "unit.py").read_text(encoding="utf-8")
    sp = importlib.util.spec_from_file_location("part_" + unit, ROOT / "bots" / unit / "unit.py")
    m = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m)
    st, eps, got = {}, {}, []
    for t in range(0, 600, 10):
        if m.ask_ok(st, eps, "a", 1000 + t):
            got.append(t)
        eps["a"] = 1
    assert got == [30 * i for i in range(10)]
    assert m.ask_ok(st, eps, "b", 1601)                      # 別の人には関係ない
    eps.pop("a")
    assert m.ask_ok(st, eps, "a", 1700)                      # いったん直ってまた割れた＝新しい機会
    assert src.count("ask_ok(state, eps, ") == 2             # 定義と、依頼の前の 1 回
    if "aave4" in unit:                                      # 並べ替えは pick_todo。全員に届くかは test_fb_liq_aave4_common_1225.py の reach が動きで見る
        assert src.count("pick_todo(") == 2
    else:
        assert src.count("asked.get(") == 2                  # 中身と、並べ替え


@pytest.mark.parametrize("unit", ["fb_liq_aave2_phiat_pls", "fb_liq_silo2_arb"])
def test_small_units_ask_again(unit):
    """小さい 2 市場：出し直しだけを入れた。部品は同じ。"""
    text = [(ROOT / "bots" / x / "unit.py").read_text(encoding="utf-8").replace("\r\n", "\n") for x in (unit, UNITS[1])]
    part = [t[t.index("def ask_ok("):].split("\n\n\n")[0] for t in text]
    assert part[0] == part[1] and text[0].count("if ask_ok(state, ") == 1 and "ASK_GAP, ASK_MAX = 30, 10" in text[0]


@pytest.mark.parametrize("unit", ["fb_liq_aave3_megaeth", "fb_liq_aave3_neverland_monad"])
def test_shared_units_reach_everyone(unit, monkeypatch):
    m, clock, broken = load(unit, monkeypatch)
    monkeypatch.setattr(m, "executor", lambda: "0x" + "9" * 40)
    monkeypatch.setattr(m, "run_data", lambda *a, **k: next(x for x in a if x in WHO).encode())
    st, last, sent = {"borrowers": {}, "reserves": {}, "unit": 10 ** 8, "markets": {}}, 0.0, []
    for _ in range(60):
        for it in m.step(st).get("intents") or []:
            if clock[0] - last >= ai_live.SEND_GAP:
                last = clock[0]
                sent.append(bytes.fromhex(it["data"][2:]).decode())
                broken.remove(sent[-1])
        clock[0] += 5
    assert sorted(sent) == WHO
