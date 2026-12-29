"""12-27 外部レビュー（211 本の個別レビュー）の指摘のうち、動いている Moonwell の 3 単位で確かめて直したもの。ネットワークなし。"""
import importlib.util
import time
from pathlib import Path

import pytest
from eth_abi import decode, encode

ROOT = Path(__file__).resolve().parents[1]
SPLIT, BASE, EARLY = "fb_liq_moonwell_split_base", "fb_liq_moonwell_base", "fb_liq_moonwell_early_base"
E18 = 10 ** 18
MUSDC, MCBBTC = "0xedc817a28e8b93b03976fbd4a3ddbc9f7d176c22", "0xf877acafa28c19b96727966690b2f44d35ad5976"
MWETH = "0x628ff693426583d9a7fb391e54366292f509d457"
USDC, WETH, CBBTC = "0x833589fcd6edb6e08f4c7c32d4f71b54bda02913", "0x4200000000000000000000000000000000000006", "0xcbb7c0000ab88b473b1f5afd9ef808440eed33bf"
P_USDC, P_BTC = 10 ** 30, 6 * 10 ** 32
A = lambda n: "0x" + format(n, "040x")  # noqa: E731
P = lambda n: A(0xB0B0B0B0000 + n)  # noqa: E731      # 人の番地（引数の中の小さい数と見分けがつくように）
W = lambda *x: encode(["uint256"] * len(x), x)  # noqa: E731


def load(name):
    s = importlib.util.spec_from_file_location("r3_" + name, ROOT / "bots" / name / "unit.py")
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


@pytest.fixture(params=[SPLIT, BASE])
def big(request):
    return load(request.param)


@pytest.fixture(params=[SPLIT, BASE, EARLY])
def any_unit(request):
    return load(request.param)


@pytest.fixture
def split():
    return load(SPLIT)


@pytest.fixture
def early():
    return load(EARLY)


# ---------- 確かめ直しの候補（split） ----------

def pend(t=1000, who=1):
    return {"t": t, "borrower": A(who), "m_debt": MWETH, "m_coll": MUSDC, "repay": 10 ** 15, "src": 0, "route": [[A(9), 0, WETH]], "gas": 700_000,
            "debt_price": 3000 * E18, "block": 1}


def fresh(u, monkeypatch, usd, answer):
    monkeypatch.setattr(u, "rpc", lambda *a, **k: hex(6 * 10 ** 6))
    monkeypatch.setattr(u, "eth_price", lambda st: usd[0])
    monkeypatch.setattr(u, "live_dry", lambda data: answer[0])
    monkeypatch.setattr(u.time, "time", lambda: 1010.0)
    return {"markets": {MUSDC: USDC, MWETH: WETH}, "pending": [pend()]}, lambda: {"fail_kind": {}, "errors": 0}


def test_price_zero_keeps_the_candidate_and_it_is_sent_once_after_recovery(split, monkeypatch):
    usd, answer = [0.0], [(True, 48857000000000)]
    st, new = fresh(split, monkeypatch, usd, answer)
    r = new()
    assert split.fast_intents(st, r, 1010) is False and st["pending"] == [pend()] and "intents" not in r      # 前は、値段 0 で候補が消えていた
    assert r["fail_kind"] == {"price_unreliable": 1}
    usd[0], r = 3000.0, new()
    assert split.fast_intents(st, r, 1010) is True and len(r["intents"]) == 1 and not st.get("pending")
    assert split.fast_intents(st, new(), 1010) is False                                                       # 1 回だけ


def test_unanswered_recheck_waits_but_a_revert_and_an_old_one_do_not(split, monkeypatch):
    usd, answer = [3000.0], [(False, "rpc")]
    st, new = fresh(split, monkeypatch, usd, answer)
    r = new()
    assert split.fast_intents(st, r, 1010) is False and st["pending"] == [pend()] and r["intent_held"] == {"live_dry": 1}
    answer[0] = (False, "RedeemFailed:14")
    assert split.fast_intents(st, new(), 1010) is False and not st.get("pending")                             # はっきり取り消された候補は残さない
    st["pending"], answer[0] = [pend(t=1010 - split.PENDING_MAX_SEC - 1)], (False, "rpc")
    assert split.fast_intents(st, new(), 1010) is False and not st.get("pending")                             # 期限切れは聞き直さない
    assert split.classify_revert(TimeoutError("timed out"))[1] == "rpc"


# ---------- 同時に試す枠 ----------

def test_slots_left_by_five_go_to_the_sixth(any_unit):
    assert any_unit.spread([[i] for i in range(6)], 12) == list(range(6))
    assert any_unit.spread([[i] * 20 for i in range(8)], 12) == [0] * 6 + [1] * 2 + [2] * 2 + [3, 4]          # 枠が埋まる時の配分は前と同じ
    assert any_unit.spread([[0] * 20, [1] * 20], 12) == [0] * 10 + [1] * 2


def big_state(u, n, away=(), size=500, routes=1):
    e = lambda i: {"t": 1000, "m_debt": MUSDC, "cap": (size + n - i) * 10 ** 6, "price": P_USDC, "colls": {MCBBTC: [10 ** 9, P_BTC]}, **({"away": 1} if i in away else {})}  # noqa: E731
    return {"markets": {MUSDC: USDC, MCBBTC: CBBTC}, "inc": 11 * 10 ** 17, "cf": E18 // 2, "ready": {P(i): e(i) for i in range(1, n + 1)},
            "routes": {CBBTC + "|" + USDC: {"t": 1000, "r": [[(A(100 + k), 0, USDC)] for k in range(routes)]}}}


def chain(u, monkeypatch, good, seen):
    """分配口も現金も同じ答えを返す。good の人だけ清算が通る。"""
    def f(method, params, timeout=20, *head):
        tx = params[0]
        if tx["to"] == u.MULTICALL3:
            n = len(decode(["bool", "(address,bytes)[]"], bytes.fromhex(tx["data"][2:])[4:])[1])
            return "0x" + encode(["(bool,bytes)[]"], [[(True, W(10 ** 9))] * n]).hex()
        a = bytes.fromhex(tx["data"][2:])[4:]
        who = next(b for b in u.LIVES if bytes.fromhex(b[2:]) in a)
        seen.append((who, timeout))
        if who not in good:
            raise u.RpcError({"message": "execution reverted"})
        return "0x" + W(20 * 10 ** 6).hex()
    monkeypatch.setattr(u, "rpc_now", f)


def test_sixth_person_is_tried_when_five_have_few_shapes(big, monkeypatch):
    """上の 5 人に試していない形が 1 つずつしか残っていないとき、余った枠で 6 人目を試す（前は 12 本の枠のうち 7 本が空いたままだった）。"""
    st, seen = big_state(big, 6), []
    big.LIVES = list(st["ready"])
    tag = big.route_tag(st["routes"][CBBTC + "|" + USDC]["r"][0])
    st["big_dead"] = {MCBBTC: [10 ** 9, 1000, [f"{P(i)}|{tag}|{k}" for i in range(1, 6) for k in (0, 1)]]}
    chain(big, monkeypatch, {P(6)}, seen)
    monkeypatch.setattr(big, "BIG_GRACE", 1.0)          # 全部の答えを待って数える
    log, best = big.big_find(st, 1000.1)
    assert sorted(w for w, _ in seen) == [P(i) for i in range(1, 6)] + [P(6)] * 3 and log["tries"] == 8
    assert best[2][2] == P(6)


def test_healthy_again_goes_behind(big, monkeypatch):
    """健全に戻った大きい 5 人が用意に残っていても、いま割れている人を最初の回で試す。"""
    st, seen = big_state(big, 6, routes=8), []
    big.LIVES = list(st["ready"])
    big.mark_away(st, [(P(6), 1)])
    assert [bool(st["ready"][P(i)].get("away")) for i in range(1, 7)] == [True] * 5 + [False]
    chain(big, monkeypatch, {P(6)}, seen)
    log, best = big.big_find(st, 1000)
    assert best and best[2][2] == P(6) and seen[0][0] == P(6)
    big.mark_away(st, [(P(1), 1)])                      # また割れたら、印は消える
    assert "away" not in st["ready"][P(1)] and st["ready"][P(6)]["away"] == 1


def test_answers_later_than_the_limit_are_not_waited_for(big, monkeypatch):
    st, seen = big_state(big, 1), []
    big.LIVES = list(st["ready"])
    chain(big, monkeypatch, {P(1)}, seen)
    big.big_find(st, 1000)
    assert seen and {t for _, t in seen} == {big.QUICK_MAX}


def test_failure_before_the_switch_belongs_to_the_first_market(big, monkeypatch):
    """担保を切り替えた後の市場に、切り替える前の失敗（RedeemFailed）を数えない。"""
    u, pairs = big, []
    monkeypatch.setattr(u, "rpc", lambda method, params, timeout=20: {"eth_blockNumber": hex(100), "eth_gasPrice": hex(6 * 10 ** 6)}[method])
    monkeypatch.setattr(u, "load_markets", lambda st, now: st.update(markets={MUSDC: USDC, MCBBTC: CBBTC, MWETH: WETH}, cf=E18 // 2, inc=11 * 10 ** 17, oracle=A(1)))
    monkeypatch.setattr(u, "scan", lambda st, head, res: [])
    monkeypatch.setattr(u, "shortfalls", lambda st, info=None: [(A(7), E18)])
    monkeypatch.setattr(u, "eth_price", lambda st: 3000.0)
    monkeypatch.setattr(u, "multicall", lambda calls, **k: [(False, b"")] * len(calls))
    if hasattr(u, "SPLITTERS"):
        monkeypatch.setattr(u, "split_cash", lambda st, res: {MUSDC, MCBBTC})
    monkeypatch.setattr(u, "positions_of", lambda st, b: [])
    mk = lambda m: {"m_debt": MWETH, "m_coll": m, "repay": 10 ** 15, "repay_usd": 3.0, "debt_price": 3000 * E18, "coll_price": P_USDC, "cash": 9, "cash_now": 0}  # noqa: E731

    def pick(positions, cf, inc, exclude=(), only=None):
        return mk(MCBBTC if MUSDC in exclude else MUSDC)
    monkeypatch.setattr(u, "pick_pair", pick)

    def sim(st, borrower, pair, now, deadline, reverts):
        pairs.append(pair["m_coll"])
        reverts += [("sim_revert_protocol", "RedeemFailed:14")] * 2 if len(pairs) == 1 else [("sim_revert_route", "no_pool")]
    monkeypatch.setattr(u, "simulate", sim)
    st = {"fwd": 1}
    u.step(st)
    assert pairs == [MUSDC, MCBBTC]
    assert st["revert_totals"] == {MUSDC[:10] + ":RedeemFailed:14": 2, MCBBTC[:10] + ":no_pool": 1}


def one_candidate(u, monkeypatch, cash, pair_extra, profit):
    monkeypatch.setattr(u, "rpc", lambda method, params, timeout=20: {"eth_blockNumber": hex(100), "eth_gasPrice": hex(6 * 10 ** 6)}[method])
    monkeypatch.setattr(u, "load_markets", lambda st, now: st.update(markets={MUSDC: USDC, MWETH: WETH}, cf=E18 // 2, inc=11 * 10 ** 17, oracle=A(1)))
    monkeypatch.setattr(u, "scan", lambda st, head, res: [])
    monkeypatch.setattr(u, "shortfalls", lambda st, info=None: [(A(7), E18)])
    monkeypatch.setattr(u, "eth_price", lambda st: 3000.0)
    monkeypatch.setattr(u, "multicall", lambda calls, **k: [(True, W(cash[0]))] * len(calls))
    if hasattr(u, "SPLITTERS"):
        monkeypatch.setattr(u, "split_cash", lambda st, res: st.update(split_cash={MUSDC: [0, cash[0]]}) or {MUSDC})
        monkeypatch.setattr(u, "live_dry", lambda data: (True, profit()))
    monkeypatch.setattr(u, "positions_of", lambda st, b: [])
    monkeypatch.setattr(u, "pick_pair", lambda *a, **k: {"m_debt": MWETH, "m_coll": MUSDC, "repay": 10 ** 14, "repay_usd": 0.3, "debt_price": 3000 * E18,
                                                         "coll_price": P_USDC, "cash": cash[0], "cash_now": 0, **pair_extra})
    sims = []
    monkeypatch.setattr(u, "simulate", lambda *a: sims.append(1) or {"src": 0, "route": [(A(9), 0, WETH)], "repay": 10 ** 14, "profit": profit(), "data": b""})
    monkeypatch.setattr(u, "gas_of", lambda data: (700_000, "estimate"))      # 0.0126 ドル ＋ L1 0.001
    return sims


def test_negative_after_gas_is_looked_at_again_when_the_cash_grows(big, monkeypatch):
    """ガス後マイナスでも、取れる額が現金で決まる人は、ガス代に届く現金になったら休みの途中で見直す。"""
    cash = [300_000]                                    # 0.3 ドル。利益 0.01 ドル < ガス代 0.0136 ドル
    sims = one_candidate(big, monkeypatch, cash, {"cash_capped": True}, lambda: int(cash[0] / 300_000 * 0.01 / 3000 * 1e18))
    st = {"fwd": 1}
    r = big.step(st)
    assert r["fail_kind"].get("sim_negative") == 1 and "intents" not in r and len(sims) == 1
    assert A(7) in st["cash_wait"] and 0 < st["skip"][A(7)] - time.time() <= big.SKIP_NEG_SEC < big.SKIP_FAIL_SEC
    big.step(st)
    assert len(sims) == 1                               # 現金が同じ間は試し直さない
    cash[0] = 700_000                                   # 利益 0.0233 ドル
    r = big.step(st)
    assert len(sims) == 2 and len(r["intents"]) == 1


def test_negative_after_gas_without_a_cash_limit_only_rests_shorter(big, monkeypatch):
    sims = one_candidate(big, monkeypatch, [10 ** 9], {}, lambda: 10 ** 12)
    st = {"fwd": 1}
    big.step(st)
    assert not st.get("cash_wait") and 0 < st["skip"][A(7)] - time.time() <= big.SKIP_NEG_SEC and len(sims) == 1


def test_failed_interest_update_is_counted(monkeypatch):
    u = load(BASE)
    st = {"markets": {MUSDC: USDC, MWETH: WETH}}
    rows = [(True, W(0)), (False, b""), (True, W(0, 0, 5 * E18))]
    monkeypatch.setattr(u, "rpc_now", lambda *a, **k: "0x" + encode(["(bool,bytes)[]"], [rows]).hex())
    assert u.liq_at(st, [A(7)], 123) == {A(7): 5.0} and u.ACCRUE["bad"] == 1
    rows[1] = (True, W(9))                              # 戻り値がエラーの番号でも、更新はできていない
    u.liq_at(st, [A(7)], 123)
    assert u.ACCRUE["bad"] == 1
    rows[1] = (True, W(0))
    u.liq_at(st, [A(7)], 123)
    assert u.ACCRUE["bad"] == 0


# ---------- 早い入口（early） ----------

def test_error_value_from_a_market_means_unread(early, monkeypatch):
    st = {"markets": {MUSDC: {}, MWETH: {}}}
    err = [0]

    def multi(calls):
        out = []
        for _to, d in calls:
            if d[:4] == early.S_ASSETS:
                out.append((True, encode(["address[]"], [[MUSDC, MWETH]])))
            else:
                out.append((True, W(0, 5, 7, E18)) if _to == MWETH else (True, W(err[0], 0, 0 if err[0] else 9, E18)))
        return out
    monkeypatch.setattr(early, "multicall", multi)
    assert early.read_positions(st, [A(7)]) == {A(7): {MWETH: [5, 7], MUSDC: [0, 9]}}
    err[0] = 3
    assert early.read_positions(st, [A(7)]) == {}       # 前は、借金のある市場を落としたまま「読めた」ことにしていた


def test_unread_people_do_not_take_every_slot(early):
    n = early.READ_MAX
    st = {"borrowers": {A(i): 1 for i in range(1, 2 * n + 1)}, "tried": {A(i): 1000 for i in range(1, n + 1)}, "seen": {}}
    assert set(early.due(st, 1001)) == {A(i) for i in range(n + 1, 2 * n + 1)}                                # さっき読めなかった人より、まだの人が先
    st["seen"] = {A(i): [900, 1e9, 1e3] for i in range(n + 1, 2 * n + 1)}
    got = early.due(st, 1000 + early.NEAR_SEC)
    assert got[0] == A(n + 1) and len(got) == n
    st["borrowers"] = {A(i): 1 for i in range(1, 4)}
    assert early.due(st, 1000 + early.NEAR_SEC) == [A(1), A(2), A(3)] and early.due(st, 1000) == []


def test_two_feeds_open_at_once_keep_their_own_limits(early):
    """2 つの値段の口が同時に開いても、出し直しの間隔（RESEND_SEC）と回数（RESEND_MAX）が口ごとに効く。前は互いの記録を消し合っていた。"""
    st, res = {"markets": {MUSDC: {"u": USDC}}}, {"opportunities": 0, "sim_positive_step": 0, "positive": 0}
    x = lambda rid: {"x": (100.0, A(7), MWETH, MUSDC, 10 ** 6, [], rid), "usd": 5.0, "g": 10 ** 6, "cost": 0.1, "t0": time.time(), "block": 1, "read_ms": 1, "log": {"sim_ms": 1}}  # noqa: E731
    a, b = A(0xF1) + ":11", A(0xF2) + ":11"             # 回の番号が同じでも、口が違えば別
    early.take(st, res, x(a))
    assert early.asked_now(st, A(7), a) and not early.asked_now(st, A(7), b)
    early.take(st, res, x(b))
    assert early.asked_now(st, A(7), a) and early.asked_now(st, A(7), b)                                      # b を出しても a の記録は残る
    for _ in range(early.RESEND_MAX - 1):
        for k in (a, b):
            st["sent"][A(7) + "|" + k][0] -= early.RESEND_SEC + 1
            assert not early.asked_now(st, A(7), k)
            early.take(st, res, x(k))
    for k in (a, b):
        st["sent"][A(7) + "|" + k][0] -= 999
        assert early.asked_now(st, A(7), k)             # 口ごとに RESEND_MAX 回で終わり
    assert res["opportunities"] == 2


def test_people_without_a_route_do_not_hide_the_next_one(early, monkeypatch):
    mk = {MUSDC: {"u": USDC, "feed": A(0xF2)}, MWETH: {"u": WETH, "feed": A(0xF1)}, MCBBTC: {"u": CBBTC, "feed": A(0xF3)}}
    st = {"markets": mk, "routes": {early.pair_key({"markets": mk}, MWETH, MUSDC): {"t": 0, "r": [[[A(9), 0, USDC]]]}}, "gas_price": 10 ** 7}
    now = {"block": 1, "px": {MUSDC: P_USDC, MWETH: 2000 * E18, MCBBTC: P_BTC}, "in": {m: {"new": p} for m, p in ((MWETH, 1900 * E18), (MCBBTC, P_BTC))}}
    tried = []
    monkeypatch.setattr(early, "live_now", lambda data, tag="latest", sec=6, extra=None: (tried.append((data, sec)), (10 ** 8, None))[1])
    c = [(100.0 - i, A(i), MCBBTC, MUSDC, 10 ** 8, "f:1") for i in range(1, 6)] + [(50.0, A(6), MWETH, MUSDC, 5 * 10 ** 7, "g:1")]
    log, hit = early.attempt(st, now, c)
    assert hit and hit["x"][1] == A(6) and all(bytes.fromhex(A(6)[2:]) in d and sec == early.QUICK_MAX for d, sec in tried)                   # 前は「道が無い」5 人で終わっていた
    assert early.attempt(st, now, c[:5]) == ({"why": "no_route"}, None)
