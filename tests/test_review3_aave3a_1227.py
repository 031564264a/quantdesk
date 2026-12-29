"""12-27 外部レビュー（211 本）の指摘のうち、Aave v3 型の清算（組 aave3a の 15 単位と、同じ文を持つ superlend）で確かめて直したもの。

SHARED の 8 単位は「# ---------- ここから下は」から後ろが同じ文なので、同じ確かめ方で 1 本ずつ見る。通信なし（RPC は偽物）。
anvil の 2 本だけは tests/test_fb_liq_aavefork_shared_1224.py のまねの市場を借りて、本物の共有の実行契約に流す（anvil・solc が無ければ飛ばす）。
"""
import importlib.util
import json
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
E18 = 10 ** 18
SHARED = ("fb_liq_aave3_metis", "fb_liq_aave3_soneium", "fb_liq_aavefork_kaskad_robinhood", "fb_liq_aavefork_zona_robinhood",
          "fb_liq_aavefork_superlend_etherlink", "fb_liq_aavefork_dlend_eth", "fb_liq_aave3_sonic", "fb_liq_aave3_gnosis")


def load(name, where="bots/{}/unit.py"):
    spec = importlib.util.spec_from_file_location("rev3a_" + name, ROOT / where.format(name))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def A(n):
    return "0x%040x" % n


@pytest.fixture(params=SHARED)
def s(request):
    return load(request.param)


# ---------- 共有の 8 単位：借り先・換金の道・売れ残り ----------

COLL, DEBT, CASH = A(0xC0), A(0xD0), A(0xE0)
R1, R2 = [[A(0x51), 0, DEBT, None]], [[A(0x52), 0, DEBT, None]]
X1, X2 = [[A(0x61), 0, CASH, None]], [[A(0x62), 0, CASH, None]]
PAIR = {"coll": COLL, "debt": DEBT, "amount": 8000, "debt_dec": 6, "debt_usd": 8000.0, "coll_usd": 9000.0}


def fake_sims(u, monkeypatch, answer, routes, exits, lenders=(), flash=(("simple", "pool"),)):
    """simulate が何をどの順に試したかを控える。answer(借り先, 道, 額, 換金の道, 担保の残りを数える回か) → (理由, 額)"""
    asked = []
    monkeypatch.setattr(u, "FLASH", flash)
    monkeypatch.setattr(u, "routes_for", lambda *a: routes)
    monkeypatch.setattr(u, "exits_for", lambda *a: list(exits))
    monkeypatch.setattr(u, "v3_lenders", lambda *a: [["v3", p, True, 10 ** 30] for p in lenders])
    monkeypatch.setattr(u, "run_data", lambda fl, c, d, who, amount, route, ex, m, me=None, count=None: (fl[1], route, amount, ex, bool(count)))

    def try_run(data, override, block):
        asked.append(data)
        return answer(*data)
    monkeypatch.setattr(u, "try_run", try_run)
    return asked


def sim(u, reverts=None):
    return u.simulate({}, A(7), dict(PAIR), 0, u.time.time() + 60, [] if reverts is None else reverts)


def test_shared_may_borrow_from_the_pool_used_after_repaying(s, monkeypatch):
    """換金の道のプールは、返し終わってから通る。借り先から外すのは、担保を売る道のプールだけ。"""
    monkeypatch.setattr(s, "FLASH", (("v3", ""),))
    monkeypatch.setattr(s, "v3_lenders", lambda *a: [["v3", A(1), True, 100], ["v3", A(2), True, 90]])
    assert [f[1] for f in s.flashes_for({}, DEBT, 10, [[A(2), 0, DEBT, None]], [[A(1), 0, CASH, None]], 0)] == [A(1)]


def test_shared_next_lender_is_tried_when_the_two_deepest_refuse(s, monkeypatch):
    say = {A(1): ("sim_revert_protocol", "0:LOK"), A(2): ("sim_revert_protocol", "0:0x12345678")}
    asked = fake_sims(s, monkeypatch, lambda who, rt, amt, ex, cnt: say.get(who) or ("profit", 0 if cnt else amt), [R1], [[]], [A(i) for i in (1, 2, 3, 4, 5)], (("v3", ""),))
    best = sim(s)
    assert best and best["flash"][1] == A(3) and best["amount"] == 8000
    n = Counter(x[0] for x in asked)
    assert A(5) not in n                                              # 貸してくれた 2 本で止める
    assert n[A(1)] < n[A(3)] and n[A(2)] < n[A(3)]                    # 断ったプールに、同じ額や大きい額で何度も聞かない


@pytest.mark.parametrize("why", ["0.1:45", "0.3:SPL", "0:0xpay", "rpc"])
def test_shared_only_two_lenders_when_the_reason_is_not_the_lender(s, monkeypatch, why):
    """清算・売り・返済の不足・通信の失敗は、貸し手を替えても同じ。3 本目は呼ばない（RPC の回数を増やさない）。"""
    name = "0:0x" + s.sel("TokenFailed(address)").hex() if why == "0:0xpay" else why
    asked = fake_sims(s, monkeypatch, lambda *a: ("rpc_denied" if why == "rpc" else "sim_revert_protocol", name), [R1], [[]], [A(i) for i in (1, 2, 3)], (("v3", ""),))
    assert sim(s) is None and {x[0] for x in asked} == {A(1), A(2)}


@pytest.mark.parametrize("dead", [("sim_revert_swap", "1:SPL"), ("profit", 0)])
def test_shared_second_exit_is_tried_when_the_first_is_dead(s, monkeypatch, dead):
    """換金の 1 本目の道だけが通らない（または何も受け取れない）とき、2 本目で試す。担保の売りで落ちた道はやり直さない。"""
    def answer(who, rt, amt, ex, cnt):
        if rt == R2:
            return "sim_revert_swap", "0.3:SPL"
        return dead if ex == X1 else ("profit", 0 if cnt else amt)
    asked = fake_sims(s, monkeypatch, answer, [R1, R2], [X1, X2])
    best = sim(s)
    assert best and best["exit"] == X2 and best["paid"] == CASH and best["sendable"] is True
    assert not any(rt == R2 and ex == X2 for _, rt, _, ex, _ in asked)


def test_shared_both_exits_dead_is_still_a_miss(s, monkeypatch):
    asked = fake_sims(s, monkeypatch, lambda *a: ("sim_revert_swap", "1:SPL"), [R1], [X1, X2])
    assert sim(s) is None and {json.dumps(x[3]) for x in asked} == {json.dumps(X1), json.dumps(X2)}      # 換えない形（依頼を出せない）には落ちない


def test_shared_leftover_goes_to_the_next_candidate(s, monkeypatch):
    """R1 は利益が大きいが、2,000 を超えると担保が残る。R2 は利益が小さいが売り切れる → R2 を選ぶ。"""
    asked = fake_sims(s, monkeypatch, lambda who, rt, amt, ex, cnt: ("profit", (7 if rt == R1 and amt > 2000 else 0) if cnt else amt if rt == R1 else amt * 6 // 10), [R1, R2], [X1])
    rv = []
    best = sim(s, rv)
    assert best and best["route"] == R2 and best["amount"] == 8000 and best["profit"] == 4800
    assert ("sim_revert_swap", "leftover_collateral") in rv and sum(x[4] for x in asked) <= 4
    # どの案も担保が残るなら、今までどおり出さない
    fake_sims(s, monkeypatch, lambda who, rt, amt, ex, cnt: ("profit", 7 if cnt else amt), [R1, R2], [X1])
    rv = []
    assert sim(s, rv) is None and ("sim_revert_swap", "leftover_collateral") in rv


def test_shared_unread_leftover_is_not_called_a_leftover(s, monkeypatch):
    fake_sims(s, monkeypatch, lambda who, rt, amt, ex, cnt: ("rpc_denied", "rpc") if cnt else ("profit", amt), [R1], [X1])
    rv = []
    assert sim(s, rv) is None and rv == [("rpc_denied", "rpc")]


def test_shared_seed_swapped_with_the_same_count_is_loaded(s, monkeypatch):
    monkeypatch.setattr(s, "SEED", (A(1), A(2)))
    monkeypatch.setattr(s, "SEED_TO", 500)
    st, known = {"back": 1000, "back_floor": 0}, {}
    s.apply_seed(st, known)
    monkeypatch.setattr(s, "SEED", (A(1), A(3)))                       # 人数は同じ 2 人
    s.apply_seed(st, known)
    assert A(3) in known and json.dumps(st)
    known.clear()
    s.apply_seed(st, known)
    assert known == {}                                                # 同じ一覧は 1 回だけ


# ---------- 1 回（_step）の順番と休み ----------

def drive(u, monkeypatch, bad, positions, pays=(), prices=None, gas_price=10 ** 9, route=R1):
    """_step の読み取りを偽物にする。bad ＝ [(借り手, 借入のドル)]、pays ＝ 試算が通る人。→ (時計 [秒], 試した人の一覧, 値段の表)"""
    clock, tried = [1_800_000_000.0], []
    px = prices if prices is not None else {**{x.lower(): 10 ** 8 for x in u.STABLES}, u.WNATIVE.lower(): 500 * 10 ** 8, COLL: 10 ** 8, DEBT: 10 ** 8}
    monkeypatch.setattr(u, "time", SimpleNamespace(time=lambda: clock[0], sleep=lambda x: None))
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=20: {"eth_blockNumber": "0x64", "eth_gasPrice": hex(gas_price)}[m])
    monkeypatch.setattr(u, "load_market", lambda st, now: st.update(reserves={}, unit=10 ** 8))
    monkeypatch.setattr(u, "scan", lambda st, head, res: [])
    monkeypatch.setattr(u, "unhealthy", lambda st, res, *a: (res.update(_read=set()) if a else None) or [(b, float(d), 99 * 10 ** 16) for b, d in bad])
    monkeypatch.setattr(u, "read_prices", lambda st: dict(px))
    monkeypatch.setattr(u, "positions_of", lambda st, user: positions(user))
    monkeypatch.setattr(u, "gas_of", lambda *a: (10 ** 6, "estimate"))

    def simulate(st, user, pair, *a):
        tried.append(user)
        if user not in pays:
            next(x for x in a if isinstance(x, list)).append(("sim_revert_swap", "0.3:SPL"))
            return None
        return {"flash": ["simple", A(9)], "lender": A(9), "src": 0, "route": route, "amount": 10 ** 6, "profit": 10 ** 7, "exit": [], "paid": pair["debt"], "sendable": True, "data": b"",
                "alg": False, "other": 0, "p_usd": 10.0, "cost": 0.1, "net": 9.9, "gas": 10 ** 6, "gas_src": "estimate"}
    monkeypatch.setattr(u, "simulate", simulate)
    if hasattr(u, "best_of"):
        def best_of(st, user, pos, prices, base, now, deadline, reverts):
            pair = u.pick_pair(pos, prices, 10 ** 8, base)
            return pair, simulate(st, user, pair, reverts)
        monkeypatch.setattr(u, "best_of", best_of)
    return clock, tried, px


HOP3 = [[A(0x51), 0, DEBT]]       # 自分の契約を持つ単位と hypurrfi の道は [プール, 種類, 出る通貨]


def hops(u):
    return R1 if u.NAME in SHARED + ("fb_liq_aave3_ink",) else HOP3


def owes(debt=500, coll=600):
    return [{"asset": COLL, "dec": 6, "coll": coll * 10 ** 6, "debt": 0}, {"asset": DEBT, "dec": 6, "coll": 0, "debt": debt * 10 ** 6}]


def test_shared_fifth_borrower_gets_a_turn(s, monkeypatch):
    """試算が通らない大きい 4 人がいても、次の回に 5 人目を試す（30 秒ごとの回では、25 秒の休みは毎回切れる）。"""
    who = [A(0xB0 + i) for i in range(5)]
    clock, tried, _ = drive(s, monkeypatch, [(b, 900 - i) for i, b in enumerate(who)], lambda b: owes(), pays=who[4:])
    st, got = {}, 0
    for _ in range(3):
        r = s.step(st)
        assert r["errors"] == 0, r
        got += r["sim_positive_step"]
        clock[0] += s.INTERVAL_SEC + 1
    assert who[4] in tried and got == 1 and set(tried) == set(who)
    assert set(st["tried"]) <= set(who) and json.dumps(st)


OWN = ("fb_liq_aave3_avax", "fb_liq_aave3_linea", "fb_liq_aavefork_bsc_cb06", "fb_liq_aavefork_mantle_d9a4", "fb_liq_hyperlend_alg_hyperevm")      # 自分の契約を持つ単位
EVERY = SHARED + OWN + ("fb_liq_aave_mantle_agni", "fb_liq_aave3_ink", "fb_liq_hypurrfi_hyperevm")


@pytest.fixture(params=EVERY)
def e(request):
    return load(request.param)


def test_missing_price_is_retried_soon(e, monkeypatch):
    """担保の値段が 1 回だけ取れない → 6 時間休ませず、1〜2 回あとに試す。"""
    who = A(0xB0)
    clock, tried, px = drive(e, monkeypatch, [(who, 500)], lambda b: owes(), pays=[who], route=hops(e))
    px[COLL] = 0
    st = {}
    r = e.step(st)
    assert r["errors"] == 0 and r["fail_kind"] == {"price_unreliable": 1} and not tried
    px[COLL] = 10 ** 8
    clock[0] += 62
    assert e.step(st)["sim_positive_step"] == 1


def test_small_rest_beside_an_unpriced_debt_is_not_dust(e, monkeypatch):
    """大きい借入の値段だけが取れず、残りの小さい借入が 0.1 ドルに見える → 塵とは決めない。本当の塵は今までどおり 6 時間休む。"""
    who, big, route = A(0xB0), A(0xD1), hops(e)
    pos = owes(coll=900) + [{"asset": big, "dec": 6, "coll": 0, "debt": 700 * 10 ** 6}]
    pos[1]["debt"] = 10 ** 5
    clock, tried, px = drive(e, monkeypatch, [(who, 700)], lambda b: pos, pays=[who], route=route)
    st = {}
    r = e.step(st)
    assert r["errors"] == 0 and r["fail_kind"] == {"price_unreliable": 1} and not tried
    px[big] = 10 ** 8
    clock[0] += 62
    assert e.step(st)["sim_positive_step"] == 1
    tiny = A(0xB1)
    clock, tried, _ = drive(e, monkeypatch, [(tiny, 0.1)], lambda b: [owes()[0], pos[1]], pays=[tiny], route=route)
    st = {}
    assert e.step(st)["fail_kind"] == {"dust_skipped": 1}
    rest = st["skip"][tiny]
    assert (rest["t"] if isinstance(rest, dict) else rest) - clock[0] > 5 * 3600


def test_zero_gas_price_is_not_a_free_ride(e, monkeypatch):
    who = A(0xB0)
    drive(e, monkeypatch, [(who, 500)], lambda b: owes(), pays=[who], gas_price=0, route=hops(e))
    e.RUNNER_CTX = {"executors": {e.CHAIN: A(0xE1)}}
    r = e.step({})
    if e.CHAIN == "gnosis":                                           # 12-29：0 に近い回が本当にあるチェーン。止まらず、1 gwei とみなして数える
        assert r["errors"] == 0 and r["sim_positive_step"] == 1 and r["fail_kind"].get("price_unreliable") is None
        return
    assert r["errors"] == 0 and r["sim_positive_step"] == 0 and "intents" not in r and r["fail_kind"].get("price_unreliable") == 1


# ---------- 自分の契約を持つ単位：待ち時間・送信者・読めなかった人の順番 ----------

@pytest.mark.parametrize("name", OWN)
def test_every_send_waits_only_for_what_is_left(name, monkeypatch):
    """1 つの RPC の中の読み直し（ブロックがまだ無い・接続が切れた）も、そのたびに残り時間を測り直す。前は初めの 10 秒を使い回し、持ち時間の 3 倍まで待てた。"""
    u, clock, waits, cut = load(name), [1000.0], [], []

    def post(url, json=None, headers=None, timeout=None):
        waits.append(round(timeout, 3))
        clock[0] += 4
        if cut:
            raise u.requests.exceptions.ConnectionError(cut.pop())
        late = {"error": {"code": -32000, "message": "header not found"}} if json["params"][1] != "latest" else {"result": "0x01"}
        return SimpleNamespace(json=lambda: late)
    monkeypatch.setattr(u, "time", SimpleNamespace(time=lambda: clock[0], sleep=lambda x: None))
    monkeypatch.setattr(u.SESSION, "post", post)
    monkeypatch.setattr(u.requests, "post", post)
    u.PIN.update(block="0x64", until=1010.0)
    assert u.rpc("eth_call", [{"to": "0x0"}, "latest"]) == "0x01" and waits == [10, 6, 2]
    u.PIN.update(block="0x64", until=clock[0] + 7)
    with pytest.raises(u.requests.exceptions.ReadTimeout):            # 2 回目の読み直しの後は 1 秒も残らない → 送らない
        u.rpc("eth_call", [{"to": "0x0"}, "latest"])
    assert waits[3:] == [7, 3]
    u.PIN.update(block=None, until=clock[0] + 9)
    cut.append("refused")
    assert u.rpc("eth_call", [{"to": "0x0"}, "latest"]) == "0x01" and waits[5:] == [9, 5]


@pytest.mark.parametrize("name", [n for n in OWN if n != "fb_liq_aavefork_bsc_cb06"] + ["fb_liq_aave_mantle_agni"])
def test_unread_sender_is_unknown_not_a_loss(name, monkeypatch):
    u, who = load(name), A(0xB0)

    def judge(answer):
        def rpc(m, p, timeout=20):
            if answer == "boom":
                raise u.RpcError({"message": "no available upstreams"})
            return answer
        monkeypatch.setattr(u, "rpc", rpc)
        st, res = {"episodes": {who: ep()}}, {"fail_kind": {}, "errors": 0}
        r = u.judge_races(st, [{"user": who, "block": 100, "tx": "0x1", "liquidator": A(9)}], {who}, res)
        assert r["sim_first"] == 1 and not st["episodes"] and json.dumps(st)
        return r["won_race"], r["lost_race"], r["unknown"], res["fail_kind"].get("race_lost", 0)
    assert judge("boom") == judge(None) == judge({}) == (0, 0, 1, 0)
    assert judge({"from": A(5)}) == (0, 1, 0, 1) and judge({"from": u.OUR_SENDER}) == (1, 0, 0, 0)


@pytest.mark.parametrize("name", OWN[2:])
def test_unreadable_borrowers_do_not_hold_every_slot(name, monkeypatch):
    """建玉が読めない大口が枠の数だけいても、次の回は残りの人から見る。読めるようになった人は、借入の大きい順に戻る。"""
    u = load(name)
    n = getattr(u, "MAX_SCREEN", u.MAX_CANDIDATES)
    who = [A(0xB00 + i) for i in range(n + 1)]
    asked, down = [], set(who[:n])

    def positions(b):
        asked.append(b)
        if b in down:
            raise TimeoutError("timed out")
        return owes()
    clock, _, _ = drive(u, monkeypatch, [(b, 900 - i) for i, b in enumerate(who)], positions, pays=who, route=HOP3)
    st = {}
    r = u.step(st)
    assert asked == who[:n] and r["sim_positive_step"] == 0 and not st["skip"]
    clock[0] += u.INTERVAL_SEC + 1
    r = u.step(st)
    assert asked[n] == who[n] and r["sim_positive_step"] == 1 and json.dumps(st)
    down.clear()
    clock[0] += u.INTERVAL_SEC + 1
    u.step(st)
    asked.clear()
    clock[0] += u.INTERVAL_SEC + 1
    u.step(st)
    assert asked[0] == who[0] and set(st["retry"]) <= set(who)


@pytest.mark.parametrize("name", OWN[2:])
def test_sim_that_never_reached_the_chain_is_not_a_miss(name, monkeypatch):
    """試算が通信の失敗だけ・時間切れで 1 本も試せなかった → 「通らない」とは決めない（30 分休ませない）。本当の取り消しは今までどおり休む。"""
    u, who = load(name), A(0xB0)
    clock, _, _ = drive(u, monkeypatch, [(who, 500)], lambda b: owes(), route=HOP3)
    for why in ([("rpc_denied", "rpc")], []):
        monkeypatch.setattr(u, "simulate", lambda *a, w=why: a[-1].extend(w))
        st = {}
        u.step(st)
        assert not st["skip"] and list(st["retry"]) == [who]
    monkeypatch.setattr(u, "simulate", lambda *a: a[-1].extend([("rpc_denied", "rpc"), ("sim_revert_swap", "SwapShort")]))
    st = {}
    u.step(st)
    assert st["skip"][who] - clock[0] == u.SKIP_FAIL_SEC


# ---------- fb_liq_aave3_avax ----------

def ep(n=1):
    return {"block": 90, "t": 0, "net_usd": float(n)}


def test_avax_round_without_reading_logs_ends_without_error(monkeypatch):
    """前の黒字の人が今回の候補から外れ、ログを読まない周 → 前は gone が無くて例外（errors 1）。読めて健全だった人だけ、機会を終わりにする。"""
    u, who = load("fb_liq_aave3_avax"), A(0xB0)
    clock, _, _ = drive(u, monkeypatch, [], lambda b: owes())
    read = set()
    monkeypatch.setattr(u, "unhealthy", lambda st, res: u.PIN["read"].update(read) or [])
    st = {"fwd": 1, "scan_t": clock[0] - 1, "borrowers": {who: 1}, "acct": {who: (500.0, 1.2)}, "episodes": {who: ep()}}
    r = u.step(st)
    assert r["errors"] == 0, r
    assert r["open_episodes"] == 1 and st["episodes"]                 # 健全に戻ったかは、まだ確かめていない
    clock[0] += u.INTERVAL_SEC + 1
    assert u.step(st)["errors"] == 0 and st["episodes"]                # ログは読んだが、この人の健全度は読めていない → 残す
    read.add(who)
    st["acct"][who] = (500.0, 0.97)
    clock[0] += u.INTERVAL_SEC + 1
    u.step(st)
    assert st["episodes"]                                             # 2 度目の読みで割れていた人も残す（同じ利益を 2 回数えない）
    st["acct"][who] = (500.0, 1.2)
    clock[0] += u.INTERVAL_SEC + 1
    assert u.step(st)["errors"] == 0 and not st["episodes"]


def test_avax_sim_that_never_reached_the_chain_rests_a_minute(monkeypatch):
    """試算が通信の失敗だけ・時間切れ → 5 分でなく 1 分で試し直す。本当の取り消しが 1 つでもあれば、今までどおり 5 分。"""
    u, who = load("fb_liq_aave3_avax"), A(0xB0)
    clock, _, _ = drive(u, monkeypatch, [(who, 500)], lambda b: owes())
    for why, rest in (([("rpc_denied", "rpc")], 60), ([], 60), ([("rpc_denied", "rpc"), ("sim_revert_swap", "SwapShort")], 300)):
        monkeypatch.setattr(u, "best_of", lambda *a, w=why: (a[-1].extend(w), (u.pick_pair(owes(), a[3], 10 ** 8, 1.0), None))[1])
        st = {}
        u.step(st)
        assert st["skip"][who] - clock[0] == rest


def test_avax_intents_leave_before_the_log_scan(monkeypatch):
    """依頼ができた周は、ログ読みを待たせず先に返す。ただし 60 秒を超えては後回しにしない。"""
    u, who = load("fb_liq_aave3_avax"), A(0xB0)
    clock, _, _ = drive(u, monkeypatch, [(who, 500)], lambda b: owes(), pays=[who], route=HOP3)
    scans = []
    monkeypatch.setattr(u, "scan", lambda st, head, res: scans.append(clock[0]) or [])
    st, seen = {"fwd": 1, "scan_t": clock[0] - 20, "borrowers": {who: 1}}, []
    for _ in range(3):
        r = u.step(st)
        assert r["errors"] == 0 and len(r["intents"]) == 1
        seen.append(len(scans))
        clock[0] += u.ASK_GAP + 1
    assert seen == [0, 0, 1]                                          # 20 秒・51 秒は後回し、82 秒で読む


# ---------- fb_liq_aave3_linea ----------

@pytest.mark.parametrize("name", ["fb_liq_aave3_linea", "fb_liq_hypurrfi_hyperevm"])
def test_fifth_borrower_gets_a_turn(name, monkeypatch):
    """依頼まで進まない大きい 4 人（25 秒の休みは毎回切れる）がいても、次の回に 5 人目を試す。"""
    u = load(name)
    who = [A(0xB0 + i) for i in range(5)]
    clock, tried, _ = drive(u, monkeypatch, [(b, 900 - i) for i, b in enumerate(who)], lambda b: owes(), pays=who[4:], route=HOP3)
    st, got = {}, 0
    for _ in range(3):
        r = u.step(st)
        assert r["errors"] == 0, r
        got += r["sim_positive_step"]
        clock[0] += u.INTERVAL_SEC + 1
    assert got == 1 and set(tried) == set(who) and set(st["tried"]) <= set(who) and json.dumps(st)


@pytest.mark.parametrize("name", ["fb_liq_aave3_linea", "fb_liq_aave3_avax"])
def test_docs_say_how_often_an_intent_is_repeated(name):
    u = load(name)
    assert "初めの 1 回だけ" not in u.__doc__ and f"{u.ASK_GAP} 秒おきに {u.ASK_MAX} 回まで" in u.__doc__


# ---------- fb_liq_aave3_gnosis ----------

def test_gnosis_only_a_full_repayment_is_left_out():
    """同じ取引で借りて返した人を外すのは、通貨ごとに返し切ったときだけ。件数が同じでも、一部だけの返済・別の通貨の返済なら借金が残る。"""
    u = load("fb_liq_aave3_gnosis")
    word = lambda x: (x[2:] if isinstance(x, str) else "%x" % x).rjust(64, "0")  # noqa: E731

    def log(topic, user, tx, asset, amount):
        body = [user, amount, 2, 10 ** 25] if topic in (u.T_BORROW_V3, u.T_BORROW_V2) else [amount, 0]
        return {"topics": [topic] + ["0x" + word(x) for x in (asset, user, A(0))], "data": "0x" + "".join(map(word, body)), "blockNumber": "0x64", "transactionHash": tx}
    B, R, xdai, usdc = u.T_BORROW_V3, u.T_REPAY_V3, A(0xE1), A(0xE2)
    left = lambda *logs: set(u.parse_logs(list(logs))[0])  # noqa: E731
    assert left(log(B, A(1), "0xa", xdai, 100 * E18), log(R, A(1), "0xa", xdai, 100 * E18)) == set()
    assert left(log(B, A(1), "0xa", xdai, 100 * E18), log(R, A(1), "0xa", xdai, 100 * E18 + 1)) == set()          # 端数
    assert left(log(B, A(1), "0xa", xdai, 100 * E18), log(R, A(1), "0xa", xdai, 10 * E18)) == {A(1)}              # 90 残る
    assert left(log(B, A(1), "0xa", xdai, 100 * E18), log(R, A(1), "0xa", usdc, 100 * E18)) == {A(1)}             # 別の通貨の借金を返した
    both = [log(B, A(1), "0xa", xdai, 100 * E18), log(B, A(1), "0xa", usdc, 5 * 10 ** 6), log(R, A(1), "0xa", usdc, 5 * 10 ** 6), log(R, A(1), "0xa", xdai, 100 * E18)]
    assert left(*both) == set() and left(*both[:3], log(R, A(1), "0xa", xdai, 99 * E18)) == {A(1)}


# ---------- fb_liq_aave_mantle_agni ----------

def test_agni_full_repayment_is_tried_when_only_parts_are_refused(monkeypatch):
    """一部だけの返済が「小さい残りを作るな」で断られるだけなら、その額を飛ばして全額まで試す。ほかの理由で落ちたら、今までどおりそこで止める。"""
    u, now = load("fb_liq_aave_mantle_agni"), [0.0]
    monkeypatch.setattr(u, "time", SimpleNamespace(time=lambda: now[0]))
    pair, routes = {"amount": 2000 * 10 ** 6, "debt_usd": 2000.0}, [["r1"], ["r2"]]

    def run(passes, why=None, deadline=9.0):
        asked, reverts = [], []

        def one(src, route, amount):
            asked.append((route[0], amount // 10 ** 6))
            if passes(amount // 10 ** 6):
                return {"src": src, "route": route, "amount": amount, "profit": amount // 20}
            reverts.append(("sim_revert_protocol", why or u.DUST_LEFT))
        return [(x["route"][0], x["amount"] // 10 ** 6) for x in u.simulate_small(one, 0, pair, routes, deadline, reverts)], asked
    got, asked = run(lambda usd: usd == 2000)                          # 担保が 1,000 ドル未満：小さい額はどれも断られる
    assert got == [("r1", 2000), ("r2", 2000)] and len(asked) <= 6
    got, _ = run(lambda usd: usd <= 100 or usd == 2000)                # 担保が 1,200 ドル：300 から上の一部だけが断られる
    assert got.count(("r1", 2000)) == got.count(("r2", 2000)) == 1
    got, asked = run(lambda usd: usd <= 30, "0x5a5a5a5a")              # 売り場が浅い：100 で落ちたら、その道はそこまで
    assert max(a for _, a in asked) == 100 and max(a for _, a in got) == 30
    got, asked = run(lambda usd: False, "0x5a5a5a5a")
    assert got == [] and max(a for _, a in asked) == 30
    now[0] = 10.0
    assert run(lambda usd: usd == 2000) == ([], [])                    # 時間切れの後は呼ばない


# ---------- fb_liq_aavefork_bsc_cb06 ----------

def test_cb06_unread_sender_waits_and_can_become_a_win(monkeypatch):
    """先に試算できていた清算の送信者がまだ読めない → 負けと決めず、次の回に聞き直す（空の答え → 自分の送信者で、勝ち 1 件）。"""
    u, a, b = load("fb_liq_aavefork_bsc_cb06"), A(0xB0), A(0xB1)
    says = {"0x1": [None, {"from": u.OUR_SENDER}], "0x2": [{"from": A(5)}]}
    monkeypatch.setattr(u, "rpc", lambda m, p, timeout=20: says[p[0]].pop(0))
    st, res = {"episodes": {a: ep(), b: ep()}}, {"fail_kind": {}, "errors": 0}
    lq = [{"user": a, "block": 100, "tx": "0x1", "liquidator": A(9)}, {"user": b, "block": 100, "tx": "0x2", "liquidator": A(9)}]
    assert u.judge_races(st, lq, {a, b}, res) == {"won_race": 0, "lost_race": 1, "unknown": 0, "sim_first": 2}
    assert not st["episodes"] and [w["their_tx"] for w in st["race_wait"]] == ["0x1"] and json.dumps(st)
    assert u.judge_races(st, [], {a, b}, res) == {"won_race": 1, "lost_race": 0, "unknown": 0, "sim_first": 0}
    assert st["race_cum"] == {"won_race": 1, "lost_race": 1, "unknown": 0, "sim_first": 2} and not st["race_wait"]
    assert {x["their_tx"]: x["out"] for x in st["races"]} == {"0x1": "won_race", "0x2": "lost_race"} and res["fail_kind"] == {"race_lost": 1}
    assert st["liquidators"] == {A(9): 2}


def test_cb06_gives_up_asking_for_the_sender(monkeypatch):
    """いつまでも読めなければ unknown。聞き直しを待つ行は増え続けない。"""
    u, asked = load("fb_liq_aavefork_bsc_cb06"), []

    def rpc(m, p, timeout=20):
        asked.append(p[0])
        raise u.RpcError({"message": "no available upstreams"})
    monkeypatch.setattr(u, "rpc", rpc)
    who = [A(0xB0 + i) for i in range(14)]
    st, total = {"episodes": {b: ep() for b in who}}, 0
    lq = [{"user": b, "block": 100, "tx": hex(i), "liquidator": A(9)} for i, b in enumerate(who)]
    for i in range(8):
        r = u.judge_races(st, lq if i == 0 else [], set(who), {"fail_kind": {}, "errors": 0})
        total += r["unknown"]
        assert r["lost_race"] == r["won_race"] == 0 and len(st["race_wait"]) <= 10
    assert total == 14 and not st["race_wait"] and len(asked) <= 14 + 4 * 10


# ---------- fb_liq_hyperlend_alg_hyperevm ----------

def test_hyperlend_alg_both_kinds_of_route_are_compared_in_a_slow_round(monkeypatch):
    """1 回の試算に 3 秒かかる遅い回（残り 14 秒）でも、Algebra を通る道を同じ額で比べる。前は通らない道の全部の額が先で、1 度も試さなかった。"""
    u, clock = load("fb_liq_hyperlend_alg_hyperevm"), [0.0]
    n1, n2, a1 = [[A(1), 0, DEBT]], [[A(2), 0, DEBT]], [[A(3), 0, DEBT]]
    asked = []
    monkeypatch.setattr(u, "time", SimpleNamespace(time=lambda: clock[0]))
    monkeypatch.setattr(u, "routes_for", lambda *a: [n1, n2, a1])
    monkeypatch.setattr(u, "pick_routes", lambda *a: [[a1], [n1, n2]])
    monkeypatch.setattr(u, "liq_data", lambda src, c, d, who, amount, route, *m: (route[0][0], amount))

    def call(to, data, **k):
        asked.append(data)
        clock[0] += 3
        return (data[1] // (10 if data[0] == A(3) else 20)).to_bytes(32, "big")
    monkeypatch.setattr(u, "call", call)
    pair = {"coll": COLL, "debt": DEBT, "amount": 30000 * 10 ** 6, "debt_usd": 30000.0, "coll_usd": 33000.0, "coll_amount": 10 ** 18, "debt_dec": 6}
    best = u.simulate({}, A(7), pair, 0, 14.0, [])
    assert best["alg"] is True and best["route"] == a1 and best["other"] == 30000 * 10 ** 6 // 20
    clock[0], first = 0.0, list(asked)
    asked.clear()
    u.simulate({}, A(7), pair, 0, 10 ** 9, [])                         # 時間があるときの回数は前と同じ（3 本 × 5 つの額）
    assert len(asked) == len(set(asked)) == 15 and asked[:len(first)] == first


def test_hyperlend_alg_route_that_wins_only_at_half_is_kept(monkeypatch):
    """全額・いちばん小さい額・半額で、それぞれ別の道が首位 → 3 本とも試算に回す。健全度 0.95 以上では、返せるのは借入の半分まで。"""
    u = load("fb_liq_hyperlend_alg_hyperevm")
    big, half, small = [[[A(i), 0, DEBT]] for i in (1, 2, 3)]
    rank = {A(1): (0, 5, 9), A(2): (0, 9, 5), A(3): (9, 0, 0)}         # 量が（小・半分・全部）のときの受取
    pair = {"coll": COLL, "debt": DEBT, "amount": 10 ** 9, "debt_usd": 1000.0, "coll_usd": 1100.0, "coll_amount": 1100, "debt_dec": 6}
    monkeypatch.setattr(u, "quote", lambda asks: [rank[r[0][0]][0 if amt < 200 else 1 if amt < 900 else 2] for r, _, amt in asks])
    alg, plain = u.pick_routes([big, half, small], pair, u.SIZES, None)
    assert alg == [] and plain == [big, half, small]
    rank.update({A(1): (0, 9, 9), A(2): (0, 5, 5)})                    # 半額でも首位が同じなら、試算は増えない
    assert u.pick_routes([big, half, small], pair, u.SIZES, None) == [[], [big, small]]


# ---------- fb_liq_hypurrfi_hyperevm ----------

@pytest.mark.parametrize("first,second,want", [((5, False), (3, True), 1), ((3, True), (5, False), 0), ((3, True), (5, True), 1), ((5, False), (3, False), 0), (None, (3, False), 1)])
def test_hypurrfi_sendable_choice_beats_a_larger_unsendable_one(monkeypatch, first, second, want):
    """利益を CASH_OUT に替える道が無い 5 ドルの案が、依頼を出せる 3 ドルの案を隠さない。出せるかどうかが同じなら、今までどおりドルで比べる。"""
    u, d2 = load("fb_liq_hypurrfi_hyperevm"), A(0xD2)
    pos = [{"asset": COLL, "dec": 6, "coll": 900 * 10 ** 6, "debt": 0}, {"asset": DEBT, "dec": 6, "coll": 0, "debt": 500 * 10 ** 6}, {"asset": d2, "dec": 6, "coll": 0, "debt": 400 * 10 ** 6}]
    px = {x: 10 ** 8 for x in (COLL, DEBT, d2)}

    def simulate(st, user, pair, *a, **k):
        got = first if pair["debt"] == DEBT else second
        return {"profit": got[0] * 10 ** 6, "paid": pair["debt"], "sendable": got[1]} if got else None
    monkeypatch.setattr(u, "simulate", simulate)
    pair, best = u.best_of({"unit": 10 ** 8}, A(7), pos, px, 1.0, 0, 10 ** 12, [])
    assert pair["debt"] == (DEBT, d2)[want] and best["profit"] == (first, second)[want][0] * 10 ** 6


# ---------- 共有の 8 単位：本物の共有の契約に流す（anvil） ----------

base = load("test_fb_liq_aavefork_shared_1224", "tests/{}.py")
chain, env, need_evm = base.chain, base.env, base.need_evm


@need_evm
def test_borrowing_from_the_exit_pool_works_on_chain(env, monkeypatch):
    """借りたプールで、返した後に利益を換える。鍵（LOK）は返し終わると外れているので通る。"""
    u = env["u"]
    env["t"](env["pool"], "setFlashOff(bool)", True)
    monkeypatch.setattr(u, "FLASH", (("v3", ""),))
    sell, out = env["v3"](env["C"], env["D"]), env["v3"](env["D"], env["K"])
    t0 = int(env["D"], 16) < int(env["K"], 16)
    best, _ = env["check"](env["state"]([[[sell, 0, env["D"], None]]], [[out, 0, env["K"], None]], [["v3", out, t0, 10 ** 30]]))
    assert best["flash"][1] == out == best["exit"][0][0] and best["paid"] == env["K"]


@need_evm
def test_next_route_is_chosen_when_the_best_leaves_collateral(env):
    """高く買う道（1 枚 2.2）は担保を 260 枚しか買わない → 担保が残らない次の道を選び、実行した後の契約に何も残らない。"""
    u = env["u"]
    small = env["fund"](env["d"]("MockV3", ["address", "uint256", "address", "uint256", "uint256", "bool"], [env["C"], 22, env["D"], 10, 260 * E18, False]), env["D"])
    out = env["v3"](env["D"], env["K"])
    a, b = env["desk"](env["C"], env["K"]), env["desk"](env["K"], env["D"])
    u.SIZES, u.PROBE, u.REFINE = ((1, 2),), (1, 2), ()
    two = [[a, 3, env["K"], None], [b, 5, env["D"], [0, 1]]]
    best, rv = env["check"](env["state"]([[[small, 0, env["D"], None]], two], [[out, 0, env["K"], None]]))
    assert best["route"] == two and ("sim_revert_swap", "leftover_collateral") in rv


# ---------- 12-29 の見直し ----------

ORDER = SHARED + ("fb_liq_aave3_metis", "fb_liq_aavefork_superlend_etherlink", "fb_liq_aavefork_kaskad_igra", "fb_liq_aavefork_sake_soneium", "fb_liq_layerbank_robinhood", "fb_liq_aave3_ink", "fb_liq_aave_mantle_agni")


@pytest.mark.parametrize("name", list(dict.fromkeys(ORDER)))
def test_small_newcomers_do_not_push_the_big_one_back(name, monkeypatch):
    """小口が毎回入れ替わって「まだ試していない人」として出てきても、いちばん大きい人は毎回試す。"""
    u, big = load(name), A(0xB0)
    bad = [(big, 900)]
    clock, tried, _ = drive(u, monkeypatch, bad, lambda b: owes() if b == big else owes(6, 8), pays=(), route=hops(u))
    now = [0]
    monkeypatch.setattr(u, "unhealthy", lambda st, res, *a: (res.update(_read=set()) if a else None) or
                        [(b, float(d) * (st.get("unit", 1) if a else 1), 99 * 10 ** 16) for b, d in bad + [(A(0xC000 + now[0] * 50 + i), 6) for i in range(20)]])
    real = u.held_back if hasattr(u, "held_back") else None
    if real:
        monkeypatch.setattr(u, "held_back", lambda *a: False)
    st = {}
    for now[0] in range(6):
        r = u.step(st)
        assert r["errors"] == 0, r
        clock[0] += 61
    assert tried.count(big) == 6 and len(set(tried)) > 6


@pytest.mark.parametrize("name", ["fb_liq_aave3_ink", "fb_liq_aave_mantle_agni"])
def test_a_slow_first_borrower_does_not_use_up_every_round(name, monkeypatch):
    """いちばん大きい人の試算だけで 1 回の時間を使い切っても、次の回はほかの大きい人から試す。"""
    u, who = load(name), [A(0xB0 + i) for i in range(4)]
    clock, tried, _ = drive(u, monkeypatch, [(b, 900 - i) for i, b in enumerate(who)], lambda b: owes(), pays=(), route=hops(u))
    monkeypatch.setattr(u, "held_back", lambda *a: False)
    fast = u.simulate

    def slow(*a, **k):
        clock[0] += 400
        return fast(*a, **k)
    monkeypatch.setattr(u, "simulate", slow)
    st = {}
    for _ in range(8):
        r = u.step(st)
        assert r["errors"] == 0 and r["budget_cut"], r
        clock[0] += 61
    assert set(tried) == set(who) and json.dumps(st), tried
