"""12-27 外部レビューの指摘のうち、Morpho の清算の単位（組 morpho_a の 11 本）で、コードで確かめて直したもの。ネットワークなし（RPC は偽物）。"""
import importlib.util
import json
import time
from pathlib import Path

import pytest
import requests

ROOT = Path(__file__).resolve().parents[1]


def A(n):
    return "0x%040x" % n


def load(name):
    s = importlib.util.spec_from_file_location("r3a_" + name, ROOT / "bots" / name / "unit.py")
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


def new_res():
    return {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_positive_step": 0, "sim_positive_now": 0, "fail_kind": {}}


# ---------- #40 fb_liq_morphopre_base ・ #202 fb_liq_morphopre_eth ----------

@pytest.fixture(params=["fb_liq_morphopre_base", "fb_liq_morphopre_eth"])
def pre(request):
    return load(request.param)


def pre_case(u, monkeypatch, gas_price=10 ** 9, profit=2_000_000):
    """USDC の借入の市場に、早期清算できる人が 1 人。試算はいつも profit（2 USDC）。→ (state, rows, 試算の回数)"""
    p, n = u.PRES[0], []
    st = {"markets": {p: {"mp": [u.USDC, A(0xC0), A(0xC1), A(0xC2), 86 * 10 ** 16]}}}
    row = {"pre": p, "user": A(1), "shares": 10 ** 12, "debt": 10 ** 10, "coll": 10 ** 8, "max": 2 * 10 ** 11, "bonus": 0.0438, "near": 1.01}
    route = [(A(9), 0, u.USDC)]
    monkeypatch.setattr(u, "find_routes", lambda *a: [route])
    monkeypatch.setattr(u, "best_sim", lambda *a: n.append(1) or ({"profit": profit, "route": route, "shares": 5, "gas": 700_000}, {}))
    monkeypatch.setattr(u, "rpc", lambda m, p, *a: {"eth_gasPrice": hex(gas_price)}[m])
    return st, [row], n


def test_morphopre_without_the_eth_price_nothing_is_asked(pre, monkeypatch):
    st, rows, _ = pre_case(pre, monkeypatch)
    res = new_res()
    assert pre.try_rows(st, rows, 5, 0.0, res) is False                  # ETH の値段が読めない＝ガス代を引けない
    assert "intents" not in res and res["positive"] == 0 and res["sim_positive_step"] == 0 and not st["episodes"]
    assert res["fail_kind"] == {"price_unreliable": 1} and max(st["skip"].values()) < time.time() + 60      # 長い休みにしない
    st["skip"], res = {}, new_res()
    assert pre.try_rows(st, rows, 6, 1500.0, res) is True                # 読めれば、ガス代（1.05 ドル）を引いて黒字
    assert res["positive"] == 1 and res["est_net_usd"] == pytest.approx(0.95) and len(res["intents"]) == 1


def test_morphopre_zero_gas_price_is_not_a_profit(pre, monkeypatch):
    st, rows, _ = pre_case(pre, monkeypatch, gas_price=0)
    res = new_res()
    assert pre.try_rows(st, rows, 5, 1500.0, res) is False
    assert "intents" not in res and res["positive"] == 0 and res["fail_kind"] == {"price_unreliable": 1}


def test_morphopre_dust_still_rests_ten_minutes(pre, monkeypatch):
    st, rows, n = pre_case(pre, monkeypatch)
    rows[0]["debt"], res = 10, new_res()
    assert pre.try_rows(st, rows, 5, 1500.0, res) is False
    assert res["fail_kind"] == {"dust_skipped": 1} and min(st["skip"].values()) > time.time() + 500 and not n


def pre_step(u, monkeypatch, natives, rows, tried):
    """_step だけを動かす。natives は native_price の返す値の列、tried は try_rows に渡った ETH の値段。"""
    monkeypatch.setattr(u, "rpc", lambda m, p, *a: "0x64")
    monkeypatch.setattr(u, "load_markets", lambda st: st["markets"])
    monkeypatch.setattr(u, "scan", lambda *a: [])
    monkeypatch.setattr(u, "refresh_users", lambda *a: None)
    monkeypatch.setattr(u, "native_price", lambda st, now: natives.pop(0) if natives else pytest.fail("値段を何度も読んでいる"))
    monkeypatch.setattr(u, "read_rows", lambda st, only=None: [dict(r) for r in rows])
    monkeypatch.setattr(u, "try_rows", lambda st, rs, head, native, res: tried.append(native) or len(tried) >= 3)
    monkeypatch.setattr(u, "LOOP_GAP", 0)


def test_morphopre_reads_the_price_again_in_the_loop(pre, monkeypatch):
    st, rows, _ = pre_case(pre, monkeypatch)
    tried, natives = [], [0.0, 0.0, 1500.0]
    pre_step(pre, monkeypatch, natives, rows, tried)
    res = new_res()
    pre._step(st, res)
    assert tried == [0.0, 0.0, 1500.0] and not natives and res["native_usd"] == 1500.0      # 読めるまで、くり返しの中で読み直す


def test_morphopre_counts_each_revert_reason_once(pre, monkeypatch):
    st, rows, _ = pre_case(pre, monkeypatch)
    kinds, res = [{"sim_revert_swap": 3}, {"sim_negative": 1}, {"sim_revert_swap": 2}], new_res()
    monkeypatch.setattr(pre, "best_sim", lambda *a: (None, kinds.pop(0)))
    for _ in range(3):
        st["skip"] = {}
        pre.try_rows(st, rows, 5, 1500.0, res)
    assert res["revert_detail"] == {"sim_revert_swap": 5, "sim_negative": 1}      # 前は、今回出なかった理由の数が倍になっていた


def test_morphopre_counts_each_earner_once(pre, monkeypatch):
    st, rows, _ = pre_case(pre, monkeypatch)
    pre_step(pre, monkeypatch, [1500.0], [], [])
    st["liquidators"], res = {e: 2 for e in pre.EARNERS}, new_res()
    pre._step(st, res)
    assert res["earner_seen"] == sum(st["liquidators"].values())


# ---------- #47 fb_liq_midnight_base ----------

MID = "0x" + "ab" * 32
CA, CB = A(0xCA), A(0xCB)      # 担保 2 種類


@pytest.fixture
def mb():
    return load("fb_liq_midnight_base")


def supply_log(u, user, coll, block):
    t = lambda a: "0x" + a[2:].rjust(64, "0")  # noqa: E731
    return {"topics": [u.T_SUPPLY, MID, t(coll), t(user)], "data": "0x", "blockNumber": hex(block), "transactionHash": "0x1"}


def mb_scan(u, monkeypatch, old, new):
    """古い側（ブロック 60）に old、新しい側（ブロック 100）に new の担保のログがあるときの、借り手の一覧。"""
    logs = [supply_log(u, A(7), old, 60), supply_log(u, A(8), CA, 61), supply_log(u, A(7), new, 100)]
    monkeypatch.setattr(u, "get_logs", lambda ids, topic, lo, hi: [x for x in logs if lo <= int(x["blockNumber"], 16) <= hi])
    st, res = {"markets": {MID: {}}, "fwd": 90, "back": 90, "back_floor": 50}, new_res()
    u.scan(st, 120, res)
    assert res["errors"] == 0 and json.loads(json.dumps(st)) == st
    return st["users"][MID]


def test_midnight_base_keeps_every_collateral_in_any_order(mb, monkeypatch):
    debts = {A(7): 9 * 10 ** 6, A(8): 5 * 10 ** 6}
    for old, new in ((CA, CB), (CB, CA), (CA, CA)):
        us = mb_scan(mb, monkeypatch, old, new)
        assert mb.groups(debts, us, CA) == [[A(7)], [A(7), A(8)]]             # 前は、さかのぼって見つけた古い担保だけが残った
        assert mb.groups(debts, us, CB) == ([[A(7)]] if CB in (old, new) else [])
        assert mb.with_spares({"users": [A(8)]}, debts, us, CB)[1:] == ([A(7)] if CB in (old, new) else [])
        assert us[A(8)] == CA                                               # 1 種類だけの人の持ち方は前と同じ


def mb_look(u, monkeypatch, users, colls_left, cands=None, cost=None, gas_price=10 ** 9, st=None, now=1100):
    """look を 1 回。colls_left は {(借り手, 担保の番号): 残高 か None（読めない）}。cands は try_pools の答え。cost は 人数 → ガス代。"""
    m = {"colls": [CA, CB], "maturity": 1000, "pools": {"0": [A(9)], "1": [A(9)]}}
    asked, seen = [], {}
    monkeypatch.setattr(u, "read_debts", lambda mid, us: {x: 5 * 10 ** 6 for x in us})
    monkeypatch.setattr(u, "call", lambda to, data, **k: (1500 * 10 ** 8).to_bytes(32, "big"))
    monkeypatch.setattr(u, "rpc", lambda m, p, *a: {"eth_gasPrice": hex(gas_price)}[m])

    def mc(calls, block="latest"):
        out = []
        for to, d in calls:
            assert to == u.MIDNIGHT and d[:4] == u.S_COLL and d[4:36] == u.id_bytes(MID)
            who, k = "0x" + d[48:68].hex(), int.from_bytes(d[68:100], "big")
            asked.append((who, k))
            v = colls_left[(who, k)]
            out.append((v is not None, b"" if v is None else v.to_bytes(32, "big")))
        return out
    monkeypatch.setattr(u, "multicall", mc)

    def pools(mid, m, index, debts, us, coll):
        seen[index] = sorted(x for x in debts if coll in (us.get(x) or "").split(","))
        return (cands or []) if index == 1 else [], []
    monkeypatch.setattr(u, "try_pools", pools)
    if cost:
        monkeypatch.setattr(u, "gas_usd", lambda b, eth, gp: (cost(b["n"]), 1, "estimate"))
    st, res = {"users": {MID: users}} if st is None else st, new_res()
    return u.look(st, MID, m, now, res), res, asked, seen, st


def test_midnight_base_uses_only_the_collateral_that_is_left(mb, monkeypatch):
    users = {A(7): CA + "," + CB, A(8): CA}
    _, _, asked, seen, st = mb_look(mb, monkeypatch, users, {(A(7), 0): 0, (A(7), 1): 3})
    assert sorted(asked) == [(A(7), 0), (A(7), 1)] and seen == {0: [A(8)], 1: [A(7)]}      # 引き出した担保では試さない
    assert st["users"][MID] == users                                        # 一覧は変えない（また入れることがある）
    _, _, _, seen, _ = mb_look(mb, monkeypatch, users, {(A(7), 0): None, (A(7), 1): 3})
    assert seen == {0: [A(7), A(8)], 1: [A(7)]}                             # 読めなかった担保は「無い」とみなさない
    _, _, asked, _, _ = mb_look(mb, monkeypatch, {A(8): CA, A(9): CB}, {})
    assert asked == []                                                      # 1 種類だけの人しか居なければ、読み取りは増えない


def cand(n, usd, index=1):
    return {"profit": int(usd * 1e6), "route": [[A(9), A(0x5DC)]], "users": [A(100 + i) for i in range(n)], "borrow": 10 ** 9, "index": index, "mid": MID}


def test_midnight_base_picks_the_group_that_keeps_the_most_after_gas(mb, monkeypatch):
    few, many = cand(1, 9.5), cand(30, 10.0)                                 # 粗利は 30 人が上、ガスを引くと 1 人が上
    users = {x: CB for x in many["users"]}
    row, res, *_ = mb_look(mb, monkeypatch, users, {}, [many, few], lambda n: 0.6 + 0.2 * n)
    assert row["n"] == 1 and row["net_usd"] == pytest.approx(8.7) and len(res["intents"]) == 1 and res["opportunities"] == 1
    # 30 人はガスで赤字、1 人なら黒字：前は sim_negative で終わっていた
    row, res, *_ = mb_look(mb, monkeypatch, users, {}, [many, few], lambda n: 0.6 + 0.4 * n)
    assert row["n"] == 1 and res["sim_positive_step"] == 1 and "sim_negative" not in res["fail_kind"]


def test_midnight_base_looks_at_a_second_size_when_the_first_is_red(mb, monkeypatch):
    few, many, more = cand(1, 2.0), cand(3, 9.0), cand(3, 8.9)
    users = {x: CB for x in many["users"]}
    asked = []
    row, res, *_ = mb_look(mb, monkeypatch, users, {}, [many, more, few], lambda n: asked.append(n) or {3: 20.0, 1: 0.5}[n])
    assert asked == [3, 1] and row["n"] == 1 and row["net_usd"] == pytest.approx(1.5) and len(res["intents"]) == 1
    asked.clear()
    row, res, *_ = mb_look(mb, monkeypatch, users, {}, [many, more, few], lambda n: asked.append(n) or {3: 20.0, 1: 5.0}[n])
    assert asked == [3, 1] and res["fail_kind"] == {"sim_negative": 1} and "intents" not in res and row["net_usd"] == pytest.approx(-3.0)      # 見積もりは 2 案まで


def test_midnight_base_groups_that_differ_only_at_the_end_are_both_asked(mb, monkeypatch):
    """前は先頭の約 5 人と合計の額だけで見分け、後ろだけ違う同額の組・売る担保の違う組を「依頼済み」にしていた。"""
    one, st = cand(6, 50.0), {}
    two, other = {**one, "users": one["users"][:5] + [A(200)]}, {**one, "index": 0}
    users = {x: CA + "," + CB for x in one["users"] + [A(200)]}
    st["users"] = {MID: users}
    left = {(x, k): 1 for x in users for k in (0, 1)}
    ask = lambda c, now: len(mb_look(mb, monkeypatch, users, left, [c], lambda n: 1.0, st=st, now=now)[1].get("intents", []))  # noqa: E731
    assert [ask(one, 1100), ask(two, 1101), ask(other, 1102)] == [1, 1, 1]
    assert [ask(one, 1103), ask(two, 1104), ask(one, 1100 + mb.RESEND_SEC)] == [0, 0, 1]      # 同じ組は、これまでどおり間隔をあけて出し直す


def test_midnight_base_zero_gas_price_is_not_a_profit(mb, monkeypatch):
    row, res, *_ = mb_look(mb, monkeypatch, {A(100): CB}, {}, [cand(1, 2.0)], lambda n: 0.0, gas_price=0)
    assert res["fail_kind"] == {"price_unreliable": 1} and "intents" not in res and row["net_usd" if "net_usd" in row else "best_usd"] is None


# ---------- #49 fb_liq_midnight_eth ・ #48 fb_liq_midnight_bid_eth ----------

@pytest.fixture(params=["fb_liq_midnight_eth", "fb_liq_midnight_bid_eth"])
def me(request):
    return load(request.param)


@pytest.fixture
def bid():
    return load("fb_liq_midnight_bid_eth")


def me_find(users, usd, borrow=10 ** 9):
    return {"rank": 1.0, "profit": int(usd * 1e6), "route": [[A(9), A(0x5DC)]], "users": users, "borrow": borrow, "index": 0, "mid": MID}


def me_two_looks(u, monkeypatch, blocks):
    """1 回の中の 1 度目の試算は赤字、12 秒後の 2 度目は黒字。blocks は eth_blockNumber の答えの列（None は読めない）。→ (state, 相手が ブロック b で取ったときの勝敗)"""
    clock, usd, left = [10_000_000.0], [0.05, 100.0], list(blocks)
    monkeypatch.setattr(u.time, "time", lambda: clock[0])
    monkeypatch.setattr(u.time, "sleep", lambda s: clock.__setitem__(0, clock[0] + s))

    def rpc(method, params, timeout=20):
        assert method == "eth_blockNumber"
        b = left.pop(0)
        if b is None:
            raise u.RpcError("Read timed out.")
        return hex(b)
    monkeypatch.setattr(u, "rpc", rpc)
    monkeypatch.setattr(u, "load_markets", lambda st: None)
    monkeypatch.setattr(u, "prices", lambda: (1_500.0, 10 ** 8))
    monkeypatch.setattr(u, "read_debts", lambda st, mid, everyone=False: {A(7): 9_000 * 10 ** 6})
    monkeypatch.setattr(u, "search", lambda *a, **k: (me_find([A(7)], usd.pop(0)), {}))
    monkeypatch.setattr(u, "gas_usd", lambda best, eth, gp: (0.1, 700_000, "x"))
    monkeypatch.setattr(u, "scan", lambda *a, **k: [])
    st = {"users": {MID: {A(7): [A(5)]}}, "markets": {MID: {"loan": u.USDC, "maturity": clock[0] - 30, "colls": [A(5)]}}}
    res = u.step(st)
    assert res["errors"] == 0 and res["sim_positive_step"] == 1 and len(res["intents"]) == 1 and not usd

    def race(b):
        again = json.loads(json.dumps(st))
        u.judge_race(again, [{"block": b, "tx": "0x2", "by": A(9), "mid": MID, "user": A(7), "repaid": 1.0}])
        return again["seen"][MID + A(7)]["race"]
    return st, race


def test_midnight_eth_race_uses_the_block_of_the_look_that_was_positive(me, monkeypatch):
    st, race = me_two_looks(me, monkeypatch, [100, 101])
    assert st["seen"][MID + A(7)]["block"] == 101                            # 前は回の始めの 100 と書いていた
    assert [race(b) for b in (101, 102, 103)] == ["lost_race", "lost_race", "won_race"]      # 見えた次のブロック（102）で取られたら、先に出せていない


def test_midnight_eth_race_stays_open_when_the_block_is_unknown(me, monkeypatch):
    st, race = me_two_looks(me, monkeypatch, [100, None])
    assert st["seen"][MID + A(7)]["block"] is None and race(200) == "unknown"      # 読めないときに、勝ったことにしない


def me_look(u, monkeypatch, st, now, found, debts, cost=0.1, gas_price=10 ** 8):
    monkeypatch.setattr(u, "rpc", lambda *a, **k: "0x64")
    monkeypatch.setattr(u, "prices", lambda: (1_467.0, gas_price))
    monkeypatch.setattr(u, "read_debts", lambda st, mid, everyone=False: dict(debts))
    monkeypatch.setattr(u, "search", lambda *a, **k: (found, {}))
    monkeypatch.setattr(u, "gas_usd", lambda best, eth, gp: (cost, 700_000, "x"))
    res = {**new_res(), "head": 100}
    row = u.look(st, MID, {"loan": u.USDC, "maturity": 1_000, "colls": [A(5)]}, now, res)
    return row, res


def test_midnight_eth_groups_that_differ_only_at_the_end_are_both_asked(me, monkeypatch):
    debts = {A(i): 10 ** 9 for i in range(1, 9)}                             # 借金は全員同じ額
    st = {"users": {MID: {x: [A(5)] for x in debts}}}
    one, two = [A(i) for i in (1, 2, 3, 4, 5, 6)], [A(i) for i in (1, 2, 3, 4, 5, 7)]
    ask = lambda now, us: len(me_look(me, monkeypatch, st, now, me_find(us, 50.0), debts)[1].get("intents", []))  # noqa: E731
    assert [ask(1_100, one), ask(1_101, two)] == [1, 1]                      # 前は先頭の約 5 人だけを見て、別の組を「依頼済み」にしていた
    assert [ask(1_102, one), ask(1_130, one), ask(1_131, two)] == [0, 0, 0]  # 同じ組は、これまでどおり出し直さない


def test_midnight_eth_zero_gas_price_is_not_a_profit(me, monkeypatch):
    st = {"users": {MID: {A(7): [A(5)]}}}
    _, res = me_look(me, monkeypatch, st, 1_100, me_find([A(7)], 5.0), {A(7): 10 ** 9}, cost=0.0, gas_price=0)
    assert res["fail_kind"] == {"price_unreliable": 1} and "intents" not in res and res["positive"] == 0 and not st.get("seen")


def bid_pick(u, monkeypatch, usd, n_users):
    """人数 → 粗利（ドル）の表 usd のとき、まとめた試算と 1 つずつの試算が選ぶ人数。1 gwei・ETH 1,467 ドル。"""
    debts = {A(i): 3_000 * 10 ** 6 for i in range(1, n_users + 1)}
    st, m = {"users": {MID: {x: [A(5)] for x in debts}}}, {"colls": [A(5)], "maturity": 0}
    monkeypatch.setattr(u, "routes_of", lambda *a: [[[A(9), u.USDC]]])
    monkeypatch.setattr(u, "sim_split", lambda mid, jobs, at=None: [int(usd[len(us)] * 1e6) for _, us, _, _ in jobs])
    monkeypatch.setattr(u, "call", lambda to, data, **k: int(usd[len(u.decode(u.LIQ_TYPES, data[4:])[2])] * 1e6).to_bytes(32, "big"))
    fast, slow = (f(st, MID, m, debts, 10 ** 6, 1467.0, 10 ** 9)[0] for f in (u.search, u.search_slow))
    assert fast["rank"] == slow["rank"]
    return len(fast["users"]), len(slow["users"])


def test_midnight_bid_ranks_by_what_is_left_after_paying_the_builder(bid, monkeypatch):
    """1 人で粗利 10.0 ドルと、5 人で 12.5 ドル。ガス代だけ引けば 5 人、7 割を作り手に払った後では 1 人のほうが手元に残る。"""
    usd = {1: 10.0, 2: 10.2, 4: 11.5, 5: 12.5}
    gas = lambda n: (bid.GAS_FIRST + bid.GAS_NEXT * (n - 1)) * 1467.0 / 1e9  # noqa: E731
    keep = lambda n: bid.split_profit(usd[n], 1467.0, 10 ** 9)[1] - gas(n)  # noqa: E731
    assert usd[5] - gas(5) > usd[1] - gas(1) and keep(1) > keep(5)
    assert bid_pick(bid, monkeypatch, usd, 5) == (1, 1)
    # 粗利が小さいうちは契約がガス代の 1.5 倍を owner に残すので、残る額はどれも同じに見える。送る係が断る 1 人の案ではなく、送れる案を選ぶ
    small = {1: 2.2, 2: 8.0}
    assert 0.95 * 0.3 * small[1] < gas(1) and 0.95 * 0.3 * small[2] > gas(2)
    assert bid_pick(bid, monkeypatch, small, 2) == (2, 2)


def test_midnight_bid_does_not_ask_what_the_sender_would_refuse(bid, monkeypatch):
    """送る係は「残る額（粗利の 3 割）」の 95% までしかガス代に使わない。断られる見込みのうちは依頼も「依頼済み」の印も付けず、届いた回にすぐ出す。"""
    st, debts = {"users": {MID: {A(7): [A(5)]}}}, {A(7): 10 ** 9}
    row, res = me_look(bid, monkeypatch, st, 1_100, me_find([A(7)], 3.4), debts, cost=1.0, gas_price=10 ** 9)
    assert row["sender_ok"] is False and row["net_usd"] > 0 and "intents" not in res and not st["sent"]
    assert res["sim_positive_step"] == res["positive"] == 1                 # paper の数え方は変えない
    row, res = me_look(bid, monkeypatch, st, 1_112, me_find([A(7)], 3.8), debts, cost=1.0, gas_price=10 ** 9)
    assert row["sender_ok"] is True and len(res["intents"]) == 1 and res["positive"] == 0      # 前は「1.2 倍に増えるまで待つ」で止まっていた


# ---------- #54 fb_liq_morpho_op ・ #50 fb_liq_morpho_bera ・ #55 fb_liq_morpho_polygon ・ #52 fb_liq_morpho_kaia ・ #53 fb_liq_morpho_major_arb ・ #51 fb_liq_morpho_flr（同じ作り） ----------

MO, ORA, IRM = "0x" + "aa" * 32, A(0x0A), A(0x0B)
POOL_A, POOL_B = A(0xAA01), A(0xBB01)


@pytest.fixture(params=["fb_liq_morpho_op", "fb_liq_morpho_bera", "fb_liq_morpho_polygon"])
def mo(request):
    return load(request.param)


@pytest.fixture(params=["fb_liq_morpho_op", "fb_liq_morpho_bera", "fb_liq_morpho_polygon", "fb_liq_morpho_kaia", "fb_liq_morpho_major_arb"])
def mk(request):
    return load(request.param)


@pytest.fixture(params=["fb_liq_morpho_op", "fb_liq_morpho_bera", "fb_liq_morpho_polygon", "fb_liq_morpho_kaia", "fb_liq_morpho_major_arb", "fb_liq_morpho_flr"])
def ml(request):
    return load(request.param)


def loan_of(u):
    return next(getattr(u, k) for k in ("USDC", "HONEY", "USDT", "USDT0") if hasattr(u, k))


def coll_of(u):
    return next(iter(getattr(u, "COLLS", {})), A(0xC0))


def price_of(u):
    """evaluate に渡すガスの通貨の値段（op・major_arb は ETH、bera は BERA、kaia は KAIA、polygon・flr は通貨ごとの表）。"""
    return {t: {getattr(u, "WETH", ""): 2000.0, getattr(u, "WPOL", ""): 0.2}.get(t, 1.0) for t in u.DECIMALS} if hasattr(u, "WPOL") or hasattr(u, "WFLR") else 2000.0 if hasattr(u, "USDC") else 1.0


def dollars(u, d):
    return d * 10 ** u.DECIMALS[loan_of(u)]


def person(u, who, debt=1000, hf=0.99):
    d = dollars(u, debt)
    return {"key": who + MO, "market": MO, "user": who, "mp": [loan_of(u), coll_of(u), ORA, IRM, 86 * 10 ** 16], "shares": d * 10 ** 6, "coll": int(d * hf / 0.86),
            "debt": d, "raw_debt": d, "limit": int(d * hf), "hf": hf, "tba": 10 ** 30, "tbs": 10 ** 36, "last": 0, "rate": 0}


class Chain:
    """multicall の偽物。people {番地: (借金のドル, 健全度)}。dead に入れた番地（人・オラクル）だけ応答が欠ける。"""

    def __init__(self, u, people):
        self.u, self.people, self.dead, self.params = u, people, set(), {MO: [loan_of(u), coll_of(u), ORA, IRM, 86 * 10 ** 16]}

    def __call__(self, calls):
        from eth_abi import encode
        u, out = self.u, []
        for to, d in calls:
            d = bytes(d)
            if d[:4] == u.S_POS:
                who = "0x" + d[-20:].hex()
                p = person(u, who, *self.people[who])
                out.append(None if who in self.dead else encode(["uint256"] * 3, [0, p["shares"], p["coll"]]))
            elif d[:4] == u.S_MKT:
                out.append(encode(["uint256"] * 6, [10 ** 30, 10 ** 36, 10 ** 30, 10 ** 36, 1_800_000_000, 0]))
            else:
                out.append(None if to in self.dead else {u.S_TS: 1_800_000_000, u.S_PRICE: 10 ** 36, u.S_RATE: 0}[d[:4]].to_bytes(32, "big"))
        return out


def test_morpho_unread_borrowers_stay_on_the_short_list(mo, monkeypatch):
    c = Chain(mo, {A(1): (1000, 1.03), A(2): (1000, 1.04), A(3): (1000, 1.5)})
    monkeypatch.setattr(mo, "multicall", c)
    st = {"seen": {MO: [A(1), A(2), A(3)]}, "params": c.params}
    mo.read(st, c.params, True)
    assert st["hot"] == {MO: [A(1), A(2)]}
    c.dead = {A(1)}                                                      # 全員の読み直しで、1 人だけ応答が欠けた
    _, rows = mo.read(st, c.params, True)
    assert [p["user"] for p in rows] == [A(2), A(3)] and sorted(st["hot"][MO]) == [A(1), A(2)]
    c.dead, c.people[A(1)] = set(), (1000, 0.99)                         # 次の短い読みで見つかる
    _, rows = mo.read(st, c.params, False)
    assert [p["user"] for p in rows if p["debt"] > p["limit"]] == [A(1)]
    c.dead = {ORA}                                                       # 値段が読めない間も、一覧を空にしない
    assert mo.read(st, c.params, True)[1] == [] and sorted(st["hot"][MO]) == [A(1), A(2)]
    c.dead, c.people[A(1)] = set(), (1000, 1.4)                          # 読めて健全なら、これまでどおり外す
    mo.read(st, c.params, True)
    assert st["hot"] == {MO: [A(2)]} and json.dumps(st)


def test_morpho_new_borrower_is_read_before_the_next_full_read(mo, monkeypatch):
    c, head = Chain(mo, {A(1): (1000, 1.5), A(7): (1000, 0.99), A(9): (1000, 1.5)}), 1_000_000
    t = lambda x: "0x" + mo.pad(x).hex()  # noqa: E731
    logs = [{"topics": [mo.T_BORROW, MO, t(A(7)), t(A(8))], "blockNumber": hex(head - 100)}, {"topics": [mo.T_BORROW, MO, t(A(9)), t(A(8))], "blockNumber": hex(head - 5000)}]
    monkeypatch.setattr(mo, "multicall", c)
    monkeypatch.setattr(mo, "rpc", lambda m, p, *a: [x for x in logs if int(p[0]["fromBlock"], 16) <= int(x["blockNumber"], 16) <= int(p[0]["toBlock"], 16)])
    st = {"seen": {MO: [A(1)]}, "params": c.params, "hot": {}}           # 全員の読み直しが終わった直後
    assert mo.scan(st, head, new_res()) == [] and st["seen"] == {MO: [A(1), A(7), A(9)]}
    assert st["hot"] == {MO: [A(7)]}                                     # 昔の側で見つけた人は、これまでどおり次の全員の読み直しで
    assert [p["user"] for p in mo.read(st, c.params, False)[1] if p["debt"] > p["limit"]] == [A(7)]
    mo.read(st, c.params, True)
    assert st["hot"] == {MO: [A(7)]}


def revert(u, sig="SwapShort(uint256,uint256)"):
    return u.RpcError({"code": 3, "message": "execution reverted", "data": "0x" + u.sel(sig).hex() + "00" * 64})


def mo_eval(u, monkeypatch, sim, routes=(POOL_A, POOL_B), gas_price=10 ** 6, st=None):
    """evaluate を 1 回。道 A は全部売って 9 ドル、道 B は 5 ドル（どちらも大きいほど良い）。sim(道のプール, 割合) が最後の試算。→ (res, state, 最後の試算の回数)"""
    p, res, n = person(u, A(1)), {**new_res(), "candidates": []}, []
    st = {} if st is None else st
    part = lambda s, sh: sh / p["shares"] if sh else s / p["coll"]  # noqa: E731
    gain = {POOL_A: 9_000_000, POOL_B: 5_000_000}
    if hasattr(u, "best_plan"):
        monkeypatch.setattr(u, "best_plan", lambda *a: ((9_000_000, 0, p["shares"], [], "full"), {}))
    else:
        monkeypatch.setattr(u, "routes", lambda *a: [[[x, 0, loan_of(u)]] for x in routes])
    if hasattr(u, "probe"):
        monkeypatch.setattr(u, "probe", lambda p, asks, kinds: [int(gain[r[0][0]] * part(s, sh)) or None for s, sh, r in asks])
    monkeypatch.setattr(u, "simulate", (lambda *a: 9 * 10 ** 18) if hasattr(u, "best_plan") else lambda p, s, sh, r: n.append(1) or int(sim(r[0][0], part(s, sh)) * 10 ** 6))
    monkeypatch.setattr(u, "rpc", lambda m, *a: hex({"eth_estimateGas": 800_000, "eth_gasPrice": gas_price, "eth_call": 10 ** 12}[m]))
    u.evaluate(st, res, p, 100, 1_800_000_000.0, price_of(u))
    return res, st, len(n)


def test_morpho_tries_another_plan_when_the_chosen_one_reverts(mo, monkeypatch):
    def sim(pool, part):
        if pool == POOL_A:
            raise revert(mo)
        return 5 * part
    res, _, n = mo_eval(mo, monkeypatch, sim)
    c = res["candidates"][0]
    assert c["result"] == "sim_ok" and c["route"] == [POOL_B[:10]] and res["positive"] == 1 and len(res["intents"]) == 1 and n == 2 and res["errors"] == 0

    def half(pool, part):                                                # 道が 1 つだけなら、同じ道の小さい形へ
        if part > 0.6:
            raise revert(mo)
        return 9 * part
    res, _, n = mo_eval(mo, monkeypatch, half, routes=(POOL_A,))
    assert res["candidates"][0]["part"] == 0.5 and res["positive"] == 1 and n == 2


def test_morpho_all_plans_revert_or_the_line_is_down(mo, monkeypatch):
    def sim(pool, part):
        raise revert(mo)
    res, _, n = mo_eval(mo, monkeypatch, sim)
    assert res["fail_kind"] == {"sim_revert_swap": 1} and res["errors"] == 0 and res["candidates"][0]["result"] == "sim_revert_swap" and res["positive"] == 0 and n == 3

    def down(pool, part):
        raise requests.ConnectionError("refused")
    with pytest.raises(requests.ConnectionError):                        # 通信の失敗は、次の案に逃げずに外で数える
        mo_eval(mo, monkeypatch, down)


def test_morpho_zero_gas_price_is_not_a_profit(ml, monkeypatch):
    res, st, _ = mo_eval(ml, monkeypatch, lambda pool, part: 9 * part, gas_price=0)
    assert res["fail_kind"] == {"price_unreliable": 1} and res["positive"] == 0 and "intents" not in res and not st.get("episodes")


class Clock:
    def __init__(self):
        self.t = 1_800_000_000.0

    def time(self):
        return self.t

    def sleep(self, sec):
        self.t += sec


def mo_steps(u, monkeypatch, people, gain):
    """_step を、時計・読む所・試算だけ偽物にして動かす。people(秒) → [(番地, 借金のドル, 健全度)]、gain(番地, 秒) → 利益のドル（売れなければ None）。→ (1 回進める関数, state, 試した人の記録)"""
    clock, st, tried = Clock(), {"full_t": 1_800_000_000.0, "scan_t": 9e9}, []
    t0, px = clock.t, price_of(u)
    raw = lambda who: (lambda v: None if v is None else int(v * 10 ** 6))(gain(who, clock.t - t0))  # noqa: E731
    monkeypatch.setattr(u, "time", clock)
    for name in ("eth_usd", "gas_usd", "prices", "kaia_usd"):
        if hasattr(u, name):
            monkeypatch.setattr(u, name, lambda *a: px)
    if hasattr(u, "refresh_users"):
        monkeypatch.setattr(u, "refresh_users", lambda *a: None)
    monkeypatch.setattr(u, "load_markets", lambda *a: {})
    monkeypatch.setattr(u, "read", lambda *a: (int(clock.t), [person(u, *x) for x in people(clock.t - t0)]))
    if hasattr(u, "best_plan"):                                          # flr：分け方を選ぶ形。利益は WFLR（18 桁、ここでは 1 ドル）で返る
        monkeypatch.setattr(u, "best_plan", lambda p, *a: (None if raw(p["user"]) is None else (raw(p["user"]), 0, p["shares"], [], "full"), {"sim_revert_swap": 1}))
    else:
        monkeypatch.setattr(u, "routes", lambda *a: [[[POOL_A, 0, loan_of(u)]]])
    if hasattr(u, "probe"):
        monkeypatch.setattr(u, "probe", lambda p, asks, kinds: [raw(p["user"])] * len(asks))
        monkeypatch.setattr(u, "best_size", lambda p, *a: None if raw(p["user"]) is None else (raw(p["user"]), 0, p["shares"], [[POOL_A, 0, loan_of(u)]], 1.0))

    def sim(p, *a):
        if raw(p["user"]) is None:
            raise revert(u)
        return raw(p["user"]) * (10 ** 12 if hasattr(u, "best_plan") else 1)
    monkeypatch.setattr(u, "simulate", sim)
    real = u.evaluate
    monkeypatch.setattr(u, "evaluate", lambda st, res, p, *a: tried.append(p["user"]) or real(st, res, p, *a))
    monkeypatch.setattr(u, "rpc", lambda m, *a: hex({"eth_estimateGas": 800_000, "eth_gasPrice": 10 ** 6, "eth_call": 10 ** 12, "eth_blockNumber": 1000 + int(clock.t - t0)}[m]))

    def go(at):
        clock.t = t0 + at
        res = new_res()
        u._step(st, res)
        return res
    return go, st, tried


def test_morpho_red_people_do_not_stop_the_near_watch(ml, monkeypatch):
    """赤字（0.01 ドル）の人が割れたまま居ても、寸前の人の見張りを続け、割れたその回のうちに取る。"""
    go, st, _ = mo_steps(ml, monkeypatch, lambda t: [(A(1), 1000, 0.98), (A(2), 1000, 0.99 if t >= 35 else 1.0003)], lambda who, t: 0.01 if who == A(1) else 5.0)
    r = go(0)
    assert r["candidates"][0]["result"] == "sim_ok" and r["positive"] == 0 and r["fail_kind"] == {"dust_skipped": 1} and st["stuck"] == [A(1) + MO]
    r = go(30)
    assert r["looks"] == 1 + 5 / ml.NEAR_GAP and r["positive"] == 1 and r["candidates"][0]["user"] == A(2), r
    assert st["stuck"] == [A(1) + MO] and json.dumps(st)


def test_morpho_everyone_who_cannot_be_sold_gets_a_turn(ml, monkeypatch):
    """売れない人が 9 人：いつも借金の多い 4 人ずつだけにせず、全員を順に試す。寸前の人の見張りも止めない。"""
    people = [(A(i), 1000 - i, 0.98) for i in range(1, 10)]
    go, st, tried = mo_steps(ml, monkeypatch, lambda t: people + [(A(99), 1000, 1.0003)], lambda who, t: None)
    for i in range(3):
        go(60 * i)
    assert tried[:9] == [A(i) for i in range(1, 10)]                     # 3 回で全員
    r = go(200)
    assert r["looks"] > 20 and tried[12:16] == [A(4), A(5), A(6), A(7)] and len(st["stuck"]) == 9, (r, tried)


def test_morpho_a_failed_call_is_not_a_try(ml, monkeypatch):
    go, st, _ = mo_steps(ml, monkeypatch, lambda t: [(A(1), 1000, 0.98)], lambda who, t: 5.0)
    good = ml.simulate

    def down(*a):
        raise requests.ConnectionError("refused")
    monkeypatch.setattr(ml, "simulate", down)
    r = go(0)
    assert r["fail_kind"] == {"rpc_denied": 1} and st.get("stuck", []) == []
    monkeypatch.setattr(ml, "simulate", good)
    assert go(30)["positive"] == 1


def test_morpho_routes_with_a_missing_answer_are_not_kept(mk, monkeypatch):
    """工場か残高の応答が欠けた道の一覧（空や途中まで）を 6 時間使わない。前の一覧があれば、それを使う。"""
    loan, coll, dead = loan_of(mk), A(0xC5), set()

    def mc(calls):
        """工場は、どの組・どの種類にもプールが 1 つあると答える。残高はどれも 5。dead の種類（pool・balance）の最初の 1 つだけ欠ける。"""
        kind = "balance" if bytes(calls[0][1])[:4] == mk.S_BAL else "pool"
        out = [(5 if kind == "balance" else int.from_bytes(mk.kec(bytes(to, "ascii") + bytes(d))[-20:], "big")).to_bytes(32, "big") for to, d in calls]
        return [None] * len(out) if kind in dead and "all" in dead else [None] + out[1:] if kind in dead else out
    monkeypatch.setattr(mk, "multicall", mc)
    st, now = {}, 1_800_000_000.0
    dead |= {"pool", "all"}                                              # 工場の答えが全部欠けた
    assert mk.routes(st, now, coll, loan) == [] and st["routes"] == {}
    dead.clear()
    full = mk.routes(st, now + 30, coll, loan)                           # 次の回には道が見つかる
    assert full and st["routes"][coll + loan] == {"t": now + 30, "r": full}
    for kind in ("pool", "balance"):
        dead.clear()
        dead.add(kind)
        late = now + 31 + mk.POOL_TTL
        assert mk.routes(st, late, coll, loan) == full and st["routes"][coll + loan]["t"] == now + 30       # 途中までの一覧で上書きしない
        part = mk.routes(new := {}, now, coll, loan)
        assert part and len(part) < len(full) + 1 and new["routes"] == {}                                    # 前の一覧が無ければ、読めた分だけを今回だけ


def test_polygon_red_person_is_tried_again_when_the_price_moves(monkeypatch):
    """ガス代に届かなかった人（0.02 ドル）は、小さい利益では起こさず、要る額に届いた数秒後にその回のうちに試し直す。"""
    u = load("fb_liq_morpho_polygon")
    go, st, tried = mo_steps(u, monkeypatch, lambda t: [(A(1), 1000, 0.98)], lambda who, t: 5.0 if t >= 33 else 0.02)
    r = go(0)
    assert r["positive"] == 0 and st["stuck"] == [A(1) + MO] and len(tried) == 1
    r = go(30)
    assert r["looks"] == 4 and r["woke"] == 1 and r["positive"] == 1 and len(tried) == 2 and st["stuck"] == [], r
    assert st.get("red") == {} and json.dumps(st)


def test_polygon_wake_asks_the_same_form_in_bigger_sizes(monkeypatch):
    u, asks = load("fb_liq_morpho_polygon"), []
    p, way, other = person(u, A(1)), [[POOL_A, 0, u.USDC]], [[POOL_B, 0, u.USDC]]
    monkeypatch.setattr(u, "routes", lambda *a: [way, other])
    monkeypatch.setattr(u, "probe", lambda p, a, kinds: asks.append(a) or [70_000 if sh == p["shares"] // 16 else 10_000 for _, sh, _ in a])
    st = {"red": {p["key"]: [0, p["shares"] // 64, way, 60_000]}}
    assert u.wake(st, new_res(), p, 0.0) is True                         # 前の形では足りないが、4 倍の大きさで要る額に届く
    assert len(asks) == 1 and len(asks[0]) <= u.BATCH and [x[2] for x in asks[0]].count(other) == 1
    st["red"][p["key"]][3] = 80_000
    assert u.wake(st, new_res(), p, 0.0) is False
    assert u.wake({}, new_res(), p, 0.0) is True                         # 売れなかった人は、これまでどおり利益が出れば起こす


@pytest.mark.parametrize("err,rest", [
    (requests.ConnectionError("refused"), False), (requests.Timeout("read timed out"), False), ({"code": -32005, "message": "no capacity for lane paper"}, False), ({"code": 429, "message": "rate limit"}, False),
    ({"code": -32000, "message": "block range too large"}, True), ({"code": -32001, "message": "Historical queries outside the latest 128 blocks require an API key"}, True)])
def test_polygon_back_logs_rest_an_hour_only_when_refused(monkeypatch, err, rest):
    u, clock, asked = load("fb_liq_morpho_polygon"), Clock(), []

    def rpc(m, p, *a):
        asked.append(int(p[0]["toBlock"], 16))
        if asked[-1] < 10 ** 7 - 2000 and clock.t < 1_800_000_050:
            raise err if isinstance(err, Exception) else u.RpcError(err)
        return []
    monkeypatch.setattr(u, "time", clock)
    monkeypatch.setattr(u, "rpc", rpc)
    st, res = {"fwd": 10 ** 7 - 10, "back": 10 ** 7 - 3000, "chunk": 400}, new_res()     # 幅は 1000 より狭い
    u.scan(st, 10 ** 7, res)
    assert res["fail_kind"] == {"back_logs_denied": 1} and res["errors"] == 0            # 数え方はどちらも同じ
    clock.t += 60
    u.scan(st, 10 ** 7 + 30, new_res())
    assert (st["back"] == 10 ** 7 - 3000) is rest and (st.get("back_wait", 0) > clock.t + 3000) is rest


def test_major_arb_target_borrowers_are_read_when_the_page_limit_is_full(monkeypatch):
    """対象外の市場の借り手だけで 5,000 件（5 ページ）が埋まっても、対象の市場（WBTC 担保）の借り手を見張りから外さない。"""
    u, asked = load("fb_liq_morpho_major_arb"), []
    wbtc, own, junk = next(iter(u.COLLS)), "0x" + "01" * 32, "0x" + "02" * 32
    st = {"params": {own: [u.USDC, wbtc, ORA, IRM, 86 * 10 ** 16], junk: [u.USDC, A(0xDD), ORA, IRM, 86 * 10 ** 16]}, "users": {own: [A(1)]}}
    n = [5000]                                                           # 対象外の借り手の数。対象の 2 人はその後ろ

    def api(q, v):
        asked.append(v)
        rows = [(junk, A(100 + i)) for i in range(n[0])] + [(own, A(1)), (own, A(2))]
        if "m" in v:
            assert "marketUniqueKey_in:$m" in q and "$m:[String!]" in q
            rows = [x for x in rows if x[0] in v["m"]]
        return {"marketPositions": {"items": [{"user": {"address": a}, "market": {"marketId": m}} for m, a in rows[v["s"]:v["s"] + 1000]]}}
    monkeypatch.setattr(u, "api", api)
    res = new_res()
    u.refresh_users(st, 1000.0, res)
    assert st["users"][own] == [A(1), A(2)] and res["fail_kind"] == {} and len(asked) == u.API_PAGES + 1 and asked[-1]["m"] == [own]
    n[0], asked[:] = 1500, []                                            # 上限に届かない日は、聞く回数も答えも前と同じ
    u.refresh_users(st, 2000.0, res)
    assert st["users"][own] == [A(1), A(2)] and [v["s"] for v in asked] == [0, 1000] and all("m" not in v for v in asked)


def test_major_arb_does_not_try_the_same_size_twice(monkeypatch):
    u, seen = load("fb_liq_morpho_major_arb"), []
    p, way = person(u, A(1), debt=20_000), [[POOL_A, 0, u.USDC]]
    monkeypatch.setattr(u, "routes", lambda *a: [way])

    def sim(p, seized, shares, r):
        seen.append((seized, shares))
        raise revert(u)
    monkeypatch.setattr(u, "simulate", sim)
    res = {**new_res(), "candidates": []}
    u.evaluate({}, res, p, 100, 0.0, 2000.0)
    assert res["fail_kind"] == {"sim_revert_swap": 1} and len(seen) == len(set(seen)) == 6
    assert set(seen) == {(0, p["shares"]), (p["coll"], 0)} | {(0, p["shares"] // d) for d in (2, 4, 10, 40)}
    seen.clear()
    u.evaluate({}, {**new_res(), "candidates": []}, person(u, A(1), debt=1000), 100, 0.0, 2000.0)      # 小さい借金は前のまま（全部 → 1/2・1/4・1/10・1/40）
    assert len(seen) == 6


def flr_split(u, monkeypatch, better):
    """5 本の道を同じ深さにして best_plan を動かす。better(重みの一覧) → 利益。全部返す形だけが売り切れる。→ (結果, 試した分け方の一覧)"""
    p, tried = person(u, A(1)), []
    ways = [((A(0xE0 + i), u.USDT0),) for i in range(5)]
    monkeypatch.setattr(u, "paths_of", lambda *a: [(1.0, w) for w in ways])

    def many(p, jobs):
        out = []
        for seized, shares, legs in jobs:
            got = {way[0][0]: x for x, way in legs}
            w = [got.get(way[0][0], 0) for way in ways]
            tried.append((seized, shares, w))
            out.append(better(w) if shares == p["shares"] else "sim_revert_swap")
        return out
    monkeypatch.setattr(u, "simulate_many", many)
    best, _ = u.best_plan(p, price_of(u))
    got = {way[0][0]: x for x, way in best[3]}
    return best[0], [got.get(way[0][0], 0) for way in ways], tried


def test_flr_every_pair_of_paths_can_be_the_better_move(monkeypatch):
    """5 本の道の割合を動かす 20 通りのうち、どれか 1 つだけが良くなる場合でも、その 1 つを見つける（前は 4・5 本目から減らす案を試さなかった）。"""
    u = load("fb_liq_morpho_flr")
    for a in range(5):
        for b in range(5):
            if a == b:
                continue
            want = [2000 + 1000 * ((i == b) - (i == a)) for i in range(5)]
            profit, w, tried = flr_split(u, monkeypatch, lambda w: 200 if w == want else 100 if w == [2000] * 5 else 50)
            assert (profit, w) == (200, want), (a, b, profit, w)
            assert len(tried) <= len(u.SIZE_DIVS) + 2 + 4 + 2 * u.MAX_MOVES                      # 試す数の上限は前と同じ


def test_flr_a_better_split_is_moved_once_more(monkeypatch):
    """良くなったら、その分け方からもう 1 回動かす（前と同じ）。"""
    u = load("fb_liq_morpho_flr")
    profit, w, _ = flr_split(u, monkeypatch, lambda w: 1000 + w[1] - w[0] if w[2:] == [2000] * 3 else 10)
    assert w == [0, 4000, 2000, 2000, 2000] and profit == 5000


def test_flr_replay_keeps_the_amount_in_the_loan_currency(monkeypatch):
    """過去の清算の再現は、いまの値段でドルに直すので、借入の通貨のままの額も残す。"""
    u, st, res = load("fb_liq_morpho_flr"), {}, new_res()
    p = {**person(u, A(1)), "mp": [u.FXRP, u.STXRP, ORA, IRM, 86 * 10 ** 16]}
    monkeypatch.setattr(u, "read", lambda *a: (0, [p]))
    monkeypatch.setattr(u, "best_plan", lambda *a: ((5_000_000, 0, 1, [], "full"), {}))
    u.replay(st, [(100, "0x1", A(9), A(1) + MO)], {MO: p["mp"]}, {u.USDT0: 1.0, u.WFLR: 0.004, u.FXRP: 0.8}, res)
    e = res["replay_last"][0]
    assert e["result"] == "positive" and e["profit_usd"] == 4.0 and e["profit"] == 5_000_000 and e["in"] == u.FXRP[:8]
