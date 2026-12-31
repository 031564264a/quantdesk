"""fb_liq_dolomite_arb：借金の無い口座の読み直しを、一度に全部ではなく、256 組に分けて少しずつ。
前は 6 時間ごとに約 21.6 万の口座を一度に読み、その 15 分だけ Arbitrum の読み取りが 3〜5 倍遅くなっていた。"""
import importlib.util
import pathlib
import random

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("dolo_cold", ROOT / "bots" / "fb_liq_dolomite_arb" / "unit.py")
u = importlib.util.module_from_spec(spec)
spec.loader.exec_module(u)


@pytest.fixture
def world(monkeypatch):
    w = {"now": 1_798_750_000.0, "debt": {}, "read": [], "blind": set()}

    def values(accts, block="latest"):
        ks = [a + ":" + n for a, n in accts]
        w["read"].append(ks)
        return [None if k in w["blind"] else (2 * w["debt"].get(k, 0.0), w["debt"].get(k, 0.0)) for k in ks]
    monkeypatch.setattr(u, "values", values)
    monkeypatch.setattr(u, "positions", lambda accts, block="latest": [[] for _ in accts])
    monkeypatch.setattr(u, "prices", lambda ms, block="latest": {})
    monkeypatch.setattr(u.time, "time", lambda: w["now"])
    return w


def many(n, seed=1):
    r = random.Random(seed)
    return ["0x%040x:%d" % (r.getrandbits(160), i) for i in range(n)]


def test_accounts_without_debt_are_read_a_little_at_a_time_and_none_is_left_out(world):
    ks = many(6000)
    owe = set(ks[:20])
    world["debt"] = dict.fromkeys(owe, 100.0)
    st = {"accts": {k: 0 if k in owe else 1 for k in ks}, "cold_turn": int(world["now"] // u.WARM_SEC) - 1}
    seen, packs = {}, 0
    for _ in range(u.COLD_SETS):
        res = {}
        u.warm(st, res)
        got = world["read"].pop()
        assert owe <= set(got) and len(got) <= 20 + 60 and res["borrowers"] == 20       # 借金のある口座は毎回。残りは 1 組（6,000 ÷ 256 ＝ 約 23）だけ
        for k in set(got) - owe:
            seen[k] = seen.get(k, 0) + 1
        packs += st.pop("accts_new", 0)
        world["now"] += u.WARM_SEC
    assert set(seen) == set(ks) - owe and set(seen.values()) == {1}                       # 1 周で、全部を 1 回ずつ
    assert packs == 0                                                                       # 印が変わらなければ、一覧の文字列（24 MB）を作り直さない


def test_a_new_debt_found_on_its_turn_is_watched_from_then_on_and_a_paid_one_is_let_go(world):
    a, b = "0xab" + "1" * 38 + ":1", "0xcd" + "2" * 38 + ":2"
    turn = int(world["now"] // u.WARM_SEC)
    st = {"accts": {a: 1, b: 0}, "cold_turn": turn + (0xab - turn) % 256 - 1}
    world["now"] = (st["cold_turn"] + 1) * u.WARM_SEC + 1.0                              # a の組の番
    world["debt"] = {a: 50.0}                                                                # b は返し終えた
    u.warm(st, {})
    assert st["accts"] == {a: 0, b: 1} and st.pop("accts_new") == 1
    world["now"] += u.WARM_SEC
    u.warm(st, {})
    assert world["read"][-1] == [a] and "accts_new" not in st
    world["blind"] = {a}                                                                     # 読めなかった口座は、印を変えない
    world["now"] += u.WARM_SEC
    u.warm(st, {})
    assert st["accts"][a] == 0 and "accts_new" not in st


def test_the_old_state_is_taken_over_without_losing_a_borrower(world):
    now, ks = int(world["now"]), many(300, 2)
    owe = set(ks[:10])
    world["debt"] = dict.fromkeys(owe, 80.0)
    st = {"accts": {k: (0 if i < 5 else now - 9000 if i < 10 else now + 5000) for i, k in enumerate(ks)}}      # 前の版：借金のある口座は 0 か過ぎた時刻、無い口座は次に読む時刻
    res = {}
    u.warm(st, res)
    assert owe <= set(world["read"][-1]) and all(st["accts"][k] == 0 for k in owe) and res["borrowers"] == 10 and st["accts_new"] == 1
    st.pop("accts_new")
    for _ in range(u.COLD_SETS):
        world["now"] += u.WARM_SEC
        u.warm(st, {})
    assert set().union(*world["read"]) == set(ks) and max(map(len, world["read"][1:])) < 30


def test_a_long_stop_does_not_bring_back_the_one_big_read(world):
    ks = many(5000, 3)
    st = {"accts": dict.fromkeys(ks, 1), "cold_turn": int(world["now"] // u.WARM_SEC)}
    world["now"] += 12 * 3600
    u.warm(st, {})
    assert len(world["read"][-1]) < 5000 * 4 / 256 * 1.6                                   # 12 時間止まっていた後でも、4 組まで
    assert u.WARM_SEC * u.COLD_SETS < 9 * 3600                                               # 1 周は 9 時間より短い
