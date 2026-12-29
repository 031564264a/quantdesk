"""12-27 の外部レビュー（組 aave2_4）で確かめて直した所のテスト。通信はしない（RPC は手元の偽物に差し替える）。
見る単位：Aave v2 型の 8 本（avax・curve_avax・curve_poly・radiant_base・aave2v3_avax・eth・phiat_pls・tri_avax）、V4 の 3 本（avax・eth・op）と
「共通の直し」の塊を持つ残りの V4 の単位、radiant_base と同じ文を持つ Aave v3 型の 2 本（megaeth・neverland_monad）。"""
import importlib.util
import json
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest
from eth_abi import decode, encode

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
import fake_aave4_1225 as V4  # noqa: E402
import test_ask_again_1225 as T_ASK  # noqa: E402
import test_fb_liq_aave2_avax as T_AVAX  # noqa: E402
import test_fb_liq_aave2_eth as T_ETH  # noqa: E402
import test_fb_liq_aave2_tri_avax as T_TRI  # noqa: E402
import test_fb_liq_aave3_shared_1224 as T_SH  # noqa: E402
from test_fb_liq_aave3_shared_1224 import chain, env  # noqa: E402,F401  anvil の土台（下の u を使う）

E18 = 10 ** 18


def A(n):
    return "0x%040x" % n


def load(unit):
    spec = importlib.util.spec_from_file_location(unit + "_r3", ROOT / "bots" / unit / "unit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def fake_clock(monkeypatch, u, t=1_800_000_000.0):
    """単位の中の time だけを差し替える（t[0] を進めると時刻が進む）。"""
    now = [t]
    monkeypatch.setattr(u, "time", SimpleNamespace(time=lambda: now[0], sleep=lambda s: None, strftime=time.strftime, gmtime=time.gmtime))
    return now


# ---------- 利息で割れる人の依頼（early()。5 単位に同じ文） ----------

EARLY = ("fb_liq_aave2_avax", "fb_liq_aave2_tri_avax", "fb_liq_aave2_curve_avax", "fb_liq_aave2_curve_poly", "fb_liq_aave2v3_avax")


def _early(monkeypatch, unit):
    u = load(unit)
    now, due = fake_clock(monkeypatch, u), {}
    monkeypatch.setattr(u, "early_near", lambda st: list(due))
    monkeypatch.setattr(u, "early_due", lambda us, t: {x: due[x] for x in us})
    monkeypatch.setattr(u, "early_plan", lambda st, x, at, t: {"chain": u.CHAIN, "user": x, "due_at": at, "usd": 1.0, "why": "", "data": "0x"})
    st = {"reserves": {"x": 1}}

    def go():
        res = {}
        u.early(st, res)
        return {i["user"]: i["due_at"] for i in res.get("intents", [])}
    return u, now, due, go


@pytest.mark.parametrize("unit", EARLY)
def test_early_drops_a_request_whose_time_moved_away(unit, monkeypatch):
    """割れる見込みが 100 秒後から 1,000 秒後に延びた人の、前の時刻の依頼を出し続けない（前は残っていた）。"""
    u, now, due, go = _early(monkeypatch, unit)
    due[A(1)] = int(now[0]) + 100
    assert go() == {A(1): due[A(1)]}
    now[0] += u.EARLY_EVERY_SEC
    due[A(1)] = int(now[0]) + 1000                # まだ依頼に入れる時間（900 秒前）ではない
    assert go() == {}
    now[0] += 200
    assert go() == {A(1): due[A(1)]}              # 近づいたら、新しい時刻で作り直す
    now[0] += u.EARLY_EVERY_SEC
    due[A(1)] += 5                                # 10 秒までのずれは前の依頼のまま
    assert go() == {A(1): due[A(1)] - 5}


@pytest.mark.parametrize("unit", EARLY)
def test_early_never_keeps_old_times_when_many_users_move(unit, monkeypatch):
    """値段が動いて全員の時刻がずれた回：作り直しは 1 回に 2 人まで。間に合わなかった人は次の回まで出さない（前は古い時刻のまま出していた）。"""
    u, now, due, go = _early(monkeypatch, unit)
    who = [A(n) for n in range(1, 2 * u.EARLY_MAX + 1)]
    due.update({x: int(now[0]) + 300 for x in who})
    go()
    assert go() == due
    now[0] += u.EARLY_EVERY_SEC
    due.update({x: int(now[0]) + 700 for x in who})
    got = go()
    assert len(got) == u.EARLY_MAX and all(at == due[x] for x, at in got.items())
    assert go() == due


# ---------- fb_liq_aave2_avax ----------

def test_avax_unread_account_is_not_judged_by_its_old_health(monkeypatch):
    """健全度を読めなかった人は、前の健全度で試さず、機会の記録も消さない（前は古い 0.9 のまま試算して依頼まで出していた）。"""
    u, ch = T_AVAX.u, T_AVAX.FakeChain()
    monkeypatch.setattr(u, "SCAN_SEC", 0)
    monkeypatch.setattr(u, "RACE_SEC", 0)
    monkeypatch.setattr(u, "rpc", ch.rpc)
    st = T_AVAX._state_with_route(ch)
    r = u.step(st)
    assert r["positive"] == 1 and ch.user in st["episodes"]
    one = ch.one
    ch.one = lambda to, data: b"" if data[:4] == u.S_ACCOUNT and data[4:] == u.addr_word(ch.user) else one(to, data)      # この人の行だけ空で返る
    n = len(ch.sim_calls)
    r = u.step(st)
    assert r["opportunities"] == 0 and len(ch.sim_calls) == n and "intents" not in r
    assert ch.user in st["episodes"] and st["acct"][ch.user][1] == 9 * E18 // 10                    # 直ったとも割れたとも決めない
    ch.one = one
    r = u.step(st)
    assert r["opportunities"] == 1 and r["positive"] == 0          # 同じ機会の続き（数え直さない）
    ch.liquidatable = False
    r = u.step(st)
    assert r["unhealthy_accounts"] == 0 and ch.user not in st["episodes"]                            # 読めて直っていれば閉じる
    json.dumps(st)


def test_avax_skip_is_kept_while_the_account_is_unread(monkeypatch):
    """失敗で休ませている人が 1 回読めなかっただけで、休みを取り消さない。"""
    u, ch = T_AVAX.u, T_AVAX.FakeChain(sim="swapshort")
    monkeypatch.setattr(u, "SCAN_SEC", 0)
    monkeypatch.setattr(u, "RACE_SEC", 0)
    monkeypatch.setattr(u, "rpc", ch.rpc)
    st = T_AVAX._state_with_route(ch)
    u.step(st)
    until = st["skip"][ch.user]
    one = ch.one
    ch.one = lambda to, data: b"" if data[:4] == u.S_ACCOUNT and data[4:] == u.addr_word(ch.user) else one(to, data)
    u.step(st)
    assert st["skip"].get(ch.user) == until


# ---------- fb_liq_aave2_tri_avax ----------

def test_tri_failed_bulk_read_leaves_the_rest_unread(monkeypatch):
    """まとめ読みが落ちて最初の 100 人だけ読み直せた回：残りの人を前の健全度（0.9）で割れているとみなさない（前は全員を「読めた」ことにしていた）。"""
    u, calls = load("fb_liq_aave2_tri_avax"), []

    def read(st, bs):
        calls.append(len(bs))
        if len(calls) == 1:
            raise u.requests.ConnectionError("Connection aborted")
        return {b: (500.0, 1.2) for b in bs}
    monkeypatch.setattr(u, "read_accounts", read)
    who = [A(n) for n in range(1, u.MC_CHUNK + 51)]
    st = {"borrowers": {b: 1 for b in who}, "acct": {b: (500.0, 0.9) for b in who}, "heavy": False}
    assert u.unhealthy(st, {"fail_kind": {}, "errors": 0}) == []
    assert calls == [len(who), u.MC_CHUNK] and len(st["unread"]) == 50
    monkeypatch.setattr(u, "read_accounts", lambda st, bs: {b: (500.0, 0.8) for b in bs[:-1]})      # 最後の 1 人の行だけ読めない
    assert len(u.unhealthy(st, {"fail_kind": {}, "errors": 0})) == 49 and len(st["unread"]) == 1


def test_tri_unread_account_keeps_its_episode_and_skip(monkeypatch):
    """読めなかった人は試さず、機会の記録も休みも残す。読めて直っていれば閉じる。"""
    u, ch = T_TRI.u, T_TRI.FakeChain()
    monkeypatch.setattr(u, "rpc", ch.rpc)
    st = T_TRI._state_with_route(ch)
    assert u.step(st)["positive"] == 1 and ch.user in st["episodes"]
    one = ch.one
    ch.one = lambda to, data: b"" if data[:4] == u.S_ACCOUNT and data[4:] == u.addr_word(ch.user) else one(to, data)
    n = len(ch.sim_calls)
    r = u.step(st)
    assert r["opportunities"] == 0 and len(ch.sim_calls) == n and ch.user in st["episodes"]
    ch.one = one
    r = u.step(st)
    assert r["opportunities"] == 1 and r["positive"] == 0
    ch.liquidatable = False
    u.step(st)
    assert ch.user not in st["episodes"]
    json.dumps(st)


# ---------- 清算の勝ち負け（ours・judge_races。同じ文を持つ 7 単位） ----------

RACES = ("fb_liq_aave2_curve_avax", "fb_liq_aave2_curve_poly", "fb_liq_aave2v3_avax", "fb_liq_aave2_eth", "fb_liq_aave2_radiant_base",
         "fb_liq_aave3_megaeth", "fb_liq_aave3_neverland_monad")


@pytest.mark.parametrize("unit", RACES)
def test_our_own_landing_is_won_even_without_a_recorded_sim(unit, monkeypatch):
    """自分の清算のログが届く前に「直った」と読めて機会の記録が閉じていても won_race（前は送信者を調べずに lost_race）。
    送信者を読めなかった清算は unknown（前はほかの人に負けたと数えた）。ほかの人の契約と分かった相手は 2 回調べない。"""
    u, asked = load(unit), []
    who = {"0x1": u.OUR_SENDER.upper().replace("0X", "0x"), "0x2": A(0x99), "0x4": A(0x99), "0x5": None}

    def rpc(m, p, timeout=20):
        assert m == "eth_getTransactionByHash"
        asked.append(p[0])
        if p[0] not in who:
            raise u.requests.ConnectionError("down")
        return who[p[0]] and {"from": who[p[0]]}
    monkeypatch.setattr(u, "rpc", rpc)

    def lq(tx, user, by):
        return {"user": A(user), "block": 12, "tx": tx, "liquidator": A(by)}
    st, res = {"episodes": {A(7): {"block": 10, "t": 0, "net_usd": 1.0}}}, {"fail_kind": {}, "errors": 0}
    fresh = [lq("0x1", 1, 0xC1), lq("0x2", 2, 0xC2), lq("0x3", 3, 0xC3), lq("0x4", 4, 0xC2), lq("0x5", 7, 0xC5), lq("0x6", 9, 0xC6)]
    r = u.judge_races(st, fresh, {A(n) for n in (1, 2, 3, 4, 7)}, res)
    assert r == {"won_race": 1, "lost_race": 2, "unknown": 3, "sim_first": 1} and res["fail_kind"] == {"race_lost": 2}
    assert asked == ["0x1", "0x2", "0x3", "0x5"] and st["episodes"] == {} and st["races"][-1]["out"] == "unknown"
    u.judge_races(st, [lq("0x%x" % (100 + n), 1, 0x1000 + n) for n in range(300)], {A(1)}, res)      # 覚える数には上限がある
    who.update({"0x%x" % (1000 + n): A(0x99) for n in range(300)})
    u.judge_races(st, [lq("0x%x" % (1000 + n), 1, 0x2000 + n) for n in range(300)], {A(1)}, res)
    assert len(json.dumps(st)) < 60_000 and max(len(v) for v in st.values() if isinstance(v, (list, dict))) <= 200


# ---------- 貸し手（lenders_for・simulate。同じ文を持つ 3 単位） ----------

LENDERS = ("fb_liq_aave2_curve_avax", "fb_liq_aave2v3_avax", "fb_liq_aave2_tri_avax")


@pytest.mark.parametrize("unit", LENDERS)
def test_lender_balances_are_read_again(unit, monkeypatch):
    """貸し手の残高は 120 秒で読み直す（前は 6 時間同じ数字を使い、減った後も同じ貸し手を選んでいた）。読み直せなければ前の一覧のまま。"""
    u, n = load(unit), []

    def find(debt):
        n.append(debt)
        if len(n) == 2:
            raise u.requests.ConnectionError("down")
        return [[A(len(n)), 100, 5]]
    monkeypatch.setattr(u, "find_lenders", find)
    st = {}
    assert u.lenders_for(st, A(0xD), 1000) == [[A(1), 100, 5]] == u.lenders_for(st, A(0xD), 1100) and len(n) == 1
    assert u.lenders_for(st, A(0xD), 1121) == [[A(1), 100, 5]] and len(n) == 2
    assert u.lenders_for(st, A(0xD), 1122) == [[A(3), 100, 5]]
    n.append(0)
    monkeypatch.setattr(u, "find_lenders", lambda d: (_ for _ in ()).throw(u.requests.ConnectionError("down")))
    with pytest.raises(u.requests.ConnectionError):      # 1 回も読めていなければ、今までどおり通信の失敗として数える
        u.lenders_for(st, A(0xE), 1000)


@pytest.mark.parametrize("unit", LENDERS)
def test_next_lender_is_tried_when_the_cheapest_cannot_lend(unit, monkeypatch):
    """いちばん安い貸し手が貸せない時は、次に安い貸し手で比べ直す（前は残高があるだけで選んだ 1 者だけを見て、全部だめと決めていた）。
    換金で落ちた時は、貸し手を替えても同じなので試さない。"""
    u, calls, bad = load(unit), [], {A(1): "0x1e4ec46b"}
    r1, r2 = [[A(0x91), 0, A(0xD)]], [[A(0x92), 0, A(0xD)]]
    monkeypatch.setattr(u, "routes_for", lambda *a: [r1, r2])
    monkeypatch.setattr(u, "lenders_for", lambda *a: [[A(1), 100, 10 ** 12], [A(2), 500, 10 ** 12], [A(3), 3000, 10 ** 12]])
    monkeypatch.setattr(u, "dry_override", lambda: {})
    monkeypatch.setattr(u, "liq_data", lambda lender, c, d, user, amount, route, m=0: (lender, amount, route[0][0]))

    def call(to, data, **k):
        calls.append(data)
        if data[0] in bad:
            raise u.RpcError({"code": 3, "message": "execution reverted", "data": bad[data[0]]})
        return (data[1] * (3 if data[2] == A(0x92) else 2) // 100).to_bytes(32, "big")
    monkeypatch.setattr(u, "call", call)
    pair = {"coll": A(0xC), "debt": A(0xD), "amount": 10 ** 8, "debt_dec": 6}

    def go():
        calls.clear()
        rv = []
        return u.simulate({}, A(9), pair, 0, time.time() + 60, rv), rv
    best, _ = go()
    assert (best["lender"], best["route"], best["amount"], best["profit"]) == (A(2), r2, 10 ** 8, 3 * 10 ** 6)
    bad[A(2)] = "0x1e4ec46b"
    n = len(calls)
    best, rv = go()
    assert best is None and len(calls) <= n and {x[0] for x in calls} == {A(1), A(2)}      # 1 回に試す相手は 1 つ先まで
    short = "0x" + u.sel("SwapShort(uint256,uint256)").hex() + "0" * 128
    bad.update({A(1): short})
    best, rv = go()
    assert best is None and {x[0] for x in calls} == {A(1)} and {k for k, _ in rv} == {"sim_revert_swap"}
    monkeypatch.setattr(u, "call", lambda to, data, **k: calls.append(data) or call_full(data))

    def call_full(data):                                  # 全額でないと取り消される借り手（端数を残せない規則）
        if data[1] < 10 ** 8:
            raise u.RpcError({"code": 3, "message": "execution reverted", "data": "0x12345678"})
        return (5).to_bytes(32, "big")
    best, rv = go()
    assert best["profit"] == 5 and best["lender"] == A(1)      # 今までどおり、いちばん安い貸し手で全額が通る


# ---------- fb_liq_aave2_curve_poly：遅い回が置く候補（pending）と、依頼を出した印（sent） ----------

def _curve_poly(monkeypatch, slow):
    """slow[0] 秒だけ読みに時間がかかる市場。割れている人は bad に入れる。確かめ直し（call）は recheck[0] に従う。"""
    u = load("fb_liq_aave2_curve_poly")
    now, bad, recheck = fake_clock(monkeypatch, u), [], [None]

    def unhealthy(st):
        now[0] += slow[0]
        return [(x, 10 ** 9 - i, 9 * 10 ** 17) for i, x in enumerate(bad)]

    def call(*a, **k):
        if recheck[0]:
            raise recheck[0]
        return (100).to_bytes(32, "big")
    pair = {"coll": A(0xC), "debt": A(0xD), "debt_dec": 6, "amount": 10 ** 9, "debt_usd": 1000.0, "coll_usd": 1000.0}
    fakes = {"rpc": lambda *a, **k: "0x64", "load_market": lambda *a: None, "scan": lambda *a: [], "judge_races": lambda *a: {}, "unhealthy": unhealthy,
             "read_prices": lambda *a: {}, "base_and_native": lambda *a: (1.0, 1.0), "positions_of": lambda st, x: x, "pick_pair": lambda *a: dict(pair),
             "simulate": lambda *a: {"src": 0, "route": [], "amount": 10 ** 9, "profit": 100, "data": b""}, "gas_of": lambda d: (1, "x"),
             "value_usd": lambda *a: 100.0, "net_usd": lambda *a: (0.1, 99.9), "min_profit_floor": lambda *a: 1, "call": call,
             "liq_data": lambda src, c, d, user, *a: bytes.fromhex(user[2:]), "early": lambda *a: None}
    for k, v in fakes.items():
        monkeypatch.setattr(u, k, v)
    st = {"unit": 10 ** 8, "reserves": {}, "borrowers": {}}

    def go():
        now[0] += 5
        r = u.step(st)
        json.dumps(st)
        return r, sorted("0x" + i["data"][2:] for i in r.get("intents") or [])
    return u, st, now, bad, recheck, go


def test_curve_poly_the_fourth_candidate_is_not_silenced(monkeypatch):
    """遅い回に 4 人がプラス：3 人は次の回の頭で依頼が出る。枠に入らなかった 4 人目も、その次の回で出る（前は「出した」ことにして 600 秒黙っていた）。"""
    slow = [50]
    u, st, now, bad, recheck, go = _curve_poly(monkeypatch, slow)
    bad[:] = [A(n) for n in range(1, 5)]
    r, who = go()
    assert r["positive"] == 4 and who == [] and len(st["pending"]) == u.PENDING_MAX == 3
    slow[0] = 0
    assert go()[1] == [A(1), A(2), A(3)]
    r, who = go()
    assert who == [A(4)] and r["positive"] == 0
    for _ in range(5):
        assert go()[1] == []                             # 出した人は 600 秒は出し直さない
    now[0] += u.INTENT_REPEAT_SEC
    assert go()[1] == [A(1)]


@pytest.mark.parametrize("broken", ["prices", "gas", "recheck", "slow"])
def test_curve_poly_candidate_survives_a_failed_recheck_read(broken, monkeypatch):
    """確かめ直しの前の値段・ガス・試算の通信が落ちても、置いた候補を消さない（前は消えて、しかも 600 秒黙っていた）。"""
    slow = [50]
    u, st, now, bad, recheck, go = _curve_poly(monkeypatch, slow)
    bad[:] = [A(1)]
    assert go()[1] == [] and [p["user"] for p in st["pending"]] == [A(1)]
    down, keep = u.requests.ConnectionError("down"), {k: getattr(u, k) for k in ("read_prices", "rpc", "min_profit_floor")}

    def fail(*a, **k):
        raise down
    if broken == "prices":
        monkeypatch.setattr(u, "read_prices", fail)
    if broken == "gas":
        monkeypatch.setattr(u, "rpc", lambda m, *a, **k: fail() if m == "eth_gasPrice" else "0x64")
    if broken == "recheck":
        recheck[0] = down
    if broken == "slow":                                 # 確かめ直しに時間がかかりすぎた
        monkeypatch.setattr(u, "read_prices", lambda st: now.__setitem__(0, now[0] + 50) or {})
    r, who = go()
    assert who == [] and [p["user"] for p in st["pending"]] == [A(1)]
    slow[0], recheck[0] = 0, None
    for k, v in keep.items():
        monkeypatch.setattr(u, k, v)
    assert go()[1] == [A(1)] and "pending" not in st
    assert go()[1] == []


def test_curve_poly_a_dead_candidate_is_dropped_and_nothing_is_sent_twice(monkeypatch):
    slow = [50]
    u, st, now, bad, recheck, go = _curve_poly(monkeypatch, slow)
    bad[:] = [A(1), A(2)]
    go()
    slow[0], recheck[0] = 0, u.RpcError({"code": 3, "message": "execution reverted"})      # もう清算できない（ほかの人が取った）
    bad.clear()
    assert go()[1] == [] and "pending" not in st
    slow[0], recheck[0] = 50, None
    bad[:] = [A(3)]
    go()
    slow[0], recheck[0] = 0, u.requests.ConnectionError("down")      # 確かめ直しだけ落ちて、同じ回のふつうの道で依頼が出た
    assert go()[1] == [A(3)]
    recheck[0] = None
    assert go()[1] == [] and "pending" not in st        # 置いた候補からもう 1 本は出さない
    slow[0] = 50
    bad[:] = [A(5)]
    go()
    recheck[0] = u.requests.ConnectionError("down")
    go()
    assert [p["user"] for p in st["pending"]] == [A(5)]      # 遅い回が続いても、同じ人は 1 つだけ


def test_curve_poly_old_candidates_expire(monkeypatch):
    slow = [50]
    u, st, now, bad, recheck, go = _curve_poly(monkeypatch, slow)
    bad[:] = [A(1)]
    go()
    bad.clear()
    slow[0] = 0
    now[0] += u.PENDING_MAX_SEC + 1
    assert go()[1] == [] and "pending" not in st


def _acct(debt, hf):
    return b"".join(int(x).to_bytes(32, "big") for x in (2 * debt, debt, 0, 8000, 7500, hf))


def test_curve_poly_unread_account_is_not_judged_by_its_old_health(monkeypatch):
    """読めなかった人を前の健全度で「割れている」とみなさない（前は試算して、だめなら 30 分休ませていた）。機会の記録と休みは残す。"""
    u = load("fb_liq_aave2_curve_poly")
    now = fake_clock(monkeypatch, u)
    who, bad = [A(1), A(2), A(3)], [A(1)]
    monkeypatch.setattr(u, "read_accts", lambda bs: [(b not in bad, b"" if b in bad else _acct(10 ** 11, 8 * E18 // 10 if b == A(2) else 2 * E18)) for b in bs])
    st = {"borrowers": {b: 1 for b in who}, "hf": {A(1): [10 ** 11, 9 * E18 // 10], A(2): [10 ** 11, 2 * E18], A(3): [10 ** 11, 9 * E18 // 10]},
          "fit": {b: 1 for b in who}, "unit": 10 ** 8, "base_usd": 1.0}
    assert u.unhealthy(st) == [(A(2), 10 ** 11, 8 * E18 // 10)] and st["unread"] == [A(1)] and st["hf"][A(1)][1] == 9 * E18 // 10
    bad.clear()
    u.unhealthy(st)
    assert st["unread"] == []
    fakes = {"rpc": lambda *a, **k: "0x64", "load_market": lambda *a: None, "scan": lambda *a: [], "judge_races": lambda *a: {},
             "unhealthy": lambda s: s.update(unread=[A(1)]) or [], "read_prices": lambda *a: {}, "base_and_native": lambda *a: (1.0, 1.0), "early": lambda *a: None}
    for k, v in fakes.items():
        monkeypatch.setattr(u, k, v)
    st.update(reserves={}, episodes={A(1): {"block": 1, "t": 0, "net_usd": 1.0}, A(3): {"block": 1, "t": 0, "net_usd": 1.0}}, skip={A(1): now[0] + 99, A(3): now[0] + 99})
    u.step(st)
    assert set(st["episodes"]) == set(st["skip"]) == {A(1)}


# ---------- fb_liq_aave2_eth ----------

def _eth(monkeypatch):
    u, ch = T_ETH.u, T_ETH.FakeChain()
    monkeypatch.setattr(u, "rpc", ch.rpc)
    st = T_ETH._state_with_route(ch)
    r = u.step(st)
    assert r["positive"] == 1 and ch.user in st["episodes"]
    return u, ch, st


@pytest.mark.parametrize("mine", [False, True])
def test_eth_late_log_is_matched_with_the_closed_episode(mine, monkeypatch):
    """清算の次の回は、もう健全と読めるのにログはまだ届いていない。前はそこで黒字の記録を捨て、後から来た清算を「試算していなかった」と数えた。"""
    u, ch, st = _eth(monkeypatch)
    ch.sender = u.OUR_SENDER if mine else ch.sender
    ch.head += 5
    ch.liquidatable = False
    ch.logs_extra = [T_ETH._liq_log(ch.head - 1, ch.user, u.EARNER)]
    r = u.step(st)
    assert r["third_party_liqs"] == 0 and r["open_episodes"] == 0      # 見かけの機会は閉じる（また割れたら新しく数える）
    ch.head += 300
    r = u.step(st)
    assert r["race"] == {"won_race": int(mine), "lost_race": int(not mine), "unknown": 0, "sim_first": 1}, r["race"]
    assert r["race_examples"][-1]["our_net_usd"] > 0 and not st["ended"]
    json.dumps(st)


def test_eth_closed_episodes_do_not_pile_up(monkeypatch):
    """閉じた記録は、その時のブロックまでログを読み終わったら捨てる（清算でなく返済で直った人）。閉じる前のブロックの清算だけを結び付ける。"""
    u, ch, st = _eth(monkeypatch)
    ch.liquidatable = False
    ch.head += 5
    u.step(st)
    assert list(st["ended"]) == [ch.user]
    ch.head += u.LOG_LAG + 1
    u.step(st)
    assert not st["ended"]
    ch.liquidatable = True                      # また割れた＝新しい機会。閉じた方の記録では数えない
    ch.head += 100
    assert u.step(st)["positive"] == 1
    ch.logs_extra = [T_ETH._liq_log(ch.head - 50, ch.user, u.EARNER)]      # こちらが見つける前のブロックの清算
    st["fwd"] = ch.head - 60
    ch.head += 60
    assert u.step(st)["race"]["sim_first"] == 0 and ch.user in st["episodes"]


def test_eth_unread_account_is_not_judged_by_its_old_health(monkeypatch):
    u, ch, st = _eth(monkeypatch)
    one = ch.one
    ch.one = lambda to, data: b"" if data[:4] == u.S_ACCOUNT and data[4:] == u.addr_word(ch.user) else one(to, data)
    n = len(ch.sim_calls)
    r = u.step(st)
    assert r["opportunities"] == 0 and len(ch.sim_calls) == n and "intents" not in r and ch.user in st["episodes"]
    ch.one = one
    r = u.step(st)
    assert r["opportunities"] == 1 and r["positive"] == 0
    ch.liquidatable = False
    u.step(st)
    assert ch.user not in st["episodes"]


# ---------- 依頼の回数の上限に届いた人（aave2v3_avax と、共有の契約の 3 単位） ----------

ASKERS = ("fb_liq_aave2v3_avax", "fb_liq_aave2_radiant_base", "fb_liq_aave3_megaeth", "fb_liq_aave3_neverland_monad")


def _asker(unit, monkeypatch):
    m, clock, broken = T_ASK.load(unit, monkeypatch)
    if hasattr(m, "executor"):
        monkeypatch.setattr(m, "executor", lambda: A(9))
        monkeypatch.setattr(m, "run_data", lambda *a, **k: next(x for x in a if x in T_ASK.WHO).encode())
    st = {"borrowers": {}, "reserves": {}, "unit": 10 ** 8, "markets": {}, "episodes": {}, "asked": {}}
    return m, clock, broken, st, lambda: [bytes.fromhex(i["data"][2:]).decode() for i in m.step(st).get("intents") or []]


@pytest.mark.parametrize("unit", ASKERS)
def test_borrowers_past_the_ask_limit_do_not_block_the_rest(unit, monkeypatch):
    """10 回頼み終わった人が割れ続けていても、まだ頼める人が先（前は「前に頼んでから長い順」だけで、もう頼めない人が枠と時間を使い続けた）。"""
    m, clock, broken, st, go = _asker(unit, monkeypatch)
    who = broken[:]
    monkeypatch.setattr(m, "MAX_CANDIDATES", 3)
    for i, x in enumerate(who[:3]):
        st["episodes"][x] = {"block": 1, "t": 0, "net_usd": 1.0}
        st["asked"][x] = [int(clock[0]) - 500 - i, m.ASK_MAX]
    st["episodes"][who[3]] = {"block": 1, "t": 0, "net_usd": 1.0}
    st["asked"][who[3]] = [int(clock[0]) - 100, 1]
    assert go() == [who[3]]


@pytest.mark.parametrize("unit", ASKERS)
def test_ask_count_restarts_when_the_opportunity_ended(unit, monkeypatch):
    """機会が終わった人の回数は、その回に消す（前は次に誰かの依頼を出す時まで残り、また割れても後ろに回された）。"""
    m, clock, broken, st, go = _asker(unit, monkeypatch)
    who = broken[:]
    st["asked"] = {who[3]: [int(clock[0]), m.ASK_MAX], A(0x77): [int(clock[0]), 3]}      # 前の機会は終わっている（episodes に無い）
    broken[:] = []
    go()
    assert st["asked"] == {}


# ---------- fb_liq_aave2_phiat_pls ----------

def test_phiat_a_liquidation_long_after_the_forecast_is_not_a_hit(monkeypatch):
    """見込み（最大 12 ブロック先）を過ぎてからの清算は「先に見えていた」に数えない。見込みどおり割れて、割れたまま取られた人は数える。"""
    u = load("fb_liq_aave2_phiat_pls")
    lq = lambda n, b: {"block": b, "tx": "0x", "liquidator": A(99), "user": A(n)}  # noqa: E731
    st = {"forecast": {A(n): {"first": 100, "ahead": 12, "debt_usd": 9.0, "last": 101} for n in (1, 2, 3, 4)}}
    res = {"fail_kind": {}, "errors": 0}
    u.judge_races(st, [lq(1, 113), lq(2, 131), lq(3, 100), lq(5, 113)], set(), res)
    assert st["forecast_cum"] == {"seen_before": 1, "not_seen": 2, "late": 1, "blocks_ahead": [13]}
    bad = [(A(4), 9.0, 0.99)]                   # 見込みどおり割れた人は、割れている間は続きとみなす
    monkeypatch.setattr(u, "watch", lambda *a: list(bad))
    monkeypatch.setattr(u, "positions_of", lambda *a: ({}, {}))
    out = {"fail_kind": {}, "errors": 0, "opportunities": 0, "revert_detail": {}, "candidates": []}
    for head in (110, 120, 130):
        u.look(st, out, head, {}, 1.0, 1, time.time())
    assert st["forecast"][A(4)]["last"] == 130
    bad.clear()
    u.look(st, out, 135, {}, 1.0, 1, time.time())
    bad.append((A(4), 9.0, 0.99))
    u.look(st, out, 143, {}, 1.0, 1, time.time())      # 13 ブロック空いた：別の話
    assert st["forecast"][A(4)]["last"] == 130
    u.judge_races(st, [lq(4, 142)], set(), res)
    assert st["forecast_cum"]["seen_before"] == 2 and st["forecast_cum"]["late"] == 1


def test_phiat_an_empty_lender_search_is_not_kept_forever(monkeypatch):
    """貸す池が見つからなかった答え・一部が読めなかった答えを、ずっと覚えない（前はその通貨の借金が二度と試されなかった）。"""
    u, n = load("fb_liq_aave2_phiat_pls"), []
    now, debt, found = fake_clock(monkeypatch, u), u.USDC, {}

    def multicall(calls, block="latest"):
        if calls and calls[0][0] in u.FACTORIES:
            n.append(len(calls))
            return [found.get(i, (True, b"\0" * 32)) for i in range(len(calls))]
        return [(True, (10 ** 9 + int(d[-20:].hex(), 16)).to_bytes(32, "big")) for _, d in calls]      # 番地の大きい池ほど深い
    monkeypatch.setattr(u, "multicall", multicall)
    st = {"lenders": {debt: []}}                 # 前の版が残した「池が無い」
    assert u.pick_lender(st, debt, 10, set()) is None and len(n) == 1
    assert u.pick_lender(st, debt, 5, set()) is None and len(n) == 1       # 同じ回の別の大きさで読み直さない
    now[0] += 601
    found[0] = (True, int(0x71).to_bytes(32, "big"))
    found[1] = (False, b"")                      # 1 つ読めなかった：見つかった分は使うが、覚えない
    assert u.pick_lender(st, debt, 10, set())[0] == A(0x71) and len(n) == 2 and not st["lenders"][debt]
    found[1] = (True, int(0x72).to_bytes(32, "big"))
    assert u.pick_lender(st, debt, 10, set())[0] == A(0x72) and len(n) == 3
    assert u.pick_lender(st, debt, 10, set())[0] == A(0x72) and len(n) == 3      # そろった答えは覚える
    now[0] += 10 ** 6
    assert u.pick_lender(st, debt, 10, set())[0] == A(0x72) and len(n) == 3
    json.dumps(st)


def test_phiat_a_new_forecast_after_a_gap_starts_over(monkeypatch):
    """見込みが途切れてから出直した人の「何ブロック前に見えたか」は、出直した所から数える。"""
    u = load("fb_liq_aave2_phiat_pls")

    def rpc(m, p, timeout=20):
        if m == "eth_getBlockByNumber":
            return {"timestamp": hex(1000)}
        row = (_acct(10 ** 18 * 100, 99 * 10 ** 16), int(p[3]["time"], 16).to_bytes(32, "big"))
        return "0x" + T_ETH.encode(["(bool,bytes)[]"], [[(True, x) for x in row]]).hex()
    monkeypatch.setattr(u, "rpc", rpc)
    st = {"near": [[A(1), 1.001]]}
    for head in (100, 110, 135):
        u.forecast(st, {}, head, 1.0)
    assert (st["forecast"][A(1)]["first"], st["forecast"][A(1)]["last"]) == (135, 135)
    u.judge_races(st, [{"block": 140, "tx": "0x", "liquidator": A(99), "user": A(1)}], set(), {"fail_kind": {}, "errors": 0})
    assert st["forecast_cum"]["blocks_ahead"] == [5]


# ---------- Aave V4 の「共通の直し」の塊（9 単位に同じ文） ----------

BLOCK = tuple("fb_liq_aave4_" + x for x in ("arc", "avax", "eth", "ethena_eth", "op", "savax_avax", "split_avax", "weeth_eth", "xaut_eth"))


def _word(x):
    return (True, int(x).to_bytes(32, "big")) if x else (False, b"")


def test_v4_the_block_is_the_same_in_nine_units():
    text = {(ROOT / "bots" / n / "unit.py").read_text(encoding="utf-8").replace("\r\n", "\n").split("# ===== 共通の直し 2026-12-25 ここ")[1] for n in BLOCK}
    assert len(text) == 1


@pytest.mark.parametrize("unit", BLOCK)
def test_v4_a_missing_price_does_not_become_the_reference(unit):
    """値段が欠けた回の 0 を、値動きの基準にしない（前は 0 が基準に入り、戻った後に何 % 動いても全員の読み直しが始まらなかった）。"""
    u, st = load(unit), {"reserves": {"0": {}, "1": {}}, "heavy_t": 7}

    def see(a, b, now):
        u.READ.clear()
        u.note_prices(st, [_word(a), _word(b)], now)
        assert u.READ["px"] == {"0": a, "1": b}          # 試算に使う値は、欠けたら 0 のまま
        return st.get("px_move_t")
    assert see(0, 100, 10) is None                       # 最初の回に 0 番が読めない
    assert see(1000, 100, 20) is None                    # 戻った：ここを基準にする
    assert see(995, 100, 25) is None
    assert see(980, 100, 30) == 30 and st["heavy_t"] == 0
    assert see(0, 100, 40) == 30                         # 欠けただけでは動いたことにしない
    assert see(0, 110, 50) == 50                         # 1 番が動いた回に 0 番が欠けていても、0 番の基準は残す
    assert see(975, 110, 60) == 50
    assert see(900, 110, 70) == 70


@pytest.mark.parametrize("unit", BLOCK)
def test_v4_coverage_is_not_judged_with_a_missing_price(unit, monkeypatch):
    """借金のある資産の値段が欠けた回は、網羅率を決めない（前は分母が小さくなって 100% と出て、さかのぼりの下限を 1 時間下げなかった）。"""
    u, asked, owed = load(unit), [], [500 * 10 ** 6, 4500 * 10 ** 6]
    monkeypatch.setattr(u, "BACK_LIMIT", 100)
    monkeypatch.setattr(u, "BACK_MAX", 1000)
    monkeypatch.setattr(u, "multicall", lambda calls, block: asked.append(1) or [(True, x.to_bytes(32, "big")) for x in owed])
    st = {"reserves": {"0": {"dec": 6}, "1": {"dec": 6}}, "acct": {A(1): [500.0, 1.5, 0]}, "borrowers": {A(1): 0}, "back": 5000, "back_floor": 5000}

    def look(now, *px):
        u.READ.clear()
        u.READ["px"] = {"0": px[0], "1": px[1]}
        u.check_coverage(st, {"fail_kind": {}, "errors": 0}, now)
        return st["coverage"].get("known"), st["back_floor"]
    assert look(10_000, 10 ** 8, 0) == (None, 5000)
    assert look(10_060, 10 ** 8, 10 ** 8) == (None, 5000) and len(asked) == 1      # 聞き直しは 5 分後
    assert look(10_301, 0, 0) == (None, 5000) and len(asked) == 2
    assert look(10_602, 10 ** 8, 10 ** 8) == (0.1, 4000)
    before = dict(st["coverage"])
    st["back"] = 5000                                     # まださかのぼっている途中（毎回は聞かない）
    assert look(10_602 + 3600, 10 ** 8, 0) == (0.1, 4000) and st["coverage"]["debt_onchain_usd"] == before["debt_onchain_usd"]      # 前の数字は残す
    owed[:] = [0, 0]
    assert look(10_602 + 3901, 0, 0)[0] == 1.0             # 本当に借金の無い入口


@pytest.mark.parametrize("unit", BLOCK)
def test_v4_first_sim_needs_the_sim_before_the_liquidation(unit):
    """見つけた 100・他人の清算 120・初めて黒字 140 を「先に試算が通っていた」に数えない（ログは遅れて届く）。"""
    u, w = load(unit), {"b": 100, "t": 0, "s": ["sim_positive"]}
    st = {"watch": {A(1): {**w, "s": ["sim_positive"], "sim_b": 140}, A(2): {**w, "s": ["sim_positive"], "sim_b": 110}, A(3): {**w, "s": ["sim_positive"]}}}
    lq = [{"block": 120, "tx": "0x1", "liquidator": A(0x99), "user": A(n)} for n in (1, 2, 3)]
    u.judge_races(st, lq, {A(1), A(2), A(3)}, {"fail_kind": {}, "errors": 0})
    assert (st["stages"]["first_seen"], st["stages"]["first_sim"]) == (3, 2)          # 3 人目は前の版の控え（黒字のブロックが無い）
    assert st["watch"][A(1)]["s"] == ["sim_positive"] and st["watch"][A(2)]["s"] == [] and st["watch"][A(1)]["b"] == 120      # 清算の後に通った試算は、次の機会の分


@pytest.mark.parametrize("unit", V4.UNITS)
def test_v4_the_step_records_the_block_of_the_first_plus(unit):
    u = V4.load(unit)
    c = V4.Chain(u, {A(1): {"debt": 9000, "hf": 0.99, "sim": "swap"}})
    st = c.state()
    u.step(st)
    assert "sim_b" not in st["watch"][A(1)]
    c.users[A(1)].pop("sim")
    c.clock.now += 3600
    r = u.step(st)
    assert r["positive"] == 1 and st["watch"][A(1)]["sim_b"] == r["head"] > st["watch"][A(1)]["b"]
    json.dumps(st)


# ---------- Aave V4 の Ethereum・Optimism・Avalanche（塊の外） ----------

class Blind(V4.Chain):
    """担保（番号 0）の値段だけ、または持ち高だけが読めない回を作る。"""
    no_price = no_position = False

    def one(self, to, data, block):
        if data[:4] == self.u.S_PRICE and self.no_price and decode(["uint256"], data[4:])[0] == 0:
            return encode(["uint256"], [0])
        if data[:4] == self.u.S_STATUS and self.no_position:
            raise self.u.RpcError({"code": -32000, "message": "out of gas"})
        return super().one(to, data, block)


@pytest.mark.parametrize("what", ["no_price", "no_position"])
@pytest.mark.parametrize("unit", ["fb_liq_aave4_eth", "fb_liq_aave4_op", "fb_liq_aave4_avax"])
def test_v4_a_missing_reading_is_asked_again_in_the_next_step(unit, what):
    """値段・持ち高が欠けた回を「売れる担保が無い」と決めない（前は 600 秒休んだ）。"""
    u = V4.load(unit)
    c = Blind(u, {A(1): {"debt": 5000, "hf": 0.99}})
    if unit != "fb_liq_aave4_avax":                       # 担保を WETH でないものにする（WETH の値段が欠けた回は、ガス代が分からないので前から保留）
        c.coll = u.WEETH.lower()
        c.tokens = (c.coll, c.debt, c.weth)
    st = c.state()
    setattr(c, what, True)
    kinds = c.run(st, 1)[0]["fail_kind"]
    assert "not_sellable" not in kinds and kinds.get("price_unreliable" if what == "no_price" else "rpc_denied"), kinds
    setattr(c, what, False)
    c.clock.now += 30
    assert c.run(st, 1)[0]["sim_positive_step"] == 1


@pytest.mark.parametrize("unit", ["fb_liq_aave4_eth", "fb_liq_aave4_op", "fb_liq_aave4_avax"])
def test_v4_really_unsellable_borrowers_still_rest(unit, monkeypatch):
    u = V4.load(unit)
    c = V4.Chain(u, {A(1): {"debt": 5000, "hf": 0.99}})
    one = c.one
    monkeypatch.setattr(c, "one", lambda to, data, block: encode(["uint256", "uint256"], [0, 1]) if data[:4] == u.S_STATUS else one(to, data, block))
    st = c.state()
    assert c.run(st, 1)[0]["fail_kind"].get("not_sellable") == 1 and st["skip"][A(1)]["until"] - c.clock.now > 500


def test_v4_avax_small_pair_beside_an_unpriced_position_is_not_dust(monkeypatch):
    u, big, small, debt = load("fb_liq_aave4_avax"), A(0xC1), A(0xC2), A(0xD1)
    pos = [{"id": 0, "asset": big, "dec": 18, "coll": 9 * 10 ** 20, "debt": 0}, {"id": 1, "asset": small, "dec": 18, "coll": 10 ** 17, "debt": 0},
           {"id": 2, "asset": debt, "dec": 18, "coll": 0, "debt": 7 * 10 ** 20}]
    monkeypatch.setattr(u, "positions_of", lambda *a: pos)
    ask = lambda px: u.evaluate({"prices": px}, A(1), 700.0, 0.99, 0, time.time() + 60, [], "0x1", 10 ** 9, 30.0)  # noqa: E731
    assert ask({big: 0, small: 10 ** 8, debt: 10 ** 8}) == ("price_unreliable", None)
    assert ask({big: 10 ** 8, small: 10 ** 8, debt: 0}) == ("price_unreliable", None)
    pos.pop(0)
    assert ask({big: 0, small: 10 ** 8, debt: 10 ** 8}) == ("dust_skipped", None)      # 値段の無い資産を持っていない人の塵は、塵のまま


SIZED = ["fb_liq_aave4_eth", "fb_liq_aave4_op"]


def _sized(unit, monkeypatch, fails):
    """（WETH 担保 9,000 ドル・USDC 借入 9,000）の 1 組を試す。fails(額のドル) → 取り消しの名前か空。→ (いちばん良い額のドル, 試した額)"""
    u, asked = load(unit), []

    def call(to, data, frm=None, override=None, block="latest", gas=None):
        x = decode(["uint8", "uint256", "uint256", "address", "uint256", u.HOP, "uint256"], data[4:])[4] / 1e6
        asked.append(x)
        why = fails(x)
        if why:
            raise u.RpcError({"code": 3, "message": "execution reverted", "data": "0x" + u.sel(why).hex() + "00" * 64} if "(" in why else {"code": -32000, "message": why})
        return encode(["uint256"], [int(min(x, 9000) * 1e6) // 20])
    monkeypatch.setattr(u, "call", call)
    monkeypatch.setattr(u, "routes_for", lambda c, d: [[[A(0xF1), 0, d, 0]]])
    st = {"reserves": {"0": {"t": u.USDC, "dec": 6}, "1": {"t": u.WETH, "dec": 18}}, "cash": {u.USDC: 10 ** 30}}
    got = u.simulate(st, A(1), (1, 0, 9000 * 10 ** 6, 9000.0, 9000.0), time.time() + 60, [], "0x1")
    return max((g["amount"] / 1e6 for g in got), default=0), asked


@pytest.mark.parametrize("why", ["MustNotLeaveDust()", "no capacity for lane paper"])
@pytest.mark.parametrize("unit", SIZED)
def test_v4_the_full_amount_is_tried_after_a_middle_amount_was_refused(unit, why, monkeypatch):
    """300 ドルは通り、途中の額だけ断られ（残りが塵になる・1 回だけ読めない）、全額なら通る人を、小さい額で終わらせない。"""
    best, asked = _sized(unit, monkeypatch, lambda x: why if 500 < x < 8900 else "")
    assert best >= 9000 and len(asked) == len(set(asked)) <= 4
    # いちばん小さい額より先が全部断られるなら、今までどおり通った額との間を詰める
    best, asked = _sized(unit, monkeypatch, lambda x: why if x > 500 else "")
    assert 300 <= best <= 500


@pytest.mark.parametrize("why", ["SwapShort(uint256,uint256)", "NotEnoughProfit(uint256,uint256)"])
@pytest.mark.parametrize("unit", SIZED)
def test_v4_a_shallow_pool_is_not_asked_for_the_full_amount(unit, why, monkeypatch):
    """売り場が浅くて止まったときは、全額はもっと通らない（呼び出しを増やさない）。"""
    best, asked = _sized(unit, monkeypatch, lambda x: why if x > 1000 else "")
    assert 900 <= best <= 1000 and max(asked) < 8900


def test_v4_op_usdt0_collateral_can_repay_weth():
    """USDT0 → WETH は、登録してある売り場（USDT0/USDT・USDT0/USDC と、USDT/WETH・USDC/WETH）をつないだ道で試す。"""
    u = load("fb_liq_aave4_op")
    routes = u.routes_for(u.USDT0, u.WETH)
    known = {h[0] for rs in list(u.STABLE.values()) + list(u.STABLE_TO_WETH.values()) for r in rs for h in r}
    assert len(routes) == 4 and all(r[-1][2] == u.WETH and len(r) == 2 and {h[0] for h in r} <= known for r in routes)
    assert [r[0][2] for r in routes] == [u.USDT, u.USDT, u.USDC, u.USDC] and len({json.dumps(r) for r in routes}) == 4
    for r in routes:                                      # 1 段目が渡す通貨から始まる 2 段目だけ
        assert [r[1]] in u.STABLE_TO_WETH[r[0][2]] and [r[0]] in u.STABLE[(u.USDT0, r[0][2])]
    for c in u.SELLABLE:                                  # 売れると書いた担保 × 返せる借金に、道の無い組が残っていない
        for d in u.DEBTS:
            assert u.routes_for(c, d), (c, d)


SLOPE = 1.62e-5 / 86400                                   # 0xd185e7fa… の健全度の下がり方（1 秒あたり）


class Timed(V4.Chain):
    """担保も借金も WETH の人（オーナーが許可した 1 人）。cross 秒後に利息だけで割れる。1 ブロック 1 秒の時計は V4.Chain と同じ。"""

    def __init__(self, u, cross):
        self.eth = 2000.0
        super().__init__(u, {u.TIMED_USER: {"debt": 40000.0, "hf": lambda s: 1 + SLOPE * (cross - s)}})

    def price_of(self, i):
        return int(self.eth * 10 ** 8) if self.tokens[i] == self.weth else 10 ** 8

    def one(self, to, data, block):
        u, s = self.u, data[:4]
        if s in (u.S_STATUS, u.S_SUPPLY, u.S_DEBT):
            i, who = decode(["uint256", "address"], data[4:])
            on, q = self.tokens[i] == self.weth and who in self.users, 20 * 10 ** 18
            return encode(["uint256"] * 2, [int(on)] * 2) if s == u.S_STATUS else encode(["uint256"], [(q * 5 // 4 if s == u.S_SUPPLY else q) if on else 0])
        return super().one(to, data, block)

    def rpc(self, method, params, timeout=20):
        if method == "eth_call" and len(params) == 4:     # 時刻を進めた試算
            self.clock.now += self.rpc_sec
            return "0x" + encode(["uint256"], [self.sim(bytes.fromhex(params[0]["data"][2:]), self.base + int(params[3]["time"], 16) - int(self.t0))]).hex()
        return super().rpc(method, params, timeout)


def _timed(cross=3000):
    u = V4.load("fb_liq_aave4_eth")
    u.RUNNER_CTX = {"heads": {"ethereum": 1}}             # 本番に置いた単位は、runner が 1 ブロック（12 秒）ごとに動かす
    c = Timed(u, cross)
    return u, c, c.state()


def _asks(rows, since, until):
    return [[i["opens_at"] for i in r.get("intents", []) if i.get("opens_at")] for r in rows if since <= r["at"] <= until]


def test_v4_eth_timed_request_is_in_every_step_before_the_crossing():
    """依頼のファイルは回ごとに書き直される。前は見込みが 20 秒おきの重い読み取りの回にしか通らず、1 回おきに空で上書きされていた。"""
    u, c, st = _timed()
    rows = c.run(st, 3000, every=12)
    asks = _asks(rows, 3000 - u.PRE_SEC + 12, 2990)
    assert len(asks) >= 7 and all(len(a) == 1 and abs(a[0] - c.t0 - 3000) <= 3 for a in asks), asks
    assert not any(_asks(rows, 0, 3000 - u.PRE_SEC - 15))  # 早くは出さない
    assert all(r["positive"] == 0 and "timed_error" not in r for r in rows)
    light = sum(1 for r in rows if r["at"] < 2800 and not r.get("heavy"))
    assert light > 100                                    # ふだんは、重い読み取りは今までどおり 1 回おき


def test_v4_eth_a_price_move_does_not_restart_the_forecast():
    """借金はドルで届く。割れる 300 秒前に ETH が 1.5% 動いても（枚数は同じ）、測り直さない（前は 600 秒間、時刻が出なかった）。"""
    u, c, st = _timed()
    c.run(st, 2700, every=12)
    c.eth *= 1.015
    c.users[u.TIMED_USER]["debt"] *= 1.015
    rows = c.run(st, 300, every=12)
    asks = _asks(rows, 3000 - u.PRE_SEC + 12, 2990)
    assert len(asks) >= 6 and all(len(a) == 1 for a in asks), asks
    # 枚数が 1% より大きく動いた（返した・借りた）なら、今までどおり測り直す
    u, c, st = _timed(6000)
    c.run(st, 1200, every=12)
    c.users[u.TIMED_USER]["debt"] *= 0.98
    r = c.run(st, 60, every=12)[-1]
    assert r["timed"] == [] and st["drift"][u.TIMED_USER]["debt"] == pytest.approx(39200, abs=1)


def test_v4_eth_forecast_stands_still_while_the_account_cannot_be_read():
    """読めない間に見込みが後ろへずれない（前は、前の健全度を今の観測として使っていた）。"""
    u, c, st = _timed()
    c.run(st, 2800, every=12)
    c.fail_reads = lambda what: what == "accounts"
    rows = c.run(st, 180, every=12)
    asks = _asks(rows, 2915, 2990)
    assert len(asks) >= 5 and all(len(a) == 1 and abs(a[0] - c.t0 - 3000) <= 3 for a in asks), asks


# ---------- 共有の実行契約の 3 単位（MAX_BORROWERS より下は同じ文） ----------

TRIO = ["fb_liq_aave2_radiant_base", "fb_liq_aave3_megaeth", "fb_liq_aave3_neverland_monad"]
FULL = 1600 * 10 ** 6                                     # 借金の全部


def _trio(unit, monkeypatch, answer, cash=(10 ** 30,), routes=1, exits=0):
    """simulate を 1 回流す。cash：Morpho の残高の読み（None は読めない回）。answer(貸し手, 額, 道の番号, 利益の道の番号) → 儲けの額か、取り消しの中身。
    → (いちばん良い試算, 取り消しの一覧, 試した (貸し手, 額, 道, 利益の道) の一覧, 単位)"""
    u, asked, reads = load(unit), [], list(cash)
    coll, debt = A(0xC0), A(0xD0) if exits else u.NO_EXIT[0]
    roads = {coll + "|" + debt: [[[A(0x100 + i), 0, debt]] for i in range(routes)], debt + "|" + u.CASH_OUT: [[[A(0x200 + i), 0, u.CASH_OUT]] for i in range(exits)]}
    monkeypatch.setattr(u, "routes_for", lambda s, a, b, now: roads[a.lower() + "|" + b.lower()])

    def multicall(calls, block="latest"):
        v = reads.pop(0) if len(reads) > 1 else reads[0]
        return [(v is not None, encode(["uint256"], [v]) if v is not None else b"")] * len(calls)
    monkeypatch.setattr(u, "multicall", multicall)
    monkeypatch.setattr(u, "run_data", lambda me, lender, c, d, who, amount, route, m=1, ex=(): (lender, amount, int(route[0][0], 16) - 0x100, int(ex[0][0], 16) - 0x200 if ex else -1))

    def call(to, data, frm=None, override=None, block="latest"):
        asked.append(data)
        x = answer(*data)
        raise u.RpcError({"code": 3, "message": "execution reverted", "data": "0x" + (x if isinstance(x, bytes) else u.E_NOPROFIT + encode(["uint256"] * 2, [x, 2 ** 200])).hex()})
    monkeypatch.setattr(u, "call", call)
    rv, now = [], time.time()
    pair = {"coll": coll, "debt": debt, "amount": FULL, "debt_dec": 6, "debt_usd": 1600.0, "coll_usd": 2000.0}
    try:
        best = u.simulate({}, A(0xB0B), pair, now, now + 60, rv)
    except u.RpcError as e:
        best = e
    return best, rv, asked, u


def _step_failed(u, i, inner=bytes.fromhex("08c379a0")):
    return u.E_STEP + encode(["uint256", "bytes"], [i, inner])


def test_trio_text_is_the_same_below_the_config():
    import re
    seed = re.compile(r'^SEED_HEX = (?:""|\(\n(?:    "[0-9a-f ]*"\n)*\))\n|^#[^\n]*\n', re.M)
    text = [(ROOT / "bots" / n / "unit.py").read_text(encoding="utf-8") for n in TRIO]
    assert len({seed.sub("", t[t.index("MAX_BORROWERS = "):]) for t in text}) == 1


@pytest.mark.parametrize("unit", ["fb_liq_aave2_radiant_base", "fb_liq_aave3_neverland_monad"])
def test_trio_unread_lender_balance_is_not_zero(unit, monkeypatch):
    """Morpho の残高が読めない回を、そのまま 0 とみなさない：1 回だけ聞き直す。それでも読めないとき、Pool から借りられない Radiant は次の回に回す。"""
    ok = lambda lender, amount, *a: amount // 100  # noqa: E731
    best, rv, asked, u = _trio(unit, monkeypatch, ok, cash=(None, 10 ** 30))
    assert best["lender"] == u.MORPHO and best["amount"] == FULL and {a[0] for a in asked} == {u.MORPHO}
    best, rv, asked, u = _trio(unit, monkeypatch, ok, cash=(None,))
    if u.POOL_LENDS:
        assert best["lender"] == u.POOL and best["amount"] == FULL          # 今までどおり、Pool から借りる形で試す
    else:
        assert isinstance(best, u.RpcError) and u.rpc_kind(best) == "rpc_denied" and asked == [] and rv == []


def test_radiant_never_borrows_from_the_v2_pool(monkeypatch):
    """Aave v2 型の Pool には flashLoanSimple が無い。Morpho に足りない額は試さず、「貸し手なし」と記録する（前は売却不足に数えた）。"""
    n = "fb_liq_aave2_radiant_base"
    answer = lambda lender, amount, *a: amount // 100  # noqa: E731
    best, rv, asked, u = _trio(n, monkeypatch, answer, cash=(FULL // 10,))
    assert best["amount"] == FULL // 10 and best["src"] == "morpho" and {a[0] for a in asked} == {u.MORPHO} and set(rv) == {("sim_revert_route", "no_lender")}
    best, rv, asked, u = _trio(n, monkeypatch, answer, cash=(FULL,))      # ちょうど足りる
    assert best["amount"] == FULL and {a[0] for a in asked} == {u.MORPHO} and rv == []
    best, rv, asked, u = _trio(n, monkeypatch, answer, cash=(0,))
    assert best is None and asked == [] and set(rv) == {("sim_revert_route", "no_lender")}
    best, rv, asked, u = _trio(n, monkeypatch, lambda *a: _step_failed(u, 0))
    assert best is None and {a[0] for a in asked} == {u.MORPHO}      # Morpho が貸せなくても Pool は呼ばない


def test_neverland_tries_the_pool_when_only_morpho_fails(monkeypatch):
    """Morpho に残高があっても貸せないとき、同じ額を Pool から借りれば通る例を見落とさない。"""
    n = "fb_liq_aave3_neverland_monad"
    u0 = load(n)
    best, rv, asked, u = _trio(n, monkeypatch, lambda lender, amount, r, ex: _step_failed(u0, 0) if lender == u0.MORPHO else amount // 100 * (1 + r), routes=3)
    assert best["lender"] == u.POOL and best["src"] == "pool" and best["amount"] == FULL and best["route"][0][0] == A(0x102)      # Pool でも道と大きさを比べ直す
    # どちらからも通らない（売っても足りない）人：増える試算は 2 本まで。Morpho に足りない額は、今までどおり Pool
    best, rv, asked, u = _trio(n, monkeypatch, lambda *a: _step_failed(u0, 0), routes=3)
    assert best is None and sum(1 for a in asked if a[0] == u.POOL) == 2 and len(asked) == 3 + 3 + 2 + 6
    best, rv, asked, u = _trio(n, monkeypatch, lambda lender, amount, *a: amount // 100, cash=(FULL // 10,))
    assert best["lender"] == u.POOL and best["amount"] == FULL
    # 売り場・清算そのもので落ちたときは、貸し手を替えない
    for inner in (_step_failed(u0, 2), _step_failed(u0, 1)):
        best, rv, asked, u = _trio(n, monkeypatch, lambda *a: _step_failed(u0, 0, inner), routes=3)      # noqa: B023
        assert best is None and {a[0] for a in asked} == {u.MORPHO}


@pytest.mark.parametrize("unit", TRIO)
def test_trio_second_exit_is_used_when_the_first_cannot_swap(unit, monkeypatch):
    """利益を替える 1 本目の道だけが落ちる（清算と返済は通っている）→ 2 本目で試す。前は 1 本も通らないまま終わった。"""
    u0 = load(unit)
    best, rv, asked, u = _trio(unit, monkeypatch, lambda lender, amount, r, ex: _step_failed(u0, 1) if ex == 0 else amount // 100 * ex, routes=2, exits=3)
    assert best and best["exit"][0][0] == A(0x202) and best["amount"] == FULL and best["sendable"] and best["paid"] == u.CASH_OUT      # 残りの道とも比べる
    assert sum(1 for a in asked if a[3] == 0) == 1          # 落ちた道は 1 回で外す
    best, rv, asked, u = _trio(unit, monkeypatch, lambda *a: _step_failed(u0, 1), routes=1, exits=2)
    assert best is None and {k for k, _ in rv} == {"sim_revert_swap"} and [a[3] for a in asked] == [0, 1] + [0] * 7      # どれもだめな人に増える試算は、道の数 − 1 回だけ


@pytest.mark.parametrize("unit", TRIO)
def test_trio_a_cut_off_no_profit_answer_is_not_a_profit(unit, monkeypatch):
    """NoProfit は引数 2 つ（68 バイト）。途中で切れた返事を「儲け 0」と読まない（読めなかったと記録する）。"""
    u0 = load(unit)
    for tail in (b"", bytes(20), bytes(40)):
        best, rv, asked, u = _trio(unit, monkeypatch, lambda *a: u0.E_NOPROFIT + tail)      # noqa: B023
        assert best is None and {k for k, _ in rv} == {"rpc_denied"}
    best, rv, asked, u = _trio(unit, monkeypatch, lambda *a: 7)
    assert best["profit"] == 7


def _refused(unit, monkeypatch, reasons, debt, old=None):
    """割れたままの 1 人が、30 秒おきの回ごとに reasons の理由だけで断られる。old：前の版が残した回数だけの控え。→ 回ごとの機会の数"""
    m, clock, broken = T_ASK.load(unit, monkeypatch)
    (pair, _best), why, who = m.best_of(), iter(reasons), T_ASK.WHO[0]
    broken[:] = [who]

    def best_of(state, user, positions, prices, base_usd, now, deadline, out):
        out += [next(why)] * 4
        return {**pair, "debt_usd": debt}, None
    monkeypatch.setattr(m, "best_of", best_of)
    st, seen = {"borrowers": {}, "reserves": {}, "unit": 10 ** 8, "stuck": {who: old} if old else {}}, []
    for _ in reasons:
        r = m.step(st)
        assert r["errors"] == 0, r.get("last_error")
        seen.append(r["opportunities"])
        clock[0] += 30
    json.dumps(st)
    return seen


@pytest.mark.parametrize("unit", TRIO)
def test_trio_different_reasons_do_not_add_up_to_stuck(unit, monkeypatch):
    """毎回違う理由で断られる人を「同じ理由が続いた」と数えない（10 ドル未満でも休まない）。同じ理由が続けば、今までどおり 3 回目から数えない。"""
    same = lambda names: [("sim_revert_protocol", n) for n in names]  # noqa: E731
    assert _refused(unit, monkeypatch, same("abcabccc"), 1.4) == [1] * 7 + [0]
    assert _refused(unit, monkeypatch, same("aaaa"), 1.4) == [1, 1, 0, 0]


@pytest.mark.parametrize("unit", TRIO)
def test_trio_old_stuck_counts_are_restarted(unit, monkeypatch):
    """前の版の控え（回数だけ）が残っていても止まらない。どの理由の回数か分からないので数え直す。"""
    assert _refused(unit, monkeypatch, [("sim_revert_protocol", "a")] * 4, 30_000.0, old=7) == [1, 1, 0, 0]


@pytest.mark.parametrize("unit", TRIO)
def test_trio_a_failed_second_collateral_keeps_the_first_result(unit, monkeypatch):
    """2 番目の担保の読み取りだけが落ちた回に、1 番目の担保のプラスを捨てない。1 番目もだめなら、今までどおり読み取りの失敗にする。"""
    u = load(unit)
    first = [{"profit": 7}]

    def simulate(state, user, pair, *a):
        if pair["coll"] == A(2):
            raise u.RpcError({"message": "timed out"})
        return first[0]
    monkeypatch.setattr(u, "simulate", simulate)
    pos = [{"asset": A(1), "dec": 6, "coll": 10 ** 9, "debt": 0}, {"asset": A(2), "dec": 6, "coll": 5 * 10 ** 8, "debt": 0}, {"asset": A(3), "dec": 6, "coll": 0, "debt": 10 ** 9}]
    args = ({"unit": 10 ** 8}, A(9), pos, {A(i): 10 ** 8 for i in (1, 2, 3)}, 1.0, 0, 0, [])
    pair, best = u.best_of(*args)
    assert pair["coll"] == A(1) and best == {"profit": 7} and args[-1] == [("rpc_denied", "second_collateral")]      # 落ちたことは記録に残す
    first[0] = None
    with pytest.raises(u.RpcError):
        u.best_of(*args)


@pytest.fixture(params=TRIO)
def u(request):
    return load(request.param)


@T_SH.need_evm
def test_trio_other_exit_and_other_lender_on_the_real_executor(env, monkeypatch):  # noqa: F811
    """本物の共有の実行契約（anvil）で：1 本目の利益の道が空のプールでも 2 本目で通る。残高だけあって貸さない Morpho のとき、Pool が貸せる単位は Pool で通る。"""
    u, x, k = env["u"], env["x"], env["k"]
    good, rv = T_SH.go(env)
    assert good["src"] == "pool" and good["exit"] == [[env["p2"], 0, k]]
    dead = env["d"]("MockCLPool", ["address", "address", "uint256"], [x, k, 10 ** 18])      # 受け取る通貨を 1 つも持たないプール
    env["state"]["routes"][x + "|" + k]["r"].insert(0, [[dead, 0, k]])
    best, rv = T_SH.go(env)
    assert best["exit"] == good["exit"] and best["profit"] == good["profit"] and {n for n, _ in rv} == {"sim_revert_swap"} and len(rv) == 1
    env["mint"](x, env["c"], 10 ** 12)                  # Morpho の役＝担保のトークンの番地（借入の通貨の残高はあるが、flashLoan が無い）
    monkeypatch.setattr(u, "MORPHO", env["c"])
    best, rv = T_SH.go(env)
    if u.POOL_LENDS:
        assert best["lender"] == env["pool"] and best["profit"] == good["profit"] and best["amount"] == good["amount"]
    else:
        assert best is None and {n.split(":")[0] for _, n in rv} == {"repay_short"}
