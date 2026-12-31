"""fb_sweep_comet の「予約」（wait_*、2027-01-01）と、送る側 live/comet_wait.py のつながりを、本物の EVM（anvil）の上で通す：
単位が作った依頼 → 送る側の確かめ（条件の番地・線まで動かした試算）→ 売り場が線を越えた時だけ条件がそろう → 同じ取引が黒字で終わる。
条件を見る役（公式の口）だけは手元に無いので、文書のとおりに記録を読んで比べる関数 met() で代える。"""
import json
import threading
import time

import pytest

import test_ai_live as AL
import test_base_fast_path_1231 as FAST
import test_fb_sweep_comet as F
from live import comet_wait as cw
from live import moon_timed
from test_base_fast_path_1231 import world  # noqa: F401  にせの Base
from test_fb_sweep_comet import clean, env, node  # noqa: F401  手元のチェーンの試し場

u, E18 = F.u, F.E18
LIM = {"x_per_tx_usd": 5, "n_daily_loss_usd": 20, "max_gas_gwei": {"x": 5}}


def sqrt_of(env, pool):
    """いまの √値段。slot0 の無い売り場（kind 1）は globalState から。"""
    for sig in ("slot0()", "globalState()"):
        try:
            return int(F._rpc(env.url, "eth_call", [{"to": pool, "data": "0x" + u.sel(sig).hex()}, "latest"])[2:66], 16)
        except RuntimeError:
            pass
    raise AssertionError(pool)


def move(env, pool, a, b, by):
    """他人の売買で、a の値段が by 倍になる。"""
    env.t(pool, "set(uint160)", [int(sqrt_of(env, pool) * (by if a < b else 1 / by) ** 0.5)])


def met(env, conds):
    """公式の文書のとおり：(記録 & mask) op value。→ [そろったか…]"""
    out = []
    for c in conds:
        p = c["params"]
        if c["type"] == "storage":
            got = int(F._rpc(env.url, "eth_getStorageAt", [p["address"], p["slot"], "latest"]), 16) & int(p.get("mask", hex(2 ** 256 - 1)), 16)
        else:
            got = int(F._rpc(env.url, "eth_blockNumber", []), 16)
        out.append({">=": got >= int(p["value"], 16), "<=": got <= int(p["value"], 16)}[p["op"]])
    return out


def market_of(env):
    """市場と、全部の組の売り場を調べる（本番では、静かな間に少しずつ調べ終わっている）。"""
    st = {}
    u.step(st)
    m = st["market"]["x"]
    u.load_pairs("x", list(dict.fromkeys(p for v in m["comets"].values() for a in v["assets"] for p in u.pairs_of("x", a, v["base"]))))
    return m


def shaken(env, side="lo", by=0.92, usd=20_000):
    """売り場の値段が、割引の線より下（いま買って売ると赤字）で、在庫だけがある。→ (売り場, 市場)"""
    ps = F._market(env)
    market = market_of(env)
    for p, a, b in ((ps[0], env.lo, env.usd), (ps[1], env.lo, env.usd), (ps[2], env.lo, env.usd), (ps[3], env.lo, env.weth), (ps[5], env.lo, env.mid), (ps[7], env.hi, env.weth)):
        move(env, p, a, b, by)
    env.stock(getattr(env, side), usd)
    return ps, market


@pytest.fixture
def m(tmp_path, monkeypatch, env):  # noqa: F811
    """送る側（ai_live）を、手元のチェーンにつなぐ。"""
    m = AL._load(tmp_path, monkeypatch)
    for k, v in {"rpc": lambda chain, method, p, timeout=15: F._rpc(env.url, method, p), "OWNER": env.admin, "native_usd": lambda c: 2000.0, "CASH": {"x": {env.usd: 6, env.weth: 18}},
                 "_token_usd": lambda c, tok, kind: 2000.0 if tok == env.weth else 1.0, "_DEC": {("x", env.usd): 6, ("x", env.weth): 18}, "fees": lambda c, lim, **k: (3 * 10 ** 7, 10 ** 7, 5 * 10 ** 9)}.items():
        monkeypatch.setattr(m, k, v)
    F._rpc(env.url, "anvil_setCode", [moon_timed.GAS_ORACLE, "0x6402540be4005f5260205ff3"])      # データ代の見積もり（いつも同じ数を返す）
    F._rpc(env.url, "anvil_setBalance", [env.admin, hex(E18)])
    return m


@F.need_evm
@pytest.mark.parametrize("side, only, up", [("lo", None, None), ("hi", None, None), ("lo", 0, True), ("lo", 4, False), ("hi", 7, False)])
def test_the_order_lands_only_after_the_pool_crosses_the_line(env, m, monkeypatch, side, only, up):  # noqa: F811
    """only：待つ売り場を 1 つに決めた時（0：直接の売り場。√値段が上がるのを待つ。4：途中の WETH の売り場。下がるのを待つ）。None：単位が選ぶ。"""
    ps, market = shaken(env, side)
    if only is not None:
        real = u.wait_ways
        monkeypatch.setattr(u, "wait_ways", lambda *a: {k: v for k, v in real(*a).items() if k == ps[only]})
    it, note = u.wait_job("x", market)
    assert it and note["lots"] == 1 and note["tried"] >= 1 and up in (None, it["wait"]["up"]) and (only is None or it["wait"]["pool"] == ps[only]), note
    w = it["wait"]
    json.dumps(it)
    at, line, now = w["pool"], int(w["line"]), sqrt_of(env, w["pool"])
    assert at in ps and (line > now) is w["up"] and 0.03 < abs((line / now) ** 2 - 1) < 0.10 and it["data"].startswith("0xcebf408f")
    p = cw.prepare(m, F.UNIT, env.c, it, LIM, {})
    assert p["usd"] == pytest.approx(w["usd"], rel=0.02) and p["moved"] is False and p["worst"] <= 5 and p["gas"] >= p["used"] * 1.3      # 送る側の試算は、単位の見込みと同じ額
    head = int(F._rpc(env.url, "eth_blockNumber", []), 16)
    conds = p["conds"](head + 25)
    assert met(env, conds) == [False, True, True]                     # いまは、値段の条件だけがそろっていない
    with pytest.raises(RuntimeError):                                 # この状態で入ったら取り消し（条件が無ければ、ガス代だけ損をする）
        F._rpc(env.url, "eth_call", [{"from": env.admin, "to": env.c, "data": it["data"], "gas": hex(p["gas"])}, "latest"])
    env.t(at, "set(uint160)", [line - 1 if w["up"] else line + 1])
    assert met(env, conds) == [False, True, True]                     # 線の 1 つ手前
    env.t(at, "set(uint160)", [line])
    assert met(env, conds) == [True, True, True]
    assert cw.prepare(m, F.UNIT, env.c, it, LIM, {})["moved"] is True      # もう越えている時は、いまの状態のまま試す
    before = env.bal(env.usd, env.admin)
    r = env.send(env.c, it["data"], gas=p["gas"])
    took = (env.bal(env.usd, env.admin) - before) / 1e6
    assert r["status"] == "0x1" and env.empty() and took == pytest.approx(p["usd"], rel=1e-6) and took > 4 * p["used"] * p["top"] / 1e18 * 2000 * 0.9


@F.need_evm
def test_it_goes_further_than_the_line_and_the_stock_may_shrink(env, m):  # noqa: F811
    """着いた時に線よりもっと動いていれば、もっと取れる。ガスの枠はその分まである。在庫を他人が 3 割取っても入り、6 割取れば入らない。"""
    _, market = shaken(env)
    it, _ = u.wait_job("x", market)
    w, p = it["wait"], cw.prepare(m, F.UNIT, env.c, it, LIM, {})
    env.t(w["pool"], "set(uint160)", [int(int(w["line"]) * (1.02 if w["up"] else 1 / 1.02))])
    conds = p["conds"](10 ** 6)
    have = env.bal(env.lo, env.comet)
    for part, ok in ((0.7, True), (0.4, False)):
        gone = have - int(have * part)
        F._rpc(env.url, "anvil_setStorageAt", [env.lo, cw.key_of(m, env.comet, int(w["asset_slot"])), "0x%064x" % (have - gone)])
        assert met(env, conds) == [True, ok, True]
    F._rpc(env.url, "anvil_setStorageAt", [env.lo, cw.key_of(m, env.comet, int(w["asset_slot"])), "0x%064x" % int(have * 0.7)])
    before = env.bal(env.usd, env.admin)
    assert env.send(env.c, it["data"], gas=p["gas"])["status"] == "0x1" and env.bal(env.usd, env.admin) - before > p["usd"] * 1e6 and env.empty()


@F.need_evm
def test_the_slots_are_found_or_nothing_is_offered(env, monkeypatch):  # noqa: F811
    ps, market = shaken(env)
    assert u.held_slot("x", env.usd) == 0 and u.price_slot("x", ps[0]) == 1 and u.price_slot("x", ps[2]) is None      # ps[2]：slot0() の無い売り場
    raw = F._rpc(env.url, "eth_getStorageAt", [ps[0], "0x1", "latest"])
    assert int(raw, 16) % 2 ** 160 == sqrt_of(env, ps[0])
    real = u.price_slot
    monkeypatch.setattr(u, "price_slot", lambda c, at: None)          # どの売り場の番号も分からない
    assert u.wait_job("x", market)[0] is None
    monkeypatch.setattr(u, "price_slot", real)
    assert u.wait_job("x", market)[0]


@F.need_evm
def test_a_pool_without_slot0_does_not_stop_the_others(env):  # noqa: F811
    """globalState の形の売り場（kind 1）だけがいちばん近くても、その候補を飛ばして、ほかの売り場で待つ。"""
    ps, market = shaken(env, by=0.93)
    move(env, ps[2], env.lo, env.usd, 1.015)                          # slot0 の無い売り場が、いちばん線に近い
    it, note = u.wait_job("x", market)
    assert it and it["wait"]["pool"] != ps[2] and note["tried"] >= 1, note


@F.need_evm
def test_nothing_is_offered_when_there_is_nothing_to_wait_for(env):  # noqa: F811
    ps, market = shaken(env, usd=900)
    assert u.wait_job("x", market) == (None, {"head": u.wait_job("x", market)[1]["head"], "lots": 0})      # 在庫が小さい
    env.stock(env.lo, 20_000)
    for p, b in ((ps[0], env.usd), (ps[1], env.usd), (ps[2], env.usd), (ps[3], env.weth), (ps[5], env.mid)):
        move(env, p, env.lo, b, 1.12)                                  # もう十分に黒字：いつもの道が今すぐ送る
    assert u.wait_job("x", market)[0] is None
    for p, b in ((ps[0], env.usd), (ps[1], env.usd), (ps[2], env.usd), (ps[3], env.weth), (ps[5], env.mid)):
        move(env, p, env.lo, b, 0.80)                                  # 遠すぎる
    it, note = u.wait_job("x", market)
    assert it is None and note["lots"] == 1 and note["picks"] == 0


@F.need_evm
def test_it_waits_at_the_pool_that_moves(env):  # noqa: F811
    """いちばん深い売り場が止まっていて、ほかの 1 つがよく動く時は、動くほうで待つ。"""
    ps, market = shaken(env)
    first = u.wait_job("x", market)[0]["wait"]["pool"]
    moving = next(p for p in (ps[0], ps[1]) if p != first)
    move(env, moving, env.lo, env.usd, 1.012)
    u.wait_job("x", market)
    move(env, moving, env.lo, env.usd, 1 / 1.012)
    assert u.wait_job("x", market)[0]["wait"]["pool"] == moving and first != moving


@F.need_evm
def test_practice_makes_a_marked_order_that_the_sender_can_check(env, m, monkeypatch):  # noqa: F811
    """在庫が無い静かな時：在庫があることにして予約を 1 つ作り、送る側が、同じ仮の在庫で署名の直前まで通せる。本物の道は受け取らない。"""
    ps = F._market(env)
    market = market_of(env)
    move(env, ps[0], env.lo, env.usd, 0.999)
    F._rpc(env.url, "anvil_mine", [1])
    add = 15 * E18
    monkeypatch.setitem(u.PRACTICE, "x", (env.comet, env.lo, 0, add))
    real = u.rpc
    slot = u.map_key(env.comet, 0)

    def ask(chain, method, params, timeout=5):
        if method == "eth_call":
            over = {**(params[2] if len(params) > 2 else {})}
            over[env.lo] = {"stateDiff": {**(over.get(env.lo) or {}).get("stateDiff", {}), slot: "0x%064x" % add}}
            params = [params[0], params[1], over]
        return real(chain, method, params, timeout)
    out = u.practice_line("x", market, u.private_copy("x", ask))
    assert "line_why" not in out, out
    it = out.pop("line_input")
    assert out["line_ms"] >= 0 and it["wait"]["practice"] == 1 and it["stock"] == {"token": env.lo, "holder": env.comet, "slot": 0, "add": str(add)}, out
    json.dumps(it)
    assert u.WAIT == {} and u.WAIT_SEEN == {} and u.WAIT_SCORE == {} and u.WAIT_NOW == 0.004 and u.WAIT_FAR == -0.06      # 本物の控えと線は変わらない
    monkeypatch.setattr(moon_timed, "clock", lambda api, chain: (100, time.time()))
    monkeypatch.setattr(m, "LEDGER", m.LEDGER)
    row = cw.practice(m, F.UNIT, env.c, it, LIM)
    assert row["ok"] is True and row["expected_usd"] > 1 and not m.LEDGER.exists(), row
    ok = {"_comet_wait": "sha256:" + cw.VERSION, F.UNIT: "確かめた"}
    monkeypatch.setattr(cw, "WAITS", {F.UNIT: "x"})
    assert "許していない" in cw.arm(m, F.UNIT, env.c, it, object, time.time(), ok) and cw._ARM["th"] is None


# ---------- 見張りとのつなぎ（にせの Base） ----------

def order(n=1):
    return {"chain": "base", "data": "0xcebf408f", "why": f"予約 {n}", "wait": {"pool": FAST.POOL}}


def test_only_a_big_stock_near_the_line_is_waited_for(world, monkeypatch):  # noqa: F811
    U = FAST.u
    made = []
    monkeypatch.setattr(U, "wait_job", lambda c, market: (made.append(c), (order(len(made)), {"score": 1}))[1])
    for stock, price, want in ((40 * E18, 1400.0, True), (E18 // 2, 1400.0, False), (40 * E18, 1300.0, False)):
        w = world(stock=stock, alert=True)
        w.price, w.value = price, 0.0
        made.clear()
        stop = FAST.pump(w)
        try:
            st, got = w.state(), []
            for _ in range(5):
                r = FAST.run(st)
                got += [i for i in r.get("intents") or [] if i.get("wait")]
        finally:
            stop.set()
        assert bool(made) is bool(got) is want, (stock, price, made, got)
        if want:
            assert r["wait"]["base"]["n"] >= 1 and "waits" not in r and 1 <= len(made) <= 4      # 1 秒に 1 回まで
        FAST.settle()


def test_a_real_offer_is_not_overwritten_by_a_waiting_one(world, monkeypatch):  # noqa: F811
    """いつもの依頼を渡した直後の回は、予約だけでは終わらない（依頼のファイルは回ごとに上書きされる）。"""
    U = FAST.u
    monkeypatch.setattr(U, "wait_job", lambda c, market: (order(), {}))
    monkeypatch.setattr(U, "WAIT_EVERY", 0.0)
    w = world(stock=40 * E18, alert=True)
    w.price, w.value = 1400.0, 0.0
    stop = FAST.pump(w)
    try:
        st = w.state()
        for _ in range(10):
            if FAST.run(st).get("intents"):
                break
        monkeypatch.setattr(U, "WAIT_HOLD", 0.5)
        U.WAIT_AFTER["at"] = time.time()                              # いつもの依頼を、いま渡した
        t = time.time()
        r = FAST.run(st)
        assert time.time() - t > 0.3 and [bool(i.get("wait")) for i in r["intents"]] == [True]      # その長さがたつか、1 回の長さまで待ってから渡す
        U.WAIT_AFTER["at"] = 0.0
        t = time.time()
        assert FAST.run(st)["intents"] and time.time() - t < 0.4
    finally:
        stop.set()


def test_the_waiting_job_leaves_the_fast_seats_to_the_usual_way(monkeypatch):
    """急ぎの印（X-QD-Hot）が立っている間も、予約の裏の仕事の読み取りには付かない。コードと控えは同じ。"""
    U, heads = FAST.u, []
    monkeypatch.setattr(U, "SESSION", type("S", (), {"post": staticmethod(lambda url, json, headers, timeout: heads.append(headers) or type("R", (), {"json": staticmethod(lambda: {"result": "0x01"})}))}))
    monkeypatch.setitem(U.HOT, "base", U.clock() + 60)
    calm = U.same_code(HOT={}, TRY={"hot": 0.0})
    assert U.call("base", FAST.POOL, b"1234") == calm["call"]("base", FAST.POOL, b"1234") == b"\x01"
    assert "X-QD-Hot" in heads[0] and "X-QD-Hot" not in heads[1] and calm["WAIT_SCORE"] is U.WAIT_SCORE and calm["NET"] is U.NET and calm["wait_job"].__code__ is U.wait_job.__code__


def test_a_broken_job_does_not_stop_the_watch(world, monkeypatch):  # noqa: F811
    U = FAST.u
    monkeypatch.setattr(U, "wait_job", lambda c, market: 1 / 0)
    w = world(stock=40 * E18, alert=True)
    w.price = 1460.0                                                  # いつもの道は、いま黒字
    stop = FAST.pump(w)
    try:
        st, got = w.state(), []
        for _ in range(4):
            r = FAST.run(st)
            got += r.get("intents") or []
    finally:
        stop.set()
    assert got and not any(i.get("wait") for i in got) and r["errors"] == 0


def test_the_two_copies_of_the_mover_are_the_same_code():
    """値段を動かす役（Push）：単位と送る側は、それぞれ自分の写しを持つ（共通の部品は持たない）。中身は live/Push.sol をコンパイルしたもの。"""
    assert u.PUSH_CODE == cw.PUSH_CODE and u.PUSH_ADDR == cw.PUSH_ADDR and u.PUSH_ADDR != u.DRY_ADDR
    assert "0x" + u.S_ONE.hex() == "0x79f09640" and u.sel("push(address,bool,uint160)").hex() == "534fa64e"
    if F.SOLC:
        got = F.solc_json(F.UNITDIR / "live" / "Push.sol")["Push"]["bin-runtime"]
        assert got.startswith(u.PUSH_CODE[2:]) and len(got) - len(u.PUSH_CODE[2:]) == 2 * (int(got[-4:], 16) + 3)      # 最後の、源の印（場所の名前で変わる。fe と長さの 2 バイトを含む）だけを外してある
