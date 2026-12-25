"""12-25 の共通の直し（fb_liq_aave4_* の 8 本に同じ文を写したもの）のテスト。ネットワークなし（fake_aave4_1225 の偽チェーンと偽の時計）。
前の版との比べの数字は notes/fb/2026-12-25-aave4-feedback-b.md。"""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fake_aave4_1225 import ROOT, UNITS, A, Chain, load  # noqa: E402

BEGIN, END = "# ===== 共通の直し 2026-12-25 ここから", "# ===== 共通の直し 2026-12-25 ここまで ====="
PEER = A(0xBEEF)
ONE = lambda **k: {A(1): {"debt": 50_000, "hf": 0.99, **k}}  # noqa: E731


def make(name, users):
    c = Chain(load(name), users)
    return c, c.u, c.state()


def total(rs, key):
    return sum(r.get(key, 0) for r in rs)


def test_the_common_block_is_the_same_in_all_units():
    from agents_ds.builder import check_code
    blocks = set()
    for n in UNITS:
        src = (ROOT / "bots" / n / "unit.py").read_text(encoding="utf-8")
        assert check_code(src) == [], n
        blocks.add(src[src.index(BEGIN):src.index(END)])
    assert len(blocks) == 1


@pytest.mark.parametrize("name", UNITS)
def test_everything_in_a_step_is_read_at_one_block(name):
    c, u, st = make(name, ONE())
    r = u.step(st)
    assert r["sim_positive_step"] == 1 and len(r["intents"]) == 1 and "last_error" not in r, r
    assert c.tags["accounts"] == c.tags["sim"] == c.tags["gas"] == {hex(r["head"])}
    assert r["stages"] == {"detected": 1, "sim_positive": 1, "executable": 1, **({"net_ge10": 1} if r["est_net_usd"] >= 10 else {})}
    json.dumps(st), json.dumps(r)


@pytest.mark.parametrize("name", UNITS)
def test_unread_is_not_recovered_and_is_not_counted_twice(name):
    c, u, st = make(name, ONE())
    u.step(st)
    c.fail_reads = lambda w: w == "accounts"
    c.clock.now += 30
    r = u.step(st)
    assert r["unhealthy_accounts"] == 0 and r["unverified_open"] == 1 and r["open_episodes"] == 1 and r["errors"] >= 1 and r["sim_positive_now"] is None
    c.fail_reads = lambda w: False
    c.clock.now += 30
    r = u.step(st)
    assert r["sim_positive_now"] == 1 and r["sim_positive_step"] == 0 and r["stages"]["detected"] == 1      # 同じ機会
    c.users[A(1)]["hf"] = 1.2                          # 割れていないと読めて、そのブロックまでのログも読んでから閉じる
    c.run(st, 90)
    assert st["watch"] == {} and st["episodes"] == {} and st["stages"]["closed"] == 1
    c.users[A(1)]["hf"] = 0.98
    assert total(c.run(st, 60), "sim_positive_step") == 1      # 戻ってきたら新しい機会


@pytest.mark.parametrize("name", UNITS)
def test_gas_that_cannot_be_checked_is_not_a_plus(name):
    c, u, st = make(name, ONE())
    c.gas_ok = False
    r = u.step(st)
    assert r["sim_positive_step"] == r["positive"] == r["sim_positive_now"] == 0 and "intents" not in r and r["est_net_usd"] == 0
    assert r["candidates"][0]["result"] == "gas_unverified" and r["stages"]["gas_unverified"] == 1 and "executable" not in r["stages"]
    c.gas_ok = True
    c.clock.now += 5                                   # 一時的な失敗なので、すぐの回で試し直す
    r = u.step(st)
    assert r["sim_positive_step"] == 1 and r["stages"]["executable"] == 1


@pytest.mark.parametrize("name", UNITS)
def test_everyone_gets_a_turn(name):
    """大きい 6 人が通らなくても、後ろの 6 人と小口まで試す（前の版は小口・後ろの人を試さないままだった）。"""
    users = {A(i): {"debt": 100_000 - i * 1000, "hf": 0.98, "sim": "swap" if i <= 6 else "ok"} for i in range(1, 13)}
    users[A(50)] = {"debt": 40, "hf": 0.98, "gain": 0.05}
    c, u, st = make(name, users)
    c.run(st, 400)
    assert set(st["episodes"]) == {A(i) for i in range(7, 13)} | {A(50)}


@pytest.mark.parametrize("name", UNITS)
def test_a_borrower_about_to_cross_is_followed_block_by_block(name):
    c, u, st = make(name, {A(1): {"debt": 50_000, "hf": lambda t: 1.0002 if t < 70 else 0.995}})
    rs = c.run(st, 100)
    hit = next(r for r in rs if r.get("intents"))
    assert hit["at"] < 70 and hit["near_hits"] == 1 and 70 <= hit["head"] - c.base <= 74       # 60 秒に始めた回の中で見つける
    # runner が毎ブロック動かす単位（RUNNER_CTX がある）は居座らない
    c, u, st = make(name, {A(1): {"debt": 50_000, "hf": 1.0002}})
    u.RUNNER_CTX = {"heads": {}}
    assert "near_polls" not in u.step(st)


def test_waiting_depends_on_the_reason():
    u, st = load(UNITS[0]), {"skip": {}}
    waits = {}
    for kind in ("rpc_denied", "budget_cut", "gas_unverified", "sim_revert_swap", "sim_negative", "sim_revert_route", "dust_skipped"):
        out = []
        for n in range(9):
            u.hold(st, "x", kind, 1000.0, 100.0, 0.99, 10)
            out.append(round(st["skip"]["x"]["until"] - 1000))
        waits[kind] = (out[0], out[-1])
    assert waits == {"rpc_denied": (0, 60), "budget_cut": (0, 30), "gas_unverified": (0, 60), "sim_revert_swap": (30, 600), "sim_negative": (30, 600),
                     "sim_revert_route": (600, 3600), "dust_skipped": (3600, 6 * 3600)}
    u.hold(st, "x", "sim_negative", 1000.0, 100.0, 0.99, 10)
    rec, t = st["skip"]["x"], 1000.0 + u.MIN_RETRY_SEC
    assert not u.retry_ok(rec, t, 100.0, 0.99, 10)                    # 何も動いていない
    assert u.retry_ok(rec, t, 102.0, 0.99, 10) and u.retry_ok(rec, t, 100.0, 0.9894, 10) and u.retry_ok(rec, t, 100.0, 0.99, 8)      # 借金・健全度・ガス代
    assert not u.retry_ok(rec, 1001.0, 200.0, 0.9, 1)                 # 動き続けても、毎ブロックは試さない
    assert u.retry_ok(1234567.0, 0, 1, 1, 1)                          # 前の版の控え（時刻だけ）は捨てる


def test_net_not_gross_decides_the_route(monkeypatch):
    u, asked = load(UNITS[0]), []
    gas = {b"a": 3_000_000, b"b": 400_000, b"c": 100_000}
    monkeypatch.setattr(u, "gas_of", lambda data, block="latest": asked.append(data) or (gas[data], "estimate"))
    g = lambda usd, d: {"usd": usd, "data": d}  # noqa: E731
    best = u.pick_net([g(1.0, b"b"), g(1.2, b"a"), g(0.3, b"c")], 10 ** 9, 200.0)
    assert best["data"] == b"b" and best["net"] == pytest.approx(0.92) and asked == [b"a", b"b"]      # 3 つ目はガス代 0 でも勝てないので聞かない
    monkeypatch.setattr(u, "gas_of", lambda data, block="latest": (100, "unverified" if data == b"a" else "estimate"))
    assert u.pick_net([g(9.0, b"a"), g(1.0, b"b")], 10 ** 9, 200.0)["data"] == b"b"                   # 確かめられた道が先


def test_gas_failure_falls_back_to_a_capped_call():
    c, u, st = make(UNITS[0], ONE())
    data = u.liq_data({"coll": c.coll, "debt": c.debt, "coll_id": 0, "debt_id": 1}, A(1), 10 ** 18, [[A(0xF001), 0, c.debt]])
    real = c.rpc
    u.rpc = lambda m, p, timeout=20: (_ for _ in ()).throw(u.RpcError({"message": "method not found"})) if m == "eth_estimateGas" else real(m, p)
    assert u.gas_of(data, hex(c.head())) == (u.GAS_FALLBACK, "call_cap")      # 見積もりだけ使えない提供元：このガスで通ると確かめた上限を使う
    c.users[A(1)]["sim"] = "swap"
    assert u.gas_of(data, hex(c.head()))[1] == "unverified"


def test_stages_separate_seeing_simulating_and_landing():
    c, u, st = make(UNITS[0], {**ONE(), A(2): {"debt": 9000, "hf": 0.99, "sim": "swap"}})
    r = u.step(st)
    res = {"fail_kind": {}, "errors": 0}
    lq = lambda who, by: {"block": r["head"] + 5, "tx": "0x1", "liquidator": by, "user": who}  # noqa: E731
    race = u.judge_races(st, [lq(A(1), PEER), lq(A(2), PEER), lq(A(3), PEER)], {A(1), A(2)}, res)
    assert race == {"won_race": 1, "lost_race": 1, "unknown": 1}
    s = st["stages"]
    assert (s["liquidations"], s["first_seen"], s["first_sim"], s["first_executable"], s.get("landed", 0)) == (3, 2, 1, 1, 0)      # 先に見えていた ≠ 取れた
    u.RUNNER_CTX = {"executors": {"avalanche": A(0xCAFE).upper().replace("0X", "0x"), "base": PEER}}
    assert u.judge_races(st, [lq(A(1), A(0xCAFE))], {A(1)}, res) == {"won_race": 0, "lost_race": 0, "unknown": 0} and st["stages"]["landed"] == 1


def test_big_profits_are_counted_by_gas_cost():
    c, u, st = make("fb_liq_aave4_op", {A(1): {"debt": 50_000, "hf": 0.99}, A(2): {"debt": 100, "hf": 0.99}, A(3): {"debt": 90, "hf": 0.99, "gain": 0.0001}})
    c.gas_price = 10 ** 8                              # 1,000,000 ガス × 0.1 gwei × 2,000 ドル = 0.2 ドル
    c.run(st, 200)
    assert st["by_gas_usd"] == {"<1": {"negative": 1, "positive": 2, "net_ge10": 1}} and st["stages"]["net_ge10"] == 1


def test_borrower_list_never_drops_a_debtor(monkeypatch):
    u = load(UNITS[0])
    monkeypatch.setattr(u, "MAX_BORROWERS", 2)
    st = {"borrowers": {"owes": 1, "free_old": 2, "new": 3, "free_new": 9}, "acct": {"owes": [5.0, 1.5, 0], "free_old": None, "free_new": None}}
    u.trim_borrowers(st)
    assert set(st["borrowers"]) == {"owes", "new"}     # 借金のある人と、まだ読んでいない人は残す


def test_short_coverage_reopens_the_back_scan():
    c, u, st = make("fb_liq_aave4_arc", {A(1): {"debt": 50_000, "hf": 1.5}})
    c.hidden, c.base = 9, u.BACK_LIMIT + 5_000_000      # 入口の借金の 1/9 しか知らない
    st.update({"fwd": c.base - 10, "back": c.base - 1_000_000, "back_floor": c.base - 1_000_000})
    r = u.step(st)
    assert r["coverage"]["known"] == pytest.approx(1 / 9, abs=1e-3) and st["back_floor"] == max(u.BACK_LIMIT, c.base - 1_000_000 - u.BACK_MAX)
    for _ in range(3):
        c.clock.now += 30
        u.step(st)
    assert min(a for a, _ in c.log_asked) < c.base - 1_000_000      # 続きを読み始める


def test_price_move_makes_everyone_due():
    c, u, st = make("fb_liq_aave4_op", {A(i): {"debt": 5000, "hf": 3.0} for i in range(1, 700)})
    c.run(st, 300)
    c.n.clear()
    r = c.run(st, 60)[-1]
    old = r["oldest_read_sec"]
    c.price = 9 * 10 ** 7
    for a in c.users.values():
        a["hf"] = 2.7
    c.price_of = lambda i: 1500 * 10 ** 8 if c.tokens[i] == c.weth else 10 ** 8
    r = c.run(st, 90)[-1]
    assert old > 120 and all(v[1] == pytest.approx(2.7) for v in st["acct"].values()) and r["oldest_read_sec"] <= 60


def test_quiet_market_is_read_less_often():
    c, u, st = make("fb_liq_aave4_op", {A(1000 + i): {"debt": 5000, "hf": 1.12 + i * 0.01} for i in range(300)})
    c.run(st, 300)
    c.n.clear()
    rs = c.run(st, 1800)
    assert c.n["eth_call"] / len(rs) < 4 and max(r["oldest_read_sec"] for r in rs) <= 960      # 前の版は 1 回 10 本


def test_lag_error_is_asked_once_more(monkeypatch):
    u, n = load(UNITS[0]), []

    class R:
        def __init__(self, j):
            self.j = j

        def json(self):
            return self.j

    def post(url, json=None, headers=None, timeout=None):
        n.append(json["params"][1])
        return R({"error": {"code": -32000, "message": "block is beyond the head"}} if len(n) == 1 else {"result": "0x01"})
    monkeypatch.setattr(u.SESSION, "post", post)
    monkeypatch.setattr(u.time, "sleep", lambda s: None)
    assert u.rpc("eth_call", [{}, "0x10"]) == "0x01" and n == ["0x10", "0x10"]
    n.clear()
    with pytest.raises(u.RpcError):
        u.rpc("eth_call", [{}, "latest"])


def reach(name, n, stuck, path=None, limit=1500):
    """n 人が同時に割れる。送る係は SEND_GAP の間に来た依頼を捨てる。先に頼まれた stuck 人は送っても割れたまま。全員が 1 回は送られるまでの秒（届かなければ None）。"""
    from live import ai_live
    users = {A(0xABC000 + i): {"debt": 90_000 - 1_000 * i, "hf": 0.99} for i in range(n)}
    c = Chain(load(name, path), users)
    st, last, sent = c.state(), 0.0, []
    t0 = c.clock.now
    while c.clock.now < t0 + limit and len(set(sent)) < n:
        begin = c.clock.now
        for it in c.u.step(st).get("intents") or []:
            if c.clock.now - last < ai_live.SEND_GAP:
                continue
            last = c.clock.now
            who = next(u for u in users if u[2:].lower() in it["data"].lower())
            sent.append(who)
            if len(set(sent)) > stuck:
                users[who]["hf"] = 1.3
        c.clock.now = max(c.clock.now, begin + 5)
    return round(c.clock.now - t0) if len(set(sent)) == n else None


@pytest.mark.parametrize("name", UNITS)
def test_every_broken_borrower_reaches_the_sender(name):
    """tests/test_ask_again_1225.py と同じ約束を動きで見る：1 回に試せる人数より多く割れても、通らない人がいても、残りの人まで届く。"""
    assert reach(name, 4, 0) and reach(name, 8, 3)


@pytest.mark.parametrize("name", UNITS)
def test_far_borrowers_are_read_less_often_but_seen_in_the_step_the_price_moves(name):
    """1.03〜1.10 の人は 15 秒おき。値段が 1% 以上動いた回は、その回のうちに読んで割れた人を見つける。1.03 未満は毎回。"""
    users = {A(0xABC000 + i): {"debt": 5000, "hf": 1.01 if i < 5 else 1.05} for i in range(130)}
    c, u, st = make(name, users)
    c.run(st, 60, every=5)
    age, ages = lambda a: st["acct"][a][2], []
    for _ in range(6):
        c.clock.now += 5
        begin = c.clock.now
        u.step(st)
        assert all(age(a) >= int(begin) for a in list(users)[:5])
        ages.append(sum(age(a) >= int(begin) for a in list(users)[5:]))
    assert min(ages) < 125 and max(begin + 5 - age(a) for a in users) <= 30
    c.clock.now += 5
    users[A(0xABC000 + 129)]["hf"] = 0.99
    c.price_of = lambda i: 1900 * 10 ** 8 if c.tokens[i] == c.weth else 95 * 10 ** 6 if i == 0 else 10 ** 8
    assert u.step(st)["unhealthy_accounts"] == 1
